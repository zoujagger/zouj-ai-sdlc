---
id: 0042
title: Exclude .pyc files and __pycache__ directories from sdist and wheel builds
status: Approved
spec: ./spec.md
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T13:02:59Z
approved-via: cli
approved-sha256: ffdb668c7ae8cf06084e69fa4a796e51f3fc93318712999a358ac41163c6cea9
---

# Plan: Exclude .pyc files and __pycache__ directories from sdist and wheel builds

## Approach
All the work is in packaging rules and `tests/test_packaging.py`'s `PackageBuild` class; no engine, hook or
`resources/` file changes. The class already builds the sdist and wheel twice from a temporary copy of the source
(`_copy_source`, `tests/test_packaging.py:274-285`; `_build_twice`, `:287-314`) with `scripts/build-package.py`
and a fixed `SOURCE_DATE_EPOCH`. The plan reuses that:

1. Make the existing builds deterministic about bytecode: `_copy_source` copies `lib/` without `__pycache__` and
   `*.py[cod]`, so a cache in the working tree can't change the existing tests' result. Pin today's member list
   against `git ls-files` before touching the rules (green on `main`, it guards AC-3 against an over-wide pattern).
2. Add one build of a copy with bytecode planted under `resources/`, then fix each archive in its own TDD cycle:
   the wheel through `pyproject.toml`, the sdist through `MANIFEST.in`, because each archive takes its file list
   from a different place (spec, Architecture).
3. Document the release build in `CONTRIBUTING.md` and record the change in `CHANGELOG.md` `[Unreleased]`.

The `PackageBuild` tests need the `build` frontend, which this machine lacks (`No module named build`). Red and
green evidence for S2 to S4 is run with a throwaway virtual environment outside the repo
(`~/.cache/sdlc-pkgtest/venv`, `build==1.5.1` as `.github/workflows/ci.yml:28` pins), never installed into the
repo; CI runs the same tests with the same pin.

## Steps
- [x] **S1**: Pin the shipped file list and make the clean builds ignore local bytecode
  - Files: `tests/test_packaging.py` (modify: `_copy_source` gains
    `shutil.ignore_patterns("__pycache__", "*.py[cod]")` for `lib/`; new
    `PackageBuild.test_archives_ship_every_tracked_file`)
  - Test first: the new test asserts that every `git ls-files lib/sdlc_engine` path is in the wheel (as
    `sdlc_engine/…`) and in the sdist (as `lib/sdlc_engine/…`). A pinning test: green on `main`, and it must stay
    green after S2 and S3 (an over-wide exclusion would turn it red). Skipped, as the other git-reading tests are,
    outside a git checkout.
  - Covers: AC-3
- [x] **S2**: Leave bytecode out of the wheel
  - Files: `pyproject.toml` (modify: `[tool.setuptools.exclude-package-data]` `sdlc_engine = ["*.pyc", "*.pyo",
    "*.pyd", "*/__pycache__/*"]`, or the narrowest form setuptools 83.0.0 honours at every depth); `tests/test_packaging.py`
    (modify: a `_build_planted` helper that copies the source like S1, writes
    `lib/sdlc_engine/resources/templates/scaffold/scripts/__pycache__/x.cpython-312.pyc` and
    `lib/sdlc_engine/resources/defaults/stray.pyc`, sets the same mtimes and builds once; new
    `PackageBuild.test_wheel_has_no_bytecode`)
  - Test first: `test_wheel_has_no_bytecode` → on `main` the planted wheel lists both planted files.
  - Covers: AC-1
- [x] **S3**: Leave bytecode out of the sdist, and prove both archives equal a clean build
  - Files: `MANIFEST.in` (modify: after the two `recursive-include` lines, `global-exclude *.py[cod]` and
    `global-exclude __pycache__/*`, or `prune` lines, whichever empties both forms); `tests/test_packaging.py` (new
    `PackageBuild.test_sdist_has_no_bytecode`, which also reads the sdist's `SOURCES.txt`, and
    `PackageBuild.test_planted_build_equals_clean_build`, comparing the sha256 of each planted archive with
    `_build_twice`'s first build)
  - Test first: both new tests fail after S2: the sdist still carries the planted files, so its hash differs.
  - Covers: AC-1, AC-2
- [x] **S4**: Document the release build and record the change
  - Files: `CONTRIBUTING.md` (modify: a short "Building a release" section: `python3 scripts/build-package.py
    --sdist --wheel --outdir dist .` right after `make check`, no cache cleaning needed; a local build leaves
    `lib/zouj_ai_sdlc.egg-info`, which is not committed); `CHANGELOG.md` (modify: an `[Unreleased]` "Fixed" entry
    naming `.aiops/0042-packaging-exclude-pyc/`); `tests/test_docs.py` (new
    `ReleaseDocs.test_release_build_needs_no_cache_cleaning`)
  - Test first: the new test asserts `CONTRIBUTING.md` names `scripts/build-package.py`, says no cache cleaning is
    needed and names no `__pycache__` removal command (`find … -delete`, `rm -r … __pycache__`), and that
    `[Unreleased]` names `0042-packaging-exclude-pyc`; red before the docs change.
  - Covers: AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| setuptools 83.0.0 matches `exclude-package-data` globs differently than the spec assumes (`*` not crossing `/`) | medium | the wheel still ships nested bytecode | S2's test plants bytecode two levels deep; try the forms in S2's file list until red turns green, and log the form used in the Deviation log |
| A pattern drops a real resource | low | a broken install | S1's pinning test, written before any rule changes; no tracked file under `lib/` is bytecode (spec) |
| `MANIFEST.in` and `package-data` disagree, so one archive still leaks | medium | half the fix | separate tests per archive (S2, S3) and S3's hash equality covers both |
| The `build` frontend is missing locally, so `PackageBuild` can't show red or green here | certain | no local evidence | a throwaway venv outside the repo with `build==1.5.1` (Approach); CI runs the same tests |
| Extra builds slow the suite | low | about 20–40 s more per run | one planted build per test class run, cached like `_build_twice` |
| `_copy_source`'s new ignore hides a real leak path from the old tests | low | weaker coverage | the planted build is the coverage for bytecode; the old tests are about the clean archives |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_packaging.py::PackageBuild::test_wheel_has_no_bytecode` | integration | the wheel built from a tree with planted `.pyc` and `__pycache__` has no bytecode member |
| AC-1 | `tests/test_packaging.py::PackageBuild::test_sdist_has_no_bytecode` | integration | the sdist, `SOURCES.txt` included, has no bytecode member or line |
| AC-2 | `tests/test_packaging.py::PackageBuild::test_planted_build_equals_clean_build` | integration | each planted archive's sha256 equals the clean build's |
| AC-3 | `tests/test_packaging.py::PackageBuild::test_archives_ship_every_tracked_file` | integration | every tracked file under `lib/sdlc_engine/` ships in both archives |
| AC-3 | `tests/test_packaging.py::PackageBuild::test_sdist_and_wheel_repeat_build_hashes` | integration | repeat builds keep equal hashes and the required resources (unchanged) |
| AC-4 | `tests/test_docs.py::ReleaseDocs::test_release_build_needs_no_cache_cleaning` | docs | CONTRIBUTING.md's release build names no cache-cleaning step; the CHANGELOG records the change |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-21 | S1 | `test_archives_ship_every_tracked_file` asserts that `git ls-files` succeeds instead of skipping outside a git checkout. | `test_core.Hygiene.test_no_unconditional_skip` allows only host-condition skip reasons, and "not a git checkout" isn't one; the suite always runs in a checkout. | S4 commit |
| 2026-12-21 | S4 | No `CHANGELOG.md` `[Unreleased]` entry; `ReleaseDocs` checks CONTRIBUTING.md only. The entry is written when the 0.7.x release is cut. | `test_cli.Docs.test_changelog_has_the_release` requires `[Unreleased]` to stay empty while no scaffold template changed (`unreleased` absent from `defaults/scaffold-history.json`), and 0042 changes none. | S4 commit |
