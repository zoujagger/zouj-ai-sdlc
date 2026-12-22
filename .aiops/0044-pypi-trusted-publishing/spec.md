---
id: 0044
title: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T07:01:17Z
approved-via: cli
approved-sha256: f480826d92c5c58f31ba12ff91a9178337144b0fd0fd584933dbdc5d53a03df1
---

# Spec: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

## Summary
A pushed `vX.Y.Z` tag starts a new workflow, `.github/workflows/release.yml`. It checks the tag (plain SemVer, on
`main`, equal to the version in `pyproject.toml` and both `plugin.json` copies), runs `make check` on the tagged
commit, and builds the sdist and wheel from that clean checkout. Once the `pypi` environment's required reviewer
has approved, it publishes them to PyPI through Trusted Publishing (OIDC), with no PyPI token anywhere. Then it
creates the GitHub Release, using the matching CHANGELOG.md section as notes or GitHub's generated notes when the
section is missing. Separately, CI and CONTRIBUTING.md move from the yanked `build==1.5.1` to `build==1.6.1`, and
CONTRIBUTING.md "Building a release" describes the tag-driven route. This delivers all five of the intent's desired
outcomes. The manual `twine` route stays documented as a fallback.

## Requirements
- **R-1 Trigger.** `release.yml` runs on `push` of tags matching `v*` only (no branch, pull request or
  `workflow_dispatch` trigger), with `concurrency: release-${{ github.ref }}` and `cancel-in-progress: false`.
- **R-2 Least privilege.** The workflow-level `permissions` are `contents: read`. Only the publish job gets
  `id-token: write`, and only the GitHub Release job gets `contents: write`. No job gets both. No job reads a
  secret: the workflow names no `secrets.*` (the GitHub Release job uses the automatic `github.token`), and the
  publish step passes no `password`, `user` or `repository-url`.
- **R-3 Verify job** (`verify`, `contents: read`): checks out the tag with `fetch-depth: 0` and fails, with a
  `::error::` line naming the cause, unless every check below passes:
  - the tag name matches `^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$`;
  - its version equals `project.version` in `pyproject.toml` and `version` in `.claude-plugin/plugin.json` and in
    `lib/sdlc_engine/resources/.claude-plugin/plugin.json`;
  - the tagged commit is an ancestor of `origin/main` (`git merge-base --is-ancestor`);
  - `make check` passes with the same tool pins as `ci.yml`'s `check` job (Python 3.12, shellcheck,
    `ruff==0.6.9`, `build==1.6.1`), so the `PackageBuild` tests run too.

  Then it builds both archives with `python3 scripts/build-package.py --sdist --wheel --outdir dist .`, checks that
  `dist/` holds exactly one `zouj_ai_sdlc-<version>.tar.gz` and one `zouj_ai_sdlc-<version>-py3-none-any.whl`, and
  uploads `dist/` as a workflow artifact.
- **R-4 Version and notes logic in a tested script.** The tag/version check and the notes extraction live in a new
  stdlib script, `scripts/release.py`, with two subcommands:
  - `check-version <tag>`: exits 0 or 1, printing the mismatch;
  - `notes <version> --out <file>`: writes the body of `## [<version>]` from CHANGELOG.md, up to the next `## [`
    heading, with the trailing link references excluded. It exits 0 when it finds the section, and 3 when the
    section is missing or empty.

  New `tests/test_release.py` covers both (test-first).
- **R-5 Publish job** (`publish`): `needs: verify`, `environment: { name: pypi, url:
  https://pypi.org/project/zouj-ai-sdlc/<version>/ }`, `permissions: id-token: write`. It downloads the `dist`
  artifact and runs `pypa/gh-action-pypi-publish`, pinned to a full 40-character commit sha with a `# vX.Y.Z` comment
  (open question 1), with its defaults (Trusted Publishing; PEP 740 attestations as the
  action produces them). It does not check out the repository, so no repository code runs in the job that holds the
  OIDC token.
- **R-6 GitHub Release job** (`github-release`): `needs: publish`, `permissions: contents: write`. It checks out the
  tag, downloads `dist`, runs `scripts/release.py notes`, and calls `gh release create <tag> dist/* --title <tag>
  --verify-tag`, with `--notes-file` on exit 0, or `--generate-notes` on exit 3 plus a `::warning::` line saying the
  CHANGELOG had no section. It uses the runner's `gh`, not a third-party release action. If a release for the tag
  already exists (a re-run), it uploads the missing archives with `gh release upload --clobber` and leaves the notes
  as they are.
- **R-7 `build` pin.** `ci.yml` installs `build==1.6.1`, and CONTRIBUTING.md names it. No tracked file outside
  `.aiops/`, CHANGELOG.md history and the 0042 artifacts names `build==1.5.1`. `test_ci_pins_tools` asserts the
  `build==X.Y.Z` pin and that `release.yml` uses the same `ruff` and `build` pins as `ci.yml`.
- **R-8 Workflow shape is pinned by a test.** A new test (in `tests/test_release.py`) reads `release.yml` as text
  (no YAML dependency) and asserts R-1, R-2 and R-5's shape:
  - the trigger;
  - workflow-level `contents: read`, with `id-token: write` only under `publish` and `contents: write` only under
    `github-release`;
  - `environment` named `pypi`;
  - no `secrets.`, `password:`, `PYPI_API_TOKEN` or `repository-url`;
  - `needs:` ordering verify → publish → github-release;
  - `uses: pypa/gh-action-pypi-publish@` followed by a 40-character hex sha.
- **R-9 Docs.** CONTRIBUTING.md "Building a release" describes:
  - the route: release branch → merge → tag `vX.Y.Z` on main → approve the `pypi` deployment → check PyPI and the
    Release;
  - the one-time human setup: the PyPI trusted publisher (owner `zoujagger`, repository `zouj-ai-sdlc`, workflow
    `release.yml`, environment `pypi`) and the `pypi` environment's required reviewer;
  - what a failed run means (nothing published unless `publish` succeeded; a GitHub Release job re-run is safe);
  - the local `twine` route as a fallback.

  The CHANGELOG entry is written in the next release commit, per the project's rule for `[Unreleased]`.
- Non-functional: stdlib only for `scripts/release.py`, Python ≥ 3.9. No engine, hook, guard, scaffold or schema
  change. Every new run step uses `set -euo pipefail` or fails on its first error.

## Acceptance criteria
- **AC-1**: Given a `vX.Y.Z` tag on a `main` commit whose `pyproject.toml` and both `plugin.json` copies say `X.Y.Z`
  and where `make check` passes, when the tag is pushed and the `pypi` environment's reviewer approves the
  deployment, then that version's sdist and wheel, built from the tagged commit, are on PyPI, uploaded through
  Trusted Publishing, and the repository holds no PyPI token secret and the workflow names none.
- **AC-2**: Given a pushed `v*` tag that isn't plain `vX.Y.Z`, or whose version differs from any of the three files,
  or that isn't on `main`, or whose `make check` fails, then the run fails in `verify` with a message naming the
  cause, the `pypi` deployment is never requested, nothing reaches PyPI and no GitHub Release is created.
- **AC-3**: Given a successful publish, then a GitHub Release named after the tag exists with both archives
  attached. Its notes are the CHANGELOG.md section for that version, or, when there is none, GitHub's generated
  notes, with a warning in the job log saying so.
- **AC-4**: Given `ci.yml` and CONTRIBUTING.md, then both name `build==1.6.1`, and no tracked file outside the
  historical records (R-7) still pins the yanked `build==1.5.1`.
- **AC-5**: Given CONTRIBUTING.md "Building a release", then a maintainer can follow it to cut a release: the tag
  route, the one-time PyPI and GitHub setup, how to read a failed run, and the manual fallback.

## Data model
None (no changes)

## API contracts
- **`scripts/release.py check-version <tag>`** [AC-1, AC-2]. Exit 0 when the tag is `v` plus a plain SemVer equal
  to the three versions. Exit 1 with one line per problem otherwise (`tag 'v0.8.0-rc1' is not vX.Y.Z`,
  `pyproject.toml says 0.7.1, tag says 0.8.0`, …), and on an unreadable file.
- **`scripts/release.py notes <version> --out <file>`** [AC-3]. Exit 0 with the section body written. Exit 3 when the
  section is missing or empty (the file is not written). Exit 1 on an unreadable CHANGELOG.md.
- **Workflow contract with PyPI** [AC-1]. The trusted publisher matches on repository `zouj-ai-sdlc`, workflow file
  `release.yml` and environment `pypi`. Renaming the file or the environment breaks publishing until the publisher
  is updated (documented in R-9).
- **Workflow contract with GitHub** [AC-3]. `gh release create` with `GH_TOKEN: ${{ github.token }}`. The release is
  a full release (not a draft or prerelease); pre-release tags never get this far (AC-2).

## Security & data-leak flags
- ⚠️ **A tag pushed on any commit would publish it.** → The ancestor-of-`origin/main` check (R-3), the `pypi`
  environment's required reviewer (already configured), and the trusted publisher bound to `release.yml` +
  `pypi`. Recommended human step: a tag ruleset that limits who can create `v*` tags. (zoujagger)
- ⚠️ **The tagged commit's own `release.yml` is the one that runs**, so a changed workflow on a branch could try to
  publish. → The commit must already be on `main`, where `/.github/` is under CODEOWNERS review and `aiops-gates`
  audit. The deployment still waits for the reviewer. (zoujagger)
- ⚠️ **OIDC token exposure.** → `id-token: write` only in `publish`, which runs no repository code: no checkout, only
  the downloaded artifact and the publish action (R-5). The build and `make check` run in `verify` without it.
  (zoujagger)
- ⚠️ **Third-party action supply chain.** `pypa/gh-action-pypi-publish` handles the token. → That action is pinned
  to a full commit sha with a version comment (R-5, checked by R-8); GitHub's own actions stay on major tags as
  `ci.yml` does. The GitHub Release uses the runner's `gh` instead of a third-party release action. (zoujagger,
  decided 2026-12-22)
- ⚠️ **Shipping unintended files.** → Archives are built in CI from a fresh tag checkout, so untracked local files
  (the 0042 security-review follow-up) can't ship. `test_archives_ship_every_tracked_file` and the no-bytecode tests
  run in `make check` on that tree. (zoujagger)
- ⚠️ **Irreversible publish.** A version uploaded to PyPI can be yanked but never replaced. → Every check runs before
  the deployment is requested (AC-2), and a human approves the deployment. (zoujagger)
- No personal or secret data is read or logged. The GitHub Release notes come from the public CHANGELOG.md.

## Architecture
```mermaid
flowchart LR
    T["push tag vX.Y.Z"] --> V["verify: tag/version/main check, make check, build dist"]
    V -->|artifact dist| P["publish (env pypi, reviewer approves, id-token: write)"]
    P -->|OIDC| PyPI[(PyPI)]
    P --> R["github-release (contents: write)"]
    R -->|notes: CHANGELOG section or generated| GH[(GitHub Release)]
```
- Three jobs with one artifact handoff: build and test once in `verify`, publish exactly those bytes, then describe
  them. `ci.yml`'s `check` job (`.github/workflows/ci.yml:15-33`) is the model for `verify`'s toolchain. A shared
  composite action isn't worth it for two copies; the pin test (R-7) keeps them equal.
- `scripts/build-package.py` already makes reproducible archives (`SOURCE_DATE_EPOCH`, normalized sdist metadata),
  so a re-run builds identical bytes.
- `scripts/release.py` keeps the logic out of YAML, so it is unit-testable and runnable locally before tagging
  (`python3 scripts/release.py check-version v0.8.0`).
- Alternatives considered:
  - Publishing with `twine` and an API token secret: ruled out by the intent.
  - `softprops/action-gh-release`: one more third-party action with `contents: write`; `gh` is on the runner.
  - Creating the GitHub Release before publishing: an announced release with nothing on PyPI if the deployment is
    rejected.
  - Building inside `publish`: puts repository code next to the OIDC token.
  - `workflow_dispatch`: a second trigger to secure, not asked for.
- No ADR: a CI workflow, reversible by deleting it. The trust boundary it relies on (CODEOWNERS on `/.github/`, the
  environment reviewer) is already in place.

## Rollout & rollback
- Prerequisites (human, one-time), both already in place (zoujagger, 2026-12-22): the PyPI trusted publisher for
  `zoujagger/zouj-ai-sdlc` (workflow `release.yml`, environment `pypi`) and the `pypi` environment with its required
  reviewer. Recommended: a `v*` tag
  ruleset.
- First use: the next release (0.7.2 or 0.8.0) is tagged on `main` after its release PR merges. Watch the run, approve
  the deployment, then check `https://pypi.org/pypi/zouj-ai-sdlc/<version>/json` and the Release page.
- Rollback: revert the commit that adds `release.yml` (or disable the workflow in the Actions tab) and release with
  the documented `twine` fallback. A published version can only be yanked on PyPI. Optionally remove the old API
  token from the maintainer's machine and PyPI account once the first OIDC release succeeds (human).

## Open questions
- [x] How is `pypa/gh-action-pypi-publish` pinned? (zoujagger, 2026-12-22: to a full commit sha with a version
  comment; GitHub's own actions stay on major tags as in `ci.yml`)
- [x] Is the PyPI trusted publisher registered? (zoujagger, 2026-12-22: yes, for `zoujagger/zouj-ai-sdlc`, workflow
  `release.yml`, environment `pypi`)
