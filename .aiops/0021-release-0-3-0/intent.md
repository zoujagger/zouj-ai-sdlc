---
id: 0021
title: Release 0.3.0
status: Approved
owner: zoujagger
initiator: zoujagger
source: request to release a minor version after PR #41 (intent 0020) merged, 2026-12-01
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T07:19:50Z
approved-via: cli
approved-sha256: c0a47a876d4b432b22cc795724a78947ddcc1f0fdd8a15c7ea27ed0b1f92fb4f
---

# Intent: Release 0.3.0

<!-- State 1 BRAINSTORMING. Modeled on intents 0018 (0.2.0) and 0019 (0.2.1). The scope check passed: one workflow,
     a version bump. zoujagger chose a minor bump (2026-12-01). Unknowns go in Open questions, never invented.
     approved-* fields are stamped by the human approval; agents never write them. -->

## Problem
PR #41 (intent 0020, merge 32c5ea0) is on main but unreleased: the five PreToolUse bash guards now fail closed on
internal errors, and repos whose environment was silently failing open will start seeing `G-FAIL-03/05/06` blocks.
That is a user-visible change in what the guards refuse, so zoujagger asked for a minor release (2026-12-01).
Tagging main as it is would ship a `v0.3.0` whose tree contradicts itself:

- `plugin.json` names `0.2.1`, so `sdlc init` would pin a scaffolded repo's CI to `v0.2.1`;
- the CHANGELOG keeps 0020's entry under `[Unreleased]`, and its compare links end at `v0.2.1`;
- the README's status line says "stable within 0.2.x", and its marketplace, clone and settings pins name `v0.2.1`;
- `defaults/scaffold-history.json` has no `0.3.0` entry, and the release tests pin `0.2.1`.

## Desired outcome
- **The tree describes 0.3.0** everywhere a current version appears: `plugin.json`, the README pins (the status
  line, the marketplace commands, the clone checkout and the settings snippet), `scaffold-history.json` and the
  release tests.
- **The CHANGELOG** has a dated `[0.3.0]` section holding 0020's entry and saying what upgraders may now see blocked;
  `[Unreleased]` is left empty and the compare links are updated.
- **Checks pass** at the release commit: `make check`, `claude plugin validate .`, and `scaffold-history.py --check`.
- **After the merge**, the merge commit is tagged `v0.3.0` and published as the latest GitHub release (not a
  pre-release), at the human's request, and the README's pins resolve.

## Users & systems affected
- **Users:** people installing from a tag or the marketplace; repos scaffolded by `sdlc init`/`setup`, whose
  workflows pin the plugin at `v<version>` and whose `sdlc upgrade` moves them from 0.2.1.
- **Systems:** `.claude-plugin/plugin.json`, `CHANGELOG.md`, `README.md`, `defaults/scaffold-history.json`, and the
  release tests (`tests/test_cli.py`, `tests/test_shell_hooks.py`).

## Constraints
- **A version bump only:** no behaviour change in the engine, hooks, skills or templates beyond what 0020 merged.
- **Existing installs on 0.2.1 keep working:** `sdlc upgrade` changes only the pinned ref.
- **Tag and release after the merge only**, on the merge commit, and only at zoujagger's request.
- **Approval commits are never rebased:** merge main, don't rebase.

## Out of scope
- The residuals recorded in 0020's spec (signals, pattern-list timing, the quadratic scan tokenizer, (j), native
  macOS); they're for a follow-up intent.
- Intent 0006 (shell-parse residuals) and earlier review backlogs.
- Marketplace publication beyond the GitHub release.

## Open questions
- [ ] **The README status line:** proposed `**Status: 0.3.0.** The gates, the guards and the artifact formats are
  stable within 0.3.x; …`, the same sentence with the new minor. (zoujagger)
- [ ] **The release date:** the day the PR opens (2026-12-01), corrected before the merge if it lands later.
  (zoujagger)
