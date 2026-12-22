---
id: 0046
verdict: PASS
commit: 85f4fb8561a58c91f22635988f72825ece765568
score: 99/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-22
---

# Review: Close the release-workflow test gaps and keep bytecode out of the scaffold

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Two release-workflow tests are stricter, and the engine's scaffold listing now skips Python bytecode. Risk is low: one
small filter in `scaffold_paths()`, and no change to `release.yml`, `templates/` or `defaults/`. PASS: every AC is met,
the full suite is green, and the only finding is one MINOR in a test.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_release.py:277` `Workflow::test_permissions_are_least_privilege`; the verifier's 7 mutants all fail it, `write-all` and `actions: read` included |
| AC-2 | ✅ met | `tests/test_release.py:471` `WorkflowScripts::test_make_check_step`, `:481` `test_build_step`; each `exit 1` removed fails exactly its own test |
| AC-3 | ✅ met | `tests/test_lifecycle.py:151` `ScaffoldBytecode::test_list_and_upgrade_ignore_bytecode`; fails without the filter |
| AC-4 | ✅ met | `tests/test_lifecycle.py:141` (`init`), `:146` (`setup`), `:151` (`upgrade`); all fail without the filter, and each checks that every real scaffold file is written and recorded |

Verifier's runs at this commit: `make check` exit 0 (`Ran 1542 tests in 988.803s`, `OK`); `make build` exit 0 (passed
with one warning, about the root `CLAUDE.md`, which this branch doesn't touch); ruff 0.6.9 run separately: all checks
passed. shellcheck isn't installed here, so it was skipped; no shell file changed.

## Security
None found.

| Spec flag | Status |
|---|---|
| Compiled code copied into adopters' repos | mitigated: every write path uses `scaffold_paths()` (`lib/sdlc_engine/lifecycle.py:197-206`) |
| A scaffold file dropped by mistake | mitigated: the filter matches bytecode names only, relative to the scaffold root; no tracked scaffold file matches |
| Bytecode an earlier release already recorded | accepted in the spec: listed as `dropped`, and `uninstall` keeps it; no test in this diff pins it |

## Code findings
- [MINOR] tests/test_lifecycle.py:113: `compile_scaffold` relies on Python writing `__pycache__/` beside the source, so
  the three `ScaffoldBytecode` tests fail for a developer who exports `PYTHONPYCACHEPREFIX` → pass an explicit `cfile`,
  or drop the variable for the test. Nothing in the repo or CI sets it, and it fails loudly. Open, not blocking.

Not tested, low risk:
- a real wheel install (pip's compile is simulated with `py_compile` on a copy of the plugin);
- `upgrade` creating a missing real file while bytecode is present (each half is tested separately).

## Plan conformance
S1 to S3 are done, one commit each, and the code matches the plan's sketch. No deviation was logged and the reviewer
found none unlogged. Nothing out of scope shipped. The CHANGELOG entry waits for the release commit, as planned.

## Test-first evidence
- S1 (`91ae6e8`) and S2 (`6dfa568`): `release.yml` was already correct, so red was shown on mutants in a scratch copy,
  as the plan says. The code-reviewer reproduced all five.
- S3 (`85f4fb8`): test and fix share one commit. The code-reviewer ran the new tests against main's `lifecycle.py`: all
  three fail for the stated reason.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | every AC is met by a test that fails without the change |
| Security | 25 | 25 | no findings; the change narrows what the engine writes |
| Test quality & test-first | 20 | 19 | -1 for the `PYTHONPYCACHEPREFIX` fragility |
| Plan conformance | 10 | 10 | steps match, nothing out of scope |
| Maintainability | 5 | 5 | one filter at the single listing point |
| **Total** | 100 | 99 | PASS needs ≥ 80, no BLOCKER, every AC met |
