---
id: 0053
title: Run every launcher on the engine the human bound (ADR 0010 F2b)
status: Approved
spec: ./spec.md
created: 2026-12-29
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-29T15:26:52Z
approved-via: prompt
approved-sha256: 09b81968d31410d6e6a2f534445a3cb07c222cd7e22d8688dd865781dbac6f2d
---

# Plan: Run every launcher on the engine the human bound (ADR 0010 F2b)

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**What this repository needs (spec Rollout, "to be confirmed in the plan").** Confirmed read-only on 2026-12-29: this
checkout has no `.codex/`, no `.opencode/` and no `.aiops/install-state.json`, so it binds no Codex or OpenCode
launcher and needs no migration. The session runs the installed 0.7.4 plugin
(`~/.claude/plugins/cache/zouj/zouj-ai-sdlc/0.7.4/`), not this branch. So neither G-FAIL-07 nor G-ENV-06 judges this
session's own calls while the intent is executed; only the tests' subprocesses run the new guards.

**Order, riskiest first, green after every step.**
1. **S1, test isolation.** No later step may write a record before `RepoCase` isolates `HOME` and a check fails the
   suite when the developer's real `~/.config/zouj-ai-sdlc/engines` changes (R-19, the 0052 follow-up). Isolating
   `HOME` changes what about 40 test classes read (`plugin_enabled`'s `~/.claude/settings.json`, `resolve_ref`'s
   `installed_plugins.json`), so it goes first and alone, against the baseline.
2. **S2 to S5, the run-time refusal (G-FAIL-07).** This adds a block to every guarded call on every harness, so it is
   the availability risk. The registry entry and the port mapping (S2) come first, then the pure test
   (`location_problem`, S3), the adapters (S4), and the gate guard and the non-guard hooks (S5). The 911-entry corpus
   and both conformance replays run at each of these steps.
3. **S6, G-ENV-06.** It is an always-on refusal in every repo (ADR 0004's set), the other change everyone sees at once.
4. **S7 to S10, `engine_record.py`.** The record's writer, then prune and repair, then the bind-time location checks,
   then placement, the typed `record` prompt and `engine_command`. These are pure functions with temp homes, and no
   command calls them yet.
5. **S11 to S14, the rendered files.** The launcher templates and their rendering (S11), the OpenCode plugin (S12),
   the adapters' argument contract (S13), and `.codex/hooks.json`'s `--engine` (S14).
6. **S15 to S17, the commands.** The machine-local ledger, `.gitignore` and the migration (S15), `bind` and `unbind`
   (S16), and `repair` and `upgrade` (S17). This is where every earlier piece is wired, and where the existing
   in-process bind tests must keep passing through the test seam (below).
7. **S18 to S20, the soft parts.** The guidance line (S18), the fallback warning and `doctor` (S19), and `make dev`'s
   variable in the `Makefile` (S20).
8. **S21 and S22, docs and verification.**

**Stress-test decisions (the human, 2026-12-29).**
1. *An engine upgrade or move blocks every bound repo's Codex and OpenCode calls (G-FAIL-04) until `sdlc repair`
   runs there:* **accepted**, made visible. No fallback (it would let the agent pick the engine, against Contract 1's
   *Failure* rule). Every G-FAIL-04 message for a missing recorded engine, `sdlc doctor`, `docs/install.md` and the
   CHANGELOG say to run `sdlc repair` in each bound repo after an engine upgrade (S11, S19, S21).
2. *Rollback:* **a plain `git revert -m 1`** with the documented order: run the newer engine's `sdlc unbind
   <harness>` before downgrading (ADR 0012, CHANGELOG, S21). No compatibility mirror in install-state, which would put
   the absolute paths back into git.
3. *Test gaps (the bind-time checks proven through in-process patches, no real uv, pipx, Homebrew, Codex or OpenCode
   in CI):* **accepted, with S22's by-hand run as a merge condition**: `pr.md` records its output, and an item not run
   (a live Codex `/hooks` review where Codex isn't installed) is named for the human's merge decision. A real
   `uv tool install` / `pipx install` smoke run goes into the release intent.

**Why the registry is split between S2 and S6.** `tests/test_rules.py::Coverage::test_sources_and_registry_agree`
(`:139-145`) fails on a registered id that no source emits. So G-FAIL-07's `defaults/rules` line lands with its
emitter, `core/port.py` (S2), and G-ENV-06's with `guards/human_only.py` (S6), not both at S2.

**The test seam for the bind-time checks (a gap the plan decides).** Contract 5 refuses an engine below any directory
holding `.git`, anything lexically under `/tmp`, `/var/tmp`, `/dev/shm` or `tempfile.gettempdir()`, and any
world-writable ancestor. Every engine a test can build sits under a temp directory, and the running engine is this
checkout (a git work tree). So no test fixture can pass the real checks. An environment variable that relaxes them
would be a bypass the agent could set, so there is none. Instead:
- The checks read three module-level functions, `engine_record._scratch_roots()`, `_ancestors(path)` and
  `_account_home()`. Tests patch them **in-process only** (`mock.patch`), so a fixture tree under the test's base
  directory counts as outside every temp directory, and the walk stops at that base.
- `tests/helpers.py` gains `engine_placed()`, a context manager that patches `engine_record.location_problems` to
  `[]` and `engine_record.placement` to `"static"`. The existing in-process bind tests (`test_projection_integration`,
  `test_projections`, `test_bindings`, `test_cli`, `test_assets`) run under it, through their `setUp`.
- Every real check keeps a test that runs it unpatched, on the real `/tmp` fixture and on this checkout, and expects a
  refusal (`test_engine_record.Location::test_unpatched_refuses_temp_and_checkout`).
- A subprocess `sdlc bind codex` from this checkout is refused (G-FAIL-07, inside a git work tree). That is AC-2's
  checkout case, pinned in S16. Every other subprocess test that needs a bound launcher renders it with
  `helpers.render_launcher()` (S11), which calls the same renderer.

**Where each piece lives** (spec Architecture). The modules the hooks load stay light: `engine_roots.py` gains only
`location_problem`, plus a copy of `_no_project` (`core/rules/files.py:90-93`), because importing `core.rules.files`
would load `core.lists` in the deploy and tests guards (0052 S4's deviation). The copy is pinned equal by a test, as
`_absent` is. `fallback.py` is imported only when `/usr/bin/python3` is missing. `engine_record.py` is imported only
by `cli.py`, `lifecycle.py` and `projections.py` (`test_canonical.Boundaries::test_hook_cold_start_skips_renderer`
gains it).

**Baseline for "green" locally.** Record these once, before S1:
- The local failures: `make test 2>&1 | grep -E '^(ERROR|FAIL):' | sort > <scratchpad>/baseline.txt`. Today these are
  the 18 environmental failures: `test_packaging.PackageBuild` (13: no `build` module) and
  `test_smoke_install.SmokeScript` (5: no ensurepip for `/usr/bin/python3` 3.14). After each step the same command
  must give exactly that file (`diff` empty).
- The fixture hashes: `sha256sum tests/fixtures/guard-corpus.json tests/fixtures/codex-differences.json
  tests/fixtures/opencode-differences.json > <scratchpad>/fixtures.sha256`. S22 checks them with `sha256sum -c`.
- The cold start of `main`, from a temporary `git worktree add <scratchpad>/main main` (0052 S13's method), removed
  after: `python3 scripts/cold-start.py --runs 20` in each tree, alternated three times.

Each step runs its own test module from `tests/` (the modules import `helpers`):
`cd tests && python3 -m unittest <module> -v`.

**Repo constraints this session works around** (lessons from 0051 and 0052; they come from the installed 0.7.4
plugin, not this branch).
- **G-GATE-07 refuses engine text on a command line.** Any command text holding `sdlc_engine.`, `import sdlc_engine`
  or `-m sdlc_engine`, and any `cp`, `mv`, `install`, `rsync`, `ln`, `cat`/`tee >` naming `lib/sdlc_engine/` or
  `bin/sdlc` outside the project, is refused. So:
  - every new module under `lib/sdlc_engine/` (`engine_record.py`, `fallback.py`) is created with the Write tool and
    changed with Edit;
  - tests run as modules (`python3 -m unittest test_x`), never as `python3 -c "…sdlc_engine…"`;
  - fixture text that names `ZOUJ_SDLC_LIB=`, deploys, merges, lock paths or engine commands goes into test files
    written with the Write tool, never into a heredoc or a command line;
  - commit messages that name `sdlc_engine.` are written to a file in the scratchpad and committed with
    `git commit -F <file>`;
  - the pre-F2 launcher fixtures (S11) are written with the Write tool from `main`'s bytes read with Read, not
    with `git show main:… >`.
- **Edits under `lib/sdlc_engine/guards/` may be refused by auto mode** ("Undermining Oversight", 0052 review round
  1, F-2), and so may the guards-fixture updater (`scripts/guards-names.py record`). S5 and S6 are flagged
  **[human may apply]**. When the agent's Edit or run is refused, the step's exact edit (it is sketched below) is
  handed to the human, who applies it with `!`. The fixture hashes may be edited by hand from `test_verbatim`'s
  messages, as 0052 F-3 did. Each such case goes in the Deviation log; none is worked around.
- **`test_canonical.Boundaries`** diffs `main...HEAD`, so a step's changes pass it only once committed: commit, then
  run it.
- **`make plugin`** regenerates the root tree (`hooks/`, `bin/`, `skills/`, …) from `resources/`, and `make check`
  fails on drift. S19 is the only step that changes `resources/hooks/`, and it runs `make plugin`.
- **The guards fixtures.** Every definition a step adds or edits under `guards/` gets its entry in
  `tests/fixtures/guards-v0.4.3.json` (`sha256`, and `names`/`uses` for a new one) and in
  `tests/fixtures/guards-layout.json` (name → module); new names are re-exported in `guards/__init__.py`.
- **Lint.** `~/anaconda3/bin/ruff check --select F lib tests`, to check only and never to format, else
  `python3 -m compileall -q lib tests`. After each step, `git status` lists only that step's files. A file the
  post-edit hook reformatted is restored with `git checkout -- <file>`.
- **Skips.** No new test skips (`test_core.Hygiene`, `tests/test_core.py:3122`). The owner and mode checks mock
  `os.geteuid`, `os.stat` or `pwd`/`grp`; virtualenvs use `python3 -m venv --without-pip`; the node plugin harness
  (`tests/fixtures/opencode-plugin-harness.mjs`) is already required by `test_opencode_plugin`.

**Reuse** (path:line).
- The record reader and its rules: `engine_roots.read_record` (`engine_roots.py:63-134`), `_entry_problem`
  (`:49-60`), `_too_wide` (`:39-46`), `record_path` (`:35`), `HEADER`/`MAX_*` (`:15-16`). The writer validates its
  output with `read_record`'s parser, so it can't write what the reader refuses.
- The engine directory: `engine_roots.roots` (`:156`), factored into `engine_dir()` for the writer and the renderer.
- Project code: `core/rules/files.py:86-93` (`_inside`, `_no_project`), copied into `engine_roots.py`.
- Atomic writes: `projections.atomic_write` (`projections.py:85-108`), with a directory fsync added.
- Rendering: `projections._codex_hooks` (`:673-681`), `_opencode_files` (`:697-703`), `desired` (`:728-743`),
  `_held` (`:717-720`), `CODEX_NOTE`/`OPENCODE_NOTE` (`:663-670`, `:685-694`), `Ledger` (`:1968-2002`), `run_bind`
  (`:2043-2107`), `run_unbind` (`:2110-2146`), `_diff` (`:2005`), `_blocked` and `_human` (`:2019-2032`).
- The lifecycle: `parse` (`lifecycle.py:607-614`), `human_command` (`:617-619`), `agent_may_write` (`:622-629`),
  `confirm` (`:632-647`), `show_diff` (`:664-677`), `plan_projections` (`:387-424`), `cmd_repair` (`:703-780`),
  `cmd_upgrade` (`:908-1035`), the `.gitignore` removal of `cmd_uninstall` (`:1124-1131`), and `load`/`save`
  (`:44-79`).
- `.gitignore` appends: `cli.apply_init` (`cli.py:731-739`).
- The agent markers: `approvals.agent_marker` (`approvals.py:23-30`). The terminal: `setup._is_tty` (`setup.py:551`).
- G-ENV-02's pattern family: `guards/human_only.py:51-63`, with its block at `:338-344`.
- The adapters' entry points: `claude_code.to_call` (`claude_code.py:135-187`) and `main` (`:298-350`); `codex._gate`
  (`codex.py:354-381`), `_guard_main` (`:605-626`), `_prompt_main` (`:629`), `_stop_main` (`:663`) and `main`
  (`:682-708`); `opencode.main` (`opencode.py:456-475`), whose payload has `sessionID` (`:270`).
- The gate guard's per-call roots: `guards/bash.py:169-177` and `guards/edit.py:35-49`.
- Tests: `tests/test_codex_launcher.py`'s fake engine (`:24-45`), `tests/test_opencode_plugin.py`'s node harness,
  `tests/test_engine_protection.py`'s install forms (0052 S4: checkout, venv, wheel), and `RepoCase`
  (`tests/helpers.py:159-210`).

**Boundary allowlists** (approved with this plan, as in 0039, 0048, 0051 and 0052).
- `tests/test_canonical.py:516-556` (`test_protected_paths_untouched`): one `:(exclude)` per new file, each commented
  `# 0053 S<n>: <why>`: the seven `lib/sdlc_engine/resources/hooks/*.sh` and the seven root `hooks/*.sh` (S19:
  the fallback comment). The `guards/` files, `core/errors.py`, `core/port.py`, the three adapters, `rules`,
  `rules.md`, `toolchain-paths`, `harness-profiles.json` and the four binding templates are already excluded.
- `tests/test_canonical.py:572-593` (`test_resources_only_canonical_added`): a new `F2B_RESOURCE_ROWS`, the `M` rows
  for `templates/bindings/codex-hook.sh`, `codex-hooks.json`, `opencode-hook.sh` and `opencode-plugin.ts` (the
  existing 0039 and 0040 rows are `A` rows), and for the seven `resources/hooks/*.sh`.
- `tests/test_projections.py:1299-1351` (`Boundaries`): `ALLOWED_0053` holds the seven `hooks/*.sh` in each tree.
  `guards/human_only.py`, `bash.py`, `edit.py`, `__init__.py`, `core/errors.py`, `core/port.py` and the adapters are
  in earlier sets.
- `tests/test_plugin_tree.py:600-604` (`LIST_SHA256`): the new `toolchain-paths` hash (S10, Homebrew).

**Code sketches** (written in the steps, not now).

```python
# lib/sdlc_engine/engine_roots.py (S3): no new import, no I/O but realpath on the paths the call already holds
def engine_dir():
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))   # roots()'s "engine", factored out

def location_problem(engine_dir, session_root, home, env, executable=None):
    """None, or (what, path, root): 'engine' or 'interpreter' inside the session's project (0053 contract 7).
    The same project-code rule 0052 drops an engine root by: inside realpath(session_root), and that root is not
    `/`, home or above it (_no_project, copied from core/rules/files.py:90-93, kept equal by a test)."""
    # no absolute session_root -> None (the call has no project); root = realpath(session_root)
    # for what, p in (("engine", engine_dir), ("interpreter", realpath(executable or sys.executable))):
    #     if _inside(p, root) and not (what == "engine" and _make_dev(p, root, env)): return (what, p, root)

def _make_dev(engine, root, env):
    """All four (contract 7): env ZOUJ_SDLC_DEV == root; engine == root + '/lib'; root/pyproject.toml a regular file
    of at most 64 KiB, opened O_NOFOLLOW, whose [project] table has name = "zouj-ai-sdlc" (a line reader, no
    tomllib: 3.9); root/lib/sdlc_engine a directory. Read only on this branch (an in-project engine)."""
```

```python
# lib/sdlc_engine/engine_record.py (S7 to S10): imported by cli.py, lifecycle.py and projections.py only
Engine = collections.namedtuple("Engine", "py lib version")   # sys.executable as is, engine_dir(), plugin_version()
Change = collections.namedtuple("Change", "added dropped")
class RecordRefused(ValueError): ...      # .rule ("G-FAIL-05" | "G-FAIL-07"), .reason, .procedure; str() = both lines
def running(): ...                        # Engine of this process
def update(home, add=None, prune=False):  # contract 10: dir checks, flock 5 s, read_record, merge, bounds, atomic
def repair(home, add=None):               # contract 11: None when readable; else backup, salvage, rewrite -> Report
def location_problems(engine, root, home):   # contract 5: [(what, path, reason)], in contract order
def placement(engine, home, recorded):    # contract 6: "static" | "recorded" | "unplaced"
def confirm_record(engine, opts, ask=input):  # contract 6: True only for "record" typed on a terminal
def engine_command(sub, *args):           # contract 9: "<py> -I <lib>/../bin/sdlc|-m sdlc_engine.cli <sub> <args>"
def _scratch_roots(): ...                 # /tmp, /var/tmp, /dev/shm, tempfile.gettempdir()  (test seam, in-process)
def _ancestors(path): ...                 # path, its parents, up to /                       (test seam, in-process)
def _account_home(): ...                  # pwd.getpwuid(os.geteuid()).pw_dir                (test seam, in-process)
```

```sh
# resources/templates/bindings/codex-hook.sh (S11); opencode-hook.sh is its twin (events tool | idle, adapter opencode)
#!/bin/sh
# sdlc-launcher: 1
engine_py='{{sdlc:engine-python}}'
engine_lib='{{sdlc:engine-dir}}'
engine_version='{{sdlc:engine-version}}'
# header comment (human-owned, machine-local, git-ignored; never $ZOUJ_SDLC_LIB, PYTHONPATH, PATH or this tree)
trap '…G-FAIL-05… interrupted…' TERM INT HUP
event=$1
[ "$#" -eq 5 ] && [ "$2" = --engine ] && [ "$3" = "$engine_py" ] && [ "$4" = "$engine_lib" ] \
  && [ "$5" = "$engine_version" ] || why=mismatch
[ -n "${why:-}" ] || { [ -x "$engine_py" ] && [ -d "$engine_lib/sdlc_engine" ]; } || why=missing
if [ -z "${why:-}" ]; then
  "$engine_py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters.codex import main
sys.exit(main(sys.argv[2:]))' "$engine_lib" "$event" --launcher-version "$engine_version"
  rc=$?; case $rc in 0 | 2) exit "$rc" ;; esac; why="status $rc"
fi
# contract 1's messages, home shown as ~ via ${engine_lib#"$HOME"}; user-prompt-submit | stop warn and exit 0
```

```python
# guards/human_only.py (S6), after ENV_RES (:52-63); patterns in variables (CLAUDE.md rule 3)
ENGINE_VARS = r"(ZOUJ_SDLC_LIB|ZOUJ_SDLC_DEV)"
ENGINE_VAR_RES = (
    re.compile(rf"(?<![\w$]){ENGINE_VARS}\+?="),                                   # prefix, standalone, env NAME=, -S
    re.compile(rf"\bunset\b[^;&|\n]*\b{ENGINE_VARS}\b"),
    re.compile(rf"(\s-u\s*|--unset[=\s]+){ENGINE_VARS}\b"),
    re.compile(rf"\b(export|declare|typeset|readonly|local)\b[^;&|\n]*\b{ENGINE_VARS}\b"),
    re.compile(rf"\bprintf\s+(\S+\s+)*-v\s*{ENGINE_VARS}\b"),
    re.compile(rf"\bread\b[^;&|\n]*\s{ENGINE_VARS}\b"),
    re.compile(r"\b(export|declare|typeset|readonly|local)\b[^;&|\n]*\s[^\s=;&|]*[$`{*?%]"),  # a computed name part
)
# _human_only (:322): after the G-ENV-02 branch (:338-344), `if any(r.search(plain) for r in ENGINE_VAR_RES):
#     return _block("G-ENV-06", <contract 8 reason>, <contract 8 procedure>)`
```

```python
# lifecycle.py (S15): the two ledgers merged at load, split at save; projections.Ledger goes through these
LOCAL_LEDGER = ".aiops/state/local-projections.json"
LOCAL_PATHS = (".codex/sdlc-hook.sh", ".codex/hooks.json", ".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts")
# load(root): st["projections"] |= the local ledger's entries; a path in both -> ProjectionRefused (tampered ledger)
# save(root, st): as the human, LOCAL_PATHS entries go to LOCAL_LEDGER (written only when changed, no link on its
#   path, atomic) and leave install-state; under an agent marker nothing moves and LOCAL_LEDGER isn't written
```

```python
# lib/sdlc_engine/fallback.py (S19): imported only when os.access(SYSTEM_PYTHON, os.X_OK) is False
SYSTEM_PYTHON, MARKER_DIR = "/usr/bin/python3", "/tmp"
def warn_once(route, root, session_id):
    """True when the caller shows the warning (contract 13): no usable id -> True; mkdir
    MARKER_DIR/zouj-ai-sdlc-warned.<euid>.<sha256(route\\0root\\0id)[:32]> 0o700 -> True; FileExistsError -> lstat:
    a directory owned by the euid -> False, anything else -> True (never followed, opened or removed); OSError -> True."""
def text(route): ...      # contract 13's line, plus the Codex/OpenCode or the plugin fix
```

## Steps
- [x] **S1**: Isolate `HOME` in the test suite and fail the run when the real engines record changes (R-19)
  - Files:
    - `tests/helpers.py` (modify):
      - `REAL_RECORD`, the snapshot taken at import: `(lexists, st_mtime_ns, st_size, sha256)` of
        `<pwd.getpwuid(os.getuid()).pw_dir>/.config/zouj-ai-sdlc/engines`, never following a link and never reading
        more than 64 KiB;
      - `real_record_changed()`, which compares it again;
      - `HomeIsolation`, a mixin whose `setUp` makes `<tmp>/<name>.home` (`0700`) and sets `HOME` in `self.env` (when
        present) and in `os.environ`, and whose `tearDown` restores `HOME` and fails the test when
        `real_record_changed()`;
      - `RepoCase.setUp` (`:162-203`) uses it before the first `git` or engine call.
    - `tests/test_home_isolation.py` (create);
    - `tests/test_zz_real_record.py` (create): the module discovery runs last (`unittest discover` sorts by name),
      which re-checks the snapshot after the whole run (contract 16, "`make test` compares it again");
    - the test classes outside `RepoCase` that run `bind`, `repair`, `upgrade`, `unbind` or a guard in-process and
      don't already set `HOME` (each gains `HomeIsolation`): `test_projections.TmpRoot`, `test_bindings`'s cases,
      `test_codex_adapter`'s and `test_opencode_adapter`'s in-process cases, and `test_core_parity`. Each subprocess
      test already passes its own `HOME` (`test_codex_launcher.py:57`, `test_conformance.py:202`,
      `test_engine_protection.py:204`); S1 lists any that doesn't and fixes it in the same step.
  - Test first: `cd tests && python3 -m unittest test_home_isolation -v` is red: `HomeIsolation`,
    `REAL_RECORD` and `real_record_changed` don't exist (ImportError).
    - `RepoCaseHome::test_home_is_temporary`: in a `RepoCase`, `os.environ["HOME"]`, `self.env["HOME"]` and
      `Path.home()` are the per-test directory, which is mode `0700` and isn't the account's home.
    - `RepoCaseHome::test_engine_reads_the_temp_home`: `engine_roots.read_record(os.environ["HOME"])` sees a record
      written in the temp home, and an unreadable one there raises.
    - `RepoCaseHome::test_restored_after`: after `tearDown`, `HOME` is the value it had before `setUp`.
    - `Snapshot::test_detects_a_change`: with `REAL_RECORD`'s path patched to a temp file, each of a write, a removal
      and a creation makes `real_record_changed()` true, and an unchanged file keeps it false.
    - `Snapshot::test_teardown_fails_the_changing_test`: a throwaway `HomeIsolation` case whose test writes to the
      patched path is reported as a failure by `tearDown`, through `unittest.TestResult`.
  - Green: the helpers and the mixin. Then the whole suite against the baseline: any test whose result changes
    because it read the real home (for example `projections.plugin_enabled`'s `~/.claude/settings.json`) is fixed to
    set what it needs in the temp home, and each such test is named in the Deviation log.
  - Covers: AC-3

- [x] **S2**: Register G-FAIL-07 and map `EngineInProject` to it in the port (contracts 5, 7, 14)
  - Files:
    - `lib/sdlc_engine/core/errors.py` (modify): `EngineInProject(GuardError)` with `what` (`"engine"` or
      `"interpreter"`), `path` and `root`. The message names no absolute path;
    - `lib/sdlc_engine/core/port.py` (modify): `LOCATION_REASON`, `LOCATION_PROCEDURE` (contract 7's block text,
      `short()` for `~`), and a `from_error` branch (`:31-50`) returning `Decision.block("G-FAIL-07", hook, …)`;
    - `lib/sdlc_engine/resources/defaults/rules` (modify): contract 14's `G-FAIL-07` line after `G-FAIL-06` (`:98`);
    - `lib/sdlc_engine/resources/defaults/rules.md` (modify): `## G-FAIL-07`, with the *Why* (an engine or interpreter
      the agent can change, or one bound from a directory others can write) and the *Instead* (contracts 5 to 7's
      procedures, `make dev`'s exception);
    - `tests/test_engine_location.py` (create).
  - Test first: `cd tests && python3 -m unittest test_engine_location.Port -v` is red: `errors.EngineInProject`
    doesn't exist (AttributeError).
    - `Port::test_engine_block_text`: `port.from_error(EngineInProject("engine", <home>/p/lib, <home>/p),
      "guard-files").message()` equals contract 7's two lines, with `'~/p/lib'`, `'~/p'` and
      `(details: sdlc why G-FAIL-07)`. No absolute home path appears.
    - `Port::test_interpreter_block_text`: the same with `"interpreter"` names `the interpreter these guards run`.
    - `Port::test_decide_maps_it`: a rule injected through `port.decide(call, rules=…)` that raises it gives
      G-FAIL-07, not the "failed internally" G-FAIL-05.
    - `Port::test_why`: `sdlc why G-FAIL-07` (a `python3 -I bin/sdlc` subprocess) prints the title and both
      contract-5 and contract-7 procedures.
  - Green: the class, the branch and the registry. `tests.test_rules` (Coverage: emitted by `port.py`),
    `tests.test_core` (`test_core_reads_no_harness_shape`) and the baseline.
  - Covers: AC-2

- [x] **S3**: Add `engine_roots.location_problem`, with the interpreter test and the four `make dev` conditions (R-5, R-6)
  - Files:
    - `lib/sdlc_engine/engine_roots.py` (modify): `engine_dir()` factored out of `roots()` (`:156`, same value),
      `_inside` and `_no_project` (copies), `location_problem` and `_make_dev`, as in the Approach sketch;
    - `tests/test_engine_location.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_location.Location -v` is red: `location_problem`
    doesn't exist (AttributeError). Each test builds temp trees under a temp home.
    - `Location::test_engine_inside_project`: an engine at `<proj>/lib`, at `<proj>/.venv/lib/python3.x/site-packages`
      and at `<proj>/vendor/x` → `("engine", path, root)`; one outside → None.
    - `Location::test_interpreter_inside_project` (open question 6): `executable=<proj>/.venv/bin/python3`, a link to
      `/usr/bin/python3` inside the project included (its real path is outside → None), and a real file there →
      `("interpreter", …)`.
    - `Location::test_no_project`: a session root of `/`, the home directory and a directory above it → None, for an
      engine below it (0052 F-2's rule).
    - `Location::test_links`: a session root reached through a link, and an engine path through a link into the
      project, are compared real to real.
    - `Location::test_no_project_copy_equal`: `engine_roots._no_project` and `core.rules.files._no_project` agree on a
      table of 12 (root, home) pairs.
    - `MakeDev::test_all_four_pass`: a fake checkout (`pyproject.toml` with `[project]` `name = "zouj-ai-sdlc"`,
      `lib/sdlc_engine/`), `env={"ZOUJ_SDLC_DEV": <real root>}` and the engine `<root>/lib` → None.
    - `MakeDev::test_each_condition_alone_refused`, one subTest each: no variable; the variable naming another
      directory or the unresolved form of a linked root; the engine at `<root>/lib/sub`; a `pyproject.toml` naming
      another project, with the name outside `[project]`, a link, a FIFO or over 64 KiB; no `lib/sdlc_engine/`. Each
      gives `("engine", …)`.
    - `MakeDev::test_not_for_the_interpreter`: an in-project interpreter is refused under all four conditions.
    - `MakeDev::test_reads_only_on_that_branch`: with an engine outside the project, `open` and `os.open` (mocked) are
      never called, so the cost is in-process only (R-17).
  - Green: the function. `tests.test_engine_roots` (unchanged `roots()`), `tests.test_engine_protection` and the
    baseline.
  - Covers: AC-2

- [x] **S4**: Block the guard calls on an in-project engine in the adapters, and warn on the prompt, stop and idle hooks (contract 7)
  - Files:
    - `lib/sdlc_engine/adapters/claude_code.py` (modify):
      - `to_call` (`:135-187`) calls `engine_roots.location_problem(engine_roots.engine_dir(), root, home, env)`
        once, before either `ToolCall(…)`, and raises `errors.EngineInProject`. `main` already maps a `GuardError`
        through `port.from_error` (`:331-333`);
      - `_inner_main` (`:254-264`): post-edit-format and stop-verify print contract 7's `zouj-ai-sdlc: warning: …`
        line on stderr, skip their work and exit 0 (Contract 1, *Failure*). A second stop stays first;
      - `location_warning(root, env)`, the shared helper;
    - `lib/sdlc_engine/adapters/codex.py` (modify): `_core` (`:333-351`) already catches `GuardError`. `_prompt_main`
      (`:629`) and `_stop_main` (`:663`) call `cc.location_warning` with the payload's root first: a warning, no
      approval, no `make check`;
    - `lib/sdlc_engine/adapters/opencode.py` (modify): `_idle_main` does the same;
    - `tests/test_engine_location.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_location.Adapters -v` is red: every call is allowed.
    Each case copies the checkout's `lib/` into `<proj>/lib` of a temp git repo, with a `.aiops/` scaffold and an
    isolated `HOME`, and runs it in a `python3 -I` subprocess from that copy.
    - `Adapters::test_guard_calls_blocked`: Claude Code `claude_code.main(["files"])` on a Write, `["read"]` on a
      Read and `["bash"]`; Codex `pre-tool-use` on a shell call and an `apply_patch`; OpenCode `tool` on `shell`,
      `write` and `read`. Each exits 2 with `BLOCKED [G-FAIL-07]`, the same reason text, and `'~/…/lib'`.
    - `Adapters::test_other_hooks_warn`: Claude Code `stop-verify` and `post-edit-format`, Codex `user-prompt-submit`
      with `Plan Approved 0001` and `stop`, OpenCode `idle`. Each exits 0 with one `zouj-ai-sdlc: warning:` line,
      writes no approval commit and runs no `make` (a `make` stub first on `PATH` records nothing).
    - `Adapters::test_engine_outside_as_before`: the same calls from the checkout's own `lib/`, with the temp repo as
      the project, are decided as before (allowed, or the same block).
    - `Adapters::test_make_dev_exception`: a temp checkout copy (with `pyproject.toml`) as both the project and the
      engine, with `ZOUJ_SDLC_DEV` set to its real path → allowed; without the variable → G-FAIL-07.
  - Green: the adapter calls. Then `tests.test_core_parity` (911 entries unchanged), `tests.test_conformance`
    (Codex 758 / 726 / 32 / 153, OpenCode 894 / 861 / 33 / 17), `tests.test_engine_protection`, `tests.test_codex_*`,
    `tests.test_opencode_*` and the baseline. Any test that runs a hook with this checkout as the project (for
    example `test_assets.ProtectionIdentity`) gets `ZOUJ_SDLC_DEV` set to `ROOT` in its environment, and is named in
    the Deviation log.
  - Covers: AC-2

- [x] **S5**: Block the gate guard's calls and warn on the plugin's non-guard events on an in-project engine **[human may apply: `guards/`]**
  - Files:
    - `lib/sdlc_engine/guards/bash.py` (modify): `_check_bash_bounded` (`:169-177`), after the roots, calls
      `engine_roots.location_problem(engine_roots.engine_dir(), _session_root(cwd), home, os.environ)` and answers
      with `_location_refusal(e)` (contract 7's text from `core.port`, hook `zouj-ai-sdlc`);
    - `lib/sdlc_engine/guards/edit.py` (modify): `check_edit` (`:43-49`), the same after its roots;
    - `lib/sdlc_engine/guards/commands.py` (modify): `_location_refusal`, beside `_record_refusal`;
    - `lib/sdlc_engine/guards/__init__.py` (re-export), `tests/fixtures/guards-v0.4.3.json`
      (`_check_bash_bounded`, `check_edit`, the new `_location_refusal`) and `tests/fixtures/guards-layout.json`;
    - `lib/sdlc_engine/cli_hooks.py` (modify): `_dispatch` (`:211`) for `prompt`, `session-start` and `post-edit`
      prints the warning (stdout `{"systemMessage": …}` for `session-start` and `prompt`, as `hook_profile` shows
      the human) and returns 0 before the handler. An approval is never made from an in-project engine;
    - `tests/test_engine_location.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_location.GateGuard -v` is red. It uses `RepoCase` with
    the engine copied in-project, as in S4, through `hooks/engine.sh` of that copy.
    - `GateGuard::test_pre_bash_and_pre_edit_blocked`: `pre-bash` on `ls`, in an initialized repo and in one without
      `.aiops/` (every repo), and `pre-edit` on a Write → exit 2, G-FAIL-07.
    - `GateGuard::test_codex_in_process_gate`: the Codex adapter's `_gate` gets the same block through
      `_SESSION_ROOT` (`codex.py:364-374`).
    - `GateGuard::test_prompt_never_approves`: `prompt` with `Plan Approved 0001` → exit 0, a warning, no approval
      commit (`git log` unchanged), and `plan.md` still `Draft`.
    - `GateGuard::test_session_start_and_post_edit_warn`: exit 0 with the warning and no card.
  - Green: the calls. `tests.test_guards`, `tests.test_guards_package` (fixtures), `tests.test_human_only_0052`,
    `tests.test_engine_protection`, `tests.test_core_parity`, `tests.test_conformance`, `tests.test_shell_hooks` and
    the baseline.
  - Covers: AC-2

- [x] **S6**: Refuse the agent's `ZOUJ_SDLC_LIB` and `ZOUJ_SDLC_DEV` settings in every repo (G-ENV-06) **[human may apply: `guards/`]**
  - Files:
    - `lib/sdlc_engine/guards/human_only.py` (modify): `ENGINE_VARS`, `ENGINE_VAR_RES` after `ENV_RES` (`:52-63`),
      and the G-ENV-06 branch in `_human_only` after G-ENV-02 (`:338-344`), with contract 8's reason and procedure;
    - `lib/sdlc_engine/guards/__init__.py` (re-export), and both guards fixtures (`ENGINE_VARS`, `ENGINE_VAR_RES` new;
      `_human_only`'s `sha256`);
    - `lib/sdlc_engine/resources/defaults/rules` (modify): contract 14's `G-ENV-06` line after `G-ENV-02` (`:19`);
    - `lib/sdlc_engine/resources/defaults/rules.md` (modify): `## G-ENV-06`;
    - `tests/test_human_only_0053.py` (create, with the Write tool: its fixtures hold `ZOUJ_SDLC_LIB=`).
  - Test first: `cd tests && python3 -m unittest test_human_only_0053 -v` is red: every form below passes
    `check_bash`. The class is a `RepoCase`, and each case runs in the initialized repo, in a repo without `.aiops/`
    and in a directory with no repo (ADR 0004).
    - `EngineVars::test_refused`, a subTest per form and per name (`ZOUJ_SDLC_LIB`, `ZOUJ_SDLC_DEV`), each
      G-ENV-06 with contract 8's text:
      - `NAME=/x sdlc status`, `NAME=/x`, `NAME+=:/y`, `a=1 NAME=/x make check`;
      - `export NAME=/x`, `export NAME`, `declare -x NAME=/x`, `typeset -x NAME`, `readonly NAME`, `local NAME=/x`;
      - `env NAME=/x make`, `env -i -S 'NAME=/x make'`, `env -u NAME make`, `env --unset=NAME make`, `unset NAME`;
      - `printf -v NAME %s /x`, `read -r NAME <<<'/x'`;
      - the computed names `export ${n}=/x`, `declare -x "Z${s}"=/x`, ``export `echo NAME`=/x``;
      - inside `bash -c '…'` and after `cd /tmp &&`.
    - `EngineVars::test_reads_pass`: `echo "$NAME"`, `echo ${NAME:-unset}`, `[ -n "$NAME" ] && echo y`,
      `test -z "$NAME"`, `grep -rn NAME docs`, `rg NAME lib`, `cat docs/NAME.md` → `check_bash` returns None.
    - `EngineVars::test_after_env_02`: `CLAUDECODE= ZOUJ_SDLC_LIB=/x x` is G-ENV-02 (the earlier check), so G-ENV-02's
      decisions are unchanged.
    - `EngineVars::test_registry`: `sdlc why G-ENV-06` prints contract 14's title.
  - Green: the patterns and the branch. `tests.test_guards` (`HumanOnlyEveryRepo`, `:1296`), `tests.test_rules`
    (Coverage), `tests.test_guards_package`, `tests.test_core_parity` (911 entries unchanged: no corpus command sets
    either name, checked with `grep -c ZOUJ_SDLC tests/fixtures/guard-corpus.json` = 0 while drafting this plan),
    `tests.test_conformance` and the baseline.
  - Covers: AC-4

- [x] **S7**: Write the engines record: add, keep, bounds, lock and atomic rename (contract 10)
  - Files:
    - `lib/sdlc_engine/engine_record.py` (create, with the Write tool): `Engine`, `Change`, `RecordRefused`,
      `running()`, `update(home, add=None, prune=False)` (the prune argument is accepted and implemented in S8);
    - `lib/sdlc_engine/projections.py` (modify): `atomic_write` (`:85-108`) gains an optional directory fsync,
      `fsync_dir=False`, so its other callers are unchanged;
    - `tests/test_engine_record.py` (create).
  - Test first: `cd tests && python3 -m unittest test_engine_record.Writer -v` is red (no module). Every test uses a
    `HomeIsolation` temp home.
    - `Writer::test_creates_with_header`: no `~/.config/` → `update(home, add=E)` creates `~/.config/zouj-ai-sdlc/`
      (`0700`) and `engines` (`0600`) holding `zouj-ai-sdlc-engines 1` and `E`. `read_record` returns `(E,)`.
      `Change.added == (E,)`.
    - `Writer::test_keeps_lines_and_order`: comments, blank lines and two entries stay byte for byte, and the new
      entry is appended.
    - `Writer::test_no_duplicate`: adding an entry already there writes nothing (same inode and mtime) and returns
      an empty `Change`.
    - `Writer::test_bounds`: a record with 256 entries, and one that would pass 64 KiB, refuse the add with
      contract 10's fix, and the file is unchanged.
    - `Writer::test_unreadable_refused`: each 0052 unreadable shape (a link, `0664`, no header, a bad line) →
      `RecordRefused` G-FAIL-05 naming `sdlc repair`, and the file is unchanged.
    - `Writer::test_directory_checks`: a `zouj-ai-sdlc` directory that is a link, a file, `0770`, or owned by another
      user (`os.lstat` mocked) is refused, and nothing is created.
    - `Writer::test_atomic`: a failure injected into `os.replace` leaves the old record and no `.engines-*` temp file;
      a failure in `os.fsync` does the same.
    - `Writer::test_lock`: with `engines.lock` held by another process (`fcntl.flock` in a child), `update` refuses
      after the deadline (patched to 0.2 s) with `another sdlc command is writing the engines record`. Without
      `fcntl` (patched to None), it refuses.
    - `Writer::test_entry_rule`: an engine that `_entry_problem` refuses (not normal, a control character, home) is
      never written: `RecordRefused`.
    - `Imports::test_not_loaded_by_hooks`: in a `python3 -I` subprocess, importing `adapters.claude_code`, `cli`,
      `cli_hooks` and `guards` leaves `engine_record` out of `sys.modules`. `test_canonical`'s
      `test_hook_cold_start_skips_renderer` gains the name.
  - Green: the module. `tests.test_projections` (`atomic_write` callers) and the baseline.
  - Covers: AC-3

- [x] **S8**: Prune entries whose directory is gone, and repair an unreadable record (contracts 10, 11)
  - Files:
    - `lib/sdlc_engine/engine_record.py` (modify): `prune=True` in `update`, and `repair(home, add=None)`;
    - `lib/sdlc_engine/core/port.py` (modify): `RECORD_PROCEDURE` (`:24-28`) becomes contract 11's text;
    - `tests/test_engine_roots.py` (modify): `Message::test_g_fail_05_text`'s expected procedure;
    - `tests/test_engine_record.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_record.Prune test_engine_record.Repair -v` is red
    (`prune` drops nothing; `repair` doesn't exist).
    - `Prune::test_gone_dropped`: three entries, one missing, one whose parent is a file (`NotADirectoryError`), one
      existing → the first two are dropped and the third is kept. `Change.dropped` lists the two.
    - `Prune::test_errors_keep`: an entry whose `lstat` raises `PermissionError` (mocked) is kept.
    - `Prune::test_never_deletes_the_file`: pruning the last entry leaves the header only.
    - `Repair::test_backup_and_salvage`: an unreadable record (mode `0666`, holding a bad line, an existing entry and
      an entry whose directory is gone) → `engines.bak` holds the old bytes (mode `0600`), and the new record holds
      the header and the existing entry. The report says `Dropped lines: 3 (not an absolute path), 5 (directory
      gone)`, with no dropped text.
    - `Repair::test_link_moved_not_followed`: a record that is a link to a file elsewhere → the link itself becomes
      `engines.bak`, and its target is unchanged and unread.
    - `Repair::test_numbered_backups`: with `engines.bak` present, the backup is `engines.bak.1`. With `.bak` and
      `.bak.1` to `.bak.9` present, repair refuses and names them, changing nothing.
    - `Repair::test_adds_the_running_engine`: with `add=E`, the new record holds `E`.
    - `Repair::test_readable_is_untouched`: a readable record → `repair` returns None and writes nothing.
    - `Repair::test_non_utf8_and_oversize`: a non-UTF-8 file and one over 64 KiB are salvaged from their first 64 KiB,
      line by line.
    - `Message::test_g_fail_05_names_repair`: `port.from_error(EngineRecordUnusable(...), "guard-read")`'s procedure
      starts `tell the human; they run sdlc repair in their own terminal (it backs the record up`.
  - Green: prune and repair. `tests.test_engine_roots`, `tests.test_engine_protection`
    (`test_unreadable_record_blocks_every_guard`: same rule id, new procedure) and the baseline.
  - Covers: AC-3

- [x] **S9**: Refuse an engine inside a project, under a temporary or writable directory, or unquotable, at bind time (contract 5)
  - Files:
    - `lib/sdlc_engine/engine_record.py` (modify): `location_problems(engine, root, home)`, `_scratch_roots`,
      `_ancestors`, `_unquotable(path)` and `_VERSION_RE` (the Data model's path and version rules), and the message
      builder `location_refusal(command, problem)` (contract 5's text, `G-FAIL-07`);
    - `tests/test_engine_record.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_record.Location -v` is red (no function). Fixture trees
    sit under a test base directory. `_scratch_roots` and `_ancestors` are patched in-process so that base counts as
    outside every temp directory and the walk stops there, except in the unpatched test.
    - `Location::test_inside_the_bound_repo`: an engine under the repo, and an interpreter under the repo both as
      written and only as resolved (a link from outside into it, and a link from inside to outside).
    - `Location::test_below_a_git_ancestor`: an engine in another work tree (`.git` a directory) and in a worktree
      (`.git` a file). A home directory that is a git repository doesn't count, and nor does anything above home.
    - `Location::test_world_or_group_writable`: an ancestor at `0777`, at `1777` (sticky), at `0775` with a group
      other than the user's private group (`grp`/`pwd` mocked), and owned by another user (`os.stat` mocked) are each
      refused. `0775` with the private group (gid, name and no other members) is accepted.
    - `Location::test_scratch_lexical`: `/tmp/x`, `/var/tmp/x`, `/dev/shm/x` and `tempfile.gettempdir()/x` are
      refused whatever their modes (the lexical rule, unpatched).
    - `Location::test_unquotable`: paths holding `'`, `"`, `\`, a backquote, `$`, a control character, non-UTF-8
      bytes or 4,096 bytes, and a version `1.0` or `1.0.0;x`, are refused. A space and `é` are accepted.
    - `Location::test_too_wide`: an engine directory of `/` or home → refused.
    - `Location::test_message`: contract 5's text for each reason, with `~`, `sdlc bind codex` or `sdlc repair`, and
      `(details: sdlc why G-FAIL-07)`.
    - `Location::test_unpatched_refuses_temp_and_checkout`: with no patch, the running checkout's engine (this
      repository, a git work tree) and a copy under `tempfile.mkdtemp()` are both refused.
  - Green: the checks. The baseline.
  - Covers: AC-2

- [x] **S10**: Decide placement (static, recorded, unplaced), the typed `record` prompt and the human's command (contracts 6, 9)
  - Files:
    - `lib/sdlc_engine/engine_record.py` (modify): `placement`, `_account_home`, `_system_site(engine)`,
      `confirm_record(engine, opts, ask=input)`, `placement_refusal(command, engine, agent)`, `engine_command`;
    - `lib/sdlc_engine/cli.py` (modify): `if __name__ == "__main__": sys.exit(main())` at the end, so
      `-m sdlc_engine.cli` runs (contract 9);
    - `lib/sdlc_engine/resources/defaults/toolchain-paths` (modify): `/opt/homebrew/*`, `/usr/local/Cellar/*`,
      `/home/linuxbrew/.linuxbrew/*` and `*/.linuxbrew/*`, each with its reason (contract 6, flag 3);
    - `tests/test_plugin_tree.py` (modify): `LIST_SHA256["toolchain-paths"]` (`:603`);
    - `tests/test_engine_record.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_record.Placement test_engine_record.Command -v` is red
    (no functions).
    - `Placement::test_static`: with `_account_home` patched to the temp home (equal to `$HOME`), engines under
      `~/.local/share/uv/tools/zouj-ai-sdlc/lib/python3.12/site-packages`, `~/.pyenv/versions/3.12.1/lib/…` and
      `~/.local/share/pipx/venvs/zouj-ai-sdlc/lib/…` → `"static"`. Engines under `/opt/homebrew/lib/…`,
      `/usr/local/Cellar/…` and `<home>/.linuxbrew/…` (lexical: no such tree is needed) → `"static"`.
    - `Placement::test_not_static`: `~/.local/lib/python3.12/site-packages` (`pip --user`), `~/evil/.local/share/uv/x`
      (the `*/` form isn't the anchor), a checkout, and an account home other than `$HOME` → `"unplaced"`.
    - `Placement::test_system_site`: an engine in a mocked `purelib` of an interpreter whose `base_prefix` is `/usr`,
      with every ancestor root-owned at `0755` (`os.stat` mocked) → `"static"`. One group-writable ancestor →
      `"unplaced"`.
    - `Placement::test_recorded`: an engine listed in the record as read before the command → `"recorded"`.
    - `Confirm::test_record_typed`: a TTY (`setup._is_tty` patched) and `ask` returning `record` → True. The prompt
      text equals contract 6's, with `~`.
    - `Confirm::test_refusals`: `yes`, an empty answer, `--yes`, `--dry-run` and no TTY → False, with contract 6's
      refusal text (G-FAIL-07, the printed command).
    - `Command::test_forms`: a checkout-shaped engine (`<lib>/../bin/sdlc` a regular file) →
      `<py> -I <lib>/../bin/sdlc bind codex`. A package-shaped one → `<py> -I -m sdlc_engine.cli repair --force`.
      Each path is `shlex.quote`d, a space included.
    - `Command::test_module_entry_runs`: `python3 -I -m sdlc_engine.cli --version`, with the checkout's `lib/` as
      the working directory of a subprocess, prints `zouj-ai-sdlc <version>`.
    - `Toolchain::test_homebrew_listed`: an Edit/Write into `/opt/homebrew/lib/x.py` through `claude_code.main(["files"])`
      in-process is G-TOOL-04 naming the Homebrew reason, and a shell write there through `check_bash` is G-TOOL-04.
  - Green: the functions and the list. `tests.test_plugin_tree`, `tests.test_engine_protection.Toolchain`,
    `tests.test_core_parity`, `tests.test_conformance` and the baseline.
  - Covers: AC-4

- [x] **S11**: Render the engine constants into the Codex and OpenCode launchers (contract 1, R-1, R-3)
  - Files:
    - `lib/sdlc_engine/resources/templates/bindings/codex-hook.sh` (modify): as in the Approach sketch;
    - `lib/sdlc_engine/resources/templates/bindings/opencode-hook.sh` (modify): its twin (`tool`, `idle`);
    - `lib/sdlc_engine/projections.py` (modify): `render_engine(text, engine)`, which refuses an engine that fails
      the path or version rule (`ProjectionRefused`) before substituting the three placeholders. `_codex_hooks`
      (`:673-681`) and `_opencode_files` (`:697-703`) render with `engine_record.running()`;
    - `tests/fixtures/launchers/codex-hook-0.7.4.sh` and `opencode-hook-0.7.4.sh` (create, with the Write tool):
      `main`'s bytes, pinned by sha256 in the test, the pre-F2 launchers of R-16;
    - `tests/helpers.py` (modify): `render_launcher(harness, dest, py, lib, version)`, through `render_engine`;
    - `tests/test_codex_launcher.py`, `tests/test_opencode_launcher.py` (modify): `Launcher` runs a rendered
      launcher with `--engine …`. The `ZOUJ_SDLC_LIB` cases move to a new `PreF2Launcher` class that runs the
      fixtures;
    - `tests/test_conformance.py` (modify): `_codex` (`:201-208`) and `Gates.env_for` (`:355-363`) run a launcher
      rendered with `sys.executable` and `LIB`, with `--engine`, and no `ZOUJ_SDLC_LIB`;
    - `tests/test_launcher_constants.py` (create).
  - Test first: `cd tests && python3 -m unittest test_launcher_constants.Launchers -v` is red: the template has no
    marker, no placeholders and no argument check. It uses `test_codex_launcher`'s fake engine, which logs the
    `argv` and `sys.executable` it was run with.
    - `Launchers::test_constants_block`: a rendered launcher's lines 2 to 5 are exactly `# sdlc-launcher: 1`,
      `engine_py='…'`, `engine_lib='…'` and `engine_version='…'`, before any command.
    - `Launchers::test_runs_the_recorded_engine` (AC-1): the fake engine in a `--without-pip` venv. The launcher is
      run with a planted `python3` first on `PATH` (logging if run), `ZOUJ_SDLC_LIB` naming a planted engine, a
      planted `lib/sdlc_engine/` in the cwd and `PYTHONPATH` set. Only the recorded engine runs, by the venv's own
      `bin/python` (unresolved), with `--launcher-version <v>`.
    - `Launchers::test_mismatch_blocks`: no `--engine`, a different interpreter, directory or version, and a sixth
      argument → `pre-tool-use` and `tool` exit 2 with contract 1's mismatch text. `user-prompt-submit`, `stop` and
      `idle` exit 0 with one warning line.
    - `Launchers::test_missing_engine`: the interpreter removed, not executable, or `sdlc_engine/` removed → guard
      events G-FAIL-04 naming `sdlc repair` and `~` (AC-1's "once that engine is removed"). The others warn.
    - `Launchers::test_status_mapping`: 0 and 2 pass, 1, 3 and a crash are G-FAIL-04, and a signal is G-FAIL-05
      (as `test_codex_launcher.Launcher`).
    - `Launchers::test_never_reads`: the rendered text names no `ZOUJ_SDLC_LIB`, `PYTHONPATH`, bare `python3` or
      `-m sdlc_engine`.
    - `Render::test_refuses_unquotable`: `render_engine` with an engine path holding `'` or `$`, or a version `1.0`,
      raises `ProjectionRefused` and returns no bytes.
    - `PreF2::test_old_launchers_run`: the two fixtures run the current engine through `$ZOUJ_SDLC_LIB` and pass the
      bare event (`codex.main([event])`). The decisions equal those of a rendered launcher on `ls` and `rm -rf /`.
  - Green: the templates, `render_engine` and the moved tests. `tests.test_conformance` (the counts unchanged),
    `tests.test_codex_launcher`, `tests.test_opencode_launcher`, `tests.test_projection_integration` and the baseline.
  - Covers: AC-1, AC-5

- [x] **S12**: Carry the constants in the OpenCode plugin, spawn the launcher with `--engine`, and pass warnings on (contract 2, R-2)
  - Files:
    - `lib/sdlc_engine/resources/templates/bindings/opencode-plugin.ts` (modify): `// sdlc-launcher: 1` and
      `const ENGINE = Object.freeze({ py: {{sdlc:engine-python-json}}, lib: …, version: … })` under the header;
      `run()` spawns `[…/.opencode/sdlc-hook.sh, event, "--engine", ENGINE.py, ENGINE.lib, ENGINE.version]` (`:41`);
      `FIX` (`:11`) becomes contract 2's text; on exit 0, stderr lines starting `zouj-ai-sdlc: warning:` go to
      `console.warn`;
    - `lib/sdlc_engine/projections.py` (modify): `render_engine` also fills the `-json` placeholders with
      `json.dumps(…, ensure_ascii=True)`;
    - `tests/test_opencode_plugin.py`, `tests/test_opencode_launcher.py::PluginText` (modify: the shape test reads
      the constants block);
    - `tests/test_launcher_constants.py`.
  - Test first: `cd tests && python3 -m unittest test_launcher_constants.OpenCodePlugin -v` is red. It runs the node
    harness (`tests/fixtures/opencode-plugin-harness.mjs`) on a rendered plugin and launcher.
    - `OpenCodePlugin::test_constants`: the plugin's first lines after the header are the marker and the frozen
      `ENGINE`, whose values parse as JSON and equal the launcher's constants.
    - `OpenCodePlugin::test_spawn_args`: the spawned `argv` (a stub `/bin/sh` path is impossible, so the launcher is a
      rendered one whose fake engine logs `argv`) is `[launcher, "tool", "--engine", py, lib, version]`.
    - `OpenCodePlugin::test_disagreement_refuses`: a plugin rendered for one engine and a launcher for another → a
      `tool` call throws `BLOCKED [G-FAIL-04]` (the launcher's mismatch), and `idle` only warns.
    - `OpenCodePlugin::test_warning_passed_on`: a fake engine that exits 0 with `zouj-ai-sdlc: warning: x` on stderr →
      `console.warn` receives it. Other stderr on exit 0 is dropped.
    - `OpenCodePlugin::test_still_plain`: one import (`node:child_process`), no type syntax (`PluginText`'s checks).
  - Green: the plugin. `tests.test_opencode_plugin`, `tests.test_opencode_launcher`, `tests.test_conformance`
    (OpenCode counts) and the baseline.
  - Covers: AC-1

- [x] **S13**: Accept exactly `[event]` or `[event, "--launcher-version", v]` in the Codex and OpenCode adapters (contract 3)
  - Files:
    - `lib/sdlc_engine/adapters/codex.py` (modify): `main` (`:682-708`) reads `argv` through
      `_launcher_args(argv) -> (event, version | None, problem | None)`, keeps `integration_version[0]` for F3, and on
      a problem: `pre-tool-use` → G-FAIL-05 (`the launcher passed arguments this engine doesn't know`, procedure
      `run sdlc repair in your own terminal`), and the prompt and stop events → one warning line, then as before;
    - `lib/sdlc_engine/adapters/opencode.py` (modify): `main` (`:456-475`), the same through `codex._launcher_args`;
    - `tests/test_launcher_constants.py`.
  - Test first: `cd tests && python3 -m unittest test_launcher_constants.AdapterArgs -v` is red: extra arguments are
    ignored today (`codex.py:684`).
    - `AdapterArgs::test_accepted`: `[event]` and `[event, "--launcher-version", "0.7.4"]` decide `ls` the same way,
      and `integration_version[0]` is None or `"0.7.4"`.
    - `AdapterArgs::test_refused_on_guard_events`: `["pre-tool-use", "--launcher-version"]`,
      `[…, "--launcher-version", "1.0"]`, `[…, "--x", "1"]` and `[…, "--launcher-version", "0.7.4", "y"]` → exit 2,
      G-FAIL-05 with contract 3's text. The same for OpenCode `tool`.
    - `AdapterArgs::test_warn_on_other_events`: the same `argv` on `user-prompt-submit`, `stop` and `idle` → exit 0
      with one warning.
    - `AdapterArgs::test_decides_nothing`: a version `9.9.9` changes no decision (F3 checks it).
  - Green: the parser. `tests.test_codex_adapter`, `tests.test_opencode_adapter`, `tests.test_conformance` and the
    baseline.
  - Covers: AC-1

- [x] **S14**: Name the recorded engine in `.codex/hooks.json`'s three commands, and say so in the notes (contract 4, R-8)
  - Files:
    - `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json` (modify): each command gains
      ` --engine '{{sdlc:engine-python}}' '{{sdlc:engine-dir}}' '{{sdlc:engine-version}}'` after its event word,
      the `core.worktree` check unchanged;
    - `lib/sdlc_engine/projections.py` (modify): `_codex_hooks` renders the template text before `json.loads`;
      `CODEX_NOTE` and `OPENCODE_NOTE` gain contract 4's lines;
    - `tests/test_codex_launcher.py::HookTemplate` (modify);
    - `tests/test_launcher_constants.py`.
  - Test first: `cd tests && python3 -m unittest test_launcher_constants.CodexHooks -v` is red.
    - `CodexHooks::test_commands_name_the_engine`: each of the three rendered commands ends
      `<event> --engine '<py>' '<lib>' '<version>' || exit 2`. PreToolUse's and UserPromptSubmit's start with the
      `core.worktree` check, byte-equal to `main`'s (pinned by sha256 of that prefix).
    - `CodexHooks::test_repoint_changes_the_file` (AC-4): rendering for a second engine (another directory, another
      interpreter, another version, one at a time) changes each of the three items' text, so the ledger hash
      changes.
    - `CodexHooks::test_end_to_end`: `sh -c '<rendered PreToolUse command>'` in a temp git repo holding a rendered
      launcher runs the fake engine. The same command with a launcher rendered for another engine is refused
      (G-FAIL-04, the mismatch text naming `/hooks`).
    - `CodexHooks::test_notes`: `CODEX_NOTE` holds `~`-shown `<lib>, <version>`, `machine-local (git-ignored)` and
      `~/.codex/hooks.json`, and its last line, like `OPENCODE_NOTE`'s, is contract 4's.
  - Green: the template and the notes. `tests.test_codex_launcher`, `tests.test_projection_integration`
    (`CodexBind.NOTE` keeps `ZOUJ_SDLC_LIB`, now in the "never" line), `tests.test_projections` and the baseline.
  - Covers: AC-4

- [x] **S15**: Keep the four engine-bearing files in a machine-local ledger, git-ignored, and move a committed binding (contract 15, R-23)
  - Files:
    - `lib/sdlc_engine/lifecycle.py` (modify): `LOCAL_LEDGER`, `LOCAL_PATHS`, the merge in `load` (`:44-54`) and the
      split in `save` (`:76-79`), as in the Approach sketch. `ensure_ignored(root, harness)` and
      `drop_ignored(root, harness)`, the Data model's `.gitignore` lines, each preceded by one comment line, added
      only when missing and removed exactly (`cmd_uninstall`'s rule, `:1124-1131`). `tracked_local(root)`, one
      `git ls-files -- <LOCAL_PATHS>`. `MIGRATION_NOTE`, contract 15's text;
    - `lib/sdlc_engine/projections.py` (modify): `validate_ledger` refuses a path recorded in both ledgers;
      `Ledger.save` (`:1990-1996`) goes through `lifecycle.save`, unchanged in shape;
    - `tests/test_local_ledger.py` (create).
  - Test first: `cd tests && python3 -m unittest test_local_ledger -v` is red (no `LOCAL_LEDGER`). It uses
    `RepoCase` and in-process `cli.main` under `helpers.engine_placed()`.
    - `Ledger::test_split_on_save`: an install-state holding entries for `.codex/sdlc-hook.sh` and `AGENTS.md` →
      after `save`, `install-state.json` holds `AGENTS.md` only, and `.aiops/state/local-projections.json` holds the
      launcher, with the same entry (hash kept).
    - `Ledger::test_merge_on_load`: `load` returns both, and `classify_projections` reports the launcher `current`.
    - `Ledger::test_both_refused`: a path in both files → `ProjectionRefused` naming the two files.
    - `Ledger::test_agent_moves_nothing`: under `CLAUDECODE=1`, `save` leaves install-state's launcher entry in place
      and writes no local ledger.
    - `Ledger::test_ignored_by_git`: `git check-ignore .aiops/state/local-projections.json` succeeds in a repo made by
      `sdlc init`.
    - `Gitignore::test_lines_added_once`: `ensure_ignored(root, "codex")` twice adds the comment and two lines once.
      `drop_ignored` removes exactly them and keeps the user's other lines.
    - `Migration::test_tracked_files_found`: with `.codex/hooks.json` committed, `tracked_local` returns it, and
      `MIGRATION_NOTE` names `git rm --cached -- .codex/hooks.json`.
  - Green: the ledger split. `tests.test_projections`, `tests.test_projection_integration`, `tests.test_lifecycle`,
    `tests.test_cli` and the baseline.
  - Covers: AC-1, AC-5

- [x] **S16**: Wire `bind` and `unbind`: location, placement, the record, the local files, and the agent's printed command (R-4, R-7, R-9, R-11, R-12)
  - Files:
    - `lib/sdlc_engine/projections.py` (modify): `run_bind` (`:2043-2107`) and `run_unbind` (`:2110-2146`) follow
      the spec's command order for `codex` and `opencode`:
      1. `engine_record.location_problems`;
      2. `placement`, with `confirm_record`;
      3. `plan` over the merged ledger;
      4. write the files, the ledgers and `ensure_ignored`;
      5. `engine_record.update(home, add=engine)`, reporting `Engines record (~/.config/zouj-ai-sdlc/engines): added …`.
      A record failure exits 1 naming `sdlc repair` after the files were written. `--dry-run` runs steps 1 and 3 only
      and never prompts. Under an agent marker, the held files (`_held`, `:717-720`), the record, the local ledger
      and `.gitignore` are not written, and contract 9's text with `engine_command` replaces `_human`'s
      (`:2028-2032`) for these paths. An unplaced engine under a marker is refused before anything is written.
      `run_unbind` removes the local entries' files, calls `drop_ignored`, then `update(home, prune=True)`. A tracked
      local file gets `MIGRATION_NOTE`;
    - `lib/sdlc_engine/cli.py` (modify): `cmd_bind` and `cmd_unbind` (`:1040-1086`) print `RecordRefused` as its two
      lines, exit 1;
    - `tests/helpers.py` (modify): `engine_placed()`;
    - `tests/test_projection_integration.py`, `tests/test_projections.py`, `tests/test_bindings.py`,
      `tests/test_cli.py`, `tests/test_assets.py` (modify: their bind cases run under `engine_placed()` in `setUp`;
      install-state expectations for the four files move to the local ledger);
    - `tests/test_bind_engine.py` (create).
  - Test first: `cd tests && python3 -m unittest test_bind_engine.Bind test_bind_engine.Agent -v` is red: `bind
    codex` writes the files, records nothing and refuses nothing.
    - `Bind::test_records_and_ignores` (AC-1, AC-3): `bind codex` from a placed engine writes the rendered launcher
      and hooks, the local ledger, the `.gitignore` lines and the record entry. `git status --porcelain` shows
      `.gitignore` and `AGENTS.md`, never the four files.
    - `Bind::test_two_engines_one_record` (AC-3): repo A bound from engine E1, repo B from E2 → the record lists both.
    - `Bind::test_unbind_keeps_existing` (AC-3): `unbind codex` in A keeps E1 (its directory exists), drops an entry
      whose directory was removed, and keeps the record file.
    - `Bind::test_location_refused_writes_nothing` (AC-2): engines under the repo, under `/tmp` (unpatched) and from
      this checkout through a `python3 -I bin/sdlc bind codex` subprocess are refused with G-FAIL-07. The tree, the
      ledgers, `.gitignore` and the record are byte-equal before and after.
    - `Bind::test_unplaced_confirmation` (AC-4): an unplaced engine with a TTY and `record` typed → bound and
      recorded. A second bind needs no prompt. `--dry-run`, no TTY and any other answer → refused, nothing written.
    - `Bind::test_codex_has_no_marker` (AC-4): with no marker set (Codex's case) and no TTY, an unplaced engine is
      refused with contract 6's printed command. A static or recorded engine binds silently.
    - `Bind::test_claude_and_gemini_skip`: `bind claude` and `bind gemini` run no location check and write no record.
    - `Agent::test_markers_write_nothing` (AC-4): under `CLAUDECODE=1`, `CLAUDE_CODE_CHILD_SESSION=1` and
      `OPENCODE=1`, `bind codex` and `bind opencode` write no engine-bearing file, no local ledger, no `.gitignore`
      line and no record entry. They print contract 9's block with `~/…`, the version and
      `engine_command("bind", harness)`. `unbind` under a marker is refused with the same command.
    - `Agent::test_other_projections_unchanged`: under a marker, `.agents/skills/` files are still projected, as
      today.
  - Green: the wiring. Then `tests.test_projection_integration`, `tests.test_projections`, `tests.test_bindings`,
    `tests.test_cli`, `tests.test_assets`, `tests.test_lifecycle` and the baseline.
  - Covers: AC-1, AC-2, AC-3, AC-4

- [x] **S17**: Wire `repair` and `upgrade`: the record's repair, stale engine files, refused hand edits and `--force` (R-13, R-14, contracts 11, 12, 15)
  - Files:
    - `lib/sdlc_engine/lifecycle.py` (modify):
      - `parse` (`:607-614`) accepts `--force` for `repair` and `upgrade` only;
      - `cmd_repair` (`:703-780`) runs `engine_record.repair(home)` first, under the lock, before `refusal(root)`.
        Outside a repo it may write, it stops after the record with exit 0;
      - `plan_projections` (`:387-424`) also plans the *stale* engine-bearing projections for `repair`;
      - a modified engine-bearing file makes `repair` and `upgrade` print `show_diff` (`:664-677`) and contract 12's
        line with `engine_command(command, "--force")`, then exit 1 writing nothing. `--force` overwrites only those
        files;
      - both run contracts 5 and 6 before writing an engine-bearing file, `update(home, add=engine, prune=True)`
        after, and `MIGRATION_NOTE` for tracked local files;
      - under a marker, `--force` is refused with the printed command;
    - `tests/test_bind_engine.py`.
  - Test first: `cd tests && python3 -m unittest test_bind_engine.Repair test_bind_engine.HandEdited -v` is red.
    - `Repair::test_unreadable_record` (AC-3): a mode `0666` record → a Codex guard call is G-FAIL-05 naming
      `sdlc repair`. The human's `repair` (no marker) leaves `engines.bak` and a readable record. The same guard
      call then passes.
    - `Repair::test_outside_a_repo` (AC-3): `repair` run from the temp home (no repo) repairs the record and exits 0.
    - `Repair::test_repoints_stale` (AC-1): a repo bound from E1 and repaired from E2 (placed) → the launcher and
      hooks name E2, the local ledger hash is updated, and the record lists both.
    - `Repair::test_fresh_clone` (flag 4): install-state names codex and the four files are absent → `repair` writes
      them, and `doctor` (S19) reports `records <~lib> <version>`.
    - `Repair::test_migrates_committed_files`: a pre-F2 binding with committed launcher and hooks (install-state
      entries, the 0.7.4 bytes) → `repair` rewrites them, moves the entries to the local ledger, adds the
      `.gitignore` lines and prints `git rm --cached -- .codex/hooks.json .codex/sdlc-hook.sh`. It runs no `git rm`.
    - `HandEdited::test_refused_with_diff` (AC-5): a hand-edited pre-F2 launcher → `repair` and `upgrade --yes` exit 1,
      print a unified diff from the file to the rendering, and the line with `… repair --force`. The file and both
      ledgers are unchanged.
    - `HandEdited::test_force_overwrites_only_engine_files`: `repair --force --yes` replaces the launcher, while a
      modified `.agents/skills/` file stays kept (ADR 0008).
    - `HandEdited::test_force_refused_to_the_agent`: under `CLAUDECODE=1`, `repair --force` exits 1 with the command.
    - `Upgrade::test_upgrade_repoints_and_prunes`: `upgrade --yes` from a new engine rewrites the files, adds the
      engine and drops a gone entry.
    - `Upgrade::test_unreadable_refuses`: `upgrade` with an unreadable record refuses, names `sdlc repair` and writes
      nothing.
  - Green: the wiring. `tests.test_lifecycle`, `tests.test_projection_integration`, `tests.test_cli` and the baseline.
  - Covers: AC-1, AC-3, AC-5

- [x] **S18**: Tell the agent to stop and ask for `sdlc repair` when this machine's launcher is missing (R-23, open question 7)
  - Files:
    - `lib/sdlc_engine/resources/defaults/harness-profiles.json` (modify): the `codex` and `opencode` `guidance`
      strings gain one sentence: `This machine's hook files (.codex/ or .opencode/ launcher, hooks and plugin) are
      git-ignored: if one is missing, stop and ask the human to run sdlc repair in their own terminal.`;
    - `tests/test_codex_launcher.py::Guidance` (modify);
    - `tests/test_bind_engine.py`.
  - Test first: `cd tests && python3 -m unittest test_bind_engine.Guidance -v` is red: the bound `AGENTS.md` region
    has no such line.
    - `Guidance::test_line_in_each_region`: `bind codex` and `bind opencode` write that sentence once in their
      `AGENTS.md` regions. `claude` and `gemini` don't get it.
    - `Guidance::test_upgrade_refreshes`: a region bound before (the old hash) is `stale`, and `upgrade --yes`
      refreshes it.
  - Green: the profile text. `tests.test_bindings`, `tests.test_projection_integration` and the baseline.
  - Covers: AC-4

- [x] **S19**: Warn once per session when a hook ran the first `python3` on `PATH`, and report it in `doctor` (R-15, contract 13)
  - Files:
    - `lib/sdlc_engine/fallback.py` (create, with the Write tool): as in the Approach sketch;
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): `main`, after the decision, when
      `not os.access(fallback.SYSTEM_PYTHON, os.X_OK)` (the module imported only then). On an allow, stdout
      `{"systemMessage": text}`, and on a block the line appended to stderr. Always stderr. `session_id` from the
      payload, route `claude-plugin`, the root `CLAUDE_PROJECT_DIR`;
    - `lib/sdlc_engine/cli_hooks.py` (modify): `dispatch` (`:195-208`), the same for the gate guard and prompt events
      (`systemMessage` only where that event's stdout is JSON);
    - `lib/sdlc_engine/adapters/codex.py`, `adapters/opencode.py` (modify): when `integration_version[0]` is None
      (a pre-F2 launcher) and the check fails, the Codex or OpenCode fix text on stderr, once, route `codex` or
      `opencode`, `session_id` or `sessionID`;
    - `lib/sdlc_engine/cli.py` (modify): `cmd_doctor` (`:920-1030`) gains the fallback row and one row per bound
      Codex or OpenCode launcher: `records <~lib> <version>`, `written before 0.8: run sdlc repair` (no marker
      line), or `missing on this machine: run sdlc repair`;
    - `lib/sdlc_engine/resources/hooks/engine.sh`, `guard-bash.sh`, `guard-deploy.sh`, `guard-files.sh`,
      `guard-read.sh`, `guard-tests.sh`, `post-edit-format.sh`, `stop-verify.sh` (modify): the `py=` line's comment
      becomes `# else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at
      1.0`. No behaviour changes (a spec gap: the detection is in Python, flag 7);
    - the root `hooks/` (regenerated: `make plugin`);
    - the boundary allowlists (the hooks rows);
    - `tests/test_fallback_warning.py` (create).
  - Test first: `cd tests && python3 -m unittest test_fallback_warning -v` is red (no module). `os.access` is patched
    for `/usr/bin/python3` only, and `MARKER_DIR` is patched to a temp directory, except in `test_real_tmp`.
    - `Once::test_first_call_warns_second_silent` (AC-5): two `claude_code.main(["bash"])` calls on `ls` with one
      `session_id` → the first writes the systemMessage and the stderr line, the second neither. The decisions and
      exit statuses equal the same calls with `/usr/bin/python3` present.
    - `Once::test_other_session_warns`: a new `session_id`, another root or another route warns again.
    - `Once::test_no_usable_id`: no `session_id`, an empty one, 129 characters and `a/b` → every call warns.
    - `Marker::test_planted_entries`: a file, a link (to a directory the euid owns) and a directory owned by another
      uid (`os.lstat` mocked) at the marker's name → warns every call. None is followed, opened, changed or removed.
    - `Marker::test_name_holds_no_id`: the marker's name is `zouj-ai-sdlc-warned.<euid>.<32 hex>` and contains neither
      the session id nor the root.
    - `Marker::test_real_tmp`: with the real `/tmp`, a unique session id makes one marker directory (`0700`), which
      the test removes.
    - `Routes::test_block_keeps_its_text`: a G-BASH-02 block with the fallback → stderr holds the block, then the
      warning. Exit 2.
    - `Routes::test_gate_guard_and_prompt`: `cli_hooks.dispatch("pre-bash")` and `("prompt")` warn once.
    - `Routes::test_pre_f2_launchers` (AC-5): the 0.7.4 fixture launchers (S11) run the engine with no
      `--launcher-version`, and the Codex and OpenCode fix text shows once. A rendered F2b launcher never warns.
    - `Routes::test_recorded_launcher_never_warns`: `--launcher-version` given → no `fallback` import.
    - `Cost::test_not_imported_normally`: with `/usr/bin/python3` present, `fallback` and `hashlib` aren't loaded by
      `claude_code.main` (a `python3 -I` subprocess checks `sys.modules`).
    - `Doctor::test_rows`: `doctor` prints `ok` for the fallback, or the warning when patched. A repo with a rendered
      launcher shows `records ~/…`, a 0.7.4 one `written before 0.8: run sdlc repair`, and an absent one
      `missing on this machine: run sdlc repair`.
    - `Hooks::test_comment_only`: each of the seven shell hooks differs from `main`'s only in the `py=` comment
      (pinned by the sha256 of the file with that comment removed), and `make plugin`'s check is in sync.
  - Green: the module and the calls. `tests.test_shell_hooks`, `tests.test_plugin_tree` (`Checkout`),
    `tests.test_codex_launcher`, `tests.test_opencode_launcher`, `tests.test_cli` and the baseline.
  - Covers: AC-5

- [x] **S20**: Set `ZOUJ_SDLC_DEV` in the `Makefile`'s `dev` target (R-6, contract 7)
  - Files:
    - `Makefile` (modify): `dev:` (`:45-46`) runs `ZOUJ_SDLC_DEV="$(CURDIR)" claude --plugin-dir .`;
    - `tests/test_engine_location.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_location.MakeDevTarget -v` is red: the recipe sets no
    variable.
    - `MakeDevTarget::test_recipe`: the `dev` recipe line is exactly that text (`make -n dev` with a `claude` stub
      first on `PATH`, which logs its environment).
    - `MakeDevTarget::test_session_allowed_and_agent_inline_refused`: with the stub's logged environment, a guard
      call from this checkout's own hooks, with `CLAUDE_PROJECT_DIR=ROOT`, is allowed. The agent's
      `ZOUJ_SDLC_DEV=<ROOT> claude --plugin-dir .` command is G-ENV-06 (S6).
  - Green: the recipe. `tests.test_canonical` (`test_make_target`), `tests.test_plugin_tree` (`Checkout.test_make_target`)
    and the baseline.
  - Covers: AC-2, AC-4

- [x] **S21**: Document F2b: architecture, ADR 0010's rows, install, roadmap and the changelog (R-21)
  - Files:
    - `docs/architecture.md` (modify):
      - the fail-closed contract note (the Codex and OpenCode bullets: the recorded engine, `--engine`, G-FAIL-07,
        the fallback's warning);
      - the distribution table's F2b row;
      - the 0039 threat-model row's `python3` fallback residual;
      - the module map (`engine_record.py`, `fallback.py`, `engine_roots.location_problem`, G-ENV-06 in
        `guards/human_only.py`);
      - "Gates dormant by default" and the human-only threat row (G-ENV-06 in ADR 0004's set);
      - "Left open by 0052": its first and last entries (the in-repo venv refused at bind, the launchers, the
        writer, `RepoCase`'s `HOME`) marked closed by 0053;
      - a new "Left open by 0053" entry, and its row in the at-a-glance table: flags 1 to 7 and 12's residuals; the
        agent's own `make dev`; the test seam (bind checks proven with in-process patches, real uv/pipx/Homebrew and
        live Codex/OpenCode by hand only); an older engine can't read the local ledger.
    - `docs/adr/0010-unified-distribution-model.md` (modify): Contract 1's *Run* rule id (`G-FAIL-05` → `G-FAIL-07`,
      `:183`); the lifecycle, deprecation (`:500`) and Codex/OpenCode rows say "machine-local, git-ignored". The
      status stays `Proposed`, and the `## Decision` changes only in those words;
    - `docs/adr/0012-launcher-engine-constants.md`: unchanged unless the build differs from it (a Deviation row);
    - `docs/install.md` (modify): binding from a uv tool, pipx, Homebrew or a virtualenv (`:10-16`, `:43-48`); the
      typed `record`; repairing the record; a fresh clone runs `sdlc repair`; the migration's `git rm --cached`;
    - `docs/roadmap.md` (modify): F2b done (`:133`);
    - `README.md` (modify): only the Codex and OpenCode launcher sentences that state `$ZOUJ_SDLC_LIB` or
      `/usr/bin/python3` as the lookup (`test_projection_integration.CodexBind.test_docs` keeps its phrases);
    - `CHANGELOG.md` (modify): `[Unreleased]` bullets with no `###` subsections (0052 S12's rule): the recorded
      engine, the machine-local files and their migration, G-FAIL-07, G-ENV-06, the record's writer and repair, the
      warning, the Homebrew list lines, and the rollback order;
    - `tests/test_docs.py` (modify: `Docs0053`).
  - Test first: `cd tests && python3 -m unittest test_docs.Docs0053 -v` is red.
    - `test_architecture`: names `G-FAIL-07`, `G-ENV-06`, `engine_record.py`, `--launcher-version`,
      `local-projections.json` and "Left open by 0053". The fail-closed note no longer says the launchers use
      `$ZOUJ_SDLC_LIB` "or the installed package" for an F2b launcher.
    - `test_adr_0010`: Contract 1's *Run* names `G-FAIL-07`, the status line is still `Proposed`, and the deprecation
      row names machine-local launchers.
    - `test_install_and_roadmap`: `install.md` names `uv tool install`, `pipx`, `record`, `engines.bak` and
      `git rm --cached`; the roadmap marks F2b done with intent 0053.
    - `test_changelog_unreleased`: the bullets are present, with no `###` under `[Unreleased]`.
  - Green: the docs. `tests.test_docs`, `tests.test_cli` (`Docs`) and the baseline.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

- [x] **S22**: Verify the whole change on every route
  - Files: none; results go in `pr.md`, and any difference in the Deviation log.
  - Checks:
    1. `make check` gives the 18 baseline failures only, and `make plugin` reports no drift. ruff F (the stand-in).
       `make build` (`claude plugin validate .`, skipped without the CLI).
    2. `sha256sum -c <scratchpad>/fixtures.sha256`: the corpus and both difference lists are byte-equal.
       `tests.test_core_parity` replays 911 entries unchanged; the conformance counts are unchanged (R-20: no corpus
       command sets either name, so no G-ENV-06 decision is logged).
    3. The cold start: `scripts/cold-start.py --runs 20` on this tree and `main`'s worktree, alternated three times →
       `(a) adapters.claude_code` under 25 ms and within 1 ms of `main`. Also a rendered Codex launcher and OpenCode
       launcher on `ls` (`hyperfine`-free: 20 timed `subprocess.run` calls from a scratch script) against `main`'s.
    4. `test_zz_real_record`: the developer's own record unchanged after the run.
    5. `git diff --stat main -- tests/fixtures/guards-v0.4.3.json tests/fixtures/guards-layout.json`: only the
       definitions S5 and S6 name.
    6. **The routes by hand (the human's step; a merge condition, stress-test decision 3)**, `s22-human.sh` in the
       session scratchpad, run by the human outside
       Claude Code (the agent's guards refuse an inline `ZOUJ_SDLC_LIB`, and the markers make `bind` the agent's):
       - `uv tool install --from <this checkout's wheel> zouj-ai-sdlc` and a `pipx` install;
       - from each, `sdlc bind codex` and `sdlc bind opencode` in a scratch repo, with `record` typed if asked;
       - the launchers' constants, the record and `git status` are shown;
       - one Codex `pre-tool-use` and one OpenCode `tool` call, with a planted `python3` first on `PATH`;
       - the engine removed → G-FAIL-04 naming `sdlc repair`;
       - a live `codex` `/hooks` review after a re-point, if Codex is installed (else named as not run).
       The output goes in `pr.md`.
  - Test first: none of its own. Each check reruns a test or script above. A failing check reopens the step it
    belongs to, logged.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| G-FAIL-07 blocks a legitimate route: a test or dev setup that runs this checkout's engine with the checkout as the project (`make dev` without the variable, a hook test with `CLAUDE_PROJECT_DIR=ROOT`), or a user whose `python3` fallback lands on an activated in-repo `.venv` | medium | every guarded call of that session blocked | the exception's four conditions are tested one by one (S3); S4 and S5 run the whole suite, and every test that needs the exception sets `ZOUJ_SDLC_DEV` and is logged; the message names `make dev` and `sdlc repair`; `_no_project` keeps a session at home or `/` unaffected; this session runs the installed 0.7.4 plugin, so execution isn't blocked by its own change |
| An F2b launcher fails closed on every call after an engine upgrade or removal (`uv tool upgrade` moves the directory, a version change mismatches `hooks.json`) | high, once shipped | Codex and OpenCode blocked until `sdlc repair` | by design (Contract 1, *Failure*, flag 11); every message names `sdlc repair` in the human's terminal, which runs outside the hooks; `doctor` names the state; `install.md` and the CHANGELOG say to run `sdlc repair` after every engine upgrade |
| The record writer corrupts or loses the record (a crash mid-write, two commands at once, a link swapped in) | low | every guarded call blocks (G-FAIL-05), or protection is lost | `flock` with a deadline, `mkstemp` in the same directory, fsync and `os.replace`, then a directory fsync; validated with the reader's own parser before the rename; link and owner checks on the directory; each failure injected in S7; `sdlc repair` backs up and rewrites (S8) |
| Data loss by `repair`: a hand-edited launcher overwritten, or a backup overwritten | low | the human's edit or the old record lost | the modified test uses the recorded hash; `--force` is the human's, and only for engine-bearing files (S17); backups are numbered and never overwritten, and repair refuses past `.bak.9` (S8) |
| The migration (committed launchers to machine-local) leaves teammates with no Codex or OpenCode guards after they pull the `git rm --cached` commit | high for teams that bound Codex or OpenCode | a silent window with no local guards | the human decided it (flag 4); the migration note says so; the committed guidance line tells the agent to stop (S18); `doctor` reports `missing on this machine`; CI's audit is the guarantee |
| G-ENV-06 refuses legitimate commands (a commit message, a heredoc or a grep with `NAME=`) | medium | friction; the agent writes the text with the Write tool | flag 12, accepted; reads and greps of the bare name pass (S6's pinned list); the message names the procedure |
| The bind-time checks are proven only through in-process patches (`_scratch_roots`, `_ancestors`, `_account_home`, `engine_placed()`), so a patch could hide a bug in the real check | medium | a refused location accepted, or a valid one refused, on a real machine | each check also has an unpatched test (S9: the real `/tmp` and this checkout refused; S16: a subprocess bind refused); no environment seam exists, so the agent can't use one; S22's by-hand uv and pipx run binds real installs |
| Rendering makes `desired()` depend on the running engine, so a status run from another engine reports the engine-bearing files `stale` | medium | confusing `list-installed` and `upgrade` output | intended: `repair` re-points them (contract 12); `doctor` names the recorded engine; tests pin that a status from the same engine is `current` (S15, S17) |
| Edits under `guards/` and the fixture updater are refused by auto mode (0052 F-2, F-3) | high | the step stalls | S5 and S6 are flagged; their edits are sketched here, so the human applies them with `!`; fixture hashes can be edited by hand from `test_verbatim`; each case is logged |
| The installed 0.7.4 plugin refuses this session's shell text naming `sdlc_engine.` or a copy into `lib/sdlc_engine/`, and its post-edit hook reformats files | high | slower execution, unrelated diffs | the Approach's constraints: Write/Edit for engine files, tests as modules, fixtures in test files, `git commit -F`, `git status` after each step |
| Cold start or per-call cost grows | low | slower hooks | `location_problem` reuses the call's paths and reads a file only on the `make dev` branch; `fallback` and `hashlib` load only when `/usr/bin/python3` is missing; `engine_record` is never loaded by a hook (pinned in S7); S22 check 3 |
| Isolating `HOME` changes tests that silently read the real home (S1) | medium | false reds, or a real-home dependency hidden until CI | S1 runs alone and fixes each such test, logged; CI already has no record and a bare home |
| Rollback | low | none for the engine; a user who bound with F2b can't use an older engine's `repair` | `git revert -m 1 <merge>`: records, F2b launchers (older adapters ignore `argv[1:]`), backups and markers keep working; the CHANGELOG says to run the newer engine's `sdlc unbind <harness>` before downgrading (ADR 0012) |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_launcher_constants.py::Launchers::test_runs_the_recorded_engine`, `::Launchers::test_constants_block`, `::Launchers::test_missing_engine`, `::Launchers::test_never_reads`, `::OpenCodePlugin::test_constants`, `::OpenCodePlugin::test_spawn_args`, `::AdapterArgs::test_accepted`, `tests/test_bind_engine.py::Bind::test_records_and_ignores`, `::Repair::test_repoints_stale`, `tests/test_local_ledger.py::Ledger::test_split_on_save`, S22 check 6 | integration, e2e | a launcher and plugin bound from a venv, uv tool, pipx or the system package carry that engine's absolute interpreter, directory and version; every call runs that engine despite a planted `python3`, `lib/` and `ZOUJ_SDLC_LIB`; a removed engine blocks the agent's calls naming `sdlc repair`; the files stay out of git |
| AC-2 | `tests/test_engine_record.py::Location` (all), `tests/test_bind_engine.py::Bind::test_location_refused_writes_nothing`, `tests/test_engine_location.py::Port` (all), `::Location` (all), `::MakeDev` (all), `::Adapters::test_guard_calls_blocked`, `::Adapters::test_make_dev_exception`, `::GateGuard::test_pre_bash_and_pre_edit_blocked`, `::MakeDevTarget::test_session_allowed_and_agent_inline_refused` | unit, integration | `bind` and `repair` refuse an engine in a project, a git work tree, `/tmp` or a writable directory with G-FAIL-07's reason and fix and write nothing; an in-project engine or interpreter blocks every guarded call on every harness, and the prompt, stop and idle hooks only warn; `make dev` in a real checkout with its variable is the one exception |
| AC-3 | `tests/test_engine_record.py::Writer` (all), `::Prune` (all), `::Repair` (all), `tests/test_bind_engine.py::Bind::test_two_engines_one_record`, `::Bind::test_unbind_keeps_existing`, `::Repair::test_unreadable_record`, `::Repair::test_outside_a_repo`, `tests/test_home_isolation.py` (all), `tests/test_zz_real_record.py` | unit, integration | the record lists every engine bound, keeps one that exists after an unbind and drops one whose directory is gone; an unreadable record is backed up beside a readable one by the human's `sdlc repair`, after which the agent's calls proceed; the suite never changes the developer's own record |
| AC-4 | `tests/test_human_only_0053.py::EngineVars::test_refused`, `::EngineVars::test_reads_pass`, `tests/test_bind_engine.py::Agent::test_markers_write_nothing`, `::Bind::test_unplaced_confirmation`, `::Bind::test_codex_has_no_marker`, `::Guidance::test_line_in_each_region`, `tests/test_launcher_constants.py::CodexHooks::test_repoint_changes_the_file`, `::CodexHooks::test_end_to_end`, `tests/test_engine_record.py::Placement` (all), `::Command::test_forms` | unit, integration | the agent's inline `ZOUJ_SDLC_LIB`/`ZOUJ_SDLC_DEV` is G-ENV-06 in every repo while reads pass; `bind`/`repair` under Claude Code's or OpenCode's markers write nothing and print the human's exact command; with no marker (Codex), an engine outside the toolchain paths and the record needs the typed `record` and is refused without a terminal; any re-point changes `.codex/hooks.json` |
| AC-5 | `tests/test_fallback_warning.py::Once::test_first_call_warns_second_silent`, `::Routes::test_pre_f2_launchers`, `::Routes::test_block_keeps_its_text`, `::Marker` (all), `tests/test_launcher_constants.py::PreF2::test_old_launchers_run`, `tests/test_bind_engine.py::HandEdited::test_refused_with_diff`, `::HandEdited::test_force_overwrites_only_engine_files`, `::HandEdited::test_force_refused_to_the_agent` | unit, integration | without `/usr/bin/python3`, the plugin's hooks and pre-F2 launchers decide as before and warn once per session on stderr with the fix; a hand-edited launcher makes `repair` print the diff and the exact `--force` command and overwrite nothing |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-29 | S1 | `test_core.Adapter` also gets the mixin, and `test_guards.BashGuard.test_review_round6_forms` creates `~/.bashrc` in its temporary home | both read the caller's home (the second passed only where the developer has a `~/.bashrc`); found by running the suite with `HOME` set to a home whose record is unreadable | this commit |
| 2026-12-29 | S1 | The whole suite runs as one process per test class on several cores (a scratchpad runner), not as `make test`, between steps | `make test` takes over 10 minutes here; the runner checks that every listed test ran, and S22 still runs `make check` | this commit |
| 2026-12-29 | S2 | `EngineInProject` takes a fourth argument, `home` (default empty) | the block shows the home directory as `~`, and a module under `core/` may not read the environment | this commit |
| 2026-12-29 | S2 | While writing the tests, one shell command added the test file's engine imports with the module name split in two, so G-GATE-07 did not match it | an agent mistake: such text goes through Edit or Write, as the plan's constraints say; the lines are ordinary test imports | this commit |
| 2026-12-29 | S4 | Three existing tests change: `test_assets.ProtectionIdentity.test_checkout_route` and `test_engine_protection.SessionRoot.test_codex_session_root_from_payload` set `ZOUJ_SDLC_DEV` (with a `pyproject.toml` in their checkout), and `test_codex_round1.EngineFiles` expects G-FAIL-07 for an engine in the project's `vendor/` | the first two run a checkout as its own project, which is `make dev`; the third pinned what contract 7 now refuses | this commit |
| 2026-12-29 | S4 | The error is built by `engine_roots.location_error`, and the warning line by `port.location_warning`, whose reason ends `so this hook does nothing` | one builder for the adapters and the gate guard (S5); a hook that warns blocks no call | this commit |
| 2026-12-29 | S5 | The gate guard's block is built by `_location_refusal(cwd)`, which makes the check too, and the hooks' warning by `cli_hooks._location_warned` | one call at each of the two places; the agent's edits under `guards/` were not refused, and the fixtures were updated with the repo's recorder for the three named definitions only | this commit |
| 2026-12-29 | S6 | The computed-name check is a quote-aware scan of the command as written (`_computed_declaration`), not the sketch's regular expression on the unquoted text | the sketch also refused `export CFLAGS="-O2 $CFLAGS"`, `ls /usr/local/bin $HOME` and `git grep export *.js`, in every repo | this commit |
| 2026-12-29 | S6 | `env -i -S 'NAME=/x make'` is tested as G-ENV-02, and `env -S 'NAME=/x make'` as G-ENV-06 | `env -i` is already G-ENV-02's, which is checked first and must not change | this commit |
| 2026-12-29 | S7 | `engine_roots.read_record`'s format checks move into `parse_record` (with `is_note`), and `atomic_write` also gains a `prefix` | the writer checks its output with the reader's own parser (contract 10), and the temporary file is named `.engines-*`; no decision changes | this commit |
| 2026-12-29 | S10 | `confirm_record`, `placement_refusal` and the agent's `held_message` take `home`, and `Command.test_module_entry_runs` runs the module through `runpy` with `lib/` put on the path | the messages show `~`; and under `-I` python doesn't put the working directory on its path, so the planned form can't find a checkout's module | this commit |
| 2026-12-29 | S10 | In `Toolchain.test_homebrew_listed`, `/usr/local/Cellar` may be refused as G-TOOL-01/02 instead of G-TOOL-04 | with a system Python its prefix `/usr` already covers that path, and that rule is read first | this commit |
| 2026-12-29 | S11 | The two launchers were first written by a script from one text, before the red run, which was then taken on an export of the previous commit (49 errors, no `render_engine`) | one text keeps the twins equal; a shell edit of the test helper that named engine modules had been refused (G-GATE-07) and was made with the Edit tool | this commit |
| 2026-12-29 | S11 | The size limit on the launchers stays 40 lines, with some long message lines, and the 0.7.4 cases stay whole in `PreF2Launcher` | contract 1's messages are single lines; the old launchers are supported until F3, so their behavior stays tested | this commit |
| 2026-12-29 | S12 | The plugin harness `tests/fixtures/opencode-plugin-harness.mjs` also reports the warnings of a tool call, and `test_opencode_plugin` runs a rendered plugin | the template with its placeholders is not JavaScript, and contract 2 passes warnings on for tool calls too | this commit |
| 2026-12-29 | S13 | The `F2B_RESOURCE_ROWS` allowlist for the four binding templates is added here, not in S19 | the check reads `main...HEAD`, so S11 and S12 already need it; the rows are the ones the plan lists | this commit |
| 2026-12-29 | S13 | `VERSION_RE` lives in `engine_roots.py` | the adapters match the version with it, and no hook may load `engine_record` | this commit |
| 2026-12-29 | S14 | The OpenCode note also names the engine and says that the plugin and launcher are machine-local | contract 4 gives it only the last line, whose words `that engine` need something to refer to | this commit |
| 2026-12-29 | S15 | `MIGRATION_NOTE` is filled by `migration_note(files)`, with contract 15's `.codex/hooks.json` sentence apart in `HOOKS_NOTE` | that sentence applies only when `.codex/hooks.json` is one of the tracked files | this commit |
| 2026-12-29 | S15 | A local ledger that is a link, unreadable, of another schema or holding another path is refused by `bind`, `unbind`, `repair` and `upgrade`, and `save` leaves it alone | the plan names only a path in both ledgers; read as empty, a damaged ledger would be overwritten and its files forgotten | this commit |
| 2026-12-29 | S15 | `engine_placed()` is added in S15, and the ledger helpers of `test_projection_integration` read both ledgers | S15's own tests run under it (the plan lists it under S16), and those helpers read install-state directly | this commit |
| 2026-12-29 | S15 | `test_projections.HarnessProjections.test_summary_counts` fills the note's engine | it broke in S14, whose note names the engine; S14's targeted runs didn't include that class | this commit |
| 2026-12-29 | S16 | `bind --dry-run` from an unplaced engine is refused, without a prompt | S16's order runs only steps 1 and 3 in a dry run, but its test and contract 6 refuse it; the stricter reading | this commit |
| 2026-12-29 | S16 | The `.gitignore` lines are written before the files, not after | an interrupted bind must not leave machine-local files that git offers to commit | this commit |
| 2026-12-29 | S16 | `unbind` keeps the `.gitignore` lines of a harness whose engine-bearing file was kept because it was edited | the file is still on disk and still machine-local | this commit |
| 2026-12-29 | S16 | Without `.aiops/`, `bind codex` and `bind opencode` skip the engine checks | they write guidance only there, no engine-bearing file | this commit |
| 2026-12-29 | S16 | `bind` with tracked machine-local files moves the entries and adds the ignore lines of both harnesses | `save` takes every machine-local entry out of install-state, so a half-moved binding would stay in git | this commit |
| 2026-12-29 | S16 | `MIGRATION_NOTE` is printed by `bind`, not `unbind` | contract 15 names `repair`, `upgrade` and `bind`; `unbind` removes the files | this commit |
| 2026-12-29 | S16 | `engine_record.check` and `report_update` hold steps 2 and 5, and refuse with `Refused`, which `cmd_bind` prints | S17's `repair` and `upgrade` need the same two steps | this commit |
| 2026-12-29 | S16 | The bind tests that ran `bin/sdlc` run in process (`helpers.PlacedEngine`), and `test_through_bin_sdlc` binds claude and gemini | a subprocess can't be patched, and this checkout is refused, which that test now also pins | this commit |
| 2026-12-29 | S16 | `engine_roots.VERSION_RE` becomes the text `VERSION` | S13 made every guard import `re` (`test_engine_roots.Imports`, found by S14's full run) | this commit |
| 2026-12-29 | S17 | Outside a repo, `repair` exits 0 only when it repaired the record; with a readable one it refuses with exit 1, as before | exit 0 there would hide that nothing was done | this commit |
| 2026-12-29 | S17 | `repair` and `upgrade` also record the running engine when the launchers on disk already name it and the record lost it | contract 11 puts "the running engine when this repository's launcher records it" in the new record; done after contracts 5 and 6, for every such loss | this commit |
| 2026-12-29 | S17 | `repair --dry-run` with an unreadable record says what it would do and stops with exit 0 | the rest of the plan needs a readable record | this commit |
| 2026-12-29 | S17 | `--force` on a `.codex/hooks.json` that isn't JSON any more is refused | its other hooks are the human's and couldn't be kept | this commit |
| 2026-12-29 | S17 | `test_projection_integration`'s two `test_user_edits_kept` expect a refusal, and `test_lifecycle.Upgrade` uses another unknown option | contract 12 replaces "kept with exit 0", and `--force` is an option now | this commit |
| 2026-12-29 | S18 | The guidance text was written before its tests; the red run was taken on an export of S17's commit | a guard blocked the command that wrote the tests while the two edits sent with it went through | this commit |
| 2026-12-29 | S19 | The check and the payload's session id are read in `engine_roots.fallback_warning`, with `SYSTEM_PYTHON`, not in each adapter from `fallback` | naming `fallback.SYSTEM_PYTHON` would import the module (and `hashlib`) on every call, which `test_not_imported_normally` forbids | this commit |
| 2026-12-29 | S19 | Eight hooks change their comment and enter the allowlists, where the plan's text counts seven | its own file list names eight | this commit |
| 2026-12-29 | S19 | `post-edit-format` and `stop-verify` of the plugin don't warn; Codex's `stop` and `user-prompt-submit` and OpenCode's `idle` do | those two plugin hooks return before the payload is parsed, and the guards of the same session have warned; a launcher's events share one entry point | this commit |
| 2026-12-29 | S19 | `session-start` keeps its text on stdout and warns on stderr only | its stdout is text for the agent, and contract 13 adds the systemMessage only where stdout is JSON or empty | this commit |
| 2026-12-29 | S19 | `doctor` also reports an unreadable machine-local ledger, as a problem | without it no launcher row could be shown, and the launchers would seem unbound | this commit |
| 2026-12-29 | S19 | After the step's commit, `sdlc status` also names a bound launcher that is missing on this machine, and `Doctor::test_rows` covers a fresh clone (no launcher and no machine-local ledger) | the approved spec's flag 4 says so; the plan named `doctor` only | this commit |
| 2026-12-29 | S5 | Review round 1 (C-4, M-2): the run-time check also refuses when the interpreter as written, `sys.prefix` or `sys.base_prefix` is inside the project; contract 7 names the resolved interpreter only | A virtualenv's python is a link out of the project, but its `.pth` files run under `-I`: the case R-5 and open question 6 meant to refuse. Refuses more than contract 7; for the human to accept at the merge | this commit |
| 2026-12-29 | S6 | Review round 1 (C-5, L-1): G-ENV-06 reads backquotes, `${…}`, nested quotes and comments in a declaration's values, and refuses `${NAME:=…}` and a `for`/`select` loop over either name. Three pinned hashes updated (`ENGINE_VAR_RES`, `_computed_declaration`, `_check_bash_bounded`: a missing space) | An export of a backquoted date was refused in every repo, which contract 8 never meant; the two literal forms set the variable. A computed name given to `env` stays unread and is listed in architecture.md | this commit |
| 2026-12-29 | S19 | Review round 1 (C-3, V-2): `session-start` doesn't give the fallback's warning, an allowed OpenCode call neither shows nor uses it up, and OpenCode's idle check prints it on stdout | Contract 13 warns on every route, once per session. Those outputs never reach the human (`session-start`'s text goes to the agent, a plugin before 0.8 drops an allowed call's output and logs idle's stdout), so the one warning was lost there | this commit |
| 2026-12-29 | S15 | Review round 1 (C-2): only `bind codex`, `bind opencode`, `repair` and `upgrade` move a committed binding's entries out of install-state; `init`, `setup`, `bind claude`, `bind gemini` and `unbind` leave them there | S15 moved them on any human save, without contract 15's ignore lines and note, so a teammate's clone held hook files recorded nowhere | this commit |
| 2026-12-29 | S10 | Review round 1 (M-1): `placement` judges the interpreter too. An engine binds without the typed `record` only when it is run by its own environment's or toolchain's Python, or by the system's in a directory only root can write; any other interpreter needs `record`, also for a recorded engine. The bind notes and `doctor` name it | Contract 6 judges the engine directory only, so a virtualenv the agent made could run a genuine engine and be written into the launcher unasked, and OpenCode has no review step. Asks more often than contract 6; for the human to accept at the merge | this commit |
| 2026-12-29 | S10 | Review round 1 (minor): the temporary directories are compared as resolved too; the printed command for a `pip install --user` engine puts its directory on the path (`-I` leaves the user site out); one bind test runs the real location and placement checks on a uv layout | A linked TMPDIR (macOS) missed contract 5's refusal, the printed command couldn't start, and every successful bind test had the checks patched out | this commit |
| 2026-12-29 | S19 | Review round 1 (C-6, L-2): `sdlc doctor` and `sdlc status` tick a harness only when both its files are as the engine wrote them, name the same engine, and that engine and its interpreter are there | S19 read the launcher's text only, so a missing hooks file or plugin, a hand-edited launcher or a removed engine showed as healthy | this commit |
| 2026-12-29 | S22 | `tests/test_bind_engine.py` changed, though the step's files are "none": `test_agent_leaves_them` ignores install-state's time stamp | It compared the stamp and failed when the second changed between two snapshots | this commit |
| 2026-12-29 | S22 | The suite wasn't at the 18 known failures, as `7eef06b`'s message says: `make check` had 10 more, in `tests/test_core.py`'s `Adapter` (review round 1, V-1), fixed in `34ec4c5` | The runner used for S1 to S22 started the tests from `tests/`, not from the repository root as `make check` and CI do; it starts from the root now | this commit |
| 2026-12-29 | S22 | The by-hand runs on real uv and pipx installs aren't done, though the step is ticked | They are the human's, a condition of the merge | this commit |
| 2026-12-29 | S9 | Review round 1 (C-1), decided by the human on 2026-12-29: in the standard pyenv and Homebrew folders the tool's own top-level `.git` doesn't make a project, and in a Homebrew prefix on macOS a directory the `admin` group can write is accepted | Contract 5 as written refused the usual installs that R-7 and contract 6 bind without a question. The trade-off, that any admin account of that Mac can change the engine, is in install.md, architecture.md, CHANGELOG.md and `sdlc why G-FAIL-07`; every other refusal stays | this commit |
| 2026-12-29 | S22 | Review round 2, S-1: the project check and the engines record's confirmation use the account's own home, not `$HOME`; with another `$HOME`, `bind`, `repair` and `upgrade` ask for the typed `record` each time instead of being refused | `$HOME` is the caller's to choose, so a record forged under it confirmed the agent's engine; a container with its own `$HOME` can still bind. The gate guard's `HOME=` refusal isn't extended to `bind`: a chosen home no longer gains anything | this commit |
| 2026-12-29 | S22 | Review round 2, M-B: a new guard check outside the spec's contracts (`_removes_ignored`, G-FILE-05) refuses `git stash --all` and `git clean -x` or `-X` over the whole tree while this machine's hook files or ledger are there | 0053 made those files git-ignored, so these commands would silently take a harness's guards away | this commit |
| 2026-12-29 | S22 | Review round 2, S-2: `_holds_toolchain` also names uv's, pipx's, pyenv's and Homebrew's folders under the home, so a copy or an extraction into their parents is refused | `cp -r out/uv ~/.local/share/` planted an engine that needs no question when that tool had none | this commit |
| 2026-12-29 | S22 | Review round 2, m-3: `test_corpus_matches`'s one failure under load wasn't reproduced (four runs at once passed), so its cause isn't known | Reported rather than fixed: no evidence points at a decision that changed | this commit |
| 2026-12-29 | S22 | Review round 3: `guards/git_ops.py` is added to the two boundary lists (`test_canonical`, `test_projections`), which the plan doesn't name; the round 2 commits left both tests red, as only targeted modules were run before them | The guard for the hook files (M-B) lives there; the whole suite found it afterwards | this commit |
| 2026-12-29 | S22 | Review round 3, M-B: `_takes_machine_files` replaces `_removes_ignored`: it asks git which hook files a `git stash`, `git clean` or `git add` would take, and refuses staging them (G-FILE-03) as well as removing them (G-FILE-05) | A plain stash took a force-added file, and `git stash -u` took them all on a branch without the ignore lines; staging them would publish this machine's paths (R-23) | this commit |
| 2026-12-29 | S22 | Review round 3: a Codex hook group that runs the launcher counts as the engine's whatever its label, a second one makes the file hand-edited, and `--force` then refuses | `repair --force` could leave a group naming the old engine, which blocks every call while `repair` finds nothing to do | this commit |
| 2026-12-29 | S22 | Review round 3: `uninstall` keeps the machine-local ledger and its `.gitignore` line, and `bind` checks the interpreter's two prefixes against the project | The ledger was offered for commit with this machine's paths; a bind could succeed where every guard call then blocks | this commit |
| 2026-12-29 | S22 | Review round 3: `1b258ae` was committed with `test_a_second_group_that_runs_the_launcher` red; `a325d29` made it green | The commit was in the same command as the test run, so its result wasn't read first | this commit |
| 2026-12-29 | S22 | Review round 4: `git commit` is guarded like `git add`, and both also look at hook files git still tracks (`_commits_machine_files`) | A binding committed by 0.7.4 and rewritten by `sdlc repair` could be committed with this machine's paths before the human's `git rm --cached` (R-23) | this commit |
| 2026-12-29 | S22 | Review round 4: G-ENV-06 ends a declared name at its `=` inside quotes, and no longer reads `declare -f`, `-F` or `-p` | `export "PATH=$HOME/bin:$PATH"` was refused in every repo; contract 8 covers a computed name only | this commit |
| 2026-12-29 | S22 | Review round 4: `git worktree add` and `move` and `git submodule add` into the toolchain's folders are refused in every repo (G-TOOL-04), and `bind` accepts the tool's own checkout only when its `.git` is a directory | A worktree in place of `~/.linuxbrew` counted as a standard Homebrew; the guard's half also closes a gap on main | this commit |
| 2026-12-29 | S22 | Review round 4: `bind` refuses an interpreter whose base installation, as resolved, others can write | A virtualenv made with copies runs its base's modules; only as resolved, as an Intel Mac's Homebrew python is reached through a link in `/usr/local/opt` | this commit |
| 2026-12-29 | S22 | Review round 5: the computed-name check of G-ENV-06 finds its declaration words with the dump scan's lexer (`core/rules/bash.py` `_lex`, which now reports where a word ends), and `_Docs` no longer reads a `((` inside a dropped heredoc body as arithmetic | The hand-written position check refused `export { a }` in a JavaScript heredoc, `grep -c 'export *'` and commit messages, in every repo, and had needed fixes in three rounds | this commit |
| 2026-12-29 | S22 | Review round 5: `bind` also ignores the machine-local ledger when no `.aiops/state/` line does | After `uninstall` and a new `bind`, or in a repo without init's line, the ledger could be committed (R-23) | this commit |
| 2026-12-29 | S22 | Review round 5: a move to main that would delete a hook file, or overwrite it with 0.7.4's, is refused (`_main_takes_machine_files`, G-FILE-05); the agent's `git pull` on main stays open and is documented | main is trusted for what it brings in, but the migration commit takes the files away from a clone that still tracks them | this commit |
| 2026-12-29 | S22 | Review round 5: `bind` checks the record's room and the engine's location before anything is rendered or written, and `unbind` renders nothing | With 256 engines the files were written and the record wasn't (R-11); an engine path with a quote got a message without G-FAIL-07 (contract 5) | this commit |
| 2026-12-29 | S22 | Review round 5: `--no-dry-run` after `-n` counts, and the first commit of a bound repo is compared with the empty tree | Round 4's own checks: one could be passed, the other refused a first commit with G-FAIL-03 | this commit |
| 2026-12-29 | S22 | Review round 6, for the human to accept at the merge: the hook files' git protection as a whole (`_takes_machine_files`, `_commits_machine_files`, `_main_takes_machine_files`, `_added_trees`) is outside the approved spec (R-22 says "No other change") | Git keeps no copy of the machine-local files, so everyday commands could turn a harness's guards off or publish this machine's paths; found by review rounds 2 to 6 | this commit |
| 2026-12-29 | S22 | Review round 6, for the human to accept at the merge: `G-FAIL-07` also blocks a Claude Code session whose project holds the installed plugin, such as `~/.claude`, which worked on 0.7.4; its procedure, and so contract 7's text, now says to start the session in another directory | Contract 7 asks for the block, but its procedure can't be followed for the plugin | this commit |
| 2026-12-29 | S22 | Review round 6: `git stash`, `restore`, `checkout` and a forced `switch` are refused when they would put back a hook file that 0.7.4 committed, and `git sparse-checkout` while a harness is bound; `.codex/hooks.json` alone no longer counts as a binding | The first undid `sdlc repair` during the migration; the last refused `git stash -u` in a repo with hooks of its own | this commit |
| 2026-12-29 | S22 | Review round 6: round 5's change to `_Docs` applies to G-ENV-06 only, so the dump scan decides exactly as before | R-20: a later `bash <<'X'` body after a `((` in a dropped one would have been read as text, where main reads it | this commit |
| 2026-12-29 | S22 | Review round 6: a malformed entry of a machine-local file is refused naming the local ledger | `LEDGER_FIX` named install-state, where the entry isn't | this commit |
| 2026-12-29 | S22 | Review round 7: `engine_roots.roots()` also gives the virtualenv a recorded engine is installed in (when it has a `pyvenv.cfg`), as a "recorded" root | A bound launcher runs that virtualenv's Python, which reads `pyvenv.cfg` first; in a session judged by another engine an Edit there passed | this commit |
| 2026-12-29 | S22 | Review round 7: a recorded engine's own environment is the one it is installed in (`engine_roots.environment`), no longer any prefix that holds it | A virtualenv made in a directory above the engine counted as its own, so `bind` didn't ask for `record` | this commit |
| 2026-12-29 | S22 | Review round 7: a directory fsync that fails after the record's replace is ignored (`atomic_write`) | The file is in place by then; `bind` said the record wasn't updated, and `repair` didn't name its backup | this commit |
| 2026-12-29 | S22 | Review round 7: G-ENV-06 also refuses `NAME[0]=`, `mapfile`, `readarray` and `getopts` naming either variable; `git reset --hard|--merge` is G-FILE-05 when it would put back a hook file 0.7.4 committed | Two forms the reviewers found; `git clean -e` stays refused, and is listed in the known gaps | this commit |
| 2026-12-29 | S22 | Review round 8: G-GATE-07 also refuses `python3 -msdlc_engine…` and `-Imsdlc_engine…` (the module name joined to `-m`), a gap also on main | 0053 makes `sdlc_engine.cli` runnable as a module, so that form reached the approval hook | this commit |
| 2026-12-29 | S22 | Review round 8: a recorded engine's conda environment (a `conda-meta` directory) is a "recorded" root too; a Python outside its environment stays unprotected in another engine's session, and is listed in the known gaps | The launcher runs that Python; the record holds only the engine's directory (ADR 0011) | this commit |
| 2026-12-29 | S22 | Review round 8: the procedure for an unusable local ledger names the steps that work (move the hook files aside, bind again); G-ENV-06 reads `for NAME do`; CHANGELOG and install.md no longer say an in-place upgrade blocks | `sdlc repair` can't adopt files that nothing records, and the version check is F3 | this commit |
| 2026-12-29 | S22 | S22 check 6 run by the human on 2026-12-30 at `bac5688` with real uv and pipx installs in throwaway homes: launchers, record, blocks and the re-point as specified (pr.md, checks 3 and 4). Not run: pipx with OpenCode, a direct `bind` from pipx, a live OpenCode session | The plan's by-hand routes; pipx was run through `uv tool run`, because it isn't installed here | this commit |
| 2026-12-29 | S22 | Codex's review after a re-point: the human saw no notice at the second start; Codex's own start screen shows it with scratch settings, on 0.179.0 and 0.180.0 (pr.md, check 5) | The cause of the difference isn't known; the approvals Codex stored cover the first engine's hooks only | this commit |
