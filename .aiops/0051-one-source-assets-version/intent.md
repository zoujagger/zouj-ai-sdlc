---
id: 0051
title: One source for the engine's assets and version
status: Approved
owner: zoujagger
initiator: zoujagger
source: "ADR 0010 (docs/adr/0010-unified-distribution-model.md, Proposed), follow-up F1 (gaps 2, 3, 5); the human's brief and interview answers (2026-12-27)"
created: 2026-12-27
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-27T14:02:46Z
approved-via: prompt
approved-sha256: fb0f8c1708262c393925c676d2621f33b569c13946fa9d6bfa50fe6c48bf546c
---

# Intent: One source for the engine's assets and version

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
ADR 0010 decides that the engine has one source and one version ("One build, one source, one version"), and names
three gaps between that target and v0.7.4 that F1 closes. Evidence, as the ADR cites it:

- **Gap 2: two hand-kept asset copies.** The package carries `lib/sdlc_engine/resources/` (`bin/`, `canonical/`,
  `defaults/`, `hooks/`, `schemas/`, `skills/`, `templates/`, `.claude-plugin/plugin.json`), and the repository root
  carries the plugin's own copy of the same files. `tests/test_packaging.py` keeps them byte-equal, and
  `make canonical` (`Makefile:32-33`) writes the package's `canonical/`. Today `hooks/` and `bin/` are hand-kept at
  the root with a byte copy in `resources/`; `skills/` and `agents/` are generated from `canonical/`. A maintainer
  edits a file in one place and a test tells them to copy it to the other.
- **Gap 3: two resource lookups.** `lib/sdlc_engine/machine.py:26-28` sets `PLUGIN_ROOT` from `CLAUDE_PLUGIN_ROOT`,
  else the source checkout when `defaults/` exists there, else the package's `resources/`; the schemas (`:30`) and
  pattern lists (`:100`) are read through it. `asset_resources.py:11-24` reads from `plugin_root` first, then
  `importlib.resources` (its docstring calls the plugin root "legacy", `:4`). `adapters/claude_code.py:32-34` keeps
  its own copy of the rule (`:141`, `:179`). Five more modules take part: `secret_scan.py:27-29`, `stacks.py:28` and
  `audit.py:176` each test for `defaults/` themselves, and `rules.py:11-12` and `lifecycle.py:138`, `:499` read
  through `PLUGIN_ROOT`. Which copy of an asset the engine reads depends on how it was started.
- **Gap 5: the version in three files.** `pyproject.toml` and the two `plugin.json` copies (`scripts/release.py:21`),
  checked to agree by `check_version` (`:70`). `sdlc --version` reads `plugin.json` through the plugin-root lookup
  (`cli.py:544-545`, `plugin_version()`; `asset_resources.py:16-19`), so the root copy wins wherever one exists.
- **Root copies that only tooling reads.** At run time only the engine reads `defaults/` and `schemas/`, yet both
  exist at the root, read by `Makefile:19` (`schemas/*.json`), `scripts/scaffold-history.py:68`,
  `.github/CODEOWNERS:4` and tests.
- **`canonical/` sits outside the package** (ADR 0009's location), so the package's copy is a second one kept by
  `make canonical`.

## Desired outcome
- A maintainer changes an engine or runtime asset (the pattern lists, schemas, hooks, launcher, scaffold and
  artifact templates, canonical skills and agents) in exactly one place, `lib/sdlc_engine/resources/`. The root
  `defaults/` and `schemas/` no longer exist, and the canonical sources live in `resources/canonical/` with ADR
  0009's rules unchanged (its location amended, with the backlink ADR 0010 names).
- A maintainer changes the version in exactly one place, `pyproject.toml`. Both `plugin.json` copies are generated
  from it, `marketplace.json`'s version is checked against it, and `sdlc --version` reports it however the engine was
  started.
- The root plugin tree the deprecated marketplace plugin needs (`.claude-plugin/plugin.json`, `hooks/`, `bin/sdlc`,
  `skills/`, `agents/`, `templates/`) is generated from `resources/` by one build step, never edited by hand, and a
  check fails when it drifts from its source. `marketplace.json` and `icon.png` stay hand-edited at the root until 1.0.
- The engine finds its assets only in its own package resources, whichever harness or route starts it. The
  `CLAUDE_PLUGIN_ROOT` asset lookup is gone, except the deprecated plugin's compatibility answer to ADR 0010's
  Contract 1, step 1, kept until 1.0 (F6).
- Existing installs behave as before: the marketplace plugin (its `/adr`, `/review`, `/retro` skills and the
  `release-manager` agent still reading `${CLAUDE_PLUGIN_ROOT}/templates/…`), PyPI 0.7.x, and repos bound for Codex or
  OpenCode keep working, and every guard decision is unchanged.

## Users & systems affected
- Users: maintainers who edit engine assets, cut releases and run `make check`; developers who use the Claude Code
  marketplace plugin, the PyPI package or the Codex and OpenCode bindings (no change they should notice).
- Systems: `lib/sdlc_engine/resources/` and the root copies (`defaults/`, `schemas/`, `canonical/`, `hooks/`,
  `bin/sdlc`, `skills/`, `agents/`, `templates/`, `.claude-plugin/`); the asset lookups (`machine.py`,
  `asset_resources.py`, `adapters/claude_code.py`, `secret_scan.py`, `stacks.py`, `audit.py`, `rules.py`,
  `lifecycle.py`); `cli.py`'s `plugin_version()`; `canonical.py` and `scripts/canonical.py`; `scripts/release.py`,
  `scripts/scaffold-history.py`; the `Makefile`; `.github/CODEOWNERS`; `tests/test_packaging.py` and the tests that
  read root copies; `pyproject.toml` and `MANIFEST.in`; ADR 0009's backlink and the docs naming the layout
  (`docs/architecture.md`, CLAUDE.md's Layout line, CONTRIBUTING.md).

## Constraints
- Compatibility (0050's R-11): the marketplace plugin, PyPI 0.7.x and Codex- or OpenCode-bound repos keep working
  through the rest of 0.x. The root plugin tree must still load as a plugin and pass `claude plugin validate .`
  (`make validate`).
- No guard rule or decision changes: the 911-decision guard corpus replays unchanged.
- The engine stays stdlib-only on Python ≥ 3.9, and the Claude hook cold-start budget (< 25 ms, 0032) holds.
- Engine and guards are test-first (CLAUDE.md rule 2): the failing case lands in `tests/` before `lib/` or `hooks/`
  changes.
- `sdlc init` never overwrites an existing file (CLAUDE.md rule 5); scaffold output stays byte-equal.
- ADR 0009's rules (sources, placeholders, mappings, byte-identical rendering, the drift check) stay as decided; only
  the location of `canonical/` changes. ADR 0001 keeps accepted ADRs immutable, so 0009 gets a backlink, not an edit
  of its decision.

## Out of scope
- F2 to F6 of ADR 0010: the engine resolution contract (Contract 1, the per-call engine protection), the version
  check (`G-VER-01`, Contract 2), the CI audit's package pin (Contract 3), `sdlc bind claude` as the Claude route, and
  the plugin's removal at 1.0, each its own next intent.
- The release that ships F1 (version bump, CHANGELOG entry, tag): its own small release intent afterwards, as since
  0.7.4.
- Removing the root `templates/` or the plugin tree during 0.x; changing `marketplace.json` or `icon.png` beyond the
  version check.
- Changing any guard rule, gate semantics, the state machine or the approval routes.
- README and CLAUDE.md wording about the plugin as the Claude Code route (F5), beyond the layout facts F1 changes.

## Open questions
- [ ] Does the generated root plugin tree stay committed in git? The marketplace install copies the repository at
  the pinned `ref`, so it may need the files in the tree. (the spec, with the human)
- [ ] Which build step generates the root tree (a `make` target, `scripts/`, the package build), and does
  `make check` fail on drift the way `make canonical`'s check does today? (the spec)
- [ ] How does `sdlc --version` read the version once `plugin.json` is generated: from the package's metadata, a
  generated file in `resources/`, or another source, and what does it report when run from a source checkout? (the
  spec)
- [ ] What replaces `tests/test_packaging.py`'s byte-equal check of the root and `resources/` copies: a drift check of
  the generated tree, or something else? (the spec)
- [ ] Do `make dev` (`claude --plugin-dir .`) and the root `lib/` the plugin's hooks run still work unchanged, given
  ADR 0010 gap 11 accepts the maintainer route as an exception? (the spec, with the human)
- [ ] Does `resources/` need `agents/` (and the other generated directories) so the root tree is generated from
  `resources/` alone, or are the root `skills/` and `agents/` rendered from `resources/canonical/` directly? (the spec)
- [ ] What exactly does the deprecated plugin's compatibility lookup keep: only the hooks' `$CLAUDE_PLUGIN_ROOT/lib`
  engine path (Contract 1, step 1), or also any asset read by path? (the spec, against ADR 0010)
- [ ] The repo's guards protect the installed plugin and some root paths (`protected-paths`, `toolchain-paths`,
  CODEOWNERS). Does moving or generating these files need a human step or an updated list? (the plan, with the human)
