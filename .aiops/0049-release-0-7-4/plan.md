---
id: 0049
title: Release 0.7.4
status: Approved
spec: ./spec.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T18:46:04Z
approved-via: prompt
approved-sha256: 9a6ef8e71f95c8be9074da438645e48062a3b9d1ffd4c5465de1f102cc1ba6aa
---

# Plan: Release 0.7.4

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Follow the 0.7.3 release commit (`dd1ba29`). The existing version tests are the proof: moved to 0.7.4 first, they fail
until every place agrees. README, CHANGELOG and `docs/roadmap.md` are already edited, uncommitted, as docs aren't
locked; S1 commits them with the rest, so the release stays one commit.

## Steps
- [x] **S1**: Bump the version to 0.7.4 and commit the release
  - Files (all modify): `tests/test_cli.py` and `tests/test_shell_hooks.py` (the pinned version and its comment);
    `pyproject.toml`; `.claude-plugin/plugin.json` and `lib/sdlc_engine/resources/.claude-plugin/plugin.json`;
    `defaults/scaffold-history.json` (by `scripts/scaffold-history.py`) and
    `lib/sdlc_engine/resources/defaults/scaffold-history.json` (the `unreleased` key renamed, by the Edit tool);
    `README.md`, `CHANGELOG.md`, `docs/roadmap.md` (already written, checked again here)
  - Test first: `test_changelog_has_the_release` and `test_version_matches_changelog` at 0.7.4 → both fail, as
    `plugin.json` still says 0.7.3
  - Then: `scripts/release.py check-version v0.7.4` and `notes 0.7.4`; `scripts/scaffold-history.py --check`; the two
    history copies compared; the whole suite with ruff; a build of the wheel and sdist into a temporary directory and
    `scripts/smoke-install.py` on that wheel; `git diff --stat main` read against R-5
  - Commit: `chore(release): prepare v0.7.4`
  - Covers: AC-1, AC-2, AC-3, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A place still says 0.7.3 | low | wrong install instructions, or the tag is refused | the version tests, `check-version`, and a search for `0.7.3` outside the history |
| The notes promise something the code doesn't do | medium | users are misled about the audit log | each claim checked against the merged code and the reviews of 0046 to 0048 |
| The CHANGELOG date differs from the day it is published | medium | a wrong date in the notes | if the tag is pushed on a later day, the maintainer decides whether to correct it first |
| A fault is found after publishing | low | 0.7.4 can't be replaced on PyPI | the whole suite, the smoke test and `release.yml`'s own `make check` before publishing; else yank and release 0.7.5 |

Rollback before the tag: revert the release commit.

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_cli.py::Docs::test_changelog_has_the_release`, `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`; `scripts/release.py check-version v0.7.4` and `bin/sdlc --version` run | unit, command | every version agrees |
| AC-2 | `scripts/release.py notes 0.7.4`, its output read and searched for the three ids, `.aiops/logs/` and `SDLC_AUDIT_LOG` | command | the release notes are complete |
| AC-3 | `scripts/scaffold-history.py --check`; `tests/test_rules.py` (the current scaffold is recorded); a diff of the two copies | unit, command | 0.7.4's scaffold can be upgraded later |
| AC-4 | the whole suite; the build and `scripts/smoke-install.py`; `tests/test_canonical.py::Boundaries`; `git diff --stat main` | suite, command | the package works and nothing else changed |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-23 | Review | A second commit makes three statements in the CHANGELOG more exact: a command's program name is logged, a moved log isn't protected, and what to do with old `.pyc` files | review findings; the section becomes the GitHub Release notes | the review-fix commit |
| 2026-12-23 | Review | A third commit says that a log moved outside the repo can't be fully protected, in the CHANGELOG and in `docs/architecture.md`, which had the same imprecision | re-check of the second commit | the second review-fix commit |
