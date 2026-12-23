---
id: 0049
verdict: PASS
commit: 753294e0c58622eca159ab74424db57ac914444d
score: 97/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-23
---

# Review: Release 0.7.4

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Prepares 0.7.4, which ships 0046, 0047 and 0048. Only text, version strings and recorded hashes change, so risk is low.
PASS: every AC is met, and every claim in the release notes was checked against the code.

The reviews ran on `e18f036`; the code reviewer also checked `1cee7fc`. The last commit, `753294e`, changes one
sentence in the CHANGELOG, to the reviewer's own wording, and the matching one in `docs/architecture.md`. No reviewer
has read that commit.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | `scripts/release.py check-version v0.7.4` exits 0; `bin/sdlc --version` prints `zouj-ai-sdlc 0.7.4`; `tests/test_cli.py:2209`, `tests/test_shell_hooks.py:613` |
| AC-2 | ✅ met | `scripts/release.py notes 0.7.4 --out <file>` exits 0; two reviewers compared the text with the code and the three intents |
| AC-3 | ✅ met | `scripts/scaffold-history.py --check` passes; the copies are byte-identical, with `0.7.4` and no `unreleased`; the security reviewer hashed all 37 scaffold files separately and they match |
| AC-4 | ✅ met | verifier at `e18f036`: `make check`, `Ran 1591 tests`, `OK`; the wheel and sdist build, and the wheel installs with pip, `uv tool install` and `uvx`; the diff under `lib/`, `hooks/` and `templates/` holds only the two package copies R-5 allows |

After the two later text commits, the author reran the docs, changelog, release, audit and canonical tests (191 at
`753294e`), all green. The whole suite runs again in CI and in `release.yml` before anything is published. shellcheck wasn't run
locally; no shell file changed.

## Security
None found.

| Spec flag | Status |
|---|---|
| The audit log is on by default and holds file names | mitigated: the notes say so, with how to turn it off |
| A tag on the wrong commit | mitigated by `release.yml`'s checks and the maintainer's approval of the `pypi` deployment |
| Secrets, permissions, dependencies, workflows | none changed |

## Findings
All MINOR, all about wording:
- **Fixed in `1cee7fc`:** the notes said commands are never logged, though the first program's name is; they didn't say
  that a moved log isn't protected, nor what to do with old `.pyc` files.
- **Fixed in `753294e`:** a log outside the repo can't be fully protected, which the first fix didn't say.
- **Open, no change needed:** AC-2 writes `notes 0.7.4`, but the script also needs `--out <file>`.

Known and accepted in the spec: until the PyPI step, the README says that 0.7.4 is published there.

## Plan conformance
S1 is done. Two text commits follow the release commit; both are in the Deviation log. Nothing out of scope shipped.

## Test-first evidence
The two version tests, moved to 0.7.4, failed first (`'0.7.3' != '0.7.4'`). The verifier reproduced that by putting the
old `plugin.json` back in a scratch clone.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | -1: the moved-log sentence, fixed after this score was given |
| Security | 25 | 24 | -1: two wording gaps in the notes, fixed after this score was given |
| Test quality & test-first | 20 | 19 | -1: the notes' content is checked by reading, not by a test |
| Plan conformance | 10 | 10 | both deviations logged |
| Maintainability | 5 | 5 | text, version strings and one renamed key |
| **Total** | 100 | 97 | PASS needs ≥ 80, no BLOCKER, every AC met |
