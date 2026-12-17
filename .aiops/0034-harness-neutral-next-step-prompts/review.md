---
id: 0034
verdict: CHANGES_REQUESTED
commit: f3f1d709b4a825eae3f2768ccf97f01e34058eb0
score: 94/100
reviewers: code-reviewer, security-reviewer, verifier
created: 2026-12-17
---

# Review of harness-neutral next-step prompts

## Summary
The branch centralizes portable next actions and keeps human decisions explicit. All 1,068 tests passed, but a direct comparison with main exposed one JSON compatibility regression. AC-1 must pass before merge.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ❌ not met | R-1 and R-2 preserve gate ordering, actors, counts and next actions across the card, table, JSON and next. The ID mismatch changes an additional field. See tests/test_cli.py:354,384,1032 and the finding below. |
| AC-2 | ✅ met | R-4 distinguishes creation, retry and review work. tests/test_cli.py:301,354 checks byte preservation, blocked drafts, verdict transitions and merged PASS precedence over dirty code. |
| AC-3 | ✅ met | R-2 and R-3 guidance passed checkout and clean wheel and sdist runs outside the checkout without inherited PYTHONPATH. tests/test_packaging.py:152 checks both profiles, no profile, scaffold parity, review output and four rules. See also tests/test_setup.py:124 and tests/test_rules.py:64. |
| AC-4 | ✅ met | R-5 retains all 23 commands including bind and unbind. tests/test_cli.py:15,832 checks unsupported verbs and typed setup. Protected paths and the 911-decision corpus are unchanged. |
| AC-5 | ✅ met | The implementation run of make check passed 1,068 tests. CI validation against main passed for 33 intents with zero artifact errors. |

### Required fix
[BLOCKER] `lib/sdlc_engine/machine.py:217` violates the JSON contract in [spec.md](spec.md) at line 81. With approved intent ID 0002 in folder 0001-sample, running `status 0001 --json` against each tree produced these values for `detail`.

- main returned `intent.md is drafted (id 0002 does not match the folder 0001-sample); waiting for human sign-off`.
- The branch returned `id 0002 does not match the folder 0001-sample`.

Only `next` may change. Reuse the existing pending-gate detail for the mismatch branch and keep the new correction hint. In `tests/test_cli.py::Lifecycle::test_gate_hints`, pin the baseline detail for intent, spec and plan in both JSON shapes. The current comparison checks two outputs from the same producer, so both can regress together.

## Security
None found. Approval, re-approval, profile ownership and merge authority remain with humans. The change adds no execution path, permission or secret handling. Editing prompts at their source preserves user titles and literal plan text. The Claude matcher and enforcement hooks are unchanged.

## Plan conformance
S1–S8 are complete. The approved S8 deviation covers the engine expectation and both history files. The release test checks the five changed templates against the tagged snapshot. No protected files changed. The single state producer keeps rendering consistent, though the mismatch branch now duplicates construction of a pending status.

## Test-first evidence
The implementation session recorded these red runs before each fix. Tests and fixes share one commit, so Git alone does not establish their order.

| Step | Observed failure |
|---|---|
| S1 | 13 closed and gate cases returned obsolete hints. |
| S2 | Eight execution and review cases returned obsolete hints. |
| S3 | Five checks caught old init, empty status, selection and profile guidance. |
| S4 | Creation lacked review instructions and retry lacked status guidance. |
| S5 | Both profiles still printed plugin actions. |
| S6 | Both policy checks and 12 source and rendered scaffold checks found plugin text. |
| S7 | 18 documentation checks found plugin instructions across three environments. |
| S8 | Four checkout rule checks and 12 matrix cases found plugin suffixes. The full suite also exposed stale history and release expectations. |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | AC-1 compatibility gap |
| Security | 25 | 25 | Human boundaries preserved |
| Test quality & test-first | 20 | 17 | Missing independent detail assertion |
| Plan conformance | 10 | 10 | Approved deviation logged |
| Maintainability | 5 | 5 | Shared guidance and synchronized resources |
| **Total** | 100 | **94** | CHANGES_REQUESTED while AC-1 remains open |
