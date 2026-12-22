<!-- PR description for intent 0045, generated in state 5. `gh pr create --body-file` it. -->
## ci(0045): extract release notes without the write token, pin download-artifact by sha

**Intent:** `.aiops/0045-release-workflow-hardening/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 97/100 at `e5cee9f` (round 2; the round 1 test gaps the maintainer chose to fix are fixed)

### What and why
Two hardening follow-ups from 0044's review of `.github/workflows/release.yml`:
- **No repository code beside the write token.** `github-release` ran `scripts/release.py` from the tagged commit in
  the job that holds `contents: write`. `verify` (read-only) now extracts the notes and passes them on as a separate
  `release-notes` artifact. `github-release` has no checkout: it downloads files and calls `gh`.
- **No mutable action tag beside a token.** Every `actions/download-artifact` use is pinned to
  `d3f86a106a0bac45b974a628896c90dbdf5c8093` (v4.3.0), the commit `v4` points to today.

One behaviour change: an unreadable CHANGELOG.md now fails `verify`, before anything reaches PyPI. Before, it failed
after publishing. The notes, the generated-notes fallback and the safe re-run stay the same.

### Acceptance criteria
- [x] AC-1: no job with a write or OIDC token runs repository code (`tests/test_release.py`
  `Workflow::test_no_repository_code_beside_a_write_or_oidc_token`, `test_notes_are_extracted_in_verify`)
- [x] AC-2: every `download-artifact` use names a full sha and its version
  (`Workflow::test_download_artifact_is_pinned`)
- [x] AC-3: the Release has both archives and the right notes, and a re-run leaves the notes alone
  (`WorkflowScripts::test_release_step`, `Workflow::test_github_release_job`). End to end: the next release tag.
- [x] AC-4: notes that can't be extracted fail `verify`, and nothing is published (`WorkflowScripts::test_notes_step`,
  `Workflow::test_a_failure_always_stops_the_release`)
- [x] AC-5: `make check` fails if AC-1 or AC-2 is broken (the tests above, tried against mutated workflows; one rare
  spelling is still open, below)

### Deviations from plan
- S2: 0044's `test_verify_job_checks_before_building` now finds the `dist` upload by name, because the notes upload
  comes first.
- S3 also removed an unused import from `tests/test_release.py`.
- Review round 1: stricter permission and failure-bypass tests, and one line wrapped in CONTRIBUTING.md.

### Risks and rollback
- **The next release is the first end-to-end run** of the artifact handoff and the `if:` conditions. If
  `github-release` fails, PyPI already has the version: create the Release by hand with `gh release create`.
- **A tag's own `release.yml` still runs**, as in 0044. The `pypi` reviewer protects PyPI only.
- **Rollback:** revert the implementation commits. An existing tag keeps its own copy of the workflow.

Open, not blocking:
- two test gaps: an extra permission in the workflow-level `permissions:` block, and a dropped `exit 1` after
  `make check` or the build;
- a GitHub setting for the maintainer: the "Protect release tags" ruleset is disabled and its pattern has a doubled
  prefix. Set it to `refs/tags/v*`, then enable it.

The CHANGELOG entry goes in the next release commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
