---
id: 0054
title: Refuse the agent's own unbind of a guarded harness
status: Approved
owner: zoujagger
initiator: zoujagger
source: "0053 review.md, Security, the MEDIUM finding also on main; the human asked for it on 2026-12-30 as the next intent, before the next release"
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T08:16:29Z
approved-via: prompt
approved-sha256: 5a46204af2915980ffe654b51f3666c9aa445691ebbee22e2e4c543df9aaafa2
---

# Intent: Refuse the agent's own unbind of a guarded harness

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
`sdlc unbind codex` and `sdlc unbind opencode` remove the files that make a harness call the guards, so later sessions
in that repository run unguarded. That should be the human's act, but under Codex nothing keeps the agent from doing
it. Evidence at `main` (3ebbe52), from the 0053 review (Security, MEDIUM, "also on `main`"). It was found by reading
the code; nobody has run it end to end under a live Codex.

- **The only refusal depends on a marker Codex doesn't set.** `run_unbind` refuses the agent only when
  `approvals.running_under_agent()` finds `CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION` or `OPENCODE=1`
  (`lib/sdlc_engine/projections.py:2240`, `approvals.py:23`). A Codex agent can therefore unbind either harness.
- **The guards don't catch the command either.** Their lists of human-only and scaffold commands don't name `unbind`
  (`guards/human_only.py:21`, `guards/commands.py:540`). The same harm by other routes is refused: writing or deleting
  those files (`defaults/protected-paths`) and a real `sdlc uninstall` (G-GATE-07).
- **It is easy to miss afterwards.** Since 0053 the hook files are git-ignored, so `git status` doesn't show that they
  are gone, only the tracked side effects (such as guidance, install-state and `.gitignore`), and `sdlc doctor` no
  longer lists the harness.
- **The documentation says otherwise.** The threat-model row "The agent turns Codex's guards off (0039)" in
  `docs/architecture.md`, `README.md:225` and the 0039 entry in `CHANGELOG.md` say the agent's `unbind codex` is
  refused, which holds only under a marker.

## Desired outcome
- Under Claude Code, Codex and OpenCode alike, the agent's `sdlc unbind` of a harness whose binding carries guards is
  refused, and nothing is removed or changed.
- The refusal says why and gives the exact command for the human to run in their own terminal.
- The human's own `sdlc unbind` in their terminal works as before, for every harness.
- Reading the CLI's help or searching for the word `unbind` isn't refused, beyond the false positives the existing
  human-only commands already have.
- The documentation says which `unbind` calls are refused, under which harness, and which routes stay open.

## Users & systems affected
- Users: developers who use Codex CLI or OpenCode in a bound repository; anyone whose agent runs `sdlc` commands.
- Systems: `sdlc unbind`; the guards that check the agent's shell commands, under all three harnesses, and their rule
  text (`sdlc why`); `docs/architecture.md`, `README.md`, `CHANGELOG.md`.

## Constraints
- No existing refusal gets weaker: the marker check in `unbind`, the protected paths and the human-only checks stay.
- The guard corpus replays unchanged, or each stricter decision is logged in the plan.
- Test-first; the block message states the reason and the procedure; engine code stays stdlib-only.
- Lands before the next release.
- Risk, proposed for the spec: `medium`. The change is small and only adds a refusal, but it is in the guards, where a
  mistake blocks legitimate commands or leaves the gap open.

## Out of scope
- The other 0053 review follow-ups: `bin/sdlc` of an unpacked source tree, `sdlc doctor`'s tick for a committed
  launcher, the engines record's salvage, the G-ENV-06 forms, the git guard refactor.
- F3 (the version check), and an agent marker for Codex.
- Interpreter and script routes (`python -c`, a script the agent writes that runs `sdlc unbind`): the documented
  residual of static parsing.
- The release itself.

## Open questions
- [x] Refuse only `unbind codex` and `unbind opencode`, or every `unbind`? **Those two only** (the human, 2026-12-30).
  `claude` and `gemini` bindings carry guidance and skills (and agents for `claude`) but no hooks today; F5 will bind
  Claude Code's hooks and must then extend the refusal.
- [x] Does the refusal apply in every repository, with or without `.aiops/`? **Yes** (the human, 2026-12-30), as the
  other human-only commands do (ADR 0004): a session started in one repository can `cd` into a bound one.
