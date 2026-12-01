---
id: 0021
title: Release 0.3.0
status: Approved
spec: ./spec.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T07:21:07Z
approved-via: cli
approved-sha256: 69990e6f293ca7d3a512ef75058a0f19540af22382336c9c591ee368a1d86093
---

# Plan: Release 0.3.0

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Modeled on 0018's and 0019's plans. The two release tests pin the version, so S1 changes them first (red against
`0.2.1`), then bumps the manifest, moves 0020's CHANGELOG entry into a dated `[0.3.0]` section, updates the README's
status line and four pins (`README.md:3`, `:78`, `:86`, `:95`, `:167`) and regenerates the scaffold history. S2
proves the whole change. The tag and release (spec R-7) come after the merge, outside the Steps.

## Steps
- [x] **S1**: Bump the release to 0.3.0.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `test_version_matches_changelog` expects `0.3.0` (AC-1).
    - `tests/test_cli.py` (modify): `test_changelog_has_the_release` expects `0.3.0` and `0.3.0` a key of
      `defaults/scaffold-history.json`; the newest section names `.aiops/0020-guard-fail-closed/`, `G-FAIL-05` and
      `G-FAIL-06`; 0019's checks (`AI-native software engineering framework`, `Copyright`, `CLA`) move to an
      explicit `## [0.2.1]` slice; the README check: the status line names `0.3.0` and `0.3.x`, `@v0.3.0` twice,
      `checkout v0.3.0`, `"ref": "v0.3.0"`, and no `v0.2.1` (AC-1, AC-2, AC-3, AC-4).
    - `.claude-plugin/plugin.json` (modify): `version` `0.3.0` (R-1).
    - `CHANGELOG.md` (modify): `## [0.3.0] - 2026-12-01` above `## [0.2.1]`, with the lead line (intent 0020, why
      minor, the `G-FAIL-03/05/06` blocks an upgrade can surface) and `### Fixed` holding 0020's entry moved
      unchanged; `[Unreleased]` empty; the two compare links (R-2).
    - `README.md` (modify): the status line, both marketplace commands, the clone checkout and the settings `"ref"`
      (R-4).
    - `defaults/scaffold-history.json` (regenerate with `python3 scripts/scaffold-history.py`): a `0.3.0` entry
      equal to 0.2.1's (R-3).
  - **Test first:** both version tests fail (`0.2.1` != `0.3.0`), and the section, `[0.2.1]` slice and README
    checks fail.
  - Covers: AC-1, AC-2, AC-3, AC-4
- [x] **S2**: Prove the change.
  - **Commands:**
    - `make check`;
    - `make validate`;
    - `python3 scripts/scaffold-history.py --check`;
    - a JSON comparison: the `0.3.0` history entry equals `0.2.1`'s, and the released entries equal main's;
    - `git diff --name-only main...HEAD`: only S1's files and `.aiops/0021-*`.
  - **Files:** none. The results go in the Deviation log and in review.md.
  - **Test first:** none; this step is the verification.
  - Covers: AC-2, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The PR merges on a later day than the CHANGELOG date | medium | low | Correct the heading in the PR before the merge, as a logged deviation (spec R-2) |
| The README pins name a tag that doesn't exist yet | certain until R-7 | low: an install fails closed | Tag and publish right after the merge (spec Rollout) |
| Another test or doc pins `0.2.1` | low | low: a red test | `git grep 0.2.1` outside CHANGELOG and `.aiops/` in S1; `make check` in S2 |
| Anaconda's `ruff` on PATH reformats the repo if the hooks load | high if the hooks load | high | `git status` after each edit; restore anything outside the step |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`; `tests/test_cli.py::Docs::test_changelog_has_the_release` | unit | `plugin.json` and the newest CHANGELOG release agree on 0.3.0, with both compare links |
| AC-2 | `test_changelog_has_the_release` (0020's folder and the `G-FAIL` ids in the newest section; `[Unreleased]` holds nothing waiting) | unit | the section's content |
| AC-3 | `test_changelog_has_the_release` (README part) | unit | the status line, every pin, no `v0.2.1` |
| AC-4 | `test_changelog_has_the_release` (`version in history`); S2 `scaffold-history.py --check`, JSON comparison, file list, `make check`, `make validate` | unit, repo | the history entry, the scope, everything green |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-01 | S2 | Results: `make check` OK (662 tests, 3 skipped) on the S1 tree; `make validate` passed with the one existing warning (root `CLAUDE.md`, also on main); `scaffold-history.py --check` up to date; the `0.3.0` entry equals `0.2.1`'s and every entry on `main` is unchanged, no other new key; `git diff --name-only main...HEAD` lists only S1's files and `.aiops/0021-*`. Red commit: 6bf6b5c (both fail `'0.2.1' != '0.3.0'`) | The verification itself; no deviation from the plan | e6cc3fd |
