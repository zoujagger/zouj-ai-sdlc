---
id: 0031
title: HarnessAdapter Contract & Multi-Agent Readiness
status: Approved
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-16; repository at v0.5.1 and the current main checkout
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T18:49:51Z
approved-via: cli
approved-sha256: a8f2b3a42cf9ddd9831ef503cba1f7a92a57b1c58ac9945a2495d760f74441e6
---

# Intent: HarnessAdapter Contract & Multi-Agent Readiness

<!-- State 1 BRAINSTORMING. The repository facts below were checked on 2026-12-16. This intent specifies a contract
     and migration boundary only; implementation choices that need a concrete shape are listed in Open questions. -->

## Problem
The Governance Core already has a narrow deterministic port: `core.port.decide(ToolCall) -> Decision`. Its rules
consume the canonical `core.model` types and do not read a harness payload or environment. The boundary around it is
less explicit. `core/contracts.py` calls the coding-client contract `AgentAdapter`, but that name blurs the execution
harness with the repository's SDLC personas in `agents/` and with future provider/runtime adapters. The protocol is
shaped around Claude Code's hook process, and the sole implementation and launch paths encode Claude Code details.
That makes it unclear what another client must normalize, how decisions are returned, and what enforcement guarantees
the engine may claim.

Current state and dependency map (checked against the source):
- `core/port.py` maps `(hook, action)` to deterministic rules and returns a `Decision`; it imports only core errors and
  model types. `core/model.py` defines `ToolCall`, `PathArg`, and `Decision` (allowed flag, rule id, hook, reason,
  procedure, notes). The core has no Claude payload parsing or Claude environment reads.
- `core/contracts.py` defines runtime-checkable `AgentAdapter` as a structural `typing.Protocol`: `HOOKS`,
  `to_call(name, data, raw, env) -> ToolCall`, and `main(argv) -> int`. It also holds forge and audit contracts.
  Hooks do not import this module; importing `typing` costs about 8 ms per the existing architecture notes.
- `adapters/claude_code.py` parses a JSON object from stdin, expects `tool_name`, `tool_input`, and often `cwd`, maps
  Claude tool names (`Read`, `Grep`, `Glob`, `Edit`, `MultiEdit`, `Write`, `NotebookEdit`, `Bash`, and `mcp__…`) to
  core actions, and copies or interprets Claude payload values. It reads `CLAUDE_PROJECT_DIR`,
  `CLAUDE_PLUGIN_ROOT`, `HOME`, and `PATH`; derives project/call/scan roots and path arguments; and handles Claude
  inner-loop events (`post-edit-format`, `stop-verify`) separately from `ToolCall` decisions. A malformed payload
  becomes G-FAIL-02. It emits `Decision.message()` to stderr and returns 0 for allow or 2 for block.
- The direct guard launchers (`hooks/guard-*.sh`) run `adapters.claude_code.main` with a guard name and stdin JSON.
  They depend on `CLAUDE_PLUGIN_ROOT`, `/usr/bin/python3` fallback to `python3`, isolated `-I` execution, and Claude's
  native meaning of exit 2 as block; only 0 and 2 pass through, while other exits and signals become fail-closed
  blocks. `hooks/engine.sh` separately dispatches state-engine hook names through `bin/sdlc hook`, consumes
  `CLAUDE_PROJECT_DIR` / `CLAUDE_PLUGIN_ROOT`, and passes the CLI's exit 0/2 convention through for pre-events.
- `cli.py` serves both the general `sdlc` CLI and hook dispatcher. Its module docstring describes 0/1/2 as
  success/error/hook block, and hook methods parse Claude-shaped event payloads (`cwd`, `prompt`, `tool_input`,
  `stop_hook_active`) and emit Claude `UserPromptSubmit` JSON (`hookSpecificOutput`, `systemMessage`) or plain text.
  The state machine and setup flow also use `CLAUDE_PROJECT_DIR` for session-repo identity. This is a separate
  Claude-facing hook surface from `adapters/claude_code.py` and must be inventoried accurately; this intent does not
  redesign the CLI.
- `docs/architecture.md` already describes the core as harness-neutral and says each coding client should have its
  own adapter, but names the contract `AgentAdapter` and the implementation Claude-specific. The current roadmap
  still calls future adapters `AgentAdapter` and lists Gemini CLI and Codex CLI, while its Phase 4 mentions Codex via
  `AGENTS.md`.

Claude-specific leaks to make explicit at the boundary are: event names and lifecycle hooks; tool names and the
`mcp__` prefix; JSON schema/key names and malformed-input handling; Claude-specific output JSON for prompt hooks;
exit 0/2 and stderr messages; `CLAUDE_PROJECT_DIR`, `CLAUDE_PLUGIN_ROOT`, Claude's prompt/session semantics, and
the implied native block behavior; plus shell launch paths that assume Claude hook configuration and runtime.
Generic process inputs such as `HOME`, `PATH`, cwd and stdin are not intrinsically Claude-specific, but their meaning
and trust source must be specified per harness rather than assumed interchangeable.

## Desired outcome
- **One harness contract.** The public contract is named `HarnessAdapter` and states how a harness event becomes the
  existing canonical action/tool model and execution context, then how a `Decision` is represented to that harness.
  The core remains unaware of harness schemas, event names, tool names, environment variables, and wire formats.
- **Honest enforcement capabilities.** Each adapter declares the enforcement modes its harness can actually provide,
  distinguishing synchronous blocking before execution, sandboxed execution, and passive guidance. The engine and
  user-facing descriptions never call a passive or post-execution integration a blocking guard; unsupported or
  uncertain enforcement fails closed for operations that require a blocking guarantee.
- **Claude compatibility is exact.** The Claude Code implementation continues to normalize the same events and
  tool payloads and to return the same allow/block statuses, text, and Claude wire output. The 911-decision corpus,
  including status, rule id and message, has no drift.
- **The next work is sequenced.** Architecture and roadmap describe the progression as `0031` contract and readiness,
  `0032` CLI surface cleanup and standalone distribution, then `0033` canonical `AGENTS.md` plus `bind`/`unbind`.
  This intent implements none of those later deliverables.

## Users & systems affected
- Users: contributors defining harness integrations; users who need to know whether a client can block, sandbox, or
  only advise; future Claude Code, Gemini CLI, Codex CLI and OpenCode integrations.
- Systems: `lib/sdlc_engine/core/contracts.py` and `core/model.py` boundary documentation; `adapters/` contract and
  Claude implementation; `hooks/` launch and event boundary documentation; architecture and roadmap; contract,
  conformance, compatibility and corpus tests if implementation is authorized later.

## Constraints
- `lib/sdlc_engine/core/` and `lib/sdlc_engine/guards/` must not depend on a harness, persona, provider, harness
  package, or harness environment. Deterministic decisions remain in the one core ruleset.
- Preserve Claude Code behavior byte-for-byte where observable: event/tool normalization, allow/block outcome,
  decision text and wire response. Preserve all 911 corpus outcomes and the existing test suite's expectations.
- Python 3.9+ and standard library only; no external runtime dependencies. Preserve the `< 25 ms` cold-start budget
  for the measured hook adapter path. In particular, do not put `typing` or other costly contract-only imports on
  that path without measured evidence and an accepted budget.
- Fail closed. A harness may be advertised as synchronously blocking only where its native execution lifecycle
  guarantees the decision is applied before the requested action runs. A capability declaration cannot manufacture
  a guarantee; passive guidance must be described as guidance. Unknown events, malformed payloads, and adapter
  failures cannot become allows.
- Keep Harness Adapter (execution protocol), Persona/Role (`agents/` instructions), Governance Core (deterministic
  decisions), and Provider/Runtime Adapter (model backend or orchestration) as distinct concepts.
- Scope is contract and documentation readiness. No implementation of other harnesses, CLI redesign, packaging, or
  changes to core guard decisions in this intent.

## Out of scope
- Gemini CLI, Codex CLI, or OpenCode adapter implementations or claims about their current enforcement capabilities.
- Generating or installing `AGENTS.md`; `sdlc bind` / `sdlc unbind`.
- CLI surface rationalization, `setup.py` cleanup, PyPI/uv/pipx distribution, or standalone packaging (0032).
- Provider adapters, model selection, agent registry, multi-agent workflow runtime, or persona changes.
- Changing the `ToolCall` rule model or any deterministic rule, decision message, rule id, or corpus fixture.
- Reworking Claude prompt, session-start, post-edit, stop, approval, or setup behavior beyond documenting how those
  Claude-facing hooks relate to the adapter boundary.

## Open questions
- [ ] **Transition shape:** should `AgentAdapter` become a temporary alias to `HarnessAdapter` for one compatibility
  window, or be renamed directly? Preferred for the spec: retain a documented alias initially, then remove it only in
  a separately approved compatibility step; confirm whether any downstream import is supported.
- [ ] **Contract form:** retain a `typing.Protocol` for zero-inheritance structural conformance, use an ABC for
  runtime enforcement/shared behavior, or keep the current function/module adapter shape and type it structurally?
  Preferred: Protocol as documentation/type contract, with no runtime import on the hook path; conformance checked
  separately.
- [ ] **Canonical event model:** should `ToolCall` remain the canonical action plus context, or should a lightweight
  immutable `ExecutionContext` / normalized `HarnessEvent` be introduced to distinguish event identity, tool
  identity, roots, and enforcement phase? Define the smallest model that preserves current rule inputs and supports
  pre-execution versus passive events.
- [ ] **Capabilities:** should the contract expose declarative capability data (for example per-event enforcement
  mode and supported decision outcomes) or methods? Specify whether capabilities are per harness, per event, or per
  configured integration; missing capability declarations must never imply blocking.
- [ ] **Tool mapping:** should each adapter own an explicit raw-tool-to-canonical-action map, with unknown tools
  represented as `other` or rejected? Preserve current Claude mapping exactly, including its distinct Bash, MCP and
  read/search/write semantics.
- [ ] **Decision mapping:** identify a canonical result shape covering allow, block, reason, remediation/procedure,
  notes, and rule id; define which parts are required in each harness wire response and how an adapter represents
  block where the harness has no native block response. The existing `Decision` has `allowed`, `reason`, `procedure`,
  `notes`, `rule_id`, and `hook`; naming a new `remediation` field may be unnecessary and must not alter messages.
- [ ] **Boundary with `cli.py`:** does 0031 define `HarnessAdapter` only for tool execution and leave Claude-specific
  prompt/session/inner-loop hooks behind, or include a general event response contract for those hooks? Keep CLI
  cleanup and standalone distribution for 0032, but document the chosen boundary clearly.
- [ ] **Roadmap wording:** confirm updating roadmap references from `AgentAdapter` to `HarnessAdapter` and numbering
  the agreed sequence 0031/0032/0033 as part of this intent's documentation scope.
