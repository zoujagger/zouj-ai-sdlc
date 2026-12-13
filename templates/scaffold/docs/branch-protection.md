# Branch Protection (recommended)

Apply to `main` under Settings → Rules → Rulesets:

- Require a pull request before merging
  - Required approvals: **1** (2 for security-sensitive paths via CODEOWNERS)
  - Dismiss stale approvals on new commits
  - Require review from Code Owners
- Require status checks to pass:
  - `ci / check`
  - `aiops-gates / audit` (every gate opened by a human approval commit)
  - (optional) `claude-pr-review / review`
- Require conversation resolution before merging
- Require linear history (`solo` only; see `team` below)
- Block force pushes and deletions
- Restrict who can bypass (admins only, logged)
- The authoring agent never counts as an approver. Claude's PR review only comments (REVIEW.md).
- Under the `team` profile, `aiops-gates / audit` needs an `APPROVED` review from a login in the gate's role
  (`team.roles` in `.aiops/config.json`) for each approval commit the PR brings in, at a head that contains it.
  "Dismiss stale approvals on new commits" keeps the review in step with what it approves; the role members are
  usually the Code Owners of `.aiops/`.
- Under `team`, merge with **merge commits** (Settings → General: allow merge commits; a ruleset's "Require linear
  history" off). A rebase or squash merge rewrites each approval commit, and the push audit on `main` finds no
  review for the new sha.

## GitLab
For a GitLab project (GitLab.com or self-managed), add the audit with `sdlc init --with gitlab` and include
`.gitlab/aiops-gates.gitlab-ci.yml` from `.gitlab-ci.yml`. It sets `GIT_DEPTH: "0"`, since GitLab clones 20 commits by
default and the audit needs the target branch and each approval commit's ancestry. Then, in the project:
- **Settings → Repository → Protected branches:** protect the default branch; allowed to push: no one.
- **Settings → Merge requests:**
  - Merge method: **Merge commit** under `team`. Squash commits "Do not allow": a squash or fast-forward rebase
    rewrites the approval commits, and the push audit finds no approval for the new sha.
  - "Pipelines must succeed", so the `aiops-gates` job is required.
  - Approval settings: "Prevent approval by author", "Prevent approvals by users who add commits", and
    "Remove all approvals when commits are added to the source branch". The audit refuses the author's approval itself and
    takes each approval's head from the merge request's pushes, but these keep GitLab's own view in step.
- **Settings → CI/CD → Variables:** `GITLAB_TOKEN`, masked, **not** protected (merge request pipelines run on
  unprotected branches), holding a **project** access token with `read_api` only, the Reporter role and an expiry.
  A leaked `read_api` token reads the project; it can't approve.
- **CODEOWNERS** (GitLab reads it from `/`, `docs/` or `.gitlab/`): cover `/.aiops/`, `/.gitlab/` and
  `/.gitlab-ci.yml`, and require Code Owner approval on Premium/Ultimate.
- The merge request's own pipeline runs the audit, so a change could drop the job; on Premium/Ultimate a pipeline
  execution policy that runs the audit from another project closes that.
- Merge requests from forks get no CI/CD variables, so their `team` audit fails closed.

## Environments (production gate)
Settings → Environments:
- `staging`: no reviewers. `deploy.yml` deploys automatically on `main`.
- `production`: **required reviewers** (named humans) and a deployment branch rule limited to `main`.
  This is where "the agent does everything up to the production gate and nothing past it" is enforced in CI.
  The local equivalent is the `guard-deploy.sh` hook.

## Secrets
- `ANTHROPIC_API_KEY`: repo or org secret used by the Claude workflows.
- Or install the Claude GitHub App: run `/install-github-app` inside Claude Code.

With the `gh` CLI:
```bash
gh secret set ANTHROPIC_API_KEY
```
