---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 771fd1df76af7601c2e733bdf3dda37460009b2c
score: 71/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only. The three confirmed findings below were also reproduced by the implementing session before
     this file was written. -->

## Summary
S1-S3 and S5 hold: every unexpected exit, every exit 0 without `_guard_allow`, and every pattern-list read error
blocks, in all five guards, with a red-then-green history for each step. S6 does not hold: the new `real_path`
leaves a symlink unresolved when it comes after `missing/..`, and the S2 reader hangs on a FIFO or device file. Both
make a guard allow a call that the base code blocked (`G-TOOL-04`, `G-SEC-06`), and both are reachable by the agent.
An empty `file_path` (NotebookEdit) also changed from allow to a possible block. **CHANGES_REQUESTED, 71/100:** two
HIGH regressions and one MAJOR; back to implementation (`/zouj-ai-sdlc:implement 0020`), then a new review.

Commands run by the reviewers: `make check` → `Ran 611 tests … OK (skipped=3)` (verifier and code-reviewer, each
once); `make validate` → passed with the existing root `CLAUDE.md` warning; `bin/sdlc validate 0020` → 0 errors (6 ACs
warning); `bash -n` on the five guards and `lib.sh` → OK. The Bash 3.2 run (S7: 66 tests OK as uid 65534) was not
re-run by the reviewers (Docker was outside their allowed commands); it is evidenced only by the plan's S7 entry.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_shell_hooks.py` E1 :1184, E2 :1189, E5 :1196, E6 :1214, `lib.sh` load failures :1284, `lib.sh` `exit 0` :1306, `set -u` :1314, bare `exit 0` :1320, error before allow :1326, allow in a child :1335, preset flag :1344, closed stderr :1351 (all assert exit 2 and `G-FAIL-05` via `assertId`); trap at `hooks/guard-*.sh:5-18`. The syntax-error case asserts the id only when bash prints one (bash 5.3 exits 2 itself) |
| AC-2 | ✅ met | `glob_match` contract :1504, :1523, :1531, :1540; no fall-through :1587; project list :1596; `is_test_path` :1608; six call sites × two list locations, each with a readable control :1646; absent lists :1668. Call sites are driven with mode 000 only; the other error kinds are proven at `glob_match` level. **But see the FIFO finding: a non-regular list hangs instead of returning 2** |
| AC-3 | ✅ met | `ParserStatus` :1408 (jq exits 5 → `G-FAIL-02`, "exit 5", all five guards), :1418 (no parser keeps the old wording); `hooks/lib.sh:33-43` |
| AC-4 | ⚠️ partial | structure :1219, :1366, :1878; baselines :1232; last line :1554; shipped-list equivalence :1559 (26 paths × 4 lists). An intentional allow changed: an empty `file_path` (NotebookEdit) now resolves to the repo root (finding 3), untested |
| AC-5 | ⚠️ partial | `make check`, `make validate`, `bash -n` (bash 5.3) confirmed by the reviewers; the Bash 3.2 run is only stated in the plan's Deviation log (S7) |
| AC-6 | ❌ not met | `RealPath` :1738, :1775, :1801, :1854 pass, but a symlink after `missing/..` isn't resolved (finding 1): decisions differ from GNU `realpath -m` and from the base code |

## Security
- **[HIGH] NEW: `real_path` leaves a symlink after `missing/..` unresolved, bypassing `G-TOOL-04` and `G-SEC-06`.**
  `hooks/lib.sh` `real_path` (the textual tail loop) treats everything after the nearest existing ancestor as
  missing; a `..` can climb back into existing components, and a symlink there is never followed. Reproduced:
  `<repo>/nope/../lh/.bashrc` with `lh → $HOME` gives `<repo>/lh/.bashrc` (GNU: `$HOME/.bashrc`); Write → base exit 2
  `G-TOOL-04`, head exit 0. Read of `<repo>/nope/../docs/key` with `docs/key → ~/.ssh/id_rsa` → base exit 2 `G-SEC-06`,
  head exit 0. The agent can create the link (`ln -s ~/.bashrc rc` isn't a write the guards refuse), and the security
  reviewer reports that Claude Code normalises `file_path` textually (`path.resolve`) before use, so the call reaches
  the link. Likely the same for `G-TOOL-01` (a link into the plugin; not probed). **Fix:** whenever the rebuilt prefix
  of the tail exists or is a link, re-enter the resolution loop on the remainder (component by component, as GNU
  does); and, because Claude Code resolves `..` textually before the kernel follows links, also check the
  textual-then-physical form and block if either matches. Tests: `missing/../<link>`, `missing/../<linkdir>/x`, in
  `real_path`'s table (against GNU) and in both guards' decision tests.
- **[HIGH] NEW: a FIFO or device file as a pattern list hangs the guard until the hook times out; Claude Code then
  allows the call.** `hooks/lib.sh` `glob_match` (`[[ -e ]]`, then `cat < "$file"`): the base's `[[ -f ]]` skipped
  non-regular files. Reproduced: a FIFO list → `glob_match` still running at a 3 s timeout (base: returns 1 at once);
  the security reviewer reproduced the guard-level hang (Write to `~/.bashrc` with a FIFO `.aiops/config/secret-paths`:
  head times out, base `G-TOOL-04`) and a `/dev/zero` link (unbounded read). The agent can create it: `mkfifo
  .aiops/config/<list>` isn't a write form the shell guards parse, and `toolchain-paths` isn't scaffolded. **Fix:**
  after the `-e` test, `[[ -f "$file" ]] || return 2` (a non-regular list → `G-FAIL-06`); optionally cap the size.
  Tests: a FIFO list and a `/dev/zero` link, at `glob_match` level and at a call site.
- **[HIGH] PRE-EXISTING (not introduced, not fixed): `guard-files` doesn't expand `~/` or trim whitespace in
  `file_path`**, so `~/.bashrc` or `" /home/u/.bashrc"` is checked as a path inside the repo (exit 0 in base and head),
  while Claude Code trims and expands it. Out of scope for 0020; a future intent with W17 and the NotebookEdit gap below.
- **[LOW] NEW: misleading `G-FAIL-05` text on a signal:** on SIGTERM the trap prints "exited 0 without an explicit
  allow" (the process still ends with 143). Optional: report signals separately; document that they don't block.
- Checked and correct (security reviewer): `_guard_allow`/trap placement and environment override; child processes
  can't authorize; every former `exit 0` became `_guard_allow` after the same checks; `G-FAIL-06` handled at every
  call site; `real_path` handles newlines, dangling links, loops, bad parents, relative targets, glob characters and
  `CDPATH`; messages print paths, list names and statuses, never contents.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | `list_error` (`G-FAIL-06`), `_guard_exit` (`G-FAIL-05`) name the cause; `defaults/rules:96-97` |
| E7: can't start or times out | Residual, **now agent-triggerable** | the FIFO finding; fixed by the `-f` check |
| macOS unverified | Not verifiable | Linux only |
| Residual "absent" misreads | As described | `list_absent` requires a non-link path and a searchable nearest ancestor |
| Bash 3.2 status-0 fatal exits | Yes | trap and flag before `source` in all five guards; structure test :1366 |
| Time of check vs time of use | Residual, documented | also applies to the list's file type (check, then `cat`) |
| Signals | Residual | rc 124/143 observed; message wording (LOW above) |
| Not exhaustive (AC-6 path cases) | **No: a real gap** | finding 1 |
| W17 | Unchanged, as stated | `guard-files.sh:32,38` use `rel`; the `~`/whitespace gap is related |
| No secret printed | Yes | `_real_path_fail`, `list_error`, `fail_closed` print paths, names, statuses only |

## Plan conformance
- S1-S7 match the diff: the five guards, `lib.sh`, `defaults/rules{,.md}`, `tests/test_shell_hooks.py`, `CHANGELOG.md`,
  `docs/enforcement.md`, `.aiops/0020-*`; README and `docs/sdlc.md` fixes are logged deviations (human-requested,
  docs only). `real_path` call sites match R-12.
- **[MAJOR] Unlogged behaviour change (finding 3):** `hooks/guard-files.sh:51`: NotebookEdit has no `file_path`, so
  `path=""`; the base's `realpath -m -- ""` failed and fell back to `""`, while `real_path ""` returns `$PWD` (the
  repo root). The repo root is then tested against toolchain paths: in a repo under `~/bin/…` or
  `~/.claude/plugins/…`, base exit 0, head `G-TOOL-04` (reproduced by the code reviewer; `real_path ""` → `$PWD`
  confirmed). **Fix:** in guard-files, skip the resolution-based checks when `[[ -z $path ]]` (don't make
  `real_path ""` fail: the trap would then block every NotebookEdit); add a test. Related, pre-existing and out of
  scope: guard-files ignores `tool_input.notebook_path`, so NotebookEdit bypasses `G-SEC-04`/`G-TOOL-04` (record with
  W17).
- [MINOR] `defaults/rules.md:271`: `G-FAIL-05`'s Instead still cites "a missing `realpath`" as an example, which no
  hook uses since S6.
- [MINOR] `CHANGELOG.md` `[Unreleased]`: missing the S5 (only an explicit allow succeeds; Bash 3.2 fatal exits) and
  S6 (portable `real_path`, guard-files no longer fails open on BusyBox, unresolvable paths block) bullets.
- [MINOR] `hooks/guard-read.sh:41`, `guard-files.sh:51`: a path under an unsearchable directory now blocks with
  `G-FAIL-05` and "the plugin or its environment is broken"; harmless (the call would fail with EACCES) but
  misleading: give it its own wording or document it in `sdlc why G-FAIL-05`.
- [MINOR] `hooks/lib.sh` `list_absent`: a relative path whose first component is missing returns "error"; unreachable
  today (all callers pass absolute paths); document that it expects absolute paths.
- [MINOR] `tests/test_shell_hooks.py:1302`: say in the docstring that bash 5.3's syntax-error block carries no id.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run by the code reviewer |
|---|---|---|---|
| S1 | cec4f99 | 7074ca3 | — |
| S2 | 615720b | c59b9c7 | ✅ status contract, path errors, no fall-through, 12 call-site subtests |
| S3 | 4e14d0f | 6e196ff | — |
| S5 | 7c792e6 | 725478b | ✅ child allow, bare exit 0, closed stderr, structure, `lib.sh` exit 0 |
| S6 | beb6af8 | d768c5b | ✅ guard-files decisions with the `realpath` stub |
| S6/S7 test edits | 10c3e4f (E2 via `cat`), e8641c2 (E5 message) | — | logged; neither weakens its assertion |

No commit carries `Red:` output lines; the red state was re-established from `git archive` exports.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 28 | AC-6 not met (symlink after `missing/..`); AC-4 partial (empty-path allow changed); AC-5 partly evidenced only by the log |
| Security | 25 | 14 | two new HIGH (path resolution bypass, FIFO hang → timeout → allow); security reviewer's proposal |
| Test quality & test-first | 20 | 16 | strong red-then-green with fault injection on copies; the `missing/..` symlink, FIFO and empty-path cases untested |
| Plan conformance | 10 | 9 | one unlogged behaviour change |
| Maintainability | 5 | 4 | the trap is copied into five guards by design; stale rules.md example |
| **Total** | 100 | **71** | CHANGES_REQUESTED: below 80, and HIGH findings |

### Fixes required before the next review
1. `real_path`: resolve symlinks that reappear after `missing/..` (re-enter the loop on the remainder); also check the
   textual-then-physical form (Claude Code's `path.resolve`) and block if either matches; tests in `real_path`'s table
   and both guards (finding 1, AC-6).
2. `glob_match`: `[[ -f "$file" ]] || return 2` after the `-e` test; tests for a FIFO and a `/dev/zero` link list
   (finding 2, AC-2).
3. `guard-files`: keep an empty `file_path` out of the resolution-based checks; test (finding 3, AC-4).
4. The MINOR items: `rules.md` example, CHANGELOG bullets, the unsearchable-directory wording, `list_absent`'s
   absolute-path note, the test docstring.
5. Plan: these fixes change `## Steps` (new step(s) before verification), so the plan needs re-approval; log the
   deviation. The pre-existing `~`/whitespace and `notebook_path` gaps go to a future intent with W17.
