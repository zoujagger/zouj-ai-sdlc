---
id: 0020
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: cc655b493d0113ad24a76b85cc8ec55dc7c3e5cf
score: 90/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-30
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 9. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base
     (main, merge-base f2e909f), read-only, and told to ignore the round-8 review. Before this file was written, the
     reviewing session reproduced the cost behind the MEDIUM: `read_list` takes 1.1 s on a 1 MiB list of two-star
     patterns (S42's per-line check).
     Rounds 1-8: CHANGES_REQUESTED 71, 80, 90; PASS 96; CHANGES_REQUESTED 93, 86, 89, 89. -->

## Summary
**PASS, 90/100.** S41-S48 and a5ceab6 close the round-8 findings, as the reviewers reproduced:
- **The test lock's `..` tokens:** they cost about what plain ones do (1.08 s against 0.26 s for 3000 tokens, 8.58 s
  before S41).
- **The test lock's other gaps:** it sees stuck redirections and inner quotes.
- **Patterns with more than two `*`:** they are refused, closing the Bash 3.2 backtracking route.
- **The secret-read scan:** it fails closed on a list it can't use.
- **guard-deploy:** it bounds a command at 64 KB.
- **Messages:** they echo short paths.

The verifier ran AC-1 to AC-6 on bash 5.3 and on Bash 3.2 (Docker, uid 65534): all are met. No reviewer found a
BLOCKER, CRITICAL or HIGH finding, or a new route by which a guard fails open.

One MEDIUM remains, **pre-existing but made worse by this change and only partly recorded**:
- **The route:** an agent-written 1 MiB project list of *legal* two-star patterns, with a Read of a ~4 KB path that
  resolves short, holds guard-read for 52 s, against 39 s at the base.
- **Where it stands:** that is under a 60 s hook timeout on this host, but close to it.
- **What to do:** record it, or fix it in the follow-up intent.

There are also five LOW items: a deploy-bound margin, a Bash 3.2 empty-token corner, a scan/bash consistency gap, a
timing test with a thin margin, and a borderline 7 s decision under the lock.

Commands run by the reviewers:
- **`make check`:** `Ran 662 tests … OK (skipped=3)`, exit 0 (verifier, code-reviewer). The skips are the inherited
  `test_playbook` ones.
- **`make validate`:** passed, with the existing root `CLAUDE.md` warning.
- **`bin/sdlc validate 0020`:** 0 errors (6 ACs warning).
- **Bash 3.2 (verifier):** Docker `bash:3.2`, 3.2.57 musl, `realpath -m` absent (rc 1), uid 65534, writable copy of
  a `git archive` of cc655b4. `bash -n` OK; nine classes, 117 tests OK, none skipped.
- **Security reviewer:** `pytest tests/test_shell_hooks.py` gave 129 passed, 353 subtests.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1201-:1495 (exit 1/127, lib.sh missing, unreadable, broken or `exit 0`, `set -u`, bare `exit 0`, allow in a child, preset flags, closed stderr, unflagged exit 2 :1378, one message per block :1395, signals :1495) |
| AC-2 | ✅ met | `PatternListErrors` :1607-:2034 (extglob :1794, :1802; more than two `*` :1832, :1848; shipped lists :1842; every call site :1975; missing shipped list :1999, :2016); `TestLockForms` :2061-:2142 (`..`/`.`/`//`/links, stuck redirections :2102, `..` cost :2117); 4000 tokens :2816; `SecretScanLists` :2232-:2280 |
| AC-3 | ✅ met | `ParserStatus` :1556, :1566 |
| AC-4 | ✅ met | structure :1240, :1450, :1474; no `realpath` :2927; shipped-list matching :1873, :1878; empty `file_path` :2641 |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, nine classes under Bash 3.2 (verifier) and bash 5.3 |
| AC-6 | ✅ met | `RealPath` :2289-:2911 (GNU table :2335, `readlink` failure :2398, `/proc/<pid>` :2411, bounds :2706, :2760, :2787, pattern mode :2882) |

## Security
Security reviewer: **PASS, 21/25** (0 CRITICAL or HIGH). Verified on bash 5 and Bash 3.2:
- **The fail-closed boundary:** a broken, missing or `exit 0` lib.sh gives 2 in all five guards, and a preset
  `_guard_allowed` is ignored.
- **The bounds:** the 1024-byte resolved-path cap fires in about 1 s.
- **The list errors:** extglob and FIFO lists give `G-FAIL-06`, and `ListError` gives `G-FAIL-03`.
- **No secret contents** appear in any message.

Findings:
- **[MEDIUM] PRE-EXISTING, worse at HEAD, partly recorded: a mass of legal two-star patterns holds guard-read near
  the hook timeout.**
  - **Location:** `hooks/lib.sh` `read_list`/`match_list`/`config_match`; the candidate loop in `hooks/guard-read.sh`.
  - **Scenario:** a repo without `.aiops/`.
    1. The agent writes a 1 MiB `.aiops/config/secret-paths` of `*a*b` lines. They have two stars, so R-3 accepts
       them.
    2. It Reads a ~4000-byte `a/../`… path that resolves short.
    3. The raw candidate is matched against every pattern before the resolved candidates are checked.
  - **Measured (security reviewer, `sec/run4.sh`):** HEAD allows after 52 s (`*..*z` lines: 43 s); the base allows
    after 39 s.
  - **Why HEAD is slower:** `read_list`'s S42 per-line check (1.1 s on a 1 MiB list, reproduced) runs once per
    candidate, and the lexical forms raised the candidates from 4 to 6.
  - **Impact:** under a 60 s timeout nothing passes on this host. On a slower host, or with a shorter timeout, the
    guard is killed before it checks the resolved candidate, and the Read goes through.
  - **The spec:** E7's "two stars take 0.05 s" is a single-match figure; it doesn't state the aggregate.
  - **Fix (follow-up intent, as E7's own note proposes):** one bounded read per guard run, from which the size, the
    checks and the patterns all come; a cap on the patterns or bytes matched per call. Meanwhile, record the
    aggregate in E7 and the CHANGELOG's "Not covered".
- **[LOW] guard-deploy's 64 KB bound leaves about a 3× margin** (code-reviewer, `r9/deploy_times.sh`).
  - **Measured:** 65000-byte commands of repeated trigger words take up to 19.3 s on glibc (`fly up`), 0 s on Bash
    3.2/musl.
  - **Spec:** R-14 says it "closes that part"; nothing passes a 60 s timeout today.
  - **Fix:** lower the bound to 16-32 KB, or state the worst case.
- **[LOW] Under the test lock, guard-bash may report a broken plugin for a command of only redirections** (NEW in
  S44, code-reviewer).
  - **Location:** `hooks/guard-bash.sh:137-140`.
  - **Repro:** a command of only `>` leaves `toks` empty. On Bash 3.2, `"${toks[@]}"` is unbound under `set -u`, so
    the guard blocks with `G-FAIL-05` "exited 0 without an explicit allow". It fails closed and is practically
    unreachable.
  - **Fix:** use `${toks[@]+"${toks[@]}"}`, as `is_tp` does. The same pattern already exists at
    `hooks/guard-files.sh:89` for an empty `PATH`.
- **[LOW] The secret scan and the bash lists disagree when `.aiops/config` is a regular file** (code-reviewer).
  - **What happens:** `patterns()` reads the project list as absent, while `read_list` gives `G-FAIL-06`. It conforms
    to R-15.
  - **Fix:** mirror `list_absent`.
- **[LOW] A guard-bash lock decision on a 35 KB command takes about 7 s on bash 5** (security reviewer). That is
  within AC-2's "within seconds" but tight on a slower host, and mostly the tokenizer, (i).

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | every internal, list and path error exits 2 on bash 5 and 3.2 |
| E7 (timeouts, swapped list, path walks, patterns) | **Partly: overstated** | extglob and more than two `*` refused as claimed; a 1 MiB list of two-star patterns against a ~4 KB raw path takes 43-52 s at HEAD (39 s at the base), not recorded |
| macOS unverified | As stated | not tested |
| Residual "absent" misreads | As stated | the scan's `.aiops/config`-is-a-file case (LOW) |
| Bash 3.2 status-0 exits | Yes | explicit authorization, checked on 3.2 |
| Time of check vs time of use | Stated truthfully | unchanged |
| Signals | Stated truthfully | the traps are in all five guards |
| Two path forms | Yes (conservative) | either form blocks |
| Not exhaustive | Yes for the listed cases | the 1024 cap, `/proc` and newlines block |
| No secret printed | Yes | `short_path`; names and status only |

## Plan conformance
- **Steps:** S1-S48 are all ticked and match the diff.
- **a5ceab6:** the Bash 3.2 fix, found by S48, is outside the Steps but logged with its reason and its red evidence
  (the Bash 3.2 run).
- **Scope:** no unlogged out-of-scope code.
- [INFO] S43's green commit (7d6c2c2) also widened `G-FAIL-03`'s Procedure in `hooks/lib.sh`. The Deviation log
  names the wording but not the file.

## Test-first evidence
| Step | Red | Green |
|---|---|---|
| S41 | 15b2e21 | cb54ca0 |
| S42 | 31da834 | 90dea56 |
| S43 | c71320c | 7d6c2c2 (test expectation corrected, logged) |
| S44 | 900d9a6 | f58a4fd |
| S45 | 5248ce8 | 28c5e64 |
| S46 | test-only, red by mutation (3 mutants, all failing) | 6ba0c1c |
| a5ceab6 | the Bash 3.2 run (4 failures, then 1), no separate red commit | a5ceab6 |

[LOW, test quality] `test_dotted_tokens_cost_like_plain_ones` subtracts two wall-clock runs, each including the
tokenizer: 1.08 s against a 1.39 s bound. It may flake on a loaded CI runner. → Compare medians, or use an absolute
ceiling.

Verifier gaps, none blocking:
- shellcheck isn't installed locally, so it ran only in CI.
- No socket list is tested.
- Extglob and three-star lists are checked at the guard level only through secret-paths and test-paths.
- SIGINT/SIGHUP and a closed stderr are not tested in every guard.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | every AC met; E7 overstates the pattern route (two-star aggregate) and R-14's margin |
| Security | 25 | 21 | security reviewer: one MEDIUM, pre-existing but made worse by S42's per-candidate check; no fail-open on this host |
| Test quality & test-first | 20 | 18 | red then green throughout; a5ceab6 without a red commit; one timing test with a thin margin |
| Plan conformance | 10 | 10 | all steps and deviations logged |
| Maintainability | 5 | 4 | lists read and checked once per candidate in guard-read and guard-files; heavy but accurate comments |
| **Total** | 100 | **90** | **PASS**: ≥ 80, no BLOCKER, CRITICAL or HIGH, every AC met |

### Recommended before or soon after merge (not required for PASS)
1. **MEDIUM:** record the two-star aggregate in E7 and the CHANGELOG's "Not covered". In the follow-up intent, read
   each list once per guard run and cap the matching work per call.
2. **LOW:**
   - `${toks[@]+"${toks[@]}"}` in guard-bash, and the same idiom at `guard-files.sh:89`;
   - a lower deploy bound, or the stated worst case;
   - `patterns()` mirroring `list_absent`;
   - a sturdier ratio test.
