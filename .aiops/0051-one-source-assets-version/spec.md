---
id: 0051
title: One source for the engine's assets and version
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-27
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-27T14:45:22Z
approved-via: prompt
approved-sha256: e07061619144168a8b89076dd01f8075ec7ccd644fbdb29ab751f861520e7f7d
---

# Spec: One source for the engine's assets and version

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
The engine's runtime assets and its version each get one hand-edited home. For maintainers: every engine and runtime
asset (pattern lists, schemas, hooks, launcher, scaffold and artifact templates, canonical skills and agents) is
edited only in `lib/sdlc_engine/resources/`, and the version only in `pyproject.toml`. The root `defaults/` and
`schemas/` go, `canonical/` moves to `resources/canonical/`, and the root plugin tree the deprecated marketplace plugin
needs (`.claude-plugin/plugin.json`, `hooks/`, `bin/sdlc`, `skills/`, `agents/`, `templates/`) is generated from
`resources/` and `pyproject.toml` by one build target, committed, and checked for drift by `make check`. The engine
reads its assets only from its own package resources, however it was started, and `sdlc --version` reports the
package version. For users of the marketplace plugin, PyPI 0.7.x and Codex- or OpenCode-bound repos nothing they
should notice changes, and every guard decision stays the same. This serves the intent's five desired outcomes (one
asset source, one version, a generated root tree, one asset lookup, unchanged installs) and closes ADR 0010's gaps 2,
3 and 5 (F1). The release that ships it is a separate intent.

## Requirements
- **R-1 One source per root file.** Every file of the generated root tree has exactly one source under
  `lib/sdlc_engine/resources/` (or `pyproject.toml`, for the version), and no root file is edited by hand except
  `.claude-plugin/marketplace.json` and `.claude-plugin/icon.png` (hand-edited until 1.0, ADR 0010). Today some root
  files have no `resources/` source: the adapter-side skills `skills/setup/` and `skills/configure/` (resources has
  only `skills/using-zouj-ai-sdlc/`), `bin/sdlc-worktree` (root only, `Makefile:7`), and the non-version fields of
  `plugin.json`; each gets one (location: Open questions). The plan lists the inventory, file group by file group.
- **R-2 Root `defaults/` and `schemas/` removed.** Their content lives only in `resources/defaults/` and
  `resources/schemas/`. The tooling that reads the root copies reads `resources/`: `Makefile:19` (`schemas/*.json`),
  `scripts/scaffold-history.py:68` (writes `resources/defaults/scaffold-history.json`), `.github/CODEOWNERS:4`, and the
  tests that read `ROOT / "defaults"`, `ROOT / "schemas"` or `ROOT / "canonical"` (16 references in `tests/` today).
- **R-3 `canonical/` moved to `resources/canonical/`.** The root `canonical/` is removed; `scripts/canonical.py` stops
  writing a package copy (`PACKAGED`, `scripts/canonical.py:23`) and renders the root `skills/` and `agents/` directly
  from `resources/canonical/` with no intermediate `resources/agents/` layer (decided, answer 6). ADR 0009's rules
  (sources, placeholders, mappings, byte-identical rendering, the drift check, the scope check) are unchanged; ADR 0009
  gets a backlink to ADR 0010 naming the new location, not an edit of its decision (ADR 0001).
- **R-4 One generator target.** One `make` target (name in the plan) generates the whole root tree from
  `resources/` and `pyproject.toml`: `.claude-plugin/plugin.json`, `hooks/`, `bin/sdlc` (and `bin/sdlc-worktree`),
  `skills/`, `agents/`, `templates/`, plus `resources/.claude-plugin/plugin.json` (R-6). It is stdlib only and
  deterministic: the same inputs give the same bytes on every run and platform, independent of directory listing order
  (the WSL/CI lesson) and file modes kept as the source's (the hooks and `bin/` stay executable). It never writes or
  deletes `marketplace.json` or `icon.png`, and reports a stray file under a generated directory instead of deleting
  it (as `scripts/canonical.py:96` does). `make canonical` (`Makefile:32-33`) is folded into it or kept as an alias
  (the plan decides). (decided, answer 2)
- **R-5 Drift check.** The generator has a `--check` mode that writes nothing and exits non-zero when any generated
  file differs from what it would write, is missing, or is a stray, naming each file and the procedure ("edit
  `lib/sdlc_engine/resources/<path>`, then run `make <target>`"; CLAUDE.md rule 2). `make check` runs it and fails on
  drift. (decided, answer 2)
- **R-6 One version.** `pyproject.toml`'s `[project] version` is the only hand-edited version. Both `plugin.json`
  files (`.claude-plugin/plugin.json`, `lib/sdlc_engine/resources/.claude-plugin/plugin.json`) are generated with it
  and drift-checked (R-5). `scripts/release.py`'s `check_version` (`:21`, `:70`) still refuses a tag that disagrees
  with any of them. `marketplace.json`'s version is checked against `pyproject.toml` by `make check` (it names none
  today: Open questions).
- **R-7 `sdlc --version`.** `plugin_version()` (`cli.py:544-545`) no longer reads `plugin.json`: it returns
  `importlib.metadata.version("zouj-ai-sdlc")` when the package is installed and, in a source checkout or under
  `make dev`, parses the root `pyproject.toml` (stdlib, Python 3.9: no `tomllib`, so a bounded line read of the
  `[project]` table). Every caller gets the same answer: `--version` (`:1110-1118`), the scaffold's `ZOUJ_SDLC_REF`
  pin (`:537`), the feedback text (`:860`). An unreadable version stays one stderr line and exit 1 (0043). (decided,
  answer 3)
- **R-8 One asset lookup.** The engine reads every asset through `asset_resources` from its own package resources
  only: `asset_resources.resource()` loses its `plugin_root` argument (`asset_resources.py:11-24`, the "legacy"
  docstring `:4`), and no module reads an asset through `CLAUDE_PLUGIN_ROOT` or tests the checkout for `defaults/`:
  `machine.py:26-30`, `:100`; `secret_scan.py:27-29`; `stacks.py:28`; `audit.py:176`; `rules.py:11-12`;
  `lifecycle.py:138`, `:499`; `cli.py:36`, `:221`, `:536`; `bindings.py:126`, `:134`; `canonical.py:137-139`, `:618`;
  `adapters/claude_code.py:32-34`; `cli_hooks.py:16`; and the guards' shipped lists, which `core/lists.py:334` reads
  from `ToolCall.plugin_root` (`core/rules/files.py:41`, `read.py:77`, `bash.py:804`, `tests.py:47`), the value
  G-TOOL-01 also uses (R-10). Files read as paths (the pattern lists, `machine.py:100`) resolve inside the
  package directory. A missing asset still fails closed as today.
- **R-9 The deprecated plugin's compatibility lookup.** `CLAUDE_PLUGIN_ROOT` survives only where the plugin's own
  shell files find the engine: the hooks' `$CLAUDE_PLUGIN_ROOT/lib` (`hooks/engine.sh:8`, `hooks/guard-*.sh`,
  e.g. `guard-read.sh:11-14`, each `${CLAUDE_PLUGIN_ROOT:-<its own directory>/..}`) and `bin/sdlc:7` (which finds
  `../lib` from its own real path, with no variable), until F6 (ADR 0010, Contract 1 step 1). (decided, answer 7)
- **R-10 Protection unchanged.** What the guards protect and recognise is not an asset lookup and keeps its decisions
  on every route; F2 changes it, not F1: the `ToolCall.plugin_root` G-TOOL-01 protects (`adapters/claude_code.py:141`,
  `:179`; `core/rules/files.py:69-83`, where today a source checkout's root counts as the plugin root because it has
  `defaults/`, so `make dev` edits pass), the plugin's own `hooks/engine.sh` the hook-feeding check recognises
  (`guards/human_only.py:67`), and the `bin/sdlc` path in approval instructions (`approvals.py:53`). Removing root
  `defaults/` must not turn this repo's edits under `lib/sdlc_engine/resources/` into G-TOOL-01 blocks.
- **R-11 Protection lists for the moved paths.** `resources/defaults/protected-paths`, `resources/defaults/toolchain-paths`
  and `.github/CODEOWNERS` are updated in the same pull request for every moved or removed path (CODEOWNERS
  `/schemas/` among them), so that each path protected or owned before maps to a path protected or owned after; nothing
  is loosened. These are human-owned files, so the plan names the step the human takes. (decided, answer 8)
- **R-12 Committed root tree.** The generated root tree stays committed in git through 0.x: a marketplace install
  copies the repository at its ref without running a build. (decided, answer 1)
- **R-13 `make dev` and root `lib/`.** Unchanged: `lib/` is the engine source; `claude --plugin-dir .` loads the
  generated root tree and its hooks run the checkout's `lib/` (ADR 0010 gap 11's documented exception). (decided,
  answer 5)
- **R-14 Tests.** Test-first (CLAUDE.md rule 2). `tests/test_packaging.py`'s byte-equal checks of the root against
  `resources/` (`:77`, `:219`, `:227-228`) are replaced by a test that runs the generator in `--check` mode (or into a
  temporary directory) against the committed root tree. New tests pin R-7 (installed, checkout), R-8 (a
  `CLAUDE_PLUGIN_ROOT` tree with different assets changes nothing) and R-10. The wheel and sdist tests
  (`:389`, `:394`) keep passing, and the wheel carries no root copy. (decided, answer 4)
- **R-15 Docs.** The layout facts F1 changes are updated: CLAUDE.md's Layout line (`CLAUDE.md:11`), CONTRIBUTING.md,
  `docs/state-machine.md:65` (`schemas/…`), and `docs/architecture.md` (module map rows for `schema.py`, `rules.py`,
  `lifecycle.py`, `canonical.py`; the "Canonical skills" and "Projection mappings" design choices; the distribution
  table's F1 rows). README and CLAUDE.md wording about the plugin as the Claude route stays (F5).
- **R-16 No other change.** No guard rule, gate semantics, state-machine or approval-route change; no release (version
  bump, CHANGELOG entry, tag), which is its own intent; `marketplace.json` and `icon.png` change at most by R-6's
  version field.
- Non-functional:
  - Compatibility: the marketplace plugin (its `/adr`, `/review`, `/retro` skills and the `release-manager` agent still
    reading `${CLAUDE_PLUGIN_ROOT}/templates/…`), PyPI 0.7.x and Codex- or OpenCode-bound repos keep working;
    `claude plugin validate .` (`make validate`) passes on the generated tree.
  - Reliability: the 911-decision guard corpus replays unchanged; `sdlc init` output stays byte-equal and never
    overwrites a file (CLAUDE.md rule 5); asset reads still fail closed.
  - Performance: the Claude hook cold-start budget (< 25 ms, 0032) holds, measured with `scripts/cold-start.py`
    before and after; `importlib.metadata` is imported only by `--version` and its callers, never by a hook.
  - Portability: stdlib only, Python >= 3.9.
  - Accessibility, personal data: none affected (no user-facing UI, no new stored data).

## Acceptance criteria
- **AC-1**: Given the repository after this change, when a maintainer changes an engine asset (a pattern list, a
  schema, a hook, a canonical skill) in `lib/sdlc_engine/resources/` and runs the generator target, then the root
  plugin tree reflects the change, `make check` passes, and no root `defaults/`, `schemas/` or `canonical/` exists to
  edit instead.
- **AC-2**: Given a generated root file edited by hand, or a change in `resources/` or `pyproject.toml` not yet
  regenerated, when the maintainer runs `make check`, then it fails naming each drifted file and the procedure, and
  passes again once the generator target has run.
- **AC-3**: Given the version changed only in `pyproject.toml` and the tree regenerated, when `sdlc --version` runs
  from the installed package, from a source checkout, and through the plugin (`make dev`), then each prints
  `zouj-ai-sdlc <that version>`, and both `plugin.json` files carry it.
- **AC-4**: Given `CLAUDE_PLUGIN_ROOT` pointing at a plugin tree whose assets differ from the package's (a changed
  pattern list or schema), when the engine validates an artifact or decides a guarded call, then it decides exactly
  as it does without the variable, from its own package resources.
- **AC-5**: Given an existing marketplace plugin install, a PyPI install and a Codex- or OpenCode-bound repo, when
  they run after the change, then the guards decide the recorded corpus unchanged, the plugin's `/adr`, `/review` and
  `/retro` skills and `release-manager` agent find their templates, `sdlc init` scaffolds the same bytes, and
  `claude plugin validate .` passes.

## Data model
None (no changes)

## API contracts
No network endpoint or event changes. F1 changes four developer- and engine-facing contracts and keeps the plugin's
shell entry points as they are. Every artifact named is public (repository text, a version string); none is personal or
secret.

**1. The plugin-tree generator.** `python3 scripts/plugin-tree.py --write | --check [--root DIR]` (stdlib, Python
>= 3.9, run from the checkout's `lib/`); `make plugin` runs `--write`, `make canonical` stays as an alias of it, and
`make check` runs `--check` through the drift test (contract 5). The final names are the plan's (R-4). [AC-1] [AC-2]
- *Inputs:* the regular files under `lib/sdlc_engine/resources/`, `pyproject.toml`'s `[project] version` (read by
  the parser in contract 2), and `resources/canonical/harnesses/claude-code.json` for the rendering. No network, no
  git, no environment variable. A symlink or an unreadable file in a source directory is a problem (exit 1).
- *What it writes:*

| Generated path | Source | Rule |
|---|---|---|
| `.claude-plugin/plugin.json` | `resources/.claude-plugin/plugin.json` | copied, the `version` value set to `pyproject.toml`'s [AC-3] |
| `resources/.claude-plugin/plugin.json` | itself | only its `version` value is written; every other byte is the hand-edited source (open question 1) [AC-3] |
| `hooks/*` | `resources/hooks/*` | byte copy, mode kept [AC-1] [AC-5] |
| `bin/sdlc`, `bin/sdlc-worktree` | `resources/bin/*` | byte copy, mode 755 [AC-1] [AC-5] |
| `skills/<id>/` (the 25 portable skills) | `resources/canonical/skills/` | rendered as ADR 0009 decides [AC-1] |
| `skills/{setup,configure,using-zouj-ai-sdlc}/` | `resources/skills/<id>/` | byte copy (the mapping's `adapter_skills`) [AC-1] |
| `agents/<id>.md` | `resources/canonical/agents/` | rendered as ADR 0009 decides [AC-1] |
| `templates/{artifacts,docs,scaffold,stacks}/` | `resources/templates/<same>/` | byte copy (open question 3) [AC-1] [AC-5] |

- *Never written or deleted:* `.claude-plugin/marketplace.json`, `.claude-plugin/icon.png`, `lib/` outside the one
  `plugin.json`, and any path outside the rows above. `__pycache__/` and `*.py[cod]` are neither copied nor reported.
- *Determinism:* files in sorted relative POSIX order, bytes copied as they are, mode 755 when the source has an
  execute bit and 644 otherwise, no timestamps and no listing-order dependence (the WSL/CI lesson). Two runs give the
  same bytes. [AC-2]
- *`--check`:* writes nothing. One stderr line per problem, `<path>: <what>. Procedure: <procedure>.`, with `<what>`
  one of `missing`, `differs from lib/sdlc_engine/resources/<source>`, `mode is 644, its source's is 755`,
  `stray (no source in lib/sdlc_engine/resources/)`, `stray (a symlink; generated files are regular files)`, or
  `version says X, pyproject.toml says Y`; the procedure is ``edit lib/sdlc_engine/resources/<source> (the version:
  pyproject.toml), then run `make plugin` ``. For `marketplace.json` (open question 2): `.claude-plugin/marketplace.json:
  the zouj-ai-sdlc entry says version X, pyproject.toml says Y. Procedure: remove the field, or set it to Y by hand
  (marketplace.json is hand-edited until 1.0).` In sync: stdout `plugin-tree: <N> generated files in sync`, exit 0.
  Any problem: exit 1. Usage error: exit 2 (argparse). [AC-2]
- *`--write`:* writes each missing or differing file (a temporary file in its directory, then a rename; never through
  a symlink, never outside the root) and sets its mode; it never deletes. A stray is reported with
  `not deleted. Procedure: move it into lib/sdlc_engine/resources/ or remove it by hand.` Exit 0 when everything is
  in sync afterwards, 1 when a stray or a source problem remains. Last line: `plugin-tree: wrote <paths>` or
  `plugin-tree: nothing to write`. [AC-1]
- *Replaces:* `scripts/canonical.py --write` and its package copy (`PACKAGED`, `scripts/canonical.py:23`); its
  `--validate` of the sources stays (the plan decides whether in the same script). [AC-1]

**2. The version: `sdlc --version` and `cli.plugin_version()`.** One reader, proposed `sdlc_engine/version.py`, shared
by `cli.plugin_version()`, the generator and `scripts/release.py` (which today has its own copy, `:27-56`). [AC-3]
- *Order, first hit wins:*
  1. The installed distribution that owns the running module: `importlib.metadata.distribution("zouj-ai-sdlc")`,
     only when its `locate_file("sdlc_engine/__init__.py")` resolves to the running `sdlc_engine/__init__.py`; its
     `version`. A distribution of that name that doesn't own the running files (a PyPI install found on `sys.path`
     by a plugin hook that runs `$CLAUDE_PLUGIN_ROOT/lib`) is ignored. This refines answer 3 (flags).
  2. `pyproject.toml` at the engine's source root (the directory holding the `lib/` the running package is in): a
     regular file, at most 64 KiB, whose `[project] name` is `zouj-ai-sdlc`; its `[project] version` (the `[project]`
     table's line on Python 3.9 and 3.10, `tomllib` from 3.11, as `scripts/release.py:33-56` reads it today). This is
     the source checkout, `make dev` and the marketplace plugin (whose tree is the repository at its ref, with
     `pyproject.toml` and `lib/`).
  3. Neither: an error.
- *Valid version:* `[0-9][0-9A-Za-z.+!-]{0,63}`, else an error: the value is written into scaffold files
  (`ZOUJ_SDLC_REF`, `cli.py:537`) and install-state, so nothing else gets through.
- *Output, unchanged (0043):* `zouj-ai-sdlc <version>` on stdout, exit 0; else one stderr line
  `sdlc: cannot read the engine version (<Type>: <message>)`, exit 1 (`cli.py:1110-1118`).
- *Callers, unchanged:* `cli.py:537`, `:860`, `:1114`; `lifecycle.py:90`, `:325`, `:470`, `:527`, `:547`, `:691`,
  `:722`, `:808`, `:921`; `projections.py:82`; `setup.py:191`, `:284`. `importlib.metadata` is imported inside the
  reader and the answer cached per process; no guard hook reaches it (the typed setup prompt does, through
  `setup.py:191`, outside the guard budget).
- *`scripts/release.py check-version <tag>`:* interface and exit codes unchanged; it still refuses a tag that
  disagrees with `pyproject.toml` or either `plugin.json` (`:21`, `:70`). [AC-3]

**3. Asset access inside the engine.** [AC-4] [AC-5]
- `asset_resources.resource(relative)`, `read_text(relative, encoding="utf-8")`, `read_bytes(relative)`,
  `is_file(relative)`, `iter_files(relative)`: the `plugin_root` parameter is removed; the answer is always
  `files("sdlc_engine") / "resources" / relative`, and a missing asset raises `FileNotFoundError` as today
  (`asset_resources.py:11-38`).
- `machine.ASSETS = Path(machine.__file__).resolve().parent / "resources"`: what reads a file path does so under it:
  `machine.globs` (`:100`), `rules.REGISTRY`/`DOCS` (`rules.py:11-12`), `lifecycle.PARTS_FILE`/`HISTORY`
  (`:138`, `:499`), `cli.TEMPLATES` (`:36`), `stacks.STACKS_DIR` (`:28-29`), `audit._reason` (`:175-178`),
  `secret_scan.patterns` (`:69`). Their own `defaults/` tests go (`secret_scan.py:26-29`, `stacks.py:27-28`,
  `audit.py:176`).
- `core/lists.py`: a module constant `SHIPPED`, the package's `resources/defaults`, computed from the module's own
  location (no environment read, so the core-boundary test holds). The rules build `ListSet(SHIPPED, root)`; the first
  parameter is renamed `shipped`, so tests still pass a fixture directory. `ToolCall.plugin_root` then feeds no list,
  only G-TOOL-01.
- `canonical.packaged()` returns `asset_resources.resource("canonical")` (`canonical.py:133-140`);
  `canonical.SCHEMA` reads `resources/schemas/agent.json` (`:20`, open question 1).
- **The protection identity**, `PLUGIN_ROOT` in `machine.py` and `adapters/claude_code.py`, is not an asset lookup and
  keeps its order: `CLAUDE_PLUGIN_ROOT` when set (unchanged until F2), else the engine's source root when
  `<source root>/.claude-plugin/plugin.json` is a regular file (replacing today's `defaults/` test,
  `machine.py:27`, `adapters/claude_code.py:34`), else `ASSETS`. Only these read it: G-TOOL-01
  (`adapters/claude_code.py:141`, `:179` → `core/rules/files.py:69-83`), the hook-feeding check
  (`guards/human_only.py:67`), `_in_plugin` (`guards/commands.py:859`), `_holds_toolchain` (`guards/paths.py:69`),
  the printed commands (`approvals.py:53`, `setup.py:680`, `lifecycle.py:619`) and `resolve_ref`
  (`lifecycle.py:786`). (R-10, open question 4)
- *Removed behavior:* a `CLAUDE_PLUGIN_ROOT` that points at another tree no longer changes the schemas, the lists, the
  templates, the harness profiles, the session skill or the version.
  `tests/test_packaging.py:546` (`test_installed_binding_preserves_claude_plugin_root_compatibility`) is inverted:
  the override is ignored.

**4. The deprecated plugin's shell entry points, unchanged.** `hooks/hooks.json` and its commands, the hooks'
`${CLAUDE_PLUGIN_ROOT:-<own directory>/..}/lib` (`hooks/engine.sh:8`, `hooks/guard-read.sh:11-14`) and `bin/sdlc:7`
(`../lib` from its own real path) keep their bytes; they are generated now, not edited. [AC-5]

**5. Package contents and the drift test.** The wheel holds `sdlc_engine/` with `resources/**` and no root copy
(`pyproject.toml` package data, `MANIFEST.in`, unchanged); it gains `resources/skills/setup/`, `resources/skills/
configure/`, `resources/bin/sdlc-worktree` and `resources/schemas/agent.json` (open question 1). The byte-equal tests
(`tests/test_packaging.py:77`, `:173-179`, `:219`, `:227-228`) become one test that runs the generator's `--check`
on the checkout, plus one that generates into a temporary copy and compares. Versioning: none; F1 ships with the
next release intent. [AC-1] [AC-2] [AC-5]

## Security & data-leak flags
No new data flow: the generator reads and writes repository files, `--version` prints a version, and nothing is sent
anywhere, logged or exported. The audit log (0048) is unchanged. The data involved is public (classification:
public); no personal data, no secret, no third party. The flags are about which engine and which rules decide.

- ⚠️ **G-TOOL-01 once `defaults/` is gone.** Today a source checkout counts as its own plugin root because it has
  `defaults/` (`adapters/claude_code.py:34`, `machine.py:27`), so its edits pass `core/rules/files.py:79`. Remove the
  folder and the fallback becomes `resources/`: where `CLAUDE_PLUGIN_ROOT` is unset (Codex or OpenCode in this repo
  with `ZOUJ_SDLC_LIB` on the checkout, the tests), every edit under `lib/sdlc_engine/resources/` would be a G-TOOL-01
  block. Stricter, not looser, but a broken maintainer route. → The marker becomes `.claude-plugin/plugin.json`
  beside the engine's `lib/` (a regular file): present in a checkout and in a marketplace plugin tree, absent from a
  PyPI install (`<site-packages>/..`). It sits in the same place and is writable by the same people as today's
  `defaults/`, and unlike `defaults/` it no longer redirects any asset read, so planting it changes only the identity,
  never the lists. Installed plugins are unchanged: Claude Code sets `CLAUDE_PLUGIN_ROOT` for every hook, and it stays
  first. Tests pin all three routes (checkout, plugin, wheel) for G-TOOL-01 and the hook-feeding check. (decided:
  open question 4)
- ⚠️ **`CLAUDE_PLUGIN_ROOT` kept for protection, beyond answer 7's wording.** Answer 7 keeps the variable "only" for
  the engine path. The G-TOOL-01 identity and the hook-feeding check still read it (contract 3). Dropping it there
  would match the wording, and in a real plugin hook the source-root marker gives the same directory (the hooks run
  `$CLAUDE_PLUGIN_ROOT/lib`). But it would change protection semantics that F2 rewrites anyway (a `ToolCall` field
  of every recorded engine), and about 20 fixtures that model a separate installed plugin
  (`tests/test_shell_hooks.py:232`, `:723`, `tests/test_core.py:1278`) would need rewriting. → Keep it as the
  protection identity until F2, read nowhere for assets. **Decided (the human, 2026-12-27): kept as the G-TOOL-01 and
  G-GATE-07 protection identity until F2.**
- ⚠️ **The hook-feeding check (G-GATE-07) and its reference bytes.** `_plugin_engine_sh` refuses a script that is
  the plugin's `hooks/engine.sh` or byte-equal to it (`guards/human_only.py:61-71`), and fails closed when it can't
  read the reference (`ours = None`). → The identity always holds a `hooks/engine.sh`: the generated root copy in a
  checkout or plugin, `resources/hooks/engine.sh` in a wheel. The generator keeps the root copy byte-equal to the
  source, so a copy of either is still refused. A test runs the check on each route. No rule changes. (maintainers)
- ⚠️ **The asset override is closed (AC-4).** Today a `CLAUDE_PLUGIN_ROOT` naming any tree with a `defaults/` or
  `schemas/` makes the engine read that tree's `secret-paths`, `protected-paths` and schemas (`machine.py:26-30`,
  `secret_scan.py:28`, `core/lists.py:334` through the adapter), so whoever sets the variable for a shell `sdlc` or a
  harness picks the rules. → After F1 the rules come only from the engine's own package. The cost: a deliberate
  override (`tests/test_packaging.py:546`) stops working; nobody documented it for users. (the human: accepted with
  answer 7)
- ⚠️ **The protection lists and CODEOWNERS.** Read for this spec: `resources/defaults/protected-paths` and
  `toolchain-paths` name no path of this repository that moves (their entries are consumer-repo and home globs; only
  comment lines mention `defaults/…` and `hooks/guard-files.sh`), so no entry is remapped. `.github/CODEOWNERS:4`
  (`/schemas/`) goes; its files are under `/lib/` (`:3`) and `*` (`:1`). → Remove `/schemas/`; optionally add
  `/lib/sdlc_engine/resources/` and the generated root directories (`/.claude-plugin/`, `/bin/`, `/skills/`,
  `/agents/`, `/templates/`) as explicit lines. With one owner, `*` already covers them, so this is documentation, not
  protection. Each path owned before is owned after. CODEOWNERS is human-owned, so the plan names the human's step.
  (the human)
- ⚠️ **The committed root tree as a supply-chain surface.** A marketplace install runs the root `hooks/` and
  `bin/sdlc` at its ref, not `resources/`. A hand edit to the root only, or a stale tree, would ship code to plugin
  users that the source doesn't show. → The drift check runs in `make check` (CI's `check` job,
  `.github/workflows/ci.yml:30-31`) and fails on any difference, mode or stray. The generator is deterministic, so a
  reviewer can rerun it. It writes no symlink and never writes through one, and a pull request shows the source and
  the generated change side by side. Residual: a ref that never passed CI (a branch pinned by hand). Making `check` a
  required status on `main` closes it for merged refs. **Decided (the human, 2026-12-27): CI's `check` job becomes a
  required status on `main`; the human enables it in GitHub branch protection if needed.**
- ⚠️ **The version fallback reads `pyproject.toml`.** A wrong version lands in scaffolded CI files
  (`ZOUJ_SDLC_REF: v<version>`) and install-state, and a crafted value could inject text there. Two ways in: a
  PyPI install of another version found on a plugin hook's `sys.path`, or a planted `pyproject.toml`. → Contract 2:
  the metadata counts only when it owns the running files; `pyproject.toml` only at the engine's own source root,
  only with `name = "zouj-ai-sdlc"`, at most 64 KiB, the version matching a narrow pattern, else exit 1 (no guess).
  An agent able to write the engine's source root can already change the engine. The files it lands in are
  human-owned and reviewed. **Decided (the human, 2026-12-27): package metadata is read only when that package owns
  the running engine.**
- ⚠️ **New wheel files.** `skills/setup/`, `skills/configure/`, `bin/sdlc-worktree` and `schemas/agent.json` join
  the package (open question 1): public text already in the repository, never executed from the package. A side
  effect: `canonical.agent_schema()` (`canonical.py:125-130`) then finds the schema in an installed engine too, so
  `bind` validates the shipped contracts with it. They pass, and the check is only stricter; the plan may keep it
  development-only instead. (maintainers)

## Architecture
```mermaid
flowchart LR
    SRC["lib/sdlc_engine/resources/<br/>canonical · defaults · schemas · hooks · bin · skills · templates"] --> GEN["scripts/plugin-tree.py<br/>make plugin · --check in make check"]
    VER["pyproject.toml version"] --> GEN
    HAND["marketplace.json · icon.png<br/>hand-edited"] -. version checked .-> GEN
    GEN --> TREE["committed root tree<br/>plugin.json · hooks · bin · skills · agents · templates"]
    GEN --> PJ["resources/.claude-plugin/plugin.json<br/>version only"]
    TREE --> MKT["marketplace plugin at its ref<br/>hooks run $CLAUDE_PLUGIN_ROOT/lib"]
    SRC --> WHEEL["wheel and sdist<br/>resources/ only"]
    MKT & WHEEL --> ENG["engine: assets from its own resources/<br/>version: owning dist, else pyproject.toml"]
```
- **Components.** The source is `lib/sdlc_engine/resources/` (with `canonical/` moved in, R-3) plus `pyproject.toml`.
  One stdlib generator renders it (reusing `canonical.generated()`, `canonical.py`, for `skills/` and `agents/`, and
  `scripts/canonical.py`'s drift and stray logic, `:31-61`). Its output is the committed root tree for the marketplace
  plugin (R-12) and the version inside `resources/.claude-plugin/plugin.json`. A version reader is shared by the CLI,
  the generator and the release check. Inside the engine, asset reads and the protection identity are split
  (contract 3).
- **Data flow at run time.** Every route ends in the same place. In a marketplace plugin, the hooks put
  `$CLAUDE_PLUGIN_ROOT/lib` first on `sys.path` (unchanged), and the engine reads `$CLAUDE_PLUGIN_ROOT/lib/
  sdlc_engine/resources/`, its own package (the plugin tree is the repository, `lib/` included). A wheel reads
  `site-packages/sdlc_engine/resources/`; a checkout or `make dev` reads `lib/sdlc_engine/resources/`. The root
  `defaults/`, `schemas/` and `canonical/` that the engine used to prefer are gone. The guard lists move from
  `ToolCall.plugin_root/defaults` to `core.lists.SHIPPED`, with the same bytes, so the 911-decision corpus replays
  unchanged (AC-5).
- **Reuse.** `asset_resources` (already "package first"), `canonical.generated()`, `scripts/canonical.py`'s
  drift and stray handling and procedure lines, `scripts/release.py`'s 3.9-safe pyproject reader (moved into the
  package), the existing `PackageBuild` wheel and sdist tests, `scripts/cold-start.py` and `scripts/smoke-install.py`.
  No new dependency.
- **Alternatives considered.**
  - *Symlinks from the root into `resources/`:* nothing to generate. Why not: `scripts/canonical.py` already treats a
    link as a stray (0037 R-12). Whether the marketplace copy keeps links that point inside the repository isn't
    documented, and a link that resolves elsewhere is a supply-chain hole.
  - *Don't commit the root tree; build it at install:* why not: a marketplace install copies the repository at its ref
    and runs no build (answer 1).
  - *Keep the root as the source and generate `resources/`:* the smallest diff. Why not: it contradicts ADR 0010
    (the package is the one source, the root tree goes at 1.0) and F1's outcome.
  - *Generate the root tree inside the package build (a setuptools hook):* why not: the wheel doesn't need it, the
    marketplace needs it committed, and a build hook would put code in the build path for nothing.
  - *Keep `CLAUDE_PLUGIN_ROOT` as an asset override for tests:* why not: two lookups is gap 3. Tests inject through
    `ListSet(shipped, …)` and temporary package copies instead.
  - *Marker for the checkout: `CLAUDE_PLUGIN_ROOT` alone (no fallback detection):* why not: G-TOOL-01 would block
    this repo's own `resources/` edits under Codex and in tests. *Or `pyproject.toml` named `zouj-ai-sdlc`:* it works,
    but needs a parse on every hook's import; one `stat` of `plugin.json` costs less, and the file is what makes a
    tree a Claude Code plugin.
- **ADRs.** No new ADR. ADR 0010 already decides the move, the generation and the end of the asset lookup. ADR 0009
  (Accepted) gets the backlink to ADR 0010 for `canonical/`'s new location, an addition, not an edit of its decision
  (ADR 0001); the plan's docs step writes it. Nothing here is harder to reverse than a revert. The marker and the
  identity split are implementation details that F2 replaces.

## Rollout & rollback
- **Flag:** none. A layout and lookup change in the engine's own repository; no released artifact changes until the
  separate release intent. Users on `v0.7.4` see nothing; a marketplace install that follows `main` gets it at its next
  update, with a root tree byte-equal to today's (only `defaults/`, `schemas/` and `canonical/` gone).
- **Order** (the plan's Steps, test-first): (1) the failing tests: the drift test, the AC-4 override test, the version
  routes, G-TOOL-01 and hook-feeding on the three routes; (2) `git mv` the sources that have none in `resources/`
  (`skills/setup/`, `skills/configure/`, `bin/sdlc-worktree`, `schemas/agent.json`), then delete root `defaults/`,
  `schemas/` and `canonical/` once their equality with `resources/` is shown; (3) the engine's lookups and the
  version reader; (4) the generator, the `make` targets, `Makefile` lint paths (`:7`, `:17-19`, `:23`),
  `scripts/scaffold-history.py:68`, `scripts/release.py`; regenerate; (5) CODEOWNERS (the human's step); (6) the docs
  (R-15) and ADR 0009's backlink. One pull request, merged with a merge commit (no rebase or squash, so the approval
  commits stay traceable).
- **Rollback:** `git revert -m 1 <merge sha>`, one commit: no data, no install-state field and no released file
  changes.
- **Watch:** `make check` green (the drift check; the 911-decision corpus replayed unchanged); `scripts/cold-start.py`
  before and after, under 25 ms (0032); `claude plugin validate .`; `scripts/smoke-install.py`'s install matrix;
  the wheel's file list against v0.7.4's (only the four additions); `git diff --stat main -- hooks bin skills agents
  templates .claude-plugin` empty after regeneration; `sdlc --version` from the wheel, the checkout and `make dev`.

## Open questions
- [x] Does the generated root plugin tree stay committed? **Decided (the human, 2026-12-27): yes, through 0.x**; a
  marketplace install copies the repository at its ref without running a build (R-12).
- [x] Which build step, and does `make check` fail on drift? **Decided (the human, 2026-12-27): one target generates
  the whole tree from `resources/` and `pyproject.toml`; `make check` runs a deterministic `--check` and fails on
  drift** (R-4, R-5).
- [x] Where does `sdlc --version` read the version? **Decided (the human, 2026-12-27):
  `importlib.metadata.version("zouj-ai-sdlc")` when installed, else the root `pyproject.toml` in a source checkout or
  under `make dev`; never `plugin.json`** (R-7).
- [x] What replaces `tests/test_packaging.py`'s byte-equal check? **Decided (the human, 2026-12-27): a drift check
  running the generator in `--check` mode (or into a temporary directory) against the committed root tree** (R-14).
- [x] Do `make dev` and the root `lib/` stay? **Decided (the human, 2026-12-27): unchanged; `lib/` is the engine
  source, only asset loading moves to `resources/`** (R-13).
- [x] Does `resources/` need an `agents/` layer? **Decided (the human, 2026-12-27): no; the root `skills/` and
  `agents/` are rendered directly from `resources/canonical/`** (R-3).
- [x] What does the compatibility lookup keep? **Decided (the human, 2026-12-27): only the hooks' engine path
  `$CLAUDE_PLUGIN_ROOT/lib`, until F6; the engine reads only its own package resources** (R-8, R-9).
- [x] Do `protected-paths`, `toolchain-paths` and CODEOWNERS change? **Decided (the human, 2026-12-27): updated for
  the moved paths in the same pull request, human-reviewed, without loosening protection** (R-11).
- [x] **Decided (the human, 2026-12-27): the recommendation below.** Where do the root files with no `resources/`
  source today live in `resources/`: the adapter-side skills
  `setup` and `configure` (next to `resources/skills/using-zouj-ai-sdlc/`?), `bin/sdlc-worktree` (next to
  `resources/bin/sdlc`?), and `plugin.json`'s non-version fields (a template in `resources/.claude-plugin/`?)? Adding
  them to `resources/` also ships them in the wheel (R-1). (the architect, with the human)
  **Recommendation:** `resources/skills/setup/` and `resources/skills/configure/`, beside `using-zouj-ai-sdlc/`. The
  mapping already names all three as adapter-side (`canonical/harnesses/claude-code.json:3-7`), so the generator
  copies them by the same rule. `resources/bin/sdlc-worktree` (mode 755) beside `resources/bin/sdlc`. `plugin.json`'s
  other fields stay in `resources/.claude-plugin/plugin.json` itself, which is byte-equal to the root copy today: the
  generator writes only its `version` value. That is one file, with the name the package already ships, and no
  template format to invent. Also found: `schemas/agent.json` is the one root schema with no `resources/` copy
  (`canonical.py:20`); move it to `resources/schemas/agent.json`. The wheel gains four small public files; the side
  effect on `agent_schema()` is in the flags.
- [x] **Decided (the human, 2026-12-27): the recommendation below, no version added.** `marketplace.json` names no
  version today (its plugin entry has `name`, `source`, `description`). Should F1 add
  a `version` field to check against `pyproject.toml`, or does the check only assert that none disagrees (R-6)? (the
  human)
  **Recommendation:** add none; the check only asserts that none disagrees. The generator's `--check` fails if the
  `zouj-ai-sdlc` entry (or `metadata`) names a version other than `pyproject.toml`'s (API contracts, 1). A hand-added
  field would be a second hand-edited version, against outcome 2 and R-6. The plugin's own `plugin.json` already
  carries the version. The check still meets ADR 0010's "checked against `pyproject.toml`", and it catches anyone who
  adds a version later.
- [x] **Decided (the human, 2026-12-27): the recommendation below, today's subset.** `resources/templates/` holds
  `bindings/`, which the root `templates/` lacks. Is the root `templates/` the whole
  `resources/templates/` (adding `templates/bindings/` to the plugin tree) or today's subset (`artifacts`, `docs`,
  `scaffold`, `stacks`)? (the architect)
  **Recommendation:** today's subset. ADR 0010 keeps the root `templates/` only for the plugin's readers (`/adr`,
  `/review`, `/retro`, `release-manager`), and none of them reads `bindings/`. `bindings/` holds the Codex and
  OpenCode launcher and plugin templates (`codex-hook.sh`, `opencode-plugin.ts`, …), which only `sdlc bind` renders,
  from the package. A second copy in the plugin tree would add launcher text where nothing reads it. It would also
  change what plugin users receive (R-16, AC-5). The cost is a four-name list in the generator.
- [x] **Decided (the human, 2026-12-27): the recommendation below, `.claude-plugin/plugin.json` as the checkout
  marker, and the protection identity outside answer 7 confirmed.** R-10: with root `defaults/` gone, how does a source checkout keep counting as its own plugin root for
  G-TOOL-01 and for the hook-feeding check (`guards/human_only.py:67`) without an asset lookup: another marker, or
  `CLAUDE_PLUGIN_ROOT` alone? Answer 7 confines `CLAUDE_PLUGIN_ROOT` to the engine path; confirm these protection
  uses are outside it. (the architect, with the human)
  **Recommendation:** replace the `defaults/` test with `.claude-plugin/plugin.json`, a regular file beside the engine's
  `lib/` (one `stat`). It is present in a checkout and in every marketplace plugin tree, and absent from a wheel. Keep
  the order `CLAUDE_PLUGIN_ROOT`, then that marker, then `resources/`, for the protection identity only (API
  contracts, 3): G-TOOL-01, the hook-feeding check, `_in_plugin`, `_holds_toolchain`, the printed commands and
  `resolve_ref`. Separately, the guard lists stop being read through `ToolCall.plugin_root` (`core/lists.py:334`) and
  come from the package (`core.lists.SHIPPED`). Installed plugins decide the same, because Claude Code always sets the
  variable. A checkout keeps counting as its own root, and a planted marker can no longer swap the rules. This
  **does fall outside answer 7's literal wording**: the protection identity still reads `CLAUDE_PLUGIN_ROOT`. It
  reads it as an identity, not as an asset lookup, and F2 replaces it with Contract 1's recorded-engine protection.
  Dropping it now would rewrite about 20 fixtures for a semantics F2 changes anyway (flags). The human confirms.
- [x] **Decided (the human, 2026-12-27): keep `medium`.** Risk: set `medium` (packaging and the guard lists' location move, no guard rule changes). Raise it to `high`
  if the human counts the protection lists and CODEOWNERS as security configuration needing the tech lead. (the human)
  **Recommendation:** keep `medium`. None of policy-compliance's high-risk triggers applies: no payments, no
  authentication, no personal-data schema, no data deletion, no cross-region transfer, no public API break. The one
  removed behavior is the undocumented `CLAUDE_PLUGIN_ROOT` asset override. No guard rule changes; the lists' bytes are
  the same, only where they are read from moves. A list that can't be read still fails closed (`G-FAIL-06`), and the
  911-decision corpus pins every decision. The security-sensitive parts are the marker, the identity split and the
  version reader. Each is narrow and test-pinned on three routes, and the protection lists need no entry change (only
  CODEOWNERS loses `/schemas/`). Raise it to `high` if you want the tech lead to review the G-TOOL-01 identity
  change, which ADR 0010 puts in F2's domain (F2 is specced at medium or higher).
