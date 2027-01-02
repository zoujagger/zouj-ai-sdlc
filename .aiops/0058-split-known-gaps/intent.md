---
id: 0058
title: Move the detailed known-gap notes to their own page
status: Approved
owner: zoujagger
initiator: zoujagger
source: "the human's request of 2027-01-02, and G-LOCK-01 refusing the test change it needs"
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T10:39:18Z
approved-via: prompt
approved-sha256: caf0c6ab28c53354af4ed2caca85b1011da0052e5802426de12f1913e127cea3
---

# Intent: Move the detailed known-gap notes to their own page

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
`docs/architecture.md` is 174,835 bytes, and `CLAUDE.md` loads it into every Claude Code session of this repo. Nearly half of it
(81,850 bytes) is one collapsed block, "Detailed gap notes (by intent)", which few readers and few sessions need. The human asked
on 2027-01-02 for the block to move to a page of its own, and for the page to end well under 150,000 bytes.

The documentation part is written and uncommitted on `chore/split-known-gaps`. It can't be committed as it is: 16 tests in five
files look for those notes in `docs/architecture.md` and fail (7 in `test_docs.py`, 6 in `test_cli.py`, and one each in
`test_codex_round2.py`, `test_codex_round3.py` and `test_codex_round4.py`). Changing tests needs an intent (G-LOCK-01).

## Desired outcome
- A reader finds every detailed gap note in `docs/known-gaps.md`, word for word as it was.
- `docs/architecture.md` keeps the "At a glance" table, links to the new page, and is well under 150,000 bytes.
- Every link that led to the notes leads to the new page.
- The tests still check the same notes for the same things, wherever they stand, and `make check` passes.

## Users & systems affected
- Users: people reading the documentation, and agents in this repo, whose sessions load `docs/architecture.md`.
- Systems: this repo's documentation and tests. Nothing that ships in the engine, the plugin or the package.

## Constraints
- The moved block stays byte for byte the same: no entry deleted, summarized or reworded.
- No test loses a check: only where the text is read from changes, through one helper in `tests/helpers.py`.
- The work stays on `chore/split-known-gaps`. `lib/zouj_ai_sdlc.egg-info/` stays out of the commits.
- The documentation commit is named `chore(docs): split detailed known gaps out of architecture.md`.

## Out of scope
- Shortening or correcting any gap note, the two wording notes left by 0057's review included.
- Splitting other parts of `docs/architecture.md`, such as the threat model.
- Plain-text mentions of `docs/architecture.md` in the changelog's history, the ADRs and code comments. The page still has each
  entry's summary row and a link to the notes.

## Open questions
None.
