---
id: 0058
title: Move the detailed known-gap notes to their own page
status: Approved
spec: ./spec.md
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T10:51:11Z
approved-via: prompt
approved-sha256: 244f1a944ba167339f19b5564e3bccd314ebf152bfa9148a56791402cfe8eb59
---

# Plan: Move the detailed known-gap notes to their own page

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
The pages are already split in the working tree, uncommitted (documentation is writable in every state). What is left is the
tests. They get one function that reads the two pages as one, in the places that read the page today:

```python
def architecture():  # tests/helpers.py
    """docs/architecture.md with the detailed gap notes of docs/known-gaps.md put back where it links to them."""
    page, notes = ((ROOT / "docs" / n).read_text() for n in ("architecture.md", "known-gaps.md"))
    link = "**Detailed gap notes (by intent):** [known-gaps.md](known-gaps.md).\n"
    assert page.count(link) == 1, "docs/architecture.md must link to known-gaps.md once"
    return page.replace(link, notes[notes.index("<details>\n") :])
```

| File | Where it reads through `architecture()` |
|---|---|
| `tests/test_cli.py` | `Docs.text`, when asked for `docs/architecture.md`: covers the 6 failing tests and the checks for absent text |
| `tests/test_docs.py` | `Docs0052.arch`, `Docs0053.text` (same condition), and the direct read in `test_left_open_by_0053` |
| `tests/test_codex_round2.py`, `_round3.py`, `_round4.py` | the one read in `Docs.test_named` |
| `tests/test_audit.py` | the page's entry in `test_audit_log_is_documented` |
| `tests/test_shell_hooks.py` | the page in the loop of `test_docs_match_what_shipped` that checks for absent text |

Pages and tests go into one commit, so no commit has failing tests.

## Steps
- [x] **S1**: Split the pages, with a test that holds them together, and let the tests read both
  - Files: `tests/helpers.py`, `tests/test_docs.py` (the reads, and a new class `Docs0058`), `tests/test_cli.py`,
    `tests/test_codex_round2.py`, `tests/test_codex_round3.py`, `tests/test_codex_round4.py`, `tests/test_audit.py`,
    `tests/test_shell_hooks.py` (modify); `docs/known-gaps.md` (create); `docs/architecture.md`, `docs/enforcement.md`,
    `README.md` (modify)
  - Test first: `tests/test_docs.py::Docs0058` against `main`'s pages → the block is still in `docs/architecture.md`, the page is over
    150,000 bytes and there is no `docs/known-gaps.md`. On the split pages, before the helper is used, the 16 known tests fail
  - Commit: `chore(docs): split detailed known gaps out of architecture.md`
  - Covers: AC-1, AC-2, AC-3, AC-4
- [x] **S2**: Prove that nothing was lost
  - Files: `.aiops/0058-split-known-gaps/plan.md` (results in the Deviation log, only if something differs)
  - Test first: none, as this step only checks. The block compared with `9d4fc1d` byte for byte; each of the 7 test files fails when a
    text it checks is changed in, or a text it forbids is added to, a scratch copy of `docs/known-gaps.md`; `wc -c docs/architecture.md`;
    `make check`, its suite split into parallel parts, and `make validate`
  - Covers: AC-1, AC-2, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A test passes because it no longer sees the notes | medium | medium: a gap could vanish unseen | The reads change in the shared methods, and S2 breaks the notes on purpose for each file |
| A later intent adds an entry without a row, or to the wrong page | medium | low | `Docs0058` compares entries and rows, and refuses the block in `docs/architecture.md` |
| A link outside the three changed pages still expects the notes | low | low: it lands on the summary, with the link below it | `git grep` for the old anchor; `test_markdown_links_resolve` |
| `make check` isn't green on this machine | certain | low | 13 package-build tests need a `build` module this Python lacks: run them with the other Python; CI is the full run |

**Stress test.** The three hardest questions, with the answers this plan takes. Correct any of them before approving.
1. *Should a test pin the block's exact text?* No: every later gap would have to change it. S2 compares it once with `main`.
2. *Should `Docs0058` demand a row for the older entries too?* Only for "Left open by NNNN". The table sums up 0026's review rounds
   in one row, and the oldest entries have names of their own.
3. *What if `main` changes the notes before the merge?* Merge `main` into the branch, move the new text to `docs/known-gaps.md` by
   hand, and repeat S2's comparison.

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | S2's byte comparison with `9d4fc1d` | one-off check | every note is there, word for word |
| AC-1 | `tests/test_docs.py::Docs0058::test_entries_and_rows` | unit | each "Left open by NNNN" entry has a row, and each row an entry |
| AC-2 | `tests/test_docs.py::Docs0058::test_page_is_split` | unit | under 150,000 bytes, the table and the link are there, the block isn't |
| AC-3 | `tests/test_docs.py::Docs0058::test_links_to_the_notes` | unit | the old anchor is used by the table of contents and the new page only; README and `docs/enforcement.md` link to the new page |
| AC-3 | `tests/test_docs.py::test_markdown_links_resolve`, `tests/test_cli.py::Docs::test_readme_harness_routes` | unit | no broken link; the README's routes keep theirs |
| AC-4 | the 16 tests of the intent, `test_audit_log_is_documented`, `test_docs_match_what_shipped` | unit | the same checks on the two pages read as one |
| AC-4 | S2's changed copies | one-off check | each of the 7 files fails when its text is changed or a forbidden one appears |
| AC-4 | `make check` | suite | nothing else depended on the old place |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2027-01-02 | S1 | `tests/test_cli.py::Docs::test_readme_harness_routes` now asks each route for a link to `docs/known-gaps.md` and one to `docs/architecture.md`, in its "Known gaps" paragraph instead of on its first line; `tests/test_canonical.py` reads through `architecture()` too; two README lines and one in `docs/architecture.md` rewrapped | Review round 1: the routes could lose the link to the notes unseen, and R-5 covers `test_canonical.py` | the commit with this row |
