---
id: 0032
verdict: PASS
commit: d2dc0c9559c0c54796f1940b2e524999e86938dc
score: 92/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-17
---

# Review: CLI Surface Cleanup & Standalone Distribution

<!-- State 5 PRE-REVIEW. Round 2 verifies the CI build dependency finding against d2dc0c9. -->

## Summary
The implementation separates the Claude state hook dispatcher from the 21-command public CLI, packages the runtime
assets, and adds a reproducible PEP 621/517 distribution with cwd/Git repository discovery. Round 2 pins the `build`
frontend in CI before `make check`; the package backend remains isolated and pinned. The full local suite and validator
pass, the 911-decision corpus is unchanged, and the latest adapter median is 24.4 ms. **PASS, 92/100:** all five
acceptance criteria are met; cold-start remains close to its 25 ms limit under host load.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_cli.py::CliSurface.test_all_public_commands_and_exit_contracts`, `CliHooks.test_canonical_dispatch_and_legacy_aliases`; `tests/test_shell_hooks.py::ShellHooks.test_hook_manifest_and_engine_dispatch_compatibility`; `tests/test_docs.py::StandaloneDistribution.test_cli_and_hook_surface_documented`. All 21 public names remain registered; `cli_hooks` dispatches all five state events; old direct aliases are shown as deprecated. |
| AC-2 | ✅ met | `tests/test_packaging.py::PackageBuild.test_pep621_metadata_and_console_entry_point`, `test_sdist_and_wheel_repeat_build_hashes`, `test_clean_installs_run_without_checkout`; `tests/test_docs.py::StandaloneDistribution.test_pinned_uvx_pipx_and_plugin_install_paths`. Repeat sdist/wheel hashes match and both artifacts install outside the checkout. `.github/workflows/ci.yml` pins `build==1.5.1` before `make check`; project builds use isolated `setuptools==83.0.0`. |
| AC-3 | ✅ met | `tests/test_packaging.py::PackageResources.test_runtime_assets_use_package_traversables`, `test_cli_and_machine_resources_do_not_require_source_tree`, `test_cli_uses_cwd_git_toplevel`, `test_claude_hook_keeps_session_project`; `tests/test_shell_hooks.py::ShellHooks.test_engine_guard_fails_closed_when_the_engine_cannot_load`. Traversable package resources work without sibling `lib/`; nested worktrees resolve to Git top-level; hook/session project and `CLAUDE_PLUGIN_ROOT` lookups remain supported. |
| AC-4 | ✅ met | `tests/test_core.py::Adapter.test_capability_modes_fail_closed`, `test_corpus_through_the_adapter`; `tests/test_core_parity.py::Parity.test_corpus_matches`; `tests/test_packaging.py::PackageBuild.test_installed_adapter_retains_capability_fail_closed`. The fixture hash matches `main` (`dced6dc0…e6942`), and source plus installed checks reject missing, unknown, passive, or mismatched blocking capability declarations. |
| AC-5 | ✅ met | `tests/test_core.py::Adapter.test_imports_stay_light`; `tests/test_packaging.py::PackageBuild.test_installed_hook_import_does_not_load_typing`; `scripts/cold-start.py --runs 20`. The adapter import/invocation stays free of runtime `typing`; latest median is 24.4 ms. Earlier loaded-host samples reached 27.7 ms, so the result has limited headroom. |

### Adversarial findings
- **[HIGH] CI build frontend — resolved in Round 2.** `.github/workflows/ci.yml` now installs `build==1.5.1` before `make check`; PEP 517 build isolation still installs the exact `setuptools==83.0.0` backend declared by `pyproject.toml`. Local `make check` passes with the pinned frontend, and a workflow-order inspection confirmed installation precedes the tests. A GitHub-hosted run has not yet been observed in this review.
- **[MEDIUM] Cold-start margin remains narrow.** The latest 20-run median is 24.4 ms; previous samples include 24.5 ms and 27.7 ms under higher host load. AC-5 passes on the latest same-machine run, but keep subsequent release measurements on a quiet host and investigate if repeated clean runs exceed 25 ms.
- No changes were found to `core/`, `guards/`, `Decision`, or the guard-corpus fixture. The resource loader honors package Traversables and checks the configured plugin root when a plugin asset override exists. The late compatibility fix restores the legacy backstop helper, schema override, and mismatched `CLAUDE_PROJECT_DIR` refusal.

## Security
No new direct exploit path was found in the reviewed diff. Repository selection for ordinary calls starts at caller cwd and resolves the Git worktree top; `init`/`setup` retain the refusal when `CLAUDE_PROJECT_DIR` points elsewhere. Required resource reads raise when absent, and hook shell failures preserve fail-closed status handling. Round 2 closes the package-test dependency gap by pinning the build frontend in the workflow; actual hosted-run confirmation remains external to this local review.

## Plan conformance
S1–S6 are checked complete in the approved plan. The commits follow the planned dependency order: `a0ca496` CLI/hooks, `c11f896` assets, `4e99510` repository discovery, `e1686f0` packaging, `6ac3f52` governance/hot-path checks, and `8468ce8` docs. `c8807b9` restores three compatibility/safety behaviors exposed by the full suite. Round 2 adds the pinned build frontend to CI (`d2dc0c9`). No implementation changes were made to the locked intent, spec, or plan; the corpus fixture was not edited.

## Test-first evidence
- **S1 — CLI and hook dispatch:** Added public command inventory, canonical `sdlc hook <event>`, legacy alias, and plugin script compatibility assertions before extraction. Red showed missing `cli_hooks`/deprecated alias behavior; green passed the focused CLI and shell-hook checks. Later full-suite Red exposed that an existing caller expected `cli._arm_backstop`; `c8807b9` restored a lazy compatibility wrapper, and `test_guards.Watchdog.test_cli_backstop` passed.
- **S2 — packaged assets:** Added Traversable, missing-required-resource, and source-tree-independent resource tests first. Red showed the package loader/tree was absent; after packaging the resources and switching lookups, the tests passed. Full-suite Red then exposed that an invalid schema under `CLAUDE_PLUGIN_ROOT` was ignored; `c8807b9` restored plugin-root schema override behavior and `ShellHooks.test_engine_guard_fails_closed_when_the_engine_cannot_load` passed.
- **S3 — repository discovery:** `PackageResources.test_cli_uses_cwd_git_toplevel` first demonstrated that `CLAUDE_PROJECT_DIR` could select the decoy repo instead of caller cwd. The cwd/Git-top-level resolution passed for nested worktree and non-Git fallback. Full-suite Red exposed the separate init/setup mismatch refusal; `c8807b9` restored it, and `Setup.Roots.test_root_is_the_working_directorys_repo` passed.
- **S4 — packaging:** The metadata/build/install tests were added before `pyproject.toml`. Red showed missing metadata/build inputs; repeat-build testing then revealed wall-clock sdist metadata. `scripts/build-package.py` normalizes archive metadata. `PackageBuild.test_sdist_and_wheel_repeat_build_hashes` and `test_clean_installs_run_without_checkout` passed, including wheel and sdist installs in isolated environments. **Round 2:** `.github/workflows/ci.yml` now pins `build==1.5.1` before `make check`; inspection verified the order and local `make check` passed with that frontend. The PEP 517 backend stays isolated and pinned to setuptools 83.0.0.
- **S5 — governance and hot path:** Installed-package tests cover no runtime `typing` import and fail-closed capability modes. Source tests `Adapter.test_capability_modes_fail_closed`, `test_corpus_through_the_adapter`, `test_imports_stay_light`, and `Parity.test_corpus_matches` passed; the fixture hash is unchanged. The latest `--runs 20` median was 24.4 ms.
- **S6 — docs:** Added documentation assertions before updating the README, quick reference, install guide, and adoption guide. The initial Red exposed missing CLI inventory and install paths; `StandaloneDistribution` and existing `test_cli.Docs` passed after documentation updates.

## Score
| Dimension | Weight | Score | Notes |
|---|---:|---:|---|
| Spec conformance | 40 | 40 | All five ACs are covered, including pinned CI build tooling and package install verification. |
| Security | 25 | 23 | Repository identity, packaged resource failure, and hook fail-closed behavior are preserved. |
| Test quality & test-first | 20 | 18 | Red/green coverage and 911-decision parity; CI now provisions its pinned build frontend. |
| Plan conformance | 10 | 7 | All six steps are complete; Round 2 closes the package verification dependency gap. |
| Maintainability | 5 | 4 | Pinned build frontend and isolated backend make packaging verification repeatable; cold-start margin remains narrow. |
| **Total** | **100** | **92** | PASS: all ACs met; no blocking finding remains. |

## Verification results
- `make check`: **1,035 tests passed** in 690.056 s on this workstation after the CI workflow change.
- `bin/sdlc validate --all --ci --base main`: **31 intents, 0 artifact errors**; existing scope-size warnings remain on older specs.
- `scripts/cold-start.py --runs 20`: Claude adapter median **24.4 ms** (<25 ms); earlier loaded-host samples include 24.5 ms and 27.7 ms.
- Guard corpus: 911-decision source/adapter parity passed; fixture SHA-256 is unchanged from `main` (`dced6dc0a6a19df65d903cfa17d6b087b9291a9e0faa0058a8cfaab0a70e6942`).
- PEP 621 metadata, repeat sdist/wheel hash comparison, archive resource contents, and isolated clean-environment installs passed locally. Workflow inspection confirmed `build==1.5.1` installs before `make check`; `pyproject.toml` pins isolated `setuptools==83.0.0`.

## Verdict
PASS. Round 2 resolves the CI package-build frontend finding by pinning `build==1.5.1` before `make check`, with the project backend built in isolation using `setuptools==83.0.0`. Local full verification passes, all five ACs are met, and the latest cold-start median is below 25 ms. Timing remains load-sensitive; the human decides whether the change is ready to merge.
