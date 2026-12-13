---
id: 0030
title: GitLab CI ForgeAdapter for GitLab.com and self-managed instances
status: Draft          # Draft → Approved (human types `Intent Approved 0030`) · Closed
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-13 after the v0.5.0 release (Horizon 2, roadmap "A second forge: GitLab CI"); lib/sdlc_engine/{core/contracts,forges/github,approvals,cli}.py and guards/human_only.py at v0.5.0 (6a39c6f); docs.gitlab.com (merge request approvals API, CI/CD job token, approval settings), read 2026-12-13
created: 2026-12-13
---

# Intent: GitLab CI ForgeAdapter for GitLab.com and self-managed instances

<!-- State 1 BRAINSTORMING. Written from zoujagger's request of 2026-12-13, which fixed the goal, the invariants and the
     out-of-scope items. The facts below were checked read-only on main at v0.5.0 (6a39c6f) on 2026-12-13, and the
     GitLab facts against docs.gitlab.com the same day; where a fact is unconfirmed, Open questions says so. -->

## Problem
Since 0.5.0, a `team` approval is proven by the forge: in a pull request, each approval commit needs an `APPROVED`
review by a login in the gate's role (`team.roles`, read from the target branch), at a head that contains it. Only
GitHub can attest this today:
- `cli.cmd_validate` builds `forges.github.GitHubForge(os.environ)` unconditionally when a team audit needs a review,
  so in GitLab CI a `team` audit fails closed ("GITHUB_TOKEN is not set"). A GitLab project can run `solo` only.
- `approvals.LOGIN_RE` accepts GitHub logins only (`^[A-Za-z0-9][A-Za-z0-9-]{0,38}$`), and `team_problems` says
  "isn't a GitHub login". GitLab usernames may hold `.` and `_` and run longer, so a GitLab role list is refused.
- `_review_verdict` recognises a bot by GitHub's `[bot]` suffix only.
- The `ForgeAdapter` contract (`core/contracts.py`) was shaped by one implementation: `Review(login, state, commit)`
  carries the head a review was made at, which GitHub returns (`commit_id`) and GitLab does not (below). The roadmap
  says "PR or MR metadata joins the contract here, shaped by two implementations".
- G-GATE-08 reads `gh` only. An agent with the human's `glab` login can approve a merge request
  (`glab mr approve`, `glab api …/approve`), and under `team` on GitLab that approval would count as the human's.
- The scaffold ships `.github/workflows/aiops-gates.yml` and GitHub branch-protection advice only.

GitLab facts that shape the work (docs.gitlab.com, 2026-12-13):
- **Approvals are readable on every tier.** `GET /projects/:id/merge_requests/:iid/approvals` returns `approved_by`,
  each entry a `user` and an `approved_at` time; it lists every approver, whether or not they satisfy a rule. On
  Free, approvals are optional and don't block a merge, and the `approved` flag means different things on CE and EE.
- **An approval names no commit.** Unlike a GitHub review's `commit_id`, the head an approval was given at must be
  derived, for example from the merge request's versions (`GET …/merge_requests/:iid/versions`: `head_commit_sha`,
  `created_at` per push), or the approvals must be known to reset on push (`reset_approvals_on_push`, "Remove all
  approvals when commits are added"; GitLab 19 resets on the first push even when the diff is unchanged).
- **`CI_JOB_TOKEN` reaches few endpoints.** By default it can read a merge request, its notes, and
  `GET /projects/:id/repository/commits/:sha/merge_requests`, but the approvals and versions endpoints aren't listed,
  and older releases (17.9) are stricter. A token with `read_api` (a project or group access token) is the likely need.
- **The author can't approve by default** ("Prevent approval by merge request creator"), but a project can turn that
  off; the audit can't rely on it the way 0.5.0 relies on GitHub refusing an author's review.
- **A merge request pipeline runs the merge request's own `.gitlab-ci.yml`.** GitHub's `aiops-gates.yml` has the same
  weakness, answered there by a required workflow; GitLab's counterparts (pipeline execution policies, compliance
  pipelines) are Premium or Ultimate features.

Facts checked at v0.5.0 that bound the work:
- `forges/` is imported only by `sdlc validate --ci` under `team` (`cli.forge()`, lazy), and the hook path imports
  no `typing`, `guards`, `contracts` or `forges` (0028, 0029 tests). Cold start at v0.5.0 on this machine, median of
  20 (`scripts/cold-start.py`): `adapters.claude_code` 23.8 ms, `cli` 71.4 ms, `guards` 67.9 ms, bare 15.3 ms.
- `GitHubForge` fails closed: https-only API URL, no redirect followed and the token an unredirected header, 10 s per
  request and 60 s per audit, 100 pages at most, no message built from the token or a header.
- The 911-call guard corpus holds no `glab` command (`grep -c '"glab'`: 0), so a `glab` rule can be added without
  changing a recorded decision. `secret_scan.py` already knows `glab` (`"glab": {"mr", "issue", "release"}`).
- `make check` at v0.5.0: 979 tests.

## Desired outcome
- **A `team` audit in GitLab CI.** `sdlc validate --ci --base <target>` in a merge request pipeline passes only when
  each approval commit the merge request brings in has a current approval by a GitLab username in that gate's role
  (`team.roles`, read from the target branch), given at a head containing it, by someone other than the merge
  request's author and not a bot; in a pipeline on the default branch, only when each approval commit came through a
  merged merge request that was so approved. Any failure to read GitLab fails the audit, with the reason and the
  procedure, and never prints or forwards the token. GitLab.com and self-managed instances both work, from GitLab's
  own CI variables.
- **The right forge, chosen by the CI and loaded only when needed.** `validate --ci` picks `GitLabForge` under
  `GITLAB_CI=true` and `GitHubForge` under `GITHUB_ACTIONS=true` (anything else fails closed under `team`); `forges/`
  stays unimported on every hook path and under `solo`, and `solo` audits in GitLab CI need no token.
- **The contract, shaped by two forges.** `ForgeAdapter` says what both implement, including how a review's head is
  known, and the GitHub adapter's decisions don't change; role lists accept each forge's usernames.
- **No agent approval through `glab`.** G-GATE-08 (or a sibling rule, below) refuses the agent's merge request
  approvals through `glab` in every repo, as it does `gh`'s, and no recorded guard decision changes.
- **Adoptable on GitLab.** A ready `.gitlab-ci.yml` for merge request and default-branch pipelines, GitLab setup in
  the docs (approval settings, merge commits under `team`, the token), and a release.

## Users & systems affected
- Users: teams on GitLab.com or a self-managed GitLab who want `team`; `solo` users on GitLab; the security reviewer
  persona (a new forge client and a new guard form).
- Systems: `lib/sdlc_engine/forges/` (a new `gitlab.py`), `core/contracts.py`, `approvals.py` (`team_problems`,
  `_review_verdict`, `LOGIN_RE`), `cli.py` (`cmd_validate`'s forge choice), `guards/human_only.py` (G-GATE-08) with
  its fixtures, `defaults/rules*`, `templates/scaffold/` (a GitLab pipeline, `docs/branch-protection.md`),
  `scripts/scaffold-history.py`'s history, the docs (`architecture.md`, `approver-setup.md`, `adoption.md`,
  `governance.md`, `install.md`, `roadmap.md`, `COMMANDS-QUICK-REF.md`, `README.md`, `CHANGELOG.md`), ADR 0006 or a
  new ADR, `tests/` (a GitLab forge test file, all network stubbed).

## Constraints
- **No decision drift.** The 979 tests and the 911-call corpus keep their verdicts and rule ids; `GitHubForge`'s
  behavior is unchanged (its tests pass as they are).
- **Latency.** The hook path (`adapters.claude_code`) stays within +2 ms of v0.5.0's median (20 runs,
  `scripts/cold-start.py`, same machine, back to back) and still imports no `typing`, `guards`,
  `core/contracts.py` or `forges/`.
- **Stdlib only, Python ≥ 3.9;** shell POSIX / bash 3.2. Every GitLab call is stubbed in tests; no test touches the
  network.
- **Same guarantees as `GitHubForge`:** https only (self-managed included, certificate checks never disabled), no
  redirect followed, the token only in an unredirected header and never in a message, 10 s per request, 60 s per
  audit, 100 pages at most, fail closed on any unexpected status or body.
- **Engine and guards test-first;** every block message gives the reason and the procedure.
- **At most 8 ACs, two review rounds** (as 0027 to 0029: round 1 findings → one fix step; round 2 → the human's call).
- This intent's own approvals are unsigned (`solo`, since 0.5.0) and merged with a merge commit.

## Out of scope
- Gemini CLI and Codex CLI agent adapters (planned as 0031) and the `.git/aiops-audit.jsonl` `AuditSink` (0032).
- GitLab approval *rules* (Premium's per-rule approvers, code owner approval): the audit reads `team.roles`, not
  GitLab's rules, as it ignores GitHub's CODEOWNERS for the decision.
- Making the audit tamper-proof inside GitLab (pipeline execution policies, compliance pipelines): documented, as the
  required workflow is for GitHub, not built.
- Bitbucket, Gitea/Forgejo, Azure DevOps.
- Any change to `solo`'s checks, to the GitHub audit's decisions, or to a recorded guard decision.

## Open questions
- [ ] **Token.** `CI_JOB_TOKEN` can't read the approvals (or versions) endpoint by default, so the proposal is a
  `read_api` project or group access token stored as a masked CI/CD variable named `GITLAB_TOKEN` (a name `glab` also
  reads), with `CI_JOB_TOKEN` never used as a fallback (a 403 would fail closed but confuse adopters). A token with
  `read_api` only can't approve, so a leak exposes reads, not approvals. The variable can't be "protected", because
  merge request pipelines run on unprotected source branches. Accept? (zoujagger)
- [ ] **The head an approval was given at.** Proposal: derive it from the merge request's versions, taking the latest
  version created at or before `approved_at`, and require `reset_approvals_on_push` only as a recommendation; the
  alternative, reading the project's approval settings and requiring the reset, depends on an endpoint whose tier
  and token access are unconfirmed. To be confirmed against the API in the spec. (zoujagger, spec)
- [ ] **Free versus Premium.** The audit reads `approved_by` from the approvals endpoint, available on every tier,
  and ignores `approved`, `approvals_required` and approval rules (EE-only or edition-dependent), so `team` works on
  Free; the docs tell Premium users to add a GitLab approval rule as well. Accept? (zoujagger)
- [ ] **The author's own approval and bots.** Proposal: the audit refuses an approval by the merge request's author
  whatever the project setting, and a bot (a project or group access token user, `bot: true` on the user record, or
  the `project_<id>_bot…`/`group_<id>_bot…` username form): which of these the approvals response carries is to be
  confirmed in the spec. (zoujagger, spec)
- [ ] **`glab` in G-GATE-08 or a sibling rule.** Proposal: extend G-GATE-08 ("the agent approving a pull request or
  merge request in the forge"), since the reason and the procedure are the same, refusing `glab mr approve` and
  `glab api` writes to a merge request's `approve` path (POST), plus `glab api graphql` naming an approval mutation or
  with a query from a file, stdin or a substitution, dynamic command words included as for `gh`. `glab mr unapprove`,
  `glab mr note` and reads pass. A sibling id (G-GATE-09) would keep `sdlc why G-GATE-08` text GitHub-only. Which?
  (zoujagger)
- [ ] **SemVer.** Proposal: **0.6.0**, a minor bump: a new forge and a new guard form, no breaking change for GitHub
  or `solo` adopters (0.5.1 would read as a fix release). The role-list check widening to GitLab usernames changes no
  accepted GitHub list. Accept? (zoujagger)
- [ ] **Forge choice outside CI.** Under `team`, `validate --ci` with neither `GITLAB_CI=true` nor
  `GITHUB_ACTIONS=true` fails closed today only through `GitHubForge`'s missing token. Proposal: say so explicitly
  ("no forge detected"), and refuse both set at once. An override variable (`AIOPS_FORGE=gitlab`) would help runners
  that don't set `GITLAB_CI`; add it, or not? (zoujagger)
- [ ] **Role list per forge.** `team.roles` holds bare usernames; a project lives on one forge, so the proposal is
  one list validated against the detected forge's username rules (GitLab: letters, digits, `_`, `.`, `-`, up to 255,
  not ending in `.git`/`.atom`), compared case-insensitively. Confirm GitLab's username case rule in the spec.
  (spec)
- [ ] **Shallow clones.** GitLab CI clones with `GIT_DEPTH` 20 by default, and the audit needs the target branch and
  each approval commit's ancestry (`merge-base --is-ancestor`). Proposal: the template sets `GIT_DEPTH: 0` and fetches
  the target branch; the audit fails closed, with that procedure, when a commit is missing. (spec)
- [ ] **Self-managed with a private CA.** Python's `urllib` uses the system trust store (and `SSL_CERT_FILE`).
  Proposal: document `SSL_CERT_FILE` for a private CA; never offer a switch that disables verification. Accept?
  (zoujagger)
