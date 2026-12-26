---
id: 0050
title: Unified Distribution Model
status: Approved
owner: zoujagger
initiator: zoujagger
source: "the human's brief 'Unified Distribution Model' (2026-12-26), interview answers the same day"
created: 2026-12-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-26T18:14:23Z
approved-via: prompt
approved-sha256: dd8b8c3cb353de0f06808f574cb659d9501779ec60221ff9648ba4fe6f227844
---

# Intent: Unified Distribution Model

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
zouj-ai-sdlc supports several native harnesses (the Claude Code plugin, Codex CLI hooks, the OpenCode plugin, and
Gemini CLI guidance), but each one gets and runs the engine its own way. Part of this comes from the project's start
as a Claude Code plugin. Nobody has written down one reference model for how the engine is distributed, found at
run time, upgraded and pinned. Evidence from the repository at v0.7.4:

- **Where each harness's engine comes from.**
  - Claude Code runs the plugin's own copy of the engine. The hooks call
    `"$py" -I "$plugin/bin/sdlc"` (`hooks/engine.sh`) or put `"$plugin/lib"` on `sys.path` (`hooks/guard-*.sh`), with
    `plugin=${CLAUDE_PLUGIN_ROOT:-<the hook's parent directory>}`. `bin/sdlc` inserts the sibling `lib/` itself.
  - Codex and OpenCode run the package. Their launchers (`lib/sdlc_engine/resources/templates/bindings/codex-hook.sh`,
    `opencode-hook.sh`, written by `sdlc bind`) run `/usr/bin/python3 -I -m sdlc_engine.adapters.<harness>` (else
    `python3`), or the engine in `$ZOUJ_SDLC_LIB`, never the working tree's `lib/`.
  - So a `uv tool install` or a virtualenv install, the routes `docs/install.md` documents for the standalone CLI,
    "doesn't count for them" (`docs/install.md`, "Standalone CLI installation").
  - Gemini CLI gets guidance and skills only, with no engine call (`docs/roadmap.md`, "Native harnesses").
- **Two ways to find resources.**
  - `lib/sdlc_engine/machine.py` sets `PLUGIN_ROOT` from `CLAUDE_PLUGIN_ROOT`. Without it, the root is the source
    checkout when `defaults/` exists there, and otherwise the package's `resources/`.
  - `lib/sdlc_engine/asset_resources.py` reads a file from `plugin_root` first and falls back to
    `importlib.resources`. Its docstring calls the plugin root "legacy".
  - 0032 kept that lookup on purpose ("Claude hooks retain their existing `PLUGIN_ROOT` resource lookup").
  - The package carries a second copy of the plugin's files in `lib/sdlc_engine/resources/` (`hooks/`, `bin/`,
    `defaults/`, `schemas/`, `templates/`, `skills/`, `.claude-plugin/plugin.json`, `canonical/`). Tests keep it
    byte-equal to the repository root (`tests/test_packaging.py`; `make canonical` for `canonical/`).
- **Different lifecycle commands per route.**
  - The Claude plugin is installed and updated with `/plugin` and the marketplace (`.claude-plugin/marketplace.json`,
    a `ref` pinned in user settings), and `sdlc upgrade` then refreshes the projected files (README).
  - The package is installed with an exact pin through `uv tool install`, `uvx` or `pip`.
  - Codex and OpenCode files are written by `sdlc bind` and refreshed by `sdlc upgrade` or `sdlc repair`. Codex then
    needs a new review in `/hooks`, and OpenCode needs a check of its log (`lib/sdlc_engine/projections.py`,
    `CODEX_NOTE` and `OPENCODE_NOTE`).
  - `sdlc bind claude` also projects the skills and agents into `.claude/`. With the plugin enabled, each skill then
    appears twice (`/zouj-ai-sdlc:<id>` and `/sdlc-<id>`, README).
- **Versions kept in step by hand and by tests.**
  - The version is written in three places: `pyproject.toml` and the two copies of `plugin.json`.
    `scripts/release.py` checks that they agree. `sdlc --version` reads the packaged `plugin.json` (`cli.py`).
  - The CI audit doesn't use PyPI. The scaffold workflows fetch the repository at `ZOUJ_SDLC_REF`, which `sdlc init`
    sets (`templates/scaffold/.github/workflows/aiops-gates.yml`, `.gitlab/aiops-gates.gitlab-ci.yml`).
- **Protection of the engine differs per route.**
  - The installed Claude plugin is a toolchain path (`*/.claude/plugins/*` in `defaults/toolchain-paths`). Writes to
    it are refused in every repo (G-TOOL-01, G-TOOL-04; `docs/architecture.md`, threat model).
  - Under Codex, the engine's import directory is added to `PATH` for each call, so G-TOOL-04 covers it there
    (`adapters/codex.py`, `_protect_engine`).
  - Approval isolation relies on the human running a trusted `sdlc` (`docs/architecture.md`, "Approval isolation").

The brief asks for one standalone-first, harness-neutral distribution model and a focused list of follow-up intents to
get there. This intent asks for the agreement only. No implementation happens here.

## Desired outcome
- One reference distribution and lifecycle model is recorded in a new ADR. It states how the engine is built,
  installed, pinned, upgraded, repaired and removed, and it reads the same for every harness, with no harness
  privileged.
- The ADR assigns each responsibility to one place: what a native plugin or harness integration owns, what the
  engine owns, and how each integration finds the engine at run time. For each route it says whether the current
  security guarantees (fail closed, the protected engine and toolchain, approval isolation) are kept.
- The Claude Code plugin's future role is chosen with the human from options the spec compares, and the ADR records
  the choice and why.
- Existing installs have a stated compatibility and migration path: the marketplace plugin, PyPI 0.7.x, and repos
  bound for Codex or OpenCode keep working through the rest of 0.x. The path names the `sdlc upgrade`/`repair` step
  and the deprecation notice that come before any change.
- `docs/architecture.md`, `docs/install.md` and `docs/roadmap.md` describe the target model, and the roadmap lists
  the follow-up intents needed to get there, each with a title, a scope and an order.

## Users & systems affected
- Users: developers who install and run zouj-ai-sdlc under Claude Code, Codex CLI, OpenCode or Gemini CLI, or as the
  standalone CLI; humans who approve gates in their own terminal; maintainers who cut releases and plan intents.
- Systems (described, not changed, by this intent): the Claude Code plugin (`.claude-plugin/`, `hooks/`, `bin/sdlc`,
  `skills/`, `agents/`), the PyPI package (`pyproject.toml`, `lib/sdlc_engine/resources/`), engine resolution
  (`machine.PLUGIN_ROOT`, `asset_resources`), the Codex and OpenCode launchers and plugin written by `sdlc bind`, the
  projection engine and install-state ledger (ADR 0008), the canonical sources (ADR 0009), the scaffold CI workflows
  pinned by `ZOUJ_SDLC_REF`, and the release workflow.
- Deliverables: a new ADR under `docs/adr/`, and updates to `docs/architecture.md`, `docs/install.md` and
  `docs/roadmap.md`.

## Constraints
- No privileged harness: the target model treats Claude Code, Codex CLI, OpenCode and Gemini CLI alike, and each
  declares its real enforcement capability (0031).
- No duplication of the governance engine: one engine, one set of rules (`core.decide`), however it is distributed.
- No weakening of existing security guarantees: the fail-closed launcher contract (exit 0 or 2 only), `python3 -I`,
  the always-on safety guards, G-TOOL-01 and G-TOOL-04, the human-only checks, approval isolation and the CI audit.
- Preserve the canonical resources (`canonical/`, ADR 0009) and user-owned configuration (the projection ledger's
  rules, ADR 0008; human-owned files that `sdlc init` and `bind` never overwrite).
- Backward compatibility: existing installs (the marketplace Claude plugin, PyPI 0.7.x, repos bound for Codex or
  OpenCode) keep working unchanged through the rest of 0.x. Any change ships behind an `sdlc upgrade`/`repair`
  migration and a deprecation notice first.
- The engine stays stdlib-only on Python ≥ 3.9, and the Claude hook cold-start budget (< 25 ms, 0032) and the
  911-decision guard corpus stay as they are.
- Design only: the ADR and the three docs. No code, hook, engine, packaging, scaffold or release change.

## Out of scope
- Any implementation: code, hooks, launchers, the engine, packaging, the scaffold, the marketplace manifest or the
  release workflow.
- The follow-up intents themselves. They are listed in the roadmap (title, scope, order) and not created as Draft
  intents in `.aiops/`.
- Changing gate semantics, the state machine, the profiles (`solo`, `team`), the approval routes or the CI audit.
- New harnesses (Google Antigravity CLI, a native Gemini adapter), the shorter plugin identity planned for 0.8.0, and
  cross-platform work.

## Open questions
- [ ] Trust of engine resolution outside the protected plugin cache. If an integration resolves the package from
  `site-packages`, `~/.local` or a uv tool directory, which a process running as the user can write, does that
  weaken G-TOOL-01, G-TOOL-04 or approval isolation compared to `~/.claude/plugins/*`? Which locations count as
  trusted? (the spec, with the human)
- [ ] Can a Claude Code marketplace plugin depend on or pin a PyPI version of the engine, or install it? If not,
  how does a resolved engine reach a user who installs only the plugin? (the spec, by checking Claude Code's
  documentation)
- [ ] Can a resolved package keep the Claude hook cold-start budget (< 25 ms, 0032), or does the budget need a new
  measurement for that route? (the spec, measured by `scripts/cold-start.py`)
- [ ] Version skew: what happens when a harness integration (the plugin's hooks, a bound launcher, projected skills)
  and the engine it resolves are different versions? Which side detects it, and does it fail closed, warn, or
  require `sdlc upgrade`? (the spec, with the human)
- [ ] Should the CI audit's engine (fetched by `ZOUJ_SDLC_REF` from the repository) stay a git ref or come from the
  same distribution as the local engine? (the human)
- [ ] Gemini CLI's place: does the model treat it as a guidance-only integration with the same resolution rules, or
  leave it out until a native adapter exists? (the human)
- [ ] Does the target keep the two `lib/sdlc_engine/resources/` and repository-root copies, or name one as the source
  for every distribution? (the spec)
