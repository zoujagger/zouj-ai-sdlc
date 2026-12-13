---
id: 0030
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 7cb037682180852086b9f6e79a05f1395951068f
score: 86/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-13
---

# Review: GitLab CI ForgeAdapter for GitLab.com and self-managed instances (round 1)

<!-- State 5 PRE-REVIEW. Written from fresh-context reviewer personas that did not write the code. Round 1 of at most
     two: the findings are answered by one bounded step, S8, with the plan re-approved. -->

## Summary
**CHANGES_REQUESTED, 86/100.** S1 to S7 are done and every AC has passing tests (verifier: VERIFIED, `make check`
1010 tests OK at 7cb0376; the 911-call corpus is the same blob as main's). The adapter itself held up under the
security reviewer's in-process probes. One HIGH finding is in the pipeline template: the audit job is absent from
every pipeline but merge request and default-branch pushes, so GitLab's "Pipelines must succeed" can be met by a
branch or API pipeline that has no audit (R1-1). Two MEDIUM findings correct claims the docs make (R1-2 forks, R1-3
overridable CI variables). One unlogged `gh` decision change (R1-5). The rest are MINOR and NIT.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 Merge request audit | ✅ met | `tests/test_engine.py:963` `GitLabAudit.test_merge_request_passes` (asserts the request URLs), `:970` `test_merge_request_fails` (no approval, non-member, author who is a member, token bot, older head, approval older than every version), `:990` `test_gitlab_empty_role`, `:994` `test_base_commits_not_consulted`; `tests/test_forges.py:306` `GitLab.test_reviews_map_each_approval_to_its_head` (equal time excluded, offset timezone) |
| AC-2 Push audit | ✅ met | `tests/test_engine.py:999` `test_push_merged_only`; `tests/test_forges.py:336` `test_pulls_for_reads_merged_state` |
| AC-3 Fails closed | ✅ met | `tests/test_forges.py:363` `test_fails_closed` (401/404/500, 201, timeout, non-JSON, missing fields, bad timestamp or sha, equal and unordered times), `:386` 101 pages, `:391` environment (no token, `http://`, `file://`, bad project id, no `CI_JOB_TOKEN` fallback), `:403` a real 302 not followed, token only in `unredirected_hdrs`; `tests/test_engine.py:1034` CLI. No GitLab test of the 60 s budget (R1-9) |
| AC-4 Forge choice and loading | ✅ met | `tests/test_forges.py:460`, `:466` `Select`; `tests/test_engine.py:1044` `test_forge_choice_fails_closed`, `:1054` `test_solo_needs_no_forge_under_gitlab` (subprocess: no `forges` module); `tests/test_core.py:3464` (hook path loads no `typing`, `guards`, `contracts`, `forges`) |
| AC-5 Usernames | ✅ met | `tests/test_engine.py:829` `test_gitlab_usernames_in_roles`, `:836` `test_bad_usernames_refused`; v0.5.0's `TeamAudit` tests unchanged |
| AC-6 G-GATE-08 for glab | ✅ met (listed forms) | `tests/test_guards.py:1490` `test_0030_glab_approval` (every AC-6 form and 9 more blocked, the pass forms pass, with and without `.aiops/`), `:1534` linear. `//approve` and `/./approve` pass (R1-6) |
| AC-7 Invariants | ⚠️ one unlogged change | corpus unchanged; `test_forges.py` `Forge` untouched; `Contracts` conformance; cold start +1.4 ms at most (Deviation log, S7). But a `gh api graphql` mutation that only mentions "approved" is now G-GATE-08, allowed on main (R1-5) |
| AC-8 Template, docs, release | ✅ met | `tests/test_lifecycle.py:920` `GitLabPart`; `tests/test_guards.py:580` protected path; `tests/test_cli.py:977` `test_docs_describe_0030`; `:1701` release; 0.5.1 in `plugin.json` and `CHANGELOG.md` |

## Security
- **[HIGH] R1-1 `templates/scaffold/.gitlab/aiops-gates.gitlab-ci.yml:14-16`: the job is missing from other
  pipelines.** Its `rules:` add it to `merge_request_event` and to pushes to the default branch only. GitLab's
  "Pipelines must succeed" reads the merge request's head pipeline, the latest for the source branch's head sha,
  branch and API pipelines included, and has no per-job required check. Exploit path: the agent runs
  `glab ci run -b <branch>` (an `api` pipeline) or pushes where `workflow:rules` allow branch pipelines; that pipeline
  goes green without `aiops-gates`, becomes the head pipeline, and the merge request is mergeable with no role
  approval. A pipeline execution policy built from the template inherits the same rules. Only the push audit on main
  notices, after the merge. (Head-pipeline selection read from GitLab's source, not seen on an instance.)
  → the job runs in every pipeline but tag pipelines; outside a merge request pipeline and a push to the default
  branch it fails with the reason and the procedure. Document `workflow:rules` that prefer merge request pipelines,
  and "Skipped pipelines are considered successful" off. A test pins the rules.
- **[MEDIUM] R1-2 `templates/scaffold/docs/branch-protection.md:45`, ADR 0007, spec flag 1: forks don't fail
  closed.** A fork's merge request pipeline runs in the fork, with the fork's `.gitlab-ci.yml` and the fork's own
  variables; it can drop the job or set its own `GITLAB_TOKEN`, and the parent's "Pipelines must succeed" accepts it.
  → reword: under `team`, run fork pipelines in the parent project or don't accept fork merge requests; the push
  audit on main is the backstop. In the engine, `GitLabForge` refuses a `CI_MERGE_REQUEST_PROJECT_ID` other than
  `CI_PROJECT_ID` (a test).
- **[MEDIUM] R1-3 `lib/sdlc_engine/forges/gitlab.py:84-88`: the audit trusts overridable CI variables.**
  `.gitlab-ci.yml` and pipeline variables outrank predefined ones, so a merge request's yaml or an `api` pipeline
  with variables can set `CI_API_V4_URL` to another host, which then receives `GITLAB_TOKEN` and answers with
  invented approvals; project variables also reach a policy's jobs. `select()` adds nothing: a wrong forge fails.
  → document: restrict pipeline variables ("No one allowed"), and have a pipeline execution policy set
  `AIOPS_FORGE`, `CI_API_V4_URL` and `SSL_CERT_FILE` at job level; threat model row and "Left open by 0030".
- **[MINOR] R1-4 `aiops-gates.gitlab-ci.yml:23-25,40`: the engine is fetched into a fixed path.**
  `$CI_BUILDS_DIR/zouj-ai-sdlc` persists on shell runners and some others; `git init` keeps an existing `.git`, so a
  planted `.git/hooks/post-checkout` runs with `GITLAB_TOKEN` in its environment. → a fresh `mktemp -d`, git with
  `-c core.hooksPath=/dev/null`, `python3 -I`.
- **[MINOR] R1-6 `lib/sdlc_engine/guards/human_only.py:362`: path spellings.** `glab api -XPOST
  projects/1/merge_requests/5//approve` and `…/5/./approve` pass (confirmed in-process); nginx and Workhorse fold
  `//`. The same holds for `gh` (`pulls/1//reviews`). → fold `//` and `/./` in an `api` path before matching, for
  both (a stricter `gh` decision, logged); `glab merge-request approve`, if the alias exists, read as `mr`.
- **[LOW] R1-7 `lib/sdlc_engine/forges/gitlab.py:29`: `BOT_RE` misses `project_12_bot1`.** → `_bot\w*`; service
  accounts (`service_account_*`) documented: they count only if a human names them in `team.roles`.
- **[LOW, pre-release]** The meaning of versions' `created_at` and `approved_at` on every tier is unconfirmed
  offline (the spec's open question). If `created_at` were the committer date, a backdated push could take an earlier
  approval. zoujagger confirms on a real merge request before tagging.
- Spec flags: the token in merge request pipelines, partially (R1-3); the pipeline the audit runs in, **not as
  stated** (R1-1, R1-2); the derived head, yes in code (strict `<`, ordering, `""` is stale; open question above);
  `glab` approvals, mostly (R1-6); usernames, documented.

## Plan conformance
S1 to S7 done, every red commit tests only, every green commit with `Red:`/`Green:` lines; nine Deviation-log rows.
Not logged or to correct:
- **R1-5** `human_only.py:356`: the case-insensitive `mutation` + `approv` GraphQL check runs for `gh` too, so
  `gh api graphql -f query='mutation { addComment(… "approved") }'` is G-GATE-08 here and allowed on main (confirmed
  in-process). AC-7 says `gh` decisions don't change. → apply it to `glab` segments only (gh keeps 0029's checks).
- **R1-8** `CHANGELOG.md` says "Nothing changes for GitHub", but a `team` audit on GitHub outside GitHub Actions now
  needs `AIOPS_FORGE=github` (R-4, by design). `docs/architecture.md:507` says equal version times "are read as the
  versions say"; the code fails them. Test names that differ from the plan aren't logged
  (`test_token_never_in_messages` is the `failure()` helper; `Contracts.test_gitlab_conforms` is folded into
  `Contracts`; `test_too_many_pages` and `test_environment_refused` are separate tests; the CLI tests are in
  `GitLabAudit`). → correct and log.
- The S6 green body records one failing test at that commit, fixed in the same body by regenerating the history
  (the S7 run covers it).

## Test-first evidence
Every step has a red commit touching only `tests/`, then a green commit naming it with `Red:` and `Green:` lines:
S1 45d4591 → 3c55271, S2 0be69a1 → f5678c9, S3 a3146e6 → b9f1ed5, S4 67bf88c → 2c864b0, S5 f15dcbe → b432f64,
S6 be781f5 → efb5ad8, S7 f1d750a → 7cb0376. Tests that passed at their red commit are logged with the reason (S3's
four audit tests, S4's linear-scan test); S7's second version pin moved in the green commit (logged).

## Maintainability
- **[NIT] R1-9**
  - `gitlab.py:162-176` `_approvals`: a non-dict entry raises TypeError, and `user: null` or no `username` becomes
    login `""` (harmless, never a role member). → ForgeError for both.
  - `gitlab.py:99,249`: `str.isdigit()` accepts non-ASCII digits (`"٤٢"`). → `[0-9]+`.
  - `approvals.py:337`: the generic forge failure names `aiops-gates.yml` under GitLab too. → name the forge's
    pipeline.
  - Tests: no GitLab 60 s budget test; `tests/test_engine.py:1040` checks the `http://` message, not the exit status.
  - The HTTP code is a copy of `github.py`'s, by the spec's decision.
- Not taken: a `.gitlab/CODEOWNERS` in the `gitlab` part. `branch-protection.md` says where GitLab reads CODEOWNERS
  and what to cover; shipping a second file changes the scaffold enumerations for a duplicate.

## Score
| Category | Weight | Score | Note |
|---|---|---|---|
| Spec conformance | 40 | 37 | every AC met; the fork claim inaccurate |
| Security | 25 | 19 | R1-1 HIGH; R1-2, R1-3 MEDIUM; R1-4, R1-6 |
| Test quality & test-first | 20 | 18 | red then green throughout; edge shapes and the budget untested |
| Plan conformance | 10 | 9 | R1-5 unlogged, R1-8 |
| Maintainability | 5 | 3 | R1-9; copied HTTP code |
| **Total** | 100 | **86** | |

## Verdict
CHANGES_REQUESTED: R1-1 (HIGH) and R1-5 (an unlogged `gh` decision change) must be answered before a PASS. Plan
step S8 answers R1-1 to R1-9 test-first, then review round 2, the last.
