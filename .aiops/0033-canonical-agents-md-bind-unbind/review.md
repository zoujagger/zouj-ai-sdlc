---
id: 0033
verdict: PASS
commit: 9ef79774e3c94906ac88966e1154d8c5c9ee2f74
score: 95/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-17
---

# Review: Canonical AGENTS.md & bind/unbind

<!-- State 5 PRE-REVIEW. Round 2 verifies the CRLF and non-regular-target findings against 9ef7977. -->

## Summary
The implementation adds packaged guidance profiles, strict marker parsing, and CLI commands to bind or unbind four
harnesses. Round 2 preserves raw line endings during target reads and adds CRLF and non-regular-target regression
coverage. The full suite passes, the 911-decision corpus is unchanged, and the Claude adapter hot path remains free of
runtime `typing`. **PASS, 95/100:** all five acceptance criteria are met; cold-start remains close to its 25 ms limit.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_packaging.py::PackageResources.test_binding_profiles_declare_truthful_capabilities`; `tests/test_bindings.py::BindingCLI.test_bind_targets_native_guidance_file_and_renders_all_profiles`; `tests/test_cli.py::CliSurface.test_bind_command_argument_and_exit_contracts`; `tests/test_docs.py::HarnessBindingDocs.test_bind_unbind_targets_and_capability_claims_documented`. All four IDs map to `AGENTS.md` or `GEMINI.md`; Claude text qualifies blocking on installed/enabled native hooks, while Codex, Gemini, and OpenCode say advisory. |
| AC-2 | ✅ met | `tests/test_bindings.py::ManagedRegion.test_rejects_malformed_unmatched_reversed_duplicate_nested_and_unknown_reserved_markers`; `ManagedRegion.test_rejects_metadata_section_and_unknown_harness_mismatches`; `BindingCLI.test_bind_dry_run_prints_diff_without_write_or_directory_creation`; `test_bind_malformed_marker_failure_keeps_target_bytes`; `test_bind_rejects_symlink_outside_root_and_non_regular_target_without_write`; `test_bind_preserves_crlf_user_prefix_and_dry_run_is_read_only`; `test_bind_and_unbind_reject_non_regular_target_without_write`. Bind, dry-run, and strict malformed-state handling preserve user-owned CRLF bytes and reject symlink and directory targets without writes. |
| AC-3 | ✅ met | `tests/test_bindings.py::BindingCLI.test_unbind_removes_only_requested_harness_and_preserves_user_text`; `test_unbind_preserves_other_co_bound_harness_sections`; `test_unbind_removes_wrapper_and_only_deletes_empty_file`; `test_unbind_missing_or_unbound_harness_is_exit_zero_noop`; `test_unbind_malformed_markers_fails_without_modifying_file`; `test_unbind_preserves_crlf_user_prefix_and_suffix_bytes`; `test_bind_and_unbind_reject_non_regular_target_without_write`. Selective removal, co-binding, no-op, deletion, malformed-marker refusal, and byte-exact CRLF preservation pass; directories are rejected without writes. |
| AC-4 | ✅ met | `tests/test_packaging.py::PackageBuild.test_installed_binding_resources_and_profiles_without_checkout`; `PackageBuild.test_installed_binding_preserves_claude_plugin_root_compatibility`; `PackageResources.test_cli_uses_cwd_git_toplevel`; `PackageResources.test_claude_hook_keeps_session_project`. Installed bind reads packaged resources and runs without a sibling `lib/`; plugin-root overrides and cwd/Git worktree discovery remain compatible. |
| AC-5 | ✅ met, narrow margin | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`; `Adapter.test_corpus_through_the_adapter`; `Adapter.test_imports_stay_light`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20`. Corpus and capability checks pass, and the hook path imports no runtime `typing`. Round 2 median is 24.4 ms, leaving 0.6 ms of headroom; under full-suite load it measured 43.1 ms, so host load affects timing. |

## Security
- **Round 2 — resolved: user guidance line-ending integrity.** `bindings.py` opens the target with `newline=""` for
  both bind and unbind, preserving CRLF and mixed line endings through the text parser and atomic writer. New tests
  prove CRLF prefixes remain byte-identical across bind, `--dry-run` performs no write, and unbind preserves CRLF
  prefix and suffix bytes.
- **Round 2 — resolved: non-regular target coverage.** `BindingCLI.test_bind_and_unbind_reject_non_regular_target_without_write`
  creates an `AGENTS.md` directory and proves both commands exit nonzero without creating content in it. Existing
  checks continue to reject symlinks.
- The marker parser rejects unknown/malformed, unmatched, reversed, duplicate, nested, and mismatched metadata or
  section state before mutation. The writer validates the target, rejects symlinks/non-regular paths, and uses a
  same-directory temporary file plus `os.replace`. No `.aiops/`, Git history, `core/`, `guards/`, or corpus changes
  are in the implementation diff.

## Plan conformance
S1–S6 are checked complete in the approved plan. The six implementation commits follow the planned order:
`7e14fa3` packaged profiles, `d22b6df` parser, `9477820` bind, `301d1f4` unbind, `b15ccb7` installed/governance
checks, and `d835baf` docs. Round 2 adds code/tests in `9ef7977` and this review/PR update in a separate commit. The
deviation log records the CLI inventory test update. The approved intent, spec, and plan were not modified in Round 2;
`core/`, `guards/`, and the read-only corpus fixture remain unchanged.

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
- **Round 2 — CRLF byte preservation:** Added `BindingCLI.test_bind_preserves_crlf_user_prefix_and_dry_run_is_read_only`
  and `test_unbind_preserves_crlf_user_prefix_and_suffix_bytes` first. Both failed Red: bind normalized the CRLF
  prefix, and unbind returned LF bytes. Opening existing targets with `newline=""` made both pass while the existing
  atomic writer already writes with `newline=""`.
- **Round 2 — non-regular target refusal:** Added `BindingCLI.test_bind_and_unbind_reject_non_regular_target_without_write`
  first. It passed before the fix because `_target()` already rejected non-regular files; this closes the approved
  plan's test-evidence gap for the existing behavior.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 40 | All five ACs pass, including byte-exact preservation and fail-closed target validation. |
| Security | 25 | 24 | Strict parsing, byte-preserving reads, symlink/regular-file checks, and atomic replacement protect user guidance. |
| Test quality & test-first | 20 | 19 | Round 2 Red evidence covers CRLF prefix/suffix bytes, read-only dry-run, and non-regular targets. |
| Plan conformance | 10 | 8 | S1–S6 and the two requested review findings are resolved; the earlier CLI inventory adjustment is logged. |
| Maintainability | 5 | 4 | Small stdlib-only boundary and packaged profiles; hot-path timing has little headroom. |
| **Total** | **100** | **95** | **PASS:** all acceptance criteria and Round 1 findings are resolved. |

## Verification results
- `make check`: **1,060 tests passed** in 694.992 seconds.
- `bin/sdlc validate --all --ci --base main`: **32 intents, 0 artifact errors**; older scope-size warnings remain.
- `scripts/cold-start.py --runs 20`: Round 2 post-suite Claude adapter median **24.4 ms** (0.6 ms headroom).
  A measurement during active `make check` load was 43.1 ms; loaded-host measurements are not representative of the
  quiet-run acceptance check.
- Guard corpus: 911-decision source/adapter parity passed; fixture SHA-256 is unchanged from `main`
  (`dced6dc0a6a19df65d903cfa17d6b087b9291a9e0faa0058a8cfaab0a70e6942`).
- Installed package bind and `CLAUDE_PLUGIN_ROOT` override tests passed; hook hot-path import tests passed without
  loading runtime `typing`.

## Verdict
PASS. Round 2 resolves the line-ending integrity finding with newline-preserving reads and byte-exact bind/unbind
tests, and closes the non-regular-target test gap for both commands. All five ACs pass. The post-suite adapter median
is 24.4 ms, below the 25 ms limit with 0.6 ms headroom; the human decides whether this is ready to merge.
