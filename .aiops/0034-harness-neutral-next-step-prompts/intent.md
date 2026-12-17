---
id: 0034
title: Harness-neutral next-step prompts
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request following intents 0031 → 0032 → 0033
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T18:41:09Z
approved-via: cli
approved-sha256: 9830a3f7dd0d0a0634fd2fb44c848fe5d6b1e92cbf94ebad1386ae0ea99b91b8
---

# Intent: Harness-neutral next-step prompts

## Problem

After 0031 → 0032 → 0033, shared workflow hints still direct users to Claude Code plugin commands. For example, `sdlc status` can suggest `/zouj-ai-sdlc:implement 0001` and review output can suggest `/zouj-ai-sdlc:pr 0001`. Users of `codex`, `gemini`, and `opencode` cannot run these slash commands.

## Desired outcome

- `sdlc status` and `sdlc next` show the next action with the relevant intent ID.
- Review output and templates distinguish drafting a review artifact (`sdlc draft <id> review`) from asking an agent to review changes or open a pull request.
- Shared state-transition helpers provide consistent guidance across harnesses. For example, an implementation hint reads “Implement the approved plan for intent 0001.”

## Users & systems affected

- Users: Developers and agents following the lifecycle in Claude Code, Codex, Gemini, and OpenCode.
- Systems: CLI status and review output, review templates, and shared state-transition helpers.

## Constraints

Keep `/zouj-ai-sdlc:*` guidance confined to Claude-specific plugin documentation and adapters.

## Success criteria

- No harness-neutral CLI output or rendered review template contains a `/zouj-ai-sdlc:*` hint.
- Every shared next-step hint uses an existing canonical `sdlc` command or describes an agent-driven step in plain, harness-neutral language.
- The 21-command CLI surface from 0032 remains unchanged.
- `make check` and `bin/sdlc validate --all --ci --base main` both pass with zero errors.

## Out of scope

- Changes to `core/`, `guards/`, or the 911-decision corpus.
- Changes to the `HarnessAdapter` contract (0031) or packaging layout (0032).
- Changes to managed-region markers in `AGENTS.md` or `GEMINI.md` (0033).

## Open questions

- [x] Decision (2026-12-17): Do NOT add standalone `implement`, `pr`, or `review` CLI commands in 0034. Map every next-step hint either to an existing canonical `sdlc <command>` (e.g. `sdlc approve <id> <gate>`, `sdlc draft <id> review`, `sdlc validate`) or to plain harness-neutral workflow wording for agent-driven steps (e.g. implement, review, PR creation). Keep the 21-command CLI surface from 0032 unchanged.
