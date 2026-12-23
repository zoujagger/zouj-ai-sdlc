---
id: 0049
title: Release 0.7.4
status: Approved
owner: zoujagger
initiator: zoujagger
source: "prepare release 0.7.4 (including CHANGELOG entries for 0046, 0047 and 0048)"
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T18:22:32Z
approved-via: prompt
approved-sha256: c73b01f56280933f95088e0b0b5afdb0aed9f70a20cf4c4f2c805cfa6bbb0dfe
---

# Intent: Release 0.7.4

## Problem
0046, 0047 and 0048 are merged into `main` (`e2b3df9`, CI green) but not released: users on 0.7.3 have neither the audit
log nor the bytecode fix, and the CHANGELOG doesn't mention any of the three. Earlier releases had no intent, but the
plugin's guards are now active in this repo and keep code read-only without an open one.

## Desired outcome
- Every place that states the current version says 0.7.4, and `scripts/release.py check-version v0.7.4` passes.
- The CHANGELOG has a 0.7.4 section covering 0046, 0047 and 0048, which becomes the GitHub Release's notes.
- A repo set up with 0.7.4 can later be upgraded: the scaffold history knows 0.7.4's files.
- The whole test suite passes, and one release pull request is ready for the maintainer to merge.

## Users & systems affected
- Users: everyone who installs the plugin or the CLI from 0.7.4 on
- Systems: PyPI and GitHub Releases, but only after the maintainer's own steps (see Out of scope)

## Constraints
- No change to behavior: the engine, guards, hooks and scaffold ship as they are on `main`.
- One release commit on `release/v0.7.4`, like the 0.7.x releases before it, beside this intent's `.aiops/` commits.
- The version stays 0.7.4: the changes are additive, and 0.8.0 is reserved for the removals the roadmap announces.

## Out of scope
- Merging, tagging `v0.7.4` and approving the PyPI deployment: the maintainer decides each, after the merge.
- Moving this repo's own plugin install to 0.7.4.
- The small leftovers from 0047 and 0048 (`make` in CONTRIBUTING.md, doctor's ignore rule for unusual paths).

## Open questions
None.
