---
id: 0033
title: Canonical AGENTS.md & bind/unbind
status: Approved
spec: ./spec.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T11:11:28Z
approved-via: cli
approved-sha256: cf4ac870105004ec59257b23c5a6e5d137bbd77bbfa0e3897e1bab1d919a6a18
---

# Plan: Canonical AGENTS.md & bind/unbind

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Implement the binding feature at the CLI/resource boundary and leave governance evaluation untouched. Reuse
`asset_resources.resource/read_text()` for package `Traversable` assets, `machine.project_root()` and `machine.git()`
for caller/Git-root selection, `cli.COMMANDS` for public command dispatch, and
`adapters.claude_code.CAPABILITIES` plus `adapters.blocking_capable()` as the source for Claude's native-hook claim.
First establish packaged, capability-truthful templates; then implement a pure managed-region parser before any
filesystem mutations. Add bind and unbind as separate TDD slices over that parser, with target safety and atomic
replacement covered before broad compatibility checks. Finish with installed-resource, governance/hot-path, and
documentation checks. `core/` and `guards/` remain unchanged and binding commands do not call the decision port.

## Steps
- [x] **S1 — Packaged Guidance Templates & Harness Profiles**: Add packaged canonical guidance templates and
  explicit profiles for all four initial harnesses.
  - Files: `tests/test_packaging.py` (modify); `lib/sdlc_engine/resources/templates/bindings/agents.md` (create);
    `lib/sdlc_engine/resources/templates/bindings/gemini.md` (create);
    `lib/sdlc_engine/resources/defaults/harness-profiles.json` (create);
    `lib/sdlc_engine/asset_resources.py` (modify only if a binding-specific helper is needed);
    `lib/sdlc_engine/adapters/claude_code.py` and `lib/sdlc_engine/adapters/__init__.py` (read/reuse; modify only
    if the profile needs a narrowly scoped public capability query).
  - Red: add `PackageResources.test_binding_templates_are_packaged` to require both guidance resources through
    `asset_resources.read_text()`; add `test_binding_profiles_declare_truthful_capabilities` to require exactly the
    four supported ids, derive Claude's blocking statement from the existing Claude capability declarations, and
    require advisory-only wording for Codex, Gemini, and OpenCode. Verify these fail before assets/profile data exist.
  - Green: add deterministic, harness-specific template fragments/default profiles under package resources;
    load them using the existing `asset_resources` Traversable interface. Claude's text may describe synchronous
    blocking only as supplied by installed/enabled native hooks. Passive harness profiles explicitly state advisory
    enforcement and do not claim a runtime adapter or block.
  - Verify with both named tests and `PackageResources.test_cli_and_machine_resources_do_not_require_source_tree`.
  - Covers: R-1, R-4, AC-1, AC-4.
- [x] **S2 — Managed-Region Parser & Validator**: Implement strict deterministic parsing and validation independently
  of CLI and filesystem writes.
  - Files: `tests/test_bindings.py` (create); `lib/sdlc_engine/bindings.py` (create); packaged binding templates from
    S1 (read only).
  - Red: add `ManagedRegion.test_parse_one_valid_region_and_sorted_harness_sections`;
    `test_rejects_malformed_unmatched_reversed_duplicate_nested_and_unknown_reserved_markers`;
    `test_rejects_metadata_section_and_unknown_harness_mismatches`; and
    `test_render_preserves_unmanaged_prefix_and_suffix`. Assert parser/render operations reject every malformed
    form, including unsupported marker versions/names in the reserved namespace, before a caller can write.
  - Green: implement pure parse/validate/render helpers for exact v1 begin/end markers, one sorted unique metadata
    line, and exactly one `### Harness: <id>` section per listed supported harness. Refuse unknown reserved marker
    tokens, malformed/unmatched/reversed/duplicate/nested markers, duplicate/unsupported ids, and metadata/section
    mismatches. Keep unowned prefix/suffix bytes available to callers unchanged.
  - Verify with all named `ManagedRegion` tests; tests must demonstrate no partial parse result for invalid state.
  - Covers: R-2, AC-2.
- [x] **S3 — Atomic `sdlc bind <harness> [--dry-run]`**: Add idempotent bind/update with safe root targeting and
  read-only preview.
  - Files: `tests/test_bindings.py` (modify); `tests/test_cli.py` (modify); `lib/sdlc_engine/bindings.py` (modify);
    `lib/sdlc_engine/cli.py` (modify); reuse `lib/sdlc_engine/machine.py::project_root/git` and
    `lib/sdlc_engine/asset_resources.py`.
  - Red: add `BindingCLI.test_bind_targets_native_guidance_file_and_renders_all_profiles`;
    `test_bind_appends_unmanaged_file_and_is_idempotent`; `test_bind_updates_only_requested_co_bound_section`;
    `test_bind_dry_run_prints_diff_without_write_or_directory_creation`;
    `test_bind_rejects_symlink_outside_root_and_non_regular_target_without_write`; and
    `test_bind_malformed_marker_failure_keeps_target_bytes`. Add `CliSurface.test_bind_command_argument_and_exit_contracts`
    for accepted args, invalid ids/options and return codes. Confirm red before adding command routing or mutation.
  - Green: register `bind` in `cli.COMMANDS`; choose `AGENTS.md` for Claude/Codex/OpenCode and `GEMINI.md` for
    Gemini beneath `project_root()`. Generate/merge the requested section through S1/S2 helpers; append after
    unmanaged content, preserve other active sections, and produce deterministic idempotent output. Reject symlink,
    out-of-root, and non-regular targets. Validate all current bytes before mutation, then replace through a same-dir
    temporary file and atomic rename. `--dry-run` prints a deterministic unified diff (or full proposed text for a
    missing target) without creating directories or writing. Invalid/malformed inputs return non-zero without writes.
  - Verify named tests plus existing `PackageResources.test_cli_uses_cwd_git_toplevel` and
    `PackageResources.test_claude_hook_keeps_session_project` to ensure ordinary cwd targeting does not alter hook
    context or `CLAUDE_PLUGIN_ROOT` behavior.
  - Covers: R-1, R-2, R-4, AC-1, AC-2, AC-4.
- [x] **S4 — Reversible `sdlc unbind <harness>`**: Remove only the selected binding from its shared managed region.
  - Files: `tests/test_bindings.py` (modify); `tests/test_cli.py` (modify); `lib/sdlc_engine/bindings.py` (modify);
    `lib/sdlc_engine/cli.py` (modify).
  - Red: add `BindingCLI.test_unbind_removes_only_requested_harness_and_preserves_user_text`;
    `test_unbind_preserves_other_co_bound_harness_sections`; `test_unbind_removes_wrapper_and_only_deletes_empty_file`;
    `test_unbind_missing_or_unbound_harness_is_exit_zero_noop`; and
    `test_unbind_malformed_markers_fails_without_modifying_file`. Add
    `CliSurface.test_unbind_command_argument_and_exit_contracts`. Confirm bytes, file existence, `.aiops/`, and
    unrelated history files remain unchanged for the corresponding cases before implementation.
  - Green: register `unbind` in `cli.COMMANDS`; validate before editing, remove only the requested section/id, and
    retain/re-render other co-bound sections. When the last section is removed, remove the outer region and delete
    the guidance file only if no user-owned content remains. Missing file/block/id returns 0 without writes;
    malformed state returns non-zero without writes. Do not traverse or modify `.aiops/` or Git metadata.
  - Verify named tests, including no-op byte equality and final-file deletion behavior.
  - Covers: R-3, AC-3.
- [x] **S5 — Packaging, Governance Parity & Hot-Path Budget**: Verify installed-resource behavior and 0031
  invariants after binding support is present.
  - Files: `tests/test_packaging.py` (modify); `tests/test_bindings.py` (modify only if an installed binding test
    belongs there); `tests/test_core.py` and `tests/test_core_parity.py` (run; modify only if a specific missing
    regression assertion is identified); `tests/fixtures/guard-corpus.json` (strictly read/run only);
    `scripts/cold-start.py` (run only); `lib/sdlc_engine/core/` and `lib/sdlc_engine/guards/` (must remain
    harness-neutral and unchanged for this feature).
  - Red: add `PackageBuild.test_installed_binding_resources_and_profiles_without_checkout` to exercise bind guidance
    resource reads from a clean installed package with no sibling `lib/`; add
    `PackageBuild.test_installed_binding_preserves_claude_plugin_root_compatibility` to pin the existing plugin
    resource override. Add a binding/capability assertion only if the existing source and installed fail-closed tests
    do not cover the generated profile surface. Run each new assertion before making any required implementation
    adjustment.
  - Green/verify: make only necessary packaging/resource corrections. Run
    `Adapter.test_capability_modes_fail_closed`, `Adapter.test_corpus_through_the_adapter`,
    `Parity.test_corpus_matches` and existing installed capability tests. Verify via fresh `python -I` that the
    Claude hook import path does not load runtime `typing`; run `scripts/cold-start.py --runs 20` and require median
    `< 25 ms`. Keep the 911-entry corpus strictly read-only; do not modify `core/`, `guards/`, `ToolCall`, `Decision`,
    or the human approval gates.
  - Covers: R-4, R-5, AC-4, AC-5.
- [x] **S6 — Documentation & CLI Reference**: Document binding commands and distinguish advisory guidance from
  Claude's installed native blocking hooks.
  - Files: `tests/test_docs.py` (modify); `README.md`, `COMMANDS-QUICK-REF.md`, `docs/install.md`, and
    `docs/adoption.md` (modify as relevant).
  - Red: add `HarnessBindingDocs.test_bind_unbind_targets_and_capability_claims_documented` asserting the four
    accepted ids, `AGENTS.md`/`GEMINI.md` targets, bind/unbind and `--dry-run` syntax, Claude's installed/enabled
    hook qualification, and advisory-only wording for Codex/Gemini/OpenCode. Run before docs edits and confirm it
    fails.
  - Green: document commands, target file mapping, idempotency/dry-run and reversible unbind semantics, and truthful
    capability boundaries in the user-facing command/install guides. Keep standalone install and native plugin
    instructions consistent with 0032.
  - Verify with the named docs assertion and any existing documentation surface tests in `tests/test_docs.py`.
  - Covers: R-1, AC-1, AC-2.

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Parser accepts ambiguous or adversarial reserved markers | Medium | High: bind/unbind may alter user-owned instructions | Build a pure strict parser first; table-test malformed, reversed, duplicate, nested, unknown and mismatched forms; invoke no writer until full validation succeeds. |
| Concurrent edits or a failed write truncate guidance | Medium | High: user policy is lost | Validate the full target, reject symlinks/non-regular/out-of-root targets, use same-directory temporary output and atomic replacement, and assert original bytes on failure. |
| Shared AGENTS.md harnesses drift during one harness update/removal | Medium | Medium: stale or missing guidance | Store a sorted id list with one section per active id; test co-binding, update isolation, and selective unbind. |
| Capability text overstates enforcement | Low | High: user assumes advisory guidance blocks a tool | Render from explicit profiles; Claude text attributes blocking to installed/enabled native hooks; passive profiles require advisory-only assertions. |
| Added CLI/resource imports regress standalone packaging or Claude hook latency | Low | Medium: install failure or hook budget breach | Reuse existing Traversable loader, test installed package without checkout, retain plugin override, and measure 20-run cold-start median. |

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_packaging.py::PackageResources.test_binding_profiles_declare_truthful_capabilities`; `tests/test_bindings.py::BindingCLI.test_bind_targets_native_guidance_file_and_renders_all_profiles`; `tests/test_cli.py::CliSurface.test_bind_command_argument_and_exit_contracts`; `tests/test_docs.py::HarnessBindingDocs.test_bind_unbind_targets_and_capability_claims_documented` | unit / CLI / documentation | All four ids route to their native guidance target; generated descriptions make the Claude native-hook qualification and passive advisory status explicit; invalid identifiers do not write. |
| AC-2 | `tests/test_bindings.py::ManagedRegion.test_parse_one_valid_region_and_sorted_harness_sections`; `tests/test_bindings.py::ManagedRegion.test_rejects_malformed_unmatched_reversed_duplicate_nested_and_unknown_reserved_markers`; `tests/test_bindings.py::ManagedRegion.test_rejects_metadata_section_and_unknown_harness_mismatches`; `tests/test_bindings.py::BindingCLI.test_bind_appends_unmanaged_file_and_is_idempotent`; `tests/test_bindings.py::BindingCLI.test_bind_updates_only_requested_co_bound_section`; `tests/test_bindings.py::BindingCLI.test_bind_dry_run_prints_diff_without_write_or_directory_creation`; `tests/test_bindings.py::BindingCLI.test_bind_malformed_marker_failure_keeps_target_bytes` | unit / filesystem / CLI | Bind appends or updates only a valid managed region, preserves user text, is deterministic, previews read-only, and fails closed on every invalid marker/metadata shape. |
| AC-3 | `tests/test_bindings.py::BindingCLI.test_unbind_removes_only_requested_harness_and_preserves_user_text`; `tests/test_bindings.py::BindingCLI.test_unbind_preserves_other_co_bound_harness_sections`; `tests/test_bindings.py::BindingCLI.test_unbind_removes_wrapper_and_only_deletes_empty_file`; `tests/test_bindings.py::BindingCLI.test_unbind_missing_or_unbound_harness_is_exit_zero_noop`; `tests/test_bindings.py::BindingCLI.test_unbind_malformed_markers_fails_without_modifying_file`; `tests/test_cli.py::CliSurface.test_unbind_command_argument_and_exit_contracts` | filesystem / CLI | Selective unbind is reversible, retains other harnesses and user bytes, deletes only empty guidance files, is a no-op when absent, and refuses malformed files without writes. |
| AC-4 | `tests/test_packaging.py::PackageResources.test_binding_templates_are_packaged`; `tests/test_packaging.py::PackageBuild.test_installed_binding_resources_and_profiles_without_checkout`; `tests/test_packaging.py::PackageBuild.test_installed_binding_preserves_claude_plugin_root_compatibility`; `tests/test_packaging.py::PackageResources.test_cli_uses_cwd_git_toplevel`; `tests/test_packaging.py::PackageResources.test_claude_hook_keeps_session_project` | package / subprocess / integration | Guidance is loaded from packaged resources without sibling `lib/`; standalone and plugin resource selection work; nested Git worktree root and non-Git fallback are retained. |
| AC-5 | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`; `tests/test_core.py::Adapter.test_corpus_through_the_adapter`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20` | unit / corpus / subprocess / performance | Capability checks fail closed, all 911 recorded decisions remain identical, Claude hook imports no runtime `typing`, and measured cold-start median is below 25 ms. |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-17 | S6 | Updated the existing CLI inventory test alongside documentation assertions. | Adding the approved `bind` and `unbind` commands necessarily extends the command map, so the legacy fixed inventory assertion needed to include both new entries while still pinning every existing command. | S6 implementation commit |
