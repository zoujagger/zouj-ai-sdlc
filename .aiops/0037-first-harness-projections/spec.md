---
id: 0037
title: First harness projections from canonical sources
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T14:29:13Z
approved-via: cli
approved-sha256: 6381ad4f0a3a6dfc80bff3a873b6394d5051725d74f72c5d552cf022231b8390
---

# Spec: First harness projections from canonical sources

## Summary
The intent asks for the SDLC's skills and agent contracts to reach a user's repository through the 0035 projection
engine, rendered from 0036's `canonical/` sources, without touching anything the user owns. This spec does four
things:

- **Ships `canonical/` in the package** as `lib/sdlc_engine/resources/canonical/`, the one allowed addition under
  `resources/`, pinned equal to the repository's `canonical/` by a parity test.
- **Projects copied files.** `sdlc bind <harness>` also writes:
  - for `claude`: `.claude/skills/sdlc-<id>/SKILL.md` for the 25 portable skills and `.claude/agents/sdlc-<id>.md`
    for the 12 agents;
  - for `codex` and `opencode`: `.agents/skills/sdlc-<id>/SKILL.md`, one byte-identical rendering that both
    harnesses co-own.

  Each file is rendered by a new harness mapping in `canonical/harnesses/` and recorded as a `file` projection in the
  ledger.
- **Proves reversibility end to end:** integration tests run the real `sdlc` CLI in temporary git repositories.
- **Closes 0036's three residual LOWs**, each test-first.

The intent's answers are decisions here:
- copied files, never symlinks;
- the guidance regions in `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` don't change;
- the prose terms (Stop hook, Plan mode, permission prompts, `claude plugin eval`) render as written; placeholders for
  them wait for 0038–0040;
- `resources/canonical/` is the single packaging addition;
- a harness with no agent concept gets no agent projection.

`gemini` keeps its guidance region (`GEMINI.md`) only in 0037; 0038 decides between `.agents/skills/` and
`.gemini/skills/`.

## Requirements
### Packaging
- **R-1 Packaged sources.**
  - `lib/sdlc_engine/resources/canonical/` holds a byte-identical copy of `canonical/`: `skills/`, `agents/` and
    `harnesses/`.
  - Nothing that exists under `lib/sdlc_engine/resources/` today changes. `pyproject.toml`'s package data and
    `MANIFEST.in` include the new directory if their current globs don't already.
  - A parity test fails when the copy differs from `canonical/` or holds a file `canonical/` doesn't.
  - `make canonical` refreshes the copy, and `scripts/canonical.py --check` reports any drift in it.
- **R-2 One loader.** The engine reads the canonical sources and mappings through `asset_resources` (the plugin root
  first, then the package), as it reads every other asset. `canonical.py` keeps its validation and rendering.
  `projections.desired()` renders through the mapping, at run time; the generated `skills/` and `agents/` stay a
  development-time step.

### Harness mappings for projections
- **R-3 Two new mappings.** Each declares which harnesses bind it and where its files go:
  - `canonical/harnesses/claude-project.json` (bound by `claude`):
    - skill path `.claude/skills/sdlc-{id}/SKILL.md`, agent path `.claude/agents/sdlc-{id}.md`;
    - front matter `name: sdlc-{id}` (so the name matches its folder or file), `description`, `argument-hint` and the
      invocation lines, as `claude-code.json` writes them, and `tools` and `model` for an agent;
    - placeholders as in `claude-code.json`, except two: `{{sdlc:command:x}}` renders `/sdlc-x` (the projected
      skill's command), and `{{sdlc:plugin-root}}` follows R-5.
  - `canonical/harnesses/agents.json` (bound by `codex` and `opencode`):
    - skill path `.agents/skills/sdlc-{id}/SKILL.md`;
    - front matter `name: sdlc-{id}` and `description` only (the Agent Skills fields; no argument hint, invocation or
      tools);
    - harness-neutral placeholder text, so both owners want the same bytes:
      - `{{sdlc:command:x}}` → "the `sdlc-x` skill";
      - `{{sdlc:args}}` → "the request the skill was given";
      - `{{sdlc:guidance-file}}` → `AGENTS.md`;
      - the other placeholders get neutral wording, fixed in the mapping.
    - no agent section: these harnesses have no agent concept in 0037, so no agent is projected.
- **R-4 The plugin's mapping is untouched.** `canonical/harnesses/claude-code.json` and the generated `skills/` and
  `agents/` stay byte-identical to `main`. `claude-code.json` names no harness to bind: it renders the plugin itself.
- **R-5 Files outside the plugin.** Four skills (`adr`, `review`, `retro`, `onboard`) and one agent
  (`release-manager`) reference `{{sdlc:plugin-root}}/…`. A projection has no plugin root.
  - **Templates.** In a projection mapping, `{{sdlc:plugin-root}}` renders the repo-relative directory of that
    mapping's shared assets: `.claude/sdlc-assets` for `claude-project`, `.agents/sdlc-assets` for `agents`.
  - **Bundled copies.** Each template a projected skill or agent references is projected beside it, as a `file`
    copied from the packaged resources: `templates/docs/adr.md`, `retro.md`, `release-notes.md`, and
    `templates/artifacts/pr.md`. It sits under the same relative path, for example
    `.agents/sdlc-assets/templates/docs/adr.md`.
  - **`onboard`'s `docs/examples/`.** This directory isn't packaged. The projection renders it as the public
    repository URL at the engine's release tag, `https://github.com/zoujagger/zouj-ai-sdlc/tree/v<version>/docs/examples/`
    (maintainer decision; `docs/examples/` isn't packaged).
  - Each asset is co-owned like any shared file.

### Bind, unbind, upgrade, repair, list-installed
- **R-6 What `desired(harness)` returns.**
  - Today's guidance md-region, unchanged.
  - One `file` projection per rendered skill, agent and asset of every mapping that names the harness, in a stable
    order.
  - For `gemini`, only the md-region (`GEMINI.md`), as today.
  - An unknown harness is refused as today.
- **R-7 Non-destructive.** Every 0035 rule holds for the new files:
  - unrecorded content at a target is refused with nothing written;
  - a modified file is kept, listed, and never overwritten;
  - a missing file is recreated by `repair`;
  - `upgrade` replaces a `current` file whose rendering changed;
  - `unbind` removes only files that are `current`;
  - each target's ledger entry is saved right after its write.

  Directories the engine created are removed once nothing recorded under them remains. Files and directories the user
  placed beside the projections (another `.claude/skills/<x>/`, `.agents/skills/<x>/`) are never read, changed or
  removed.
- **R-8 Co-ownership.** `codex` and `opencode` co-own each `.agents/` file:
  - binding the second harness records it as another owner of identical bytes;
  - unbinding one leaves the files for the other;
  - unbinding the last owner removes the files and the directories the engine created.

  If the two would ever want different bytes, the bind is refused (0035's rule). The integration tests prove this
  never happens with the shipped mappings.
- **R-9 The agent and human-owned paths.** `.claude/` is human-owned (`cli.HUMAN_OWNED_RE`). Run by the agent,
  `bind claude`, `unbind claude`, `upgrade` and `repair` keep 0035's write filter: they write nothing under `.claude/`
  and print the human's terminal command. `.agents/` isn't human-owned; in a read-only state (1–3) the lock decides
  as for any other path.
- **R-10a Plugin and projection together.** When the zouj-ai-sdlc plugin is also enabled for the repository
  (the plugin root resolves, as `sdlc where` reads it), `bind claude` binds as usual and warns that each skill then
  appears twice (`/zouj-ai-sdlc:<id>` and `/sdlc-<id>`). It never refuses for that reason (maintainer decision).
- **R-10 No new command.** The CLI keeps its 23 commands. Any new option needs a requirement here first, and none is
  planned. `bind`'s output names what it wrote, briefly: a count of files per directory, not 37 lines.

### Integration tests
- **R-11 End to end.** Tests run the real `bin/sdlc` (subprocess, `CLAUDECODE` unset) in temporary git repositories
  that hold `.aiops/` and user-owned files beside every target. User-owned files include:
  - an `AGENTS.md` with the user's text;
  - a `.claude/skills/mine/SKILL.md`;
  - an `.agents/skills/theirs/SKILL.md`;
  - a `.claude/settings.json`.

  They cover:
  - binding `claude`, `codex` and `opencode` in every order, then unbinding them in every order: the tree,
    `install-state.json` aside, is byte-identical to before the first bind, LF and CRLF user files alike;
  - a user edit to one projected file: kept by `upgrade`, `repair` and `unbind`, and reported `modified` by
    `list-installed`;
  - a deleted projected file: recreated by `repair`;
  - unrecorded content at a target: refused, with zero writes and zero saves.

### 0036 residual LOWs
- **R-12 Symlink strays.** `scripts/canonical.py --check` and `ClaudeTree` report any symlink under `skills/` or
  `agents/` (to a file or a directory) as a stray. `--write` never deletes it.
- **R-13 Wildcard commands.** A command pattern made only of `*` and spaces is refused for every scope but
  `implementer`, which uses `commands: any` instead. A pattern led by a shell or interpreter (`bash`, `sh`, `zsh`,
  `python`, `python3`, `node`, `perl`, `ruby`, `env`, `xargs`) is refused for every scope but `implementer`.
- **R-14 `": "` in a pattern.** A command pattern containing `": "` is refused for every scope.
- Non-functional:
  - **Performance.** `bind`, `upgrade` and `list-installed` render on demand. `desired()` for one harness stays under
    0.5 s on CI's runner, and hook cold start is unchanged (no hook imports `canonical` or `projections`).
  - **Reliability.** 0035's atomic per-target writes and ledger saves.
  - **Observability.** Messages name each refused path and its procedure (CLAUDE.md rule 2).

## Acceptance criteria
- **AC-1** `lib/sdlc_engine/resources/canonical/` equals `canonical/` byte for byte (parity test). Nothing that
  existed under `resources/` changes (`git diff --name-only main` there lists only `resources/canonical/` additions).
  An installed engine reads the sources through `asset_resources`. (R-1, R-2)
- **AC-2** `sdlc bind claude` writes the 25 `.claude/skills/sdlc-<id>/SKILL.md`, the 12 `.claude/agents/sdlc-<id>.md`
  and the referenced assets. `bind codex` and `bind opencode` write the 25 `.agents/skills/sdlc-<id>/SKILL.md` and
  their assets as one co-owned set. Each file equals its mapping's rendering, is recorded in the ledger and carries
  `sdlc-` in its path. No file outside these paths and the guidance regions changes. `gemini`'s projections are
  unchanged. `claude-code.json`, `skills/` and `agents/` stay byte-identical to `main`. With the plugin also enabled, `bind claude`
  warns that each skill appears twice and exits 0. (R-3 to R-6, R-8, R-10a)
- **AC-3** The integration tests of R-11 pass: every bind order × every unbind order restores the tree byte for byte,
  user-owned files are untouched throughout, and modified, missing and unrecorded targets behave as R-7 says. Run by
  the agent, writes under `.claude/` are refused with the human's command. (R-7 to R-9, R-11)
- **AC-4** R-12, R-13 and R-14 each have a failing test first, then pass. The 37 generated plugin files still match.
  (R-12 to R-14)
- **AC-5** `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with
  zero errors. The CLI keeps 23 commands. `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and
  `defaults/protected-paths` are unchanged. Every changed Python file parses as 3.9. (R-10, constraints)

## Data model
- **`canonical/harnesses/<name>.json`** gains, for projection mappings:
  - `"bind": [<harness>, …]`;
  - `"assets"`: `{"root": ".agents/sdlc-assets", "files": [<packaged path>, …]}`;
  - `skill.path` and `agent.path` templates that put `sdlc-{id}` in the path.

  `claude-code.json` has no `bind` and is unchanged.
- **Ledger** (install-state schema 2): unchanged.
  - Each projected file is a `file` entry whose owners are the binding harnesses, each owner record holding `sha256`
    and `version`.
  - The target facts (`created_dirs`) sit on the entry, as since 0036.
  - No schema version change.
- **`lib/sdlc_engine/resources/canonical/`**: a byte copy, no new format.

## API contracts
- **CLI:** no new command or option.
  - `sdlc bind <harness> [--dry-run]`, `unbind <harness>`, `upgrade [--dry-run|--yes]`, `repair [--yes]` and
    `list-installed` keep their syntax and exit codes: 0 on success, 1 on refusal (message plus `Procedure:`).
  - `bind`'s summary line now names the skill and agent files by count.
- **`projections.desired(harness) -> [Projection]`:** the same signature, more specs (R-6).
- **`canonical.render_projection(mapping, kind, src) -> bytes`** (name fixed in the plan): R-3's renderings. It raises
  `RenderError` as `generated()` does.
- **`scripts/canonical.py`:**
  - `--write` also refreshes `resources/canonical/`;
  - `--check` reports its drift and symlink strays (R-12).

## Security & data-leak flags
- [x] **The agent and human-owned files.** `.claude/` stays human-owned. An agent-run `bind claude` refuses and prints
  the human's command (R-9). No guard, protected path or hook changes.
- [x] **Tool widening through a projected agent.** Agent files under `.claude/agents/` carry the `tools` 0036's checks
  allow. R-13 and R-14 close the `["*"]`, interpreter-led and `": "` routes before any agent is projected. The render
  recheck (0036 N-3) runs for projections too.
- [x] **Overwriting user content.** 0035's rules: refuse unrecorded content, keep modified files, and remove only
  `current` recorded files. They are proven end to end (R-11).
- [x] **Path confinement.** Every target is repo-relative, carries `sdlc-`, and goes through `_confined` (no symlinked
  parent, no escape). Asset paths come from the mapping, never from user input.
- [x] **Supply chain.** A projected skill is guidance an agent reads; a malicious change to `canonical/` would steer
  every harness. `canonical/` stays under CODEOWNERS review and the read-only lock, as `skills/` is. The packaged copy
  is pinned by the parity test.
- [ ] Data leak: none. No secret, environment value or user data is read or rendered; the release URL (R-5) is
  public.

## Architecture
```mermaid
flowchart LR
  C[canonical/ or resources/canonical/] --> R[canonical.render_projection]
  M[harnesses/*.json with bind] --> R
  R --> D[projections.desired]
  D --> E[0035 engine: plan, apply, remove]
  E --> F[.claude/ and .agents/ files]
  E --> L[install-state ledger]
```
- The adapter stays thin, and adding a harness means adding a mapping. `desired()` reads every mapping that names the
  harness. `canonical.py` renders; `projections.py` stays the only writer.
- Claude Code's plugin path (`skills/`, `agents/`) is a separate output of the same sources and doesn't change.

## Rollout & rollback
- **Rollout.** A minor release (0.7.0).
  - Nothing changes for a repository until a human runs `sdlc bind <harness>` or `upgrade`/`repair` on a harness
    already bound.
  - Users who bound `claude`, `codex` or `opencode` in 0.6.x get the new files from `upgrade`, listed first by
    `upgrade --dry-run`.
- **Rollback.**
  - `sdlc unbind <harness>` removes every projected file and leaves the repository as before.
  - Reverting the release leaves recorded files that the older engine's `unbind` still removes, since the ledger
    format is unchanged.
- **Risk.** A Claude Code user with the plugin enabled who also binds `claude` sees each skill twice:
  `/zouj-ai-sdlc:intent` and `/sdlc-intent`. `bind claude` warns and doesn't refuse (R-10a); the README says so too.

## Open questions
Answered by the maintainer (zoujagger) on 2026-12-18, before approval:
- [x] `gemini`: guidance-only (`GEMINI.md`) in 0037; 0038 decides between `.agents/skills/` and `.gemini/skills/`.
- [x] `onboard`'s examples link: the public repository URL at the release tag; `docs/examples/` isn't packaged (R-5).
- [x] `bind claude` with the plugin also enabled: warn only, never refuse (R-10a).
