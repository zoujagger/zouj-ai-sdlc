# ADR 0007: GitLab merge request approvals as the `team` proof

- Status: Accepted
- Date: 2026-12-13
- Deciders: zoujagger (intent 0030 intent and spec gates)
- Extends: [ADR 0006](0006-two-profiles-and-forge-attested-approvals.md) (forge-attested approvals, first on GitHub)

## Context
ADR 0006 made a `team` approval provable by the forge: in a pull request, each approval commit needs an `APPROVED`
review by a login in the gate's role (`team.roles`, read from the target branch) at a head that contains it. GitHub
gives that directly, since a review carries the commit it was made at (`commit_id`) and GitHub refuses a review by
the pull request's author.

GitLab differs in four ways that matter:
- an approval names no commit: `GET /projects/:id/merge_requests/:iid/approvals` gives each approver in `approved_by`
  with an `approved_at` time, and nothing else about the head they saw;
- approvals are available on every tier, but on Free they are optional, and approval *rules*, `approved` and
  `approvals_required` differ by edition;
- a project can let the author approve their own merge request ("Prevent approval by merge request creator" off);
- `CI_JOB_TOKEN` reaches few API endpoints by default, and not the approvals or versions ones.

## Decision
- **`GitLabForge`** (`lib/sdlc_engine/forges/gitlab.py`) implements the same `ForgeAdapter` contract as
  `GitHubForge`, with the same bounds: https only, no redirect followed, the token in an unredirected header and in
  no message, 10 s per request, 60 s per audit, 100 pages.
- **`approved_by`, not approval rules.** The audit reads every current approver and decides with `team.roles`, as it
  ignores GitHub's CODEOWNERS for the decision. It works the same on Free, Premium and Ultimate.
- **A derived head.** Each approval's head is that of the merge request's latest version (one per push,
  `GET …/versions`) created strictly before `approved_at`. Versions whose times aren't strictly increasing in push
  order fail the audit, so a wrong reading of the times blocks rather than passes. "Remove all approvals when
  commits are added" is recommended, so GitLab clears approvals on a push as well.
- **The engine refuses the author's approval and bots'.** An approval by the merge request's author reads `AUTHOR`,
  and one by a project or group access token user (`project_<id>_bot…`, `group_<id>_bot…`) reads `BOT`; neither is
  `APPROVED`, so neither counts, whatever the project's settings.
- **`GITLAB_TOKEN`, never `CI_JOB_TOKEN`.** A project access token with `read_api` (Reporter role, an expiry), stored
  as a masked CI/CD variable that isn't protected, since merge request pipelines run on unprotected branches. With
  `read_api` only, a leaked token reads the project but can't approve.
- **The forge is chosen, not assumed.** `forges.select`: `AIOPS_FORGE` (`github` | `gitlab`) wins; else
  `GITLAB_CI=true` is GitLab and `GITHUB_ACTIONS=true` is GitHub; none, both, or another name fails closed under
  `team`. `forges/` stays out of every hook path and of `solo` audits.
- **G-GATE-08 covers `glab`.** One rule refuses the agent's approvals in either forge: `glab mr approve`, `glab api`
  writing a merge request's `approve` path, GraphQL approval mutations or queries not given inline, and
  `glab alias set|import`, read as `gh` is.

## Consequences
- A GitLab project can run `team` with the same CI guarantee a GitHub one has, on any tier.
- The guarantee leans on GitLab's version times; R-3's ordering check makes a surprise there a failed audit.
- As on GitHub, the merge request's own pipeline runs the audit. Protecting it needs the default branch protected,
  "Pipelines must succeed", CODEOWNERS on `/.gitlab/` and `.gitlab-ci.yml`, and on Premium/Ultimate a pipeline
  execution policy that runs the audit from another project; the scaffold documents these, it can't enforce them.
  Unlike GitHub's required status check, GitLab's merge check reads the latest pipeline, not a job, so the job is in
  every pipeline but a tag's and fails where it can't audit (review round 1, R1-1). A fork's pipeline runs the fork's
  configuration and variables, and `.gitlab-ci.yml` or pipeline variables can replace `CI_API_V4_URL`: fork pipelines
  belong in the parent project (the engine refuses another project's), pipeline variables to "No one allowed", and
  a policy job sets the variables the audit reads (R1-2, R1-3).
- Residuals, as for `gh`: `curl` and interpreters holding an `api` token, and the `glab` forms static reading misses
  (docs/architecture.md, "Left open by 0030").
