# ADR 0006: Two profiles, and approvals attested by the forge

- Status: Accepted
- Date: 2026-12-13
- Deciders: zoujagger (intent 0029 spec gate)
- Supersedes in part: [ADR 0003](0003-first-profile-by-typed-setup-command.md) (its list of three profiles and the
  signing it assumed under `team` and `strict`)

## Context
Up to v0.4.4 a governance profile (`solo`, `team`, `strict`) decided how a human approval was proven, and the proof
was a local SSH signature: `sdlc approve` signed the approval commit with `git commit -S`, `doctor` and `approve`
enforced a key policy (`approval_key_policy`: a passphrase key not in ssh-agent, or an `sk-` key needing a touch), and
CI verified each signature against `.aiops/config/allowed-signers` read from the target branch, with
`.aiops/config/legacy-approvals` for older unsigned commits.

That proof was expensive and weaker than it looked. Every approver needed a dedicated key, its fingerprint in a
human-owned list and an ssh-keygen that `approve` could trust; a passphrase prompt sent `team` users back to a
terminal for every gate. And the key ran as the same OS user as the agent: the threat model already conceded that
only a separate OS user or a clean clone held against a hostile agent (architecture.md, Approval isolation). The
forge, meanwhile, already authenticates people: a pull request review is made by a GitHub login, outside the
developer's machine, and branch protection can require it.

## Decision
1. **Two profiles.** `solo` (one developer) and `team`. `strict` is removed: `setup` refuses it, and a config that
   still says `strict` reads as `team` with a `doctor` warning.
2. **No local signing.** Approval commits are unsigned under both profiles; `approve` keeps its other checks (the
   typed phrase or a terminal outside the agent, the repo-local git config check, a single-file commit with the
   body's digest and the `AIOps-Approval:` trailer, never co-authored by Claude). `allowed-signers`,
   `legacy-approvals`, `require_signed_approvals`, `approval_key_policy` and `sdlc legacy-approvals` go.
3. **`solo`** is audited structurally: each open gate traces to its approval commit (single file, digest, trailer,
   not agent-authored).
4. **`team`** adds forge attestation: for each approval commit a pull request brings in, CI needs an `APPROVED`
   review by a GitHub login listed in that gate's role, `team.roles.<intent|spec|plan>` in `.aiops/config.json`
   **read from the target branch**, at a head that contains the commit. A login's deciding review is its latest that
   isn't a comment; bots never count; a push event uses the merged pull request. `team.roles.prod-deploy` is
   documented and shown by `doctor`, not audited (GitHub Environment reviewers enforce it).
5. **`ForgeAdapter`** (`core/contracts.py`) is what the audit reads: `trust` (config and roles from the base),
   `reviews(change)` and `pulls_for(sha)`. `GitHubForge` (`forges/github.py`) implements it with stdlib `urllib`,
   https only, the workflow's `GITHUB_TOKEN` (`pull-requests: read`), 10 s per request, 60 s per audit and 100 pages.
   Any failure to read the forge fails the audit. `solo`, and a `team` audit with nothing new, import no forge.
6. **G-GATE-08** (every repo): the agent often runs `gh` with the human's login, so its review would count as the
   human's. The guard refuses `gh pr review --approve`, `gh api` writes to `pulls/<n>/reviews` and `gh api graphql`
   review mutations, nested forms included.
7. **Profile ownership stays as ADR 0003 has it**: the first profile comes from the human's typed
   `/zouj-ai-sdlc:setup <profile>`, a set profile changes only in the human's terminal, and CI reads the profile and
   the roles from the base branch, so a pull request can't change who approves it.

## Consequences
- An approver needs a GitHub login in the gate's role and nothing on their machine. A `team` approval is two human
  acts: the typed phrase (or terminal command) that writes the approval commit, and the review in the forge.
- The proof moves off the developer's machine, where the agent runs. What it trusts instead is the forge's
  authentication and the target branch's config: a role list changes only through a reviewed pull request
  (CODEOWNERS on `.aiops/config*`), and a PR that brings an approval and edits the roles is audited with the base's.
- Residual: the agent acting through another HTTP client with the human's token (`curl`, an interpreter) isn't parsed
  by G-GATE-08 (the `python -c` class). Branch protection that requires a review from a code owner, and a token the
  agent's session can't read, are the controls. Under `solo` an approval phrase in an agent-started session is still
  the accepted residual of ADR 0003.
- GitHub was implemented first; GitLab (merge request approvals) followed in 0.5.1 behind the same contract
  ([ADR 0007](0007-gitlab-approvals.md)).
- Migration is listed, never performed: `doctor` and `upgrade`'s human-only migration `0.5.0` name the obsolete keys
  and files; the human removes them in a reviewed change. Approvals already on the target branch keep passing.
