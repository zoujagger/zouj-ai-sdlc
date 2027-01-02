# zouj-ai-sdlc

> **Status: 0.7.4.** The gates, the guards and the artifact formats are stable within 0.7.x; the
> [CHANGELOG](CHANGELOG.md) names every change. Feedback welcome.

<p align="center"><img src="docs/demo/demo.gif" alt="Claude blocked before a plan, a human approves each gate, Claude runs TDD" width="900"></p>

**Demo:** Claude is blocked from writing code before a plan exists. The human opens each gate by typing `Intent Approved 0001`,
`Spec Approved 0001` and `Plan Approved 0001`, and Claude then runs TDD to a green `make check` and a review.

**Coding agents skip steps.** They write code before anyone agreed on what to build, approve their own plans, and
call work done when the tests are red. Instructions in a prompt ask them not to; nothing stops them.

zouj-ai-sdlc is a deterministic, local-first, fail-closed AI SDLC governance engine with native adapters for Claude
Code, Codex CLI and OpenCode, and a standalone CLI. It ships as a [Claude Code](https://code.claude.com) plugin, as
the hooks and plugin `sdlc bind` installs for Codex CLI and OpenCode, and as the `sdlc` command, and brings structure,
discipline, and verifiable controls to AI-assisted software development.

```mermaid
flowchart LR
    H["Claude Code · Codex CLI<br/>OpenCode"]
    A["Native Adapters"]
    G["Fail-Closed Core<br/><i>guards & state machine</i>"]
    CLI["Standalone CLI<br/><i>(human-only approvals)</i>"]
    S[("Local Git &<br/>.aiops/")]

    H --> A --> G --> S
    CLI --> G
```
The layers, the adapters and what each harness enforces: [architecture](docs/architecture.md).

It orchestrates the software development lifecycle through a deterministic state machine backed by Markdown
artifacts versioned in Git. Each stage builds on validated outputs from the previous one, while human approval gates
control critical transitions. Hooks enforce workflow constraints and provide guardrails that help agents follow the
defined engineering process, rather than relying solely on prompt instructions or model compliance.

Combining Specification Driven Development (SDD), TDD workflows, small planned steps, continuous validation, and
fresh-context review, zouj-ai-sdlc aims to make AI-assisted software development more predictable, traceable, and
auditable.

- **Category:** a deterministic AI SDLC governance engine: its core decides each guarded tool call from the artifacts,
  the rules and the call, never from the model's judgment.
- **Current implementation:** three native harness adapters around one `sdlc` engine (Python, stdlib only, no
  third-party packages): the Claude Code plugin (skills, agents and hooks), the Codex CLI hooks and the OpenCode plugin
  that `sdlc bind` installs. Gemini CLI gets guidance only (advisory).
- **Core mechanism:** a deterministic state machine whose state is derived on every call from Markdown artifacts and
  Git, never stored.
- **Engineering practices:** specification-driven development; a test-first step for each planned change (proof test,
  see it fail, code, green); `sdlc validate` on every artifact edit, and `make check` when the agent session stops with
  uncommitted changes (OpenCode's `idle` hook warns only); a review skill that runs fresh-context reviewer agents; and a
  human in the loop at every gate ([details](docs/sdlc.md#engineering-practices)).
- **Workflow model:** Anthropic's *AI-Native SDLC Playbook* ([playbook mapping](docs/sdlc.md)).
- **Objective:** more predictable, traceable and auditable AI-assisted development; the local hooks are a deterrent,
  not a sandbox, and the approval audit in CI is the hard guarantee ([what is enforced](docs/enforcement.md)).

```mermaid
flowchart TD
  A["1 BRAINSTORMING<br/>intent.md"] -->|"✋ Intent Approved NNNN"| B["2 SPECIFICATION<br/>spec.md"]
  B -->|"✋ Spec Approved NNNN"| C["3 PLAN · code read-only<br/>plan.md"]
  C -->|"✋ Plan Approved NNNN"| D["4 EXECUTION · autonomous TDD<br/>code + tests"]
  D -->|"all steps [x]"| E["5 PRE-REVIEW<br/>review.md + pr.md"]
  E -->|"CHANGES_REQUESTED"| D
  E -->|"✋ the human merges"| F(["DONE"])
```

**Main features**
- **The governance core (hexagonal).** One port, `core.decide(ToolCall) -> Decision`. An adapter per coding agent turns
  its hook payload into a `ToolCall` and the `Decision` back into the agent's allow or block:
  `lib/sdlc_engine/adapters/claude_code.py`, `adapters/codex.py` and `adapters/opencode.py`, while the rules never read
  a harness payload
  ([ports and adapters](docs/architecture.md#the-governance-core-ports-and-adapters)).
- **Human-in-the-loop gates.** intent → spec → plan → implement → review: a gate opens on the human's typed phrase or
  `sdlc approve`, the human merges, and code is read-only until the plan is approved ([state
  machine](docs/state-machine.md)). Under `team`, CI accepts an approval only with a pull request review (or a GitLab
  merge request approval) by a member of the gate's role, and the agent can't give one (G-GATE-08); under `solo`, a
  session the agent starts could type a phrase too ([known gaps](docs/architecture.md#known-gaps-intent-0006)).
- **The test lock (TDD).** Each plan step runs proof test, see it fail, code, green. `/zouj-ai-sdlc:fix` locks the
  approved failing test, and `guard-tests` refuses edits to the locked test files until the fix is green
  (`G-TEST-01`, `G-TEST-02`; [the rules](lib/sdlc_engine/resources/defaults/rules.md)).
- **Fail closed.** A guard that can't decide blocks: a crash, unreadable hook input, an unusable pattern list, a bound
  reached or a missing python3 is a `G-FAIL-01`…`G-FAIL-06` block that says why and what to do
  ([what is enforced](docs/enforcement.md)).

## Start using
Start from what you're doing. Every route runs the same playbook workflow, with a human at every gate.
`/zouj-ai-sdlc:<id>` is the Claude Code command; Codex CLI and OpenCode use the projected `sdlc-<id>` skills or the
standalone `sdlc` CLI.

| You want to… | Run | Playbook stage |
|---|---|---|
| Try the workflow first | a throwaway repo: see **Just looking?** under Quick start | (any, risk-free) |
| Set up this repo | type `/zouj-ai-sdlc:setup solo` (or `team`) | (once per repo, before the loop) |
| Build a feature or change | `/zouj-ai-sdlc:intent "<need>"` → spec → plan → implement | Plan → Design → Build |
| Fix a bug | `/zouj-ai-sdlc:fix "<bug>"` (failing test first) | Test |
| Act on an alert or issue | `/zouj-ai-sdlc:triage alert:<metric>` → a new intent | Maintain → Plan (a new intent) |
| Get a branch reviewed | `/zouj-ai-sdlc:review`, then `/zouj-ai-sdlc:pr` | Deploy: AI review |
| See where you are and what's next | `/zouj-ai-sdlc:status` | any |
| Upgrade, repair or remove the setup | `sdlc list-installed`, then `sdlc upgrade`, `repair` or `uninstall --dry-run` | Maintain |
| Understand a block | `sdlc why <id>` (the id is in `BLOCKED [G-…]`) | any |
| Run a human-only command in your own terminal | `sdlc where` prints the whole command to paste | any |
| Not sure | `/zouj-ai-sdlc:help-me "<what you want>"` | any |

All commands: [COMMANDS-QUICK-REF.md](COMMANDS-QUICK-REF.md). Stuck? [TROUBLESHOOTING.md](TROUBLESHOOTING.md) or
`sdlc feedback`.

## Quick start
Requirements for every route: `git`, `make` and `python3` ≥ 3.9 (stdlib only). Each harness has its own route below;
all of them run the same engine and the same gates, and a repo can use more than one.

### Claude Code (plugin)
Requires Claude Code ≥ 2.1. Install the plugin once (A or B), then configure each repo that should use it.

**A. Marketplace (recommended).** Installs a pinned release; Claude Code keeps it in its plugin cache.
1. Start Claude Code anywhere and add the marketplace at a release tag:
   ```text
   /plugin marketplace add zoujagger/zouj-ai-sdlc@v0.7.4
   ```
2. Install the plugin from it:
   ```text
   /plugin install zouj-ai-sdlc@zouj
   ```
   From a terminal instead:
   ```bash
   claude plugin marketplace add zoujagger/zouj-ai-sdlc@v0.7.4
   claude plugin install zouj-ai-sdlc@zouj
   ```
3. Restart Claude Code and check it's enabled: `/plugin list` shows `zouj-ai-sdlc@zouj`.

**B. From a clone of the repository.** For trying a branch, contributing, or a machine without marketplace access.
1. Clone it and check out a release tag:
   ```bash
   git clone https://github.com/zoujagger/zouj-ai-sdlc.git ~/src/zouj-ai-sdlc
   git -C ~/src/zouj-ai-sdlc checkout v0.7.4
   ```
2. Either load it for one session, from your project:
   ```bash
   cd ~/code/my-app
   claude --plugin-dir ~/src/zouj-ai-sdlc
   ```
   or install it for good, using the clone as a local marketplace (in Claude Code):
   ```text
   /plugin marketplace add ~/src/zouj-ai-sdlc
   /plugin install zouj-ai-sdlc@zouj
   ```
3. To move to a newer release later: `git -C ~/src/zouj-ai-sdlc fetch --tags && git -C ~/src/zouj-ai-sdlc checkout
   <tag>`, then `/plugin marketplace update zouj` if you installed it from the local marketplace.

**Configure a repo** (with either install). In a git repo with at least one commit, start `claude`, then:
1. Optional: type `/zouj-ai-sdlc:setup` alone to check the prerequisites and preview every change.
2. Type the setup command as your whole prompt, with a profile (`solo` or `team`, table below):
   ```text
   /zouj-ai-sdlc:setup solo
   ```
   It writes the core scaffold (missing files only), sets the repo's first profile and commits `.aiops/config.json`
   alone. Claude can't do this step for you.
3. Review the files the reply lists, then commit them with the command it gives, for example:
   ```text
   ! git add -A && git commit -m "chore: adopt zouj-ai-sdlc (profile solo)"
   ```
4. Wire the Makefile contract if the reply lists commands for your stack. Run this in your own terminal, or paste the
   whole command from the reply:
   ```bash
   /usr/bin/python3 -I <plugin>/bin/sdlc setup --stack auto --yes
   ```
5. Check and start: `/zouj-ai-sdlc:status` shows the state card, then
   `/zouj-ai-sdlc:intent "add a health endpoint"` starts your first intent.

**C. For a team, declaratively.** Commit this to `.claude/settings.json` (setup writes it), and Claude Code offers
the plugin to everyone who opens the repo:
```json
{
  "extraKnownMarketplaces": {
    "zouj": { "source": { "source": "github", "repo": "zoujagger/zouj-ai-sdlc", "ref": "v0.7.4" } }
  },
  "enabledPlugins": { "zouj-ai-sdlc@zouj": true }
}
```

> **What you trust:** enabling the plugin trusts github.com/zoujagger/zouj-ai-sdlc at that ref. Its hooks run as you
> on every tool call, so every command here pins a release tag. Official sources only: this repository and the
> plugin id `zouj-ai-sdlc@zouj`.

**Just looking?** Try it in a throwaway repo:
`mkdir /tmp/sdlc-try && cd /tmp/sdlc-try && git init -q && git commit -q --allow-empty -m init`, start `claude` there
and type `/zouj-ai-sdlc:setup solo`. Commit the scaffold with the command the reply gives
(`git add … && git commit -m "chore: adopt zouj-ai-sdlc (profile solo)"`). Then run
`/zouj-ai-sdlc:intent "greet people in French"`, walk the five states, and delete the directory.

Known gaps: the [threat model](docs/architecture.md#threat-model) and the
[known gaps](docs/architecture.md#known-gaps-intent-0006) (the Claude Code rows and entries).

<a id="codex-hooks"></a>
### Codex CLI (hooks)
Requires Codex CLI with hooks, a trusted project whose hooks you review in `/hooks`, and the engine where the launcher
finds it (below). Set the repo up from your own terminal with the [standalone CLI](#standalone-cli), or with
`/usr/bin/python3 -I <plugin>/bin/sdlc` from a plugin install: `sdlc setup --profile solo --yes` (or `team`), commit
the scaffold, then `sdlc bind codex`.

In a repo with `.aiops/`, `bind codex` also installs the guards for Codex:
- **`.codex/hooks.json`** gets three matcher groups beside your own: `PreToolUse` for shell, `apply_patch` and MCP
  calls (the same rules as Claude Code's guards; every error blocks), `UserPromptSubmit` (`Intent|Spec|Plan Approved
  NNNN` typed as your whole prompt approves, as in Claude Code; `/zouj-ai-sdlc:setup` doesn't work there), and `Stop`
  (`make check`). Each handler's `statusMessage` starts with `sdlc-`. Your own groups, `.codex/config.toml` and
  `.codex/agents/` are never written.
- **Limits.** Codex sets no `CLAUDECODE` equivalent, so the engine can't tell the agent's commands from yours: a script
  the agent writes can run `sdlc approve` under `solo`, and a phrase typed into a session it starts (`codex exec`)
  approves. CI's approval audit, and under `team` the role member's review, are what hold.
- **Start Codex from a terminal of your own.** In a Codex started from inside Claude Code or OpenCode, a typed phrase
  approves nothing, as their agent could have started it; the message says so. `sdlc approve` in your own terminal works.

<details>
<summary>Technical details & limits</summary>

- **`.codex/sdlc-hook.sh`** is the launcher those groups run. It runs the engine that bound it: `sdlc bind` writes that
  engine's Python, directory and version into it, and neither `ZOUJ_SDLC_LIB`, `PATH` nor the working tree's `lib/`
  changes that. Install the engine outside the project (`uv tool install` or a virtualenv;
  for a `pip install --user` one, `sdlc` asks you to type `record` first). The launcher and `.codex/hooks.json` are
  git-ignored, so run `sdlc repair` in your own terminal after cloning or upgrading the engine
  ([install guide](docs/install.md#bind-codex-or-opencode-to-an-engine)). A guard call the launcher can't run is
  blocked (`G-FAIL-04`); the prompt and stop hooks then only warn.
- **Trust.** Codex runs a project's hooks only once the project is trusted and you review them in `/hooks`, and it pins
  that trust to each hook's hash: a hook that `sdlc upgrade` or `sdlc repair` changes is skipped until you review it
  again, and `bind`, `upgrade` and `repair` say so. The hooks are a guardrail; CI's approval audit is
  the hard guarantee.
- **Yours to change.** Both files are human-owned (`defaults/protected-paths`), and so is `.codex/config.toml`, where
  `[features] hooks = false` would turn every hook off (bind never writes it): run by the agent, `bind codex` writes
  everything else and prints your terminal command for the two files. The agent's `sdlc unbind codex` and
  `sdlc unbind opencode` are refused under Claude Code, Codex and OpenCode, wherever their hooks run (`G-GATE-07`):
  run them in your own terminal.
  A script the agent writes can still run them, and under Codex nothing stops it.
- **More limits.** Commands fed to a running shell with `write_stdin` reach no hook, and neither does any tool outside
  the matcher (Codex's own read tools, if a build has them). The adapter is tested with documentation fixtures from
  Codex's hooks page; no live Codex CLI runs in CI. CI's approval audit, and under `team` the role member's review, are
  what hold.
- **Unbind before downgrading.** An engine older than 0039 can't read the hook entries in install-state, so it refuses
  `unbind codex`: run `sdlc unbind codex` before you move to an older release.

</details>

Known gaps: "Left open by 0039" in [docs/architecture.md](docs/architecture.md#known-gaps-intent-0006), and the
Codex rows of its threat model.

<a id="opencode-plugin"></a>
### OpenCode (plugin)
Requires OpenCode v2.6.6 (it loads project plugins from `.opencode/plugins/`) and the engine where the launcher finds
it (below). Set the repo up from your own terminal as for Codex (`sdlc setup --profile solo --yes`), commit the
scaffold, then `sdlc bind opencode`.

In a repo with `.aiops/`, `bind opencode` also installs the guards for OpenCode, written for OpenCode v2.6.6's plugin
API (the source at that tag is what the adapter was checked against):
- **`.opencode/plugins/sdlc-zouj.ts`** is a local plugin with no npm dependency (its one import is
  `node:child_process`). Its `tool.execute.before` hook sends every tool call, Code Mode's inner calls included, to the
  launcher and refuses the call unless the engine allows it (the same rules as Claude Code's guards and gate guard;
  `adapters/opencode.py`). A launcher that fails, is missing, is killed or takes over 25 s refuses the call
  (`G-FAIL-04`).
- **No approvals.** Approvals typed in OpenCode are not accepted, and `sdlc approve`, `close` and `unlock` refuse under
  `OPENCODE=1` (set by OpenCode's shell tool): run them in your own terminal. `OPENCODE=1` is a deterrent only, since a
  script can unset it; CI's approval audit is the hard guarantee.
- **The idle check.** When a session goes idle the plugin runs `make check` and can only warn, in OpenCode's log; it
  never stops a turn.
- **Limits.** OpenCode loads project plugins with no review step, and a plugin it can't load it skips, with the guards
  then off: check OpenCode's log after each start and upgrade.

<details>
<summary>Technical details & limits</summary>

- **Which tools are judged.** Shell, `edit`, `write`, `patch`, `read`, `grep` and `glob` are judged, an MCP tool goes
  through the deploy guard, OpenCode's tools that read or ask nothing risky are allowed, and the tools the engine can't
  follow are refused: `cd`, moving or creating sessions and prompting another session, creating or removing worktrees,
  copying to other machines, automations (their shell actions run outside the hook), artifacts built from local files,
  and image or video generation. Of the built-in browser tools, `files_upload` and `files_drop` are refused (they send
  local files to a page), a file `tabs_open` or `navigate` would show (a `path`, or a `file:` or `workspace:` address,
  decoded) is judged as a read, and the rest are allowed. A path or `workdir` on another machine (`local:/x`, as
  OpenCode reads one) is refused. Paths are placed as OpenCode places them: `~` and `~/…` are in the home directory, any
  other `~name` is a relative name, and `..` is folded before links are followed; where the guards would read a path
  otherwise, they are given OpenCode's absolute one. A shell `workdir` outside an initialized repo is refused, since the
  gates find the repo from the command's directory. An `edit` is judged only when its `oldString` is in the file
  verbatim; OpenCode's looser matches are refused.
- **`.opencode/sdlc-hook.sh`** is the launcher. Like Codex's, it runs the engine that bound it, and it and the plugin
  file are git-ignored: run `sdlc repair` after cloning or upgrading the engine.
- **`.opencode/agents/sdlc-<id>.md`** are the engine's 12 role contracts as OpenCode agents, whose `permissions` keep
  each contract's scope: every agent but the implementer denies every tool first, then allows only what its contract's
  capabilities name (`read`, `grep`, `glob`, and `edit` for writers) and its listed commands, so a read-only reviewer
  can't edit, delegate or start a session.
- **Yours to change.** In the repo, `defaults/protected-paths` makes these human-owned at every depth: the launcher
  (`.opencode/sdlc-hook.sh`), `opencode.json` and `opencode.jsonc` (in the root, in `.opencode/` and in any
  subdirectory, where OpenCode also reads them), and everything in `.opencode/plugins/`, `.opencode/plugin/`,
  `.opencode/agents/`, `.opencode/agent/`, `.opencode/modes/` and `.opencode/mode/` (OpenCode loads plugins and agents
  from all six, and a later agent file of the same name adds rules after ours). Outside it, `defaults/toolchain-paths`
  refuses in every repo `~/.config/opencode/` (your OpenCode config and plugins) and, in any directory above the repo
  (OpenCode reads them up to `/`), `opencode.json`, `opencode.jsonc` and a whole `.opencode` folder, so moving or
  linking one there is refused too. That list applies to shell writes in every session, Claude Code's included, anywhere
  outside an initialized repo: in a repo without `.aiops/`, a shell write to any of its own `opencode.json` files or
  into its own `.opencode/` is refused as well (an Edit or Write there passes). Run by the agent, `bind opencode` writes
  the skills and prints your terminal command for the rest, and its `sdlc unbind opencode` is refused, as for Codex.
  Bind never writes `opencode.json`, your own plugins or your own agents.
- **More limits.** A plugin you add that loads before ours, OpenCode config under a `$XDG_CONFIG_HOME` other than
  `~/.config`, or an OpenCode release after v2.6.6 that changes the plugin API, is outside what the engine checks.
  `webfetch`, `websearch` and the browser's web pages are not guarded, and neither are commands you run in your own
  shell. The adapter is tested against fixtures read from OpenCode's source; no live OpenCode CLI runs in CI.

</details>

Known gaps: "Left open by 0040" in [docs/architecture.md](docs/architecture.md#known-gaps-intent-0006), and the
OpenCode rows of its threat model.

### Standalone CLI
The `sdlc` command is the engine on its own, without a harness: every lifecycle command (state cards, drafts,
validation, setup, bind, upgrade) and the human-only ones (`approve`, `close`, `unlock`, `uninstall`) in your own
terminal. Inside Claude Code it is on PATH through the native Claude Code plugin; elsewhere, install the packaged
CLI from PyPI (v0.7.4 is published there), pinned to an exact version.

**With [uv](https://docs.astral.sh/uv/) (recommended).** Install the command, or run it once without installing:
```bash
uv tool install zouj-ai-sdlc==0.7.4
uvx --from zouj-ai-sdlc==0.7.4 sdlc --help
```

**With pip, in a virtualenv** (Debian and Ubuntu need the `python3-venv` package first):
```bash
python3 -m venv ~/.venvs/sdlc
~/.venvs/sdlc/bin/python -m pip install zouj-ai-sdlc==0.7.4
~/.venvs/sdlc/bin/sdlc --help
```

For a later release, pin its version in the same commands. CI tests these three ways of installing on
every pull request (`install-smoke` in `.github/workflows/ci.yml`).

To see which engine you have, `sdlc --version` (or `-V`) prints one line, `zouj-ai-sdlc X.Y.Z`, the same from the
plugin, the PyPI package or a clone's `bin/sdlc`; it needs no repository (0.7.1 and later).

The `sdlc` console command has the 23 public commands `sdlc --help` lists, with their flags and exit codes. Harness hook
dispatch stays in the internal `sdlc hook <event>` namespace; the direct event aliases (`pre-edit`, `pre-bash`,
`prompt`, `session-start`, `post-edit`) are gone, as announced in 0.7.0: each is now an unknown command. The Codex and
OpenCode launchers that `sdlc bind` installs run the engine you ran `sdlc bind` from ([Codex hooks](#codex-hooks)). PyPI
publication happens on a release tag, through Trusted Publishing (`.github/workflows/release.yml`).

Changing a profile later is a run in your own terminal: `sdlc setup --profile solo|team`.

### Bind repository guidance to a harness
Use `sdlc bind <harness> [--dry-run]` or `sdlc unbind <harness>` for `claude`, `codex`, `gemini`, or `opencode`.
Claude, Codex, and OpenCode guidance is written to `AGENTS.md`; Gemini guidance is written to `GEMINI.md`. Bind is
repeatable, and `--dry-run` previews changes without writing. Unbind removes only the selected managed guidance.
The engine has native support for `claude`, `codex` and `opencode`: Claude has native synchronous blocking when its
plugin hooks are installed and enabled. Codex blocks through the hooks `bind codex` installs in a repo with `.aiops/`,
once the project is trusted and the hooks are reviewed ([Codex hooks](#codex-hooks)), and OpenCode through the plugin
`bind opencode` installs there ([OpenCode plugin](#opencode-plugin)). The guidance itself, and all of Gemini's, is
advisory; it does not block tool execution. Google Antigravity CLI is planned for a later intent.

In a repo with `.aiops/`, bind also copies the engine's skills (and, for Claude and OpenCode, its agents) into the
harness's own folders, as plain files named `sdlc-<id>` and recorded in `.aiops/install-state.json`:

| Harness | Skills | Agents | Templates they reference |
|---|---|---|---|
| `claude` | `.claude/skills/sdlc-<id>/SKILL.md`, invoked as `/sdlc-<id>` | `.claude/agents/sdlc-<id>.md` | `.claude/sdlc-assets/` |
| `codex`, `gemini`, `opencode` (shared) | `.agents/skills/sdlc-<id>/SKILL.md` | none | `.agents/sdlc-assets/` |
| `opencode` | none (the shared `.agents/` skills) | `.opencode/agents/sdlc-<id>.md` | `.opencode/sdlc-assets/` |

Gemini CLI reads `.agents/skills/` itself. The skills name `AGENTS.md` as the guidance file; the `GEMINI.md` region
bind writes says that, for Gemini CLI, this means `GEMINI.md`.

Your own files there are never touched: a file you edited is kept on unbind, and a path holding content the engine
didn't write is refused. If the plugin is enabled in the same repo, each skill appears twice (`/zouj-ai-sdlc:<id>`
and `/sdlc-<id>`), and `bind claude` says so. Keep both, or run `sdlc unbind claude`. The `.claude/` folder is yours,
so the agent can't bind `claude` for you: it prints the command to run in your own terminal.
After a plugin update, `sdlc upgrade` refreshes the projected files and adds any new ones (`--dry-run` lists them).
Codex, Gemini CLI and OpenCode have no user-only skills, so their agents may start any projected skill
(`sdlc-deploy` and `sdlc-release` included) on their own, and no hook guards them there.

### Profiles
| Profile | Approval proof | For |
|---|---|---|
| `solo` | the typed phrase + its approval commit | one developer, trying it out |
| `team` | the same, plus a pull request review (or a GitLab merge request approval) by a member of the gate's role, read by CI ([approver setup](docs/approver-setup.md)) | teams, regulated or high-risk repos |

**Good to know:**
- **Profiles:** they change only how an approval is proven; every gate is the same. Choose with
  `/zouj-ai-sdlc:setup solo|team` in Claude Code, or `sdlc setup --profile solo|team` in your own terminal. Under `team`, list each gate's approvers (GitHub logins, or GitLab usernames on
  GitLab, where `sdlc init --with gitlab` adds the pipeline) in `team.roles` in
  `.aiops/config.json`; a role member then reviews the pull request that brings the approval commit
  ([approver setup](docs/approver-setup.md), [ADR 0006](docs/adr/0006-two-profiles-and-forge-attested-approvals.md)).
  No signing key is needed since 0.5.0. Under either profile you can also approve from your own terminal:
  `/usr/bin/python3 -I <plugin>/bin/sdlc approve NNNN intent|spec|plan` from a plugin install. For any
  install, `sdlc where` prints the whole command to paste before `approve`.
- **The Makefile contract:** setup detects the stack at the repo top (Java/Spring Boot with Maven or Gradle, Node,
  React, Angular, Python, Go) and wires `make check` from the repo's own commands. Only a `setup` or `init` you run
  yourself wires it. Run by Claude, or as the typed `/zouj-ai-sdlc:setup`, they list the commands and the terminal
  command that wires them, so the repo's scripts never run before you've read them. Override the guess with
  `--stack <name>`, or keep the stubs with `--stack none`. A Makefile you've edited is never changed.
- **Opt-in parts:** setup installs the core only. Add `review`, `maintain`, `deploy`, `governance`, `issues` or `dsl`
  with `sdlc setup --with <part>`. `dsl` keeps a validated, domain-neutral model of state machines, rules and
  workflows in `domain/`, and every later spec must say what it changes there; `--with all` installs every part
  but `dsl`.
- **Your own terminal:** the Claude Code plugin puts `sdlc` on PATH inside Claude Code only. In your own terminal, use
  the [standalone CLI](#standalone-cli), or the command `sdlc where` prints.
- **Without `.aiops/`:** the gates are dormant, but the safety guards are always on.

Everything else (the terminal-only install, the parts table, configuration): [docs/install.md](docs/install.md).

## How it works
| State | You run | The agent produces | Leaves the state when |
|---|---|---|---|
| 1 BRAINSTORMING | `/zouj-ai-sdlc:intent "<need>"` | a targeted clarification interview → `.aiops/NNNN-slug/intent.md` (3 to 5 outcomes; it asks you to split anything bigger) | you type **`Intent Approved NNNN`** |
| 2 SPECIFICATION | `/zouj-ai-sdlc:spec` | `spec.md`: requirements, 3 to 5 ACs, **DB schema, API contracts, security and data-leak flags**, each table and endpoint tagged `[AC-N]` | you type **`Spec Approved NNNN`** |
| 3 PLAN | `/zouj-ai-sdlc:plan` | `plan.md`: chronological file-by-file steps, risks, test definitions. **Code is read-only** | you type **`Plan Approved NNNN`** |
| 4 EXECUTION | `/zouj-ai-sdlc:implement` | per step: proof test → see it fail → code → green, on `feat/NNNN-slug`, no questions asked | every step in `plan.md` is ticked |
| 5 PRE-REVIEW | `/zouj-ai-sdlc:review` | fresh-context verifier, code-reviewer and security-reviewer → `review.md` (score /100) + `pr.md` | **you** merge (the agent can't) |

`sdlc status` (or `/zouj-ai-sdlc:status`) always shows the state, who it's waiting on, and the exact next step.
The state is **derived** from the artifacts and git, never stored. The engine doesn't run the tests: `make check` comes
from the Stop hook (on uncommitted changes) and CI ([what is enforced](docs/enforcement.md)).

**Small, reviewable specs.** `sdlc validate` warns when a spec has more than 5 ACs and refuses a draft with more than
8, so an epic gets split before it reaches you. Sections with nothing to change read `None (no changes)`, a flow or a
new table gets one Mermaid diagram (12 lines at most, checked), and stored data comes with its query patterns,
indexes and N+1 prevention. With the `dsl` part, the spec starts from the domain model (`## Domain DSL`) and the
review flags rules hardcoded outside it. Details: [docs/sdlc.md](docs/sdlc.md#keeping-the-work-reviewable).

## How it differs from prompt-only workflows
Skill and prompt workflows describe a good process and hope the model follows it. Here the process is enforced:

| | Prompt-only workflow | zouj-ai-sdlc |
|---|---|---|
| Who opens a gate | the model decides it's ready | only a human, by typing `Plan Approved NNNN` as the whole prompt |
| Enforcement | advice in the context window | hooks that block the tool call (`BLOCKED [G-…]`, `sdlc why <id>`) |
| Planning states | the model may start coding early | code is read-only until the plan is approved |
| Where state lives | the conversation | derived from Markdown artifacts and git on every call |
| Definition of done | the model says so | with uncommitted changes outside `.aiops/state/` (or a `/fix` test lock), the Stop hook runs `make check` and a failure blocks the stop (`G-STOP-01`); it's skipped on a clean tree and in the cases listed in [what is enforced](docs/enforcement.md) |
| Audit | none | CI traces every open gate to a single-file approval commit (with a role member's review under `team`) |
| Drift | a changed plan goes unnoticed | editing an approved artifact re-closes its gate |

Local hooks are a strong deterrent, not a sandbox; the approval audit in CI is the hard guarantee. Details:
[what is enforced](docs/enforcement.md) · [threat model](docs/architecture.md#threat-model).

## Lifecycle
`init` and `setup` record what they wrote, including the opt-in parts, in `.aiops/install-state.json`. After a plugin
update, `sdlc upgrade` refreshes the scaffold; `sdlc repair` restores missing files; `sdlc uninstall --dry-run` shows
what removal would delete. Your modified files are never touched. Blocked by mistake? `sdlc why <id>` explains the
rule. Details: [docs/lifecycle.md](docs/lifecycle.md).

## Develop
```bash
make check        # lint + compile + unit, hook and playbook-conformance tests
make validate     # claude plugin validate .
make dev          # claude --plugin-dir .
make evals        # behavioural evals against a live model
```
Docs: [install](docs/install.md) · [approver setup](docs/approver-setup.md) · [enforcement](docs/enforcement.md) ·
[lifecycle](docs/lifecycle.md) · [state machine](docs/state-machine.md) · [architecture](docs/architecture.md) ·
[playbook mapping](docs/sdlc.md) · [governance](docs/governance.md) · [adoption ladder](docs/adoption.md) ·
[roadmap](docs/roadmap.md) · [worked example](docs/examples/0001-csv-export/).
This repo dogfoods itself:
see [`.aiops/0001-zouj-ai-sdlc-plugin/`](.aiops/0001-zouj-ai-sdlc-plugin/).

## License and copyright
Copyright (c) 2026 Ulrich-Jagger Z.O. This copyright covers the plugin's own code and documentation, not any
third-party component.

From 0.2.0, zouj-ai-sdlc is distributed under the GNU Affero General Public License v3.0 or later
(AGPL-3.0-or-later): see [LICENSE](LICENSE). Releases up to and including 0.2.0-beta.4 were published under the MIT
License and remain available under those terms.

- **No bundled third-party code.** The engine uses only the Python standard library; tools the plugin calls (`git`,
  `make`, `python3`, `gh`, Claude Code) are installed separately under their own licenses.
- **References, not copies.** The workflow is modeled on Anthropic's *AI-Native SDLC Playbook*, and the skills
  follow the Superpowers style; neither one's text is included here. Claude and Anthropic are trademarks of
  Anthropic, PBC; this project isn't affiliated with or endorsed by Anthropic.
- **Scaffolded files** that `sdlc init` and `sdlc setup` write into a project come from `templates/` and carry no
  license or copyright header.
