---
id: 0042
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 512026490613c6bdf28995750834cbafd2de1038
score: 94/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-21
---

# Review: Exclude .pyc files and __pycache__ directories from sdist and wheel builds

## Summary
`pyproject.toml` (`exclude-package-data`) and `MANIFEST.in` (`global-exclude`) now keep bytecode out of the wheel
and the sdist, proven by builds of a tree with planted bytecode; `CONTRIBUTING.md` documents a release build with no
cache cleaning. Three fresh-context reviewers found no BLOCKER, CRITICAL or HIGH issue and every AC met, with
`make check` green (1,501 tests, the `PackageBuild` ones included). Risk is low; the verdict is PASS at 94/100, with
LOW and NIT follow-ups below.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_packaging.py:389` `PackageBuild::test_wheel_has_no_bytecode` and `:394` `test_sdist_has_no_bytecode` (members and the egg-info `SOURCES.txt`), over `_build_planted` (`:359`), which plants bytecode two levels deep under `resources/`; fixes `pyproject.toml:58-59`, `MANIFEST.in:4-5` |
| AC-2 | ✅ met | `tests/test_packaging.py:408` `PackageBuild::test_planted_build_equals_clean_build`: each planted archive's sha256 equals the clean build's |
| AC-3 | ✅ met | `tests/test_packaging.py:426` `PackageBuild::test_archives_ship_every_tracked_file` and `:325` `test_sdist_and_wheel_repeat_build_hashes` (unchanged); the reviewers' clean builds of `main` and HEAD have identical member lists (wheel 177, sdist 250, `SOURCES.txt` 180) |
| AC-4 | ✅ met | `tests/test_docs.py:97` `ReleaseDocs::test_release_build_needs_no_cache_cleaning` over `CONTRIBUTING.md:38` "Building a release"; the verifier built a copy of the working tree with its 96 local `.pyc` files right after the test runs: no bytecode in either archive |

Requirements R-1 to R-6 are met. R-2 names `prune` / `recursive-exclude` lines; the code uses
`global-exclude __pycache__/*`, a form plan S3 allowed, and the planted tests prove it, a non-bytecode file inside
`__pycache__` included (reviewers' probes).

Beyond the tests, the reviewers' probes found `.pyo`, `.pyd`, nested `__pycache__` folders, a non-`.pyc` file inside
one and the package's own `lib/sdlc_engine/__pycache__/*.pyc` all excluded, for `--sdist --wheel`, `--wheel` alone
and a plain `python -m build` (wheel built from the sdist). Each rule is needed on its own: with only one, the other
archive leaks.

## Security
Both spec flags are mitigated: unreviewed bytecode in a release (AC-1, AC-2) and over-exclusion (AC-3). The change
adds no dependency, CI permission or pin, and reads no secret.

- [LOW] `CONTRIBUTING.md:38-45`, `MANIFEST.in:1-2`, `pyproject.toml:54`: untracked non-bytecode files under
  `lib/sdlc_engine/resources/` (an editor backup `a.py~`, `.DS_Store`, a stray `.env`) still ship in both archives
  (security-reviewer's probe). This predates 0042 and is outside its scope, but the new release section drops the
  old cleaning step and doesn't say to build from a clean checkout, and AC-3 checks tracked ⊆ members, not the
  reverse. → Follow-up intent: a reverse check (members ⊆ tracked files ∪ generated metadata) against a build of the
  working tree, or build releases from a fresh clone or `git archive HEAD` export.
- [NIT] `pyproject.toml:56-59`: `*/__pycache__/*` relies on setuptools matching with `fnmatch` (`*` crosses `/`); the
  comment says so, the planted tests prove it on the pinned `setuptools==83.0.0`, and a change could only arrive by a
  reviewed bump.

## Plan conformance
All four steps are done as planned (S1 `68369a3`, S2 `a110679`, S3 `a5c103d`, S4 `5120264`); S2 used the plan's
first-listed pattern form, so its Risk row's "log the form used" didn't apply. The diff outside `.aiops/` is only
`CONTRIBUTING.md`, `MANIFEST.in`, `pyproject.toml`, `tests/test_docs.py` and `tests/test_packaging.py`: no engine,
hook or `resources/` file, and nothing out of scope.

Both deviations are logged and justified:
1. S1's tracked-file test asserts `git ls-files` succeeds instead of skipping (`test_core.Hygiene` allows only
   host-condition skips).
2. No CHANGELOG `[Unreleased]` entry: `test_changelog_has_the_release` keeps that section empty while no scaffold
   template changed, consistent with intent decision 3. **The entry must be written when the 0.7.x release is cut.**

Accepted as-is, by the human's decision: the S1–S3 commits lack the `Refs: .aiops/0042-packaging-exclude-pyc`
footer `CONTRIBUTING.md` asks for (S4 has it); no history rewrite. Cosmetic: the Deviation log's Commit column says
"S4 commit" rather than a sha.

## Test-first evidence
- S1 (`68369a3`): a pinning test, green on `main` by design (plan), committed before any rule change.
- S2 (`a110679`): commit message `Red: test_wheel_has_no_bytecode listed both planted files`.
- S3 (`a5c103d`): commit message `Red:` the sdist listed the planted files and its hash differed from the clean
  build's.
- S4 (`5120264`): commit message `Red: ReleaseDocs found no "Building a release" section`.

Each step's test and fix share one commit, so the verifier reproduced the red independently: HEAD's tests run
against `git archive` exports of `main`, S2 and S3. On `main` the wheel, sdist and hash tests fail, each listing both
planted files; on S2 only the sdist and hash tests fail; on S3 all three pass; `ReleaseDocs` fails on all three
before S4's docs. The code-reviewer's rule-by-rule builds reproduce the same reds.

## Follow-up observations
- **CI pins a yanked `build`.** `.github/workflows/ci.yml:28` installs `build==1.5.1`, which PyPI marks as yanked
  (`CONTRIBUTING.md`'s new section repeats the pin). A pinned yanked release still installs, so CI and the packaging
  tests work; the risk is staying on a version its maintainers withdrew, and the pin has no hash. Next: move CI and
  the documented pin to a current non-yanked `build` in a later CI-workflow change, and consider hash-pinning the CI
  tool installs. Not a finding against 0042.
- **Untracked resource files ship** (the Security LOW above): a follow-up intent.
- **Test gaps (LOW/NIT):** the planted build plants `.pyc` only under `resources/` and builds only with
  `--sdist --wheel`; `.pyo`, `.pyd`, the package's own `__pycache__`, `--wheel` alone and a plain `python -m build`
  are excluded per the reviewers' probes but not pinned by a test. `tests/test_docs.py:105` raises `IndexError`
  rather than a clear assertion when the section is missing. `_copy_source`'s ignore pattern hides bytecode from the
  older clean-build tests (an accepted plan risk; the planted build covers it).
- **Release step:** write the CHANGELOG `[Unreleased]` entry for 0042 when 0.7.x is cut.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | every AC and R-1..R-6 met; R-2's form allowed by the plan |
| Security | 25 | 23 | no exploit path opened; the untracked-file LOW (pre-existing, made slightly likelier by the doc) |
| Test quality & test-first | 20 | 18 | S1 has no red by design; planted build covers `--sdist --wheel` and `.pyc` only |
| Plan conformance | 10 | 9 | `Refs:` footer missing on S1–S3 (accepted) |
| Maintainability | 5 | 4 | `IndexError`-style docs assertion |
| **Total** | 100 | **94** | PASS needs ≥ 80, no BLOCKER, every AC met |
