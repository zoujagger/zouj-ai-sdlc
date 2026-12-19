---
id: 0038
title: Gemini CLI projections and residual 0037 LOW follow-ups
status: Approved
spec: ./spec.md
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T10:46:16Z
approved-via: cli
approved-sha256: 697ef23c1f97bda1124dad0f57bead27769d6c605c875d3013588715783d5e52
---

# Plan: Gemini CLI projections and residual 0037 LOW follow-ups

## Approach
The three LOWs come first. Each is small and independent of `gemini`, and N-2 changes the planning code that S6's
upgrade tests then exercise with a third owner. `gemini` follows in two steps: first the mapping (R-1, R-2, R-4), then
the `GEMINI.md` pointer (R-3). The integration suite comes after them, then docs, then verification.

Existing code reused, none of it rewritten:
- `projections.desired()` (`lib/sdlc_engine/projections.py:624`) already renders every mapping whose `bind` names
  the harness (`_bound_mappings`, `projections.py:649`). Adding `gemini` to `agents.json` is the whole gemini change in
  code paths.
- `projections.apply()` records a co-owner on a `noop` (`projections.py:419`), and `FileKind.plan` holds the H-1
  refusal (`projections.py:236–243`), which S3 pins.
- `lifecycle._desired_projections` (`lib/sdlc_engine/lifecycle.py:350`) has three callers: `classify_projections`
  (`:371`), `plan_projections` (`:383`) and `list-installed`'s preview (`:465`). All three pass a root after S2.
- `canonical._runs_anything` (`lib/sdlc_engine/canonical.py:319`) and `_head` (`:335`), with the `interpreters` and
  `runners` lists of `schemas/agent.json`.
- `scripts/canonical.py --write` (`make canonical`) refreshes `lib/sdlc_engine/resources/canonical/`, and the
  `Packaged` parity test pins it.
- `tests/test_projection_integration.py`'s `Case`/`Round1Case` helpers (temporary git repo, `.aiops/`, user files,
  the patched `projections._version`).

Run time baseline: `tests/test_projection_integration.py` takes 10.7 s on main (WSL, 2026-12-19), so R-9's budget is
about 21 s.

## Steps
- [x] **S1**: N-1, refuse first-word wildcards and widen the interpreter list (R-6).
  - **`canonical._runs_anything`**, for every scope but `implementer`, returns True for:
    - a first word containing `*`;
    - any word containing `-exec`, `-execdir`, `-ok` or `-okdir`, or that matches one of them as a glob
      (`fnmatch.fnmatchcase(target, word)`, with only `*` special, since `PATTERN_OK_RE` admits no `?` or `[`);
    - a pattern whose first word's `_head` is `find` and that contains `*` anywhere.
  - **`schemas/agent.json`:** `interpreters` gains `py`, `pythonw`, `ipython`, `awk`, `gawk`, `mawk`, `nawk`, `rscript`
    and `julia`. `_head` lowercases, so `Rscript` matches.
  - The refusal message keeps R-13's form and names the new reasons: "a wildcard in the command word", "a `find`
    with a wildcard".
  - **Files:**
    - `lib/sdlc_engine/canonical.py` (modify);
    - `schemas/agent.json` (modify);
    - `tests/test_canonical.py` (modify).
  - **Test first:** `tests/test_canonical.py::Residual0037`, red before the change:
    - `test_first_word_wildcards`: `sh*`, `bash*`, `python3*`, `env*`, `sudo*`, `/bin/sh*`, `s*`, `*sh *` and `* x`
      are refused for `read-only`, `artifact-writer`, `docs-writer` and `test-writer`, and allowed for
      `implementer`;
    - `test_exec_family_and_find`: `find *-exec *`, `find . -ex* sh`, `find *` and `find . -name x*` are refused,
      and `git log*` is still allowed;
    - `test_more_interpreters`: `py *`, `pythonw *`, `ipython *`, `awk *`, `gawk *`, `Rscript *` and `julia *` are
      refused; `python3 scripts/check-bands.py*` is still allowed;
    - the real tree still validates with zero problems, and `scripts/canonical.py --check` exits 0 (37 plugin files
      in sync).
  - Covers: AC-3
- [x] **S2**: N-2, read harness names only from valid ledger entries (R-7).
  - **`lifecycle._desired_projections(root, ledger)`:** collects owners only from entries for which
    `projections.validate_entry(root, path, entry)` doesn't raise `ProjectionRefused`. Its three callers pass `root`.
    `list-installed` and `unbind` still report or refuse an invalid entry as today, since their checks run elsewhere.
  - **`docs/architecture.md`:** the install-state row of the threat model says again that the ledger only narrows:
    "harness names are read only from entries that pass these checks, so an invalid entry adds no file (0038)".
  - **Files:**
    - `lib/sdlc_engine/lifecycle.py` (modify);
    - `docs/architecture.md` (modify);
    - `tests/test_projection_integration.py` (modify).
  - **Test first:** `tests/test_projection_integration.py::LedgerHarnessNames`, red before the change:
    - `test_invalid_entry_plans_nothing`: the review's case, a ledger holding only
      `{"kind": "bogus", "owners": {"codex": {}}}`. `repair --dry-run` and `upgrade --dry-run` print no `+ project`
      line, and `list-installed` still shows the entry `modified`.
    - `test_valid_entry_plans_missing` (the positive control): a valid codex `AGENTS.md` md-region entry with no
      files. `repair --dry-run` plans the 28 codex files. This one is green before and after.
  - Covers: AC-4
- [x] **S3**: N-3, pin the shared-replace refusal (R-8).
  - Tests only: `FileKind.plan`'s H-1 branch is already in place.
  - **Files:** `tests/test_projections.py` (modify).
  - **Test first:** `tests/test_projections.py::SharedReplaceRefused`, with two owners (`codex`, `opencode`) of one
    recorded file, each with its sha on disk:
    - `test_co_owner_wants_other_bytes`: `projections._wants` is patched to return other bytes for the co-owner. A
      replace raises `ProjectionRefused` naming `opencode`. The file bytes, the ledger and the save count are
      unchanged.
    - `test_owner_shas_differ`: the two owners record different shas, one of them the disk's. The same refusal,
      nothing written.

    These pin existing behavior, so they're green on arrival. Their red run is the mutant: with the condition at
    `projections.py:240` replaced by `if False`, both fail. The mutant run and its output are recorded in the
    Deviation log (or in `review.md`), and the mutant is never committed.
  - Covers: AC-4
- [x] **S4**: `gemini` co-owns the `.agents/` projections (R-1, R-2, R-4).
  - **`canonical/harnesses/agents.json`:** `bind` becomes `["codex", "gemini", "opencode"]`. Then `make canonical`
    refreshes `lib/sdlc_engine/resources/canonical/harnesses/agents.json`.
  - **The no-`.aiops/` hint (0037 L-5)** follows from `desired()`, so it now covers `gemini` without code. The test
    proves it.
  - **Tests that pinned 0037's "gemini is guidance-only"** (in `HarnessProjections` and the integration `Messages`)
    are updated to the new expectation, as R-2 requires. Each update is named in the commit.
  - **Files:**
    - `canonical/harnesses/agents.json` (modify);
    - `lib/sdlc_engine/resources/canonical/harnesses/agents.json` (generated);
    - `tests/test_projections.py`, `tests/test_projection_integration.py` (modify).
  - **Test first:** red before the change.
    - `tests/test_projections.py::GeminiProjections::test_desired_gemini_equals_codex_files`: the `file` specs of
      `desired("gemini")` have the same paths and bytes as `desired("codex")`'s (28: 25 skills, 3 assets). None is
      under `.gemini/` or an agent path.
    - `tests/test_projections.py::GeminiProjections::test_bind_order_irrelevant_to_bytes`: rendering `agents.json`
      with and without `gemini` in `bind` gives identical files, so codex and opencode bytes can't move.
    - `tests/test_projection_integration.py::GeminiBind`:
      - `test_bind_gemini_after_codex`: the files are co-owned (`owners` = `codex`, `gemini`), the disk is
        untouched (mtime and bytes), and bind prints the counts;
      - `test_bind_gemini_alone`: it writes the 28 files;
      - `test_without_aiops_hint`: without `.aiops/`, bind is guidance-only and prints the hint.
  - Covers: AC-1
- [x] **S5**: The `GEMINI.md` pointer (R-3).
  - **`lib/sdlc_engine/resources/templates/bindings/gemini.md`** gains one paragraph before `{{HARNESS_GUIDANCE}}`:
    "The SDLC skills under `.agents/skills/sdlc-*/` call this repository's guidance file `AGENTS.md`. For Gemini CLI,
    that file is this one, `GEMINI.md`."
  - `templates/bindings/agents.md` and `defaults/harness-profiles.json` stay unchanged.
  - **Files:**
    - `lib/sdlc_engine/resources/templates/bindings/gemini.md` (modify);
    - `tests/test_bindings.py`, `tests/test_projection_integration.py` (modify).
  - **Test first:** red before the change.
    - `tests/test_bindings.py::GeminiPointer`:
      - `test_region_names_agents_md`: the rendered `gemini` section contains `AGENTS.md` and `GEMINI.md`;
      - `test_agents_template_unchanged`: the `claude`, `codex` and `opencode` sections don't contain the pointer.
    - `tests/test_projection_integration.py::GeminiPointerUpgrade::test_old_region_is_stale_then_refreshed`: a
      `GEMINI.md` holding user text plus a region rendered from the pre-0038 template. `list-installed` reports it
      `stale`, and `upgrade --yes` refreshes the region. The user text outside the markers is byte-identical.
  - Covers: AC-1
- [x] **S6**: The four-harness integration suite (R-5, R-9, Rollout & rollback).
  - **Fixtures:** `HARNESSES` becomes `("claude", "codex", "gemini", "opencode")`, and `USER_FILES` gains a user
    `GEMINI.md`.
  - **`BindUnbindOrders.test_every_order`** becomes two tests:
    - `test_paired_orders`: the 24 bind permutations, the i-th paired with the (i + 7) mod 24-th unbind permutation
      (a fixed offset, so each unbind order appears exactly once and none is paired with its own bind order), alternating LF and CRLF user files: 24
      runs.
    - `test_co_owner_product`: `codex`, `gemini` and `opencode`, every bind order × every unbind order: 36 runs.

    Both keep 0037's assertions: files equal their renderings after bind, a shared file's owners are exactly the
    bound co-owners, a file exists only while an owner is bound, and the final tree is byte-identical
    (`install-state.json` aside).
  - **`CoOwnedUpgrade`, `LifecycleOnProjections` and `MissingProjections`** gain `gemini` cases:
    - the version bump re-records all three owners;
    - a modified shared file is kept by `upgrade`, `repair` and `unbind gemini`, and reported `modified`;
    - `repair --yes` restores a deleted file with `gemini` alone, and with `gemini` and `codex`;
    - the guidance-only start (R-5): a ledger with only `gemini`'s `GEMINI.md` region. `upgrade --dry-run` lists
      28 `+ project` lines and writes nothing, `upgrade --yes` projects them, and a rerun says there is nothing to
      upgrade. With `codex` already bound, `gemini` is added as an owner and the disk isn't rewritten. An
      unrecorded user file is listed with `! not projected` and kept.
  - **Rollback:** `test_engine_without_gemini_in_bind`. `_bound_mappings` is patched to drop `gemini` (the engine
    before 0038), on a ledger where `gemini` co-owns the files. `list-installed` exits 0, and `unbind gemini`
    releases its ownership and removes its region; the codex files stay.
  - **Mutants**, run once and recorded:
    - dropping `gemini` from `bind` fails `GeminiBind` and the order tests;
    - reverting S2 fails `LedgerHarnessNames`.
  - **Timing:** the module's run time is measured and recorded. If it's over about 21 s, the paired run count is
    the knob, and the change is logged.
  - **Files:** `tests/test_projection_integration.py` (modify).
  - **Test first:** this step is integration coverage over S2, S4 and S5, declared as such. Its red evidence is the
    mutants above.
  - Covers: AC-2
- [x] **S7**: Docs.
  - **`docs/architecture.md`:**
    - the "Projection mappings" paragraph: `agents.json` is bound by `codex`, `gemini` and `opencode`;
    - "Left open by 0037": the `gemini` entry closed by 0038;
    - a "Left open by 0038" entry: options of an allowed command that run a program (`git --ext-diff`, a `make`
      recipe); Gemini sub-agents and `policy.toml`; the prose terms (for 0039–0040);
    - the threat-model row from S2.
  - **`README.md`:** the `bind` section says `gemini` gets the `.agents/skills/` skills and the `GEMINI.md` pointer.
  - **`CHANGELOG.md` `[Unreleased]`:** `gemini` projections, N-1, N-2 and N-3.
  - **Files:** `docs/architecture.md`, `README.md`, `CHANGELOG.md` (modify).
  - **Test first:** none (docs). `make check`'s doc checks run in S8.
  - Covers: AC-5
- [x] **S8**: Verify the boundaries.
  - `make check` passes, the 911-decision corpus included.
  - `bin/sdlc validate --all --ci --base main` reports 0 errors.
  - `git diff --name-only main -- lib/sdlc_engine/resources/` lists exactly `canonical/harnesses/agents.json` and
    `templates/bindings/gemini.md`.
  - `git diff --name-only main` lists nothing under `core/`, `guards/`, `adapters/`, `hooks/`, the corpus, or
    `defaults/protected-paths`.
  - `cli.COMMANDS` has 23 entries.
  - Every changed Python file parses with `ast.parse(..., feature_version=(3, 9))`.
  - `-X importtime` shows no hook importing `canonical` or `projections`.
  - **Byte check against main:** main is exported with `git archive main` into the scratchpad. For `claude`, `codex`
    and `opencode`, `desired()` is dumped from main's engine and from the branch's, and the two must be identical
    (`gemini.md` aside, which only `gemini` uses). `skills/`, `agents/` and `canonical/harnesses/claude-code.json` are
    unchanged.
  - **Files:** none. The evidence goes into `review.md`.
  - **Test first:** n/a (verification).
  - Covers: AC-1, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| N-1's first-word rule refuses a legitimate future contract (e.g. `make*` without a space) | Low | Low | It applies to non-implementers only. The message says to write the command word in full. No shipped contract is affected (S1 validates the real tree). |
| The glob check for the `-exec` family over-matches an ordinary option (`--ok…`, `-o*`) | Medium | Low | Only patterns of non-implementer contracts are read, at development time. A false refusal is visible in `make check`, and `-o*` really can match `-ok`. |
| N-2's `validate_entry` call refuses an entry that `list-installed` used to plan from, so a real repo loses a projection | Low | Medium | The positive control in S2, and S6's upgrade and repair tests with valid ledgers. `validate_entry` already gates `unbind`, so a valid ledger passes it. |
| Four harnesses make the integration suite slow on CI | Medium | Low | Paired orders (24) instead of the 576-run product. A measured budget of about 21 s, with the run count as the logged knob. |
| The template change marks every bound `GEMINI.md` `stale` | High | Low | Expected (R-3). `upgrade` refreshes the engine's region only. S5 proves user text is kept. |
| An existing test pins 0037's "gemini is guidance-only" and its update hides a regression | Low | Medium | Each updated assertion is named in S4's commit. The new assertions are stricter (exact paths and bytes). |
| A Gemini CLI version that doesn't read `.agents/skills/` | Low | Medium | It's the intent's documented finding. The `GEMINI.md` region still carries the guidance. Noted in the README. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_projections.py::GeminiProjections::test_desired_gemini_equals_codex_files` | unit | `gemini` wants the 28 `.agents/` files with codex's bytes, with nothing under `.gemini/` and no agent |
| AC-1 | `tests/test_projections.py::GeminiProjections::test_bind_order_irrelevant_to_bytes` | unit | Adding `gemini` to `bind` can't change codex or opencode bytes |
| AC-1 | `tests/test_projection_integration.py::GeminiBind` | integration | `bind gemini` co-owns or writes the files and records the owner, and the no-`.aiops/` hint covers it |
| AC-1 | `tests/test_bindings.py::GeminiPointer` | unit | The `GEMINI.md` region names `AGENTS.md`, and the other harnesses' sections don't change |
| AC-1 | S8 byte check against `git archive main` (in `review.md`) | verification | `claude`, `codex` and `opencode` render byte-identical to main, and the plugin files are unchanged |
| AC-2 | `tests/test_projection_integration.py::BindUnbindOrders::test_paired_orders`, `::test_co_owner_product` | integration | Every bind and unbind order restores the tree byte for byte, with user files untouched |
| AC-2 | `tests/test_projection_integration.py::CoOwnedUpgrade`, `::LifecycleOnProjections`, `::MissingProjections` (gemini cases) | integration | `upgrade`, `repair` and `list-installed` treat `gemini` like `codex`, and a guidance-only `gemini` gets its files |
| AC-2 | `tests/test_projection_integration.py::GeminiPointerUpgrade`, `::test_engine_without_gemini_in_bind` | integration | An old region is refreshed with user text kept, and rollback leaves no error |
| AC-3 | `tests/test_canonical.py::Residual0037` | unit | First-word wildcards, the `-exec` family, `find` wildcards and the named interpreters are refused for non-implementers, and the real tree validates |
| AC-4 | `tests/test_projection_integration.py::LedgerHarnessNames` | integration | An invalid entry plans no `+ project` file, and a valid one does |
| AC-4 | `tests/test_projections.py::SharedReplaceRefused` (and its `if False` mutant) | unit | A shared replace is refused, with nothing written, for different wanted bytes and for differing owner shas |
| AC-5 | `make check`, `bin/sdlc validate --all --ci --base main`, S8's diff, parse and import checks | verification | Constraints hold: 23 commands, protected paths unchanged, only the two allowed files changed under `resources/` |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-19 | S1 | The glob test for the `-exec` family skips a word made only of `*`. | A bare `*` matches every glob, so `ls *`, `sdlc *` and `gh pr diff *` in the shipped contracts were refused. Outside `find` such a word names no option, and under `find` the rule for a `find` with a wildcard refuses it. | S1 commit |
| 2026-12-19 | S3 | None: mutant run recorded. With the H-1 condition (`projections.py:240`) replaced by `if False`, `SharedReplaceRefused` fails 2 of 2 (`test_co_owner_wants_other_bytes`, `test_owner_shas_differ`); restored, both pass. The mutant was never committed. | Evidence the plan asks for (S3). | S3 commit |
| 2026-12-19 | S4 | Two 0037 tests that pinned the old `bind` list were updated: `HarnessProjections::test_desired_per_harness` (gemini `(0, ())` → 28 files), `ProjectionRendering::test_mappings_bind` (`agents.json` bind list) in `test_canonical.py`; none in `Messages` ("Three" until the round-1 review, R1 plan-log nit). `LedgerHarnessNames` (S2) was moved above the module's `__main__` block. | R-2 changes what these tests pinned; the plan named `HarnessProjections` and `Messages` but `ProjectionRendering` also pinned the list. | S4 commit |
| 2026-12-19 | S5 | The pointer's line break falls after the first sentence, so the two sentences read as two lines. `GeminiPointer::test_agents_template_unchanged` was green before the change: it guards the other sections, and only `test_region_names_agents_md` and `GeminiPointerUpgrade` were red first. The upgrade test renders the old region by patching `asset_resources.read_text` for the template. | A guard can't be red before the change it guards; the wording is the plan's. | S5 commit |
| 2026-12-19 | S6 | The gemini lifecycle cases (three-owner version bump, modified shared file, repair alone and with codex, guidance-only start, guidance-only with codex bound, unrecorded target, rollback) went into one new class, `GeminiLifecycle`, not into `CoOwnedUpgrade`, `LifecycleOnProjections` and `MissingProjections`. `test_through_bin_sdlc` also binds `gemini` in both subprocess orders. | One class keeps the gemini setup (`as_guidance_only`) in one place; the cases are the plan's. | S6 commit |
| 2026-12-19 | S6 | None: mutant runs and timing recorded. Mutant 1, `gemini` dropped from `canonical/harnesses/agents.json`'s `bind`: 66 failures and 6 errors in `test_projection_integration.py` (`GeminiBind` 3/3, `test_paired_orders`, `test_co_owner_product`, `GeminiLifecycle` 7/7); across `test_projection*.py` 69 failures and 6 errors, the other three being `test_projections.py`'s gemini pins (`GeminiProjections` 2/2, `HarnessProjections::test_desired_per_harness`), as the round-1 review counted. Mutant 2, `lifecycle.py` at S2's parent: `LedgerHarnessNames::test_invalid_entry_plans_nothing` fails for both `repair` and `upgrade`. Both restored, never committed. The module runs in 16.5 s (main: 10.7 s; budget about 21 s), so the paired run count stays at 24. | Evidence the plan asks for (S6). | S6 commit |
| 2026-12-19 | S7 | The README also says Gemini CLI has no user-only skills (beside Codex and OpenCode), and the CHANGELOG puts N-1 to N-3 under a new `[Unreleased]` `### Fixed`. | Both follow from gemini sharing `agents.json`; the LOWs are fixes, not additions. | S7 commit |
| 2026-12-19 | S8 | Two 0036/0037 boundary tests in `test_canonical.py::Boundaries` were narrowed to 0038's approved allowance: `test_protected_paths_untouched` also excludes `resources/templates/bindings/gemini.md`, and `test_resources_only_canonical_added` also accepts a modified file in `resources/canonical/` and the modified `gemini.md`; no deletion and no other file under `resources/` passes. A probe (an extra line in `templates/bindings/agents.md`) fails both; it was a local commit, undone with `git reset --soft` and `git checkout` of that file, never pushed. | The first `make check` failed only these two: they diff the branch against `main` and encoded 0037's narrower boundary, which the amended 0038 intent widens by exactly these two files (AC-5). | S8 commit |
| 2026-12-19 | S8 | Evidence: `make check` OK (lint, typecheck, 1,252 tests, 776 s); `bin/sdlc validate --all --ci --base main`: 37 intents, 0 errors; `git diff --name-only main -- lib/sdlc_engine/resources/` lists only `canonical/harnesses/agents.json` and `templates/bindings/gemini.md`; core/, guards/, adapters/, hooks/, the corpus, `defaults/protected-paths`, `skills/`, `agents/` and `claude-code.json` unchanged; 23 commands; the 6 changed Python files parse as 3.9, the only new import is `fnmatch`; `-X importtime` of the adapter, cli, guards, inner_loop and `hook session-start` loads neither `canonical` nor `projections`. Byte check: `git archive main` extracted into a fresh scratch directory (a `rm -rf` of an older one was refused by the auto-mode rules, so none was reused); `desired()` for claude (42 specs), codex and opencode (29 each) hashes identically on main and the branch, main's own `desired("gemini")` is the region only (the control), and the branch's gemini files equal codex's (28). | The plan's verification. The archive was written to a new directory instead of cleaning one. | S8 commit |
| 2026-12-19 | S8 | `docs/architecture.md`: the S7 "Projection mappings" paragraph rewrapped to 120 columns. | Line length, noticed in S8. | S8 commit |
