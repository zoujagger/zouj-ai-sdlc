---
id: 0043
title: Add --version (-V) flag to the sdlc CLI
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T14:44:07Z
approved-via: cli
approved-sha256: 60534f9c1164346195e2a7cd948974a8227abcddeb51e4b887831afab8d00dd5
---

# Spec: Add --version (-V) flag to the sdlc CLI

## Summary
Anyone running the `sdlc` CLI, by any install route (the Claude Code plugin, `uvx`/`pipx` from PyPI, a clone's
`bin/sdlc`, the engine the Codex and OpenCode launchers start), can run `sdlc --version` or `sdlc -V` and get one
line, `zouj-ai-sdlc 0.7.0`, with exit status 0. Today both are rejected as unknown commands (exit 1 and the whole
usage text). The version comes from the existing `cli.plugin_version()` (the packaged `plugin.json`), the flag is
read only as the first argument, and the public command count stays 23 (intent decisions 1–3).

## Requirements
- **R-1**: In `cli.main` (`lib/sdlc_engine/cli.py:1094`), when `argv[0]` is exactly `--version` or `-V`, print
  `zouj-ai-sdlc {plugin_version()}` and a newline to stdout and return 0. The check comes before any repo lookup
  (`_root()`), hook dispatch or command table, next to the existing `help`/`-h`/`--help` check, so it needs no git
  repository and no `.aiops/` and writes nothing.
- **R-2**: Arguments after the flag are ignored (`sdlc --version extra` prints the same line); the flag anywhere but
  first is not read by `main` (`sdlc status --version` behaves exactly as on `main`; intent decision 3).
- **R-3**: If `plugin.json` can't be read or parsed (a broken install: `FileNotFoundError`, `OSError`,
  `ValueError` from JSON, a missing `version` key), the CLI prints one line to stderr,
  `sdlc: cannot read the engine version (<reason>)`, and returns 1, with no traceback.
- **R-4**: `USAGE` gains a line for the flag, `  --version, -V               print the engine version
  (zouj-ai-sdlc X.Y.Z)`, placed under the `usage:` line so `public_commands()` (which reads lines starting with a
  lowercase word) still finds 23 commands; `test_command_surface` and `test_command_count_in_docs` keep passing.
- **R-5**: The docs name the flag: README "Standalone CLI" and docs/adoption.md (next to their install commands,
  e.g. `uvx --from zouj-ai-sdlc==0.7.0 sdlc --version`), and COMMANDS-QUICK-REF.md (a table row). The roadmap's
  0.7.x item "`sdlc --version`" is marked shipped. The docs' `sdlc <word>` check (`test_documented_commands_exist`)
  ignores words starting with `-`, so it is unaffected.
- **R-6**: Test-first, in `tests/test_cli.py`: in-process (`cli.main([...])` with captured stdout/stderr) and as a
  subprocess of `bin/sdlc` from a directory outside any git repository, and with the installed package in
  `tests/test_packaging.py` (`PackageBuild`, the wheel's console script) so the PyPI route is covered.
- Non-functional: no new import at module level (the hook path's cold start is unchanged); stdlib only.

## Acceptance criteria
- **AC-1**: Given any install of the CLI, when the user runs `sdlc --version` or `sdlc -V`, then it prints exactly
  one line `zouj-ai-sdlc <version>` (the version in the packaged `plugin.json`, today `0.7.0`) and exits 0.
- **AC-2**: Given a directory that is not a git repository (or a repo without `.aiops/`), when the user runs
  `sdlc --version`, then the output and exit status are the same as in an initialized repo, and no file is created.
- **AC-3**: Given the CLI installed from the built wheel into a clean environment, when the user runs its `sdlc`
  console script with `--version`, then it prints the same line as a clone's `bin/sdlc --version`.
- **AC-4**: Given `sdlc --help`, then it lists `--version, -V`, still lists 23 public commands, and every other
  command, including `sdlc status --version` and `sdlc hook <event>`, behaves as before.

## Data model
None (no changes)

## API contracts
- **CLI surface** [AC-1, AC-2, AC-4]: `sdlc --version` | `sdlc -V` (first argument only; later arguments ignored).
  stdout: `zouj-ai-sdlc <version>\n`; stderr: empty; exit 0. Unreadable version (R-3): stdout empty, stderr
  `sdlc: cannot read the engine version (<reason>)\n`, exit 1.
- No change to any command, flag or exit code; `sdlc hook <event>` and the deprecated aliases are untouched
  [AC-4].

## Security & data-leak flags
- ⚠️ Information disclosure: the version tells anyone who can run the CLI which release is installed, e.g. to pick
  a known gap. → The CLI runs locally as the user, the version is already in `plugin.json`, the package metadata
  and `sdlc feedback`; nothing new is exposed. No paths, environment values or repo data are printed (R-1, R-3's
  `<reason>` is the exception's type and message for the packaged file, not user data). [AC-1] (zoujagger)
- ⚠️ A new pre-dispatch branch in `main`: an early return there could skip a guard. → The flag is matched as the
  exact first argument only, before `hook` dispatch, and returns without reading a repo or the environment; the
  guards run in `sdlc hook <event>`, which is unaffected (AC-4). The human-only checks of `approve`, `close` and
  `unlock` are reached as before. [AC-4] (zoujagger)

## Architecture
`cli.main` (`lib/sdlc_engine/cli.py:1094-1110`) checks `argv[0]` in a fixed order: no argument or
`help`/`-h`/`--help` → usage; `hook` → hook dispatch; a deprecated alias → `cli_hooks.dispatch`; `where`; then the
command table with `_root()`. The new check sits with the help check, so it runs before anything that imports
`cli_hooks` or looks up a repo. It reuses `plugin_version()` (`cli.py:543`), which reads
`.claude-plugin/plugin.json` through `asset_resources.read_text` (`asset_resources.py:26`): from the plugin root in
a checkout, from `sdlc_engine/resources/.claude-plugin/plugin.json` in the package (a byte copy a test pins, so
the two answer alike, intent decision 2).

Alternatives considered: `importlib.metadata.version("zouj-ai-sdlc")` (absent in a plain clone; ruled out by
decision 2); `argparse`'s `action="version"` (the CLI has no argparse front end; adding one changes every command's
parsing); a `version` subcommand (changes the pinned command count; out of scope). No ADR: a small, reversible CLI
addition.

## Rollout & rollback
Ships with the other 0.7.x items. Rollback: revert the commit; nothing is stored or migrated, and no hook, scaffold
or installed repo depends on the flag.

## Open questions
None outstanding: the intent's three decisions fix the format, the source and the position.
