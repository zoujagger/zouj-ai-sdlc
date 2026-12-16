---
id: 0031
verdict: PASS
commit: efc5593564413b41c2ff5dd7a9430c9984a7308b
score: 92/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-16
---

# Review: HarnessAdapter Contract & Multi-Agent Readiness

<!-- State 5 PRE-REVIEW. Round 2 final review of implementation commit efc5593, resolving Round 1 findings. -->

## Summary
**PASS, 92/100.** Round 2 adds an adapter-boundary capability check and invokes it before Claude guard events. Only
the exact `blocking` mode satisfies a blocking requirement; absent, malformed, unknown, `sandboxed`, and `passive`
values fail closed with G-FAIL-05. Tests cover each case, and the `HarnessAdapter` Protocol now requires adapters to
consult the shared check before promising synchronous blocking. Plan test names were aligned and a docs test now
asserts that approved plan targets resolve to implemented test methods. Claude's 911-call corpus is unchanged, and
the latest adapter cold-start median is below 25 ms.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core.py::Contracts.test_harness_adapter_alias_and_conformance`, `Contracts.test_hook_path_imports`; `HarnessAdapter` is a runtime-checkable Protocol and `AgentAdapter` aliases it. |
| AC-2 | ✅ met | `tests/test_core.py::Adapter.test_tool_mapping_and_unknown_tool`; recognized mappings are explicit and unknown named tools produce `other` and a G-FAIL-05 block. |
| AC-3 | ✅ met | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`; `adapters.blocking_capable()` accepts only explicit `blocking`, and `claude_code.main()` fails closed for missing, unknown, `sandboxed`, or `passive` event capability. |
| AC-4 | ✅ met | `tests/test_core.py::Adapter.test_corpus_through_the_adapter`, `tests/test_core_parity.py`; the corpus fixture is unchanged. `scripts/cold-start.py --runs 20` measured 24.4 ms for `adapters.claude_code` (below 25 ms). |
| AC-5 | ✅ met | `tests/test_docs.py::HarnessAdapterDocs.test_harness_adapter_boundary_and_sequence`, `tests/test_cli.py::Docs.test_docs_describe_0028`; architecture and roadmap name the boundary and intent sequence. |

### Round 1 findings and Round 2 resolution
- **AC-3 / S2 — Missing enforcement policy: resolved.** `adapters.blocking_capable(capabilities, event)` returns
  true only for the exact `blocking` value and returns false for missing keys, malformed mappings, unknown strings,
  `sandboxed`, and `passive`. `claude_code.main()` checks this before reading/evaluating a guard event and returns a
  reasoned G-FAIL-05 block if the guarantee is absent. The Protocol docstring directs adapters to this check.
  `Adapter.test_capability_modes_fail_closed` covers the helper and the end-to-end hook result for invalid modes.
- No deterministic-rule or corpus fixture changes were found. Unknown nonempty tool names fail closed. Empty or
  missing `tool_name` retains the historical Claude behavior because the recorded corpus contains those payloads.

## Security
No new direct exploit path found. The false-assurance risk from Round 1 is closed at the adapter boundary: mode
metadata is checked before evaluation, and invalid or absent declarations fail closed with a reason and procedure.
Future adapters must use the shared helper and must declare `blocking` only for verified native pre-execution events.

## Plan conformance
S1–S5 implementation areas are present. Round 2 aligned the Protocol and mapping test names with the approved plan,
implemented the plan's explicit S2 missing/unknown capability test, and added
`HarnessAdapterDocs.test_approved_plan_test_targets_are_traceable` to check that plan targets resolve to test methods.
The approved `plan.md` remains untouched as required; its step boxes are still unchecked and its deviation log is
unchanged. The Round 2 review and commit evidence map those completed steps without altering the locked approval.

The diff from `main..HEAD` is limited to the approved intent/spec/plan, the adapter contract and Claude adapter,
architecture/roadmap, and focused tests. No other harness, provider, persona, CLI, core rule or corpus implementation
was added. The repository branch is `feat/0031-harness-adapter-contract`.

## Test-first evidence
- **S1:** The new contract assertion first failed with `AttributeError: ... has no attribute 'HarnessAdapter'`.
  After the Protocol and alias change, `python3 -m unittest tests.test_core.Contracts` passed (2 tests). The existing
  subprocess import check confirms the hook path does not load `typing` or `core.contracts`.
- **S2 Round 1:** Capability/map tests first failed because `CAPABILITIES` and `TOOL_ACTIONS` were absent; unfamiliar tool
  cases also initially exposed legacy fallback behavior. After implementation and compatibility corrections,
  `test_capability_modes_and_explicit_tool_mapping` and `test_unknown_tools_normalize_to_other` passed. The
  planned absent/unknown capability-mode case was not implemented in Round 1.
- **S2 Round 2:** `Adapter.test_capability_modes_fail_closed` first failed to import `blocking_capable`; after the
  helper and hook check were added, it passed for explicit blocking and for missing, unknown, sandboxed, passive,
  and mismatched-event cases. `Contracts.test_harness_adapter_alias_and_conformance` also first failed its new
  contract-documentation assertion, then passed after the Protocol documented the required check.
- **S3:** The wire-encoding test first failed because `encode_decision` did not exist. It passed after the encoder
  was added. The unchanged `test_corpus_through_the_adapter` then passed all 911 recorded decisions; the fixture was
  not re-recorded.
- **S4:** `Contracts.test_hook_path_imports` passed in a fresh process. `scripts/cold-start.py --runs 20` measured
  the Claude adapter at 24.0 ms, 24.7 ms, and 24.4 ms. This step reused the existing import test; no new
  cold-start assertion was added.
- **S5:** `tests/test_docs.py::HarnessAdapterDocs.test_harness_adapter_boundary_and_sequence` first failed because
  the architecture lacked `HarnessAdapter`; after both docs were updated it passed. The existing roadmap assertion
  was updated to expect the newly approved sequence.
- **Traceability:** `HarnessAdapterDocs.test_approved_plan_test_targets_are_traceable` first failed because the
  approved plan names `tests/test_core_parity.py` as a file rather than a specific method; the assertion now follows
  that approved wording while verifying `test_corpus_matches` exists. All specifically named plan targets resolve.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 40 | All five ACs met, including the AC-3 fail-closed capability policy. |
| Security | 25 | 24 | Invalid capability declarations cannot imply blocking; future integrations must attest real harness support. |
| Test quality & test-first | 20 | 18 | Red/green coverage for Round 1 and Round 2, test-target traceability, and corpus parity. |
| Plan conformance | 10 | 7 | Named test targets now align and resolve; locked plan boxes/deviation log remain unchanged. |
| Maintainability | 5 | 3 | Small shared check; capability metadata remains declarative and requires adapter use. |
| **Total** | **100** | **92** | PASS: all ACs met; no blocker found. |

## Verification results
- `bin/sdlc validate --all --ci --base main`: passed, 30 intents, 0 artifact errors. It reports existing scope-size
  warnings for older specs with more than five acceptance criteria.
- `make check`: passed, 1020 tests in 640.213 s (with local socket permission for the two local HTTP-server tests).
- `scripts/cold-start.py --runs 20`: latest adapter median 24.3 ms; < 25 ms. Host-load samples varied from 24.3 to 25.7 ms; the latest run is within budget.
- 911-decision corpus: unchanged fixture; adapter parity passed.

## Verdict
PASS. Round 2 resolves the AC-3 capability-enforcement finding and plan/test naming gaps. All five acceptance
criteria are met. The human decides whether this implementation is ready to merge.
