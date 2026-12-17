---
id: 0032
title: CLI Surface Cleanup & Standalone Distribution
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T21:01:52Z
approved-via: cli
approved-sha256: 134dd81343f3525d94d6f69c521684751e6a286b3133e081c645430357d25870
---

# Spec: CLI Surface Cleanup & Standalone Distribution

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
Implement the approved 0032 intent by separating the stable user-facing `sdlc` command surface from Claude hook
dispatch, while preserving all current commands, flags, exit codes, plugin hook invocations and deterministic guard
behavior. Add a reproducible, zero-runtime-dependency Python package for pinned `uvx` and `pipx` installs; package
runtime data resources; and make repository discovery work from the caller's working directory. Keep the existing
Claude plugin installation path supported. The package is verified for publication, but publishing remains part of
the tagged release process, not this intent.

## Requirements
- **R-1 — Stable CLI surface.** Preserve these current user-facing command names, their current accepted flags and
  arguments, stdout/stderr behavior, and exit codes: `status`, `next`, `new`, `draft`, `use`, `validate`, `approve`,
  `close`, `lock`, `unlock`, `legacy-approvals`, `init`, `doctor`, `setup`, `feedback`, `why`, `where`,
  `list-installed`, `repair`, `upgrade`, and `uninstall`. Help remains successful with exit 0; unknown commands and
  invalid arguments retain their current error exit behavior. Do not remove, rename, or reinterpret a public command.
- **R-2 — Hook dispatch boundary and compatibility.** Route Claude state-engine hooks through an internal
  `cli_hooks` module/dispatcher, invoked canonically as `sdlc hook <event>`. Preserve the existing hook event names
  (`pre-edit`, `pre-bash`, `prompt`, `session-start`, `post-edit`) and their payload, stdout/stderr, and status
  semantics. Keep any existing direct hook-subcommand aliases as compatibility shims to the same dispatcher and
  identify them as deprecated in `sdlc --help`. The legacy direct forms are the five event names
  `sdlc pre-edit`, `sdlc pre-bash`, `sdlc prompt`, `sdlc session-start`, and `sdlc post-edit`; each routes to the
  corresponding `sdlc hook <event>` implementation. `hooks/engine.sh <event>` and every command referenced by
  `.claude-plugin/hooks/hooks.json` remain operational without changing hook ordering or event matchers. The direct
  `adapters/claude_code.py` guards and inner-loop hooks remain on their adapter launch path; they are not routed
  through the general public command map. Preserve fail-closed shell behavior: only expected 0/2 statuses pass,
  guard startup errors and signals block.
- **R-3 — Standalone package metadata and installation.** Add a PEP 621 / PEP 517 `pyproject.toml` with
  `requires-python = ">=3.9"`, `dependencies = []`, and `[project.scripts] sdlc = "sdlc_engine.cli:main"`. Runtime
  dependencies remain standard library only; build-system dependencies may be declared separately. Build both sdist
  and wheel in an isolated build, verify their metadata and contents, and verify repeat builds from the same source
  and pinned build environment have matching artifact hashes. Test installing and invoking both artifacts in clean,
  isolated environments. Document the exact-version flows `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` and
  `pipx install zouj-ai-sdlc==X.Y.Z`, followed by invoking `sdlc`, alongside the existing native Claude plugin path.
  Do not upload to PyPI in 0032; release tagging governs publication.
- **R-4 — Package resources and repository discovery.** Bundle all non-Python runtime assets needed by the CLI,
  including schemas, templates, defaults/reference data, and any packaged help/bootstrap text, inside the
  `sdlc_engine` package. Read package assets through Python 3.9+ `importlib.resources.files("sdlc_engine")` using
  Traversable-compatible access rather than assuming a source-tree filesystem layout. For ordinary CLI invocations,
  discover repository state from the caller's working directory and resolve a Git worktree to
  `git rev-parse --show-toplevel`; retain the current-directory fallback when the directory is not in a Git
  worktree. Hook invocations retain their event-provided/session repository semantics. Preserve
  `CLAUDE_PLUGIN_ROOT` as the Claude hook resource-root override, including existing plugin-root lookup for hook
  scripts and plugin-installed assets.
- **R-5 — Governance and adapter invariants.** Keep `lib/sdlc_engine/core/` and `guards/` harness-neutral and preserve
  the `HarnessAdapter` → `core.port.decide(ToolCall) -> Decision` boundary. Do not change the `ToolCall` or `Decision`
  model, rules, capability enforcement, or Claude Code decisions. Preserve all 911 recorded guard-corpus decisions,
  Claude hook wire/status behavior, and fail-closed handling for absent, malformed, unknown, sandboxed, or passive
  blocking capabilities. The direct Claude adapter hot path must continue to avoid runtime `typing` imports and
  maintain a cold-start median below 25 ms (`scripts/cold-start.py --runs 20`).
- **R-6 — Test and documentation surface.** Tests cover the complete public command inventory and compatibility
  behavior; internal hook routing and plugin entry points; package metadata, sdist/wheel build and clean installs;
  resource loading from an installed package without sibling `lib/`; working-directory/Git-root discovery; all 911
  corpus results; fail-closed capability behavior; absence of runtime `typing` on the hook path; and the measured
  adapter cold-start budget. User documentation lists both pinned frontends and the native plugin as supported
  installation paths.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1 — CLI and hook compatibility:** Given the complete current CLI command inventory and installed Claude plugin,
  when users invoke each public command with its existing supported flags and the plugin's `hooks.json` events, then
  each retains its pre-change observable exit code and output contract; canonical hook dispatch is
  `sdlc hook <event>`, all five state-engine hook events route through `cli_hooks`, and existing hook aliases and
  plugin script invocations still work; the direct event-name aliases route to the same handlers and are labeled
  deprecated in `--help`.
- **AC-2 — Standalone distribution:** Given the project source and declared isolated build environment, when the
  PEP 517 build runs twice, then it produces an sdist and wheel with matching hashes for identical inputs; each
  artifact installs in an isolated clean environment and exposes `sdlc --help` and a repository command without a
  source checkout. The package metadata has Python `>=3.9`, no runtime dependencies, and the specified console
  entry point; docs show exact pinned `uvx` and `pipx` commands. No PyPI upload occurs.
- **AC-3 — Package data and repo lookup:** Given an installed artifact with no sibling `lib/` tree, when the CLI
  loads schemas, templates, defaults/reference data, and bootstrap text, then it reads them from
  `importlib.resources.files("sdlc_engine")`; when run in a nested worktree directory, it resolves repository state
  to that worktree's Git top-level and `.aiops/`. Claude plugin hooks continue to honor `CLAUDE_PLUGIN_ROOT` and
  their current event/project-root behavior.
- **AC-4 — Deterministic guard parity:** Given the pre-0032 911-entry guard corpus and capability conformance cases,
  when they run through the Claude adapter, then every status, rule id, and decision message matches the baseline,
  and missing, malformed, unknown, sandboxed, or passive capability never claims synchronous blocking and fails
  closed when blocking is required.
- **AC-5 — Hook runtime budget:** Given a fresh isolated process importing and invoking the Claude hook adapter,
  when runtime import and `scripts/cold-start.py --runs 20` checks run, then `typing` is absent from runtime imports
  on the hook hot path and the measured cold-start median is below 25 ms.

## Data model
None (no changes). `pyproject.toml` describes package/build metadata; it introduces no application database or
persistent data format.

## API contracts
The public API remains the CLI command-line interface. The command inventory, argument and exit compatibility, and
hook boundary are specified in R-1 and R-2 [AC-1].

| Surface | Contract |
|---|---|
| Public executable | `sdlc <command> [args]`; entry point `sdlc_engine.cli:main`; current commands, flags, outputs and exit codes remain compatible [AC-1, AC-2]. |
| Internal hook dispatch | `sdlc hook <event>` routes `pre-edit`, `pre-bash`, `prompt`, `session-start`, and `post-edit` through `cli_hooks`; legacy aliases and plugin script paths continue to work [AC-1]. |
| Claude tool guards | Existing `hooks/guard-*.sh`, `post-edit-format.sh`, and `stop-verify.sh` invoke the Claude adapter with its current event names and status protocol [AC-1, AC-4, AC-5]. |
| Package entry point | `[project.scripts] sdlc = "sdlc_engine.cli:main"`; requires Python `>=3.9` and declares `dependencies = []` [AC-2]. |
| Resource lookup | Runtime package assets are read using `importlib.resources.files("sdlc_engine")`; caller working directory determines the target repository for ordinary CLI commands; Claude hooks retain `CLAUDE_PLUGIN_ROOT` [AC-3]. |

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ An incorrectly selected cwd, Git top-level, or `CLAUDE_PROJECT_DIR` could direct a command or gate decision at a
  different repository → keep ordinary CLI lookup rooted in the caller's cwd and Git worktree, preserve hook
  repository identity checks, and test nested worktrees and mismatched hook context (owner: implementation reviewer).
- ⚠️ A missing or altered packaged schema/default/template could weaken a gate or change generated files → include
  versioned package assets in the built-artifact manifest, verify hashes/contents in build and install tests, and
  fail closed when required assets cannot be read (owner: implementation reviewer).
- ⚠️ A false claim that a hook blocks execution could let an unsafe operation proceed → preserve 0031's explicit
  per-event capability validation and fail-closed response; package distribution does not change harness capability
  (owner: harness integration maintainer).

## Architecture
<!-- Never `None (no changes)`. A multi-step flow, a state transition or a DB table: open with one mermaid diagram
     (sequenceDiagram, flowchart or erDiagram), at most 12 lines; `sdlc validate` refuses a longer one. -->
```mermaid
flowchart LR
  U[User command] --> C[sdlc CLI]
  C --> R[Discover repo from cwd and Git]
  C --> P[Package resource loader]
  H[Claude hooks] --> X[Shell compatibility launchers]
  X --> E[sdlc hook event / cli_hooks]
  X --> A[Claude tool adapter]
  A --> G[core.port.decide]
  G --> D[Decision and fail-closed response]
  P --> S[schemas templates defaults reference data]
```

Current launch points are `bin/sdlc` (currently inserts a sibling `lib/`), `lib/sdlc_engine/cli.py::main`,
`cli.py::COMMANDS`, and `cli.py::HOOKS`. The user-facing command map currently contains `status`, `next`, `new`,
`draft`, `use`, `validate`, `approve`, `close`, `lock`, `unlock`, `legacy-approvals`, `init`, `doctor`, `setup`,
`feedback`, `why`, `where`, `list-installed`, `repair`, `upgrade`, and `uninstall`; `main()` special-cases
`where` and `hook`. The hook JSON in `hooks/hooks.json` launches `hooks/engine.sh` for session start,
prompt submit, pre-bash, pre-edit and post-edit, plus direct `guard-read.sh`, `guard-files.sh`, `guard-tests.sh`,
`guard-bash.sh`, `guard-deploy.sh`, `post-edit-format.sh`, and `stop-verify.sh` scripts. Those scripts use
`${CLAUDE_PLUGIN_ROOT}` or derive the plugin root, invoke Python in isolated mode, and preserve the current 0/2
block protocol.

The public command path will no longer depend on a source-tree `../lib` path: the PEP 621 / PEP 517 package supplies
the `sdlc` entry point and the resource loader reads packaged assets through `importlib.resources`. The ordinary CLI
resolves the selected repository from cwd and Git top-level; the Claude hook path retains its event/project context
and plugin root override. The hook dispatcher is separated from public command registration in `cli_hooks`, while
the existing shell launchers stay compatible. Tool guard calls continue through `adapters/claude_code.py` and the
unchanged `core.port.decide(ToolCall) -> Decision` boundary; package resource loading must not pull `typing` onto
that adapter's hot path.

Alternatives considered: keeping `bin/sdlc`'s sibling `lib/` assumption cannot support a clean installed package;
folding hook events into the public command map blurs the API and risks command collisions; moving Claude parsing or
capability policy into the core violates 0031; and copying runtime defaults into a second independent code path
risks drift. Use one package resource source for installed CLI behavior and retain the plugin root for plugin-owned
hook assets and compatibility.

## Rollout & rollback
Build and verify sdist/wheel artifacts before documenting the pinned installer commands. Keep the native plugin
launchers and their existing `hooks.json` mappings operational throughout the transition; do not upload artifacts to
PyPI in this intent. Validate in isolated environments without a source checkout, then run the existing full suite,
911-decision corpus, hook import check, and 20-run cold-start measurement before marking implementation complete.
If packaging or resource lookup regresses, restore the previous plugin/source-tree launch path and remove the
distribution metadata/assets changes as one rollback; do not alter the approved intent or core rule behavior.

## Open questions
None. The approved intent resolves command compatibility, hook namespace and aliases, package publication timing,
frontends and pinning, resource loading, and repository discovery.
