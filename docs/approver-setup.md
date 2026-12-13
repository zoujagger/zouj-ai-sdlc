# Approver setup (team roles)

A profile decides how a human approval is proven ([ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)):

- **`solo`:** the typed phrase (`Plan Approved NNNN`) or `sdlc approve` in your own terminal, and the approval commit
  it writes. Nothing else to set up.
- **`team`:** the same approval commit, plus an `APPROVED` pull request review by a member of the gate's role. CI
  (`aiops-gates.yml`) reads the review from GitHub. Nobody needs a signing key.

## Naming the approvers (`team`)
Each gate's approvers are GitHub logins in `.aiops/config.json` (human-owned):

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
   `/usr/bin/python3 -I <plugin>/bin/sdlc approve NNNN intent|spec|plan` in their terminal; `sdlc where` prints the
   path). That writes the approval commit on the branch.
2. Once it is pushed, a member of that gate's role reviews the pull request on GitHub and approves it, at a head that
   contains the approval commit. A later push of other commits is fine (the head still contains it); a review from
   before the approval commit doesn't count, and neither does one by a bot.
3. `aiops-gates / audit` passes. Make it a required check.

The agent can't give that review: G-GATE-08 refuses `gh pr review --approve`, `gh api` review writes and review
mutations in every repo. It doesn't parse `curl` or interpreters, so keep a token that can review out of the agent's
session, and require a Code Owner's review in branch protection.

## Checking
`sdlc doctor` shows the profile and how an approval is proven. Before an approval, `sdlc approve` refuses if the
repo-local git config sets anything beyond the basics (a hook path, an fsmonitor, a filter), because those could run
code inside the approval; remove them with `git config --local --unset <key>`.

Moving from v0.4.4? See the [migration](install.md#upgrading-to-050): signing keys and the signer list are no longer
read.
