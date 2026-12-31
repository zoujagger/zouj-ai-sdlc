# Commands quick reference

The Claude Code route: type `/` in Claude Code to see them. Under Codex CLI and OpenCode the same skills are the
`sdlc-<id>` skills `sdlc bind` projects into `.agents/skills/`. Each command belongs to a stage of the AI-Native SDLC
Playbook, and only a human opens a gate (✋). The engine itself is `sdlc` (see `sdlc --help`).

## Get started
| Command | What it does |
|---|---|
| `/zouj-ai-sdlc:setup solo\|team` | ✋ Typed as your whole prompt: in a repo without `.aiops/` it writes the core scaffold (missing files only), then sets this repo's **first** profile and commits `.aiops/config.json` alone. Changing it later is `sdlc setup --profile <p>` in your own terminal |
| `/zouj-ai-sdlc:setup` | Without a profile: checks prerequisites, previews every change and the gates, then asks you to type the command above. Rerunnable |
| `/zouj-ai-sdlc:init [--stack auto\|none\|python\|node\|go\|java\|react\|angular]` | The bare core scaffold, without setup's guidance |
| `/zouj-ai-sdlc:configure [solo\|team]` | Shows the profile, the team roles and installed files, previews a profile change, and hands you what applies it: `/zouj-ai-sdlc:setup <p>` for a first profile, one terminal command after that |
| `/zouj-ai-sdlc:onboard` | An interactive tour of the workflow for your role |
| `/zouj-ai-sdlc:help-me "<goal>"` | Maps what you want to do to the right command |
| `/zouj-ai-sdlc:status [id]` | Where an intent is, and the exact next step |

## The five states
| Command | State | Ends when |
|---|---|---|
| `/zouj-ai-sdlc:intent "<need>"` | 1 BRAINSTORMING → `intent.md` (3-5 outcomes; a scope check offers a split) | ✋ `Intent Approved NNNN` |
| `/zouj-ai-sdlc:spec [id]` | 2 SPECIFICATION → `spec.md` (3-5 ACs, `[AC-N]` on tables and endpoints, `None (no changes)` for untouched sections) | ✋ `Spec Approved NNNN` |
| `/zouj-ai-sdlc:plan [id]` | 3 PLAN (code read-only) → `plan.md` | ✋ `Plan Approved NNNN` |
| `/zouj-ai-sdlc:implement [id] [step]` | 4 EXECUTION, autonomous TDD | every step ticked, `make check` green |
| `/zouj-ai-sdlc:parallel <id> <steps>` | 4, independent steps in git worktrees | as above |
| `/zouj-ai-sdlc:review [id] [base]` | 5 PRE-REVIEW → `review.md` + `pr.md` | ✋ the human merges |
| `/zouj-ai-sdlc:pr [id] [base]` | 5, opens the PR from `pr.md` (never merges) | ✋ the human merges |

## Test and fix
| Command | What it does |
|---|---|
| `/zouj-ai-sdlc:fix "<bug>"` | Bug lane: a compact intent, spec and plan (three short approvals), the failing test first, test files locked |
| `/zouj-ai-sdlc:security-check [base\|path]` | A security pass over a diff or a path |

## Deploy and release
| Command | What it does |
|---|---|
| `/zouj-ai-sdlc:deploy [staging]` | Deploys to staging and prepares the production handoff. ✋ Production is a human |
| `/zouj-ai-sdlc:release [major\|minor\|patch]` | Version bump, CHANGELOG and release notes. Never tags or publishes |

## Maintain
| Command | What it does |
|---|---|
| `/zouj-ai-sdlc:triage <alert:metric \| #issue \| text>` | Read-only diagnosis and a draft intent |
| `/zouj-ai-sdlc:incident "<symptom>"` | Live incident response: triage, runbook, mitigation, timeline |
| `/zouj-ai-sdlc:postmortem "<title>"` | Blameless postmortem; actions become intents and regression evals |
| `/zouj-ai-sdlc:retro [since]` | Retrospective with the playbook's metrics |
| `/zouj-ai-sdlc:learn "<what went wrong>"` | Adds a lesson to CLAUDE.md so a mistake isn't repeated |
| `/zouj-ai-sdlc:adr "<decision>"` | An Architecture Decision Record in `docs/adr/` |

## Engine commands (terminal)
The stable CLI has 23 public commands: `sdlc status`, `sdlc next`, `sdlc new`, `sdlc draft`, `sdlc use`,
`sdlc validate`, `sdlc approve`, `sdlc close`, `sdlc lock`, `sdlc unlock`, `sdlc init`, `sdlc doctor`,
`sdlc setup`, `sdlc feedback`, `sdlc why`, `sdlc where`, `sdlc list-installed`, `sdlc repair`, `sdlc upgrade`,
`sdlc uninstall`, `sdlc bind`, `sdlc unbind`, and `sdlc hook`. Their flags and exit codes remain stable.

The retired `sdlc legacy-approvals` only prints a notice, until 0.8.0.

`sdlc hook <event>` (`pre-edit`, `pre-bash`, `prompt`, `session-start`, `post-edit`) is internal: the harnesses' hooks
call it, you don't. The deprecated direct aliases without `hook` are gone: each is now an unknown command.

| Command | What it does |
|---|---|
| `sdlc setup [--profile P] [--stack S] [--with PARTS] [--dry-run] [--yes]` | The guided setup, as above. `--stack` (default `auto`) detects the stack and, when you run it yourself, wires a new or untouched stub Makefile from the repo's own commands (run by Claude it only lists them); `--stack <name>` forces one, `--stack none` keeps the stubs. `--with` adds opt-in parts: `review`, `maintain`, `deploy`, `governance`, `issues`, `dsl`, `gitlab` (the GitLab CI audit; comma-separated, or `all`, which leaves out `dsl` and `gitlab`). It never removes one |
| `sdlc init [--stack S] [--with PARTS]` | The scaffold alone: the core files, plus the parts you name. Never overwrites a file |
| `sdlc where` | Prints the whole command to paste in your own terminal in place of `sdlc` (a Python and the engine's directory), then the human-only subcommands. Writes nothing |
| `sdlc status [--json]` · `sdlc next` | State and next step |
| `sdlc doctor` | Checks prerequisites, the profile, signing, artifacts and `allowed-commands` |
| `sdlc list-installed` | What the plugin installed here, each file `current`, `stale`, `modified`, `missing`, `unmanaged`, `dropped` or `new`, then the profile and the parts that aren't installed |
| `sdlc repair [--dry-run] [--yes]` | Restores missing managed files; never touches a modified one |
| `sdlc upgrade [--dry-run] [--yes]` | Brings the scaffold to the running plugin version: stale files replaced (diff shown), modified ones kept except the CI ref, every ref pinned to a full sha, migrations listed |
| `sdlc uninstall --dry-run` · `sdlc uninstall [--yes]` | Lists, then (✋ human only) removes, the plugin's unmodified files. Never `.aiops/NNNN-*` |
| `sdlc why <id>` | Explains a block (`BLOCKED [G-LOCK-01] …`): the reason, the stage it protects, the safe alternative, whether an allowance is possible |
| `sdlc feedback` | Issue links and a doctor summary to paste (sends nothing) |
| `sdlc --version` · `sdlc -V` | Prints the engine version, `zouj-ai-sdlc X.Y.Z`, the same on every install route; needs no repository. A flag, not a command (0.7.1 and later) |
| `sdlc approve <id> intent\|spec\|plan` | ✋ Human only, in your own terminal (refused inside Claude Code): paste the line `sdlc where` prints, then `approve …` |
| `sdlc validate [--all] [--ci --base REF]` | Schema and approval audit (what CI runs; under `team` it reads GitHub or GitLab, picked by `GITHUB_ACTIONS`/`GITLAB_CI` or `AIOPS_FORGE`). In a draft spec it also warns above 5 ACs, refuses above 8 or a ```mermaid block over 12 lines, and, with the `dsl` part, requires `## Domain DSL` |

## Harness bindings
```text
sdlc bind <harness> [--dry-run]
sdlc unbind <harness>
```

Supported harnesses are `claude`, `codex`, `gemini`, and `opencode`. Claude, Codex, and OpenCode write managed
guidance in `AGENTS.md`; Gemini writes `GEMINI.md`. Bind is idempotent and preserves text outside its managed block;
`--dry-run` shows a diff without writing. Unbind removes only the selected harness section and removes the guidance
file only when it has no user content left. Claude blocking is provided only when its native hooks are installed and
enabled. Codex, Gemini, and OpenCode guidance is advisory and does not synchronously block tool execution; in a repo
with `.aiops/`, `bind codex` also installs Codex hooks that block once the project is trusted and they are reviewed
in `/hooks` (README, "Codex hooks").
