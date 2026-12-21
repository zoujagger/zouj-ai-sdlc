---
id: 0042
title: Exclude .pyc files and __pycache__ directories from sdist and wheel builds
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T13:01:08Z
approved-via: cli
approved-sha256: 9b5742a4a84cae2f4359a86e44bc297ced4471abe66cf47dd3c699839105fd7e
---

# Spec: Exclude .pyc files and __pycache__ directories from sdist and wheel builds

## Summary
A maintainer can build the sdist and wheel straight after `make check` or a test run and get archives with no
compiled bytecode, identical to a build from a clean tree, with nothing to move aside first. The packaging rules
(`pyproject.toml`, `MANIFEST.in`) leave bytecode out at build time; how `make check` and the tests run doesn't
change (intent decision 1). A packaging test plants bytecode under `lib/sdlc_engine/resources/` before it builds,
so a regression fails the suite. Released with the other 0.7.x items.

## Requirements
- **R-1**: The wheel built by `scripts/build-package.py` contains no member whose name ends in `.pyc`, `.pyo` or
  `.pyd`, and no member with a `__pycache__` path component, whatever bytecode exists under `lib/` when it is
  built. Mechanism: `[tool.setuptools.exclude-package-data]` for `sdlc_engine` in `pyproject.toml`
  (setuptools 83.0.0, the pinned backend, matches these globs with `fnmatch`, so `*` reaches every depth).
- **R-2**: The sdist meets R-1 too, `SOURCES.txt` in its egg-info included. Mechanism: `MANIFEST.in` gains
  `global-exclude *.py[cod]` and `prune` / `recursive-exclude` lines for `__pycache__`, after the existing
  `recursive-include` lines, so they win.
- **R-3**: Every file that ships today still ships: with no bytecode present, the archives' member lists are
  unchanged from `main`, and `test_sdist_and_wheel_repeat_build_hashes` keeps its `required` set and passes.
- **R-4**: A build from a tree with bytecode planted under `lib/sdlc_engine/resources/` (a `__pycache__/x.cpython-312.pyc`
  beside a scaffold script, and a stray `.pyc` beside a resource) is byte-identical to a build of the same tree
  without it, for both archives (same `SOURCE_DATE_EPOCH`, as the existing test sets).
- **R-5**: Test-first, in `tests/test_packaging.py` (`PackageBuild`): the new test plants the bytecode in its copy
  of the source (`_copy_source`), never in the working tree, and fails on `main` before the packaging change.
- **R-6**: `CONTRIBUTING.md` says how a release is built (`scripts/build-package.py --sdist --wheel`) and that no
  cache cleaning is needed before it; the `lib/zouj_ai_sdlc.egg-info` leftover stays a note there (intent decision 2).
- Non-functional: no runtime or build dependency is added; the engine, hooks and `resources/` files are untouched;
  the build adds no measurable time.

## Acceptance criteria
- **AC-1**: Given `__pycache__` directories and `.pyc` files under `lib/sdlc_engine/resources/` (as `make check`
  leaves them), when the maintainer builds the sdist and wheel with `scripts/build-package.py`, then neither archive
  contains a `.pyc`, `.pyo` or `.pyd` file or a `__pycache__` path.
- **AC-2**: Given the same tree with and without that bytecode, when each is built, then the two sdists are
  byte-identical and the two wheels are byte-identical.
- **AC-3**: Given a tree with no bytecode, when it is built, then every file the 0.7.0 archives ship is still in
  them, and repeat builds still produce the same hashes.
- **AC-4**: Given a maintainer following `CONTRIBUTING.md` to cut a release, when they run the build right after
  `make check`, then the steps name no cache-cleaning step and the archives meet AC-1.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ Unreviewed code in a release: a `.pyc` is executable code no reviewer read, built by whatever Python the
  maintainer had, and a published wheel can't be changed. → Excluding bytecode by pattern removes the class, and
  AC-2's byte-identical build proves local state can't reach the archives. [AC-1, AC-2] (zoujagger)
- ⚠️ Over-exclusion: a pattern too wide could drop a real resource. → No tracked file under `lib/` ends in
  `.py[cod]` or sits in `__pycache__` (`git ls-files lib`, 2026-12-21: none of 122 resource files), and AC-3 pins
  the member list. [AC-3] (zoujagger)
- No data leak: the change touches packaging metadata only; no secret, environment value or user data is read.

## Architecture
```mermaid
flowchart LR
  A["make check / tests<br/>(compileall, imports)"] --> B["lib/sdlc_engine/resources/<br/>**/__pycache__/*.pyc"]
  B --> C["python -m build<br/>(setuptools 83.0.0)"]
  C -->|"MANIFEST.in global-exclude, prune"| D["sdist"]
  C -->|"exclude-package-data"| E["wheel"]
```
- **Where bytecode comes from:** `Makefile:21-23` (`typecheck`: `compileall -q lib bin tests`) and any test that
  imports or runs `resources/templates/scaffold/scripts/*.py`. Both stay as they are (intent decision 1).
- **Where it leaks in:** `pyproject.toml`'s `[tool.setuptools.package-data]` (`resources/**/*` and the dot-file
  forms) with `include-package-data = true`, and `MANIFEST.in`'s `recursive-include lib/sdlc_engine/resources *`.
  The wheel's data files come from the egg-info file list filtered by `exclude-package-data`; the sdist's from that
  list plus `MANIFEST.in`, whose `global-exclude` runs after the includes. Both rules are needed: one alone leaves
  the other archive open.
- **Alternatives considered:** narrowing `package-data` to explicit extensions (fragile: `resources/` holds
  extension-less files such as `defaults/secret-paths` and dot-files); cleaning in `scripts/build-package.py`
  before the build (mutates the source tree, and a direct `python -m build` would still leak); stopping bytecode
  writes (`PYTHONDONTWRITEBYTECODE`, `compileall -x`: ruled out by intent decision 1).
- No ADR: the change is a packaging rule, easy to reverse.

## Rollout & rollback
Ships with the other 0.7.x items (intent decision 3); 0.7.0 on PyPI stays as published. Rollback: revert the commit
(`pyproject.toml`, `MANIFEST.in`, the test and the CONTRIBUTING.md note); no installed repo or ledger is affected.
Check at release: `unzip -l` and `tar -tzf` on the archives show no `.pyc` or `__pycache__`.

## Open questions
None outstanding: the intent's three decisions fix the approach, the scope and the release.
