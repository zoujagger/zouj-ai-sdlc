---
id: 0023
title: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups
status: Approved
risk: high             # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T12:46:36Z
approved-via: cli
approved-sha256: 4e1e6f8f9a620d4c42b22263996688f537451a66b91ba053e5180772c74ed1f4
---

# Spec: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md (second of three intents: 0022 core + read and
     file guards, 0023 bash/deploy/tests guards, 0024 a second agent adapter). The intent's five open questions were
     settled by zoujagger on 2026-12-01 and are written below as decisions: the recorded corpus first (R-1), the two
     non-guard hooks as thin adapters (R-7), the glob bound's shape and limits (R-8), the flaky test's replacement
     (R-10), guard-deploy's cap and regexes kept (R-4). The spec's nine open questions were settled by zoujagger on
     2026-12-01 (see Open questions): the linear deploy scanner (R-4), the bounded walk of 1,024 entries (R-8), the
     stop-verify loop guard (R-7), the reviewers, the latency measure, the deferrals and Known gaps, the G-FAIL-02
     wording. Risk is high: guard-bash and guard-deploy run on every Bash call in every repo, and a regression fails
     open on secrets, force-push, history and production deploys. -->

## Summary
`guard-bash.sh`, `guard-deploy.sh` and `guard-tests.sh` still decide in bash on top of `hooks/lib.sh`, which keeps a
second copy of path resolution and pattern-list matching next to the core's `paths.py` and `lists.py`, and
`post-edit-format.sh` and `stop-verify.sh` source the same file. This change moves the three guards' rules into the
governance core (`decide(ToolCall)`) behind the Claude Code adapter, makes all five scripts thin fail-closed shell
adapters, and deletes `lib.sh`. Every call gets the same verdict, rule id and message as today, proven against a
corpus recorded on `main` before anything moves; a decision may only become stricter, and each such change is logged.
It also closes 0022's two MEDIUM security follow-ups (the bash secret scan's glob walk now stops after 1,024
directory entries per glob or 5 s and blocks with `G-FAIL-03`, well before the 60 s hook timeout; a template-named link such as
`keys.pub` → `~/.ssh` gets `G-SEC-06` on Grep and Glob) and replaces the flaky wall-clock ratio test in
`TestLockForms` with a deterministic check (intent: Desired outcome).

## Requirements
- **R-1: the recorded corpus first** (decision 1).
  - Before any rule of the three guards moves, `tests/guard_corpus.py` records guard-bash, guard-deploy and
    guard-tests **on `main`** into `tests/fixtures/guard-corpus.json`, as 0022 did for guard-read and guard-files:
    for every payload, the script's exit status, its stderr's `[rule id]` and its stderr (paths turned back into
    placeholders). The 217 existing entries are kept unchanged.
  - It holds at least the payloads of the existing guard-bash, guard-deploy and guard-tests tests
    (`tests/test_shell_hooks.py`), plus cases for: every rule id each guard reaches (guard-bash: `G-BASH-02` to
    `G-BASH-07`, `G-MERGE-03`, `G-MERGE-04`, `G-SEC-03`, `G-ENV-01`, `G-ENV-03`, `G-ENV-04`, `G-ENV-05`, `G-TEST-01`,
    `G-TEST-02`; guard-deploy: `G-DEPLOY-01` for each of its five patterns, `G-DEPLOY-02`; guard-tests: `G-TEST-01`,
    `G-TEST-02`) and each `G-FAIL` cause they can reach (`G-FAIL-02`, `G-FAIL-03`, `G-FAIL-05`, `G-FAIL-06`);
    initialized and plain repos (the rules gated on `.aiops/`); an `.aiops/config/allowed-commands` allowance for
    each heuristic rule (`G-ENV-03`, `G-BASH-07`) and one that must not lift a non-heuristic rule; the test lock on
    and off, with `..`, `//`, `.` and symlinked forms, the lock file itself and project `test-paths`; quoted,
    backslashed and whitespace-folded commands; a word over 4096 bytes; a command over 65,536 bytes; and the order in
    which two matching rules report (the first one in today's script wins).
- **R-2: the bash rules** (today's `guard-bash.sh`), decided in the core.
  - Same normalisations (whitespace folded; the quote- and backslash-free form for the rules that use it), the same
    patterns and the same order, so the first matching rule reports as today. The safety and secret rules run in
    every repo; `G-MERGE-03`, `G-MERGE-04`, the allowance lookup and the test-lock rules only in an initialized repo
    (`.aiops/` on disk or tracked in git).
  - Heuristic rules consult `rules.allowed` (exact command, one rule per entry) only on the block path; every other
    rule still runs.
  - The secret-read scan (`secret_scan.check_shell`) runs in-process, with the core's `ListSet`; an unusable
    `secret-paths` list or a failure of the scan → `G-FAIL-03` with today's text.
  - Under the test lock, each word is bounded at 4096 bytes (`G-FAIL-05`, naming the word) before it is matched
    against `test-paths` (plugin list required, project list optional, `G-FAIL-06` when unusable) as written and with
    `..`, `.` and `//` removed from the root.
- **R-3: the test-lock rules** (today's `guard-tests.sh`), decided in the core: only while
  `.aiops/state/test-lock` exists; a raw path over 4096 bytes → `G-FAIL-05` before any other work; the path as
  written, its lexical form and its physical form (relative to the resolved root, through `core/paths.py`) are each
  checked, and any one blocks: the lock file itself → `G-TEST-01`, a `test-paths` match → `G-TEST-02`; a path that
  can't be resolved → `G-FAIL-05`; an unusable list → `G-FAIL-06`.
- **R-4: the deploy rules** (today's `guard-deploy.sh`, decision 5), in every repo:
  - Bash: the command, whitespace folded and quotes and backslashes removed, over **65,536 bytes** → `G-FAIL-05`
    before any pattern runs, with today's message; then the five patterns (`make … ENV=prod`, `gh workflow run …
    deploy … env=prod`, the two tool forms, `vercel … --prod`) **byte for byte**, any match → `G-DEPLOY-01`.
  - MCP tools matching `mcp__.*deploy.*`: the lowercased `tool_input` matching the production pattern →
    `G-DEPLOY-02`.
  - **The evaluator (decided, spec OQ 7):** the five regex strings stay byte for byte as reference constants in
    `rules/deploy.py`; they are evaluated by a linear-time scanner, not by Python `re` (cubic on these patterns). Tests
    prove exact equivalence against real bash `[[ =~ ]]` (each constant, on the corpus and on generated commands) and
    bound the scanner's worst case at 65,536 bytes under 1 s.
- **R-5: the adapter and the port.** The Claude Code adapter (`adapters/claude_code.py`) maps the fields each script
  reads today (Bash `tool_input.command`, an MCP tool's whole `tool_input`, Edit/MultiEdit/Write `file_path`) into a
  `ToolCall`; 0022's R-1 still holds (no module under `core/` reads `tool_name`, `tool_input`, a `CLAUDE_*` variable
  or the environment; `decide()` never raises: an internal failure is `G-FAIL-05`), and the AC-1 AST test covers the
  new modules. Input that isn't a JSON object → `G-FAIL-02`. Messages keep the hook names `guard-bash`,
  `guard-deploy`, `guard-tests` (and `zouj-ai-sdlc` for `G-FAIL-03`).
- **R-6: the guard shell adapters.** `guard-bash.sh`, `guard-deploy.sh` and `guard-tests.sh` become adapters like
  0022's `guard-read.sh`: at most 25 lines, no `lib.sh`, no jq; `/usr/bin/python3` when executable else `python3`,
  with `-I`; exit 0 or 2 passed through, any other status or no python3 → `G-FAIL-04`; TERM, INT, HUP →
  `G-FAIL-05`; exit 0 only when the Python adapter returned 0. `hooks/hooks.json` is unchanged.
- **R-7: `lib.sh` removed; the inner-loop hooks** (decision 2).
  - `hooks/lib.sh` is deleted; no file in `hooks/`, `bin/`, `lib/` or `templates/` sources or names it.
  - `post-edit-format.sh` and `stop-verify.sh` stay thin fail-closed shell adapters that delegate to the Python
    engine for what they took from `lib.sh` (`aiops_enabled`, `hook_profile`, `json_get`); no new shared shell file.
  - Their behaviour is unchanged: dormant without `.aiops/`; `SDLC_HOOK_PROFILE` (`strict`: a format failure blocks;
    `spike`: a lint failure doesn't block, and stop-verify skips unless the test lock is set); `stop_hook_active`
    lets a second consecutive stop through; `SKIP_STOP_VERIFY=1`; no `make` → skip with today's message; nothing
    changed outside `.aiops/state` and no lock → skip; a red `make check` → `G-STOP-01` with the last 60 lines; a
    green one releases the test lock with today's message; format and lint output cut to the last 30 lines.
  - If the engine can't run (no python3, an exit other than 0 or 2, a signal), they exit 2 with `G-FAIL-04` instead
    of silently skipping (stricter, logged under R-11).
  - **stop-verify's loop guard (decided, spec OQ 2):** without `.aiops/` (tested in shell first) it skips and needs no
    python3; otherwise, when the engine can't run, it blocks once with `G-FAIL-04` and lets the stop through when the
    raw payload shows `"stop_hook_active": true`, matched in shell (a regex in a variable), so a broken python3
    can't loop the stops.
  - Tests that compare the core against `lib.sh` (`tests/test_core.py` `Paths`, the differential against
    `real_path`) keep their cases as recorded expected values, so the coverage stays when `lib.sh` is gone.
- **R-8: the glob bound in the bash secret scan** (decision 3; 0022 review round 3, follow-up 2).
  - **The walk itself is bounded (decided, spec flag 2):** in `secret_scan.py`, a glob word's expansion (`_expand`,
    today `glob.glob`) runs on a bounded directory walker that stops after **1,024 directory entries traversed per
    glob**; one more entry blocks with `G-FAIL-03`. A deep glob that matches nothing (`/*/*/*/*/*/nomatch*`) fails
    fast the same way.
  - The walker and the directory listings of `ancestor_hit` (`os.scandir`) read the call's **shared deadline on every
    entry** (not after the expansion), at most **5 s** per call, on the same clock as the lists' 10 s; past it →
    `G-FAIL-03`.
  - Both apply wherever the scan expands or lists: guard-bash's shell scan and guard-read's Grep/Glob search scan.
  - The `G-FAIL-03` block names the offending glob (the word, shortened to 200 bytes) and which limit was hit, and its
    procedure says to narrow the glob; `defaults/rules.md` documents both limits.
  - A command whose glob walk today traverses more than 1,024 entries and was allowed is now blocked, including a
    glob over a directory of more than 1,024 entries where few match (stricter, logged).
- **R-9: a template-named link is no exemption** (0022 review round 3, follow-up 1). In `core/rules/read.py`
  `_check`, template-ness (`secret_template`: `*.pub`, `.env.example`, `.env.sample`, `.env.template`) is decided
  **per form**: the directory probe `<form>/x` is added for the path as given, its physical form and its
  lexical-then-physical form unless **that form's own** relative path is a template. A Grep or Glob on `keys.pub` or
  `.env.example` that resolves to a secret directory (`keys.pub` → `~/.ssh`) blocks with `G-SEC-06`, as the same link
  under a plain name does; a real `*.pub` file or `.env.example` file is still allowed. A corpus or core test holds
  both link names (stricter, logged).
- **R-10: no timing flake** (decision 4). In `TestLockForms` (`tests/test_shell_hooks.py`),
  `test_dotted_tokens_cost_like_plain_ones` and its sibling timing test `test_guard_bash_many_dotted_tokens_are_quick`
  no longer assert a ratio of wall-clock runs. Each becomes either a deterministic work-count check (no wall clock)
  or an absolute ceiling over the median of several runs, chosen in the plan, such that it passes on every run of a
  loaded CI runner and still fails on the regression it was written for (0020 S41: per-`..`-token work, a subshell or
  resolution per token, that makes 3000 `../x<i>` tokens cost several times 3000 plain ones under the test lock).
  The plan shows each fails against a reintroduced per-token cost. Wall-clock tests outside `TestLockForms`
  (`tests/test_shell_hooks.py:219`, `tests/test_guards.py:1306` and `:1795`) stay as they are (decided, spec OQ 4)
  unless one flakes during this intent's runs; such a flake is fixed the same way and logged.
- **R-11: same decisions, same messages.**
  - After the move every corpus entry (old and new) gives the same exit status, rule id and stderr; every existing
    test that asserts a verdict of the five hooks passes unchanged.
  - Tests of bash mechanics that no longer exist (a jq stub, a `realpath` stub, Bash 3.2's status 0, `lib.sh`
    sourcing) are replaced by core or adapter tests of the same cause.
  - **A stricter decision is allowed only where today's scripts fail open or where R-7, R-8 and R-9 say so**, and
    each is logged in the plan's Deviation log; a looser one is a defect.
  - Every block keeps its reason, its procedure and its `sdlc why` entry.
  - **`G-FAIL-02` (decided, spec OQ 9):** 0022's `WORDING_MAY_CHANGE = {"G-FAIL-02"}` applies to the three guards
    (main's text names jq); and guard-tests with the lock off now parses first and blocks unparseable input with
    `G-FAIL-02` where main allowed it unread (stricter, logged).
- **R-12: performance.**
  - **Latency:** the median wall time of 20 Bash payloads through guard-bash and through guard-deploy, and of 20
    Write payloads through guard-tests (lock off and on), is no higher than through `main`'s scripts on the same
    machine (measured in the plan's verification, recorded in the log, as 0022 R-9). guard-deploy is measured alone
    first; if Python's start can't match jq's, the measure for it is the slowest of the three parallel Bash hooks
    (decided, spec OQ 3).
  - **Bounded:** the 4096-byte word and path bounds, the 65,536-byte command bound and R-8's limits hold; the core's
    10 s list deadline (`core/lists.py` `DEADLINE`) is unchanged.
- **R-13: docs and rules.** `docs/architecture.md` (the hook table, the core diagram and module list, "the other
  guard-*.sh move onto the core in 0023" removed, the threat-model rows naming `lib.sh` or the bash guards, the
  hook-timeout sentence now true for the shell scan); `docs/enforcement.md`; `defaults/rules.md` (`G-FAIL-02`: no
  hook uses jq; `G-FAIL-03`: the glob limits; `G-FAIL-04`: every hook script; `G-FAIL-05`); the CHANGELOG's
  `[Unreleased]` (jq no longer used; python3 ≥ 3.9 required for Bash calls and the inner-loop hooks; the stricter
  decisions of R-7 to R-9). `docs/architecture.md`'s Known gaps gain (decided, spec OQ 5, 6, 8): the engine's own
  unbounded `glob.glob` in `guards._expand` and `_protected_files_under` (through `engine.sh pre-bash`, every repo);
  the shell scan's `secret_hit` keeping the template-name exemption and following no links (`ln -s ~/.ssh k;
  cat k/config`); and the remaining `machine.globs`/`glob_hit` matcher next to `core/lists.py`. Each is for a later
  intent.
- **Non-functional:** stdlib only, Python ≥ 3.9; test-first (the corpus and each failing case before `lib/` or
  `hooks/` change); `make check` and `make validate` pass; the shell adapters pass `bash -n` and their tests under
  Bash 3.2 (Docker `bash:3.2`) and bash 5; hook regexes stay in variables where shell remains.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given the corpus recorded on `main` for guard-bash, guard-deploy and guard-tests, when each payload runs
  through the new adapters, then the exit status, rule id and message equal the recorded ones (or a logged stricter
  one, R-11), and the existing verdict tests of the five hooks pass unchanged.
- **AC-2**: Given the change, when `hooks/` is inspected and the hooks run, then `lib.sh` is gone and nothing sources
  it, each of the five scripts is a thin adapter that exits 2 with a `G-FAIL` block when the engine can't run, and
  formatting, linting and the definition-of-done check behave as before in every profile.
- **AC-3**: Given a Bash command whose glob expands to a huge tree (`grep -l zz /*/*/*/*/*/*; cat ~/.ssh/id_ed25519`),
  when guard-bash checks it, then it blocks with `G-FAIL-03` naming the glob after at most 1,024 directory entries
  traversed per glob or 5 s, well before Claude Code's 60 s hook timeout, instead of letting the call through; a deep
  glob that matches nothing (`/*/*/*/*/*/nomatch*`) fails as fast.
- **AC-4**: Given a link with a template name to a secret directory (`keys.pub` → `~/.ssh`, `.env.example` → a
  secret directory), when Grep or Glob targets it, then the call is blocked with `G-SEC-06`, as the same link under a
  plain name is, while a real `*.pub` or `.env.example` file is still allowed.
- **AC-5**: Given the suite on a loaded runner, when `make check` runs repeatedly, then the `TestLockForms` timing
  tests give the same result every run and still fail when a per-`..`-token cost is reintroduced; and the latency
  medians of R-12 are recorded and no higher than `main`'s.

## Data model
None (no changes)

## API contracts
- **Hook contract (unchanged):** `hooks/hooks.json` keeps its entries, matchers and the Stop entry's 600 s timeout;
  stdin hook JSON → exit 0 (allow) or 2 (block, `BLOCKED [<id>] by <hook>: <reason>` and a `Procedure:` line ending in
  the rule's `sdlc why` pointer, on stderr). Rule ids, hook names (`guard-bash`, `guard-deploy`, `guard-tests`; `zouj-ai-sdlc` for
  `G-FAIL-03`) and messages are those recorded in the corpus [AC-1]. Changes, each logged: `G-FAIL-02` no longer names
  jq (0022's `WORDING_MAY_CHANGE`, `tests/test_core_parity.py:18`); no python3 is `G-FAIL-04` in all five scripts
  where it was `G-FAIL-02`/`G-FAIL-03` or a silent skip [AC-2]; `G-FAIL-03` names the word and the limit [AC-3].
- **Internal entry, extended:** `python3 -I` running `sdlc_engine.adapters.claude_code.main(argv)` from the plugin's
  `lib/`, as `guard-read.sh` does. `argv[0]` gains `bash`, `deploy`, `tests` (guards: exit 0 or 2) [AC-1] and
  `post-edit-format`, `stop-verify` (inner-loop hooks: exit 0 or 2, their messages unchanged) [AC-2]. Not an `sdlc`
  subcommand, so G-GATE-07 is unaffected; an agent running it by hand only gets a decision about its own payload.
- **Port, extended** (`core/model.py:39`, `core/port.py:50`) [AC-1]:
  - `ToolCall.action` gains `shell` (a Bash command: `content` is `tool_input.command`) and `mcp` (an MCP tool:
    `content` is `tool_input` serialised as jq's `tojson` gave it, compact, non-ASCII kept). `ToolCall` gains `tool`
    (the tool's name, default `""`), used only in `G-DEPLOY-02`'s message.
  - `port.RULES` is keyed by `(hook, action)`, not action alone, because two guards decide the same Bash call:
    `(guard-bash, shell)` → `rules/bash.py`, `(guard-deploy, shell|mcp|other)` → `rules/deploy.py` (`other`: any other tool, allowed as today),
    `(guard-tests, write)` → `rules/tests.py`, beside 0022's read and files entries. An unknown pair stays `G-FAIL-05`.
  - For `shell`, `ToolCall.cwd` is the payload's `cwd` (else the project root), as `secret_scan._main` took it
    (`secret_scan.py:220`); `project_root` stays `CLAUDE_PROJECT_DIR`, else `$PWD`.
- **Normalisation contract** (what the corpus pins) [AC-1]: the command loses its trailing newlines (bash `$(…)`), then
  ASCII whitespace runs become one space (`tr -s '[:space:]' ' '`, byte-based); `u` drops `"`, `'` and `\`.
  guard-deploy keeps the trailing space its pipeline adds (`json_get | tr`), so its 65,536-byte test and its quoted
  command match main's byte for byte; MCP arguments are lowercased **ASCII only**, as `tr '[:upper:]' '[:lower:]'` does.
  A NUL in the command is dropped, as bash drops it; bash's warning line isn't reproduced (logged).
- **Secret scan** (`secret_scan.py`) [AC-3]: `check_shell(cmd, cwd, root, pats, home=None, deadline=None)` expands
  `~` and `$HOME` with `home` (the core's `call.home`, as `check_search` already does) and stops after 1,024 directory
  entries traversed per glob or at `deadline` (5 s, on the call's shared clock, read per entry); either raises a new `errors.ScanBounded(word, limit)`, which the bash and
  read rules render as `G-FAIL-03`. `main()` (the stdin entry `lib.sh` used) loses its
  last hook caller; the plan removes it or keeps it only for `tests/test_guards.py:1102`.
- **Read rule** (`core/rules/read.py:56`) [AC-4]: the `<form>/x` probe is decided per form; no signature changes.

## Security & data-leak flags
- ⚠️ **A parity gap fails open on the always-on safety guards** (guard-bash's secret scan and G-BASH-02..07,
  G-ENV-01/04/05; guard-deploy's G-DEPLOY-01/02, both in every repo). Mitigation: R-1's corpus is recorded on `main`
  and committed green before any rule moves; it holds every rule id, the plain and initialized repo, the allowance and
  the lock forms; `test_core_parity.py` replays it; a looser result is a defect (R-11). **G-GATE-07's hook-feeding
  forms and every engine rule do not move:** they stay in `guards.check_bash` behind `engine.sh pre-bash`
  (`cli.py:1189`), which this change doesn't touch; R-8 changes only `secret_scan.py`, which `check_bash` doesn't
  import. (zoujagger)
- ⚠️ **Python's `re` turns guard-deploy's patterns from quadratic into cubic, past the 60 s timeout** (fail open).
  Measured here: `re_tools` (`guard-deploy.sh:66`) on `az up ` repeated, no match: Python 6.6 s at 4 KB (so hours at
  the 65,536-byte cap) against bash's 0.06 s at 4 KB and 13 s at 64 KB. The overlapping short tokens (`az`, `eb`, `up`)
  between two `[^;&|]*` gaps make the backtracking search cubic; the cap doesn't bound it. guard-bash's single-gap
  patterns (`re_force_push`, `re_cred_print`, `re_echo_secret`) are quadratic in Python, as in bash (0.18 s at 16 KB),
  and guard-bash has no length cap (the 0020 residual). Mitigation: the pattern **texts** stay byte for byte as module
  constants (R-4), and `rules/deploy.py` evaluates them with a linear scanner (each pattern is literal alternations
  joined by `[^;&|]*` gaps, so the earliest end of each part, found with `str.find` inside one `;&|`-free run, decides
  the match; P's trailing `[^a-z]` may be the delimiter, as in `kubectl prod;apply`). A differential test runs each
  constant through bash `[[ =~ ]]` and the scanner on the corpus and on generated commands, and a test bounds the worst
  case at 65,536 bytes under 1 s. guard-bash's patterns keep `re`, with the corpus's longest commands timed against
  main (R-12). (zoujagger, decided 2026-12-01: the scanner is the evaluator, the texts are reference constants; R-4)
- ⚠️ **python3 becomes a single point of failure for every Bash call, MCP deploy tool and inner-loop hook.** For Bash
  it already is (the secret scan, `G-FAIL-03`; `engine.sh pre-bash`, `G-FAIL-04`); new are MCP deploy tools (jq alone
  sufficed) and `post-edit-format`/`stop-verify` in initialized repos. Mitigation: no python3, an exit other than 0
  or 2, or a signal blocks (`G-FAIL-04`/`G-FAIL-05`); `/usr/bin/python3` before PATH; `-I`. The two inner-loop
  adapters test `.aiops/` in shell first (`engine.sh`'s two lines: `-d "$root/.aiops"` or `git ls-files -- .aiops`),
  so a repo without `.aiops/` never needs python3 for them and they stay dormant there. (zoujagger)
- ⚠️ **stop-verify failing closed could loop** (open question 2). A Stop hook's exit 2 makes Claude continue; with a
  broken python3 the engine can't read `stop_hook_active`, so every stop would block. Mitigation (decided, R-7): the
  shell adapter blocks once with `G-FAIL-04`, and lets a stop through when the raw payload matches
  `"stop_hook_active"[[:space:]]*:[[:space:]]*true` (a regex in a variable, as `engine.sh` matches the setup command).
  That allows only what today allows (a second consecutive stop), so it is never looser. A Stop that times out (600 s)
  is Claude Code's non-blocking error, as today. (zoujagger)
- ⚠️ **A planted module or program.** The adapters import only from the plugin's `lib/` (from `CLAUDE_PLUGIN_ROOT` or
  the script's directory), never the cwd (`-I`). `rules.allowed` (it imports `machine`) is imported only on a heuristic
  rule's block path. The inner-loop hooks run `make` and `git` from PATH as today (the repo's own commands, by design);
  the engine starts them with an argument list, no shell. (zoujagger)
- ⚠️ **The glob bound is a DoS fix and a new false-positive source** [AC-3]. Fix: depth 6 ran past 115 s on main.
  The walk must be bounded, not only the results: `glob.iglob('/*/*/*/*/*/nomatch*')` yields nothing while it lists
  272k directories, and `glob` reads each directory whole before yielding, so `secret_scan` gets its own walker
  (`os.scandir` per segment, `fnmatch` per name, `glob`'s hidden-file rule) that reads the deadline per entry and
  counts each entry it traverses (decided: 1,024 per glob, R-8). One clock per call: the scan's 5 s ends no later
  than the lists' 10 s (`lists.py:23`), so a Bash call ends by about 10 s plus the tokenizer. False positives: a word
  whose glob walk traverses more than 1,024 entries (`cat src/*.py` in a directory of over 1,024 entries, even if few
  are `.py`; `rm build/*`) now blocks; `ls`, `echo` and the other harmless
  commands are never expanded. The message names the word and says to narrow it. Watch `sdlc feedback`. (zoujagger)
- ⚠️ **The template-link fix** [AC-4]: only a link changes (a form whose own name is a template keeps its exemption,
  so a real `id.pub` or `.env.example` file is allowed). New blocks: a template-named link or directory whose
  physical form is a secret directory. The shell scan's `secret_hit` keeps the name-based exemption and resolves no
  links (`ln -s ~/.ssh k; cat k/config` passes it today); open question 8. (zoujagger)
- ⚠️ **The deadline against Claude Code's 60 s hook timeout.** A guard past the timeout lets the call through. Bounds
  after this change: guard-deploy linear under 65,536 bytes; guard-tests 4096-byte paths and the 10 s list deadline;
  guard-bash 5 s scan and 10 s lists on one clock, but its regexes and tokenizer are unbounded in the command's length
  (residual, as on main; `docs/architecture.md` says so). The engine's own expansion (`guards._expand`,
  `guards.py:1071`, run by `engine.sh pre-bash` for G-FILE-05 in every repo) calls `glob.glob` unbounded: same DoS,
  outside R-8; open question 6. (zoujagger)
- ⚠️ **guard-deploy's 65,536-byte cap and patterns kept byte for byte** (decision 5). Lifting the cap would allow
  more and the scanner alone would justify it; kept, so nothing is looser. Equal results rely on the differential
  test, since bash's ERE and Python differ in locale ranges (`[^a-z]` on non-ASCII) and lowercasing (`str.lower()`
  maps the Kelvin sign U+212A to `k`; `tr` doesn't): ASCII-only lowercasing and ASCII classes keep them equal. (zoujagger)
- **Data and compliance:** the hooks handle commands, paths and tool arguments in memory only; nothing is stored,
  logged or sent to a third party; no personal data. A block quotes at most 200 bytes of the command or path
  (`model.short`), already in the session. No change to approvals, signing, the lock, the CI audit or `hooks.json`.

## Architecture
```mermaid
flowchart LR
  CC[Claude Code hook JSON] --> SH[five thin shell adapters, fail closed]
  SH --> AD[adapters/claude_code.py: payload to ToolCall]
  AD --> P[core.decide: rule by hook and action]
  P --> RB[rules/bash.py] --> SS[secret_scan.py: 1,024 entries, 5 s]
  P --> RD[rules/deploy.py: linear scanner]
  P --> RT[rules/tests.py] --> PL[paths.py + lists.py]
  AD --> IL[inner_loop.py: make format, lint, check]
  CC --> EN[engine.sh pre-bash: guards.check_bash, unchanged]
```
- **Rules** [AC-1]: `core/rules/bash.py` holds guard-bash's patterns in its order (`guard-bash.sh:57-158`), the
  heuristic lookup (`rules.allowed`, block path only), `secret_scan.check_shell` with the call's `ListSet`, and the
  lock words (4096-byte bound, `test-paths`, the `..`-free form through `paths.lexical_path`). `core/rules/tests.py` is
  `guard-tests.sh` over `paths.real_path`/`lexical_path` (it returns allow before any other work when the lock is off,
  `guard-tests.sh:38`). The lock test and the `test-paths` match move to `core/rules/common.py`, shared by both.
  `core/rules/deploy.py` imports only `re` and the model: no lists, no scan.
- **The two inner-loop hooks** [AC-2] (open question 2 of the intent): the engine runs `make` itself, in a new
  `lib/sdlc_engine/inner_loop.py` (`post_edit_format(root, profile)`, `stop_verify(root, profile, lock)` → status and
  message), outside `core/` because they decide no tool call. The adapter reads what is Claude Code's
  (`stop_hook_active`, `SDLC_HOOK_PROFILE`, `SKIP_STOP_VERIFY`, `CLAUDE_PROJECT_DIR`). Each shell script keeps only the
  `.aiops/` test, the python call and the fail-closed exits, so it stays under 25 lines.
- **lib.sh** [AC-2]: deleted with its last users; comments in `lib/` that name it are reworded (R-7). The tests that
  compare `core/paths.py` with `lib.sh`'s `real_path` keep their cases as recorded values.
- **Timing tests** [AC-5]: a work count (decision 4 allows it or an absolute ceiling over a median; the plan picks): run `rules/bash.decide` in-process on 3000 `../x<i>` tokens
  under the lock, with `subprocess` patched to fail and `lists.match` and `paths.lexical_path` counted, and assert at
  most a constant number of each per token. A reintroduced per-token subprocess or resolution fails it, with no clock.
- **Reuse:** 0022's adapter shape, `core/paths.py`, `core/lists.py` (its deadline and matcher), `secret_scan`,
  `rules.allowed`, and the corpus recorder (`tests/guard_corpus.py`, new setups: lock on, project `test-paths`,
  `allowed-commands`).
- **Open question 5 (`machine.globs`/`glob_hit`)**, decided: leave the callers in `guards.py` and `cli.py` (about
  20, all on the gate path) for a later intent. None of the three moved guards uses them (they used `lib.sh`'s
  `read_list`/`match_list`, which map onto `core/lists.py`); switching them changes `check_bash`/`check_edit`'s
  matching of protected, readonly-exempt and toolchain paths and would need its own corpus. Log the two matchers in
  `docs/architecture.md`.
- **Alternatives not taken:**
  - *Fold guard-bash into `guards.check_bash`* (one Python start per Bash call instead of two): `check_bash` is the
    gate guard, reads the payload directly and isn't behind the port, so 0024 couldn't reuse it; it also changes
    `hooks.json` (out of scope).
  - *Python `re` with the regex text for guard-deploy*: cubic (above).
  - *Lift guard-deploy's cap* once the scanner is linear: looser; declined (decision 5).
  - *Keep `make` in shell, with python answering the profile and dormancy*: two processes or a text protocol between
    them, and the profile branches stay in shell.
  - *`glob.iglob` with a counter*: unbounded on a walk that yields nothing.
- **ADRs:** none; every choice reverts with the PR.

## Rollout & rollback
- **Rollout:** one PR, released with 0022 in the next minor version (0.4.0: jq no longer used, python3 >= 3.9 now
  needed for MCP deploy tools and, in initialized repos, the inner-loop hooks). No scaffold, config or migration
  changes, so upgraders need no `sdlc upgrade`; the plugin update is the whole rollout.
- **Rollback:** `git revert -m 1 <merge sha>`; nothing persistent changes.
- **Watch:** `G-FAIL-03` blocks naming the glob limit (false positives), `G-FAIL-04`/`G-FAIL-05` from the five
  scripts, a Stop that blocks twice in a row, and Bash hook latency against R-12's recorded medians (`sdlc feedback`).

## Open questions
All settled by zoujagger on 2026-12-01; the decisions are in the sections named.
- [x] **Risk `high`, second reviewer:** zoujagger approves alone; the review runs three fresh-context reviewers
  (verifier, code-reviewer, security-reviewer), as in 0022.
- [x] **stop-verify failing closed:** skip without `.aiops/`; otherwise block once with `G-FAIL-04` and let the stop
  through on `"stop_hook_active": true`, matched in shell (R-7, Security).
- [x] **guard-deploy latency:** measured alone first; if needed, against the slowest of the parallel Bash hooks (R-12).
- [x] **The other wall-clock tests:** out of scope unless one flakes during this intent's runs (R-10).
- [x] **`machine.globs`/`glob_hit` callers:** deferred to a later intent; logged as a Known gap (R-13, Architecture).
- [x] **The engine's own glob expansion (`guards._expand`):** a Known gap for a later intent (R-13).
- [x] **guard-deploy's evaluator:** a linear-time scanner, the regex strings kept byte for byte as reference
  constants, proven equal to bash `[[ =~ ]]`, under 1 s at 64 KB (R-4).
- [x] **The shell scan's template and link handling:** a Known gap for a later intent (R-13).
- [x] **`G-FAIL-02`'s wording and guard-tests parsing first:** yes to both, logged (R-11).
- [x] **The glob bound's shape (flag):** the walk is bounded, 1,024 entries traversed per glob, the shared deadline read
  on every entry, `G-FAIL-03` naming the glob (R-8).
