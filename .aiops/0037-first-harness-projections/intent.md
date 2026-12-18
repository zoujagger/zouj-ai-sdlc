---
id: 0037
title: First harness projections from canonical sources
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0036 merged (PR #59, 4b16de8); multi-harness roadmap 0035–0040; 0036 review round 3, open LOWs
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T14:13:50Z
approved-via: cli
approved-sha256: 2eee84cd396b08d0e95ae5caad44221ce4874f1358018ea4aa94841dd9a1e19a
---

# Intent: First harness projections from canonical sources

## Problem
0035 built the projection engine: install-state schema 2, its `projections` ledger, and the md-region, json-keys,
toml-tables, symlink and file kinds behind `bind`, `unbind`, `upgrade`, `repair` and `list-installed`. 0036 made
`canonical/` the single source of the SDLC's 25 portable skills and 12 agent role contracts, rendered through a
harness mapping (`canonical/harnesses/claude-code.json`). Neither reaches a user's repository yet.

- **Projections cover guidance only.** `projections.desired(harness)` returns one md-region spec per harness: the
  guidance section in `AGENTS.md` (claude, codex, opencode) or `GEMINI.md` (gemini), from
  `defaults/harness-profiles.json`. No skill or agent is projected, so a harness other than Claude Code (which loads the
  plugin directly) gets no SDLC skills.
- **`canonical/` isn't packaged.** The installed engine reads its assets from `lib/sdlc_engine/resources/`, which holds
  `bin`, `defaults`, `hooks`, `schemas`, `skills` (only `using-zouj-ai-sdlc`) and `templates`. An install from the
  package has no canonical source to project from, and only one harness mapping exists (Claude Code's, which renders
  the plugin's own `skills/` and `agents/`).
- **The shared-target guarantees are proven only in unit tests.** 0036 made several owners of one JSON or TOML file
  restore byte for byte in any order (`SharedTargets`, `SharedTargetsRound2`, `SharedTargetsRound3`). No test runs
  `sdlc bind`/`unbind` for several harnesses in a real temporary git repository with user-owned files beside the
  projections.
- **0036 left three LOW findings** (its `review.md`, round 3):
  - a symlinked skill folder under `skills/` isn't reported as a stray by `scripts/canonical.py --check`;
  - a non-implementer contract can carry `commands: ["*"]` (or `["bash *"]`), which renders `Bash(*)`, in effect the
    `commands: any` reserved for `implementer`;
  - `": "` is accepted inside a command pattern.

## Desired outcome
- **The canonical sources ship with the engine.** An installed `sdlc` (package or plugin) can read `canonical/` and its
  harness mappings, and a test proves the packaged copy equals the repository's.
- **`bind <harness>` projects the SDLC's skills and agent contracts, non-destructively.** For a harness whose native
  location is chosen in the spec, each portable skill (and, where the harness has an equivalent, each agent contract)
  is written under an `sdlc-<id>` name through the 0035 engine, recorded in the ledger. `unbind`, `upgrade`, `repair`
  and `list-installed` act on it as on today's guidance regions. A file, key, table or region the user owns is never
  changed; unrecorded content at a target is refused, and modified content is kept.
- **Reversible and coexisting, proven end to end.** Integration tests in real temporary git repositories bind two or
  more harnesses that share targets (for example `AGENTS.md`, or one skills directory), unbind them in every order,
  and find the repository byte-identical to before the first bind, with user-owned files beside the projections left
  untouched throughout.
- **0036's residual LOWs are closed.** A symlink under `skills/` is reported as a stray; an all-wildcard command
  pattern is refused for every scope but `implementer`; `": "` is refused in a command pattern. Each is closed with a
  failing test first.

## Users & systems affected
- Users:
  - developers who use the SDLC from Codex, Gemini CLI, OpenCode or Claude Code through `sdlc bind`;
  - maintainers of zouj-ai-sdlc, who add a harness by adding a mapping, not code paths;
  - the 0038–0040 intents, which build on these projections.
- Systems:
  - `lib/sdlc_engine/projections.py` (`desired()`, the kinds it uses), `canonical.py` (rendering for a projection);
  - `canonical/harnesses/` (one mapping per projected harness);
  - packaging: `pyproject.toml`, `MANIFEST.in`, `lib/sdlc_engine/resources/` (a new `canonical/` copy);
  - `scripts/canonical.py`, `schemas/agent.json` (the LOW fixes);
  - `cli.py` only where `bind` and its siblings need it; tests and docs.

## Constraints
- Python ≥ 3.9, standard library only, no new runtime dependency.
- No change to `lib/sdlc_engine/core/`, `guards/`, `adapters/`, `hooks/`, `tests/fixtures/guard-corpus.json` or
  `defaults/protected-paths`. Under `lib/sdlc_engine/resources/`, nothing that exists today changes; the packaged
  `canonical/` copy is the only addition there (see Open questions).
- A disciplined CLI surface: no new command (still 23). A new option only if the spec shows `bind` can't express a
  choice without it.
- Every 0035 guarantee holds: the `sdlc-` prefix on every managed name, the ledger checks and tamper refusals, the
  agent write filter in states 1–3, per-target atomic ledger saves, and `unbind` giving a file back byte for byte.
  0036's guarantees hold too: Claude Code's generated `skills/` and `agents/` stay byte-identical, and the `/zouj-ai-sdlc:*`
  commands are unchanged.
- `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with zero errors.
- Engine changes are test-first (CLAUDE.md rule 2).

## Out of scope
- Projections for every harness at once: the spec picks the first ones (Open questions); the rest follow in 0038–0040.
- Changing the governance core, the guards, the hooks, the adapters, or how Claude Code loads the plugin.
- Rewording canonical prose for other harnesses beyond what a placeholder decision requires (Open questions).
- Orchestration or scheduling against the role contracts.
- New harness enforcement capabilities; a projected skill is guidance, never a guard.

## Open questions
Answered by the maintainer (zoujagger) on 2026-12-18, before approval:
- [x] Which harnesses and target paths come first? **`.agents/skills/sdlc-<id>/` and `.claude/skills/` plus
      `.claude/agents/`, as copied files (not symlinks)**, for portability and clean byte-for-byte ledger tracking.
- [x] Do the `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` guidance regions change? **No, not in 0037.**
- [x] Do canonical prose terms ("Stop hook", "Plan mode", permission prompts, `claude plugin eval`) need placeholders
      now? **No: deferred to 0038–0040.**
- [x] Packaging: **approved exception.** `lib/sdlc_engine/resources/canonical/` is the single allowed addition under
      `resources/`; no existing file there changes, and a parity test proves it equals the repository's `canonical/`.
- [x] Agent contracts for a harness with no agent concept? **Project nothing for agents there.**
