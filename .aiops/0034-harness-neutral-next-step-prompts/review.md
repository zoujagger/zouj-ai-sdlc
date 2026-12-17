---
id: 0034
verdict: PASS
commit: eaedb417f1bc723f53a46d93a62421a1b3e56ec7
score: 98/100
reviewers: code-reviewer, security-reviewer, verifier
created: 2026-12-17
---

# Review of harness-neutral next-step prompts

## Summary
Round 2 passes all five acceptance criteria. The correction hint now preserves the existing status detail at each approval gate. No blocking findings remain.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | R-1 and R-2 preserve gate ordering, actors, counts and next actions across the card, table, JSON and next. Only `next` changes on an approved ID mismatch. See tests/test_cli.py:359,389,1045. |
| AC-2 | ✅ met | R-4 distinguishes creation, retry and review work. tests/test_cli.py:301,359 checks byte preservation, blocked drafts, verdict transitions and merged PASS precedence over dirty code. |
| AC-3 | ✅ met | R-2 and R-3 guidance passed checkout and clean wheel and sdist runs outside the checkout without inherited PYTHONPATH. tests/test_packaging.py:152 checks both profiles, no profile, scaffold parity, review output and four rules. See also tests/test_setup.py:124 and tests/test_rules.py:64. |
| AC-4 | ✅ met | R-5 retains all 23 commands including bind and unbind. tests/test_cli.py:15,845 checks unsupported verbs and typed setup. Protected paths and the 911-decision corpus are unchanged. |
| AC-5 | ✅ met | The implementation run of make check passed 1,068 tests. CI validation against main passed for 33 intents with zero artifact errors. |

### Resolved AC-1 finding

Round 1 requested changes at `f3f1d70` because the ID mismatch branch returned a bare reason in `detail`. In `eaedb41`, `_pending_gate` selects the correction hint and reuses the pending status construction from main. The human remains responsible for the gate.

`Lifecycle.test_gate_hints` now checks the exact baseline string independently for the JSON object and array. All six assertions failed before the fix and passed afterward. Running the main and branch CLIs against identical approved intent, spec and plan mismatches confirmed that only `next` differed in all six comparisons.

## Security
None found. Approval, re-approval, profile ownership and merge authority remain with humans. The change adds no execution path, permission or secret handling. Editing prompts at their source preserves user titles and literal plan text. The Claude matcher and enforcement hooks are unchanged.

## Plan conformance
S1–S8 are complete. The approved S8 deviation covers the engine expectation and both history files. The release test checks the five changed templates against the tagged snapshot. No protected files changed. The mismatch and ordinary pending cases share one status constructor.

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
| Spec conformance | 40 | 40 | All five criteria met |
| Security | 25 | 25 | Human boundaries preserved |
| Test quality & test-first | 20 | 18 | Six red cases recorded for the fix. Original step order cannot be verified from Git alone. |
| Plan conformance | 10 | 10 | Approved deviation logged |
| Maintainability | 5 | 5 | Shared guidance and synchronized resources |
| **Total** | 100 | **98** | PASS · Human merge decision pending |
