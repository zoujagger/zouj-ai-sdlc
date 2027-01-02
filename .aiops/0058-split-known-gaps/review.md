---
id: 0058
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 8d43ddb1e8d2e21118b469554a087a42955d63c9
score: 98/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2027-01-02
---

# Review: Move the detailed known-gap notes to their own page

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
The detailed gap notes moved from `docs/architecture.md` to `docs/known-gaps.md` byte for byte, and the tests read the two pages as
one. Only documentation and tests change. PASS, at low risk, with no serious finding.

Three fresh reviewers read the change at `60f1b0d`. The code reviewer then read the one later commit, `8d43ddb`, which fixes three
of their minor findings.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | Two reviewers extracted the block from `9d4fc1d` and from the new page: 81,850 bytes each, identical. `tests/test_docs.py::Docs0058::test_entries_and_rows` |
| AC-2 | ✅ met | `docs/architecture.md` went from 174,835 to 92,949 bytes at `60f1b0d`, and the table and one link are there. `Docs0058::test_page_is_split`, which fails on `main`'s page |
| AC-3 | ✅ met | The old anchor is left only in the table of contents and in the new page's introduction. `Docs0058::test_links_to_the_notes`, `test_markdown_links_resolve`, and since `8d43ddb` `tests/test_cli.py::Docs::test_readme_harness_routes` for each README route |
| AC-4 | ✅ met | The code reviewer deleted each of the 46 entries in turn, on both layouts: every test that caught a deletion on `main` still does, and nine deletions that passed unnoticed there are now caught. Forbidden texts added to the notes fail the matching tests. For `make check`, see "Checks" |

## Security
None found: no exploit path, and nothing changes under `lib/`, `hooks/`, `bin/` or the workflows.
- **Flag 1** (sessions no longer load the notes): as specified. The rows and the link stay on the loaded page, and no guard reads
  either page.
- **Flag 2** (a test that no longer looks at the notes): mitigated, as the changed copies show.

Informational: `lib/sdlc_engine/guards/git_ops.py:1581` and `docs/adr/0007-gitlab-approvals.md:57` still name `docs/architecture.md`
for a "Left open by" entry, one link away from it. The intent leaves them out of scope.

## Plan conformance
S1 and S2 were done as written. The one deviation, the fixes of `8d43ddb`, is logged in the same commit. Nothing out of scope ships.

Left as they are, all minor:
- "(the last entries)" in the section's introduction describes the order of a list that is now on the other page. It was already out
  of date on `main`.
- One docstring line in `tests/test_cli.py` is longer than 120 characters; lint doesn't check that.
- Three entries (downloads with an unknown name, shell forms, subshells) can be deleted without a test failing, as on `main`.

## Test-first evidence
- **S1:** the code reviewer reproduced the red state. `Docs0058` on `main`'s pages gives 6 failures and 1 error, and the old tests fail
  on the split pages; round 2's single failure was not reproduced by itself. Tests and pages share one commit, as planned, so no
  commit has failing tests.
- **S2:** a step of checks only; the results are in this review.
- **Review fixes:** with its link to the notes removed, each README route fails.

## Checks
- The verifier and the code reviewer each ran the full suite at `60f1b0d`: 2,045 tests, 14 failures, none caused by the change.
  13 are `test_packaging.PackageBuild`, as `/usr/bin/python3` has no usable `build` module; the verifier ran them with another Python,
  and they pass. One was this file while it was still an empty draft.
- Lint, typecheck, `make build` and `sdlc validate --ci` pass.
- **Not seen by the reviewers:** CI, which has to give the one fully green run.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | Every AC met |
| Security | 25 | 25 | No exploit path, both flags handled |
| Test quality & test-first | 20 | 19 | Three entries can still be deleted unseen, as on `main` |
| Plan conformance | 10 | 10 | The deviation is logged |
| Maintainability | 5 | 4 | The outdated phrase and the long line |
| **Total** | 100 | 98 | PASS needs ≥ 80, no BLOCKER, every AC met |
