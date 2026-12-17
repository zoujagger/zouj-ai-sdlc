---
id: 0035
title: Non-destructive projection engine and install-state ledger
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T21:16:38Z
approved-via: cli
approved-sha256: 789fce8bce0d539deb493c559d11030cb09b98c93e752eddbeba958f20e46415
---

# Spec: Non-destructive projection engine and install-state ledger

## Summary
This spec adds a projection engine: a stdlib-only module that installs, refreshes and removes engine-managed content
inside files the user may also own. It handles five kinds of content:

- a 0033 v1 Markdown region;
- `sdlc-*` keys in a JSON file;
- whole `sdlc-*` tables in a TOML file;
- an `sdlc-*` symlink;
- an `sdlc-*` file in a shared directory.

Each projection is recorded in a new `projections` ledger inside `.aiops/install-state.json` (schema 2). That ledger
is how `upgrade`, `repair` and `unbind` know what they own and can touch. Anything the ledger doesn't record is
refused, so user configuration is never overwritten. Today's `AGENTS.md`/`GEMINI.md` bindings become the first
ledger entries. A region already written by 0033 is adopted by its markers. The JSON, TOML, symlink and file kinds
ship as engine capabilities, tested through the engine's API: their real harness targets arrive in 0036–0040.

This delivers the intent's five outcomes:

- one ledger;
- non-destructive merges;
- ownership enforced;
- lifecycle commands acting on the ledger;
- unchanged compatibility.

## Requirements
- **R-1 — Projection model.** A new module, `lib/sdlc_engine/projections.py`, defines one stdlib API. A projection
  is described by `(harness, kind, path, names, content)`:
  - `kind` is one of `md-region`, `json-keys`, `toml-tables`, `symlink`, `file`.
  - `path` is relative to the repository root.
  - `names` are the owned names:
    - harness ids for `md-region`;
    - JSON key paths for `json-keys` (a top-level key, or a key under a named object path, given as a list);
    - table headers for `toml-tables`;
    - the path itself for `symlink` and `file`.

  Each kind provides the same four operations: `plan` (validate and compute the new bytes, no write), `apply`,
  `remove` and `status`.
- **R-2 — Markdown regions reuse 0033.** `md-region` calls `bindings.parse_region`/`render_region` unchanged in
  format. Markers stay exactly `<!-- zouj-ai-sdlc:begin v1 -->` / `<!-- zouj-ai-sdlc:end v1 -->`, each section is
  `### Harness: <id>`, and CRLF and LF bytes are preserved as 0033 does. `bindings.bind`/`unbind` keep their
  behavior, signatures and tests. Any extension goes in `bindings.py`, never into a second parser. No new marker
  version.
- **R-3 — JSON keys, surgical.** The file must be one strict JSON object: `json.loads` with an `object_pairs_hook`
  that refuses duplicate keys. JSONC (comments or trailing commas) is refused. Owned keys are spliced into the text:
  - Insert, replace or delete only the owned member's bytes, matching the file's indentation and newline style.
  - The value is serialised with `json.dumps(..., ensure_ascii=False, sort_keys=True)`. The rest of the file is never
    re-serialised.
  - After the splice, the new text is parsed again. The result must equal the old document once both have the owned
    keys removed; otherwise the operation is refused with no write.
  - A missing parent object on the owned path is created, and removed again when it ends up empty and the engine
    created it. The ledger records which parent objects the engine created.
- **R-4 — TOML tables, line-based.** The scanner classifies every line of the file. It tracks basic, literal and
  multi-line strings, multi-line arrays, inline tables and comments, so a header is only recognised outside a value.
  An owned table runs from its header line through the line before the next table header (or the end of the file);
  the engine inserts, replaces or removes it whole. User tables are never re-serialised.

  The file is refused with no write when any of these holds:
  - the owned name is also defined some other way: by dotted keys, an inline table, a `[[…]]` array of tables, or a
    sub-table header outside the owned span;
  - the scanner can't classify a line;
  - the file isn't valid UTF-8.

  On Python ≥ 3.11, `tomllib` may parse the file as an extra check before and after the change: the document minus
  the owned tables must be equal. On 3.9 and 3.10 the scanner alone decides. Either way, the bytes written are the
  same.
- **R-5 — Symlinks and whole files.**
  - **`symlink`.** The engine creates a relative link whose target resolves inside the repository root, and only
    when nothing exists at the link path. It removes or replaces the link only while it is still a symlink to the
    recorded target. A changed target is `modified`.
  - **`file`.** The engine creates the file only when the path is absent, and replaces or removes it only while its
    sha256 equals the recorded one. A different hash is `modified`, and the file is kept.
  - **Both kinds.** The engine writes through `cli.write_file` (no links), atomically. It never follows a symlink in
    a parent directory or writes outside the root.
- **R-6 — Ownership and naming.**
  - **Refusing unrecorded content.** The engine refuses to create, replace or delete a path, key, table or symlink
    that already exists and isn't recorded for that harness in the ledger. The one exception is a well-formed 0033
    v1 region (R-8).
  - **The `sdlc-` prefix.** Every name created in a shared namespace must start with `sdlc-`. That means a JSON key,
    a TOML table's last header component, the base name of a symlink, and the base name of a file in a directory the
    engine doesn't own. A non-conforming projection is a programming error. It is refused before any I/O, and a unit
    test lists every registered projection.
  - **Refusal messages.** Each refusal names the path, the name, the reason and the procedure. For example:
    "remove or rename the existing `.gemini/settings.json` key `sdlc-x`, or record it by running `sdlc bind gemini`
    after deleting it".
- **R-7 — Ledger, schema 2.** `install-state.json` gains `"schema": 2` and a `projections` object (see Data model).
  - The `files` section, its semantics and the `classify()` statuses for scaffold files are unchanged.
  - The migration is idempotent and additive. `load()` accepts schema 1 and 2. A schema-1 file is read as having an
    empty `projections` object.
  - The file is rewritten, at schema 2, only when a ledger-writing command (`bind`, `unbind`, `upgrade`, `repair`)
    writes. Every other command reads it unchanged.
  - A schema above 2 is refused with a message that names the plugin version needed.
  - Writes are atomic, keys are sorted, and identical inputs produce identical bytes.
- **R-8 — Adoption of 0033 regions.** When `bind`, `unbind`, `upgrade` or `repair` runs in a repo with `.aiops/`, the
  engine adopts every bindable target that holds a well-formed v1 region but has no ledger entry. It records one
  `md-region` entry, with each listed harness and the sha256 of its section. A malformed region is refused, as in
  0033. Adoption writes nothing but the ledger.
- **R-9 — Lifecycle commands.**
  - **`sdlc bind <h>`** applies the harness's projections (today its `md-region`) and records them.
  - **`sdlc unbind <h>`** removes exactly what the ledger records for `h`:
    - Its `md-region` section is removed as in 0033. The region is engine-owned by contract, so this works even if
      the section was edited.
    - A JSON key, TOML table, symlink or file in `modified` state is kept, listed and left recorded, with the
      procedure for removing it.
    - A file that 0033's bind appended a region to is restored byte for byte.
  - **`sdlc upgrade`** replaces `stale` projections (unchanged on disk since recorded, but rendered differently by the
    running plugin), re-creates `missing` ones, and keeps `modified` ones, with a diff and advice.
  - **`sdlc repair`** re-creates `missing` projections only.

  All four show the planned changes, and `upgrade`/`repair` keep their existing `--dry-run`/`--yes` confirmation.
  **`sdlc list-installed`** lists projections with the statuses `current`, `stale`, `modified` and `missing`.
- **R-10 — Without `.aiops/`.** `bind`/`unbind` of an `md-region` keep working as in 0033 and write no ledger.
  Creating `.aiops/` would switch the gates on, so they never do. Every other kind needs a ledger: without `.aiops/`
  it is refused, with the procedure "run `sdlc init` first".
- **R-11 — Running under the agent.**
  - **What the engine may write.** The engine itself (`bind`, `unbind`, `upgrade`, `repair`) writes
    `install-state.json`, atomically (intent decision 1). The agent's direct Edit/Write and shell writes to it stay
    blocked (`GUARDED_RE`, `protected-paths`, G-ART-*).
  - **Projection targets.** Run by the agent, these commands write a projection target only where
    `lifecycle.agent_may_write` allows it: never a human-owned path (`cli.HUMAN_OWNED_RE`, e.g. `.claude/`), never a
    protected path, and never under the read-only lock. For the rest they print the human's terminal command, as
    `upgrade`/`repair` do today.
  - **The ledger stays truthful.** Nothing the agent wasn't allowed to write is recorded as applied.
  - **`protected-paths`.** The description line of `defaults/protected-paths` and its `resources/` mirror gains
    `bind` and `unbind`.
- **R-12 — Boundaries.** There are no changes to `core/`, `guards/`, `tests/fixtures/guard-corpus.json`, the
  `HarnessAdapter` contract, the 0032 packaging layout, 0033's marker format, `sdlc uninstall` or the Claude plugin
  commands. The CLI keeps exactly 23 commands. The engine stays stdlib-only, on Python ≥ 3.9. Every `defaults/` or
  `templates/` change is mirrored in `lib/sdlc_engine/resources/`.
- **Non-functional.**
  - Every target is validated in full before the first write. A command touching several targets plans them all
    first, and writes nothing if any plan fails.
  - Each write is atomic: a temporary file in the same directory, `fsync`, then `os.replace`, keeping the file mode.
  - Deterministic and idempotent: a second run is a no-op.
  - No network. The Claude hook hot path imports nothing new.

## Acceptance criteria
- **AC-1 — Ledger and migration:** Given a repo whose `install-state.json` is schema 1 (or absent, with `.aiops/`
  present) and whose `AGENTS.md` holds a well-formed 0033 region, when `sdlc bind codex`, `upgrade` or `repair` runs,
  then install-state becomes schema 2 with a `projections` entry for that region and identical `files` entries. A
  second run leaves every byte unchanged. `sdlc status`, `list-installed` and any `--dry-run` never rewrite
  install-state.
- **AC-2 — Non-destructive merges:** Given greenfield and existing targets (LF and CRLF Markdown, an existing JSON
  object, an existing TOML file with comments, multi-line strings and user tables, an empty or populated directory),
  when the engine applies an `md-region`, `json-keys`, `toml-tables`, `symlink` or `file` projection, then only the
  owned names change and every other byte is identical. Removing the projection returns the file, or the directory,
  to its exact pre-apply bytes.
- **AC-3 — Ownership refusals:** Given an existing unrecorded file, key, table or symlink at a projection's name, a
  name without the `sdlc-` prefix, or an ambiguous target, when any projection command runs, then it exits non-zero,
  names the reason and the procedure, and changes no byte (install-state included). Ambiguous targets include:
  malformed v1 markers, duplicate JSON keys, JSONC, a TOML table also defined by dotted keys or an inline table, and
  a link that escapes the root.
- **AC-4 — Lifecycle on the ledger:** Given recorded projections in the `current`, `stale`, `modified` and `missing`
  states, when `list-installed`, `upgrade`, `repair` and `unbind` run, then:
  - `list-installed` reports each status;
  - `upgrade` refreshes `stale` and re-creates `missing`;
  - `repair` re-creates `missing` only;
  - neither `upgrade` nor `repair` changes a `modified` projection;
  - `unbind` removes the harness's recorded names (keeping and listing a modified non-Markdown one).

  Run under the agent, they write no human-owned, protected or locked target, and print the human's command instead.
- **AC-5 — Compatibility:** Given the 0033 tests and the 911-decision corpus, when `make check` and
  `bin/sdlc validate --all --ci --base main` run, then both pass with zero errors, and:
  - `sdlc --help` lists the same 23 commands;
  - `sdlc uninstall` behaves as before;
  - `bind`/`unbind` in a repo without `.aiops/` behave exactly as in 0033 and create no `.aiops/`;
  - `git diff main -- lib/sdlc_engine/core lib/sdlc_engine/guards tests/fixtures/guard-corpus.json` is empty.

## Data model
No database. One file changes: `.aiops/install-state.json` goes from schema 1 to schema 2. Its data classification
is internal (paths and hashes, no secrets).

```json
{
  "schema": 2,
  "files": { "…": "unchanged from schema 1" },
  "projections": {
    "AGENTS.md": {
      "kind": "md-region",
      "owners": { "codex": { "sha256": "…section…", "version": "0.6.0" } }
    },
    ".example/settings.json": {
      "kind": "json-keys",
      "owners": { "gemini": { "names": [["sdlc-hooks"]], "sha256": "…canonical value…", "created_parents": [], "version": "…" } }
    },
    ".example/config.toml": {
      "kind": "toml-tables",
      "owners": { "codex": { "names": ["mcp_servers.sdlc-engine"], "sha256": "…table bytes…", "version": "…" } }
    },
    ".agents/skills/sdlc-intent": {
      "kind": "symlink",
      "owners": { "opencode": { "target": "../../skills/intent", "version": "…" } }
    }
  }
}
```

- **`projections`** is keyed by POSIX path relative to the root, and each path has one kind [AC-1, AC-3].
- **`owners`** is keyed by harness id. Two harnesses may own different names in the same file, as `codex` and
  `opencode` both do in `AGENTS.md` [AC-2, AC-4].
- **`sha256`** hashes what the engine wrote for those names: the section text, the canonical JSON value, the table's
  bytes or the file's bytes. That is how `modified` and `stale` are decided [AC-4].
- **Migration:** schema 1 → 2 adds `"projections": {}` and nothing else. It is reversible by deleting that key and
  setting `"schema": 1`. A schema-1 reader ignores unknown keys, so an older plugin still reads `files`, but it
  doesn't know the projections [AC-1].
- **Queries:**
  - a lookup by path, then by harness: a dict, O(1);
  - `list-installed`, `upgrade` and `repair` walk `projections` once;
  - no query depends on the number of files on disk [AC-1, AC-4].

## API contracts
The CLI surface is unchanged: 23 commands, no new options [AC-5]. What changes is the behavior and output of five
existing commands:

| Command | Change | Exit codes |
|---|---|---|
| `sdlc bind <h> [--dry-run]` | applies and records `h`'s projections. `--dry-run` shows the diff for every target, ledger included, and writes nothing [AC-1, AC-2, AC-3]. | 0 applied or already current · 1 refused (reason + procedure), no write |
| `sdlc unbind <h>` | removes the names recorded for `h` and lists any `modified` names it kept [AC-2, AC-4]. | 0 · 1 refused, no write |
| `sdlc upgrade [--dry-run] [--yes]` | also refreshes `stale` projections and re-creates `missing` ones, and adopts 0033 regions [AC-1, AC-4]. | unchanged (0, 1, 2) |
| `sdlc repair [--dry-run] [--yes]` | also re-creates `missing` projections, and adopts 0033 regions [AC-1, AC-4]. | unchanged |
| `sdlc list-installed` | adds a "Projections" section: path, kind, harness, status. Read-only [AC-1, AC-4]. | unchanged |

The internal Python API is `projections.plan(root, specs) -> Plan`, `projections.apply(root, plan, ledger)`,
`projections.remove(root, harness, ledger)` and `projections.status(root, ledger)`. It is consumed by
`cli.cmd_bind`/`cmd_unbind` and `lifecycle`, and by tests, and it is what 0036–0040 register their projections
through [AC-2, AC-3].

## Security & data-leak flags
- ⚠️ **Data loss in user configuration.** A wrong splice could drop a user's JSON key or TOML table → whole-file
  validation before any write; a post-splice re-parse proving the document is unchanged once the owned names are
  removed; atomic replace; refusal on anything the scanner can't classify. (owner: implementation reviewer) [AC-2,
  AC-3]
- ⚠️ **Ledger as a deletion primitive.** `unbind`/`upgrade` act on what install-state records, so a tampered ledger
  could aim them at a user file → the agent can't edit install-state (`GUARDED_RE`, protected-paths, CODEOWNERS); a
  recorded name must still carry the `sdlc-` prefix (Markdown: the v1 markers); a non-Markdown name whose hash
  differs is kept, never deleted; paths are confined to the root with no link following. (owner: zoujagger) [AC-3,
  AC-4]
- ⚠️ **The agent writing through the engine.** Intent decision 1 lets agent-run commands write install-state → that
  covers the ledger only. Targets go through `agent_may_write` (human-owned, protected and locked paths are refused,
  with a human step), and the ledger records only what was written. **Decided (zoujagger, 2026-12-17):** an
  agent-run `bind` refuses `AGENTS.md`/`GEMINI.md` in the read-only states 1–3 (neither is in `readonly-exempt`),
  which is stricter than 0033; the human runs it from their terminal. (owner: zoujagger) [AC-4, AC-5]
- ⚠️ **Symlinks.** A planted link could redirect a write outside the repo → a relative target is resolved and
  confined to the root; the engine never writes through a link in the path; a link is removed only while it is
  still a symlink to its recorded target. (owner: implementation reviewer) [AC-3]
- ⚠️ **Gates switched on by accident.** Creating `.aiops/` would arm the gates in an unadopted repo → bind and unbind
  never create `.aiops/` (R-10). (owner: implementation reviewer) [AC-5]
- No secrets are read or written. Install-state holds paths and hashes only. Output shows diffs of guidance and
  config that the user already has in the work tree.

## Architecture
```mermaid
flowchart LR
  CMD[bind / unbind / upgrade / repair] --> LED[lifecycle: load + migrate ledger]
  LED --> ADO[adopt 0033 v1 regions]
  CMD --> PLN[projections.plan: validate every target]
  PLN --> K{kind}
  K --> MD[bindings.parse_region / render_region]
  K --> JS[json splice + re-parse check]
  K --> TM[toml line scanner, whole sdlc-* tables]
  K --> LN[symlink / file, hash-checked]
  PLN --> AG[agent_may_write filter]
  AG --> WR[atomic writes, then ledger save]
```

- **`projections.py` (new).** It holds the kind registry, the `sdlc-` check, `plan`/`apply`/`remove`/`status`, and
  the JSON splicer and TOML scanner. Each format has its own small, pure function from bytes in to bytes out, so it
  can be tested on its own.
- **`bindings.py`.** It keeps `parse_region`/`render_region` and the target checks (`_target`, the `bindings.py:139`
  region), and `_atomic_write` (`bindings.py:171`) becomes the shared writer. `bind`/`unbind` become thin wrappers
  over the `md-region` kind, so 0033's tests pass unchanged.
- **`lifecycle.py`.**
  - `SCHEMA` becomes 2. `load()` (`lifecycle.py:40`) migrates in memory, and `save()` writes schema 2.
  - `classify()` (`lifecycle.py:277`) is unchanged for files. A sibling `classify_projections()` serves
    `cmd_list_installed`, `plan_upgrade` (`lifecycle.py:708`) and `cmd_repair` (`lifecycle.py:559`).
  - `agent_may_write` (`lifecycle.py:478`) is reused unchanged.
- **`cli.py`.** `cmd_bind`/`cmd_unbind` (`cli.py:1002`, `cli.py:1022`) call the projection API and print
  refusals with their procedure.
- **0033's "no sidecar" (0033 R-3).** The region's harness list stays the source of truth for which sections exist.
  The ledger only adds ownership and hashes, and a region found without a ledger entry is adopted, never refused.
  The architect should record this in an ADR draft (`docs/adr/0008-projection-ledger.md`), because it revisits
  0033's decision.
- **Alternatives considered.**
  - **Re-serialising JSON with `json.dumps`.** Rejected: it loses the user's formatting and key order.
  - **Raising Python to 3.11 for `tomllib`.** Rejected by the intent.
  - **A separate `.aiops/projections.json`.** Rejected: it would add a second protected file and a second CODEOWNERS
    rule for one concept.
  - **Per-format marker comments in JSON/TOML.** Rejected: JSON has no comments, and the intent requires the v1
    format to stay unique.

## Rollout & rollback
- **Shipping.** It ships in the next release, with no flag. The first ledger-writing command in a repo migrates
  install-state to schema 2 and shows it in the diff, so it is committed like any scaffold change.
- **Rollback.** Revert the PR. An older plugin reads a schema-2 file's `files` and ignores `projections`, so nothing
  breaks. To go back fully: delete the `projections` key, set `"schema": 1`, and commit.
- **What to watch.** Refusal reports from `sdlc feedback` after release, and CRLF fixtures on CI (Linux) against the
  local run (WSL).

## Open questions
- [x] Decision (2026-12-17, zoujagger): one stricter write check across `bind`, `unbind`, `upgrade` and `repair`
  (R-11). Run by the agent, `bind` refuses to write `AGENTS.md`/`GEMINI.md` while the read-only lock holds (states
  1–3) and prints the human's terminal command.
- [x] Decision (2026-12-17, zoujagger): approved as specified in R-9. `unbind` keeps and reports a modified JSON key,
  TOML table, file or symlink instead of deleting it, and keeps removing well-formed v1 Markdown sections as in
  0033.
- [x] Decision (2026-12-17, zoujagger): JSONC (comments, trailing commas) stays refused in 0035, failing closed (R-3).
  Support is deferred to intent 0040 if OpenCode requires it.
