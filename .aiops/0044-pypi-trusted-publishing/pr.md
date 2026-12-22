<!-- PR description for intent 0044, generated in state 5. `gh pr create --body-file` it. -->
## ci(0044): publish releases to PyPI with Trusted Publishing (OIDC) from GitHub Actions

**Intent:** `.aiops/0044-pypi-trusted-publishing/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 93/100 at `e5ddcba` (round 2; round 1 was CHANGES_REQUESTED, 89/100, all six changes addressed)

### What and why
Until now, releases were built and uploaded by hand with `twine`, which needs a long-lived PyPI token and builds from
a local working tree. The GitHub Release was also made by hand. A pushed `vX.Y.Z` tag now starts
`.github/workflows/release.yml`:
- **`verify`** checks the tag with `scripts/release.py check-version`: plain SemVer, equal to `pyproject.toml` and
  both `plugin.json` copies, and on `main`. It then runs `make check` with `ci.yml`'s pins and builds the sdist and
  wheel from the clean tag checkout.
- **`publish`** waits for the `pypi` environment's required reviewer, then uploads those archives through Trusted
  Publishing (OIDC). No PyPI token is stored anywhere.
- **`github-release`** creates the Release with both archives attached and the CHANGELOG section as notes (GitHub's
  generated notes, with a warning, when the section is missing).

Least privilege:
- the workflow default is `contents: read`;
- only `publish` has `id-token: write`, and runs no repository code;
- only `github-release` has `contents: write`;
- `pypa/gh-action-pypi-publish` is pinned to the v1.14.3 commit;
- neither checkout persists credentials.

CI and CONTRIBUTING.md move from the yanked `build==1.5.1` to `build==1.6.1`. CONTRIBUTING.md "Building a release"
documents the route, the one-time setup, what to check before approving a deployment, how to re-tag safely, and the
`twine` fallback. No engine, hook, guard or scaffold change.

### Acceptance criteria
- [x] AC-1: a matching `vX.Y.Z` tag on `main` publishes the tag's sdist and wheel through Trusted Publishing after
  the reviewer approves; no token secret exists (`tests/test_release.py` `CheckVersion::test_matching_tag_passes`,
  `test_real_repo_matches_its_own_version`; `Workflow::test_publish_job_shape`, `test_no_secret_or_token`,
  `test_permissions_are_least_privilege`, `test_trigger_is_v_tags_only`). End to end: the first real tag.
- [x] AC-2: a non-SemVer tag, a version mismatch, a commit off `main` or a failing `make check` stops in `verify` with
  an `::error::`, and nothing is published (`CheckVersion::test_non_semver_tags_fail`, `test_each_mismatch_is_named`,
  `test_unreadable_file_fails_closed`; `Workflow::test_verify_job_checks_before_building`)
- [x] AC-3: the GitHub Release has both archives and the CHANGELOG notes, or generated notes with a warning
  (`Notes::*`; `Workflow::test_github_release_job`). End to end: the first real tag.
- [x] AC-4: `build==1.6.1` in `ci.yml` and CONTRIBUTING.md, with no stray `1.5.1` (`tests/test_shell_hooks.py`
  `ShellHooks::test_ci_pins_tools`; `Pins::test_no_tracked_file_pins_the_yanked_build`;
  `Workflow::test_tool_pins_match_ci`)
- [x] AC-5: CONTRIBUTING.md documents the release route (`tests/test_docs.py`
  `ReleaseDocs::test_release_route_is_documented`)

### Deviations from plan
- S4: the pin-equality check is `test_release.py::Workflow::test_tool_pins_match_ci`, not an extension of
  `test_ci_pins_tools`.
- S4: the plan said `verify` needs no Node. `make check` runs the OpenCode plugin test under `node`, so `verify` sets
  up Node 22 as `ci.yml` does (review round 1).
- Review round 1 fixes:
  - `::error::` lines for `make check` and build failures;
  - `persist-credentials: false`;
  - a concurrency test;
  - the Python 3.9/3.10 fallback reader accepts comments and single quotes;
  - an unwritable `--out` gives one error line;
  - `make lint` covers `scripts/release.py`;
  - CONTRIBUTING.md's approval checklist, re-tag and CODEOWNERS notes.

### Risks and rollback
- **The first release is the first end-to-end run.** Mitigations:
  - the unit and shape tests;
  - the local dry run on a detached `v0.7.1` checkout;
  - a failure before `publish` publishes nothing;
  - the reviewer approves only after `verify` is green.
- **A version PyPI accepted can be yanked but never replaced.**
- **Rollback:** revert the commit that adds `release.yml` (or disable the workflow) and release with the documented
  `twine` fallback.

Recommended GitHub settings (human steps, not in this PR):
- a tag ruleset on `refs/tags/v*` (restrict creation, block deletion and updates);
- turn off the admin bypass on the `pypi` environment;
- require code-owner reviews on `main`.

Other follow-ups are listed in review.md. The CHANGELOG entry goes in the next release commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
