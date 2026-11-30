---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: beb62302445d13294c8da0ec8ed76e45cf7fb9d1
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-30
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 8. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base
     (main, merge-base f2e909f), read-only, and told to ignore the round-7 review. Before this file was written, the
     reviewing session reproduced two findings: S35's per-token cost (4000 `..` tokens under the lock: 21.4 s at HEAD,
     16.6 s at the base) and Bash 3.2's super-linear plain-`*` matching (`*a*a*a*a*b*`: 1 s at 100 characters, 2 s at
     140; bash 5.3 stays at 0.00 s up to 4000).
     Rounds 1-7: CHANGES_REQUESTED 71, 80, 90; PASS 96; CHANGES_REQUESTED 93, 86, 89. -->

## Summary
**CHANGES_REQUESTED, 89/100.** S33-S40 close the round-7 findings as written, as the reviewers reproduced:
- an extglob list now gives `G-FAIL-06` within seconds;
- a missing shipped list gives `G-FAIL-06` at the six bash call sites;
- the test lock catches `..`, `./`, `//` and repo links;
- an unflagged exit 2 gives `G-FAIL-05`;
- the credential scan fails closed;
- the messages are short.

No reviewer found a CRITICAL or HIGH finding, and nothing that the base blocked is now allowed.

The verdict is CHANGES_REQUESTED for two reasons. First, **AC-2 is only partly met**. Second, **S35 added a MEDIUM regression**:
- **S35:** guard-bash starts a subshell for every token that holds `..`, so under the test lock a padded write to a
  locked test passes the 60 s hook timeout at a smaller command size than at the base (about 54 KB, against about
  66 KB).
- **R-3's claim is false on Bash 3.2:** under Bash 3.2 (stock macOS `/bin/bash`), plain `*` globs backtrack, so an
  agent-written project list can hold guard-read past the timeout. That is the route round 7 closed for extglob.
- **The changelog overstates S34:** guard-bash's Python secret scan still reads a missing shipped `secret-paths` as no
  rules.

Two more pre-existing gaps are unrecorded:
- the test lock misses stuck redirections (`>>tests/…`, `2>tests/…`);
- the residual (i) also lets a padded production deploy through `guard-deploy`.

Commands run by the reviewers:
- **`make check`:** `Ran 649 tests … OK (skipped=3)`, exit 0 (verifier, code-reviewer).
- **`make validate`:** passed, with the existing warning.
- **`bin/sdlc validate 0020`:** 0 errors, one warning: 6 ACs is more than 5.
- **Bash 3.2 (verifier):** Docker `bash:3.2`, GNU bash 3.2.57 (musl), no `realpath -m`, uid 65534, a read-only
  `git archive` of beb6230. `bash -n` was OK, and the eight classes gave 104 OK with none skipped. bash 5.3.9: the same
  104 OK.
- **Red commits re-run (code-reviewer):** da559f2 gave 11 failures and acf4913 gave 17, as their `Red:` lines say.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1208-:1376; unflagged exit 2 and a preset flag :1393; one message per block :1410; signals :1509; `MessagesAndScan::test_credential_scan_failure_blocks` :2102 |
| AC-2 | ⚠️ partial | `PatternListErrors` :1652-:1991 (extglob :1789, every caller within 15 s :1802, missing shipped list :1956, :1972); `TestLockForms` :2041, :2053, :2062. **Not met as worded:** "4000 tokens within seconds" fails for `..` tokens (21.4 s at HEAD, 16.6 s at the base; 71 s under Bash 3.2 for 67 KB), and "a shipped list that is absent gives `G-FAIL-06` through every caller" doesn't hold for guard-bash's secret scan (Security) |
| AC-3 | ✅ met | `ParserStatus` :1556, :1566; `Ids::test_fail_closed_paths_carry_ids` :887 |
| AC-4 | ✅ met | :1243, :1256, :1448, :1471, :1841, :1846, :2433, :2719 |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, and the eight classes under Bash 3.2 (verifier) and bash 5.3 |
| AC-6 | ✅ met | `RealPath` :2166-:2703; S35's link form in guard-tests |

## Security
Security reviewer: **PASS, 21/25** (0 CRITICAL or HIGH, no regression found against the base). The code-reviewer
proposed 21/25 too, but found the S35 regression, which the security reviewer counted only as a claim-accuracy LOW.

**Held, as verified:**
- **Explicit authorization at the boundary:** a status 2 counts as a block only when it is flagged.
- **Bounded path walks on Bash 3.2:** at most 2 s for a 4090-byte `x/../` path and a 20-link chain.
- **The extglob refusal:** it is quoted and can't be bypassed through the five operators.
- **No list contents or file contents in the new messages.**

**Findings:**
- **[MEDIUM] NEW (S35), guard-bash under the test lock: a subshell per `..` token lowers the timeout bypass.**
  - **Location:** `hooks/guard-bash.sh:124-131` runs `lex=$(cd "$root" && lexical_path "$tok")` for each token that
    holds `..`, `/./` or `//`.
  - **Measured (code-reviewer):**

    | Command | HEAD | Base |
    |---|---|---|
    | 4000 `..` tokens | 12.6 s | (2.0 s at HEAD for 4000 plain tokens) |
    | 15000 `..` tokens | 55.6 s | 40.1 s |
    | `sed -i s/x/y/ <18000 × ..> tests/test_x.py` (54 KB) | 71.0 s, past the 60 s hook timeout, so the write goes through | 51.3 s, blocks in time |

  - **Reproduced (reviewing session):** 4000 tokens took 21.4 s at HEAD and 16.6 s at the base.
  - **Nothing else enforces the lock:** `lib/sdlc_engine/guards.py` has no test-lock rule.
  - **Fix:** compute the lexical form in-process. `lexical_path` can return its result by `printf -v` instead of
    `$(…)`, or the result can be cached per distinct token. Then test about 4000 `..` tokens under a bound.
- **[MEDIUM] PRE-EXISTING, contradicts spec R-3 ("plain `*`, `?` and `[…]` stay linear"): Bash 3.2's matcher
  backtracks on plain stars.**
  - **Location:** `hooks/lib.sh:99` (`[[ "$rel" == $glob ]]`); `read_list` refuses only extglob operators.
  - **Measured:** on Bash 3.2, `*a*a*a*a*b*` took 16 s against 200 characters (security reviewer). The reviewing
    session measured 1 s and 2 s at 100 and 140 characters; bash 5.3 took 0.00 s at 4000.
  - **Scenario:** a repo without `.aiops/`, on stock macOS (`/usr/bin/env bash` finds `/bin/bash` 3.2).
    1. The agent writes `.aiops/config/secret-paths` holding `*a*a*a*a*a*b* x`.
    2. It creates a repo symlink named with 160 `a`s that points to a private key.
    3. It Reads the symlink.
  - **Result (Docker `bash:3.2`):** 120 characters blocked after 27 s. At 160 characters, `timeout 90` sent TERM and
    the guard answered only after 161 s. The base was killed at 90 s. The Read goes through.
  - **Fix:** in `read_list`, refuse a pattern line with more than two `*` (`G-FAIL-06`); no shipped list has more than
    two. Or bound the matched `rel` length on Bash below 4. Otherwise, correct R-3 and E7 and record it as a residual.
- **[MEDIUM] PRE-EXISTING, contradicts the CHANGELOG and `docs/enforcement.md` (S34, S39): guard-bash's secret scan
  still reads a missing shipped `secret-paths` as no rules.**
  - **Location:** `lib/sdlc_engine/secret_scan.py:40-45` (`patterns()`) skips a list for which `is_file()` is false.
  - **Repro (code-reviewer):** with `defaults/secret-paths` removed or replaced by a directory, Bash `cat .env` gives
    rc 0, while Read of `.env` gives `G-FAIL-06`.
  - **Fix:** make `patterns()` fail (non-zero, so `G-FAIL-03`) when the plugin's list is missing or not a regular
    file. Or record it as a residual and correct the CHANGELOG and `enforcement.md`.
- **[MEDIUM] PRE-EXISTING, unrecorded: the test lock misses stuck redirections and quoted parts.**
  - **Location:** `hooks/guard-bash.sh:118`. `tok=${tok#>}` strips a single `>`, and quotes are stripped only at a
    token's ends.
  - **Repro (security reviewer, lock set):** all of these give rc 0 at HEAD and at the base:
    - `echo x >>tests/test_x.py`
    - `2>tests/…`, `&>tests/…`, `1>tests/…`, `>|tests/…`
    - `echo x>tests/test_x.py`
    - `cp a 'tests'/test_x.py`
  - **Fix:** strip a leading `[0-9&]*>+|?` and split tokens at redirection operators; remove quotes inside the token.
    Alternatively, move the lock check into `guards.check_bash`, which already parses redirections. Or record it with
    (j).
- **[LOW] PRE-EXISTING, partly recorded: residual (i) also defeats `guard-deploy`.**
  - **Location:** its `[^;&|]*` regexes (`hooks/guard-deploy.sh:54-60`) are quadratic: a padded prod deploy command
    took 16 s at 126 KB (base: 15.9 s) and 63.7 s at 252 KB.
  - **Message:** `G-DEPLOY-01` echoes the whole command.
  - **Fix:** name guard-deploy in (i), or bound the command length (block over 64 KB); cut the echo.
- **[LOW] PRE-EXISTING:** `G-TOOL-01` and `G-TOOL-04` (`hooks/guard-files.sh:152`, `:183`) still echo `'$path'` whole,
  up to 4096 bytes. → Use `short_path`.

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | explicit allow and the flagged EXIT trap; every G-FAIL message names a reason and a procedure |
| E7 (timeouts, swapped list, path walks, extglob) | **Partly: misstated** | path walks bounded (≤ 2 s on Bash 3.2) and extglob refused; but plain-`*` lists backtrack on Bash 3.2, (i) also covers guard-deploy, and S35 lowers the test-lock timeout size |
| macOS unverified | As stated | it also hides the Bash 3.2 matcher finding, which is a Bash 3.2 behaviour, not a BSD tool one |
| Residual "absent" misreads | As stated | the shipped-list case is fixed in bash, not in `secret_scan.py` |
| Bash 3.2 status-0 exits | Yes | explicit allow; Bash 3.2 classes green |
| Time of check vs time of use | Stated truthfully | unchanged |
| Signals | Stated truthfully | TERM waits for a running `[[ ]]` to finish (161 s in the repro), then blocks |
| Two path forms | Yes | conservative; no fail-open found |
| Not exhaustive | As stated | case-insensitive filesystems (`~/.SSH/ID_RSA` on APFS) not testable on ext4: noted only |
| W17, (c)-(j) | Recorded | the stuck-redirection forms are broader than (j) and unrecorded |
| No secret printed | Yes for new code | pre-existing (d) remains |

## Plan conformance
- **Steps:** S33-S40 are done as written.
- **Deviation log:** it records
  - the S36 assertion updates and the guard-tests reorder;
  - the S37 red-test defect;
  - S40's note that the reviewing session implemented the steps itself.
- **Optional step:** the `docs/architecture.md` update in S39 was skipped, which its "if" allows.
- **Scope:** no out-of-scope file in the diff.
- [LOW] `docs/enforcement.md`'s "Not covered" list doesn't name (j); the CHANGELOG does.
- [LOW] The `G-FAIL-06` summary line in `defaults/rules` still reads "a pattern list isn't a readable regular file".
  Since S33-S34 it also covers extglob content and a missing shipped list, and R-9's text differs. This is not logged.
- [NIT] **Verifier test notes:**
  - `test_lib_sh_load_failures` (:1328) could assert the id without its pre-S37 "if BLOCKED" allowance.
  - Two `real_path` reasons have no test: an empty symlink target and a failing `readlink`.
  - `/proc/<n>/…` is not tested; only `/proc/self`, `/proc/thread-self` and `/dev/fd` are.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S33 | 02392f9 (28 failing subtests) | 4e85c34 | — |
| S34 | 84b1674 (7) | 60217e3 | — |
| S35 | da559f2 (11) | 01f065d | ✅ 11 failures (code-reviewer) |
| S36 | d834d7c (7) | 24c0226 | — |
| S37 | acf4913 (17) | 8a93721 | ✅ 17 failures (code-reviewer) |
| S38 | none (a refactor, planned so) | b7b4867 | net: the PATH-directory tests |
| S39, S40 | docs, verification | 6e0126a, beb6230 | n/a |

Gap: there is no timing test with `..`-heavy tokens under the lock. The 1000-token test passes in 3.5 s, but its cost
grows with the token count, so 4000 tokens and more aren't bounded.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-2 partial (the `..` token time; the Python secret scan on a missing shipped list); R-3's "stay linear" false on Bash 3.2 |
| Security | 25 | 20 | both reviewers proposed 21; −1 for the reproduced S35 regression (a lower timeout threshold for the test lock) |
| Test quality & test-first | 20 | 19 | red-then-green throughout, two reds re-run; no `..`-heavy timing test |
| Plan conformance | 10 | 10 | all steps and deviations logged; round-7 fixes done |
| Maintainability | 5 | 4 | a subshell per token in the hot loop; small message and docs inconsistencies |
| **Total** | 100 | **89** | CHANGES_REQUESTED: AC-2 partial (PASS needs every AC met) |

### Fixes required before the next review
1. **MEDIUM (NEW, S35):** compute the lexical form of a `..` token without a subshell (`printf -v`, or a cache), and
   test about 4000 `..` tokens under the lock within a bound. Reword AC-2 as measured if needed.
2. **MEDIUM (Bash 3.2 matcher):** refuse a pattern line with more than two `*` in `read_list` (`G-FAIL-06`), with a
   test that runs under Bash 3.2. Or correct R-3 and E7 and record it.
3. **MEDIUM (`secret_scan.py`):** fail when the plugin's `secret-paths` is missing or not a regular file (`G-FAIL-03`),
   or record it and correct the CHANGELOG and `enforcement.md`.
4. **MEDIUM (stuck redirections):** under the lock, strip `[0-9&]*>+|?` and split at redirections, unquote inside
   tokens; or record it with (j).
5. **LOW:** name guard-deploy in (i) (or bound it); `short_path` in `G-TOOL-01`/`G-TOOL-04`/`G-DEPLOY-01`; (j) in
   `enforcement.md`; the `G-FAIL-06` summary in `defaults/rules`; the verifier's test nits.
