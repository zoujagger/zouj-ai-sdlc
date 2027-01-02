---
id: 0058
title: Move the detailed known-gap notes to their own page
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T10:49:46Z
approved-via: prompt
approved-sha256: 8803f2ffbf7f9cbd1c04c764b872a44f5c136e6de815391fe20b7203b580be76
---

# Spec: Move the detailed known-gap notes to their own page

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
The collapsed block "Detailed gap notes (by intent)" moves from `docs/architecture.md` to `docs/known-gaps.md`, unchanged, so
the page that every session of this repo loads shrinks by nearly half. The tests read the two pages as one, so they check the
same notes as before.

## Requirements
- **R-1**: `docs/known-gaps.md` holds the `<details>` block of `docs/architecture.md` as it stands on `main` at `9d4fc1d`, byte
  for byte, under a title and a short introduction that links back to the summary table and the threat model.
- **R-2**: `docs/architecture.md` keeps the "Known gaps (intent 0006)" section, its introduction and its "At a glance" table. One
  line that links to `known-gaps.md` stands where the block was. The two sentences that say "the entries below" name the new page.
- **R-3**: Links that led to the notes go to the new page, in `docs/architecture.md`, `README.md` and `docs/enforcement.md`. The
  table of contents of `docs/architecture.md` still leads to the section. The README's routes for Codex and OpenCode keep a link
  to the threat model.
- **R-4**: One function in `tests/helpers.py`, `architecture()`, returns `docs/architecture.md` with the block put back where the
  link stands, and fails if the link is missing or there twice.
- **R-5**: Every test that reads `docs/architecture.md` to check the notes uses that function: those that look for a text, and
  those that check that a text is absent from the whole page. No expected text changes.
- **R-6**: A new test fails if the block comes back to `docs/architecture.md`, if the page reaches 150,000 bytes, if a link to the
  notes leads elsewhere, or if an entry "Left open by NNNN" has no row in the table, or a row no entry.
- Non-functional: no change under `lib/`, `bin/`, `hooks/`, `skills/`, `agents/` or `templates/`.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given a reader who opens `docs/known-gaps.md`, when they look for any detailed gap note that `docs/architecture.md`
  held before, then they find it there, word for word.
- **AC-2**: Given `docs/architecture.md`, when a reader opens it or a session loads it, then it is well under 150,000 bytes, and it
  has the "At a glance" table and a link to the detailed notes.
- **AC-3**: Given a reader who follows a link to the known gaps in the README, `docs/enforcement.md` or `docs/architecture.md`, when
  the link stands for the detailed notes, then it opens `docs/known-gaps.md`.
- **AC-4**: Given the tests that check the gap notes, when a note they check is removed or changed on either page, or a text they
  forbid appears there, then they fail as they did before; and `make check` passes on the change itself.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ **1. Sessions no longer load the detailed notes.** An agent that works on the guards sees the summary rows, not the forms and
  residuals, unless it opens `docs/known-gaps.md` → the rows name each class and the link stands right below them. No guard
  reads either page. (the human accepts it by approving: it is the purpose of the change)
- ⚠️ **2. A test could pass because it no longer looks at the notes.** Checks that a text is absent pass on the shorter page without
  a word → R-5 sends those through the helper too. That adds `tests/test_audit.py` and `tests/test_shell_hooks.py`, one check
  each, to the five files the human named. (the human, by approving this spec)

Nothing personal or secret is involved: both pages are public in the repository, and the text is the same.

## Architecture
- **The page.** Two Markdown files link to each other; nothing generates either. New entries go to `docs/known-gaps.md`, with a
  row in the table of `docs/architecture.md`; R-6's test holds the two together.
- **The tests.** `architecture()` puts the pages back together, so tests that cut the page at `## Known gaps` or at
  `- **Left open by NNNN**` work as they are. In `tests/test_cli.py` and `tests/test_docs.py` the change goes into the methods that
  read the page (`Docs.text`, `Docs0052.arch`, `Docs0053.text` and one direct read), not into each test.
- **Alternatives.** Each test reading the page it needs: more edits, and the next move breaks them again. Pinning the block's hash in
  a test: every later intent that adds a gap would have to change it; comparing once with `9d4fc1d` proves AC-1. Two
  files without tests to hold them together: a gap could then lose its row unseen.
- **ADR.** None: a later commit can undo it.

## Rollout & rollback
- **Rollout.** One pull request from `chore/split-known-gaps`. Nothing ships in the engine, the plugin or the package.
- **Order.** Pages and tests go into one commit, `chore(docs): split detailed known gaps out of architecture.md`, so that no commit
  has failing tests.
- **Rollback.** `git revert -m 1 <merge commit>`.

## Open questions
None.
