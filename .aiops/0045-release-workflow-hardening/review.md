---
id: 0045
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: e5cee9fcc508c4cf4c8f4cc86d4a557d5b19cb7a
score: 97/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-22
---

# Review: Harden release.yml with token-free release notes and a sha-pinned download-artifact

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. Round 2. -->

## Summary
`verify` (read-only) now extracts the release notes and hands them over as their own artifact. `github-release`, the
only job with `contents: write`, has no checkout and runs only `gh` on downloaded files. Every
`actions/download-artifact` use is pinned to the v4.3.0 commit.

Round 1, at `a5c9a4f`: all three reviewers passed it, with LOW findings only. The human chose to fix the test gaps
first. Round 2, at `e5cee9f`: the code reviewer rechecked the fix commit (tests, docs and plan log only; `release.yml`
unchanged), found all four of its findings resolved, and reported two more LOW test gaps. The verifier and the
security reviewer reviewed `a5c9a4f`, not the fix commit.

Verdict: PASS, 97/100. The artifact handoff, the `if:` conditions and `gh release create` without a checkout are
proven only by the next release tag.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `.github/workflows/release.yml:104-154`: no checkout, script, python or make in `publish` and `github-release`; extraction in `verify` (`:48-64`), which inherits `contents: read`. `tests/test_release.py::Workflow::test_no_repository_code_beside_a_write_or_oidc_token`, `test_notes_are_extracted_in_verify`, `test_permissions_are_least_privilege` |
| AC-2 | ✅ met | `release.yml:114,127,131` name `d3f86a106a0bac45b974a628896c90dbdf5c8093  # v4.3.0`; `git ls-remote` shows `v4` and `v4.3.0` at that commit. `Workflow::test_download_artifact_is_pinned` |
| AC-3 | ✅ met (locally; end to end on the next tag) | `WorkflowScripts::test_release_step` runs the step's own shell with a stub `gh`: changelog notes, generated notes, a re-run, and refusal of an empty or unknown value. `Workflow::test_github_release_job`. `gh release view` with `GH_REPO` works outside a git directory |
| AC-4 | ✅ met | `WorkflowScripts::test_notes_step`: no CHANGELOG.md → exit 1, `::error::`, no output. By hand, a non-UTF-8 CHANGELOG.md exits 1 and names the cause. `publish` needs `verify`; `Workflow::test_a_failure_always_stops_the_release` |
| AC-5 | ✅ met, with a small gap (R-5 below) | Mutated copies of `release.yml` fail the tests: un-pinned uses, a checkout or script in `github-release`, write permissions on `verify` (quoted too), notes put into `dist`, `continue-on-error`, an `if:` on `publish` |

## Security
Security reviewer, at `a5c9a4f`: PASS, 0 critical/high, 24/25. No new exploit path, and the one 0044 flagged is removed.

| Spec flag | Mitigated? | Evidence |
|---|---|---|
| Repository code beside a write token | Yes | only data crosses over: `NOTES` through `env:`, compared with two fixed values, and a notes file passed by path |
| The tag's own `release.yml` still runs | Accepted, unchanged from 0044 | the `pypi` reviewer gates PyPI only, not a rewritten job's `contents: write` |
| Notes published to PyPI by mistake | Yes | separate artifact; `publish` downloads only `dist`; the two-file check on `dist/` is intact |
| A pinned action gets no fixes by itself | Accepted | the one advisory GitHub lists (GHSA-cxww-7g56-2vh6) affects 4.0.0 to before 4.1.3 |
| Secret or personal data | None involved | the notes come from the public CHANGELOG.md |

Findings:
- [LOW] R-1, `tests/test_release.py`: a quoted `"write"` on `verify` passed the tests (all three reviewers) → fixed in
  `e5cee9f`.
- [LOW] R-2, outside this diff, a GitHub setting: the ruleset "Protect release tags" is disabled, and its pattern reads
  `refs/tags/refs/tags/v*`, which as read matches no release tag (its effect wasn't tested). → Human: set
  `refs/tags/v*`, then enable it.

## Other findings
- [LOW] R-3: `continue-on-error` on the notes step or `if: always()` on `publish` passed the tests → fixed in `e5cee9f`.
- [LOW] R-4: an unwrapped CONTRIBUTING.md line, and an unlogged file in S3 → fixed in `e5cee9f`.
- [LOW] R-5, open, `tests/test_release.py:278`: `id-token: "write"` (quoted) or `packages: write` added under the
  workflow-level `permissions:` passes the tests, and `verify` would inherit it. → Require the block to be exactly
  `contents: read`.
- [LOW] R-6, open, from 0044, `tests/test_release.py:324-325`: dropping `exit 1` from the `make check` or build guard
  passes the tests. → Extend both patterns to require it.

R-5 and R-6 are gaps in the regression tests; the workflow is correct today.

## Plan conformance
S1 to S3 are done, one commit each, plus the round 1 fixes. The Deviation log holds three rows: the 0044 order test
(`2b85fbb`), S3's unlisted file (`a5c9a4f`) and the review fixes (`e5cee9f`). Nothing out of scope shipped;
`scripts/release.py`, the engine, hooks, guards and scaffold are untouched.

## Test-first evidence
Tests and code share a commit, so the code reviewer reproduced each red state in a scratch clone:
- S1 `633f4b9`: `test_download_artifact_is_pinned` fails for both jobs against the parent's workflow;
- S2 `2b85fbb`: all six named tests fail (12 failures counting subtests);
- S3 `a5c9a4f`: the docs test fails;
- fixes `e5cee9f`: the mutants that had passed are caught.

`make check`: 1536 tests, OK, at `a5c9a4f` (verifier); 1537 tests, OK, on the content of `e5cee9f` (implementing
session, just before the commit). `make build` passed in a clone at `a5c9a4f`, and `scripts/build-package.py` built
exactly one sdist and one wheel. `actionlint` and `shellcheck` aren't installed locally, and GitHub hasn't parsed this
version yet.

## Follow-ups (not blocking)
- R-5 and R-6, the two open test gaps.
- R-2, the tag ruleset (human, GitHub settings).
- After the next release, check its page for the notes and both archives.
- Dependabot already updates GitHub Actions weekly, so it may open PRs for the new pins; the same-sha test catches a
  partial bump.
- The CHANGELOG entry goes in the next release commit.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | every AC met; small AC-5 gap (R-5) |
| Security | 25 | 24 | the security reviewer's score at `a5c9a4f` |
| Test quality & test-first | 20 | 19 | the workflow's shell is run for real; R-5 and R-6 open |
| Plan conformance | 10 | 10 | every deviation logged |
| Maintainability | 5 | 5 | |
| **Total** | 100 | 97 | PASS: ≥ 80, no BLOCKER or CRITICAL/HIGH, every AC met |
