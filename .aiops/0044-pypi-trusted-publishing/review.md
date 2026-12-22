---
id: 0044
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: e5ddcba9d2197ae2b7a92a24ce18f6f0b7a3e37c
score: 93/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-22
---

# Review: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. Round 2. -->

## Summary
What the branch adds:
- `.github/workflows/release.yml`, with three jobs:
  - `verify` (`contents: read`, no persisted credentials) checks the tag (`scripts/release.py check-version`), that
    the commit is on `main`, runs `make check` with `ci.yml`'s Python 3.12, Node 22, ruff and `build` pins, and
    builds exactly one sdist and one wheel;
  - `publish` (environment `pypi`, `id-token: write`, no checkout or `run:`, `pypa/gh-action-pypi-publish` pinned to
    the v1.14.3 commit) uploads them through Trusted Publishing;
  - `github-release` (`contents: write`) creates the Release from the CHANGELOG section or generated notes, and is
    re-run safe.
- `build==1.6.1` replaces the yanked 1.5.1.
- CONTRIBUTING.md documents the route, the approval checklist and re-tagging.

Round 1 (CHANGES_REQUESTED at `002b588`, 89/100, by the human's choice to fix first) asked for six changes. Round 2
found all six addressed in `e5ddcba`, with no new bug. `make check` passed with 1531 tests and `make build` passed.
There is no BLOCKER, CRITICAL, HIGH or MEDIUM code finding. The remaining risks are GitHub settings for the human.
Verdict: PASS, 93/100. The GitHub/PyPI halves of AC-1 and AC-3 are proven only by the first real tag (stress-test
decision 1).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met (locally; end to end on the first tag) | `tests/test_release.py::CheckVersion::test_matching_tag_passes`, `test_real_repo_matches_its_own_version`; `Workflow::test_trigger_is_v_tags_only`, `test_permissions_are_least_privilege`, `test_no_secret_or_token`, `test_publish_job_shape`, `test_concurrency_serialises_runs_of_one_tag`. Remote, read-only: no repository or `pypi` secrets; `pypi` has required reviewer `zoujagger` and a `v*` tag deployment policy; `7245906f…` is the v1.14.3 commit |
| AC-2 | ✅ met | `CheckVersion::test_non_semver_tags_fail`, `test_each_mismatch_is_named`, `test_unreadable_file_fails_closed`, `test_python39_fallback_reads_the_project_table`; `Workflow::test_verify_job_checks_before_building`. Every `verify` failure emits `::error::` (`release.yml:34,42,58,64,69`); `publish` `needs: verify`. By hand: `v9.9.9` names all three mismatches; `v0.8.0-rc1` → `is not vX.Y.Z` |
| AC-3 | ✅ met (locally; end to end on the first tag) | `Notes::*` incl. `test_unwritable_out_is_one_line`; `Workflow::test_github_release_job`; `notes 0.7.1` → 0, `notes 9.9.9` → 3 (generated notes + `::warning::`) |
| AC-4 | ✅ met | `tests/test_shell_hooks.py::ShellHooks::test_ci_pins_tools`; `Pins::test_no_tracked_file_pins_the_yanked_build`; `Workflow::test_tool_pins_match_ci` (ruff, build, Python 3.12, Node 22 equal to `ci.yml`) |
| AC-5 | ✅ met | `tests/test_docs.py::ReleaseDocs::test_release_route_is_documented` (route, setup, approval checklist, re-tag, tag ruleset, CODEOWNERS, failures, `twine` fallback), `test_release_build_needs_no_cache_cleaning` |

## Security
Security reviewer, round 2: PASS, 0 critical/high, 23/25.

Verified sound:
- the tag-only trigger;
- read-only defaults;
- `id-token: write` only in `publish`, with nothing from the repository running there;
- every `github.*` value goes through `env:`, and the version output is written after the strict regex matched;
- a run-scoped artifact with the exact two-file check;
- no secrets;
- `persist-credentials: false` on both checkouts;
- the publish action is sha-pinned, and `setup-node@v6` and `setup-python@v7` resolve.

Round-1 findings:
- **MEDIUM, ancestry check removable by the tag's own workflow:** now documented as a configuration residual, with
  an approver checklist and a tag-ruleset recommendation in CONTRIBUTING.md.
- **LOW, the CODEOWNERS claim:** addressed in CONTRIBUTING.md.
- **LOW, persisted token:** fixed.
- **LOW, action major tags:** accepted by the spec.

Remaining:
- [LOW] `.github/workflows/release.yml:107-130`: `GH_TOKEN` (`contents: write`) is in the environment of the step that
  runs `scripts/release.py notes`, so a changed script on a tagged side-branch commit could use it after the
  deployment is approved. → Optional: generate the notes in an earlier step without the token.
- [LOW] GitHub setting: the `pypi` environment has `can_admins_bypass: true` with a single admin who is also the
  reviewer (`prevent_self_review: false`). → Human: turn off "Allow administrators to bypass configured protection
  rules", or accept it as a residual.

| Spec flag | Mitigated? | Evidence |
|---|---|---|
| A tag on any commit would publish it | Partly (config) | ancestry check, `v*` deployment policy, required reviewer, publisher bound to `release.yml` + `pypi`, approver checklist; no tag ruleset yet, admins can bypass |
| The tagged commit's own release.yml runs | Partly, documented | CONTRIBUTING.md says CODEOWNERS isn't enforced; the deployment approval is the effective control |
| OIDC token exposure | Yes | `release.yml:79-92` |
| Third-party action supply chain | Yes | publish action sha-pinned; `gh` for the Release |
| Shipping unintended files | Yes | CI build from the tag checkout after `make check`; exact two-file check |
| Irreversible publish | Yes | all checks before `publish`; reviewer approval; reject-before-re-tag documented |

Residual GitHub settings (human steps, none in code):
- a `refs/tags/v*` ruleset;
- the admin bypass on `pypi`;
- code-owner reviews on `main`.

## Plan conformance
S1 to S5 are done, plus the round-1 fixes. The Deviation log holds three rows, each with its commit:
- `3ff46f3`: the pin-equality test placement;
- `e5ddcba`: the wrong Node statement in the Approach;
- `e5ddcba`: the round-1 fixes, including the Makefile lint line.

No out-of-scope change. The approved spec is unchanged.

## Test-first evidence
Every commit carries `Red:` and `Green:` lines naming the failing tests:
- S1 `5027f68`;
- S2 `bab7b3e`;
- S3 `9cfb067`;
- S4 `3ff46f3`, plus the dry run on a detached worktree of `v0.7.1`;
- S5 `002b588`;
- the round-1 fixes `e5ddcba`: seven failing tests named.

Tests and code are committed together, so the red runs are attested by the commit bodies.

## Follow-ups (not blocking)
- GitHub settings: a `v*` tag ruleset, turning off the admin bypass on `pypi`, and code-owner reviews on `main`.
- Optional: generate the release notes in a step without `GH_TOKEN`, and set `GH_REPO: ${{ github.repository }}` in
  `github-release`.
- `scripts/release.py`'s Python 3.9/3.10 reader misses `[[array.tables]]` and `[project] # comment` headers (local
  pre-check only; CI uses `tomllib`).
- The re-run comment says "missing archives", but `--clobber` overwrites with identical bytes. A leftover draft release
  counts as complete on a re-run (not verified).
- The `--generate-notes` fallback is unreachable while the tests require a CHANGELOG section for the version.
- Optional hardening: pin `actions/download-artifact`, which runs beside the OIDC token, to a sha.
- The CHANGELOG entry goes in the next release commit.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | every R met; end to end only on the first tag |
| Security | 25 | 23 | config residuals (no tag ruleset, admin bypass); token in the notes step's environment |
| Test quality & test-first | 20 | 18 | each fix pinned; strict text tests; red attested in commit bodies |
| Plan conformance | 10 | 9 | deviations logged with commits; the plan's Node statement was wrong (now logged) |
| Maintainability | 5 | 4 | fallback TOML reader narrower than TOML |
| **Total** | 100 | 93 | PASS: ≥ 80, no BLOCKER or CRITICAL/HIGH, every AC met |
