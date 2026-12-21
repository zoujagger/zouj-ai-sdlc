---
id: 0042
title: Exclude .pyc files and __pycache__ directories from sdist and wheel builds
status: Approved
owner: zoujagger
initiator: zoujagger
source: release preparation of 0.7.0 (2026-12-20); docs/roadmap.md, "0.7.x — Packaging"
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T12:56:04Z
approved-via: cli
approved-sha256: 88dbdc85729088992d9fd826434bf400cb18c244e87c1a61694eac3b56fc7f5e
---

# Intent: Exclude .pyc files and __pycache__ directories from sdist and wheel builds

## Problem
The package data globs pack whatever is on disk under `lib/sdlc_engine/resources/`:
`pyproject.toml` lists `resources/**/*` (plus the dot-file forms) and `MANIFEST.in` has
`recursive-include lib/sdlc_engine/resources *`. Any test run, and `make check` itself (its `typecheck` target runs
`python -m compileall -q lib`), writes `__pycache__/*.pyc` there, for example under
`resources/templates/scaffold/scripts/`. A build made after a test run therefore ships compiled bytecode:

- The 0.6.0 sdist shipped two `.pyc` files.
- While preparing 0.7.0, a test run between cleaning and building put the cache back once, and two `.pyc` files
  ended up in both archives before the release was rebuilt.

Today the only defense is a manual release step: run `make check`, move every `__pycache__` under `resources/`
aside, then build and inspect both archives. Bytecode in a release is tied to the builder's Python version, makes
the archives depend on local state, and ships files nobody reviewed.

## Desired outcome
- A built sdist and wheel contain no `.pyc` file and no `__pycache__` directory, even when the build runs right
  after `make check` or the full test suite.
- The test suite fails if either archive contains one, so a regression is caught locally and in CI.
- Nothing else in the archives changes: every file that ships today still ships, and the repeat-build hash check
  still holds.
- The release procedure no longer needs the manual "move `__pycache__` aside" step.

## Users & systems affected
- Users: maintainers cutting a release; adopters installing from PyPI (`uvx`, `pipx`, `pip`).
- Systems: `pyproject.toml` and `MANIFEST.in` (setuptools packaging), `tests/test_packaging.py`, the release steps
  (`docs/` or CONTRIBUTING.md, wherever they are written down).

## Constraints
- The engine stays stdlib-only; no new runtime or build dependency beyond what the build already uses.
- Python >= 3.9, and the setuptools version the build backend already pins.
- The packaged resources stay a byte copy of their sources (`test_canonical.Boundaries` pins
  `lib/sdlc_engine/resources/`); this intent changes packaging rules, not resource files.
- The repeat-build reproducibility check (`test_sdist_and_wheel_repeat_build_hashes`) must keep passing.
- The fix is at packaging time only: `make check`, `make typecheck` and the tests keep running as they do today,
  and may still write `__pycache__` under `resources/`; the build must leave it out.
- Released with the other 0.7.x items, not as a standalone 0.7.1.

## Out of scope
- The other 0.7.x roadmap items: `sdlc --version`, PyPI Trusted Publishing, the install smoke test.
- Republishing or yanking 0.7.0 (its published archives were checked by hand before upload).
- Changing which non-bytecode files ship.
- Changing how `make check`, `make typecheck` or the tests write bytecode (`compileall -x`,
  `PYTHONDONTWRITEBYTECODE`).
- The `lib/zouj_ai_sdlc.egg-info` folder a local build leaves behind; it stays a release-step note.

## Open questions
- [x] Exclude only at packaging time, or also stop `make check` and the tests from writing `__pycache__` under
  `resources/`? (zoujagger, 2026-12-21: packaging time only; how `make check` and the tests run doesn't change)
- [x] Handle the leftover `lib/zouj_ai_sdlc.egg-info` here too? (zoujagger, 2026-12-21: no, out of scope)
- [x] Ship as a standalone 0.7.1 or with the other 0.7.x items? (zoujagger, 2026-12-21: batched with the other 0.7.x
  items)
