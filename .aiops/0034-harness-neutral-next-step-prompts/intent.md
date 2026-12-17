---
id: 0034
title: Harness-neutral next-step prompts
status: Draft
owner: zoujagger
initiator: zoujagger
source: User request following intents 0031 → 0032 → 0033
created: 2026-12-17
---

# Intent: Harness-neutral next-step prompts

## Problem

After 0031 → 0032 → 0033, shared workflow hints still direct users to Claude Code plugin commands. For example, `sdlc status` can suggest `/zouj-ai-sdlc:implement 0001` and review output can suggest `/zouj-ai-sdlc:pr 0001`. Users of `codex`, `gemini`, and `opencode` cannot run these slash commands.

## Desired outcome

- `sdlc status` and `sdlc next` show the next action using canonical `sdlc <command>` wording and the relevant intent ID.
- Review output and templates use the same wording for review and pull request steps.
- Shared state-transition helpers provide consistent guidance across harnesses. Target examples include `sdlc implement <id>`, `sdlc pr <id>`, and `sdlc review <id>`.

## Users & systems affected

- Users: Developers and agents following the lifecycle in Claude Code, Codex, Gemini, and OpenCode.
- Systems: CLI status and review output, review templates, and shared state-transition helpers.

## Constraints

Keep `/zouj-ai-sdlc:*` guidance confined to Claude-specific plugin documentation and adapters.

## Success criteria

- No harness-neutral CLI output or rendered review template contains a `/zouj-ai-sdlc:*` hint.
- Every shared next-step hint uses canonical `sdlc <command>` wording.
- `make check` and `bin/sdlc validate --all --ci --base main` both pass with zero errors.

## Out of scope

- Changes to `core/`, `guards/`, or the 911-decision corpus.
- Changes to the `HarnessAdapter` contract (0031) or packaging layout (0032).
- Changes to managed-region markers in `AGENTS.md` or `GEMINI.md` (0033).

## Open questions

- [ ] The current CLI help lists `sdlc draft <id> review` but omits standalone `implement`, `pr`, and `review` commands. Should 0034 add those commands or map the examples to existing workflow steps? (Product owner)
