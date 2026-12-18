<!-- PR description for intent 0035, generated in state 5. `gh pr create --body-file` it. -->
## Non-destructive projection engine and install-state ledger

**Intent:** `.aiops/0035-projection-engine-install-state/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md)) · [ADR 0008](../../docs/adr/0008-projection-ledger-in-install-state.md)
**Review:** round 3 (fresh-context) **PASS, 93/100** at `d9420e3`. No BLOCKER, CRITICAL, HIGH or MEDIUM finding is
open; five LOW findings are listed in review.md as follow-ups.

### What and why
The harness adapters planned for 0036–0040 need the engine to place content inside files users also own: guidance
Markdown, JSON settings, TOML config, skill directories. This PR adds that capability once, so that no adapter
invents its own merging:

- **The ledger.** `.aiops/install-state.json` moves to **schema 2** and gains a `projections` ledger. It records each
  managed piece of content by path, kind and owning harness, with a hash of what the engine wrote. Schema-1 files
  are read unchanged and migrated only when a command writes; a newer schema is never overwritten.
- **Five projection kinds**, in the new `lib/sdlc_engine/projections.py`, stdlib only, Python ≥ 3.9:
  - `md-region`: 0033's v1 markers and parser, CRLF preserved;
  - `json-keys`: `sdlc-*` keys spliced into the text, then re-parsed to prove nothing else changed; JSONC and
    duplicate keys are refused;
  - `toml-tables`: whole `sdlc-*` tables, by a line scanner that tracks strings, arrays, inline tables and comments;
    no runtime `tomllib`;
  - `symlink` and `file`: `sdlc-*` names, hash-checked.
- **Ownership.** Content that exists but isn't recorded is refused; content modified since the engine wrote it is
  kept; every name created in a shared namespace starts with `sdlc-`.
- **Lifecycle commands.** `bind`, `unbind`, `upgrade`, `repair` and `list-installed` act on the ledger. `unbind`
  gives a file back byte for byte; regions bound by 0033 are adopted by their markers. Without `.aiops/`, `bind` and
  `unbind` behave exactly as in 0033.
- **Changed for agents.** Run by the agent, `bind` and `unbind` now follow the same write check as `upgrade` and
  `repair`: in the read-only states 1–3 they refuse and print the human's terminal command.
- **Unchanged.** No new command or option (still 23). `uninstall`, `core/`, `guards/`, `adapters/`, `hooks/`, the
  911-decision corpus and `defaults/protected-paths` are untouched.

### Acceptance criteria
- [x] AC-1: ledger and migration (`tests/test_lifecycle.py::Ledger`, `tests/test_projections.py::BindLedger::test_records_and_adopts`, `tests/test_lifecycle.py::ProjectionLifecycle::test_read_only_commands_leave_bytes`)
- [x] AC-2: non-destructive merges, with byte-exact round trips for every kind, LF and CRLF (`tests/test_projections.py::FileKinds`, `::JsonKeys`, `::TomlTables`, `::BindLedger::test_unbind_restores_crlf_bytes`)
- [x] AC-3: ownership refusals, when planning (`Registry`, `*::test_refusals`, `BindLedger::test_malformed_markers_refused_without_writes`) and from a tampered ledger, its entries and its removal metadata (`LedgerTamper`, `LedgerTamperCli`, `LedgerMetadataTamper`, `LedgerMalformedCli`)
- [x] AC-4: the lifecycle commands on the ledger, and the agent write check (`tests/test_lifecycle.py::ProjectionLifecycle`, `tests/test_projections.py::BindLedger::test_agent_filter`)
- [x] AC-5: compatibility. `make check` passes 1,119 tests at `d9420e3`; `bin/sdlc validate --all --ci --base main` reports 34 intents, 0 errors; 23 commands; protected paths untouched (`Boundaries`); hook cold start 24.1–24.2 ms

### Deviations from plan
- `defaults/protected-paths` is left as it is (spec R-11's last bullet): its install-state description is quoted in
  corpus entry `074-init`, so changing it would change the 911-decision corpus. Decided at plan time.
- `tests/test_bindings.py`: `BindingCLI.setUp` clears the agent markers. These 0033 tests stand for a human's run;
  under `make check` in an agent session, the new agent write check refused one of them. No assertion changed.
- Review rounds 1 and 2: ledger-entry and removal-metadata validation, a TOML removal postcondition, and five test
  classes, added after the plan's steps (plan.md's Deviation log).

### Review status
- **Round 1** (`fb46f3d`): CHANGES_REQUESTED, 79/100. H-1: `remove()`/`status()` trusted recorded entries, so a
  tampered install-state let `unbind` delete outside the root, through a symlinked parent, or an unprefixed file.
  L-2: no ledger-mode test for an edited Markdown section.
- **Fix** (`baa7a92`): recorded entries are re-validated (known kind and harness, a relative path inside the root, no
  symlinked parent, the `sdlc-` rule or a guidance target). `unbind` refuses with zero writes, and `status`/`list-installed`
  report `modified` without reading. Covered by `LedgerTamper`, `LedgerTamperCli` and `EditedMarkdown`. Logged in
  plan.md's Deviation log.
- **Round 2** (`b5413da`, a fresh-context reviewer): CHANGES_REQUESTED, 79/100.
  - R2-1 HIGH: a tampered `seps` value makes `unbind` delete a user's TOML table.
  - R2-2 MEDIUM: a tampered `created_dirs` makes `unbind` remove an empty directory outside the repo.
  - R2-3 and R2-4 LOW: `created_parents` isn't validated, and a ledger entry that isn't a dict crashes the commands
    (failing closed).
  - Both blocking cases were reproduced through the CLI.
- **Round-3 fixes:** `d9ef954` (the tests, failing when committed) and `5d8976a` (the fix): every removal field is
  validated, malformed entries are refused with no traceback, and TOML removal has a postcondition.
- **Round 3** (`d9420e3`, a fresh-context reviewer): **PASS, 93/100**. Every AC is met. Five LOW follow-ups, none
  blocking:
  - LOW-1: a tampered `created_dirs` can remove an empty directory inside the repo;
  - LOW-2: a tampered `created_parents` or `created_file` can remove an object holding only empty objects, or a file
    left empty;
  - LOW-3 and LOW-4: `bind` on a malformed owner fails closed, but with a traceback or a bare message;
  - LOW-5: latent until 0036, a shared JSON or TOML file isn't fully restored in one unbind order.

### Risks and rollback
- **Risk.** A JSON or TOML splice could misread a user's file. Mitigations: whole-file validation before any write,
  the post-splice re-parse check, refusal of anything unclassifiable, and byte round-trip tests (plus a `tomllib`
  oracle in tests).
- **Upgrade path.** The first ledger-writing command migrates install-state to schema 2 and shows it in the diff,
  committed like any scaffold change. An older plugin still reads `files` and ignores `projections`.
- **Rollback.** Revert the merge (`git revert -m 1 <merge-sha>`). To return install-state to schema 1, delete its
  `projections` key, set `"schema": 1`, and commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
