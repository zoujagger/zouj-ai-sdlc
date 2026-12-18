---
id: 0035
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: fb46f3dc4033a53b5a64ed65bfb0534a67fc5500
score: 79/100
reviewers: code-reviewer, security-reviewer, verifier (roles played inline by the implementing session, not fresh-context)
created: 2026-12-18
---

# Review: Non-destructive projection engine and install-state ledger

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

## Fixes since this review (awaiting round 2)
`baa7a92`, `fix(0035): re-validate ledger entries before remove/status`, addresses required changes 1, 2 and 4.
**This round-1 verdict and score stand until a new review pass.** That pass should be fresh-context: these fixes were
written by the session that wrote the code and this review.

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
