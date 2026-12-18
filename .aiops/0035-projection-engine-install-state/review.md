---
id: 0035
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: d9420e3e56788e3bbde924ae670db8784b9dc017
score: 93/100
reviewers: code-reviewer, security-reviewer (rounds 2 and 3: fresh-context subagents); verifier (the implementing session)
created: 2026-12-18
---

# Review: Non-destructive projection engine and install-state ledger

## Round 3 (fresh-context): PASS, 93/100 at `d9420e3`
A fresh-context reviewer (a subagent given only the intent folder, ADR 0008, the architecture doc, the branch and the
checklist, told to treat the fix notes as claims) reviewed the round-2 fixes `d9ef954` and `5d8976a`. The implementing
session reran `make check` and `validate`, and reproduced LOW-1 and LOW-3 through the CLI.

**Test-first is visible in git.** At `d9ef954` (tests only) the new classes `LedgerMetadataTamper` and
`LedgerMalformedCli` fail: 41 failures and 2 errors, checked in a separate worktree. At HEAD they pass.

### Round-2 findings at HEAD
- **R2-1 HIGH (a tampered `seps`): closed.**
  - `_validate_owner` requires newline-only separators for recorded tables, and `TomlKind.delete` re-checks each one.
  - `_removed_only_owned` is a postcondition: every removed piece is an owned span or newlines, the lengths add up,
    and no owned table is left.
  - Through the CLI, `unbind` exits 1 with no byte changed, and `list-installed` reads `modified`.
  - The engine's own metadata round-trips byte for byte, LF and CRLF.
- **R2-2 MEDIUM (`created_dirs`): closed for paths outside the root and through symlinks.** Absolute paths, `../`, `.`,
  `a/../b`, non-ancestors and the `sdlc-a` vs `sdlc-ab/x` prefix trick are refused. A residual inside the root is
  LOW-1.
- **R2-3 LOW:** the requested checks are in place. Its original example is still possible: LOW-2.
- **R2-4 LOW:** non-dict entries and owners are refused cleanly in `list-installed`, `unbind`, `repair` and `upgrade`.
  `bind` keeps two gaps, LOW-3 and LOW-4.
- **Other owner fields:** none can be abused through `delete()`. `file` reads `sha256`, `symlink` reads `target` and
  unlinks only the link, an `md-region` must be a guidance target, and `version`/`adopted` are never read.

### Round-3 findings (none blocking)
- **[LOW] LOW-1 `projections.py` `remove` → `_rmdirs`: a tampered entry can remove a user's empty directory inside the
  root.** The directory needs no `sdlc-` in its name. Reproduced here: with an empty `keep/` and
  `{"keep/sdlc-gone": {"kind": "file", "owners": {"codex": {"sha256": "0", "created_dirs": ["keep"]}}}}`,
  `sdlc unbind codex` exits 0 and `keep/` is gone, though the entry reads `missing`. Fix: remove `created_dirs` only
  for a target this run deleted.
- **[LOW] LOW-2 `JsonKind.delete`: R2-3's own example still works.**
  - `{"user": {"sdlc-x": 1}}` with `created_parents: [["user"]]` is valid, since `user` is above a recorded key;
    `remove()` leaves `{}`.
  - With `created_file: true`, a JSON or TOML file holding only owned content and whitespace is unlinked.
  - It is bounded to objects holding only empty objects, and to files left empty.
  - Fix: record it under "Left open by 0035" and in ADR 0008's Consequences. Their "at worst … an `sdlc-` name"
    understates LOW-1 and LOW-2.
- **[LOW] LOW-3 `projections.py` `_owners`: `sdlc bind` gives a traceback on an owner that isn't a dict.** Reproduced
  here: with `AGENTS.md`'s owners `{"codex": "x"}` and an edited section, `sdlc bind codex` exits 1 with
  `AttributeError` and writes nothing. `_owners` checks the entry and `owners`, not each owner. Fix: require each owner
  to be a dict, and add a `bind` case to `LedgerMalformedCli`.
- **[LOW] LOW-4 `_owners`' `entry.get("owners", {})`: an entry without `owners` passes it, then `_record` raises
  `KeyError`.** With `{"AGENTS.md": {"kind": "md-region"}}` and no region in the file, `sdlc bind codex` writes the
  region, then exits 1 with `bind refused: 'owners'`: no procedure, and the ledger isn't updated. Only the engine's
  own region is written. Fix: drop the default.
- **[LOW] LOW-5, latent: a shared JSON/TOML target created by two harnesses isn't fully restored in one unbind order.**
  `created_file`/`created_dirs` stay with the first owner. It can't be reached in 0035, since `desired()` returns only
  `md-region`, and two harnesses in `AGENTS.md` round-trip in both orders. Fix before 0036 adds such targets.
- **[LOW] Carried over:** L-1, L-3 and the check-then-write gap are under "Left open by 0035", accurately.
- **[INFO]** The fix's tests lack R2-3's original example and a `bind` case with a non-dict owner.

### Round-3 spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | `tests/test_lifecycle.py::Ledger`, `tests/test_projections.py::BindLedger::test_records_and_adopts`, `tests/test_lifecycle.py::ProjectionLifecycle::test_read_only_commands_leave_bytes`; `lifecycle.migrate`/`require_writable` |
| AC-2 | ✅ met | `test_projections.py::FileKinds`, `::JsonKeys::test_round_trip_on_every_fixture`, `::TomlTables::test_round_trip`, `::LedgerMetadataTamper::test_valid_metadata_still_removes`, `::BindLedger::test_unbind_restores_crlf_bytes` (LOW-5 is latent) |
| AC-3 | ✅ met | `::LedgerTamper`, `::LedgerTamperCli`, `::LedgerMetadataTamper::{test_remove_refuses_with_zero_writes, test_status_reports_modified, test_toml_delete_postcondition}`, `::LedgerMalformedCli`, and the plan-time refusal tests; `validate_entry`/`_validate_owner`. A malformed ledger isn't among AC-3's cases, so LOW-3 and LOW-4 don't fail it |
| AC-4 | ✅ met | `test_lifecycle.py::ProjectionLifecycle`, `::BindLedger::test_agent_filter`, `::EditedMarkdown`; invalid entries read `modified` and are kept by `upgrade`/`repair` |
| AC-5 | ✅ met | `make check` at `d9420e3`: 1,119 tests OK, exit 0. `bin/sdlc validate --all --ci --base main`: 34 intents, 0 errors. `test_cli.py::CliSurface::test_registry_0035`, `::BindLedger::test_without_aiops_matches_0033`, `::Boundaries::test_protected_paths_untouched`. The boundary diff (`core/`, `guards/`, `resources/`, `adapters/`, `hooks/`, the corpus, `defaults/protected-paths`) is empty |

### Round-3 score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met; LOW-5 latent |
| Security | 25 | 23 | No HIGH or MEDIUM; LOW-1 and LOW-2 bounded to empty directories and empty-object or empty-file content |
| Test quality & test-first | 20 | 18 | Red visible in git at `d9ef954`; R2-3's original example and the `bind`-owner case not covered |
| Plan conformance | 10 | 10 | The Deviation log matches the diff |
| Maintainability | 5 | 4 | `projections.py` is large (1,496 lines) |
| **Total** | 100 | **93** | **PASS** |

### Recommended follow-ups (none blocking)
1. Make `_owners` strict (LOW-3, LOW-4), with a `bind` case in `LedgerMalformedCli`.
2. Remove `created_dirs` only for a target the run deleted, or record LOW-1 under "Left open by 0035".
3. Record LOW-2 in the Known gaps and in ADR 0008's Consequences.
4. Fix LOW-5 before 0036 adds JSON or TOML targets.

The merge is the human's decision.

---

# Round 2 (history)

## Round 2 (fresh-context): CHANGES_REQUESTED, 79/100 at `b5413da`
A fresh-context reviewer (a subagent given only the intent folder, ADR 0008, the branch and the checklist) reviewed
the round-1 fix `baa7a92`. The implementing session then reran its reproductions against the CLI and confirmed each
one.

The fix closes every case round 1 reproduced. But H-1 isn't fully closed: `validate_entry` checks each entry's kind,
harness, path and names, not the extra owner fields that `remove()` and each kind's `delete()` act on (`seps`,
`created_dirs`, `created_parents`, `empty_inner`, `created_file`). A tampered install-state can still make
`sdlc unbind` delete user content, or act outside the root, while exiting 0.

### Round-2 findings
- **[HIGH] R2-1 `lib/sdlc_engine/projections.py` `TomlKind.delete`: a tampered `seps` value deletes user TOML.**
  - **Problem.** The recorded separator is stripped from the text before the owned table with no check on its
    content; the only postcondition is that the result is TOML the scanner can classify.
  - **Reproduction, confirmed through the CLI.** `c.toml` is `[user]\nkey = "precious"\n\n[sdlc-x]\na = 1\n`, and
    the ledger records `seps: {"sdlc-x": "[user]\nkey = \"precious\"\n\n"}` with the table's true hash.
    `sdlc unbind codex` exits 0 and leaves `c.toml` empty; with `created_file: true` it would unlink the file.
    `status()` reads `current`.
  - **Fix.** In `validate_entry`, each `seps` value must match `^(\r?\n){0,2}$` and its key must be a recorded
    name. In `delete`, add a postcondition: the new text equals the old text minus the owned spans and at most a
    newline-only separator each; otherwise refuse.
- **[MEDIUM] R2-2 `projections.py` `remove()`/`_rmdirs`: `created_dirs` isn't validated.**
  - **Problem.** `Path(root) / "/abs/dir"` is `/abs/dir`, and `../x` also escapes.
  - **Reproduction, confirmed through the CLI.** An entry whose `created_dirs` names an empty directory outside the
    repo makes `sdlc unbind codex` exit 0 and remove that directory. Only empty directories can be removed, but it
    breaks R-5 ("never writes outside the root").
  - **Fix.** Each `created_dirs` item passes `_parts`, is a proper ancestor of the entry's path, and has no symlinked
    component. Re-check this in `_rmdirs`.
- **[LOW] R2-3 `JsonKind.delete`: `created_parents` isn't validated.** A tampered entry can remove a user's parent
  object once it holds only empty objects (`"user": {"sdlc-x": 1}` loses `user`). The `strip()` postcondition bounds
  it to such objects. Fix: each item must be a proper prefix of a recorded name. Also require `created_file` to be a
  bool and each `empty_inner` value to be whitespace only.
- **[LOW] R2-4 a ledger entry that isn't a dict crashes the commands.** `["codex"]` as an entry gives `AttributeError`
  and a traceback (exit 1) in `list-installed`, `unbind`, `repair` and `upgrade --dry-run`, at `validate_ledger`,
  `lifecycle._desired_projections`, `run_unbind`'s path list and `adopt_regions`. It fails closed (install-state bytes
  unchanged, confirmed), but names no reason or procedure, and `list-installed` doesn't report `modified`. Fix:
  `isinstance` guards at those sites.
- **[LOW] R2-5 test-first for `baa7a92` can't be checked from git.** Tests and code share the commit; the red run is
  the implementer's record.
- **[LOW] carried over.** L-1 (no adoption notice), L-3 (a shared `file` path reported as removed) and the
  check-then-write gap (now also between `validate_entry` and `delete`). They are acceptable as LOWs, but should go
  into plan.md's Deviation log or the Known gaps of `docs/architecture.md`, not only into this review.
- **Checked and holding:**
  - `../`, absolute paths, backslashes, `./`, a trailing `/` and `SDLC-` case variants are refused;
  - a symlinked parent directory is refused;
  - a symlink as the last path component reads as `missing` for every kind, so nothing outside the root is read or
    deleted;
  - `remove(paths=["README.md"])` is refused;
  - an unknown kind or harness, an owner that isn't a dict, and an md-region outside `AGENTS.md`/`GEMINI.md` are
    refused;
  - `run_unbind` validates before the adoption save;
  - `status()` reports invalid entries as `modified` without reading them;
  - `upgrade`/`repair` apply only the plugin's own projections, planned through `check`/`_confined`;
  - the four changed modules parse as Python 3.9.

### Round-2 spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | `test_lifecycle.py::Ledger::*`, `test_projections.py::BindLedger::test_records_and_adopts`, `test_lifecycle.py::ProjectionLifecycle::{test_read_only_commands_leave_bytes, test_repair_and_upgrade_adopt_0033_regions}` |
| AC-2 | ✅ met | `test_projections.py::FileKinds`, `::JsonKeys::test_round_trip_on_every_fixture`, `::TomlTables::{test_round_trip, test_replace_in_place_keeps_user_tables_after_it}`, `::BindLedger::test_unbind_restores_crlf_bytes` |
| AC-3 | ⚠️ partial | The plan-time refusals and round 1's cases hold (`LedgerTamper`, `LedgerTamperCli`); a tampered `seps` or `created_dirs` still drives removal of user content, or an action outside the root, without a refusal (R2-1, R2-2) |
| AC-4 | ✅ met | `test_lifecycle.py::ProjectionLifecycle::*`, `test_projections.py::BindLedger::test_agent_filter`, `::EditedMarkdown::test_bind_regenerates_upgrade_and_repair_keep` |
| AC-5 | ✅ met | `make check` at `b5413da`: 1,112 tests OK, exit 0. `bin/sdlc validate --all --ci --base main`: 34 intents, 0 errors. `test_cli.py::CliSurface::test_registry_0035`, `BindLedger::test_without_aiops_matches_0033`, `Boundaries::test_protected_paths_untouched`. `git diff --name-only main...HEAD` is empty for `core/`, `guards/`, `resources/`, the corpus and `defaults/protected-paths` |

### Round-2 score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 35 | AC-3 partial |
| Security | 25 | 15 | R2-1 HIGH (a tampered `seps` deletes user data); R2-2 MEDIUM (`created_dirs` acts outside the root) |
| Test quality & test-first | 20 | 16 | The fix's tests don't cover owner fields or non-dict entries; the red run isn't visible in git |
| Plan conformance | 10 | 9 | Deviations logged |
| Maintainability | 5 | 4 | |
| **Total** | 100 | **79** | CHANGES_REQUESTED: below 80, a HIGH open, AC-3 not met |

### Required for round 3
1. In `validate_entry`, check every owner field that `remove()`/`delete()` use:
   - `created_dirs`: confined, a proper ancestor of the entry's path, with no symlinked component;
   - `seps`: newline-only, with keys among the recorded names;
   - `created_parents`: a proper prefix of a recorded name;
   - `empty_inner`: whitespace only;
   - `created_file`: a bool;
   - the entry and its owners: dicts, guarded at every site that reads the ledger.
2. Add a postcondition to `TomlKind.delete`: only owned spans and newline-only separators are removed.
3. Add `LedgerTamper`/`LedgerTamperCli` cases for each, run red before the fix.
4. Record L-1, L-3 and the check-then-write gap in plan.md's Deviation log or the Known gaps of
   `docs/architecture.md`. Keep ADR 0008 and the threat-model row accurate.

### Fixes after round 2 (reviewed in round 3 above)

- **`d9ef954` `test(0035): add round-2 ledger metadata tamper tests`** (tests only; red before the fix: 35 failures and
  2 errors, plus 6 for the guidance-entry case added before its fix):
  - `tests/test_projections.py::LedgerMetadataTamper`: 19 tampered owners (bad `seps`, `created_dirs`,
    `created_parents`, `empty_inner` and `created_file`, and non-dict entries and owners), each refused by `remove()`
    with zero writes and reported `modified` by `status()`;
  - `test_valid_metadata_still_removes`: the engine's own metadata still round-trips;
  - `test_toml_delete_postcondition`;
  - `::LedgerMalformedCli`: no traceback in `list-installed`, `unbind`, `bind`, `repair` or `upgrade`, and
    install-state bytes unchanged; the round-2 `seps` reproduction refused through `sdlc unbind`.
- **`5d8976a` `fix(0035): validate ledger removal metadata and non-dict entries`:**
  - R2-1 and R2-3: `projections._validate_owner` checks every removal field, and `TomlKind.delete` gets a
    postcondition (only owned spans and newline separators are removed);
  - R2-2: each `created_dirs` item must be a plain relative path and a proper ancestor of the entry's path, which the
    parent walk has already checked for links;
  - R2-4: non-dict entries and owners are refused in `validate_ledger`, `_owners`, `adopt_regions` and
    `lifecycle._desired_projections`, with a reason and a procedure;
  - the carried-over LOWs, and a `projections` value that isn't an object (read as an empty ledger, which only
    narrows), are recorded under "Left open by 0035" in `docs/architecture.md`'s Known gaps; the threat-model row
    describes the checks;
  - plan.md's Deviation log has the round-2 row.
- **Verification at `5d8976a`:**
  - `make check`: 1,119 tests OK, exit 0;
  - `bin/sdlc validate --all --ci --base main`: 34 intents, 0 errors;
  - `ruff check` clean, and `projections.py` and `lifecycle.py` parse as Python 3.9;
  - `git diff --name-only main` names nothing under `core/`, `guards/`, `resources/`, the corpus or
    `defaults/protected-paths`;
  - the reviewer's three CLI reproductions now exit 1 with nothing written.

---

# Round 1 (history)

## Summary
The branch adds `lib/sdlc_engine/projections.py`, install-state schema 2 with a `projections` ledger, and ledger-aware
`bind`, `unbind`, `upgrade`, `repair` and `list-installed`. The write path is careful and well tested: every
projection is planned through the `sdlc-` rule and `_confined` before any write, and the JSON and TOML splices
round-trip byte for byte. The removal path is not. `remove()` and `status()` trust each recorded ledger entry
without re-checking its path or name, so a tampered `install-state.json` makes `sdlc unbind` delete a file outside
the repository, behind a symlinked parent directory, or without the `sdlc-` prefix (reproduced below). That
contradicts spec R-5/R-6, the spec's "Ledger as a deletion primitive" mitigation, ADR 0008 and the threat-model row
the branch adds. **CHANGES_REQUESTED**: one HIGH finding, and AC-3 is only partly met.

Review method: these roles were played inline by the implementing session against the intent folder, ADR 0008 and
`git diff main...HEAD`, not by fresh-context personas. A fresh-context pass is recommended for round 2.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_lifecycle.py::Ledger` (a schema-1 file read as is, schema 2 saved sorted and idempotent, a future schema refused by `repair` and `upgrade`); `tests/test_projections.py::BindLedger::test_records_and_adopts` (a 0033 region adopted, schema 2, second run byte-identical); `tests/test_lifecycle.py::ProjectionLifecycle::test_read_only_commands_leave_bytes` (`list-installed`, `status` and both `--dry-run`s leave install-state bytes unchanged). `lib/sdlc_engine/lifecycle.py` `migrate`/`require_writable`. |
| AC-2 | ✅ met | `tests/test_projections.py::FileKinds`, `::JsonKeys::test_round_trip_on_every_fixture` (6 layouts × 3 name sets, LF and CRLF), `::TomlTables::test_round_trip` (comments, multi-line strings holding `[x]` lines, CRLF, an empty file, no final newline, with a `tomllib` oracle), `::BindLedger::test_unbind_restores_crlf_bytes`. The extra probes in this review (10 TOML and 14 JSON edge cases) all restored the original bytes, or were refused. |
| AC-3 | ⚠️ partial | When planning, every listed refusal holds with zero bytes changed (`Registry`, `FileKinds::test_refusals`, `JsonKeys::test_refusals`, `TomlTables::test_refusals`, `BindLedger::test_malformed_markers_refused_without_writes`). On removal, a recorded name without `sdlc-`, or a recorded path that escapes the root, is not refused: it is deleted (finding H-1). |
| AC-4 | ✅ met | `tests/test_lifecycle.py::ProjectionLifecycle` (the four statuses; `repair` re-creates missing only; `upgrade` refreshes stale and keeps modified; agent runs list the human command; `unbind` keeps and lists a modified file); `tests/test_projections.py::BindLedger::test_agent_filter` (state 1 refuses `bind` and `unbind` under `CLAUDECODE=1`; EXECUTION allows them). |
| AC-5 | ✅ met | `make check`: 1,107 tests OK (exit 0) at the implementation commit. `bin/sdlc validate --all --ci --base main`: 34 intents, 0 errors. `tests/test_cli.py::CliSurface::test_registry_0034` and `::test_registry_0035` (23 commands, no new options); `tests/test_lifecycle.py::Uninstall` unchanged and passing; `BindLedger::test_without_aiops_matches_0033`; `tests/test_projections.py::Boundaries`. `git diff --name-only main...HEAD` touches no `defaults/`, `core/`, `guards/`, `adapters/`, `hooks/`, `tests/fixtures/` or `resources/` path. Hook cold start: median 24.1–24.2 ms over three runs of 20 (< 25 ms), with no new module imported by `adapters.claude_code`. |

### The three points flagged after implementation
- **a. `bind` builds install-state when `.aiops/` has none.** `projections.Ledger.__init__` calls
  `lifecycle.adopt(root)`, the same call `cmd_repair` and `cmd_upgrade` make, and `require_writable` runs before any
  write. This is correct, and covered by `BindLedger::test_records_and_adopts` (its `RepoCase` fixture has `.aiops/`
  and no install-state). Unlike `repair`, `bind` doesn't say that it adopted the scaffold: finding L-1.
- **b. Edited Markdown sections.** A probe confirms the designed split: after an edit inside the codex section,
  `status` reads `modified`, `bind`'s plan is `replace` (0033's behavior), and `lifecycle.plan_projections` returns it
  as kept for `upgrade` and `repair`. Neither branch has a ledger-mode test of its own (the `modified` lifecycle tests
  use the `file` kind): finding L-2.
- **c. Python 3.9.** `projections.py`, `bindings.py`, `lifecycle.py` and `cli.py` parse with
  `ast.parse(..., feature_version=(3, 9))`. There is no `X | Y` annotation, `match`, `removeprefix` or `zip(strict=)`.
  `tomllib` is imported only in `tests/test_projections.py`, behind `try/except ImportError`. Only the dataclass
  options available in 3.9 are used (`frozen`, `field`). No 3.9 interpreter was available locally: CI's matrix is the
  runtime proof.

## Security
- **[HIGH] `lib/sdlc_engine/projections.py` `remove()` and `status()`: recorded ledger entries aren't re-validated.**
  - **Problem.** `remove()` calls `impl.state` and `impl.delete` on `Path(root) / path` for every recorded path. It
    never passes the path through `_parts`/`_confined` or checks the recorded names against the `sdlc-` rule;
    `status()` reads the same paths. `FileKind.delete` unlinks, `JsonKind`/`TomlKind`/`MdKind.delete` rewrite the
    file, and none of them checks the path.
  - **Reproduced in this review**, `projections.remove(root, "codex", ledger, save)`:
    1. `{"../outside/victim.txt": {"kind": "file", "owners": {"codex": {"sha256": <its hash>}}}}` deleted a file
       outside the root.
    2. `sdlc-dir/victim.txt`, with `sdlc-dir` a symlink to a directory outside, deleted the target through the link.
    3. `README.md` with its hash recorded (no `sdlc-` component) was deleted.
  - **Exploit path.** Anything that can write install-state (an interpreter write, the known `python -c` gap, or a
    merged PR that slips past CODEOWNERS) plants an entry; the human's next `sdlc unbind <h>` deletes or rewrites the
    target. The deletion needs the target's hash, so the attacker must be able to read the file. `upgrade` and
    `repair` don't delete, and their writes go through `plan()` → `_confined`, so they are safe.
  - **Why it matters.** This breaks spec R-5 ("never follows a symlink in a parent directory or writes outside the
    root"), R-6, the spec's flag "Ledger as a deletion primitive" ("a recorded name must still carry the `sdlc-`
    prefix … paths are confined to the root with no link following"), ADR 0008 ("The ledger grants nothing") and the
    `docs/architecture.md` threat-model row this branch adds.
  - **Fix.** Before any read or delete, validate each recorded entry as its kind's spec would be:
    - `_parts(path)`;
    - no symlinked parent (the `_confined` walk);
    - the `sdlc-` rule against the recorded names, or, for `md-region`, the path is one of `guidance_targets()`;
    - the kind is known.

    In `remove()`, refuse the whole command before any write (ProjectionRefused, exit 1, the entry named, the
    procedure "remove the entry from install-state by hand"). In `status()`, report such an entry as `modified`, so
    `upgrade` and `repair` never touch it. Add the three reproductions above as tests.
- **[LOW] `projections.py` `_confined` then write: a time-of-check gap.** A symlink swapped into a parent directory
  between the check and `mkdir(parents=True)` / `atomic_write` would be followed. This is the residual the
  local-guard model already accepts (`cli.write_file`'s directory-fd walk avoids it for the scaffold). Optional: write
  projections through `cli.write_file`'s `O_NOFOLLOW` walk.
- **Checked and sound:**
  - the agent write check in states 1–3 (`_blocked` runs before any write in `run_bind`/`run_unbind`, including
    adoption; `plan_projections` feeds `upgrade`/`repair`'s human list);
  - the `sdlc-` rule at plan time (`check()`);
  - symlink-target escapes (lexical `normpath` refusal);
  - per-target ledger saves (`apply()` calls `save` after each write, and `FileKinds` counts two saves for two
    targets);
  - JSON and TOML refusals (duplicate keys, JSONC, BOM, a non-object root, dotted/inline/array-of-tables conflicts,
    unclassifiable lines, invalid UTF-8; the post-splice re-parse check);
  - a future schema is never overwritten (`require_writable` in `save`, `record`, `repair`, `upgrade` and `Ledger`).

## Plan conformance
- **Steps.** S1–S7 are done and ticked. The files changed are the ones the plan names.
- **Deviation 1 (plan time):** `defaults/protected-paths` and its mirror are untouched. Verified: `git diff
  --name-only main...HEAD -- defaults lib/sdlc_engine/resources` is empty, so G-FILE-04's message and corpus entry
  `074-init` are unchanged.
- **Deviation 2 (S5):** `tests/test_bindings.py` changed only `BindingCLI.setUp`/`tearDown`: a `patch.dict` that
  clears `CLAUDECODE` and `CLAUDE_CODE_CHILD_SESSION`, with no assertion changed. Verified in the diff. It is
  justified: those tests stand for a human's run, and `RepoCase` clears the same markers.
- **R-7 reading.** The plan's Approach records that `init` and `setup` also write schema 2, and the code does so
  (`record()`).
- **Out of scope.** Nothing shipped that the plan doesn't cover. `uninstall`'s code is unchanged; `docs/lifecycle.md`
  now says it doesn't remove projections.

## Test-first evidence
Tests and code share one commit (`fb46f3d`), so git alone can't show the order. The implementing session ran each
step's tests red before the code:

| Step | Red run before the code |
|---|---|
| S1 | `test_lifecycle.Ledger` + `InstallState`: 2 failures, 3 errors (no `migrate`/`require_writable`, schema 1) |
| S2 | `test_projections`: 9 errors (module missing) |
| S3 | `JsonKeys`: 6 failures, 21 errors |
| S4 | `TomlTables`: 11 failures, 7 errors |
| S5 | `BindLedger`: 4 failures, 3 errors |
| S6 | `ProjectionLifecycle`: 4 failures, 1 error |
| S7 | `test_registry_0035` and `Boundaries` passed when written (pins of existing behavior, not red-first) |

The first full `make check` then failed once, on the S7 test's own skip reason (`test_core.Hygiene`), which was fixed
before the commit.

## Other findings
- **[LOW] L-1 `projections.Ledger`:** `bind`/`unbind` adopt the scaffold into a new install-state without saying so,
  where `repair` prints "No install state: adopting this repo…". The `"adopted": true` marker also stays in the file,
  as after `repair` (only `upgrade` pops it). Fix: print the same notice.
- **[LOW] L-2, tests:** no ledger-mode test that `bind` regenerates an edited Markdown section, or that
  `upgrade`/`repair` keep one; the probe above shows both behaviors.
- **[LOW] L-3 `remove()`:** a shared `file`/`symlink` path is reported as removed ("Unbound … from …") while it stays
  on disk for the other owner.
- **[INFO] Maintainability:** `projections.py` is 1,368 lines. The harness is passed to `state`/`delete` as an
  injected `_harness` key in the owner dict, not as a parameter. Consider a `projections/` package (one module per
  kind) when 0036 adds the first real targets.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | AC-1, 2, 4 and 5 met; AC-3 partial (removal path) |
| Security | 25 | 15 | H-1: deletion outside the root, through a symlinked parent, and of unprefixed names from a tampered ledger; the write path is sound |
| Test quality & test-first | 20 | 17 | Red runs recorded for S1–S6; the S7 pins weren't red; no tamper or edited-Markdown lifecycle tests |
| Plan conformance | 10 | 9 | Both deviations logged and verified; one test file the plan said would stay unchanged |
| Maintainability | 5 | 4 | Clear per-kind classes; a large single module; the `_harness` injection |
| **Total** | 100 | **79** | CHANGES_REQUESTED: a HIGH finding, and AC-3 isn't fully met |

## Required changes (round 2)
1. H-1: validate every recorded entry (relative path, no symlinked parent, the `sdlc-` rule or a guidance target,
   a known kind) before `remove()` reads or deletes it (refuse, exit 1, no write), and before `status()` reads it
   (report `modified`). Add the three reproductions as tests in `tests/test_projections.py`.
2. L-2: add ledger-mode tests for an edited Markdown section (`bind` regenerates it; `upgrade`/`repair` keep it).
3. Optional: L-1's adoption notice, L-3's wording, and writing projections through `cli.write_file`'s no-follow walk.
4. Log the round-2 changes in plan.md's Deviation log and rerun `make check` and
   `bin/sdlc validate --all --ci --base main`.

## Fixes after round 1 (reviewed in round 2 above)
`baa7a92`, `fix(0035): re-validate ledger entries before remove/status`, addresses required changes 1, 2 and 4.
Round 2 (above) found that this fix doesn't validate the owner fields `remove()` acts on.

- **H-1.** `projections.validate_entry`/`validate_ledger` check each recorded entry before it is read or deleted:
  - a known kind and harnesses;
  - a plain relative path inside the root;
  - no symlinked parent directory;
  - the `sdlc-` rule on its recorded names (an md-region must be a guidance target).

  `remove()` validates every entry the harness owns before its first change. `run_unbind` validates before any write,
  the adoption save included, so `sdlc unbind` exits 1 with the entry named, the procedure, and zero writes.
  `status()` reports an invalid entry as `modified` without reading it, so `upgrade` and `repair` keep it.
- **Tests (red before the fix: 15 failures, 1 error):**
  - `tests/test_projections.py::LedgerTamper`: the three reproductions, plus an unknown kind, a JSON key and a TOML
    table without `sdlc-`, and an md-region outside the guidance files; each refused with zero writes and reported
    `modified`;
  - `::LedgerTamperCli`: `sdlc unbind` exits 1 with every byte unchanged, and `list-installed` reads `modified`.
- **L-2.** `tests/test_projections.py::EditedMarkdown`: `list-installed` reads `modified`, `repair --yes` and
  `upgrade --yes` keep the edit (`kept AGENTS.md (codex)`), and `bind` regenerates the section. This passed when
  written: it pins existing behavior.
- **Not addressed (optional, LOW):** L-1 (adoption notice), L-3 (wording for a shared path) and the time-of-check gap.
- **Verification at `baa7a92`:**
  - `make check`: 1,112 tests OK, exit 0;
  - `bin/sdlc validate --all --ci --base main`: 34 intents, 0 errors;
  - `ruff check` clean, and `projections.py` parses as Python 3.9;
  - `git diff --name-only main` names nothing under `core/`, `guards/`, `resources/`, the corpus or
    `defaults/protected-paths`;
  - plan.md's Deviation log records the round-2 change.
