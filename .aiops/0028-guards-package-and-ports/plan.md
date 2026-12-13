---
id: 0028
title: Split guards.py into a package and define the port contracts (0.4.4)
status: Approved
spec: ./spec.md
created: 2026-12-12
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T10:54:59Z
approved-via: cli
approved-sha256: 07da2101957494932f460dada7b5418096a8b23ca0bc64603b76ce2635f020b9
---

# Plan: Split guards.py into a package and define the port contracts (0.4.4)

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it. Written in-session, not by the
     planner subagent; the name map below was computed from v0.4.3's guards.py with `ast` in a scratch directory.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Four steps:
1. **Fixtures, structural tests and the baseline.** Record what must not change, and measure v0.4.3.
2. **The split.** Generate the package mechanically.
3. **The contracts.**
4. **The release.**

Every guard decision is proved unchanged by the existing suite and the 911-call corpus, and every definition's text
by AC-2's hashes.

**The name map** (spec R-1, R-2) is computed, not hand-written:
1. `ast` lists v0.4.3's 264 top-level names and the top-level names each one uses.
2. Each name is seeded with its concern's module, by the spec's layer table:
   - `_block` goes to `bounds`;
   - the entry points go to `edit` and `bash`;
   - every other name goes by its concern: git, paths, human-only checks, budgets, otherwise commands.
3. A name used by modules on several layers **sinks** to the lowest of them, as far as its own dependencies allow.
4. A name that uses something on a higher layer **lifts** to that layer.
5. Steps 3 and 4 repeat until nothing moves.

On v0.4.3 a first run of this rule moves 39 of the 264 names out of their concern's module:
- **Sunk (29):** shared constants and option helpers, for example `_long_is` and `WRAPPER_OPTS` into `git_ops`, and
  `ICASE`, `GUARDED_RE` and `_find_negated` into `paths`.
- **Lifted (10):** for example `_protected_files_under` and `_is_path`, which call `_git_bounded`, into `git_ops`;
  `_glob_reach` and `_unexpanded_problem` into `commands`.

The cross-concern helpers make some moves unavoidable under a linear order. S2 records the final map in
`tests/fixtures/guards-layout.json` and lists each moved name in the Deviation log; later intents can refine it,
since a move is cheap once the package exists. A shared ninth module of word and option helpers would only cut the
moves to 28, and it would need a spec change, so it is not planned.

**The generator** (`scripts/guards-split.py`, committed so a reviewer can rerun it) reads v0.4.3's `guards.py` and
copies each definition's source segment, in v0.4.3's order, into its module. Each module gets:
- v0.4.3's own imports, the ones the module uses;
- `from .<lower> import <names>` for what it uses from lower layers;
- `__all__`.

`__init__.py` star-imports the seven modules and re-imports v0.4.3's imported names. The generator then deletes
`guards.py`. Nothing is edited by hand except the tests' patch targets (R-4).

**Patch targets** (R-4; computed from the map, final list in S2's Deviation row). `mock.patch.object(guards, NAME)`
becomes one patch per module that looks NAME up, for example:
- `_rel` → `bash`, `commands`, `edit`, `git_ops`;
- `_git_bounded` → `commands`, `git_ops`;
- `_find_hits_aiops` → `bash`;
- `tokenize` → the modules that import it;
- `WATCHDOG_SECONDS` and `_check_bash` (the subprocess script's assignments) → `guards.bounds` and `guards.bash`.

Each test keeps its assertion that the patch ran.

**Review, at most two rounds (spec R-8).** After S4, run `make check`, `make validate` and `sdlc validate 0028`, then
review round 1 with the three personas.
- If round 1 finds a code issue or a decision drift, one bounded step (S5, added to this plan and signed) fixes it,
  then round 2 runs.
- If round 2 flags something also on v0.4.3, or a docs/code wording mismatch, no code is written. A docs-only step
  narrows the docs and names the residual for a later intent.
- A drift found in round 2 is reverted.
- There is no round 3.

## Steps
- [x] **S1**: Record v0.4.3's names and definitions, add the structural tests, and measure the baseline.
  - Files:
    - `scripts/guards-names.py` (create): from a `guards.py` path, writes `tests/fixtures/guards-v0.4.3.json`. That
      is `dir()` of the module, plus each top-level definition's name, sha256 of its `ast.get_source_segment`, and
      the top-level names it uses.
    - `tests/fixtures/guards-v0.4.3.json` (create, from v0.4.3's `guards.py`).
    - `tests/test_guards_package.py` (create), with these tests:
      - `test_layout`: the eight files exist and `guards.py` doesn't.
      - `test_facade`: every `dir()` name is an attribute and the same object as in its defining submodule.
      - `test_verbatim`: each definition sits in exactly one submodule, with the same sha256.
      - `test_layers`: no submodule imports its own layer or a higher one.
      - `test_names_resolve`: every fixture name a definition uses is bound in its module.
    - `scripts/cold-start.py` (create): medians of 20 `python3 -I` process runs with warm bytecode, for three imports:
      (a) `sdlc_engine.adapters.claude_code`, (b) `sdlc_engine.cli`, (c) `sdlc_engine.guards`.
  - Test first: `test_layout` and the package tests fail at c1df8b6 (no `guards/`). `cold-start.py` runs on
    c1df8b6, and its medians go in the Deviation log as the baseline.
  - Covers: AC-1, AC-2
- [x] **S2**: Generate `lib/sdlc_engine/guards/` and retarget the tests' patches.
  - Files:
    - `scripts/guards-split.py` (create: the generator, the map rule above).
    - `lib/sdlc_engine/guards/{bounds,paths,git_ops,commands,human_only,edit,bash,__init__}.py` (create, generated).
    - `lib/sdlc_engine/guards.py` (delete).
    - `tests/fixtures/guards-layout.json` (create: name → module).
    - `tests/test_guards.py` (modify: only the `mock.patch.object(guards, …)` targets and the subprocess script's
      two facade assignments, R-4).
    - `tests/test_guards_package.py` (modify: `test_layout` also checks the map against `guards-layout.json`).
  - Test first: S1's package tests fail before the split. After it, they pass, and so do `make check` (every test)
    and the corpus. A patch that no longer reaches its target fails its own "was called" assertion.
  - Covers: AC-1, AC-2, AC-3
- [x] **S3**: Write the port contracts and check today's conformance.
  - Files:
    - `lib/sdlc_engine/core/contracts.py` (create): `AgentAdapter`, `ForgeAdapter`, `AuditSink`, as
      `@runtime_checkable` `typing.Protocol` classes with spec R-5's members.
    - `tests/test_core.py` (modify: a `Contracts` class), with these tests:
      - `isinstance(claude_code, AgentAdapter)` holds;
      - `isinstance(approvals, ForgeAdapter)` holds;
      - a recording sink is an `AuditSink`;
      - an object missing a member is not an instance;
      - a `python3 -I` process importing `sdlc_engine.adapters.claude_code` has none of `typing`,
        `sdlc_engine.guards` and `sdlc_engine.core.contracts` in `sys.modules`.
  - Test first: the module doesn't exist, so the conformance tests fail. The import test passes at c1df8b6 too and
    pins the invariant.
  - Covers: AC-4
- [x] **S4**: Release 0.4.4 and the docs.
  - Files:
    - `.claude-plugin/plugin.json` → `0.4.4`.
    - `CHANGELOG.md`:
      - a `[0.4.4] - <date>` entry with the package, its eight files, the three contracts and "no behavior change";
      - `[0.4.3]`'s "for 0028" becomes "for a later intent".
    - `docs/architecture.md`:
      - the module map in the layout list;
      - the contracts under "The governance core";
      - the `guards.py` mentions;
      - "for 0028" becomes "for a later intent".
    - `docs/roadmap.md`: the forge (GitLab), agent-adapter (Gemini CLI, Codex CLI) and audit-log work, unnumbered.
    - `README.md` pins.
    - `defaults/scaffold-history.json`, via `scripts/scaffold-history.py`.
    - `tests/test_cli.py`: `Docs.test_docs_describe_0028`, plus the version tests for 0.4.4.
    - `tests/test_shell_hooks.py`: `test_version_matches_changelog`.
  - Test first: the docs and version tests fail (no 0.4.4, "for 0028" still present).
  - Covers: AC-5, AC-4 (the final cold-start medians)
  - Then:
    - `make check`, `make validate`, `sdlc validate 0028`;
    - `scripts/cold-start.py` on the final commit, in the Deviation log: (a) and (b) within +2 ms of S1's baseline;
    - review round 1 under the rule in Approach.
- [x] **S5**: Answer review round 1 (R1-1 to R1-7, `review.md`), the one bounded step the Approach allows.
  - Files:
    - `tests/test_guards.py` (modify `patch_guards`): it derives the modules that look a name up from the live
      package's sources (`scripts/guards-names.py`'s `uses` over `guards/*.py`), not the v0.4.3 fixture (R1-2).
    - `tests/test_guards_package.py` (modify):
      - `test_layout` checks each definition's module against `guards-layout.json` (R1-1);
      - `test_layers` refuses every import of the package inside it except `from .<lower layer> import`, so
        `from ..guards…`, `from .. import guards` and `import sdlc_engine.guards…` fail (R1-5);
      - `test_patch_targets` (new): `patch_guards`' modules for each of the 14 patched names equal the modules whose
        functions name it (R1-2);
      - `test_verbatim`'s docstring says a later intent that edits a definition updates its hash in the fixture and
        logs it (R1-6).
    - `scripts/guards-split.py` (modify, R1-3):
      - the comment lines after a definition, up to the next statement, travel with it, so the three dropped v0.4.3
        comments are back;
      - the concern regexes match whole name parts (`proc` not inside `procedure`, `ref` not inside `prefix`);
      - the facade's docstring says a module-level value is set on its defining module (R1-7).
    - `lib/sdlc_engine/guards/*.py`, `tests/fixtures/guards-layout.json` (regenerated from v0.4.3's file).
    - `CHANGELOG.md` `[0.4.4]` (R1-4): the gate guard is covered by `tests/test_guards.py`, AC-2's hashes and the
      reviewers' decision comparison, and the corpus covers the `core/rules` guards; the tests' changes are named.
    - `lib/sdlc_engine/shell.py` (docstring only) and `defaults/toolchain-paths` (comment only): `guards/` (R1-4).
    - `tests/test_cli.py` (modify `Docs.test_changelog_has_the_release`): pins R1-4's wording.
  - Test first: `test_layout` fails on the moved names; `test_layers` fails on a planted upward import in a scratch
    copy; `test_patch_targets` and the CHANGELOG pin fail before the change.
  - Covers: AC-1, AC-2, AC-3, AC-5
  - Then: `make check`, `sdlc validate 0028`, the moves re-logged, review round 2 (the last).
- [x] **S6**: Answer review round 2's R2-1 to R2-3 (`review.md`), the bounded step zoujagger chose on 2026-12-13.
  - Files:
    - `scripts/guards-split.py` (modify): comment lines right after a definition travel with it only when a blank
      line (or the file's end) follows them; any other comment lines go with the next statement (R2-1). Its
      docstring says so. The facade's docstring says a module-level value is read in each module that imports it,
      the facade included for callers such as `cli.py` (R2-3).
    - `lib/sdlc_engine/guards/*.py` (regenerated from v0.4.3's file; only comment lines and the facade's docstring
      move; `tests/fixtures/guards-layout.json` unchanged).
    - `tests/test_guards_package.py` (modify):
      - `test_comments_in_place` (new): each v0.4.3 comment line has the same next statement line in the package as
        in v0.4.3, or, for one that continues the definition above it, the same previous one (R2-1);
      - `test_generator_seeds_by_name_part`'s docstring: a concern word starts a name part (R2-3).
    - `CHANGELOG.md` `[0.4.4]` (R2-2): both review comparisons (6,974 decisions at round 1, 10,158 at round 2) and
      the four ways the earlier tests changed.
    - `tests/test_cli.py` (modify `Docs.test_changelog_has_the_release`): pins R2-2's wording.
    - `docs/architecture.md` Known gaps (R2-5): `guard_lookups`' cost, the fixed list of `test_patch_targets` and a
      recursive function's own call, for a later intent.
  - Test first: `test_comments_in_place` fails on the three comments above the wrong definition; the CHANGELOG pin
    fails before the wording.
  - Covers: AC-2, AC-3, AC-5
  - Then: `make check`, `sdlc validate 0028`; the verifier reruns `make check` and the byte-identical regeneration.
    No round 3.

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A name used across modules isn't imported where it's looked up: a NameError, which the guard turns into a G-FAIL block, so a drift | medium | high | `test_names_resolve` (S1) checks every cross-module name statically; the corpus and the full suite exercise the paths; the generator derives imports from the same `ast` uses |
| A test's patch no longer reaches the code (it patches one module, another looks the name up) | medium | medium | each patch goes to every module that looks the name up (computed); each slow-path test asserts its patch was called |
| Module-level state copied instead of shared (`_DEADLINE`, `_SUBSTITUTED`, `_PATH_DIRS`, the watchdog) | low | high | each is defined once, in `bounds`, and imported by name; a `contextvars` variable imported by name is the same object |
| Import cost grows with eight files | low | low | measured before and after (S1, S4); the hook path doesn't import `guards` at all (S3's test); one more `stat` and `open` per file is well under 1 ms |
| Some names sit outside their concern's module (about 39 of 264) | certain | low | listed in the Deviation log and `guards-layout.json`; refinable later without behavior risk |
| The review loop spirals | low | medium | two rounds at most (Approach) |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_guards_package.py::GuardsPackage::test_layout`, `::test_facade`, `::test_layers` | unit | the eight files, no `guards.py`, every v0.4.3 name on the facade (same object), layered imports |
| AC-2 | `tests/test_guards_package.py::GuardsPackage::test_verbatim`, `::test_names_resolve` | unit | each of the 264 definitions in one module with v0.4.3's text; every cross-module name bound |
| AC-3 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `tests/test_core.py::Adapter::test_corpus_through_the_adapter`, `BashRule::test_corpus_through_the_rule`; the whole of `make check` | integration | the 911 calls replay with the same status, rule id and message; every test passes with only R-4's retargeting |
| AC-4 | `tests/test_core.py::Contracts::test_conformance`, `::test_hook_path_imports` | unit, integration | the adapter and `approvals` conform; the hook path loads no `typing`, `guards` or `contracts`; cold-start medians in the Deviation log |
| AC-5 | `tests/test_cli.py::Docs::test_docs_describe_0028`, `::test_changelog_has_the_release`; `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog` | unit | 0.4.4, the package and contracts in the docs, the unnumbered roadmap items, no "for 0028" |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-13 | S1 | v0.4.3's `guards.py` has 265 defining statements, not 264: `GLOB_STAR, GLOB_ANY = 0, 1` binds two names in one statement, which the plan's name count skipped. The fixture keys each definition by the names it binds. | AC-2 counts statements, so the tuple stays one definition, moved whole | this commit |
| 2026-12-13 | S1 | v0.4.3 defines its own `__all__` (`check_edit`, `check_bash`, `check_artifact`, `lock_procedure`, `active_dir`, `evaluate`). It moves verbatim into `__init__.py`, and the facade imports every other name explicitly (`from .bash import check_bash, …`) instead of star imports with a generated `__all__` per module (spec, Architecture). | a generated `__all__` in each module would be added text (R-2), and v0.4.3's `__all__` must keep its value | this commit |
| 2026-12-13 | S1 | Baseline on c1df8b6, `scripts/cold-start.py`, two back-to-back runs (median of 20 each, WSL2, Python 3.14.6): (a) adapters.claude_code 24.4 / 23.7 ms; (b) cli 74.8 / 71.1 ms; (c) guards 66.1 / 66.3 ms; bare 14.9 / 15.3 ms. Run-to-run spread on (b) is 3.7 ms, above the +2 ms margin, so S4 compares interleaved runs of both trees. | spec R-6 | this commit |
| 2026-12-13 | S1 | S1's five package tests are committed red; S2's generated package turns them green. Four existing tests read `lib/sdlc_engine/guards.py` as a file (`test_core.py` `test_no_broad_base_exception_handlers` and `test_guards_resolve_through_the_cap`, `test_rules.py` `test_every_block_call_names_an_id`, `test_shell_hooks.py`'s signing-text check): S2 points them at the package's files, the same checks over the same text. | R-4 names patch targets only; these reads must follow the moved text or they fail on a missing file | this commit |
| 2026-12-13 | S2 | The final map (`tests/fixtures/guards-layout.json`): bounds 29 definitions, paths 48, git_ops 98, commands 64, human_only 16, edit 4, bash 5, `__all__` in `__init__.py`. 39 names sit outside their concern's module, as the plan's dry run found. Sunk (29): to bounds `FIND_TESTS`, `PATCH_VALUES`, `_short_flags`, `ENGINE_MENTIONS`; to paths `ARTIFACT_PROBES`, `GUARDED_RE`, `ICASE`, `PWD_RE`, `UNREAD_WORD_RE`, `_find_name_filters`, `_find_negated`, `_find_roots`, `_via_links_all`, `INTENT_TREE_RE`, `_pathspec_magic`, `_tree_write_problem`; to git_ops `FALSE_WORDS`, `FORCE_CREATE_OPTS`, `SHELLS_RE`, `TAR_REWRITE_RE`, `WRAPPER_OPERANDS`, `WRAPPER_OPTS`, `_archive_file`, `_archive_members`, `_dest_guarded`, `_find_exec_commands`, `_long_is`, `_long_opts`, `_strip_count`. Lifted (10): to paths `_writable_path_dirs`; to git_ops `_contains_protected`, `_find_only_empty_dirs`, `_is_path`, `_protected_files_under`; to commands `_incoming_archive`, `_extract_dirs`, `_find_hits_protected`, `_glob_reach`, `_unexpanded_problem`. | the layer rule of the Approach | this commit |
| 2026-12-13 | S2 | `scripts/guards-names.py` reads a definition's uses by scope (`symtable`), not every `ast.Name`: a function's local `import bisect` had counted as a use of the module's `bisect`, so the generator imported it unused (ruff F401, F811). The fixture's `uses` was regenerated; one definition lost `bisect`, every hash is unchanged. | S1's script over-counted | this commit |
| 2026-12-13 | S2 | The 14 `mock.patch.object(guards, NAME, …)` sites call a helper, `patch_guards(NAME, …)` in `tests/test_guards.py`, which patches NAME, with one object, in every module whose definitions use it (from the two fixtures): `_rel` in bash, commands, edit, git_ops; `tokenize` in bash, commands, human_only; `_git_bounded` in commands, git_ops; `_strip_prefix` and `_dir_rel` in bash, git_ops; the others in one module. The watchdog child script sets `guards.bounds.WATCHDOG_SECONDS` and `guards.bash._check_bash`. 13 function-level imports (`mock`, `guards`) the change left unused were removed (`ruff --fix --select F401`). No expected decision changed. | R-4 (a patch per site would need up to four lines per site, and drift as the map changes) | this commit |
| 2026-12-13 | S2 | The four source-reading tests named at S1 read `lib/sdlc_engine/guards/*.py`. The generator gives each module a docstring (its concern and "Moved verbatim from v0.4.3's guards.py") and two blank lines around each def. `make check`: 935 tests OK (930 + S1's 5), the three corpus replays included. `cold-start.py` after the split: (a) 23.7, (b) 74.7, (c) 68.8, bare 14.8 ms (S4 compares interleaved). | R-2 allows a docstring and blank lines | this commit |
| 2026-12-13 | S3 | `ForgeAdapter.signature` returns git's `%G?` letter (`str`), as `approvals.signature` does; the members' types are annotations only (a runtime check reads the names). `test_conformance` also checks that the module defines exactly the three classes, and an object missing a member conforms to none. Checked on Python 3.12 and 3.14 locally; 3.9 by CI. | spec R-5's table names members, not types | this commit |
| 2026-12-13 | S4 | Final cold start, `scripts/cold-start.py` run three times interleaved with v0.4.3 (`git archive c1df8b6 lib schemas defaults` in a scratch directory), median of 20 each: (a) adapters.claude_code v0.4.3 24.1 / 24.0 / 24.0 ms, 0028 24.5 / 23.9 / 23.8 ms (unchanged); (b) cli v0.4.3 71.4 / 71.8 / 72.1 ms, 0028 73.1 / 73.1 / 73.2 ms (+1.0 to +1.7 ms, within +2); (c) guards v0.4.3 67.7 / 67.1 / 67.5 ms, 0028 68.7 / 68.8 / 68.1 ms (+0.6 to +1.7 ms, not bound). | spec R-6, AC-4 | this commit |
| 2026-12-13 | S4 | Three 0027 test pins changed with R-7's rename: `test_docs_describe_0027` reads "(for a later intent)" in its heading pin and comment, and `test_changelog_has_the_release` pins "a later intent" in the 0.4.3 section, which it now reads by its fixed heading, not by the manifest's version. `test_docs_describe_0028` checks `guards.py` is no longer named in the architecture doc with a regex, so `tests/test_guards.py` in the Known gaps doesn't count. The roadmap section is "Next: the ports (planned after 0.4.4)", before Phase 3. `make check`: 938 tests OK. | R-7 renames the text those pins hold | this commit |
| 2026-12-13 | S5 | Review round 1 answered. `patch_guards` takes its modules from `guard_lookups`, which reads the live `guards/*.py` with `scripts/guards-names.py`'s `uses`; `test_patch_targets` checks it against the package's `LOAD_GLOBAL`s (`dis`) for the 12 patched names. `test_layout` checks every definition against `guards-layout.json`; `test_layers` goes through `layer_problems`, which refuses every import spelling of the package but `from .<lower layer>`, with nine planted lines. Its red run was not shown: the old check was replaced in the same edit, so the planted lines are the proof. `test_verbatim`'s docstring says how a later intent updates a hash. | R1-1, R1-2, R1-5, R1-6 | this commit |
| 2026-12-13 | S5 | The generator seeds by whole name parts and carries comments: lines right after a definition, with no blank line between, stay with it (TAR_ABSOLUTE_RE's second line), and other comment lines go with the next definition. The `# ---- Edit / Write / MultiEdit` header now sits in `edit.py` and `# ---- Bash` in `commands.py`, above the definitions that followed them in v0.4.3. Regenerated from v0.4.3's file: 16 names changed module (`lock_procedure`, `_strip_prefix`, `PREFIXES`, `SHELLS_RE`, `SHELL_PREFIX`, `WRAPPER_OPTS`, `WRAPPER_OPERANDS` and `_find_exec_commands` to commands; `_find_only_empty_dirs` to commands; `_prefix_dir`, `DIR_CMD_RE` and `DIR_ELSEWHERE_RE` to paths; `UNREAD_WORD_RE`, `_pathspec_magic`, `_tree_write_problem` and `_via_links_all` to git_ops). Final map: bounds 29, paths 47 names, git_ops 93, commands 71, human_only 16, edit 4, bash 5. 32 names sit outside their concern's module (was 39). Sunk (23): to bounds `ENGINE_MENTIONS`, `FIND_TESTS`, `PATCH_VALUES`, `_short_flags`; to paths `ARTIFACT_PROBES`, `GUARDED_RE`, `ICASE`, `INTENT_TREE_RE`, `PWD_RE`, `_find_name_filters`, `_find_negated`, `_find_roots`; to git_ops `FALSE_WORDS`, `FORCE_CREATE_OPTS`, `TAR_REWRITE_RE`, `UNREAD_WORD_RE`, `_archive_file`, `_archive_members`, `_dest_guarded`, `_long_is`, `_long_opts`, `_strip_count`, `_via_links_all`. Lifted (9): to paths `_writable_path_dirs`; to git_ops `_contains_protected`, `_is_path`, `_protected_files_under`; to commands `_extract_dirs`, `_find_hits_protected`, `_find_only_empty_dirs`, `_glob_reach`, `_incoming_archive`. The facade's docstring says a module-level value is set on its defining module. | R1-3, R1-7 | this commit |
| 2026-12-13 | S5 | CHANGELOG `[0.4.4]` says what covers the gate guard (`tests/test_guards.py`, the hashes, the review's 6,974 decisions) and the `core/rules` guards (the corpus), and the three ways the earlier tests changed. `shell.py`'s docstring and `defaults/toolchain-paths`' comment name `guards/`. `spec.md` keeps R-4 and AC-3's corpus wording, by zoujagger's decision (2026-12-13). `make check`: 940 tests OK. Cold start spot check, v0.4.3 then S5: (a) 24.1 / 24.0 ms, (b) 73.2 / 72.8 ms. | R1-4 | this commit |
| 2026-12-13 | S6 | Review round 2 answered (R2-1 to R2-3, R2-5). The generator keeps a comment run with the definition above it only when a blank line follows the run (TAR_ABSOLUTE_RE's second line); the comments of `WRAPPER_WORDS`, `GIT_CONFIG_VARS_RE` and `UNINSTALL_RE` head their definitions again. Regenerated from v0.4.3's file: four package files changed in comment lines and the facade's docstring only; `guards-layout.json` and every hash unchanged. `test_comments_in_place` checks every top-level v0.4.3 comment line against its neighbouring code. CHANGELOG `[0.4.4]` names both comparisons and the four test changes; the test docstring says a concern word starts a name part; Known gaps has "Left open by 0028" (R2-5). `make check`: 941 tests OK. | review round 2, zoujagger's decision of 2026-12-13 | this commit |
| 2026-12-13 | S5 | Recorded after the fact (R2-4): S5's bullet says "each of the 14 patched names", where there are 12 names at 14 call sites (the S5 row and `test_patch_targets` say 12); and its "Test first: `test_layout` fails on the moved names" didn't happen, since at red 98ae1ee the fixture still matched the package (98ae1ee's `Red:` line names the three tests that failed). The Steps keep their approved text. | review round 2 R2-4 | this commit |
