---
id: 0037
title: First harness projections from canonical sources
status: Approved
spec: ./spec.md
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T14:32:04Z
approved-via: cli
approved-sha256: 7bac855222a89cd64262fc60e8adde94b31410ffa5565d2d83edad38c0897c9e
---

# Plan: First harness projections from canonical sources

## Approach
Build bottom-up, test-first. Every step commits its failing test with, or before, its code, and the red run is
recorded in the commit message.

1. **S1, 0036's residual LOWs (R-12 to R-14).** They come first because they tighten the checks every projected agent
   then passes through.
2. **S2, packaging and loading (R-1, R-2).** `resources/canonical/`, a loader that reads through `asset_resources`,
   and parity.
3. **S3, the two projection mappings and their renderer (R-3 to R-5).** Unit tests against the real sources, with no
   disk writes.
4. **S4, wiring into the engine (R-6 to R-10a).** `desired()` returns the file projections; `bind`'s summary and the
   plugin warning.
5. **S5, the end-to-end integration tests (R-11).**
6. **S6, docs and the compatibility checks (AC-5).**

**Existing code reused.**
- The engine is unchanged in kind: every new target is a `file` projection.
  - `FileKind` (`lib/sdlc_engine/projections.py:214`) already handles creation, co-ownership (identical bytes),
    `keep` on modification, `created_dirs`, and refusal of unrecorded content.
  - `plan`, `apply` and `remove` (`:322`, `:405`, `:551`) and the ledger checks (`validate_entry`, `_validate_targets`)
    apply as they are.
- **Rendering.** It reuses `canonical.py`'s `_fill`, `_front`, `_expected_keys`, `_recheck` and `_document`
  (`lib/sdlc_engine/canonical.py:360`–`:446`).
- **Bind entry points.** `run_bind` and `run_unbind` (`projections.py:1549`, `:1594`), and `lifecycle.plan_projections`
  for `upgrade` and `repair`, which reach the new files through `desired()` (`lifecycle.py:359`).

**Design decisions made at plan time (each logged in the Deviation log).**
- **Without `.aiops/`, `bind` stays guidance-only.**
  - `run_bind` refuses any non-md-region projection in a repo without `.aiops/` (`projections.py:1556`). If
    `desired()` simply returned the files, `sdlc bind codex` in such a repo would start refusing. That would break
    0033's behavior and `tests/test_packaging.py::test_installed_binding_resources_and_profiles_without_checkout`.
  - So without `.aiops/`, `run_bind` binds only the md-region, as today, and prints one line: run `sdlc init` to also
    project the SDLC skills.
  - The spec doesn't cover this case. This keeps the intent's compatibility constraint.
- **The agent schema at run time.** `agent_schema()` reads the repository's `schemas/agent.json` (`canonical.py:19`).
  An installed package has no `schemas/agent.json`: `resources/schemas/` holds only the four artifact schemas, and
  the spec's single allowed addition under `resources/` is `canonical/`.
  - Run-time rendering therefore parses a contract without the schema: a value that starts with `[` is a JSON list,
    and `commands: any` stays a string.
  - It doesn't validate. Validation runs at development time (`make canonical`, `make check`), and the parity test
    pins the packaged copy to sources that validated.
  - The render recheck (0036 N-3) still runs on every projection.
- **`{{sdlc:plugin-root}}/<path>` in a projection mapping (spec R-5).** The mapping holds a prefix table,
  `"plugin_root": {"templates/": "{assets}/templates/", "docs/": "https://github.com/zoujagger/zouj-ai-sdlc/tree/v{version}/docs/"}`.
  - The renderer replaces `{{sdlc:plugin-root}}/` together with the path prefix that follows it.
  - A reference with no matching prefix is a `RenderError`.
  - The asset files a rendering needs are the `templates/…` paths it referenced. They are collected during rendering,
    so the asset list can't drift from the text.
- **Plugin detection for R-10a.** The plugin counts as enabled for the repository when either holds:
  - `.claude/settings.json` or `.claude/settings.local.json` has an `enabledPlugins` key that starts with
    `zouj-ai-sdlc@`, set to `true`;
  - the engine runs from a plugin checkout (`machine.PLUGIN_ROOT` holds `.claude-plugin/plugin.json`).

  The warning is printed after a successful `bind claude`; the exit code stays 0.

## Steps
- [x] **S1**: Close 0036's residual LOWs.
  - **R-12:** `scripts/canonical.py`'s `drift()` reports any symlink under `skills/` or `agents/` (`is_symlink()`,
    checked before `is_dir()`), and `ClaudeTree::test_generated_equals_committed` does the same.
  - **R-13:** `validate_agent` refuses, for every scope but `implementer`:
    - a command pattern made only of `*` and spaces;
    - a pattern whose first word is `bash`, `sh`, `zsh`, `python`, `python3`, `node`, `perl`, `ruby`, `env` or
      `xargs`.
  - **R-14:** `validate_agent` refuses any pattern containing `": "`, for every scope.
  - **Files:**
    - `scripts/canonical.py` (modify);
    - `lib/sdlc_engine/canonical.py` (modify);
    - `schemas/agent.json` (modify: an `interpreters` list read by the rule, so it isn't hardcoded);
    - `tests/test_canonical.py` (modify).
  - **Test first:** `tests/test_canonical.py::Residual0036`, with these cases. Before the change, the strays leave
    `--check` at exit 0 and the patterns validate.
    - `test_symlink_strays`: a symlinked folder and a symlinked file under `skills/`, and a symlink under `agents/`.
      `--check` exits 1 naming each, and `--write` leaves each in place.
    - `test_wildcard_and_interpreter_patterns`: `["*"]`, `["* *"]`, `["bash *"]`, `["python3 x"]` and
      `["env FOO=1 git"]` are refused for `read-only`, `artifact-writer`, `docs-writer` and `test-writer`, and allowed
      for `implementer`.
    - `test_colon_space_refused`: `["a: b"]` is refused for every scope.
    - The real tree still validates.
  - Covers: AC-4
- [x] **S2**: Package `canonical/` and load it through `asset_resources`.
  - **`scripts/canonical.py`:**
    - `--write` also copies `canonical/` to `lib/sdlc_engine/resources/canonical/`, byte for byte, removing nothing
      outside that directory;
    - `--check` reports a differing, missing or extra file there.
  - **`canonical.py`:**
    - the loaders (`load_skills`, `load_agents`, `load_mapping`) take an optional `base` (a `Path` or a
      `Traversable`);
    - new `packaged()` returns the base the engine uses: the plugin root's `canonical/` if it exists, else
      `asset_resources.resource("canonical")`;
    - `_contract` parses without the schema when `agent_schema()` can't be read (the design decision above).
  - **Packaging:** `pyproject.toml` and `MANIFEST.in` are changed only if their globs (`resources/**/*`) miss
    something. They are expected to cover it already; the test proves it.
  - **Files:**
    - `scripts/canonical.py`, `lib/sdlc_engine/canonical.py` (modify);
    - `lib/sdlc_engine/resources/canonical/**` (create, generated);
    - `tests/test_packaging.py`, `tests/test_canonical.py` (modify).
  - **Test first:**
    - `tests/test_packaging.py::test_canonical_packaged_parity`: every file under `canonical/` has a byte-equal copy
      under `resources/canonical/` and vice versa. It is red because the directory doesn't exist.
    - `::test_installed_reads_canonical`: a wheel installed into a temporary venv lists the 25 skills and 12 agents
      through `canonical.packaged()`, with no checkout. It is red.
    - `tests/test_canonical.py::Script::test_packaged_drift`: a hand edit under `resources/canonical/` fails
      `--check`. It is red.
    - `git diff --name-only main -- lib/sdlc_engine/resources` lists only `resources/canonical/` paths, which
      S6's Boundaries test pins.
  - Covers: AC-1
- [x] **S3**: Two projection mappings and `render_projection`.
  - **New mappings:**
    - `canonical/harnesses/claude-project.json`, bound by `claude`:
      - `skill.path` is `.claude/skills/sdlc-{id}/SKILL.md` and `agent.path` is `.claude/agents/sdlc-{id}.md`;
      - front matter as `claude-code.json` writes it, with `name: sdlc-{id}`;
      - `placeholders.command` is `/sdlc-{arg}`;
      - `assets` is `.claude/sdlc-assets`;
      - `plugin_root` is the prefix table.
    - `canonical/harnesses/agents.json`, bound by `codex` and `opencode`:
      - `skill.path` is `.agents/skills/sdlc-{id}/SKILL.md`, and there is no `agent` section;
      - front matter is `name: sdlc-{id}` and `description` only;
      - neutral placeholder values;
      - `assets` is `.agents/sdlc-assets`.
  - **`canonical.render_projection(mapping, base, version) -> {path: bytes}`:**
    - renders every skill, and every agent when the mapping has an `agent` section;
    - collects the referenced `templates/…` assets and copies their bytes from `asset_resources`;
    - runs `_recheck` on each rendering.
  - **`{version}`** in the docs URL is the engine's version (`projections._version()`), so a release renders its own
    tag.
  - **`claude-code.json`** is unchanged. `generated()` skips every mapping that has `bind`, so the plugin's
    `skills/` and `agents/` don't change.
  - **Files:**
    - `canonical/harnesses/claude-project.json`, `canonical/harnesses/agents.json` (create);
    - `lib/sdlc_engine/canonical.py` (modify);
    - `tests/test_canonical.py` (modify).
  - **Test first:** `tests/test_canonical.py::ProjectionRendering`. It is red because the mappings and the function
    don't exist.
    - `test_claude_project_paths_and_names`: 25 skills, 12 agents and 4 assets. Each `name:` equals `sdlc-<id>` and
      its folder or file name. No `/zouj-ai-sdlc:` or `${CLAUDE_PLUGIN_ROOT}` is left.
    - `test_agents_mapping_neutral`: 25 skills, no agents, and the same 4 assets. The renderings hold none of
      0036's forbidden tokens (the R-5 scan, run on the output), and the front matter is exactly `name` and
      `description`.
    - `test_assets_and_docs_url`:
      - `adr`, `review` and `retro` reference `.agents/sdlc-assets/templates/…`, and each asset equals the packaged
        template;
      - `onboard` links `https://github.com/zoujagger/zouj-ai-sdlc/tree/v<version>/docs/examples/`;
      - an unmatched `{{sdlc:plugin-root}}/x` is a `RenderError`.
    - `test_deterministic_and_plugin_unchanged`: two renders are byte-equal, and `generated()` still equals the
      committed `skills/` and `agents/`.
  - Covers: AC-2
- [x] **S4**: Wire the projections into `desired()`, `bind`'s output and the R-10a warning.
  - **`desired(harness)`** returns:
    - the md-region;
    - then one `Projection(harness, "file", path, (), bytes)` per rendered file of every mapping whose `bind` names
      the harness, sorted by path.
  - **`run_bind`:**
    - without `.aiops/`, binds the md-region only and prints the `sdlc init` hint;
    - its summary counts the files per top directory (`.claude/skills`, `.claude/agents`, `.agents/skills`,
      `…/sdlc-assets`);
    - `bind claude` warns when the plugin is enabled.
  - **`run_unbind`'s summary** counts the same way.
  - **`gemini`** returns only the md-region.
  - **Files:**
    - `lib/sdlc_engine/projections.py`, `lib/sdlc_engine/canonical.py` (modify);
    - `tests/test_projections.py` (modify).
  - **Test first:** `tests/test_projections.py::HarnessProjections`, in-process in temporary repos with `.aiops/`.
    It is red because `desired()` returns only the md-region.
    - `test_desired_per_harness`: the counts and paths for `claude`, `codex`, `opencode` and `gemini`.
    - `test_bind_codex_then_opencode_coown`: one set of `.agents/` files with two owners each.
    - `test_bind_without_aiops_stays_guidance_only`: `AGENTS.md` only, with the hint.
    - `test_plugin_enabled_warns`: an `enabledPlugins` entry gives the warning and exit 0.
    - `test_summary_counts`.
  - Covers: AC-2
- [x] **S5**: End-to-end integration tests (R-11).
  - **Fixture repository:** a temporary git repository with `.aiops/` (`sdlc init`) and user files:
    - an `AGENTS.md` with the user's text, in LF and CRLF variants;
    - `.claude/skills/mine/SKILL.md`, `.agents/skills/theirs/SKILL.md` and `.claude/settings.json`.
  - **Cases:**
    - every order of binding `claude`, `codex` and `opencode` × every order of unbinding them (36 runs, in-process
      through `cli.main`, with `CLAUDECODE` and `CLAUDE_CODE_CHILD_SESSION` unset): the tree, `install-state.json`
      aside, is byte-identical to before;
    - two of those runs through the real `bin/sdlc` subprocess;
    - a user edit to one projected file: kept by `upgrade`, `repair` and `unbind`, and `modified` in
      `list-installed`;
    - a deleted projected file: recreated by `repair`;
    - unrecorded content at a target: refused, with zero writes and an unchanged `install-state.json`;
    - run by the agent (`CLAUDECODE=1`): `bind claude` writes nothing under `.claude/`, exits 1, and prints the
      human's command; `bind codex` in state 4 writes `.agents/`.
  - **Files:** `tests/test_projection_integration.py` (create).
  - **Test first:** the file runs red against S4's tree only if a behavior is missing. Its first run is recorded. A
    case that passes at once is proof, not red, and the commit says so.
  - Covers: AC-3
- [x] **S6**: Docs and compatibility.
  - **Docs:**
    - `CHANGELOG.md`: an Unreleased Added entry for 0037, and the S1 LOWs under Changed.
    - `docs/architecture.md`:
      - the `canonical.py` line now covers rendering at run time for projections;
      - Design choices: the projection mappings;
      - "Left open by 0036": the three LOWs marked closed by 0037, and a "Left open by 0037" entry for the prose
        terms deferred to 0038–0040.
    - `README.md`: the bind targets, and the duplicate-skill warning.
    - `CONTRIBUTING.md`: `make canonical` also refreshes `resources/canonical/`.
  - **`tests/test_canonical.py::Boundaries`** is extended:
    - `git diff --name-only main -- lib/sdlc_engine/resources` lists only `canonical/` additions;
    - `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths` are unchanged;
    - the CLI has 23 commands;
    - no hook imports `canonical` (adapters and guards neither);
    - hook cold start is unchanged.
  - **Files:**
    - `CHANGELOG.md`, `docs/architecture.md`, `README.md`, `CONTRIBUTING.md` (modify);
    - `tests/test_canonical.py` (modify).
  - **Test first:** `Boundaries::test_projection_docs`, red until the docs name `.agents/skills/sdlc-` and
    `resources/canonical/`.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| `bind` without `.aiops/` starts refusing (0033 behavior) | High if unaddressed | Medium | Guidance-only without `.aiops/`, plus a hint (plan decision; S4 test; `test_packaging` stays green) |
| The packaged engine can't read `schemas/agent.json` | Certain | Medium | Run-time contract parse without the schema; development-time validation, and the parity test pins validated sources (S2) |
| `codex` and `opencode` renderings differ, so the second bind is refused | Low | Medium | One mapping for both, so one set of bytes; S4 and S5 co-ownership tests |
| 37 to 40 files per bind slow `bind`, `upgrade` and the integration tests | Medium | Low | In-process permutations, two subprocess runs; `desired()` under 0.5 s (asserted in S4) |
| A projected agent widens tools | Low | High | S1 closes the wildcard, interpreter and `": "` routes first; the render recheck runs on projections |
| The asset copy drifts from the packaged template | Low | Low | Assets are read from `asset_resources` at render time, never stored in `canonical/` |
| A Claude user sees each skill twice | Medium | Low | R-10a warning; README |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_packaging.py::test_canonical_packaged_parity`, `::test_installed_reads_canonical`; `tests/test_canonical.py::Script::test_packaged_drift` | unit / install | `resources/canonical/` equals `canonical/`; an installed wheel reads it; drift fails `--check` |
| AC-2 | `tests/test_canonical.py::ProjectionRendering`; `tests/test_projections.py::HarnessProjections` | unit | Renderings, names, assets and URL; `desired()` per harness; co-ownership; guidance-only without `.aiops/`; the plugin warning; the plugin's files unchanged |
| AC-3 | `tests/test_projection_integration.py::BindUnbindOrders`, `::UserEdits`, `::AgentRun` | integration | Every bind × unbind order restores the tree byte for byte; user files untouched; modified, missing and unrecorded handling; the agent can't write `.claude/` |
| AC-4 | `tests/test_canonical.py::Residual0036` | unit | Symlink strays, wildcard and interpreter patterns, and `": "` are refused |
| AC-5 | `tests/test_canonical.py::Boundaries`; `make check`; `bin/sdlc validate --all --ci --base main` | unit / CI | Docs, protected paths, `resources/` additions only, 23 commands, no hook importer |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-18 | S4 (plan time) | Without `.aiops/`, `bind` binds only the guidance md-region and prints an `sdlc init` hint; the file projections need the ledger. The spec's R-6 lists what `desired()` returns but doesn't cover a repo without `.aiops/`. | `run_bind` refuses non-md-region projections without `.aiops/` (`projections.py:1556`). Returning the files there would break 0033's behavior and `test_installed_binding_resources_and_profiles_without_checkout`. | plan |
| 2026-12-18 | S2 (plan time) | At run time a contract is parsed without `schemas/agent.json` (a `[`-led value is a JSON list) and isn't validated; validation stays a development-time step. | The installed package has no `schemas/agent.json`, and the spec allows only `resources/canonical/` as a new resource. The parity test pins the packaged copy to validated sources. | plan |
| 2026-12-18 | S1 | R-13 is narrowed: an interpreter-led pattern is allowed for any scope when its next word is one repository script path (`a/b`, optionally ending in `*`, no leading `-` or `/`), as `diagnostician`'s `python3 scripts/check-bands.py*`. A bare interpreter, `-c`, a non-path argument, an all-wildcard pattern and the runners `env` and `xargs` stay refused for every scope but `implementer`. `schemas/agent.json` gains `interpreters` and `runners` lists. | The real `diagnostician` contract (an artifact-writer) names one script with `python3`. Refusing it would change the generated `agents/diagnostician.md`, which must stay byte-identical (spec R-4), and would remove a narrow, reviewed permission. Red first: `Residual0036` 39 failures. | this commit |
| 2026-12-18 | S3 | A mapping's placeholder value may be an object keyed by argument, with `*` for the rest. Both projection mappings render `{{sdlc:command:setup}}` apart: `/zouj-ai-sdlc:setup` for `claude-project` (the typed setup command is the plugin's), `sdlc setup` for `agents`, since `setup` is adapter-side and has no `sdlc-setup` projection. `agents.json` projects three assets, not four: `release-notes.md` is referenced only by the `release-manager` agent, which it doesn't project. In the `agents` rendering, `init` and `onboard` still say the profile is typed "as their whole prompt", a Claude mechanic; the deferred prose terms (spec decision) cover it, and S6 lists it under "Left open by 0037". | The spec's R-3 gives `{{sdlc:command:x}}` one rendering per mapping, which would name a skill no projection writes. Red first: `ProjectionRendering`, setUpClass error (no `render_projection`). | this commit |
| 2026-12-18 | S4 | Without `.aiops/`, only `file` projections are skipped with the `sdlc init` hint; any other non-guidance kind is still refused as in 0035 (its `test_non_markdown_kinds_need_a_ledger` stays unchanged). 0036's `Boundaries::test_no_runtime_importer` now exempts `projections.py`, the one runtime importer of `canonical` (R-2, R-6); hooks, adapters, guards, core and `cli.py` still don't import it. That narrowing was planned for S6 but lands here, with the code that needs it. | Keep 0035's refusal for the kinds the ledger alone can make safe; the boundary test would otherwise fail on S4's planned code. Red first: `HarnessProjections`, 6 failures and 1 error. | this commit |
| 2026-12-18 | R1 H-1 | A file several harnesses own is replaced (by `bind`, `upgrade`) when every owner's recorded sha equals the disk and every co-owner's own projection wants the same new bytes; every co-owner is then re-recorded with the new sha and version, and `status()` reports it `stale` before. Otherwise the refusal stands. | Round-1 review H-1: a release changes the `onboard` URL, so the codex and opencode files could never be upgraded and `bind` was refused. Red: `CoOwnedUpgrade` (440d247). | this commit |
| 2026-12-18 | R1 M-1 | `upgrade` and `repair` also plan the `file` projections a harness the ledger records wants and has no row for (a harness bound under 0.6.0, a skill added by a release), listed by `--dry-run` as `+ project`. A target holding content the engine didn't write is never planned; it is named (`! not projected …`) and the rest go ahead. A recorded file no longer desired (a skill a release removes) is still left as it is: it stays `current`, as the spec's Rollout doesn't cover removal. | Round-1 review M-1: the spec's Rollout says 0.6.x users get the new files from `upgrade`; `plan_projections` only iterated ledger rows. Red: `MissingProjections` (440d247). | this commit |
| 2026-12-18 | R1 L-1 | R-10a's detection reads `enabledPlugins` only: the project's `.claude/settings.json` and `settings.local.json`, and also the user's `~/.claude/settings.json` (the plugin is usually enabled user-wide). The plan's `machine.PLUGIN_ROOT` clause is dropped, and a symlinked file or `.claude` folder, a file over 1 MiB or one that doesn't parse is skipped. | Round-1 review L-1: the plugin root, or the installed package's `resources/`, always holds `.claude-plugin/plugin.json`, so every `bind claude` warned. Red: `Messages::test_no_plugin_no_warning`, `::test_plugin_enabled_cases` (440d247). | this commit |
| 2026-12-18 | R1 L-3 | R-10's unbind summary has two lines: `Removed N projected files` for the files deleted, and `Released N shared files (still used by <harness>)` for those another harness still owns, which stay on disk. | Round-1 review L-3: `unbind codex` with opencode bound said it removed 28 files that stayed. Red: `Messages::test_unbind_shared_summary` (440d247). | this commit |
| 2026-12-18 | R1 L-5 | Without `.aiops/`, the `sdlc init` hint is printed by `cmd_bind` (`cli.py`) after a successful guidance bind, through `projections.no_ledger_hint`, not by `run_bind` before it. `cli.py` is outside S4's planned files. | Round-1 review L-5: the hint showed even when the guidance bind was then refused. Red: `Messages::test_no_aiops_hint_only_after_success` (440d247). | this commit |
| 2026-12-18 | R1 L-2 | R-13 compares a pattern's first word by basename, lower case, without a version suffix (`/usr/bin/python3.12` is `python`), against a longer `interpreters` list (other shells, `pwsh`, `php`, `lua`, `deno`, …) and a `runners` list of wrappers (`sudo`, `nohup`, `timeout`, `nice`, `exec`, `command`, `eval`, `watch`, …); a pattern holding `-exec`, `-execdir`, `-ok` or `-okdir`, and a script path with a `..` component, are refused as well. `schemas/agent.json`'s `commands-wide` rule text says so. | Round-1 review L-2: `/bin/sh *`, `python3.12 *`, `nohup bash *`, `sudo *`, `find * -exec *` and `python3 ../../tmp/x.py` passed for a read-only contract. Red: `Residual0036::test_round1_heads_and_wrappers` (440d247). | this commit |
| 2026-12-18 | R1 L-4 | Logged late (round-1 review L-4), three deviations made in S3 and S5: (1) R-3: `agents.json` renders `{{sdlc:command:x}}` as `sdlc-x`, not "the `sdlc-x` skill": the sources already put the placeholder in backticks (`` `sdlc-x` ``), so the longer text would read "`the sdlc-x skill`". (2) The Data model's `"assets": {"root", "files"}` became `"assets": "<root>"` plus a `plugin_root` prefix table (`templates/` → the assets root, `docs/` → the release-tag URL), with the asset list collected while rendering, so a template no source references is never projected and an unmatched path is a RenderError. (3) S5: R-11's deleted file was recreated with `bind`, not `repair`, and R-11's upgrade, repair and list-installed cases weren't tested; round 1 adds them (`LifecycleOnProjections`, `MissingProjections`, `CoOwnedUpgrade`, M-2). | CLAUDE.md rule 6: each departure from the approved spec belongs in this log. | this commit |
