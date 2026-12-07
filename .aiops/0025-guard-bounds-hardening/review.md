---
id: 0025
verdict: PASS
commit: db97c9caaf3546fbd5c54c48dca30848bc8216a9
score: 95/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-07
---

# Review: Bounded guard expansion and parsing, canonical order, test hygiene (round 5)

<!-- State 5 PRE-REVIEW, round 5: S17 only (72f1cc5..db97c9c), after CI on PR #47 failed. Written from the reports of
     fresh-context reviewer personas that did not write the code: a verifier, and the code-reviewer and
     security-reviewer combined. Round 4 (72f1cc5): PASS, 94/100, three reviewers; its findings below still apply.
     Rounds 1-3 (3a40e4b, a413f06, c4b93c1): CHANGES_REQUESTED, 80, 89 and 84/100. -->

## Summary
CI on PR #47 failed `CommandBound.test_raw_cap_initialized`. On CI's Python 3.12, the 65,536-byte at-cap command took
past the 10 s watchdog, which blocked it. One regex, `FORMAT_TRAILER_RE`, cost 4.9 s of the host's 5.2 s. S17 checks
its literal `AIOps-`, and the cheap `Approval` and `git` conditions, before running it.

Both reviewers pass:
- **No decision changes.**
  - `FORMAT_TRAILER_RE` has no flags, and both of its alternatives contain the literal `AIOps-`, so any match implies
    `"AIOps-" in plain`.
  - The condition is the same conjunction in a new order, on the same `plain`, with no side effects.
  - A differential fuzz of the old and new condition over 300,000 strings (case and Unicode look-alikes, NBSP, `%`,
    `$`, `:` and `=`) found 0 differences, 191 of them positive under both.
  - `printf 'AIOps-%s:' Approval | git commit -F -` still blocks with G-GATE-06, and only through
    `FORMAT_TRAILER_RE`.
- **Test-first.** Red 5251e30 changes tests only; the fix 3d0e8e4 carries `Red:` and `Green:` lines. The verifier
  extracted 5251e30 and saw `CommandBound.test_format_trailer_scan_needs_its_literal` fail 6 subtests, all at the
  stub; at HEAD it passes.
- **AC-2:** the at-cap command is allowed in 0.28 s at HEAD, against 6.69 s at the red copy; one byte over blocks
  with G-FAIL-05.
- **AC-4:** the corpus replay is green.
- **Commands:**
  - `make check`: 854 tests OK, no skips;
  - `sdlc validate 0025`: clean;
  - CI on PR #47 at `db97c9c`: `check` and `aiops-gates` pass;
  - the author's Bash 3.2 image run (`CommandBound`, `Watchdog`, `EngineBounds`) passes, which the verifier did not
    re-run.
- **Supersedes round 4's accepted musl block:** the at-cap command is now allowed on every host measured.

Round 5 LOW findings:
- **[LOW] tests/test_guards.py:2920: `assertNotIn("[G-FAIL-01]", ...)` can never fail.** In-process `check_bash`
  lets the stub's `AssertionError` propagate, and that is what makes the red fail.
- **[LOW] tests/test_guards.py:2912-2914: the "uninitialized" half still runs initialized.** The tracked `.aiops/`
  counts as initialized (logged). The test also calls `self.setUp()` by hand.
- **[LOW] docs/architecture.md:226-230: a command carrying `AIOps-`, `Approval` and `git` plus one long word still
  meets the quadratic cost.** It took 5.0-5.5 s on the host at the cap and is blocked by the watchdog on slower
  hosts, so it fails closed. Known gaps doesn't name this shape.
- **Minor, docs:**
  - `pr.md` was out of date on the musl block and the first-segment reason (fixed with this review);
  - CHANGELOG 0.4.1 doesn't mention S17 (optional: no decision changes);
  - S16's reason for not reading the deadline in the first segment (the 4.9 s pass) no longer applies, but the
    choice stays safe under the watchdog.

# Round 4 (72f1cc5), still applicable

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py` `Watchdog` (:3075; `test_hung_loop_blocks` :3126, `test_timer_and_handler_restored` :3159, `test_cli_backstop` :3204), `ListingBound` (`test_find_protected_tests_cap` :1406, `test_find_protected_reads_the_deadline` :1419), `ExpansionBound` (`test_find_filters_read_the_deadline` :3494, `test_cd_chain_is_bounded` :3529), `CommandBound.test_engine_sh_mentions_are_linear` :2900, `PatchBound` :2960, `PathCap` :3228; `tests/test_shell_hooks.py:1241` `EngineBounds`; `tests/test_core.py:2741` `Hygiene.test_no_broad_base_exception_handlers` |
| AC-2 | ✅ met | `tests/test_core.py:2468` `test_command_bound`, `:2550` `Prescan`; `tests/test_guards.py:2862` `CommandBound` (`test_raw_cap_initialized` :2890, `_uninitialized` :2894, `test_format_trailer_scan_needs_its_literal`). Since S17 the at-cap command takes 0.2-0.3 s, on CI and musl too |
| AC-3 | ✅ met | `tests/test_core.py:837` `test_listing_entry_cap`, `:879` `test_walk_names_its_budget`, `:2362` `test_listing_order_is_canonical` |
| AC-4 | ✅ met | `tests/test_core_parity.py:63` `Parity.test_corpus_matches`, `tests/test_core.py:903`/`:1440`/`:2506` (911 corpus entries); `tests/test_guards.py:1598` `EverydayCommands`, `:1573` `test_delete_inside_a_submodule`. The two `_plugin_engine_sh` fuzzes found 0 differences |
| AC-5 | ✅ met | `tests/test_core.py:2736` `Hygiene`; `tests/test_cli.py:1418` `test_docs_describe_0025`, `:1458` `test_changelog_has_the_release`; no skips. `docs/architecture.md:108` and `CHANGELOG.md:57` describe the faulthandler backstop |

## Security
PASS. No HIGH or MEDIUM findings.

Probes through `hooks/engine.sh pre-bash` at the 64 KB cap:
| Input | Result |
|---|---|
| `find . -path a` ×8,000 `-delete; rm -rf .aiops` | G-FAIL-03 in 0.71 s |
| 1,024 `-path` tests | G-FAIL-03 in 5.16 s |
| a 32 KB `$b`, then a `cd $b` chain | G-FAIL-03 in 0.49 s |
| 4,000 `cd`s and 2,300 `engine.sh` mentions | G-FAIL-03 in 0.14 s |
| doubled `echo $b` | G-FAIL-03 in 0.48 s |

The watchdog and the backstop:
- With the limit at 0.3 s, the watchdog stops a hung loop, a loop under `except Exception` and a 30 s child, each in
  0.3 s, and leaves no child behind.
- It restores a caller's `SIG_IGN` handler and its timer.
- No bare `except:` or `except BaseException` is left in `lib/sdlc_engine`.
- The backstop exits 1 during a regex call that holds the GIL, and `engine.sh` turns that into G-FAIL-04.
- guard-bash and guard-deploy are unchanged and stay bounded at the cap: at most 1.84 s and 0.05 s.

LOW findings:
- **[LOW] guards.py:346/:484: `ENGINE_EVENT_RE` in `_plugin_engine_sh` is quadratic on brace runs and reads no
  deadline.**
  - Measured on glibc with Python 3.14: `echo {a,b}`×6,000 (30 KB) is allowed after 6.5 s, past the 5 s budget.
    From about 40 KB the watchdog blocks it.
  - The accepted watchdog block of long commands is therefore wider than the at-cap musl case: it also covers 40 KB
    brace runs on every host.
  - It stays inside the documented quadratic residual, so it is not a fail-open.
  - Fix: skip the scan when no engine event word appears in the command, or name this case in Known gaps.
- **[LOW] guards.py:1115-1123: `_disarm_watchdog` sets `done` before it restores the handler.**
  - A pending SIGALRM handled in that window leaves the `expired` handler installed and the caller's timer
    unrestored.
  - The decision is still a block, and the hook process exits anyway.
  - The code-reviewer reported the same item.
- **[LOW] The backstop's `_exit(1)` doesn't kill a running git child.** Each git lookup is short.

Round 3 findings:
| Finding | Status |
|---|---|
| `_find_hits_protected` (HIGH) | fixed |
| `cd` chain (HIGH) | fixed |
| `_plugin_engine_sh` (MEDIUM) | fixed, decisions unchanged |
| Call-wide watchdog (recommended) | done |
| 60 s margin | held: worst case about 12 s plus Python start-up |

## Plan conformance
S1-S16 are done and match the diff. The Deviation log has 17 rows. They cover:
- S15's renames and the late-alarm path;
- S16's design changes (1)-(6): the 1 MiB call cap, no deadline read on the first segment, the lazy mention pass,
  the faulthandler backstop instead of `threading.Timer` with the green-commit change to `test_cli_backstop`, a test
  tightened before the red commit, and the S14 (3) correction;
- the round 3 verification results;
- the human's decisions.

MINOR findings:
- **The `cd` cap counts the old cwd when the destination is absolute.**
  - `cd /abs/<1,100 bytes>` from a 3,000-byte cwd blocks.
  - `cwd / dest` doesn't collapse `..`, so a long `cd sub; cd ..` chain grows until G-FAIL-03 at 4,096 bytes.
  - Both fail closed. Neither is tested or logged as a stricter refusal.
- **The mention cap counts only the text `engine.sh`.** Event mentions (`./x.sh prompt` repeated) are bounded by the
  per-mention deadline read only.
- **`test_timer_and_handler_restored` leaves three cases untested:**
  - a caller's timer that would expire during the call;
  - the timer's interval;
  - the handler after the watchdog fired.
- **The plan's S15 text still describes the old backstop** (exit 2, G-FAIL-03); deviation (4) records the change.

## Test-first evidence
- S15: red edbcb3c changes tests only. The fix 009dfba carries `Red:` and `Green:` lines (849 tests).
- S16: red 49b35ab changes tests only. The fix 5c57dab carries `Red:` and `Green:` lines (853 tests, three runs).
  Its one test edit (`test_cli_backstop`) is logged as deviation (4).
- The verifier re-ran both red commits' tests against the red code, and they failed.
- With `_find_hits_aiops`'s per-entry deadline read removed in a scratch copy, `test_find_filters_read_the_deadline`
  fails.
- S1-S14 are as rounds 1-3 found them.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | Every AC met, the at-cap command decided as before on every host measured (S17); MINOR cd-cap strictness |
| Security | 25 | 24 | No HIGH or MEDIUM; brace runs in `ENGINE_EVENT_RE` bounded only by the watchdog |
| Test quality & test-first | 20 | 18 | Red before green throughout; three watchdog restore cases untested |
| Plan conformance | 10 | 10 | Everything done and logged |
| Maintainability | 5 | 4 | `_disarm_watchdog` ordering; two mention-bound styles |
| **Total** | 100 | **95** | **PASS**: no BLOCKER or HIGH findings, every AC met (round 4's 94, +1 for S17) |

## Follow-ups (not blocking)
1. `_disarm_watchdog`: set `done` after the restore, and test the restore after a fired watchdog and with a timer
   interval.
2. `ENGINE_EVENT_RE`: a linear pre-check for event words, or a Known gaps entry for the brace-run case (0026, with the
   quadratic regexes); and name the trailer regex's remaining shape (`AIOps-`, `Approval`, `git` and one long word).
3. The `cd` cap: measure an absolute destination alone, and normalize `..`.
4. The backstop path: kill a running git child (minor).
