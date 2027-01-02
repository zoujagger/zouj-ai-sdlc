# Architecture

`zouj-ai-sdlc` is a local-first, deterministic, fail-closed governance layer for AI coding agents: hooks in Claude
Code, Codex CLI and OpenCode, and a standalone CLI, feed one stdlib-only core that decides every gated call.
All state lives in local Git (`.aiops/NNNN-slug/*.md` and the approval commits), with zero cloud and zero daemon.

**Contents:** [lifecycle](#the-sdlc-lifecycle) · [governance core](#the-governance-core-ports-and-adapters) ·
[harnesses](#how-harnesses-connect) · [distribution model](#distribution-model-target-adr-0010) ·
[module map](#module-map-libsdlc_engine) · [enforcement details](#enforcement-details) ·
[design choices](#design-choices) · [threat model](#threat-model) · [known gaps](#known-gaps-intent-0006) ·
[approval isolation](#approval-isolation) · [limits](#limits-and-decisions)

## The SDLC lifecycle
The engine derives each state from the artifacts on every call ([state machine](state-machine.md)); a gate opens only
on the human's act, the typed phrase in Claude Code or Codex, or `sdlc approve` in their own terminal.
```mermaid
stateDiagram-v2
    direction TB

    [*] --> DraftIntent : sdlc new slug

    state "Intent Phase" as IntentPhase {
        DraftIntent : intent.md drafted
        IntentGate : Human-only gate\n(typed phrase or sdlc approve NNNN intent)
        DraftIntent --> IntentGate : validate passes
    }

    IntentGate --> DraftSpec : approved by the human

    state "Spec Phase" as SpecPhase {
        DraftSpec : spec.md drafted
        SpecGate : Human-only gate\n(typed phrase or sdlc approve NNNN spec)
        DraftSpec --> SpecGate : validate passes
    }

    SpecGate --> DraftPlan : approved by the human

    state "Plan Phase" as PlanPhase {
        DraftPlan : plan.md drafted
        PlanGate : Human-only gate\n(typed phrase or sdlc approve NNNN plan)
        DraftPlan --> PlanGate : validate passes
    }

    PlanGate --> Implementation : approved by the human

    state "Implementation Phase" as ImplPhase {
        Implementation : TDD steps (red → green → refactor)\nGuarded by harness hooks
        Implementation --> Implementation : next step
    }

    Implementation --> PreReview : all plan steps ticked

    PreReview : PRE-REVIEW\n(sdlc draft NNNN review)
    PreReview --> Review : fresh-context adversarial review

    state Review {
        direction LR
        Check : Evaluate ACs & diff
        Check --> PASS : no blockers
        Check --> CHANGES_REQUESTED : findings to fix
    }

    Review --> Implementation : CHANGES_REQUESTED
    Review --> Done : PASS (the human merges the PR)
    Done --> [*]
```

## The governance core (ports and adapters)
```mermaid
flowchart TB
    subgraph Entry["Entry points"]
        direction LR
        CLI["Standalone CLI<br/><b>sdlc</b> (23 commands)"]
        CC["Claude Code<br/><i>plugin + hooks + agents/skills</i>"]
        CX["Codex CLI<br/><i>hooks + patch + agents/skills</i>"]
        OC["OpenCode<br/><i>plugin + launcher + agents/skills</i>"]
    end

    subgraph Adapters["Native adapters (adapters/)"]
        direction LR
        A_CC["claude_code.py"]
        A_CX["codex.py<br/>codex_patch.py"]
        A_OC["opencode.py<br/><i>tool calls · nested-repo check</i>"]
    end

    subgraph Core["Deterministic, fail-closed core (core/ & guards/)"]
        direction TB
        DISPATCH["Hook Dispatch<br/><i>(sdlc hook)</i>"]
        GUARDS["Guards & Checks<br/><i>G-FAIL-03 · G-FAIL-05 · G-FILE-06</i>"]
        SM["SDLC State Machine<br/><i>intent → spec → plan → review → done</i>"]
        AUTH["Human-Only Gate<br/><i>CLI approvals refused under<br/>Claude Code · OPENCODE=1</i>"]
    end

    subgraph Storage["Local state (Git / Disk)"]
        direction LR
        AIOPS[".aiops/XXXX-slug/<br/><i>intent.md · spec.md · plan.md · review.md</i>"]
        GIT[("Local Git repo<br/><i>zero cloud · zero daemon</i>")]
    end

    CC --> A_CC
    CX --> A_CX
    OC --> A_OC

    A_CC --> DISPATCH
    A_CX --> DISPATCH
    A_OC --> DISPATCH
    CLI --> SM
    CLI --> AUTH

    DISPATCH --> GUARDS
    GUARDS --> SM
    GUARDS --> AUTH

    SM --> AIOPS
    AUTH --> AIOPS
    AIOPS --- GIT
```
The adapters live in `lib/sdlc_engine/adapters/`; `codex.py` and `opencode.py` turn their calls into the payloads
`claude_code.py` reads and run the same chains, and `codex_patch.py` is their shared patch reader. Inside the core,
each guard call becomes a `ToolCall` that `core.decide` turns into a `Decision` (exit 0 or 2): the rules (read, files,
bash, deploy, tests) match through `core/lists.py`, `core/paths.py` and `secret_scan.py`, and `inner_loop.py` runs
`make format`, `lint` and `check` for the adapters. The diagram's human-only gate is the CLI's refusal under Claude
Code's markers and `OPENCODE=1`; Codex sets no marker ([threat model](#threat-model)).
- **One source of truth.** A rule decides on a normalized `ToolCall` (an action, its paths with their roles, the
  content, the roots, home and PATH directories), never on a harness payload: no module under `core/` reads
  `tool_input`, a `CLAUDE_*` variable or the environment (a test checks it). Supporting another coding agent means
  another adapter, not another copy of the rules.
- **Clear boundaries.** The Governance Core decides; a Harness Adapter translates execution-client events and its
  response protocol; personas and roles in `agents/` provide instructions; provider/runtime adapters select model
  backends or orchestration. These are separate concerns. `HarnessAdapter` applies to tool/guard evaluation in
  `adapters/`, for all three harnesses. The `cli.py` hook events (prompt, session-start, post-edit, stop, approval
  and setup) are a separate surface: Claude Code calls each of them; Codex's launcher calls the prompt and stop
  events; OpenCode's plugin calls only the stop check, and has no approval route.
- **Typed contracts.** `core/contracts.py` writes down, as `typing.Protocol` classes checked structurally, what an
  implementation provides: `HarnessAdapter` (`HOOKS`, `CAPABILITIES`, `to_call`, `main`: `adapters/claude_code.py`
  conforms), the temporary `AgentAdapter` = `HarnessAdapter` compatibility alias, `ForgeAdapter` (`trust`,
  `reviews`, `pulls_for`, with a `Review` tuple: what the CI audit reads under `team`; `forges/github.py`'s
  `GitHubForge` and `forges/gitlab.py`'s `GitLabForge` conform, with stdlib `urllib`, chosen by `forges.select` and
  imported only by `sdlc validate --ci` when a team audit needs a review) and `AuditSink` (`record(call, decision)`:
  `audit.py`'s `FileAuditSink` conforms, 0048). They add no behavior, and no hook imports them (`typing` costs about
  8 ms per process);
  `core.decide` stays the only entry point. The Claude adapter declares capabilities per event (`blocking` for its
  native PreToolUse callbacks); future integrations must distinguish native synchronous blocking from sandboxed
  execution and passive guidance. Missing/unknown capability data never implies a block guarantee. The alias is
  temporary; removal needs a later approved intent.

## How harnesses connect
Every guard call, whatever the harness, ends in the same chains: guard-bash, guard-deploy, guard-files, guard-tests
and guard-read (`core.decide`), then the gate guard (`sdlc hook pre-bash` / `pre-edit`) where `.aiops/` exists.

| Harness | Entry point | Adapter | Approval & stop hooks |
|---|---|---|---|
| **Claude Code** | The plugin's `hooks/hooks.json`. SessionStart → `sdlc hook session-start` (state card + the `skills/using-zouj-ai-sdlc` body). PreToolUse Bash → `guard-bash.sh` · `guard-deploy.sh` · `sdlc hook pre-bash`; `mcp__.*deploy.*` → `guard-deploy.sh`; Edit\|Write → `guard-files.sh` · `guard-tests.sh` · `sdlc hook pre-edit`; Read\|Grep\|Glob → `guard-read.sh`. PostToolUse Edit\|Write → `sdlc hook post-edit` (schema) · `post-edit-format.sh` (`make format`/`lint`) | `adapters/claude_code.py`, through seven thin shell adapters | UserPromptSubmit → `sdlc hook prompt`: "Plan Approved NNNN" ⇒ `approvals.approve()` ⇒ commit; `/zouj-ai-sdlc:setup <p>` ⇒ `setup.set_first_profile()` ⇒ commit. Stop → `stop-verify.sh` (`make check`; releases the `/fix` test lock) |
| **Codex CLI** | `.codex/hooks.json`, written by `sdlc bind codex` in a repo with `.aiops/` (a trusted project, the hooks reviewed in `/hooks`). PreToolUse shell · `apply_patch` · `mcp__` → `.codex/sdlc-hook.sh pre-tool-use` | `adapters/codex.py` (with `codex_patch.py`), which runs the chains above | UserPromptSubmit → `sdlc-hook.sh user-prompt-submit`: "Plan Approved NNNN" ⇒ `approvals.approve()`. Stop → `sdlc-hook.sh stop` → stop-verify (`make check`). Both only warn on failure |
| **OpenCode** | `.opencode/plugins/sdlc-zouj.ts`, written by `sdlc bind opencode` in a repo with `.aiops/` (OpenCode v2.6.6 loads `.opencode/plugins/`). `tool.execute.before` → `.opencode/sdlc-hook.sh tool` (a thrown error refuses the call) | `adapters/opencode.py`, which runs the chains above | No approval route. `experimental.idle` → `sdlc-hook.sh idle` → stop-verify (`make check`), a warning in OpenCode's log; `idle` never blocks |

> **The fail-closed contract.** Each launcher runs its adapter with `python3 -I` and passes only two statuses
> through: exit `0` allows, exit `2` blocks. Any other status, no python3, or a signal blocks
> (`G-FAIL-04`/`G-FAIL-05`).
> - *Claude Code:* seven thin shell adapters (the five `guard-*.sh`, `post-edit-format.sh`, `stop-verify.sh`; no
>   shared shell file, no jq) run `adapters/claude_code.py`. `post-edit-format` and `stop-verify` test `.aiops/` in
>   shell first, so they need no python3 in a repo without it.
> - *Codex:* `.codex/sdlc-hook.sh` is a POSIX sh file that runs `sdlc_engine.adapters.codex` on the engine that bound it
>   (0053, [ADR 0012](adr/0012-launcher-engine-constants.md)): the absolute interpreter and engine directory written
>   into it by `sdlc bind` or `sdlc repair`, never an environment variable, `PATH` or the working tree's `lib/`.
>   `.codex/hooks.json` names the same engine (`--engine <python> <lib> <version>`), so a re-point changes the file
>   Codex asks you to review in `/hooks`. A guard call blocks when the two differ or the engine is gone (`G-FAIL-04`,
>   naming `sdlc repair`), and on any other status or a signal; the prompt and stop hooks only warn. The launcher tells
>   the adapter its version (`--launcher-version`), and another minor version than the engine's blocks the guard calls
>   and refuses a typed approval (`G-VER-01`, 0059; `compat.py`); a patch difference and a 0.7 release's launcher only
>   warn, once per session.
> - *OpenCode:* the plugin is plain JavaScript with one import (`node:child_process`) that spawns the launcher per
>   call, with 25 s to answer, and refuses the call on any outcome but exit 0 (an exit 2 passes the engine's
>   `BLOCKED` text on; anything else is `G-FAIL-04`). Its launcher is the Codex one's twin, running
>   `sdlc_engine.adapters.opencode`; the plugin holds the same three constants and passes them.
> - *Machine-local files (0053):* the two launchers, `.codex/hooks.json` and the OpenCode plugin hold this machine's
>   paths, so they are git-ignored and recorded in `.aiops/state/local-projections.json`, not in install-state. A clone
>   runs no Codex or OpenCode guard until its human runs `sdlc repair`; `sdlc doctor` and `sdlc status` say so.
> - *Where the engine may be (0053):* an engine or interpreter inside the session's project is refused on every route:
>   guard calls block with `G-FAIL-07`, and the other hooks warn and do nothing (no approval, no `make`). The one
>   exception is `make dev` in this repository. `bind` and `repair` also refuse one in a git work tree, in `/tmp` or in
>   a directory others can write, with an exception for the standard pyenv and Homebrew folders ([Known
>   gaps](known-gaps.md), "Left open by 0053").
> - *Every route (0052):* whichever launcher started it, each guard call protects the same directories:
>   `engine_roots.roots()` gives the engine's own import directory, its interpreter's prefixes (`sys.prefix`,
>   `exec_prefix`, both base prefixes, the executable's directory) and every engine in the user-level record
>   `~/.config/zouj-ai-sdlc/engines` ([ADR 0011](adr/0011-user-level-engines-record.md)), handed to the core as
>   `ToolCall.engine_roots` and to the gate guard per call. An Edit, Write, `apply_patch` or OpenCode `write`/`edit`
>   there is `G-TOOL-01`, a shell write `G-TOOL-02`, under all three harnesses, with the same reason; a root inside the
>   session's project is project code. A record that exists but can't be read blocks every guarded call
>   (`G-FAIL-05`).
>
> The plugin's hooks run `/usr/bin/python3`, else the first `python3` on `PATH`, as does a Codex or OpenCode launcher
> written before 0.8. That fallback is deprecated and goes at 1.0: the engine warns once per session, with the fix
> (`fallback.py`), and `sdlc doctor` reports it.

## Distribution model (target, ADR 0010)
**Target, not shipped.** [ADR 0010](adr/0010-unified-distribution-model.md) (`Proposed`) decides one distribution
model for every harness. Everything else in this document describes v0.7.4 until the follow-ups below land, and so
do README and CLAUDE.md, which still present the plugin as the Claude Code route until F5.

In the target, the engine has one package build, one source (`lib/sdlc_engine/` with its `resources/`) and one
version (`pyproject.toml`), and every harness is bound the same way: install the package, then
`sdlc bind claude|codex|opencode`. Three contracts govern every integration:
- **Contract 1, engine resolution:** a bound launcher runs the absolute interpreter and engine directory it recorded
  at `bind`, with `-I`, never the working tree, `PYTHONPATH` or the first `python3` on `PATH`, and every call
  protects its own engine directory, the interpreter's prefixes and every engine recorded on the machine, whichever
  harness it comes from (G-TOOL-01). The protection half shipped with F2a (0052), the launcher half and the record's
  writer with F2b (0053), for Codex and OpenCode; Claude Code's launcher comes with F5.
- **Contract 2, version compatibility:** the engine compares its version with the integration's at hook entry; a
  patch difference warns, a minor or major one blocks the agent's calls (`G-VER-01`), what a 0.7 release wrote only
  warns until 1.0, and the human's terminal only reports. Shipped for Codex and OpenCode with F3 (0059).
- **Contract 3, the CI audit's pin:** the audit installs the hash-pinned package named in `.aiops/config/engine-pin`,
  read from the base branch, in place of a git ref; the hash comes from the release's published hash list.

The Claude Code marketplace plugin is deprecated through 0.x and removed at 1.0 (F6); `sdlc bind claude` replaces it
(F5), with the hooks written once at user level so the safety guards stay on in every repo. Writing, removing or
re-pointing those user-level hooks is human-only (`--user`, proposed; refused to the agent), with one named
residual: Codex sets no marker.

```mermaid
flowchart LR
    SRC["lib/sdlc_engine/ + resources/<br/>one source, one version"] --> BUILD["one package build"]
    BUILD --> PYPI["PyPI package"]
    PYPI --> LAUNCH["sdlc bind launchers<br/>Claude Code · Codex · OpenCode"]
    PYPI --> CI["CI audit<br/>pin read from base"]
    LAUNCH & CI --> RES["resolve the engine<br/>-I · protect · version check"]
    RES --> CORE["core.decide · sdlc validate --ci"]
```

| Today (v0.7.4) | Target | Follow-up |
|---|---|---|
| The Claude Code plugin's hooks and `bin/sdlc`, run from the plugin tree | user-level hooks and a launcher written by the human's `sdlc bind claude --user`; the plugin deprecated | F5, then removed by F6 |
| The Codex and OpenCode launchers: `/usr/bin/python3`, else `python3`, `$ZOUJ_SDLC_LIB` or the system package (one written before 0053 still does) | the recorded interpreter and engine directory (Contract 1), and a version check (Contract 2) | F2b, done in 0053; the version check is F3, done in 0059 |
| Two asset lookups (`CLAUDE_PLUGIN_ROOT`, then the package) and two copies (the root and `resources/`) | the package's `resources/` only; `canonical/` moved there; the plugin tree generated | F1, done in 0051 |
| Three version files (`pyproject.toml`, two `plugin.json`) | `pyproject.toml` only; `plugin.json` generated while the plugin exists | F1, done in 0051 |
| The engine protected per route (`plugin_root`; under Codex and OpenCode `_protect_engine`'s `PATH` join, removed by 0052) | the engine directory, the interpreter's prefixes and every recorded engine on every call, as a `ToolCall` field (`engine_roots`); the record (ADR 0011) written by `bind`, `repair` and `unbind` | F2a, done in 0052; the record's writer is F2b, done in 0053 |
| The CI audit fetches the repository at `ZOUJ_SDLC_REF` | the pinned package (Contract 3) | F4, then removed by F6 |
| The typed `/zouj-ai-sdlc:setup <profile>`, matched by the plugin's prompt hook | the same rules, renamed with the projected skills (proposed `/sdlc-setup <profile>`; ADR 0003's name amended then) | F5 |

The guarantees each route keeps, the security flags, the lifecycle table and the numbered gaps are in the ADR; the
follow-ups and their order are in the [roadmap](roadmap.md).

## Module map (`lib/sdlc_engine/`)

<details>
<summary>Every module and what it is responsible for</summary>

| Layer | Module | Responsibility |
|---|---|---|
| Core | `core/port.py` | `core.decide(ToolCall) → Decision`, the only entry point; a rule per (hook, action) |
| Core | `core/model.py` | `ToolCall` (with `engine_roots`, the `(kind, path)` roots `core/rules/files.py` judges for G-TOOL-01, 0052), `Decision` |
| Core | `core/lists.py` | The pattern-list reader and bash-compatible matcher |
| Core | `core/paths.py` | `real_path` / `lexical_path` |
| Core | `core/rules/` | `rules/read.py` (guard-read), `rules/files.py` (guard-files), `rules/bash.py` (guard-bash), `rules/deploy.py` (guard-deploy, a linear scanner), `rules/tests.py` (guard-tests), `rules/common.py` (what they share) |
| Core | `core/contracts.py` | The port contracts: `HarnessAdapter`, `AgentAdapter`, `ForgeAdapter`, `Review`, `AuditSink`; imported by no hook |
| Core | `secret_scan.py` | The always-on secret-read scan (shell words, Grep/Glob roots and globs), bounded per glob |
| Core | `inner_loop.py` | post-edit-format (`make format`, `make lint`) and stop-verify (`make check`, the `/fix` lock release): run by the adapter, outside `core/` because they decide no tool call |
| Guards | `guards/` | The gate guard (`sdlc hook pre-edit`, `pre-bash`), its modules layered, each importing only the ones before it: `bounds.py` (deadlines, the watchdog, budgets, `_block`), `paths.py` (resolution, links, globs, protected and toolchain paths), `git_ops.py` (git commands, refs, pathspecs, plumbing, incoming changes), `commands.py` (find, tar, patch, ln, write and delete targets; `_in_engine`, the engine roots for G-TOOL-02, 0052), `human_only.py` (G-GATE-06/07/08, G-ENV-02, G-ENV-06; `_copy_in_project`, G-GATE-07's in-project narrowing, 0052), `edit.py` (`check_edit()`, simulating Edit/Write/MultiEdit), `bash.py` (`check_bash()`, static write detection); `__init__.py` re-exports every name (map: `tests/fixtures/guards-layout.json`) |
| Adapters | `adapters/claude_code.py` | Turns Claude Code hook JSON into a `ToolCall` and a `Decision` into its exit 0/2 response |
| Adapters | `adapters/codex.py` | Turns a Codex hook payload into the payloads Claude Code would send and runs the same chains, first block wins: shell and `exec_command` as Bash; each `apply_patch` operation as a Write or an `rm`; MCP through guard-deploy; the typed approval; stop-verify |
| Adapters | `adapters/codex_patch.py` | Reads `apply_patch` strictly; shared with OpenCode |
| Adapters | `adapters/opencode.py` | The same for an OpenCode tool call (shell, edit, write, patch, read, grep, glob; any other name an MCP tool through guard-deploy; a fixed table allows or refuses OpenCode's own tools), with no approvals. Other harnesses need their own adapter and declared enforcement capabilities |
| Forges | `forges/github.py` | `GitHubForge`, the `ForgeAdapter` the team audit reads reviews through (stdlib `urllib`, https only, bounded, fails closed) |
| Forges | `forges/gitlab.py` | `GitLabForge`: merge request approvals, each approval's head derived from the versions |
| Forges | `forges.select` | Picks one (`AIOPS_FORGE`, `GITLAB_CI`, `GITHUB_ACTIONS`); imported only by `sdlc validate --ci` under `team` |
| State & CLI | `artifacts.py` | Front matter, sections, checkboxes, approval hash |
| State & CLI | `machine.py` | Project root, config, active intent, `gate()`, `evaluate() → Status`, `lock()`; `globs()`, which fails closed (`ListUnusable`, G-FAIL-06) on a missing, linked or non-regular shipped list (0052) |
| State & CLI | `engine_roots.py` | The roots every guarded call protects (0052): `roots(home)` gives the engine's import directory, the interpreter's prefixes (a too-wide one narrowed to its `sysconfig` paths) and the engines in `~/.config/zouj-ai-sdlc/engines`, each with the virtualenv or conda environment it is installed in (0053), read by `read_record` (ADR 0011; `EngineRecordUnusable` when it can't be read). `location_error` finds an engine or interpreter inside the session's project (G-FAIL-07, 0053). Outside `core/`: the adapters and the gate guard call it once per call, and `core/` only judges what it returns |
| State & CLI | `engine_record.py` | The record's writer (0053): where an engine may be bound from, which directories need no question (uv, pyenv, pipx, Homebrew, the system's), the typed `record`, adding, pruning and repairing the record under a lock, and the exact command the human runs. Loaded by `bind`, `unbind`, `repair`, `upgrade` and `doctor`, and by a hook only to word a refusal (0054). Since 0056 `where`, `status` and `setup` load it too, and so do the session-start hook while no profile is chosen and the prompt hook on the typed setup command |
| State & CLI | `compat.py` | The version check, `G-VER-01` (0059, ADR 0010 Contract 2): `launcher()` judges the version a launcher passed, or the bytes of one that passes none; `repository()` the files install-state records, for a typed approval, the state card and `doctor`; `engines()` lists this machine's engines, their versions read as text. It words every message. Outside `core/`: it judges an integration, not a tool call. `_version.py`, the constant both sides compare, is generated by `make plugin` |
| State & CLI | `fallback.py` | The once-per-session warning of a hook that ran the first `python3` on `PATH` (0053); imported only then |
| State & CLI | `schema.py` | `validate()` against `resources/schemas/*.json` + cross-artifact checks |
| State & CLI | `approvals.py` | `approve()`, `close()`, `audit()` (CI) |
| State & CLI | `rules.py` | The rule registry (`resources/defaults/rules`, `rules.md`), `sdlc why`, exact-command allowances |
| State & CLI | `setup.py` | Guided setup: preflight, plan, profiles, human steps; `set_first_profile()` for the typed setup command |
| State & CLI | `migrations.py` | Migrations `upgrade` lists (`legacy-approvals`: human-only) |
| State & CLI | `cli.py` | `sdlc` commands and the hook dispatcher |
| State & CLI | `audit.py` | The audit log of guard decisions: its setting, the v1 line, the append and the rotation; called by the adapters and `cli_hooks.py`, never by `core/` |
| Packaging | `lifecycle.py` | Install-state (schema 2), adoption (`resources/defaults/scaffold-history.json`), scaffold parts (`resources/defaults/scaffold-parts`), `list-installed`/`repair`/`upgrade`/`uninstall` |
| Packaging | `projections.py` | The projection engine: v1 Markdown regions (through `bindings.py`), `sdlc-*` JSON keys spliced into the text, whole `sdlc-*` TOML tables by line, `sdlc-*` symlinks and files; each recorded in install-state's `projections` ledger, which `bind`, `unbind`, `upgrade` and `repair` act on |
| Packaging | `bindings.py` | The v1 region parser and renderer (`bind_text`, `unbind_text`), the guidance targets |
| Packaging | `canonical.py` | Loads and validates `resources/canonical/skills/` and the `canonical/agents/` role contracts (`resources/schemas/agent.json`); renders them through `canonical/harnesses/<harness>.json`: at development time into Claude Code's `skills/` and `agents/` (`scripts/plugin-tree.py`, `make plugin`), and at run time for `sdlc bind` (`render_projection`); only `projections.py` imports it, never a hook |
| Packaging | `stacks.py` | Stack detection for the Makefile contract (reads top-level marker files only; runs nothing) |

</details>

## Enforcement details
- The Codex and OpenCode adapters add no rule: they turn each call into the payloads Claude Code would send and run
  the same guards, refusing any payload, tool or patch they can't read.
- Every layer fails closed: list or path failures, rule exceptions, bad hook JSON and unexpected exit statuses all
  block (`G-FAIL-02` to `G-FAIL-06`).
- Every call is bounded: size caps, per-glob and per-call deadlines, and a 10 s watchdog block (`G-FAIL-03`) before
  the harness's hook timeout could let a call through.
- A recorded corpus of 911 guard decisions replays through the adapters to show they decide the same.

<details>
<summary>Detailed enforcement notes</summary>

- **The Codex adapter** (0039). `adapters/codex.py` conforms to `HarnessAdapter` and declares only `pre-tool-use`
  `blocking`. It adds no rule: each Codex call becomes the Claude Code payloads for the same change, judged by
  `claude_code.to_call` and `core.decide` (guard-bash, guard-deploy, guard-files, guard-tests) and by the gate guard
  in-process (`cli_hooks.dispatch`, only where `.aiops/` exists, as `engine.sh` does). `apply_patch` is parsed strictly
  (`codex_patch.py`: 1 MiB of patch, paths under 4,096 bytes, 16 MiB per updated file) and applied in memory with
  Codex's three matching levels, so an Add or Update is judged as a Write of the file's whole new text, a Move as that
  Write plus an `rm` of the source, and a Delete as an `rm`. `tests/test_conformance.py` replays the 911-decision
  corpus through both adapters: 758 calls Codex can make, 726 decided identically, 32 listed differences (all blocks)
  and 153 calls Codex can't make, each with its reason.
- **The OpenCode adapter** (0040). `adapters/opencode.py` conforms to `HarnessAdapter` and declares only `tool`
  `blocking`. It adds no rule either and reuses the Codex adapter's helpers: `shell` (with its `workdir`) is judged as
  Bash, `write` as a Write, `patch` with Codex's patch reader (OpenCode's grammar is the same), `read`/`grep`/`glob` by
  guard-read, and `edit` as an Edit by the guards, then only when its `oldString` is in the file verbatim (once, or
  with `replaceAll`): OpenCode's looser matches are refused (`G-FAIL-05`). `tests/fixtures/opencode-tools.json` lists
  OpenCode v2.6.6's 100 built-in tool names (52 core tools, the browser plugin's 44 and the 4 console watches),
  each judged, allowed or refused, with the source line it was read from;
  any other name is an MCP tool. The corpus replays through it too: 894 calls OpenCode can make, 861 decided
  identically, 33 listed differences (all blocks) and 17 calls it can't make. The idle event runs stop-verify and only
  warns; there is no approval route, and the CLI's human gates refuse under `OPENCODE=1`.
- **Fail closed at every layer.** A rule's list or path failure is `G-FAIL-06`/`G-FAIL-05`, anything a rule raises is
  `G-FAIL-05`, bad hook JSON is `G-FAIL-02`, and the shell adapter blocks on every status but 0 and 2 (`G-FAIL-04`)
  and on TERM, INT and HUP (`G-FAIL-05`). An exit 2 from python itself (its own usage error, say) passes through
  without a `BLOCKED` line: the call is still blocked, only the message is python's (as in 0022's adapters).
  stop-verify's adapter, when the engine can't run, blocks once and lets a stop through whose raw payload shows
  `"stop_hook_active": true`, so a broken python3 can't loop the stops. Since 0052 an engines record that exists but
  can't be read is `G-FAIL-05` on every guarded call, Reads included (`engine_roots.read_record`, ADR 0011), and a
  shipped list (`protected-paths`, `secret-paths`, `toolchain-paths`, `readonly-exempt`) that is missing, a link or
  not a regular file is `G-FAIL-06` in the gate guard too (`machine.globs`), where it used to read as empty; a CLI
  command that needs one exits 1 naming it, writing nothing.
- **Bounded.** Paths keep 0020's limits (4096-byte input, 1024-byte candidates, 8192 bytes of link targets, 40 links,
  no `/proc` links). The matcher splits a glob at its stars into fixed-width segments, each matched in C (`str.find`
  or `re`; a POSIX class becomes the explicit characters of the probed string it matches), and never backtracks.
  A pattern over 256 bytes makes its list unusable. The 10 s deadline per call starts before any list is read and is
  read before every entry, compiling included: each pattern compiles on first use, a bracket range or POSIX class
  compiles to the probed string's characters (its cost doesn't grow with its width), and the plugin's list is matched
  before the project list is read. Past the deadline the list counts as unusable, so a guard blocks before Claude
  Code's hook timeout would let the call through. One entry's own cost is bounded by the input (paths of at most 4 KB),
  not by the deadline. The secret-read scan (guard-bash's shell words, guard-read's Grep and Glob) walks a glob itself
  and stops after 1,024 directory entries traversed per glob, reading the call's deadline on every entry, at most 5 s
  on the lists' clock: past either limit it blocks with `G-FAIL-03` naming the glob, so the scan too ends before the
  hook timeout (0023). Every redirect target goes through that walk too, a harmless command's included, for the bound
  only: it isn't judged as a read. guard-tests (`core/rules/tests.py`) refuses a path over 4096 bytes before any other work.
  guard-deploy keeps its 65,536-byte command cap and its five regex texts byte for byte, but
  evaluates them with a linear scanner (Python's `re` is cubic on them), proven equal to bash's `[[ =~ ]]`.
  guard-bash has the same 65,536-byte cap (`G-FAIL-05`, before any pattern) and a linear scan for its one cubic pattern,
  the gcloud token check; its lock words have a 10 s deadline of their own, after the scan's. The cap applies to the
  raw command as received, before any parsing; whitespace normalization (every run of whitespace folded to one space)
  only shrinks it, so the regexes, which see the folded text, read at most 65,536 bytes; they are still quadratic
  (the 0020 residual). `engine.sh pre-bash` (the gate guard, `guards.check_bash`) has the same raw cap as its first
  check, in every repo (0025). The shell tokenizer's heredoc pre-pass is linear: each marker finds its delimiter in an
  index built once per call, not by rescanning the remaining lines (0025). The gate guard reads a run of three or more
  newlines as two before its own regexes run, so they too stay within the quadratic residual. Its glob expansion uses
  the scan's walker (`secret_scan._walk`: 1,024 directory entries per glob, name order); its protected-file listings,
  the `.aiops` walk of a filtered `find`, and `ancestor_hit`'s listings stop after 65,536 directory entries; and its
  `git ls-files` lookups run once per command segment with the time left as their timeout, at most 1,024 paths and
  65,536 bytes of pathspecs per call. Its brace expansion stops after 1,024 brace alternatives per word, and a word
  past 65,536 bytes once its variables are substituted blocks; every expanded target reads the deadline. A patch file
  (`git apply`/`am`, `patch`) is read within 1 MiB, a header path over 4,096 bytes or 256 components blocks, and each
  strip level and each `-d`/`-i` value (at most 1,024) reads the deadline. No path of 4,096 bytes or more is resolved
  ("4,096 bytes per path": every `realpath`/`resolve` in `guards/` goes through the check), a filtered `find` takes
  at most 1,024 name and path tests ("1,024 find tests", in both its checks) and reads the deadline per protected
  file and per `.aiops` entry, a command segment's substituted variables total at most 65,536 bytes and a call's
  1 MiB ("1 MiB of substituted variables per call", nested readings included), every segment after the first
  reads the deadline, a `cd`/`pushd` whose cwd would reach 4,096 bytes blocks before the join, and the hook-feeding
  check reads every `cd` once (a forward pass each mention bisects), the deadline per mention, and at most 1,024
  `engine.sh` mentions ("1,024 engine.sh mentions", in every repo). Two of these refusals are stricter than 0.4.0 on real
  trees: a project `**/x` protected glob walks the whole work tree, `node_modules` included, and blocks past 65,536
  entries; a patch file over 1 MiB is refused. One 5 s deadline covers each pre-bash call, nested readings (`bash -c`, `eval`)
  included; past any of these bounds it blocks with `G-FAIL-03` naming the word, glob or path, and a git lookup that
  times out or fails in a git work tree blocks instead of reading "nothing tracked" (0025). Over all of it, a
  wall-clock watchdog ends every pre-bash call at 10 s (`WATCHDOG_SECONDS`: `setitimer` and SIGALRM on the main
  thread, raising a `BaseException` that no `except Exception` swallows, a child process killed with it; the timer and
  handler it found are restored) and blocks with `G-FAIL-03` "10 s per call", whatever loop was running. Its limit:
  one C call (a regex within the quadratic residual) delays it until that call returns, so `sdlc hook pre-bash` also
  arms a 12 s backstop: `faulthandler.dump_traceback_later`, a C thread that needs no GIL, so it fires during that
  call too, writes "Timeout" and the stack and exits 1, which `engine.sh` blocks as `G-FAIL-04`.
- **The audit log** (0048). Each guard decision appends one line to `.aiops/logs/audit.jsonl`
  ([fields and settings](install.md#audit-log)). It can't change a decision: it is written once the decision is final,
  every error is swallowed, only a regular file is opened, without waiting, and rotation takes a lock only if it is
  free. It holds closed forms only: a rule id and its registered title, a tool's or program's name, a path. Of the
  gate guard's message only the rule id is read. A path from the repo's config must stay inside the repo, as that file
  comes with a clone, and no folder on the way may be a link.
- **Same decisions.** `tests/fixtures/guard-corpus.json`, recorded from the bash guards before each move (0022's 217
  calls, then guard-bash, guard-deploy and guard-tests: 911 in all), replays through the adapters with the same exit
  status, rule id and message, or a stricter one logged in the intent's plan (`CHANGELOG.md`).

</details>

## Design choices
- **Derived state, Markdown as the source of truth.** Humans read and edit the artifacts, machines validate them.
  Git versions both the artifacts and the approvals.
- **Skills advise, hooks decide.** The skills (Superpowers-style: trigger descriptions, checklists, red-flag tables)
  make violations rare. The hooks make the important ones close to impossible.
- **Gates dormant by default.** The SDLC gate hooks exit 0 when the repo has no `.aiops/`, so installing the Claude
  Code plugin user-wide is safe (the Codex and OpenCode hooks exist only where `sdlc bind` wrote them, in a repo with
  `.aiops/`). The safety guards (secret reads, force-push, history, production, and Edit/Write and shell writes to secrets
  outside the repo, the toolchain, the installed plugin and, since 0052, the engine, its interpreter and the
  recorded engines) are always on: in a repo without `.aiops/`,
  `engine.sh` still runs `pre-bash`, and `check_bash` runs only those safety checks (`gates=False`) plus the
  human-only text checks, the same as in an initialized repo (0026,
  [ADR 0004](adr/0004-human-only-checks-run-in-every-repo.md)): G-GATE-06 (an approval trailer in the command),
  G-ENV-02 (changing `CLAUDECODE` / `CLAUDE_CODE_CHILD_SESSION`, `env -i`), G-ENV-06 (setting or clearing
  `ZOUJ_SDLC_LIB` / `ZOUJ_SDLC_DEV`, which choose the engine that judges the agent, 0053) and G-GATE-07
  (`sdlc approve|close|unlock|hook|legacy-approvals` and since 0056 the former alias `prompt`, since 0055 also hidden in
  backquotes, a here-string, a variable, behind a redirect or by a line continuation, where since 0056 a variable as the
  subcommand is refused too, and since 0057 any of them after `pipx run zouj-ai-sdlc`; since 0057 a hook launcher's prompt
  event run by hand; a real `uninstall`, since 0054 `sdlc unbind codex` and
  `sdlc unbind opencode`, and the hook-feeding forms: the plugin's own `hooks/engine.sh`; a project's script of
  that name runs when its path, after every `cd`/`pushd`, resolves to an existing file other than the plugin's;
  an unreadable path is refused), and since 0029 G-GATE-08 (the agent
  approving a pull request: `gh pr review --approve`, `gh api` review writes, review mutations). What they protect may be another repo's
  gate, so where the session started says nothing about the risk. G-GATE-06's `git commit -F <file>` check stays
  with the gates. guard-bash's environment-dump check (G-ENV-03) is always on as
  well. One prompt is the exception: the human's typed `/zouj-ai-sdlc:setup <profile>`, matched on the raw
  payload in `engine.sh` before python starts, sets up the repo and its first profile (ADR 0003). Every other prompt
  there exits 0 at once.
- **Fail closed.** If the gate guard crashes, it blocks the call and says so, because a guard that errors must never silently allow.
- **Stdlib only.** Hooks run on every tool call, so the engine needs no `pip install` and starts fast.
- **Approval through the prompt** (Claude Code and Codex; OpenCode has no approval route). A tool call can't author a
  user prompt, so a phrase typed as the whole prompt is the cleanest proof of human intent available inside a
  session, and a terminal's `sdlc approve` works under every harness. In Claude Code, `CLAUDECODE=1` is set for hooks too, so the CLI's
  `approve` refuses it, while the prompt hook calls the engine in-process. A repo's **first profile** is set the same
  way, by the typed `/zouj-ai-sdlc:setup <profile>` (which in a fresh repo also writes the core scaffold), so `solo`
  needs no terminal: [ADR 0003](adr/0003-first-profile-by-typed-setup-command.md).
- **Canonical skills and agents, generated harness files** (0036, [ADR 0009](adr/0009-canonical-sources-and-harness-mappings.md)).
  The 25 portable skills and the 12 agents' role contracts live in `lib/sdlc_engine/resources/canonical/`, with no
  harness syntax: where a harness differs, a `{{sdlc:…}}` placeholder from a fixed vocabulary stands in, and
  `canonical/harnesses/<harness>.json` renders it. Claude Code's `skills/` and `agents/` are generated with the rest of
  the root plugin tree (`make plugin`; `make canonical` is an alias), and `make check` fails on drift. A contract's
  permission `scope` is checked against its capabilities (`read-only` never writes; only `implementer` runs any
  command). `setup`, `using-zouj-ai-sdlc` and `configure` describe Claude-only mechanics and stay hand-written, in
  `resources/skills/<id>/`, copied as is. 0037–0040 render the same sources for other harnesses and place them
  through the projection engine as `sdlc-<id>`. F1 (0051, ADR 0010) moved the sources from the root `canonical/` into
  the package, with these rules unchanged ([distribution model](#distribution-model-target-adr-0010)).
- **Projection mappings** (0037). A mapping with a `bind` list renders the sources for a consumer repo, not for the
  plugin: `claude-project.json` (bound by `claude`) into `.claude/skills/sdlc-<id>/SKILL.md` and
  `.claude/agents/sdlc-<id>.md`, `agents.json` (bound by `codex`, `opencode` and, since 0038, `gemini`: one
  rendering, so the files are co-owned; the `GEMINI.md` guidance region says that the skills' `AGENTS.md` means
  `GEMINI.md` for Gemini CLI) into `.agents/skills/sdlc-<id>/SKILL.md` with neutral wording and no agents. A
  projection has no plugin root, so `{{sdlc:plugin-root}}/templates/…` becomes a copied asset under
  `.claude/sdlc-assets/` or `.agents/sdlc-assets/`, and `docs/…` the public repository at the release tag.
  `desired(harness)` returns them as
  `file` projections after the guidance region, so 0035's ledger rules (co-ownership, kept edits, refused unrecorded
  content) apply unchanged. The engine reads the sources from `lib/sdlc_engine/resources/canonical/` only, on every
  route, and parses a contract with the packaged `resources/schemas/agent.json` (0051).
- **Core scaffold, opt-in parts.** `resources/defaults/scaffold-parts` assigns every scaffold file to one part. `core`
  (the gates, the lock, the CI audit) is always installed and holds every file the security model relies on; nothing
  in it runs on a schedule or reads a secret. Install-state records the opt-in parts, and the lifecycle commands never add one.

## Threat model
Each row names a threat, what the engine does about it, and what is left. The local guards deter the agent's
bypasses; the CI audit, which reads the profile, roles and config from the base branch, and under
`team` the role member's pull request review are what an approval finally rests on.

<details>
<summary>Full threat model details</summary>

| Threat | Mitigation | Residual |
|---|---|---|
| The agent edits `status:`/`approved-*`/`id` | the pre-edit guard compares old and new front matter | a case variant of an artifact or intent folder (`.aiops/0001-x/PLAN.md`, `.aiops/0001-X/plan.md`), the same file on APFS or NTFS, is refused with G-ART-01 since 0026; on NTFS only, the Windows names round 2 left open still reach an artifact (trailing dots and spaces, `plan.md.`; 8.3 short names, `AIOPS~1`; NTFS streams, `plan.md::$DATA`; [Known gaps](known-gaps.md)) |
| The agent runs a human-only engine command (`approve`, `close`, `unlock`, `hook`, `legacy-approvals`, since 0054 `unbind codex` and `unbind opencode`, since 0056 the former alias `prompt`, and since 0057 a hook launcher's prompt event, and any of these after `pipx run zouj-ai-sdlc`) | the pre-bash guard matches the command *after unquoting* (`sdl\c`, `"sdlc"`), dynamic command words (`$x approve`, `$(which sdlc) hook`), since 0055 their hidden forms after `sdlc` itself (in backquotes, a here-string or a variable, behind a redirect, or split by a line continuation), since 0056 a variable or a substitution as the subcommand there, since 0057 `pipx run zouj-ai-sdlc` read as `sdlc` and any script whose first argument is `user-prompt-submit`, engine imports, and any change to `CLAUDECODE` / `CLAUDE_CODE_CHILD_SESSION` or `env -i`. These text checks (G-GATE-06, G-ENV-02, G-GATE-07, and since 0053 G-ENV-06) run in every repo, `.aiops/` or not, so a session started in an unrelated repo can't `cd` into an initialized one and close or approve there (0026, ADR 0004). The CLI also refuses under those markers. Copies of the engine (`cp`, `mv`, `install`, `rsync`, `ln`, `scp`, `cat`/`tee` naming `sdlc_engine` or `bin/sdlc`) are refused too, except, since 0052, a copy, move or `tee` whose every engine path, operand and redirect target lies inside the session's project, read from the cwd with no `cd` and no shell fed (`_copy_in_project`, contract 9): it is Write-equivalent there, and the lock and the G-TOOL checks still judge it | interpreter calls (`python -c`) aren't parsed; an in-project copy of `bin/sdlc` under another name ("Left open by 0052"); a script the agent writes, and hidden forms the text doesn't show ("Left open by 0055", "Left open by 0056", "Left open by 0057"): nothing backs the check up under Codex, which sets no marker. Closed by 0056: the alias `prompt` of `sdlc hook prompt`, and a variable after a hidden `sdlc`; an older `sdlc` run by such a route still has the alias, and nothing stops it there under any harness. **Under `team`, the review CI requires keeps them from opening a gate** |
| The agent writes code in states 1-3 via the shell | static write detection: redirects (heredoc-aware; on `cd`, `pushd`, `popd` and nested-command segments too, 0026 S37), `sed -i`/`awk -i inplace`, `tee`, `cp/mv -t`, `rm`, `find -delete/-exec`, installs, formatters, `git add/commit <pathspec>/apply/stash/checkout`, `git -C`, with `cd` tracking and recursion into `bash -c`/`eval` | interpreter writes aren't parsed |
| A forged approval | CI accepts an open gate only if its approval commit is single-file, carries the matching `sha256=` and the `AIOps-Approval:` trailer, and isn't co-authored by Claude. Under `team` (the **target branch's** profile, `--base`), each approval commit the pull request brings in also needs an `APPROVED` review by a GitHub login in the gate's role, `team.roles` read from the target branch, at a head that contains it; a bot never counts, and any failure to read GitHub fails the audit (0029, [ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)). G-GATE-08 refuses the agent's own `gh pr review --approve`, `gh api` review writes and review mutations, in every repo | under `solo` the commit's structure is the whole proof: an agent that writes a well-formed approval commit by a route the guards miss opens a gate (the `python -c` class). Under `team`, the agent with a token that can review, through a client G-GATE-08 doesn't parse (`curl`, an interpreter); keep such a token out of its session, and require a Code Owner's review. The role list is as strong as CODEOWNERS on `.aiops/config*` |
| A GitLab approval forged or misread (0030) | `GitLabForge` reads `approved_by` (every tier) and decides with `team.roles` from the target branch; each approval's head is the merge request's latest version created strictly before `approved_at`, and versions whose times aren't strictly increasing fail the audit; the author's approval (`AUTHOR`) and access-token bots' (`BOT`) never count, whatever the project's settings; `GITLAB_TOKEN` (`read_api`, never `CI_JOB_TOKEN`) only in an unredirected header to the https `CI_API_V4_URL`, no redirect followed, 10 s / 60 s / 100 pages; G-GATE-08 refuses the agent's `glab` approvals ([ADR 0007](adr/0007-gitlab-approvals.md)) | the token can't be a protected variable, so any merge request pipeline, the agent's included, can read it and a changed `.gitlab-ci.yml` can print it: `read_api` only, so it reads but can't approve. The merge request's own pipeline runs the audit: "Pipelines must succeed" reads the latest pipeline, so the job is in every pipeline but a tag's and fails where it can't audit; CODEOWNERS on `/.gitlab/` and `.gitlab-ci.yml`, and on Premium/Ultimate a pipeline execution policy. `.gitlab-ci.yml` and pipeline variables outrank GitLab's own, so `CI_API_V4_URL` can be replaced: pipeline variables "No one allowed", and the policy job sets the variables the audit reads. A fork's pipeline runs the fork's configuration: the engine refuses a pipeline of another project than the merge request's, but a fork can drop the job, so fork pipelines run in the parent project. The head is derived from GitLab's version times, whose meaning the API reference states inconsistently: an unexpected order fails closed |
| The agent tampers with the approval toolchain (repo git config, `.git/hooks`, the installed plugin, the engine and its interpreter) | the approval commit is built with plumbing (`hash-object --no-filters`, a throwaway index, `commit-tree`), by git's absolute path, with no hooks, `core.fsmonitor=false`, attributes from the empty tree and no signing (0.5.0). `approve` and `doctor` refuse any repo-local or worktree config key outside a small allow-list (includes followed), under both profiles. The pre-bash guard blocks `git config` of signing, hook, fsmonitor, attributes, filter, include, alias and diff keys (also `git config set|unset|edit` and `-f` under `.git/`), and shell writes under `.git/` and the plugin root. Edit/Write/NotebookEdit into the installed plugin (`G-TOOL-01`) and into what runs when the human approves (`G-TOOL-04`: toolchain-paths, `~/bin`, user-writable PATH directories) are refused by the core's `core/rules/files.py` (0022), on both the physical and the lexical form of the path. Since 0052 `G-TOOL-01` (and `G-TOOL-02` for shell writes, in the gate guard's `_in_engine`) also covers the engine these guards run (its import directory: a checkout's `lib/`, a wheel's or virtualenv's `site-packages`, `ZOUJ_SDLC_LIB`), its interpreter's prefixes (`sys.base_prefix` included) and every engine in `~/.config/zouj-ai-sdlc/engines`, under Claude Code, Codex and OpenCode alike (`ToolCall.engine_roots`); a root inside the session's project is project code. `toolchain-paths` adds the record and uv's, pyenv's and pipx's directories (`G-TOOL-04`) | the global git config and the plugin cache are writable by anything running as you: see [Approval isolation](#approval-isolation); an interpreter write can change the engine or empty the record ("Left open by 0052") |
| The agent chooses the engine that judges it (0053) | a launcher runs only the engine recorded in it; an engine or interpreter inside the project blocks every guarded call (`G-FAIL-07`); the agent's command can't set or clear `ZOUJ_SDLC_LIB` or `ZOUJ_SDLC_DEV` (`G-ENV-06`); under the agent's markers `bind`, `repair` and `upgrade` write no launcher and no record, and print the human's command. Without a marker (Codex), an engine outside uv's, pyenv's, pipx's, Homebrew's and the system's directories, or one run by a Python that is neither its own nor the system's, needs `record` typed in a terminal, and any re-point changes `.codex/hooks.json`, which Codex skips until it is reviewed in `/hooks`; OpenCode has no such review | "Left open by 0053" ([Known gaps](known-gaps.md)): a terminal the agent answers itself, a package manager or `python -m venv` and `pip install --target` writing the same path; CI's audit is the guarantee |
| The launcher and the engine come from different versions (0059) | the launcher passes its version and the engine compares it at every hook call, before any other rule: another minor version, an unreadable one or an unknown launcher blocks every guarded call and refuses a typed approval (`G-VER-01`, no allowance); a new launcher blocks an engine too old to compare. Repository files from another minor version refuse the typed approval only. `sdlc doctor` lists the engines and shows a launcher whose engine changed under it | "Left open by 0059": two 0.7.x sides, two builds with the same version, a false version written by a script |
| A PR vouches for itself | CI reads the profile, the team roles and config from the base ref. This repo also audits with the base branch's *engine* | none, given CODEOWNERS on `.aiops/config*` |
| A PR rewrites the workflow that audits it | shell writes are checked against `protected-paths` (`.github/workflows/deploy.yml`, `.github/workflows/aiops-gates.yml`, `.claude/settings.json`; other workflows aren't listed: round 10's Known gaps), and the scaffold CODEOWNERS covers `/.github/` and `/.claude/` | the PR's own `aiops-gates.yml` runs. Make the audit a **required workflow** (a repository ruleset), so the base branch's copy judges every PR |
| The agent removes or rewrites `.aiops/` | `.aiops`, intent folders and their contents can't be a shell target (a redirect, on any segment, 0026 S37; `rm`, `mv`, `cp`, git rm/mv/checkout/restore, `tar -x`/`unzip` into them, `find -delete` with `-name`/`-iname`/`-path`/`-ipath`) in any state. Targets are brace-expanded, and `VAR=value` set earlier in the command is substituted (`export NAME=value`, `declare -x`/`typeset -x NAME=value` of `GIT_WORK_TREE`/`GIT_DIR` apply to the later git commands of the same reading as their prefix would, 0026 S39; export by name, `set -a` and child shells aren't read: round 15's Known gaps). Patches (`git apply`/`am`, `patch`) are read at every `-pN` strip level and under `--directory`/`-d`; piped patches are refused. A git-tracked `.aiops/` counts as initialized even if deleted. Git plumbing is judged like the porcelain it bypasses (G-ART-08, 0026): `update-index` and `checkout-index` by the paths they name (`--cacheinfo`, `--prefix`), `hash-object -w` by its files; `checkout-index -a`, `read-tree -u`, `update-index -g` and the forms that read their paths from input are refused. Names compare case-insensitively (0026, ADR 0005): `.aiops`, `.git` and the `protected-paths` and `secret-paths` globs match literally first, then `casefold()`ed on both sides, so `rm -rf .Aiops/0001-demo` and `echo x > .AIOPS/config.json` get G-ART-05 as the lower-case path does, and `Write .AIOPS/config.json` gets G-ART-01 from the gate guard (G-FILE-04 from guard-files). Folding only adds a block: allowances (`readonly-exempt`, the lock's `.aiops/` exemption, template names like `.env.example`), `test-paths` and `toolchain-paths` stay literal. On Linux a literal `.AIOPS`, a different directory there, is refused too | none for the parsed forms, except those named in [Known gaps](known-gaps.md), all also on main: round 2's whole-tree pathspecs (`git checkout other -- .//`, `./.`, `..` from a subdirectory) and git writers with an output path (`git diff --output=`, `git archive -o`), and round 5's exclusion-only pathspecs (`git checkout other -- ':!src'`), a relative target after `cd $(…)`, `` cd `…` ``, `pushd $(…)` or `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)`, and a backslash in a git path word (`'\.aiops/config.json'`); a patch file over 1 MiB, or a patch path over 4,096 bytes or 256 components, is refused rather than read (0025); what a filesystem folds beyond `casefold()` ([Known gaps](known-gaps.md)); a process substitution inside a double-quoted `$(…)` and `-execdir`'s own directory (0027 judges `find -exec` of any command and `cat <(cp evil ~/bin/tool)`-style substitutions; "Left open by 0027" in [Known gaps](known-gaps.md)) |
| The agent deletes a protected tree, or brings protected config in from elsewhere | **G-FILE-05**: a delete or move target (`rm`, `rmdir`, `unlink`, `shred`, `mv` sources, an unfiltered `find -delete`) that is the repo, a directory above it or above home, or a directory holding a protected-paths glob or a git-tracked protected or secret file. **G-FILE-06**: `tar -x`/`unzip` into the repo are judged by their member names (stdlib `tarfile`/`zipfile`); `git stash pop/apply`, `git merge/rebase <ref>` and `git cherry-pick` by the paths they bring in; a change to `.aiops/config*`, install-state, `.claude/settings.json` or a protected path is refused unless it comes from main (`origin/<main>`). `git pull` off main is refused: it can't be inspected before it fetches. Since 0026 the commands that move HEAD are inspected the same way: `git switch`, `git checkout <branch>` and `git reset <ref>` (`--soft` to `--hard`) by the diff from HEAD to their target (a new branch's start point, `-`, a DWIM remote branch, the empty tree of `switch --orphan`), `git revert` by each commit's diff from its parent (never trusted as from main), and `git symbolic-ref HEAD <ref>` (or of the current branch) and `git update-ref` of HEAD or its branch by the ref's; an unknown ref, `update-ref --stdin` and `revert --stdin` are refused, a failed or timed-out lookup is G-FAIL-03, and a merge or switch later in the same command still reads HEAD as moved after a segment that moves one (not after a path form, a bare `reset`, or a new branch at HEAD; after `git branch -D <other>`, only a main ref). Main is trusted by the commit a target resolves to (`refs/heads/<main>`, `refs/remotes/origin/<main>`), not by its name, and `switch`/`checkout <name>` read the branch before a tag, as git does. Their path forms (`git checkout -- <file>`) are judged as before. Git plumbing writing a protected path (`update-index --cacheinfo`, `checkout-index --prefix=.git/hooks/`) is G-FILE-03, writing an artifact or a path it can't name (`checkout-index -a`, `read-tree -u`, the stdin forms) G-ART-08, and `-c alias.NAME=VALUE` is resolved to `git VALUE` (0026). Writes to main's refs and replace refs are refused in the forms the guard reads (G-FILE-06, 0026 S20): a write whose destination is `refs/heads/<main>`, `refs/remotes/origin/<main>` or `refs/replace/*` is refused (`update-ref`, `symbolic-ref`, `branch -f|-M|-m|-C|-c` or a new branch named main, `switch -C`/`checkout -B` main, a `fetch` or `push` refspec, `--refmap` or `-c remote.*.fetch` with such a destination, `fetch --stdin`), as is any `git replace` but its read forms and `GIT_REPLACE_REF_BASE`. The routes that move them without a refspec on the command line are refused too (0026 S21, review round 3 R3-1): `worktree add -b|-B <main>` or a new worktree branch git names main (`worktree add ../main`), deleting main (`branch -d|-D`), a `git config` write of `remote.*.fetch|push|mirror` in any spelling, `remote add --mirror`, `-c remote.*.push=` on a push and `-c remote.*.mirror`, and `send-pack`, `receive-pack` and `fast-import`, whose refs can't be read from their command line; and since 0026 S27 (review round 4 R4-1, R4-3), `--config-env` of a key the guard reads in `-c`, `GIT_CONFIG`, `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM`, `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` set by a `NAME=` word on a git command, a rename of main (`branch -m`, `-M`, `--move`), `stash store` and `stash branch main`, `worktree add <dir> <main>` without `--detach`, and `rebase --update-refs` or `rebase.updateRefs`. Here the local guard is a deterrent: R4-1 moved main by routes outside these forms, and some stay open (a commit on main made in a clone or another worktree and pushed or fetched back; [Known gaps](known-gaps.md)); the guarantee is the CI audit, which reads the profile, the roles and config from the base branch. The guard's own git reads objects as they are (`GIT_NO_REPLACE_OBJECTS=1`) and without the hook's `GIT_*_PATHSPECS`. Wrappers (`nice`, `timeout 5`, `sudo -u x`, …), nested commands (`sh -c`, `trap`, `coproc`, `flock -c`, any command under `find -exec`, `-execdir`, `-ok` or `-okdir` (0027; `-execdir` judged from the cwd of the `find`), rebase `--exec`, git aliases; not a quoted `watch '…'` or `parallel '…'`: round 11's Known gaps), option values (except an `ln` value read as `-s`, `ln -S -s .aiops/config.json x`, R7-3, Known gaps; one read as the link's source, `ln -s -S d src d/x`, R9-3, is refused at the later write by the rule below), every merge operand, cherry-pick ranges, `--strip-components`, link members, filtered and negated `find`, `pushd`, symlinks made in the same command (a command that makes a symlink with `ln`, `ln -s` or `--sy…`, in any reading (a link made by `cp -P`, `rsync -l` or git isn't counted: round 13's Known gaps), may write nothing else the guard reads, in any reading or order, nested readings (`sh -c`, `eval`, git aliases) and second readings included: a redirect other than to a standard device, a write, delete or extract target, a `tar -x` or `unzip`, an in-place editor run (`sed -i`, `perl -i`, `awk -i inplace`), a `checkout-index` or plumbing path; else it is G-FAIL-05 when nothing else blocks it, 0026 S36, S37. Only `rm`/`unlink` of the exact link name as written (no trailing `/`, no `.` or `..` component; not recursive, no redirect) and `ln -sfn`/`-sfT` remaking it, named the same way, are not counted; a `GIT_WORK_TREE=`/`GIT_DIR=` directory counts as a write, and only the standard devices are exempt, 0026 S38: `/dev/null` and `/dev/tty` always, the descriptor devices (`/dev/stdin`, `/dev/stdout`, `/dev/stderr`, `/dev/fd/N`, written exactly so) only while the command has no `<` or `<>` token the guard reads (a `<` in quotes or after a backslash counts too, through the plain reading, 0026 S44; a heredoc and a here-string `<<<` open nothing; a `<` inside text a shell runs later, `. /dev/stdin <<<'exec 3< f'`, isn't read: round 17's Known gaps; `exec 3<` included, in any reading, in `[[ ]]`, `(( ))` and comments too, 0026 S41; else G-FAIL-05: the device reopens that file; a descriptor a program opens, `flock f`, isn't seen: round 15's Known gaps), and any other redirect or write target (not a git porcelain path read from `-C` or the cwd: round 17's Known gaps) whose written form passes through `/dev/fd`, `/dev/std…` or `/proc/` at any step, read lexically (joined to the tracked cwd, `//`, `.` and `..` folded without a file system call; a route the written form doesn't show, such as a link made earlier, isn't seen: round 16's Known gaps; `/dev//stdin`, relative `fd/3` after `cd /dev`, `/dev/fd/$fd`, `/dev/fd/3/../x`, `/proc/self/cwd/x`), is G-FAIL-05 in every repo, that written form never resolved in the guard's own process, 0026 S39, S40; reads are never counted, nor what a program the guard doesn't parse writes, nor git porcelain paths (`git -C <link>`: Known gaps); besides, the link map judges a later path through every destination given to a link (a link named by `-t DIR` or by its last operand, a relative source read from the link's directory and, under `ln -r`/`--relative`, from the current directory too), an extra reading, 0026 S33 to S35; an `ln` that names two destinations for one link name is G-FAIL-05), `rsync --delete`/`--remove-source-files`, and archives or refs changed earlier in the same command are seen through or refused | dynamic command words (`x=env; $x`) and interpreter writes aren't parsed; untracked secrets below a deleted directory aren't walked; other archivers (`bsdtar`, `7z`) aren't parsed; "main" is trusted by its local refs (merges from it, and cherry-picks of commits already on it), whose writes the guard refuses in the forms above since 0026 but which a commit pushed or fetched back from a clone or another worktree still moves, as does a repository the agent points `origin` at (`git remote set-url`, then a plain fetch; CI reads config from the base branch), and so does a refspec a remote already had before the session (the human's configuration, followed by a plain fetch unread); a replace ref a human already made is ignored by the guard while git honours it; `update-ref -d`/`symbolic-ref -d`, `read-tree` without `-u` then `git commit`, and aliases in the user's git config (`git co other`) aren't inspected (0027); nor is a refspec handed to git by a config file the command names or finds: `-c include.path=<file>`, `--config-env=include.path=V`, `includeIf.*`, or `HOME=`/`XDG_CONFIG_HOME=` on a git command (0026 review round 5). Still open: see [Known gaps (intent 0006)](known-gaps.md) |
| A copied approved folder opens a gate for another intent | gates require front-matter `id` == folder id, and `id` is immutable | none |
| The engine can't start (python missing, a broken schema) | `hooks/engine.sh` maps any non-0/2 exit of a `pre-*` guard to a block (fail closed); the seven thin adapters (the five `guard-*.sh`, `post-edit-format.sh`, `stop-verify.sh`) do the same for the core's adapter (`G-FAIL-04`), so python3 >= 3.9 is required for Read, Grep, Glob, Edit, Write and Bash calls, MCP deploy tools and, in an initialized repo, the inner-loop hooks. No hook uses jq (0023). Since 0052 an unreadable engines record is `G-FAIL-05` on every guarded call, and a missing shipped list `G-FAIL-06` in the gate guard as in the core, never "no patterns" | stop-verify lets a second consecutive stop through on its raw payload when the engine can't run (see [Known gaps](known-gaps.md)) |
| Secrets read into the session | `guard-read.sh` (Read/Grep/Glob, decided by the core: `core/rules/read.py`, 0022) and `secret_scan.py` (every word of every shell command, `$(…)` included, after `~`/`$HOME`/glob expansion and `cd` tracking; run in-process by `core/rules/bash.py`, 0023, its glob walk bounded at 1,024 entries and 5 s) block `defaults/secret-paths` in **every** repo. Recursive readers and Grep/Glob are refused on a directory that directly holds a secret directory. Edit/Write and shell writes outside the repo are checked against `secret-paths` too, in every repo. `secret-paths` compare case-insensitively, literal first (`Read .ENV`, `cat ~/.SSH/config`; 0026, ADR 0005). guard-bash refuses a command that prints the whole environment, in every repo and with no allowance (G-ENV-03): `env`, `printenv`, and since 0026 `export`/`export -p`, `declare`/`typeset` with only `-p`/`-x`, a bare `set`, and `ps e`/`ps -E`, in any command position (after `;`, `|`, a keyword, `bash -c`, `builtin`, an assignment; not yet after an assignment whose value holds a substitution, `x=$(true) export -p`, or on the line after an escaped backslash, `echo a\\⏎set`: round 6's Known gaps), found by a linear token walk. The scaffold ships `.claude/settings.json` deny rules | interpreter reads aren't parsed; dumps through a dynamic command word (`x=export; $x -p`); a secret directory two or more levels below a recursive read's root, and secret *files* (a root `.env`) under a recursive `grep -r .`; Grep inside the repo relies on `.gitignore`; variables other than `$HOME`; the shell scan keeps the template-name exemption and follows no links ([Known gaps](known-gaps.md)) |
| Safety off in unrelated repos | secret reads, environment dumps (G-ENV-03), force-push, history rewrite and prod-deploy guards, and Edit/Write of secrets, the toolchain, the installed plugin and (0052) the engine, its interpreter and the recorded engines are always on (every guard's rules are in the core, `core/rules/read.py`, `core/rules/files.py`, `core/rules/bash.py` and `core/rules/deploy.py`, and run without `.aiops/`; 0022, 0023), and so are `engine.sh pre-bash`'s human-only text checks (G-GATE-06, G-ENV-02, G-GATE-07; 0026, ADR 0004; G-GATE-08, 0029). Only the SDLC gates wait for `sdlc init` | interpreter writes (`python -c`) and the other forms static parsing misses; the CI audit (under `team`, with its pull request review) keeps such tampering from opening a gate silently |
| The agent edits its own instructions in states 1-3 | the read-only exemption covers docs, README, CHANGELOG, CONTRIBUTING and SECURITY only. CLAUDE.md, REVIEW.md, `skills/` and `agents/` are locked | per-repo `readonly-exempt` can widen it. It's human-owned |
| An unpinned plugin in privileged CI jobs | the scaffold fetches the plugin at `ZOUJ_SDLC_REF` (`v<version>` from `sdlc init`) and loads it with `--plugin-dir` | a mutable tag. Pin a full sha |
| Static shell parsing misses a form | heredoc- (incl. arithmetic and `$'…'`), quote- (a quoted or escaped operator character is a word, and a command holding one is read both ways: with it as a word, so `echo '>' > ~/bin/tool` is judged as `echo x > ~/bin/tool` (0026 S43), and, in an extra reading, as shlex returns it, bare (0026 S44), so the decision is the union of the two and never laxer than before S43; the commands of a double-quoted `$(…)` aren't read: round 18's Known gaps), glob-, brace-, variable-, `$PWD`- and `find`-aware parsing, recursion into `bash -c`/`eval`, and the known env-marker and wrapper forms | parsing can never be complete: `python -c`, a process substitution inside a double-quoted `$(…)` (0027 reads `<(…)` and `>(…)` elsewhere, and `find -exec <command>`), base64-decoded commands, new shells, targets built by `for`, `read`, `printf -v` or `$(echo …)`, a directory entered by `cd $(…)` or `pushd $(…)` (the targets after it are judged in the old one), variables set outside the command, other archivers (`bsdtar`, `7z`), env markers overridden by `printf -v`/`read`/`+=`, subcommands assembled from pieces (`$'approve'`, `app$(echo r)ove`, `${a}ove`), `base64 -d | bash`, `bash < file`. More in [Known gaps (intent 0006)](known-gaps.md). Under `team`, the pull request review is what keeps a missed form from opening a gate |
| The agent uses `sdlc setup` to downgrade the profile or write a human-owned file | run under the agent (`CLAUDECODE` / `CLAUDE_CODE_CHILD_SESSION`), setup never changes an existing `.aiops/config.json` or `.claude/settings.json`, creates a missing config with init's defaults (no profile), and prints the rest as human steps. The first profile comes from the human's typed `/zouj-ai-sdlc:setup <profile>` (next row), never from the agent's setup. By default it writes the core part only, so no scheduled or secret-reading workflow arrives unless `--with <part>` is passed (the skills pass it only when the human asks). It and `init` write only regular files at the top of a git repo (git's `GIT_DIR`/`GIT_WORK_TREE`-style variables are refused), never through a link, and never in `$HOME`, `~/.claude` or a toolchain path. Under the agent, `init --force` keeps every file the guard won't let the agent write. They scaffold only the repo they run in (a `CLAUDE_PROJECT_DIR` naming another repo is refused), and home is taken from the account record as well as `$HOME`. The pre-bash guard allows the agent's `sdlc init|setup` only in the session's repo (`CLAUDE_PROJECT_DIR`), without `cd`, `-C`, `--chdir`, `-execdir` or `GIT_*`/`CLAUDE_PROJECT_DIR`/`HOME` settings | the check reads the env markers, so an interpreter that strips them runs setup as the human; dynamic command words (`$x setup`), `bash -c "$(…)"`-built commands, brace-expanded `{cd,…}`, `unset CLAUDE_PROJECT_DIR` and other directory-changing wrappers aren't parsed. Setup flags an uncommitted or staged human-owned file whose content isn't what it writes, but a file already committed counts as reviewed, so one the agent committed before `init` (when the guards are off) isn't flagged: a **deterrent**. CI reads the config from the base ref, so a downgrade can't open a gate |
| The first profile is set without the human (the typed `/zouj-ai-sdlc:setup <profile>`) | the prompt hook accepts only the qualified command as the *whole* prompt (a tool call can't author one), only in the session's repo (`CLAUDE_PROJECT_DIR`; unknown, it refuses; a `core.worktree` pointing git elsewhere is refused, 0007 r9), and only while nothing depends on a profile: `.aiops/config.json` is a regular file equal to the scaffold template (or there is no `.aiops/`), no artifact is Approved or Closed, and no commit on any ref carries an `AIOps-Approval:` trailer (the agent may set an artifact back to Draft, so the files alone don't prove it). It writes the template's keys plus that profile's, exactly what a terminal `setup --profile` writes into a new config. The file is committed alone, unsigned, as `chore(aiops): Setup Profile <name>` with `AIOps-Profile:` and `Set-By:` trailers, so the choice is one visible commit in the adoption PR. The agent's own paths are unchanged: its `setup`, Edit, Write and shell writes still can't touch the config. A set profile changes only in the human's terminal ([ADR 0003](adr/0003-first-profile-by-typed-setup-command.md)) | the hook can't tell who typed a prompt: Claude Code sets `CLAUDECODE` and `CLAUDE_CODE_CHILD_SESSION` for every session's hooks, a human's included. An agent that starts a session of its own (`claude -p "/zouj-ai-sdlc:setup solo"`) can set `solo` in a repo that has no profile and nothing approved, and in a fresh repo also scaffold it ([Known gaps](known-gaps.md)). CI reads the config from the base ref, so on a repo that already has one, the change still needs a reviewed PR |
| The typed setup command writes a scaffold the human didn't preview (a repo without `.aiops/`) | the command itself is the confirmation, as an approval phrase is. The hook writes only at the top of the session's git work tree, only where `scaffold_root_problem` and setup's Preflight pass, through `cli.write_file` (no links), and **only missing files**: an existing file is never changed: the reply names every kept file ("Kept existing, NOT the plugin's version", 0007 r12), and a difference in the config or settings becomes a step. Everything but the config stays uncommitted for review, and the reply lists every file. `engine.sh` lets only this exact prompt through without `.aiops/`, matched on the raw payload before python starts | the same nested-session gap as the row above ([Known gaps](known-gaps.md)); a crafted payload piped into `sdlc hook prompt` or the plugin's `hooks/engine.sh` is refused by G-GATE-07 in every repo, `.aiops/` or not (0007 r8). The profile commit holds the bytes the hook wrote (`_commit_alone(data=)`), not a re-read a racing process could change. The engine refuses a repo-local git config key outside the `approve` allow-list (a planted `core.fsmonitor`) before running any git of its own (the `git ls-files` and `rev-parse` that `engine.sh` and the root lookup run first are the same as for every hook event on main), scaffolds only from the work tree's top, and shows its result, its warnings and any human-owned file to review to the human directly (`systemMessage`, built apart from the steps, with the repo's own strings escaped: 0007 r9); a bare `/zouj-ai-sdlc:setup` previews first |
| Repo files steer what `make` runs (stack detection, 0009) | `stacks.detect` reads only top-level marker files (an explicit list: never `.env*`, `.npmrc`, `settings.xml`), no links, ≤ 1 MiB, and runs nothing. Files are opened `O_NOFOLLOW`/`O_NONBLOCK` and must be regular by their descriptor; a DTD is refused; a file that fails to parse counts as absent. Recipes are fixed templates plus a script *name* from a fixed list, never a script body. `cli.wire` refuses any recipe that isn't one safe line (no control character, not led by a tab, `-` or `@`). Recipes read back from install-state by `upgrade`/`repair` must also match the grammar detection emits (`stacks.emittable`); a failing one leaves the Makefile `modified`. Only a `setup` or `init` run by the human wires, and only a Makefile it creates or the untouched stub. Run by the agent, or as the typed setup command (prompt hook), they never wire: they list the commands (the typed reply escapes every line), and the human wires them from a terminal (review rounds 1-2) | once the human wires them, a script *named* `test` runs whatever its body says in every Stop hook, as `npm run test` would by hand: the repo's own command, which the human has had in front of them; the check keys on the env markers, so a command that strips them (an interpreter, or `env -u CLAUDECODE -u CLAUDE_CODE_CHILD_SESSION sdlc init`, which the env-marker rule doesn't refuse while the repo has no `.aiops/`) runs setup or init as the human and wires; in such a repo the agent can already write a wired Makefile directly |
| A false-positive allowance lifts a gate | `.aiops/config/allowed-commands` is human-owned (`.aiops/config*`, CODEOWNERS). Only `heuristic` rules (G-ENV-03, G-BASH-07) consult it, through `rules.allowed`: an exact, single-line, byte-equal command, one rule per entry, every other rule still evaluated; never a whole-environment dump. A symlinked file is ignored, and doctor never echoes an unrecognised line. Gate, secret, toolchain and safety rules call `block` directly and never reach it. `doctor` and `validate --ci` (head and base) reject other entries | an allowed `sudo` command can write root-owned PATH directories (`sdlc why G-BASH-07` warns) |
| The agent edits install-state to steer a lifecycle command | `.aiops/install-state.json` is in `defaults/protected-paths` and `guards.GUARDED_RE` (Edit/Write and shell writes blocked) and under CODEOWNERS. It never decides a gate (CI ignores it). Since 0012 it can only add a requirement: a `dsl` entry makes `## Domain DSL` required in a spec whose gate is closed; nothing it says lifts a check. Since 0035 its `projections` ledger names what `unbind`, `upgrade` and `repair` may change, and only narrows it ([ADR 0008](adr/0008-projection-ledger-in-install-state.md)): before anything reads or removes a recorded entry, it is checked as the engine would have written it (0035 review rounds 1-2): a known kind and harness, a dict, a relative path inside the root with no symlinked parent, a recorded name carrying `sdlc-` (Markdown: a guidance file and the v1 markers), and removal metadata (`created_dirs` above the entry's path, newline-only TOML separators, JSON parents above a recorded key, whitespace-only inner text, a boolean `created_file`); an entry that fails is refused by `unbind` with nothing written, reported `modified` by `list-installed`, and names no harness `upgrade` and `repair` project for: harness names are read only from entries that pass these checks, so an invalid entry adds no file (0038; 0037 review round 2, N-2). Recorded content whose hash differs is kept, never removed, a TOML removal must leave everything but the owned tables and newlines (a postcondition), and something on disk that the ledger doesn't record is refused. The engine's own commands write the ledger, also when the agent runs them; run by the agent, they write no human-owned, protected or locked target (`agent_may_write`) and print the human's command | none for the parsed forms; a tampered ledger can at worst aim the engine at an `sdlc-` name whose content still matches what the engine wrote |
| The agent removes the model files (`domain/*.dsl.json`) to lift the `## Domain DSL` requirement in CI (0012, 0013) | the deletion is a diff in the PR, under CODEOWNERS review; locally install-state (which the agent can't edit) keeps the requirement on. A bare `domain/` never activates the part, so a repo's own DDD folder is unaffected | `domain/` is not protected, by the human's decision, so the agent can update the model in plan Step 1 |
| `uninstall` as a deletion primitive | human-only (CLI refuses under the agent; the pre-bash guard blocks a real `uninstall`, G-GATE-07). A path is removed only if it is recorded, a scaffold path of some release, and unmodified; `.aiops/NNNN-*` and `.aiops/state` are refused whatever install-state says; removal never follows a link | a human who runs it removes the files it lists (`--dry-run` shows them) |
| The agent's `upgrade`/`repair` rewrites the CI audit, settings or locked code | run by the agent they write only what the agent could write itself (`cli._agent_blocked`: not human-owned, not protected, not code under the read-only lock) and print the human's terminal command for the rest; they run only in the session's repo (G-SCAF-01), and an inline `SDLC_HOOK_PROFILE=`/`AIOPS_INTENT=` can't lift the lock for them (the guard refuses the line; the engine judges the lock without them) | the pinned sha comes from `installed_plugins.json` or the plugin checkout, both writable by the user; it lands only in human-owned files the human reviews |
| The approval is reused after the content changes | `approved-sha256` re-closes the gate | none |
| A review becomes stale | `commit:` plus a diff check outside `.aiops/` | none |
| The agent turns Codex's guards off (0039) | `.codex/hooks.json`, `.codex/sdlc-hook.sh` and, since round 1 (R1-7), `.codex/config.toml` (where `[features] hooks = false` turns hooks off) are in `defaults/protected-paths` and `cli.HUMAN_OWNED_RE`: Edit/Write, `apply_patch` and shell writes to them are refused, and the agent's `bind codex` leaves the hook files to the human. The agent's `sdlc unbind codex` and `sdlc unbind opencode` are refused under Claude Code, Codex and OpenCode, wherever their hooks run (`G-GATE-07`, 0054; before, only under an agent marker, which Codex doesn't set). The adapter refuses a command that names `core.worktree` or builds a git config key around it (line continuations joined), which would move the top level the hooks find their launcher in (R1-4, R2-2, R3-1), and the PreToolUse and UserPromptSubmit hook commands block while `git config --get core.worktree` returns a value, however it was set (R3-2; "Left open by 0039"), and the engine's own import directory, when it isn't project code, is refused to every call (R1-9): `G-TOOL-01` for `apply_patch` and `G-TOOL-02` for shell writes since 0052, which removed `_protect_engine`'s `PATH` join (`G-TOOL-04` before). Codex pins its trust to each hook's hash, so a changed hook is skipped until the human reviews it in `/hooks` | the user's `~/.codex/config.toml` and `$CODEX_HOME/hooks.json` aren't protected (outside the repo); a hook Codex skips until reviewed doesn't run; a script the agent writes can run either `unbind`, and nothing stops it under Codex ("Left open by 0054"): CI's audit is the guarantee |
| A phrase typed into a Codex session the agent starts, or a script it writes (0039) | against a Codex agent, none: Codex sets no marker like `CLAUDECODE` that the engine could read. `/zouj-ai-sdlc:setup` isn't accepted there. Closed by 0057: the agent of any harness running the launcher itself with a made-up approval phrase, `sh .codex/sdlc-hook.sh user-prompt-submit … < payload.json`, is refused (`G-GATE-07`), under any file name. Since 0057 the launcher's prompt event also approves nothing while Claude Code's or OpenCode's marker is set, so their agents can't use `codex exec` for it either, unless they clear the marker | `codex exec "Plan Approved 0001"` reaches the prompt hook as a prompt, and a script the agent writes (an `apply_patch` Add, then `sh <script>`) can run `sdlc approve`, which the CLI refuses only under Claude Code's markers (round 1, R1-8): under `solo` either makes a well-formed approval commit ([Known gaps](known-gaps.md)). What 0057 doesn't read is under "Left open by 0057". Under `team` the role member's review is the control |
| The agent turns OpenCode's guards off (0040) | in `defaults/protected-paths` and `cli.HUMAN_OWNED_RE`, at every depth (OpenCode reads config and `.opencode/` from each directory between a session's location and the root; review round 1, R1-4): the launcher, `opencode.json` and `opencode.jsonc`, and everything in `.opencode/{plugins,plugin}/` (OpenCode loads both, `plugin/` first, and the first plugin of an id wins) and `.opencode/{agents,agent,modes,mode}/` (a later agent file of the same name appends rules after ours; R1-6). `~/.config/opencode/` is in `defaults/toolchain-paths`, refused in every repo (R1-5). Edit/Write, `patch` and shell writes to them are refused, and the agent's `bind opencode` leaves them to the human. The agent's `sdlc unbind codex` and `sdlc unbind opencode` are refused under Claude Code, Codex and OpenCode, wherever their hooks run (`G-GATE-07`, 0054). The tools that would run work outside `execute.before` (automations, other sessions, artifacts from local files) and paths on another machine are refused (R1-1 to R1-3, R1-7) | OpenCode loads a project plugin with no review step and skips one it can't load (logged, then the guards are off); a plugin the human adds that loads first, config under a `$XDG_CONFIG_HOME` other than `~/.config` or a system config directory, isn't seen; a script the agent writes can unset `OPENCODE=1` and run either `unbind` ("Left open by 0054"); CI's audit is the guarantee |
| A phrase typed into OpenCode, or the agent's `sdlc approve` there (0040) | no approval route: the adapter has no prompt hook, and `sdlc approve`, `close` and `unlock` refuse under `OPENCODE=1`, which OpenCode's shell tool sets | `OPENCODE=1` is a deterrent: a script the agent writes can unset it and approve under `solo`; under `team` the role member's review is the control |
| Codex fails open where the engine can't see (0039) | the launcher maps every failure of a guard call to exit 2, the adapter blocks every payload, tool or patch it can't read, and every call ends within 25 s (at most 1,000 patch operations, the deadline read before each judgment and in each hunk seek; round 1, R1-5), well before Codex's 60 s hook timeout; the hook matcher names every tool the adapter judges | what Codex does with a hook that times out or crashes isn't documented in a form the fixtures can prove; `write_stdin` to a shell `exec_command` started runs commands no hook sees (Codex doesn't re-run PreToolUse for it; R1-6); Codex's own read tools (`read_file`, `grep_files`, `list_dir`, if a build offers them) and hosted tools (web search, image generation) are outside the matcher, so the secret-read guard never sees them (R1-10); a launcher written before 0.8 falls back to the first `python3` on PATH when `/usr/bin/python3` is missing, as the Claude plugin's guards do, with a warning since 0053 (`sdlc repair` records an interpreter instead) |

</details>

The local guards are a **deterrent**. The hard guarantee is the CI audit and, under `team`, the role member's pull
request review it reads. Make `aiops-gates` a required status check (better: a required workflow), require CODEOWNERS
review on `.aiops/`, `/.github/` and `/.claude/`, and keep a token that can approve pull requests out of the agent's
session.

## Known gaps (intent 0006)
Found in the 0005 reviews and not yet closed, plus one accepted in the 0007 spec, four found in 0023 and one left
open by 0025 (the last entries). The 0005 ones are no weaker than 0.2.0-alpha.3; each is a form static parsing doesn't see yet. The 0007
one arrived with the typed setup command. The 0023 ones were found while moving the guards onto the core, and each is
for a later intent. 0026 closed git plumbing, the commands that move HEAD (`switch`, `checkout <branch>`, `reset`,
`revert`, ref plumbing), case-insensitive names (ADR 0005) and the environment dumps by name; what they leave open is
named in the entries of [known-gaps.md](known-gaps.md), the git routes for 0027 (stress-test decision 3), and what its
review rounds 1 to 17 left in the "Git commands" entry and the entries below it.

**At a glance.** One row per entry of [known-gaps.md](known-gaps.md), plus two design limits stated elsewhere in this
document; the entries there hold every form, example and residual.

| Gap | Scope | Impact / Mitigation |
|---|---|---|
| No approval marker under Codex | Codex CLI | `codex exec "Plan Approved 0001"`, or a script the agent writes that runs `sdlc approve`, makes a well-formed approval commit under `solo`. The `team` review is the control |
| No approval route under OpenCode | OpenCode | Approvals only by `sdlc approve` in the human's terminal; `OPENCODE=1` is a deterrent a script can unset. The `team` review is the control |
| Git config keys and variables | gate guard, git | Keys and config files the guard doesn't read can carry refspecs or programs; CI audit reads config from the base branch |
| Git commands | gate guard, git | `read-tree` then `commit`, user aliases, `update-ref -d`, `bisect` move trees or refs unjudged; CI audit |
| Downloads with an unknown name | gate guard | The written path isn't known; CI audit |
| File forms | gate guard, filesystems | `find -fprint`, `cpio`, `cp -s`, APFS/NTFS folding; guarded names are ASCII |
| Shell forms | gate guard | A few parse forms skip or merge text; CI audit |
| Subshells | gate guard | A subshell's `cd` and assignments are taken as persisting, so later targets can be judged in the wrong directory |
| Environment dumps | guard-bash | Dumps through dynamic command words; some G-ENV-05 false positives |
| A command or phrase typed into a session the agent starts | prompt hook | Under `solo` nothing bounds an approval phrase; the setup command is bounded to an unset repo; `team` review |
| The guards' quadratic regexes | guard-bash, gate guard | Seconds of cost within the 65,536-byte cap; the watchdog blocks |
| The shell scan's template and link handling | secret scan | A link to a secret directory read through the shell |
| Two pattern matchers | gate guard | The gate path still matches through `machine.globs`; switching needs a corpus of its own |
| stop-verify's loop guard matches raw text | stop-verify | Only lets through what a second stop already does |
| Archive members and incoming git | gate guard | Unbounded in size, bounded in time by the watchdog |
| Left open by 0026's review rounds 1–18 | gate guard, guard-bash | Parse forms, git routes and `/proc`/descriptor routes, most also on `main`; CI audit |
| Left open by 0027 | gate guard | Extra readings cover the pinned forms only |
| Left open by 0028 | tests | Test helpers only; no guard decision |
| Left open by 0029 | G-GATE-08 | A review through `curl`, an interpreter or unparsed `gh` forms; keep a reviewing token out of the session |
| Left open by 0030 | GitLab audit | Unparsed `glab` forms, environment-set CI variables, version-time heads; policy job and restricted variables |
| Left open by 0035 | projection engine | Narrowing-only ledger quirks and a check-then-write race |
| Left open by 0036 | canonical sources | Leftover directories and harness-specific wording |
| Left open by 0037 | projections | Claude-specific prose in shared `.agents/`; user-only skills an agent may start there unguarded |
| Left open by 0038 | contracts, install-state | Deny-list contract check; hand-written ledger entries; CODEOWNERS |
| Left open by 0039 | Codex adapter | Shell `apply_patch`, `core.worktree`, nested repositories, `write_stdin`, read tools outside the matcher |
| Left open by 0048 | audit log | A local record, not evidence: an interpreter can change it; secret file names and a hung network disk |
| Left open by 0040 | OpenCode adapter | Refused loose edits and tools, unlisted config locations, link renames, no live OpenCode CLI in CI |
| Left open by 0052 | engine roots, engines record, G-GATE-07 | Project-code venvs, interpreter writes to the record, fixed record path, narrowed prefixes, the narrowing's lexical paths, two kept false positives |
| Left open by 0053 | launchers, `bind`/`repair`, engines record | A terminal the agent answers under Codex, package managers, clones before `sdlc repair`, `make dev`, the `/tmp` marker, G-ENV-06's false positives |
| Left open by 0054 | G-GATE-07, `unbind` | A script or a hidden form that runs `unbind`, which nothing stops under Codex; refused mentions; `unbind claude` until F5 |
| Left open by 0055 | G-GATE-07, printed commands | A script, or a hidden form the text check doesn't read, that runs `approve`, which nothing stops under Codex; hidden forms of `uninstall`; refused mentions. Closed by 0056: the alias `prompt`, a variable after a hidden `sdlc`, and three printed paths to `bin/sdlc` |
| Left open by 0056 | G-GATE-07, the Codex launcher, printed commands | An older `sdlc`, whose alias `prompt` checks no marker, run by a script or a form the text check doesn't read; more refused mentions, and wrappers such as `sdlc 2>/dev/null "$@"`; the printed line without a system Python 3.9, or for an engine inside the project. Closed by 0057: the agent running `.codex/sdlc-hook.sh` by hand, and `pipx run zouj-ai-sdlc` |
| Left open by 0057 | G-GATE-07, the Codex prompt event | The launcher's prompt event, or `pipx run zouj-ai-sdlc approve`, in a script or a form the text check doesn't read, which nothing stops under Codex; the marker check, which a cleared marker, an older engine or a Codex that doesn't pass it on gets round; more refused mentions; no live Codex run |
| Left open by 0059 | the version check | A 0.7.x launcher with a 0.7.x engine, two builds with the same version number, or a false version written by a script: none is seen. An installed 0.7.x engine's `sdlc upgrade` still puts older files back. No live Codex or OpenCode run |

**Detailed gap notes (by intent):** [known-gaps.md](known-gaps.md).

## Approval isolation
Since 0.5.0 nothing on the developer's machine signs an approval ([ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)).
An approval is only as strong as the human step behind it, from strongest to weakest:
1. **`team`: a pull request review by a member of the gate's role.** It is made in the forge by a GitHub login,
   outside the machine the agent runs on, and CI reads it with the workflow's token against the target branch's
   `team.roles`. What it depends on: the role list (CODEOWNERS on `.aiops/config*`), the forge's authentication, and
   the agent having no token that can review. G-GATE-08 refuses the agent's `gh` forms; a token in the agent's
   environment used through `curl` or an interpreter isn't parsed, so keep one out of its session (a fine-grained
   token without pull-request write, or `gh` logged in as a bot account). On GitLab (0030) the proof is a merge
   request approval by a username in the role, read with a `read_api` token (`GITLAB_TOKEN`), and G-GATE-08 refuses
   the agent's `glab` forms the same way.
2. **`solo`: the typed phrase, or `sdlc approve` in your own terminal.** A tool call can't author a prompt, and the
   CLI refuses under the agent's markers, so the approval commit is the human's act; but an agent-started session
   can type a phrase too ([Known gaps](known-gaps.md)), and CI checks only the commit's structure.

Under both, approve in a checkout whose repo-local config you trust: `approve` refuses one outside its allow-list,
runs `/usr/bin/git` and `python3 -I`, guards the installed plugin, and builds the commit with plumbing. Anything
running as you can still change your global git config or put a program earlier on your PATH; under `team` that can
forge an approval commit but not the review CI requires.

## Limits and decisions
- Claude Code: plugins can't ship permission rules (plugin `settings.json` supports only `agent` and
  `subagentStatusLine`), so unattended state 4 needs allow-rules in the repo's `.claude/settings.json`
  (`.aiops/README.md`).
- Claude Code: its own Plan mode is optional. The engine's read-only lock *is* the programmatic plan state, under
  every harness.
- Codex CLI and OpenCode: their limits (trust and hook review, no approval marker, no approval route under OpenCode,
  a plugin OpenCode skips) are in the [threat model](#threat-model)'s 0039 and 0040 rows and in "Left open by 0039"
  and "Left open by 0040" under [Known gaps](known-gaps.md).
- Claude Code: the marketplace plugin is today's route. Under ADR 0010 `sdlc bind claude` replaces it (F5), and the
  plugin is removed at 1.0 (F6) ([distribution model](#distribution-model-target-adr-0010)).
- Gate approvals are per artifact. A second (tech-lead) approval for `risk: high` specs is an open question (`.aiops/0001-*/spec.md`).
