---
id: 0030
verdict: PASS              # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 892f82800180abea00bbb9c8fb5c1a73b45b4231
score: 93/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-14
---

# Review: GitLab CI ForgeAdapter for GitLab.com and self-managed instances (round 2 final)

<!-- State 5 PRE-REVIEW. Round 2, the final review: S8 resolves all Round 1 findings R1-1 through R1-9. -->

## Summary
**PASS, 93/100.** S8 resolves all nine Round 1 findings, R1-1 through R1-9. The pipeline now audits every non-tag
pipeline and fails closed for unsupported sources; the adapter refuses fork pipelines; the setup docs explain the
limits on CI variables and fork pipelines; the GitLab job uses a fresh engine directory, disables git hooks and runs
Python isolated; the `glab` checks are covered without changing `gh`'s established GraphQL behavior; API paths are
normalized; token bot names and malformed API data are handled; and the failure message names the relevant forge's
pipeline. The changelog, architecture and plan record the GitHub forge-selection change and the remaining limitations.

`make check`: **1015 tests OK**. The first sandboxed run could not bind loopback for two redirect tests; rerunning
with the required local socket permission passed all 1015 tests. `bin/sdlc validate`: zero artifact errors. The
911-call guard corpus is unchanged, and the cold-start measurement recorded in the plan remains within budget.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 Merge request audit | ✅ met | `tests/test_engine.py` `GitLabAudit`; `tests/test_forges.py` `GitLab` |
| AC-2 Push audit | ✅ met | `tests/test_engine.py` `GitLabAudit.test_push_merged_only`; `tests/test_forges.py` merged-state case |
| AC-3 Fail closed | ✅ met | `tests/test_forges.py` `GitLab.test_fails_closed`, `test_too_many_pages`, `test_budget`, redirect refusal |
| AC-4 Forge choice and lazy loading | ✅ met | `tests/test_forges.py` `Select`; `tests/test_engine.py` `GitLabAudit`; `tests/test_core.py` hook import checks |
| AC-5 Usernames | ✅ met | `tests/test_engine.py` GitLab username acceptance and refusal cases |
| AC-6 G-GATE-08 reads glab | ✅ met | `tests/test_guards.py` `test_0030_glab_approval`, `test_0030_round1`, linear scan case |
| AC-7 Invariants | ✅ met | `make check` passed 1015 tests; guard corpus unchanged; cold-start result recorded in plan |
| AC-8 Scaffold, docs and release | ✅ met | `tests/test_lifecycle.py` `GitLabPart`; `tests/test_cli.py` `test_docs_describe_0030`, release checks |

## Security
No unresolved exploit path found in the reviewed changes. R1-1 through R1-4 close the missing-job, fork, variable
trust and reused-hook findings with fail-closed behavior and documented deployment controls. R1-5 and R1-6 keep the
`gh` rule behavior scoped and normalize equivalent API paths; R1-7 and R1-9 harden bot and malformed-data handling.
The live GitLab version timestamp check remains a pre-release verification item below.

## Plan conformance
S1 through S8 are complete and the deviation log records the Round 1 corrections, including the stricter `gh` API
path normalization and corrected test-name mapping. The inspected commit `892f828` contains the S8 adapter, guard,
workflow, docs, fixture and test updates. No out-of-scope code changes were identified.

## Test-first evidence
S8 records red commit `2a558e0` and its failing regression tests, then the green S8 commit `892f828` with
`make check` and the scaffold-history check. This final verification reran `make check`: 1015 tests passed. The
first sandboxed run's two redirect-test errors were caused by denied loopback socket binding; the rerun with local
socket permission passed. The 911-call corpus remains unchanged, and the plan records cold-start measurements within
the approved budget.

## Round 1 findings
| Finding | Resolution in S8 | Verification |
|---|---|---|
| R1-1: the audit job was absent from some pipelines | The job runs in every non-tag pipeline and exits with a reason for unsupported sources; setup docs cover `workflow:rules` and skipped pipelines | `test_job_runs_in_every_pipeline`; `test_docs_describe_0030` |
| R1-2: fork pipelines could use fork configuration | GitLabForge refuses a pipeline project that differs from the merge request project; docs explain parent-project pipelines or rejecting forks | `test_fork_pipeline_refused`; `test_docs_describe_0030` |
| R1-3: predefined CI variables could be overridden | Branch protection guidance restricts pipeline variables and describes policy-job variables; the threat model documents the residual trust boundary | `test_docs_describe_0030` |
| R1-4: a reused engine path could run a planted git hook | Fresh `mktemp` engine directory, `core.hooksPath=/dev/null`, and `python3 -I` | `test_job_runs_in_every_pipeline` |
| R1-5: broad GraphQL matching changed `gh` behavior | Broad mutation plus approval matching is limited to `glab`; `gh` keeps the prior check | `test_0030_round1` |
| R1-6: equivalent API path spellings bypassed matching | API paths fold repeated slashes and `/./` for both clients; the stricter `gh` decision is logged | `test_0030_round1` |
| R1-7: some token bot usernames were not recognized | Bot pattern accepts suffixes such as `project_12_bot1`; service-account limitation is documented | `test_author_and_bots_are_not_approvals` |
| R1-8: changelog and architecture claims were inaccurate | GitHub team audits outside Actions, equal timestamps and remaining service-account limits are documented | `test_docs_describe_0030` |
| R1-9: malformed approval data, Unicode digits and generic pipeline wording | Invalid approval entries and IDs fail as ForgeErrors; failure wording names the forge-specific pipeline; budget and exit-status cases are tested | `test_fails_closed`, `test_budget`, `test_validate_ci_under_gitlab` |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | All eight ACs met; live API timestamp confirmation remains before release |
| Security | 25 | 23 | R1 findings resolved; deployment trust boundaries documented |
| Test quality & test-first | 20 | 19 | Red then green evidence; full 1015-test suite passed |
| Plan conformance | 10 | 9 | S1–S8 and deviation log reviewed |
| Maintainability | 5 | 4 | Robust failures and docs; one live API semantic check remains |
| **Total** | 100 | **93** | PASS: above 80, no blocker, every AC met |

## Pre-release verification
Before tagging 0.5.1, confirm on a live GitLab merge request with two pushes that `/versions` `created_at` reflects
the server-side push/version time used by the adapter to map approvals to heads. The API semantics remain the one
pre-release item that cannot be established by the stubbed test suite.

## Verdict
PASS. S8 resolves R1-1 through R1-9. Ready for the human's PRE-REVIEW decision.
