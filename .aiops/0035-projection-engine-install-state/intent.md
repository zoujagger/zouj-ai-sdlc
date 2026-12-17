---
id: 0035
title: Non-destructive projection engine and install-state ledger
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request following intents 0031 → 0034 (multi-harness roadmap 0035–0040)
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T21:08:04Z
approved-via: cli
approved-sha256: 3cb93858c14cb421058cd8a4d4538812204716351228e3ba8deea401ac42eecd
---

# Intent: Non-destructive projection engine and install-state ledger

## Problem
The roadmap (0036–0040) needs the engine to place files in harness-owned locations: skill directories, JSON settings,
TOML config and Markdown guidance. Users often already have these files and edit them by hand. Today the engine can
safely manage only two things:

- **Whole scaffold files.** `init`, `upgrade`, `repair` and `uninstall` handle them through `.aiops/install-state.json`.
- **One v1 Markdown region.** `bind` and `unbind` handle it in `AGENTS.md`/`GEMINI.md` (0033).

That region isn't recorded anywhere. So `upgrade` and `repair` don't know it exists, and the engine has no way to tell
its own region from text a user copied. The engine also has no stdlib-safe way to:

- add a key to a user's JSON file, or remove one;
- add a table to a TOML file, or remove one;
- own a symlink;
- refuse to take over a file it never wrote.

If 0036–0040 shipped without these, each harness adapter would invent its own merging. That risks overwriting user
configuration on existing projects and leaving files behind on unbind.

## Desired outcome
- **One install-state ledger.** `.aiops/install-state.json` records every managed projection with its kind, path,
  owned names and content hash. The kinds are: a v1 Markdown region, JSON keys, whole TOML tables, a symlink and a
  whole file. A repo with an older install-state keeps working.
- **Non-destructive merges** on greenfield and existing projects:
  - Markdown regions reuse 0033's parser in `bindings.py` (the same `<!-- zouj-ai-sdlc:begin v1 -->` markers,
    byte-exact CRLF).
  - JSON is merged with the stdlib, touching only the owned keys.
  - TOML is changed only by inserting, replacing or removing whole `sdlc-*` tables by line, without re-serialising
    user tables, on Python ≥ 3.9.
  - Symlinks are created and removed only when recorded.

  User content outside the owned names stays byte-identical.
- **Ownership is enforced.** The engine refuses to overwrite or delete a file, key, table or symlink that
  install-state doesn't record. Every name it creates in a shared namespace (JSON key, TOML table, symlink, file in a
  shared directory) starts with `sdlc-`. An ambiguous or malformed target is refused before any write.
- **The lifecycle commands act on the ledger.**
  - `sdlc upgrade` refreshes what the ledger records.
  - `sdlc repair` restores what is missing, never what was modified.
  - `sdlc unbind` removes exactly what the ledger records for that harness and leaves the file as it was before bind,
    byte for byte.
  - A well-formed v1 region already bound by 0033 but not recorded is adopted into the ledger by its markers. A
    malformed region is still refused.
- **Compatibility holds.** The 23-command CLI surface is unchanged. `make check` (the 911-decision corpus included)
  and `bin/sdlc validate --all --ci --base main` pass with zero errors.

## Users & systems affected
- Users: developers adopting zouj-ai-sdlc in new or existing repos under Claude Code, Codex, Gemini CLI or OpenCode;
  maintainers of the upcoming harness adapters (0036–0040).
- Systems:
  - code: `lib/sdlc_engine/bindings.py`, `lib/sdlc_engine/lifecycle.py` and their `lib/sdlc_engine/resources/`
    mirrors;
  - commands: `bind`, `unbind`, `upgrade`, `repair`, `list-installed`;
  - files: `.aiops/install-state.json`, plus the guidance targets `AGENTS.md` and `GEMINI.md`.

## Constraints
- Stdlib only, Python ≥ 3.9. No tomllib dependency, and no TOML or JSON re-serialisation of content the user owns.
- Strict compatibility with 0033: the v1 markers and their parser are extended, never replaced. CRLF and LF files are
  preserved byte for byte.
- Fail closed. Every target is validated in full before the first write. Writes are atomic. No write goes through a
  symlink the ledger doesn't own, or to a target outside the repository root.
- `sdlc init` and `setup` still never overwrite an existing file (CLAUDE.md rule 5).
- Engine-first, test-first (CLAUDE.md rule 2). Every refusal states its reason and the procedure.
- Install-state stays protected and human-owned (`protected-paths`, CODEOWNERS): only the engine's ledger-writing
  commands write it, atomically, and direct agent edits stay blocked. Nothing recorded there may lift a gate or a
  guard (threat-model row "The agent edits install-state").
- Install-state gets a schema version bump. The migration is idempotent and additive: older files are read as they
  are, and the new schema is written only when a ledger-writing command writes.

## Out of scope
- Changes to `core/`, `guards/` or `tests/fixtures/guard-corpus.json` (the 911-decision corpus).
- Changes to the 0031 `HarnessAdapter` contract, the 0032 packaging layout, or 0033's marker format.
- Claude-specific plugin commands, docs and hooks (`/zouj-ai-sdlc:*`).
- Concrete harness projection targets (skills, subagents, `settings.json`, `config.toml`): next intents, 0036–0040.
  0035 ships the engine, exercised by tests and by today's `AGENTS.md`/`GEMINI.md` bindings.
- New CLI commands, and raising the Python floor above 3.9.
- Any change to `sdlc uninstall`: it keeps removing only unmodified scaffold files and doesn't act on ledger
  projections.

## Open questions
- [x] Decision (2026-12-17, zoujagger): the deterministic CLI engine itself (`sdlc bind`, `unbind`, `upgrade`,
  `repair`) may atomically update `.aiops/install-state.json`, even when the agent runs it. Direct agent edits of the
  file (Edit/Write and shell writes) stay protected and blocked.
- [x] Decision (2026-12-17, zoujagger): `sdlc uninstall` stays unchanged in 0035. Only `upgrade`, `repair` and
  `unbind` act on the new ledger entries.
- [x] Decision (2026-12-17, zoujagger): an explicit install-state schema version bump with an idempotent, additive
  migration. Older files are read as they are. The bumped schema is persisted only when a command writes the ledger
  (`bind`, `unbind`, `upgrade`, `repair`); a read never rewrites the file.
