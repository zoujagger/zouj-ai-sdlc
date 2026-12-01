---
id: 0021
title: Release 0.3.0
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T07:20:33Z
approved-via: cli
approved-sha256: 5828b669deefe02b360f3fb56c3394743cb4ab21bfa014431db5c9a0e0c953a2
---

# Spec: Release 0.3.0

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering requirements.
     Modeled on 0018's and 0019's specs. The intent's two questions were accepted with its approval as proposed: the
     status line `**Status: 0.3.0.**` with the 0.3.x stability sentence, and the date the PR opens (corrected
     before the merge if it lands later). -->

## Summary
Main holds intent 0020 (PR #41, merge 32c5ea0): the PreToolUse bash guards fail closed on internal errors, so a
repo whose environment was silently failing open will now see `G-FAIL-03/05/06` blocks. Its tree still says
`0.2.1`. This change bumps the current version to **0.3.0** in `plugin.json`, the README pins, the scaffold
history and the release tests, and moves 0020's CHANGELOG entry from `[Unreleased]` into a dated `[0.3.0]` section.
After the merge, the merge commit is tagged `v0.3.0` and published as the latest GitHub release. Nothing changes in
behaviour beyond what 0020 merged (intent: Desired outcome, Constraints).

## Requirements
- **R-1: the manifest.** `.claude-plugin/plugin.json` has `version` `0.3.0`; `license` stays `AGPL-3.0-or-later`.
  `.claude-plugin/marketplace.json` names no version and isn't touched.
- **R-2: the CHANGELOG.**
  - **The new section:** `## [0.3.0] - 2026-12-01`, placed above `## [0.2.1]`, no banner. A lead line names
    intent 0020 (`.aiops/0020-guard-fail-closed/`) and says why this is a minor release: the guards now refuse calls
    they used to let through when they fail, so an upgrade can surface `G-FAIL-03`, `G-FAIL-05` or `G-FAIL-06`
    blocks in an environment that was silently failing open; the message of each says why and what to do.
  - **`### Fixed`:** 0020's entry, moved unchanged from `[Unreleased]`.
  - **The date:** the day the PR opens; if the merge lands on a later day, the heading is corrected in the PR before
    the merge, as a logged deviation.
  - **`[Unreleased]`** stays as an empty heading.
  - **The link references:** `[Unreleased]: …/compare/v0.3.0...HEAD` and `[0.3.0]: …/compare/v0.2.1...v0.3.0`; the
    older links are unchanged.
- **R-3: the scaffold history** gains a `0.3.0` entry from `python3 scripts/scaffold-history.py`. No scaffold file
  changed since 0.2.1 (`--check` passes on main), so its hashes equal the 0.2.1 entry's; the released entries are
  unchanged and there is no `unreleased` key.
- **R-4: the README.**
  - **The status line:** `> **Status: 0.3.0.** The gates, the guards and the artifact formats are stable within
    0.3.x; the [CHANGELOG](CHANGELOG.md) names every change. Feedback welcome.`
  - **The pins** name `v0.3.0`: both `marketplace add …@v0.3.0` commands, the clone's `checkout v0.3.0` and the
    settings snippet's `"ref"`.
- **R-5: the tests that pin the current release.**
  - `test_version_matches_changelog` (`tests/test_shell_hooks.py`) and `test_changelog_has_the_release`
    (`tests/test_cli.py`) expect `0.3.0`.
  - `test_changelog_has_the_release`: the newest section names `.aiops/0020-guard-fail-closed/`, `G-FAIL-05` and
    `G-FAIL-06`; 0019's checks move to an explicit `## [0.2.1]` slice; the earlier slices are unchanged.
- **R-6: nothing else changes.** No engine, hook, skill, template or schema behaviour; generated eval results keep
  their version strings.
- **R-7: the tag and the release, after the merge.** On the merge commit: an unsigned annotated tag `v0.3.0` with the
  message `zouj-ai-sdlc 0.3.0`, pushed, and a GitHub release named `0.3.0`, not a pre-release, marked latest, whose
  notes are the CHANGELOG section. Done by the agent only when zoujagger asks for it.
- **Non-functional:** `make check`, `claude plugin validate .` and `scripts/scaffold-history.py --check` pass.

## Acceptance criteria
- **AC-1**: Given the release, when `plugin.json` is read, then `version` is `0.3.0`, and the newest CHANGELOG release
  heading is `[0.3.0] - <date>` with the compare link from `v0.2.1` and `[Unreleased]` comparing from `v0.3.0`.
- **AC-2**: Given the CHANGELOG, then `[Unreleased]` has no entries, and the 0.3.0 section holds 0020's entry, names
  `.aiops/0020-guard-fail-closed/`, and says which new blocks (`G-FAIL-03/05/06`) an upgrade can surface.
- **AC-3**: Given the README, then the status line names `0.3.0` and `0.3.x`, every pin names `v0.3.0`, and no
  `v0.2.1` pin remains.
- **AC-4**: Given the change, then `defaults/scaffold-history.json` has a `0.3.0` entry equal to the 0.2.1 entry and
  byte-identical released entries; only R-1 to R-5's files and `.aiops/0021-*` changed, and `make check`,
  `claude plugin validate .` and `scaffold-history.py --check` pass.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ **The pins point at a tag that doesn't exist until after the merge.** Until R-7 runs, an install from the README
  fails closed (the ref isn't found), as with every release. Mitigation: the tag follows the merge at once. (zoujagger)
- **The tag is unsigned**, as the earlier releases were; the signed approvals and the CI audit are the guarantee.
  (zoujagger)
- No secret, approval, lock or audit path changes (R-6).

## Architecture
- **Where the version lives:** `plugin.json`. `cli.plugin_version()` reads it; from it come the scaffold's rendered
  ref (`v<version>`), the agent's `upgrade` pins and install-state's `plugin_version`, so the bump must land before
  the tag (intent: Problem).
- **The history lookup:** `lifecycle.history_key()` finds the running version in `defaults/scaffold-history.json`;
  with no new scaffold content, the 0.3.0 entry repeats the 0.2.1 hashes (R-3).
- **Why minor, not patch:** 0.2.x promised stable guards; 0020 changes what they refuse (they now block on their own
  failures), which an upgrader can notice. zoujagger chose the minor bump.
- **Not taken:** tagging main as it is (the tree would say 0.2.1).

## Rollout & rollback
- **Rollout:** one PR; after the human merges it, R-7 (tag, push, release). R-7 has no AC: it can only be true after
  the merge. Its check is `git rev-parse v0.3.0^{commit}` equal to the merge commit and `gh release view v0.3.0`
  showing a non-pre-release marked latest.
- **Upgrades:** repos on 0.2.1 move with `sdlc upgrade`; only the pinned ref changes.
- **Rollback:** revert the PR, and delete the tag and the release if they were published.

## Open questions
None. The intent's questions (the status line, the date) were accepted with its approval.
