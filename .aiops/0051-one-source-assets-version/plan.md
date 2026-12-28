---
id: 0051
title: One source for the engine's assets and version
status: Approved
spec: ./spec.md
created: 2026-12-27
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-27T15:12:16Z
approved-via: prompt
approved-sha256: faa089a57731097f44c95ce878621e572d9b663a0e24a936847052e8e1cb422c
---

# Plan: One source for the engine's assets and version

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**Order, riskiest first, and green after every step.** Readers move before anything they read is deleted; the
generator and its drift check exist before the root tree becomes generated; the checkout marker lands before root
`defaults/` goes, so G-TOOL-01 never blocks the maintainer route.

1. **The version reader (S1).** It is self-contained and every later step relies on it. `plugin.json` still exists, so
   nothing else breaks.
2. **Asset reads from the package (S2, S3).** These are the riskiest steps, because they move where the guard lists and
   schemas are read from. S2 covers the engine's non-guard assets. S3 covers the guard lists through both readers
   (`machine.globs` and `core.lists.ListSet`), so the fixtures that inject faults into a plugin copy move in one step.
   Root `defaults/` still exists and is byte-equal, so every decision stays the same: the 911-decision corpus proves it
   at S3.
3. **The protection identity (S4).** The `.claude-plugin/plugin.json` marker replaces the `defaults/` test in
   `machine.py:27` and `adapters/claude_code.py:34`. It is proven on the three routes while `defaults/` still exists.
4. **Sources for the orphans (S5).** Then the generator (S6) and its version rows (S7), proven on temporary copies
   before the checkout's tree depends on them.
5. **Clean-up (S8, S9).** Every reader of the root copies is retargeted (S8). Then the root `defaults/`, `schemas/` and
   `canonical/` are deleted (S9) once a test shows nothing reads them.
6. **Last steps (S10 to S12).** CODEOWNERS as the human's step (S10), the docs (S11), and the final verification
   (S12).

**Baseline for "green" locally.** Before S1, record the local failures once:
`make test 2>&1 | grep -E '^(ERROR|FAIL):' | sort > <scratchpad>/baseline.txt`. Today these are the 18 environmental
failures: `test_packaging.PackageBuild` (13: no `build` module) and `test_smoke_install.SmokeScript` (5: no ensurepip
for `/usr/bin/python3` 3.14). After each step, the same command must give exactly that file (`diff` empty): no new
failure, and none of the 18 hidden behind a new error. Each step also runs its own test module by name. Two places
change only `PackageBuild` tests (S2 inverts `test_installed_binding_preserves_claude_plugin_root_compatibility`; S8
replaces the byte-equal asserts in `test_neutral_guidance`), so they are proven only by CI's `check` job. Each of them
also gets a local twin that needs no wheel (S2: `test_assets.py`; S8: the drift test). Also before S1, record the cold
start of `main`: `git archive main lib | tar -x -C <scratchpad>/main`, then
`python3 scripts/cold-start.py --runs 20 --lib <scratchpad>/main/lib` and the same for this checkout.

**Reuse.**
- `scripts/release.py:28-56`: the 3.9-safe pyproject reader. It moves into the package and keeps its behavior.
- `asset_resources.py:11-53`: already package-first. Only its `plugin_root` branch (`:16-19`) goes.
- `canonical.generated()` (`canonical.py:622-633`) and `load_mapping/validate(root)`, with `root` = the resources
  directory (they read `<root>/canonical/…`, `canonical.py:143-145`), so the renderer itself doesn't change.
- `scripts/canonical.py:33-61`: the stray and symlink rules and the `<path>: <what>. Procedure: …` lines.
- `PluginCopyCase` (`tests/test_shell_hooks.py:1141-1159`), `guard_corpus.Fixture`, the `PackageBuild` helpers
  (`tests/test_packaging.py:266-300`), and `scripts/cold-start.py`.

**Code sketches** (to be written in the steps, not now):

```python
# lib/sdlc_engine/version.py (new; imported lazily by cli.plugin_version, never by a hook module)
NAME = "zouj-ai-sdlc"
VERSION_RE = re.compile(r"[0-9][0-9A-Za-z.+!-]{0,63}")
MAX_PYPROJECT = 65536

class VersionError(ValueError): ...       # cli._print_version already catches ValueError (cli.py:1108-1118)

def read_pyproject(path, name=None):      # release.py's reader moved here: tomllib on 3.11+, else the [project]
    ...                                   # table's lines; lstat regular file, <= 64 KiB; `name` checked when given

def engine_version():                     # cached per process
    # 1. importlib.metadata.distribution(NAME), only if Path(dist.locate_file("sdlc_engine/__init__.py")).resolve()
    #    == Path(sdlc_engine.__file__).resolve(); PackageNotFoundError or a mismatch falls through
    # 2. read_pyproject(<parents[2] of this file>/pyproject.toml, name=NAME)
    # then VERSION_RE.fullmatch, else VersionError
```

```python
# lib/sdlc_engine/machine.py:24-30
ASSETS = Path(__file__).resolve().parent / "resources"          # every asset read by path
_SOURCE_ROOT = Path(__file__).resolve().parents[2]
PLUGIN_ROOT = (Path(os.environ["CLAUDE_PLUGIN_ROOT"]) if os.environ.get("CLAUDE_PLUGIN_ROOT")   # protection identity
               else _SOURCE_ROOT if (_SOURCE_ROOT / ".claude-plugin" / "plugin.json").is_file() else ASSETS)
SCHEMAS = {k: json.loads(asset_resources.read_text(f"schemas/{k}.json")) for k in KINDS}
# globs(): ASSETS / "defaults" / name, then the project's list (`:100`)
```

```python
# lib/sdlc_engine/core/lists.py
SHIPPED = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "resources", "defaults")
class ListSet:
    def __init__(self, shipped, project_root, deadline=DEADLINE): ...   # `shipped` is the directory of the lists
    # _source: read_list(os.path.join(self.shipped, name), name, required=True)
# core/rules/{files.py:41, read.py:77, bash.py:804, :845, tests.py:21-25, :47}: ListSet(SHIPPED, root)
```

```text
scripts/plugin-tree.py --write | --check [--root DIR]
  sources  DIR/lib/sdlc_engine/resources/**, DIR/pyproject.toml
  rows     .claude-plugin/plugin.json      ← resources/.claude-plugin/plugin.json, "version" set (S7)
           resources/.claude-plugin/plugin.json: its "version" value only (S7)
           hooks/*, bin/*                  ← resources/hooks/*, resources/bin/*      (bytes, mode 755|644)
           skills/<25 portable>, agents/*  ← canonical.generated(resources, mapping)
           skills/<adapter_skills>/**      ← resources/skills/<id>/**
           templates/{artifacts,docs,scaffold,stacks}/** ← resources/templates/<same>/**
  owned dirs (strays reported, never deleted) .claude-plugin/ (but marketplace.json, icon.png), hooks/, bin/,
           skills/, agents/, templates/
  ignored  __pycache__/, *.py[cod]; sorted POSIX order; modes compared as "755 if any x bit, else 644"
  check    marketplace.json: the zouj-ai-sdlc entry's and metadata's `version`, if present, equal pyproject's (S7)
```

`make plugin` runs `--write`. `make canonical` becomes an alias of it. `scripts/canonical.py` keeps only
`--validate` (R-4 lets the plan decide). `make check` runs `--check` through
`tests/test_plugin_tree.py::Checkout::test_committed_tree_in_sync` (spec contract 5).

**Guard message text stays.** The G-FAIL-06 procedure still says "they fix defaults/secret-paths in the plugin"
(`core/lists.py`, pinned by 17 corpus entries). Rewording it would change the recorded corpus, which R-16 and AC-5
forbid. The list is still called `defaults/secret-paths`; it now lives under the package. F2 can reword it.

**Stress-test decisions (the human, 2026-12-27).**
1. `machine.globs` skips a missing shipped list (it would fail open). F1 changes no guard behavior (R-16): S3's
   override test, S8's scan and the Codex/OpenCode package-list reads prove nothing reads the root `defaults/` before
   S9 deletes it. "Make `machine.globs` fail closed on a missing shipped list" is a follow-up for F2.
2. Rollback is a plain `git revert -m 1 <merge sha>`. A plugin cache that picked up the F1 tree behaves as a reverted
   `main` does: its hooks, `bin/` and templates are byte-equal to v0.7.4's, and nothing is released before the
   separate release intent.
3. The wheel route is proven in CI only: no local wheel build. The local twins (S1's fake dist-info, S4's
   site-packages copy, S2's override test) cover the logic, and CI's `check` job as a required status on `main`
   (spec flag 3) keeps the PR from merging until `PackageBuild` and `SmokeScript` pass there.

## Steps
- [x] **S1**: Add the one version reader, and use it in `sdlc --version` and the release check
  - Files: `lib/sdlc_engine/version.py` (create); `lib/sdlc_engine/cli.py` (modify `plugin_version`, `:544-545`, and
    `_print_version`'s docstring, `:1108`); `scripts/release.py` (modify: `pyproject_version` calls
    `version.read_pyproject(root / "pyproject.toml")` from `HERE/lib` and wraps its errors as `ReleaseError` with
    today's texts); `tests/test_version.py` (create)
  - Test first: `python3 -m unittest tests.test_version -v` is red (no module). It defines:
    - `Reader::test_project_table_only` (3.9 path with `tomllib` blocked, and 3.11+): comments, single quotes,
      `[tool.x] version` ignored, `name` checked only when given;
    - `Reader::test_refusals`: not a regular file, a symlink, over 64 KiB, another `name`, a version outside
      `VERSION_RE` (`1.0\nX`, `$(x)`, 65 chars), each a `VersionError`;
    - `Routes::test_checkout`: a temp copy of `lib/`, `bin/sdlc` and a `pyproject.toml` saying `9.8.6`, with
      `.claude-plugin/plugin.json` saying `0.0.1`; `bin/sdlc --version` prints `zouj-ai-sdlc 9.8.6`, so `plugin.json`
      is never read;
    - `Routes::test_plugin_route`: the same copy run with `CLAUDE_PLUGIN_ROOT` set to it (the `make dev` and
      marketplace route) prints `9.8.6`;
    - `Routes::test_installed_distribution`: `sdlc_engine/` copied into a temp `site/` with a
      `zouj_ai_sdlc-9.8.7.dist-info` (`METADATA`, `RECORD` naming `sdlc_engine/__init__.py`), run with `-I` and that
      `site/` on `sys.path`, prints `9.8.7`;
    - `Routes::test_foreign_distribution_ignored`: that dist-info on `sys.path` while the engine runs from the checkout
      copy prints the pyproject's `9.8.6` (contract 2, flag 2);
    - `Routes::test_unreadable_is_one_line`: no pyproject and no distribution gives exit 1 and one stderr line
      (`sdlc: cannot read the engine version (VersionError: …)`), with no traceback;
    - `Imports::test_hooks_never_import_metadata`: importing `adapters.claude_code`, `cli` and `guards` loads neither
      `importlib.metadata` nor `sdlc_engine.version`.
  - Green: the module and the two callers. `tests/test_release.py` passes unchanged (its fixture has `name = "x"`, so
    release passes no `name`). Run `tests.test_cli` (`test_version*`), `tests.test_release` and the baseline diff.
  - Covers: AC-3

- [x] **S2**: Read the engine's non-guard assets only from its own package
  - Files: `lib/sdlc_engine/asset_resources.py` (modify: remove `plugin_root` from `resource`, `read_text`,
    `read_bytes`, `is_file`, `:11-38`, and the "legacy" docstring, `:4`); `lib/sdlc_engine/machine.py` (modify: add
    `ASSETS`; `SCHEMAS` without `plugin_root`, `:30`; `PLUGIN_ROOT` keeps its meaning, the marker comes in S4);
    `lib/sdlc_engine/cli.py` (`TEMPLATES = ASSETS / "templates"`, `:36`; `_render`, `:221`; `rendered_template`,
    `:536`); `lib/sdlc_engine/rules.py` (`REGISTRY`, `DOCS` under `ASSETS`, `:11-12`); `lib/sdlc_engine/lifecycle.py`
    (`PARTS_FILE`, `:138`, and `HISTORY`, `:499`, under `ASSETS`; `:619` and `resolve_ref`, `:786`, keep
    `PLUGIN_ROOT`); `lib/sdlc_engine/bindings.py` (`:126`, `:134`; drop the `PLUGIN_ROOT` import, `:12`);
    `lib/sdlc_engine/projections.py` (`:677-679`, `:703`: a reader R-8's list misses; same change);
    `lib/sdlc_engine/canonical.py` (`packaged()` returns `asset_resources.resource("canonical")`, `:133-140`;
    `render_projection`, `:606-618`); `lib/sdlc_engine/cli_hooks.py` (`:16`); `lib/sdlc_engine/stacks.py`
    (`STACKS_DIR` under the package, without the `defaults/` test, `:27-29`; `preset`, `:380`);
    `lib/sdlc_engine/audit.py` (`_reason` reads `<package>/resources/defaults/rules` only, `:174-178`, still without
    importing `machine`: cold start); `tests/test_assets.py` (create); `tests/test_canonical.py`
    (`Packaged::test_resource_base` expects `ROOT/lib/sdlc_engine/resources/canonical`); `tests/test_shell_hooks.py`
    (`test_engine_guard_fails_closed_when_the_engine_cannot_load`, `:663`: break
    `plugin/lib/sdlc_engine/resources/schemas/intent.json`); `tests/test_packaging.py`
    (`test_installed_binding_preserves_claude_plugin_root_compatibility`, `:546`, inverted and renamed
    `test_installed_binding_ignores_claude_plugin_root`: the override text is absent, the packaged guidance is present)
  - Test first: `python3 -m unittest tests.test_assets -v` is red. It defines
    `PluginRootOverride::test_cli_assets_ignore_plugin_root`, which builds an "other plugin" tree in a temp directory
    (files written with the Write tool's content, not heredocs), with a `schemas/spec.json` requiring an extra
    section, `templates/artifacts/spec.md` marked `OVERRIDE`, `defaults/rules.md` and `defaults/rules` changed for
    `G-FAIL-05`, `defaults/harness-profiles.json` with `"guidance": "Plugin override"`,
    `skills/using-zouj-ai-sdlc/SKILL.md` changed, `defaults/scaffold-parts` and `templates/stacks/python.recipes`
    changed, and `canonical/` with one skill renamed. In a temp consumer repo it runs `ROOT/bin/sdlc` (python3 `-I`,
    `CLAUDECODE` and the other markers removed) for `validate`, `draft 0001 spec`, `why G-FAIL-05`, `bind codex`,
    `hook session-start`, `init --dry-run`, `setup --stack python --dry-run` and `bind claude --dry-run`: first
    without `CLAUDE_PLUGIN_ROOT`, then with it pointing at that tree. Status, stdout, stderr and written files must be
    equal (tmp paths normalised). Today they differ (red). Also `Api::test_no_plugin_root_parameter`:
    `asset_resources.read_text("schemas/spec.json", plugin_root=x)` raises `TypeError`, and
    `grep -rn "plugin_root=PLUGIN_ROOT\|plugin_root=bindings" lib/` finds nothing.
  - Green: the edits above. Root `defaults/`, `schemas/` and `canonical/` still exist with the same bytes, so nothing
    else changes. Run `tests.test_assets`, `tests.test_canonical`, `tests.test_bindings`, `tests.test_projections`,
    `tests.test_lifecycle`, `tests.test_rules`, `tests.test_stacks`, `tests.test_audit`, `tests.test_shell_hooks`,
    then the baseline diff.
  - Covers: AC-4, AC-5

- [x] **S3**: Read the shipped guard lists only from the package, through both readers
  - Files: `lib/sdlc_engine/core/lists.py` (add `SHIPPED`; rename `ListSet`'s first parameter to `shipped`, the
    directory of the lists, `:323-334`; module docstring); `lib/sdlc_engine/core/rules/files.py` (`:41`),
    `read.py` (`:77`), `bash.py` (`:804`, `:845`), `tests.py` (`:21-25`, `:47`): `ListSet(SHIPPED, root)`;
    `lib/sdlc_engine/secret_scan.py` (remove `_SOURCE_ROOT`, `_PACKAGE_ROOT`, `PLUGIN_ROOT`, `:26-29`;
    `patterns()` uses `SHIPPED`, `:69`); `lib/sdlc_engine/machine.py` (`globs()` reads `ASSETS / "defaults" / name`,
    `:100`); `tests/test_core.py` (the `ListSet(str(self.plugin), …)` sites, `:150`, `:240`, `:336`, `:360`, `:407`,
    `:845`, `:1687-1694`, pass `self.plugin / "defaults"`); `tests/record_lib_sh.py` (`:656-658`, the same);
    `tests/test_shell_hooks.py` (`PluginCopyCase`, `:1141-1159`: copy `hooks` and `lib` only, and add
    `self.shipped = self.plugin / "lib/sdlc_engine/resources/defaults"`; every fault injected into
    `self.plugin / "defaults"` (`:1446`, `:2300`, `:2393`, `:2414`, `:2431`, `:2679`, `:2696`) goes to
    `self.shipped`); `tests/test_assets.py`; `tests/test_canonical.py` and `tests/test_projections.py` (the
    0051 entries of the boundary allowlists: see below)
  - Test first: `python3 -m unittest tests.test_assets.PluginRootOverride.test_guards_ignore_plugin_root -v` is red.
    With the other-plugin tree's `defaults/secret-paths` reduced to a comment, `protected-paths` and
    `toolchain-paths` emptied, and `test-paths` changed, it runs `claude_code.main` (`read`, `files`, `bash`, `tests`
    with the lock on) and `hooks/engine.sh pre-edit` and `pre-bash` from the checkout, with and without
    `CLAUDE_PLUGIN_ROOT` pointing at it. The cases are `Read .env`, `Write .aiops/config.json`, `echo x > ~/bin/t`,
    `cat .env` and a test-path Write under the lock, and status and stderr must be equal. Today the override lets
    `.env` through (red). Also `tests/test_core.py::…::test_core_reads_no_harness_shape` (`:112`, no module under
    `core/` reads the environment) still passes with `SHIPPED`.
  - Boundary allowlists (approved with this plan, as 0039 and 0048 did):
    - `tests/test_canonical.py::Boundaries::test_protected_paths_untouched` gains
      `:(exclude)lib/sdlc_engine/core/lists.py` and `:(exclude)lib/sdlc_engine/core/rules/{bash,files,read,tests}.py`
      (one entry each, comment `# 0051 S3: the shipped lists from the package`);
    - `tests/test_projections.py::Boundaries` gains `ALLOWED_0051` with those five paths.
  - Green: the full corpus replays unchanged: `tests.test_core_parity`, `tests.test_core` (corpus at `:2907`),
    `tests.test_guards` (`:6177`) and `tests.test_conformance`. Also `tests.test_shell_hooks`, `tests.test_assets`,
    then the baseline diff.
  - Covers: AC-4, AC-5

- [x] **S4**: Mark a source checkout by `.claude-plugin/plugin.json`, not by `defaults/`, for the protection identity
  - Files: `lib/sdlc_engine/machine.py` (`PLUGIN_ROOT`, `:26-28`, as in the Approach sketch);
    `lib/sdlc_engine/adapters/claude_code.py` (`PLUGIN_ROOT`, `:32-34`:
    `os.path.isfile(os.path.join(_SOURCE_ROOT, ".claude-plugin", "plugin.json"))`; `:141` and `:179` unchanged, so
    `CLAUDE_PLUGIN_ROOT` stays first: flag 1); `tests/test_assets.py`
  - Test first: `python3 -m unittest tests.test_assets.ProtectionIdentity -v` is red on the checkout route. The tests
    build three trees in a temp directory:
    - `test_checkout_route`: a git repo holding a copy of `lib/`, `hooks/`, `bin/` and `.claude-plugin/plugin.json`,
      but no `defaults/`, as the project, `CLAUDE_PLUGIN_ROOT` unset. Its `hooks/guard-files.sh` and the gate guard
      allow `Write lib/sdlc_engine/resources/defaults/rules`; today that is G-TOOL-01 (red).
      `bash hooks/engine.sh prompt` from it is still refused by G-GATE-07.
    - `test_plugin_route`: the same tree outside the project with `CLAUDE_PLUGIN_ROOT` set. A Write to its `lib/…` and
      `lib/sdlc_engine/resources/…` is G-TOOL-01, and its `hooks/engine.sh` (and a byte copy) is G-GATE-07. This is
      unchanged and passes before and after.
    - `test_wheel_route`: only `sdlc_engine/` copied into `site/`, with no marker beside it. `machine.PLUGIN_ROOT` and
      `claude_code.PLUGIN_ROOT` are `site/sdlc_engine/resources`, a Write there is G-TOOL-01, and
      `resources/hooks/engine.sh` is the hook-feeding reference.
    - `test_marker_is_not_an_asset_lookup`: a planted `.claude-plugin/plugin.json` beside a copy whose
      `lib/…/resources/defaults/secret-paths` is intact still blocks `Read .env`.
  - Green: the two marker lines. The `tests.test_shell_hooks` plugin fixtures (`:232`, `:723`) and
    `tests.test_core.py:1278` pass unchanged, because they set `CLAUDE_PLUGIN_ROOT` or `plugin_root`. Run
    `tests.test_assets`, `tests.test_core`, `tests.test_guards` (`human_only`, `commands._in_plugin`,
    `paths._holds_toolchain`), `tests.test_shell_hooks`, then the baseline diff.
  - Covers: AC-5

- [x] **S5**: Give every root file a source under `resources/`
  - Files: copied (the root copies stay until S6 generates them): `skills/setup/SKILL.md` to
    `lib/sdlc_engine/resources/skills/setup/SKILL.md`, `skills/configure/SKILL.md` to
    `lib/sdlc_engine/resources/skills/configure/SKILL.md`, `bin/sdlc-worktree` to
    `lib/sdlc_engine/resources/bin/sdlc-worktree` (mode 755), `schemas/agent.json` to
    `lib/sdlc_engine/resources/schemas/agent.json` (all created); `lib/sdlc_engine/canonical.py` (`SCHEMA` under the
    package's `resources/schemas/agent.json`, `:20`, and the `agent_schema` docstring, `:125-130`);
    `tests/test_plugin_tree.py` (create); `tests/test_packaging.py` (the expected wheel names, `:332-336`, gain the
    four files); `tests/test_canonical.py` (`test_resources_only_canonical_added` accepts the four `A` rows and
    `test_protected_paths_untouched` excludes them, comment `# 0051 S5: open question 1`)
  - Test first: `python3 -m unittest tests.test_plugin_tree.Inventory -v` is red.
    `Inventory::test_every_root_file_has_one_source` lists the tracked files under `.claude-plugin/`, `hooks/`,
    `bin/`, `skills/`, `agents/` and `templates/`. Each must have exactly one source: a `resources/` file with the same
    bytes, or a canonical rendering (`skills/<portable>`, `agents/*`). Only `marketplace.json` and `icon.png` are
    exempt. Today `skills/setup/SKILL.md`, `skills/configure/SKILL.md` and `bin/sdlc-worktree` have none (red), and
    `Inventory::test_agent_schema_packaged` fails because `resources/schemas/agent.json` is missing.
  - Green: the copies and `SCHEMA`. `canonical.agent_schema()` now finds the schema in an installed engine, which is
    only stricter (spec flag). `tests.test_canonical` (`Packaged::test_packaged_loads_without_schema` still mocks
    `SCHEMA`) and `tests.test_projections` must pass, then the baseline diff. The wheel's names are proven in CI
    (`PackageBuild`).
  - Covers: AC-1, AC-5

- [x] **S6**: Add the generator, `make plugin`, and the drift check `make check` runs
  - Files: `scripts/plugin-tree.py` (create: rows, strays, modes and `--root`, as in the Approach; `plugin.json` is a
    byte copy until S7); `Makefile` (`plugin:` target and `## …` help, `canonical: plugin` alias, `.PHONY`);
    `tests/test_plugin_tree.py`; `tests/test_canonical.py` (`Script::test_make_target` expects
    `scripts/plugin-tree.py --write` under `plugin:` and `canonical: plugin`)
  - Test first: `python3 -m unittest tests.test_plugin_tree -v` is red (no script). `Script` runs the script on a temp
    copy of `lib/`, `pyproject.toml`, `.claude-plugin/`, `hooks/`, `bin/`, `skills/`, `agents/` and `templates/`:
    - `test_check_in_sync`: exit 0 and `plugin-tree: <N> generated files in sync`;
    - `test_hand_edit_named`: an edit to `skills/plan/SKILL.md`, `hooks/guard-read.sh` or
      `templates/scaffold/CLAUDE.md` makes `--check` exit 1, naming the file, `differs from
      lib/sdlc_engine/resources/<source>` and the procedure, and writing nothing (snapshot equal). `--write` restores
      the bytes, and a second `--write` says `nothing to write`;
    - `test_source_change_propagates`: an edit under `resources/defaults/…` changes no generated file. An edit to
      `resources/hooks/engine.sh` or `resources/canonical/skills/plan/SKILL.md` is reported by `--check` and written
      by `--write` (AC-1);
    - `test_missing_and_mode`: a deleted `agents/verifier.md` is `missing`. `chmod 644 hooks/engine.sh` gives `mode is
      644, its source's is 755`, and `--write` sets 755;
    - `test_strays_never_deleted`: a file under `templates/bindings/`, `skills/rogue/`, `skills/setup/notes.md`
      (stricter than 0036: adapter skills are copied now), `.claude-plugin/extra.json`, and a symlink under `agents/`
      are each reported. `--write` keeps them and exits 1. `marketplace.json` and `icon.png` are never reported,
      written or deleted;
    - `test_no_write_through_symlink`: `hooks/` as a link to an outside directory is refused, and nothing is written
      outside the root;
    - `test_deterministic`: two `--write` runs on fresh copies give byte-equal trees. With `os.scandir` and
      `Path.iterdir` patched to reverse their order (run in-process), the output is the same (the WSL/CI lesson);
    - `test_ignores_bytecode`: a `__pycache__/x.pyc` under `resources/templates/scaffold/scripts/` is neither copied
      nor reported.
    And `Checkout::test_committed_tree_in_sync` runs `--check` on this checkout (the drift check `make check` runs).
  - Green: the script, using `canonical.generated(resources, canonical.load_mapping(resources))` for the rendering.
    Root `canonical/` still exists but is no longer read by the generator. The old `scripts/canonical.py --check` tests
    still pass until S8 because the two copies are byte-equal. Run `tests.test_plugin_tree`, `tests.test_canonical`,
    `make plugin` (expect `nothing to write`), then the baseline diff.
  - Covers: AC-1, AC-2

- [x] **S7**: Generate both `plugin.json` versions from `pyproject.toml`, and check `marketplace.json`
  - Files: `scripts/plugin-tree.py` (the version rows: set the single top-level `"version"` value of
    `resources/.claude-plugin/plugin.json` and of the root copy to `version.read_pyproject(DIR/pyproject.toml,
    name="zouj-ai-sdlc")`. A source with no such key, or with more than one, is a problem. Add the marketplace
    check); `tests/test_plugin_tree.py`
  - Test first: `python3 -m unittest tests.test_plugin_tree.Version -v` is red.
    - `test_version_drift`: in the temp copy, `pyproject.toml` set to `9.8.5`. `--check` exits 1 with
      `.claude-plugin/plugin.json: version says 0.7.4, pyproject.toml says 9.8.5. Procedure: edit
      lib/sdlc_engine/resources/.claude-plugin/plugin.json (the version: pyproject.toml), then run \`make plugin\`.`
      and the same for the resources copy. `--write` sets both, and only their version bytes change (diff of the
      files). `sdlc --version` from the copy then prints `9.8.5`, and `scripts/release.py check-version v9.8.5
      --root <copy>` exits 0 (AC-3);
    - `test_marketplace_version`: a `version` (or `metadata.version`) of `0.0.1` in `marketplace.json` makes
      `--check` exit 1 with the spec's line, and `--write` leaves the file's bytes unchanged. No version field passes;
    - `test_invalid_version_refused`: `version = "1.0 $(x)"` in pyproject gives exit 1, nothing written.
  - Green: the rows. On the checkout, `make plugin` says `nothing to write` (both files already say 0.7.4). Run
    `tests.test_plugin_tree`, `tests.test_release`, `tests.test_cli` (`:1783-1787`, the two copies equal), then the
    baseline diff.
  - Covers: AC-2, AC-3

- [x] **S8**: Point every reader of the root `defaults/`, `schemas/` and `canonical/` at `resources/`
  - Files:
    - `Makefile`: `SHELLS` from `lib/sdlc_engine/resources/hooks/*.sh` and `resources/bin/sdlc-worktree` (`:7`); the
      JSON check reads `lib/sdlc_engine/resources/hooks/hooks.json`, `resources/.claude-plugin/plugin.json`,
      `resources/schemas/*.json` and `.claude-plugin/marketplace.json` (`:19`); ruff on
      `lib/sdlc_engine/resources/bin/sdlc` (`:18`); typecheck of the scaffold scripts from `resources/templates/`
      (`:23`).
    - `scripts/scaffold-history.py`: the working tree's scaffold and stacks are read from `resources/templates/`, the
      target is `lib/sdlc_engine/resources/defaults/scaffold-history.json` (`:68`), and the docstring is updated.
      Tags keep reading `templates/` at their tag.
    - `scripts/canonical.py`: `--validate` only, on `lib/sdlc_engine/resources/` (`--check`/`--write`, `PACKAGED`,
      `packaged_copy` and `drift` go; R-4).
    - The tests that read a root copy, each moved to its `lib/sdlc_engine/resources/…` path:
      - `test_rules.py` (`:23`, `:353`);
      - `test_cli.py` (`self.text("defaults/…")`, `:1836-2370`);
      - `test_codex_protection.py` (`:16-17`) and `test_opencode_protection.py` (`:38-39`, `:64-65`): the
        "both copies" asserts become one read of the package list;
      - `test_codex_round1.py` (`:189`): the package list only;
      - `test_lifecycle.py` (`:104`): the plugin copy without `defaults`, `schemas` and `canonical`;
      - `test_core.py` (`:472`, `:640`, `:1619`): `copytree` from `resources/defaults`;
      - `test_shell_hooks.py` (`:231`): a copy of `lib` only;
      - `record_lib_sh.py` (`:825`);
      - `test_canonical.py`: `ROOT / "canonical"` at `:219`, `:654`, `:772`, `:1095-1096`, the `ClaudeTree` and
        `Script` setups, `ROOT / "schemas"`. The `Script`, `Residual0036Script` and `PackagedScript` classes become
        `--validate` tests; their check and write cases now live in `test_plugin_tree.Script`;
      - `test_packaging.py`: `test_runtime_assets_use_package_traversables` (`:61-81`) compares the generated root
        names only (`hooks/engine.sh`, `bin/sdlc`, `.claude-plugin/plugin.json`, `templates/…`,
        `skills/using-zouj-ai-sdlc/SKILL.md`); `CanonicalPackaged` (`:169-179`) is removed (the drift test replaces
        it); `test_neutral_guidance`'s byte-equal asserts (`:219`, `:227-228`) compare against the package only.
  - Test first: `python3 -m unittest tests.test_plugin_tree.NoRootCopies.test_nothing_reads_root_copies -v` is red. It
    scans `Makefile`, `scripts/*.py` and `tests/*.py` for a path that starts with `defaults/`, `schemas/` or
    `canonical/` (also as `ROOT / "defaults"`, `ROOT / "schemas"`, `ROOT / "canonical"`), apart from the ones under
    `lib/sdlc_engine/resources/` and in fixture strings that model a separate plugin. Today it lists about 40 hits.
  - Green: every hit retargeted. `scripts/scaffold-history.py --check` passes and `make lint` and `make typecheck`
    pass. Run `tests.test_plugin_tree`, `tests.test_canonical`, `tests.test_rules`, `tests.test_cli`,
    `tests.test_lifecycle`, `tests.test_core`, `tests.test_shell_hooks`, then the baseline diff.
  - Covers: AC-1, AC-5

- [x] **S9**: Remove the root `defaults/`, `schemas/` and `canonical/`
  - Files: `defaults/` (delete: 9 files), `schemas/` (delete: 5 files), `canonical/` (delete: 41 files), by
    `git rm -r`; `tests/test_plugin_tree.py`
  - Test first: `python3 -m unittest tests.test_plugin_tree.NoRootCopies.test_root_copies_removed -v` is red (the
    three directories exist). Before deleting, the equality proof runs once and must print nothing:
    `diff -r -x __pycache__ <dir> lib/sdlc_engine/resources/<dir>` for each of the three, apart from
    `Only in lib/sdlc_engine/resources/defaults: harness-profiles.json`.
  - Green: the deletion. `make plugin` says `nothing to write`, and
    `git diff --stat main -- hooks bin skills agents templates .claude-plugin` is empty. The full `make test` gives
    the baseline exactly, and `make lint`, `make typecheck` and `make validate` pass. Run `bin/sdlc status` and
    `bin/sdlc validate 0051` from the checkout. `tests.test_assets.ProtectionIdentity.test_checkout_route` now also
    runs against this checkout itself: `claude_code.PLUGIN_ROOT == ROOT`, so a Write under
    `lib/sdlc_engine/resources/` is allowed.
  - Covers: AC-1, AC-5

- [x] **S10**: Update CODEOWNERS for the moved paths (the human's step) and pin it
  - Files: `tests/test_plugin_tree.py` (agent); `.github/CODEOWNERS` (**the human**, from their own terminal or
    editor: it is human-owned, so the agent doesn't write it)
  - Test first: `python3 -m unittest tests.test_plugin_tree.Ownership -v` is red:
    - `test_codeowners_paths_exist`: every path line in `.github/CODEOWNERS` names a path that exists. `/schemas/`
      doesn't, so the test is red;
    - `test_protection_lists_unchanged`: `resources/defaults/protected-paths` and `toolchain-paths` are byte-equal to
      `main`'s package copies (R-11: no entry needs remapping).
  - The human's exact change to `.github/CODEOWNERS`: delete line 4 (`/schemas/           @zoujagger`) and add
    these lines after `/lib/` (documentation only, since `*` already covers them; nothing is loosened):
    ```
    /lib/sdlc_engine/resources/ @zoujagger   # the one source of the engine's assets (0051)
    /.claude-plugin/    @zoujagger   # generated plugin.json; marketplace.json and icon.png hand-edited
    /bin/               @zoujagger   # generated from lib/sdlc_engine/resources/bin/
    /skills/            @zoujagger   # generated
    /agents/            @zoujagger   # generated
    /templates/         @zoujagger   # generated
    ```
    The agent stops at this step, prints the change and waits. The human commits it on the branch. Then the test is
    green.
  - Covers: AC-5

- [x] **S11**: Update the docs that name the layout, and add ADR 0009's backlink
  - Files: `CLAUDE.md` (the Layout line, `:11`, says `lib/sdlc_engine/resources/` holds
    `{defaults,schemas,canonical,hooks,bin,skills,templates}` and that the root plugin tree is generated by
    `make plugin`; the Commands line gains `make plugin`); `CONTRIBUTING.md` (`:14-28`, "Skills and agents": sources
    in `lib/sdlc_engine/resources/canonical/`, adapter skills in `resources/skills/`, `make plugin`, with
    `make canonical` as an alias; `:34`, the scaffold-history path; `:42-44`, the release bump is `pyproject.toml`,
    then `make plugin`); `docs/state-machine.md` (`:65`, `lib/sdlc_engine/resources/schemas/…`);
    `docs/architecture.md` (the module-map rows for `schema.py`, `rules.py`, `lifecycle.py` and `canonical.py`; the
    "Canonical skills" and "Projection mappings" design choices; the distribution table's F1 rows marked as done in
    0051; the F1 sentence in "Canonical skills"); `docs/adr/0009-canonical-sources-and-harness-mappings.md` (one line
    under the header: `- Location amended by: [ADR 0010](0010-unified-distribution-model.md) (F1, intent 0051): the
    sources live in lib/sdlc_engine/resources/canonical/; the rules here are unchanged.`, nothing else, per ADR 0001);
    `README.md` (`:79`, the one Markdown link to a removed file, `defaults/rules.md`, now
    `lib/sdlc_engine/resources/defaults/rules.md`; README's plugin-route wording stays, F5); `tests/test_docs.py`
  - Test first: `python3 -m unittest tests.test_docs.Layout0051 -v` is red. It checks four things:
    - CLAUDE.md's Layout line names `lib/sdlc_engine/resources/` and `make plugin`, and no root `schemas/` or
      `defaults/` entry;
    - `docs/state-machine.md` names `resources/schemas/`;
    - ADR 0009 has the backlink line and its Decision section is byte-equal to `main`'s;
    - no Markdown link in `README.md`, `CONTRIBUTING.md`, `CLAUDE.md` or `docs/**/*.md` points at a file that doesn't
      exist.
    The existing doc tests must also stay green: `test_canonical.Boundaries.test_documented` and
    `test_projection_docs` (`canonical/`, `make canonical`, `canonical/harnesses/`, `resources/canonical/`), and
    `test_cli` and `test_docs`.
  - Green: the doc edits, then the baseline diff.
  - Covers: AC-1, AC-5

- [x] **S12**: Verify the whole change on every route
  - Files: none (a failure goes back to its step, with a Deviation log row)
  - Test first: the checks below, with their results recorded in `pr.md`:
    1. `make check` gives the baseline exactly. CI's `check` job is green with all of `PackageBuild` and
       `SmokeScript`, and `claude plugin validate .` passes.
    2. `python3 scripts/cold-start.py --runs 20` against this checkout and against `main`'s `lib/`, back to back:
       (a) stays under 25 ms and within 1 ms of `main`.
    3. `git diff --stat main -- hooks bin skills agents templates .claude-plugin` is empty, and the guard corpus
       fixture is untouched (`git diff main -- tests/fixtures/guard-corpus.json` is empty).
    4. `sdlc init` bytes: in two temp repos, `init --with all` from `main`'s `bin/sdlc` (a `git archive` copy) and
       from this checkout give the same tree (`diff -r`).
    5. `sdlc --version` prints `zouj-ai-sdlc 0.7.4` on three routes: the checkout's `bin/sdlc`, with
       `CLAUDE_PLUGIN_ROOT=$PWD` (the `make dev` route), and from the wheel (CI's
       `test_installed_console_script_prints_the_version`).
    6. The wheel's file list against v0.7.4's has only the four additions (CI, `test_packaging.py:332-336`).
    7. A marketplace-shaped copy (`git archive HEAD` into a temp directory, run with `CLAUDE_PLUGIN_ROOT` set to it)
       can do three things: its `hooks/guard-read.sh` blocks `Read .env`; the `templates/artifacts/`,
       `templates/docs/` and `templates/scaffold/` paths the `/adr`, `/review`, `/retro` skills and `release-manager`
       read (`grep -rho '${CLAUDE_PLUGIN_ROOT}/templates/[^ )`]*' skills agents`) all exist; and
       `bin/sdlc --version` prints 0.7.4.
    8. A Codex-bound and an OpenCode-bound temp repo (`sdlc bind codex|opencode` with `ZOUJ_SDLC_LIB` on the
       checkout) block `cat .env` through `.codex/sdlc-hook.sh` and `.opencode/sdlc-hook.sh` (`tests.test_codex_*`
       and `tests.test_opencode_*` in the suite cover the same).
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A shipped list is read from nowhere: `machine.globs` skips a missing file silently (`machine.py:99-101`), so a missed lookup after S9 would mean "no protected paths" instead of a block | medium | the gate guard fails open on protected paths | S3 moves `globs` to `ASSETS` while root `defaults/` still exists; S3's override test proves the package list is the one read; S8's scan and S9's full suite run before the deletion is kept; `test_codex_protection` and `test_opencode_protection` then read the package list |
| G-TOOL-01 blocks the maintainer's own edits once `defaults/` is gone (Codex or OpenCode in this repo, the tests) | medium | a broken maintainer route | the marker lands in S4, proven on a tree with no `defaults/`, before S9; S9 reruns `test_checkout_route` against the checkout itself |
| The guard corpus changes (a decision or message) | low | AC-5 fails; silent behaviour change | the list bytes are the same, only the reader's directory moves; the G-FAIL-06 text stays as is; S3 replays the 911 entries and S12 checks the fixture is untouched |
| Fault-injection tests keep passing for the wrong reason (writing a fault into `plugin/defaults/`, which nothing reads any more) | medium | a weaker test suite that stays green | S3 points every injection site at `self.shipped`, and each test's control case (list readable → allow) and fault case (→ G-FAIL-06) both still assert; S8's scan refuses `plugin / "defaults"` outside fixtures that model a separate plugin |
| The generator differs between WSL and CI (listing order, file modes, `core.fileMode`) | medium | `make check` fails on CI only | sorted order and normalised modes; `test_deterministic` reverses the listing order; modes compared as 755 or 644, the two git knows |
| A hand edit to the root tree ships to marketplace users (a supply-chain surface) | low | code users run that the source doesn't show | the drift check in `make check` (CI `check`, a required status by the human's decision, flag 3); no symlinks are written or followed |
| The version fallback reads a foreign or planted value | low | a wrong `ZOUJ_SDLC_REF` in scaffolded CI files | the metadata is used only if it owns the running files; `pyproject.toml` only at the engine's own source root, with the name checked, at most 64 KiB, and the version matching `VERSION_RE` (S1 tests) |
| The cold start grows (`importlib.metadata` is slow, about 10 ms) | low | slower hooks | it is imported only inside `engine_version()`; S1's import test and S12's measurement |
| The boundary tests (`test_canonical`, `test_projections`) need new allowlist entries, which could be widened by accident | low | a later intent's protected-file change slips through | each entry names one file, is added in the step that changes that file (S3, S5), and is listed here; the reviewer checks them against this plan |
| A release or bump procedure still edits `plugin.json` by hand | medium | drift, caught by `make check` | CONTRIBUTING's release steps say `pyproject.toml` then `make plugin` (S11); `release.py check-version` still checks all three |
| Rollback | low | none | one PR, merged with a merge commit; `git revert -m 1 <merge>` restores the root copies and the old lookups (nothing released, no install-state field) |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_plugin_tree.py::Script::test_source_change_propagates`, `::Inventory::test_every_root_file_has_one_source`, `::NoRootCopies::test_root_copies_removed`, `::NoRootCopies::test_nothing_reads_root_copies` | integration | an edit in `resources/` reaches the root through `make plugin`; every root file has one source; no root `defaults/`, `schemas/` or `canonical/` remains or is read |
| AC-2 | `tests/test_plugin_tree.py::Script::test_hand_edit_named`, `::test_missing_and_mode`, `::test_strays_never_deleted`, `::test_deterministic`, `::Version::test_version_drift`, `::Checkout::test_committed_tree_in_sync` | integration | `--check` (run by `make check`) fails naming each drifted file and the procedure, and passes after `make plugin` |
| AC-3 | `tests/test_version.py::Routes::test_checkout`, `::test_plugin_route`, `::test_installed_distribution`, `::test_foreign_distribution_ignored`, `tests/test_plugin_tree.py::Version::test_version_drift`, `tests/test_packaging.py::PackageBuild::test_installed_console_script_prints_the_version` (CI) | integration | the version comes from `pyproject.toml` only, is the same on the checkout, plugin and wheel routes, and lands in both `plugin.json` files |
| AC-4 | `tests/test_assets.py::PluginRootOverride::test_cli_assets_ignore_plugin_root`, `::test_guards_ignore_plugin_root`, `tests/test_packaging.py::PackageBuild::test_installed_binding_ignores_claude_plugin_root` (CI) | integration | a `CLAUDE_PLUGIN_ROOT` tree with different assets changes no validation, CLI output or guard decision |
| AC-5 | `tests/test_core_parity.py` (all), `tests/test_conformance.py`, `tests/test_assets.py::ProtectionIdentity` (checkout, plugin, wheel routes), `tests/test_plugin_tree.py::Ownership`, `tests/test_docs.py::Layout0051`, S12 checks 4, 7, 8 and `make validate` | integration, e2e | the corpus is unchanged, G-TOOL-01 and G-GATE-07 behave as before on every route, the plugin's templates exist, `sdlc init` gives the same bytes, and the plugin still validates |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-27 | S1 | `tests/test_lifecycle.py` (not in S1's Files): `ScaffoldBytecode.setUp` also copies `pyproject.toml` into its plugin copy; `scripts/release.py` imports the reader inside `pyproject_version`, not at module top | The plugin-copy fixture lacked the file that is now the version's only source (a real plugin install copies the whole repo, `pyproject.toml` included), so 3 of its tests failed on `sdlc init`; `tests/test_release.py`'s workflow test copies `release.py` alone, so a top-level import broke its `notes` step, which needs no engine | this commit |
| 2026-12-27 | S2 | `Api::test_no_plugin_root_parameter` greps `asset_resources\.[a-z_]+\(.*plugin_root\|plugin_root=(bindings\|cli)\.` instead of the plan's `plugin_root=PLUGIN_ROOT\|plugin_root=bindings`; `PluginRootOverride` also runs a real `init`, `validate` after the draft and `init --with review --dry-run`, normalises ISO timestamps (install-state's `updated_at`) and the plugin-root path in command hints; `stacks.py` drops its local `_SOURCE_ROOT`/`PLUGIN_ROOT` (no other reader) | The plan's pattern also matches `lifecycle.resolve_ref(plugin_root=PLUGIN_ROOT, …)`, which the step keeps (the ref pin, not an asset); `draft` needs an initialized repo with an approved intent, and the extra `validate` and `--with review` make the schema and `scaffold-parts` overrides observable; the timestamp and the `PLUGIN_ROOT/bin/sdlc` hints differ between any two runs, not by asset | this commit |
| 2026-12-27 | S3 | `test_guards_ignore_plugin_root` builds its own tree (`other_lists_plugin`: also `readonly-exempt` emptied, and `bin/` linked to the checkout's so `engine.sh` runs with `CLAUDE_PLUGIN_ROOT` set) and repo (`guard_fixture`: a copy of the class's base, `.env`, the test lock, `~/.ssh/`), and runs 14 cases: the plan's five plus `Grep ~`, `Write governance/…` and `~/.zshrc` (guard-files), `echo x > ~/.zshrc` (guard-bash), and `engine.sh pre-edit docs/x.md`, `pre-edit ~/.zshrc`, `pre-bash` of `~/.zshrc`, `~/bin/t` and `governance/…`; each also asserts the package's status. `core/rules/tests.py`'s lazy wrapper is `ListSet(root)`, importing `SHIPPED` on use, not `ListSet(SHIPPED, root)` at the call site; `secret_scan.py` drops its now unused `pathlib` import; `lists.py`'s docstring says "a plugin root", not the variable's name | guard-bash allows `echo x > ~/bin/t` with either list (the gate guard judges that write), so the case also runs through `engine.sh pre-bash`, and the extra cases make each list `machine.globs` reads (protected, toolchain, readonly-exempt) observable; importing `SHIPPED` at the top of `tests.py` would load the list code with the lock off (0023 S7, R-12); `test_core_reads_no_harness_shape` refuses any `CLAUDE_` string under `core/` | this commit |
| 2026-12-27 | S4 | `ProtectionIdentity`'s projects are initialized repos with `{"lock_when_idle": false}` in `.aiops/config.json` (no active intent), so only the identity decides a Write; the plugin route's byte copy of `engine.sh` sits inside the project (`tools/engine.sh`); the wheel route drives the gate guard through `cli.main(["hook", …])` and the adapter through `claude_code.main` with `site/` on `sys.path` (a wheel has no `bin/sdlc` beside it); the adapter's marker test is a named `_CHECKOUT` line, not inlined into `PLUGIN_ROOT` | the gate guard is dormant without `.aiops/` and the idle lock would block the Write the checkout route must allow; the line stays under the 120-column limit | this commit |
| 2026-12-27 | S5 | The four copies into `lib/sdlc_engine/resources/` (`skills/setup/SKILL.md`, `skills/configure/SKILL.md`, `bin/sdlc-worktree` mode 755, `schemas/agent.json`) were made by the human in their own terminal: the installed 0.7.4 plugin's pre-bash guard refused every agent `cp` into `lib/sdlc_engine/` as G-GATE-07 (the same `cp` elsewhere passed), a false positive that reads the `sdlc_engine` path as an engine command; not worked around. Follow-up for F2: G-GATE-07 refuses ordinary shell writes into `lib/sdlc_engine/`. `Inventory` also checks each copy's mode (755 if any x bit, else 644), and errors rather than skips outside a git checkout (`test_core.Hygiene` allows only listed skip reasons) | the human's decision, 2026-12-27; the mode is part of "byte-equal and same mode" for `bin/`; the hygiene test refused the new skip reason | this commit |
| 2026-12-27 | S6 | `Script` also has `test_source_symlink_is_a_problem` (a link under `resources/hooks/` is a problem, exit 1, nothing written) and `test_usage_error` (exit 2); the Makefile test is `Checkout::test_make_target` (beside `test_canonical`'s, which now expects `canonical: plugin` and `plugin:` running `scripts/plugin-tree.py --write`); `Makefile`'s ruff line also checks `scripts/plugin-tree.py`; `--write` writes nothing while any source problem (a link, an unreadable file, a render error) remains; a path under a stray link or a stray file standing where a directory should be is never written; `--write`'s stray line is `<path>: <what>; not deleted. Procedure: …`, as `scripts/canonical.py`'s | the spec's source-problem rule and exit codes needed a proof; the generator is lint-checked like the other scripts `make lint` names; writing from an incomplete source set, or under a stray, could write through a link or over a stray | this commit |
| 2026-12-27 | S7 | `Version` also has `test_manifest_without_one_version_refused` (no top-level `"version"`, two, a non-string, not JSON: exit 1, nothing written); `test_version_drift` reads the old version from the checkout's `pyproject.toml` instead of hard-coding `0.7.4`, and runs `sdlc --version` with `CLAUDE_PLUGIN_ROOT` removed; `Script::test_check_in_sync` counts one more generated file (the resources `plugin.json` is a row now); a `metadata.version` mismatch says `metadata says version X, pyproject.toml says Y` with the spec's procedure (the spec gives only the entry's line); `--write` reports a marketplace mismatch with the same line and exits 1 (nothing is in sync afterwards), writing the other rows; an unreadable or non-object `marketplace.json` is a finding (`cannot read it (…)`) rather than ignored; an invalid pyproject version is a source problem whose procedure is ``set pyproject.toml's [project] version to a version, then run `make plugin` `` | the plan names "no such key, or more than one" as a problem without a test; a hard-coded `0.7.4` would break at the next bump; the spec's `N` counts every generated file; the metadata line and the unreadable case are unspecified and fail closed | this commit |
| 2026-12-27 | S8 | The scan (`NoRootCopies::test_nothing_reads_root_copies`, red with 42 hits; widened during green to read a path element in a sequence too, which found the plan's `test_codex_round1.py:189`) refuses `ROOT`/`HERE` joins, `self.text("<dir>/…")`, canonical API calls on `ROOT` (and on a script's `root`), a sequence of root names copied from `ROOT`, and Makefile words; it has a control test of its own, `NoRootCopies::test_scan_sees_each_form`. `Makefile` adds a `RES` variable and drops `bin/sdlc` and `templates/scaffold/scripts` from ruff's list (`lib` covers the package's scripts). `scripts/canonical.py --check`/`--write` exit 2 with a line naming `scripts/plugin-tree.py` and the procedure. In `test_canonical.py`, `Script` keeps `test_validate` and gains `test_check_and_write_moved` and `test_reads_the_package_only`; `Round3Script` becomes a plain `TestCase` with R3-5 only; `Residual0036Script` and `PackagedScript` are removed, and their stray, symlink and invalid-source cases move to `test_plugin_tree.Script` (`test_strays_never_deleted` gains `skills/intent/notes.md`, `skills/stray.txt`, `agents/rogue.md` and links at `skills/intent/extra.md` and `skills/linked-dir`; new `test_invalid_source_refused`). `OpenCodeAgents::test_mapping` reads the package mapping. The two "both copies" tests are renamed `test_package_list_names_the_targets` (codex, opencode) and `test_package_list` (opencode toolchain). `test_lifecycle.ScaffoldBytecode` also compiles the package's scaffold (`resources/templates/scaffold/`), which is what `init` reads since S2, not the plugin root's `templates/scaffold/`. `test_core.py:640` is unchanged: it copies the fixture's own `self.plugin / "defaults"`, which `:472` now fills from `resources/defaults` | The scan needed a definition that a reviewer can check, and a control so a pattern that stopped matching couldn't pass silently; the plan's ruff line would have checked the root `bin/sdlc` twice over; an old flag shouldn't fail with a bare usage error; R-4 moves the check and write cases into the generator's tests, and these forms weren't yet covered there; after S2 the compiled root scaffold was a copy nothing read, so the bytecode test would have passed for the wrong reason (Risks row 4) | this commit |
| 2026-12-27 | S9 | `tests/test_assets.py` (not in S9's Files): `ProtectionIdentity::test_checkout_route` also asserts `claude_code.PLUGIN_ROOT == ROOT` and runs this checkout's own `hooks/guard-files.sh` on a Write under its `lib/sdlc_engine/resources/`, with the checkout as the session repo (allowed). `test_root_copies_removed` reads the three names from a `REMOVED_ROOT_DIRS` constant. The boundary tests `test_canonical.py:514` and `test_projections.Boundaries` needed no change: both already allow `defaults/protected-paths` (0039 R-13's exclusion and `ALLOWED_0039`), so its deletion passes them | The step's Green asks that `test_checkout_route` run against the checkout itself; with a separate project the same Write is G-TOOL-01 (`core/rules/files.py` exempts the plugin root only when it is the repo), as for an installed plugin, so the case is pinned with the checkout as the repo. The existence check named the directory list next to a `ROOT / d` join, a form S8's scan refuses | this commit |
| 2026-12-28 | S10 | `test_codeowners_paths_exist` checks less than "every path line names a path that exists": a line for the plugin tree or `lib/` must exist, no line may name a removed root copy (`defaults/`, `schemas/`, `canonical/`), and the six new lines must be there. A line under `.aiops/` or `.github/` may name a path not yet in the repo. The human committed the CODEOWNERS change as c12c270 | `/.aiops/config/` doesn't exist in this repo but covers the guard-list overrides a human may add, so the plan's wording would have pushed for removing a protecting line; red on the old file (`/schemas/ was removed`), green on c12c270 | this commit |
| 2026-12-28 | S11 | `Layout0051` is four tests: the CLAUDE.md check also reads the Commands line (`make plugin`) and refuses a root entry as a `` `schemas/ `` or `` `defaults/ `` code span; the state-machine check also refuses a bare `` `schemas/ `` span; the ADR check also requires the file to equal `main`'s with only the backlink line added (skip reason "not a git checkout with main"); the link check skips URLs, same-page anchors and fenced code, and found only README's `defaults/rules.md`. Docs also changed beyond the step's list, each where it named a removed root path or the old lookup: architecture's `Core scaffold` design choice (`resources/defaults/scaffold-parts`), the projection-mappings sentence now says contracts are parsed with the packaged `resources/schemas/agent.json` (0051 S5), not "without it, not packaged"; CONTRIBUTING's scaffold-history line names `resources/templates/{scaffold,stacks}/` (what `scripts/scaffold-history.py` reads), and its skills section names `resources/skills/<id>/` for the three Claude-only skills and `scripts/plugin-tree.py --check` / `canonical.py --validate` (S8) | the ADR-immutability rule (ADR 0001) is stricter than the Decision section alone; the old sentences were false after S2, S5 and S8 | this commit |
| 2026-12-28 | review r1 | `test_docs.Layout0051.test_adr_0009_backlink_only` and `test_plugin_tree.Ownership.test_protection_lists_unchanged` compare with the pre-0051 bytes by SHA-256 (`main` at a62f32d) instead of with `main`; the checkout marker (`machine.py`, `adapters/claude_code.py`) must be a regular file, not a link (`ProtectionIdentity.test_marker_must_be_a_regular_file`) | review round 1: the `main` comparisons would fail on `main` once merged (BLOCKER) and stop proving R-11 (MAJOR); the security note: the spec says "a regular file". A later intent that edits a protection list updates its pinned hash in the same change | the round-1 fix commit |
