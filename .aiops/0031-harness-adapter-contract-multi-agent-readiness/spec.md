---
id: 0031
title: HarnessAdapter Contract & Multi-Agent Readiness
status: Approved
risk: medium
intent: ./intent.md
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T18:49:51Z
approved-via: cli
approved-sha256: ed5808b776638823082ee02e159008f9c7045fe0cd226a732efc65a48077bdd1
---

# Spec: HarnessAdapter Contract & Multi-Agent Readiness

<!-- State 2 SPECIFICATION. Resolves the approved intent's open questions using zoujagger's decisions supplied on
     2026-12-16. Scope is the contract and its documentation; implementation requires plan approval. -->

## Summary
Define a harness-neutral `HarnessAdapter` contract at the boundary around the existing deterministic `ToolCall` →
`Decision` port. Document how adapters normalize harness events, declare enforceable capabilities, map decisions back
to harness wire formats, and preserve the existing Claude Code behavior. Update the architecture and roadmap to
describe the adapter boundary and sequence intents 0031 (contract), 0032 (CLI cleanup and standalone distribution),
and 0033 (canonical `AGENTS.md` and `bind`/`unbind`). See approved [intent](./intent.md).

## Requirements
- **R-1 — Contract identity and compatibility.** Define `HarnessAdapter` as a structural `typing.Protocol` contract.
  Keep `AgentAdapter = HarnessAdapter` as a documented, temporary backward-compatibility alias in
  `lib/sdlc_engine/core/contracts.py`, and export the alias from `lib/sdlc_engine/adapters/__init__.py` only if that
  package already provides or needs the public import surface. Removal is deferred to a separately approved intent.
  Contract and conformance checks belong in tests. No ABC or shared adapter behavior is introduced.
- **R-2 — Canonical adapter boundary.** `core.port.decide(ToolCall) -> Decision` and the current `ToolCall`,
  `PathArg`, and `Decision` remain the canonical governance interface. A harness adapter owns an explicit mapping from
  raw event/tool names to canonical actions, normalizes required payload and execution context, invokes the port, and
  serializes its decision for its harness. An unknown tool maps to action `other`, which must be evaluated by the
  existing fail-closed core path; it must never be treated as an implicit allow. Add an immutable boundary-only
  `HarnessEvent` or `ExecutionContext` only if required to express event/context data not represented by `ToolCall`;
  do not change core port or rule semantics.
- **R-3 — Declared enforcement capability.** Declare capabilities as metadata per harness and event, including at
  least `blocking`, `sandboxed`, and `passive` modes. Missing, unknown, or unsupported capability data never implies
  blocking. Before an operation that requires a synchronous block, an adapter lacking a natively enforceable
  pre-execution decision must fail closed or report that the requested guarantee is unavailable; it must not claim
  that passive guidance or after-the-fact observation blocked execution. Capability metadata describes verified
  harness behavior and is not itself enforcement.
- **R-4 — Canonical decision and harness wire mapping.** Reuse the current `Decision` fields (`allowed`, `reason`,
  `procedure`, `notes`, `rule_id`, `hook`) and preserve `Decision.message()` unchanged. Each adapter specifies a
  deterministic wire mapping for allow and block, including reason/procedure and rule identity where the harness
  can represent them. If native synchronous blocking is absent, represent the outcome as non-blocking guidance only
  when the declared mode and caller semantics permit it; otherwise fail closed and clearly identify the missing
  enforcement guarantee. Do not invent a redundant `remediation` field.
- **R-5 — Claude parity and boundary documentation.** Keep Claude Code's current event/tool normalization, malformed
  payload behavior, roots and environment interpretation, stderr message, wire output, and allow/block exit codes
  unchanged. `HarnessAdapter` covers tool/guard evaluation in `adapters/`; document separately that `cli.py`'s
  prompt/session/inner-loop events remain Claude-facing in this intent and that their cleanup is deferred to 0032.
  Update `docs/architecture.md` and `docs/roadmap.md` with the contract name and 0031 → 0032 → 0033 sequence. Do not
  implement another harness or change the CLI surface.
- **Non-functional.** Python ≥ 3.9, standard library only, zero third-party runtime dependencies. The hook path must
  not import `typing` at runtime: contract references are guarded by `if TYPE_CHECKING:` and tests/conformance checks
  may import the Protocol separately. Preserve the `< 25 ms` cold-start budget. Preserve all existing Claude
  decisions and the 911-decision corpus exactly.

## Acceptance criteria
- **AC-1:** Given the contracts and adapter package, when a contributor imports the new contract and the legacy name,
  then both identify the same structural Protocol, the alias is documented as temporary, and tests verify Claude
  adapter conformance without importing `typing` on the hook runtime path.
- **AC-2:** Given a raw harness tool event, when an adapter normalizes a known or unknown tool and evaluates it, then
  known tools use an explicit adapter mapping to canonical `ToolCall` inputs, unknown tools map to `other`, and no
  unknown/malformed event becomes an allow through fallback behavior.
- **AC-3:** Given an adapter event with a declared or absent enforcement capability, when blocking is required, then
  only a verified native pre-execution blocking capability is represented as blocking; sandboxed/passive, missing,
  or unknown capabilities cannot be reported as synchronous blocks and unsupported required enforcement fails
  closed.
- **AC-4:** Given the Claude Code adapter, when the existing corpus and adapter compatibility tests run, then all
  911 recorded decisions preserve status, rule id, and message, `Decision.message()` and Claude wire/exit behavior
  are unchanged, and the measured adapter cold start remains below 25 ms.
- **AC-5:** Given the architecture and roadmap documents, when a contributor reads them, then they describe the
  `HarnessAdapter` boundary separately from the core, personas, providers, and CLI hook surface, and show the
  agreed 0031 contract → 0032 CLI cleanup/standalone distribution → 0033 `AGENTS.md`/`bind`/`unbind` sequence.

## Data model
None (no changes)

## API contracts
None (no external API changes). The internal Python contract is specified under Requirements: structural Protocol,
with per-adapter event normalization, capability metadata, and decision serialization. The canonical `Decision`
shape remains unchanged.

## Security & data-leak flags
- ⚠️ Harness payloads and process environment may contain untrusted paths, commands, tool arguments, or secrets →
  adapters normalize only the explicitly mapped fields, keep core rules as the decision authority, preserve current
  bounds and fail-closed malformed-input handling, and do not echo sensitive raw payloads in capability or decision
  metadata (owner: implementation reviewer).
- ⚠️ Capability metadata could overstate actual enforcement and let a user believe an action was prevented →
  declare capability per event, treat absent/unknown values as non-blocking, and claim blocking only for a verified
  native pre-execution response path (owner: harness integration maintainer).

## Architecture

```mermaid
flowchart LR
  E[Harness event] --> A[HarnessAdapter: normalize]
  C[Declared event capability] --> A
  A --> T[Canonical ToolCall]
  T --> P[core.port.decide]
  P --> D[Canonical Decision]
  D --> W[HarnessAdapter: wire mapping]
  W --> H[Harness response / enforcement]
  P --> R[Existing deterministic rules]
```

The contract belongs beside the existing port contracts in `lib/sdlc_engine/core/contracts.py`; adapters live under
`lib/sdlc_engine/adapters/`. `core.port` continues to accept only `ToolCall` and return `Decision`. Runtime imports
from the hook path must not pull in `typing`; use `TYPE_CHECKING` guarded annotations where contract references are
needed and exercise structural conformance in tests.

Each adapter owns its tool map and wire encoder. Claude Code remains the reference behavior: JSON payload fields such
as `tool_name`/`tool_input`, current Claude tool names, environment-derived roots, stderr `Decision.message()`, and
exit 0/2 are unchanged. Existing Claude prompt, session-start, post-edit, stop, approval and setup handling in
`cli.py` / `hooks/engine.sh` is documented as a neighboring Claude-specific hook surface, not absorbed into the
tool-evaluation contract in this intent.

Alternatives considered: direct `AgentAdapter` rename was rejected to preserve downstream imports; an ABC was rejected
because adapters need structural conformance and no shared runtime behavior; adding enforcement logic to the core was
rejected because capability and wire semantics belong to each harness boundary; changing `ToolCall`/`Decision` was
rejected to avoid decision drift. A boundary event/context value is optional and may be added only if needed without
changing core signatures.

## Rollout & rollback
None (no runtime behavior or distribution change is intended). The implementation plan must preserve the alias and
Claude parity; rollback is to restore the prior contract/doc wording without changing core decisions.

## Open questions
- None. The approved intent's design questions are resolved by the decisions supplied on 2026-12-16; any newly
  discovered implementation blocker must be raised before implementation planning.
