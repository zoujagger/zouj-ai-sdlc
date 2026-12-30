---
id: 0055
title: Refuse the hidden forms of the human-only commands
status: Approved
owner: zoujagger
initiator: zoujagger
source: "0054 review.md, Security findings 1 to 3 and its follow-up on the hidden forms of approve; the human set the scope on 2026-12-30"
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T11:53:02Z
approved-via: prompt
approved-sha256: 6ac7ef5d746856a5024846adccb4be89361bbc305a5f37e41a39e221e41df11c
---

# Intent: Refuse the hidden forms of the human-only commands

<!-- State 1 BRAINSTORMING. No interview was held: the scope is the human's instruction of 2026-12-30 and the 0054
     review. Unknowns go in Open questions, never invented. approved-* fields are stamped by the human approval; agents
     never write them. Scope: 3 to 5 outcomes. -->

## Problem
The guards refuse the agent's `sdlc approve|close|unlock|hook|legacy-approvals`, but only in the spellings they read.
Under `solo`, a hidden spelling lets a Codex agent open its own gate: the CLI's own refusal of `approve`, `close` and
`unlock` needs a marker that Codex doesn't set (`approvals.py:23`), `sdlc hook` has no such check, and CI checks only
that the approval commit is well formed.

Evidence at `main` (37c9a3b), 2026-12-30: each text was given to the gate guard (`check_bash`), and none was executed.

- **Five forms of `approve` pass** while plain `sdlc approve 0001 plan` is refused. 0054 already refuses the same forms
  of `unbind codex`:
  - in backquotes: ``echo `sdlc approve 0001 plan` ``
  - in a here-string: `bash <<<'sdlc approve 0001 plan'`
  - in a variable: `c='sdlc approve 0001 plan'; $c`
  - after a redirect: `sdlc 2>/dev/null approve 0001 plan`
  - with `approve` split by a line continuation
- **Four spellings of `sdlc unbind codex` still pass** (0054 review, findings 1 and 3): an empty here-string with a line
  continuation before its quotes, with one inside them, or in nested quotes; and an array element as a redirect's
  descriptor (`sdlc {a[0]}>/dev/null unbind codex`).
- **A refusal can tell the human to run a file the agent wrote** (finding 2, from 0053). `engine_record.engine_command`
  names `<engine>/bin/sdlc` whenever that file exists beside the engine's directory. For an engine in a directory of its
  own (`pip install --target ~/x/lib`), `~/x/bin/` isn't protected; with a file planted there, the function printed its
  path. `bind`, `repair`, `upgrade` and the unreadable-record message print their command the same way.

## Desired outcome
- Under Claude Code, Codex and OpenCode alike, the five hidden forms are refused for `approve`, `close`, `unlock`,
  `hook` and `legacy-approvals`, as the plain command is.
- The four remaining spellings of `sdlc unbind codex` and `sdlc unbind opencode` are refused.
- A command the engine prints for the human never names a `bin/sdlc` the agent could have written, and still works when
  pasted, from a checkout and from an installed engine.
- Everything refused today stays refused, and everyday text that doesn't name `sdlc`, such as the commit message
  `[0055] close the gap`, passes as today.
- `sdlc why G-GATE-07` and the documentation say which forms are refused, which mentions are refused with them, and
  which routes stay open.

## Users & systems affected
- Users: developers whose agent runs shell commands under any of the three harnesses, above all Codex under `solo`;
  anyone who runs a command that a refusal prints.
- Systems: `lib/sdlc_engine/guards/human_only.py`, its tests, the G-GATE-07 rule text, `docs/architecture.md` ("Left
  open by 0054") and `CHANGELOG.md`.
- **One exception to "tightly scoped to `human_only.py`":** the printed command is built by one function in
  `lib/sdlc_engine/engine_record.py`, `engine_command`. Fixing it there also corrects what `bind`, `repair` and
  `upgrade` print. Nothing else in that file changes. The human agreed to this exception (2026-12-30).

## Constraints
- No existing refusal gets weaker, and 0054's decisions on `unbind` stay.
- The 911-decision guard corpus replays unchanged, or each stricter decision is logged in the plan.
- Reuse 0054's recogniser rather than add a second one. The check stays linear up to the 65,536-byte command cap.
- Test-first; the block message states the reason and the procedure; engine code stays stdlib-only.
- Short: it lands before F3, and its spec fits in 3 to 5 acceptance criteria.
- Risk, proposed for the spec: `high`. The change is small, but it is in the check that keeps the agent from approving
  its own gate, and a mistake there opens a gate or blocks ordinary commands in every repo.

## Out of scope
- F3 to F6, and the release.
- Scripts and interpreters that run the command, and an agent marker for Codex.
- `init`, `setup`, `upgrade`, `repair` and `uninstall` in the same hidden forms.
- The other gaps in "Left open by 0054": a name that arrives apart from the command, the whole command in one word, and
  `sdlc` under another name.

## Open questions
- [x] How far should the new reading go for these everyday words? **Only where `sdlc` appears in the command; today's
  rule stays for the rest** (the human, 2026-12-30).
  - **Why it matters:** 0054 also refuses `unbind codex` right after any word the guard can't read, wherever it stands
    in the text. `close`, `hook`, `approve` and `unlock` are everyday words, so the same rule would refuse
    `git commit -m '[0055] close the gap'` and `git commit -m "$x hook"` in every repo. Both pass today.
  - **Decided:** use the new reading only where `sdlc` itself is visible in the command. For a command word the
    guard can't read, keep today's rule, which already refuses `$x hook` and `[0055] close the gap` run as commands.
    All five forms above are covered.
  - **Cost:** a commit message, search or heredoc that names `sdlc close` in backquotes passes today and would be
    refused, as the same text without backquotes already is. The way round is to reword it or use the Edit/Write tool.
