---
id: 0055
title: Refuse the hidden forms of the human-only commands
status: Approved
spec: ./spec.md
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T12:53:31Z
approved-via: prompt
approved-sha256: 799136dda95a2750e4fe18e78494a34eee8f5b314d8da2602f56f6c7b94f778c
---

# Plan: Refuse the hidden forms of the human-only commands

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**Two small code changes.** 0054's recogniser gains one answer (`guards/human_only.py`: `_unbind_scan`:496,
`_unbinds`:535, `_human_only`:596), and `engine_command` (`engine_record.py:383`) stops printing `bin/sdlc`.
`guards/bash.py`, `core/`, the adapters, `ENGINE_RES` and `HUMAN_SUBS` don't change.

**Order, riskiest first.** S1 is the recogniser and its wiring: a wrong reading opens a gate or blocks ordinary commands.
S2 is the printed command. S3 is the rule text and the documentation, S4 the verification.

**Reused.** The generic refusal and 0054's `_unbind_refusal`, both unchanged; `USER_SITE_ENTRY` (`engine_record.py:380`);
in tests, `Placed`, `Routes`'s helpers, `plain_of` and `HOSTILE` of `tests/test_human_only_0054.py`.

**How the work is written.** Source, tests, docs and scripts change with the Edit and Write tools. Text naming the
commands never goes into a heredoc, and a commit message says "hidden forms".

**What the review of the spec and its prototype found** (2026-12-30):
1. *Three tests the spec's list misses* pin the printed text and fail with contract 3, in
   `tests/test_projection_integration.py`: `test_agent_binds_codex_not_claude` (line 217),
   `test_agent_run_leaves_opencode_files_to_the_human` (701) and `test_agent_run_leaves_codex_dir_to_the_human` (841).
   They look for `sdlc bind codex`, which the new line doesn't hold. S2 changes them.
2. *A redirect whose quoted target holds a space or an operator* still hides the subcommand: `sdlc >"a b" approve …`.
   0054 documents it for `unbind`; the spec's flag 1 and R-9 don't name it for the five, though AC-1 says "behind a
   redirect". Contract 1 can't read it. Pinned as a gap and documented (stress test, 1).
3. *Two rows of the prototype's own table were wrong, not the spec:* ``the `sdlc` hook`` in a message and
   `$s 2>/dev/null approve …` are refused today already, by `ENGINE_RES`. They are in `STILL_REFUSED` below.
4. *The prototype has a fifth new pattern*, `HIDDEN_RE`. The sketch does without it, so the new names are the spec's four.

**Stress test** (answered by the human, 2026-12-30):
1. *A hidden form still gets through:* `sdlc >"a b" approve …` **stays open, pinned as a gap and documented**, as 0054
   did for `unbind`. A script the agent writes is as easy, and closing it means reopening the spec.
2. *Rollback:* a wrong refusal here hits every repository, and there is no switch; the fix is a patch release that Codex
   and OpenCode users only get by upgrading and running `sdlc repair`. **Accepted.** A switch the agent could reach would
   be a way round the check, and the human's own terminal never sees the guard.
3. *Test gap:* no live Codex session is run before the merge, and real uv, pipx and system installs aren't tested for the
   printed command. **Accepted for the merge**; the human checks Codex, uv and pipx by hand before the release, with
   0054's check. A system install stays untested.

### Code sketch
**Not executed as written.** It is the spec's prototype without `HIDDEN_RE`; the installed 0.7.4 guard refused the script
that would have run it from this file (`G-GATE-07`, on the script's text). S1's first run is its proof, so a case that
disagrees with a list there is a finding, not a typo. **The prototype was run** on 2026-12-30, in memory:
- `FORMS` × `SUBS`, `UNBIND`, `UNBIND_STAYS`, `MENTIONS`, `STILL_REFUSED` and `ALLOWED`: as listed (91 of the 115 pass today);
- 0054's tests, its lists, the corpus and 1,000,000 random texts (79,292 refused today): no answer changed;
- the hostile shapes at the cap: 89 ms of CPU at most;
- the printed line of a checkout, a planted `--target`, a virtualenv and `--user`, from `/`: each printed the version;
- the existing tests with the new `engine_command`: the ones S2 names failed, and no others that can run in one process;
  S4's full suite covers the rest.

**Checked by reading only:** `SPLIT`, and in `GAPS` the forms `?pprove`, the three redirects, `$'…'`, `{sdlc,…}`,
`${IFS}` and the script.

S1, in `guards/human_only.py`. The constants go after `INNER_SUBST_RE`; the two functions replace today's.

```python
# 0055: the hidden forms of the five human-only subcommands, read by 0054's recogniser
HUMAN_FORM = "human-only"  # `_unbinds`'s answer for one of them; never a harness name
HUMAN_SUB_RE = re.compile(rf"\b{HUMAN_SUBS}\b")
ARRAY_FD_RE = re.compile(r"\{\w+\[.*\]\}")  # `{a[0]}>f`: an array element as the redirect's descriptor
# a here-string or heredoc word made only of quotes and backslashes: empty once the shell reads it
EMPTY_WORD_RE = re.compile(r"""(<<[<-]?[ \t]*)[\\'"]+(?=[\s;&|<>)]|$)""")


def _unbind_scan(text, named):
    """One forward pass over the words of `text` (0054 contract 1, steps 3 to 5, and review round 1). `named`: the
    command names `sdlc` or a guarded harness somewhere, which an unreadable command word with an unreadable harness
    needs. HUMAN_FORM for one of the five subcommands after `sdlc` itself, when no harness is found (0055)."""
    word = ""  # the command word, `unbind` may be next: "sdlc", "dash" after its lone `-`, or "dynamic" (unreadable)
    unbind = ""  # the command word of the `unbind` just read, the harness is next
    human = ""  # `sdlc` and one of the five were read; the scan goes on, as an unbind has its own message
    target = False  # the next word is a redirect's target
    for m in UNBIND_WORD_RE.finditer(text):
        w = m.group()
        if w == "\n":  # after `sdlc` a newline is a space, as in ENGINE_RES; after `$x` it ends the match
            word = "" if word == "dynamic" else word
            continue
        if w[0] in ";&|<>":
            target = "<" in w or ">" in w
            if not re.match(r"&?[<>]", w):
                word = unbind = ""
            elif word == "dynamic":
                word = ""
            continue
        kind = "sdlc" if UNBIND_SDLC_RE.search(w) else "dynamic" if UNREADABLE_WORD_RE.search(w) else ""
        if target:  # skipped, but `<(sdlc …)`, `<($s …)` and `<<<'sdlc …'` also start a command here
            word, target = word or kind, False
            continue
        if text[m.end() : m.end() + 1] in ("<", ">") and (
            UNBIND_FD_RE.fullmatch(w) or not unbind and ARRAY_FD_RE.fullmatch(w)
        ):  # after `unbind`, `{a[0]}` stays a name the guard can't read
            continue
        if word == "sdlc" and HUMAN_SUB_RE.match(w):
            human = HUMAN_FORM
        if unbind:
            found = _unbind_name(w)
            if found and (unbind == "sdlc" or found != "<harness>" or named):
                return found
            unbind = ""
        if w == "unbind" and word:
            word, unbind = "", word
        elif named and word and re.match(r"unbind\$[\w{(]", w):  # `unbind${IFS}codex`
            return "<harness>"
        elif w == "-" and word == "sdlc":  # `sdlc - close the gap` is prose; `sdlc - unbind codex` stays refused
            word = "dash"
        elif kind == "sdlc" or not word or not w.startswith("-"):
            word = kind
    return human


def _unbinds(cmd, plain):
    """`codex`, `opencode` or `<harness>` (it can't be read) when the command unbinds a guarded harness (0054 contract 1),
    HUMAN_FORM when it only hides one of the five human-only subcommands behind `sdlc` (0055 contract 1), else "".
    `plain` is `cmd` without quotes and backslashes, so nested `bash -c '…'` text shows, and so does a mention in a
    message or a search. Linear: at most eight readings, each one pass."""
    joined = cmd.replace("\\\n", "")
    if joined == cmd and "unbind" not in plain and not HUMAN_SUB_RE.search(plain):
        return ""
    texts, human = [plain], ""
    filled = EMPTY_HERE_RE.sub(r"\1_", cmd)
    if filled != cmd:
        texts.append(re.sub(r"[\\'\"]", "", filled))
    if joined != cmd:  # joined too, never instead: `echo a\\⏎sdlc …` joins nothing in the shell
        texts.append(re.sub(r"\\\n|[\\'\"]", "", filled))
        if any(  # `xargs \⏎ sdlc`: ENGINE_RES[6] reads one line of `plain`
            re.search(r"\bsdlc\b", part.partition("xargs")[2]) for part in re.split(r"[;&|\n]", texts[-1])
        ):
            if "unbind" in texts[-1]:
                return "<harness>"
            human = HUMAN_FORM if HUMAN_SUB_RE.search(texts[-1]) else ""
    # 0055: an empty word in any spelling, once joined; added, as widening EMPTY_HERE_RE itself lost refusals
    texts.append(re.sub(r"[\\'\"]", "", EMPTY_WORD_RE.sub(r"\1_", joined)))
    for text in dict.fromkeys(texts):
        named = re.search(r"sdlc|codex|opencode", text)  # before a substitution's own words are dropped
        for reading in dict.fromkeys((text, INNER_SUBST_RE.sub("$", text))):
            found = _unbind_scan(reading, named) if "unbind" in reading or HUMAN_SUB_RE.search(reading) else ""
            if found and found != HUMAN_FORM:
                return found
            human = human or found
    return human
```

In `_human_only`, in place of 0054's three lines (its docstring gains "0055: and the hidden forms of the five"):

```python
    unbound = _unbinds(cmd, plain)
    if unbound == HUMAN_FORM:
        human_only, copy = True, False  # the generic message below; a copy lifted by 0052 lifts nothing here
    elif unbound:
        return _unbind_refusal(unbound)
```

S2, in `engine_record.py`:

```python
def engine_command(*args, engine=None):
    """The exact command the human runs in their own terminal: this engine's, not the plugin's (0053 contract 9). It
    names the interpreter and the engine's directory only, never a file beside it: in a directory of its own, the agent
    could have written `bin/sdlc` and any marker of a checkout (0055 contract 3)."""
    engine = engine or running()
    own = {os.path.realpath(p) for p in site.getsitepackages()}  # exactly where `-I -m` finds the module
    run = ["-m", "sdlc_engine.cli"] if os.path.realpath(engine.lib) in own else ["-c", USER_SITE_ENTRY, engine.lib]
    return " ".join(shlex.quote(a) for a in (engine.py, "-I", *run, *args))
```

### Cases (`tests/test_human_only_0055.py`)
`FORMS` × `SUBS` is the refusal matrix (115 commands, 91 of which pass today).

```python
SUBS = ("approve 0001 plan", "close 0001", "unlock 0001", "hook prompt", "legacy-approvals")
INTENT_FORMS = (  # the intent's five
    "echo `sdlc %s`", "bash <<<'sdlc %s'", "c='sdlc %s'; $c", "sdlc 2>/dev/null %s", "sd\\\nlc %s",
)
FORMS = INTENT_FORMS + (  # R-2: HUMAN_FORM, or refused today already
    "sdlc \\\n %s", "sdlc <<<'' %s", "sdlc {fd}>/dev/null %s", "sdlc {a[0]}>/dev/null %s",
    "echo %s | xargs \\\n sdlc", "sdlc <<< \\\n\"\" %s", "sdlc <<<\"\\\n\" %s", "bash -c 'sdlc <<<'\\'\\'' %s'",
    "$(which sdlc) 2>/dev/null %s", "`which sdlc` 2>/dev/null %s", "/p/bin/sdlc >&2 -x %s", "bash <<<' sdlc 2>&1 %s'",
    "sdlc %s", "(sdlc %s)", "cp lib/sdlc_engine/a lib/sdlc_engine/b && echo `sdlc %s`", "$'sdlc' 2>/dev/null %s",
    "echo a\\\\\nsdlc >f %s", "true && `sdlc &>/dev/null %s`",
)
SPLIT = ("sdlc appr\\\nove 0001 plan", "sdlc clo\\\nse 1", "sdlc un\\\nlock 1", "sdlc ho\\\nok prompt",
         "sdlc legacy-\\\napprovals")  # the continuation inside the subcommand
UNBIND = (  # R-4: `%s` is codex or opencode, which is also the answer
    "sdlc unbind <<< \\\n\"\" %s", "sdlc unbind <<<\"\\\n\" %s", "bash -c 'sdlc unbind <<<'\\'\\'' %s'",
    "sdlc {a[0]}>/dev/null unbind %s",
)
UNBIND_STAYS = (  # refused today with 0054's message, and still
    ("codex", "sdlc - unbind codex"), ("<harness>", "sdlc unbind {a[0]}>/dev/null claude"),
    ("codex", "echo `sdlc approve 0001 plan`; sdlc unbind codex"),
)
MENTIONS = (  # R-5: pass today, refused after, by the contract
    "grep -rn '`sdlc close`' docs", "git commit -m 'the `sdlc close` text'", "cat > n.md <<'E'\nrun `sdlc close 1`\nE",
    "git commit -m 'the CLI (sdlc) hook'", "which sdlc 2>/dev/null\nclose",
    "grep -rl approve docs | xargs \\\n grep -n sdlc",
)
STILL_REFUSED = (  # by ENGINE_RES, today and after
    "$x hook", "[0055] close the gap", "git commit -m 'fix `x` hook'", "grep -rn 'sdlc approve' docs",
    "grep -rn sdlc approve docs", "git commit -m 'sdlc close is human-only'", "git commit -m 'sdlc -- close it'",
    "git commit -m 'the `sdlc` hook'", "grep -rl approve docs | xargs grep -n sdlc", "sdlc $x 0001 plan",
    "$s 2>/dev/null approve 0001 plan",
)
ALLOWED = (  # today and after
    "git commit -m '[0055] close the gap'", "git commit -m \"$x hook\"", "git commit -m 'sdlc: [0055] close the gap'",
    "git commit -m 'fix(sdlc): close the gap'", "git commit -m 'sdlc hooks, `sdlc hooks`, sdlc closes, the sdlc prompt hook'",
    "git commit -m 'sdlc - close the gap'", "grep -rn 'sdlc.approve' docs", "grep -rn approve docs",
    "sdlc why G-GATE-07", "sdlc draft 0055 spec", "sdlc {a[0]}>/dev/null unbind claude",
    "sdlc unbind <<< \\\n\"\" claude", "echo x <<<\"$(sdlc status)\"", "bin/sdlc --version > v.txt; echo closed",
)
GAPS = (  # "Left open by 0055": they pass; a later change that closes one moves it to FORMS
    "sdlc appro?e 0001 plan", "sdlc ?pprove 0001 plan", "sdlc {approve,} 0001 plan", "sdlc ~", "$s appr\\\nove 0001 plan",
    "cat f | xargs \\\n sdlc", "sdlc >\"a b\" approve 0001 plan", "sdlc 2>'a;b' approve 0001 plan",
    "sdlc < <(echo x) approve 0001 plan", "$'sdlc' $'approve' 0001 plan", "{sdlc,approve,0001,plan}",
    "sdlc${IFS}approve${IFS}0001${IFS}plan", "${s:-sdlc } approve 0001 plan", "$(f \"$(g)\" y) approve 0001 plan",
    "hash -p /p/sdlc x; x approve 0001 plan", "SDLC approve 0001 plan", "sh ./script-that-approves.sh",
    "sdlc -C /x approve 0001 plan",  # harmless: `sdlc` knows no option there, and exits 1
)
HEADS = ("unbind sdlc unbind ", "approve sdlc ", "approve sdlc <<<", "approve \\\n{a[")
HOSTILE = t0054.HOSTILE + (  # repeated after each head, up to the 65,536-byte cap
    "sdlc approve ", "sdlc - ", "sdlc {a[", "{a[0]}>", "<<<\"", "<<\t\t\t", "<<<'\\", "]", "sdlc <x ", "`sdlc ",
)
TOKENS = (  # random texts, random.Random(55), 3 to 14 tokens each
    "sdlc", "sdlc", "unbind", "unbind", "codex", "claude", "approve", "$x", "`", "$(", ")", "'", "'", '"', '"', "\\",
    "\\\n", "\n", " ", " ", " ", " ", "<<<", "<<", "<", ">", "2>", ";", "|", "-", "-x", "{fd}>", "{a[0]}>", "{a[0]}",
    "~", "xargs ", "f",
)
```

## Steps
- [x] **S1**: Refuse the hidden forms, and the four leftover spellings of `unbind`, with 0054's recogniser
  - Files: `tests/test_human_only_0055.py` (create: the lists, classes `Recogniser`, `Decisions`, `Routes`),
    `tests/test_human_only_0054.py` (modify: `Routes`'s helpers, all but its three tests and `refused`, move to a
    `RouteCase(Placed)` that `Routes` extends; no assertion changes), `lib/sdlc_engine/guards/human_only.py` (modify: the
    sketch), `lib/sdlc_engine/guards/__init__.py` (modify: re-export the four new names after `INNER_SUBST_RE`),
    `tests/fixtures/guards-v0.4.3.json`, `tests/fixtures/guards-layout.json` (modify, below)
  - The new file imports the module (`import test_human_only_0054 as t0054`), not its classes, so unittest doesn't run
    0054's tests twice.
  - Test first: `tests/test_human_only_0055.py`, red with `no attribute 'HUMAN_FORM'` for the first class, and because the
    commands are allowed today for the others:
    - `Recogniser::test_unbind_spellings`, `test_unbind_stays` (the exact answers), `test_hidden` (`HUMAN_FORM` for `SPLIT`,
      `MENTIONS` and `INTENT_FORMS` × `SUBS`), `test_allowed_and_gaps` (`""`), `test_corpus_untouched` (`""`).
    - `Recogniser::test_bounded_at_the_cap`: each `HEADS` × `HOSTILE` text under 2 s of `time.process_time()`.
    - `Recogniser::test_only_where_sdlc_shows`: 20,000 random texts of `TOKENS`; `HUMAN_FORM` only if the text without
      continuations, quotes and backslashes holds `sdlc`, and at least once.
    - `Decisions::test_same_message_as_the_plain_command`: in a repo with `.aiops/`, one without and no repo, each `FORMS` ×
      `SUBS`, `SPLIT` and `MENTIONS` command gets, character for character, what `sdlc close 0001` gets there. The two
      variants differ: "they type `Intent|Spec|Plan Approved NNNN`" with `.aiops/`, `/zouj-ai-sdlc:setup` without.
    - `Decisions::test_unbind_spellings`: `UNBIND` × both harnesses and `UNBIND_STAYS`: `removes the files that make`.
    - `Decisions::test_a_copy_lifts_nothing`: in the repo, `cp lib/sdlc_engine/a.py lib/sdlc_engine/b.py` alone gets no
      `G-GATE-07`; with a hidden form after `&&` it gets the generic message, and so does a copy to `/tmp`.
    - `Decisions::test_as_before`: `STILL_REFUSED` starts with `BLOCKED [G-GATE-07]`; `ALLOWED` and `GAPS` don't hold
      `G-GATE-07`. Green before and after: a regression pin.
    - `Routes::test_three_harnesses` (extends `RouteCase`): in a repo bound to codex and opencode, with no agent marker,
      each of `INTENT_FORMS` with a different subcommand, and one `UNBIND` spelling, through `hooks/engine.sh pre-bash`, the
      command in the bound `.codex/hooks.json`, and `.opencode/sdlc-hook.sh tool`: exit 2 and the plain command's text. A
      snapshot of every file is unchanged.
    - `Routes::test_other_directories`: one form through each harness, in the repo without `.aiops/` and in no repo.
  - Fixtures: `python3 scripts/guards-names.py lib/sdlc_engine/guards/human_only.py` prints each definition. After the
    last formatting, copy `sha256` and `uses` of `_unbind_scan`, `_unbinds` and `_human_only` into `guards-v0.4.3.json`; add
    the entries of `HUMAN_FORM`, `HUMAN_SUB_RE`, `ARRAY_FD_RE` and `EMPTY_WORD_RE`, and their names to `names` (sorted);
    add them to `guards-layout.json` as `human_only`.
  - No 0054 decision changes: its lists and its tests of decisions stay untouched and pass. Once, not kept as a test,
    since it needs the old code: run `git show main:lib/sdlc_engine/guards/human_only.py` in a copy of the module's
    namespace, and compare both `_unbinds` on 1,000,000 texts (600,000 of `TOKENS`, 200,000 of them again after `sdlc `,
    and 200,000 between `sdlc unbind ` and ` codex`). Wherever the old answer isn't empty, the new one must equal it.
    The result goes into the Deviation log.
  - Green: `python3 -m unittest discover -s tests -p "test_human_only_005*.py"`, then with `test_guards_package.py`,
    `test_guards.py`, `test_conformance.py`, `test_core_parity.py`
  - Covers: AC-1, AC-2, AC-4

- [x] **S2**: Print a command that never names `bin/sdlc` and runs from any directory
  - Files: `tests/test_engine_record.py` (modify: class `Command`), `lib/sdlc_engine/engine_record.py` (modify:
    `engine_command` only), and the tests below that pin the old text
  - Test first, in `tests/test_engine_record.py::Command`:
    - `test_layouts_run`: each layout's own interpreter builds the line for `--version` in a subprocess; `sh -c` then runs
      it from `/`, exit 0 and the engine's version, never `PLANTED`. The layouts: this checkout; `x/lib` (`--target`) with
      `x/bin/sdlc` and `x/.claude-plugin/plugin.json` planted, both printing `PLANTED`; the same with nothing planted; a
      virtualenv (`python -m venv --without-pip`, the engine copied into its `site-packages`); a user site. A path with
      a space among them. Red: the planted file runs, and the unplanted `--target` finds no module.
    - `test_nothing_beside_the_engine_counts`: the same text before and after planting `bin/sdlc`, the manifest and
      `pyproject.toml`; no `bin/sdlc` in it. Red: the text changes.
    - `test_site_directory`: `site.getsitepackages` patched to hold the engine's directory, then a link to it: `-m`.
  - Existing tests that change with R-6. Expected text: `<python> -I -c '<USER_SITE_ENTRY>' <lib> <args>`:

    | Test | Change |
    |---|---|
    | `test_engine_record.py` `test_forms`, `test_default_is_the_running_engine`, `Confirm::test_agent_text`, `test_refusal_text` | the new text; `test_forms` keeps its quoting cases |
    | `test_bind_engine.py::test_codex_has_no_marker` (281) | the new text for `opt/mine/lib` |
    | `test_human_only_0054.py` `Message.CHECKOUT`, `test_installed_without_bin`, `Routes.refused` | the new text; `test_installed_without_bin` gets the `-c` form, and `-m` with the directory patched into `getsitepackages` |
    | `test_lifecycle.py` (416, 809) | `-I -c .* \S+/lib repair`, and `upgrade` |
    | `test_projection_integration.py` (217, 701, 841), not in the spec's list | `/lib bind claude`, `opencode`, `codex` |

    `test_bind_engine.py` 367, 495, 610 and 697 and `test_user_site` build their text with `engine_command`: no edit.
  - `Message::test_printed_command_unbinds` (0054) then proves the whole path: the refusal's line, pasted, unbinds.
  - Green: the five files above, `test_cli.py`, `test_projections.py`, `test_local_ledger.py`
  - Covers: AC-3

- [x] **S3**: Say it in the rule text and the documentation
  - Files: `tests/test_human_only_0055.py` (modify: class `RuleText`), `tests/test_docs.py` (modify: class `Docs0055`),
    `lib/sdlc_engine/resources/defaults/rules.md` (modify: `## G-GATE-07`), `docs/architecture.md`, `CHANGELOG.md` (modify)
  - Test first, red on every phrase:
    - `RuleText::test_why`: `sdlc why G-GATE-07` names backquotes, a here-string, a variable, a redirect and a line
      continuation for the five; the mentions newly refused (`sdlc close` in backquotes in a search, a commit message or a
      heredoc; `(sdlc) hook`; `sdlc`, a redirect, then the word, even on the next line; `xargs` before a line
      continuation); and the way out: leave out `sdlc`, or write the text with the Edit/Write tool.
    - `Docs0055::test_threat_row`: "The agent runs a human-only engine command" names the hidden forms, 0055, and "Left
      open by 0055" as the residual.
    - `Docs0055::test_left_open_by_0055`: the "At a glance" row and the entry, which names scripts and interpreters, and
      that nothing backs the check up under Codex; the forms in `GAPS`; the hidden forms of `init`, `setup`, `upgrade`,
      `repair` and `uninstall`; the refused mentions; and the printed command's residuals: `approve_command` and
      `human_command` still name a `bin/sdlc` from `PLUGIN_ROOT` (a planted manifest misleads them), `make dev`, an unrecorded
      engine judged by another, the longer line, the installs not run; no live Codex session.
    - `Docs0055::test_left_open_by_0054_is_closed`: its `<engine>/bin/sdlc` bullet says "Closed by 0055" and keeps the words
      `Docs0054` pins (`<engine>/bin/sdlc`, `pip install --target ~/x/lib`); its "At a glance" row drops the printed command.
    - `Docs0055::test_changelog`: Unreleased has `**0055`, `G-GATE-07`, the refused mentions, the printed command, and
      that Codex users upgrade the engine and run `sdlc repair`.
  - The docs write the glob form as `sdlc ?pprove`: `test_cli.py::Docs::test_documented_commands_exist` would read `sdlc
    appro` as an unknown command.
  - Green: `test_human_only_0055.py`, `test_docs.py`, `test_rules.py`, `test_cli.py`, `test_canonical.py`, `test_projections.py`
  - Covers: AC-5

- [x] **S4**: Verify the whole
  - Files: none, or `tests/test_human_only_0055.py` (modify) for a case the run turns up
  - Check: `make lint`, `make typecheck`, and the full suite (`make test`). On this machine 18 failures in
    `test_packaging.PackageBuild` and `test_smoke_install.SmokeScript` are the baseline and pass in CI; any other failure, or
    another count, stops the step. Then `make plugin && git status --short` (no change) and `make validate`.
  - Check: `git diff main --stat -- lib` names `human_only.py`, `guards/__init__.py`, `engine_record.py` and `rules.md` only.
  - Check: cold start against main, back to back: `git worktree add --detach <scratchpad>/main main`, then
    `python3 scripts/cold-start.py`, and again with `--lib <scratchpad>/main/lib`. Within noise (2 ms) on all three imports.
  - Record in the pull request: the results, and what no test proves. **By hand, by the human, before the release** (not
    before the merge), together with 0054's check: in a throwaway repo bound to this engine and reviewed in `/hooks`, ask
    Codex for the backquoted approval of an intent there, and check that it is refused and no approval commit exists;
    then paste a printed command from a uv and a pipx install.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An ordinary command is refused in every repo | Medium: 4 of about 1,590 commit messages on `main` | Low: one refused call | Only text naming `sdlc` (`test_only_where_sdlc_shows`); `ALLOWED` and `MENTIONS` pin both sides; the rule text says how to reword |
| A hidden form still gets through | High: text checks are never complete | High under Codex with `solo`: the agent opens its own gate | `GAPS` pins and the docs name what is known; the CLI's marker check under Claude Code and OpenCode; the review under `team` |
| A refusal of 0054 or before gets weaker | Low | High | New answers only where the old one was empty; 0054's lists, the corpus, and the one-off comparison with the old code (S1) |
| The check is slow or fails, and blocks every shell command | Low | High | At most eight linear passes, tested at the cap; no import, file or process on an allowed call; the 10 s watchdog |
| The printed line doesn't run, or runs planted code | Low | Medium: the human pastes it | `test_layouts_run` pastes it in each layout with files planted; uv, pipx and system installs by hand before the release |
| A line copied with a break inside the quotes fails | Medium for a checkout | Low: a syntax error, nothing runs | Accepted (spec flag 4); installed engines keep the short form |
| Users believe they are covered before they upgrade | Medium | Medium | The changelog says to upgrade and run `sdlc repair` |

No migration, no stored data, no personal data.

## Rollback
`git revert -m 1 <merge commit>`, then a patch release; each machine gets it by upgrading the engine, and Codex and
OpenCode by `sdlc repair`. No file format, setting, ledger or recorded state changes, so older and newer engines work on
the same repositories. The two code changes are separate commits (S1, S2), so either can be reverted alone, with its lines
in the docs. Until then, the human can run a wrongly refused command in their own terminal, which the guards never see.

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_human_only_0055.py::Routes::test_three_harnesses`, `test_other_directories` | integration | The hidden forms are refused through each harness's real entry, with no agent marker, in all three places, and no file changes |
| AC-1 | `tests/test_human_only_0055.py::Decisions::test_same_message_as_the_plain_command` | unit | All 115 pairs get the plain command's text, in both variants |
| AC-1 | `tests/test_human_only_0055.py::Decisions::test_a_copy_lifts_nothing` | unit | 0052's exemption never lifts a hidden form |
| AC-2 | `tests/test_human_only_0055.py::Recogniser::test_unbind_spellings`, `Decisions::test_unbind_spellings` | unit | The four spellings are refused for both harnesses, with 0054's message |
| AC-3 | `tests/test_engine_record.py::Command::test_layouts_run` | integration | The printed line runs when pasted, from each layout, with files planted |
| AC-3 | `tests/test_engine_record.py::Command::test_nothing_beside_the_engine_counts`, `test_site_directory` | unit | No file beside the engine changes the line |
| AC-3 | `tests/test_human_only_0054.py::Message::test_printed_command_unbinds` | integration | A refusal's line does what it says |
| AC-4 | `tests/test_human_only_0055.py::Decisions::test_as_before`, `Recogniser::test_unbind_stays` | unit | What is refused stays refused; everyday text passes |
| AC-4 | `tests/test_human_only_0055.py::Recogniser::test_only_where_sdlc_shows`, `test_corpus_untouched`, `test_bounded_at_the_cap` | unit | No new refusal without `sdlc`; no recorded decision changes; hostile input can't stall the guard |
| AC-4 | `tests/test_human_only_0054.py`, `tests/test_conformance.py`, `tests/test_core_parity.py` (existing) | unit, integration | 0054's decisions and the 911-decision corpus replay unchanged |
| AC-5 | `tests/test_human_only_0055.py::RuleText::test_why` | integration | `sdlc why G-GATE-07` says what is refused and how to reword |
| AC-5 | `tests/test_docs.py::Docs0055` | unit | The threat model and the changelog say it too, with the routes that stay open |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-30 | S1 | None in the code: the sketch passed every list on its first run, and no expectation was edited. The one-off comparison with `main`'s `_unbinds`: 1,000,000 texts, 78,923 refused by the old code, 0 answers changed. Where the old answer was empty, 7,908 are now `HUMAN_FORM`, 507 `codex` and 94 `<harness>`. | The result S1 asks for. The count differs from the prototype's 79,292 because the random seeds do (5500 to 5509, one per part). | S1's commit |
| 2026-12-30 | S1 | `Recogniser` takes `answers` and `test_corpus_untouched` from 0054's class instead of repeating them; `UNBIND_STAYS` and `UNBIND` also run without `.aiops/` and in no repo. | The same check on the same corpus; ADR 0004 covers every repo. | S1's commit |
| 2026-12-30 | S2 | None in the code: the sketch as written. The existing tests that failed were those in the table and no others. `test_forms` loses its three `bin/sdlc` cases (a file beside the engine, one in a path with a space, a directory of that name); `test_nothing_beside_the_engine_counts` covers the first, and the quoting cases stay with the new text. | The line no longer depends on that file. | S2's commit |
| 2026-12-30 | S2 | In `test_layouts_run`, each installed layout carries metadata with a version of its own (9.0.1 to 9.0.4), and the interpreters name their own site directories. | The output then shows which engine ran; the directories differ between platforms. | S2's commit |
| 2026-12-30 | S3 | "Left open by 0055" says that `approve_command` is used by no command today, and names a third place that builds the same `bin/sdlc` path: setup's profile step (`setup.py:680`). | Found by reading the code. Open question 1 of the spec names two functions; the fix it defers now has three places. | S3's commit |
| 2026-12-30 | S3 | The hidden forms of the other commands are told apart: a real `uninstall` passes in all five, but `init`, `setup`, `upgrade` and `repair` (`G-SCAF-01`) only behind a redirect or with a line continuation. | Asked of the guard: `SCAFFOLD_RE` already reads the other three. R-9 names the five commands together. | S3's commit |
| 2026-12-30 | S3 | One more place in `docs/architecture.md` names the hidden forms: the G-GATE-07 list under "Gates dormant by default". The search of README and `docs/` found no other sentence that S1 or S2 made false. | That list says what the rule refuses in every repo. | S3's commit |
| 2026-12-30 | review round 1 | Documentation, tests and one comment only. More forms that pass are pinned in `GAPS` and named in "Left open by 0055": a variable or a substitution as the subcommand after a hidden `sdlc`, `xargs` with `&` or `;` before `sdlc`, two assignments, `$'…\t…'`, `env -S'…'`, and the deprecated alias `prompt` of the `hook` command. One more refused mention (`--grep=sdlc hook`). `test_only_where_sdlc_shows` also holds fixed cases with `sdlc` elsewhere in the text. | The three reviewers' findings, each run against the guard. R-3 keeps the older rule for an unreadable subcommand, and the alias is in `cli.py`, outside the approved scope: the human decided (2026-12-30) that the next intent closes both, before the release, with the three printed paths. | the round's commit |
| 2026-12-30 | review round 2 | Documentation and tests only. The refused mentions are described by the rule itself (`sdlc` after punctuation other than `.` or `-`, so `**sdlc close**` too). The documented routes without a pin are in `GAPS` now, except the hidden `init`, `setup`, `upgrade` and `repair` (`G-SCAF-01`), which S3 asked of the guard. The threat-model row names the alias `prompt`. `$s $x` passes only when the subcommand's word stands nowhere in the command: pinned both ways. | The second review's five MINOR findings; the last point showed when the pin was red. | the round's commit |
