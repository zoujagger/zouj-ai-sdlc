# ADR 0010: One distribution model for the engine, the same for every harness

- Status: Proposed
- Date: 2026-12-26
- Deciders: zoujagger (intent 0050 intent and spec gates)
- Amends (proposed): ADR 0003 (the setup command's name, with F5) and ADR 0009 (the location of `canonical/`, with F1)
  ([0003](0003-first-profile-by-typed-setup-command.md), [0009](0009-canonical-sources-and-harness-mappings.md);
  neither ADR's rules change)
- Builds on: ADR 0004 (the human-only checks in every repo), ADR 0008 (the projection ledger)

> **Not shipped.** This ADR records a target. Nothing in it is implemented at v0.7.4: each part lands with the
> follow-up intent it names (F1 to F6, listed under [Gaps](#gaps)), and until then the docs describe v0.7.4.

> **The amendments are proposed only.** ADR 0001 keeps accepted ADRs immutable, so ADR 0003 and ADR 0009 aren't
> edited. This ADR states the amendments; they take effect when their follow-ups are approved: the setup command's
> new name with F5, the move of `canonical/` with F1.

> **Status.** This ADR stays `Proposed` until F2 and F5 show the always-on safety guards and G-TOOL-01 holding under
> the user-level hooks. F5 moves it to `Accepted`, a change the human approves with F5's own gates (stress test,
> decided 2026-12-26).

## Context
zouj-ai-sdlc runs one engine (`core.decide`, the guards, the state machine, the CLI) under three harnesses with native
hooks, Claude Code, Codex CLI and OpenCode, and projects guidance and skills for a fourth, Gemini CLI. Each harness
gets and runs that engine its own way. Part of this comes from the project's start as a Claude Code plugin. Nobody has
written down one model for how the engine is built, found at run time, upgraded and pinned. What follows is the
repository at v0.7.4.

**Each harness: its entry point, how it finds the engine, and what it can enforce.** Side by side, none of them the
reference for the others:

| Harness | Entry point | Engine resolution | Declared capability (0031) |
|---|---|---|---|
| Claude Code | the marketplace plugin's `hooks/hooks.json` | the plugin's own tree: `hooks/engine.sh:8` takes `plugin=${CLAUDE_PLUGIN_ROOT:-<the hook's parent>}`, `:29-30` runs `/usr/bin/python3` (else `python3`) `-I "$plugin/bin/sdlc"`; the guards put `"$plugin/lib"` on `sys.path` themselves (`hooks/guard-bash.sh:11-14`); `bin/sdlc:2` re-execs `python3 -I`, `:7` puts the sibling `lib/` first | PreToolUse callbacks `blocking` |
| Codex CLI | `.codex/hooks.json` and `.codex/sdlc-hook.sh`, written by `sdlc bind codex` | the launcher runs `/usr/bin/python3`, else `python3` (`lib/sdlc_engine/resources/templates/bindings/codex-hook.sh:7-8`), with `$ZOUJ_SDLC_LIB`, else `-I -m sdlc_engine.adapters.codex` (`:9-14`); exit 0 and 2 pass, the prompt and stop hooks warn on anything else, a guard call blocks with `G-FAIL-04` (`:16-27`) | `pre-tool-use` `blocking` |
| OpenCode | `.opencode/plugins/sdlc-zouj.ts` and `.opencode/sdlc-hook.sh`, written by `sdlc bind opencode` | `opencode-hook.sh`, the Codex launcher's twin, running `sdlc_engine.adapters.opencode` | `tool` `blocking` |
| Gemini CLI | the `GEMINI.md` guidance region and the `.agents/skills/` projections, written by `sdlc bind gemini` | none: no engine call | advisory |

So a `uv tool install` or a virtualenv, the routes `docs/install.md` documents for the standalone CLI, doesn't count
for the launchers: `/usr/bin/python3 -I` can't see either.

**Two asset lookups.**
- `lib/sdlc_engine/machine.py:26-28` sets `PLUGIN_ROOT` from `CLAUDE_PLUGIN_ROOT`, else the source checkout when
  `defaults/` exists there, else the package's `resources/`. The schemas are read through it (`:30`), and so are the
  pattern lists (`:100`).
- `lib/sdlc_engine/asset_resources.py:11-24` reads a file from `plugin_root` first and falls back to
  `importlib.resources`; its docstring calls the plugin root "legacy" (`:4`).
- `lib/sdlc_engine/adapters/claude_code.py:34-36` keeps its own copy of the rule, and passes
  `plugin_root=env.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT` into every call (`:141`, `:179`).

**Two copies of the assets.** The package carries `lib/sdlc_engine/resources/` (`bin/`, `canonical/`, `defaults/`,
`hooks/`, `schemas/`, `skills/`, `templates/`, `.claude-plugin/plugin.json`), and the repository root carries the
plugin's own. `tests/test_packaging.py` keeps them byte-equal, and `make canonical` (`Makefile:32-33`) writes the
package's `canonical/`.

**Three version files.** `pyproject.toml` and the two `plugin.json` copies (`scripts/release.py:21`), checked to agree
by `check_version` (`:70`). `sdlc --version` reads the packaged `plugin.json` (`lib/sdlc_engine/cli.py:544-545`, the
`plugin_version()` function), and `sdlc init` fills `__ZOUJ_SDLC_REF__` with `v<version>` (`:531-536`).

**The CI audit runs a git ref.** The scaffold workflow sets `ZOUJ_SDLC_REF`
(`templates/scaffold/.github/workflows/aiops-gates.yml:21`) and fetches the repository at it (`:31`); the GitLab twin
is `templates/scaffold/.gitlab/aiops-gates.gitlab-ci.yml`. This repository audits itself with the base branch's
checkout (`.github/workflows/ci.yml:59-73`), the engine's own source.

**The engine is protected differently per route.**
- The installed plugin: `defaults/toolchain-paths:16-18` lists `*/.local/bin/*`, `*/.claude/plugins/*` (which also
  covers `${CLAUDE_PLUGIN_DATA}`) and `*/.claude/settings.json`, so G-TOOL-04 refuses writes there in every repo, and
  G-TOOL-01 refuses writes inside the call's `plugin_root`, on both path forms
  (`lib/sdlc_engine/core/rules/files.py:69-83`; skipped when the plugin root is the project root, `:79`).
- Codex and OpenCode: `_protect_engine` (`lib/sdlc_engine/adapters/codex.py:298-309`, called at `:553` and `:580`,
  and by `adapters/opencode.py:353`) puts the engine's import directory on `PATH` for the call, so G-TOOL-04's
  user-writable `PATH` rule covers it.
- The Claude adapter run from a package protects only `resources/` (`adapters/claude_code.py:34-36`).

**Skills shown twice.** `sdlc bind claude` projects `/sdlc-<id>` into `.claude/skills/`, next to the plugin's
`/zouj-ai-sdlc:<id>`, so with the plugin enabled each skill appears under both names.

**Claude Code documentation** (plugins-reference, plugins/loading.md, plugins/dependencies.md, read 2026-12-26).
A plugin can't declare or install a PyPI package: `dependencies` names other plugins only, and there is no install or
update event. The documented workaround is a hook that installs into `${CLAUDE_PLUGIN_DATA}`
(`~/.claude/plugins/data/<id>/`, kept across updates). The cached copy lives at
`~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`, and only the plugin directory is copied. The plugin's
`bin/` is on the Bash tool's PATH. Hook commands get `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA` and
`CLAUDE_PROJECT_DIR`. Marketplace sources pin by `ref` or `sha`.
