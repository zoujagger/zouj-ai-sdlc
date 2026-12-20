---
id: 0041
title: Post-OpenCode cleanup and multi-harness docs alignment
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T13:28:43Z
approved-via: cli
approved-sha256: 21931fc03926952121fb1391a63d91863fe672c04a8309def05b4975d51ca17c
---

# Spec: Post-OpenCode cleanup and multi-harness docs alignment

## Summary
The intent's four outcomes become five acceptance criteria. Three of them are pinned by new or rewritten tests; one
is checked by review against a fixed list of files and phrases; one guards against regression.

- **The deferred follow-ups.** OpenCode refuses a shell `workdir` inside a nested git repo, and the browser helper
  imports `urllib.parse` lazily again (R5-1, R5-2). R5-3's docstring and R6-1's two architecture claims become true.
- **One positioning statement.** The intent's phrase replaces "the only one today" in every place the project
  introduces itself, under a rewritten positioning test.
- **Docs that match the code.** The Quick start and the harness sections in the README treat Claude Code, Codex CLI
  and OpenCode symmetrically. The Standalone CLI section, the command counts, the architecture diagram and the
  onboarding docs say what the code does.
- **An audited CLI surface.** Every `sdlc <command>` the docs name exists. The deprecated forms say which release
  removes them, and the help text stops calling the engine Claude-only.

Risk is **low**: one guard-adjacent change (R5-1, a stricter refusal in one adapter), one import moved, and the rest
documentation and tests. No rule, gate or projection changes.

## Requirements
### Deferred follow-ups
- **R-1 (R5-1).** `adapters/opencode.py` `_inside` refuses a shell `workdir`, with `G-FAIL-05`, when all of these
  hold:
  - the session repo is initialized;
  - the resolved directory is inside the session repo;
  - the git top level of that directory (`codex._root`, `machine.project_root`) differs from the session repo's.
  
  The message names the nested repo and gives the procedure: run the command from the session repo, where a `cd` in
  the command itself is judged. If git gives no top level for a `workdir` inside the session repo (a timeout, a
  failure, a broken `.git`), the call is refused with `G-FAIL-03`. A `workdir` inside a git work tree always has a
  top level, so a missing answer means a nested repo can't be ruled out. A plain subdirectory, the repo top, and anything in a repo without `.aiops/` behave as
  today. `adapters/claude_code.py` and `codex.py` don't change. `docs/architecture.md` ("Left open by 0040", the
  R4-2 entry) names the shared gap: Claude Code with its Bash cwd in a nested repo, and Codex's `workdir`, are judged
  there with the gates off.
- **R-2 (R5-2).** `import urllib.parse` moves back inside the browser path helpers (`_browser_files`,
  `_browser_names`), with a comment that names the Python 3.14 cost. No module-level import of `urllib` remains in
  `opencode.py`. The correction of 0040's R4-5 note is logged in 0041's plan; 0040's plan isn't edited.
- **R-3 (R5-3).** The `Round5` docstring in `tests/test_opencode_adapter.py` states the narrowed rule. A path is
  rewritten to OpenCode's absolute path only:
  - after a `~` expansion;
  - when a component starts with `~`;
  - when a `..` folds elsewhere than `realpath` lands.
- **R-4 (R6-1).** The nested-repository entry in "Left open by 0039" (`docs/architecture.md`) drops "a backquote" from
  the refused clause, because `_COMMAND_SPLIT_RE` splits at backquotes first. It also no longer calls `xargs` with
  options "not seen": `xargs -n 1` and `xargs -I{}` are refused. Logged in 0041's plan; 0039's plan isn't edited.

### Positioning
- **R-5.** The phrase **"a deterministic, local-first, fail-closed AI SDLC governance engine with native adapters for
  Claude Code, Codex CLI and OpenCode, and a standalone CLI"**, or a sentence that contains it word for word, appears
  in each of these:
  - `README.md` (the intro and the "Current implementation" bullet);
  - `CLAUDE.md` (its first line);
  - `.claude-plugin/plugin.json` and its packaged byte copy `lib/sdlc_engine/resources/.claude-plugin/plugin.json`;
  - `.claude-plugin/marketplace.json`.
  
  `pyproject.toml`'s `description` uses the same phrase without the leading article, and gains `keywords` naming
  the harnesses. The manifests keep their technical content (gates, the test lock, the CI audit). They also say what
  the plugin is: Claude Code's adapter, one of the three.
- **R-6.** These phrases are removed from every file in R-5, `docs/`, `COMMANDS-QUICK-REF.md` and
  `TROUBLESHOOTING.md`:
  - "the only one today";
  - "only adapter today";
  - "signed-approval" (and "signed approval" where it describes today's audit; approvals have been unsigned since
    0.5.0);
  - "planned for intent 0041".
  
  Google Antigravity CLI is "planned for a later intent". Gemini CLI is described as guidance-only (advisory).
  Earlier `.aiops/` intents and the CHANGELOG's released sections are history and aren't edited.
- **R-7.** `test_cli.Docs.test_governance_engine_positioning` is rewritten, not deleted:
  - It pins R-5's phrase in the four files (whitespace-normalized, case-insensitive), and requires `pyproject.toml`'s
    description to contain it.
  - It requires each R-6 phrase to be absent from those files.
  - It keeps 0024's overclaiming checks: no "orchestration", "guarantee", "sandbox" or "zero-dependency" in the
    manifests; README's "guarantee" only as "the hard guarantee"; the four Main features before `## Start using`.

### Docs that match the code
- **R-8.** README's Main features describe the governance core with its three adapters (`claude_code.py`,
  `codex.py`, `opencode.py`), each turning its harness's payload into a `ToolCall`. The Quick start states the
  requirements per harness:
  - Claude Code ≥ 2.1 for the plugin;
  - Codex CLI with hooks, a trusted project, and hooks reviewed in `/hooks`;
  - OpenCode v2.6.6, loading project plugins;
  - `python3` ≥ 3.9 for every route.
  
  It gives one setup route per harness: the Claude Code plugin install, then `sdlc bind codex` or
  `sdlc bind opencode` in a repo with `.aiops/`. The existing Codex hooks and OpenCode plugin sub-sections keep their
  content, with headings at the same level as the Claude Code route, and each has a "Known gaps" line linking
  `docs/architecture.md`.
- **R-9.** The README's Standalone CLI section and `docs/adoption.md` state:
  - the public command count as the CLI's own (23: the 22 commands the help lists outside "Deprecated hook aliases",
    plus `hook`);
  - the install routes (`uvx --from zouj-ai-sdlc==X.Y.Z sdlc`, `pipx install`) and that PyPI publication happens on a
    release tag;
  - that `sdlc bind` installs the Codex and OpenCode launchers, which find the engine through `$ZOUJ_SDLC_LIB` or the
    installed package.
  
  A test derives the count from `cli.USAGE` and checks the number README and `docs/adoption.md` state.
- **R-10.** In `docs/architecture.md`:
  - The ports-and-adapters Mermaid diagram names the three harness adapters and their payloads.
  - "The boundaries" and "Design choices" no longer describe the Claude-facing hook surface as the only harness.
  - "Limits and decisions" says which limits are Claude Code's (plugin permission rules, Plan mode) and points to
    the threat-model rows for Codex and OpenCode.
  
  `docs/install.md`, `docs/enforcement.md`, `docs/lifecycle.md`, `docs/roadmap.md`, `docs/sdlc.md`,
  `docs/adoption.md`, `COMMANDS-QUICK-REF.md` and `TROUBLESHOOTING.md` lose wording that presents Claude Code as the
  only harness (for example "Type `/` in Claude Code to see them" stays, but is introduced as the Claude Code route).
  Claude-specific instructions stay where they are, labeled as such.
- **R-11.** `CHANGELOG.md` gets an `Unreleased` section describing 0041. Released sections aren't edited.

### The CLI surface
- **R-12.** `cli.USAGE`:
  - `hook <event>` reads "internal harness hook dispatch (called by the plugins and launchers)".
  - The human-only heading reads "Human only (refused inside Claude Code, and under `OPENCODE=1`)".
  - `validate`'s line drops "signers, legacy list"; it now reads "config read from REF".
  - The "Deprecated hook aliases" heading names the removal release: "removed in 0.7.0" (decided 2026-12-20).
  - `legacy-approvals` keeps its notice, adding "this notice is removed in 0.7.0".
  
  Commands, flags and exit codes don't change.
- **R-13.** A test reads every `` `sdlc <word>` `` and `sdlc <word> …` command form in `README.md`, `docs/*.md`,
  `COMMANDS-QUICK-REF.md` and `TROUBLESHOOTING.md`. Each `<word>` must be a key of `cli.COMMANDS` or `hook`. A
  deprecated alias may be named only where the text also says it is deprecated. The forms are read from fenced
  blocks and inline code. Words that aren't command names (`<plugin>/bin/sdlc` paths, `sdlc_engine`) are excluded by
  a fixed pattern, not a hand list.
- Non-functional:
  - **Reliability.** No change in what any guard decides outside R-1. The conformance counts (opencode 894/861/33/17,
    codex 758/726/32/153) and the guard corpus stay the same. `make check` passes under python3.12, except the 8
    known `build` failures. `bin/sdlc validate --all --ci --base main` passes.
  - **Performance.** R-2 removes `urllib.parse` from the adapter's import path. Measured on Python 3.14 if available,
    else stated from 0040's round-5 measurement.

## Acceptance criteria
- **AC-1**: Given an initialized repo that contains a nested git repo `nested/`, when an OpenCode shell call has
  `workdir: "nested"` (or a path below it), then it is refused with `G-FAIL-05` naming the nested repo. When git
  can't give the `workdir`'s top level, the call is refused with `G-FAIL-03`. A plain subdirectory and the repo top
  are still allowed, and a repo without `.aiops/` is unchanged. Importing
  `adapters/opencode.py` imports no `urllib` at module level.
- **AC-2**: Given the README, `CLAUDE.md`, both `plugin.json` copies, `marketplace.json` and `pyproject.toml`, when they
  are read, then each states the positioning phrase (R-5). None of them, nor `docs/`, `COMMANDS-QUICK-REF.md` or
  `TROUBLESHOOTING.md`, says "the only one today", "only adapter today", "signed-approval" or "planned for intent
  0041". 0024's overclaiming checks still hold.
- **AC-3**: Given the README and `docs/`, when a developer looks for how to set up Claude Code, Codex CLI or OpenCode,
  then each harness has its own route at the same heading level, with its requirements and a known-gaps link. The
  Standalone CLI section and `docs/adoption.md` state the CLI's real command count (23), checked by a test. The
  architecture diagram names the three adapters.
- **AC-4**: Given the CLI help and every command form in `README.md`, `docs/`, `COMMANDS-QUICK-REF.md` and
  `TROUBLESHOOTING.md`, when they are checked against `cli.COMMANDS`, then every named command exists. The deprecated
  hook aliases and the `legacy-approvals` notice say they are removed in 0.7.0. The help names `OPENCODE=1` among
  the human-only refusals, and no longer mentions approval signers. No command, flag or exit code changes.
- **AC-5**: Given the branch, when `make check` runs under python3.12 and `bin/sdlc validate --all --ci --base main`
  runs, then:
  - both pass, except the 8 known `build` failures;
  - the conformance counts and the guard corpus are unchanged;
  - nothing changes under `lib/sdlc_engine/core/`, `lib/sdlc_engine/guards/`, `adapters/claude_code.py`, `codex.py`
    or `codex_patch.py`;
  - R5-3's docstring and R6-1's two corrections are in place.

## Data model
None (no changes)

## API contracts
- **The CLI.** No command, flag, argument or exit code changes [AC-4]. Only `sdlc --help` output changes (R-12),
  as does the text of the `legacy-approvals` notice [AC-4].
- **The OpenCode adapter.** A shell call with a `workdir` in a nested git repo of an initialized repo now exits 2 with
  `BLOCKED [G-FAIL-05]` (R-1) [AC-1]. Every other call is decided as before [AC-5].
- **Package metadata.** `pyproject.toml`'s `description` and new `keywords` change what PyPI shows; the package name,
  entry point and version don't [AC-2].

## Security & data-leak flags
- ⚠️ **R-1 only narrows.** It adds a refusal, and nothing it does can allow a call that was refused before. Its
  `git rev-parse` runs from the resolved `workdir` with the guards' own bounded `machine.git`, as `codex._root` already
  does for the call's cwd. → A git failure or timeout there is refused (`G-FAIL-03`), never read as "no nested repo".
  → zoujagger (decided 2026-12-20).
- ⚠️ **Docs must not overclaim.** Rewriting the positioning could turn "deterrent" into a promise. → R-7 keeps 0024's
  checks, and the review reads each harness's "what it enforces" line against the threat model. → reviewer.
- ⚠️ **The manifest description is public text on the marketplace.** → It changes only to R-5's accepted phrase and the
  existing technical content. → zoujagger (accepted the phrase in the intent).

## Architecture
```mermaid
flowchart LR
  S[OpenCode shell call] --> W{workdir set?}
  W -->|no| J[judge as today]
  W -->|yes| R[resolve: ~, .., realpath]
  R --> O{outside session repo?}
  O -->|yes| B[G-FAIL-05, R4-2]
  O -->|no| N{git top is not session repo's?}
  N -->|yes| B2[G-FAIL-05 nested repo, R-1]
  N -->|no| J
```
- **Where the check goes.** `opencode.py` `_inside` (`lib/sdlc_engine/adapters/opencode.py:132-144`) gains the third
  test after its path test. `codex._root` (`adapters/codex.py:129-132`) is reused, not changed. The gate guard finds
  its repo from the command's directory (`guards/bash.py`, `project_root(cwd)`); that is the reason a nested top turns
  the gates off.
- **Alternatives considered.**
  - Changing the gate guard to judge from the session repo rather than the command's directory: refused, because it
    would change `guards/`, which the intent puts out of scope, and every harness's decisions with it.
  - Fixing Claude Code and Codex too: deferred, per the intent's decision.
- **Tests.**
  - R-1 extends `tests/test_opencode_adapter.py`.
  - R-2 is a static check: the module's AST has no top-level `urllib` import.
  - R-7, R-9 and R-13 live in `tests/test_cli.py`'s `Docs` class, beside the positioning test they replace or join.
- **No ADR.** The positioning follows 0024's decision, and the harness model follows ADR 0009.

## Rollout & rollback
None (no changes)

## Open questions
None left: the maintainer answered both on 2026-12-20 (Decisions).

## Decisions
- [x] **R-1's git failure.** When git can't give the top level of a `workdir` inside the session repo (a timeout, a
  failure, a broken `.git`), OpenCode refuses the call with `G-FAIL-03`, fail-closed.
- [x] **The removal release.** The deprecated hook aliases and the `legacy-approvals` notice say "removed in 0.7.0".
