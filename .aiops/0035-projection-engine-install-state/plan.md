---
id: 0035
title: Non-destructive projection engine and install-state ledger
status: Approved
spec: ./spec.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T21:24:28Z
approved-via: cli
approved-sha256: 9248f9928472488f7ad7c277886562857ec5fa821fc92eb3d0f9fcbb983d16da
---

# Plan: Non-destructive projection engine and install-state ledger

## Approach
The build order is: the ledger first, then the projection kinds that need no existing parser, then the two format
splicers, then Markdown and the CLI wiring, then the lifecycle commands, then docs and the final verification. Each
layer is tested before anything uses it. Every step is one TDD cycle:

1. Add the named test.
2. Run it against the previous step's code and note the failing assertion.
3. Write the smallest change that makes it pass.
4. Rerun the module's suite: `PYTHONPATH=lib:tests python -m unittest <module>`.

**Code reused:**
- Regions: `bindings.parse_region`/`render_region` (`lib/sdlc_engine/bindings.py:37`, `:109`), with the target
  checks in `_target` (`:139`) and the atomic writer `_atomic_write` (`:171`).
- install-state: `lifecycle.load`/`save`/`record` (`lib/sdlc_engine/lifecycle.py:40`, `:52`, `:56`).
- Lifecycle commands: `classify` (`:277`), `cmd_list_installed` (`:320`), `agent_may_write` (`:478`), `confirm`
  (`:488`), `refusal` (`:506`), `show_diff` (`:520`), `cmd_repair` (`:559`), `plan_upgrade` (`:708`) and
  `cmd_upgrade` (`:741`).
- Engine helpers: `cli.write_file` (`lib/sdlc_engine/cli.py:599`), `cli.HUMAN_OWNED_RE` (`:538`),
  `cmd_bind`/`cmd_unbind` (`:1002`, `:1022`) and `approvals.running_under_agent` (`approvals.py:23`).

**Decisions from the stress test (2026-12-17, zoujagger):**
1. `defaults/protected-paths` stays as it is. Its install-state description is quoted in the G-FILE-04 message that
   corpus entry `074-init` records, and the corpus must not change. This departs from spec R-11's last bullet and is
   logged in the Deviation log.
2. When a command writes several targets, the ledger is saved right after each target's atomic write, so
   install-state always matches the disk, and a rerun finishes what a failed one left.
3. The TOML line scanner alone decides at runtime, on every Python. `tomllib` is used only in tests, where it is
   present, as an independent oracle.

**Reading of R-7.** `init` and `setup` already write install-state through `record()`. Writing it, they write
schema 2 (an empty `projections`), like the four ledger commands. Every command that only reads leaves the file's
bytes alone.

**Boundaries.** Nothing changes under `lib/sdlc_engine/core/` or `lib/sdlc_engine/guards/`, nor in
`tests/fixtures/guard-corpus.json`, `adapters/`, `hooks/`, the 0033 marker format, `cmd_uninstall` or
`defaults/protected-paths`. No new CLI command or option.

## Steps
- [x] **S1**: Bump install-state to schema 2 with an additive, idempotent migration (R-7).
  - Files: `lib/sdlc_engine/lifecycle.py` (modify), `tests/test_lifecycle.py` (modify)
  - Test first: `tests/test_lifecycle.py::Ledger` (new class) fails on all of these:
    - `load()` of a schema-1 file returns `projections == {}` and leaves the file's bytes unchanged.
    - `save()` writes `"schema": 2` with sorted keys, and a second save is byte-identical.
    - A schema-3 file is refused with a message that names the plugin version needed.
    - `InstallState`'s `st["schema"] == 1` (`tests/test_lifecycle.py:31`) becomes 2, a changed assertion logged in
      the commit.
  - Green: `SCHEMA = 2` and a `migrate(st)` pure function, called by `load()`. `save()` stays the one writer. The
    refusal goes through a new `LedgerVersionError`, which every lifecycle command reports as reason plus procedure
    ("upgrade the plugin to a version that writes schema N").
  - Covers: AC-1

- [x] **S2**: Projection registry, the `sdlc-` rule, and the `symlink` and `file` kinds (R-1, R-5, R-6).
  - Files: `lib/sdlc_engine/projections.py` (create), `tests/test_projections.py` (create)
  - Test first: `tests/test_projections.py::Registry` and `::FileKinds` fail because the module is missing. They
    cover:
    - a name without `sdlc-` refused before any I/O;
    - create on an absent path, refuse on an existing unrecorded one;
    - `status` reports `current`/`modified`/`missing`;
    - removal only while the hash or link target matches, and a modified one kept and reported;
    - a link whose relative target escapes the root, or that goes through a symlinked parent, refused with no write;
    - apply then remove restores the directory listing and every byte.
  - Green:
    - a `Projection` dataclass `(harness, kind, path, names, content)`;
    - `plan(root, specs, ledger) -> Plan`, which validates everything and does no I/O beyond reading;
    - `apply(root, plan, ledger, save)`, which makes one atomic write per target and calls `save(ledger)` after each
      (stress-test decision 2);
    - `remove(root, harness, ledger, save)` and `status(root, ledger)`;
    - `_atomic_write` moved here from `bindings.py`, which keeps a re-exported name for its existing callers.

    Every refusal is a `ProjectionRefused(path, name, reason, procedure)`.
  - Covers: AC-2, AC-3

- [x] **S3**: The `json-keys` kind, a surgical splice (R-3).
  - Files: `lib/sdlc_engine/projections.py` (modify), `tests/test_projections.py` (modify)
  - Test first: `tests/test_projections.py::JsonKeys` fails on each fixture:
    - indent 2 or 4, tabs, LF and CRLF, one-line `{}`, a top-level key, and a key under a missing parent that is
      created and then removed;
    - apply, then remove, returns the original bytes;
    - duplicate keys, JSONC (comments, trailing commas), a non-object root and an unrecorded `sdlc-` key are each
      refused with the bytes unchanged.
  - Green: a byte-level scanner that skips strings (a sibling of `lifecycle._object_span`, `lifecycle.py:669`) finds
    the member's span. Insert, replace or delete, matching the detected indentation and newline. Then the post-splice
    check: `json.loads(new)` minus the owned keys must equal `json.loads(old)` minus the owned keys, else refuse.
    `created_parents` is recorded for removal.
  - Covers: AC-2, AC-3

- [x] **S4**: The `toml-tables` kind, a line scanner (R-4, stress-test decision 3).
  - Files: `lib/sdlc_engine/projections.py` (modify), `tests/test_projections.py` (modify)
  - Test first: `tests/test_projections.py::TomlTables` fails on each fixture:
    - basic and literal strings, `"""`/`'''` multi-line strings holding `[x]` lines, multi-line arrays, inline tables
      and comments, LF and CRLF;
    - an owned `[mcp_servers.sdlc-engine]` inserted at the end, replaced in place, and removed back to the original
      bytes;
    - the owned name also defined by dotted keys, an inline table, `[[…]]`, or a sub-table outside its span, an
      unclassifiable line, and invalid UTF-8: each refused, bytes unchanged.

    Where `tomllib` imports, each case also checks that the parsed document minus the owned table is unchanged
    (skipped on 3.9 and 3.10).
  - Green: a pure scanner, bytes to a list of `(kind, header, start, end)` spans, and the splice. No runtime tomllib.
  - Covers: AC-2, AC-3

- [x] **S5**: The `md-region` kind, `bind`/`unbind` on the ledger, adoption, behavior without `.aiops/`, and the
  agent filter (R-2, R-8, R-9, R-10, R-11).
  - Files: `lib/sdlc_engine/projections.py`, `lib/sdlc_engine/bindings.py`, `lib/sdlc_engine/cli.py` (modify);
    `tests/test_projections.py` (modify)
  - Test first: `tests/test_projections.py::BindLedger` fails on these cases:
    - **Recording.** `sdlc bind codex` in an initialized repo records an `AGENTS.md` `md-region` entry with the
      section's sha256, and a second run leaves `AGENTS.md` and install-state byte-identical.
    - **Adoption.** A region written by 0033 (no entry) is adopted on `bind` of another harness.
    - **Unbind.** `unbind` drops the entry and, with a CRLF prefix, restores the pre-bind bytes.
    - **Dry run.** `--dry-run` writes nothing, install-state included.
    - **Without `.aiops/`.** Bind and unbind behave as in 0033 and create no `.aiops/`.
    - **Under the agent.** With `CLAUDECODE=1` in state 1–3, `bind` refuses `AGENTS.md`, prints the human command and
      records nothing.
    - **Shared file.** Unbinding one harness keeps the other's entry.

    The existing `tests/test_bindings.py` runs unchanged as the 0033 regression.
  - Green:
    - **`md-region` kind.** It wraps `parse_region`/`render_region`. `bindings.bind`/`unbind` keep their signatures
      and return values.
    - **`cmd_bind`/`cmd_unbind`.** They call a new `projections.bind_harness`/`unbind_harness`. These load the ledger
      (when `.aiops/` exists), adopt, plan, filter through `lifecycle.agent_may_write` when the agent runs them,
      apply, and save.
    - **Messages.** Refusals print reason and procedure.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

- [x] **S6**: `list-installed`, `upgrade` and `repair` act on projections (R-9).
  - Files: `lib/sdlc_engine/lifecycle.py` (modify), `tests/test_lifecycle.py` (modify)
  - Test first: `tests/test_lifecycle.py::ProjectionLifecycle` (new class) fails on a fixture with one projection in
    each status (`current`, `stale` by a changed template, `modified`, `missing`):
    - **`list-installed`** prints a "Projections" section with each status and leaves install-state byte-identical.
    - **`upgrade --yes`** refreshes `stale`, re-creates `missing` and keeps `modified` (with its diff and advice).
    - **`repair --yes`** re-creates `missing` only.
    - **`--dry-run`** writes nothing.
    - **Adoption.** Both commands adopt an unrecorded 0033 region.
    - **Under the agent.** A human-owned or locked target goes in the human list.
    - **Regression.** The existing `Repair`, `Upgrade`, `RoundTrip` and `Uninstall` classes still pass unchanged.
  - Green: a `classify_projections(root, st)` beside `classify()`. `cmd_list_installed`, `plan_upgrade` and
    `cmd_repair` extend their plan with projection actions, through the same `confirm` and `agent_may_write`. The
    ledger is saved per target.
  - Covers: AC-1, AC-4

- [x] **S7**: Docs, the CLI-surface regression and the final verification (R-12).
  - Files:
    - modified: `docs/architecture.md` (the `projections.py` module line, the lifecycle line, and the threat-model
      rows on install-state and `uninstall`), `docs/lifecycle.md`, `CHANGELOG.md`, `tests/test_cli.py`;
    - read only: `docs/adr/0008-projection-ledger-in-install-state.md`, already Accepted.
  - Test first: `tests/test_cli.py::CliSurface::test_registry_0035` pins the same 23 commands and fails until it
    exists. `tests/test_projections.py::Boundaries` asserts that `git diff --name-only main` names nothing under
    `lib/sdlc_engine/core/`, `lib/sdlc_engine/guards/`, `hooks/`, `adapters/`, `tests/fixtures/guard-corpus.json` or
    `defaults/protected-paths`.
  - Green: the docs written. Then run, recording the outcome in the review:
    - `make check`;
    - `bin/sdlc validate --all --ci --base main`;
    - `scripts/cold-start.py --runs 20`, with a median below 25 ms: no new import on the hook path.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A JSON or TOML splice drops or garbles user content | Medium | High | The post-splice re-parse check (JSON) and the tomllib oracle in tests (TOML). Refuse anything unclassifiable. The apply-then-remove byte round trip on every fixture. |
| The TOML scanner misreads a header inside a multi-line string or array | Medium | High | Fixtures for every string form, with `[x]` lines inside values. An unclassifiable line refuses. |
| A partial multi-target write leaves the ledger and the disk apart | Low | Medium | The ledger is saved after each target (decision 2). A rerun is idempotent and finishes the rest. |
| The stricter agent filter surprises 0033 users in states 1–3 | Medium | Low | The refusal prints the human's terminal command (spec decision 1). CHANGELOG entry. |
| The schema-2 bump breaks an older plugin reading the file | Low | Medium | Additive only. A test loads a schema-2 file through the schema-1 code path (`files` intact). |
| An edit reaches `guards/`, the corpus or `protected-paths` by accident | Low | High | S7's boundary test on `git diff main`. Decision 1 keeps `protected-paths` untouched. |
| CRLF or listing order differs between WSL and CI | Medium | Low | Every fixture is written with explicit bytes, and the ledger iterates over sorted keys, never scandir order. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_lifecycle.py::Ledger`, `tests/test_projections.py::BindLedger::test_records_and_adopts`, `tests/test_lifecycle.py::ProjectionLifecycle::test_read_only_commands_leave_bytes` | unit + integration | A schema-1 file is read as is. Ledger writers persist schema 2 with the region adopted and `files` unchanged. A second run is byte-identical. status, list-installed and dry-run never rewrite. |
| AC-2 | `tests/test_projections.py::FileKinds`, `::JsonKeys`, `::TomlTables`, `::BindLedger::test_unbind_restores_crlf_bytes` | unit | For each kind, on greenfield and existing LF/CRLF fixtures, only owned names change, and removal restores the exact pre-apply bytes. |
| AC-3 | `tests/test_projections.py::Registry::test_prefix_refused`, `::FileKinds::test_refusals`, `::JsonKeys::test_refusals`, `::TomlTables::test_refusals` | unit | An unrecorded existing name, a missing `sdlc-` prefix, bad markers, duplicate keys, JSONC, dotted-key TOML and an escaping link each exit non-zero with reason and procedure, and every byte, install-state included, is unchanged. |
| AC-4 | `tests/test_lifecycle.py::ProjectionLifecycle`, `tests/test_projections.py::BindLedger::test_agent_filter` | integration | list-installed reports the four statuses. upgrade refreshes stale and re-creates missing. repair re-creates missing only. A modified projection is never changed, and unbind keeps and lists one. Agent runs write no human-owned or locked target and print the human command. |
| AC-5 | `tests/test_bindings.py` (unchanged), `tests/test_cli.py::CliSurface::test_registry_0035`, `tests/test_lifecycle.py::Uninstall`, `tests/test_projections.py::Boundaries`, `Makefile::check`, `bin/sdlc validate --all --ci --base main` | regression | 0033 behavior without `.aiops/`, the 23 commands, uninstall unchanged, no diff in core, guards, corpus or protected-paths, and both repository checks at zero errors. |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-17 | S7 | Spec R-11's last bullet (adding `bind`/`unbind` to the install-state description in `defaults/protected-paths` and its mirror) is not done. | That text is quoted in the G-FILE-04 block message recorded in corpus entry `074-init`. Changing it changes the 911-decision corpus, which the intent puts out of scope. Decided at plan time by zoujagger. | plan |
| 2026-12-17 | S5 | `tests/test_bindings.py` changed: `BindingCLI.setUp` clears `CLAUDECODE`/`CLAUDE_CODE_CHILD_SESSION` for the test (no assertion changed). | Those 0033 tests are a human's runs. Run by `make check` inside an agent session, the stricter agent check (spec R-11, decision 1) refused the `bind` of `test_unbind_removes_only_requested_harness_and_preserves_user_text`, whose bare `.aiops/` holds the read-only lock. `RepoCase` already clears the same markers. | this commit |
| 2026-12-18 | S2, S5 (review round 1) | `projections.validate_entry`/`validate_ledger` added: `remove()` (and so `unbind`, before any write, its adoption save included) refuses a recorded entry with an unknown kind or harness, a path outside the root, a symlinked parent, or a name without `sdlc-` (an md-region outside the guidance files); `status()` reports such an entry `modified` without reading it. Tests: `LedgerTamper`, `LedgerTamperCli`, `EditedMarkdown` in `tests/test_projections.py`. | Review H-1 (a tampered install-state let `unbind` delete outside the root, through a symlinked parent, or an unprefixed file) and L-2 (no ledger-mode test for an edited Markdown section). | fix(0035) commit |
| 2026-12-18 | S2, S5 (review round 2) | `projections._validate_owner` checks the removal metadata (`created_dirs` a proper ancestor of the entry's path, newline-only `seps` for recorded tables, `created_parents` a proper prefix of a recorded key, whitespace-only `empty_inner`, boolean `created_file`); non-dict entries and owners are refused wherever the ledger is read (`validate_ledger`, `_owners`, `adopt_regions`, `lifecycle._desired_projections`); `TomlKind.delete` gains a postcondition. Known gaps for L-1, L-3, the check-then-write gap and a non-object `projections` in `docs/architecture.md`. Tests first, in their own commit: `LedgerMetadataTamper`, `LedgerMalformedCli`. | Review round 2: R2-1 (HIGH, a tampered `seps` deleted user TOML), R2-2 (MEDIUM, `created_dirs` removed a directory outside the root), R2-3, R2-4 (LOW). | test(0035) then fix(0035) commits |
