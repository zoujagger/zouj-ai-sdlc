---
id: 0045
title: Harden release.yml with token-free release notes and a sha-pinned download-artifact
status: Approved
owner: zoujagger
initiator: zoujagger
source: maintainer request (2026-12-22); the two optional hardening follow-ups in .aiops/0044-pypi-trusted-publishing/review.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T11:34:48Z
approved-via: cli
approved-sha256: 2a8825d94092f3943197043ad5c7e3306edc5048c4830381cd30b3e77e05938f
---

# Intent: Harden release.yml with token-free release notes and a sha-pinned download-artifact

## Problem
0044's review passed `.github/workflows/release.yml` and left two optional hardening follow-ups:
- **Repository code runs beside a write token.** The step "Create the GitHub Release (re-run safe)" (lines 107-129)
  has `GH_TOKEN` in its environment, in the `github-release` job that holds `contents: write` (line 98), and runs
  `scripts/release.py notes` from the tagged commit (line 120). A changed script on a tagged commit could use that
  token once the `pypi` deployment is approved (review.md, Security, LOW).
- **A mutable action tag runs beside the OIDC token.** `actions/download-artifact@v4` (line 88) runs in the `publish`
  job, which holds `id-token: write`. Whoever can move the `v4` tag chooses what runs there. The job's other action,
  `pypa/gh-action-pypi-publish`, is already pinned to a full commit sha (line 92). `github-release` uses the same
  mutable tag (line 103), beside `contents: write`.

## Desired outcome
- The release notes are extracted with read-only permissions: no code from the repository runs in a job that holds
  `contents: write`.
- Every `actions/download-artifact` use in `release.yml` (lines 88 and 103) names a full 40-character commit sha,
  with its version in a trailing comment, in the style of line 92.
- A release behaves as before: notes from the version's CHANGELOG.md section, GitHub's generated notes with a
  `::warning::` when the section is missing, a stop with an `::error::` on any other failure, and a safe re-run.
- `make check` fails if either property is lost.

## Users & systems affected
- Users: the maintainer cutting a release. Adopters see no change.
- Systems: `.github/workflows/release.yml` and its shape tests in `tests/test_release.py` (`Workflow`).

## Constraints
- GitHub sets `permissions` per job, not per step. Dropping `GH_TOKEN` from an earlier step of the same job would
  leave the script in a job whose token can write, so the extraction needs a job with `contents: read`.
- `contents: write` stays in `github-release` only and `id-token: write` in `publish` only; no new secret.
- The file name `release.yml` and the `pypi` environment don't change: the PyPI trusted publisher is bound to both.
- The pin stays on the v4 line in use today: `v4` is `v4.3.0`, `d3f86a106a0bac45b974a628896c90dbdf5c8093`
  (`git ls-remote`, 2026-12-22).
- Test-first; no change to the engine, hooks, guards or scaffold.

## Out of scope
- Sha-pinning the other actions (`checkout`, `setup-python`, `setup-node`, `upload-artifact`), a major upgrade of
  `download-artifact`, and automated pin updates.
- 0044's other follow-ups: the GitHub settings (tag ruleset, admin bypass, code-owner reviews) and the
  `scripts/release.py` TOML reader. `GH_REPO` is set only if the new job layout needs it.

## Open questions
None. Which job extracts the notes, and how they reach `github-release`, is for the spec.
