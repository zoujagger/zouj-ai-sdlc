<!-- PR description for intent 0030, generated in state 5. `gh pr create --body-file` it. -->
## GitLab CI ForgeAdapter for GitLab.com and self-managed instances (0.5.1)

**Intent:** `.aiops/0030-gitlab-forge-adapter/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 93/100 at `892f828`. Round 2 final review verified S8 resolved all nine Round 1 findings.

### What and why
A release, **0.5.1**:
- **GitLab CI `ForgeAdapter`.** `GitLabForge` supports GitLab.com and self-managed instances, deriving approval heads from merge request versions and failing closed on unreadable API responses. It uses `GITLAB_TOKEN` with `read_api`, with no `CI_JOB_TOKEN` fallback.
- **Forge selection.** Team audits select GitLab or GitHub from CI environment variables or `AIOPS_FORGE`; `solo` and hook paths do not load the forge package.
- **G-GATE-08 covers `glab`.** It refuses merge request approvals through `glab mr approve`, REST approval writes, GraphQL approval operations, aliases and dynamic command forms. The 911-call guard corpus remains unchanged.
- **Opt-in GitLab scaffold.** `sdlc init|setup --with gitlab` adds the GitLab gate template, which adopters include from `.gitlab-ci.yml`. The job runs for all non-tag pipelines and fails closed on unsupported pipeline sources.
- **Round 1 fixes.** S8 addresses R1-1 through R1-9, including fork pipeline refusal, isolated engine execution, normalized API paths, bot usernames, malformed responses, and the documentation and threat-model corrections.

### Acceptance criteria
- [x] AC-1 Merge request approvals are checked against the gate role and the head that contains each approval commit (`tests/test_engine.py`, `tests/test_forges.py`)
- [x] AC-2 Push audits require an approved merged merge request (`tests/test_engine.py`, `tests/test_forges.py`)
- [x] AC-3 GitLab API errors, redirects, malformed bodies and budgets fail closed (`tests/test_forges.py`)
- [x] AC-4 Forge selection is lazy; `solo` and hook paths load no forge modules (`tests/test_forges.py`, `tests/test_engine.py`, `tests/test_core.py`)
- [x] AC-5 GitHub and GitLab usernames are accepted in role lists (`tests/test_engine.py`)
- [x] AC-6 G-GATE-08 blocks the specified `glab` approval forms (`tests/test_guards.py`)
- [x] AC-7 Guard corpus is unchanged and hook cold start stays within budget (`make check`, plan verification)
- [x] AC-8 GitLab scaffold, docs and 0.5.1 release are covered (`tests/test_lifecycle.py`, `tests/test_cli.py`)

`make check`: **1015 tests OK**. The first sandboxed attempt could not bind loopback for two redirect tests; the
rerun with local socket permission passed. `bin/sdlc validate`: zero artifact errors.

### Deviations from plan
S8 resolves Round 1 findings R1-1 through R1-9. The plan records the test-name mapping and the stricter `gh` API
path normalization. No other deviations remain unrecorded.

### Risks and rollback
- Before tagging, confirm on a live GitLab merge request with two pushes that `/versions` `created_at` is the
  server-side version time used to map approvals to heads.
- GitLab pipeline variables and fork pipeline configuration remain trust boundaries; the setup guide documents
  restrictions and mitigations.
- Roll back by pinning adopters' `ZOUJ_SDLC_REF` to the prior release.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
