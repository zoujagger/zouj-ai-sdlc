---
id: 0050
title: Unified Distribution Model
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-26T19:06:35Z
approved-via: prompt
approved-sha256: 0086267e2cb1d7a7ba3e9c8c926c246b2283a837356a9edd567f49d7b7ca5a5b
---

# Spec: Unified Distribution Model

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
This intent writes down one distribution and lifecycle model for the engine, the same for every harness, and the
list of follow-up intents that will get the code there; it changes no code. A new ADR (`docs/adr/0010-…`) says how the
engine is built, installed, pinned, upgraded, repaired and removed, what a harness integration owns and what the engine
owns, how each integration finds the engine at run time, and whether each route keeps the current security guarantees.
It records the human's decisions on the intent's open questions and the chosen future role of the Claude Code plugin.
`docs/architecture.md`, `docs/install.md` and `docs/roadmap.md` then describe that target, and the roadmap lists the
follow-up intents in order. This serves the intent's five desired outcomes: the reference model, the split of
responsibilities, the plugin's role, the compatibility path, and the updated docs with their follow-ups.

## Requirements
- **R-1 The ADR.** A new `docs/adr/0010-<slug>.md` in the format of ADRs 0001 to 0009 (status, context, decision,
  consequences) holds the target model. It is written for every harness alike: Claude Code, Codex CLI and OpenCode are
  each named with their entry point, their resolution of the engine and their declared enforcement capability (0031),
  and none of them is the reference the others are described against.
- **R-2 One lifecycle.** The ADR has one table, a row per lifecycle step (build, install, pin, upgrade, repair,
  remove) and a column per route (the Claude Code plugin, the PyPI package through `uv tool install`, `uvx` or `pip`,
  the Codex and OpenCode files written by `sdlc bind`, the CI audit). Each cell names the command or the human step,
  or says the step doesn't apply and why.
- **R-3 Responsibilities.** The ADR assigns each of these to one owner, the engine package or the harness
  integration: the rules (`core.decide`), the guards, the state machine, the CLI, the runtime assets (`defaults/`,
  `schemas/`, `templates/`, `canonical/`), the hook and launcher files, the projected skills and agents, the version,
  and the engine's resolution. One engine and one set of rules, however it is distributed (the intent's constraint).
- **R-4 Resolution and trust** (decided by the human 2026-12-26). Every integration resolves the engine by one
  documented order with no unsafe fallback: never the working tree's `lib/`, never `PYTHONPATH`, the current
  directory or a project virtualenv. The engine runs with isolated Python (`python3 -I`). The resolved engine's path is
  protected at run time, per call, as the Codex adapter does today (`adapters/codex.py`, `_protect_engine`, which puts
  the engine's import directory on `PATH` for the call, so G-TOOL-04's user-writable `PATH` rule covers it), so
  G-TOOL-01 and G-TOOL-04 cover it wherever it is installed
  (`site-packages`, `~/.local`, a uv tool directory, the plugin cache). Approval isolation stays as
  `docs/architecture.md` states it. The ADR names, per route, which of these guarantees hold and any residual: the
  fail-closed launcher contract (exit 0 or 2 only), `python3 -I`, the always-on safety guards, G-TOOL-01, G-TOOL-04,
  the human-only checks, approval isolation and the CI audit.
- **R-5 Version mismatch** (decided by the human 2026-12-26). When an integration (the plugin's hooks, a bound
  launcher, projected skills) and the engine it resolves differ in version: a patch difference warns and suggests
  `sdlc upgrade`; a minor or major difference fails closed (blocks) until they are aligned. The ADR says which side
  detects it, where the integration's version is recorded, and that each block message states the reason and the
  procedure (CLAUDE.md rule 2).
- **R-6 One source of runtime assets** (decided by the human 2026-12-26). The canonical source of the runtime assets
  is the Python package, `lib/sdlc_engine/resources/`. No copy is kept by hand: the repository-root copy (today kept
  byte-equal by `tests/test_packaging.py` and `make canonical`) is removed or generated at build time, and the ADR says
  which, file group by file group. The resource lookup that reads `CLAUDE_PLUGIN_ROOT` first
  (`machine.PLUGIN_ROOT`, `asset_resources`) gets a stated end state.
- **R-7 The CI audit's engine** (decided by the human 2026-12-26). The CI audit runs the same pinned installed package
  as local runs, not the repository fetched at a git ref (`ZOUJ_SDLC_REF`). The pin is read from the base branch, so a
  pull request can't choose the engine that judges it.
- **R-8 Gemini CLI** (decided by the human 2026-12-26). Out of the target model until it has its own adapter. The ADR
  states that a Gemini adapter, when added, follows the same contract (resolution, trust, version checks, lifecycle).
  Today's guidance and skills projection (`sdlc bind gemini`) is named as it is, unchanged.
- **R-9 The Claude Code plugin's role.** The spec compares three options, and the human picks one before this spec's
  approval: (a) a thin plugin of hooks and skills that resolves a separately installed package; (b) the plugin as a
  self-contained bundle generated from the one package build; (c) the plugin replaced by `sdlc bind claude`
  projections. The ADR records the chosen option, the rejected ones and why each was rejected.
- **R-10 Facts the comparison rests on** (Claude Code documentation, plugins-reference, plugins/loading.md and
  plugins/dependencies.md, read 2026-12-26). A plugin can't declare or install a PyPI package: `dependencies` names
  other plugins only, and there is no install or update event. The documented workaround is a hook that installs into
  `${CLAUDE_PLUGIN_DATA}` (`~/.claude/plugins/data/<id>/`, kept across updates). The cached copy lives at
  `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/`, and only the plugin directory is copied. The plugin's
  `bin/` is on the Bash tool's PATH. Hook commands get `CLAUDE_PLUGIN_ROOT`, `CLAUDE_PLUGIN_DATA` and
  `CLAUDE_PROJECT_DIR`. Marketplace sources pin by `ref` or `sha`. The ADR cites these with their date.
- **R-11 Compatibility** (decided by the human 2026-12-26). Existing installs (the marketplace plugin, PyPI 0.7.x,
  repos bound for Codex or OpenCode) keep working through the rest of 0.x. The ADR names, per route, the
  `sdlc upgrade` or `sdlc repair` migration and the deprecation notice that ship before any change, and in which
  release the old behavior may go.
- **R-12 The docs.** `docs/architecture.md` describes the target model and links the ADR (where it describes today's
  routes, it says which follow-up changes them). `docs/install.md` describes the install, pin, upgrade and removal of
  each route in the target model, and keeps today's instructions valid until the follow-ups land. `docs/roadmap.md`
  lists the follow-up intents, each with a title, a scope, an order and the ADR gap it closes; none is created as a
  Draft intent in `.aiops/`.
- **R-13 Gaps.** The ADR ends with a numbered list of the gaps between today (v0.7.4) and the target, each tied to the
  evidence in the intent's Problem. Every follow-up intent in the roadmap names at least one gap, and every gap is
  named by a follow-up intent or stated as accepted.
- **R-14 Design only.** No change to code, hooks, launchers, the engine, packaging, the scaffold, the marketplace
  manifest or the release workflow. The diff touches only `docs/adr/0010-*.md`, the three docs and `.aiops/0050-*/`.
- Non-functional:
  - Performance: the Claude hook cold-start budget (< 25 ms, 0032) holds in the target. Measured 2026-12-26 with
    `scripts/cold-start.py --runs 15` under `/usr/bin/python3` 3.14.4: `sdlc_engine.adapters.claude_code` imports in
    21.9 ms from the checkout and 22.2 ms from the uv tool's site-packages (0.7.3), and a bare interpreter starts in
    13 ms. The import costs the same; the ADR requires that the resolution step adds no process and no network call.
  - Reliability: every route keeps the fail-closed contract; a resolution that fails blocks (`G-FAIL-04`/`G-FAIL-05`),
    never allows.
  - Compatibility: the engine stays stdlib-only on Python 3.9 or later; the 911-decision guard corpus is unchanged.
  - Documentation: plain English in the docs' style; `make check` stays green, `tests/test_docs.py` included.

## Acceptance criteria
- **AC-1**: Given the merged change, when a reader opens `docs/adr/0010-*.md`, then it describes one lifecycle (build,
  install, pin, upgrade, repair, remove) and one run-time resolution of the engine for Claude Code, Codex CLI and
  OpenCode alike, assigns each responsibility to the engine or to the integration, and states for each route whether
  fail closed, the protected engine and toolchain, and approval isolation are kept.
- **AC-2**: Given the intent's seven open questions and the human's decisions of 2026-12-26, when a reviewer reads the
  ADR, then it answers each question (trust, the plugin's PyPI dependency, the cold start, version mismatch, the CI
  audit's engine, Gemini CLI, the two copies) as decided, and records the chosen role of the Claude Code plugin with the
  rejected options and why.
- **AC-3**: Given a user of the marketplace plugin, of PyPI 0.7.x, or of a repo bound for Codex or OpenCode, when they
  read the ADR and `docs/install.md`, then they find that their install keeps working through 0.x, and which
  `sdlc upgrade` or `sdlc repair` step and deprecation notice come before any change to it.
- **AC-4**: Given the updated `docs/roadmap.md`, when a maintainer reads its follow-up intents, then each has a title, a
  scope and an order and names a gap from the ADR, and every gap in the ADR is either named by a follow-up or stated as
  accepted.
- **AC-5**: Given the change's diff, when a reviewer runs `make check` and lists the changed files, then the checks pass
  (`tests/test_docs.py` included) and only the new ADR, `docs/architecture.md`, `docs/install.md`, `docs/roadmap.md`
  and `.aiops/0050-unified-distribution-model/` have changed.

## Data model
None (no changes)

## API contracts
No contract ships in this intent (R-14). The ADR records three **target contracts** that the follow-up intents
implement; each is written here so the ADR can copy it, and each follow-up's own spec fixes the final names.

**1. Engine resolution, followed by every integration** (Claude Code hooks, the Codex and OpenCode launchers, the CI
audit, and a future Gemini adapter, R-8). [AC-1] [AC-2]
- *Input:* the integration's recorded engine location, nothing from the project or the agent's environment.
- *Order* (first hit wins; no further fallback):
  1. The location the integration was installed with: for every bound launcher, Claude Code's included (option (c),
     decided), the absolute interpreter and the directory holding `sdlc_engine/`, written into the launcher by
     `sdlc bind`/`repair` from the engine that runs them (`sys.executable`, the module's real directory). The
     deprecated marketplace plugin keeps `$CLAUDE_PLUGIN_ROOT/lib` until it is removed at 1.0 (R-11). This is what
     makes a `uv tool install` or a virtualenv count: today `/usr/bin/python3 -I` can't see either
     (`docs/install.md:15-17`).
  2. `$ZOUJ_SDLC_LIB`, the human's explicit override (kept through 0.x, as today).
  3. The package installed for `/usr/bin/python3` (today's default, `codex-hook.sh:13`).
- *Never:* the project's working tree `lib/`, `PYTHONPATH`, the current directory, the user site, a virtualenv inside
  the project, or the first `python3` on `PATH` (today's fallback, `hooks/engine.sh:29`, `codex-hook.sh:8`; it goes
  only through R-11's deprecation, see the flags).
- *Run:* the resolved interpreter with `-I`. A resolved engine directory inside the project root is refused
  (`G-FAIL-05`), except the documented maintainer route: `make dev` in this repository, where the engine is the
  checkout's own `lib/`, is the one stated exception (decided); the follow-up (F5) says how `make dev` names it once
  `claude --plugin-dir .` no longer loads a plugin tree.
- *Protection:* the engine adds its own real import directory and its interpreter's real prefix (`sys.prefix`, for a
  uv tool or a virtualenv) to the call's protected roots, as a `ToolCall` field next to `plugin_root`
  (`adapters/claude_code.py:145`, `:183`), so G-TOOL-01 covers them on both resolved forms of a path
  (`core/rules/files.py:69-102`) under every harness, not only where `_protect_engine` runs.
- *Cost:* at most one small file read; no extra process, no network call (the 0032 budget, measured in the
  Requirements' non-functional notes).
- *Failure:* a guard call whose engine can't be resolved or started blocks (`G-FAIL-04`, as the launchers do today,
  `codex-hook.sh:25-27`); the prompt and stop hooks warn, as today (`codex-hook.sh:20-24`).

**2. Version compatibility** (R-5). [AC-2] [AC-3]
- *Integration version:* a bound launcher's version (Claude Code, Codex, OpenCode alike), written into it by
  `sdlc bind` and passed to the adapter as an argument; the deprecated plugin's `plugin.json` until 1.0; projected
  skills and agents through the version already recorded per owner in install-state's `projections` ledger (ADR 0008).
- *Detected by:* the engine, at hook entry, by comparing that string with its own version (one comparison, no I/O
  beyond what the hook already reads). An integration that can't state its version counts as a minor mismatch.
- *Equal:* nothing. *Patch differs:* the call is decided as usual and a warning is shown (stderr, or the session card
  and `systemMessage` under Claude Code):
  `zouj-ai-sdlc: the <integration> files are X.Y.Z and the engine is X.Y.W. Run \`sdlc upgrade\` in your terminal.`
- *Minor or major differs:* every guard call blocks, and an approval phrase is refused with no commit:
  `BLOCKED [G-VER-01] by <hook>: the <integration> files are 0.7.4 and the engine is 0.8.0, so the call is blocked.`
  `Procedure: in your own terminal, run \`sdlc upgrade\` (or install zouj-ai-sdlc==0.7.4) so both are the same minor`
  `version. (details: \`sdlc why G-VER-01\`)`. The id `G-VER-01` is provisional; the follow-up registers it in
  `defaults/rules`.
- *Stop and idle hooks:* warn only, as every stop hook does today.

**3. The CI audit's pin** (R-7). [AC-2] [AC-3]
- *Location:* one human-owned file on the base branch, proposed `.aiops/config/engine-pin`, already covered by
  `cli.HUMAN_OWNED_RE` (`cli.py`, `.aiops/config/`), `defaults/protected-paths` and the scaffold CODEOWNERS.
- *Format:* one requirement line, `zouj-ai-sdlc==X.Y.Z --hash=sha256:<wheel hash>`.
- *Read:* by the workflow with `git show "$BASE_SHA:.aiops/config/engine-pin"`, never from the pull request's head.
- *Install:* into a fresh virtualenv with `pip install --no-deps --only-binary :all: --require-hashes`; then
  `<venv>/bin/python -I -m sdlc_engine.cli validate --all --ci --base "$BASE_SHA"` (the entry point's final name is
  the follow-up's).
- *Failure:* a missing pin on a base that has `.aiops/`, an unreadable pin, or a failed install fails the audit job.
  A base with no `.aiops/` (the adoption pull request) uses the head's pin and says so in the job log: the same trust
  as today's `ZOUJ_SDLC_REF` in the pull request's own workflow.
- *Written by:* `sdlc init` (in place of `__ZOUJ_SDLC_REF__`, `cli.py:531-536`) and the human's `sdlc upgrade` in
  their terminal.
- *Versioning:* the same file is what `sdlc doctor` compares the local engine with; the terminal CLI reports a
  mismatch and never blocks the human's command (decided).

## Security & data-leak flags
This intent ships documents only. The flags below are the risks of the target model that the ADR must state and each
follow-up must carry into its own spec. No new data flow is introduced: the engine still sends nothing anywhere, the
CI pin only downloads a public package, and the version messages name versions and `~`-shortened paths, never file
contents. The audit log (0048) records only the new rule id.

- ⚠️ **Engine resolved from a user-writable location** (`site-packages`, `~/.local/share/uv/tools/`, `~/.venvs/`,
  `${CLAUDE_PLUGIN_DATA}`): anything running as the user can change what runs at the next approval. → Contract 1's
  per-call protection of the engine directory and interpreter prefix (G-TOOL-01 on both path forms) refuses the
  agent's Edit/Write and shell writes there; today only `*/.claude/plugins/*` and `*/.local/bin/*` are listed
  (`defaults/toolchain-paths:16-17`), and the Claude adapter protects only `resources/` when it runs from a package
  (`adapters/claude_code.py:34-36`). Interpreter writes (`python -c`) stay the residual they are for the plugin cache
  today; approval isolation keeps its current wording (`docs/architecture.md`, "Approval isolation"). (the human,
  accepted as decided 2026-12-26)
- ⚠️ **Shadowing: `PATH`, a project virtualenv, `PYTHONPATH`, the working tree.** A planted `python3` earlier on
  `PATH`, or an engine inside the project, would decide its own calls. → `-I`, the recorded absolute interpreter, and
  Contract 1's refusal of an engine inside the project root. The remaining hole is today's `python3`-on-`PATH`
  fallback when `/usr/bin/python3` is missing (`hooks/engine.sh:29`, `hooks/guard-bash.sh:12`, `codex-hook.sh:8`):
  user-writable `PATH` directories are already G-TOOL-04 paths, so the agent can't plant one, but the fallback
  remains a lookup. Removing it breaks a machine with no `/usr/bin/python3` until `sdlc bind`/`repair` records an
  interpreter, so F2 deprecates it (a warning naming the step) and 1.0 removes it. (the human, decided 2026-12-26)
- ⚠️ **A pull request changes the CI pin.** → Read from `$BASE_SHA` only, human-owned and under CODEOWNERS, pinned
  by hash. The pull request's own workflow can still be edited to skip that read: the existing residual, closed by
  making the audit a required workflow (`docs/architecture.md`, threat model, "A PR rewrites the workflow"). (the
  human or the org admin)
- ⚠️ **Supply chain of the pinned package.** A compromised index or a typosquat would put another engine in the audit.
  → `--require-hashes`, `--no-deps`, `--only-binary`, the exact name, and the release's Trusted Publishing
  (`.github/workflows/release.yml`). This repo keeps auditing itself with the base branch's checkout
  (`.github/workflows/ci.yml:59-73`), the engine's own source. (maintainers)
- ⚠️ **Version skew failing open.** An old integration running a new engine, or the reverse, could skip a rule or
  read a payload differently. → Minor and major differences block; an integration with no readable version counts as
  minor. A patch difference only warns, by the human's decision, so patch releases must keep the integration-engine
  contract unchanged (hook names, payload shape, launcher arguments): the release rule the ADR states. (the human,
  decided 2026-12-26; maintainers enforce the release rule)
- ⚠️ **The mismatch block as a denial of service.** Under option (c), the Claude hooks are bound at user level (next
  flags) and the engine is upgraded apart (`uv tool upgrade`, `pip`): a minor skew then blocks every Read, Edit and
  Bash in every repo, since the safety guards are always on. → The block's procedure names the terminal command
  (`sdlc bind claude`, or `sdlc upgrade`, which rebinds); the human's terminal `sdlc` only reports a mismatch and
  never blocks (decided), so the fix is always reachable; `sdlc upgrade` rewrites every bound launcher it records.
  (the human, accepted with option (c), 2026-12-26)
- ⚠️ **Network or installs at hook time.** The only documented way for a plugin to get a PyPI package is a hook that
  installs into `${CLAUDE_PLUGIN_DATA}` (R-10): a download inside a guard call, unbounded in time and fetched from the
  network at the agent's moment. → The ADR forbids it: resolution adds no process and no network call. This rules out
  that workaround (it only arose under option (a), rejected). (the human, through the plugin-role choice)
- ⚠️ **Two engines on one machine during the migration** (the plugin's copy and a PyPI CLI; an old launcher and a
  new package). The human's terminal `sdlc approve` and the session's hooks could then judge with different rules. →
  Contract 2 covers integration against engine; `sdlc doctor` lists every engine it can find with its version; the
  deprecation notices name the step. The human's terminal CLI reports a mismatch clearly and doesn't block; R-5's
  blocks apply to the agent's and the hooks' runtime. (the human, decided 2026-12-26)
- ⚠️ **Option (c) and the always-on guards.** Hooks in a project's `.claude/settings.json` run only in that repo,
  so secret reads, force-push and the toolchain guard would stop covering every other repo, a weakening the intent's
  constraints forbid. → `sdlc bind claude` writes the hooks once at **user level**, into `~/.claude/settings.json`
  (already a G-TOOL-04 path, `defaults/toolchain-paths:18`), as the plugin's hooks are user-wide today; the SDLC gates
  stay dormant without `.aiops/` and the safety and human-only checks run in every repo (ADR 0004), unchanged. Per
  repo, `bind claude` writes only the skill and agent projections, never a second copy of the hooks (a project-level
  copy would run every guard twice). The launcher the hooks run sits in a directory the follow-up adds to
  `defaults/toolchain-paths`, so G-TOOL-04 refuses the agent's writes there. (the human, decided 2026-12-26; F5)
- ⚠️ **Option (c) and G-TOOL-01.** Today G-TOOL-01 protects "the installed plugin" by the call's `plugin_root`. With
  no plugin, it protects the bound engine instead: Contract 1's per-call protection of the resolved engine directory
  and interpreter prefix, on both path forms, under every harness. Until 1.0 the deprecated plugin's cache stays
  covered as today. (maintainers; F2, F5)
- ⚠️ **Option (c) and the typed setup route** (ADR 0003). `/zouj-ai-sdlc:setup <profile>` is matched by the plugin's
  prompt hook before `.aiops/` exists. → The user-level prompt hook keeps matching the exact typed setup command as
  the whole prompt, renamed with the projected skills (proposed `/sdlc-setup <profile>`; an amendment to ADR 0003's
  command name, not its rules); where the user-level hooks aren't bound, the human's terminal `sdlc setup --profile`
  is the route, as ADR 0003 already allows. The same nested-session residual applies ("A command or phrase typed into
  a session the agent starts"). (the human, decided 2026-12-26; F5)

**Risk: `low`.** The change is documents only (R-14, AC-5): no hook, engine, packaging or workflow changes, and the
guard corpus is untouched. The security weight sits in the follow-ups: F2 (resolution), F4 (the CI pin) and F5 (the
Claude binding, which moves the always-on guards and the setup route) change what runs at approval time and what the
audit trusts, and should each be specced at `medium` or higher.

## Architecture
```mermaid
flowchart LR
    SRC["lib/sdlc_engine/ + resources/<br/>one source, one version"] --> BUILD["one package build<br/>wheel · sdist"]
    BUILD --> PYPI["PyPI package<br/>uv tool · pip · CI pin"]
    PYPI --> LAUNCH["sdlc bind launchers<br/>Claude Code · Codex · OpenCode"]
    PYPI --> CI["CI audit<br/>pin read from base"]
    LAUNCH & CI --> RES["resolve the engine<br/>-I · no shadowing · protect · version check"]
    RES --> CORE["core.decide · sdlc validate --ci"]
```

### Today (v0.7.4), as the ADR's context
- **Claude Code** runs the plugin's tree: `bin/sdlc:2` re-execs `python3 -I` and `bin/sdlc:7` puts the sibling `lib/`
  first; `hooks/engine.sh:8` takes `CLAUDE_PLUGIN_ROOT` (else the hook's parent), `:29-30` runs `/usr/bin/python3`
  (else `python3`) `-I "$plugin/bin/sdlc"`; the five guards insert `"$plugin/lib"` themselves
  (`hooks/guard-bash.sh:11-14`).
- **Assets** are found two ways: `machine.py:23-29` sets `PLUGIN_ROOT` from `CLAUDE_PLUGIN_ROOT`, else the checkout
  when `defaults/` exists, else the package's `resources/`, and reads lists from it (`machine.py:102`);
  `asset_resources.py:11-24` tries `plugin_root` first and falls back to `importlib.resources`, a lookup its docstring
  calls legacy (`asset_resources.py:4`). The Claude adapter has its own copy of the rule (`adapters/claude_code.py:34-36`).
- **Two asset copies**, `lib/sdlc_engine/resources/{bin,canonical,defaults,hooks,schemas,skills,templates}` and the
  repository root, kept byte-equal by `tests/test_packaging.py:61-77` and `:173-179` (canonical) and `:226-235`
  (the guidance and rules), and by `make canonical` (`Makefile:32-33`).
- **Codex and OpenCode** launchers run `$ZOUJ_SDLC_LIB` or `-m sdlc_engine.adapters.<harness>` under `-I`
  (`resources/templates/bindings/codex-hook.sh:7-14`, `opencode-hook.sh:7-14`), and `adapters/codex.py:340-350`
  (`_protect_engine`, called at `:602`, `:633`, and by `opencode.py:378`) puts the engine's directory on `PATH`.
- **Versions**: `pyproject.toml` and both `plugin.json` copies (`scripts/release.py:21`, checked at `:70-76`);
  `sdlc --version` and init's ref read the packaged `plugin.json` (`cli.py:546-547`, `:531-536`).
- **CI audit**: the scaffold fetches the repository at `ZOUJ_SDLC_REF` (`templates/scaffold/.github/workflows/
  aiops-gates.yml:21`, `:28-32`, run at `:42`; GitLab `.gitlab/aiops-gates.gitlab-ci.yml:23-30`, `:54`).
- **Protection**: `defaults/toolchain-paths:16-17` (`*/.local/bin/*`, `*/.claude/plugins/*`, which also covers
  `${CLAUDE_PLUGIN_DATA}`); G-TOOL-01 keys on the call's `plugin_root` (`core/rules/files.py:69-85`).
- **Skills twice**: `sdlc bind claude` projects `/sdlc-<id>` (`canonical/harnesses/claude-project.json:2-4`) next
  to the plugin's `/zouj-ai-sdlc:<id>`.

### Target model (what the ADR decides)
- **One build, one source, one version.** `lib/sdlc_engine/` with its `resources/` is the only hand-edited source of
  the engine and its runtime assets; `pyproject.toml` is the only hand-edited version. Per file group (R-6):
  `defaults/`, `schemas/`, `templates/` at the root are **removed** (only the engine reads them);
  `canonical/` **moves** into `resources/canonical/` (amends ADR 0009's location, not its rules);
  `.claude-plugin/`, `hooks/`, `bin/sdlc`, `skills/` and `agents/`, which only the deprecated marketplace plugin
  needs at the repository root, are **generated** from `resources/` by one build step and checked for drift through
  0.x, never edited by hand, and **removed** at 1.0 with the plugin (option (c)); the hook and launcher templates
  `sdlc bind claude` writes come from `resources/` like Codex's and OpenCode's.
- **Responsibilities** (R-3): the package owns `core.decide`, the guards, the state machine, the CLI, the assets,
  the version and the resolution rule; an integration owns only its hook or launcher files, its projected skills and
  agents, its recorded engine location and its recorded version. The asset lookup by `CLAUDE_PLUGIN_ROOT`
  (`machine.PLUGIN_ROOT`, `asset_resources`'s `plugin_root`) ends: the engine reads its own package resources, and
  `CLAUDE_PLUGIN_ROOT` remains only the deprecated plugin's answer to Contract 1, step 1, until 1.0.
- **Lifecycle** (R-2): the ADR's table, a row per step and a column per route, built from the contracts above. Every
  harness installs, upgrades, repairs and removes the same way: install the package, then
  `sdlc bind claude|codex|opencode`; `sdlc upgrade`, `sdlc repair`, `sdlc unbind`. Harness steps that only the harness
  can do stay as they are and are named: the `/hooks` review for Codex, OpenCode's log check; for Claude Code, the
  marketplace plugin's `/plugin` steps until it is removed at 1.0.
- **Gemini CLI** (R-8): `sdlc bind gemini` stays guidance and skills only; a Gemini adapter, when added, follows
  Contracts 1 and 2 and the lifecycle table like any other.

### The Claude Code plugin's role (R-9): three options
| Criterion | (a) Thin plugin, separate package | (b) Self-contained bundle from the one build | (c) Replaced by `sdlc bind claude` |
|---|---|---|---|
| No privileged harness | Yes: the plugin is an integration like a launcher | Yes, once assets come only from the package: `CLAUDE_PLUGIN_ROOT/lib` is just its recorded location | Yes: Claude becomes a bound harness like Codex |
| No engine duplication | Yes | Yes: the tree is the package's own source at the tag (the release checks it equals the wheel's `sdlc_engine/`); no hand copy | Yes |
| G-TOOL-01/04, `-I`, fail closed | Kept only with Contract 1's dynamic protection: the uv tool dir isn't a toolchain path today; the hooks need a recorded interpreter (in `${CLAUDE_PLUGIN_DATA}`) because `/usr/bin/python3 -I` can't see a uv install | Kept as today: the engine sits in `~/.claude/plugins/cache/<mkt>/<plugin>/<version>/`, already `*/.claude/plugins/*`; `-I` and the exit-0/2 contract unchanged | Kept for bound repos with dynamic protection; G-TOOL-01's "installed plugin" goes away, and the always-on guards cover other repos only if the hooks go into the user's settings |
| Approval isolation | As today, with a second artifact to trust | As today | As today; the typed `/zouj-ai-sdlc:setup` (ADR 0003, matched in `engine.sh` before `.aiops/` exists) needs a new route, since no hook runs before `bind` |
| Install friction | Two installs plus a terminal step; a plugin can't declare or install a PyPI package (R-10), so a plugin-only user is blocked (`G-FAIL-04`) in every repo; the only workaround downloads at hook time | One install (`/plugin`), pinned by `ref`/`sha`; updates through the marketplace | Package install plus `bind` per repo (plus a user-level step); no marketplace updates |
| Version skew | High: plugin and package update separately, and a minor skew blocks every call everywhere | None for its own hooks (one tag); only against a separate PyPI CLI, which Contract 2 and `doctor` report | As Codex today: launcher written at `bind`, engine upgraded apart; Contract 2 catches it |
| Cold start (< 25 ms) | Same import (22.2 ms from uv site-packages) plus one pointer read | Same as today (21.9 ms) | Same import plus the `sh` launcher the guards already use |
| Offline | After both installs; never if the hook-time workaround is used | Yes | Yes, after install |
| Migration through 0.x | Hard: every plugin user must add the package; needs a bundled fallback during the window, which is the duplication it avoids | Small: same plugin shape and marketplace; only the internal layout moves | Hard: remove the plugin, install, bind every repo, new skill names (`/sdlc-<id>`), new setup route |

**Decision (the human, 2026-12-26):** **(c)**, the marketplace plugin retired in favour of `sdlc bind claude`, so
install and run time are the same for every harness (`sdlc bind claude|codex|opencode`). The human chose the purest
unified model over a separate plugin lifecycle, with no critical external production repo yet to migrate. The
comparison above remains the record of the costs accepted: the harder migration (a new install route, the `/sdlc-<id>`
skill names, a new setup command name) and version skew between a bound launcher and an engine upgraded apart, which
Contract 2 catches. The guarantees the intent's constraints name are kept by the user-level hooks, the per-call engine
protection and the setup route in the Security flags (each carried into F2 and F5). Rejected: **(a)**, on friction and
skew, because Claude Code can't install a package for a plugin (R-10); **(b)**, which keeps every guarantee with the
least migration but keeps a second lifecycle (marketplace, `/plugin`, the plugin tree) that only Claude Code has, the
privileged-harness shape the intent sets out to end. Compatibility (R-11) still holds: the marketplace plugin keeps
working through 0.x with a deprecation notice, and goes at 1.0.

### Alternatives considered for the rest
- *Keep both asset copies and the byte-equality tests* (today): why not, R-6 asks for one source, and each copy is a
  chance to ship the plugin's file instead of the package's.
- *CI audit at a git ref of the release tag* (today): why not, R-7; a tag is mutable, and it runs a different
  artifact from the one the human runs locally.
- *Resolve the engine through `PATH` (`command -v sdlc`)*: why not, a lookup the agent's environment shapes; Contract
  1 records an absolute location instead.
- *Version check in the integration's shell* (compare in `engine.sh`): why not, every launcher would need its own
  parser; one comparison in the engine serves all of them.

### ADR
`docs/adr/0010-unified-distribution-model.md`, `Status: Proposed`, written by the plan (not here). Outline: Context
(today, from the section above, with R-10's documentation facts dated 2026-12-26); Decision (one build and source,
the responsibilities, Contracts 1 to 3, the lifecycle table per route, the plugin role chosen, Gemini bound by the
same contract, the guarantees kept per route with residuals); Consequences (the cold-start measurement, the release
rule for patch versions, the migration and deprecation per route); Gaps (numbered, below); the rejected options and
why.

### Gaps (the ADR's numbered list, R-13)
1. Each harness resolves the engine its own way; a uv or virtualenv install doesn't count for the launchers.
2. Two hand-kept asset copies (`resources/` and the root).
3. Two resource lookups (`CLAUDE_PLUGIN_ROOT` first, then the package).
4. No version check between an integration and its engine.
5. The version is kept in three files.
6. Engine protection differs: `PATH` join under Codex and OpenCode, the plugin path under Claude Code, only
   `resources/` when the Claude adapter runs from a package.
7. The CI audit runs a git ref, not the package the human runs.
8. Skills appear twice with the plugin and `sdlc bind claude`; closed when the plugin goes (option (c)).
9. Lifecycle commands differ per route: Claude Code's go through the marketplace (`/plugin`); under (c) they become
   `sdlc bind`/`upgrade`/`repair`/`unbind`, accepted only where the harness alone can do the step (`/hooks`).
10. Gemini CLI runs no engine: accepted until it has an adapter (R-8).
11. The maintainer route (`make dev`, the engine inside the project): accepted as a stated exception.
12. Claude Code's always-on guards and the typed setup command come from the plugin's user-wide hooks; under (c)
    they need a user-level binding and a renamed setup command (ADR 0003 amended).

### Follow-up intents, in order (for the roadmap)
1. **F1 One source for the engine's assets and version.** Make `lib/sdlc_engine/resources/` and `pyproject.toml` the
   only hand-edited sources; remove, move or generate the root copies per file group; end the `CLAUDE_PLUGIN_ROOT`
   asset lookup; generate both `plugin.json` files. Gaps 2, 3, 5.
2. **F2 One engine resolution contract.** Contract 1 for every launcher and hook: the recorded interpreter and engine
   directory, the refusals, per-call protection of the resolved engine as a `ToolCall` field, the `PATH`-fallback
   deprecation. Gaps 1, 6.
3. **F3 Version compatibility check.** Contract 2: recorded integration versions, patch warns, minor or major blocks
   (`G-VER-01`), `sdlc doctor` listing every engine. Gap 4.
4. **F4 The CI audit from the pinned package.** Contract 3: the pin file, the scaffold workflows on GitHub and GitLab,
   `init` and `upgrade` writing it, the `ZOUJ_SDLC_REF` deprecation. Gap 7.
5. **F5 `sdlc bind claude` as the Claude Code integration.** The user-level hooks in `~/.claude/settings.json` and
   their launcher (in a toolchain path), the typed setup command under its new name, the projection of the skills
   that are hand-kept for the plugin today (`setup`, `using-zouj-ai-sdlc`, `configure`), the `make dev` route, and the
   plugin's deprecation notice with `sdlc bind claude` as its migration step. Gaps 8, 9, 12.
6. **F6 Remove the deprecated routes (1.0).** Drop the marketplace plugin and its generated tree
   (`.claude-plugin/`, `hooks/`, `bin/sdlc`, `skills/`, `agents/`), `ZOUJ_SDLC_REF` workflows, the old launchers
   without a recorded engine, the `python3`-on-`PATH` fallback and the compatibility lookups, after their notices have
   shipped through 0.x. Closes the windows the other
   follow-ups open.

## Rollout & rollback
- **This intent:** documents only (the ADR and three docs, R-14). No flag, no migration. Rollback: `git revert
  <the docs commit>`; nothing installed changes. Watch: `make check` (with `tests/test_docs.py`) and AC-5's changed-file
  list.
- **The follow-ups (R-11), recorded in the ADR and `docs/install.md`:** every existing install keeps working through
  0.x. Each change ships first as a deprecation notice (`sdlc doctor`, the session card, the release notes) with the
  migration step, and the old behavior goes only at 1.0 (F6):
  - Marketplace plugin: keeps working through 0.x; once F5 ships, `sdlc doctor` and the session card show the
    deprecation notice with the step (install the package, `sdlc bind claude`, then `/plugin uninstall`; the user-level
    binding refuses to install while the plugin is enabled, so the guards never run twice). Removed at 1.0 (F6).
  - PyPI 0.7.x: `sdlc upgrade` writes the pin file (F4) and refreshes projections; old commands unchanged.
  - Repos bound for Codex or OpenCode: `sdlc repair` (or `upgrade`) rewrites the launcher with the recorded
    interpreter, engine directory and version (F2, F3); an old launcher keeps working, with the notice, until 1.0.
    Codex then needs the `/hooks` review again, OpenCode a look at its log, as today.
  - CI: the scaffold workflows keep reading `ZOUJ_SDLC_REF` when no pin file exists, with a notice in the job log,
    until 1.0.
  - Metrics to watch per follow-up: the cold-start measurement (`scripts/cold-start.py`, < 25 ms), the guard corpus
    (911 decisions, unchanged), and `G-VER-01`/`G-FAIL-04` counts in the audit log after each release.

## Open questions
- [x] Which plugin role: (a), (b) or (c)? **Decided (the human, 2026-12-26): (c)**, the marketplace plugin retired in
  favour of `sdlc bind claude`, so install and run time are the same for every harness; deprecated through 0.x and
  removed at 1.0 (R-11). This replaces the earlier choice of (b) the same day.
- [x] Does the human's terminal `sdlc` (`approve`, `doctor`) also apply R-5? **Decided (the human, 2026-12-26):
  report only.** It states every version mismatch clearly and never blocks a manual human command; fail-closed
  enforcement of R-5 applies to the agent's and the hooks' runtime.
- [x] The `python3`-on-`PATH` fallback when `/usr/bin/python3` is missing. **Decided (the human, 2026-12-26):
  deprecate in F2, remove at 1.0**, consistent with 0.x compatibility.
- [x] The maintainer route (`make dev`, `claude --plugin-dir .`). **Decided (the human, 2026-12-26): kept as the one
  explicitly documented exception** to "never the working tree's `lib/`" (G-TOOL-01 already skips a plugin root equal
  to the project root, `core/rules/files.py:81`).
- [x] Security flag owners: **accepted as listed (the human, 2026-12-26)**: the org admin for the required audit
  workflow, maintainers for supply chain and the patch-contract release rule.
