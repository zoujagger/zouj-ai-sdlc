---
id: 0044
title: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions
status: Approved
owner: zoujagger
initiator: zoujagger
source: maintainer request (2026-12-22); 0042 review.md follow-up "CI pins a yanked `build`"
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T06:56:44Z
approved-via: cli
approved-sha256: e8a628104f1aabde271c18808abb4a4cd7ce7e9f424e0764e2ef6cb7d12559e3
---

# Intent: Publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

## Problem
Releases are published by hand. The maintainer builds the sdist and wheel on their own machine
(CONTRIBUTING.md "Building a release"), uploads them with `twine` from a throwaway venv, and creates the GitHub
Release by hand (0.7.1, 2026-12-21, followed that route). That means:
- a long-lived PyPI credential has to exist on the maintainer's machine to upload;
- what reaches PyPI is built from a local working tree, where untracked files under `lib/sdlc_engine/resources/`
  (an `.env`, editor backups) would still ship (open follow-up from 0042's security review);
- nothing checks that the tag, `pyproject.toml` and both `plugin.json` copies name the same version before the
  upload, and the GitHub Release notes are copied from CHANGELOG.md by hand.

Separately, `.github/workflows/ci.yml` installs `build==1.5.1`, a release PyPI has yanked ("considers breaking
changes"), and CONTRIBUTING.md repeats that pin (follow-up recorded in `.aiops/0042-packaging-exclude-pyc/review.md`).
The current non-yanked releases are 1.6.0 and 1.6.1 (checked 2026-12-22).

## Desired outcome
- Pushing a `vX.Y.Z` tag publishes that version's sdist and wheel to PyPI from GitHub Actions, through PyPI Trusted
  Publishing (OIDC), with no PyPI token stored anywhere: not as a repository secret, not on the maintainer's machine.
- The upload happens only when the tag matches the version in `pyproject.toml` and both `plugin.json` copies and
  `make check` passes on the tagged commit; the archives are built from that clean tag checkout. Any failure stops
  the release before anything is published.
- The same run creates the GitHub Release for the tag, with the matching CHANGELOG.md section as its notes, falling
  back to GitHub's generated notes (stated in the job log) when the section is missing.
- CI and CONTRIBUTING.md no longer pin a yanked `build`: both use `build==1.6.1`.
- CONTRIBUTING.md describes the new release route, including the one-time human setup on PyPI and GitHub.

## Users & systems affected
- Users: the maintainer cutting a release; adopters installing from PyPI (`uvx`/`pipx`) and reading GitHub Releases.
- Systems: a new `.github/workflows/release.yml`; `.github/workflows/ci.yml` (the `build` pin); CONTRIBUTING.md
  "Building a release"; the PyPI project `zouj-ai-sdlc` (a trusted publisher bound to this repository, the
  `release.yml` workflow and the `pypi` environment); the GitHub repository (a `pypi` environment).

## Constraints
- PyPI Trusted Publishing via `pypa/gh-action-pypi-publish`; no `PYPI_API_TOKEN` (or any PyPI token) secret.
- The publish job runs in the GitHub environment named `pypi`, which keeps its required reviewer (already
  configured on GitHub): nothing reaches PyPI until a human approves the deployment.
- Permissions: `id-token: write` (OIDC) and `contents: write` (the GitHub Release), granted only where they're
  needed; the workflow's default stays read-only.
- Triggered on pushed `v*` tags; only plain `vX.Y.Z` tags publish, any other `v*` tag fails the version check.
- Archives built with the repository's own `scripts/build-package.py` and `build==1.6.1`, the same frontend CI uses.
- Third-party actions are pinned (the repository's existing style, e.g. `actions/checkout@v4`; a full-sha pin is a
  spec decision).
- No change to the engine, the hooks, the guards, the scaffold or the artifact formats; `make check` stays green.

## Out of scope
- Pre-release tags (`v0.8.0-rc1`) and TestPyPI: they fail the version check; revisit in a later intent.
- Doing the one-time setup itself (adding the trusted publisher on PyPI, creating the `pypi` environment and its
  protection rules on GitHub): human steps, documented, not automated.
- Hash-pinning (`--require-hashes`) CI's Python tools.
- Changing how the version is defined or bumped (the release-branch pattern and the files a bump moves stay as they
  are), and adding the release workflow to the consumer scaffold (`templates/scaffold/`).
- Signing or attestations beyond what `pypa/gh-action-pypi-publish` produces by default.

## Open questions
- [x] Release notes source? (zoujagger, 2026-12-22: the CHANGELOG.md section for the version, else GitHub's
  generated notes, said so in the log)
- [x] Checks before upload? (zoujagger, 2026-12-22: tag equals `pyproject.toml` and both `plugin.json` versions,
  `make check`, build from the clean tag checkout)
- [x] Replacement `build` pin? (zoujagger, 2026-12-22: `build==1.6.1`, exact pin)
- [x] Pre-release tags? (zoujagger, 2026-12-22: out of scope; only `vX.Y.Z` publishes)
- [x] Should the `pypi` environment require a reviewer's approval before the publish job runs? (zoujagger,
  2026-12-22: yes, keep the required reviewer; already configured on GitHub)
