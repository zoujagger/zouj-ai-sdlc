---
id: 0030
title: GitLab CI ForgeAdapter for GitLab.com and self-managed instances
status: Approved
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-13 after the v0.5.0 release (Horizon 2, roadmap "A second forge: GitLab CI"); lib/sdlc_engine/{core/contracts,forges/github,approvals,cli}.py and guards/human_only.py at v0.5.0 (6a39c6f); docs.gitlab.com (merge request approvals API, CI/CD job token, approval settings), read 2026-12-13
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T18:49:48Z
approved-via: cli
approved-sha256: 3d0aaf1c18bb25f36e1202be5fe26096b01d3b3eb470393fa003632c6a7a6525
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
Answered by zoujagger on 2026-12-13 (the decisions this intent is approved with):
- [x] **Token.** Require `GITLAB_TOKEN`: a project or group access token with `read_api`, stored as a masked,
  non-protected CI/CD variable (merge request pipelines run on unprotected branches). No fallback to `CI_JOB_TOKEN`.
- [x] **Free versus Premium.** Read `approved_by` from the approvals endpoint, so the audit works the same on Free,
  Premium and Ultimate; GitLab's own approval rules, `approved` and `approvals_required` are ignored.
- [x] **`glab`.** Extend **G-GATE-08** (no G-GATE-09): one rule refuses the agent's pull request and merge request
  approvals through `gh` and `glab`: `glab mr approve`, `glab api` writes to a merge request's `approve` path,
  GraphQL approval mutations or queries not given inline, and the indirect forms (dynamic command words, nested
  shells, aliases) read for `gh`. `sdlc why G-GATE-08` and `defaults/rules.md` name both forges.
- [x] **SemVer.** Release **0.5.1**.
- [x] **Forge choice.** `GITLAB_CI=true` selects GitLab and `GITHUB_ACTIONS=true` GitHub; `AIOPS_FORGE`
  (`github` | `gitlab`) overrides them for a runner that sets neither. Under `team`, no forge detected, or an unknown
  `AIOPS_FORGE`, fails closed with the reason and the procedure.
- [x] **Self-managed with a private CA.** Document `SSL_CERT_FILE`; never offer a switch that disables certificate
  checks.
- [x] **Usernames.** The role-list check (`LOGIN_RE`) accepts GitLab usernames (letters, digits, `.`, `_`, `-`), and
  the existing GitHub role lists stay accepted.
- [x] **The author's own approval.** The engine refuses an approval by the merge request's author itself, whatever
  the project's "Prevent approval by merge request creator" setting.
- [x] **Shallow clones.** The `.gitlab-ci.yml` template sets `GIT_DEPTH: 0` (GitLab clones 20 commits by default);
  the audit fails closed, with that procedure, when a commit it needs is missing.

Left for the spec (confirmed against the GitLab API there):
- [ ] **The head an approval was given at.** Proposal: the merge request's versions (`head_commit_sha`, `created_at`),
  taking the latest version created at or before `approved_at`; `reset_approvals_on_push` recommended in the docs.
- [ ] **Bots.** Which bot signal the approvals response carries (a `bot` field, or the `project_<id>_bot…` /
  `group_<id>_bot…` username form), and the username case rule for comparing role members.
