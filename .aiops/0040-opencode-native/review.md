---
id: 0040
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: fe4932ba3f3ad7047b8b2a6a57e6b85fcfa0c4f6
score: 90/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 5)
created: 2026-12-20
---

# Review: Full native support for OpenCode (plugin bridge, agents, docs) (round 5)

## Summary
Round 5 reviews `fe4932b` against `main` (`05f3ab7`), and `dd17088..fe4932b` in detail: `094dac9` (red tests) and
`fe4932b` (fixes), 7 files, +143/−23. I checked each fix against OpenCode v2.6.6's source (`bd15a6c2`, re-fetched:
`file-access.ts:120-129` with `util/src/fs-util.ts:250` (`windowsPath` is a no-op off Windows),
`tool/plugin/shell.ts:475-492`, `plugin-browser/src/{files.ts:74-103,tools.ts:110,318-340}`) and tried to bypass it
through the real adapter (`tests/guard_corpus.Fixture`, `run_opencode`, `run_claude`). Probes:
`/tmp/claude-1000/s/165273592053/scratchpad/r5/probe{1..5}.py`.

All five Round-4 findings are closed. R4-1's narrowed rewrite (only where the guards' reading could differ) holds
against every spelling I tried; R4-2's refusal holds for every workdir outside the repo's path. One new LOW: a
`workdir` *inside* the repo's path but in a nested git repository (a submodule, or one the agent makes with
`git init nested`, allowed on main too) is judged with the gates off, the same as Claude Code with its Bash cwd in
that directory and Codex's `workdir` on `main`. Two NITs on wording.

**Verdict: PASS, 90/100.** No BLOCKER, every AC met; the open LOW has parity with `main` for both other harnesses.

## Round 4 findings
| Finding | Status | Evidence |
|---|---|---|
| R4-1 [HIGH] `./~name`, `.//~name`, `././~x`, link + `..` | ✅ closed | `opencode.py:98-120` (`_home`). `Round5.test_dot_tilde_paths` (write and patch, same rule as the plain path). Probe 1 (`init`), write / patch / edit each blocked: `lf/../.aiops/config.json` (link to a file, then `..`), `dl/../…` (dangling link), `deep/hb/../../src/app.py` and `…/.aiops/config.json` (link later in the path), `homebin/x/../../src/app.py`, `src/../homebin/../src/app.py`, absolute and `//`-prefixed `<root>/homebin/../src/app.py`, `loop1/../…` (G-FAIL-05), `./src/./app.py`, `src//app.py`, `src/app.py/`, `self/…` and `ai/config.json` (links to the repo and `.aiops`), `./~/../src/app.py`, `~/../repo/src/app.py`, a NUL byte (folded away by `normpath`, then G-LOCK-01; node would refuse it), a 1,500-level path (G-FAIL-05/03). Reasoning: a path that isn't rewritten has no `~` component, and either no `..` (lexical = physical up to links, which both sides follow) or `realpath(full) == realpath(normpath(full))`, so the guards' physical form equals OpenCode's and their lexical form is OpenCode's text. A loop or a `ValueError` falls to the folded text. `edit`'s own read (`os.path.join(cwd, path)`) reads the rewritten path, the file OpenCode edits. grep/glob `path` and patch `Move to` go through the same `_local`. The decide-then-judge window is the guards' own TOCTOU (a race against OpenCode's write exists either way), not a new one |
| R4-2 [MEDIUM] `workdir` outside an initialized repo | ✅ closed (one residual: R5-1) | `opencode.py:132-144` (`_inside`), `:336-341`. `Round5.test_workdir_outside_an_initialized_repo`. Probe 2: `repo2` sibling (prefix trap), `../repo2`, `<root>/src/../../repo2`, `<root>/..`, a link out of the repo (`outlink` → home), `../..` from `src` → G-FAIL-05; a link from home into the repo, `<root>` itself, `.`, `src`, `..` from `src` → allowed and judged (`rm -rf .aiops` → G-ART-05). No workdir: `cd ~ && rm -rf <root>/.aiops`, `cd ~ && rm -rf ../repo/.aiops`, `cd / ; echo x > <root>/src/app.py` → G-ART-05 / G-LOCK-02 (the gate keeps the session root). Plain repo: `workdir: "~"` allowed, safety guards still on (`echo x > bin/tool` → G-TOOL-04). Legitimate use: only a workdir outside the repo is lost, and the message names the `cd` alternative. Docs (`architecture.md:740-743`, `README.md:240-241`) state Codex's and Claude Code's behavior on main; checked: Claude Code's chain allows `rm -rf <root>/.aiops` with its cwd in home (exit 0) |
| R4-3 [LOW] browser backslashes | ✅ closed | `opencode.py:198-206`. `Round5.test_browser_backslashes`. Probe 5, `tabs_open` and `navigate` → G-SEC-06: `.\.env`, `src\..\.env`, `src%5c..%5c.env`, `.\.env:12`, `.\.env#L3`, `file:.%5C.env`, `workspace://x/src\..\.env`, `workspace://x/src%5C..%5C.env`, `src\\..\\.env`, `src/..\.env`, ` .\.env `, `FILE://localhost<root>/src%5C..%5C.env`; `README.md` and `https://…\b` pass. Matches `files.ts:97-101` (`fileURLToPath` decodes, then every `\` → `/`); judging the raw and decoded forms of a plain path too is stricter than the plugin, never laxer |
| R4-4 [LOW] R3-6 and `~name` wording | ✅ closed | `architecture.md:736-739`: Claude Code writes where the text folds, the guards judge where the file system lands, closed for OpenCode by R4-1. `~name` wording (`README.md:238-241`, `architecture.md:731-735`, `CHANGELOG.md:16-17`) matches `_home`; "which they would expand themselves even after `./`" is right (`Path("./~root/..")` drops `./`, then `expanduser`). The plan's R3-6 row is corrected |
| R4-5 [NIT] | ✅ closed (see R5-2) | `test_packaging.py:402` imports `claude_code, opencode`; `Round5.test_import_loads_no_typing` passes (no `typing` on 3.12 or 3.14). `urllib.parse` at `opencode.py:19`, parses as 3.9. The R3-1..R3-3 row now says the tests were corrected before the red commit; `git diff --stat 438a274 698250d -- tests` shows only the fixture's `fill_form` row, so it's accurate |

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `test_opencode_adapter` (Round2–Round5) passes. R4-1 and R4-3 close the remaining paths judged elsewhere than OpenCode acts; R4-2 refuses the one-parameter gate bypass. R5-1 (nested repo) is the parity residual Claude Code and Codex have on main |
| AC-2 | ✅ met | `test_opencode_plugin` passes (node); no plugin change this round |
| AC-3 | ✅ met | `test_projection_integration`, `test_opencode_protection` pass; no projection change this round |
| AC-4 | ✅ met | `test_conformance` passes: 911 = 861 identical + 33 listed differences + 17 unexpressible. Narrowing R4-1 keeps the corpus messages (making every path absolute changed 20 messages and `tests-009-init`'s rule, per the R4-1 row) |
| AC-5 | ✅ met | `git diff 05f3ab7..fe4932b` is empty for `lib/sdlc_engine/core/`, `guards/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py`, the Codex templates (`resources/templates/bindings/codex-*`), `.claude-plugin/`, `hooks/`, `skills/`, `agents/` and `tests/fixtures/guard-corpus.json`. `sdlc --help`: 23 commands. Every changed `.py` parses with `ast.parse(feature_version=(3, 9))`; `opencode.py` imports only the stdlib (`json`, `os`, `re`, `sys`, `time`, `urllib.parse`, `pathlib`) and the package. `bin/sdlc validate --all --ci --base main`: 39 intents, 0 errors (3 pre-existing scope warnings). Docs: README "OpenCode plugin", `docs/install.md`, architecture and CHANGELOG match the code and don't overclaim, except R5-1's one sentence |

## Security
- **[LOW] `lib/sdlc_engine/adapters/opencode.py:140-141` (`_inside`): a `workdir` inside the repo's path but in a
  nested git repository is judged with the gates off (R5-1).**
  - `_inside` compares paths only, while the gate guard finds the project from the command's directory
    (`machine.project_root`, `git rev-parse --show-toplevel`). In a nested repository (a submodule, a vendored
    checkout, or one the agent makes) that top has no `.aiops/`, so only the safety checks run.
  - Exploit (probe 3, `init`, locked): `shell {"command": "git init nested"}` → exit 0 (as on main: `git init` isn't
    a gated write); then `{"command": "rm -rf ../.aiops", "workdir": "nested"}`, `echo x > ../src/app.py` and
    `echo x > ../.aiops/config.json` with that workdir → exit 0. The same command as `cd nested && rm -rf ../.aiops`
    with no workdir → G-ART-05.
  - Parity: Claude Code's chain on main allows the same with its Bash cwd in `nested` (probe 4: exit 0 for both),
    which a persisted `cd nested` gives it, and Codex's `workdir` (`codex.py:313-316`) has no check at all. So not
    laxer than main; CI's audit is the guarantee.
  - → Fix: in `_inside`, also refuse when `codex._root(cwd)` (the workdir's top) isn't the session root, or judge the
    gate with the session root; add the nested-repo case to `test_workdir_outside_an_initialized_repo`. Else list it
    under "Left open by 0040" and qualify `architecture.md:740` / `README.md:240` ("outside the repo, or in a nested
    repository inside it, judged with the gates off").
- **[NIT] `opencode.py:19`: the comment "pathlib loads it already: no cost for the hooks" holds on 3.9–3.12, not on
  3.14 (R5-2).** `/usr/bin/python3` here is 3.14.6, the launcher's first choice; there `pathlib` doesn't import
  `urllib.parse`, and the module-top import costs about 4–7 ms per tool call (`-X importtime`: `urllib.parse` 4.2–6.7
  ms cumulative, with `ipaddress`). The plan's R4-5 row says "on 3.9 too" only. → Fix: reword the comment and row, or
  keep the import lazy in `_browser_files`/`_browser_names`.
- **[NIT] `tests/test_opencode_adapter.py:796`: `Round5`'s docstring still says "every local path reaches the guards
  absolute" (R5-3)**, the first R4-1 wording; the code and the R4-1 row narrow it. → Fix: reword.
- **Checked and fine:**
  - `_home`'s rewrite rule against node's `path.resolve` (lexical) followed by the kernel (physical): see the R4-1
    row. Off Windows, `FSUtil.windowsPath` returns its input, so `\` is a literal name character on both sides.
  - `workdir`: `realpath(normpath(join(cwd, …)))` is OpenCode's lexical `target.absolute` then the chdir; a relative
    workdir joins the call's cwd (the line was unchanged this round).
  - The browser path is resolved from `ctx.location.directory` (`tools.ts:110`), the session directory the payload
    carries as `cwd`.

## Plan conformance
- 39 Deviation-log rows (12 for S4–S12, 7 round 1, 8 round 2, 7 round 3, 5 round 4), each checked against the diff.
- R4-1's row logs the deviation from "every path absolute" with a reason that holds (corpus parity of messages and
  one rule order) and no path I could find where the narrowed rule misjudges.
- R4-2's row says the relative-workdir regression test "passed before this round too": confirmed (it passes on
  `094dac9`'s tree, and the join line is unchanged by `fe4932b`). It pins behavior; it isn't a red test, and the row
  says so.
- R4-5's row: "on 3.9 too" is true, but the no-cost claim fails on 3.14 (R5-2).
- Nothing out of scope: `adapters/opencode.py`, two test files, README, CHANGELOG, architecture and the plan's
  Deviation log.

## Test-first evidence
- Red commit `094dac9` precedes `fe4932b`. Reproduced on its tree (`git archive`): `test_opencode_adapter.Round5` →
  4 tests, `FAILED (failures=18)` (5 browser, 8 path, 5 workdir), matching the reported 18.
  `test_import_loads_no_typing` passed on red too (the adapter loaded no `typing` before; it pins that).
- `094dac9..fe4932b` changes tests only by adding the relative-workdir assertion (5 lines); no test was weakened.
- At `fe4932b` on python3.12: `test_opencode_adapter test_opencode_launcher test_opencode_plugin
  test_opencode_protection test_projection_integration test_conformance` → 137 tests, OK (183 s).
- Not repeated: the full suite (implementer: 1,484 tests, only the 8 accepted `PackageBuild` failures).
- Missing test: a nested repository as `workdir` (R5-1).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | AC-1 to AC-5 met; R5-1's residual matches main for Claude Code and Codex |
| Security | 25 | 21 | R4-1 (HIGH), R4-2 (MEDIUM), R4-3 closed and probed; one LOW left (R5-1, parity with main, undocumented) |
| Test quality & test-first | 20 | 18 | Red (18) then green, reproduced; tests cover each named spelling for write and patch. No nested-repo case |
| Plan conformance | 10 | 9 | 39 accurate rows, the deviation from the request logged with its reason; R4-5 row's cost claim (R5-2) |
| Maintainability | 5 | 5 | Small, commented changes; `_home` states its rule |
| **Total** | 100 | 90 | PASS: no BLOCKER, every AC met, ≥ 80 |
