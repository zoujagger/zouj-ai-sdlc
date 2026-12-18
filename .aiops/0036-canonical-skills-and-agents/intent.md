---
id: 0036
title: Canonical, harness-neutral skills and agent role contracts
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0035 merged (PR #58); multi-harness roadmap 0035–0040; 0035 review round 3, follow-up LOW-5
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T09:37:13Z
approved-via: cli
approved-sha256: e8c33b1b71b83c22a424df13b5359858421b90d3b12ab77c4344a4ada7ecb4ea
---

# Intent: Canonical, harness-neutral skills and agent role contracts

## Problem
The plugin's 28 skills (`skills/<name>/SKILL.md`) and 12 agents (`agents/<name>.md`) are the workflows and roles the
whole SDLC relies on. Today they are written in Claude Code's own format, so they are the only copy and they can only
serve Claude Code. A scan of `main` at `41a8f32` finds:

- **Skill front matter:** Claude-only fields: `argument-hint` (21 skills), `disable-model-invocation` (7) and
  `user-invocable` (4).
- **Skill bodies:**
  - `$ARGUMENTS` (18 skills);
  - `/zouj-ai-sdlc:` slash commands (19);
  - `${CLAUDE_PLUGIN_ROOT}` paths (4);
  - Claude tool names such as `AskUserQuestion` or the Task/Agent tool (4).
- **Agents:** every one carries a Claude `tools:` list, with `Bash(git diff*)`-style patterns, and `model: inherit`.
  Its permission scope exists only in that syntax, and its inputs, outputs and the skills it uses are stated only in
  prose.

The adapters planned for 0037–0040 (Codex, Gemini CLI, OpenCode, and Claude Code itself) must project skills and
agents into each harness's native format through 0035's projection engine. Without a neutral source, each adapter would
have to parse Claude's syntax back out, or keep its own copy, and the copies would drift. Future orchestration has no
machine-readable role contract to schedule against: mission, inputs, outputs, permission scope, skills.

0035's round-3 review also left follow-up LOW-5 open for this intent. When two harnesses own keys or tables in one JSON
or TOML file the engine created, unbinding them in one order leaves an empty file and the directories it made behind.
The other order restores everything. `created_file` and `created_dirs` stay only with the first owner's record. It
can't be reached in 0.6.0, since `desired()` projects only Markdown regions, but the first shared JSON or TOML target
would reach it.

## Desired outcome
- **Shared projections restore in any order (0035 LOW-5, the entry step).** When several harnesses own content in one
  file the engine created, unbinding all of them, in any order, leaves the repository byte-identical to before the
  first bind: the file and the directories it created are gone, and a file that existed before keeps its bytes. It is
  proven by failing tests first, before any real shared target is projected.
- **One canonical source for skills.** Each portable skill has a neutral definition under
  `canonical/skills/<id>/SKILL.md`:
  - front matter: id, description, arguments, and how it may be invoked;
  - a body with no harness syntax (no `$ARGUMENTS`, slash commands, plugin-root variables or harness tool names; a
    neutral placeholder takes their place where the meaning is needed).

  Ids are unprefixed (`intent`, `plan`); a harness projection names them `sdlc-<id>`.
- **One canonical role contract per agent.** Each of the 12 agents has a contract under `canonical/agents/<id>.md`, its
  front matter validated by a new schema:
  - mission;
  - expected inputs and outputs;
  - a permission scope from a fixed, harness-neutral vocabulary (read-only reviewer, artifact writer, scoped
    implementer, …);
  - the skills it uses.

  Its body holds the instructions. Each harness adapter maps the scope to its own tool rules.
- **Claude Code's files come from the canonical source, unchanged in behavior.** Root `skills/` and `agents/` stay where
  the plugin loads them (0032's layout). They are generated from `canonical/` plus a Claude mapping: argument hints,
  invocation flags, tool lists, slash commands, `${CLAUDE_PLUGIN_ROOT}`. A test in `make check` fails when a generated
  file drifts from its source. The `/zouj-ai-sdlc:*` commands, the skills Claude loads and each agent's tools stay as
  they are today.
- **Compatibility holds.** `make check` (the 911-decision corpus included) and
  `bin/sdlc validate --all --ci --base main` pass with zero errors. Every 0035 guarantee is preserved: the ledger,
  `bind`/`unbind`/`upgrade`/`repair`/`list-installed`, the agent write filter in states 1–3, and per-target atomic
  ledger saves.

## Users & systems affected
- Users:
  - maintainers of zouj-ai-sdlc, who edit one source per skill or agent;
  - the authors of the 0037–0040 harness adapters;
  - developers using the plugin under Claude Code, who should see no change;
  - future orchestration, which needs role contracts.
- Systems:
  - new: `canonical/skills/`, `canonical/agents/`, and an agent-contract schema (and a skill schema) in `schemas/`;
  - generated from now on: root `skills/` and `agents/`;
  - `lib/sdlc_engine/projections.py` (LOW-5), and possibly `lifecycle.py`;
  - tests that read skill and agent text (`tests/test_cli.py` and others);
  - `lib/sdlc_engine/resources/` (it mirrors `skills/using-zouj-ai-sdlc` and `schemas/`);
  - `docs/architecture.md` and `CHANGELOG.md`.

## Constraints
- Stdlib only, Python ≥ 3.9, no new runtime dependency.
- Test-first (CLAUDE.md rule 2). LOW-5 is the first plan step: its failing tests, then the fix.
- The canonical sources carry no harness-specific syntax. A validator enforces this, and every refusal states its
  reason and the procedure.
- The `sdlc-` prefix applies to every name a projection creates in a shared namespace (`.agents/skills/sdlc-<id>`, and
  the like). Canonical ids carry no prefix, so the rule lives in one place: the projection.
- 0032's packaging layout, and Claude Code's plugin surface, keep working as they do today: the root `skills/` and
  `agents/` paths, the `/zouj-ai-sdlc:*` commands and the hooks. Packaged resources stay in lockstep with their
  sources.
- Engine-first: generation and validation are deterministic, and re-running them on unchanged sources changes nothing.

## Out of scope
- Projecting skills or agents into any harness directory (`.agents/skills/sdlc-*`, Codex, Gemini CLI or OpenCode
  formats, settings or config files): the adapters, 0037–0040. `desired()` stays as 0035 left it.
- Rewriting what a skill or agent does. 0036 moves content and makes it neutral; workflow changes need their own
  intent.
- Claude-only mechanics as canonical skills: the typed `/zouj-ai-sdlc:setup` prompt (`setup`), the session-start body
  (`using-zouj-ai-sdlc`) and `configure` stay adapter-side, maintained as today.
- A runtime orchestrator that schedules agents: 0036 provides the contracts only.
- Changes to `core/`, `guards/`, `tests/fixtures/guard-corpus.json` or `defaults/protected-paths`; the 0031
  `HarnessAdapter` contract; and 0033's v1 markers and their CRLF handling.
- 0035's other round-3 follow-ups (LOW-1 to LOW-4), unless the spec pulls one in.

## Open questions
- [ ] Must the generated Claude files be byte-identical to today's, or may the spec list each accepted difference? Recommended: byte-identical for this intent, the strongest proof that behavior is unchanged. (zoujagger)
- [ ] Is generation a development-time step (a `make` target and script, with the drift test in `make check`), or a new `sdlc` command? Recommended: development-time, so the 23-command CLI surface stays as it is. (zoujagger)
- [ ] How are an agent's exact command allowances (`Bash(git diff*)`, `Bash(make check*)`) expressed neutrally? Recommended: a small vocabulary of command families in the contract (`git-read`, `make-check`, `sdlc-read`, `gh-read`, …), mapped per harness. Today's Claude lists must come out exactly. (zoujagger)
- [ ] Do the canonical sources ship in the installed package now (`lib/sdlc_engine/resources/canonical/`), so the 0037–0040 adapters can project them at a consumer's install, or only when the first adapter needs them? Recommended: from 0037. 0036 adds no runtime reader, which keeps 0032's packaged layout unchanged. (zoujagger)
- [ ] Which of the 28 skills are "portable"? Recommended: all but `setup`, `using-zouj-ai-sdlc` and `configure`. The spec confirms each of the rest, `init`, `onboard` and `help-me` included, against the leakage it holds. (zoujagger)
