---
id: 0032
title: CLI Surface Cleanup & Standalone Distribution
status: Approved
spec: ./spec.md
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T21:08:31Z
approved-via: cli
approved-sha256: 8d0f4381baab69784095bcd5becc5a9a37ba2a044ddeb4c3c924859dbaa7c26e
---

# Plan: CLI Surface Cleanup & Standalone Distribution

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Implement the change in dependency order: pin the existing CLI and hook contracts before extracting dispatch; add a
single Traversable-based resource layer and repository-root tests before migrating resource consumers; then build and
install the package from that resource layout; finally run guard/performance regressions and document the supported
install and command surfaces. Preserve the 0031 boundaries: Claude tool events remain in
`adapters/claude_code.py` and decisions continue through `core.port.decide(ToolCall) -> Decision`; the new
`cli_hooks.py` handles only the existing state-engine prompt/session/approval/inner-loop events. The key current
entry points are `bin/sdlc`, `cli.py::COMMANDS`, `cli.py::HOOKS`, `machine.py::project_root`, and `hooks/engine.sh`.
Runtime data currently lives in top-level `schemas/`, `templates/`, and `defaults/`; its consumers include
`machine.py`, `cli.py`, `lifecycle.py`, `rules.py`, `secret_scan.py`, `stacks.py`, `setup.py`, `guards/`, and
`adapters/claude_code.py`. Existing verification to reuse includes `tests/test_cli.py`, `tests/test_shell_hooks.py`,
`tests/test_core.py::Adapter`, `tests/test_core_parity.py::Parity.test_corpus_matches`, and
`scripts/cold-start.py --runs 20`. The actual Claude manifest is `hooks/hooks.json` (under the plugin checkout); its
referenced shell scripts must continue to launch through `CLAUDE_PLUGIN_ROOT`.

## Steps
- [x] **S1 — CLI & Hook Dispatch Separation**: Lock the current public command inventory and plugin hook entry points,
  then extract state-engine hook handlers to `cli_hooks.py`.
  - Files: `tests/test_cli.py` (modify); `tests/test_shell_hooks.py` (modify); `lib/sdlc_engine/cli_hooks.py`
    (create); `lib/sdlc_engine/cli.py` (modify); `hooks/engine.sh` and `hooks/hooks.json` (modify only if required to
    route through the canonical namespace; preserve the existing script paths and event matchers).
  - Red: add `CliSurface.test_all_public_commands_and_exit_contracts` to pin all 21 command names and help/error
    statuses; add `CliHooks.test_canonical_dispatch_and_legacy_aliases` to require the five `sdlc hook <event>` routes
    and deprecated direct event aliases; add `ShellHooks.test_hook_manifest_and_engine_dispatch_compatibility` to
    verify every `hooks/hooks.json` executable exists and `engine.sh` sends each existing event through the
    dispatcher. These fail because hook functions currently live in `cli.py` and direct aliases/help notices are not
    defined.
  - Green: extract `HOOKS` handlers and their hook-only helpers into `cli_hooks.py`; route `sdlc hook <event>` to
    them; preserve direct legacy event aliases with deprecation notices in help; keep the `COMMANDS` inventory,
    flags, output, and return values unchanged. Keep all current plugin hook scripts and event ordering compatible.
  - Verify with the named tests plus existing `tests/test_cli.py::SetupCommand.test_through_the_shell_hook`,
    `tests/test_shell_hooks.py::ShellHooks.test_hooks_json_references_existing_executables`, and
    `tests/test_shell_hooks.py::ShellHooks.test_engine_wrapper_is_dormant_without_aiops`.
  - Covers: R-1, R-2, AC-1.
- [x] **S2 — Packaged Runtime Assets**: Add a resource access layer and move/copy the runtime schemas, templates,
  defaults and reference text into the `sdlc_engine` package before switching consumers.
  - Files: `tests/test_packaging.py` (create); `lib/sdlc_engine/asset_resources.py` (create);
    `lib/sdlc_engine/resources/` (create, package data); `lib/sdlc_engine/machine.py`, `cli.py`, `lifecycle.py`,
    `rules.py`, `secret_scan.py`, `stacks.py`, `setup.py`, `approvals.py`, `guards/`, and
    `adapters/claude_code.py` (modify only at their existing resource lookups); top-level `schemas/`, `templates/`,
    `defaults/`, `skills/`, and plugin files (retain the native-plugin compatibility layout as needed).
  - Red: add `PackageResources.test_runtime_assets_use_package_traversables` to load schemas, artifact/scaffold
    templates, defaults/reference lists, and hook bootstrap text from an installed-like package tree without a
    sibling checkout; add `test_required_package_asset_missing_fails_closed` to require a clear fail-closed error for
    missing required data. Confirm they fail before implementation because resources currently resolve from
    `PLUGIN_ROOT / ...` paths outside `sdlc_engine`.
  - Green: bundle the complete runtime asset set under the `sdlc_engine` package and implement access through
    `importlib.resources.files("sdlc_engine")` with Traversable-compatible reads; retain the plugin-root lookup for
    Claude-owned hook scripts and plugin assets, without a second divergent copy of engine defaults.
  - Verify with both new tests and existing `tests/test_cli.py::Init.test_scaffolds_without_overwriting`,
    `tests/test_lifecycle.py::InstallState.test_init_records_every_file`, and
    `tests/test_core.py::Lists.test_missing_plugin_list_is_unusable`.
  - Covers: R-4, AC-3.
- [x] **S3 — Repository Discovery**: Separate ordinary CLI repository selection from Claude session context and
  resolve nested worktree calls from the caller's current directory.
  - Files: `tests/test_packaging.py` (modify); `tests/test_engine.py` (modify);
    `lib/sdlc_engine/machine.py` (modify); `lib/sdlc_engine/cli.py` and `cli_hooks.py` (modify only to pass explicit
    repo context); `hooks/engine.sh` (modify only if needed to preserve its existing event/project context).
  - Red: add `PackageResources.test_cli_uses_cwd_git_toplevel` for a nested directory in a Git worktree, a caller cwd
    that differs from `CLAUDE_PROJECT_DIR`, and a non-Git cwd fallback; add `test_claude_hook_keeps_session_project`
    to pin existing hook event/payload/session project selection and `CLAUDE_PLUGIN_ROOT`. Confirm ordinary command
    lookup currently prioritizes `CLAUDE_PROJECT_DIR` in `machine.project_root()` and fails the new cwd contract.
  - Green: for ordinary CLI calls, begin repository lookup at `os.getcwd()` and resolve with
    `git rev-parse --show-toplevel`, retaining the documented non-Git cwd fallback; pass hook event `cwd` and
    `CLAUDE_PROJECT_DIR` explicitly along the Claude hook path so session/project checks and plugin-root behavior do
    not change.
  - Verify with the new tests and existing `tests/test_cli.py::SetupCommand.test_refused_outside_the_session_repo`,
    `tests/test_cli.py::SetupCommand.test_worktree_redirect_is_refused`, and
    `tests/test_engine.py::States.test_walks_the_five_states`.
  - Covers: R-4, AC-3.
- [x] **S4 — PEP 621 / PEP 517 Packaging & Reproducible Build**: Declare the project package and console entry point,
  then prove its source and wheel artifacts can be rebuilt and run outside the checkout.
  - Files: `tests/test_packaging.py` (modify); `pyproject.toml` (create); `MANIFEST.in` or equivalent explicit source
    inclusion (create only if needed); `lib/sdlc_engine/` package/resource layout (modify); `Makefile` and
    `.github/workflows/` (modify only to expose package verification in the normal check/CI path);
    `scripts/check-package.py` (create only if the isolated build/install logic is clearer as a reusable command).
  - Red: add `PackageBuild.test_pep621_metadata_and_console_entry_point`,
    `test_sdist_and_wheel_repeat_build_hashes`, and `test_clean_installs_run_without_checkout`. Assert
    `requires-python = ">=3.9"`, `dependencies = []`, `[project.scripts] sdlc = "sdlc_engine.cli:main"`, all
    runtime resources are in both artifacts, repeated isolated builds have matching sdist/wheel hashes, and each
    artifact installs in an isolated environment where `sdlc --help` and a temporary initialized-repository
    command work without source paths. These fail before the package manifest/artifact exists.
  - Green: add PEP 621 / PEP 517 metadata, declare a pinned build backend and package-data inclusion, create sdist
    and wheel reproducibly, and verify both installed artifacts. Exercise local artifacts with isolated installs; do
    not upload to PyPI. Documentable `uvx` and `pipx` version pins must match the package name and console entry
    point.
  - Verify with the three new `PackageBuild` tests, inspecting artifact metadata and contents, and by running the
    isolated executable with no checkout or sibling `lib/` available.
  - Covers: R-3, AC-2.
- [ ] **S5 — Governance & Hot-Path Budget Verification**: Add installed-package regression coverage, then prove the
  0031 governance guarantees and cold-start budget survive resource and CLI changes.
  - Files: `tests/test_packaging.py` (modify); `tests/test_core.py` (modify only if a package-path assertion is
    missing); `tests/test_core_parity.py` and `tests/fixtures/guard-corpus.json` (read/run only; fixture is strictly
    read-only); `scripts/cold-start.py` (run only unless a deterministic assertion is missing);
    `lib/sdlc_engine/core/` and `lib/sdlc_engine/guards/` (no harness-specific behavior or contract changes).
  - Red: add `PackageBuild.test_installed_hook_import_does_not_load_typing` using a fresh `python -I` process with
    only the installed artifact on `sys.path`, and `test_installed_adapter_retains_capability_fail_closed` for
    missing/unknown/non-blocking declarations. Verify failure before any hot-path/package import adjustment. Keep and
    run `Adapter.test_capability_modes_fail_closed`, `Adapter.test_imports_stay_light`,
    `Adapter.test_corpus_through_the_adapter`, and `Parity.test_corpus_matches` unchanged; never re-record the
    fixture.
  - Green/verification: make only the minimum packaging/import adjustment needed to keep `typing` out of the
    adapter's runtime dependency path. Run parity and capability tests, then
    `scripts/cold-start.py --runs 20`; require the Claude adapter median `< 25 ms`. If performance regresses, fix the
    import/resource boundary before continuing.
  - Covers: R-5, AC-4, AC-5.
- [ ] **S6 — Documentation & Surface Reference**: Pin the help/install wording in a failing documentation test,
  then update the command and distribution references.
  - Files: `tests/test_docs.py` (modify); `README.md`, `COMMANDS-QUICK-REF.md`, `docs/install.md`, and
    `docs/adoption.md` (modify); `.claude-plugin/` docs/metadata only if a packaging reference requires correction.
  - Red: add `StandaloneDistribution.test_cli_and_hook_surface_documented` asserting the public 21-command inventory,
    internal hook namespace and deprecation notice, plus `test_pinned_uvx_pipx_and_plugin_install_paths` asserting
    the exact version-pinned `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` and `pipx install zouj-ai-sdlc==X.Y.Z` commands
    and equal mention of the native Claude plugin path. Run before changing docs and confirm the assertions fail.
  - Green: update install and quick-reference docs with the stable command inventory, hook/public boundary, clean
    standalone install flow, exact pinned commands and native plugin choice; explain that PyPI publication follows a
    tagged release and is not part of this intent.
  - Verify with both documentation tests and the existing docs/install guidance assertions in `tests/test_cli.py::Docs`.
  - Covers: R-3, R-6, AC-1, AC-2.

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Resource migration omits a runtime file or changes the Claude plugin's selected asset | Medium | High: installed CLI or guard behavior changes | Inventory consumers of schemas, templates, defaults, bootstrap text and plugin assets; test both packaged resources and `CLAUDE_PLUGIN_ROOT` fallback before switching callers. |
| Package entry point or data inclusion differs between sdist and wheel | Medium | High: one install frontend works while another fails | Inspect both artifacts, compare repeated build hashes, and install each in a clean environment with no source checkout. |
| Cwd/Git discovery chooses another repo inside Claude or a worktree | Medium | High: actions can target the wrong `.aiops/` state | Test nested worktree, cwd/session mismatch and non-Git fallback; preserve explicit hook context and existing identity refusals. |
| Splitting `cli_hooks` changes status, message, or event ordering | Medium | High: plugin hooks allow/block differently | Red tests pin 21 commands, all 5 state events, direct legacy aliases, manifest scripts and 0/2 exit behavior before extraction. |
| Resource imports or package bootstrap load `typing` or exceed the hook budget | Medium | Medium: cold-start violates 0031 | Keep package-resource and CLI imports out of the adapter path; fresh-process import check and 20-run same-machine median gate. |
| Reproducibility checks depend on undeclared local build tools | Low | Medium: CI results differ by machine | Pin the build backend separately from runtime dependencies and run the same isolated build command in CI and locally. |

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_cli.py::CliSurface.test_all_public_commands_and_exit_contracts`; `tests/test_cli.py::CliHooks.test_canonical_dispatch_and_legacy_aliases`; `tests/test_shell_hooks.py::ShellHooks.test_hook_manifest_and_engine_dispatch_compatibility`; `tests/test_docs.py::StandaloneDistribution.test_cli_and_hook_surface_documented` | unit / integration / documentation | All 21 commands and legacy direct event aliases retain their contract; canonical hook routes and every installed plugin hook launcher remain compatible and documented. |
| AC-2 | `tests/test_packaging.py::PackageBuild.test_pep621_metadata_and_console_entry_point`; `tests/test_packaging.py::PackageBuild.test_sdist_and_wheel_repeat_build_hashes`; `tests/test_packaging.py::PackageBuild.test_clean_installs_run_without_checkout`; `tests/test_docs.py::StandaloneDistribution.test_pinned_uvx_pipx_and_plugin_install_paths` | build / install / documentation | Required metadata, reproducible sdist/wheel hashes, installed CLI execution outside the checkout, and exact pinned frontend instructions. |
| AC-3 | `tests/test_packaging.py::PackageResources.test_runtime_assets_use_package_traversables`; `tests/test_packaging.py::PackageResources.test_cli_uses_cwd_git_toplevel`; `tests/test_packaging.py::PackageResources.test_claude_hook_keeps_session_project` | install / integration | Package data is read through `importlib.resources`, cwd and nested Git worktree select the repository, and Claude hook context/plugin root remains compatible. |
| AC-4 | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`; `tests/test_core.py::Adapter.test_corpus_through_the_adapter`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_adapter_retains_capability_fail_closed` | unit / corpus / installed-package | All 911 recorded decisions remain identical, and unsupported blocking capabilities fail closed in source and installed forms. |
| AC-5 | `tests/test_core.py::Adapter.test_imports_stay_light`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20` | subprocess / performance | No runtime `typing` import on either Claude hook path; measured adapter cold-start median remains below 25 ms. |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
