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

## Decision
The engine has one build, one source and one version, and every harness reaches it the same way: install the
package, then `sdlc bind claude|codex|opencode`. Three contracts, followed by every integration, say how a bound
integration finds the engine, how it checks the engine's version, and how the CI audit pins it. The follow-up intents
(F1 to F6) implement them; each follow-up's own spec fixes the final names.

```mermaid
flowchart LR
    SRC["lib/sdlc_engine/ + resources/<br/>one source, one version"] --> BUILD["one package build<br/>wheel · sdist"]
    BUILD --> PYPI["PyPI package<br/>uv tool · pip · CI pin"]
    PYPI --> LAUNCH["sdlc bind launchers<br/>Claude Code · Codex · OpenCode"]
    PYPI --> CI["CI audit<br/>pin read from base"]
    LAUNCH & CI --> RES["resolve the engine<br/>-I · no shadowing · protect · version check"]
    RES --> CORE["core.decide · sdlc validate --ci"]
```

### One build, one source, one version
`lib/sdlc_engine/` with its `resources/` is the only hand-edited source of the engine and its runtime assets, and
`pyproject.toml` is the only hand-edited version (F1). Per file group:
- **Removed:** `defaults/`, `schemas/` and `templates/` at the repository root. Only the engine reads them, and it
  reads them from `resources/`.
- **Moved:** `canonical/` into `resources/canonical/`. This amends ADR 0009's location, not its rules: the sources,
  placeholders, mappings and byte-identical rendering stay as ADR 0009 decides.
- **Generated, then removed:** `.claude-plugin/`, `hooks/`, `bin/sdlc`, `skills/` and `agents/`, which only the
  deprecated marketplace plugin needs at the repository root, are generated from `resources/` by one build step,
  checked for drift through 0.x and never edited by hand. They are removed at 1.0 with the plugin (F6). The hook and
  launcher templates `sdlc bind claude` writes come from `resources/`, like Codex's and OpenCode's.
- **One version:** `pyproject.toml`; both `plugin.json` files are generated from it while the plugin exists.
- **The `CLAUDE_PLUGIN_ROOT` asset lookup ends.** In the end state the engine reads only its own package resources.
  `CLAUDE_PLUGIN_ROOT` survives only as the deprecated plugin's answer to Contract 1, step 1, until 1.0.

### Responsibilities
| Item | Owner |
|---|---|
| The rules (`core.decide`) | the engine package |
| The guards (the gate guard and the safety guards) | the engine package |
| The state machine | the engine package |
| The CLI (`sdlc`) | the engine package |
| The runtime assets (`defaults/`, `schemas/`, `templates/`, `canonical/`, under `resources/`) | the engine package |
| The engine's version | the engine package |
| The engine's resolution rule (Contract 1) | the engine package |
| The hook and launcher files a harness runs | the harness integration |
| The projected skills and agents | the harness integration |
| The recorded engine location (interpreter and engine directory) | the harness integration |
| The recorded integration version | the harness integration |

One engine and one set of rules, however it is distributed. An integration renders, records and runs; it decides
nothing. The engine package writes each integration's files (`sdlc bind`, `upgrade`, `repair`), and the integration
owns them once written, under the projection ledger's rules (ADR 0008).

### Contract 1: engine resolution
Followed by every integration: Claude Code's hooks, the Codex and OpenCode launchers, the CI audit, and a future
Gemini adapter.
- *Input:* the integration's recorded engine location, nothing from the project or the agent's environment.
- *Order* (first hit wins; no further fallback):
  1. The location the integration was installed with. For every bound launcher, Claude Code's included, that is the
     absolute interpreter and the directory holding `sdlc_engine/`, written into the launcher by `sdlc bind` or
     `sdlc repair` from the engine that runs them (`sys.executable`, the module's real directory). The deprecated
     marketplace plugin keeps `$CLAUDE_PLUGIN_ROOT/lib` until it is removed at 1.0. This is what makes a
     `uv tool install` or a virtualenv count, which `/usr/bin/python3 -I` can't see today.
  2. `$ZOUJ_SDLC_LIB`, the human's explicit override (kept through 0.x, as today).
  3. The package installed for `/usr/bin/python3` (today's default, `codex-hook.sh:13`).
- *Never:* the project's working tree `lib/`, `PYTHONPATH`, the current directory, the user site, a virtualenv inside
  the project, or the first `python3` on `PATH`. That last one is today's fallback (`hooks/engine.sh:29`,
  `codex-hook.sh:8`); it goes only through the deprecation below (F2 deprecates it, 1.0 removes it).
- *Run:* the resolved interpreter with `-I`. A resolved engine directory inside the project root is refused
  (`G-FAIL-05`), with one stated exception: `make dev` in this repository, where the engine is the checkout's own
  `lib/`. F5 says how `make dev` names it once `claude --plugin-dir .` no longer loads a plugin tree.
- *Protection:* the engine adds its own real import directory and its interpreter's real prefix (`sys.prefix`, for a
  uv tool or a virtualenv) to the call's protected roots, as a `ToolCall` field next to `plugin_root`
  (`adapters/claude_code.py:141`, `:179`), so G-TOOL-01 covers them on both resolved forms of a path
  (`core/rules/files.py:69-83`) under every harness, not only where `_protect_engine` runs.
- *Cost:* at most one small file read; no extra process and no network call (the 0032 budget, see Consequences).
- *Failure:* a guard call whose engine can't be resolved or started blocks (`G-FAIL-04`, as the launchers do today,
  `codex-hook.sh:25-27`); the prompt and stop hooks warn, as today (`codex-hook.sh:20-24`).

### Contract 2: version compatibility
- *Integration version:* a bound launcher's version (Claude Code, Codex and OpenCode alike), written into it by
  `sdlc bind` and passed to the adapter as an argument; the deprecated plugin's `plugin.json` until 1.0; for projected
  skills and agents, the version already recorded per owner in install-state's `projections` ledger (ADR 0008).
- *Detected by:* the engine, at hook entry, by comparing that string with its own version: one comparison, no I/O
  beyond what the hook already reads. An integration that can't state its version counts as a minor mismatch.
- *Equal:* nothing.
- *Patch differs:* the call is decided as usual and a warning is shown (stderr, or the session card and
  `systemMessage` under Claude Code):
  `zouj-ai-sdlc: the <integration> files are X.Y.Z and the engine is X.Y.W. Run \`sdlc upgrade\` in your terminal.`
- *Minor or major differs:* every guard call blocks, and an approval phrase is refused with no commit:
  `BLOCKED [G-VER-01] by <hook>: the <integration> files are 0.7.4 and the engine is 0.8.0, so the call is blocked.`
  `Procedure: in your own terminal, run \`sdlc upgrade\` (or install zouj-ai-sdlc==0.7.4) so both are the same minor`
  `version. (details: \`sdlc why G-VER-01\`)`. The message states the reason and the procedure (CLAUDE.md rule 2).
  The id `G-VER-01` is **provisional**: it isn't registered today, and F3 registers it in `defaults/rules`.
- *Stop and idle hooks:* warn only, as every stop hook does today.
- *The human's terminal:* `sdlc approve`, `sdlc doctor` and every other command the human runs report a mismatch
  clearly and never block (decided 2026-12-26). The blocks apply to the agent's and the hooks' runtime.

### Contract 3: the CI audit's pin
- *Location:* one human-owned file on the base branch, proposed `.aiops/config/engine-pin`, already covered by
  `cli.HUMAN_OWNED_RE` (`.aiops/config/`), `defaults/protected-paths` and the scaffold CODEOWNERS.
- *Format:* one requirement line, `zouj-ai-sdlc==X.Y.Z --hash=sha256:<wheel hash>`.
- *Read:* by the workflow with `git show "$BASE_SHA:.aiops/config/engine-pin"`, never from the pull request's head.
- *Install:* into a fresh virtualenv with `pip install --no-deps --only-binary :all: --require-hashes`, then
  `<venv>/bin/python -I -m sdlc_engine.cli validate --all --ci --base "$BASE_SHA"` (the entry point's final name is
  F4's).
- *Failure:* a missing pin on a base that has `.aiops/`, an unreadable pin, or a failed install fails the audit job.
  A base with no `.aiops/` (the adoption pull request) uses the head's pin and says so in the job log: the same trust
  as today's `ZOUJ_SDLC_REF` in the pull request's own workflow.
- *Written by:* `sdlc init` (in place of `__ZOUJ_SDLC_REF__`, `cli.py:531-536`) and the human's `sdlc upgrade` in
  their terminal.
- *Versioning:* the same file is what `sdlc doctor` compares the local engine with; the terminal reports a mismatch
  and never blocks the human's command.

### One lifecycle
One table for every route. A cell is a command, a human step, or "doesn't apply" with the reason. The Claude Code
column by `sdlc bind claude` is the target (F5); the marketplace plugin column is today's route, deprecated through
0.x and removed at 1.0.

| Step | Claude Code (`sdlc bind claude`, target, F5) | Claude Code marketplace plugin (deprecated, until 1.0) | PyPI package (`uv tool install`, `uvx`, `pip` in a virtualenv) | Codex CLI and OpenCode (`sdlc bind`) | CI audit |
|---|---|---|---|---|---|
| Build | the one package build (wheel, sdist) | the plugin tree generated from `resources/` by the same build, checked for drift | the one package build, published by the release workflow | the one package build; the launcher templates come from `resources/` | the one package build |
| Install | install the package, then `sdlc bind claude` (user-level hooks once, skills and agents per repo; refused while the plugin is enabled) | `/plugin marketplace add`, then `/plugin install` | `uv tool install zouj-ai-sdlc==X.Y.Z`, `pip install zouj-ai-sdlc==X.Y.Z` in a virtualenv; `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` runs without installing | install the package, then `sdlc bind codex` or `sdlc bind opencode`; Codex: review the hooks in `/hooks`; OpenCode: check its log | the workflow installs the pinned wheel into a fresh virtualenv (Contract 3) |
| Pin | the exact version installed; the launcher records interpreter, engine directory and version | the marketplace `ref` or `sha` in the user's settings | `==X.Y.Z` on every install command | the launcher records interpreter, engine directory and version | `.aiops/config/engine-pin` on the base branch, by hash |
| Upgrade | upgrade the package, then `sdlc upgrade` (rewrites every bound launcher it records) | `/plugin marketplace update`, `/plugin update`, then `sdlc upgrade` for the projected files | `uv tool upgrade` or `pip install` of the new pin; `uvx`: name the new pin | upgrade the package, then `sdlc upgrade`; Codex: `/hooks` review again; OpenCode: check its log | the human's `sdlc upgrade` rewrites the pin file, reviewed in a pull request |
| Repair | `sdlc repair` | reinstall through `/plugin`, then `sdlc repair` for the projected files | reinstall the same pin; `uvx`: doesn't apply, nothing is installed | `sdlc repair`; then the harness's own step, as on upgrade | doesn't apply: a fresh virtualenv per job |
| Remove | `sdlc unbind claude` per repo and for the user-level hooks, then uninstall the package | `/plugin uninstall` | `uv tool uninstall zouj-ai-sdlc`, or remove the virtualenv; `uvx`: doesn't apply, nothing is installed | `sdlc unbind codex` or `sdlc unbind opencode` (the human's, for the hook files), then uninstall the package | delete the workflow and the pin file, in a reviewed pull request |

Steps only the harness can do stay as they are and are named: Codex's `/hooks` review, OpenCode's log check, and the
marketplace plugin's `/plugin` steps until 1.0.

### The Claude Code plugin's role
**Decision (the human, 2026-12-26): (c), the marketplace plugin retired in favour of `sdlc bind claude`**, so install
and run time are the same for every harness (`sdlc bind claude|codex|opencode`). The human chose the purest unified
model over a separate plugin lifecycle, with no critical external production repo yet to migrate. The same day, an
earlier choice of (b) was replaced by (c); the intent's history shows both. The plugin keeps working through 0.x with
a deprecation notice and goes at 1.0.

The three options compared, kept as the record of the costs accepted:

| Criterion | (a) Thin plugin, separate package | (b) Self-contained bundle from the one build | (c) Replaced by `sdlc bind claude` |
|---|---|---|---|
| No privileged harness | Yes: the plugin is an integration like a launcher | Yes, once assets come only from the package: `CLAUDE_PLUGIN_ROOT/lib` is just its recorded location | Yes: Claude becomes a bound harness like Codex |
| No engine duplication | Yes | Yes: the tree is the package's own source at the tag (the release checks it equals the wheel's `sdlc_engine/`); no hand copy | Yes |
| G-TOOL-01/04, `-I`, fail closed | Kept only with Contract 1's dynamic protection: the uv tool dir isn't a toolchain path today; the hooks need a recorded interpreter (in `${CLAUDE_PLUGIN_DATA}`) because `/usr/bin/python3 -I` can't see a uv install | Kept as today: the engine sits in `~/.claude/plugins/cache/<mkt>/<plugin>/<version>/`, already `*/.claude/plugins/*`; `-I` and the exit-0/2 contract unchanged | Kept for bound repos with dynamic protection; G-TOOL-01's "installed plugin" goes away, and the always-on guards cover other repos only if the hooks go into the user's settings |
| Approval isolation | As today, with a second artifact to trust | As today | As today; the typed `/zouj-ai-sdlc:setup` (ADR 0003, matched in `engine.sh` before `.aiops/` exists) needs a new route, since no hook runs before `bind` |
| Install friction | Two installs plus a terminal step; a plugin can't declare or install a PyPI package, so a plugin-only user is blocked (`G-FAIL-04`) in every repo; the only workaround downloads at hook time | One install (`/plugin`), pinned by `ref`/`sha`; updates through the marketplace | Package install plus `bind` per repo (plus a user-level step); no marketplace updates |
| Version skew | High: plugin and package update separately, and a minor skew blocks every call everywhere | None for its own hooks (one tag); only against a separate PyPI CLI, which Contract 2 and `doctor` report | As Codex today: launcher written at `bind`, engine upgraded apart; Contract 2 catches it |
| Cold start (< 25 ms) | Same import (22.2 ms from uv site-packages) plus one pointer read | Same as today (21.9 ms) | Same import plus the `sh` launcher the guards already use |
| Offline | After both installs; never if the hook-time workaround is used | Yes | Yes, after install |
| Migration through 0.x | Hard: every plugin user must add the package; needs a bundled fallback during the window, which is the duplication it avoids | Small: same plugin shape and marketplace; only the internal layout moves | Hard: remove the plugin, install, bind every repo, new skill names (`/sdlc-<id>`), new setup route |

The costs accepted with (c): the harder migration (a new install route, the `/sdlc-<id>` skill names, a new setup
command name) and version skew between a bound launcher and an engine upgraded apart, which Contract 2 catches. The
guarantees the intent's constraints name are kept by the user-level hooks, the per-call engine protection and the
setup route in the security flags below, each carried into F2 and F5.

Rejected:
- **(a)**, on friction and skew: Claude Code can't install a package for a plugin (see Context), so a plugin-only
  user is blocked in every repo, and the only workaround downloads at hook time, which this ADR forbids.
- **(b)**, which keeps every guarantee with the least migration but keeps a second lifecycle (the marketplace,
  `/plugin`, the plugin tree) that only Claude Code has: the privileged-harness shape this ADR sets out to end.

### Gemini CLI
Out of the target model until it has an adapter. A Gemini adapter, when added, follows Contracts 1 and 2 and the
lifecycle table like any other. `sdlc bind gemini` stays what it is today: guidance and skills only, no engine call.

### Answers to the intent's open questions
- **Trust of a user-writable engine** (`site-packages`, `~/.local`, a uv tool directory): protected per call by
  Contract 1, the engine's real import directory and its interpreter's prefix added to the call's protected roots,
  so G-TOOL-01 covers them on both path forms wherever the engine is installed. Residual: interpreter writes
  (`python -c`), as for the plugin cache today; approval isolation keeps its wording.
- **The plugin's PyPI dependency:** impossible, by Claude Code's documentation (Context). The documented workaround,
  a hook that installs into `${CLAUDE_PLUGIN_DATA}`, is forbidden: no install and no network call at hook time.
- **The cold start:** kept. Measured 2026-12-26, `sdlc_engine.adapters.claude_code` imports in 21.9 ms from the
  checkout and 22.2 ms from a uv tool's site-packages, under the 25 ms budget (0032); resolution adds no process and
  no network call.
- **Version skew:** Contract 2. The engine detects it at hook entry; a patch difference warns, a minor or major one
  blocks (`G-VER-01`, provisional), and the human's terminal only reports.
- **The CI audit's engine:** the same pinned installed package the human runs, read from the base branch (Contract 3),
  not a git ref.
- **Gemini CLI:** out of the target until it has an adapter, which then follows Contracts 1 and 2.
- **The two copies:** the package (`lib/sdlc_engine/resources/`) is the one source; the root copies are removed,
  moved or generated per file group (above).
