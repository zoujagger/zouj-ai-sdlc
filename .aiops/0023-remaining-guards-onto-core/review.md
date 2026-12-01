---
id: 0023
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: e8ebe9a693b4ff70c0284e066f424a6e0fb965e2
score: 78/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-02
---

# Review: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

<!-- State 5 PRE-REVIEW, round 1. Written from the reports of three fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer), each given only the intent folder and the base branch (main = e172c16), run at
     e8ebe9a, read-only. -->

## Summary
The move itself holds:
- **Parity:** all 911 corpus entries give the same results as main through the new adapters and through the
  adapter itself.
- **Scope delivered:** `lib.sh` and jq are gone; the AC-3 glob bound blocks in 0.10 s where main ran past 90 s; the
  AC-4 template-link fix works; the deploy scanner equals bash on more than 90,000 locale-runs.
- **Process:** every `lib/` and `hooks/` change has a tests-only red commit before it.
- **Verifier:** VERIFIED; `make check` 783 OK; `make validate` passes.

**CHANGES_REQUESTED (78/100)**, for two HIGH findings, both reproduced:
1. **guard-bash's `re_cred_print` is cubic in Python.** A 26 KB command keeps guard-bash running past Claude Code's
   60 s hook timeout, so every rule after it fails open. Main decides the same command in 6 s.
2. **stop-verify's loop guard is bypassed** when the engine fails inside Python. A broken `inner_loop.py` then blocks
   every Stop, and the stops loop.

Three MEDIUM findings are also open: a new flaky wall-clock test, a stricter decision from the shared deadline that
wasn't logged, and the engine's unbounded glob, which is a Known gap that is still reachable.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core_parity.py:63` `test_corpus_matches`, `:41` `test_corpus_covers_every_rule`, `:47` `test_0022_entries_unchanged`; `tests/test_core.py:787` `Adapter.test_corpus_through_the_adapter`; `Deploy` (`:1159` `test_scanner_equals_bash`, `:1200` `test_worst_case_is_linear`), `BashRule.test_regexes_equal_bash` (`:1710`), `TestsRule` (`:1294`), `Port` (`:86`, `:108`). 911 entries (guard-bash 554, guard-read 130, guard-files 95, guard-deploy 86, guard-tests 46); stricter entries logged (S2, S5, S7, S8). The security reviewer's 31 odd payload shapes are equal or stricter, except LOW 3 below |
| AC-2 | ⚠️ partial | `tests/test_shell_hooks.py:1363` `NoLibSh.test_lib_sh_is_gone`, `:1378` `ShellAdapters`, `:1805` `InnerLoopAdapters`, `:1560` `InnerLoop`; `tests/test_core.py:2092` `InnerLoopUnit`, `:394` `Paths.test_matches_recorded_lib_sh_results`. `lib.sh` is absent and nothing in hooks/, bin/, lib/ or templates/ names it; the scripts are 17/17/17/22/23 lines; `hooks.json` is unchanged. **But** the loop guard fails for a failure inside the engine (HIGH 2): an exception in the inner-loop path exits 2, so the shell's `stop_hook_active` fallback never runs, and no test covers that case |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:1188` `GlobBound.test_huge_and_deep_globs_block_fast` (both spec commands, under 10 s, `G-FAIL-03`, the glob named, "1,024 directory entries"); `tests/test_core.py:629` `ScanBounds` (`:659` walker equals `glob`, `:673` entry cap, `:701` deadline per entry, `:752` Grep and Glob). S15 measured branch 0.10/0.11 s against main past 90 s; the security reviewer reproduced it |
| AC-4 | ✅ met | `tests/test_core.py:487` `Rules.test_template_named_link_is_checked_per_form` (`keys.pub` → `~/.ssh`, `.env.example` → `secrets/`, plain-named controls, real `id.pub` and `docs/.env.example` allowed); corpus `read-000..003`; `core/rules/read.py:57-59` probes per form |
| AC-5 | ⚠️ partial | `tests/test_shell_hooks.py:2451` `test_work_count_catches_a_per_token_cost` (two committed mutants), `:2474`, `:2488` (work counts, no clock); `tests/test_cli.py:1323` `test_docs_describe_0023`. Latency: guard-bash 62 vs 74 ms; guard-tests with the lock on 52 vs 70 ms; guard-deploy 42 vs 37 ms and guard-tests with the lock off 50 vs 24 ms pass only against the slowest parallel hook (stress-test decision 1). **But** the branch adds a new flaky wall-clock test, `tests/test_core.py:2034` (MEDIUM 1) |

## Security
- **[HIGH] `lib/sdlc_engine/core/rules/bash.py:31-35`, evaluated at `:186`: `re_cred_print`'s gcloud alternative is
  cubic in Python's `re`, with no command-length bound in `decide()` (`:158`). (security-reviewer, reproduced end to
  end)**
  - **Why:** `[^;&|]*` and `[a-z-]*` overlap on a run of `print-`, so the cost grows as (`gcloud auth ` starts) × (the
    run's length)². In-process: 4.8 KB 0.43 s, 9.6 KB 2.6 s, 19 KB 21.4 s.
  - **Measured** through `hooks/guard-bash.sh`, payload `"gcloud auth "*k + "print-"*2k + "x; gh auth token"`:

    | k (size) | branch | main |
    |---|---|---|
    | 800 | 26.4 s | 3.19 s |
    | 1100 (26 KB) | 72.5 s | 6.1 s |

    On the 26 KB payload, guard-deploy (0.06 s) and `engine.sh pre-bash` (5.4 s) allow. So past the 60 s timeout,
    `gh auth token` runs.
  - **Rules skipped:** every rule after `re_cred_print`, in every repo: G-ENV-01/03/04/05, G-BASH-07, and with
    `.aiops/` G-MERGE-04 and G-TEST-01/02.
  - **Claims it disproves:** the spec's Security flag ("single-gap patterns … quadratic in Python, as in bash") and the
    plan's planning probe ("none took > 0.2 s on 64 KB adversarial inputs").
  - **Fix:**
    - evaluate the gcloud alternative in linear time (deploy-style scanner, or one pass per `[a-z-]` stretch inside
      each `;&|`-free run);
    - add a `BashRule` sweep test: every constant on repeated two-unit inputs at 4 and 8 KB, growth ratio < ~5;
    - add a guard-bash command-length bound like guard-deploy's 65,536-byte `G-FAIL-05`, with a worst-case timing test
      at the bound.
- **[HIGH] `lib/sdlc_engine/adapters/claude_code.py:215-221` (and `:180-193`), `hooks/stop-verify.sh:21-22`: the
  stop-verify loop guard is bypassed when the engine fails inside Python. (code-reviewer, reproduced with a copied
  plugin whose `inner_loop.py` raises, and with one that has a SyntaxError)**
  - **Why:** `main()` turns any exception on the inner-loop path into status 2 (`port.internal`). Examples: an
    ImportError or SyntaxError in `inner_loop.py`, an error in `enabled()`, a subprocess error. The shell passes 0 and 2
    through, so the `stop_hook_active` regex fallback never runs. Inside Python, `_second_stop(raw)` is read only after
    the import and `enabled()`.
  - **Result:** both `{"stop_hook_active": false}` and `true` exit 2 with `G-FAIL-05`, so every Stop blocks and the
    stops loop (for example, after a half-applied plugin update). This violates the decided R-7 mitigation ("blocks
    once … can't loop the stops"), and the CHANGELOG's claim is wrong.
  - **Scope:** the security reviewer confirmed that a failure *inside* `make check` doesn't loop: `_second_stop` is
    read before `stop_verify()`. The gap is failures before that point.
  - **Fix:**
    - read `_second_stop(raw)` first and catch around everything on the stop-verify path, or exit with a status other
      than 0 or 2 on an internal crash so the shell fallback applies;
    - add the probe as a test.
- **[MEDIUM] `lib/sdlc_engine/guards.py:1071-1089` (`_expand`, unbounded `glob.glob`): left open and reachable by a
  form the new bound doesn't cover. (security-reviewer, reproduced; main behaves the same)**
  - **Scenario:** in an initialized repo, `echo x > /*/*/*/*/*/nomatch*; rm -rf .aiops`.
    - guard-bash allows it in 0.07 s: `check_shell` scans words, not redirect targets.
    - `engine.sh pre-bash` was still running at 70 s, so G-FILE-05 and the `.aiops` deletion protection fail open by
      timeout.
    - For plain glob words (`rm -f /*/*/*/*/*/nomatch*`), the branch's guard-bash now blocks in 0.10 s and covers it.
  - **Status:** a decided Known gap (spec OQ 6), now documented; but the redirect route shows the new bound doesn't
    stand in for it.
  - **Fix:** bound `guards._expand` with `secret_scan._walk`, or scan redirect targets in `check_shell`. Otherwise keep
    it in Known gaps, named as a fail-open route.
- **[LOW] `lib/sdlc_engine/adapters/claude_code.py:83`: a non-string `tool_input.command` (a list) is now allowed by
  guard-bash; main's scan crashed and blocked.**
  - Claude Code validates the Bash schema, so a real call shouldn't reach the hook in this shape.
  - **Fix:** raise `PayloadError` (`G-FAIL-02`) when `command` isn't a string or null.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| Parity gap fails open | Partly | decisions match (corpus, 31 shapes); timing doesn't: HIGH 1 turns a decision main makes in 6 s into a fail-open |
| Python `re` cubic past 60 s | guard-deploy yes; **guard-bash no** | deploy scanner linear and equal to bash (0 diffs in 90k locale-runs, worst case ≤ 0.107 s at 64 KB); `re_cred_print` cubic (HIGH 1) |
| python3 a single point of failure | Yes | `/usr/bin/python3` first, `-I`, `G-FAIL-04/05`; the inner-loop hooks test `.aiops/` in shell before python3 |
| stop-verify loop | **Partly** | holds for failures inside `make check`; not for failures inside the engine before `_second_stop` (HIGH 2) |
| Planted module or program | Yes | `-I`, the plugin's `lib/` only; `make`/`git` from PATH by design |
| Glob bound (AC-3) | Yes for guard-bash and guard-read | 0.10 s against more than 90 s; the engine's `_expand` is still open (MEDIUM) |
| Template link (AC-4) | Yes in the read rule | the shell scan's name exemption is still open (decided Known gap, OQ 8) |
| Deadline vs 60 s timeout | **No** for guard-bash | regexes unbounded and one is cubic (HIGH 1) |
| guard-deploy cap and patterns | Yes | cap kept; patterns byte for byte; differential under bash 5 and Bash 3.2 |

## Other findings
- **[MEDIUM] `tests/test_core.py:2034-2041` `BashRule.test_many_dotted_words_are_quick`: a new wall-clock test with a
  5 s ceiling.**
  - It failed once in the code review (5.27 s on a loaded 12-core host, then 4.54 s twice) and in S15's Bash 3.2 run
    (8.86 s).
  - `make check` gates every Stop, so this contradicts R-10/AC-5's intent.
  - **Fix:** use S9's work-count helper, or keep only a 60 s hang guard.
- **[MEDIUM] `lib/sdlc_engine/core/rules/bash.py:182,221`: the secret scan and the lock words share one 10 s
  deadline, which gives a new stricter decision on slow hosts.**
  - `bash-305-init`/`bash-306-init` (4,000-word writes under the lock) get `G-FAIL-06` on the branch only in the
    `bash:3.2` image (S15).
  - R-11 allows stricter only where main fails open or R-7..R-9 say so; the CHANGELOG doesn't list it. It also makes
    `Parity.test_corpus_matches` depend on machine speed (CI runs on `ubuntu-latest`).
  - The same holds for `bash-307-plain`/`bash-308-init` (3,000 `../x` words, `G-FAIL-03` at about 10 s), but main
    fails those the same way (the 0020 residual).
  - **Fix:** give the lock words a fresh deadline (a `ListSet` created after the scan), or log the case as an accepted
    stricter decision in the CHANGELOG and cut the corpus entries' size.
- **[LOW] `adapters/claude_code.py:99`: with `CLAUDE_PROJECT_DIR` unset, the scan's root is `$PWD`; main used the
  payload's `cwd`, then `getcwd`.** Not logged; Claude Code always sets the variable.
- **[LOW] `adapters/claude_code.py:185`, `hooks/post-edit-format.sh:13`, `hooks/stop-verify.sh:14`: a relative
  `CLAUDE_PROJECT_DIR` makes the inner-loop hooks dormant.** The shell `cd`s into it, and Python resolves it again from
  there. Fix: pass `.`, or make it absolute.
- **[LOW] `adapters/claude_code.py:219`: an inner-loop crash says "the guard failed internally"** (`port.internal`),
  where S11 deliberately says "hook".
- **[LOW] Invalid UTF-8 on stdin is now `G-FAIL-05`** (strict decode); jq replaced the bytes. Stricter, not logged.
- **[LOW] Stop-verify's raw-text loop guard and the `cd … || exit 0` skip:** both logged (S11) and listed in Known
  gaps; accepted.

## Plan conformance
- S1-S15 are implemented as described. Every Deviation log row the code reviewer checked matches the code. 39 files in
  the diff, all step files or `.aiops/0023-*` (`tests/test_rules.py` logged at S8). Nothing out of scope.
- Gaps:
  - the shared-deadline stricter decision is logged at S15 only "for the human's decision", not as a stricter
    decision;
  - S6's green commit (4c581dd) changed three test expectations with no log row: the corpus floor 500 → 300,
    `sudo ls; printenv` G-BASH-07 → G-ENV-03, and the home case. The commit body explains them, and each is a
    correction, not a weakened verdict;
  - the CHANGELOG's "can't loop the stops" is wrong (HIGH 2).

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | n/a (baseline corpus, red shown by hand) | 86244dc |
| S2 | 569577a | 865a594 |
| S3 | 9cfc69a | d548557 |
| S4 | e7db359 | 895000e |
| S5 | 55f3805 | 4c137b1 |
| S6 | 637cdb6 | 4c581dd |
| S7 | 528d8b6 | 712875c |
| S8 | fe9a1f1 | 0528d64 |
| S9 | 0f1aa4e (committed mutant) | 8ce96be |
| S10 | 6760312 (characterisation, green), 27c5743 | 753d589 |
| S11 | e884d1c | c9aee4f |
| S12 | 2eeae96 | eabf16a |
| S13 | 0434340 | 928735b |
| S14 | 23811f5 | 46f506a |
| S15 | n/a (verification) | e8ebe9a |

The bash-mechanics tests removed in S8 and S13 each name the test that now covers them. No verdict test of the five
hooks was weakened.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-1, AC-3, AC-4 met; AC-2 partial (loop guard, HIGH 2); AC-5 partial (new flaky timing test) |
| Security | 25 | 17 | HIGH 1 regression (cubic `re_cred_print`, fail-open by timeout); HIGH 2 (loop guard); engine `_expand` still reachable |
| Test quality & test-first | 20 | 16 | strong red/green discipline, corpus and differentials; a new flaky wall-clock test; no test for an engine crash in stop-verify; no regex growth sweep |
| Plan conformance | 10 | 8 | S6 test edits not logged; shared-deadline decision not logged as stricter; CHANGELOG wrong |
| Maintainability | 5 | 4 | the adapter's crash message wording; relative-path handling |
| **Total** | 100 | **78** | PASS needs ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Fixes requested
1. **HIGH:**
   - guard-bash's `re_cred_print` gcloud alternative evaluated in linear time;
   - a regex growth sweep test over every `BashRule` constant;
   - a guard-bash command-length bound (`G-FAIL-05`) with a worst-case timing test at the bound.
2. **HIGH:** the stop-verify loop guard holds for every failure inside the engine. Read `stop_hook_active` before any
   other work and catch around all of it, or exit with a status other than 0 or 2 so the shell fallback applies. Add a
   test with a broken `inner_loop.py`, and correct the CHANGELOG.
3. **MEDIUM:** replace `BashRule.test_many_dotted_words_are_quick`'s 5 s ceiling with a work count.
4. **MEDIUM:** give the lock words their own deadline (or log the shared-deadline decision as stricter, add it to the
   CHANGELOG and make the corpus entries fit slow hosts).
5. **MEDIUM:** bound `guards._expand` with the walker, or scan redirect targets in the secret scan; at minimum name the
   redirect route as fail-open in Known gaps.
6. **LOW:**
   - `G-FAIL-02` for a non-string `command`;
   - pass `.` (or an absolute path) to the inner-loop adapter;
   - the crash message says "hook";
   - log the S6 test-expectation changes, the `$PWD` root fallback and the strict UTF-8 decode.
