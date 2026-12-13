# Security Policy

## Reporting a vulnerability
Do **not** open a public issue. Use GitHub private vulnerability reporting
(Security → Report a vulnerability) or email the maintainers listed in `.github/CODEOWNERS`.
We aim to acknowledge reports within 3 business days.

## Built-in safeguards
- **In every repo where the plugin is installed**:
  - `hooks/guard-bash.sh` blocks destructive commands, force pushes, history rewrites and secret reads.
  - `hooks/guard-files.sh` blocks writes to secret paths (`defaults/secret-paths`) and credential-looking content.
  - `hooks/guard-read.sh` blocks Read/Grep/Glob on secret files.
  - `hooks/guard-deploy.sh` keeps production behind a human gate.
- **In repos initialized with `sdlc init`**, the state-engine gates are added (`bin/sdlc hook …`):
  - the read-only lock in states 1-3
  - human-only approvals
  - `.aiops/` integrity
  - schema validation
- **Gate approvals:**
  - Each approval is a single-file commit (the artifact alone, with its digest and an `AIOps-Approval:` trailer),
    made only by the human's typed phrase or their own terminal, never co-authored by Claude. Approval commits are
    unsigned since 0.5.0 ([ADR 0006](docs/adr/0006-two-profiles-and-forge-attested-approvals.md)).
  - `sdlc validate --ci --base <target>` traces each open gate to that commit under both profiles. Under `team` it
    also needs, for each approval commit the pull request brings in, an `APPROVED` review by a GitHub login in the
    gate's role (`team.roles` in the *target branch's* `.aiops/config.json`), so a change can't vouch for itself.
  - The agent can't approve a pull request: G-GATE-08 refuses `gh pr review --approve`, `gh api` review writes and
    review mutations in every repo. `curl` and interpreters with your token aren't parsed: keep the agent's session
    away from a token that can review, and require a code owner's review in branch protection.
  - Keep `.aiops/config*` under CODEOWNERS: the role lists decide who approves.
  - Approval commits are built with git plumbing, no hooks, and only after the repo-local git config passes its
    allow-list.
- **The profile** (how an approval is proven) lives in the human-owned `.aiops/config.json`. A repo's first
  profile is set by the human typing `/zouj-ai-sdlc:setup solo|team` as their whole prompt, in the session's
  repo, only while the config is the untouched template (or there is none) and nothing is approved (no Approved or
  Closed artifact, no approval commit on any ref). In a repo without `.aiops/` the same command first writes the core
  scaffold, missing files only; this is the one prompt the hooks act on there. The config is committed alone and
  unsigned, as `chore(aiops): Setup Profile <name>`; it opens no gate, and CI reads the config from the target
  branch. Later changes are made in the human's own terminal. Known gap: a session the agent starts can type the
  command too ([ADR 0003](docs/adr/0003-first-profile-by-typed-setup-command.md)); under `team` an
  approval still needs a role member's pull request review.
- **Trust model of the plugin itself:** enabling the plugin trusts github.com/zoujagger/zouj-ai-sdlc at that ref. Its
  hooks run as the user on every tool call, and `bin/sdlc` is what the human runs to approve. The scaffold's marketplace
  snippet (`.claude/settings.json`) and the README commands therefore pin a release tag, like the CI's
  `ZOUJ_SDLC_REF`. Move to a new release through a reviewed change.
- **Consumer scaffolding:**
  - `templates/scaffold/.claude/settings.json` ships Read/Edit deny rules for `.env*`, `secrets/`, `*.pem` and `*.key`.
  - The scaffold's CI loads this plugin from a pinned ref.
- See [docs/architecture.md](docs/architecture.md#threat-model) for the threat model and the residual risks.
