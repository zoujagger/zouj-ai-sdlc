---
id: 0056
title: Close the prompt alias and what 0055 left for before the release
status: Approved
spec: ./spec.md
created: 2026-12-31
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-31T09:23:00Z
approved-via: prompt
approved-sha256: 8921230cb8a397d4ed3ab323b7bb6c7c94ed2d5e3b10fbf6b001d56db75948c4
---

# Plan: Close the prompt alias and what 0055 left for before the release

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**Three code changes.** 0055's recogniser gains two readings (`lib/sdlc_engine/guards/human_only.py`: `_unbind_scan`:502,
`_unbinds`:548). `cli.main` loses the five aliases. `lifecycle.human_command` (`lifecycle.py:1068`) prints what
`engine_record.engine_command` builds. `guards/bash.py`, `core/`, the adapters, `ENGINE_RES` and `HUMAN_SUBS` don't change.

**Order, riskiest first.** S1 is the guard: a wrong reading opens a gate or blocks ordinary commands. S2 removes the
aliases, after the guard, so no commit has neither. S3 is the printed line, S4 the documentation and the two review
records, S5 the verification.

**Reused.** `HUMAN_FORM` and the generic refusal (`_human_only`:616); `engine_command`, `USER_SITE_ENTRY` and `Engine`
(`engine_record.py`); `approvals.PYTHON`. In tests: `Placed`, `RouteCase`, `plain_of` and `CAP` of
`tests/test_human_only_0054.py`; `HOSTILE` of `test_human_only_0055.py`; `installed`, `plant` and `output` of
`test_engine_record.py::Command`; the released launchers in `tests/fixtures/launchers/`.

**How the work is written.** Source, tests, docs and scripts change with the Edit and Write tools. Text naming the
commands never goes into a heredoc or a command line, and a commit message says "hidden forms" or "the prompt alias".
The aliases, approvals and hook events run only inside a test's throwaway repository.

**What the review of the spec and its prototype found** (2026-12-31):
1. *The prototype missed a form that contract 1, step 6, asks for* (by reading): `A=$(true) $(which sdlc) $x 0001 plan`.
   A substitution that ends inside an assignment didn't give the command start back. The sketch does (`after`), and does
   the same for a wrapper, so `echo "$(command -v sdlc) $(sdlc --version 2>/dev/null) $x"` still passes.
2. *One more gap:* a `case` arm, `case a in a) $(which sdlc) $x 0001 plan;; esac`. Pinned and documented (stress test, 1).
3. *R-8's `sdlc pro?pt` can't stand as inline code in `docs/`:* `test_documented_commands_exist` reads it as an unknown
   command `pro`. The documentation writes `` `sdlc ?rompt < f` ``, the same gap. Both are pinned in `GAPS`.
4. *R-8 says that test "stays"; the Architecture lists its exception for the aliases.* Both hold: the test stays, and only
   the exception goes.
5. *Three existing tests are missing from the spec's list:* `test_cli.py::SetupCommand::
   test_agent_setup_and_writes_still_cannot_change_config` (S3), and two in `tests/test_canonical.py::Boundaries` (S4).
   Those two list the files that may change under `resources/` and don't allow the three skills. They skip without a
   local `main` branch, as in a clone, and probably in CI's pull request checkout, so only a run in this checkout or a
   worktree shows them red.
6. *Unused imports* that the removals leave are caught by ruff only, which runs in CI and isn't installed here. The steps
   name each one.

**Stress test** (the human chose the recommended answer to all three, 2026-12-31):
1. *Failure mode: a hidden approval still gets through.* `GAPS` pins 13 forms, one of them new (the `case` arm). Close it
   now, or keep it open? **Recommended: keep it open, pinned and documented.** Closing it means teaching the scan where a
   `case` arm's `)` stands, which reopens contract 1, while a script the agent writes stays easier.
2. *Rollback: what if the new readings refuse something people need?* It hits every repository, with no switch.
   Reverting the merge also brings the alias back, and with it the gate it opens. **Recommended: never revert the whole
   merge for a false positive.** A patch release takes out the variable reading alone (the `_could_be_sub` test in one
   condition) and keeps `prompt` refused and the aliases gone. The full revert is for a crash only.
3. *Test gap: what does nobody run before the merge?* A live Codex or OpenCode session, a real uv, pipx or plugin install,
   macOS, and any Python but 3.12 in CI. **Recommended: accept for the merge, and hold the release** until the human has
   seen Codex refuse a hidden approval and an unbind, and pasted the `sdlc where` line from a uv and a pipx install.

### Code sketch
**Run as written** on 2026-12-31 in a throwaway clone at `ff0bbd0`, outside this checkout: the code below, S1 to S3's edits of
the engine, the guard fixtures, and drafts of the new and changed tests of S1 to S3.
- *Drafted tests:* green on Python 3.14 and 3.9. Against `main`'s code they fail as each step says.
- *Full suite,* 2,000 tests: 18 failures, all of them this machine's known ones (`test_packaging.PackageBuild`,
  `test_smoke_install.SmokeScript`). After that run one test was added
  (`test_released_codex_launcher_still_approves`), the rows of `GAPS` were tidied and a comment moved; the drafted tests ran
  again, the full suite didn't.
- *Against `main`'s guard:* of the distinct commands in 0054's and 0055's lists, 648 answers are the same, and the others
  are new refusals: R-6's nine rows, and two that `ENGINE_RES` refuses today anyway (`sdlc $x codex`, `sdlc $x 0001 plan`). None
  of the corpus's 318 distinct commands changed, and none of `main`'s 1,603 commit messages is newly refused.
- *Random texts:* 8,947,463, of which `main` refuses 42,764: no answer changed. All 93,649 new refusals are `HUMAN_FORM` and
  name `sdlc`. On the final text, 2,845,355 more, with the same result.
- *Cost:* at most 0.20 s of CPU at the cap. Cold start equal to `main`'s within the noise (guards 79 ms against 79 to 82).
- *Lint, byte-compile and `make plugin`* pass, without ruff and shellcheck, which aren't installed here.
- *S4's two review edits:* `sdlc validate --all`, also with `--ci`, reports no error with them, and `check_edit` allows an
  Edit of either file.

**Not run:** everything else in S4 (documentation, rule text, skills, `RuleText`, `Docs0056`, the `test_canonical.py`
change), `make validate`, and a real uv, pipx or plugin install.

S1, in `guards/human_only.py`. The constants go after `EMPTY_WORD_RE`, before `_unbind_name`; the functions replace
today's. No new constant may be called `ASSIGN_RE`: `guards/commands.py:547` has one, and the facade would mix them up.

```python
# 0056: `prompt`, and a word that could expand to a subcommand, after a hidden `sdlc`
# not in HUMAN_SUBS: that one is also read across lines and after `$x`, where `prompt` is an everyday word
HIDDEN_SUBS = ("approve", "close", "unlock", "hook", "legacy-approvals", "prompt")
PROMPT_RE = re.compile(r"\bprompt\b")
MAYBE_SUB_RE = re.compile(r"\bprompt\b|[$`]")  # without one of these, the two readings of 0056 can't answer
LITERAL_RE = re.compile(r"[^$`{\[?*(]*")  # a word up to the first character that can expand
RUNNERS = WRAPPER_WORDS | SHELLS  # after one of these, any word of the command may start another
START_WORDS = frozenset("then do else while until if elif coproc ! {".split())


def _could_be_sub(word):
    """Whether `word` holds a `$` or a backquote and could expand to one of HIDDEN_SUBS (0056 contract 1, step 4)."""
    if "$" not in word and "`" not in word:
        return False
    head = LITERAL_RE.match(word).group()
    return any(s.startswith(head) for s in HIDDEN_SUBS)


def _unbind_scan(text, named):
    """One forward pass over the words of `text` (0054 contract 1, steps 3 to 5, and review round 1). `named`: the
    command names `sdlc` or a guarded harness somewhere, which an unreadable command word with an unreadable harness
    needs. HUMAN_FORM for one of the five subcommands after `sdlc` itself, when no harness is found (0055), and, on the
    same line, for `prompt` or a word that could expand to one of the six (0056)."""
    word = ""  # the command word, `unbind` may be next: "sdlc", "dash" after its lone `-`, or "dynamic" (unreadable)
    unbind = ""  # the command word of the `unbind` just read, the harness is next
    human = ""  # `sdlc` and one of the six were read; the scan goes on, as an unbind has its own message
    target = False  # the next word is a redirect's target
    near = ""  # 0056, `sdlc` on this line: "any" (both readings), "name" (`prompt` only) or ""
    first, runner = True, False  # a command starts at the next word; or at any, after a wrapper or a shell
    sub = ""  # the substitution being read: "start" where a command starts, else "open"
    after, closed = (False, False), False  # `first` and `runner` once it ends; it ended with the last word
    for m in UNBIND_WORD_RE.finditer(text):
        w = m.group()
        if closed:
            sub, closed, (first, runner) = "", False, after
        if w == "\n":  # after `sdlc` a newline is a space, as in ENGINE_RES; after `$x` it ends the match
            word = "" if word == "dynamic" else word
            near, first, runner = "", True, False
            continue
        if w[0] in ";&|<>":
            target = "<" in w or ">" in w
            if not re.match(r"&?[<>]", w):
                word = unbind = near = ""
                first, runner = True, False
            elif word == "dynamic":
                word = ""
            continue
        opens = max(w.rfind("$("), w.rfind("`", 0, len(w) - 1), 0 if w == "`" and not sub else -1)
        if opens >= 0:
            if not sub:
                after = (first and bool(re.match(r"\w+=", w)), runner)
            sub = "start" if (w[opens - 1] in "(`" if opens else first or runner) else "open"
        closes = w[-1] in ")`" and w != "`"
        closed = bool(sub) and (closes or w == "`" and opens < 0)
        if not target:
            inner = re.split(r"[(`]", w)[-1]
            begins = first or inner != w
            runner = runner or begins and inner.rsplit("/", 1)[-1] in RUNNERS
            first = begins and (not inner or inner in START_WORDS or bool(re.match(r"\w+=", inner)))
        kind = "sdlc" if UNBIND_SDLC_RE.search(w) else "dynamic" if UNREADABLE_WORD_RE.search(w) else ""
        found = ""  # what `near` becomes: not after `$sdlc`, `--name=sdlc`, or a substitution that only gives a word
        if kind == "sdlc":
            shows = sub == "start" if closes else w[-1] != "}" and not w.endswith("$sdlc") and w[0] != "-"
            found = "any" if shows else "name"
        ended = closed and sub == "open"  # `$(sdlc --version) $x`: what follows isn't its subcommand
        if target:  # skipped, but `<(sdlc …)`, `<($s …)` and `<<<'sdlc …'` also start a command here
            target = False
            if not word:
                word, near = kind, found
            elif ended:
                near = ""
            continue
        if text[m.end() : m.end() + 1] in ("<", ">") and (
            UNBIND_FD_RE.fullmatch(w) or not unbind and ARRAY_FD_RE.fullmatch(w)
        ):  # after `unbind`, `{a[0]}` stays a name the guard can't read
            continue
        if word == "sdlc" and (
            HUMAN_SUB_RE.match(w) or near and PROMPT_RE.match(w) or near == "any" and _could_be_sub(w)
        ):
            human = HUMAN_FORM
        if unbind:
            name = _unbind_name(w)
            if name and (unbind == "sdlc" or name != "<harness>" or named):
                return name
            unbind = ""
        if w == "unbind" and word:
            word, unbind = "", word
        elif named and word and re.match(r"unbind\$[\w{(]", w):  # `unbind${IFS}codex`
            return "<harness>"
        elif w == "-" and word == "sdlc":  # `sdlc - close the gap` is prose; `sdlc - unbind codex` stays refused
            word = "dash"
        elif kind == "sdlc" or not word or not w.startswith("-"):
            word, near = kind, found
        elif ended:
            near = ""
    return human


def _unbinds(cmd, plain):
    """`codex`, `opencode` or `<harness>` (it can't be read) when the command unbinds a guarded harness (0054 contract 1),
    HUMAN_FORM when it only hides one of the human-only subcommands behind `sdlc` (0055 contract 1, 0056 contract 1), else
    "". `plain` is `cmd` without quotes and backslashes, so nested `bash -c '…'` text shows, and so does a mention in a
    message or a search. Linear: at most eight readings, each one pass."""

    def may(text):
        return "unbind" in text or HUMAN_SUB_RE.search(text) or "sdlc" in text and MAYBE_SUB_RE.search(text)

    joined = cmd.replace("\\\n", "")
    if joined == cmd and not may(plain):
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
            human = HUMAN_FORM if HUMAN_SUB_RE.search(texts[-1]) or PROMPT_RE.search(texts[-1]) else ""
    # 0055: an empty word in any spelling, once joined; added, as widening EMPTY_HERE_RE itself lost refusals
    texts.append(re.sub(r"[\\'\"]", "", EMPTY_WORD_RE.sub(r"\1_", joined)))
    for text in dict.fromkeys(texts):
        named = re.search(r"sdlc|codex|opencode", text)  # before a substitution's own words are dropped
        for reading in dict.fromkeys((text, INNER_SUBST_RE.sub("$", text))):
            found = _unbind_scan(reading, named) if may(reading) else ""
            if found and found != HUMAN_FORM:
                return found
            human = human or found
    return human
```

Two texts change in `_human_only`. The reason of `G-GATE-07` starts
`` `sdlc approve|close|unlock|hook|prompt|legacy-approvals` and the plugin's `hooks/engine.sh` are human-only ``. The
procedure of `G-GATE-06` ends ``(`sdlc approve NNNN intent|spec|plan`; `sdlc where` prints the exact command).``

S3, in `engine_record.py` before `engine_command`, whose `own = …` line goes and whose test becomes
`if in_own_site(engine.lib)`; then `human_command` in `lifecycle.py`:

```python
def in_own_site(lib):
    """Whether `lib` is a site directory of the running Python: where its `-I -m` looks for the module (0055, 0056)."""
    return os.path.realpath(lib) in {os.path.realpath(p) for p in site.getsitepackages()}


def human_command(*args):
    """The exact command the human runs in their own terminal (0056 contract 4): engine_record.engine_command's form, so
    no file beside the engine is named. An engine in the running Python's own site directory names that Python. Any other
    names the system's when it exists: `bin/sdlc` runs under the first `python3` on PATH, perhaps a project's."""
    from . import engine_record, engine_roots

    lib = engine_roots.engine_dir()
    system = approvals.PYTHON if os.path.isabs(approvals.PYTHON) else ""
    py = (sys.executable if engine_record.in_own_site(lib) else system or sys.executable) or "python3"
    return engine_record.engine_command(*args, engine=engine_record.Engine(py, lib, ""))
```

### Cases (`tests/test_human_only_0056.py`)
"Main" is the guard before S1. Each tuple ends with `# fmt: skip`.

```python
PROMPT = (  # R-2: allowed on main, HUMAN_FORM after
    "sdlc prompt < f", "echo x | sdlc prompt", "uvx --from zouj-ai-sdlc==0.7.4 sdlc prompt < f", "sdlc -x prompt < f",
    "v/bin/sdlc prompt < f", "python3 -I v/bin/sdlc prompt < f",  # files that exist (Decisions makes them)
    "(sdlc prompt < f)", "A=1 sdlc prompt < f", "true && sdlc prompt", "sdlc prompt-hook",
    "bash -c 'sdlc prompt < f'", "echo `sdlc prompt < f`", "bash <<<'sdlc prompt'", "c='sdlc prompt'; $c < f",
    "sdlc 2>/dev/null prompt < f", "sdlc <f prompt", "sdlc {fd}>/dev/null prompt", "sdlc {a[0]}>/dev/null prompt",
    "sdlc <<<'' prompt", "sdlc <<< \\\n\"\" prompt", "sd\\\nlc prompt < f", "sdlc pro\\\nmpt < f", "sdlc \\\n prompt < f",
    "$(which sdlc) prompt < f", "`which sdlc` prompt < f", "$(which sdlc 2>/dev/null) prompt < f",
    "echo prompt | xargs \\\n sdlc", "$'sdlc' 2>/dev/null prompt", "sdlc status; sdlc 2>f prompt",
)
VARIABLE = (  # R-3: allowed on main, HUMAN_FORM after
    "x=approve; sdlc 2>/dev/null $x 0001 plan", "sdlc 2>/dev/null $(echo approve) 0001 plan",
    "sdlc 2>/dev/null `echo approve` 0001 plan", "sdlc 2>/dev/null $( echo approve) 0001 plan",
    "sdlc 2>/dev/null ` echo approve` 0001 plan", "sdlc 2>/dev/null $'approve' 0001 plan",
    "sdlc 2>/dev/null appr$x 0001 plan", "sdlc 2>/dev/null ${x}ve 0001 plan", "sdlc 2>/dev/null a${x}e 0001 plan",
    "sdlc 2>/dev/null ${x:-approve} 0001 plan", "sdlc 2>/dev/null ?ppr$x 0001 plan", "sdlc 2>/dev/null {$x,} 0001 plan",
    "sdlc 2>/dev/null legacy-$x", "sdlc 2>/dev/null prom$x < f", "sdlc 2>/dev/null $x-0056", "sdlc 2>/dev/null \"\"$x 1 plan",
    "sdlc 2>/dev/null -x $x 0001 plan", "sdlc -q 2>&1 $x 0001 plan", "sdlc &>f $x 0001 plan", "sdlc >|f $x 0001 plan",
    "sdlc {fd}>/dev/null $x 0001 plan", "sdlc <<<'' $x 0001 plan", "sdlc 2>/dev/null \\\n $x 0001 plan",
    "sdlc 2>f \\\n$x 0001 plan", "eval sdlc 2>f $x 0001 plan",
    "echo `sdlc $x 0001 plan`", "bash <<<\"sdlc $x 0001 plan\"", "c='sdlc $x 0001 plan'; $c", "sd\\\nlc $x 0001 plan",
    "$(which sdlc) $x 0001 plan", "`which sdlc` $x 0001 plan",
    "$(which sdlc) 2>/dev/null $x 0001 plan", "$(which sdlc 2>/dev/null) $x 0001 plan", "$(true; which sdlc) $x 0001 plan",
    "V=$($(which sdlc) $x 0001 plan)", "if $(which sdlc) $x 0001 plan; then :; fi", "A=1 $(which sdlc) $x 0001 plan",
    "A=$(true) $(which sdlc) $x 0001 plan", "A=$(date 2>f) $(which sdlc) $x 0001 plan",
    "exec $(which sdlc) $x 0001 plan", "sudo -u me $(which sdlc) $x 0001 plan", "bash -c '$(which sdlc) $x 0001 plan'",
    "sudo $(true) $(which sdlc) $x 0001 plan", "$(dirname $(which sdlc))/sdlc 2>f $x 0001 plan",
)
MOVED = (  # the nine rows of test_human_only_0055.py that 0056 refuses: eight of its GAPS, and one ALLOWED message split
    "sdlc prompt < payload.json", "x=approve; sdlc 2>/dev/null $x 0001 plan", "sdlc 2>/dev/null $(echo approve) 0001 plan",
    "sdlc 2>/dev/null $'approve' 0001 plan", "x=approve; echo `sdlc $x 0001 plan`",
    "x=approve; bash <<<\"sdlc $x 0001 plan\"", "x=approve; c=\"sdlc $x 0001 plan\"; $c", "x=approve; sd\\\nlc $x 0001 plan",
    "git commit -m 'sdlc hooks, `sdlc hooks`, sdlc closes, the sdlc prompt hook'",
)
MENTIONS = (  # false positives by the contract: allowed on main, HUMAN_FORM after; the rule text names them
    "sdlc 2>/dev/null \"$@\"", "cat > s.sh <<'E'\nsdlc 2>/dev/null \"$@\"\nE", "which sdlc 2>/dev/null $x",
    "ls sdlc 2>/dev/null $x", "time echo \"$(which sdlc) $x\"", "bash -c 'echo \"$(which sdlc) $x\"'",
    "git commit -m 'the sdlc prompt hook'", "grep -rn 'sdlc prompt' docs", "git commit -m 'the `sdlc prompt` alias'",
    "git commit -m 'the CLI (sdlc) prompt'", "git log --grep=sdlc prompt", "cat > n.md <<'E'\nrun `sdlc prompt`\nE",
    "git commit -m 'the `sdlc $x` form'", "grep -rn 'sdlc 2>/dev/null $x' docs", "cat > n.md <<'E'\nrun `sdlc $x` here\nE",
    "grep -rl prompt docs | xargs \\\n grep -n sdlc",
)
ALREADY = (  # refused on main, by ENGINE_RES or the engine-event check, and after
    "sdlc hook prompt < f", "$s prompt < f", "./x.sh prompt < f", "/p/bin/sdlc prompt < f", "echo prompt | xargs sdlc",
    "python3 -I -m sdlc_engine.cli prompt < f", "x=prompt; sdlc $x < f",
    "sdlc $x 0001 plan", "sdlc \"$@\"", "echo \"sdlc $x\"", "sdlc \\\n $x 0001 plan", "(sdlc $x 0001 plan)",
    "$(which sdlc) $(echo approve) 0001 plan", "sdlc >\"$f\" status", "sdlc\n$x status", "echo \"$(sdlc --version) $x\"",
    "echo \"$(command -v sdlc) $(sdlc --version) $x\"", "git add sdlc $x", "docker build -t sdlc $dir", "PATH=~/sdlc $cmd",
    "S=bin/sdlc\n$S status", "echo `bin/sdlc status`", "x=approve; $s $x 0001 plan",
    "git commit -m 'sdlc $x is refused'", "git commit -m 'the `sdlc` prompt'", "cat > a.yml <<'E'\nname: sdlc\nhook: x\nE",
)
ALLOWED = (  # allowed on main and after
    "S=$(command -v sdlc)\n$S status", "S=$(command -v sdlc); $S status", "S=`command -v sdlc`\n$S status",
    "command -v sdlc >/dev/null 2>&1\n$S status", "command -v sdlc >/dev/null 2>&1 || $S status",
    "command -v sdlc 2>&1 >/dev/null \\\n && $x", "which sdlc 2>/dev/null\n$x", "which sdlc 2>/dev/null\nprompt",
    "sdlc 2>/dev/null status $x", "sdlc status $x", "sdlc status > $x", "sdlc 2>&1 | tee $x",
    "sdlc 2>/dev/null new $slug", "sdlc validate 2>/dev/null $id", "sdlc 2>/dev/null", "sdlc 2>/dev/null; $x",
    "sdlc --version 2>/dev/null || echo $x", "sdlc --help 2>&1 | head -$n", "sdlc\nprompt",
    "sdlc 2>/dev/null \"0056-$x\"", "sdlc 2>/dev/null src/$x", "sdlc 2>/dev/null a=$x", "sdlc 2>/dev/null APPR$x",
    "echo \"sdlc: $x\"", "echo \"sdlc - $x\"", "echo \"(sdlc) $x\"", "echo \"sdlc | $x\"", "`sdlc status` $x",
    "for i in 0001; do sdlc status \"$i\"; done", "echo \"$(command -v sdlc) $(sdlc --version)\"",
    "echo \"$(command -v sdlc) $(sdlc --version 2>/dev/null) $x\"", "echo \"$(sdlc -V) on $(uname)\"",
    "echo \"found $(which sdlc) $x\"", "echo \"$(which sdlc 2>/dev/null) $x\"", "echo \"$(sdlc --version 2>/dev/null) $x\"",
    "V=$(sdlc --version 2>/dev/null) D=$(mktemp -d)", "S=$(command -v sdlc) D=$(mktemp -d)", "S=$(which sdlc) $x",
    "[ -n \"$(command -v sdlc 2>/dev/null)\" ] && echo \"$x\"", "sdlc=bin/x\n$sdlc $a", "${sdlc} $a",
    "for a in status next; do \"$sdlc\" $a; done",
    "git log --grep=sdlc $range", "docker run --name=sdlc $image", "S=sdlc; $S status",
    "cd ~/sdlc && $x",
    "make prompt", "npm run prompt", "sdlc new close-prompt-alias", "sdlc feedback prompt", "sdlc why G-GATE-07",
    "sdlc pre-bash < f", "sdlc pre-edit < f", "sdlc session-start < f", "sdlc post-edit < f", "v/bin/sdlc pre-bash < f",
    "git commit -m 'sdlc prompts'", "git commit -m \"sdlc's prompt hook\"", "git commit -m 'sdlc: prompt alias'",
    "git commit -m 'sdlc - prompt alias'", "git commit -m 'fix(sdlc): prompt alias'", "git commit -m '[0056] prompt alias'",
    "git commit -m \"fix(sdlc): $x\"", "git commit -m 'the `sdlc` `repair` step'", "git commit -m '`sdlc`, `$x`'",
    "git commit -m \"$x prompt\"", "mode=prompt; $cmd $arg", "cat > a.yml <<'E'\nname: sdlc\nprompt: x\nE",
)
GAPS = (  # "Left open by 0056": they pass; a later change that closes one moves it
    "x=prompt; $s $x < f", "sdlc pro?pt < f", "sdlc ?rompt < f", "sdlc {prompt,} < f", "$s 2>/dev/null prompt < f",
    "$s pro\\\nmpt < f", "$sdlc $x 0001 plan", "env --split-string=\"sdlc $x 0001 plan\"", "${s:=sdlc} $x 0001 plan",
    "y='$(' sdlc 2>'f)' $x 0001 plan", "sdlc 2>\"a b\" $x 0001 plan",
    "case a in a) $(which sdlc) $x 0001 plan;; esac", "sh ./script-that-runs-an-older-sdlc.sh",
)
HEADS = ("", "unbind sdlc unbind ", "approve \\\n", "sdlc 2>f ")
HOSTILE = (  # with 0054's and 0055's, after each head, up to the 65,536-byte cap
    "sdlc $x ", "sdlc ", "`sdlc` ", "$(sdlc) ", "sdlc <x ", "sdlc 2>f ", "a=b ", "a=b\n", "sdlc a$", "`", "$(", "$(sdlc ",
    "(", ")", "$( ", "env ", "env\n", "sdlc 2>f)", "$(which sdlc 2>f) ", "<", "sdlc -x ", "{", "sdlc $(", "a", "A=$(b) ",
    "` ", "sdlc prompt", "xargs sdlc \\\n",
)
TOKENS = (  # random texts, random.Random(56), 3 to 14 tokens each
    "sdlc", "sdlc", "sdlc", "unbind", "codex", "approve", "prompt", "$x", "appr$x", "`", "`", "$(", "$(which ", ")",
    "'", '"', "\\", "\\\n", "\n", " ", " ", " ", " ", "<<<", "<", "2>f ", "2>", ";", "|", "-", "-x", "{a[0]}>", "xargs ",
    "echo ", "A=", "sudo ",
)
```

## Steps
- [x] **S1**: Refuse `prompt`, and a variable as the subcommand, after `sdlc` in every form 0055 reads
  - Files: `tests/test_human_only_0056.py` (create: the lists, classes `Recogniser`, `Decisions`, `Routes`),
    `tests/test_human_only_0055.py` (modify, below), `lib/sdlc_engine/guards/human_only.py` (modify: the sketch and the two
    texts), `lib/sdlc_engine/guards/__init__.py` (modify: re-export the seven new names after `EMPTY_WORD_RE`),
    `tests/fixtures/guards-v0.4.3.json`, `tests/fixtures/guards-layout.json` (modify, below)
  - The new file imports modules, not classes (`import test_human_only_0055 as t0055`, `t0054 = t0055.t0054`), so unittest
    doesn't run their tests twice.
  - Test first: `tests/test_human_only_0056.py`; on today's code `Recogniser` fails 98 times, `Decisions` 301, `Routes` 27:
    - `Recogniser::test_hidden`: `HUMAN_FORM` for `PROMPT`, `VARIABLE`, `MOVED` and `MENTIONS`.
    - `Decisions::test_same_message_as_the_plain_command`: in a repo with `.aiops/`, one without and no repo, each of
      those commands, and `sdlc prompt < f; gh pr review 1 --approve`, gets character for character what `sdlc close 0001`
      gets there, with `prompt` in its list. The procedure is "they type `Intent|Spec|Plan Approved NNNN`" with `.aiops/`,
      `/zouj-ai-sdlc:setup` without. `setUp` makes a `v/bin/sdlc` in each place, so the engine-event check can't refuse it.
    - `Decisions::test_a_copy_lifts_nothing`: `cp lib/sdlc_engine/a.py lib/sdlc_engine/b.py` alone gets no `G-GATE-07`; with
      `&& sdlc prompt < f` or `&& sdlc 2>/dev/null $x 0001 plan` it gets the generic message.
    - `Decisions::test_trailer_procedure`: the new `G-GATE-06` text.
    - `Routes::test_three_harnesses` (extends `RouteCase`): with no agent marker, `sdlc prompt < f`, the same in backquotes,
      and `x=approve; sdlc 2>/dev/null $x 0001 plan`, through `hooks/engine.sh pre-bash`, the command in the bound
      `.codex/hooks.json`, and `.opencode/sdlc-hook.sh tool`: exit 2 and the plain command's text.
      `S=$(command -v sdlc)⏎$S status` gets exit 0 and no output. No file changes.
    - `Routes::test_other_directories`: the three through each harness, in the repo without `.aiops/` and in no repo.
  - Regression pins, green before and after:
    - `Recogniser::test_allowed_and_gaps` (`""`) and `test_corpus_untouched` (0054's).
    - `Recogniser::test_an_unbind_keeps_its_own_answer`: `sdlc prompt; sdlc unbind codex` and
      ``echo `sdlc $x`; sdlc unbind codex`` give `codex`, `sdlc 2>f $x; sdlc unbind opencode` gives `opencode`, and
      `sdlc 2>f unbind $x` gives `<harness>`.
    - `Recogniser::test_bounded_at_the_cap`: each `HEADS` × (`HOSTILE` + 0055's) text under 2 s of `time.process_time()`.
    - `Decisions::test_as_before`: `ALREADY` starts with `BLOCKED [G-GATE-07]`; `ALLOWED` and `GAPS` don't hold it.
    - `Recogniser::test_only_where_sdlc_shows`: 20,000 random texts of `TOKENS`; `HUMAN_FORM` only if the text without
      continuations, quotes and backslashes holds `sdlc`, and at least once.
  - In `tests/test_human_only_0055.py`, only R-6's nine rows change: the seven after "review round 1" and
    `sdlc prompt < payload.json` leave `GAPS`, and the `ALLOWED` message loses ", the sdlc prompt hook". All nine are in
    `MOVED`. 0054's file doesn't change.
  - Fixtures: `python3 scripts/guards-names.py lib/sdlc_engine/guards/human_only.py` prints each definition. Copy `sha256` and
    `uses` of `_unbind_scan`, `_unbinds` and `_human_only` into `guards-v0.4.3.json`; add the seven new entries, and their
    names to `names` (sorted); add them to `guards-layout.json` as `human_only`. This comes after the last edit of the module.
  - Nothing weaker: the unchanged rows of 0054 and 0055 and the 911-decision corpus are the standing proof. Once, not kept as
    a test since it needs the old code: load `main`'s `lib/` and the new one side by side, and compare both `_unbinds` on at
    least 1,000,000 random texts, 40 % from 0055's `TOKENS` and the rest from these. Where the old answer isn't empty the new
    one must equal it; every new refusal must be `HUMAN_FORM` and name `sdlc`. The result goes into the Deviation log.
  - Green: `python3 -m unittest discover -s tests -p "test_human_only_005*.py"`, then `test_guards_package.py`,
    `test_guards.py`, `test_conformance.py`, `test_core_parity.py`
  - Covers: AC-1, AC-2, AC-3, AC-4

- [x] **S2**: Remove the five hook aliases from the CLI
  - Files: `tests/test_human_only_0056.py` (modify: class `Aliases`), `tests/test_cli.py` (modify, below),
    `lib/sdlc_engine/cli.py` (modify: the `cli_hooks` import and `EVENTS` branch in `main`, and the two "Deprecated hook
    aliases" lines of the help, go), `lib/sdlc_engine/cli_hooks.py` (modify: `EVENTS` goes)
  - Test first, in `Aliases`, a throwaway repo with a valid Draft intent; 15 failures on today's code:
    - `test_unknown_command`: each alias, with and without `CLAUDE_PROJECT_DIR`, gets `Intent Approved 0001` as a prompt
      payload on its input. Exit 1, nothing on stdout, `unknown command '<name>'` and the usage on stderr; every file, `HEAD`
      and `git status` are unchanged.
    - `test_input_is_not_read`: `cli.main([<alias>])` returns 1 with a stdin whose `read` raises.
    - `test_the_payload_is_a_real_approval` (green before and after): the control. The same payload given to the real prompt
      event opens the gate.
  - Hook files written by 0.7.x, green before and after, no network or tag needed:
    - `Aliases::test_released_engine_sh_still_works`: `hooks/engine.sh` without the comment that 0053 added is 0.7.4's text,
      which `test_fallback_warning.py::Hooks::test_comment_only` pins by hash. It runs all five events on this engine:
      `pre-bash` and `pre-edit` block a write to code, `session-start` prints the card, `post-edit` exits 0, `prompt` approves.
    - `Aliases::test_released_codex_launcher_still_approves`: `tests/fixtures/launchers/codex-hook-0.7.4.sh
      user-prompt-submit` approves. `test_launcher_constants.py::PreF2::test_old_launchers_run` already runs the guard
      calls of both released launchers, OpenCode's included, which has no prompt event.
  - Tests that pin the aliases, all in `tests/test_cli.py`:
    - `CliSurface::test_registry_0034` (37): the help no longer says "deprecated".
    - `CliHooks::test_canonical_dispatch_and_legacy_aliases` (169) becomes `test_canonical_dispatch_only`: `hook <event>`
      still dispatches; the event alone returns 1 and dispatches nothing.
    - `Docs::test_help_names_the_harnesses` (1261): "removed in 0.8.0" leaves the expected pieces; "aliases" joins those
      that must be absent.
    - `Docs::public_commands`: its docstring and the exclusion of the alias line.
    - `Docs::test_documented_commands_exist` (1660): `DEPRECATED_ALIASES` and its exception go; the test stays.
  - Green: `test_human_only_0056.py`, `test_cli.py`, `test_launcher_constants.py`, `test_fallback_warning.py`,
    `test_shell_hooks.py`
  - Covers: AC-1

- [x] **S3**: Print one command that runs from every layout and names no file beside the engine
  - Files: `lib/sdlc_engine/engine_record.py` (modify: `in_own_site`), `lib/sdlc_engine/lifecycle.py` (modify: the sketch;
    `import shlex` goes, `PLUGIN_ROOT` stays), `lib/sdlc_engine/approvals.py` (modify: `approve_command`, `import shlex` and
    the `PLUGIN_ROOT` import go), `lib/sdlc_engine/cli.py`, `cli_hooks.py` and `setup.py` (modify: the callers below),
    `tests/test_engine_record.py` (modify: class `Command`; imports `shlex`, `approvals`, `lifecycle`), and the tests below
  - The callers, now with separate arguments:

    | Where | Call |
    |---|---|
    | `cli.py:155`, `cli.py:170` | `human_command()`, and `.rstrip()` goes |
    | `cli.py:502` (`human_wire_command`: `init`, `setup`, `doctor`) | `human_command("setup", "--stack", stack, "--yes")` |
    | `setup.py:847` | `human_command("setup", "--stack", "auto", "--yes")` |
    | `setup.py:861`, `891`, `896`, `902`; `cli_hooks.py:88`, `96` | `human_command("setup", "--profile", name)` |
    | `setup.py:680` (today without a Python in front; `shlex` stays, line 714 uses it) | `human_command("setup", "--profile", profile)` |

    In `cli.py`, the `PLUGIN_ROOT` re-export (22) goes. The help line of `where` says "(absolute paths, no PATH lookup)", and
    the docstring of the command "need absolute paths".
  - Test first, in `tests/test_engine_record.py::Command`; 11 failures or errors on today's code:
    - `test_where_runs_from_each_layout`: the first line of `sdlc where`, from six layouts under paths with spaces: this
      checkout; the same run by a virtualenv's Python; a plugin tree; a virtualenv; a user site; a `--target` directory. The
      plugin and `--target` have a planted `bin/sdlc` and `.claude-plugin/plugin.json`, `CLAUDE_PLUGIN_ROOT` names a planted
      tree, and a planted `python3` and `sdlc` stand first on `PATH` when the line is pasted (`sh -c '<line> --version'`, from
      `/`). It prints that engine's own version, holds no `bin/sdlc`, and names the virtualenv's Python for the virtualenv
      and `approvals.PYTHON` for the other five.
    - `test_human_command`: contract 4's table with patched values. Own site directory: the running Python. Any other: the
      system's, or the running one when `/usr/bin/python3` is missing. Neither known: `python3`. An argument `a b;c` comes
      out as one quoted word, and `CLAUDE_PLUGIN_ROOT` changes nothing.
  - Tests that pin the old text; each fails on today's code once changed:
    - `tests/test_cli.py`: `terminal_command` (1090) builds the new prefix, used by
      `Where::test_first_line_is_the_terminal_command` and `Card::test_terminal_line_when_no_profile_chosen`;
      `SetupCommand::test_second_command_changes_nothing` (1047) and
      `test_agent_setup_and_writes_still_cannot_change_config` (1060) look for `<terminal_command()> setup --profile solo`.
    - `tests/test_setup.py`: `Plan::test_neutral_recipe` (129, 133) patches `engine_roots.engine_dir` to `/a path/lib` in place
      of `cli.PLUGIN_ROOT` and checks the whole line; `Owned::test_agent_creates_a_missing_config_with_init_defaults` (359),
      `test_agent_hands_the_profile_to_the_human_and_reruns_cleanly` (399, 406) and `FirstProfile.refused` (1521, five tests)
      look for `/lib setup --profile <name>`.
    - `tests/test_shell_hooks.py::ShellHooks::test_setup_hints_are_global_and_runnable` (442): checks
      `lifecycle.human_command("approve", "0001", "plan")`, the line of `sdlc where` completed, in place of `approve_command`.
  - Green: `test_engine_record.py`, `test_cli.py`, `test_setup.py`, `test_shell_hooks.py`, `test_human_only_0054.py`
    (0055's callers keep their output), `test_canonical.py` (`test_hook_cold_start_skips_renderer`)
  - Covers: AC-3

- [x] **S4**: Document it, correct the two review records, and regenerate the plugin tree
  - Files: `tests/test_human_only_0056.py` (modify: class `RuleText`), `tests/test_docs.py` (modify: `Docs0056`, `Docs0055`),
    `tests/test_canonical.py` (modify: the allowlist), and the texts below
  - Test first:
    - `RuleText::test_why`: `sdlc why G-GATE-07` names `prompt`, "(0056)", a variable after a hidden `sdlc`, the mentions
      (`the sdlc prompt hook`, `sdlc 2>/dev/null "$@"`, `which sdlc 2>/dev/null $x`, `time echo "$(which sdlc) $x"`), and the
      Edit/Write tool as the way round.
    - `Docs0056::test_aliases_gone`: the README and `COMMANDS-QUICK-REF.md` say the aliases are gone; no text says
      "deprecated and will be removed in 0.8.0" or "remain available"; the roadmap keeps only `legacy-approvals`.
    - `Docs0056::test_where_texts`: `docs/install.md` shows both forms of the line and says `<plugin>/bin/sdlc` exists only in a
      plugin install or a checkout; none of the files below says that `sdlc where` prints the plugin's path.
    - `Docs0056::test_left_open_by_0056`: the entry holds every form of `GAPS`, `an older` engine, "No live Codex", and the
      residuals of the spec's flags 1 to 4; its row is in "At a glance".
    - `Docs0056::test_changelog`: the 0056 entry names the removed aliases, `G-GATE-07`, the refused mentions, the new line
      and `sdlc repair`.
    - `Docs0056::test_review_records`: each file holds its new sentence once and not the old one, line breaks ignored.
    - `Docs0055::test_threat_row` and `test_left_open_by_0055`: the alias, the variable, `approve_command` and `human_command`
      stay named, now with "Closed by 0056".
    - `tests/test_canonical.py`: a tuple `F0056_RESOURCE_ROWS` with `M` rows for
      `lib/sdlc_engine/resources/skills/{configure,setup,using-zouj-ai-sdlc}/SKILL.md`, read by
      `test_protected_paths_untouched` and `test_resources_only_canonical_added`. Both skip without a local `main` branch, and
      the second reads commits only, so it is run once more after the commit.
  - Texts:
    - `lib/sdlc_engine/resources/defaults/rules` (17: the title lists `prompt`) and `rules.md` (`## G-GATE-07`).
    - `lib/sdlc_engine/resources/skills/`: `configure/SKILL.md` (39), `setup/SKILL.md` (78), `using-zouj-ai-sdlc/SKILL.md` (23,
      28): `sdlc where` prints the whole command. Then `make plugin` writes the root `skills/`. No canonical skill changes.
    - `README.md` 100, 160-161, 330-333, 380-381; `docs/install.md` 114-117, 213; `docs/adoption.md` 22-23;
      `docs/approver-setup.md` 38-39; `docs/roadmap.md` 164; `COMMANDS-QUICK-REF.md` 57-59, 65; `TROUBLESHOOTING.md` 12-14, 35,
      59, 166.
    - `docs/architecture.md`: the always-on list (401), the threat row (456), "Left open by 0055" (1218) and its row (541), and
      a new "Left open by 0056" entry and row.
    - `CHANGELOG.md`, Unreleased: a 0056 entry; the last sentence of 0055's, on the alias, says 0056 closed it. The 0.7.0
      entry stays.
    - *Wording:* the README, `docs/`, `COMMANDS-QUICK-REF.md` and `TROUBLESHOOTING.md` name "the alias `prompt`", never the
      two words together as inline code, and `` `sdlc ?rompt < f` `` for the glob.
    - `.aiops/0054-refuse-agent-unbind/review.md` (72) and `.aiops/0055-hidden-human-only-forms/review.md` (72), each one Edit
      with R-9's sentence. 0054's old sentence runs over two lines, so the old string holds the line break. Reviews carry no
      approval hash, and the stale-review check ignores `.aiops/`.
  - Green: `test_human_only_0056.py`, `test_docs.py`, `test_cli.py`, `test_rules.py`, `test_canonical.py`,
    `test_plugin_tree.py`, `test_shell_hooks.py`; `make plugin` twice, the second writing nothing; `bin/sdlc validate --all`
  - Covers: AC-1, AC-3, AC-5

- [x] **S5**: Verify the whole change
  - Files: none, unless a check finds something; `.aiops/0056-close-prompt-alias/plan.md` (the Deviation log)
  - Test first: no new test. Each check fails if an earlier step broke something:
    1. The full suite in a separate git worktree, not a clone, so `test_canonical.py` finds `main`. Expected: only the 18
       known local failures in `test_packaging.PackageBuild` and `test_smoke_install.SmokeScript`, green in CI (Ubuntu, Python
       3.12 only).
    2. `make lint typecheck`; `make plugin` writes nothing; `make validate`. CI's ruff is the only check for unused imports.
    3. `scripts/cold-start.py` against `main`'s `lib/`, twice: no difference beyond the noise.
    4. The changed and new test files on Python 3.9 as well: `test_human_only_0054.py`, `0055` and `0056`,
       `test_engine_record.py`, `test_guards_package.py`, `test_cli.py`, `test_setup.py`, `test_shell_hooks.py`, `test_docs.py`,
       `test_canonical.py`.
    5. The comparison with `main`'s guard from S1, if `human_only.py` changed after S1; also over the messages of
       `git log main`: none that passes today is refused.
  - By hand before the release, by the human, not blocking the merge: in a live Codex session, a hidden approval and an
    unbind are refused; the `sdlc where` line, pasted from a uv and a pipx install, runs.
  - Green: all five, with the results in the Deviation log
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A command refused today passes after the change | Low | High: a gate opens | The new readings only add an answer and never end the scan; `ENGINE_RES` and `HUMAN_SUBS` stay; 0054's and 0055's rows, the corpus, the comparison with `main`'s guard (S1) |
| An ordinary command is refused, in every repository | Medium | Medium | Only text naming `sdlc` is affected; 68 `ALLOWED` rows; `main`'s commit messages; the rule text gives the way round; stress test, 2 for the patch |
| A hidden form still gets through | High | High under `solo` | Accepted in the spec (flag 1): `GAPS` pins them and "Left open by 0056" names them; under `team` the review is the control |
| An older `sdlc` still has the alias | Medium | High under `solo` | The guard refuses the text for any version; the changelog says to upgrade, then run `sdlc repair` in each bound repo |
| The guard is slow or crashes, so every shell command blocks | Low | High | One pass, 0.20 s at the cap, CPU time tested; the deadline and the watchdog stay over it |
| The printed line fails when pasted | Low | Medium: the human can't approve from the terminal | Six layouts pasted and run in S3; a system Python older than 3.9 is documented (flag 4); uv and pipx by hand before the release |
| The printed line names something the agent wrote | Low | High | Planted files beside the engine, on `PATH` and in `CLAUDE_PLUGIN_ROOT` in S3's test; an engine inside the project is documented (question 2) |
| A script or a hook manifest calls an alias | Low | Low: exit 1 with the help | Announced in 0.7.0; no release's hooks call one; S2 runs the released launchers |
| The boundary tests in `test_canonical.py` pass in CI only because they skip | Medium | Low: a red test for the next person in a checkout | S4 extends the allowlist; S5 runs the suite in a worktree |

No migration, stored data or setting is involved.

## Rollback
- **A false positive:** a patch release that takes out the variable reading alone: `near == "any" and _could_be_sub(w)` in
  `_unbind_scan`, `_could_be_sub` and its constants, the `VARIABLE` rows and the fixtures. `prompt` stays refused.
- **A crash or a slow guard:** `git revert -m 1 <merge commit>` and a patch release. It brings the aliases and the gate that
  `prompt` opens back, so the next fix is urgent.
- **Reach:** a machine gets either with the next upgrade; Codex and OpenCode users then run `sdlc repair` in each bound repo.
  Nothing stored depends on the change.

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_human_only_0056.py::Aliases::test_unknown_command`, `test_input_is_not_read`, `test_the_payload_is_a_real_approval` | integration | An alias is an unknown command: exit 1, input unread, no file or commit changed, though the same input would open a gate |
| AC-1 | `tests/test_cli.py::CliHooks::test_canonical_dispatch_only` | unit | `hook <event>` still dispatches; the event alone doesn't |
| AC-1 | `tests/test_human_only_0056.py::Recogniser::test_hidden`, `Decisions::test_same_message_as_the_plain_command` | unit, integration | `sdlc prompt`, plain and hidden, is refused with and without `.aiops/` and in no repo |
| AC-1 | `tests/test_human_only_0056.py::Routes::test_three_harnesses`, `test_other_directories` | integration | The same through each harness's real hook entry, with no agent marker |
| AC-1 | `tests/test_human_only_0056.py::Aliases::test_released_engine_sh_still_works`, `test_released_codex_launcher_still_approves`; `tests/test_launcher_constants.py::PreF2::test_old_launchers_run` | integration | Hook files written by 0.7.x work with this engine |
| AC-2 | `tests/test_human_only_0056.py::Recogniser::test_hidden`, `Decisions::test_same_message_as_the_plain_command`, `test_a_copy_lifts_nothing` | unit, integration | A variable or a substitution after a hidden `sdlc` gets the text of plain `sdlc close` |
| AC-2 | `tests/test_human_only_0056.py::Routes::test_three_harnesses` | integration | The same under Claude Code, Codex and OpenCode |
| AC-3 | `tests/test_engine_record.py::Command::test_where_runs_from_each_layout` | integration | The line, pasted, runs its own engine from six layouts with planted files around it |
| AC-3 | `tests/test_engine_record.py::Command::test_human_command` | unit | Which Python is named; each argument is one quoted word |
| AC-3 | `tests/test_cli.py::Where::test_first_line_is_the_terminal_command`, `Card::test_terminal_line_when_no_profile_chosen`; `tests/test_setup.py::Plan::test_neutral_recipe`, `FirstProfile::test_refused_when_profile_set` | integration | `sdlc where`, the card and setup's replies print that line |
| AC-3 | `tests/test_human_only_0056.py::Decisions::test_trailer_procedure` | integration | `G-GATE-06` sends the human to commands that exist |
| AC-4 | `tests/test_human_only_0056.py::Decisions::test_as_before`, `Recogniser::test_allowed_and_gaps`, `test_an_unbind_keeps_its_own_answer` | integration, unit | Refused commands stay refused, ordinary scripts pass, an unbind keeps its message |
| AC-4 | `tests/test_human_only_0054.py`, `tests/test_human_only_0055.py`, `tests/test_conformance.py` | unit, integration | Every earlier decision but R-6's nine rows is unchanged, the corpus included |
| AC-4 | `tests/test_human_only_0056.py::Recogniser::test_bounded_at_the_cap`, `test_only_where_sdlc_shows` | unit | Bounded cost; only text naming `sdlc` is newly refused |
| AC-5 | `tests/test_human_only_0056.py::RuleText::test_why` | integration | `sdlc why G-GATE-07` says what is refused and how to reword |
| AC-5 | `tests/test_docs.py::Docs0056`, `Docs0055`; `tests/test_cli.py::Docs::test_documented_commands_exist`, `test_help_names_the_harnesses` | unit | Help, README, threat model and changelog say the aliases are gone and what stays open; the two reviews say what CI runs |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-31 | Review round 3 | No engine change. Three forms are now pinned and documented: a lookup with a word after `sdlc` and the package's name under `pipx run` (both open, as on `main`), and a line that starts with `sdlc` in backquotes and then another word in backquotes (a new false positive). | The third review found them named nowhere. Whether pipx starts the engine by the package's name wasn't tried: it isn't installed here. | round 3's commit |
| 2026-12-31 | S1 | None in the logic: the sketch's functions and constants as written, and no expectation was edited. Red as predicted: 98, 301 and 27 failures. The one-off comparison with `main`'s `_unbinds`: 2,400,000 texts, 11,350 refused by the old code, 0 answers changed. Where the old answer was empty, 25,104 are now `HUMAN_FORM`, all naming `sdlc`. None of `main`'s 1,603 commit messages is newly refused. | The result S1 asks for. Seeds 5600 to 5623, 100,000 texts each. | S1's commit |
| 2026-12-31 | S1 | Three texts differ from the sketch: the docstrings of `_unbinds` (words and line breaks) and `_human_only` ("0055 and 0056: … the six"), and where the reason of `G-GATE-07` is split between two source lines; the message itself is the plan's. | Lines within 120 characters, and a docstring that would have been out of date. The fixture hashes are of this text. | S1's commit |
| 2026-12-31 | S2 | None in the code. `Aliases` was red as predicted: 15 failures. In `test_cli.py`, two tests that the step doesn't list were red too, `CliSurface::test_help_lists_the_version_flag` and `Docs::test_command_count_in_docs`; their text didn't change. | Both count the commands through `Docs::public_commands`, which no longer skips the alias line, so they saw 24 commands until that line went. | S2's commit |
| 2026-12-31 | S3 | None in the logic. `Command` was red as predicted (11), and so was each updated test (14 more). Three small differences: the docstring of `human_command` breaks its lines elsewhere; `test_user_site` loses its own `import shlex`; `test_neutral_recipe` checks the line with its indent, through a `prefix` variable. | Lines within 120 characters; the file now imports `shlex` at the top. | S3's commit |
| 2026-12-31 | S4 | One text beyond the step's list: the module map's row of `engine_record.py` in `docs/architecture.md`, which said that a hook loads it only to word a refusal. `Docs0056` has two tests more, `test_module_map` and `test_human_only_lists`. | S3 made that row wrong: `where`, `status`, `setup` and two hooks load the module to print the line. | S4's commit |
| 2026-12-31 | S4 | `docs/install.md` names `uv tool install` and not pipx for the virtualenv form; "Left open by 0056" and the changelog name pipx. `COMMANDS-QUICK-REF.md` says "the deprecated direct aliases … are gone". "Left open by 0056" describes `sdlc pro?pt` and the script in words, and `test_left_open_by_0056` reads the other rows from `GAPS`. | Two tests that the step doesn't list, both unchanged: `test_standalone_install_methods` refuses the word pipx there, and `test_cli_and_hook_surface_documented` needs the word "deprecated". For `sdlc pro?pt`, finding 3 above. | S4's commit |
| 2026-12-31 | S4 | `test_docs.py` imports `re` at the top, and its three local imports of it go. | The new class needs it too. | S4's commit |
| 2026-12-31 | S5 | Two comments changed, in `engine_record.py` and `engine_roots.py`: a hook also loads `engine_record` to print the human's command. | S3 made them out of date; S4 found it. | 7f1ee0e |
| 2026-12-31 | S5 | None in the checks. Full suite at 7f1ee0e in a worktree: 2,009 tests, only the 18 known local failures. `make lint typecheck` (without ruff), `make plugin` without drift, `make validate`, and the approval audit against `main` pass. Cold start, twice, new against `main`: guards 79.5 and 79.5 ms against 79.3 and 79.4, CLI 81.7 and 82.2 against 83.2 and 83.4. The ten listed test files on Python 3.9.25: 618 tests, 0 failures. `guards/` hasn't changed since S1, so check 5's comparison is S1's. | The results S5 asks for. | S5's commit |
| 2026-12-31 | S1, review round 1 | `_unbind_scan` differs from the sketch in where a command starts. (1) `RUNNERS` leaves out the shell keywords, except `coproc`, which may be followed by a name: after `then`, `do`, `{` or `!` only the next word starts a command, as contract 1, step 6, says. (2) A redirect before the command, with its descriptor, and an assignment in any form (`A+=1`, `A[0]=1`, `A=()`, `A=$(pwd)/x`) leave the command start in place: a bracket count (`level`, `held`) and a new constant, `SETS_RE`. (3) `su`, `runuser`, `script` (all in `TEXT_RUNNERS`) and `chroot` count as wrappers. (4) `$(which sdlc \| head -1)` counts as `sdlc` where a command starts (`piped`). (5) The target `>$(f)` no longer clears the note. New tests: `STARTS` (40), `WRAPS`, 32 more rows in the other lists, and `BY_HAND`; 252 failures before the code. | The review: ordinary commands after a keyword were refused (AC-4), and hidden forms passed (AC-2). (5) was found by the comparison below. | Review round 1's commit |
| 2026-12-31 | S1, review round 1 | The comparison with `main`'s `_unbinds`, run again: 3,551,200 texts, 40 % of them from S1's token lists. `main` refuses 24,490, and none of those answers changed. All 107,775 new refusals are `HUMAN_FORM` and name `sdlc`; none of the 1,603 commit messages is newly refused. Against 8281f74, 841 texts are no longer refused: 837 because a keyword isn't a wrapper any more, and 4 malformed ones with a keyword in argument position. Among the 837's kind are also three gaps that a keyword before them used to close by accident: a `case` arm, `find -exec` and `python3`, pinned in `GAPS`. | `human_only.py` changed after S1 (S5, check 5). | Review round 1's commit |
| 2026-12-31 | S1, review round 1 | Two leftovers of the first version stay, both after an assignment with text after its substitution: `A=$(pwd)/x sudo -u $(id) me $(which sdlc) $x` passes (`GAPS`), and `A=$(pwd)/x echo "$(date) $(which sdlc) $x"` is refused (`MENTIONS`). | Closing the first properly frees the second, and this round may free nothing but the keyword's false positives. | Review round 1's commit |
| 2026-12-31 | S4, review round 1 | The texts say more than the step lists: the Codex launcher that the agent can run by hand is open, for the next intent, before the release (`docs/architecture.md`, three places, and the changelog); `sudo cp $(which sdlc) $dir` and its way round; the quick reference has 23 commands; the configure skill gives the preview's line, not a template; the install guide names a system-wide install. `test_rules.py` no longer pins that template, `test_command_count_in_docs` reads the quick reference too, and `test_released_engine_sh_still_works` first checks that the comment it removes is there. The two old reviews are only re-wrapped. | The review. The human decided on the launcher: the next intent. | Review round 1's commit |
| 2026-12-31 | S5, review round 1 | ruff is on this machine after all, at `~/anaconda3/bin/ruff` (0.15.1; CI has 0.6.9): `ruff check --no-cache` passes. Never `ruff format` or `--fix` here: they would rewrite the repository. The full suite wasn't run again in this round, only the listed test files. | "Without ruff" in the rows above was wrong. | Review round 1's commit |
| 2026-12-31 | S1, review round 2 | A correction to round 1's row on the two leftovers: the state left by a substitution with text after it didn't stay in its own command. `D=$(mktemp -d)/repo`, and `echo "$(date) $(which sdlc) $x"` on the next line, was refused; `echo $(pwd)/x; time $(true) $(which sdlc) $x 0001 plan` passed. Both leftovers are closed now: the `GAPS` row is in `VARIABLE`, the `MENTIONS` row in `ALLOWED`. | The review. Ordinary scripts of two lines were refused (AC-4). | Review round 2's commit |
| 2026-12-31 | S1, review round 2 | `_unbind_scan` follows brackets with one stack, `opened`, in place of two mechanisms: `sub`, `after`, `closed`, `piped`, `level`, `tick` and `held` go, `seen` and `opened` come, and a constant, `PART_RE`. The answers of 0054 and 0055 are read as before. Newly passing: what follows in the next command or line, and an array's elements. Newly refused: a lookup inside a lookup, `$(readlink -f $(which sdlc)) $x`, and one with a line end or a space before its `)`. A new argument, `split`: in the reading that still has its continuations, a line end starts no command, so `install -m 755 \⏎ "$(which sdlc)" "$dest"` passes. Failing first: 64 in `Recogniser`; the three rows for a continuation and for `&` inside an array came with the second pass, after the scripts below had shown them refused. | The review, and the scripts of the next row. | Review round 2's commit |
| 2026-12-31 | S1, review round 2 | Checks run once. Against `main`'s `_unbinds`, 3,035,400 random texts: none of its 31,349 refusals changed, no exception, and all 94,368 new refusals are `HUMAN_FORM` and name `sdlc`. None of the 1,603 commit messages is newly refused. 89 written scripts, and 79 tracked shell, workflow, make and `bin/` files, each also inside a heredoc: `main` allows 192 of the 247 texts, and five of those are refused now, all of kinds the rule text names (`sudo cp` and `sudo install`, `bash -c "echo …"`, a script's `exec "$(command -v sdlc)" "$@"` in a heredoc, `ls sdlc 2>/dev/null $x`). At most 0.20 s of CPU at the cap. | `human_only.py` changed (S5, check 5). | Review round 2's commit |
| 2026-12-31 | S1, review round 2 | Left open and pinned in `GAPS`: a quoted or escaped space in a value before the command, `$'sdlc' $x`, text glued to the substitution, and one gap that `split` opens, a command after an escaped backslash at a line's end. | Each value form needs a reading of its own. Reading `$'sdlc'` would also refuse 0055's `$'sdlc' $'approve'`, which R-6 keeps. The human accepted that rare spellings stay open; an ordinary script refused is the worse error. | Review round 2's commit |
| 2026-12-31 | S4, review round 2 | "Left open by 0056" names each class with one example, no longer every row of `GAPS`, and `test_left_open_by_0056` checks those. The test on the Codex launcher now judges the command with the engine arguments of the bound `.codex/hooks.json`; without them the launcher does nothing. The threat model and the changelog say the same of it: by the code it opens a gate; the opening wasn't run. The quick reference lists the 23 commands of the help, `hook` included, and `legacy-approvals` apart. | The review. | Review round 2's commit |
