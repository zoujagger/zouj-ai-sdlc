---
id: 0032
title: CLI Surface Cleanup & Standalone Distribution
status: Approved
owner: zoujagger
initiator: zoujagger
source: agreed sequence in docs/roadmap.md on 2026-12-16; intent 0031 established the HarnessAdapter boundary
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T20:48:29Z
approved-via: cli
approved-sha256: 6ca4e5a277c09b8c9d2940718b780193846939570ee93e47f464dbc9f216b7ae
---

# Intent: CLI Surface Cleanup & Standalone Distribution

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
The roadmap sequences CLI surface cleanup and standalone distribution as the next step after intent 0031, but the
current user-facing command and hook entry points still depend on the repository/plugin checkout layout. `bin/sdlc`
inserts a sibling `lib/` directory into `sys.path`, and `lib/sdlc_engine/cli.py` serves both the general `sdlc`
commands and Claude-facing hook dispatch. The repository has no root packaging manifest or declared console entry
point, so the roadmap's pinned `uvx`/`pipx` installation path is not yet a defined, verifiable way to run the engine
outside a checkout. Users and maintainers need a clear supported CLI surface and a distribution path while keeping
the native Claude plugin path equally usable.

Intent 0031 established the boundary this work must respect: tool evaluation passes through
`core.port.decide(ToolCall) -> Decision`; `HarnessAdapter` owns tool-event translation; `cli.py`'s prompt, session,
post-edit, stop, approval and setup hooks remain a separate Claude-facing surface. The cleanup must make that seam
clear without moving harness-specific logic into the governance core or changing deterministic decisions.

## Desired outcome
- All existing user-facing CLI commands (`init`, `approve`, `validate`, `status`, `doctor`, and the rest) remain the
  stable public surface with their existing flags and exit codes. Claude-specific hook dispatch is isolated behind
  `sdlc hook <event>` / `cli_hooks`; legacy hook subcommand aliases keep existing plugin `hooks.json` invocations
  working and are marked deprecated in help output.
- A reproducible PEP 621 / PEP 517 package builds both an sdist and wheel, and isolated clean-environment install tests
  verify the package can run outside a source checkout. It is ready for PyPI publication, but no upload occurs in
  this intent; publication follows release tagging.
- Both `uvx` and `pipx` are documented with exact-version pinned invocations, alongside the native Claude plugin
  installation path. The Python package declares no runtime dependencies, requires Python `>=3.9`, and exposes the
  `sdlc` console script.
- Packaged runtime assets (including schemas, templates, and reference data) are available from the `sdlc_engine`
  package through Python 3.9+ standard-library resource APIs. Repository state is discovered from the caller's working
  directory, and Claude hooks retain their existing `PLUGIN_ROOT` resource lookup.
- Hook evaluation remains a thin, fail-closed boundary around existing behavior; tool decisions continue through the
  same `HarnessAdapter` and `core.port.decide(ToolCall) -> Decision` contract. Automated checks preserve all 911 guard
  corpus decisions and the `< 25 ms` Claude hook cold-start budget.

## Users & systems affected
- Users: developers installing or operating the SDLC engine; maintainers packaging and documenting releases; Claude
  Code users of the existing plugin path.
- Systems: `lib/sdlc_engine/cli.py`, `bin/sdlc`, packaging metadata and package resources, install/distribution docs,
  CLI and hook tests, release workflow, and the Claude plugin launch scripts.

## Constraints
- Keep `lib/sdlc_engine/core/` and `lib/sdlc_engine/guards/` harness-neutral. Harness-specific tool normalization and
  decisions remain on the existing adapter boundary; CLI cleanup must not alter `core.port.decide` semantics.
- Preserve existing Claude Code hook payload handling, stdout/stderr and exit behavior, fail-closed capability checks,
  and all 911 guard-corpus decisions.
- Keep Python 3.9+ compatibility, standard-library-only runtime dependencies, and the `< 25 ms` measured cold-start
  budget for the Claude hook adapter. Do not introduce runtime `typing` imports on that hook path.
- Preserve every current user-facing CLI command, flag, and exit code. Keep old plugin hook invocations operational
  through deprecated aliases while consolidating hook dispatch under the explicit internal `sdlc hook <event>` /
  `cli_hooks` namespace.
- The package uses PEP 621 / PEP 517 metadata, `dependencies = []`, `requires-python = ">=3.9"`, and the
  `sdlc = "sdlc_engine.cli:main"` console entry point; packaging verification includes sdist, wheel, and isolated
  install execution. Runtime assets must be read with `importlib.resources.files("sdlc_engine")`.
- Resolve `.aiops/` and the Git top-level for the repository being operated on from the caller's working directory.
  Preserve the existing `PLUGIN_ROOT` lookup required by Claude plugin hooks.
- Keep the native plugin install path supported alongside standalone distribution. Do not claim a harness can block
  unless its declared native event capability supports blocking, as established in 0031.
- Follow the repository's artifact approval workflow; this intent is a draft until the human approves it.

## Out of scope
- Canonical `AGENTS.md` generation or `sdlc bind` / `sdlc unbind`; these are the subsequent intent 0033.
- Implementing Gemini CLI, Codex CLI, OpenCode, or any other new `HarnessAdapter`.
- Changing the `ToolCall` / `Decision` model, governance rules, guard decisions, fail-closed policy, or the temporary
  `AgentAdapter` compatibility alias from 0031.
- Provider adapters, model selection, agent registries, personas, or a multi-agent workflow runtime.
- Reworking the SDLC approval gates, plugin command behavior, or installing user files outside the selected package
  and documented setup flows.
- Uploading a package to PyPI; 0032 verifies reproducible package artifacts, and publication occurs upon release
  tagging under the roadmap's release process.

## Resolved decisions
- **CLI compatibility and hook namespace:** retain 100% of the current user-facing commands, flags, and exit codes.
  Isolate hook dispatch behind `sdlc hook <event>` / `cli_hooks`; keep legacy hook subcommand aliases functional for
  current plugin `hooks.json` and mark those aliases deprecated in help output.
- **Package build and publication:** produce a verified, reproducible PEP 621 / PEP 517 package with sdist and wheel,
  and isolated clean-environment install tests. Do not upload to PyPI in 0032; publication occurs on release tagging.
- **Installers and version pins:** support both `uvx` and `pipx` with no runtime dependencies, Python `>=3.9`, and
  `sdlc = "sdlc_engine.cli:main"`. Document `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` and
  `pipx install zouj-ai-sdlc==X.Y.Z`, alongside the native Claude plugin path.
- **Runtime assets and repository lookup:** bundle schemas, templates, and reference data in `sdlc_engine`; load
  package resources with `importlib.resources.files("sdlc_engine")`; find `.aiops/` and the Git top-level from the
  caller's working directory; preserve `PLUGIN_ROOT` hook lookup.

## Open questions
- None. The four decisions above resolve the questions raised for this intent before approval.
