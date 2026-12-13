---
id: 0030
title: GitLab CI ForgeAdapter for GitLab.com and self-managed instances
status: Approved
risk: high             # high: it adds a second way CI proves a human approved a gate
intent: ./intent.md
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T18:54:33Z
approved-via: cli
approved-sha256: ea740b8b31f845cd3d6ce7cd6e360df3cf4d61fcfbe1c51d1961ffed103bc530
---

# Spec: GitLab CI ForgeAdapter for GitLab.com and self-managed instances

<!-- State 2 SPECIFICATION, from the approved intent.md and zoujagger's nine answers recorded there. Code facts are
     from main at v0.5.0 (6a39c6f), read 2026-12-13; GitLab facts from docs.gitlab.com the same day (Open questions
     names the one that needs a live instance). -->

## Summary
A `team` project on GitLab.com or a self-managed GitLab gets the same CI guarantee a GitHub project has had since 0.5.0
(intent, "Desired outcome"): `sdlc validate --ci` accepts an approval commit only when a GitLab user in the gate's
role approved the merge request at a head containing it, the author and bots excluded, and fails closed on anything
it can't read. The forge is chosen from the CI's variables (or `AIOPS_FORGE`) and loaded only by a `team` audit.
G-GATE-08 also refuses the agent's `glab` approvals. A GitLab pipeline joins the scaffold as an opt-in part, and the
release is 0.5.1.

## Requirements
- **R-1 `GitLabForge`** (`lib/sdlc_engine/forges/gitlab.py`, stdlib only), built from the job's environment:
  - `GITLAB_TOKEN` (required; `CI_JOB_TOKEN` is never read), `CI_API_V4_URL` (an `https` URL with a host; GitLab sets
    it for GitLab.com and self-managed alike), `CI_PROJECT_ID` (digits), `CI_PIPELINE_SOURCE`,
    `CI_MERGE_REQUEST_IID`.
  - `change()`: the merge request iid when `CI_PIPELINE_SOURCE` is `merge_request_event`, else `None` (a push: the
    audit reads merged merge requests). A missing or non-numeric iid in a merge request pipeline is a ForgeError.
  - `trust()`: the target branch's config and roles through git, as `GitHubForge` does (`approvals.trust`).
  - `pulls_for(sha)`: `(iid, state == "merged")` for each entry of
    `GET /projects/:id/repository/commits/:sha/merge_requests`.
  - `reviews(iid)`: one `Review(username, state, commit)` per entry of `approved_by` in
    `GET /projects/:id/merge_requests/:iid/approvals` (every approver, on every tier; `approved`,
    `approvals_required` and approval rules are ignored). `state` is `APPROVED`, or `AUTHOR` when the username equals
    the merge request's `author.username` (`GET /projects/:id/merge_requests/:iid`), or `BOT` for a token bot
    (`^(project|group)_\d+_bot(_\w+)?$`), compared case-insensitively. Neither of the last two is `APPROVED`, so
    `_review_verdict` never counts them, whatever the project's "Prevent approval by merge request creator" setting.
  - **The head an approval was given at** (`commit`): from `GET /projects/:id/merge_requests/:iid/versions` (one
    version per push, `head_commit_sha`, `created_at`), the head of the latest version created **strictly before**
    `approved_at`; none (an approval older than every version) gives `""`, which `_review_verdict` reads as stale.
    Versions whose `created_at` aren't strictly increasing in their push order (two equal, or out of order) are a
    ForgeError: the time can't then say which head an approval saw (R-3).
  - Timestamps are parsed by the module itself (ISO 8601 with `Z` or an offset and any fraction; Python 3.9's
    `fromisoformat` takes neither); an unreadable one is a ForgeError.
- **R-2 Same bounds as `GitHubForge`.** https only (certificate checks always on; a private CA through
  `SSL_CERT_FILE`, documented), no redirect followed (a 3xx is a ForgeError), the token only in an unredirected
  `PRIVATE-TOKEN` header and never in a message, 10 s per request, 60 s per audit, 100 pages of 100 at most, any
  status other than 200 or a body that isn't the expected JSON a ForgeError with the reason and a GitLab procedure.
  `GitHubForge` is unchanged.
- **R-3 Fail closed on the derived head.** Besides R-1's ordering check: an approver with no `approved_at`, a version
  without a 40-hex `head_commit_sha`, or a merge request without `author.username` is a ForgeError. A commit the
  checkout doesn't have reads as stale (as on GitHub), and the template fetches everything (R-6).
- **R-4 Forge choice** (`forges.select(env)`, called only from `cli.cmd_validate`'s lazy `forge()`):
  `AIOPS_FORGE` = `github` | `gitlab` wins; else `GITLAB_CI=true` → GitLab, `GITHUB_ACTIONS=true` → GitHub. Both set
  without `AIOPS_FORGE`, neither, or another `AIOPS_FORGE` value is a ForgeError naming the variables. `forges/` stays
  out of every hook path and of `solo` audits; `solo` reads no token in either CI.
- **R-5 Usernames.** `approvals.LOGIN_RE` accepts a GitHub login or a GitLab username:
  `^[A-Za-z0-9_][A-Za-z0-9_.-]{0,254}$`, not ending in `.`, `.git` or `.atom`. Every list v0.5.0 accepts stays
  accepted; the refusal says "isn't a GitHub or GitLab username". Role members compare case-insensitively, as today.
- **R-6 G-GATE-08 reads `glab`.** In every repo, `.aiops/` or not, nested and dynamic forms included as for `gh`
  (S9, S10 of 0029: `bash -c`, `eval`, wrappers, `$(which glab)`, `$G`, globs and braces):
  - `glab mr approve`, past `mr`'s options (`-R o/r`, `--repo`);
  - `glab api` of a `merge_requests/<iid>/approve` path (percent-decoded; `unapprove` is not `approve`) with a method
    other than GET, set or implied by fields or `--input`;
  - `glab api graphql` (or a `/graphql` path or URL) whose text has `mutation` and a word holding `approv` in any
    case, or whose query comes from a file, stdin or a substitution;
  - `glab alias set|import`.

  Reads, notes and `glab mr unapprove` pass. The rule's reason and procedure name pull requests and merge requests;
  `defaults/rules`, `rules.md` and `sdlc why G-GATE-08` say so.
- **R-7 GitLab pipeline** (`templates/scaffold/.gitlab/aiops-gates.gitlab-ci.yml`, a new opt-in scaffold part
  `gitlab`, added by `sdlc init|setup --with gitlab`, which the adopter includes from `.gitlab-ci.yml`):
  - runs on `merge_request_event` and on pushes to `$CI_DEFAULT_BRANCH`; `GIT_DEPTH: "0"`;
  - fetches the engine at `ZOUJ_SDLC_REF` (as `aiops-gates.yml` does), then the target branch, and audits with
    `--base` = the target branch's tip (merge request) or `$CI_COMMIT_BEFORE_SHA` (push), refusing a base that
    doesn't resolve or is all zeros;
  - reads `GITLAB_TOKEN` from the CI/CD variables and never echoes it.
  - The file joins `defaults/protected-paths`, as `aiops-gates.yml` is.
- **R-8 Docs and release 0.5.1.** `docs/architecture.md` (threat model, Known gaps "Left open by 0030"),
  `approver-setup.md`, `adoption.md`, `governance.md`, `install.md`, `roadmap.md`, `COMMANDS-QUICK-REF.md`,
  `README.md`, `templates/scaffold/docs/branch-protection.md` (GitLab: protected default branch, merge commits, no
  squash under `team`, "Prevent approval by author", "Remove all approvals when commits are added", the token),
  ADR 0007, `CHANGELOG.md` `[0.5.1]`, the version in `plugin.json` and the README pins, `scaffold-history.json`.
- Non-functional: cold start (a) within +2 ms of v0.5.0 (23.8 ms here, 20 runs); every GitLab call stubbed in tests.

## Acceptance criteria
- **AC-1 Merge request audit.** In scratch repos with a stubbed GitLab, under `team`, `validate --ci --base <target>`:
  - passes when a role member approved at a version whose head contains the new approval commit;
  - fails, naming the gate and the procedure, for: no approval; a non-member's; the author's own (a member too); a
    token bot's; an approval at an older head only (stale); an approval older than every version; an empty role.
  - It doesn't consult GitLab for approval commits already on the base.
- **AC-2 Push audit.** On a push pipeline it accepts an approval commit only through a merged merge request so
  approved, and fails when the commit came through none (or only an open one).
- **AC-3 Fails closed.** Each is a failed audit with its reason, never a pass, and the token appears in no output: no
  `GITLAB_TOKEN`; a non-`https` `CI_API_V4_URL`; a bad project id or iid; a 3xx (not followed; the token sent as an
  unredirected header); an HTTP error; a timeout; a body that isn't the expected JSON; over 100 pages; versions with
  equal or unordered `created_at`; an unreadable timestamp; a missing author.
- **AC-4 Forge choice and loading.** `AIOPS_FORGE`, `GITLAB_CI` and `GITHUB_ACTIONS` pick the forge as R-4 says, and
  the other combinations fail closed under `team`; under `solo` neither CI needs a token and no `forges` module is
  imported; the hook path imports none of `typing`, `guards`, `core/contracts.py`, `forges/`.
- **AC-5 Usernames.** Role lists of GitLab usernames (`jane.doe`, `j_doe`, `ops-lead`) pass the role check; every
  GitHub list a v0.5.0 test accepts still passes; `-x`, `a.`, `x.git`, `a b` and a list holding a non-string fail.
- **AC-6 G-GATE-08 for `glab`.** In every repo, each is blocked with G-GATE-08, its reason and procedure:
  `glab mr approve 12`; `glab mr -R o/r approve 1`; `bash -c 'glab mr approve 1'`; `$(which glab) mr approve 1`;
  `glab api -X POST projects/1/merge_requests/2/approve`; `glab api projects/1/merge_requests/2/approve -f sha=abc`;
  `glab api graphql -f query='mutation{mergeRequestSetApproved}'`; `glab api graphql -F query=@q.graphql`;
  `glab alias set ap 'mr approve'`. These pass: `glab mr view 1`; `glab mr note 1 -m ok`; `glab mr unapprove 1`;
  `glab api projects/1/merge_requests/2/approvals`.
- **AC-7 Invariants.** The 911-call corpus and every existing test replay with the same verdicts and rule ids
  (changed tests only where R-4 needs `GITHUB_ACTIONS` set, each logged in the plan); `GitHubForge`'s tests are
  unchanged; `GitLabForge` conforms to `ForgeAdapter`; cold start (a) within +2 ms of v0.5.0; `make check` passes.
- **AC-8 Template, docs and release.** `sdlc init --with gitlab` writes R-7's pipeline (never over an existing file),
  which sets `GIT_DEPTH: "0"`, both pipeline sources and the base checks; it is a protected path; every R-8 doc names
  GitLab; the version is 0.5.1 everywhere with a `[0.5.1]` CHANGELOG entry.

## Data model
No stored data is added. What is read changes:

| Item | v0.5.0 | 0.5.1 |
|---|---|---|
| `team.roles.<gate>` (target branch's `.aiops/config.json`) | GitHub logins | GitHub logins or GitLab usernames (R-5) [AC-5] |
| `AIOPS_FORGE` (CI environment) | not read | `github` \| `gitlab`, optional (R-4) [AC-4] |
| `GITLAB_TOKEN`, `CI_API_V4_URL`, `CI_PROJECT_ID`, `CI_PIPELINE_SOURCE`, `CI_MERGE_REQUEST_IID` (GitLab CI) | not read | read by `GitLabForge` (R-1); the token is secret, read-only in effect (`read_api`) [AC-1, AC-3] |
| `defaults/scaffold-parts` | no `gitlab` part | `gitlab .gitlab/aiops-gates.gitlab-ci.yml` [AC-8] |

## API contracts
GitLab REST v4, read only, `PRIVATE-TOKEN` header, `per_page=100`, offset pages (stop at a short page):

| Request | Fields read | Used for |
|---|---|---|
| `GET /projects/:id/merge_requests/:iid` | `author.username` | the author's approval is `AUTHOR` [AC-1] |
| `GET /projects/:id/merge_requests/:iid/approvals` | `approved_by[].user.username`, `approved_by[].approved_at` | the approvals [AC-1, AC-2] |
| `GET /projects/:id/merge_requests/:iid/versions` | `head_commit_sha`, `created_at` | the head each approval saw [AC-1, AC-3] |
| `GET /projects/:id/repository/commits/:sha/merge_requests` | `iid`, `state` | push pipelines [AC-2] |

Every status but 200, any redirect, and any other shape is a ForgeError [AC-3]. The `ForgeAdapter` contract keeps its
signatures; its docstrings name GitLab (merge request iid; states `APPROVED`, `AUTHOR`, `BOT`) [AC-7].

## Security & data-leak flags
- ⚠️ **The token in merge request pipelines.** It can't be a protected variable, so a pipeline on any branch, the
  agent's included, can read it, and a changed `.gitlab-ci.yml` can print it past masking (base64). → `read_api` only
  on a **project** access token with the Reporter role and an expiry (a group token reads every project of the
  group); a leak exposes reads, never an approval, since approving needs `api`. Fork merge requests get no variables,
  so their audit fails closed (documented). (zoujagger)
- ⚠️ **The pipeline the audit runs in is the merge request's own.** As on GitHub without a required workflow, the
  change can drop the audit job. → protect the default branch, require the pipeline to succeed, CODEOWNERS on
  `/.gitlab/` and `.gitlab-ci.yml`, and on Premium/Ultimate a pipeline execution policy that runs the audit from
  another project (documented, not built). (zoujagger)
- ⚠️ **A derived head.** GitLab approvals name no commit. → R-1's "strictly before" rule and R-3's ordering check
  fail closed; "Remove all approvals when commits are added" is recommended so a push also clears approvals in
  GitLab itself. The `created_at` semantics are confirmed in Open questions. (zoujagger)
- ⚠️ **The agent approving through `glab`.** → R-6; `curl` and interpreters with a token stay the residual, as for
  `gh` ("Left open by 0029"); keep a token with `api` scope out of the agent's session. (zoujagger)
- ⚠️ **Usernames.** GitLab users can rename themselves. → roles name usernames read from the target branch, as for
  GitHub logins; a rename to a role member's old name needs that name to be free, the same exposure as on GitHub
  (documented). (zoujagger)

## Architecture
```mermaid
flowchart LR
  V[sdlc validate --ci] --> A[approvals.team_problems]
  A -->|lazy| S[forges.select]
  S -->|AIOPS_FORGE / GITLAB_CI| L[forges/gitlab.py]
  S -->|AIOPS_FORGE / GITHUB_ACTIONS| H[forges/github.py]
  L --> R[approvals, versions, author, commit MRs]
  A --> RV[_review_verdict: APPROVED at a head containing sha]
```
- `cli.cmd_validate`'s `forge()` (`lib/sdlc_engine/cli.py:277`) calls `forges.select(os.environ)` instead of
  building `GitHubForge`; `team_problems` (`approvals.py`) is unchanged but for R-5's message; `_review_verdict`
  is unchanged (AUTHOR and BOT aren't APPROVED).
- `GitLabForge` copies `GitHubForge`'s HTTP shape (its own `_NoRedirect`, `_OPENER`, `_open`, budget), and raises
  `forges.github.ForgeError` with GitLab procedures, so the audit sees one error type. Sharing one HTTP module was
  considered and set aside: it would change `github.py` and its tests' patch point (`github._open`).
- G-GATE-08: `guards/human_only.py`'s `_forge_approval` reads `glab` words beside `gh` (`mr`, `api`, `alias`);
  `tests/fixtures/guards-v0.4.3.json` and `guards-layout.json` record each changed or new definition.
- **ADR 0007** records the GitLab choices: `approved_by` over approval rules, the derived head, the author refused
  by the engine, `GITLAB_TOKEN` over `CI_JOB_TOKEN`.

## Rollout & rollback
- **Rollout.** Release 0.5.1. GitHub and `solo` adopters change nothing (their CI sets `GITHUB_ACTIONS`). A GitLab
  adopter runs `sdlc init --with gitlab` (or copies the file), includes it from `.gitlab-ci.yml`, adds the
  `GITLAB_TOKEN` variable, fills `team.roles` with GitLab usernames in a merge request without approvals, and sets
  the project's merge method to merge commits.
- **Rollback.** Pin `ZOUJ_SDLC_REF` back to `v0.5.0` (GitLab `team` audits then fail closed, as today), or remove
  the include.
- **What to watch.** The first GitLab audits: a 401/403 (the token's scope or role), a versions ordering error, a
  missing base (`GIT_DEPTH`).

## Open questions
- [ ] **Versions' `created_at`.** The API reference calls it the merge request's creation time, while its sample
  response gives each version its own time. R-1 assumes per-push times and R-3 fails closed if they aren't strictly
  increasing, so a wrong assumption blocks rather than passes. To confirm on a real merge request with two pushes
  before the release: `curl -s -H "PRIVATE-TOKEN: $T" "$API/projects/$P/merge_requests/$IID/versions"`. (zoujagger)
