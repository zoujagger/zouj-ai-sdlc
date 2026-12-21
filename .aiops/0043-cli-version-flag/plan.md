---
id: 0043
title: Add --version (-V) flag to the sdlc CLI
status: Approved
spec: ./spec.md
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T14:45:44Z
approved-via: cli
approved-sha256: db8adfc7b0b14fad1232b45d75ced66f2db8c09b29b2e523d3f62b07254569ec
---

# Plan: Add --version (-V) flag to the sdlc CLI

## Approach
One small change to `cli.main` (`lib/sdlc_engine/cli.py:1094-1110`): a check beside the existing
`help`/`-h`/`--help` one, which prints `zouj-ai-sdlc {plugin_version()}` (`cli.py:543`) and returns 0, or reports an
unreadable version on stderr and returns 1. Then the usage line, then the docs. Three TDD cycles, behaviour first:

1. The flag itself, with every route the spec names tested first: in-process (`cli.main`), a subprocess of the
   clone's `bin/sdlc` from outside any git repository and from a repo without `.aiops/`, and the console script of
   the wheel installed into a clean environment (reusing `PackageBuild._build_twice` and the venv pattern of
   `test_clean_installs_run_without_checkout`, `tests/test_packaging.py:440-460`).
2. The `USAGE` line, with the existing command-count tests (`test_registry_0034`/`0035`, `test_command_count_in_docs`,
   `public_commands()` at `tests/test_cli.py:1164`) kept green.
3. The docs (README "Standalone CLI", docs/adoption.md, COMMANDS-QUICK-REF.md, the roadmap's 0.7.x item).

`PackageBuild` needs the `build` frontend: its red and green are run with `~/.cache/sdlc-pkgtest/venv/bin/python`
(`build==1.5.1`, CI's pin), as in 0042; the full `make check` runs with `PY=` that interpreter.

## Steps
- [x] **S1**: Print the version for `--version` and `-V` as the first argument
  - Files: `lib/sdlc_engine/cli.py` (modify: `main`, plus a small `_print_version()` helper);
    `tests/test_cli.py` (modify: new `CliSurface.test_version_flag`, `CliSurface.test_version_unreadable` and
    `CliSurface.test_version_outside_a_repo`); `tests/test_packaging.py` (modify: new
    `PackageBuild.test_installed_console_script_prints_the_version`)
  - Test first:
    - `test_version_flag`: `cli.main(["--version"])`, `["-V"]` and `["--version", "extra"]` each return 0, print
      exactly `zouj-ai-sdlc <plugin.json version>\n` on stdout and nothing on stderr → on `main` they return 1 with
      `unknown command`.
    - `test_version_unreadable`: with `cli.plugin_version` patched to raise `FileNotFoundError`, then `KeyError`,
      `main(["--version"])` returns 1, stdout is empty and stderr is one line starting
      `sdlc: cannot read the engine version (` → red on `main` (unknown command).
    - `test_version_outside_a_repo`: `bin/sdlc --version` as a subprocess, `cwd` a temporary directory outside any
      git repository, then a fresh `git init` repo without `.aiops/`: same line, exit 0, and the directory listing
      is unchanged → red on `main`.
    - `test_installed_console_script_prints_the_version`: the wheel installed into a clean venv, its `sdlc
      --version` output equals the clone's `bin/sdlc --version` (and `-V` too) → red on `main`.
  - Covers: AC-1, AC-2, AC-3
- [x] **S2**: List the flag in `sdlc --help`, keeping 23 public commands
  - Files: `lib/sdlc_engine/cli.py` (modify: `USAGE`, a `  --version, -V  …` line under `usage:`);
    `tests/test_cli.py` (modify: new `CliSurface.test_help_lists_the_version_flag`)
  - Test first: `--help` output contains `--version, -V`; `len(Docs.public_commands()) == 23` still; and
    `cli.main(["status", "--version"])` (in a temporary repo) prints no `zouj-ai-sdlc ` line, so the flag is read only
    first → red on the help line before the `USAGE` change.
  - Covers: AC-4
- [x] **S3**: Document the flag
  - Files: `README.md` (modify: "Standalone CLI", the flag next to the pinned install commands);
    `docs/adoption.md` (modify: the same, next to its install commands); `COMMANDS-QUICK-REF.md` (modify: a row
    `sdlc --version` · `sdlc -V`); `docs/roadmap.md` (modify: the 0.7.x `sdlc --version` item marked shipped by
    0043); `tests/test_docs.py` (modify: new `VersionFlagDocs.test_docs_name_the_version_flag`)
  - Test first: the new test asserts README's "Standalone CLI" section, docs/adoption.md and COMMANDS-QUICK-REF.md
    each contain `sdlc --version`, and that the roadmap's line no longer gives the `importlib.metadata` workaround
    → red before the docs change.
  - Covers: AC-1, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The new branch in `main` runs before something it shouldn't skip | low | a command or hook behaves differently | exact first-argument match only; S2 checks `status --version` and the help surface; the full suite (hooks, guards, corpus) runs in `make check` |
| A new `USAGE` line is read as a command and changes the count | low | `test_registry_*`, docs count tests fail | the line starts with `-`, which `public_commands()` skips; S2 asserts 23 |
| `plugin_version()` raises something R-3 doesn't catch | low | a traceback on a broken install | catch `OSError`, `ValueError` (JSON) and `KeyError`/`TypeError` (missing or non-dict data); S1 tests two kinds |
| Pinned docs phrases break when the docs gain a line | medium | doc tests fail | edit beside, not inside, the pinned sentences (`X.Y.Z` forms, "23 public commands", "native Claude Code plugin" on one line); run `test_docs`, `test_cli.Docs` and `test_shell_hooks` before committing |
| The installed-wheel test needs `build`, missing locally | certain | no local red/green | the throwaway venv with `build==1.5.1` (Approach); CI runs it too |
| A module-level import slows the hook path's cold start | low | slower hooks | no new import; `plugin_version` and `asset_resources` are already imported by `cli` |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_cli.py::CliSurface::test_version_flag` | unit | `--version`, `-V` and `--version extra` print exactly `zouj-ai-sdlc <version>`, exit 0, empty stderr |
| AC-1 | `tests/test_cli.py::CliSurface::test_version_unreadable` | unit | an unreadable version is one stderr line and exit 1, no traceback |
| AC-2 | `tests/test_cli.py::CliSurface::test_version_outside_a_repo` | integration | same output outside a git repo and in a repo without `.aiops/`; no file created |
| AC-3 | `tests/test_packaging.py::PackageBuild::test_installed_console_script_prints_the_version` | integration | the PyPI route's console script prints what the clone's `bin/sdlc` prints |
| AC-4 | `tests/test_cli.py::CliSurface::test_help_lists_the_version_flag` | unit | help lists `--version, -V`, 23 public commands remain, `status --version` doesn't print the version |
| AC-4 | `tests/test_cli.py::CliSurface::test_registry_0034`, `test_registry_0035`; `tests/test_cli.py::Docs::test_command_count_in_docs` | unit | the command table, help surface and documented count are unchanged |
| AC-1, AC-4 | `tests/test_docs.py::VersionFlagDocs::test_docs_name_the_version_flag` | docs | README, adoption guide and quick reference name the flag; the roadmap item is updated |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-21 | S3 | The docs give `sdlc --version` with `X.Y.Z` and "releases after 0.7.0", not spec R-5's example `uvx --from zouj-ai-sdlc==0.7.0 sdlc --version` | PyPI's 0.7.0 predates the flag, so that example would print "unknown command" | (this commit) |
