---
id: 0020
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: a986a7d1f68f97b97d9c9cbb57c8dd21c07f8efa
score: 96/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 4. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only. The verifier re-ran the Bash 3.2 verification in Docker on a `git archive` export. The one new
     MINOR (long Glob patterns) was reproduced by the implementing session before this file was written.
     Round 1 (2d4173a): CHANGES_REQUESTED 71. Round 2 (b490b3c): CHANGES_REQUESTED 80. Round 3 (ebf9b23):
     CHANGES_REQUESTED 90. -->

## Summary
**PASS, 96/100.** Every AC is met (verifier: VERIFIED; code-reviewer: all ✅), there is no BLOCKER, MAJOR, CRITICAL or
HIGH finding (security reviewer: PASS, 23/25, no new issue, no regression), and every round-3 finding is fixed with a
red-then-green test or deferred to the future intent by the human's decision, with the spec flags, the Deviation log
and the CHANGELOG now stating those residuals truthfully. Four MINOR items remain (below); none weakens a block. Native
macOS is still unverified, as declared.

Commands run by the reviewers: `make check` → `Ran 625 tests … OK (skipped=3)`, exit 0 (verifier and code-reviewer);
`make validate` → passed with the existing root `CLAUDE.md` warning; `bin/sdlc validate 0020` → 0 errors (6 ACs
warning); 0020's six classes on bash 5.3 → 80 OK; **Bash 3.2** (verifier: `bash:3.2`, GNU bash 3.2.57 musl, no
`realpath -m`, uid 65534, read-only export of HEAD) → `bash -n` OK, 80 tests OK, none skipped; the security reviewer's
`test_shell_hooks` run → 92 OK. Red commits re-run from exports by two reviewers: 128c51e → 3 failures, 102962e → 2
failures, as logged. Mutation check (code-reviewer): removing `LC_ALL=C` from `real_path` turns the multi-byte row red.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1208, :1213, :1220, :1238, :1308, :1331, :1339, :1345, :1351, :1360, :1369, :1376, signals :1429; green on Bash 3.2 and bash 5.3 |
| AC-2 | ✅ met | `PatternListErrors` :1572-:1819 (unreadable, non-regular, FIFO at a call site, oversized and sparse lists, no fall-through, `is_test_path`, every call site × 2 locations, absent lists); code `hooks/lib.sh:75-95` |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | :1243, :1256, structure :1391, :1704, :1709, empty `file_path` :2141, no `realpath` :2221; 8 `_guard_allow` sites; no bare `exit 0`/`exec`; 4 traps per guard |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n` and the six classes under Bash 3.2 (re-run by the verifier) and bash 5.3 |
| AC-6 | ✅ met (round 3: ⚠️) | `RealPath` :1893, :1934, failures :1956 with the S17 rows :1983-1990 (1500 bytes of missing components; 1024+ bytes in fewer than 1024 characters under `C.UTF-8`), :2015, :2068, :2092, :2108, :2124, Procedure wording :2160, guard-level `/proc`, long and missing-tail paths :2178, :2205; code `hooks/lib.sh:200-207` (length check first, missing parts included) |

## Security
Security reviewer: **PASS, 23/25, no new issue and no regression** since round 3 (`ebf9b23..HEAD` touches only
`real_path`, `path_error`'s text, docs and tests; moving the length check can only add blocks). Round-3 items:
- AC-6 missing-part length: **closed** (S17), confirmed by hand incl. `nx/<1500>/../../lnk/x` and 400×`€`.
- `G-FAIL-05` texts, multi-byte row, R-11 order wording: **closed** (S17, S18).
- [MEDIUM, pre-existing] pattern-list swap race (f) and [MEDIUM, pre-existing] agent-sent signals (g): **deferred** by
  zoujagger's decision, now stated truthfully in E7, time of check vs time of use, Signals, "Out of scope" (f)/(g) and
  the CHANGELOG. Re-checked on copies: one TERM → 2; USR1 → 138; no rule refuses `kill`/`pkill`.
- Noted, not a finding: a "regular" project list whose read blocks (a FUSE mount the agent creates) is one more
  pre-existing route to a hook timeout, closed by the same recorded fix (one bounded read with a deadline); to add to
  (f) when the future intent is written.

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | `list_error` (G-FAIL-06), `path_error`/`_guard_exit` (G-FAIL-05); every call site checks `rc > 1` |
| E7 | Stated truthfully | static FIFO/device/directory/oversized lists refused (tested); swap race admitted, fix recorded |
| macOS unverified | Not verifiable | Linux only |
| Residual "absent" misreads | As described | ENAMETOOLONG now covered for missing parts too (S17) |
| Bash 3.2 status-0 fatal exits | Yes | flag, allow and trap before `source`; no `exit 0` in `lib.sh` |
| Time of check vs time of use | Stated truthfully | target path: no hook can close it; list type/size: closable, deferred |
| Signals | Stated truthfully | single TERM/INT/HUP → 2; streams, other signals, SIGKILL admitted; agent-sent route recorded |
| Two path forms | Yes | `guard-files.sh:64-67`, `guard-read.sh:50-53` |
| Not exhaustive (`/proc`, 1024 bytes) | Yes | `lib.sh:200-211`; bytes counted (`LC_ALL=C`), missing parts included |
| W17, `~`, whitespace, `notebook_path`, (c)-(g) | Recorded | spec "Out of scope" |
| No secret printed | Yes for the new messages | (d) pre-existing and recorded |

## Plan conformance
- S1-S19 match the diff; S17 (bcda7cc) touches only `hooks/lib.sh`, S18 (bdcd80c, 867287a) `path_error`, `rules.md` and
  the CHANGELOG; S19's results are logged. The round-3 amendment (253a06f) was re-approved alone (spec b3bc80e, plan
  33e2dd8); since then plan.md changed only in ticks and the Deviation log. No unlogged deviation, nothing out of scope.
- Round-3 findings: AC-6 — fixed (S17); E7, time-of-check and Signals flags — corrected; `G-FAIL-05` texts — fixed
  (S18); multi-byte row — added (S17); R-11 order — aligned; (f) and (g) — deferred by decision.
- [MINOR] NEW, reproduced: `hooks/lib.sh:201` with `hooks/guard-read.sh:50-52`: `guard-read` runs `real_path` on Glob's
  `pattern` and Grep's `glob`, whose tail never exists, so since S17 a pattern of 1024 bytes or more is a false
  `G-FAIL-05` block (a 1200-byte `src/**/*.{ext000,…,ext169}` → rc 2; the base allowed it). Fails closed; rare. → Name
  patterns in the "Not exhaustive" flag and the CHANGELOG, or limit the check to components that exist (future intent).
- [MINOR] `docs/enforcement.md:27` lists only SIGKILL and hooks that can't start or time out as not covered; the
  CHANGELOG and the spec also list signal streams, other and agent-sent signals, and the pattern-list swap race. It
  claims nothing false. → Align the paragraph.
- [MINOR] `tests/test_shell_hooks.py:1993`: the multi-byte row sets `LC_ALL=C.UTF-8`; on a host without that locale
  (stock macOS) bash counts bytes anyway and the row can't catch a regression. → Skip unless a UTF-8 locale exists.
- [NIT] The length limit applies to every intermediate candidate, so `<6×200 missing>/../../../../../../x` is refused
  while GNU `realpath -m` returns the short path. Fails closed; matches R-11's "candidate" wording.
- [MINOR, process] The S17/S18 red commits carry no `Red:` line; both were re-run and fail as intended.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S1-S16 | as in rounds 1-3 | | ✅ (rounds 1-3) |
| S17 | 128c51e | bcda7cc | ✅ 3 failures: missing tail `(0, path) != (1, '')`, multi-byte, Write missingdir `0 != 2` |
| S18 | 102962e | bdcd80c, 867287a | ✅ 2 failures (guard-files, guard-read) |
| S19 | verification | a986a7d | `make check` re-run: 625 OK, 3 skipped |

The green commits touch no test file.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | all six ACs met; AC-6's wording now matches the code |
| Security | 25 | 23 | security reviewer's PASS score; (f) and (g) deferred, not closed, but stated truthfully |
| Test quality & test-first | 20 | 19 | red-then-green for every step, re-run by two reviewers; the multi-byte row depends on a `C.UTF-8` locale |
| Plan conformance | 10 | 10 | all steps and deviations logged; every earlier finding fixed or deliberately deferred |
| Maintainability | 5 | 4 | trap copied into five guards by design; the Glob-pattern false block isn't documented |
| **Total** | 100 | **96** | PASS: ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met. The human decides the merge |

### Outstanding (not blocking)
1. The four MINOR items above (Glob/Grep patterns of 1024+ bytes; `docs/enforcement.md` residuals; the multi-byte
   row's locale; `Red:` lines), fixable here or in the future intent.
2. The future intent: W17, `~`/whitespace, `notebook_path`, (c)-(g), the FUSE route under (f).
3. Native macOS verification (`/bin/bash` 3.2, BSD `cat`, `head`, `readlink`).
