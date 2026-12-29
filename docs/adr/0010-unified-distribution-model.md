# ADR 0010: One distribution model for the engine, the same for every harness

- Status: Proposed
- Date: 2026-12-26
- Deciders: zoujagger (intent 0050 intent and spec gates)
- Supersedes in part (proposed, with F5 and F1): [ADR 0003](0003-first-profile-by-typed-setup-command.md) (the
  setup command's name, with F5) and [ADR 0009](0009-canonical-sources-and-harness-mappings.md) (the location of
  `canonical/`, with F1); neither ADR's rules change, and F5 and F1 add the backlinks to 0003 and 0009 when they are
  accepted
- Builds on: ADR 0004 (the human-only checks in every repo), ADR 0008 (the projection ledger)

> **Not shipped.** This ADR records a target. Nothing in it is implemented at v0.7.4: each part lands with the
> follow-up intent it names (F1 to F6, listed under [Gaps](#gaps)), and until then the docs describe v0.7.4.

> **The partial supersessions are proposed only.** ADR 0001 keeps accepted ADRs immutable, so ADR 0003 and ADR 0009
> aren't edited. This ADR states what it supersedes; that takes effect when the follow-ups are approved: the setup
> command's new name with F5, the move of `canonical/` with F1.

> **Status.** This ADR stays `Proposed` until F2 and F5 show the always-on safety guards and G-TOOL-01 holding under
> the user-level hooks. F5 moves it to `Accepted`, a change the human approves with F5's own gates (stress test,
> decided 2026-12-26).

> **F2 was split** on 2026-12-28: F2a, the per-call protection, is intent 0052; F2b, the launcher resolution and the
> record's writer, follows.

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
- `lib/sdlc_engine/adapters/claude_code.py:32-34` keeps its own copy of the rule, and passes
  `plugin_root=env.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT` into every call (`:141`, `:179`).
- Five more modules take part: three choose the root or the package by whether `defaults/` exists, each with its own
  copy of the test (`secret_scan.py:27-29`, which reads `CLAUDE_PLUGIN_ROOT` first, `stacks.py:28`, `audit.py:176`),
  and two read through `PLUGIN_ROOT` (`rules.py:11-12`, `lifecycle.py:138`, `:499`). F1's inventory starts from this
  list.

**Two copies of the assets.** The package carries `lib/sdlc_engine/resources/` (`bin/`, `canonical/`, `defaults/`,
`hooks/`, `schemas/`, `skills/`, `templates/`, `.claude-plugin/plugin.json`), and the repository root carries the
plugin's own. `tests/test_packaging.py` keeps them byte-equal, and `make canonical` (`Makefile:32-33`) writes the
package's `canonical/`.

**Three version files.** `pyproject.toml` and the two `plugin.json` copies (`scripts/release.py:21`), checked to agree
by `check_version` (`:70`). `sdlc --version` reads `plugin.json` through the plugin-root lookup
(`lib/sdlc_engine/cli.py:544-545`, the `plugin_version()` function; `asset_resources.py:16-19`), so the root copy wins
wherever one exists, and `sdlc init` fills `__ZOUJ_SDLC_REF__` with `v<version>` (`:531-537`).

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
- The Claude adapter run from a package protects only `resources/` (`adapters/claude_code.py:32-34`).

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
In the target, the engine has one build, one source and one version, and every harness reaches it the same way:
install the package, then `sdlc bind claude|codex|opencode`. What follows is decided, not shipped. Three contracts,
followed by every integration, say how a bound integration finds the engine, how it checks the engine's version, and
how the CI audit pins it. The follow-up intents (F1 to F6) implement them; each follow-up's own spec fixes the final
names.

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
- **Removed:** `defaults/` and `schemas/` at the repository root. At run time only the engine reads them, and it
  reads them from `resources/`. F1 also moves the tooling that reads the root copies: `Makefile:19` (`schemas/*.json`),
  `scripts/scaffold-history.py:68`, `.github/CODEOWNERS:4` and the tests that read them.
- **Moved:** `canonical/` into `resources/canonical/`. This amends ADR 0009's location, not its rules: the sources,
  placeholders, mappings and byte-identical rendering stay as ADR 0009 decides.
- **Generated, then removed:** `.claude-plugin/plugin.json`, `hooks/`, `bin/sdlc`, `skills/`, `agents/` and
  `templates/`, which only the deprecated marketplace plugin needs at the repository root, are generated from
  `resources/` by one build step, checked for drift through 0.x and never edited by hand. They are removed at 1.0
  with the plugin (F6). `templates/` belongs here, not with the removed groups: the plugin's own skills and agents
  read it as text through `${CLAUDE_PLUGIN_ROOT}/templates/…` (`skills/adr/SKILL.md:12`, `skills/review/SKILL.md:20`,
  `skills/retro/SKILL.md:14`, `agents/release-manager.md:14`; the `plugin-root` placeholder of
  `canonical/harnesses/claude-code.json`), so removing it during 0.x would break them for plugin users.
- **Hand-edited until 1.0:** `.claude-plugin/marketplace.json` (the marketplace source the user's settings pin) and
  `.claude-plugin/icon.png` have no source in `resources/`. They stay hand-edited at the root, with the version in
  `marketplace.json` checked against `pyproject.toml` (F1), and go with the plugin at 1.0 (F6).
- **Bound launchers:** the hook and launcher templates `sdlc bind claude` writes come from `resources/`, like Codex's
  and OpenCode's.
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
- *Input:* the integration's recorded engine location and, for step 2 only, the hook process's environment as the
  human set it before starting the harness; nothing from the project's files or from the agent's tool calls (an
  inline `ZOUJ_SDLC_LIB=` on a command is the agent's, and F2 adds it to the variables the guards refuse).
- *Order* (first hit wins; no further fallback):
  1. The location the integration was installed with. For every bound launcher, Claude Code's included, that is the
     absolute interpreter and the directory holding `sdlc_engine/`, written into the launcher by `sdlc bind` or `sdlc
     repair` from the engine that runs them (`sys.executable`, the module's real directory), with the launcher's version
     (Contract 2). **Requirement:** writing or changing a launcher's recorded engine is human-only, as for the
     user-level hooks (flag 9), and never records an engine inside a project root or a world-writable directory (`/tmp`,
     `/var/tmp`, a directory writable by others). **Residual:** Codex sets no marker, so a Codex agent's `sdlc repair`,
     run from an engine copy it wrote elsewhere under `~`, reads as the human's and re-points that repo's launcher;
     Codex's `/hooks` trust pins `hooks.json`, not the launcher's body, so the change is silent. **Open question for
     F2:** how the requirement is met under Codex, for example recording only an engine under a static toolchain path or
     one the human already recorded, and naming the recorded engine in the `hooks.json` command text so Codex asks for a
     `/hooks` review when it changes. The deprecated marketplace plugin keeps `$CLAUDE_PLUGIN_ROOT/lib` until it is
     removed at 1.0. This is what makes a `uv tool install` or a virtualenv count, which `/usr/bin/python3 -I` can't see
     today.
  2. `$ZOUJ_SDLC_LIB`, the human's explicit override (kept through 0.x, as today). It ranks below a recorded
     location, so it overrides only a launcher that records none (one bound before F2); to point a bound launcher at
     another engine, the human runs `sdlc bind` or `sdlc repair` from that engine in their terminal.
  3. The package installed for `/usr/bin/python3` (today's default, `codex-hook.sh:13`).
- *Never:* the project's working tree `lib/`, `PYTHONPATH`, the current directory, the user site, a virtualenv inside
  the project, or the first `python3` on `PATH`. That last one is today's fallback (`hooks/engine.sh:29`,
  `codex-hook.sh:8`); it goes only through the deprecation below (F2 deprecates it, 1.0 removes it).
- *Run:* the resolved interpreter with `-I`. A resolved engine directory inside the project root is refused
  (`G-FAIL-07`), with one stated exception: `make dev` in this repository, where the engine is the checkout's own
  `lib/`. F5 says how `make dev` names it once `claude --plugin-dir .` no longer loads a plugin tree.
- *Protection:* the engine adds its own real import directory and its interpreter's real prefixes to the call's
  protected roots: `sys.prefix` and `sys.exec_prefix` (a uv tool or a virtualenv), `sys.base_prefix` and
  `sys.base_exec_prefix` (the base interpreter behind them, user-writable under uv-managed Pythons or pyenv), and the
  directory of `realpath(sys.executable)`. It also adds **every engine recorded on the machine**, so a call under
  one harness protects the engine another harness is bound to (a Codex agent can't write into the engine Claude
  Code's user-level hooks run). The engines are kept in one user-level record (proposed
  `~/.config/zouj-ai-sdlc/engines`) that every call reads, listed in `defaults/toolchain-paths` so the agent's
  Edit/Write and shell writes can't change it; the Codex residual of step 1 applies to the commands that write it.
  F2 also adds `*/.local/share/uv/*`, `*/.pyenv/versions/*` and `*/.local/share/pipx/*` as static entries. **Open
  question for F2:** when the record is written and pruned (`bind`, `repair`, `unbind`, an `upgrade` that drops an
  engine directory). They are protected, as
  a `ToolCall` field next to `plugin_root` (`adapters/claude_code.py:141`, `:179`), so G-TOOL-01 covers them on both
  resolved forms of a path (`core/rules/files.py:69-83`) under every harness, not only where `_protect_engine` runs.
  An unreadable record blocks the call (`G-FAIL-05`); a missing one means no engine is bound yet.
- *Cost:* one small file read per call (the engines record), plus, on a call from a launcher that passes no version (one
  bound before F2), one read of that launcher's own bytes (Contract 2, until 1.0); no extra process and no network call
  (the 0032 budget, see Consequences).
- *Failure:* a guard call whose engine can't be resolved or started blocks (`G-FAIL-04`, as the launchers do today,
  `codex-hook.sh:25-27`); the prompt and stop hooks warn, as today (`codex-hook.sh:20-24`).

### Contract 2: version compatibility
- *Integration version:* a bound launcher's version (Claude Code, Codex and OpenCode alike), written into it by
  `sdlc bind` and passed to the adapter as an argument. F2 already writes it, before F3 checks it, so every launcher
  F2 or later writes carries a version; the deprecated plugin's `plugin.json` until 1.0; for projected
  skills and agents, the version already recorded per owner in install-state's `projections` ledger (ADR 0008).
- *Bound before F3:* one rule for everything whose version predates F3, launchers and projections alike. Through
  0.x it isn't a mismatch: the call is decided as usual and a deprecation warning names `sdlc repair`, which
  rewrites the files with their version. From 1.0 (F6) it counts as a minor mismatch.
  - *A launcher bound before F2* passes no version (`codex-hook.sh:13`). Those launchers are today's fixed templates,
    so it counts as pre-F3 only if its bytes hash to one of the released pre-F2 launcher templates, whose sha256
    values ship with the engine as a fixed list in its package. A launcher with no version whose bytes match no
    listed hash is a minor mismatch and fails closed (`G-VER-01`). That includes one the human edited (a hook file is
    the human's): an accepted exception to "keeps working through 0.x", whose procedure is `sdlc list-installed`
    (reported `modified`), then restoring or removing the edit and running `sdlc repair` (ADR 0008 keeps modified
    content).
  - *A launcher bound by F2*, before F3 ships, carries a version older than F3's release, and warns the same way.
  - *Projections* (skills, agents, guidance regions) recorded in the ledger with a version older than F3's release
    (a 0.7.x bind records `version: 0.7.x` per owner, `lib/sdlc_engine/projections.py:233`) warn the same way. They
    are compared where install-state is already read (the session-start card, `sdlc doctor`, `upgrade`, `repair`),
    never per guard call.
  - **Requirement:** a projection recorded by F3 or later whose minor version differs from the engine's must not pass
    silently. **Open question for F3:** where it fails closed (the session card, `sdlc doctor`, the approval phrase,
    or the guard calls), since projections aren't read per call.
- *Detected by:* the engine, at hook entry, by comparing the launcher's version argument with its own: one
  comparison, with no I/O beyond the call's budget (Contract 1's Cost). An F3-or-later launcher whose version is
  unreadable or corrupt counts as a minor mismatch and fails closed.
- *Equal:* nothing.
- *Patch differs:* the call is decided as usual and a warning is shown (stderr, or the session card and
  `systemMessage` under Claude Code):
  `zouj-ai-sdlc: the <integration> files are X.Y.Z and the engine is X.Y.W. Run \`sdlc upgrade\` in your terminal.`
- *Minor or major differs:* every guard call blocks, and an approval phrase is refused with no commit:
  `BLOCKED [G-VER-01] by <hook>: the <integration> files are 0.7.4 and the engine is 0.8.0, so the call is blocked.`
  `Procedure: in your own terminal, run \`sdlc upgrade\` (\`sdlc upgrade --user\` for the user-level hooks), or install`
  `zouj-ai-sdlc==0.7.4, so both are the same minor version. (details: \`sdlc why G-VER-01\`)`. The message states the
  reason and the procedure (CLAUDE.md rule 2).
  The id `G-VER-01` is **provisional**: it isn't registered today, and F3 registers it in `defaults/rules`.
- *Stop and idle hooks:* warn only, as every stop hook does today.
- *The human's terminal:* `sdlc approve`, `sdlc doctor` and every other command the human runs report a mismatch
  clearly and never block (decided 2026-12-26). The blocks apply to the agent's and the hooks' runtime.

### Contract 3: the CI audit's pin
- *Location:* one human-owned file on the base branch, proposed `.aiops/config/engine-pin`, already covered by
  `cli.HUMAN_OWNED_RE` (`.aiops/config/`), `defaults/protected-paths` and the scaffold CODEOWNERS.
- *Format:* one requirement line, `zouj-ai-sdlc==X.Y.Z --hash=sha256:<wheel hash>`, after a comment line naming
  the hash's source, so the pin pull request shows the version and where the hash came from.
- *Hash source:* an installed engine can't know its own wheel's hash (a wheel can't hold its own digest, and
  `RECORD` lists file hashes only). The release workflow publishes a hash list (proposed `SHA256SUMS`, the wheel's
  and the sdist's sha256) as an asset of the GitHub Release, from the same Trusted Publishing run that uploads to
  PyPI (`.github/workflows/release.yml`). `sdlc init` and `sdlc upgrade` read it in the human's terminal, a stated
  network call (https, bounded, never at hook time), and check the wheel's entry against the sha256 PyPI publishes
  for the same file; a disagreement is refused. **Open question for F4:** the two hosts and endpoints it reads (the
  GitHub Release asset and PyPI's metadata) and their bounds.
- *Without the list* (offline, or a release with no list): `init` and `upgrade` write the pin line with no
  `--hash`, say so, and print the step. `--require-hashes` then refuses the requirement, so the audit fails until the
  human completes the line.
- *Read:* by the workflow with `git show "$BASE_SHA:.aiops/config/engine-pin"`, never from the pull request's head.
- *Install:* into a fresh virtualenv with `pip install --no-deps --only-binary :all: --require-hashes -r <pin file>`
  (the pin read from `$BASE_SHA`, written to a temporary file), then
  `<venv>/bin/python -I -m sdlc_engine validate --all --ci --base "$BASE_SHA"` (the entry point's final name is
  F4's). Today `python -m sdlc_engine.cli` imports the module and exits 0 without running anything (no `__main__`),
  so F4 adds `sdlc_engine/__main__.py` or runs the virtualenv's `sdlc` console script, and the job fails unless the
  audit printed its result.
- *Failure:* a missing pin on a base that has `.aiops/`, an unreadable pin, or a failed install fails the audit job.
  A base with no `.aiops/` (the adoption pull request) uses the head's pin and says so in the job log: the same trust
  as today's `ZOUJ_SDLC_REF` in the pull request's own workflow.
- *Written by:* `sdlc init` (in place of `__ZOUJ_SDLC_REF__`, `cli.py:531-537`) and the human's `sdlc upgrade` in
  their terminal, from the hash list above.
- *Versioning:* the same file is what `sdlc doctor` compares the local engine with; the terminal reports a mismatch
  and never blocks the human's command.

### One lifecycle
One table for every route. A cell is a command, a human step, or "doesn't apply" with the reason. The Claude Code
column by `sdlc bind claude` is the target (F5); the marketplace plugin column is today's route, deprecated through
0.x and removed at 1.0.

| Step | Claude Code (`sdlc bind claude`, target, F5) | Claude Code marketplace plugin (deprecated, until 1.0) | PyPI package (`uv tool install`, `uvx`, `pip` in a virtualenv) | Codex CLI and OpenCode (`sdlc bind`) | CI audit |
|---|---|---|---|---|---|
| Build | the one package build (wheel, sdist) | the plugin tree generated from `resources/` by the same build, checked for drift | the one package build, published by the release workflow | the one package build; the launcher templates come from `resources/` | the one package build |
| Install | install the package; once, the human runs `sdlc bind claude --user` (proposed flag) in their terminal for the user-level hooks; per repo, `sdlc bind claude` writes the skills and agents; `--user` is refused while the plugin is enabled, so the guards never run twice | `/plugin marketplace add`, then `/plugin install` | `uv tool install zouj-ai-sdlc==X.Y.Z`, `pip install zouj-ai-sdlc==X.Y.Z` in a virtualenv; `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` runs from a cached environment (`~/.cache/uv/`), for commands, not for approving | install the package, then `sdlc bind codex` or `sdlc bind opencode`; Codex: review the hooks in `/hooks`; OpenCode: check its log | the workflow installs the pinned wheel into a fresh virtualenv (Contract 3) |
| Pin | the exact version installed; the launcher records interpreter, engine directory and version | the marketplace `ref` or `sha` in the user's settings | `==X.Y.Z` on every install command | the launcher, machine-local, git-ignored, records interpreter, engine directory and version | `.aiops/config/engine-pin` on the base branch, by hash |
| Upgrade | upgrade the package, then `sdlc upgrade` per repo, and the human's `sdlc upgrade --user` for the user-level hooks and launcher | `/plugin marketplace update`, `/plugin update`, then `sdlc upgrade` for the projected files | `uv tool upgrade` or `pip install` of the new pin; `uvx`: name the new pin | upgrade the package, then `sdlc upgrade`; Codex: `/hooks` review again; OpenCode: check its log | the human's `sdlc upgrade` rewrites the pin file, reviewed in a pull request |
| Repair | `sdlc repair` per repo; the human's `sdlc repair --user` for the user-level files | reinstall through `/plugin`, then `sdlc repair` for the projected files | reinstall the same pin; `uvx`: `uv cache clean`, then run again | `sdlc repair`; then the harness's own step, as on upgrade | doesn't apply: a fresh virtualenv per job |
| Remove | the human's `sdlc unbind claude` per repo and `sdlc unbind claude --user` for the user-level hooks (both refused to the agent), then uninstall the package | `/plugin uninstall` | `uv tool uninstall zouj-ai-sdlc`, or remove the virtualenv; `uvx`: `uv cache clean` | `sdlc unbind codex` or `sdlc unbind opencode` (the human's, for the hook files), then uninstall the package | delete the workflow and the pin file, in a reviewed pull request |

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
  Contract 1, the engine's real import directory and the interpreter's prefixes, and every engine recorded on the
  machine, added to the call's protected roots, so G-TOOL-01 covers them on both path forms wherever the engine is
  installed. Residual: interpreter writes
  (`python -c`), as for the plugin cache today; approval isolation keeps its wording.
- **The plugin's PyPI dependency:** impossible, by Claude Code's documentation (Context). The documented workaround,
  a hook that installs into `${CLAUDE_PLUGIN_DATA}`, is forbidden: no install and no network call at hook time.
- **The cold start:** kept. Measured 2026-12-26, `sdlc_engine.adapters.claude_code` imports in 21.9 ms from the
  checkout and 22.2 ms from a uv tool's site-packages, under the 25 ms budget (0032); resolution adds no process and
  no network call.
- **Version skew:** Contract 2. The engine detects it at hook entry; a patch difference warns, a minor or major one
  blocks (`G-VER-01`, provisional), everything bound before F3 (a listed launcher, older projections) only warns
  until 1.0, and the human's terminal only reports.
- **The CI audit's engine:** the same pinned installed package the human runs, read from the base branch (Contract 3),
  not a git ref.
- **Gemini CLI:** out of the target until it has an adapter, which then follows Contracts 1 and 2.
- **The two copies:** the package (`lib/sdlc_engine/resources/`) is the one source; the root copies are removed,
  moved or generated per file group (above).

### Guarantees per route
Each guarantee the intent's constraints name, per route of the lifecycle table. "Kept" means as strong as at v0.7.4;
a residual is named where one stays; "doesn't apply" gives the reason. The routes in the target column hold only once
their follow-up ships.

| Guarantee | Claude Code (`sdlc bind claude`, target, F5) | Claude Code marketplace plugin (deprecated, until 1.0) | PyPI package (the human's terminal `sdlc`) | Codex CLI and OpenCode (`sdlc bind`) | CI audit |
|---|---|---|---|---|---|
| Fail-closed launcher contract (exit 0 or 2) | kept: the launcher passes only 0 and 2, and any other status, no interpreter, or a signal blocks a guard call | kept, as today (the thin shell adapters and `engine.sh`) | doesn't apply: no hook runs it; the human's command reports its own errors | kept, as today | kept as fail closed: any failure to read the pin, install or audit fails the job |
| `python3 -I` | kept: the recorded absolute interpreter, run with `-I` | kept, with the `python3`-on-`PATH` fallback when `/usr/bin/python3` is missing, until 1.0 | doesn't apply to hooks; the console script of the interpreter the human installed, as today | kept, with the same fallback until F2 records an interpreter (deprecated in F2, removed at 1.0) | kept: `<venv>/bin/python -I` (Contract 3) |
| Always-on safety guards (every repo) | kept, with a condition: only through the user-level hooks in `~/.claude/settings.json`, never a project copy (F5); F2 and F5 must show it before this ADR is `Accepted` | kept, as today (the plugin's user-wide hooks) | doesn't apply: no tool call to guard | kept in bound repos, as today: their hooks exist only where `sdlc bind` wrote them; their listed residuals unchanged ([threat model](../architecture.md#threat-model)) | doesn't apply: no agent tool calls in the job |
| G-TOOL-01 (the engine the human runs to approve) | kept, with a residual: it protects every recorded engine's directory and the interpreter's prefixes (Contract 1, F2, F5), whichever harness the call comes from, in place of "the installed plugin"; interpreter writes (`python -c`) | kept, as today: the call's `plugin_root`, the plugin cache covered until 1.0 | kept only when the terminal `sdlc` is a bound engine, recorded on the machine and so protected by every call (Contract 1); a second, unbound install (`pip --user`, a `uvx` cache) is in no call's protected roots, as at v0.7.4, and F3's `sdlc doctor` and `sdlc approve` warn when the running engine isn't the recorded one; interpreter writes | kept, with Contract 1's `ToolCall` field (its own engine and every recorded one) in place of today's `PATH` join (F2); residuals: interpreter writes, and under Codex a launcher the agent re-points with its own `sdlc repair` (no marker; Contract 1 step 1, F2's open question) | doesn't apply: a fresh virtualenv, no agent edits |
| G-TOOL-04 (the toolchain, user-writable `PATH`) | kept: `~/.claude/settings.json` is already listed, and F5 adds the launcher's directory to `defaults/toolchain-paths` | kept, as today | kept, as today: `*/.local/bin/*` and user-writable `PATH` directories | kept, as today | doesn't apply: no agent writes |
| Human-only checks (G-GATE-06, G-GATE-07, G-GATE-08, G-ENV-02) | kept in every repo through the user-level hooks (ADR 0004), and extended (F5): the CLI refuses the user-level part of `bind`, `upgrade` and `repair` (`--user`) under the agent markers, and G-GATE-07 refuses `sdlc unbind claude` and the `--user` flag by text; residual: Codex sets no marker and runs no hook outside a bound repo, so a Codex agent can still run them there; the typed setup command renamed (proposed `/sdlc-setup <profile>`, F5), with the nested-session residual | kept, as today | kept: the CLI's refusal under the agent's markers, unchanged | kept, with their listed residuals: no approval marker under Codex, no approval route under OpenCode | doesn't apply: the audit is the check behind them |
| Approval isolation | kept, as `docs/architecture.md` states it ("Approval isolation") | kept, as today | kept: the human's terminal `sdlc approve`; a version mismatch is reported, never blocking | kept, as today, with their listed residuals | doesn't apply: it reads approvals, it makes none |
| The CI audit | kept: judges this route's approvals as any other's | kept | kept | kept | kept, with a residual: the pull request's own workflow can skip the base pin read until the audit is a required workflow; the adoption pull request uses the head's pin and says so |

### Security flags
The risks of the target model, each carried into the follow-up that implements it. Owners as decided by the human on
2026-12-26: the human, the org admin for the required workflow, maintainers for the supply chain and the
patch-contract release rule.

1. **An engine resolved from a user-writable location** (`site-packages`, `~/.local/share/uv/tools/`, `~/.venvs/`,
   `${CLAUDE_PLUGIN_DATA}`): anything running as the user can change what runs at the next approval. Mitigation:
   Contract 1's per-call protection of the engine directory and the interpreter's prefixes, the base interpreter's
   (`sys.base_prefix`) included (G-TOOL-01 on both path forms), refuses the agent's Edit/Write and shell writes there,
   and every call also protects every engine recorded on the machine (the user-level record, a toolchain path), with
   `*/.local/share/uv/*`, `*/.pyenv/versions/*` and `*/.local/share/pipx/*` added to `defaults/toolchain-paths`;
   today only
   `*/.claude/plugins/*` and `*/.local/bin/*` are listed (`defaults/toolchain-paths:16-17`), and the Claude adapter run
   from a package protects only `resources/`.
   Interpreter writes stay the residual they are for the plugin cache today. Owner: the human (F2).
2. **Shadowing through `PATH`, a project virtualenv, `PYTHONPATH` or the working tree.** Mitigation: `-I`, the
   recorded absolute interpreter, and Contract 1's refusal of an engine inside the project root. The remaining hole is
   today's `python3`-on-`PATH` fallback (`hooks/engine.sh:29`, `hooks/guard-bash.sh:12`, `codex-hook.sh:8`):
   user-writable `PATH` directories are already G-TOOL-04 paths, but the fallback is still a lookup. F2 deprecates
   it with a warning naming the step, and 1.0 removes it. Owner: the human (F2, F6).
3. **A pull request changes the CI pin.** Mitigation: read from `$BASE_SHA` only, human-owned, under CODEOWNERS,
   pinned by hash. The pull request's own workflow can still be edited to skip that read, the existing residual,
   closed by making the audit a required workflow. Owner: the human or the org admin (F4).
4. **The supply chain of the pinned package.** A compromised index or a typosquat would put another engine in the
   audit. Mitigation: `--require-hashes`, `--no-deps`, `--only-binary`, the exact name, and the release's Trusted
   Publishing (`.github/workflows/release.yml`). The pin's hash comes from the release's published hash list,
   checked against the sha256 PyPI publishes, not from whatever the index answers at upgrade time, and the pin pull
   request shows the version and the source (Contract 3). This repository keeps auditing itself with the base
   branch's checkout (`.github/workflows/ci.yml:59-73`). Owner: maintainers (F4).
5. **Version skew failing open.** An old integration running a new engine, or the reverse, could skip a rule or read
   a payload differently. Mitigation: minor and major differences block, and an F3-or-later integration with no
   readable version counts as minor; everything bound before F3 (a launcher whose bytes match a released pre-F2
   template hash, projections recorded with an older version) only warns, naming `sdlc repair`, until 1.0, and a
   versionless launcher that matches no listed hash blocks.
   A patch difference only warns, so patch releases must keep the integration-engine contract unchanged (the release
   rule under Consequences). Owner: the human; maintainers enforce the release rule (F3).
6. **The mismatch block as a denial of service.** With the Claude hooks bound at user level and the engine upgraded
   apart (`uv tool upgrade`, `pip`), a minor skew blocks every Read, Edit and Bash in every repo, since the safety
   guards are always on. Mitigation: the block's procedure names the terminal command (`sdlc bind claude --user`, or
   `sdlc upgrade --user`, which rebinds); the human's terminal `sdlc` only reports a mismatch and never blocks, so the
   fix is always reachable; `sdlc upgrade --user` rewrites every user-level launcher it records. Owner: the human,
   accepted with option (c) (F3, F5).
7. **Network or installs at hook time.** The only documented way for a plugin to get a PyPI package is a hook that
   installs into `${CLAUDE_PLUGIN_DATA}`: a download inside a guard call, unbounded in time, at the agent's moment.
   Mitigation: forbidden. Resolution adds no process and no network call (Contract 1). Owner: the human, through the
   plugin-role choice.
8. **Two engines on one machine during the migration** (the plugin's copy and a PyPI CLI; an old launcher and a new
   package): the human's terminal `sdlc approve` and the session's hooks could judge with different rules.
   Mitigation: Contract 2 covers an integration against its engine; `sdlc doctor` lists every engine it can find with
   its version; the deprecation notices name the step; the terminal reports and doesn't block. Protection is a
   separate matter: every call protects every engine recorded on the machine (Contract 1), so two bound engines
   (Claude Code's in a pip virtualenv or pipx, Codex's in a uv tool) protect each other under every harness; the
   residual is a second, unbound install the human approves with (a `pip --user` CLI, a `uvx` cache), unprotected as
   at v0.7.4; F3's `sdlc doctor` and `sdlc approve` warn when the
   running engine isn't the recorded one. Owner: the human (F3).
9. **Option (c) and the always-on guards.** Hooks in a project's `.claude/settings.json` run only in that repo, so
   secret reads, force-push and the toolchain guard would stop covering every other repo. Mitigation:
   `sdlc bind claude --user` writes the hooks once at **user level**, into `~/.claude/settings.json` (already a
   G-TOOL-04 path, `defaults/toolchain-paths:18`), as the plugin's hooks are user-wide today; the SDLC gates stay
   dormant without `.aiops/`, and the safety and human-only checks run in every repo (ADR 0004). Per repo,
   `bind claude` writes only the skill and agent projections, never a second copy of the hooks (a project-level copy
   would run every guard twice). The launcher the hooks run sits in a directory F5 adds to `defaults/toolchain-paths`.
   Writing, removing or re-pointing the user-level hooks or their launcher is **human-only** (an agent's
   `unbind claude` would turn the guards off everywhere, and its `bind` from an engine copy it wrote would record that
   engine). Two layers share it:
   - the user-level files are written only by a command that names them, `--user` (proposed): `sdlc bind claude
     --user`, `upgrade --user`, `repair --user`. The CLI refuses `--user` under `CLAUDECODE`,
     `CLAUDE_CODE_CHILD_SESSION` and `OPENCODE=1`, and does the per-repo part only, printing the human's command, as
     `cli._agent_blocked` does today;
   - G-GATE-07, which reads command text in every repo, refuses `sdlc unbind claude` (whole) and any `sdlc` command
     with `--user`. Without `--user`, `bind claude`, `upgrade` and `repair` write only the per-repo projections, so
     they stay the agent's, as today.

   `bind`'s location check (Contract 1) is not this protection. Residual: Codex sets no marker and runs no hook
   outside a bound repo, so a Codex agent there, or a script it writes, can run `unbind claude` or `--user`: the same
   class as "No approval marker under Codex", and Contract 1 step 1 names the same residual for a Codex launcher;
   under `team` the review is the control. **Migration:** `sdlc bind claude --user` is refused while the plugin is
   enabled, so the guards never run twice, and the plugin's hooks are what run them until then, so the order is
   `/plugin disable`, then `sdlc bind claude --user` in the human's terminal, then `sdlc doctor` showing the
   user-level hooks, then `/plugin uninstall`. Residual: between the first two steps no always-on guard runs; the
   human closes the session after `/plugin disable`. **Requirement for F5:** `sdlc doctor` and the session card
   report "no user-level hooks and no plugin" as an error. Owner: the human (F5).
10. **Option (c) and G-TOOL-01.** Today G-TOOL-01 protects "the installed plugin" by the call's `plugin_root`. With no
    plugin, it protects the bound engines instead: Contract 1's per-call protection of the resolved engine directory,
    the interpreter's prefixes and every recorded engine, on both path forms, under every harness. Until 1.0 the
    deprecated plugin's cache stays covered as today. Owner: maintainers (F2, F5).
11. **Option (c) and the typed setup route** (ADR 0003). `/zouj-ai-sdlc:setup <profile>` is matched by the plugin's
    prompt hook before `.aiops/` exists. Mitigation: the user-level prompt hook keeps matching the exact typed setup
    command as the whole prompt, renamed with the projected skills (proposed `/sdlc-setup <profile>`). That amends
    ADR 0003's command name, not its rules, and only when F5 is approved; until then `/zouj-ai-sdlc:setup` is the
    command. Where the user-level hooks aren't bound, the human's terminal `sdlc setup --profile` is the route, as ADR
    0003 already allows. Binding the user-level prompt hook that matches it is human-only (flag 9). The
    nested-session residual stays ("A command or phrase typed into a session the agent starts"). Owner: the human
    (F5).

## Consequences
- **Easier:**
  - one source, one build and one version to release; no byte-equality tests between two hand-kept copies;
  - one lifecycle to document and support: install the package, `sdlc bind`, `sdlc upgrade`, `sdlc repair`,
    `sdlc unbind`, whatever the harness;
  - a new harness adapter follows three written contracts instead of copying one harness's shape;
  - the CI audit runs the same artifact the human runs locally.
- **Harder:**
  - Claude Code users migrate: install the package, `/plugin disable`, `sdlc bind claude --user`, check with
    `sdlc doctor`, then `/plugin uninstall`, and `sdlc bind claude` per repo; the skills become
    `/sdlc-<id>` and the setup command gets a new name (F5);
  - the engine and a bound integration can now differ in version, so Contract 2 has to hold in every release;
  - the always-on guards under Claude Code depend on one user-level binding being present and current.
- **Risk:** a follow-up could weaken a guarantee by omission, for example the always-on guards when the plugin goes.
  The guarantees table and the security flags are what F2 to F6 copy into their specs; F2, F4 and F5 are specced at
  `medium` risk or higher, and this ADR stays `Proposed` until F2 and F5 show the guards and G-TOOL-01 holding.
- **Cold start:** measured 2026-12-26 with `scripts/cold-start.py --runs 15` under `/usr/bin/python3` 3.14.4:
  `sdlc_engine.adapters.claude_code` imports in 21.9 ms from the checkout and 22.2 ms from a uv tool's
  site-packages (0.7.3), and a bare interpreter starts in 13 ms. The 25 ms budget (0032) holds, as long as resolution
  adds no process and no network call (Contract 1's Cost).
- **The release rule for patch versions:** within a minor version, the hook names, the payload shape and the
  launcher's arguments stay unchanged, because a patch difference only warns (Contract 2). A change to any of them
  needs a minor release. Maintainers enforce it.
- **Unchanged:**
  - one engine and one set of rules (`core.decide`); the 911-decision guard corpus;
  - stdlib only, on Python 3.9 or later;
  - the gates, the state machine, the profiles, the approval routes and what the CI audit checks;
  - ADR 0008's ledger rules and ADR 0009's canonical rules (only the location of `canonical/` moves);
  - `make dev` in this repository, the one documented exception to "never the working tree's `lib/`" (gap 11);
    G-TOOL-01 already skips a plugin root equal to the project root (`core/rules/files.py:79`).

### Compatibility and deprecation, per route
Every existing install keeps working through the rest of 0.x. Each change ships first as a deprecation notice with its
migration step, and the old behavior may go only at 1.0 (F6).

| Route today | Through 0.x | Migration step | Deprecation notice, and where it shows | Ships with | May go |
|---|---|---|---|---|---|
| The Claude Code marketplace plugin | keeps working | install the package; `/plugin disable`; in your own terminal `sdlc bind claude --user` (refused while the plugin is enabled, so the guards never run twice); `sdlc doctor` shows the user-level hooks; `/plugin uninstall`; then `sdlc bind claude` per repo. Between the disable and the bind no always-on guard runs: close the session after `/plugin disable` | `sdlc doctor`, the session card, the release notes | F5 | at 1.0 (F6) |
| PyPI 0.7.x | keeps working; old commands unchanged | `sdlc upgrade` writes the pin file and refreshes the projections | `sdlc doctor`, the release notes | F4 | the old behavior, at 1.0 (F6) |
| Repos bound for Codex or OpenCode | keep working; an old launcher keeps running | `sdlc repair` (or `sdlc upgrade`) rewrites the launcher (machine-local, git-ignored, so once per clone) with the recorded interpreter, engine directory and version; then Codex's `/hooks` review, OpenCode's log check, as today. A pre-F2 launcher the human edited is the exception: it blocks once F3 ships, until the edit is restored or removed and `sdlc repair` runs | `sdlc doctor`, a warning from the old launcher's calls, the release notes | F2, F3 | old launchers without a recorded engine, at 1.0 (F6) |
| The CI audit's `ZOUJ_SDLC_REF` | keeps working when no pin file exists | `sdlc upgrade` writes `.aiops/config/engine-pin`; the human commits the scaffold's new workflow in a reviewed pull request | the job log, `sdlc doctor`, the release notes | F4 | at 1.0 (F6) |
| The `python3`-on-`PATH` fallback | keeps working on a machine with no `/usr/bin/python3` | `sdlc bind` or `sdlc repair` records an interpreter in the machine-local, git-ignored launcher | a warning naming the step, from the hooks and `sdlc doctor`; the release notes | F2 | at 1.0 (F6) |

Metrics to watch per follow-up: the cold-start measurement (`scripts/cold-start.py`, < 25 ms), the guard corpus (911
decisions, unchanged), and the `G-VER-01` and `G-FAIL-04` counts in the audit log after each release.

## Gaps
The gaps between today (v0.7.4) and the target, each tied to the evidence in intent 0050's Problem and to the
follow-up that closes it, or stated as accepted. `docs/roadmap.md` lists the same follow-ups with the same numbers.

1. Each harness resolves the engine its own way, and a uv or virtualenv install doesn't count for the launchers.
   Problem: "Where each harness's engine comes from" (`hooks/engine.sh:8`, `:29-30`; `hooks/guard-bash.sh:11-14`;
   `codex-hook.sh:7-14`). Closed by F2 (Contract 1); F6 removes the old launchers without a recorded engine.
2. Two hand-kept asset copies, `lib/sdlc_engine/resources/` and the repository root. Problem: "Two ways to find
   resources" (`tests/test_packaging.py`, `Makefile:32-33`). Closed by F1.
3. Two resource lookups, `CLAUDE_PLUGIN_ROOT` first, then the package. Problem: "Two ways to find resources"
   (`machine.py:26-28`, `asset_resources.py:4`, `:11-24`, `adapters/claude_code.py:32-34`). Closed by F1; F6 removes
   the compatibility lookup the deprecated plugin keeps.
4. No version check between an integration and its engine. Problem: "Versions kept in step by hand and by tests".
   Closed by F3 (Contract 2, `G-VER-01`).
5. The version is kept in three files. Problem: "Versions kept in step by hand and by tests"
   (`scripts/release.py:21`, `:70`; `cli.py:544-545`). Closed by F1.
6. The engine's protection differs per route: a `PATH` join under Codex and OpenCode, the plugin path under Claude
   Code, only `resources/` when the Claude adapter runs from a package. Problem: "Protection of the engine differs per
   route" (`adapters/codex.py:298-309`; `core/rules/files.py:69-83`; `defaults/toolchain-paths:16-18`). Closed by F2.
7. The CI audit runs a git ref, not the package the human runs. Problem: "Versions kept in step by hand and by tests"
   (`aiops-gates.yml:21`, `:31`; `cli.py:531-537`). Closed by F4 (Contract 3); F6 removes `ZOUJ_SDLC_REF`.
8. Skills appear twice with the plugin and `sdlc bind claude` (`/zouj-ai-sdlc:<id>` and `/sdlc-<id>`). Problem:
   "Different lifecycle commands per route". F5 makes `sdlc bind claude` the Claude route; closed at F6, when the
   plugin goes.
9. Lifecycle commands differ per route: Claude Code's go through the marketplace (`/plugin`). Problem: "Different
   lifecycle commands per route". F5 moves them to `sdlc bind`, `upgrade`, `repair` and `unbind`. Accepted: where
   only the harness can do the step (Codex's `/hooks` review, OpenCode's log check).
10. Gemini CLI runs no engine. Problem: "Where each harness's engine comes from" (guidance and skills only).
    Accepted: until Gemini CLI has an adapter, which then follows Contracts 1 and 2.
11. The maintainer route, `make dev`, runs the engine inside the project. The intent's Problem doesn't list it; the
    evidence is the spec's decided open question on the maintainer route (`make dev`, `claude --plugin-dir .`) and the
    `Makefile`'s `dev` target. Accepted: the one documented exception to "never the working tree's `lib/`"; F5 says
    how `make dev` names the engine once `claude --plugin-dir .` loads no plugin tree.
12. Claude Code's always-on guards and the typed setup command come from the plugin's user-wide hooks. The intent's
    Problem doesn't list it; the evidence is the spec's security flags "Option (c) and the always-on guards" and
    "Option (c) and the typed setup route", ADR 0004 (the human-only checks in every repo) and ADR 0003 (the typed
    setup command). Closed by F5: the user-level binding in `~/.claude/settings.json` and the renamed setup command
    (ADR 0003 superseded in part).

### Follow-up intents
In order. None is a Draft intent yet; each gets its own intent, spec and plan.
- **F1 One source for the engine's assets and version** (gaps 2, 3, 5): `lib/sdlc_engine/resources/` and
  `pyproject.toml` the only hand-edited sources; the root copies removed, moved or generated per file group (root
  `templates/` generated for the plugin's skills until 1.0); the `CLAUDE_PLUGIN_ROOT` asset lookup ended; both
  `plugin.json` files generated.
- **F2 One engine resolution contract** (gaps 1, 6): Contract 1 for every launcher and hook, with the version
  argument written from the start; the refusals (an engine in a project root or a world-writable directory; an
  inline `ZOUJ_SDLC_LIB=`); the per-call protection as a `ToolCall` field (the interpreter's prefixes and every
  recorded engine, the user-level engines record); the `toolchain-paths` entries (the record, uv, pyenv, pipx); the
  `PATH`-fallback deprecation. Open questions: how re-pointing a launcher stays human-only under Codex (no marker),
  and when the engines record is written and pruned. Specced at `medium` risk or higher.
- **F3 Version compatibility check** (gap 4): Contract 2, the recorded integration versions, the shipped list of
  pre-F2 launcher hashes and the warning for everything whose version predates F3, `G-VER-01` registered,
  `sdlc doctor` listing every engine, and `sdlc doctor` and `sdlc approve` warning when the running engine isn't a
  recorded one. Open question: where a minor mismatch of an F3-or-later projection fails closed.
- **F4 The CI audit from the pinned package** (gap 7): Contract 3, the release's hash list, the scaffold workflows on
  GitHub and GitLab, `sdlc_engine/__main__.py` or the console script, `init` and `upgrade` writing the pin, the
  `ZOUJ_SDLC_REF` deprecation. Open question: the hosts and endpoints the hash check reads. Specced at `medium` risk
  or higher.
- **F5 `sdlc bind claude` as the Claude Code integration** (gaps 8, 9, 12): the user-level hooks and their launcher,
  human-only to write, remove or re-point (`--user`, the CLI's refusal under the agent markers, G-GATE-07 on
  `unbind claude` and `--user`), the setup command's new name, the projection of the hand-kept Claude skills
  (`setup`, `using-zouj-ai-sdlc`, `configure`), the `make dev` route, the plugin's deprecation notice, the migration
  order (`/plugin disable`, `sdlc bind claude --user`, `sdlc doctor`, `/plugin uninstall`) and `sdlc doctor`'s error
  for "no user-level hooks and no plugin"; it moves this ADR to `Accepted`. Specced at `medium` risk or higher.
- **F6 Remove the deprecated routes (1.0)** (gaps 1, 3, 7, 8): the marketplace plugin and its generated tree, the
  `ZOUJ_SDLC_REF` workflows, the old launchers, the `python3`-on-`PATH` fallback and the compatibility lookups, after
  their notices have shipped through 0.x.
