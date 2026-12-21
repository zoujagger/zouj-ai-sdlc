<!-- PR description for intent 0042, generated in state 5. `gh pr create --body-file` it. -->
## fix(0042): exclude .pyc files and __pycache__ directories from sdist and wheel builds

**Intent:** `.aiops/0042-packaging-exclude-pyc/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 94/100 at `5120264`

### What and why
`make check` and the tests write `__pycache__` folders and `.pyc` files under `lib/sdlc_engine/resources/`, and the
package-data globs shipped them in any build made afterwards (the 0.6.0 sdist carried two). `pyproject.toml` now
excludes bytecode from the wheel (`exclude-package-data`) and `MANIFEST.in` from the sdist (`global-exclude`), so a
build right after `make check` is byte-identical to one from a clean tree. `CONTRIBUTING.md` gains a "Building a
release" section with no cache-cleaning step. How `make check` and the tests run is unchanged; no engine, hook or
`resources/` file changes.

### Acceptance criteria
- [x] AC-1: neither archive carries bytecode from a tree that has it (`tests/test_packaging.py`
  `PackageBuild::test_wheel_has_no_bytecode`, `test_sdist_has_no_bytecode`)
- [x] AC-2: a build with planted bytecode is byte-identical to a clean one
  (`PackageBuild::test_planted_build_equals_clean_build`)
- [x] AC-3: every tracked `lib/sdlc_engine` file still ships; repeat builds keep equal hashes
  (`PackageBuild::test_archives_ship_every_tracked_file`, `test_sdist_and_wheel_repeat_build_hashes`)
- [x] AC-4: the release steps name no cache cleaning (`tests/test_docs.py` `ReleaseDocs::test_release_build_needs_no_cache_cleaning`)

### Deviations from plan
- S1: the tracked-file test asserts `git ls-files` succeeds instead of skipping (`test_core.Hygiene` allows only
  host-condition skips).
- S4: no CHANGELOG `[Unreleased]` entry yet; `test_changelog_has_the_release` keeps that section empty while no
  scaffold template changed. The entry is written when the 0.7.x release is cut.

### Risks and rollback
Low risk: packaging rules only, ships with the other 0.7.x items; 0.7.0 on PyPI stays as published. Rollback: revert
the change (`pyproject.toml`, `MANIFEST.in`, the tests and the CONTRIBUTING.md section). Follow-ups from the review:
untracked non-bytecode files under `resources/` still ship (pre-existing; a reverse member check or a clean-checkout
build), and CI pins the yanked `build==1.5.1` (`.github/workflows/ci.yml:28`).

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
