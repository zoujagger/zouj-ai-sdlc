---
id: 0044
title: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions
status: Approved
spec: ./spec.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T07:06:52Z
approved-via: cli
approved-sha256: 6034ee9f4133db2fb346c4ad998488c231a03342bc208e36e6d4f730728a2102
---

# Plan: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

## Approach
Logic first, YAML last, docs at the end. Five TDD cycles:

1. `scripts/release.py check-version` (spec R-4), a stdlib script that the workflow calls and a maintainer can run
   before tagging. The tests import it by path (`importlib.util.spec_from_file_location`, the way the scripts are
   loaded elsewhere in `tests/`). They build their CHANGELOG, `pyproject.toml` and `plugin.json` fixtures in a
   temporary root, which the script takes as `--root` (default: the repository top, `Path(__file__).parents[1]`).
2. `scripts/release.py notes` (R-4), the CHANGELOG section extractor.
3. The `build` pin (R-7): `ci.yml` and CONTRIBUTING.md move to `build==1.6.1`. `test_ci_pins_tools`
   (`tests/test_shell_hooks.py:621`) gains the `build` assertion, and a repository scan refuses `build==1.5.1`
   outside the historical records.
4. `.github/workflows/release.yml` (R-1 to R-3, R-5, R-6, R-8), pinned by a text test of its shape. Its `verify` job
   copies `ci.yml`'s `check` toolchain (`.github/workflows/ci.yml:15-33`) minus Node and Claude Code (`make check`
   doesn't need them; `make validate` is CI's separate step).
5. Docs (R-9): CONTRIBUTING.md "Building a release", plus three stale sentences: `docs/install.md:25` ("PyPI upload
   … is not part of this implementation"), `README.md:322` and the roadmap's 0.7.x item (`docs/roadmap.md:97`).
   The existing `ReleaseDocs.test_release_build_needs_no_cache_cleaning` (`tests/test_docs.py:98`) keeps passing.

Reused as they are: `scripts/build-package.py` (reproducible archives), `PackageBuild` (`tests/test_packaging.py:182`,
which runs in the release's `make check` once `build` is installed), and the `aiops-gates` audit and CODEOWNERS on
`/.github/` (`.github/CODEOWNERS`).

The pinned action, resolved through the GitHub API on 2026-12-22: `pypa/gh-action-pypi-publish` v1.14.3 (latest
release, 2026-10-20) is commit `7245906fb61fa33a13554f9d5fb856fe61758086`. The annotated tag object
`aef6c9b6…` is not the commit.

Locally, `PackageBuild` needs `build`: the throwaway venv `~/.cache/sdlc-pkgtest/venv` is upgraded to
`build==1.6.1` in S3. The full suite runs as `make check PY=$HOME/.cache/sdlc-pkgtest/venv/bin/python`.

Stress-test decisions (zoujagger, 2026-12-22):
1. Rehearsal is local only: the tests plus S4's detached-worktree dry run. The first real release is the end-to-end
   test, with the `pypi` reviewer as the last stop. No throwaway tag, no TestPyPI.
2. If PyPI succeeds and the GitHub Release fails, re-run the idempotent `github-release` job. There is no draft
   release, so `contents: write` stays out of `verify` and `publish`.
3. YAML is checked by the text tests and by GitHub's own parse when the branch is pushed. No actionlint.

Sketch of `release.yml` (S4; the final text is whatever passes the S4 tests):
```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions:
  contents: read
concurrency:
  group: release-${{ github.ref }}
  cancel-in-progress: false
jobs:
  verify:        # checkout@v4 fetch-depth 0 · release.py check-version "$GITHUB_REF_NAME" · merge-base --is-ancestor
                 # HEAD origin/main · setup-python 3.12 · shellcheck, ruff==0.6.9, build==1.6.1 · make check ·
                 # build-package.py · exactly one sdist + one wheel of that version · upload-artifact dist
  publish:       # needs verify · environment pypi (url …/project/zouj-ai-sdlc/<version>/) · permissions id-token: write
                 # download-artifact dist · pypa/gh-action-pypi-publish@7245906f… # v1.14.3   (no checkout)
  github-release: # needs publish · permissions contents: write · checkout tag · download dist · release.py notes ·
                  # gh release create --verify-tag (notes file | --generate-notes + ::warning::) · re-run: gh release upload --clobber
```

## Steps
- [x] **S1**: Add `scripts/release.py check-version <tag>`
  - Files: `scripts/release.py` (create); `tests/test_release.py` (create: class `CheckVersion`)
  - Test first (red: the script doesn't exist):
    - `test_matching_tag_passes`: a root whose three files say `1.2.3` → `check-version v1.2.3` exits 0, no output.
    - `test_non_semver_tags_fail`: `v1.2`, `1.2.3`, `v1.2.3-rc1`, `v01.2.3`, `v1.2.3.4` each exit 1 and print
      `is not vX.Y.Z`.
    - `test_each_mismatch_is_named`: `pyproject.toml`, root `plugin.json` and packaged `plugin.json` each differing
      in turn → exit 1, the output names that file and both versions.
    - `test_unreadable_file_fails_closed`: a missing `pyproject.toml`, and a `plugin.json` that isn't JSON → exit 1,
      one line, no traceback.
    - `test_real_repo_matches_its_own_version`: `--root` the repository and `v` + `plugin.json`'s version → exit 0,
      so the next release's bump keeps the three in step.
  - Notes: `pyproject.toml` read with `tomllib` where available (3.11+), else a stdlib line match of
    `^version = "…"` under `[project]` (Python 3.9 floor; no new dependency).
  - Covers: AC-1, AC-2
- [x] **S2**: Add `scripts/release.py notes <version> --out <file>`
  - Files: `scripts/release.py` (modify); `tests/test_release.py` (modify: class `Notes`)
  - Test first (red: no `notes` subcommand):
    - `test_section_body_is_written`: a CHANGELOG with `[Unreleased]`, `[1.2.3]`, `[1.2.2]` and link references →
      exit 0, the file holds exactly the `[1.2.3]` body (no heading, no `[1.2.2]` text, no `[x]: https://…`
      lines), trimmed.
    - `test_last_section_stops_before_links`: the oldest section, followed only by link references → the link
      lines are excluded.
    - `test_missing_or_empty_section_exits_3`: `notes 9.9.9`, and a heading with an empty body → exit 3, the out file
      isn't created.
    - `test_unreadable_changelog_exits_1`.
    - `test_real_changelog_has_the_current_release`: `notes <plugin.json version>` on the repository → exit 0 and
      non-empty.
  - Covers: AC-3
- [x] **S3**: Replace the yanked `build==1.5.1` pin with `build==1.6.1`
  - Files: `.github/workflows/ci.yml` (modify: line 28); `CONTRIBUTING.md` (modify: the pin in "Building a release");
    `tests/test_shell_hooks.py` (modify: `test_ci_pins_tools` asserts `build==1.6.1`); `tests/test_release.py`
    (modify: `Pins.test_no_tracked_file_pins_the_yanked_build`)
  - Test first (red: `ci.yml` and CONTRIBUTING.md still say `1.5.1`):
    - `test_ci_pins_tools`: `pip install -q ruff==… build==1.6.1` in `ci.yml`.
    - `test_no_tracked_file_pins_the_yanked_build`: `git ls-files` minus `.aiops/`, `CHANGELOG.md` and this test file;
      no file contains `build==1.5.1`.
  - Then (outside the repo): `~/.cache/sdlc-pkgtest/venv/bin/python -m pip install build==1.6.1`, and the
    `PackageBuild` tests rerun green with it (proves 1.6.1 still builds byte-identical archives twice).
  - Covers: AC-4
- [x] **S4**: Add `.github/workflows/release.yml`
  - Files: `.github/workflows/release.yml` (create); `tests/test_release.py` (modify: class `Workflow`);
    `tests/test_shell_hooks.py` (modify: `test_ci_pins_tools` compares `release.yml`'s `ruff` and `build` pins with
    `ci.yml`'s)
  - Test first (red: the file doesn't exist). The workflow text is split into jobs at two-space-indented
    `^  <name>:$` keys (no YAML dependency):
    - `test_trigger_is_v_tags_only`: `on: push: tags: ["v*"]`; no `pull_request`, `workflow_dispatch`, `branches` or
      `schedule`.
    - `test_permissions_are_least_privilege`: top-level `permissions: contents: read`; `id-token: write` appears only
      in `publish`, `contents: write` only in `github-release`; no job has both.
    - `test_no_secret_or_token`: no `secrets.`, `password:`, `PYPI_API_TOKEN`, `user:` (under the publish step) or
      `repository-url`.
    - `test_publish_job_shape`: `needs: verify`; `environment:` with `name: pypi`; `uses:
      pypa/gh-action-pypi-publish@[0-9a-f]{40}`; no `actions/checkout` and no `run:` that executes repository files
      in `publish`.
    - `test_verify_job_checks_before_building`: `release.py check-version`, `merge-base --is-ancestor`, `make check`
      and `build-package.py` appear in that order, and `upload-artifact` after them.
    - `test_github_release_job`: `needs: publish`; `release.py notes`; `gh release create` with `--verify-tag`;
      `--generate-notes` and `::warning::` on the fallback branch; `gh release upload --clobber` for a re-run.
    - `test_ci_pins_tools` (extended): the `ruff==` and `build==` pins in `release.yml` equal `ci.yml`'s.
  - Then: a dry run of the `verify` logic in a detached worktree of `v0.7.1` in the scratchpad (`git worktree add
    --detach`): `scripts/release.py` copied in, `check-version v0.7.1` → 0, `check-version v0.7.2` → 1,
    `notes 0.7.1` → 0, and `make check` passes on a detached HEAD, as it will in Actions.
  - Covers: AC-1, AC-2, AC-3
- [x] **S5**: Document the release route
  - Files: `CONTRIBUTING.md` (modify: "Building a release"); `docs/install.md` (modify: line 25's sentence);
    `README.md` (modify: line 322's sentence); `docs/roadmap.md` (modify: the "PyPI Trusted Publishing" item marked
    shipped by 0044); `tests/test_docs.py` (modify: `ReleaseDocs.test_release_route_is_documented`)
  - Test first (red: none of this is written). The section, whitespace folded, contains:
    - `release.yml`, `vX.Y.Z`, `pypi` (the environment), `trusted publisher`, `release.py check-version` (the local
      pre-check) and `twine` (the fallback);
    - a sentence saying nothing is published unless the `publish` job succeeded, and that re-running the
      GitHub Release job is safe;
    - `docs/install.md` no longer says "not part of this implementation";
    - the roadmap item names 0044.
  - The CHANGELOG entry waits for the release commit (`[Unreleased]` stays empty: `test_changelog_has_the_release`).
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The workflow can't run end to end before the first real tag | certain | a release run fails | S1/S2 unit tests, S4 shape tests, S4's detached-worktree dry run; the `pypi` reviewer sees `verify` green before approving; a failure before `publish` publishes nothing (AC-2); the `twine` fallback stays documented |
| YAML that GitHub rejects (bad indentation, wrong key) | low | the tag push runs nothing | GitHub reports an invalid workflow file when the branch is pushed; the text tests pin the keys; stress question 3 |
| `make check` behaves differently on a detached tag checkout (no branch, so no intent from the branch name) | low | `verify` fails on a good tag | S4 runs `make check` in a detached worktree of `v0.7.1` locally; `ci.yml`'s pull request runs are detached too |
| `build==1.6.1` changes the archives (the reason 1.5.1 was yanked was breaking changes) | low | `PackageBuild` reproducibility tests fail | S3 reruns `PackageBuild` with 1.6.1 before anything depends on it; fall back to `build==1.6.0` and log a deviation |
| The PyPI publish succeeds but the GitHub Release job fails | low | a version on PyPI without a Release | the job is re-runnable (`gh release upload --clobber` on an existing release); CONTRIBUTING.md says so; `gh release create` by hand as a last resort |
| The pinned action sha goes stale | medium | no security fixes | the version comment names v1.14.3; bumping it is a reviewed `/.github/` change (CODEOWNERS) |
| The text-based workflow test is brittle against harmless reformatting | medium | a test fails on a style edit | the tests match keys and order, not whole lines; YAML isn't parsed (stdlib only) |
| The guards refuse a command that mentions publishing or deploying | medium | a blocked step | per CLAUDE.md Lessons, write fixture text with the Write tool, not in heredocs |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_release.py::CheckVersion::test_matching_tag_passes`, `test_real_repo_matches_its_own_version` | unit | a plain tag equal to all three versions passes |
| AC-1 | `tests/test_release.py::Workflow::test_publish_job_shape`, `test_no_secret_or_token`, `test_permissions_are_least_privilege`, `test_trigger_is_v_tags_only` | unit | OIDC publishing in env `pypi` with a sha-pinned action, no token, least privilege, tag trigger only |
| AC-2 | `tests/test_release.py::CheckVersion::test_non_semver_tags_fail`, `test_each_mismatch_is_named`, `test_unreadable_file_fails_closed` | unit | every bad tag or mismatch fails with its cause |
| AC-2 | `tests/test_release.py::Workflow::test_verify_job_checks_before_building` | unit | version check, main ancestry and `make check` gate the build, and `publish` needs `verify` |
| AC-3 | `tests/test_release.py::Notes::*` | unit | the CHANGELOG section is extracted exactly; missing → exit 3 |
| AC-3 | `tests/test_release.py::Workflow::test_github_release_job` | unit | the Release follows publish, attaches `dist/*`, falls back to generated notes with a warning, re-runs safely |
| AC-4 | `tests/test_shell_hooks.py::ShellHooks::test_ci_pins_tools`; `tests/test_release.py::Pins::test_no_tracked_file_pins_the_yanked_build` | unit | `build==1.6.1` in CI, same pins in `release.yml`, no stray `1.5.1` |
| AC-5 | `tests/test_docs.py::ReleaseDocs::test_release_route_is_documented`, `test_release_build_needs_no_cache_cleaning` | docs | CONTRIBUTING.md documents the tag route, setup, failures and the fallback |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-22 | S4 | The check that `release.yml`'s `ruff` and `build` pins equal `ci.yml`'s is `tests/test_release.py::Workflow::test_tool_pins_match_ci`, not an extension of `test_shell_hooks.py::test_ci_pins_tools` (which gained only S3's `build==1.6.1` assertion) | It reads `release.yml`, so it sits with the other workflow-shape tests; same assertion, AC-4 still covered by both | (S4 commit) |
| 2026-12-22 | S4 | The Approach said `verify` drops Node because "`make check` doesn't need them". That was wrong: `tests/test_opencode_plugin.py` runs `node` and isn't skipped under `CI`. `verify` now sets up Node 22 as `ci.yml` does, and `test_tool_pins_match_ci` pins it | Review round 1 (code-reviewer): `verify` would have used the runner's Node | (review-fix commit) |
| 2026-12-22 | S1, S2, S4, S5 | Review round 1 fixes beyond the plan's tests: `::error::` lines for `make check` and build failures (R-3); `persist-credentials: false` on both checkouts; a test that pins R-1's `concurrency`; the 3.9/3.10 fallback accepts a trailing comment and single quotes; an unwritable `--out` is one `release:` line; `make lint` runs ruff on `scripts/release.py`; CONTRIBUTING.md says to reject a pending deployment before re-tagging, to check the run before approving, recommends a `v*` tag ruleset and says CODEOWNERS isn't enforced | `review.md` "Changes requested" 1-6, the human's choice to fix before merging | (review-fix commit) |
