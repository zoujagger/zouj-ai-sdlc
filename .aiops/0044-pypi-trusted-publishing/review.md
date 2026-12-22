---
id: 0044
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 002b58860d7e49d90e1cdf4ac8ac17bb81561eb7
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-22
---

# Review: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
What the branch adds:
- `.github/workflows/release.yml`, which runs three jobs: `verify` (`contents: read`), then `publish` (environment
  `pypi`, `id-token: write`, no checkout, `pypa/gh-action-pypi-publish` pinned to the v1.14.3 commit), then
  `github-release` (`contents: write`).
- `scripts/release.py`, with the `check-version` and `notes` subcommands.
- `build==1.6.1` in place of the yanked 1.5.1.
- The tag-driven release route in CONTRIBUTING.md.

All five ACs are met as far as local checks reach: `make check` passed with 1527 tests and `make build` passed. The
GitHub/PyPI parts of AC-1 and AC-3 wait for the first real tag (stress-test decision 1). There is no BLOCKER and no
CRITICAL/HIGH finding, and the score is 89. The rule allows a PASS, but the human chose to fix the release-path
findings first (2026-12-22): a failed or wrong publish can't be undone. Verdict: CHANGES_REQUESTED, with the fixes
listed under "Changes requested".

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met (locally; end to end on the first tag) | `tests/test_release.py::CheckVersion::test_matching_tag_passes` (:43), `test_real_repo_matches_its_own_version` (:102); `Workflow::test_trigger_is_v_tags_only` (:231), `test_permissions_are_least_privilege` (:239), `test_no_secret_or_token` (:249), `test_publish_job_shape` (:253). Verifier, read-only remote checks: no repository or `pypi` environment secrets; `pypi` has required reviewer `zoujagger` and a `v*` tag deployment policy; `7245906f…` is the commit of v1.14.3 |
| AC-2 | ✅ met | `CheckVersion::test_non_semver_tags_fail` (:49), `test_each_mismatch_is_named` (:57), `test_unreadable_file_fails_closed` (:72), `test_python39_fallback_reads_the_project_table` (:87); `Workflow::test_verify_job_checks_before_building` (:264); `publish` `needs: verify`. ⚠️ R-3's `::error::` line is missing for `make check` and build failures (code-reviewer, verifier) |
| AC-3 | ✅ met (locally; end to end on the first tag) | `tests/test_release.py::Notes::*` (:139-180); `Workflow::test_github_release_job` (:274) |
| AC-4 | ✅ met | `tests/test_shell_hooks.py::ShellHooks::test_ci_pins_tools` (:626); `tests/test_release.py::Pins::test_no_tracked_file_pins_the_yanked_build` (:186); `Workflow::test_tool_pins_match_ci` (:283); `git grep 'build==1\.5\.1'` outside the records finds nothing |
| AC-5 | ✅ met | `tests/test_docs.py::ReleaseDocs::test_release_route_is_documented` (:114), `test_release_build_needs_no_cache_cleaning` |

## Security
Security reviewer: PASS, 0 critical/high, 22/25.

Verified sound:
- the action pin (tag object `aef6c9b6…` → commit `7245906f…`);
- `push: tags: ["v*"]` as the only trigger;
- workflow-default and repository-default `contents: read`;
- `id-token: write` only in `publish`, where no checkout and no `run:` step happens;
- every `github.*` value reaches a shell through `env:`, and the version output is written only after the strict tag
  regex matched;
- a run-scoped artifact handoff with the exact two-file `dist/` check;
- no secrets referenced or logged.

Findings:
- [MEDIUM] `.github/workflows/release.yml:37-43`: the main-ancestry check runs in the tag's own copy of
  `release.yml`, so a tag on a side-branch commit whose workflow drops it reaches the deployment approval. The repo
  has no tag rulesets (`rulesets: []`), `prevent_self_review: false`, and there is one maintainer. → GitHub
  configuration, a human step: a tag ruleset on `refs/tags/v*` (restrict creation, block deletion and updates).
  CONTRIBUTING.md should tell the approver to confirm the run's commit is on `main`, and that the "Tagged commit is
  on main" step passed, before approving.
- [LOW] spec.md flag 2: "/.github/ is under CODEOWNERS review", but branch protection doesn't require code-owner
  reviews (`require_code_owner_reviews: false`). → Reword the mitigation to what holds (the `aiops-gates` audit plus
  the deployment approval), or enable the setting (human).
- [LOW] `.github/workflows/release.yml:95`: `github-release`'s checkout persists the `contents: write` token in
  `.git/config` while `scripts/release.py` runs. → `persist-credentials: false` (also on `verify`'s checkout).
- [LOW] `.github/workflows/release.yml:51,83`: build tools are pinned by version, and GitHub's actions by major tag.
  The spec accepted this. `actions/download-artifact` runs beside the OIDC token. → Optional: pin it to a full sha.

| Spec flag | Mitigated? | Evidence |
|---|---|---|
| A tag on any commit would publish it | Partly | ancestry check (removable by the tag's own workflow), `v*` deployment policy, required reviewer, publisher bound to `release.yml` + `pypi`; no tag ruleset |
| The tagged commit's own release.yml runs | Partly | holds only through the ancestry check and main's protection; the reviewer is the effective control |
| OIDC token exposure | Yes | `release.yml:79-87` |
| Third-party action supply chain | Yes | publish action sha-pinned; `gh` for the Release |
| Shipping unintended files | Yes | CI build from the tag checkout after `make check`; exact two-file check |
| Irreversible publish | Yes | every check before `publish`; reviewer approval |

## Plan conformance
S1 to S5 are all done, in order, and every file named in the plan was changed as planned. Deviations:
- **Logged:** the pin-equality test lives in `test_release.py` instead of `test_ci_pins_tools`.
- **Not logged (code-reviewer):** the plan's Approach says `verify` drops Node because "`make check` doesn't need
  them". That is wrong: `tests/test_opencode_plugin.py` runs `node` and isn't skipped under `CI`, so `verify` would
  use the runner's Node instead of `ci.yml`'s Node 22.

Additions that change no behaviour beyond the plan:
- the extra test `test_python39_fallback_reads_the_project_table`;
- S3 excludes its own test file by splitting the string instead of by path.

No out-of-scope change shipped.

## Test-first evidence
Each step commit carries `Red:` and `Green:` lines naming the failing tests:
- S1 `5027f68`: 14 failures, the script missing;
- S2 `bab7b3e`: 8 failures, no subcommand;
- S3 `9cfb067`: `test_ci_pins_tools` and the repository scan found 1.5.1;
- S4 `3ff46f3`: Workflow tests errored with no file; also records the dry run on a detached worktree of `v0.7.1`;
- S5 `002b588`: the docs test found no route.

Test and code are committed together, so the red runs are attested by the commit bodies. S2's "lint green" didn't
cover `scripts/`, which `make lint` doesn't scan.

## Changes requested
1. `verify`: set up Node 22 as `ci.yml` does (`actions/setup-node@v6`, `node-version: "22"`), and pin it in
   `test_tool_pins_match_ci`. Log the wrong plan statement in the Deviation log.
2. `verify`: emit a `::error::` line naming the cause when `make check` or the build fails (R-3).
3. CONTRIBUTING.md "When a run fails":
   - before deleting and re-pushing a tag, reject the pending `pypi` deployment or cancel the run;
   - before approving any deployment, check that the run's commit is on `main` and that `verify` passed;
   - recommend a `v*` tag ruleset (security MEDIUM).
4. `persist-credentials: false` on the `verify` and `github-release` checkouts.
5. spec flag 2's residual: CONTRIBUTING.md states that CODEOWNERS isn't enforced. The approved spec isn't edited,
   which would void its gate. Branch protection is the human's choice.
6. Cheap LOWs:
   - `scripts/release.py`'s 3.9/3.10 fallback accepts a trailing `# comment` and single quotes;
   - an unwritable `--out` gives one `release:` line and exit 1, not a traceback;
   - `ruff check` covers `scripts/release.py`;
   - a test pins R-1's `concurrency` block.

Not requested (noted):
- The `--generate-notes` fallback can't currently be reached, because `test_real_changelog_has_the_current_release`
  needs a section.
- A re-run treats a leftover draft release as complete (not verified).
- Hash-pinning the build tools.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | R-3's `::error::` wording; `verify` diverges from `ci.yml`'s Node |
| Security | 25 | 22 | security reviewer: tag-ancestry check removable by the tag's own workflow (MEDIUM, config), persisted write token, CODEOWNERS not enforced |
| Test quality & test-first | 20 | 17 | strict text tests (false failures only); concurrency untested; `scripts/` outside lint |
| Plan conformance | 10 | 9 | the Node statement in the plan is wrong and unlogged |
| Maintainability | 5 | 4 | fallback parser narrower than TOML; `--out` traceback |
| **Total** | 100 | 89 | PASS needs ≥ 80, no BLOCKER, every AC met; CHANGES_REQUESTED by the human's choice to fix first |
