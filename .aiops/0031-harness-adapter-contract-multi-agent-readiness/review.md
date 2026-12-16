---
id: 0031
verdict: CHANGES_REQUESTED
commit: 4b016da068e3ccafb64dc6b1fb33de377c918cb4
score: 80/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-16
---

# Review: HarnessAdapter Contract & Multi-Agent Readiness

<!-- State 5 PRE-REVIEW. Adversarial review of HEAD 4b016da; human decides whether findings are acceptable. -->

## Summary
**CHANGES_REQUESTED, 80/100.** The change establishes the structural `HarnessAdapter` Protocol and legacy alias,
keeps Claude's normalized decision path on `core.port.decide(ToolCall)`, adds Claude capability/tool mapping metadata,
and documents the 0031 → 0032 → 0033 sequence. Claude's 911-call adapter corpus and the measured cold-start budget
are preserved. AC-3 remains partial: the contract has mode values, but no runtime policy rejects a missing or unknown
mode when a caller requires blocking, and no test covers that requirement. The plan's S2 verification explicitly
called for this case.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core.py::Contracts.test_conformance`, `Contracts.test_hook_path_imports`; `HarnessAdapter` is a runtime-checkable Protocol and `AgentAdapter` aliases it. |
| AC-2 | ✅ met | `tests/test_core.py::Adapter.test_capability_modes_and_explicit_tool_mapping`, `Adapter.test_unknown_tools_normalize_to_other`; recognized mappings are explicit and unknown named tools produce `other` and a G-FAIL-05 block. |
| AC-3 | ⚠️ partial | `contracts.EnforcementMode` lists `blocking`, `sandboxed`, `passive` and `claude_code.CAPABILITIES` declares Claude events blocking. No runtime enforcement check or test covers missing/unknown modes when blocking is required. |
| AC-4 | ✅ met | `tests/test_core.py::Adapter.test_corpus_through_the_adapter`, `tests/test_core_parity.py`; the corpus fixture is unchanged. `scripts/cold-start.py --runs 20` measured 24.4 ms for `adapters.claude_code` (below 25 ms). |
| AC-5 | ✅ met | `tests/test_docs.py::HarnessAdapterDocs.test_harness_adapter_boundary_and_sequence`, `tests/test_cli.py::Docs.test_docs_describe_0028`; architecture and roadmap name the boundary and intent sequence. |

### Adversarial findings
- **AC-3 / S2 — Missing enforcement policy.** `HarnessAdapter` requires a `CAPABILITIES` attribute structurally,
  but `@runtime_checkable` only checks attribute presence. Neither the Protocol nor the Claude adapter validates mode
  values or provides a shared check for whether a particular event can satisfy a blocking requirement. An
  integration that supplies `"passive"`, an unknown string, or incomplete metadata could still be mistaken for a
  blocking adapter by a caller that reads the contract informally. Add a test and an explicit fail-closed capability
  check at the boundary before claiming AC-3 complete. No current non-Claude adapter invokes this path.
- No deterministic-rule or corpus fixture changes were found. Unknown nonempty tool names fail closed. Empty or
  missing `tool_name` retains the historical Claude behavior because the recorded corpus contains those payloads.

## Security
No new direct exploit path found in the diff. The meaningful risk is a false assurance claim: declarative capability
metadata does not enforce itself. The architecture says missing/unknown capability data is not a block guarantee, but
the runtime contract does not yet enforce that statement; see the AC-3 finding.

## Plan conformance
S1–S5 implementation areas are present in the diff. Test-first red/green evidence was observed during the work
session and is listed below. The approved `plan.md` remains unchanged as requested: all S1–S5 boxes are still
unchecked and the deviation log is empty. The plan's test names also differ from the implemented names, and its S2
missing/unknown capability case is absent. These are review traceability gaps; this review does not alter the approved
plan.

The diff from `main..HEAD` is limited to the approved intent/spec/plan, the adapter contract and Claude adapter,
architecture/roadmap, and focused tests. No other harness, provider, persona, CLI, core rule or corpus implementation
was added. The repository branch is `feat/0031-harness-adapter-contract`.

## Test-first evidence
- **S1:** The new contract assertion first failed with `AttributeError: ... has no attribute 'HarnessAdapter'`.
  After the Protocol and alias change, `python3 -m unittest tests.test_core.Contracts` passed (2 tests). The existing
  subprocess import check confirms the hook path does not load `typing` or `core.contracts`.
- **S2:** Capability/map tests first failed because `CAPABILITIES` and `TOOL_ACTIONS` were absent; unfamiliar tool
  cases also initially exposed legacy fallback behavior. After implementation and compatibility corrections,
  `test_capability_modes_and_explicit_tool_mapping` and `test_unknown_tools_normalize_to_other` passed. The
  planned absent/unknown capability-mode case was not implemented.
- **S3:** The wire-encoding test first failed because `encode_decision` did not exist. It passed after the encoder
  was added. The unchanged `test_corpus_through_the_adapter` then passed all 911 recorded decisions; the fixture was
  not re-recorded.
- **S4:** `Contracts.test_hook_path_imports` passed in a fresh process. `scripts/cold-start.py --runs 20` measured
  the Claude adapter at 24.0 ms, 24.7 ms, and 24.4 ms. This step reused the existing import test; no new
  cold-start assertion was added.
- **S5:** `tests/test_docs.py::HarnessAdapterDocs.test_harness_adapter_boundary_and_sequence` first failed because
  the architecture lacked `HarnessAdapter`; after both docs were updated it passed. The existing roadmap assertion
  was updated to expect the newly approved sequence.
- **Full verification:** final results are recorded below after the requested validation and `make check` run.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 31 | AC-3 partial; other four ACs have direct evidence. |
| Security | 25 | 23 | No direct exploit found; enforcement claim still needs a runtime capability check. |
| Test quality & test-first | 20 | 16 | Red/green evidence for S1–S3 and S5; no missing/unknown capability test; corpus parity passes. |
| Plan conformance | 10 | 6 | S1–S5 are implemented, but checkboxes/deviation log are unchanged and S2's planned capability test is absent. |
| Maintainability | 5 | 4 | Small adapter boundary changes; capability semantics need a reusable fail-closed check. |
| **Total** | **100** | **80** | CHANGES_REQUESTED because AC-3 is not fully met. |

## Verification results
- `bin/sdlc validate --all --ci --base main`: passed, 30 intents, 0 artifact errors. It reports existing scope-size
  warnings for older specs with more than five acceptance criteria.
- `make check`: passed, 1019 tests in 642.223 s (rerun with local socket permission for the two local HTTP-server tests).
- `scripts/cold-start.py --runs 20`: 24.4 ms adapter median; < 25 ms (24.0 ms and 24.7 ms in prior 20-run measurements).
- 911-decision corpus: unchanged fixture; adapter parity passed.

## Verdict
CHANGES_REQUESTED. Resolve the AC-3 capability enforcement finding and add the missing/unknown capability test before
claiming the contract guarantees fail-closed blocking semantics. The human decides whether this implementation is
ready to merge.
