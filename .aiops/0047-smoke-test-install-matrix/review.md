---
id: 0047
verdict: PASS
commit: 07d6e661eb11e4986e8d37a6ea9103ac67e39199
score: 97/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-23
---

# Review: Smoke-test the package's install methods in CI and document only uv and pip

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
A new CI job installs the built wheel with pip, `uv tool install` and `uvx`, and the standalone CLI docs name only uv
and pip. Risk is low: nothing changes in the engine, the hooks or the scaffold. PASS after three rounds: every AC is
met and the whole suite is green. One thing can only be proven on the pull request: the `install-smoke` job has not run
on GitHub yet, so **check that it is green before merging**.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met, GitHub run pending | `.github/workflows/ci.yml:37`; `tests/test_smoke_install.py:76` `test_all_methods_pass`, `:213` `test_job_shape`; the verifier replayed the job's steps locally on the real 0.7.3 wheel: three `ok` lines |
| AC-2 | ✅ met | `tests/test_smoke_install.py:82` `test_a_failing_method_is_named_and_the_others_run`, `:101`, `:112`, `:124`, `:172`; with the real tools, a broken `uvx` is named and the other two still report `ok` |
| AC-3 | ✅ met | `README.md:301-316`; `tests/test_docs.py:63` `test_standalone_install_methods`; the documented commands were run against PyPI |
| AC-4 | ✅ met | the same test; `pipx` remains only in the CHANGELOG's history and the roadmap's Shipped table, which the intent excludes |

Verifier's runs at this commit: `ran 1552 of 1552 tests in 229 parts`, `GREEN` (lint, typecheck and the same tests as
`make check`, run by module and class in parallel); `make build` exit 0, with one warning about the root `CLAUDE.md`,
which this branch doesn't touch.

## Security
None found.

| Spec flag | Status |
|---|---|
| A new CI tool from PyPI (`uv`) | mitigated: exact pin, `contents: read`, no secret, no kept token, publishes nothing |
| A fork's pull request runs its own code | mitigated: the same limits as the existing `check` job |
| The smoke test could pass on the wrong package | mitigated since `07d6e66`: offline installs, a fresh cache, the exact version, and a PATH without any other `sdlc` |
| A red smoke job doesn't block a merge by itself | **open, the maintainer's decision**: make `install-smoke` a required check on `main` |

Optional hardening, as elsewhere in `ci.yml`: `uv` and `build` are pinned without hashes, and the two actions by tag.

## Findings by round
- **Round 1** (`28ba8d2`): 7 MINOR. Six fixed in `c835aa2`, among them a test that could commit into the repository a
  caller's `GIT_DIR` names. The seventh, a wheel without `templates/` passes the smoke test, is documented:
  `tests/test_packaging.py` covers the package's content.
- **Round 2** (`c835aa2`): the verifier refused AC-2. `uvx` runs any `sdlc` on PATH when the wheel provides none, so a
  broken wheel got `ok uvx`. Fixed in `07d6e66` and reproduced as fixed. Also fixed: a wrong output now shows stderr.
- **Round 3** (`07d6e66`), open, not blocking:
  - [MINOR] scripts/smoke-install.py:42: a `uv` or `git` that is a version manager's shell wrapper can fail behind the
    reduced PATH → say so in the docstring. It fails loudly and never passes wrongly.
  - [MINOR] CONTRIBUTING.md:90: `make` is missing from the script's prerequisites → add it. The script names it if absent.

## Plan conformance
S1 to S3 are done, one commit each, plus two fix commits from this review, both in the Deviation log. The approved Steps
are unchanged and nothing out of scope shipped. The CHANGELOG entry waits for the release commit, as planned.

## Test-first evidence
- S1 to S3: the code-reviewer ran each step's tests on the parent commit, and they failed as the `Red:` lines say.
- Fix commits: the new cases fail against the old script (code-reviewer for `c835aa2`, verifier for `07d6e66`).
- Tests and code share commits, so the order itself rests on the `Red:` lines.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | -1: AC-1's run on GitHub hasn't happened yet |
| Security | 25 | 24 | -1: tools and actions pinned without hashes, as elsewhere in `ci.yml` |
| Test quality & test-first | 20 | 19 | -1: tests and code share commits |
| Plan conformance | 10 | 10 | both deviations logged |
| Maintainability | 5 | 5 | one small, documented script |
| **Total** | 100 | 97 | PASS needs ≥ 80, no BLOCKER, every AC met |
