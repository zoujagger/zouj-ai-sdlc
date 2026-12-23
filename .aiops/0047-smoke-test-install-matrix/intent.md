---
id: 0047
title: Smoke-test the package's install methods in CI and document only uv and pip
status: Approved
owner: zoujagger
initiator: zoujagger
source: maintainer request and clarification answers (2026-12-23), for 0.7.x
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T11:54:10Z
approved-via: cli
approved-sha256: 3e2ba665acf0d924d9d20a02baae65d54b0717cf338c8ba41350fe742b6b2a9e
---

# Intent: Smoke-test the package's install methods in CI and document only uv and pip

## Problem
- **The documented install commands aren't tested.** The docs give `uvx` and `pipx` for the standalone CLI, but CI
  runs neither. `tests/test_packaging.py` installs the built archives with pip in a virtualenv; nothing in CI installs
  the package with uv, so a break there would reach users first.
- **The docs name a method nobody verifies, and miss two common ones.** README's Standalone CLI section and
  `docs/install.md` recommend `pipx`. Neither gives `uv tool install`, or pip in a virtualenv as the plain fallback.

## Desired outcome
- Every pull request and every push to `main` builds the package and installs that build in a clean environment in
  three ways: pip in a virtualenv, `uv tool install`, and `uvx --from <wheel>`.
- For each of the three, CI checks that the installed `sdlc` answers `--help` and `--version` and previews a setup with
  `setup --dry-run`. A failure of any of them fails CI and shows which method broke.
- README's Standalone CLI section gives two methods only: uv, recommended (`uv tool install` to keep it, `uvx` to run it
  once), and pip in a virtualenv as the standard fallback.
- The other current user docs that give install commands (`docs/install.md`, `docs/adoption.md`, `docs/sdlc.md`) name
  the same two methods.

## Users & systems affected
- Users: people who install the standalone CLI from PyPI; the maintainer, who learns of a broken install before a
  release.
- Systems: `.github/workflows/ci.yml`, `README.md`, the docs above, and the tests that pin their text
  (`tests/test_docs.py` requires the `pipx` command today).

## Constraints
- Minimal: one smoke job, on Python 3.12 only, like the existing CI job. No new permission or secret.
- One intent and one pull request. The smoke job comes first; the docs change follows once the same checks have passed
  locally, and CI confirms them on the pull request before the merge.
- The docs must stay true about the Codex and OpenCode launchers: they use the engine in `$ZOUJ_SDLC_LIB` or the one
  installed for `/usr/bin/python3`, so an isolated install (uv, or a virtualenv) doesn't count for them.
- Commands in the docs stay pinned to an exact version.

## Out of scope
- The Claude Code plugin routes (marketplace, clone, team settings) and the Codex CLI and OpenCode sections of the
  README: they stay, because they install the hooks, which the package alone doesn't.
- Breaking `pipx`: existing installs keep working; it's only no longer documented.
- CHANGELOG entries of past releases, past intents, and the roadmap's Shipped table, which record what 0032 delivered.
- Testing the published PyPI package, other Python versions, macOS or Windows.
- The two test-robustness follow-ups from 0046 (`PYTHONPYCACHEPREFIX`, a long `TMPDIR`).

## Open questions
None.
