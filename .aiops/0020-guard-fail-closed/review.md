---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: e5ccfe978638ddf84794bec793c7afc051de7b5a
score: 80/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 2. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only. The verifier also re-ran the Bash 3.2 verification in Docker on a `git archive` export. The new
     HIGH finding was reproduced by the implementing session before this file was written.
     Round 1 (2d4173a, 771fd1d): CHANGES_REQUESTED, 71/100; its findings are re-checked below. -->

## Summary
Every finding of round 1 is fixed and tested (S8-S11), the red commits really fail, and the change passes under
Bash 3.2 and bash 5.3. One new HIGH remains: `real_path` resolves `/proc/self` (and `/proc/thread-self`, `/dev/fd`)
in the wrong process, so a path through them escapes `G-TOOL-01`, `G-TOOL-04` and project-only `G-SEC-06` patterns
that the base code (GNU `realpath -m`) blocked. **CHANGES_REQUESTED, 80/100:** the total reaches the threshold, but a
HIGH finding blocks a PASS. The security reviewer also reports four issues that exist in the base code too (not
regressions); one of them contradicts a spec flag (E7).

Commands run by the reviewers: `make check` → `Ran 621 tests … OK (skipped=3)` (verifier and code-reviewer);
`make validate` → passed with the existing root `CLAUDE.md` warning; `bin/sdlc validate 0020` → 0 errors (6 ACs
warning); `bash -n` OK; **Bash 3.2** (verifier, `bash:3.2`, GNU bash 3.2.57 musl, BusyBox `readlink`, no
`realpath -m`, uid 65534, read-only export): 76 tests OK, none skipped. Red commits re-run from exports (6c2bc3c,
e843d78, 151fa9a, 66d3a12): each fails as logged. Fuzz: 12,000 (verifier) and 9,000 (code-reviewer) random paths over
link trees gave 0 differences from GNU `realpath -m` (outside the specified failures); 3,000 `lexical_path` results
equal `posixpath.normpath`. The fuzz trees contained no `/proc` paths.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_shell_hooks.py` `GuardFailClosed`: E1 :1208, E2 :1213, E5 :1220, E6 :1238, `lib.sh` load failures :1308, `lib.sh` `exit 0` :1331, `set -u` :1339, bare `exit 0` :1345, error before allow :1351, allow in a child :1360, preset flag :1369, closed stderr :1376, TERM ×5 / INT / HUP :1429; code `hooks/guard-*.sh:8-28` |
| AC-2 | ✅ met | `PatternListErrors` :1572, :1591, :1599, :1608, non-regular lists under a timeout :1643, FIFO at a call site :1662, no fall-through :1705/:1714, `is_test_path` :1726, call sites × 2 locations :1764, absent lists :1786, relative `list_absent` :1633; code `hooks/lib.sh:81` |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | structure (4 traps, no bare `exit 0`, no `exec`, allowed `_guard_allow` forms, `\|\| :`) :1391; baselines :1256; no `realpath` :2106; shipped-list equivalence :1677; last line :1672; empty `file_path` with a control :2075; 8 `_guard_allow` sites |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, and the six classes under Bash 3.2 (re-run by the verifier) and bash 5.3 |
| AC-6 | ⚠️ partial | `RealPath` table (18 rows vs GNU) :1860, lexical table :1901, failures :1923, guard-files :1949, guard-read :2002, reappearing links :2026, lexical-only and physical-only :2042, guard-read both routes :2058, path message :2094; fuzz 0 differences. **But** `/proc/self`-relative paths are resolved differently from GNU and from the kernel (Security, finding 1). Not tested at guard level: a newline in `file_path`, and a lexical-only route into the plugin (`G-TOOL-01`) |

## Security
- **[HIGH] NEW: `real_path` resolves `/proc/self`, `/proc/thread-self` and `/dev/fd` in the wrong process.**
  `hooks/lib.sh` `real_path` (the `readlink "$q"` branch), used at `guard-files.sh:64-66` and `guard-read.sh:50-52`.
  `readlink /proc/self` runs in its own short-lived child and returns that child's pid; the walk then keeps
  `/proc/<dead pid>/root/…` as text. GNU `realpath -m` (base) and Claude Code's own process resolve it in one process.
  Reproduced by the implementing session: `real_path "/proc/self/root$HOME/bin/x"` → `/proc/1772918/root/<home>/bin/x`
  (the lexical form likewise), GNU → `<home>/bin/x`. The security reviewer's runs (base → head): Write
  `/proc/self/root$HOME/bin/x` 2 (`G-TOOL-04`) → 0; `/proc/self/cwd/../home/bin/x` 2 → 0; `/proc/self/root<plugin>/hooks/x`
  2 (`G-TOOL-01`) → 0; Read `/proc/self/cwd/config/prod.yml` and `/proc/self/root<repo>/config/prod.yml` (a project-only
  `secret-paths` pattern) 2 → 0. Not affected: targets that a `*/…` pattern catches as text (`*/.bashrc`,
  `*/.claude/plugins/*`, `*/.ssh/*`). The agent controls `file_path`; no setup is needed. **Fix:** in `real_path`, fail
  closed (status 1, so `G-FAIL-05`) before reading a pid-relative link: any symlink whose physical prefix is under
  `/proc/` (`/proc/self`, `/proc/thread-self`, `/proc/<n>/{root,cwd,exe,fd/*,map_files/*}`, `/proc/<n>/task/…`), and
  `/dev/fd` (a link into `/proc/self/fd`). Tests: those five calls in both guards and in `real_path`'s failures.
- **[HIGH] PRE-EXISTING: a resolved prefix longer than PATH_MAX hides later links.** `real_path` (`[[ -L ]]`/`[[ -e ]]`
  on a prefix over 4096 bytes fail with ENAMETOOLONG, so the component counts as missing and later links stay text).
  With nested directories and a link the agent creates (`mkdir`, `ln`), a 400-byte `file_path` reaches `~/bin` or
  `~/.aws`; base and head both exit 0 (security reviewer, `longpath3.sh`/`longpath4.sh`). GNU `realpath -m` behaves
  the same. **Fix:** fail closed when an existing prefix's next component can't be `lstat`ed for a reason other than
  "missing" (e.g. `${#q} -ge 4096`). Also contradicts R-11's "never an unresolved path".
- **[MEDIUM] PRE-EXISTING, contradicts the spec flag E7 ("closed by R-3"): a huge sparse regular pattern list still
  makes the guard time out.** `glob_match`'s `cat`: `-f` lets a sparse 200 GB file through; the hook times out and
  Claude Code allows the call. In a repo without `.aiops/` the agent can create it. Base and head both time out. **Fix:**
  cap the size before reading (e.g. over 1 MiB → status 2, `G-FAIL-06`); test with a `truncate -s` list.
- **[MEDIUM] PRE-EXISTING: with a project root reached through a symlink, a repo link to a project-only secret passes.**
  `guard-read.sh:58`: `rel_path` strips the logical root from the physical candidates. Base and head both 0. **Fix:**
  also compute `rel` against `real_path "$root"`.
- **[LOW] PRE-EXISTING: a pattern list that links to a secret file echoes its lines in block messages**
  (`printf '%s %s'` of the matching line, shown as `(${hit#* })`). **Fix:** refuse a project list that is a symlink, or
  print only the glob.
- **Also pre-existing (code-reviewer):** Grep with `path` set to a symlink to `$HOME` exits 0 in base and head
  (`secret_scan` doesn't follow the root link), while the literal home path gives `G-SEC-03`. Record with W17.
- Checked and correct: `_guard_allowed` reset before `source`, `_guard_allow` effective only at top level, signals exit
  2, every `glob_match`/`config_match`/`is_test_path` call site checks `rc > 1`, PATH-directory failures handled
  outside `[[ ]]`, `cd "$root"` absolute (no `CDPATH`), newlines, glob characters, dangling links, loops, empty targets
  and unsearchable parents fail closed.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | `list_error` (`G-FAIL-06`), `path_error`/`_guard_exit` (`G-FAIL-05`) |
| E7 (FIFO/device route closed by R-3) | **Partly** | FIFO and devices closed (`lib.sh:81`, tests :1643/:1662); a huge sparse regular list still times out |
| macOS unverified | Not verifiable | Linux only |
| Residual "absent" misreads | As described | the same ENAMETOOLONG class affects `real_path` and isn't listed |
| Bash 3.2 status-0 fatal exits | Yes | trap and flag before `source`; structure :1391; Bash 3.2 run |
| Time of check vs time of use | Residual, documented | also the list's file type (`-f`, then `cat`) |
| Signals | Yes | TERM/INT/HUP exit 2 (:1429); SIGKILL and timeouts residual |
| Two path forms | **Incomplete** | implemented (`guard-files.sh:64-67`, `guard-read.sh:50-56`), but neither form handles `/proc/self` |
| Not exhaustive | **No: real gaps** | `/proc/self` (new); prefixes over PATH_MAX (pre-existing) |
| W17 / `~` / whitespace / `notebook_path` | Unchanged, as stated | + the Grep root-link gap above |
| No secret printed | Mostly | list lines are echoed (LOW above) |

## Plan conformance
- S1-S12 match the diff; every deviation is logged (S8 text parent ae428af, S12 harness d3b2e7d, the S4 docs fixes,
  the re-approvals 8072359/dceb80d/b3003d9). No unlogged deviation, nothing out of scope.
- Round-1 findings: HIGH `missing/..` link — fixed (S8); HIGH FIFO/device — fixed (S9); MAJOR empty `file_path` —
  fixed (S10); MINOR `rules.md` example, CHANGELOG bullets, unsearchable-directory wording, `list_absent`, test
  docstring — fixed (S11); LOW signal message — fixed (signals now exit 2). The `~`/whitespace and `notebook_path` gaps
  were deferred as decided.
- [MINOR] `CHANGELOG.md:24` says `real_path` uses "bash, `cd`, `pwd` and `readlink` only": since S8 it uses neither `cd`
  nor `pwd`.
- [MINOR] `docs/enforcement.md:20-26`: the fail-closed paragraph doesn't mention signals or unresolvable paths
  (`G-FAIL-05`) or non-regular lists (`G-FAIL-06`).
- [MINOR] `hooks/lib.sh:97` and `defaults/rules.md` `## G-FAIL-06`: "exists but can't be read" is wrong for a FIFO, a
  device or a dangling link; the Why line names only "a directory". → "isn't a readable regular file".
- [MINOR] Spec R-11 still describes `..` with `cd -P` and lists a `cd failed` reason the code can't reach (logged S8
  deviation); update on the next amendment.
- [MINOR] Missing guard-level subtests: a newline in `file_path` (both guards already block with `G-FAIL-05`), and a
  lexical-only route into the plugin (`G-TOOL-01`).
- [LOW, documented residual] the `-f` check and `cat` aren't atomic: a racing process could swap in a FIFO between them.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S1-S7 | as in round 1 | | ✅ (round 1) |
| S8 | 6c2bc3c | ae428af | ✅ table rows unresolved, `lexical_path` 127, guard cases fail; physical-only passes as expected |
| S9 | e843d78 | 8d3ba9c | ✅ FIFO and `/dev/zero` time out, `/dev/null` 1, call-site FIFO still running |
| S10 | 151fa9a | da8f6e6 | ✅ both subtests `G-TOOL-04` |
| S11 | 66d3a12 | 688c4f2, 8b12de0 | ✅ TERM -15, structure, message, `list_absent` fail |
| S12 | d3b2e7d (harness, logged) | — | same assertions |

Every green commit for S8-S11 touches no test file.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 32 | AC-6 partial: `/proc/self` paths resolve differently from GNU and the kernel; two AC-6 cases untested at guard level |
| Security | 25 | 16 | one new HIGH (security reviewer's proposal); four pre-existing issues, one contradicting a spec flag |
| Test quality & test-first | 20 | 18 | red-then-green for every step, re-run by two reviewers, plus fuzzing; `/proc` paths and two guard-level cases missing |
| Plan conformance | 10 | 10 | all steps and deviations logged; every round-1 finding addressed |
| Maintainability | 5 | 4 | trap copied into five guards by design; stale `G-FAIL-06` wording; CHANGELOG `cd`/`pwd` |
| **Total** | 100 | **80** | CHANGES_REQUESTED: a HIGH finding blocks PASS regardless of the total |

### Fixes required before the next review
1. `real_path`: fail closed on pid-relative links (`/proc/self`, `/proc/thread-self`, `/proc/<n>/…`, `/dev/fd`), with
   tests in `real_path` and both guards (the new HIGH; AC-6).
2. The MINOR items: CHANGELOG `cd`/`pwd`, `docs/enforcement.md` paragraph, `G-FAIL-06` wording, spec R-11's `cd` note,
   the two guard-level subtests.
3. A decision on the four pre-existing issues (PATH_MAX prefix, sparse list vs the E7 flag, symlinked project root,
   list linked to a secret) and the Grep root-link gap: fix in 0020, or record them with W17 for a future intent (and
   correct the E7 flag either way).
4. These change `## Steps` and spec R-11/R-3 or the flags, so the spec and plan need re-approval; log the deviation.
