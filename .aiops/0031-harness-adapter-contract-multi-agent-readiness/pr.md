<!-- PR description for intent 0031, generated in state 5. `gh pr create --body-file` it. -->
## HarnessAdapter Contract & Multi-Agent Readiness

**Intent:** `.aiops/0031-harness-adapter-contract-multi-agent-readiness/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** CHANGES_REQUESTED, 80/100 at `4b016da068e3ccafb64dc6b1fb33de377c918cb4`.

### What and why
- Defines `HarnessAdapter` as a structural `typing.Protocol` around the existing `core.port.decide(ToolCall) -> Decision` boundary, with a temporary `AgentAdapter` compatibility alias.
- Declares per-event Claude Code `blocking` capability metadata, explicit tool/action mappings, and deterministic allow/block wire encoding.
- Maps unfamiliar named tools to `other` and fails closed; preserves historical handling for missing or empty `tool_name` payloads so the 911-decision corpus remains unchanged.
- Updates `docs/architecture.md` and `docs/roadmap.md` with the core/harness/persona/provider boundary, the Claude-facing `cli.py` hook note, and the 0031 → 0032 → 0033 sequence.

### Acceptance criteria
- [x] AC-1 Structural Protocol, compatibility alias and no runtime `typing` import on the hook path.
- [x] AC-2 Explicit known-tool mappings; unknown named tools map to `other` and fail closed.
- [ ] AC-3 Capability modes are declared; runtime rejection and tests for missing/unknown modes remain a review finding.
- [x] AC-4 Claude response and 911-decision corpus parity; cold-start median below 25 ms.
- [x] AC-5 Architecture and roadmap boundary/sequence updates.

### Verification
`bin/sdlc validate --all --ci --base main`: **0 artifact errors** (with existing scope-size warnings in older specs).
`make check`: **1019 tests OK**. The Claude adapter median is **24.4 ms** (`scripts/cold-start.py --runs 20`).
The 911-decision guard corpus fixture was not changed.

### Deviations from plan
The S2 missing/unknown capability-mode test and runtime check are absent. S4 reused the existing hook import test
instead of adding a new assertion. The approved plan was left unchanged; its steps remain unchecked.

### Risks and rollback
- Capability metadata is declarative; without a shared runtime check, an integration may overstate its blocking guarantee. Resolve the AC-3 finding before claiming that guarantee.
- Roll back the contract, Claude adapter, tests, and docs changes in the implementation commit; the three approval commits remain separate.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
