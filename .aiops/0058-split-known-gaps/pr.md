<!-- PR description for intent 0058, generated in state 5. `gh pr create --body-file` it. -->
## Move the detailed known-gap notes to their own page

**Intent:** `.aiops/0058-split-known-gaps/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 98/100 at `8d43ddb`

### What and why
`docs/architecture.md` is loaded into every Claude Code session of this repo, and nearly half of it was one collapsed block of
detailed gap notes. That block is now `docs/known-gaps.md`, byte for byte the same. The page goes from 174,835 to about 93,000 bytes and
keeps the "At a glance" table, with a link to the notes.

The tests read the two pages as one, through `architecture()` in `tests/helpers.py`, so they check the same notes as before. Nothing
changes in the engine, the plugin or the package.

### Acceptance criteria
- [x] AC-1: every detailed note is in `docs/known-gaps.md`, word for word (byte comparison with `9d4fc1d`; `test_docs.py::Docs0058::test_entries_and_rows`)
- [x] AC-2: `docs/architecture.md` is well under 150,000 bytes, with the table and the link (`Docs0058::test_page_is_split`)
- [x] AC-3: links that stand for the detailed notes open the new page (`Docs0058::test_links_to_the_notes`, `test_cli.py::Docs::test_readme_harness_routes`)
- [x] AC-4: the tests still catch a changed note or a forbidden text on either page (each of the 46 entries deleted in turn, compared with `main`)

### Deviations from plan
One, from the review: each README route must now keep its link to the notes, `tests/test_canonical.py` uses the helper too, and three
long lines are rewrapped.

### Risks and rollback
- From now on a new gap needs an entry in `docs/known-gaps.md` and a row in the table of `docs/architecture.md`; for "Left open by
  NNNN" entries, a test checks it.
- Sessions see the summary rows and have to open `docs/known-gaps.md` for the details.
- Rollback: `git revert -m 1 <merge commit>`.
- Merge with a merge commit: a squash or rebase rewrites the approval commits that the audit checks.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
