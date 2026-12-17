---
id: 0033
title: Canonical AGENTS.md & bind/unbind
status: Approved
owner: zoujagger
initiator: zoujagger
source: roadmap sequence 0031 → 0032 → 0033; request of 2026-12-17
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T10:57:01Z
approved-via: cli
approved-sha256: 3f27008a2f509a45bef3a56650b42d28278f3ae021a468e979cb830bace8aba5
---

# Intent: Canonical AGENTS.md & bind/unbind

<!-- State 1 BRAINSTORMING. Scope is the canonical project guidance and reversible harness binding lifecycle;
     concrete managed-block format and initial targets remain open for specification. -->

## Problem
0031 established a harness-neutral `HarnessAdapter` contract and honest per-event enforcement capabilities;
0032 separated the stable CLI, packaged runtime assets, and repository discovery. The roadmap's next step is still
missing: users have no supported command to attach or detach a repository from an AI harness, and no canonical
project-level `AGENTS.md` that communicates the governance workflow to harnesses that consume repository guidance.
Users must currently configure guidance and integrations manually, which risks inconsistent instructions, stale
generated content, and claims that a harness blocks actions when its declared capability is only sandboxed or
passive.

The solution must let a user bind or unbind the repository selected from their working directory with one repeatable
command. It must keep the Governance Core and `guards/` independent of harness-specific files and behavior, preserve
user-owned content, and distinguish enforceable controls from guidance.

## Desired outcome
- A canonical `AGENTS.md` can be generated from templates and rules packaged inside `sdlc_engine`, loaded through
  `importlib.resources.files("sdlc_engine")`. Its guidance reflects the target harness's declared 0031 enforcement
  capabilities and never describes synchronous blocking where the harness cannot natively enforce it.
- A user can run `sdlc bind <harness>` from a repository to install or refresh its supported guidance and binding
  artifacts. Repeating the command is idempotent; `--dry-run` previews the changes without writing, and content owned
  by the user outside deterministic engine-managed markers is preserved.
- A user can run `sdlc unbind <harness>` to reversibly remove only the engine-managed regions and files for that
  binding. It removes the guidance file only if no content remains, returns success as a no-op when no managed block
  exists, and refuses malformed markers without writing. It preserves `.aiops/`, repository history, and all
  user-owned content.
- The binding workflow works with the standalone `uvx`/`pipx` installations from 0032 and with the native Claude Code
  plugin for the initial harness identifiers `claude`, `codex`, `gemini`, and `opencode`, using the repository root
  discovered from caller cwd and Git worktree context. Only `claude` has verified synchronous blocking capabilities;
  the other three bindings are passive guidance and explicitly describe enforcement as advisory.

## Users & systems affected
- Users: developers and teams using Claude Code or another supported AI execution harness; maintainers of repository
  guidance and governance policy.
- Systems: public `sdlc` CLI, packaged resource loader, canonical `AGENTS.md`, harness binding files, and repository
  discovery. The deterministic core and guard rules remain unchanged.

## Constraints
- Preserve the `HarnessAdapter` and `core.port.decide(ToolCall) -> Decision` boundary from 0031; no harness-specific
  dependency or behavior may enter `lib/sdlc_engine/core/` or `lib/sdlc_engine/guards/`.
- Load generated guidance and defaults through Python 3.9+ stdlib `importlib.resources.files("sdlc_engine")`; keep
  runtime dependencies at zero third-party packages and remain compatible with standalone packages and the native
  Claude plugin resource root.
- Treat capability declarations as descriptive evidence of harness behavior, not as enforcement. State blocking only
  for a harness event declared and verified as native synchronous blocking; describe sandboxing or passive guidance
  honestly.
- Use the exact managed-region markers `<!-- zouj-ai-sdlc:begin v1 -->` and `<!-- zouj-ai-sdlc:end v1 -->`. Malformed,
  unmatched, duplicated, or nested markers fail closed with a non-zero result and no file writes.
- Repository targeting follows caller cwd and `git rev-parse --show-toplevel`, with existing Claude hook/session
  context preserved. Binding and unbinding must not bypass human approval gates or alter `.aiops/` history.
- Preserve the 911-decision corpus and the Claude adapter hot-path budget: no runtime `typing` import on that path and
  cold-start median below 25 ms.

## Out of scope
- Implementing new runtime `HarnessAdapter` hooks or execution wrappers for Codex CLI, Gemini CLI, OpenCode, or other
  external clients beyond the declared guidance/binding surface in this intent.
- Changing `ToolCall`, `Decision`, deterministic rules, guard behavior, the HarnessAdapter contract, or the 911-decision
  corpus.
- Bypassing, automating, or changing human approval gates (`bin/sdlc approve`, artifact approvals, review, merge, or
  production approval).
- Provider adapters, model selection, agent registries, personas in `agents/`, or multi-agent workflow runtime.
- Publishing a new package release or changing the 0032 installation contract.

## Open questions
- [x] **Resolved — Managed-block markers:** Use `<!-- zouj-ai-sdlc:begin v1 -->` and
  `<!-- zouj-ai-sdlc:end v1 -->` for engine-managed regions. If markers are malformed, unmatched, duplicated, or nested,
  `bind` and `unbind` fail closed with a non-zero exit and perform no write.
- [x] **Resolved — Initial harness targets and capabilities:** Support `claude`, `codex`, `gemini`, and `opencode`.
  Only `claude` declares verified native synchronous blocking through the existing 0031 adapter/plugin hooks.
  `codex`, `gemini`, and `opencode` are guidance-only/passive bindings; generated guidance must say enforcement is
  advisory and must not claim synchronous blocking.
- [x] **Resolved — Existing unmanaged guidance files:** If `AGENTS.md` or another target guidance file already exists
  without managed markers, append the managed block at the end and preserve all existing content intact. Provide
  `sdlc bind <harness> --dry-run` to preview without writing. Later binds update only the content inside the markers.
- [x] **Resolved — Binding state and unbind:** Keep state marker-driven, with no required sidecar. `sdlc unbind
  <harness>` removes only its managed region and deletes a guidance file only when it is empty afterward. Preserve
  `.aiops/`, Git history, and user content. With no managed block it exits 0 without changes; malformed markers fail
  closed without modifying the file.
