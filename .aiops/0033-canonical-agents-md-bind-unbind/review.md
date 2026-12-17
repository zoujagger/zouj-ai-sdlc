---
id: 0033
verdict: CHANGES_REQUESTED
commit: d835bafdfcb45c16ee46e6a4e34fe4f9c3284852
score: 78/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-17
---

# Review: Canonical AGENTS.md & bind/unbind

<!-- State 5 PRE-REVIEW. This review covers implementation commit d835baf. -->

## Summary
The implementation adds packaged guidance profiles, strict marker parsing, and CLI commands to bind or unbind four
harnesses. The full suite passes, the 911-decision corpus is unchanged, and the Claude adapter hot path remains free
of runtime `typing`. **CHANGES_REQUESTED, 78/100:** target reads normalize CRLF line endings, so bind/unbind can
change user-owned bytes outside the managed region; AC-2 and AC-3 need a byte-preserving fix and regression tests.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_packaging.py::PackageResources.test_binding_profiles_declare_truthful_capabilities`; `tests/test_bindings.py::BindingCLI.test_bind_targets_native_guidance_file_and_renders_all_profiles`; `tests/test_cli.py::CliSurface.test_bind_command_argument_and_exit_contracts`; `tests/test_docs.py::HarnessBindingDocs.test_bind_unbind_targets_and_capability_claims_documented`. All four IDs map to `AGENTS.md` or `GEMINI.md`; Claude text qualifies blocking on installed/enabled native hooks, while Codex, Gemini, and OpenCode say advisory. |
| AC-2 | ⚠️ partial | `tests/test_bindings.py::ManagedRegion.test_rejects_malformed_unmatched_reversed_duplicate_nested_and_unknown_reserved_markers`; `ManagedRegion.test_rejects_metadata_section_and_unknown_harness_mismatches`; `BindingCLI.test_bind_dry_run_prints_diff_without_write_or_directory_creation`; `BindingCLI.test_bind_malformed_marker_failure_keeps_target_bytes`; `BindingCLI.test_bind_rejects_symlink_outside_root_and_non_regular_target_without_write`. Marker validation, dry-run, malformed-state no-write, and symlink refusal pass. The named unsafe-target test does not actually exercise a non-regular file, and CRLF preservation is untested; `bindings.py:155` normalizes target line endings. |
| AC-3 | ⚠️ partial | `tests/test_bindings.py::BindingCLI.test_unbind_removes_only_requested_harness_and_preserves_user_text`; `test_unbind_preserves_other_co_bound_harness_sections`; `test_unbind_removes_wrapper_and_only_deletes_empty_file`; `test_unbind_missing_or_unbound_harness_is_exit_zero_noop`; `test_unbind_malformed_markers_fails_without_modifying_file`. Selective removal, co-binding, no-op, deletion, and malformed-marker behavior pass for LF files. CRLF text is normalized at `bindings.py:205`, so outside-region bytes are not preserved exactly. |
| AC-4 | ✅ met | `tests/test_packaging.py::PackageBuild.test_installed_binding_resources_and_profiles_without_checkout`; `PackageBuild.test_installed_binding_preserves_claude_plugin_root_compatibility`; `PackageResources.test_cli_uses_cwd_git_toplevel`; `PackageResources.test_claude_hook_keeps_session_project`. Installed bind reads packaged resources and runs without a sibling `lib/`; plugin-root overrides and cwd/Git worktree discovery remain compatible. |
| AC-5 | ✅ met, narrow margin | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`; `Adapter.test_corpus_through_the_adapter`; `Adapter.test_imports_stay_light`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20`. Corpus and capability checks pass, and the hook path imports no runtime `typing`. The execution verification recorded 24.8 ms, leaving 0.2 ms of headroom; repeat review runs measured 25.0 ms and 24.4 ms, confirming host-load sensitivity. |

## Security
- **[HIGH] User guidance line-ending integrity — unresolved.** `lib/sdlc_engine/bindings.py:155` and `:205` call
  `Path.read_text()`, which performs universal-newline translation. A direct CRLF reproduction showed bind no longer
  starts with the original CRLF prefix, and unbind returned `b'User line 1\\nUser line 2\\n'` from a CRLF source.
  This changes user-owned content outside the managed block, contrary to R-2/R-3. Read/write with newline
  preservation (or operate on bytes) and add CRLF prefix/suffix tests for bind and unbind before marking these ACs
  complete.
- **[MEDIUM] Non-regular target test gap.** `BindingCLI.test_bind_rejects_symlink_outside_root_and_non_regular_target_without_write` only constructs a symlink; it does not exercise a directory, FIFO, or other non-regular target. `_target()` has a regular-file check, but the approved plan explicitly called for a test of that refusal.
- The marker parser rejects unknown/malformed, unmatched, reversed, duplicate, nested, and mismatched metadata or
  section state before mutation. The writer validates the target, rejects symlinks/non-regular paths, and uses a
  same-directory temporary file plus `os.replace`. No `.aiops/`, Git history, `core/`, `guards/`, or corpus changes
  are in the implementation diff.

## Plan conformance
S1–S6 are checked complete in the approved plan. The six commits follow the planned order: `7e14fa3` packaged
profiles, `d22b6df` parser, `9477820` bind, `301d1f4` unbind, `b15ccb7` installed/governance checks, and `d835baf`
docs. The deviation log records the update to the existing CLI inventory test after adding the two commands. The
approved intent and spec are unchanged; plan progress and the deviation log are the only plan edits. No production
changes were made to the core/guards boundary or the read-only corpus fixture.

## Test-first evidence
- **S1 — Packaged guidance and profiles:** The new resource tests first failed with `FileNotFoundError` for the
  missing templates/profile. After adding packaged resources in `7e14fa3`, the template, capability wording, and
  source-tree-independent resource tests passed.
- **S2 — Managed-region parser:** `ManagedRegion` tests first failed because `sdlc_engine.bindings` did not exist.
  After `d22b6df`, valid parsing/rendering and fail-closed cases for marker and metadata errors passed.
- **S3 — Atomic bind:** The first CLI tests reported `unknown command 'bind'`, and `bind` was absent from
  `cli.COMMANDS`. After `9477820`, target mapping, idempotency, co-bound updates, dry-run, malformed-state
  no-write, symlink rejection, and cwd/hook-context tests passed.
- **S4 — Reversible unbind:** Tests first returned an error for the missing `unbind` command. After `301d1f4`,
  selected-section removal, co-binding, no-op, empty-file deletion, malformed-marker refusal, and `.aiops/`
  preservation checks passed.
- **S5 — Installed resources and governance:** The installed binding tests initially could not fetch pinned build
  dependencies with sandbox networking disabled; rerun with network access passed. The full elevated `make check`
  passed all 1,057 tests, including installed-package checks. Source capability tests and 911-decision adapter/parity
  tests passed; the fixture SHA-256 matches `main` at
  `dced6dc0a6a19df65d903cfa17d6b087b9291a9e0faa0058a8cfaab0a70e6942`.
- **S6 — Documentation:** The new docs test first failed for all four documents because the binding commands and
  capability distinction were absent. After `d835baf`, the docs assertion and updated CLI inventory test passed.
- **Adversarial gap:** No test covers CRLF input, which is why the byte-preservation defect remains despite the
  otherwise passing LF-based bind/unbind tests.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 31 | AC-1, AC-4, and AC-5 pass; AC-2 and AC-3 fail the exact outside-byte preservation requirement for CRLF files. |
| Security | 25 | 18 | Strict parsing, path checks, and atomic replacement are good; newline normalization can rewrite user-owned guidance. |
| Test quality & test-first | 20 | 16 | Red/green evidence covers all six steps, but tests omit byte-exact CRLF and non-regular-target cases. |
| Plan conformance | 10 | 9 | S1–S6 done in order; one CLI inventory test adjustment is logged. |
| Maintainability | 5 | 4 | Small stdlib-only boundary and packaged profiles; hot-path timing has little headroom. |
| **Total** | **100** | **78** | **CHANGES_REQUESTED:** resolve CRLF byte preservation and add regression tests for AC-2/AC-3. |

## Verification results
- `make check`: **1,057 tests passed** in 700.097 seconds.
- `bin/sdlc validate --all --ci --base main`: **32 intents, 0 artifact errors**; older scope-size warnings remain.
- `scripts/cold-start.py --runs 20`: execution run **24.8 ms** (0.2 ms headroom); review samples were 25.0 ms and
  24.4 ms.
- Guard corpus: 911-decision source/adapter parity passed; fixture SHA-256 is unchanged from `main`
  (`dced6dc0a6a19df65d903cfa17d6b087b9291a9e0faa0058a8cfaab0a70e6942`).
- Installed package bind and `CLAUDE_PLUGIN_ROOT` override tests passed; hook hot-path import tests passed without
  loading runtime `typing`.

## Verdict
CHANGES_REQUESTED. Bind and unbind must preserve CRLF bytes outside the managed region and gain byte-level regression
coverage before AC-2 and AC-3 can be approved. Add a real non-regular-target test to close the S3 traceability gap.
The recorded 24.8 ms adapter median is below the 25 ms limit but has only 0.2 ms headroom; repeat measurements varied
with host load.
