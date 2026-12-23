---
id: 0047
title: Smoke-test the package's install methods in CI and document only uv and pip
status: Approved
risk: low
intent: ./intent.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T12:24:32Z
approved-via: prompt
approved-sha256: feed70c685a403ab3bdd0b2cab8cfeabcf57e9fe041d8d3cff8553750c247910
---

# Spec: Smoke-test the package's install methods in CI and document only uv and pip

## Summary
A new CI job, `install-smoke`, builds the wheel and installs it with pip in a virtualenv, `uv tool install` and
`uvx --from <wheel>`, then runs three `sdlc` commands from each install. Once those checks pass locally, the
standalone CLI docs change to uv (recommended) and pip in a virtualenv, and stop naming `pipx`. This covers all four
outcomes of the intent.

## Requirements
- **R-1 One script, run locally and in CI.** `scripts/smoke-install.py <wheel>` runs the three methods in order. Each
  method gets its own temporary directory outside the checkout, with its own `HOME` and its own uv tool, bin and cache
  directories, so it neither uses nor changes what the machine already has installed.
- **R-2 Three checks per method**, run in a new, empty git repository with one commit:
  - `sdlc --help` exits 0;
  - `sdlc --version` prints exactly `zouj-ai-sdlc <the wheel's version>`, which proves the wheel under test is the one
    that ran;
  - `sdlc setup --dry-run` exits 0, prints `dry run: nothing was written.`, and leaves `git status` empty.
- **R-3 The built wheel, never PyPI.** pip runs with `--no-index`; uv runs with `--offline`. The package has no
  dependency, so neither needs an index, and a dependency added by mistake fails the job.
- **R-4 Every method is reported.** A failing method doesn't stop the others. Each ends in one `ok <method>` or
  `FAIL <method>: <command>` line; in GitHub Actions a failure is also an `::error::` line naming the method. The script
  exits 1 if any method failed, and also if the wheel or `uv` is missing: nothing is skipped silently. Each command has
  a timeout.
- **R-5 The CI job.** `install-smoke` in `.github/workflows/ci.yml` runs on the workflow's existing triggers (pull
  requests and pushes to `main`), on `ubuntu-latest` with Python 3.12. It installs `build==1.6.1` and an exact version
  of uv with pip, builds with `scripts/build-package.py --wheel`, and runs the script. It adds no permission, secret or
  third-party action, and its checkout doesn't keep the token.
- **R-6 README, Standalone CLI section.** It shows, pinned to the current release:
  - `uv tool install zouj-ai-sdlc==0.7.3` to keep the command (recommended);
  - `uvx --from zouj-ai-sdlc==0.7.3 sdlc --help` to run it once;
  - pip in a virtualenv as the standard fallback: create it, install the pinned package, run its `sdlc`.
- **R-7 Other current docs.** `docs/install.md`, `docs/adoption.md` and `docs/sdlc.md` name the same methods. No
  current user doc mentions `pipx`. The sentences on what the Codex and OpenCode launchers can't find now name a uv
  install and a virtualenv instead (README "Codex hooks" and "Standalone CLI", `docs/install.md`).
- **R-8 Contributor docs.** CONTRIBUTING.md says how to run the smoke test on a local build.
- Non-functional: standard library only; no change under `lib/`, `hooks/`, `templates/` or `defaults/`; `make check`
  doesn't need uv.

## Acceptance criteria
- **AC-1**: Given a pull request or a push to `main`, when CI runs, then the wheel built from that commit is installed
  with pip in a virtualenv, `uv tool install` and `uvx --from <wheel>`, and `--help`, `--version` and
  `setup --dry-run` pass from each.
- **AC-2**: Given a package that one method can't install or run, when the smoke test runs, then it fails, names that
  method, and still reports the other two.
- **AC-3**: Given the README's Standalone CLI section, when a reader follows it, then it offers only uv (recommended:
  `uv tool install`, or `uvx`) and pip in a virtualenv, each pinned to an exact version.
- **AC-4**: Given the README, `docs/install.md`, `docs/adoption.md` and `docs/sdlc.md`, when searched for `pipx`, then
  nothing is found, and the plugin, Codex CLI and OpenCode install routes are still there.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ **A new CI tool from PyPI (`uv`).** A bad release would run in the job. → Pinned to an exact version, as `ruff`
  and `build` are; the job has `contents: read`, no secret, and a checkout that keeps no token. It publishes nothing.
  (zoujagger)
- ⚠️ **A fork's pull request runs its own code in the job**, as in the existing `check` job. → Same limits: the
  `pull_request` trigger gives forks a read-only token and no secrets. (zoujagger)
- ⚠️ **The smoke test could pass on the wrong package**, one from PyPI or already on the machine. → R-1's isolation,
  R-2's exact version and R-3's no-index installs. (zoujagger)
- ⚠️ **A red smoke job doesn't block a merge by itself.** Only required checks do, and that is a repository setting.
  → **Decision for zoujagger:** add `install-smoke` to `main`'s required checks once it has run. An agent doesn't change
  that setting.
- No personal data, secret or new input from users is involved.

## Architecture
```mermaid
flowchart LR
  B[build-package.py --wheel] --> S[smoke-install.py]
  S --> P[pip in a virtualenv]
  S --> T[uv tool install]
  S --> X[uvx --from wheel]
  P --> C[--help, --version, setup --dry-run]
  T --> C
  X --> C
  C --> R[one result line per method, exit 0 or 1]
```
- `setup --dry-run` needs no terminal and no profile (`lib/sdlc_engine/setup.py:447`), but does need a git repository
  (`cli.scaffold_root_problem`), hence R-2's scratch repository.
- `tests/test_packaging.py` already installs the wheel with pip, in `make check`. The smoke test is separate because it
  needs uv, which contributors may not have.
- The script's own logic (R-4) is tested in `make check` with stub commands, as `tests/test_release.py` does for the
  release steps. The job's shape is tested by reading `ci.yml` as text.
- Existing tests that must change, because they pin what this intent changes:
  - `tests/test_docs.py` `test_pinned_uvx_pipx_and_plugin_install_paths` requires the `pipx` command;
  - `tests/test_release.py` `test_tool_pins_match_ci` expects `build==` once in `ci.yml`; it will accept several uses of
    one same version.
- Alternatives considered:
  - three jobs or a job matrix: three builds and three check names for a run that takes seconds each;
  - shell steps in the workflow: they can't be run or tested locally the same way;
  - the `astral-sh/setup-uv` action: one more third-party action to pin, for what `pip install uv==X` does;
  - installing from PyPI: it tests the last release, not the change under review.
- No ADR: a small, reversible change.

## Rollout & rollback
- Takes effect on this intent's own pull request, whose CI run is the first proof of AC-1. Nothing to migrate. The
  README on PyPI changes with the next release.
- Existing `pipx` installs keep working; the method is only no longer documented.
- Rollback: `git revert` the implementation commits. If `install-smoke` was made a required check, remove it from the
  setting first, or pull requests will wait for a job that no longer exists.

## Open questions
None.
