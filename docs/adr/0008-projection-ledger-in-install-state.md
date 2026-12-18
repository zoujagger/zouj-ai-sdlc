# ADR 0008: Engine-managed projections recorded in install-state

- Status: Accepted
- Date: 2026-12-17
- Deciders: zoujagger (intent 0035 intent and spec gates)
- Revisits: 0033 spec R-3 ("no sidecar or other binding database")

## Context
0033 kept binding state only inside the v1 Markdown region of `AGENTS.md`/`GEMINI.md`. That works for Markdown,
which has room for markers and lets ownership be read from the file itself. The roadmap (0036–0040) also needs the
engine to manage content in places with no room for markers:

- keys in a JSON settings file (JSON has no comments);
- tables in a TOML config;
- symlinks into skill directories;
- whole files in shared directories.

`upgrade`, `repair` and `unbind` need to know what the engine owns there. Otherwise they either touch user content
or leave files behind.

## Decision
- **One ledger.** `.aiops/install-state.json` gains a `projections` object (schema 2). Each managed path is recorded
  with its kind (`md-region`, `json-keys`, `toml-tables`, `symlink`, `file`) and, per harness, its owned names and
  the hash of what the engine wrote.
- **The ledger grants nothing.** It only narrows what the engine may touch:
  - a name must also carry the `sdlc-` prefix (Markdown: the v1 markers);
  - content whose hash differs from the recorded one is kept, not removed;
  - paths stay inside the root, with no link followed.
- **Markdown keeps 0033's format.** The region's harness list remains the source of truth for its sections; the
  ledger adds ownership and hashes. A well-formed v1 region without a ledger entry is adopted by its markers.
- **Only the engine writes the ledger.** That means the engine's `bind`, `unbind`, `upgrade` and `repair`, also when
  the agent runs them. The agent's own Edit, Write and shell writes to install-state stay blocked (protected-paths,
  `GUARDED_RE`, CODEOWNERS).
- **No ledger without `.aiops/`.** Creating `.aiops/` would arm the gates, so without it only Markdown binding works.

## Consequences
- The ledger lives in one protected file instead of two, and older plugins still read `files` and ignore
  `projections`.
- A tampered ledger can at worst aim the engine at an `sdlc-` name whose content hash still matches. That is
  engine-written content, not user data.
- JSON and TOML are spliced, not re-serialised: more code than `json.dumps`, but user formatting survives byte for
  byte.
