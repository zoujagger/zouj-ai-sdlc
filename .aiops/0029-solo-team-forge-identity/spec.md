---
id: 0029
title: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)
status: Approved
risk: high             # high: it replaces how CI proves a human approved a gate
intent: ./intent.md
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T12:15:13Z
approved-via: cli
approved-sha256: a0037d6b36256ca26e4765a9c92dbde28b7f7490edc0fdab744fff8188b93b66
---

# Spec: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)

<!-- State 2 SPECIFICATION, from the approved intent.md (b30a054) and its nine answered questions. Code facts are
     from main at v0.4.4 (6c85d7f), read 2026-12-13. -->

## Summary
v0.5.0 keeps two governance profiles, `solo` and `team`, and removes the third, `strict`, along with all local SSH
signing.
- **`solo`:** one developer. The local human-only gates hold the line, and CI checks the approval commits' structure.
- **`team`:** several developers. Every approval commit a pull request brings in must be matched by an approving
  review on that pull request. The review must come from a GitHub login in that gate's role, and CI reads it through
  a `ForgeAdapter`.
- **A new always-on guard.** It keeps the agent from posting that review with the human's `gh` login.
- **Existing repos.** They migrate with human steps that `doctor` and `upgrade` list, and approvals already on the
  target branch stay trusted.

Every existing `G-*` decision stays as it is, the hook path's cold start stays within +2 ms of v0.4.4, and every doc,
skill, template and eval describes the two-profile model.

## Requirements
- **R-1 Profiles.**
  - `PROFILES` is `("solo", "team")`. It applies everywhere a profile is accepted: `sdlc setup --profile`, the
    interactive setup prompt, the typed `/zouj-ai-sdlc:setup <profile>`, `doctor` and the CI audit.
  - `PROFILE_CONFIG` writes the following keys:
    - `solo`: `{"profile": "solo", "commit_approvals": true}`.
    - `team`: `{"profile": "team", "commit_approvals": true, "team": {"roles": {"intent": [], "spec": [], "plan": [],
      "prod-deploy": []}}}`. Setup then prints the human step "fill in each role's GitHub logins".
  - `setup --profile strict` and `/zouj-ai-sdlc:setup strict` are refused with the procedure: "`strict` was removed
    in 0.5.0: use `team`".
  - `DEFAULT_CONFIG` keeps `profile: "team"`, so a repo without a profile key stays on the stronger profile, and
    drops `require_signed_approvals` and `approval_key_policy`.
- **R-2 No local signing.**
  - `sdlc approve` makes the approval commit unsigned under both profiles. It has no key-policy checks.
  - `doctor` and `setup` have no signing rows or steps.
  - `approvals.py` loses `signing_problem`, `key_protection`, `_signing_key_files`, `_signer_options`, `signature`,
    `signer_entries`, `non_touch_signers`, `_fingerprint`, `signer_needs_touch` and `unsigned_approvals`.
    `migrations.py` loses the `legacy-approvals` migration.
  - The CLI command `sdlc legacy-approvals` prints that it was retired in 0.5.0 and exits 1.
  - The approval commit's other properties stay: plumbing, `/usr/bin/git`, no hooks, the trailer, committed alone.
  - The local-config allow-list check `approve` runs before any git stays too (it guards the approval commit, not a
    signature).
- **R-3 The `team` audit.** `sdlc validate --ci --base <target>` reads the profile and roles from the target branch.
  Under `team`, an approval commit that isn't an ancestor of the base (`git merge-base --is-ancestor`) is accepted
  only if all of the following hold:
  - **(a)** The change is a pull request: `GITHUB_EVENT_NAME=pull_request` and its number is read from
    `GITHUB_EVENT_PATH`. On a push, the change is each pull request the forge associates with the approval commit
    (`pulls_for(sha)`), and the commit must have been merged through one of them.
  - **(b)** Among the pull request's reviews, each login's latest review that isn't `COMMENTED` decides that login.
    The commit needs at least one login whose deciding review:
    - has state `APPROVED`, so dismissed reviews never count;
    - comes from a login listed in `team.roles.<kind>` (compared case-insensitively, as GitHub logins are);
    - is not by a login ending in `[bot]`;
    - was made at a commit (`commit_id`) that has the approval commit as an ancestor in the checked-out history.
  - **(c)** Each failure is an error that names the gate, the approval commit and the procedure:
    - an empty or missing role: "add GitHub logins to `team.roles.<kind>` in `.aiops/config.json` on `<base>`";
    - no qualifying review: "a member of `<kind>`'s role must approve this pull request after `<sha>`";
    - a review at an older head: "re-approve at the current head".
  - **(d)** It fails closed. These are errors, never passes:
    - no `GITHUB_TOKEN`, `GITHUB_REPOSITORY` or event file;
    - an HTTP error;
    - a timeout (10 s per request, 60 s per audit);
    - a response that isn't the expected JSON;
    - more than 100 pages.
  - The structural checks (`commit_problems`) apply to every open gate under both profiles, as today.
- **R-4 The `solo` audit.**
  - Under `solo` the audit runs the structural checks only:
    - committed alone;
    - the digest and the trailer;
    - not co-authored by Claude;
    - the folder id.
  - It reads no forge and needs no token.
  - The docs state the residual in one sentence. Under `solo`, nothing in CI can tell an approval commit the agent
    made with the human's credentials from the human's own; the local guards are a deterrent.
- **R-5 G-GATE-08 (new, `gate`, every-repo).** It is `engine.sh pre-bash`'s human-only check, beside G-GATE-06/07
  (`guards/human_only.py`), in every repo with or without `.aiops/`. It refuses:
  - `gh pr review` with `--approve` or `-a`, in any argument order;
  - `gh api` of a path matching `/pulls/<n>/reviews` with a method other than `GET`, whether set by `-X`/`--method`
    or implied by `-f`/`-F`/`--field`/`--raw-field`/`--input`;
  - `gh api graphql` whose text names `addPullRequestReview`, `submitPullRequestReview` or `APPROVE`.

  It applies after the same unquoting and nested-command readings (`bash -c`, `eval`, wrappers) as G-GATE-07. Its
  message gives the reason ("approving a pull request is a human decision under the team profile") and the procedure
  ("ask a member of the gate's role to review the PR in the forge").

  `rules.md` and `defaults/rules` gain its entry. The residual: `curl`, interpreters and other HTTP clients aren't
  parsed (the `python -c` class), and the docs say so.
- **R-6 `ForgeAdapter` (in `core/contracts.py`).** It is a `typing.Protocol`:
  - `trust(root, base=None, warnings=None)` returns `(config, roles)` from the base ref.
  - `reviews(change)` returns a list of `Review(login, state, commit)`.
  - `pulls_for(sha)` returns a list of `(number, merged)`.

  `Review` is a `NamedTuple` in `core/contracts.py`. `GitHubForge`, in `lib/sdlc_engine/forges/github.py`, implements
  it with `urllib.request` against `GITHUB_API_URL` (default `https://api.github.com`) and the `GITHUB_TOKEN` bearer.
  It is imported only inside the `--ci` branch of `cmd_validate`.

  `approvals.py` keeps the git side: `commit_problems`, `approval_commit` and a `trust` that `GitHubForge.trust`
  calls. `approvals.py` no longer conforms to `ForgeAdapter`, which `Contracts.test_conformance` records.
- **R-7 Migration.**
  - `profile: "strict"` is read as `team`. `doctor` warns "`strict` was removed in 0.5.0: set `profile` to `team`".
  - `require_signed_approvals`, `approval_key_policy`, `.aiops/config/allowed-signers` and
    `.aiops/config/legacy-approvals` are ignored. `doctor` and `sdlc upgrade` list each one that is present as a
    human step: delete the key or the file in a reviewed change.
  - A `0.5.0` migration in `migrations.py` (`human_only: true`) is pending while any of them is present.
  - `sdlc upgrade` never removes them itself.
  - Approval commits already on the base branch are trusted, so the DONE intents of this repo and of the fixtures pass
    `validate --ci` with no change.
- **R-8 Profile ownership (ADR 0003).**
  - The first profile is still set only by the human's typed `/zouj-ai-sdlc:setup <profile>` or by
    `sdlc setup --profile` in the human's terminal.
  - Run under the agent, `setup` never changes an existing config (as today).
  - `.aiops/config.json` stays protected (G-ART-*, G-FILE-*) and under CODEOWNERS.
  - CI reads the profile from the base, so a PR that changes `team` to `solo` is still audited as `team`.
  - No new command.
- **R-9 Docs, skills, templates, evals.** The two-profile, forge-attested model and the removal of signing are written
  into:
  - the top-level docs: `README.md`, `COMMANDS-QUICK-REF.md`, `CLAUDE.md`, `REVIEW.md`, `TROUBLESHOOTING.md`,
    `SECURITY.md`;
  - `docs/{approver-setup,adoption,governance,architecture,enforcement}.md` and
    `docs/{install,lifecycle,sdlc,state-machine,roadmap}.md`;
  - `skills/*/SKILL.md`, `templates/scaffold/` and `evals/`.

  `docs/adr/0006-two-profiles-and-forge-attested-approvals.md` records the decision. ADR 0003 gets a "Superseded in
  part by 0006" line where it names the signed profiles.

  `docs/governance.md` and every doc call `SDLC_HOOK_PROFILE` the **hook profile**. Its `strict` value stays.

  Text about signing is replaced, never left dangling. Only the CHANGELOG's past releases, the ADRs' history and the
  migration notes still name `strict` (as a governance profile), `allowed-signers`, `ssh-keygen` or signed approvals.

  The scaffold's `aiops-gates.yml` gets `pull-requests: read` and passes `GITHUB_TOKEN`.
- **R-10 Release.** Version `0.5.0` goes in `.claude-plugin/plugin.json`, the README pins and `scaffold-history`. A
  `CHANGELOG.md` `[0.5.0]` entry lists the breaking changes and the human migration steps.
- **Non-functional.**
  - **No drift.** The 911-call corpus replays unchanged, and every existing `tests/test_guards.py` case keeps its
    decision. G-GATE-08 adds blocks only, on forms no existing test or corpus entry contains (0 matches for
    `gh pr review` and `/reviews` in both, checked 2026-12-13).
  - **Latency.** `scripts/cold-start.py` (a) stays within +2 ms of v0.4.4's 24.2 ms median on the same machine,
    interleaved. The hook path never imports `typing`, `guards`, `core/contracts.py` or `forges/`.
  - **Platform.** Stdlib only, Python ≥ 3.9, bash 3.2.

## Acceptance criteria
- **AC-1 Two profiles.**
  - **Accepted values.** `solo` and `team` are the only profiles `setup --profile`, the interactive prompt, the typed
    setup command and `doctor` accept; `strict` is refused with R-1's procedure.
  - **Config written.** Each profile writes exactly R-1's keys, with no signing key.
  - **Default.** A config without `profile` reads as `team`.
- **AC-2 No signing.** Under both profiles:
  - `sdlc approve` makes an unsigned single-file approval commit with no key check;
  - `setup` and `doctor` show no signing row or step;
  - `sdlc legacy-approvals` reports its retirement and exits 1;
  - no name R-2 removes is defined in `lib/`.
- **AC-3 The `team` audit.** In scratch repos with a fake forge, `validate --ci --base <base>` under `team`:
  - passes when a role member's latest review is `APPROVED` at a head containing the new approval commit;
  - fails, naming the gate and the procedure, for each of these:
    - no review, or a review by a non-member;
    - a bot's review;
    - a later `CHANGES_REQUESTED`;
    - `DISMISSED`;
    - a review at an older head;
    - an empty role;
    - each R-3(d) condition: no token, HTTP error, timeout, bad JSON, too many pages.
  - On a push event it uses the associated merged pull request, and fails when there is none.
  - It doesn't consult the forge for approval commits already on the base.
- **AC-4 The `solo` audit.** Under `solo`, `validate --ci` runs only the structural checks and needs no token or
  network. Under both profiles, a PR that changes the profile is audited with the base's profile.
- **AC-5 G-GATE-08.** In every repo, `.aiops/` or not, each of these is blocked with G-GATE-08, its reason and its
  procedure:
  - `gh pr review 12 --approve` and `gh pr review --approve 12`;
  - `gh pr review -a`;
  - `bash -c 'gh pr review 1 --approve'`;
  - `gh api -X POST repos/o/r/pulls/1/reviews -f event=APPROVE`;
  - `gh api repos/o/r/pulls/1/reviews -f event=APPROVE`, whose `-f` implies POST;
  - `gh api graphql -f query='mutation{addPullRequestReview…}'`.

  These pass:
  - `gh pr review 1 --comment -b x`;
  - `gh pr view 1`;
  - `gh api repos/o/r/pulls/1/reviews`, a GET.
- **AC-6 Migration.** In a repo on v0.4.4's `strict` with `allowed-signers`, `legacy-approvals`,
  `require_signed_approvals` and `approval_key_policy`:
  - `doctor` warns and lists each as a human step;
  - `upgrade` lists the `0.5.0` migration as human-only and removes nothing;
  - `validate --ci` reads the profile as `team`;
  - the DONE intents of this repo and of `docs/examples` still pass `validate --ci`.
- **AC-7 Invariants.**
  - The 911-call corpus and every existing guard test replay unchanged; changed tests are only those of profiles,
    approvals, signing and setup, each logged in the plan.
  - `ForgeAdapter`, `Review` and `GitHubForge` conform (`Contracts`), and the hook path imports none of `typing`,
    `guards`, `core/contracts.py` or `forges/`.
  - Cold start (a) is within +2 ms of v0.4.4.
  - `make check` passes.
- **AC-8 Docs and release.**
  - **Docs.** Every file R-9 lists describes `solo` and `team`, ADR 0006 exists, and the scaffold workflow has R-9's
    permission and token.
  - **Grep test.** A test finds no `strict` profile, `allowed-signers`, `ssh-keygen`, `approval_key_policy` or
    `require_signed_approvals` outside R-9's exceptions.
  - **Version.** The version is 0.5.0 everywhere with a `[0.5.0]` CHANGELOG entry.

## Data model
`.aiops/config.json` (human-owned, read from the base ref in CI):

| Key | v0.4.4 | v0.5.0 |
|---|---|---|
| `profile` | `solo` \| `team` \| `strict`, default `team` | `solo` \| `team`, default `team`; `strict` read as `team` with a warning [AC-1, AC-6] |
| `require_signed_approvals` | bool, default true | ignored; listed for removal [AC-6] |
| `approval_key_policy` | `any` \| `human` \| `sk` | ignored; listed for removal [AC-6] |
| `team.roles.{intent,spec,plan,prod-deploy}` | n/a | lists of GitHub logins, `^[A-Za-z0-9-]{1,39}$`; `prod-deploy` documented, not audited [AC-3] |

Files `.aiops/config/allowed-signers` and `.aiops/config/legacy-approvals`: ignored, listed for removal [AC-6].

The data is classified internal: logins are public identities. No secret is stored; `GITHUB_TOKEN` comes from the
workflow, is never written and is never printed [AC-3].

## API contracts
The GitHub REST API, read-only, from CI only [AC-3]:
- `GET /repos/{owner}/{repo}/pulls/{n}/reviews?per_page=100&page=k`, read as `user.login`, `state` and `commit_id`.
- `GET /repos/{owner}/{repo}/commits/{sha}/pulls`, read as `number` and `merged_at` (push events).

Every request is sent with `Authorization: Bearer $GITHUB_TOKEN`, `Accept: application/vnd.github+json` and
`X-GitHub-Api-Version: 2022-11-28`. Only 200 counts, and any other status fails closed [AC-3].

The scaffold's `aiops-gates.yml` gets `permissions: contents: read, pull-requests: read` and the env
`GITHUB_TOKEN: ${{ github.token }}` [AC-8].

## Security & data-leak flags
- ⚠️ **The agent approves through the forge with the human's login** (`gh pr review --approve`). G-GATE-08 covers the
  parsed forms; `curl` and interpreters stay a residual. A team that wants it closed keeps forge credentials out of
  the agent's environment (a fine-grained token without review scope, or approvals from another machine). (zoujagger)
- ⚠️ **`solo` loses signing's CI evidence.** Since v0.4.4 already ships `solo` unsigned, no repo on `solo` is weaker.
  A repo on `team` that switches to `solo` is weaker, but only by a reviewed PR audited as `team`. (zoujagger)
- ⚠️ **Token handling.** `GITHUB_TOKEN` is read from the environment, sent only to `GITHUB_API_URL`'s host, and never
  printed. Errors print the status code and the path, never headers. A `GITHUB_API_URL` that isn't `https` is refused.
  (owner)
- ⚠️ **Reviews at an old head.** A review counts only at a head containing the approval commit. A force-push that drops
  the reviewed head makes `commit_id` unreadable, which counts as no review, so it fails closed. Branch protection's
  "dismiss stale approvals" is recommended in `templates/scaffold/docs/branch-protection.md`. (owner)
- ⚠️ **Role config in the PR itself.** Roles are read only from the base. The bootstrap PR that first adds roles has
  none on its base, so it fails for any approval commit it brings. The documented path is to add roles in a PR with no
  approvals. (zoujagger)

## Architecture
```mermaid
flowchart LR
  W[aiops-gates.yml on pull_request] --> V[sdlc validate --ci --base]
  V --> S[approvals.commit_problems: structure, every gate]
  V --> P{profile from base}
  P -->|solo| OK[structure only]
  P -->|team| F[forges/github.py GitHubForge]
  F --> R[reviews of the PR] --> M[role member APPROVED at head containing the approval commit]
```
- **Changed:**
  - `approvals.py` drops signing and keeps structure and `trust` (`lib/sdlc_engine/approvals.py:322`, `:384`; `audit`
    at `:470` is rewritten).
  - `cli.py`: `cmd_validate` (`:273`), `doctor` (`:960-990`) and `PROFILES` (`:530`).
  - `setup.py`: `PROFILE_CONFIG` (`:195`), `PROOF` (`:230`), the prompt (`:573`) and the key steps (`:684`).
  - `machine.py`: `DEFAULT_CONFIG` (`:38`).
  - `migrations.py`, and `core/contracts.py`.
- **New:**
  - `lib/sdlc_engine/forges/__init__.py` and `forges/github.py`.
  - G-GATE-08 in `guards/human_only.py`, called from `bash.py` where G-GATE-07 is.
- **The hook profile is unchanged:** `machine.profile` and `inner_loop.hook_profile` keep `strict`.
- **Alternatives considered:**
  - A PR comment command by a role member: easier to forge with the agent's `gh`, and needs a comment parser.
  - CODEOWNERS and branch protection alone: CI would no longer prove who approved each gate.
  - Keeping signing as an option: the request removes it.
- **ADR 0006** records the decision.

## Rollout & rollback
- **Rollout.** Release 0.5.0, with a minor bump for the breaking config change.
  - Adopters bump `ZOUJ_SDLC_REF` and follow the CHANGELOG's human steps:
    - set `profile`;
    - fill `team.roles`, in a PR without approvals;
    - delete the signing files.
  - This repo moves to `solo` in this PR: `.aiops/config.json` becomes `{"profile": "solo"}`, and
    `.aiops/config/allowed-signers` and `legacy-approvals` are deleted (Open questions, answer 1).
  - This PR's own approvals are signed, because main's v0.4.4 engine audits it.
- **Rollback.** Pin `ZOUJ_SDLC_REF` back to `v0.4.4`; the signer files are still in the repo's history.
- **What to watch.** `aiops-gates` failures on the first PRs after the switch: a role left empty, or a token without
  `pull-requests: read`.

## Open questions
All three answered by zoujagger on 2026-12-13, each as proposed.
- [x] **This repo's own profile.** GitHub doesn't let a pull request's author approve it. Every PR here is opened under
  zoujagger's login, and zoujagger is the only maintainer, so under `team` no PR here could pass the audit. Proposed:
  this repo moves to **`solo`** in this PR, and drops its signer files. Its `.aiops/config.json` becomes
  `{"profile": "solo"}`. This changes the intent's answer 6 ("moves to `team`"). Answer: `solo` in this PR, the
  signer files removed; `team` once a second maintainer joins. (zoujagger)
- [x] **Filling the roles.** Proposed: `setup --profile team` writes empty role lists and prints the human step, with
  no new flag. A `--role kind=login,…` option would add CLI surface for a one-time edit of a human-owned file.
  Answer: as proposed, no new flag. (zoujagger)
- [x] **`prod-deploy`.** Proposed: the role is documented and shown by `doctor`, but neither audited nor compared with
  the GitHub Environment's reviewers, which `doctor` would need the network for. The intent's "doctor warns when the
  lists differ" is dropped. Answer: `doctor` stays offline; the role is documented and displayed only. (zoujagger)
