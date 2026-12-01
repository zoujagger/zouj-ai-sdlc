---
id: 0022
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 6301c3c
score: 80/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-01
---

# Review: Hook governance core: ports and adapters, read and file guards

<!-- State 5 PRE-REVIEW, round 2. Written from the reports of three new fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer), each given only the intent folder (with round 1's review) and the base branch
     (main = d70ac74), run at 6301c3c, read-only. Round 1 (163b3c7, CHANGES_REQUESTED 72) is in git history. -->

## Summary
Round 1's findings are fixed: all three reviewers confirmed the POSIX-class route, `~user` roots, malformed payloads,
the project root, the git failure, the docs and NotebookEdit's `notebook_path`; every differential case is now equal
to or stricter than main, and two reviewers built lists on which **main** runs past the hook timeout while the branch
blocks in about 10 s. The verifier says VERIFIED and the code reviewer proposes PASS. **CHANGES_REQUESTED (80/100)**
because the security reviewer found a **new HIGH regression** of the same kind: the list is read and every pattern's
regex compiled before the deadline is first read, and a bracket range ending above U+00FF costs CPython's `re` one
Python step per code point, so ~400 agent-written lines hold guard-read and guard-files past Claude Code's 60 s timeout
(fail-open) where main blocks in 0.06 s.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core.py:86` `Port.test_core_reads_no_harness_shape`; `tests/test_core.py:431-514` `Rules.*` reach every read/file rule id from hand-built `ToolCall`s. Nit (both reviewers): the read rule's call into `secret_scan.check_search` (`secret_scan.py:190`) expands `~` with the process HOME, not `call.home` |
| AC-2 | ✅ met | `tests/test_core_parity.py:30,36` (217 entries, fixture unchanged since 7cc730d; replayed green against main's bash guards by the verifier); `tests/test_core.py:519` (adapter); `:470` (`~user`), `:616-720` `Payloads`. Every round-1 looser case replayed on main and branch: equal or stricter (code reviewer's and verifier's tables) |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:1550-1657` `ShellAdapters`; `tests/test_core.py:547` (G-FAIL-02), `:556` (G-FAIL-05), `:143` (G-FAIL-06), `:616-720` (non-object, non-string, NUL, HOME, project root); closed stderr re-checked |
| AC-4 | ⚠️ partial | `tests/test_core.py:339` `Paths` differential, `:360` readlink, `:220` 1 MiB two-star, `:237-277` S11 cases; `tests/test_shell_hooks.py:1660` `PathologicalLists` (6 calls in 1.8-2.3 s). Bounded matching (R-9) fails for wide bracket ranges: reading and compiling the list run before the deadline and cost up to minutes (security HIGH below); the verifier also measured 8-10 s to read a 1 MiB list of 131,000 cheap bracket patterns outside the deadline |
| AC-5 | ✅ met | `ShellAdapters.test_adapters_are_thin` (17 lines each); `tests/test_cli.py:1287` Docs (threat rows, G-FAIL-02/05/06, CHANGELOG); `make check` 714 OK (verifier, code reviewer); `make validate` rc 0; Bash 3.2: 49 tests OK (verifier); latency guard-read 45-49 ms vs main 153-156, guard-files 41-43 vs 53-57 |

## Security
- **[HIGH] REGRESSION `lib/sdlc_engine/core/lists.py` `read_list` (a `Glob` built per line, `re.compile` per segment)
  and `ListSet.match` (`entries()` before the first deadline read): reading and compiling a list has no deadline.**
  A range in a bracket expression goes to `re`; for a range ending above U+00FF, `re/_compiler.py` `_optimize_charset`
  loops in Python once per code point (up to 65,535 per range). A legal 50-range pattern (`[q-￿&-￿2-￿…]Q`, no star,
  under 256 bytes) costs ~0.15 s to compile; ~400 lines (~100 KB) in an agent-written `.aiops/config/secret-paths` (a
  repo without `.aiops/`, or a cloned repo shipping it) pass 60 s. Measured with 600 lines: Read `.env` G-SEC-06 in
  0.06 s on main, after 131.6 s on the branch; Write `.env` 0.05 s → G-FAIL-06 after 144 s. The guard-bash scan takes
  152.6 s on main (`fnmatch` builds the same regex), so that route is pre-existing; guard-read and guard-files are
  regressions. → start the clock before reading; compile each `Glob` lazily inside the per-entry deadline loop (or
  check the deadline per line in `read_list`); match ranges against the probed string's alphabet, as POSIX classes are,
  so compile cost doesn't depend on a range's width; match the plugin list before reading the project list, as main
  did; add wide-range lists to the tests for guard-read, guard-files and the guard-bash scan.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| A parity gap fails open on secrets | **No** (timeout route) | round 1's looser cases fixed, corpus matches; but a range-heavy project list turns a 0.06 s block into a 131 s one |
| python3 is a single point of failure | Yes | `/usr/bin/python3` first, `-I`; any status but 0/2 → G-FAIL-04; TERM/INT/HUP traps |
| A planted module | Yes | `-I -c`, `sys.path.insert(0, "$plugin/lib")`, the plugin from `CLAUDE_PLUGIN_ROOT` or the script's directory |
| Matcher semantics change for the secret scan | Results yes, **cost no** | results agree with bash; the scan keeps the range-compile cost it already had with `fnmatch` |

Other findings (MINOR, none a regression):
- `tests/test_core.py:257-263` `test_no_segment_uses_a_python_loop` now passes vacuously (`preds` no longer exists) →
  assert that every non-literal segment matches through an `re.Pattern`.
- `secret_scan.py:190`: the scan expands `~` with the process HOME, contradicting the S12 log and
  `docs/architecture.md` ("no core module reads the environment") → pass `call.home` into `check_search`.
- `CHANGELOG.md` and the architecture "Bounded" bullet say "whatever the list's size or pattern shape"; the deadline
  is read between entries, and reading and compiling sit outside it → reword after the fix ("per entry", the guard-bash
  tokenizer residual from 0020).
- `adapters/claude_code.py:72`: the loop variable `raw` shadows the `raw` parameter → rename.
- Info: Bash 3.2 differs from the core on equivalence classes and a lone `\` after `*` (logged at S10, accepted).

## Plan conformance
- S1-S14 present; the plan was re-approved after round 1 (d58a892) for S11-S14; only planned files, the logged
  extras (`core/errors.py`, `core/rules/common.py`, `tests/test_rules.py`) and `.aiops/0022-*` changed; `hooks.json`
  and `hooks/lib.sh` untouched.
- S11-S14 deviations are logged and match the code; the S11 log's "no Python scan loop is left" holds for matching
  but not for `re`'s own range compile, which is what the HIGH exploits.

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | n/a (baseline corpus) | 7cc730d |
| S2-S9 | 90e4cfc, 858ee1f, 1b53614, e7439ee, 8b1322a, 3fd104e, 6f7ca90, 50535b9 | 64f9450, 27d7167, d63ac65, 6e28654, dce30a3, 09a7ccd, dbec799, 3b28d3e |
| S10 | n/a (verification) | 10b89de, 247203c, 163b3c7 |
| S11 | de70f91 (rerun: `Lists` 6 failures, 1 error) | 8b6fb74 |
| S12 | c9b7fa9 (rerun: 2 errors) | b87ddb6 |
| S13 | 554b264 (rerun: 27 failures) | c914808 |
| S14 | 04cb6eb (rerun: 1 error) | be9668d, 6301c3c |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 35 | AC-1, AC-2, AC-3, AC-5 met; AC-4 partial (reading and compiling outside the deadline) |
| Security | 25 | 14 | one HIGH regression (fail-open by timeout through wide ranges); the other flags mitigated |
| Test quality & test-first | 20 | 17 | real differentials, every red commit verified; S11 tests use only cheap-to-compile shapes; one vacuous assertion |
| Plan conformance | 10 | 10 | steps, re-approval and deviations in order |
| Maintainability | 5 | 4 | `raw` shadowing; doc wording overstates the bound |
| **Total** | 100 | **80** | PASS needs ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Fixes requested
1. **HIGH:** the deadline covers reading and compiling: the clock starts before the list is read, each pattern is
   compiled lazily inside the per-entry deadline loop (or the deadline is read per line), ranges are matched against the
   probed string's alphabet like POSIX classes (compile cost independent of range width), and the plugin list is matched
   before the project list is read; tests with wide-range lists for guard-read, guard-files and the guard-bash scan.
2. **MINOR:** a positive "every segment matches through `re`" assertion; the scan gets `call.home`; the CHANGELOG and
   architecture wording of the bound; rename the shadowing `raw`.
