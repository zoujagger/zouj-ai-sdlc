---
id: 0030
title: GitLab CI ForgeAdapter for GitLab.com and self-managed instances
status: Approved
spec: ./spec.md
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-14T07:47:39Z
approved-via: cli
approved-sha256: 09cc4ae70bef6c9c8d59864b6160d1a71efd51f6fe2dc800dceb11a85f31a121
---

# Plan: GitLab CI ForgeAdapter for GitLab.com and self-managed instances

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it. Code facts from the branch at
     the spec approval (main v0.5.0, 6a39c6f). -->

## Approach
Bottom-up, each step test-first: a red commit holding only tests, then a green commit whose body carries `Red:` and
`Green:` lines.

1. **Usernames** (S1): the smallest change, in the audit both forges share.
2. **`GitLabForge`** (S2): the adapter alone, every HTTP call stubbed through its own `_open`, as `test_forges`
   stubs `github._open`.
3. **The forge choice and the audit through GitLab** (S3): `forges.select`, `cli.forge()`, and scratch-repo audits
   with a stubbed GitLab, merge request and push pipelines.
4. **G-GATE-08 for `glab`** (S4).
5. **The pipeline part** (S5).
6. **Docs and ADR 0007** (S6).
7. **The release, 0.5.1** (S7), with the cold-start comparison.

**Existing code to reuse:**
- `forges/github.py`: `_NoRedirect`, `_OPENER`, `_open`, `_get`'s budget and error mapping, `_pages`, `_number`:
  copied into `gitlab.py` with GitLab's header (`PRIVATE-TOKEN`) and procedures; `ForgeError` imported from
  `github.py`, so `approvals.team_problems` (`lib/sdlc_engine/approvals.py:302`) sees one type.
- `approvals.trust` (`:201`): the target branch's config and roles, for `GitLabForge.trust`.
- `approvals._review_verdict` (`:337`): unchanged; `AUTHOR` and `BOT` aren't `APPROVED`.
- `cli.cmd_validate`'s lazy `forge()` (`lib/sdlc_engine/cli.py:277`): it calls `forges.select(os.environ)`.
- `guards/human_only.py`: `_forge_approval` (`:286`), `_gh_word` (`:318`), `_pr_subcommand` (`:325`),
  `_graphql_path` (`:338`), `_api_approves` (`:347`): `glab` reuses the segment scan, the dynamic-word test, the
  option skipping and the GraphQL path test.
- `lifecycle.PARTS` (`lib/sdlc_engine/lifecycle.py:103`): `gitlab` joins as an opt-in part that, like `dsl`, `all`
  doesn't include (a forge is a choice, not a missing part).
- `scripts/guards-names.py` (`record()`), `scripts/scaffold-history.py`, `scripts/cold-start.py`.

**Tests of the GitLab side** never reach the network: `GitLabForge` is tested through a patched `gitlab._open`
(a queue of stubbed responses, the requests recorded, as `test_forges.Forge.serve`), and the audits through
`approvals.audit(..., forge=lambda: fake)` and through `cli` with `gitlab._open` patched.

**Existing tests.** No v0.5.0 test drives `cli.forge()` from the environment (the team audit tests pass a fake forge,
`tests/test_engine.py:767`), so R-4 is expected to change none; any that does is logged.

**This PR's own audit.** Main's v0.5.0 engine audits it under `solo` (this repo's profile): unsigned approval
commits, merged with a merge commit.

**Review.** Two rounds at most: round 1's findings → one fix step (plan re-approved); round 2 → zoujagger's call.

## Steps
- [x] **S1**: GitHub logins or GitLab usernames in role lists (R-5).
  - Files: `lib/sdlc_engine/approvals.py` (modify): `LOGIN_RE` becomes R-5's pattern plus the `.`/`.git`/`.atom`
    endings check (`_login_ok(name)`), and the refusal says "isn't a GitHub or GitLab username".
  - Test first: `tests/test_engine.py` `TeamAudit.test_gitlab_usernames_in_roles` (AC-5's lists; red: `jane.doe` and
    `j_doe` are refused) and `test_bad_usernames_refused` (`-x`, `a.`, `x.git`, `a b`, a non-string; `x.git` red).
  - Covers: AC-5
- [x] **S2**: `GitLabForge` (R-1, R-2, R-3).
  - Files: `lib/sdlc_engine/forges/gitlab.py` (create); `lib/sdlc_engine/core/contracts.py` (modify: docstrings name
    merge requests and the `AUTHOR`/`BOT` states, no signature change).
  - Test first: `tests/test_forges.py` `GitLab` (new class; red: no module):
    - `test_reviews_map_each_approval_to_its_head` (versions strictly before `approved_at`; an approval older than
      every version gives `""`);
    - `test_author_and_bots_are_not_approvals` (`AUTHOR`, `BOT` for `project_1_bot_ab12`, `group_9_bot`, any case);
    - `test_pulls_for_reads_merged_state`, `test_change_by_pipeline_source` (`merge_request_event` → iid, `push` →
      None, a bad iid → ForgeError);
    - `test_fails_closed` (AC-3's list: no token, `http://` API, bad project id, HTTP 401/404/500, timeout, non-JSON,
      101 pages, equal and unordered `created_at`, an unreadable timestamp, no author, a bad `head_commit_sha`);
    - `test_redirect_refused` (a 302 served through `_open` raises, the target never requested; the token in
      `unredirected_hdrs` only) and `test_token_never_in_messages`;
    - `test_timestamps` (`Z`, `+02:00`, 0 to 9 fraction digits, on Python 3.9's API);
    - `tests/test_core.py` `Contracts.test_gitlab_conforms` (`GitLabForge` is a `ForgeAdapter`).
  - Covers: AC-1, AC-3, AC-7
- [x] **S3**: The forge choice and the audit through GitLab (R-4).
  - Files: `lib/sdlc_engine/forges/__init__.py` (modify: `select(env)`), `lib/sdlc_engine/cli.py` (modify:
    `forge()` calls it).
  - Test first:
    - `tests/test_forges.py` `Select`: `AIOPS_FORGE=gitlab|github` wins, `GITLAB_CI=true` → GitLab,
      `GITHUB_ACTIONS=true` → GitHub; both, neither, and `AIOPS_FORGE=bitbucket` → ForgeError naming the variables
      (red: no `select`).
    - `tests/test_engine.py` `GitLabAudit` (scratch repos, a fake forge built on `GitLabForge` with `_open` stubbed):
      `test_merge_request_passes` and `test_merge_request_fails` (AC-1's list), `test_base_commits_not_consulted`,
      `test_push_merged_only` (AC-2).
    - `tests/test_cli.py` `GitLabCli.test_validate_ci_under_gitlab` (`validate --all --ci --base` with
      `GITLAB_CI=true` and `gitlab._open` patched: passes, then fails without `GITLAB_TOKEN`, the token absent from the
      output) and `test_solo_needs_no_forge` (`GITLAB_CI=true`, no token, `solo`: passes, `sdlc_engine.forges` not in
      `sys.modules` of that process).
  - Covers: AC-1, AC-2, AC-3, AC-4
- [x] **S4**: G-GATE-08 reads `glab` (R-6).
  - Files: `lib/sdlc_engine/guards/human_only.py` (modify: `glab` words beside `gh`, `mr approve` past options,
    `merge_requests/<iid>/approve` paths, GraphQL `mutation` + `approv`, the block text naming merge requests);
    `lib/sdlc_engine/guards/__init__.py` (re-exports); `tests/fixtures/guards-v0.4.3.json` and `guards-layout.json`
    (each changed or new definition, `scripts/guards-names.py`); `defaults/rules` and `defaults/rules.md`
    (G-GATE-08 names `glab`).
  - Test first: `tests/test_guards.py` `HumanOnlyEveryRepo.test_0030_glab_approval` (AC-6's blocked and allowed
    lists, plus `glab mr --repo=o/r approve 1`, `$G mr approve`, `/usr/bin/gl?b mr approve 1`,
    `glab api projects/1/merge_requests/2/%61pprove -X POST`, `glab api /graphql -F query=@-`, with and without
    `.aiops/`; red: each `glab` form passes), and `test_0030_glab_scan_is_linear` (60 KB of `mr mr … $x` in under
    1 s). The existing `test_0029_*` G-GATE-08 tests pass unchanged.
  - Covers: AC-6, AC-7
- [x] **S5**: The GitLab pipeline part (R-7).
  - Files: `templates/scaffold/.gitlab/aiops-gates.gitlab-ci.yml` (create); `defaults/scaffold-parts` and
    `lib/sdlc_engine/lifecycle.py` (`gitlab` part, outside `all`); `defaults/protected-paths` (the file);
    `templates/scaffold/.github/CODEOWNERS` (`/.gitlab/` and `/.gitlab-ci.yml`); `scaffold-history.json`.
  - Test first: `tests/test_lifecycle.py` `GitLabPart`: `init --with gitlab` writes the file and never over an existing
    one, `--with all` doesn't add it, the file sets `GIT_DEPTH: "0"`, both pipeline sources, the base checks and
    `GITLAB_TOKEN` without echoing it; `tests/test_guards.py` `test_0030_gitlab_pipeline_protected` (a shell write to
    it is refused in a gated repo).
  - Covers: AC-8
- [x] **S6**: Docs and ADR 0007 (R-8).
  - Files (modify): `docs/architecture.md` (the forge layer, threat model rows for the GitLab token and the
    merge request's own pipeline, "Left open by 0030"), `docs/approver-setup.md`, `docs/adoption.md`,
    `docs/governance.md`, `docs/install.md`, `docs/roadmap.md`, `COMMANDS-QUICK-REF.md`, `README.md`,
    `templates/scaffold/docs/branch-protection.md` (GitLab settings), `docs/adr/0007-gitlab-approvals.md` (create),
    the `ForgeAdapter` line in `docs/adr/0006-…` ("GitLab is a later intent" → 0030).
  - Test first: `tests/test_cli.py` `Docs.test_docs_describe_0030` (each R-8 file names GitLab; ADR 0007 exists;
    branch-protection names `GIT_DEPTH`, "Prevent approval by author", merge commits and `GITLAB_TOKEN`;
    install.md names `SSL_CERT_FILE` and no switch disabling certificate checks).
  - Covers: AC-8
- [x] **S7**: Release 0.5.1.
  - Files: `.claude-plugin/plugin.json`, `README.md` pins, `CHANGELOG.md` `[0.5.1]`, `scaffold-history.json`.
  - Test first: `tests/test_cli.py` `test_changelog_has_the_release` and the version pins move to 0.5.1 (red).
  - Then: `scripts/cold-start.py --runs 20` against the v0.5.0 tree, back to back, logged; `make check`; review.
  - Covers: AC-7, AC-8
- [x] **S8**: Answer review round 1 (R1-1 to R1-9, `review.md`), the one bounded step before round 2, the last.
  - Files (modify):
    - `templates/scaffold/.gitlab/aiops-gates.gitlab-ci.yml`: the job runs in every pipeline but tag pipelines; in
      one that is neither a merge request pipeline nor a push to the default branch it exits 1 with the reason and
      the procedure (R1-1). The engine goes into a fresh `mktemp -d`, git runs with `-c core.hooksPath=/dev/null`,
      python with `-I` (R1-4). `defaults/scaffold-history.json` regenerated.
    - `lib/sdlc_engine/forges/gitlab.py`: refuse a `CI_MERGE_REQUEST_PROJECT_ID` other than `CI_PROJECT_ID` (R1-2);
      `BOT_RE` matches `_bot\w*` (R1-7); a non-dict approval entry, or one with no non-empty username, is a
      ForgeError; ids match `[0-9]+` (R1-9).
    - `lib/sdlc_engine/guards/human_only.py`: the case-insensitive GraphQL `mutation` + `approv` check applies to
      `glab` only, so `gh` keeps 0029's checks (R1-5); an `api` path folds `//` and `/./` before matching, for `gh`
      and `glab` (R1-6, a stricter `gh` decision, logged); `tests/fixtures/guards-v0.4.3.json` records the changed
      definitions.
    - `lib/sdlc_engine/approvals.py`: the generic forge failure names the GitLab pipeline too (R1-9).
    - Docs: `templates/scaffold/docs/branch-protection.md` (R1-1 `workflow:rules` preferring merge request pipelines
      and "Skipped pipelines are considered successful" off; R1-2 forks; R1-3 pipeline variables "No one allowed"
      and a policy setting `AIOPS_FORGE`, `CI_API_V4_URL`, `SSL_CERT_FILE` at job level), `docs/adr/0007-…`,
      `docs/architecture.md` (the GitLab threat-model row; "Left open by 0030": R1-3, equal times fail, service
      accounts), `CHANGELOG.md` (R1-8: a GitHub `team` audit outside Actions needs `AIOPS_FORGE=github`).
  - Test first: `tests/test_lifecycle.py` `GitLabPart.test_job_runs_in_every_pipeline` (the job's rules omit no
    pipeline but tags; the script refuses other sources; a fresh temp dir and no hooks); `tests/test_forges.py`
    `GitLab.test_fork_pipeline_refused`, `test_budget`, and `test_fails_closed` cases (non-dict entry, empty
    username, non-ASCII digits), `test_author_and_bots_are_not_approvals` (`project_12_bot1`);
    `tests/test_guards.py` `HumanOnlyEveryRepo.test_0030_round1` (`//approve`, `/./approve`, `pulls/1//reviews`
    blocked; the `gh` GraphQL comment mutation passes as on main); `tests/test_engine.py`
    `GitLabAudit.test_validate_ci_under_gitlab` (the `http://` case exits non-zero, the message names the GitLab
    pipeline); `tests/test_cli.py` `Docs.test_docs_describe_0030` (forks, pipeline variables, `workflow:rules`,
    skipped pipelines, `AIOPS_FORGE=github` in the changelog). Each fails before the change.
  - Then: R1-8's corrections and test-name mapping in the Deviation log; `make check`; review round 2.
  - Covers: AC-1, AC-3, AC-6, AC-7, AC-8

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Versions' `created_at` isn't per push on some instance | low | an approval mapped to a wrong head | R-3's ordering check fails closed; spec Open question asks zoujagger to check a real MR before release |
| The token leaks from a merge request pipeline | medium | reads of the project | `read_api` project token, Reporter role, expiry (spec flags, docs) |
| A `glab` form the scan misses | medium | the agent approves a merge request | S4's dynamic-word reading as for `gh`; residuals named in "Left open by 0030" |
| `glab` reading changes a `gh` or corpus decision | low | decision drift | the 911-call corpus, `test_core_parity` and the `test_0029_*` tests replay unchanged |
| Cold start grows | low | AC-7 | `forges` stays lazy; S7 measures against v0.5.0 |
| `LOGIN_RE` widening accepts a GitHub-invalid login | certain, harmless | a role member who can't exist on GitHub never matches a review | documented; the refusal stays for malformed names |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_engine.py::GitLabAudit::test_merge_request_passes`, `::test_merge_request_fails`, `::test_base_commits_not_consulted`; `tests/test_forges.py::GitLab::test_reviews_map_each_approval_to_its_head`, `::test_author_and_bots_are_not_approvals` | integration, unit | a member's approval at a head containing the commit passes; author, bot, non-member, stale, too-old and empty-role fail |
| AC-2 | `tests/test_engine.py::GitLabAudit::test_push_merged_only`; `tests/test_forges.py::GitLab::test_pulls_for_reads_merged_state` | integration, unit | push pipelines accept only merged, approved merge requests |
| AC-3 | `tests/test_forges.py::GitLab::test_fails_closed`, `::test_redirect_refused`, `::test_token_never_in_messages`, `::test_timestamps`; `tests/test_cli.py::GitLabCli::test_validate_ci_under_gitlab` | unit, CLI | every read failure fails the audit; the token stays out of output and redirects |
| AC-4 | `tests/test_forges.py::Select`; `tests/test_cli.py::GitLabCli::test_solo_needs_no_forge`; existing hook-import tests | unit, CLI | forge choice per R-4; `solo` and hooks load no forge |
| AC-5 | `tests/test_engine.py::TeamAudit::test_gitlab_usernames_in_roles`, `::test_bad_usernames_refused` | unit | GitLab usernames accepted, GitHub lists still, malformed refused |
| AC-6 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0030_glab_approval`, `::test_0030_glab_scan_is_linear` | integration | `glab` approvals blocked in every repo; reads pass; linear |
| AC-7 | `tests/test_core_parity.py` (corpus), `tests/test_guards.py::HumanOnlyEveryRepo::test_0029_*`, `tests/test_forges.py::Forge` unchanged, `tests/test_core.py::Contracts::test_gitlab_conforms`, `make check`, cold start (S7 log) | regression | no decision drift; contract; latency |
| AC-8 | `tests/test_lifecycle.py::GitLabPart`, `tests/test_guards.py::HumanOnlyEveryRepo::test_0030_gitlab_pipeline_protected`, `tests/test_cli.py::Docs::test_docs_describe_0030`, `::test_changelog_has_the_release` | integration, docs | the part, its protection, the docs and 0.5.1 |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-13 | S1 | The refusal reads "isn't a GitHub login or GitLab username" (spec R-5: "isn't a GitHub or GitLab username"), and `ROLE_FIX` still says "add GitHub logins" | both keep v0.5.0's `TeamAudit.test_role_problems` unchanged (it asserts those substrings), as AC-7 asks | (S1) |
| 2026-12-13 | S3 | The CLI tests live in `tests/test_engine.py` `GitLabAudit` (`test_validate_ci_under_gitlab`, `test_forge_choice_fails_closed`, `test_solo_needs_no_forge_under_gitlab`), not `tests/test_cli.py` `GitLabCli`; `GitLabAudit` borrows `TeamAudit`'s fixture methods rather than inheriting (its tests would run twice). Four audit tests (`test_merge_request_passes`, `_fails`, `test_base_commits_not_consulted`, `test_push_merged_only`) passed at the red commit a3146e6: they cover S2's adapter in the audit; S3's red was the forge choice and the GitLab wording (`test_merge_request_messages_name_merge_requests`, `test_gitlab_empty_role`) | `TeamAudit`'s fixture is in `test_engine.py` | (S3) |
| 2026-12-13 | S3 | The audit's messages add "(merge request on GitLab)" and "(GitLab usernames on GitLab)" rather than rewording, so v0.5.0's `TeamAudit` assertions hold unchanged | AC-7 | (S3) |
| 2026-12-13 | S4 | G-GATE-08's reason and procedure keep v0.5.0's phrases and add "(a merge request on GitLab)" / "(approve the merge request on GitLab)", so `test_0029_forge_approval` and `_round1` hold unchanged; `test_0030_glab_scan_is_linear` passed at the red commit 67bf88c (it pins that the `glab` reading keeps R2-3's linear scan). The guards fixture records `_human_only`, `_forge_approval`, `_gh_word` and `_api_approves`; no new definition | AC-7 | (S4) |
| 2026-12-13 | S5 | Three v0.5.0 assertions that enumerate the scaffold change, as any new scaffold file makes them: `InstallState.test_init_records_every_file` installs `all,dsl,gitlab`, `test_core_is_fourteen_files` counts 23 opt-in files, `test_parse_parts` reads `all,dsl,gitlab` and `PARTS - LEGACY_PARTS == {dsl, gitlab}` (spec AC-7 named only R-4's changes). `HUMAN_OWNED_RE` gains `.gitlab/`; the "Not installed" line, `sdlc` help and setup's text name `gitlab` beside `dsl`; `CHANGELOG.md` opens `[Unreleased]`, since the scaffold changed after 0.5.0 (`scaffold-history.json`'s `unreleased`) | a new scaffold part; 0009's release rule | (S5) |
| 2026-12-13 | S6 | The roadmap marks the GitLab item done without an intent number (`test_docs_describe_0028` keeps roadmap items unnumbered) | an existing rule | (S6) |
| 2026-12-13 | S7 | Cold start, `scripts/cold-start.py --runs 20`, v0.5.0 (`git archive v0.5.0`) and this tree back to back, twice: `adapters.claude_code` 25.0 / 24.3 ms at v0.5.0, 24.3 / 25.7 ms here (at most +1.4 ms, within AC-7's +2 ms; the hook path's code is unchanged); `cli` 74.3 / 73.3 against 73.9 / 73.1 ms. The release test reads 0.5.0's section by name now that the version is 0.5.1 | AC-7's measurement | (S7) |
| 2026-12-13 | S7 | The red commit f1d750a moved only `test_cli`'s release pin; `test_shell_hooks.test_version_matches_changelog` pins the version too and moved to 0.5.1 in the green commit, with the CHANGELOG's `[0.5.1]` compare link | a second pin, missed at red (as 0029's S8 missed the README one) | (S7) |
| 2026-12-14 | S8 | R1-8, test names: `test_token_never_in_messages` is the `failure()` helper every `GitLab` failure test runs (the token in no reason, procedure or text); `Contracts.test_gitlab_conforms` is a line of the existing `Contracts` test (`tests/test_core.py:3417`); `test_too_many_pages` and `test_environment_refused` are their own tests beside `test_fails_closed`; the CLI tests are `GitLabAudit`'s (S3 row) | test layout, no coverage lost | (S8) |
| 2026-12-14 | S8 | `GitLab.test_budget` and the `http://` exit-status assertion passed at the red commit 2a558e0: the budget and the refusal existed, untested (R1-9 asked for the tests) | coverage, not behaviour | (S8) |
| 2026-12-14 | S8 | S5's `test_init_with_gitlab_writes_the_pipeline` asserted the rule `$CI_PIPELINE_SOURCE == "merge_request_event"`; R1-1 removed the rule, so it asserts the script's `merge_request_event)` case arm | R1-1 | (S8) |
| 2026-12-14 | S8 | The wide GraphQL check (`mutation` + `approv`, any case) applies to `glab` and to command words the guard can't know (`$G`, a glob): a dynamic word may be `glab`. A literal `gh` keeps 0029's names. The `//` and `/./` fold applies to `gh` too, a stricter `gh` decision (R1-6: `pulls/1//reviews` reaches the same endpoint); the corpus holds no such command | R1-5, R1-6 | (S8) |
| 2026-12-14 | S8 | The job fails in every pipeline but a merge request's and a push to the default branch, scheduled pipelines on the default branch included: a schedule can be made on any branch and would become a merge request's latest pipeline, so it can't be skipped (R1-1). `branch-protection.md` gives `workflow:rules` that keep one pipeline per merge request | R1-1 | (S8) |
