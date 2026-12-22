---
id: 0045
title: Harden release.yml with token-free release notes and a sha-pinned download-artifact
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T11:38:17Z
approved-via: cli
approved-sha256: c96a8a1e7e23f8aa3e539128c05a796ae3c3f6a7a2d2f2417d3beda4fa5fc6fa
---

# Spec: Harden release.yml with token-free release notes and a sha-pinned download-artifact

## Summary
The release notes move out of `github-release`, which holds `contents: write`, into `verify`, which already runs
repository code with `contents: read`. `verify` hands them over as an artifact of their own, and `github-release`
becomes downloads plus `gh` calls: no checkout and no repository script. Both `actions/download-artifact` uses are
pinned to a commit sha. The maintainer's release route and the resulting Release stay the same, with one improvement:
an unreadable CHANGELOG.md now stops the release before PyPI, not after. This covers all four outcomes of the intent.

## Requirements
- **R-1 Notes in `verify`.** After the tag and ancestry checks and before `make check`, a step with no token in its
  environment runs `python3 -I scripts/release.py notes <version> --out "$RUNNER_TEMP/notes.md"` and sets the job
  output `notes`:
  - exit 0: `notes=changelog`, and the file is uploaded as the artifact `release-notes` (`if-no-files-found: error`);
  - exit 3: `notes=generated`, with the `::warning::` that CHANGELOG.md has no section; nothing is uploaded;
  - any other exit: an `::error::` line, and `verify` fails.
- **R-2 The notes stay out of `dist`.** `publish` uploads everything in the `dist` artifact to PyPI, so the notes
  never enter `dist/` or that artifact. The exact two-file check on `dist/` is unchanged.
- **R-3 `github-release` runs no repository code.** It has no `actions/checkout`, no `scripts/`, no `python3` and no
  `make`. It has `needs: [verify, publish]` (to read `verify`'s outputs), keeps `contents: write`, and sets
  `GH_REPO: ${{ github.repository }}`, because `gh` has no checkout to find the repository from.
- **R-4 Same Release.** It downloads `dist`, and `release-notes` only when `notes` is `changelog`. Then:
  - the Release exists (a re-run): upload the archives with `--clobber`, notes unchanged;
  - `changelog`: `gh release create … --verify-tag --notes-file <file>`;
  - `generated`: `gh release create … --verify-tag --generate-notes`;
  - any other value: an `::error::` and exit 1. `notes` reaches the script through `env:`, never by interpolation.
- **R-5 Pins.** Every `actions/download-artifact` in `release.yml` is
  `@d3f86a106a0bac45b974a628896c90dbdf5c8093  # v4.3.0`, the commit `v4` names today.
- **R-6 Shape tests** in `tests/test_release.py` (`Workflow`), written first, assert R-1 to R-5. The 0044 tests that
  pin the old shape change with them: `needs: publish`, two checkouts, and the notes script inside `github-release`.
- **R-7 Docs.** CONTRIBUTING.md "Building a release" says that `verify` extracts the notes, that an unreadable
  CHANGELOG.md stops the release before publishing, and that the pin's sha and comment are updated together.
- Non-functional: `scripts/release.py`, the engine, hooks, guards and scaffold don't change. Every new `run:` step
  starts with `set -euo pipefail`.

## Acceptance criteria
- **AC-1**: Given `release.yml`, then no job that holds `contents: write` or `id-token: write` checks out the
  repository or runs a script from it, and the release notes are extracted in a job with `contents: read` only.
- **AC-2**: Given `release.yml`, then every `actions/download-artifact` use names a full 40-character commit sha with
  its version in a trailing comment.
- **AC-3**: Given a published tag, then its GitHub Release has both archives and the version's CHANGELOG.md section
  as notes, or GitHub's generated notes with a warning in the log when there is no section; re-running the job on an
  existing Release leaves its notes unchanged.
- **AC-4**: Given a tag whose notes can't be extracted for another reason (an unreadable CHANGELOG.md), then the run
  fails in `verify` with a message naming the cause, and nothing reaches PyPI.
- **AC-5**: Given a change that breaks AC-1 or AC-2, when `make check` runs, then it fails.

## Data model
None (no changes)

## API contracts
Between the jobs of `release.yml`:
- **Output `verify.outputs.notes`**: `changelog` or `generated`; `github-release` refuses anything else.
  [AC-1, AC-3, AC-4]
- **Artifact `release-notes`**: one file, `notes.md`; present exactly when the output is `changelog`. [AC-1, AC-3]
- **Unchanged**: the `dist` artifact, `verify.outputs.version`, `scripts/release.py`'s exit codes, and the PyPI
  publisher binding (`release.yml` and `pypi`).

## Security & data-leak flags
- ⚠️ **Repository code beside a write token.** → Closed for scripts by R-1 and R-3. What crosses into
  `github-release` is data: a fixed-vocabulary output, a notes file passed by path, and the archives. (zoujagger)
- ⚠️ **Residual: the tag's own `release.yml` still runs.** A side-branch tag can carry a changed workflow that undoes
  this. → Unchanged from 0044: the `pypi` reviewer checks the run's commit, and a `v*` tag ruleset is recommended.
  This intent narrows what a changed *script* can do, not a changed workflow. (zoujagger)
- ⚠️ **Notes published to PyPI by mistake.** → A separate artifact (R-2), and `publish` downloads only `dist`.
  (zoujagger)
- ⚠️ **A pinned action gets no fixes by itself.** → Accepted: a bump is a reviewed diff, and automated updates are out
  of scope. The other `actions/*` keep major tags; of those, none runs in a job with a write or OIDC token once the
  checkout leaves `github-release`. (zoujagger)
- No secret or personal data is involved: the notes come from the public CHANGELOG.md.

## Architecture
```mermaid
flowchart LR
    V["verify (contents: read): checks, notes, make check, build"]
    V -->|artifact dist| P["publish (id-token: write)"]
    P --> PyPI[(PyPI)]
    P --> R["github-release (contents: write): gh only"]
    V -->|artifact dist| R
    V -->|"output notes, artifact release-notes"| R
    R --> GH[(GitHub Release)]
```
- `verify` (`release.yml:18-76`) already runs `scripts/release.py` and `make check` read-only, so it gains no new
  exposure. Extracting before `make check` fails fast and shows the missing-section warning before the reviewer
  approves the deployment.
- `gh` works without a checkout: `gh release view` with `GH_REPO` set succeeded outside a git directory (2026-12-22),
  and in gh's source `--verify-tag` checks the tag through the API.
- Alternatives considered:
  - an earlier step in `github-release` without `GH_TOKEN` (0044's suggestion): the job's token can still write, and
    repository code can alter later steps through `GITHUB_ENV` or `GITHUB_PATH`;
  - a fourth job, `notes`: the same isolation with another runner and checkout, and a failure could come after the
    publish;
  - passing the notes as a job output: multi-line text needs delimiter handling that an artifact avoids.
- No ADR: a small change to one workflow, reversible by a revert.

## Rollout & rollback
- Takes effect on the next release tag. The shape tests can't run the workflow, so AC-3 is proven end to end only by
  that release: check its Release page for the notes and both archives.
- If `github-release` fails there, PyPI already has the version: create the Release by hand with `gh release create`.
- Rollback: `git revert` the implementation commit(s) on `main`. A tag that already exists keeps its own copy of the
  workflow.

## Open questions
None.
