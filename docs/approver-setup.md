# Approver setup (team roles)

A profile decides how a human approval is proven ([ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)):

- **`solo`:** the typed phrase (`Plan Approved NNNN`) or `sdlc approve` in your own terminal, and the approval commit
  it writes. Nothing else to set up.
- **`team`:** the same approval commit, plus an `APPROVED` pull request review by a member of the gate's role. CI
  reads it from the forge: GitHub (`aiops-gates.yml`) or, since 0.5.1, GitLab (`.gitlab/aiops-gates.gitlab-ci.yml`,
  where the proof is a merge request approval; [ADR 0007](adr/0007-gitlab-approvals.md)). Nobody needs a signing key.

## Naming the approvers (`team`)
Each gate's approvers are GitHub logins, or GitLab usernames on GitLab, in `.aiops/config.json` (human-owned):

```json
{
  "profile": "team",
  "team": {
    "roles": {
      "intent": ["product-owner-login"],
      "spec": ["product-owner-login", "tech-lead-login"],
      "plan": ["tech-lead-login"],
      "prod-deploy": ["release-manager-login"]
    }
  }
}
```

- `sdlc setup --profile team` writes the four roles empty; fill them in and land the change in a pull request that
  brings **no approval**. CI reads the roles from the **target branch**, so a pull request can't name its own
  approvers.
- An empty role fails the audit of every approval for that gate, with the fix.
- `prod-deploy` is documented and shown, not audited: GitHub Environment `production` reviewers enforce it
  ([branch protection](../templates/scaffold/docs/branch-protection.md)).
- Put `.aiops/config*` under CODEOWNERS: the role lists decide who approves.

## Approving under `team`
1. The approver types `Intent|Spec|Plan Approved NNNN` as their whole prompt (or runs
   `/usr/bin/python3 -I <plugin>/bin/sdlc approve NNNN intent|spec|plan` in their terminal; for any install,
   `sdlc where` prints the whole command to paste before `approve`). That writes the approval commit on the branch.
2. Once it is pushed, a member of that gate's role reviews the pull request on GitHub and approves it, at a head that
   contains the approval commit. A later push of other commits is fine (the head still contains it); a review from
   before the approval commit doesn't count, and neither does one by a bot.
3. `aiops-gates / audit` passes. Make it a required check.

The agent can't give that review: G-GATE-08 refuses `gh pr review --approve`, `gh api` review writes and review
mutations in every repo. It doesn't parse `curl` or interpreters, so keep a token that can review out of the agent's
session, and require a Code Owner's review in branch protection.

## Approving under `team` on GitLab
The same steps, with a merge request approval in place of the review ([ADR 0007](adr/0007-gitlab-approvals.md)):
1. The approval commit, as above.
2. A member of the gate's role approves the merge request in GitLab **after** the push that brought the approval
   commit in. GitLab's approvals name no commit, so the audit takes the head of the latest push made before the
   approval; an approval given before that push is stale. The merge request's author and access-token bots never
   count, whatever the project's "Prevent approval by author" setting.
3. The `aiops-gates` job passes. It needs `GITLAB_TOKEN`: a masked, unprotected CI/CD variable holding a project
   access token with `read_api` (Reporter role, an expiry). `CI_JOB_TOKEN` can't read approvals and isn't used.

G-GATE-08 refuses the agent's `glab mr approve`, `glab api` writes to a merge request's `approve` path and GraphQL
approval mutations, in every repo. Keep a token with `api` scope out of the agent's session. Setup:
[branch protection](../templates/scaffold/docs/branch-protection.md#gitlab).

## Checking
`sdlc doctor` shows the profile and how an approval is proven. Before an approval, `sdlc approve` refuses if the
repo-local git config sets anything beyond the basics (a hook path, an fsmonitor, a filter), because those could run
code inside the approval; remove them with `git config --local --unset <key>`.

Moving from v0.4.4? See the [migration](install.md#upgrading-to-050): signing keys and the signer list are no longer
read.
