---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 109f56782bc01ac2599d9de620769e5c64c9ee91
score: 90/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 3. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only. The verifier re-ran the Bash 3.2 verification in Docker on a `git archive` export. The AC-6
     gap was reproduced by the implementing session before this file was written.
     Round 1 (2d4173a): CHANGES_REQUESTED 71/100. Round 2 (b490b3c): CHANGES_REQUESTED 80/100. -->

## Summary
Every finding of rounds 1 and 2 is fixed and tested, or deferred as the spec records; there is **no CRITICAL or HIGH
finding** (security reviewer: PASS, 21/25), and the change passes under Bash 3.2 and bash 5.3. The verdict is
CHANGES_REQUESTED only because the review rule requires every AC to be met and AC-6 is partial on its literal wording:
the 1024-byte limit isn't applied inside a missing part of the path (no bypass: nothing there can be a link). Two spec
flags also overstate the protection (E7 and time of check vs time of use; Signals). **90/100.** The remaining fixes
are small: align the length check with AC-6 (or narrow AC-6's wording), correct three spec flags, and the MINOR items.

Commands run by the reviewers: `make check` → `Ran 625 tests … OK (skipped=3)` (verifier and code-reviewer);
`make validate` → passed with the existing root `CLAUDE.md` warning; `bin/sdlc validate 0020` → 0 errors (6 ACs
warning); 0020's test classes on bash 5.3 → 80 OK; **Bash 3.2** (verifier: `bash:3.2`, GNU bash 3.2.57 musl, BusyBox
tools, no `realpath -m`, uid 65534, read-only export) → `bash -n` OK, 80 tests OK, none skipped. Red commits re-run from
exports by two reviewers (3dd0dd9, 206e8ca, 10d09af): each fails as logged. Fuzz: 10,010 (verifier, including `/proc`,
`/dev/fd`, `/dev/stdin`, `/` and a deep directory) and 4,000 (security reviewer, multi-byte and odd names) random paths
→ 0 differences from GNU `realpath -m` where `real_path` succeeds; 18 more `/proc` variants all fail closed.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` E1 :1208, E2 :1213, E5 :1220, E6 :1238, `lib.sh` load failures :1308, `lib.sh` `exit 0` :1331, `set -u` :1339, bare `exit 0` :1345, error before allow :1351, allow in a child :1360, preset flag :1369, closed stderr :1376, TERM×5/INT/HUP :1429; code `hooks/guard-*.sh:8-30`; passes on Bash 3.2 and bash 5.3 |
| AC-2 | ✅ met | `PatternListErrors` :1572, :1591, :1599, :1608, relative `list_absent` :1633, non-regular lists under a timeout :1643, FIFO at a call site :1662, sparse 2 GB / 1 MiB+1 / exactly 1 MiB :1673, oversized at a call site :1695, no fall-through :1737/:1746, `is_test_path` :1758, call sites × 2 locations with the new wording :1796, absent lists :1819; code `hooks/lib.sh:75-95` |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | structure (4 traps, `\|\| :`, no bare `exit 0`/`exec`, allowed `_guard_allow` forms) :1391; baselines :1256; last line :1704; shipped-list equivalence :1709; empty `file_path` :2134; no `realpath` :2207; 8 `_guard_allow` sites |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, the classes under Bash 3.2 (re-run by the verifier) and bash 5.3 |
| AC-6 | ⚠️ partial | table vs GNU :1893, lexical table :1934, failures incl. `/proc/self/root`, `/proc/self/cwd`, `/proc/thread-self`, `/dev/fd` and 1024 bytes :1956, guard-files :2008, guard-read :2061, reappearing links :2085, both forms :2101/:2117, path message :2153, `/proc` and long paths at guard level :2166, newline and lexical-only plugin route :2191. **Gap:** AC-6 says a path "whose resolved form reaches 1024 bytes" blocks; the check (`hooks/lib.sh:204`) runs only while the walk is in existing directories, after the missing-part branch (`lib.sh:199`). Reproduced: `real_path "/tmp/nx-review3/<1500×a>"` → rc 0, 1516 bytes (also on Bash 3.2, verifier); Write `<repo>/missingdir/<1500×a>/x` → exit 0. No security impact (a missing part holds no link) |

## Security
Security reviewer: **PASS, 21/25, no new issue.** Round-2 findings: the `/proc/self` HIGH and the PATH_MAX-prefix HIGH are
closed with tests; the sparse-list MEDIUM is closed for a static list; (c)-(e) are recorded for the future intent.
Two **pre-existing** weaknesses are reduced, not closed, and the spec flags overstate them:
- **[MEDIUM] PRE-EXISTING, partly fixed: a project list swapped between a regular file and a FIFO (or a small and a
  huge file) still hangs `guard-files` in about 60% of tries** (`hooks/lib.sh:81-86`: `[[ -f ]]`, then `head`, then
  `cat`, three separate opens). In a repo without `.aiops/` the agent can point `.aiops/config/secret-paths` at a file
  it swaps from a background loop; a hook that times out lets the call through. The base hung every time with a plain
  FIFO, so it's not a regression. The code-reviewer reports the size half of the same race (`head`, then `cat`; no
  timeout in 15 tries). Fix options: one bounded read with a deadline, from which both the size and the patterns are
  taken; and/or refuse a project list whose `real_path` isn't under the repo. **The E7 flag says this route is closed and
  the time-of-check flag says no hook can close it: both are inaccurate.**
- **[MEDIUM] PRE-EXISTING: the agent can signal its own guards.** A background `pkill -<SIG> -f hooks/guard-files.sh` loop
  ends the guard with 138 (USR1) or 143 (repeated TERM, which lands while bash exits); Claude Code then lets the call
  through. One TERM/INT/HUP blocks as AC-1 says; a stream of signals, or another signal, doesn't. The base exits 143 too.
  Fix options: a safety rule in `guard-bash.sh` refusing `kill`/`pkill`/`killall` aimed at the plugin's hooks; record
  agent-sent signals with E7. **The Signals flag overstates the protection.**

Spec flags (security reviewer):
| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | `list_error` (`G-FAIL-06`), `path_error`/`_guard_exit` (`G-FAIL-05`) |
| E7 (pattern-list routes closed by R-3) | **Partly** | static FIFO, device and sparse lists refused (tested); a racing swap still hangs (MEDIUM above) |
| macOS unverified | Not verifiable | Linux only |
| Residual "absent" misreads | As described | `real_path`'s ENAMETOOLONG class is now covered by the 1024-byte limit (for existing prefixes) |
| Bash 3.2 status-0 fatal exits | Yes | flag, allow and trap before `source`; no `exit 0` in `lib.sh` |
| Time of check vs time of use | **Overstated** | right for the target path; wrong ("no hook can close this") for the list's type and size |
| Signals | **Partly** | one TERM/INT/HUP exits 2; agent-sent streams or other signals don't (MEDIUM above) |
| Two path forms | Yes | fuzz 0 differences; every `/proc` variant fails closed |
| Not exhaustive (`/proc`, 1024 bytes) | Yes | `lib.sh:203-210`; tests :1956, :2166 |
| W17, `~`, whitespace, `notebook_path`, (c)-(e) | Recorded, unchanged | spec "Out of scope"; Deviation log (3ec2d27) |
| No secret printed | Yes for the new messages | (d) is pre-existing and recorded |

## Plan conformance
- S1-S16 match the diff; every deviation is logged (S13's `LC_ALL=C`, S15's `defaults/rules` line, S16's results, and
  the earlier ones). No unlogged deviation, nothing out of scope.
- Round-2 findings: `/proc/self` HIGH — fixed (S13); PATH_MAX prefix — fixed (S13); sparse list and the E7 wording —
  fixed for static lists (S14); CHANGELOG `cd`/`pwd`, `docs/enforcement.md`, `G-FAIL-06` wording, R-11's `cd` note, the
  two guard-level subtests — fixed (S15, S13); (c)-(e) — deferred as decided; the `-f`/`cat` race — documented residual
  (now found to be closable: see Security).
- [LOW] AC-6 / R-11 / `CHANGELOG.md:29-30`: the 1024-byte wording vs the code (see Spec conformance). → Move the length
  check before the missing-part branch (simplest, and makes the wording true), or narrow the wording to "an existing
  prefix's next component".
- [MINOR] `defaults/rules.md` `## G-FAIL-05` and `path_error`'s Procedure (`hooks/lib.sh:233`) list a loop, a bad parent
  and a newline, but not the two S13 reasons (a link under `/proc`, 1024 bytes). The `can't resolve` line above them
  does name the reason.
- [MINOR] The `LC_ALL=C` byte counting (`hooks/lib.sh:182`) has no test with a multi-byte name; both the verifier (400×"€",
  bash 5.3 and Bash 3.2) and the code-reviewer checked it by hand. → add a multi-byte row to `test_real_path_failures`.
- [MINOR, nit] R-11 says the 1024-byte check comes "before anything else"; the code checks the searchable directory
  first (only the printed reason differs).

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S1-S12 | as in rounds 1-2 | | ✅ (rounds 1-2) |
| S13 | 3dd0dd9 | db07db6 | ✅ 10 failures: `/proc` paths through dead pids, the long path resolved, 4 guard cases allowed, long path `G-TOOL-04` |
| S14 | 206e8ca | f9779ec | ✅ sparse list 1≠2, 1 MiB+1 0≠2, call site 0≠2 |
| S15 | 10d09af | b53e4f2, 06a9392 | ✅ 13 call-site wording failures |
| S16 | verification | 109f567 | `make check` re-run: 625 OK |

The green commits for S13-S15 touch no test file.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-6 partial on its literal wording (no bypass); everything else met, incl. Bash 3.2 re-run |
| Security | 25 | 21 | security reviewer's PASS score; two pre-existing MEDIUMs reduced but open, and three flags overstate them |
| Test quality & test-first | 20 | 19 | red-then-green for every step, re-run by two reviewers, plus fuzzing; no multi-byte length row |
| Plan conformance | 10 | 10 | all steps and deviations logged; every earlier finding fixed or deliberately deferred |
| Maintainability | 5 | 4 | trap copied into five guards by design; `G-FAIL-05` texts don't name the S13 reasons |
| **Total** | 100 | **90** | CHANGES_REQUESTED: the rule needs every AC met; no CRITICAL/HIGH |

### Fixes required before the next review
1. AC-6: apply the 1024-byte check inside a missing part too (move it before the missing-part branch), or narrow
   AC-6, R-11 and the CHANGELOG to the existing-prefix case; add a missing-tail test either way.
2. Spec flags: correct E7, time of check vs time of use, and Signals to what the code does (or close the two
   pre-existing MEDIUMs: a single bounded read with a deadline; a `guard-bash` rule against signalling the hooks).
3. MINOR: `G-FAIL-05` texts (`rules.md`, `path_error`'s Procedure) name the S13 reasons; a multi-byte length row; R-11's
   order wording.
4. Whether the two pre-existing MEDIUMs are fixed in 0020 or recorded for the future intent (with W17) is a human
   decision; either way the spec flags must state the truth.
