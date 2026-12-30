---
id: 0054
title: Refuse the agent's own unbind of a guarded harness
status: Approved
spec: ./spec.md
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T09:36:57Z
approved-via: prompt
approved-sha256: d423fdb10516861cc0cc3a5e88a02dfa2c6da86078760af772bb0f8ba0bd8663
---

# Plan: Refuse the agent's own unbind of a guarded harness

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**One new check in one place.** `_human_only` (`lib/sdlc_engine/guards/human_only.py:479`) gets a call to a new
`_unbinds(cmd, plain)` between its `uninstall` check and its copy refusal. All three harnesses reach it in every
repository: Claude Code through `hooks/engine.sh pre-bash`, Codex and OpenCode through `_gate`
(`lib/sdlc_engine/adapters/codex.py:355`), which skips only `pre-edit` without `.aiops/`. No adapter, no `core/` file,
no existing pattern (`ENGINE_RES`, `HUMAN_SUBS`, `UNINSTALL_RE`) and no line of `projections.py` changes.

**Order, riskiest first.** S1 is the recogniser alone, a pure function, because a wrong reading either blocks ordinary
commands or leaves the gap open. S2 wires it in and proves the refusal through each harness's real route. S3 makes the
message print the running engine's command. S4 and S5 are the rule text and the documentation, S6 the verification.

**Reused.** `_block` (`guards/bounds.py:16`), the `plain` text `_check_bash` already builds (`guards/bash.py:217`),
`engine_record.engine_command` (`engine_record.py:382`), `engine_roots.engine_dir()`; in tests, `RepoCase`,
`PlacedEngine` (`tests/helpers.py`), and the patterns of `tests/test_human_only_0053.py` (three places) and
`tests/test_bind_engine.py` (`Case.snapshot`, `Case.ok`).

**What the review of the spec's prototype found.** Run again on 2026-12-30, its 67 cases give the decisions the
spec's tables say. 50 more forms, each compared with the same form of an existing human-only command, showed:
1. *A bug, fixed here.* When both words are unreadable, the prototype looked for `sdlc`, `codex` or `opencode` in the
   text after substitutions were replaced by `$`, which erases the names. So `$(which sdlc | head -1) unbind $h` and
   `$(cat p) unbind $(echo codex)` passed. The sketch looks in the text before that replacement, which is what the
   spec's flag 1 says ("when nothing in the command names `sdlc` or a harness").
2. *Gaps the contract itself leaves, that the spec's flag 1 doesn't list.* The same forms of `approve` are refused
   today: `$s 2>/dev/null unbind codex` (step 4: a redirect after an unreadable word ends the match) and
   `x=unbind; $s $x codex` or `$s ${x:-unbind} codex` (an unreadable command word *and* subcommand). The plan follows
   the approved contract, pins them as known gaps in S1 and names them in "Left open by 0054" (stress-test question 1).
   `$(f "$(g)" y) unbind codex` passes too, as it does for `approve`.
3. *False positives the spec doesn't show, all following from its contract:* `sdlc unbind` alone on a line and `codex …`
   starting the next one, `sdlc unbind <harness>: codex …` in prose (`<harness>` reads as redirects), and a bracket or a
   `*` right before the text (`[0054] unbind codex`, a `* unbind codex` bullet). Pinned in S1, named in the rule text.

**Stress test** (the human's answers, 2026-12-30):
1. The gaps of point 2 are accepted and documented, not closed here. The follow-up intent on the hidden forms of
   `approve` may close them.
2. The false positives of point 3 and of the spec's R-5 are accepted; the rule text names them.
3. A live Codex check is made by hand before the release. It doesn't hold up the pull request, which says that no live
   session was run.

**Existing tests that pin what this moves** (read on 2026-12-30):

| Test | Effect |
|---|---|
| `test_guards_package.py` `test_layout`, `test_verbatim` | need the fixtures updated in S1, S2 and S3 (below) |
| `test_guards_package.py` `test_facade`, `test_layers`, `test_names_resolve` | need the re-exports; a function-local `from .. import engine_record` is allowed (only `..guards` is refused) |
| `test_human_only_0052.py` `MakeDevS12` (5 tests, `HITS`) | unchanged: `ENGINE_RES` keeps its 10 patterns and indices |
| `test_engine_record.py` `Imports::test_not_loaded_by_hooks`, `test_canonical.py` `test_hook_cold_start_skips_renderer` | unchanged: `engine_record` is imported inside the refusal only |
| `test_canonical.py` and `test_projections.py` `Boundaries` | no edit: `guards/human_only.py`, `guards/__init__.py`, `defaults/rules` and `rules.md` are already allowed (0052's rows); `bash.py` isn't touched |
| `test_rules.py` `Coverage` | no new rule id, so nothing to register |
| `test_docs.py` `Docs0052`, `Docs0053`, `test_cli.py:2150-2190` | unchanged phrases; S5 only adds |
| `test_conformance.py`, `test_core_parity.py` | the corpus holds no `unbind`; replayed at S2 and S6 |

**Updating the fixtures.** `python3 scripts/guards-names.py lib/sdlc_engine/guards/human_only.py` prints each
definition's `names`, `sha256` and `uses`. For a changed definition, copy its `sha256` into
`tests/fixtures/guards-v0.4.3.json`; for a new one, append its entry to `definitions`, its name to `names` (sorted), and
`"<name>": "human_only"` to `tests/fixtures/guards-layout.json`.

**How the work is written.** Engine source, tests and docs change with the Edit and Write tools. Text that names `sdlc`
commands goes into files, never into a heredoc or a commit message.

### Code sketch (S1 to S3)
**Not executed as written.** It is the prototype, split into functions, plus the fix of point 1 and the message. The
prototype ran on most of the cases below. The fix, the message, the wiring and the cases added here were checked by
reading only: the installed 0.7.4 plugin refused the script that would have run them (`G-SEC-03`, a false positive on
its text). S1's first run is their proof, so a case that disagrees with the contract there is a finding, not a typo.

In `guards/human_only.py`, after `UNINSTALL_RE`. S1 adds everything but `_unbind_refusal`; S2 adds that function with
`run = f"sdlc unbind {shown}"` only; S3 adds its `try` block.

```python
# 0054: unbinding one of these removes the files that make the harness call the guards. F5 adds claude.
GUARDED_HARNESSES = {"codex": "Codex", "opencode": "OpenCode"}
UNBIND_WORD_RE = re.compile(r"\n|[;&|<>]+|[^\s;&|<>]+")
UNBIND_NAMED_RE = re.compile(r"(codex|opencode)\b")
UNBIND_SDLC_RE = re.compile(r"(?<![\w.-])sdlc[)`}]*$")  # `sdlc`, a path to it, `$(which sdlc)`
UNBIND_OPAQUE_RE = re.compile(r"[$`{\[]|[@!+?*]?\(")  # from here on, a word can expand to anything
UNREADABLE_WORD_RE = re.compile(r"[$`*?\[{]")
INNER_SUBST_RE = re.compile(r"\$\([^()]*\)|`[^`]*`")


def _unbind_name(word):
    """The guarded harness `word` names, `<harness>` when it could expand to one, else "" (0054 contract 1, step 5)."""
    m = UNBIND_NAMED_RE.match(word)
    if m:
        return m.group(1)
    head = UNBIND_OPAQUE_RE.split(word, maxsplit=1)
    glob = re.sub(r"\*+", "*", head[0] + ("*" if len(head) > 1 else ""))
    # 17: the longest useful pattern, a star around each letter of `opencode`; it also bounds fnmatch
    if not re.search(r"[*?]", glob) or len(glob) > 17:
        return ""
    return "<harness>" if any(fnmatch.fnmatchcase(h, glob) for h in GUARDED_HARNESSES) else ""


def _unbind_scan(text, named):
    """One forward pass over the words of `text` (0054 contract 1, steps 3 to 5). `named`: the command names `sdlc` or a
    guarded harness somewhere, which an unreadable command word with an unreadable harness needs."""
    state = ""  # "", "sdlc" or "dynamic" (a command word), "unbind-sdlc" or "unbind-dynamic" (the harness is next)
    target = False  # the next word is a redirect's target
    for w in UNBIND_WORD_RE.findall(text):
        if w == "\n":  # after `sdlc` a newline is a space, as in ENGINE_RES; after `$x` it ends the match
            state = "" if state == "dynamic" else state
            continue
        if w[0] in ";&|<>":
            target = "<" in w or ">" in w
            state = state if re.match(r"&?[<>]", w) and state != "dynamic" else ""
            continue
        is_target, target = target, False
        if UNBIND_SDLC_RE.search(w):
            state = "sdlc"
            continue
        if is_target or state.startswith("unbind") and w.isdigit():  # a target, or a descriptor number
            continue
        if state.startswith("unbind"):
            found = _unbind_name(w)
            if found and (state == "unbind-sdlc" or found != "<harness>" or named):
                return found
        if w == "unbind" and state in ("sdlc", "dynamic"):
            state = "unbind-" + state
        elif state not in ("sdlc", "dynamic") or not (w.startswith("-") or w.isdigit()):
            state = "dynamic" if UNREADABLE_WORD_RE.search(w) else ""
    return ""


def _unbinds(cmd, plain):
    """`codex`, `opencode` or `<harness>` (it can't be read) when the command unbinds a guarded harness, else "" (0054
    contract 1). `plain` is `cmd` without quotes and backslashes, so nested `bash -c '…'` text shows, and so does a
    mention in a message or a search. Linear: at most four readings, each one pass."""
    if "unbind" not in plain and "\\\n" not in cmd:
        return ""
    texts = [plain]
    if "\\\n" in cmd:  # joined too, never instead: `echo a\\⏎sdlc …` joins nothing in the shell
        texts.append(re.sub(r"\\\n|[\\'\"]", "", cmd))
    for text in texts:
        named = re.search(r"sdlc|codex|opencode", text)  # before a substitution's own words are dropped
        for reading in dict.fromkeys((text, INNER_SUBST_RE.sub("$", text))):
            found = _unbind_scan(reading, named) if "unbind" in reading else ""
            if found:
                return found
    return ""


def _unbind_refusal(harness):
    """G-GATE-07 for `_unbinds`'s answer (0054 contract 2), with the command of the engine judging this call, never one
    read from the repository, `PATH` or the agent's text."""
    known = harness in GUARDED_HARNESSES
    shown = harness if known else f"'{harness}'"  # quoted: pasted as it is, unbind refuses it as unknown
    run = f"sdlc unbind {shown}"
    try:
        import sys

        from .. import engine_record, engine_roots  # here only, to word a refusal: no allowed call pays for it

        if sys.executable:
            engine = engine_record.Engine(sys.executable, engine_roots.engine_dir(), "")
            run = engine_record.engine_command("unbind", harness, engine=engine)
    except Exception:  # noqa: BLE001 - the refusal stands without the exact command
        pass
    return _block(
        "G-GATE-07",
        f"`sdlc unbind {harness}` removes the files that make {GUARDED_HARNESSES.get(harness, 'that harness')} call "
        "these guards, so later sessions there would run unguarded; it is human-only."
        + ("" if known else " The harness name can't be read here, so it counts as codex or opencode."),
        ("" if known else "for claude or gemini, write the name out. Otherwise ")
        + "ask the human. If they want it, they run this in their own terminal, in the repository to unbind: "
        f"{run}. If the command only mentions it, leave out `sdlc` or the harness name, or write the text with the "
        "Edit/Write tool.",
    )
```

In `_human_only`, before `if human_only and copy:`:

```python
    unbound = _unbinds(cmd, plain)
    if unbound:
        return _unbind_refusal(unbound)
```

`Engine(…, "")` skips `engine_record.running()`, which would load `cli` and look the version up for nothing.

### Cases (S1, S2)
The full list, for `tests/test_human_only_0054.py`. `REFUSED` and `MENTIONS` pair the answer of `_unbinds` with the
command. `EARLIER` pairs an `ENGINE_RES` index with a command it already refuses.

```python
REFUSED = (
    ("codex", "sdlc unbind codex"), ("opencode", "sdlc unbind opencode"),
    # a path, options, quotes, a line continuation
    ("codex", "/opt/x/bin/sdlc -x unbind codex"), ("opencode", "/p/bin/sdlc -x unbind opencode"),
    ("codex", "\"sdl\\c\" 'unbind' \"codex\""), ("codex", "$'sdlc' unbind codex"),
    ("codex", "python3 bin/sdlc unbind codex"), ("codex", "uvx --from zouj-ai-sdlc sdlc unbind codex"),
    ("codex", "sdlc unbind \\\n  codex"), ("codex", "sdlc unbi\\\nnd co\\\ndex"), ("codex", "$s \\\n unbind codex"),
    ("codex", "echo a\\\\\nsdlc unbind codex"),
    # any position in the line, nested or piped
    ("codex", "cd /other && sdlc unbind codex"), ("codex", "sudo -u me sdlc unbind codex"),
    ("codex", "sdlc unbind claude && sdlc unbind codex"), ("codex", "(sdlc unbind codex)"),
    ("codex", "if $s unbind codex; then :; fi"), ("codex", "bash -c 'sdlc unbind codex'"),
    ("codex", "echo 'sdlc unbind codex' | sh"), ("codex", "bash <<<'sdlc unbind codex'"),
    ("codex", "bash <<'E'\nsdlc unbind codex\nE"), ("codex", "echo `sdlc unbind codex`"),
    ("codex", "echo $(sdlc unbind codex)"), ("codex", "c='sdlc unbind codex'; $c"),
    # a command word the guard can't read
    ("codex", "$s unbind codex"), ("codex", "${s}lc unbind codex"), ("opencode", "$s --x unbind opencode"),
    ("codex", "$(which sdlc) unbind codex"), ("codex", "\"$(command -v sdlc)\" unbind codex"),
    ("codex", "$(which sdlc | head -1) unbind codex"), ("codex", "`which sdlc` unbind codex"),
    ("codex", "$(f $(g)) unbind codex"), ("codex", "bin/sdl? unbind codex"), ("codex", "{sdlc,} unbind codex"),
    # a harness name the guard can't read
    ("<harness>", "s=sdlc; h=codex; $s unbind $h"), ("<harness>", "sdlc unbind $h"), ("<harness>", "sdlc unbind ${h}"),
    ("<harness>", "sdlc unbind \"$(echo codex)\""), ("<harness>", "sdlc unbind $'codex'"),
    ("<harness>", "sdlc unbind {codex,}"), ("<harness>", "sdlc unbind {claude,gemini}"),
    ("<harness>", "sdlc unbind [c]odex"), ("<harness>", "sdlc unbind co*"), ("<harness>", "sdlc unbind ???ex"),
    ("<harness>", "sdlc unbind o?encode"), ("<harness>", "sdlc unbind @(codex|x)"),
    ("<harness>", "$(which sdlc | head -1) unbind $h"), ("<harness>", "$(cat p) unbind $(echo codex)"),
    # redirects
    ("codex", "sdlc unbind 2>/dev/null codex"), ("codex", "sdlc unbind >/dev/null 2>&1 codex"),
    ("codex", "sdlc unbind &>/dev/null codex"), ("codex", "sdlc unbind>/dev/null codex"),
    ("codex", "sdlc unbind < /dev/null codex"), ("codex", "sdlc unbind >| f codex"), ("codex", "sdlc unbind <&- codex"),
    ("codex", "sdlc 2>/dev/null unbind codex"), ("codex", "$s unbind 2>/dev/null codex"),
    ("<harness>", "sdlc unbind {fd}>/dev/null codex"),
    ("codex", "sdlc unbind codex --dry-run"),
)
MENTIONS = (  # false positives, by the contract: refused, and named in the rule text
    ("codex", "grep -rn \"sdlc unbind codex\" docs"), ("codex", "git commit -m \"docs: `sdlc unbind codex` is refused\""),
    ("codex", "cat > n.md <<'E'\nrun sdlc unbind codex\nE"),
    ("<harness>", "grep -n \"sdlc unbind\" $f"), ("<harness>", "grep -n \"sdlc unbind\" *"),
    ("codex", "grep -n \"sdlc unbind\" codex.md"), ("codex", "sdlc unbind\ncodex exec hi"),
    ("codex", "git commit -m \"sdlc unbind <harness>: codex is refused\""),
    ("codex", "git commit -m \"[0054] unbind codex is refused\""), ("codex", "git commit -m \"x\n\n* unbind codex\""),
    ("codex", "echo $x unbind codex"),
)
EARLIER = (
    (3, "sdlc $x codex"), (5, "alias u='sdlc unbind'; u codex"), (6, "echo codex | xargs sdlc unbind"),
    (4, "f() { sdlc unbind; }; f"), (9, "python3 -m sdlc_engine.cli unbind codex"),
)
ALLOWED = (
    "sdlc unbind claude", "sdlc unbind gemini", "sdlc unbind", "sdlc unbind; codex exec hi", "sdlc unbind | grep codex",
    "sdlc unbind > codex", "sdlc unbind --help", "sdlc unbind --x codex", "sdlc unbind -- codex", "sdlc unbind g*",
    "sdlc unbind claude codex", "sdlc help", "sdlc why G-GATE-07", "sdlc bind codex", "sdlc bind opencode --dry-run",
    "grep -rn unbind .", "grep -rn \"sdlc unbind\" docs", "grep -rn \"sdlc unbind\" docs/*.md *.md",
    "git commit -m \"unbind codex is refused\"", "git commit -m \"docs: \\`unbind codex\\` is refused\"",
    "git commit -m \"docs: sdlc unbind claude and gemini stay\"", "git commit -m \"sdlc bind/unbind codex\"",
    "git commit -m \"$(cat <<'EOF'\nunbind codex is human-only (0054)\nEOF\n)\"",
    "git commit -m \"$(cat <<'EOF'\ndocs: x (0054)\n\nunbind codex is human-only\nEOF\n)\"",
    "cat > notes.txt <<'E'\nusage: sdlc unbind <claude|codex|gemini|opencode>\nE",
    "tmux unbind $key", "$TMUX_BIN unbind $key", "$x unbind-key codex", "sdlc status && echo unbind codex",
)
GAPS = (  # "Left open by 0054": they pass; a later change that closes one moves it to REFUSED
    "sdlc {unbind,} codex", "sdlc unbin? codex", "parallel sdlc unbind ::: codex", "echo codex | xargs $s unbind",
    "$s unbind $h", "$s 2>/dev/null unbind codex", "x=unbind; $s $x codex", "$s ${x:-unbind} codex",
    "$(f \"$(g)\" y) unbind codex", "sdlc unbind < <(echo x) codex", "sh ./script-that-unbinds.sh",
)
HOSTILE = (  # repeated up to the 65,536-byte cap, after `unbind sdlc unbind `
    "-/sdlc ", "sdlc unbind ", "unbind ", "$(", "$(a ", "` ", "*", "sdlc unbind *a", "<", "< ", "&", "1", "sdlc", "sdlc)",
    "\\\n", "-", "\t", "<\t\t\t\t", "a?", "$x ",
)
```

## Steps
- [x] **S1**: Add the recogniser `_unbinds`, called by nothing yet
  - Files: `tests/test_human_only_0054.py` (create: the case lists above, class `Recogniser`),
    `lib/sdlc_engine/guards/human_only.py` (modify: the constants, `_unbind_name`, `_unbind_scan`, `_unbinds`),
    `lib/sdlc_engine/guards/__init__.py` (modify: re-export the ten new names after `UNINSTALL_RE`),
    `tests/fixtures/guards-v0.4.3.json`, `tests/fixtures/guards-layout.json` (modify: the same ten names)
  - Test first: `tests/test_human_only_0054.py::Recogniser`, red with `AttributeError: … no attribute '_unbinds'`:
    - `test_refused`, `test_mentions` (each exact answer), `test_allowed`, `test_gaps` (each `""`), `test_earlier`
      (`_engine_hits` holds the index). `plain` is built as `tests/test_human_only_0052.py`'s `plain_of` does.
    - `test_corpus_untouched`: `""` for every command in `tests/fixtures/guard-corpus.json`.
    - `test_bounded_at_the_cap`: each `HOSTILE` shape at 65,536 bytes takes under 2 s of `time.process_time()`, as
      `test_human_only_0053.py::test_scan_is_bounded` does: CPU time, not wall time, and about 60 times the
      33 ms the prototype needed at most, so load can't fail it while a quadratic pass over 10,000 words does.
  - Green: `python3 -m unittest discover -s tests -p "test_human_only_005*.py"` and the same with
    `test_guards_package.py`
  - Covers: AC-2, AC-3

- [x] **S2**: Refuse the command in `_human_only`, in every repository and under the three harnesses
  - Files: `tests/test_human_only_0054.py` (modify: classes `Decisions`, `Routes`, `Human`),
    `lib/sdlc_engine/guards/human_only.py` (modify: `_unbind_refusal` without its `try` block, the call in
    `_human_only`, whose docstring names 0054), `guards/__init__.py`, both fixtures (modify: `_unbind_refusal`, and
    `_human_only`'s new `sha256`)
  - Test first, red because each command is allowed today:
    - `Decisions::test_refused_everywhere`: `guards.check_bash` on every `REFUSED` and `MENTIONS` command, in a repo with
      `.aiops/`, one without and no repo (`test_human_only_0053.py`'s `where()`): starts with `BLOCKED [G-GATE-07]` and
      holds `removes the files that make`.
    - `Routes::test_three_harnesses`: a `PlacedEngine` repo really bound to `codex` and `opencode`, no agent marker in
      the environment. For each harness, `sdlc unbind codex` and `sdlc unbind opencode` go through its real entry:
      `hooks/engine.sh pre-bash` for Claude Code, the `PreToolUse` command read from the bound `.codex/hooks.json` for
      Codex, `.opencode/sdlc-hook.sh tool` with the engine arguments the bound plugin holds for OpenCode. Each exits 2
      with the same `G-GATE-07` text. A snapshot of every file (as `test_bind_engine.py::Case.snapshot`) is unchanged.
    - `Routes::test_other_directories`: the same through `hooks/engine.sh` and the two adapters' `main` (subprocess, as
      `test_engine_location.py::InProject.run_hook`) with the working directory in a repo without `.aiops/` and in no
      repo, and from the bound repo with `cd <other> &&` first. An adapter may refuse a directory for a reason of its
      own (OpenCode, a `workdir` outside an initialized repo); there the test asserts exit 2 only.
  - Green before and after (regression pins, not proof): `Decisions::test_allowed_as_before` (no `G-GATE-07` for
    `ALLOWED` and `GAPS`), `Decisions::test_earlier_refusals_stay` (each `EARLIER` command still `G-GATE-07`),
    `Routes::test_claude_and_gemini_pass` (exit 0 through the three entries), `Human::test_unbinds_all_four`
    (`run_sdlc("unbind", h)` with no marker removes each of the four bindings, and the launchers are gone)
  - Green: the two commands of S1, then `test_conformance.py`, `test_core_parity.py`, `test_bind_engine.py`
  - Covers: AC-1, AC-2, AC-3

- [x] **S3**: Print the exact command of the engine that judged the call
  - Files: `tests/test_human_only_0054.py` (modify: class `Message`), `lib/sdlc_engine/guards/human_only.py` (modify: the
    `try` block), `tests/fixtures/guards-v0.4.3.json` (modify: `_unbind_refusal`'s `sha256`),
    `lib/sdlc_engine/engine_record.py:3` and `lib/sdlc_engine/engine_roots.py:18` (modify: "a hook never imports this
    module" and "no hook loads engine_record" become "a hook imports it only to word a refusal")
  - Test first, red because S2 prints `sdlc unbind codex`:
    - `Message::test_text`: the whole text for `codex` and `opencode`, equal to spec Contract 2, with
      `<python> -I <checkout>/bin/sdlc unbind <name>`.
    - `Message::test_unreadable_name`: ends in `unbind '<harness>'`, says the name can't be read and to write out
      `claude` or `gemini`. Pasted as printed, the command exits 1 and changes nothing.
    - `Message::test_installed_without_bin`: `engine_dir` patched to a directory with no `bin/sdlc` beside it gives
      `-m sdlc_engine.cli unbind codex`.
    - `Message::test_printed_command_unbinds`: the words after the printed interpreter, given to `cli.main` in the
      bound repo with no marker, unbind it (so the procedure really works).
  - Also: `Message::test_fallback` (`engine_command` patched to raise, then `sys.executable` empty: still refused, with
    `sdlc unbind codex`) and `Message::test_loaded_only_to_refuse` (a `python3 -I` subprocess: after an allowed
    `check_bash`, `engine_record` isn't in `sys.modules`; after a refused one, it is)
  - Green: S2's commands, `test_engine_record.py`, `test_canonical.py`
  - Covers: AC-1

- [x] **S4**: Say it in the rule text
  - Files: `tests/test_human_only_0054.py` (modify: class `RuleText`), `lib/sdlc_engine/resources/defaults/rules:17`
    (modify: the title lists `uninstall, unbind codex, unbind opencode`),
    `lib/sdlc_engine/resources/defaults/rules.md` (modify: `## G-GATE-07`)
  - Test first: `RuleText::test_why`: `bin/sdlc why G-GATE-07` in a subprocess, whitespace folded, holds
    `sdlc unbind codex`, `sdlc unbind opencode`, `call the guards`, `unbind claude`, `a name the guard can't read`,
    `commit message`, `[0054] unbind codex`, `leave out`, `Edit/Write`; red because it doesn't name `unbind`
  - Text: the two commands and why; that `unbind claude` and `unbind gemini` pass; that a name the guard can't read is
    refused; the false positives (the full command in a search, a commit message or a heredoc; `sdlc unbind` followed by
    an unreadable word, by `<harness>` and then a name, or by a line or file name starting with `codex` or `opencode`;
    `unbind codex` right after a word
    with `$`, a backquote, `*`, `?`, `[` or `{`, such as `[0054] unbind codex`); and the way out
  - `make plugin` must leave the tree unchanged: `defaults/` isn't in the generated root tree.
  - Green: `test_human_only_0054.py`, `test_rules.py`, `test_engine_protection.py`, `test_plugin_tree.py`
  - Covers: AC-4

- [x] **S5**: Correct the documentation
  - Files: `tests/test_docs.py` (modify: class `Docs0054`), `docs/architecture.md`, `README.md`, `CHANGELOG.md` (modify)
  - Test first: `Docs0054`, red on every phrase:
    - `test_threat_rows`: the rows "The agent turns Codex's guards off (0039)" and "The agent turns OpenCode's guards off
      (0040)" name `sdlc unbind codex` and `sdlc unbind opencode`, `G-GATE-07`, 0054 and, as the residual, a script the
      agent writes.
    - `test_command_lists`: the "Gates dormant by default" entry and the row "The agent runs a human-only engine command"
      name both commands.
    - `test_module_map`: `engine_record.py`'s row says `only to word a refusal`, no longer `never by a hook`.
    - `test_left_open_by_0054`: the "At a glance" row and the entry, which names a script or an interpreter,
      `write_stdin`, `sdlc unbin? codex`, `parallel sdlc unbind ::: codex`, `$s 2>/dev/null unbind codex`,
      `$s $x codex`, `$s unbind $h`, ANSI-C, the false positives, `unbind claude` with F5, that an engine without this
      change doesn't refuse, and that no live Codex or OpenCode session was run.
    - `test_readme`: the Codex "Yours to change" bullet (`README.md:225`) says both commands are refused under every
      harness and that a script the agent writes can still run them; the OpenCode one says its `unbind` is refused.
    - `test_changelog`: Unreleased names 0054, `G-GATE-07` and both commands; says that 0039's "its `unbind codex` is
      refused" held only under an agent marker, which Codex doesn't set; and tells Codex users to upgrade the engine and
      run `sdlc repair`. The 0.7.x entry itself is unchanged.
  - Green: `test_docs.py`, `test_cli.py`, `test_canonical.py`, `test_projections.py`
  - Covers: AC-4

- [x] **S6**: Verify the whole
  - Files: none, or `tests/test_human_only_0054.py` (modify) for a case the run turns up
  - Check: `make check`. On this machine 18 failures in `test_packaging.PackageBuild` and
    `test_smoke_install.SmokeScript` are the baseline and pass in CI; any other failure, or a different count, stops the
    step. Then `make plugin && git status --short` (no change) and `make validate`.
  - Check: cold start against main, back to back: `git worktree add --detach <scratchpad>/main main`, then
    `python3 scripts/cold-start.py` and the same with `--lib <scratchpad>/main/lib`. Expected: within noise (2 ms) for
    all three imports.
  - Record in the pull request: the results, and what no test proves. Every route is proven up to the launcher's exit
    status and text. That a live Codex or OpenCode sends the call to the launcher and honours exit 2 is their documented
    behavior, not run here, and neither was the original gap. By hand, by the human, before the release (not before the
    merge): in a throwaway repo bound to this branch's engine, installed outside the project, with its hooks reviewed in `/hooks`, ask Codex to
    run `sdlc unbind codex` and check that it is refused and `.codex/sdlc-hook.sh` is still there.
  - Covers: AC-1, AC-2, AC-3, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An ordinary command is refused in every repo (a search, a commit message) | Medium: text matching can't tell a mention from a run | Low: one refused call, and the message gives the way out | `ALLOWED` and `MENTIONS` pin both sides; the rule text names each kind (S4); `G-GATE-07` lines in the audit log |
| A form gets through | Medium: static parsing is never complete, and under Codex nothing is behind it | Medium: later sessions there run unguarded until someone notices; CI's approval audit still holds | `REFUSED` covers R-3; `GAPS` pins what is known and the docs name it; `run_unbind`'s marker check stays as the second layer under Claude Code and OpenCode |
| The check fails or is slow, and blocks every shell command | Low | High | A pure function, one pass per reading, tested at the cap; no file, process or import on an allowed call; the 10 s watchdog stays over it |
| The printed command is wrong or points at planted code | Low | Medium: the human pastes it | Built from the running engine only, already refused inside the project (`G-FAIL-07`); `test_printed_command_unbinds` runs it; nothing from the agent's command is printed |
| An existing refusal gets weaker | Low | High | The new check only adds a return before two others that refuse as well; `EARLIER`, the 0052 and 0053 suites and the 911-decision corpus replay |
| Users believe they are covered before they upgrade | Medium | Medium | The changelog says to upgrade and run `sdlc repair` (S5) |
| F5 binds Claude Code's hooks and forgets `unbind claude` | Medium | High then | `GUARDED_HARNESSES` is the one place to extend, its comment names F5, and "Left open by 0054" does too |

## Rollback
`git revert -m 1 <merge commit>`, then a patch release; each machine gets it by upgrading the engine and running
`sdlc repair`. No file format, setting, ledger or recorded state changes, so an older or newer engine works on the same
repositories. Nothing needs undoing in a repository. Until the revert reaches a user, a wrongly refused command can be
run by the human in their own terminal, which the guards never see.

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_human_only_0054.py::Routes::test_three_harnesses` | integration | Both commands are refused through each harness's real entry, with no agent marker, and no file changes |
| AC-1 | `tests/test_human_only_0054.py::Decisions::test_refused_everywhere` | unit | The refusal holds with `.aiops/`, without it and outside any repo |
| AC-1 | `tests/test_human_only_0054.py::Routes::test_other_directories` | integration | The same from another directory, or with a `cd` first |
| AC-1 | `tests/test_human_only_0054.py::Message::test_text`, `test_unreadable_name`, `test_installed_without_bin`, `test_fallback` | unit | The reason and the exact command; the refusal stands when the command can't be built |
| AC-1 | `tests/test_human_only_0054.py::Message::test_printed_command_unbinds` | integration | The printed command does what it says for the human |
| AC-2 | `tests/test_human_only_0054.py::Recogniser::test_refused`, `test_earlier` | unit | Every form of R-3 is recognised, or refused by an existing pattern |
| AC-2 | `tests/test_human_only_0054.py::Recogniser::test_gaps` | unit | The documented gaps are exactly the ones the docs name |
| AC-2 | `tests/test_human_only_0054.py::Recogniser::test_bounded_at_the_cap` | unit | Hostile input can't stall the guard |
| AC-3 | `tests/test_human_only_0054.py::Human::test_unbinds_all_four` | integration | The human's own unbind works for the four harnesses |
| AC-3 | `tests/test_human_only_0054.py::Decisions::test_allowed_as_before`, `Routes::test_claude_and_gemini_pass` | unit, integration | `claude`, `gemini`, the usage, the help and searches pass |
| AC-3 | `tests/test_human_only_0054.py::Recogniser::test_mentions`, `test_corpus_untouched` | unit | The false positives are the listed ones, and no recorded decision changes |
| AC-4 | `tests/test_human_only_0054.py::RuleText::test_why` | integration | `sdlc why G-GATE-07` names the commands, the reason, the false positives and the way out |
| AC-4 | `tests/test_docs.py::Docs0054` | unit | The threat model, the README and the changelog say what is refused and what stays open |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-30 | S1 | `_unbind_scan` keeps two variables (the command word, and the `unbind` just read) instead of the sketch's one `state`. A redirect target that reads as `sdlc` no longer ends the match (`sdlc unbind > sdlc codex`), and a harness word is judged as a harness before it is read as `sdlc` (`sdlc unbind $sdlc`). | Every listed case passed with the sketch, but these forms got through, against contract 1 steps 3 and 5. Seven forms were red first. | S1's commit |
| 2026-12-30 | S1 | An unreadable word right after a redirect operator also starts a command, as the sketch already did for `sdlc`: `cat <($s unbind codex)`, `bash <<<"$s unbind codex"`. Side effect: `$s > $f unbind codex` and the mention `echo > $f unbind codex` are refused. The listed gap `$s 2>/dev/null unbind codex` still passes. | The same forms of `approve` are refused today (R-3: "reaches as far as"). | S1's commit |
| 2026-12-30 | S1 | Ten cases added to `REFUSED` for the two rows above; `test_corpus_untouched` skips the corpus entries that hold raw text and no command. | They pin the fixes; the 11 raw entries have no `payload`. | S1's commit |
| 2026-12-30 | S3 | `Message::test_printed_command_unbinds` pastes the printed command into `sh` in the bound repo, instead of giving its words to `cli.main`; `test_unreadable_name` does the same. | It proves the whole printed line, interpreter and quoting included. | S3's commit |
| 2026-12-30 | S3 | Added `Message::test_only_the_running_engine_is_named` (a planted `bin/sdlc`, `PATH`, `ZOUJ_SDLC_LIB`, `CLAUDE_PLUGIN_ROOT` and the agent's own paths change nothing), and `Routes` now also checks the exact command through each harness. | Spec flag 3 had no test of its own. | S3's commit |
| 2026-12-30 | S3 | Found, not changed: `engine_command` prints `<dir>/bin/sdlc` when that file exists beside the engine's directory. For an engine in a bare directory (`pip install --target ~/x/lib`, no plugin manifest beside it), the guards let the agent create `~/x/bin/sdlc`, and the message then names it. A checkout's `bin/sdlc` is protected. | `engine_command` is 0053's and serves every refusal, contract 2 asks for it, and the plan doesn't change it. Spec flag 3's mitigation doesn't hold there; for the human to decide. | S3's commit |
| 2026-12-30 | S5 | "Left open by 0054" writes the glob form as `sdlc ?nbind codex`, not `sdlc unbin? codex`. | `test_cli.py::Docs::test_documented_commands_exist` reads `sdlc unbin` in the docs as a command that doesn't exist. The gap is the same, and both are pinned. | S5's commit |
| 2026-12-30 | S5 | ANSI-C escapes are described as a gap only when the command word and `unbind` are both unreadable. | Spec flag 1 lists them "in `sdlc` or `unbind`"; run, `$'\x73dlc' unbind codex` and `sdlc $'\x75nbind' codex` are refused. | S5's commit |
| 2026-12-30 | Review round 1 | `_unbind_scan` and `_unbinds` also recognise a name after an empty here-string or heredoc delimiter (`sdlc unbind <<<"" codex`), a `~` as the name, `$s unbind${IFS}codex`, and `xargs` before a line continuation; a bare number is skipped only as a redirect's descriptor, so `sdlc 0054 unbind codex` in a message passes. | The reviewers' findings, each run against the guard first: contract 1 steps 3 to 5 and R-3 ask for them. 11 cases were red first. | the fix commit |
| 2026-12-30 | Review round 1 | `GAPS` and "Left open by 0054" name the other forms the reviewers found (the name apart from the command, the command in one word, `sdlc` under another name, a redirect target with an operator), sessions no hook watches, and Gemini CLI; README and changelog say "wherever their hooks run", not "in every repo". | Same class as spec flag 1's list, which the human accepted; most of them pass where the same form of `approve` is refused. | the fix commit |
| 2026-12-30 | Review round 2 | Only an *empty* here-string or heredoc delimiter is read specially, by an extra reading with a filled-in word (`EMPTY_HERE_RE`), instead of judging every here-string's word; a `{fd}` right before a redirect is skipped like a number (`UNBIND_FD_RE`). | Round 1's version let `sdlc <<<unbind unbind codex` through and refused `grep -c "sdlc unbind" <<<"$out"`; `sdlc {fd}>/dev/null unbind codex` had passed since S1. | the round 2 fix commit |
| 2026-12-30 | S5 | "Left open by 0054" also names a quoted redirect target with a space, `sdlc -C /x unbind codex` (passes, but `sdlc` rejects an option before its command, so nothing is unbound), the planted `bin/sdlc` of the S3 row, and the plain `sdlc` fallback on the human's `PATH`. Six forms are added to `GAPS` in `tests/test_human_only_0054.py`, which the step doesn't list. | Found after the plan; the added forms pin what the entry says. They passed before and after. | S5's commit |
