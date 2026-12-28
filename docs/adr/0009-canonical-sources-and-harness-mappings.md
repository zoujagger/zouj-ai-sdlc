# ADR 0009: Canonical skill and agent sources, rendered through harness mappings

- Status: Accepted
- Date: 2026-12-18
- Deciders: zoujagger (intent 0036 intent and spec gates)
- Builds on: ADR 0008 (the projection ledger), which 0037–0040 will use to place the rendered files
- Location amended by: [ADR 0010](0010-unified-distribution-model.md) (F1, intent 0051): the sources live in lib/sdlc_engine/resources/canonical/; the rules here are unchanged.

## Context
The plugin's skills (`skills/<name>/SKILL.md`) and agents (`agents/<name>.md`) are written in Claude Code's format,
and they are the only copy:

- front-matter fields such as `argument-hint`, `disable-model-invocation` and `user-invocable`;
- `$ARGUMENTS`, `/zouj-ai-sdlc:` commands and `${CLAUDE_PLUGIN_ROOT}` in their bodies;
- `tools:` lists with `Bash(git diff*)` patterns.

The adapters planned for 0037–0040 must project the same workflows and roles into Codex, Gemini CLI and OpenCode. If
each adapter parsed Claude's syntax back out, or kept its own copy, the copies would drift.

The Claude Code plugin loads `skills/` and `agents/` from the plugin root. 0032's packaging layout and the
`/zouj-ai-sdlc:*` commands are protected, so the neutral source can't simply replace those directories.

## Decision
- **A neutral source.**
  - `canonical/skills/<id>/SKILL.md` holds each portable skill. Its front matter is only `id`, `description`,
    `arguments` and `invocation`.
  - `canonical/agents/<id>.md` holds each agent's role contract, validated by `schemas/agent.json`: mission, inputs,
    outputs, a permission `scope` from a fixed vocabulary, ordered `capabilities`, command-line glob `commands` (or
    `any`), and the `skills` it uses. Its body holds the instructions.
  - Ids are unprefixed. A projection names them `sdlc-<id>`, so the prefix rule stays in one place: 0035's projection
    engine.
- **Placeholders mark where harnesses differ.** Where a harness needs its own text, a source uses a placeholder from a
  fixed vocabulary (`{{sdlc:args}}`, `{{sdlc:command:<id>}}`, `{{sdlc:plugin-root}}`, …). An unknown or malformed
  placeholder is refused. Other text, GitHub's `${{ … }}` included, is copied as it is.
- **Harness syntax lives only in a mapping.** `canonical/harnesses/<harness>.json` renders the placeholders, the front
  matter and the tools for one harness. 0036 adds `claude-code.json`. The validator forbids harness tokens everywhere
  else in `canonical/`.
- **Claude's files are generated, and stay byte-identical.** Root `skills/` and `agents/` are rendered from
  `canonical/` with the Claude mapping. `make check` fails when a generated file differs from its rendering, or when a
  stray file appears. `setup`, `using-zouj-ai-sdlc` and `configure` describe Claude-only mechanics, so they stay
  hand-maintained in `skills/`.
- **Generation is a development step.** `scripts/canonical.py` and `make canonical` run it, through
  `lib/sdlc_engine/canonical.py`. No `sdlc` command is added and no hook imports the module. `canonical/` isn't
  packaged until an adapter needs it at runtime (0037).
- **One record per shared target (0035 LOW-5).** A projection's `created_file` and `created_dirs` describe the target,
  so they sit on its ledger entry, not on the owner that happened to create it. The target is removed exactly once,
  when its last owner goes.

## Consequences
- **Easier:**
  - one edit per skill or agent, in `canonical/`, then `make canonical` (`CONTRIBUTING.md`);
  - adapters render instead of parsing;
  - role contracts are machine-readable for future orchestration.
- **Harder:**
  - a hand edit to `skills/` or `agents/` fails `make check` until it is moved into `canonical/`;
  - a new harness difference needs a placeholder (an engine change), not a free-text edit.
- **Risk:** a rendering bug could widen an agent's tools. Byte-identical generation and the scope consistency rules
  (only `implementer` gets `commands: any`; `read-only` never writes) catch it in `make check`.
- **Unchanged:**
  - Claude Code users: the generated files equal the previous ones byte for byte;
  - the CLI surface;
  - the hooks and their cold start;
  - `lib/sdlc_engine/resources/`.
