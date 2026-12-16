<!-- PR description for intent 0031, generated in state 5. `gh pr create --body-file` it. -->
## HarnessAdapter Contract & Multi-Agent Readiness

**Intent:** `.aiops/0031-harness-adapter-contract-multi-agent-readiness/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 92/100 at `efc5593564413b41c2ff5dd7a9430c9984a7308b` (Round 2 resolves the AC-3 finding).

### What and why
- Defines `HarnessAdapter` as a structural `typing.Protocol` around the existing `core.port.decide(ToolCall) -> Decision` boundary, with a temporary `AgentAdapter` compatibility alias.
- Declares per-event Claude Code `blocking` capability metadata, explicit tool/action mappings, and deterministic allow/block wire encoding.
- Uses shared `adapters.blocking_capable()` validation before guard evaluation; only explicit `blocking` qualifies, while missing, malformed, unknown, `sandboxed`, and `passive` values fail closed with G-FAIL-05.
- Maps unfamiliar named tools to `other` and fails closed; preserves historical handling for missing or empty `tool_name` payloads so the 911-decision corpus remains unchanged.
- Updates `docs/architecture.md` and `docs/roadmap.md` with the core/harness/persona/provider boundary, the Claude-facing `cli.py` hook note, and the 0031 → 0032 → 0033 sequence.

### Acceptance criteria
- [x] AC-1 Structural Protocol, compatibility alias and no runtime `typing` import on the hook path.
- [x] AC-2 Explicit known-tool mappings; unknown named tools map to `other` and fail closed.
- [x] AC-3 Blocking requirements accept only verified `blocking` capability; missing, unknown, `sandboxed`, and `passive` modes fail closed (`tests/test_core.py::Adapter.test_capability_modes_fail_closed`).
- [x] AC-4 Claude response and 911-decision corpus parity; cold-start median below 25 ms.
- [x] AC-5 Architecture and roadmap boundary/sequence updates.

### Verification
`bin/sdlc validate --all --ci --base main`: **0 artifact errors** (with existing scope-size warnings in older specs).
`make check`: **1020 tests OK**. The latest Claude adapter median is **24.3 ms** (`scripts/cold-start.py --runs 20`, below 25 ms).
The 911-decision guard corpus fixture was not changed.

### Deviations from plan
Round 2 added and ran the S2 missing/unknown/non-blocking capability tests and runtime check. Test method names now
match the approved plan, and `tests/test_docs.py::HarnessAdapterDocs.test_approved_plan_test_targets_are_traceable`
checks the links. The approved plan remains unchanged as required; its step boxes are still unchecked.

### Risks and rollback
- Future adapters must use `adapters.blocking_capable()` and declare `blocking` only when their native event lifecycle can enforce a pre-execution decision.
- Roll back the contract, Claude adapter, tests, and docs changes in the implementation commit; the three approval commits remain separate.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
