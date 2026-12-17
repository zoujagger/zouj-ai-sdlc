# Lifecycle: upgrade, repair, remove

## Install-state
`init` and `setup` record what they wrote in `.aiops/install-state.json`:
- the plugin version and the CI ref;
- the opt-in parts;
- a hash of every file.

Since 0035 (schema 2) it also holds a `projections` ledger: the content the engine manages inside files you may
also edit ([ADR 0008](adr/0008-projection-ledger-in-install-state.md)). That covers a v1 guidance region in
`AGENTS.md` or `GEMINI.md`, `sdlc-*` keys in a JSON file, whole `sdlc-*` tables in a TOML file, and `sdlc-*` symlinks
and files. Each entry records its kind, the harness that owns it and a hash of what the engine wrote. A schema-1 file
is read as it is and written as schema 2 by the next command that writes it (`bind`, `unbind`, `upgrade`, `repair`,
`init`, `setup`); a file from a newer plugin is never rewritten.

The engine owns that file; the agent can't edit it, and CODEOWNERS covers it. The profile (`solo` or
`team`) and the team roles are read from `.aiops/config.json`, the one place that sets them.

## Commands
| Command | What it does |
|---|---|
| `sdlc list-installed` | Read-only. Lists each installed file's status, then the profile and the parts that aren't installed. Statuses: `current`; `stale` (an older plugin wrote it); `modified` (yours now); `missing`; `unmanaged`; `dropped`; `new`; `declined` (you removed it before adoption: never re-created) |
| `sdlc repair [--dry-run] [--yes]` | Restores missing files and missing projections. Never touches one you modified |
| `sdlc upgrade [--dry-run] [--yes]` | Run it after you update the plugin with `/plugin`. It replaces stale files (diff shown) and creates new ones. It keeps your modified files, except for the CI ref. It pins every literal `ZOUJ_SDLC_REF` and the zouj marketplace `ref` to the plugin's full commit sha (nothing else, every change shown as a diff first). It lists migrations (e.g. `0.5.0`, the signing leftovers only you remove). It refreshes stale projections, re-creates missing ones, and keeps the ones you modified |
| `sdlc bind <harness>` / `sdlc unbind <harness>` | With `.aiops/`, apply or remove the harness's projections and record them. `unbind` removes exactly what the ledger records for that harness and gives a file back byte for byte; a JSON key, TOML table, file or symlink you modified is kept and listed. A guidance region bound before 0035 is recorded by its markers. Without `.aiops/`, they behave as in 0033 and create no `.aiops/` |
| `sdlc uninstall --dry-run`, then `sdlc uninstall` | Removes the plugin's unmodified files, install-state and its `.gitignore` lines. Never `.aiops/NNNN-*`: the audit trail stays. **Human only**: refused inside Claude Code |

## Older repos
Repos set up by 0.2.0-alpha.1 or alpha.2 have no install-state. The first `upgrade` or `repair` adopts them:
- files equal to a released scaffold become managed;
- the rest count as modified and are never touched.

## Limits
- Run by Claude, these commands never write a human-owned file (workflows, `.claude/settings.json`,
  `.aiops/config*`, CODEOWNERS) or code under the read-only lock: they print your terminal command instead.
- A file of a part you didn't install is never `new` or `missing`, and `upgrade` and `repair` never create it.
- Projections refuse what they can't read safely, with no write: content that exists without a record, a name without
  `sdlc-`, malformed v1 markers, JSON with comments, trailing commas or duplicate keys, a TOML table also defined by
  dotted keys or an inline table, and a link that leaves the repo. `uninstall` doesn't remove projections: `unbind`
  each harness first.
- Install-state written before 0.2.0-beta.1 names no parts and reads as every part except `dsl`, as before: `upgrade`
  and `repair` never add `dsl`.

## Blocked by mistake?
Every block names its rule (`BLOCKED [G-ENV-03] by guard-bash: …`), and `sdlc why <id>` explains it.

Two heuristic rules accept a human-owned exact-command allowance:
- `G-ENV-03` (env/printenv);
- `G-BASH-07` (sudo and friends).

To allow one, add `<id> <exact command>` to `.aiops/config/allowed-commands`. Never allow a whole-environment dump
such as a bare `printenv`. An allowance lifts that one rule for that one command, and every other rule still runs.

No rule that protects a gate, a secret or the approval toolchain can be allowed, and there is no per-rule disable
switch ([ADR 0002](adr/0002-allowances-never-touch-a-gate.md)).
