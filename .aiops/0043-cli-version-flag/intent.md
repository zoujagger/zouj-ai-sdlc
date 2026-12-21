---
id: 0043
title: Add --version (-V) flag to the sdlc CLI
status: Approved
owner: zoujagger
initiator: zoujagger
source: docs/roadmap.md, "0.7.x — Stabilization": `sdlc --version`
created: 2026-12-21
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-21T14:42:32Z
approved-via: cli
approved-sha256: f7dad6c8cd40e6b73da1a8c70c3ab8cb5168d4ccf7dc01faf24c94b8de066132
---

# Intent: Add --version (-V) flag to the sdlc CLI

## Problem
There is no way to ask the `sdlc` CLI which version it is. `sdlc --version` and `sdlc -V` are treated as unknown
commands: they print `unknown command '--version'` and the whole usage text, and exit 1 (checked on `main`,
2026-12-21). Today a user has to run `python -c "import importlib.metadata; print(importlib.metadata.version('zouj-ai-sdlc'))"`
(the roadmap's own workaround) or open `plugin.json`.

That matters because the same engine reaches people by several routes (the Claude Code plugin, `uvx`/`pipx` from
PyPI, a clone's `bin/sdlc`, and the Codex and OpenCode launchers that find it through `$ZOUJ_SDLC_LIB` or the
installed package), and several decisions depend on the version: bug reports, `sdlc upgrade` (which pins refs to
this version), the pinned install commands in the README, and the "engine older than 0039 can't unbind codex" rule.
The CLI already knows its version internally (`cli.plugin_version()` reads the packaged `plugin.json`), it just
doesn't say it.

## Desired outcome
- `sdlc --version` and `sdlc -V` print the engine's version on one line and exit 0, the conventional behaviour
  scripts and bug reports expect.
- The printed version is the same whichever way the CLI was installed or started: plugin, PyPI package, or clone.
- It works anywhere: outside a git repository, in a repo without `.aiops/`, and inside an agent session, with no
  side effects (no file written, no repo lookup that can fail).
- The usage text and the command docs mention the flag, and the public command count stays the same (a flag, not a
  new command).

## Users & systems affected
- Users: adopters on any harness or install route; maintainers triaging issues; scripts and CI that check the
  installed version.
- Systems: `lib/sdlc_engine/cli.py` (`main`, `USAGE`), the docs that list the CLI's surface (README "Standalone CLI",
  COMMANDS-QUICK-REF.md, docs/adoption.md), `sdlc feedback` (already prints the version).

## Constraints
- Stdlib only, Python >= 3.9; no new dependency.
- No change to any existing command, exit code or hook path; `sdlc hook <event>` dispatch is untouched.
- The CLI's public command count stays 23 (tests pin it, and docs state it).
- Released with the other 0.7.x items (as decided for 0042).
- Output is exactly `zouj-ai-sdlc <version>` (e.g. `zouj-ai-sdlc 0.7.0`), the form `sdlc feedback` already uses.
- The version comes from `cli.plugin_version()`, which reads the packaged `plugin.json`, so a plain clone, the
  plugin and the PyPI package all answer the same way.
- The flag is read only as the first argument: `sdlc --version` and `sdlc -V`.

## Out of scope
- A `sdlc version` subcommand (it would change the command count).
- Printing more than the version (Python version, engine path, install route).
- `--version` or `-V` after a command (`sdlc status --version`): commands keep reading their own arguments as today.
- Reading the version from the installed package metadata (`importlib.metadata`).
- Changing where the version is defined (`pyproject.toml` and `plugin.json` both carry it today).

## Open questions
- [x] Output format? (zoujagger, 2026-12-21: `zouj-ai-sdlc 0.7.0`, consistent with `sdlc feedback`)
- [x] Source of truth? (zoujagger, 2026-12-21: reuse `cli.plugin_version()` reading the packaged `plugin.json`, so
  it works across all install routes, plain clones included)
- [x] Accepted position? (zoujagger, 2026-12-21: first argument only, `sdlc --version` and `sdlc -V`)
