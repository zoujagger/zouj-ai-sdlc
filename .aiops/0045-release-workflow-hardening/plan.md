---
id: 0045
title: Harden release.yml with token-free release notes and a sha-pinned download-artifact
status: Approved
spec: ./spec.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T11:39:52Z
approved-via: cli
approved-sha256: 1eca1b4bc619b1cebe5bf862121ee42a23fffe310183f63f35699b04898f6f9e
---

# Plan: Harden release.yml with token-free release notes and a sha-pinned download-artifact

## Approach
Three TDD cycles, one commit each: the pin (independent and smallest), the move of the notes (the two jobs change
together, because a half-moved workflow would release without notes), then the docs.

The tests extend `Workflow` in `tests/test_release.py:237`, which reads `release.yml` as text through
`workflow_parts()` (line 220). Text alone can't show that the shell branches work, so S2 also adds a small helper that
takes a named step's `run: |` block out of the file, dedents it and runs it with `bash` in a temporary directory, with
a stub `gh` first on PATH that records its arguments. No network, no token, no YAML dependency.

`scripts/release.py` is reused unchanged: `notes` already exits 0, 3 or 1 as spec R-1 needs.

Sketch of S2 (the final text is whatever passes the tests):
```yaml
  verify:
    outputs:
      version: ${{ steps.version.outputs.version }}
      notes: ${{ steps.notes.outputs.notes }}
    steps:
      # … checkout, version check, "Tagged commit is on main" (unchanged)
      - name: Extract the release notes
        id: notes
        env:
          VERSION: ${{ steps.version.outputs.version }}
        run: |
          set -euo pipefail
          status=0
          python3 -I scripts/release.py notes "$VERSION" --out "$RUNNER_TEMP/notes.md" || status=$?
          case "$status" in
            0) echo "notes=changelog" >> "$GITHUB_OUTPUT" ;;
            3) echo "::warning::CHANGELOG.md has no section for $VERSION; the Release will use GitHub's generated notes"
               echo "notes=generated" >> "$GITHUB_OUTPUT" ;;
            *) echo "::error::scripts/release.py notes failed (exit $status); nothing was published"; exit 1 ;;
          esac
      - uses: actions/upload-artifact@v4
        if: steps.notes.outputs.notes == 'changelog'
        with:
          name: release-notes
          path: ${{ runner.temp }}/notes.md
          if-no-files-found: error
      # … setup-python, setup-node, linters, make check, build, upload dist (unchanged)

  github-release:
    needs: [verify, publish]
    permissions:
      contents: write
    steps:
      # No checkout: no repository code runs in the job that holds the write token.
      # … download dist → dist/ (pinned)
      # … download release-notes → notes/ (pinned), if: needs.verify.outputs.notes == 'changelog'
      - name: Create the GitHub Release (re-run safe)
        env:
          GH_TOKEN: ${{ github.token }}
          GH_REPO: ${{ github.repository }}
          TAG: ${{ github.ref_name }}
          NOTES: ${{ needs.verify.outputs.notes }}
        run: |
          # exists → gh release upload "$TAG" dist/* --clobber; else case "$NOTES":
          # changelog → --notes-file notes/notes.md · generated → --generate-notes · * → ::error::, exit 1
```

## Steps
- [x] **S1**: Pin both `actions/download-artifact` uses to the v4.3.0 commit
  - Files: `tests/test_release.py` (modify: class `Workflow`); `.github/workflows/release.yml` (modify: lines 88
    and 103)
  - Test first (red: both say `@v4`): `test_download_artifact_is_pinned`: every line using
    `actions/download-artifact@` matches a 40-character hex sha followed by `# vX.Y.Z`, all uses name the same sha,
    and `publish` and `github-release` each have at least one.
  - Then: `git ls-remote` confirms again that `v4.3.0` is `d3f86a106a0bac45b974a628896c90dbdf5c8093`.
  - Covers: AC-2, AC-5
- [x] **S2**: Extract the notes in `verify`; make `github-release` downloads and `gh` only
  - Files: `tests/test_release.py` (modify: class `Workflow`; new class `WorkflowScripts` and its helper);
    `.github/workflows/release.yml` (modify: `verify`, `github-release`, the header comment if it goes stale)
  - Test first, shape (red: the notes step is in `github-release`):
    - `test_no_repository_code_beside_a_write_or_oidc_token`: every job with a `: write` permission has no
      `actions/checkout`, `scripts/`, `python` or `make `.
    - `test_notes_are_extracted_in_verify`: `verify` has the notes step after `merge-base --is-ancestor` and before
      `make check`, has no `GH_TOKEN` or `github.token`, declares the `notes` output, and uploads `release-notes`
      only when it is `changelog`; `publish` downloads only `dist`.
    - `test_github_release_job` (changed): `needs: [verify, publish]`, `GH_REPO`, `NOTES` through `env:`, the
      conditional `release-notes` download, and `gh release …` as before; `::warning::` is now in `verify`.
    - `test_checkouts_do_not_persist_credentials` (changed): one checkout, in `verify`.
  - Test first, behaviour (red: no such steps), in `WorkflowScripts`:
    - `test_notes_step`: a CHANGELOG with the section → exit 0, `notes=changelog`, the file written; without it →
      exit 0, `notes=generated`, `::warning::`, no file; no CHANGELOG.md → non-zero, `::error::`, no output set.
    - `test_release_step`: `changelog` → `gh release create` with `--verify-tag --notes-file notes/notes.md` and both
      archives; `generated` → `--generate-notes`; an existing Release → only `upload … --clobber`; an empty or
      unknown value → non-zero, `::error::`, and neither `create` nor `upload` called.
  - Covers: AC-1, AC-3, AC-4, AC-5
- [x] **S3**: Update CONTRIBUTING.md "Building a release"
  - Files: `tests/test_docs.py` (modify: `ReleaseDocs.test_release_route_is_documented`); `CONTRIBUTING.md` (modify:
    steps 3 and 4)
  - Test first (red: not written): the section says that `verify` extracts the notes, that an unreadable CHANGELOG.md
    stops the release before anything is published, that `github-release` runs no repository code, and that a pinned
    action's sha and version comment are updated together.
  - Then: the full `make check PY=$HOME/.cache/sdlc-pkgtest/venv/bin/python`.
  - The CHANGELOG entry waits for the release commit, per the project's rule for `[Unreleased]`.
  - Covers: AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The artifact handoff and the `if:` conditions can't run before the first real tag | certain | the `github-release` job fails after PyPI has the version | shape and behaviour tests; `gh release create` by hand as the fallback; the user-visible part (PyPI) is already done by then |
| A YAML or expression error that text tests miss | low | the tag push runs nothing, or a step is skipped | GitHub reports an invalid workflow file when the branch is pushed; a skipped notes download makes `gh` fail on the missing file rather than publish empty notes |
| `gh` needs a checkout after all | low | the `github-release` job fails | `gh release view` with `GH_REPO` worked outside a git directory, and `--verify-tag` uses the API (spec, Architecture) |
| Notes leak into the PyPI upload | low | the PyPI upload is refused | a separate artifact; `test_notes_are_extracted_in_verify` checks that `publish` downloads only `dist` |
| The step-extraction helper breaks on a reformat of `release.yml` | medium | a test fails on a style edit | it finds steps by name and fails with a message naming the missing step |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_release.py::Workflow::test_no_repository_code_beside_a_write_or_oidc_token`, `test_notes_are_extracted_in_verify`, `test_permissions_are_least_privilege` | shape | no repository code in a job with a write or OIDC token; the notes come from the read-only job |
| AC-2 | `tests/test_release.py::Workflow::test_download_artifact_is_pinned` | shape | every use names a full sha and a version |
| AC-3 | `tests/test_release.py::WorkflowScripts::test_release_step`, `Workflow::test_github_release_job` | behaviour, shape | the right `gh` call for changelog notes, generated notes and a re-run; end to end only on the next tag |
| AC-4 | `tests/test_release.py::WorkflowScripts::test_notes_step`; `tests/test_docs.py::ReleaseDocs::test_release_route_is_documented` | behaviour, docs | an unreadable CHANGELOG.md fails `verify`, which `publish` needs, with its cause |
| AC-5 | the AC-1 and AC-2 tests, run by `make check` | shape | losing either property fails the check |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-22 | S2 | `test_verify_job_checks_before_building` (0044) also changed: it now looks for the `dist` upload by its artifact name, not for the first `actions/upload-artifact@` | `verify` has two uploads now, and the notes one comes before `make check`; the order the test protects (checks, build, `dist` upload) is the same | 2b85fbb |
| 2026-12-22 | S3 | S3 also changed `tests/test_release.py`, which its file list doesn't name | It removes an unused `import re` that S1 added (ruff F401); no test changed | a5c9a4f |
| 2026-12-22 | S1, S2, S3 | Review round 1 fixes beyond the plan's tests: a quoted `"write"` counts as a write permission and `verify` may not have a `permissions:` key (AC-5); new `test_a_failure_always_stops_the_release` refuses `continue-on-error`, status functions and an `if:` on `publish` (AC-4); one long CONTRIBUTING.md line wrapped | Three reviewers found the permission gap, the code reviewer the other two; the human chose to fix them before the verdict. `release.yml` is unchanged | the review-fix commit |
