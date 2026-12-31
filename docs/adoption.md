# Adoption ladder

The playbook's advice is to start small: pick one play, run it by hand, then codify it and automate its trigger. This
page is that advice for zouj-ai-sdlc. Each step works without the next one, and every step from 1 up runs the same
workflow with a human at every gate. There is no step without the gates.

Each harness has its own route: the native Claude Code plugin (hooks, skills and agents), or `sdlc bind codex` and
`sdlc bind opencode` in a repo with `.aiops/` for Codex CLI's hooks and OpenCode's plugin ([install](install.md)).
For terminal-only use after a tagged PyPI release, install the standalone CLI with a pinned version:
`uv tool install zouj-ai-sdlc==X.Y.Z` (or `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` to run it once), or
`pip install zouj-ai-sdlc==X.Y.Z` in a virtualenv. These invoke the same 23 public commands; harness hook events stay
under the internal `sdlc hook <event>` namespace.
`sdlc --version` (or `-V`) prints the engine version, `zouj-ai-sdlc X.Y.Z` (0.7.1 and later).

| Step | You get | You do | Move up when |
|---|---|---|---|
| 0 Plugin only | The safety guards in every repo: secret reads and writes, force-push, history rewrites, production deploys, your toolchain | Install the plugin ([README](../README.md#quick-start)). No repo is changed | You want the workflow in a repo |
| 1 `solo`, one repo | The five states and the read-only lock. An approval is the typed phrase plus its approval commit | Type `/zouj-ai-sdlc:setup solo` as your whole prompt, commit the scaffold, then `/zouj-ai-sdlc:intent "<need>"` | A second person merges your changes |
| 2 `team` | Approvals CI audits through pull request reviews: each approval commit needs an `APPROVED` review by a member of the gate's role; teammates are offered the plugin when they open the repo | In a new repo, type `/zouj-ai-sdlc:setup team`; moving up from `solo`, `<plugin>/bin/sdlc setup --profile team` in your terminal. Then fill in `team.roles` with GitHub logins (GitLab usernames on GitLab, with `--with gitlab` for its pipeline), make `aiops-gates / audit` a required check, CODEOWNERS on `.aiops/` ([branch protection](../templates/scaffold/docs/branch-protection.md)) | The repo is regulated or high-risk |
| 3 `team` + the loop | Org-wide settings, and the Maintain loop feeding new intents | `<plugin>/bin/sdlc setup --profile team --with maintain` in your terminal, managed settings ([governance](governance.md#org-level-enforcement)), real queries in `ops/bands.yaml` | — |

The typed `/zouj-ai-sdlc:setup <profile>` sets a repo's **first** profile. Changing one that is set is a run in your own terminal:
`sdlc where` (in Claude Code) prints the whole command to paste in place of `<plugin>/bin/sdlc`.

## Bind a repository to a harness
Use `sdlc bind <harness> [--dry-run]` to add or refresh guidance, and `sdlc unbind <harness>` to remove only that
harness's managed section. The initial ids are `claude`, `codex`, `gemini`, and `opencode`; Claude, Codex, and
OpenCode target `AGENTS.md`, while Gemini targets `GEMINI.md`. Dry-run prints a preview and does not write. The
Claude binding describes synchronous blocking only when native plugin hooks are installed and enabled. Codex,
Gemini, and OpenCode guidance is advisory and does not block tool execution; in a repo with `.aiops/`, `bind codex`
also installs Codex hooks that block once the project is trusted and they are reviewed in `/hooks`.

## Step 0: try it without touching a real project
The README's **Just looking?** recipe walks the five states in a throwaway repo under `solo`. It takes one terminal
line to create the repo, then a few prompts, and you delete the directory afterwards.

## Step 1: what to wire first
- **`make check`.** The scaffold's Makefile targets print `not configured` and count as a pass until you wire them
  (`sdlc init --stack python|node|go` fills in a preset). State 4 proves nothing until `make check` checks something.
  `sdlc doctor` lists the unwired targets.
- **CLAUDE.md.** Add your stack and conventions under "Project notes", and keep the file to about a page.
- **One policy.** Replace the defaults in one `policy-*` skill with your organization's rule, starting with the one
  your reviews cite most.

## The workflows the scaffold adds
Setup installs the core scaffold, and the rest arrives by part when you ask for it
(`sdlc setup --with <part>[,<part>…]`, or `--with all`, every part but `dsl`):

| Part | Workflows | Needs | Add it at |
|---|---|---|---|
| core (always) | `aiops-gates.yml`, `ci.yml` | nothing | step 1: these are the audit and your checks |
| `review` | `claude-pr-review.yml`, `claude.yml` | `ANTHROPIC_API_KEY` (or the Claude GitHub App) | step 2, once the secret is set |
| `issues` | `claude-issue-triage.yml`, the issue forms | the secret, for triage | step 2 |
| `governance` | none: policy examples, branch-protection notes, `docs/adr/`, Dependabot | nothing | step 2 |
| `deploy` | `deploy.yml`, `claude-release-notes.yml` | `make deploy` wired, GitHub Environments `staging` and `production` | when you deploy from CI |
| `maintain` | `claude-maintain.yml` (every 30 minutes), `claude-scheduled-scan.yml` (weekly) | the secret, and real metric queries in `ops/bands.yaml` | step 3 |
| `dsl` | none: `validate-dsl` runs inside `make check` | a team that wants domain-first specs; every later spec needs `## Domain DSL` | when you model the domain |

`--with` only adds, and `sdlc list-installed` ends with the parts you don't have. A repo set up before
0.2.0-beta.1 has every part except `dsl`, which is only ever installed by name. To hold a workflow back there without deleting it, disable it on GitHub:
`gh workflow disable claude-maintain.yml`. A deleted file of an installed part shows as `missing` in
`sdlc list-installed`, and `sdlc repair` would restore it.

## Step 3: close the loop
1. Add the part if the repo doesn't have it (`sdlc setup --with maintain`), point one metric in `ops/bands.yaml` at
   your monitoring system and let it collect a baseline.
2. Enable `claude-maintain.yml`. A band 2 breach opens a PR with a draft `intent.md` for the service owner to triage.
3. Turn each production incident into a regression eval (`/zouj-ai-sdlc:postmortem`).
