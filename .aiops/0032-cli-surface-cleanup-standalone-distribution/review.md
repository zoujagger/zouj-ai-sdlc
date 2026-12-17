---
id: 0032
verdict: CHANGES_REQUESTED
commit: c8807b9066a4d5e80fc5617d38b926c43df1aab4
score: 78/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-17
---

# Review: CLI Surface Cleanup & Standalone Distribution

<!-- State 5 PRE-REVIEW. Adversarial review of implementation at c8807b9. -->

## Summary
The implementation separates the Claude state hook dispatcher from the 21-command public CLI, packages the runtime
assets, and adds a reproducible PEP 621/517 distribution with cwd/Git repository discovery. Local verification passes,
including the unchanged 911-decision corpus and a 24.5 ms latest adapter median. **CHANGES_REQUESTED:** the new package
tests require the `build` frontend, but the normal GitHub CI setup does not install it, so the required check is not
reproducible on a clean CI runner.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_cli.py::CliSurface.test_all_public_commands_and_exit_contracts`, `CliHooks.test_canonical_dispatch_and_legacy_aliases`; `tests/test_shell_hooks.py::ShellHooks.test_hook_manifest_and_engine_dispatch_compatibility`; `tests/test_docs.py::StandaloneDistribution.test_cli_and_hook_surface_documented`. All 21 public names remain registered; `cli_hooks` dispatches all five state events; old direct aliases are shown as deprecated. |
| AC-2 | ⚠️ partial | `tests/test_packaging.py::PackageBuild.test_pep621_metadata_and_console_entry_point`, `test_sdist_and_wheel_repeat_build_hashes`, `test_clean_installs_run_without_checkout`; `tests/test_docs.py::StandaloneDistribution.test_pinned_uvx_pipx_and_plugin_install_paths`. Local builds have matching sdist/wheel hashes and both artifacts install outside the checkout. However, CI does not install the `build` frontend required by these tests (`.github/workflows/ci.yml`, install step before `make check`). |
| AC-3 | ✅ met | `tests/test_packaging.py::PackageResources.test_runtime_assets_use_package_traversables`, `test_cli_and_machine_resources_do_not_require_source_tree`, `test_cli_uses_cwd_git_toplevel`, `test_claude_hook_keeps_session_project`; `tests/test_shell_hooks.py::ShellHooks.test_engine_guard_fails_closed_when_the_engine_cannot_load`. Traversable package resources work without sibling `lib/`; nested worktrees resolve to Git top-level; hook/session project and `CLAUDE_PLUGIN_ROOT` lookups remain supported. |
| AC-4 | ✅ met | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`, `test_corpus_through_the_adapter`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_adapter_retains_capability_fail_closed`. The fixture hash matches `main` (`dced6dc0…e6942`), and source plus installed checks reject missing, unknown, passive, or mismatched blocking capability declarations. |
| AC-5 | ✅ met, marginal | `tests/test_core.py::Adapter.test_imports_stay_light`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20`. The adapter import/invocation stays free of runtime `typing`; latest median is 24.5 ms. An immediately preceding run measured 27.7 ms, so the budget is sensitive to host load and has little headroom. |

### Adversarial findings
- **[HIGH] CI lacks the package build frontend.** `tests/test_packaging.py::PackageBuild._build_twice` invokes `python -m build`; `.github/workflows/ci.yml` installs Ruff but not `build` before `make check`. This workstation has `build==1.5.1`, which is why all local tests pass. On a clean runner without that module, package build tests fail before validating the distribution. Pin/install the build frontend in CI (or make the project test command provision it reproducibly) and verify the workflow environment.
- **[MEDIUM] Cold-start margin is narrow.** Repeated 20-run medians include both 24.5 ms and 27.7 ms. The latest run meets AC-5, but a small amount of host load can cross the hard threshold. Keep the timing result tied to a quiet, same-machine run and consider reducing import overhead if subsequent clean runs remain above budget.
- No changes were found to `core/`, `guards/`, `Decision`, or the guard-corpus fixture. The resource loader honors package Traversables and checks the configured plugin root when a plugin asset override exists. The late compatibility fix restores the legacy backstop helper, schema override, and mismatched `CLAUDE_PROJECT_DIR` refusal.

## Security
No new direct exploit path was found in the reviewed diff. Repository selection for ordinary calls starts at caller cwd and resolves the Git worktree top; `init`/`setup` retain the refusal when `CLAUDE_PROJECT_DIR` points elsewhere. Required resource reads raise when absent, and hook shell failures preserve fail-closed status handling. The CI issue is a release/verification integrity risk: the package behavior is not continuously checked in the clean runner until its build frontend is declared there.

## Plan conformance
S1–S6 are checked complete in the approved plan. The commits follow the planned dependency order: `a0ca496` CLI/hooks, `c11f896` assets, `4e99510` repository discovery, `e1686f0` packaging, `6ac3f52` governance/hot-path checks, and `8468ce8` docs. `c8807b9` restores three compatibility/safety behaviors exposed by the full suite. No implementation changes were made to the locked intent or spec; the corpus fixture was not edited. One plan risk was not fully closed: the package build tool is present locally but absent from the checked-in CI dependency installation.

## Test-first evidence
- **S1 — CLI and hook dispatch:** Added public command inventory, canonical `sdlc hook <event>`, legacy alias, and plugin script compatibility assertions before extraction. Red showed missing `cli_hooks`/deprecated alias behavior; green passed the focused CLI and shell-hook checks. Later full-suite Red exposed that an existing caller expected `cli._arm_backstop`; `c8807b9` restored a lazy compatibility wrapper, and `test_guards.Watchdog.test_cli_backstop` passed.
- **S2 — packaged assets:** Added Traversable, missing-required-resource, and source-tree-independent resource tests first. Red showed the package loader/tree was absent; after packaging the resources and switching lookups, the tests passed. Full-suite Red then exposed that an invalid schema under `CLAUDE_PLUGIN_ROOT` was ignored; `c8807b9` restored plugin-root schema override behavior and `ShellHooks.test_engine_guard_fails_closed_when_the_engine_cannot_load` passed.
- **S3 — repository discovery:** `PackageResources.test_cli_uses_cwd_git_toplevel` first demonstrated that `CLAUDE_PROJECT_DIR` could select the decoy repo instead of caller cwd. The cwd/Git-top-level resolution passed for nested worktree and non-Git fallback. Full-suite Red exposed the separate init/setup mismatch refusal; `c8807b9` restored it, and `Setup.Roots.test_root_is_the_working_directorys_repo` passed.
- **S4 — packaging:** The metadata/build/install tests were added before `pyproject.toml`. Red showed missing metadata/build inputs; repeat-build testing then revealed wall-clock sdist metadata. `scripts/build-package.py` normalizes archive metadata. `PackageBuild.test_sdist_and_wheel_repeat_build_hashes` and `test_clean_installs_run_without_checkout` passed, including wheel and sdist installs in isolated environments. CI dependency provisioning remains unresolved (AC-2 finding above).
- **S5 — governance and hot path:** Installed-package tests cover no runtime `typing` import and fail-closed capability modes. Source tests `Adapter.test_capability_modes_fail_closed`, `test_corpus_through_the_adapter`, `test_imports_stay_light`, and `Parity.test_corpus_matches` passed; the fixture hash is unchanged. The latest `--runs 20` median was 24.5 ms.
- **S6 — docs:** Added documentation assertions before updating the README, quick reference, install guide, and adoption guide. The initial Red exposed missing CLI inventory and install paths; `StandaloneDistribution` and existing `test_cli.Docs` passed after documentation updates.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 31 | AC-2 is locally demonstrated but not wired to a known-clean CI dependency environment. |
| Security | 25 | 22 | Repository identity, packaged resource failure, and hook fail-closed behavior are preserved. |
| Test quality & test-first | 20 | 14 | Broad red/green coverage and corpus parity; package build tests rely on an undeclared frontend in CI. |
| Plan conformance | 10 | 8 | All six steps are complete; the plan's reproducibility-in-CI risk remains open. |
| Maintainability | 5 | 3 | Resource duplication and the normalization helper need ongoing synchronization/build-tool ownership. |
| **Total** | **100** | **78** | CHANGES_REQUESTED: resolve the CI build frontend gap; cold-start also has little margin. |

## Verification results
- `make check`: **1,035 tests passed** in 685.921 s on this workstation.
- `bin/sdlc validate --all --ci --base main`: **31 intents, 0 artifact errors**; existing scope-size warnings remain on older specs.
- `scripts/cold-start.py --runs 20`: latest Claude adapter median **24.5 ms** (<25 ms); one preceding run was 27.7 ms.
- Guard corpus: 911-decision source/adapter parity passed; fixture SHA-256 is unchanged from `main` (`dced6dc0a6a19df65d903cfa17d6b087b9291a9e0faa0058a8cfaab0a70e6942`).
- PEP 621 metadata, repeat sdist/wheel hash comparison, archive resource contents, and isolated clean-environment installs passed locally.

## Verdict
CHANGES_REQUESTED. The implementation meets the functional CLI, hook, resource, repository, and deterministic-governance criteria in local verification. AC-2 still needs a reproducible clean CI build environment: install/pin the `build` frontend in the workflow and confirm `make check` there. Recheck the cold-start median under the documented same-machine conditions. The human decides whether the change is ready to merge.
