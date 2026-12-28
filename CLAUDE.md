# CLAUDE.md

This repo is **zouj-ai-sdlc**, a deterministic, local-first, fail-closed AI SDLC governance engine with native adapters
for Claude Code, Codex CLI and OpenCode, and a standalone CLI. Its Claude Code adapter ships as a Claude Code plugin
(this repo), and it dogfoods itself: changes go through
`.aiops/NNNN-slug/{intent,spec,plan,review}.md` (`bin/sdlc status`).
Docs: @docs/state-machine.md · @docs/architecture.md

## Layout
`lib/sdlc_engine/` (stdlib-only state engine) · `lib/sdlc_engine/resources/`, the one source of its assets:
`{defaults,schemas,canonical,hooks,bin,skills,templates}` and `.claude-plugin/plugin.json` · the root plugin tree
(`.claude-plugin/`, `hooks/`, `bin/`, `skills/`, `agents/`, `templates/`) is generated from it by `make plugin`; edit
`resources/` only (`marketplace.json`, `icon.png` excepted) · `tests/` · `evals/`

## Rules
1. Follow the 5 states for anything beyond docs and typos. Never write gate statuses or `approved-*` fields yourself.
   This repo runs the `solo` profile (the typed phrase and its approval commit); `team` adds a pull request review by
   a role member (ADR 0006). Never approve a pull request in the forge (G-GATE-08).
2. **Engine and guards are test-first**: add the failing case in `tests/` before changing `lib/` or `hooks/`. Every block
   message states the reason **and** the procedure.
3. Engine code is stdlib only (Python ≥ 3.9). SDLC gate hooks must stay dormant without `.aiops/` (`aiops_enabled`),
   with one exception: the prompt hook acts on the exact typed `/zouj-ai-sdlc:setup <profile>`, matched in
   `engine.sh` before python starts. The safety guards (secrets, environment dumps, force-push, deploys, the
   installed plugin) and the human-only text checks (G-GATE-06, G-ENV-02, G-GATE-07, hook-feeding forms included;
   ADR 0004; G-GATE-08) are always on. Hooks keep regexes in variables, never inline in `[[ =~ ]]`.
4. Skills call `sdlc …` (it's on PATH while the plugin is enabled). Reference plugin files as `${CLAUDE_PLUGIN_ROOT}/…`.
5. Consumer-facing files live in `templates/scaffold/`, and `sdlc init` must never overwrite an existing file.
6. When code diverges from `plan.md`, log it in the Deviation log in the same commit.

## Commands
`make check` (lint + compile + tests) · `make validate` (`claude plugin validate .`) · `make dev` (`claude --plugin-dir .`) ·
`make plugin` (regenerate the root plugin tree; `make check` fails on drift) · `make evals` · `bin/sdlc status`

## Lessons
- The repo's own guards match command *text*: put fixture content that mentions prod deploys, merges or lock paths in files
  written with the Write tool, not in heredocs on the command line.
