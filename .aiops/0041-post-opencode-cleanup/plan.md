---
id: 0041
title: Post-OpenCode cleanup and multi-harness docs alignment
status: Approved
spec: ./spec.md
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T13:31:01Z
approved-via: cli
approved-sha256: 9756a6da4610ad0a5774c5aeb49118cd66a143552c0b3395a555812891ff1bbc
---

# Plan: Post-OpenCode cleanup and multi-harness docs alignment

## Approach
Code first, then the docs, so the docs describe finished behavior.

- **Code (S1–S2).** S1 is the only change to what a guard decides: the nested-repo refusal in `_inside`
  (`lib/sdlc_engine/adapters/opencode.py:132-144`). It reuses `codex._root` (`adapters/codex.py:129-132`), which
  calls `machine.project_root` (`machine.py:64-68`); that falls back to the start directory when git gives no top.
  So S1 asks git itself through `machine.git`, to tell a missing answer (`G-FAIL-03`) from a real top. S2 is the CLI
  help text in `cli.USAGE` (`cli.py:60-95`) and the `legacy-approvals` notice (`cli.py:370`).
- **Positioning (S3).** One commit for the phrase, since the positioning test pins all the files together.
  `tests/test_canonical.py::Boundaries` (`test_protected_paths_untouched`, `test_resources_only_canonical_added`)
  lists what may change under `lib/sdlc_engine/resources/`. S3 adds exactly one row, the packaged `plugin.json` copy
  (0041 R-5), as 0039 and 0040 did for theirs.
- **Docs (S4–S6), each led by a test that reads the docs.** Every test reads the code it checks against: the command
  names from `cli.COMMANDS` and `cli.USAGE`, the adapters from `lib/sdlc_engine/adapters/`. No test keeps a
  hand-written copy.
- **S7 checks everything** and writes the CHANGELOG.

Where tests go:
- the adapter's in a new `Cleanup0041` class in `tests/test_opencode_adapter.py`;
- the CLI and docs tests in `tests/test_cli.py`'s `Docs` class, beside 0024's positioning test, which S3 rewrites.

## Steps
- [x] **S1**: Refuse a `workdir` in a nested git repo, make `urllib.parse` lazy again, and correct the `Round5`
  docstring (R-1, R-2, R-3).
  - **`_inside`.** In an initialized session repo, after the path test, run `machine.git(cwd, "rev-parse",
    "--show-toplevel")` from the resolved `workdir`:
    - no answer (a failure, a timeout, a broken `.git`) → `G-FAIL-03`, "the workdir's repository can't be read";
    - a top whose `realpath` differs from the session top's → `G-FAIL-05`, naming the nested top and giving the
      procedure of spec R-1.
    
    The `git` call is skipped when the resolved `workdir` is the session top itself.
  - **`urllib.parse`.** The import goes back inside `_browser_files` and `_browser_names`, with a comment on Python
    3.14's cost. No module-level `urllib` import is left.
  - **`Round5` docstring.** It states the three rewrite cases.
  - Files: `lib/sdlc_engine/adapters/opencode.py` (modify), `tests/test_opencode_adapter.py` (modify)
  - Test first: `tests/test_opencode_adapter.py::Cleanup0041`, red before the change.
    - `test_nested_repo_workdir`: in the `init` fixture, `git init nested`, then `ls` with `workdir` set to `nested`,
      `nested/sub` or `src/../nested` is `G-FAIL-05` naming `nested`. `src`, `.` and the repo top are still allowed.
      In the `plain` fixture, `workdir: "nested"` is allowed.
    - `test_unreadable_workdir_repo`: a `workdir` whose git lookup fails is `G-FAIL-03`. The failure is made by
      patching `machine.git` to return `None` in-process, and also by a `nested/.git` file that names a missing
      gitdir.
    - `test_no_module_level_urllib`: `ast.parse` of `opencode.py` has no top-level `Import` or `ImportFrom` of
      `urllib`.
  - Mutant: drop the `None` branch, and the unreadable case is allowed.
  - Covers: AC-1, AC-5
- [x] **S2**: Correct the CLI help and the `legacy-approvals` notice (R-12).
  - **`cli.USAGE`:**
    - `hook <event>`: "internal harness hook dispatch (called by the plugins and launchers)";
    - the human-only heading: "Human only (refused inside Claude Code, and under `OPENCODE=1`)";
    - `validate`: "config read from REF when given", with no "signers, legacy list";
    - the deprecated aliases' heading: "Deprecated hook aliases (use `sdlc hook <event>`; removed in 0.7.0)".
  - **The `legacy-approvals` notice** adds "this notice is removed in 0.7.0".
  - Files: `lib/sdlc_engine/cli.py` (modify), `tests/test_cli.py` (modify)
  - Test first: `tests/test_cli.py::Docs::test_help_names_the_harnesses`, red before the change.
    - `sdlc --help` contains `OPENCODE=1`, "removed in 0.7.0" and "harness hook dispatch", and doesn't contain
      "signers" or "Claude hook dispatch".
    - `sdlc legacy-approvals` still exits as today and names 0.7.0.
    - The set of command names in the help (outside the deprecated line) plus `hook` equals `cli.COMMANDS` without
      `legacy-approvals`, plus `hook`: 23.
  - Covers: AC-4
- [x] **S3**: Positioning (R-5, R-6, R-7).
  - **The phrase** goes into:
    - the README intro and its "Current implementation" bullet;
    - `CLAUDE.md` line 3, which also names Claude Code as one of the three adapters and keeps the plugin wording;
    - `.claude-plugin/plugin.json` and its byte copy in `resources/`;
    - `.claude-plugin/marketplace.json`.
  - **`pyproject.toml`:** the `description` is the phrase without the article, and `keywords` are added
    (`ai-sdlc`, `governance`, `claude-code`, `codex`, `opencode`, `tdd`, `spec-driven-development`).
  - **"signed-approval"** becomes "approval audit" in the README and `plugin.json`.
  - **`Boundaries`** gains the one resources row (packaged `plugin.json`, 0041 R-5) in both of its tests.
  - Files: `README.md`, `CLAUDE.md`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`,
    `lib/sdlc_engine/resources/.claude-plugin/plugin.json`, `pyproject.toml` (modify); `tests/test_cli.py`,
    `tests/test_canonical.py` (modify)
  - Test first: `tests/test_cli.py::Docs::test_governance_engine_positioning`, rewritten and red before the change.
    - The phrase appears in the five files and in the `pyproject` description.
    - None of the R-6 phrases appears in them.
    - 0024's overclaiming and Main-features checks still hold.
    - The two `plugin.json` copies are byte-identical.
  - Covers: AC-2
- [x] **S4**: The CLI as the docs name it (R-9, R-13).
  - The README's Standalone CLI section and `docs/adoption.md` say "23 public commands", give the install routes,
    and say that the launchers find the engine through `$ZOUJ_SDLC_LIB` or the installed package.
  - Every command form the scan rejects is corrected, or marked deprecated where it names an alias.
  - Files: `README.md`, `docs/adoption.md` (modify), plus whatever docs the scan names; `tests/test_cli.py` (modify)
  - Test first, red before the change (both counts say 21):
    - `tests/test_cli.py::Docs::test_command_count_in_docs`: the number of public commands in `cli.USAGE` (23) is
      the number README's Standalone CLI section and `docs/adoption.md` state.
    - `::test_documented_commands_exist`: every `sdlc <word>` form in inline code and fenced blocks of `README.md`,
      `docs/*.md`, `COMMANDS-QUICK-REF.md` and `TROUBLESHOOTING.md` names a key of `cli.COMMANDS` or `hook`. A
      deprecated alias passes only on a line that also says "deprecated". Excluded by a fixed pattern: paths ending
      in `/sdlc`, and `sdlc_engine`.
  - Covers: AC-3, AC-4
- [x] **S5**: The README's three harnesses (R-8).
  - **Main features:** the core bullet names the three adapters.
  - **Quick start:**
    - a shared requirements line (`git`, `make`, `python3` ≥ 3.9);
    - three routes at one heading level: "Claude Code (plugin)", "Codex CLI (hooks)" and "OpenCode (plugin)". Each
      states its requirements and setup, and ends with a "Known gaps" link to `docs/architecture.md`.
    - The existing "Codex hooks" and "OpenCode plugin" sections become those routes. Their anchors are kept as
      explicit HTML anchors, so existing links work.
  - **Bind:** "Bind repository guidance to a harness" keeps the binding table and describes Gemini CLI as
    guidance-only.
  - **Antigravity:** planned for a later intent.
  - Files: `README.md` (modify), `tests/test_cli.py` (modify)
  - Test first: `tests/test_cli.py::Docs::test_readme_harness_routes`, red before the change.
    - The three route headings exist at one level under `## Quick start`.
    - Each route links `docs/architecture.md`.
    - The Main features core bullet names `claude_code.py`, `codex.py` and `opencode.py`.
    - "Antigravity" appears only with "a later intent".
    - The `#codex-hooks` and `#opencode-plugin` anchors resolve.
  - Covers: AC-3
- [x] **S6**: The architecture and the onboarding docs (R-1 docs, R-4, R-6, R-10).
  - **`docs/architecture.md`:**
    - the ports-and-adapters Mermaid names the three adapters;
    - "The boundaries", "Design choices" and "Limits and decisions" lose their Claude-only framing (spec R-10);
    - "Left open by 0040" (the R4-2 entry) names the nested-repo gap Claude Code and Codex keep, and OpenCode's two
      refusals;
    - "Left open by 0039" gets R6-1's two corrections.
  - **The other docs** (`docs/install.md`, `enforcement.md`, `lifecycle.md`, `roadmap.md`, `sdlc.md`, `adoption.md`,
    `COMMANDS-QUICK-REF.md`, `TROUBLESHOOTING.md`) label Claude-specific steps as the Claude Code route. Antigravity
    is "a later intent" (`docs/install.md:30`).
  - Files: the docs named (modify), `tests/test_cli.py` (modify)
  - Test first, red before the change:
    - `tests/test_cli.py::Docs::test_docs_stale_phrases`: no R-6 phrase in `docs/*.md`, `COMMANDS-QUICK-REF.md` or
      `TROUBLESHOOTING.md`.
    - `::test_architecture_names_the_adapters`: the ports-and-adapters Mermaid block names every
      `adapters/*.py` harness adapter that `lib/sdlc_engine/adapters/` holds (read from the directory, helpers
      excluded by name: `codex_patch.py`, `__init__.py`).
    - `::test_known_gap_corrections`:
      - "Left open by 0039" no longer says "backquote" in the refused clause, and no longer says `xargs` with
        options is "not seen";
      - "Left open by 0040" names the nested repo for Claude Code and Codex.
  - Covers: AC-2, AC-3, AC-5
- [x] **S7**: CHANGELOG and the final check (R-11, the non-functional requirements).
  - `CHANGELOG.md` gets an `Unreleased` section for 0041.
  - Run `make check PY=python3.12` (8 known `build` failures; `PackageBuild` under `python3` with `TMPDIR` on disk),
    `bin/sdlc validate --all --ci --base main` and `make validate` if `claude` is on PATH.
  - Confirm the conformance counts (opencode 894/861/33/17, codex 758/726/32/153) and no diff against main under
    `core/`, `guards/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py` or the corpus. Record the numbers in
    the Deviation log.
  - Files: `CHANGELOG.md` (modify)
  - Test first: `tests/test_cli.py::Docs::test_changelog_unreleased_0041`, red before the change: an `Unreleased`
    section above `## [0.6.0]` that names 0041, the positioning phrase and the 0.7.0 removal.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| S1's git call slows every OpenCode shell call with a `workdir` | medium | low | One bounded `rev-parse`, only when a `workdir` is set and isn't the session top; measured in S7 |
| S1 refuses a legitimate `workdir` (a submodule, a vendored repo) | low | medium | Fail-closed by decision; the message says to `cd` in the command instead, which the guards follow |
| The command scan (S4) flags prose that isn't a command | medium | low | It reads only inline code and fenced blocks, with a fixed exclusion pattern; a false hit is fixed in the docs, not by a hand list |
| Rewriting the positioning overclaims | low | medium | S3 keeps 0024's overclaiming checks; the review reads each harness's "enforces" line against the threat model |
| Renamed README headings break links elsewhere | medium | low | Explicit HTML anchors for `#codex-hooks` and `#opencode-plugin`, checked in S5 |
| A docs edit touches a protected or human-owned file | low | low | Docs and manifests aren't protected; `CLAUDE.md` is writable in state 4; `make validate` checks the manifests |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_opencode_adapter.py::Cleanup0041::test_nested_repo_workdir` | integration | A nested-repo `workdir` is G-FAIL-05; plain subdirectories, the top and plain repos are unchanged |
| AC-1 | `tests/test_opencode_adapter.py::Cleanup0041::test_unreadable_workdir_repo` | integration | A failed git lookup is G-FAIL-03 |
| AC-1 | `tests/test_opencode_adapter.py::Cleanup0041::test_no_module_level_urllib` | unit | No module-level `urllib` import |
| AC-2 | `tests/test_cli.py::Docs::test_governance_engine_positioning` | unit | The phrase in the five files and pyproject; R-6 phrases absent; 0024's checks kept |
| AC-2 | `tests/test_cli.py::Docs::test_docs_stale_phrases` | unit | No R-6 phrase in `docs/`, the quick reference or troubleshooting |
| AC-3 | `tests/test_cli.py::Docs::test_readme_harness_routes` | unit | Three symmetric routes with known-gaps links; anchors kept; Antigravity is "a later intent" |
| AC-3 | `tests/test_cli.py::Docs::test_command_count_in_docs` | unit | README and adoption.md state the CLI's real count |
| AC-3 | `tests/test_cli.py::Docs::test_architecture_names_the_adapters` | unit | The ports-and-adapters diagram names every harness adapter |
| AC-4 | `tests/test_cli.py::Docs::test_help_names_the_harnesses` | unit | Help wording, `OPENCODE=1`, removal in 0.7.0, 23 commands |
| AC-4 | `tests/test_cli.py::Docs::test_documented_commands_exist` | unit | Every documented `sdlc` command exists |
| AC-5 | `tests/test_cli.py::Docs::test_known_gap_corrections`, `::test_changelog_unreleased_0041`, `tests/test_conformance.py`, `tests/test_canonical.py::Boundaries`, `make check`, `sdlc validate --all --ci` | suite | R6-1 corrected, the CHANGELOG entry, no regression, boundaries clean |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-20 | S1 | Mutant run: dropping the `None` branch (a git failure read as "no nested repo") makes `test_unreadable_workdir_repo` fail | The planned mutant, recorded | da09652 |
| 2026-12-20 | S3 | The README's Antigravity sentence, and `docs/install.md:30`'s, change in S3 rather than in S5 and S6. 0040's `test_packaging.PackageResources.test_docs_name_native_harnesses` now pins "planned for a later intent" where it pinned "0041" | The rewritten positioning test checks README for every R-6 phrase, and 0040's test pinned the old intent number in both docs | this commit |
| 2026-12-20 | S3 | README's "How it differs" table says the audit traces "a single-file approval commit (with a role member's review under `team`)", no longer "a signed" one; `claude plugin validate .` passes, with its one existing warning (CLAUDE.md at the plugin root) | R-6's "signed approval where it describes today's audit" | this commit |
| 2026-12-20 | S4 | `test_documented_commands_exist` was green in the red commit: the scan reads 212 command forms across the docs, and every one names a real command (`legacy-approvals` is still a key of `cli.COMMANDS`). It stays as a regression guard; only `test_command_count_in_docs` was red (README and adoption.md said 21) | The audit found no obsolete invocation in the docs; the stale ones were counts and wording | this commit |
| 2026-12-20 | S5 | The Quick start now holds, in order, the three routes (Claude Code with its A/B/C installs and "Just looking?"; Codex CLI; OpenCode), then Standalone CLI, Bind, and a new `### Profiles` section with the table and "Good to know". The Codex and OpenCode routes set the repo up with `sdlc setup --profile solo --yes` from the human's terminal (the typed setup command is Claude Code's). 0040's `test_docs_name_native_harnesses` pins `### OpenCode (plugin)` where it pinned `#### OpenCode plugin` | The routes need the setup step a non-Claude user takes; the old heading moved | this commit |
| 2026-12-20 | S6 | R6-1 (spec R-4), checked against `codex._repository_targets` before writing: `xargs -n 1 git init src` and `xargs -I{} git init {}` are refused, but a directory `xargs` appends from its input (`echo src \| xargs -n 1 git init`) still isn't seen, so "Left open by 0039" now names that form among the unseen ones in place of "`xargs` with options"; 0039's plan isn't edited | The spec's "`xargs` with options are refused" holds for a target on the command line only | this commit |
| 2026-12-20 | S6 | Two older pins moved with the docs: `test_docs.HarnessAdapterDocs` (0031) asserted "Claude-facing" in architecture.md, the framing R-10 removes, and now asserts the per-harness hook-surface sentence; `test_docs.StandaloneDistribution` (0032) asserts "native Claude Code plugin" in README, install.md and adoption.md, so S4's and S6's rewrites keep that phrase | Older intents' doc pins on wording 0041 replaces | this commit |
| 2026-12-20 | S6 | `test_docs_stale_phrases` was green in the red commit: S3 had already removed the R-6 phrases from `docs/install.md`. It also covers "signed approval"; TROUBLESHOOTING's "`sdlc doctor` checks … signing" is dropped (doctor checks no signing since 0.5.0) | Found while sweeping the onboarding docs | this commit |
| 2026-12-20 | S7 | Final checks. `make check PY=python3.12` (lint and typecheck pass): 1,495 tests, 8 failures, all `test_packaging.PackageBuild` with "No module named build" (no `build` module for 3.12 here); `PackageBuild` under `python3` with `TMPDIR=$HOME/.cache/sdlc-pkgtest`: 9 tests OK. `bin/sdlc validate --all --ci --base main`: 40 intents, 0 errors (0029's and 0030's 8-AC warnings). `claude plugin validate .`: passed, with the existing CLAUDE.md-at-the-root warning. The conformance tests pass with `tests/fixtures/` and `test_conformance.py` unchanged from main, so the counts stay at opencode 894/861/33/17 and codex 758/726/32/153; no diff against main under `core/`, `guards/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py` or the corpus. S1's nested-repo check costs a median of 2.4 ms per call whose `workdir` is a subdirectory (20 runs; 0.07 ms at the top) | Numbers the plan asked to record | this commit |
| 2026-12-20 | S1 (R-2) | 0040's R4-5 note (its plan, "Review R4-5": `urllib.parse` at module top costs nothing since "pathlib already loads it, on 3.9 too") is corrected here, as the spec asks; 0040's plan isn't edited. True on 3.9–3.13, false on 3.14: measured with `-X importtime` after importing `sdlc_engine.adapters.opencode`, 3.12.16 loads `urllib.parse` through pathlib (2.3 ms with `ipaddress`), 3.14.4 doesn't load it at all now that the import sits in `_browser_files` and `_browser_names` | Review round 1, R1-2: the spec's two notes were missing from this log | this commit |
| 2026-12-20 | Review R1-1..R1-6 | R1-1: "Left open by 0040"'s nested-repo entry says Claude Code's Bash keeps its directory between calls, so one allowed `cd src/inner` turns the gates off for every later Bash call (the gate guard's root is `project_root(cwd)`, `guards/bash.py`), and is wrapped; `test_known_gap_corrections` reads that entry by bullet and checks the 0040 section's line widths. R1-4: `_inside` names a missing `workdir` and one inside a git directory (`rev-parse --is-inside-git-dir`) in their own `G-FAIL-03` messages, a second git call only after `--show-toplevel` fails. R1-5: the test now checks that the backquote isn't a list item and that its explanation is there, in place of no "backquote" at all. R1-3, R1-6: docs and CHANGELOG wording; README's "removed in 0.7.0" made future too | The round-1 review's findings | this commit |
