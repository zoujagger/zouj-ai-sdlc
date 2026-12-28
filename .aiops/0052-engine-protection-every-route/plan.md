---
id: 0052
title: Protect the engine the same way on every route (ADR 0010 F2a)
status: Approved
spec: ./spec.md
created: 2026-12-28
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-28T13:30:51Z
approved-via: prompt
approved-sha256: 5b1675840c067c71c3ea5f959600ce8d209abcdf0cd3d354a65176d2e8a994f3
---

# Plan: Protect the engine the same way on every route (ADR 0010 F2a)

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
**The human's answers to the plan's stress test (2026-12-28), each the recommended option:**
1. An unreadable engines record blocks every guarded call, Reads included, and F2a ships no repair: accepted (ADR
   0011, flag 6). F2b's spec adds `sdlc repair` for the record and a header upgrade path.
2. The recorded S12 line stays refused (`ENGINE_RES[3]` crossing `;`) and the bare
   `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` stays passing, both pinned by S1; the `;`-crossing false positive is
   named in "Left open by 0052". No new pattern and no narrowing of `ENGINE_RES[3]` here.
3. The test gaps are accepted for F2a: uv, pyenv and pipx simulated, the real wheel and smoke install in CI only
   (`PackageBuild`, `SmokeScript` must pass there), no live Codex or OpenCode CLI. The release intent adds a smoke run
   on a real `uv tool install` and `pipx install`, each trying a Write into the engine.

**The human's decisions at the spec gate (2026-12-28), recorded here because the approved spec isn't edited.**
- All six Security flags are accepted as written:
  1. The project-code exemption keys on the session project root (`CLAUDE_PROJECT_DIR`, else the cwd's repo).
  2. An in-repo virtualenv is project code; the residual is named in "Left open by 0052".
  3. `python -c` can still change the engines record.
  4. `$XDG_CONFIG_HOME` is ignored.
  5. Failing closed blocks more.
  6. The narrowing leaves one residual: an in-project copy of `bin/sdlc` under another name.
- All five open-question recommendations are accepted:
  - (1) The record's format and path are the ones [ADR 0011](../../docs/adr/0011-user-level-engines-record.md)
    defines (Accepted).
  - (4) An in-repo venv is project code.
  - (6) The narrowing applies in every repo, and the S8 and review-round-2 scratch copies, which copy the engine
    *out*, stay refused.
  - (9) The `make dev` form stays refused, as R-10 and AC-5 say, until this plan's **first** red test reproduces the
    exact recorded S12 line (spec open question 7b's correction) and names the check that refused it. That test is S1.
  - (10) Shell writes keep G-TOOL-02.

**What S1 will pin (reproduced read-only while drafting this plan, through `guards.check_bash` on the current code,
in this checkout and in a directory with no repo).** The recorded line is refused by G-GATE-07. The only pattern that
matches is `ENGINE_RES[3]` (`guards/human_only.py:27`, the "dynamic subcommand" pattern
`(^|[\s;&|(/])sdlc\s+(-\S+\s+)*\S*[$`]`). Its `(-\S+\s+)*` takes `--version;` as one option word (`\S` matches `;`),
so the pattern crosses into the next segment and matches the `$` of `CLAUDE_PLUGIN_ROOT=$PWD`. Nothing else in
G-GATE-07 matches it: not `_plugin_engine_sh`, not `_dynamic_engine_call`, not `ENGINE_RES[0..2]` or `[4..9]`. The
same line without that segment passes, which agrees with the record. The bare form
`CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` passes `check_bash` today. So the refusal was the earlier segment
`bin/sdlc --version;` followed by a word holding `$`, not the inline prefix. Per decision (9), this plan changes
neither decision:
- S1 pins the recorded line as refused by `ENGINE_RES[3]`, and the bare form as decided today.
- `ENGINE_RES[3]` is unchanged, so the line stays refused.
- The false positive (`sdlc --version; X=$Y`) is named in "Left open by 0052".
- Narrowing it, or refusing the bare form, is a later decision (stress-test question 2).

**Order, riskiest first, green after every step.**
1. **S1, the S12 reproduction.** This is the human's condition for every G-GATE-07 change. It adds `_engine_hits`, which
   S10's narrowing needs to tell the copy patterns from the rest.
2. **The roots reader and the record (S2).** This is the foundation. It reads the user's home on every call, so a
   reader that fails open, or fails closed for the wrong reason, would put every later step on a bad base.
3. **The core rule, then the adapters (S3, S4).** These change what G-TOOL-01 decides on every harness. The 911-entry
   corpus and the Codex and OpenCode conformance replays run at each step, together with a new test showing that no
   corpus write target lies under a new root on the machine running the tests.
4. **The gate guard (S5, S6).** It moves from `machine.PLUGIN_ROOT` to every root, then the exemption moves to the
   session root. Flag 1 is stricter and the likeliest to break an existing route, so it is a step of its own.
5. **`_protect_engine` removed (S7).** Its three probes stay refused, with their new rule ids, only once S4 and S5
   cover the same directory.
6. **The lists (S8, S9).** The new toolchain entries come first, then `machine.globs` failing closed. S9 is the
   availability risk: it is checked once everything that reads the lists is in place.
7. **The G-GATE-07 narrowing (S10).** It changes no other step's decision. The running 0.7.4 plugin governs this
   session whatever the branch says, so ordering it earlier would not help this intent's own execution.
8. **Registry, docs and verification (S11 to S13).**

**Baseline for "green" locally.** Before S1, record these once:
- The local failures: `make test 2>&1 | grep -E '^(ERROR|FAIL):' | sort > <scratchpad>/baseline.txt`. Today these are
  the 18 environmental failures: `test_packaging.PackageBuild` (13: no `build` module) and
  `test_smoke_install.SmokeScript` (5: no ensurepip for `/usr/bin/python3` 3.14). After each step the same command
  must give exactly that file (`diff` empty).
- The fixture hashes: `sha256sum tests/fixtures/guard-corpus.json tests/fixtures/codex-differences.json
  tests/fixtures/opencode-differences.json > <scratchpad>/fixtures.sha256`. S13 checks them with `sha256sum -c`.
  Tests pin bytes by hash and never compare against `main`'s files (0051 review round 1's BLOCKER).
- The cold start of `main`: `git archive main lib | tar -x -C <scratchpad>/main`, then
  `python3 scripts/cold-start.py --runs 20 --lib <scratchpad>/main/lib` and the same for this checkout, back to back.

Each step also runs its own test module, from `tests/` (the modules import `helpers`):
`cd tests && python3 -m unittest <module> -v`.

**Lessons from 0051 that apply to this session** (they come from the installed 0.7.4 plugin, not this branch).
- **Shell writes into `lib/sdlc_engine/`.** G-GATE-07 refuses every agent `cp`, `mv`, `install`, `rsync`, `ln` or
  `cat`/`tee >` whose line names `lib/sdlc_engine/` or `bin/sdlc`, and any command text holding `sdlc_engine.`,
  `import sdlc_engine` or `-m sdlc_engine`. This holds until this intent ships *and* the plugin is upgraded.
  - New files under `lib/sdlc_engine/` (`engine_roots.py`) are created with the Write tool, and edits are made with
    Edit. No step needs a mode change or a copy there (`engine_roots.py` is a plain 644 module).
  - If one turns up, it is the human's `!` step, named in the Deviation log, and never worked around.
- **No engine code on the command line.** Tests are run as modules (`python3 -m unittest test_x`), never as
  `python3 -c "…sdlc_engine…"`. S1's reproduction line, and every fixture text naming deploys, merges, lock paths or
  engine commands, goes into a test file written with the Write tool, never into a heredoc or a command line.
  - A command such as `bin/sdlc --version; X=$Y` is refused too (S1's finding).
- **Lint.**
  - `make lint` runs `ruff check` only when `ruff` is on `PATH`. The hooks' `PATH` may not have it, so ruff's
    F-rules (F401, unused imports) can fail on CI only.
  - Stand-in, after each step: `~/anaconda3/bin/ruff check --select F lib tests` if present. Run it to check only,
    never `ruff format`, which would reformat the repo (memory note).
  - Otherwise `python3 -m compileall -q lib tests` and a read of each changed module's imports.
  - After each step, `git status` must list only that step's files. A file reformatted by the post-edit hook is
    restored with `git checkout -- <file>`.
- **Skips.** `test_core.Hygiene` allows only its listed skip reasons (`tests/test_core.py:3122`). New tests need no
  skip:
  - the owner check mocks `os.geteuid`;
  - the FIFO and the mode checks run on Linux and macOS;
  - the virtualenv is `python3 -m venv --without-pip`, which needs no ensurepip.
- **Environment in new tests.** New tests set `HOME` to a temp directory and remove `CLAUDE_PROJECT_DIR` (as
  `RepoCase` does, `tests/helpers.py:165-176`). The real home's record must never decide a test (Risks).

**Reuse.**
- **The record reader.** `core/lists.py:256-266` `_absent` (imported, not copied) and the descriptor discipline of
  `core/lists.py:281-302` (stat, open with `O_NONBLOCK|O_CLOEXEC` and `O_NOFOLLOW`, then fstat).
- **Message helpers.** `core/model.py:81` `short`.
- **The project-code rule.** It extends `core/rules/files.py:79` and `adapters/codex.py:302-305`.
- **The per-call cache.** It follows `_PATH_DIRS` (`guards/bounds.py:87`, set and reset in `guards/bash.py:172`,
  `:185`).
- **The narrowing.** It uses the tokenizer and `segments` (`shell.py:431`, `:633`, as `_dynamic_engine_call` does,
  `guards/human_only.py:194`), `WRAPPER_WORDS`, `DIR_CMD_RE`/`DIR_ELSEWHERE_RE` (`guards/paths.py:56-57`),
  `SHELL_FED_RE` and `SHELL_RUN_RE` (`guards/commands.py:176`, `:181`).
- **Test fixtures.**
  - `ProtectionIdentity` (`tests/test_assets.py:247-385`): its checkout, plugin and wheel trees.
  - The Codex site-copy fixture (`tests/test_codex_round1.py:217-229`) and the `guard_corpus.Fixture`.
  - The adapters' fixture environments (`tests/test_codex_adapter.py:48`, `tests/test_opencode_adapter.py:52`).
- **The guards package fixtures.** Every definition a step adds or edits under `guards/` gets its entry in
  `tests/fixtures/guards-v0.4.3.json` (the `sha256` from `scripts/guards-names.py`'s `record` on the edited module,
  and `names`/`uses` for a new definition) and in `tests/fixtures/guards-layout.json` (name → module). New names are
  re-exported in `guards/__init__.py`. Each step names the definitions it changes, and the Deviation log lists any
  others (0029 and 0030 did the same).
- **Boundary allowlists.** These are approved with this plan, as in 0039, 0048 and 0051.
  - `tests/test_canonical.py:513-534`: one `:(exclude)` entry per file, each with the comment
    `# 0052 S<n>: <why>`. The entries are `core/model.py`, `core/errors.py`, `core/port.py`, `guards/human_only.py`,
    `guards/bash.py`, `guards/bounds.py`, `guards/commands.py`, `guards/edit.py`, `guards/__init__.py`,
    `resources/defaults/toolchain-paths`, `resources/defaults/rules`, `resources/defaults/rules.md`.
    `core/rules/files.py`, `guards/paths.py` and the three adapters are already excluded.
  - `tests/test_projections.py:1338-1343`: `ALLOWED_0052` holds the `core/` and `guards/` paths above.

**Code sketches** (to be written in the steps, not now):

```python
# lib/sdlc_engine/engine_roots.py (new; stdlib os, stat, sys; core.errors and core.lists._absent; sysconfig only
# inside _narrow). Outside core/: the only module that reads sys paths, the engine's location and the record.
HEADER = "zouj-ai-sdlc-engines 1"
MAX_BYTES, MAX_ENTRIES, MAX_PATH = 65536, 256, 4095
_memo = {}                       # record path -> ((st_dev, st_ino, st_size, st_mtime_ns), entries)

def record_path(home): return os.path.join(home, ".config", "zouj-ai-sdlc", "engines")

def read_record(home):
    """ADR 0011. () when absent; EngineRecordUnusable(path, reason) when unreadable. A HOME that isn't absolute
    reads no record: core.rules.common.environment_problem() decides that call (G-FAIL-05), as today."""
    # lstat -> FileNotFoundError and _absent(path): (); any other OSError (ENOTDIR included): strerror
    # S_ISLNK "a symbolic link"; not S_ISREG "not a regular file"; st_uid not in (geteuid(), 0) "owned by another
    # user"; st_mode & 0o022 "group- or world-writable"; st_size > MAX_BYTES "over 64 KiB"
    # memo hit on the lstat key: return it (one lstat per lookup, one read per process while unchanged)
    # os.open(O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC); fstat: regular and the same (st_dev, st_ino), else
    # "not a regular file"; read at most MAX_BYTES + 1; decode utf-8 strict ("not UTF-8")
    # line 1 == HEADER else "no 'zouj-ai-sdlc-engines 1' header"; per later line: blank or '#' skipped, else
    # "line N: not an absolute path" | "not a normal path" (normpath(p) != p) | "a control character" |
    # "over 4,095 bytes" | "/ or the home directory or above it"; > MAX_ENTRIES entries "over 256 entries"

def roots(home):
    """(kind, path) pairs, first kind kept on a duplicate: 'engine' (dirname(dirname(realpath(__file__)))),
    'interpreter' (sys.prefix, exec_prefix, base_prefix, base_exec_prefix, dirname(realpath(sys.executable)), each
    realpath'ed), 'recorded' (read_record(home)). A too-wide engine or interpreter root goes through _narrow."""

def _narrow(kind, path, home):   # '/', home or above home: engine -> <path>/sdlc_engine; prefix -> its sysconfig
    ...                          # stdlib/platstdlib/purelib/platlib/scripts/include; executable dir -> the file
```

```python
# core/model.py: ToolCall gains the slot "engine_roots" after "scan_root", keyword engine_roots=(), stored as a
# tuple of (kind, path) tuples. core/rules/files.py _paths(), for each resolved form of the target:
#   plugin check (unchanged, :79-83); then for kind, r in resolved roots:
#     skip r when r == root_real or r is inside root_real (project code: R-4, decision 4)
#     when root_real is inside r (r a strict ancestor), skip targets inside root_real
#     target inside r -> G-TOOL-01 with spec contract 3's reason and procedure for `kind`
#   then the existing `continue` for targets inside the project (:84) and G-TOOL-04
```

```python
# guards/bash.py:200-203 (S1 adds _engine_hits; S10 the narrowing)
hits = _engine_hits(plain)                       # indices of ENGINE_RES that match, in order
dynamic = _dynamic_engine_call(cmd, plain)
copy_only = bool(hits) and set(hits) <= {7, 8, 9} and not hook_sh and not dynamic
lifted = copy_only and 9 not in hits and _copy_in_project(cmd, plain, cwd, _session_root(cwd))
human_only = hook_sh or (bool(hits) and not lifted) or dynamic
blocked = _human_only(cmd, plain, hook_sh, human_only, initialized_, copy=copy_only)  # the copy message (contract 9)
```

**A gap in the spec that this plan decides (open to the human at the gate).** Contract 9's condition 1 reads each
engine mention as a tokenizer word. A mention inside a heredoc body is not a word. The plan reads it like this:
- A body given to a program that isn't a shell (`python3 - <<'EOF'`, S7's form) counts as text, not as a path, so
  condition 1 doesn't apply to it. A program like that can already do anything with that body (the `python -c`
  class).
- `ENGINE_RES[9]` still refuses any body holding `sdlc_engine.`, `import sdlc_engine` or `from sdlc_engine`.
- A body given to a shell, `source`, `.` or `eval` fails condition 4, as the spec says.

## Steps
- [x] **S1**: Reproduce the 0051 S12 refusal and name the check that made it (`_engine_hits`)
  - Files:
    - `lib/sdlc_engine/guards/human_only.py` (modify: add `_engine_hits(plain) -> tuple[int, ...]` after
      `ENGINE_RES`, `:23-34`);
    - `lib/sdlc_engine/guards/bash.py` (modify: `:201` reads
      `human_only = hook_sh or bool(_engine_hits(plain)) or _dynamic_engine_call(cmd, plain)`, the same decision);
    - `lib/sdlc_engine/guards/__init__.py` (re-export);
    - `tests/fixtures/guards-v0.4.3.json` (the new definition, and `_check_bash`'s `sha256`);
    - `tests/fixtures/guards-layout.json`;
    - `tests/test_human_only_0052.py` (create, with the Write tool: the S12 line holds `$PWD`, `bin/sdlc` and
      `make validate`);
    - the two boundary allowlists (`guards/human_only.py`, `guards/bash.py`).
  - Test first: `cd tests && python3 -m unittest test_human_only_0052.MakeDevS12 -v` is red, because
    `_engine_hits` doesn't exist (ImportError). The class is a `RepoCase`.
    - `test_recorded_line_refused_by_engine_res_3`: the exact recorded line, with `cd <self.root>` in place of
      `cd <repo>`:
      ```
      cd <repo>; echo "== 3"; git diff --stat main -- hooks bin skills agents templates .claude-plugin;
      git diff --stat main -- tests/fixtures/guard-corpus.json; echo "(empty above = ok)"; echo "== 5";
      bin/sdlc --version; CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version; echo "== validate";
      make validate 2>&1 | tail -1
      ```
      It is one line, broken here only for reading. The test checks:
      - `check_bash` returns a G-GATE-07 block with today's generic message (`human_only.py:265-273`);
      - `_engine_hits(plain) == (3,)`, with `plain` built as `bash.py:193` builds it;
      - `_plugin_engine_sh(plain, cwd)` and `_dynamic_engine_call(cmd, plain)` are both False.
      It runs in the initialized repo and again in a directory with no repo (every repo, ADR 0004).
    - `test_without_the_segment_passes`: the same line without `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version;` passes
      G-GATE-07, and `_engine_hits` is `()`. This agrees with the record.
    - `test_bare_make_dev_form_as_today`: `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` and
      `CLAUDE_PLUGIN_ROOT=<ROOT> bin/sdlc --version`, alone, get `check_bash` → None, as today, and `_engine_hits`
      is `()`. Its docstring cites decision (9): the plan keeps this decision, and changing it is a later intent.
    - `test_prefix_never_lifts_human_only`: `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc hook pre-bash`,
      `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc approve 0001 plan` and `CLAUDE_PLUGIN_ROOT=$PWD bash hooks/engine.sh prompt`
      are G-GATE-07.
    - `test_hits_cover_every_pattern`: for each index of `ENGINE_RES`, one fixture text matches exactly that index
      (so a later pattern change shows up here).
  - Green: the helper, and `:201` using it. `tests.test_guards` (`HumanOnlyEveryRepo`, `:1296`, and the engine-call
    classes, `:520-720`) and `tests.test_guards_package` pass. Then the baseline diff.
  - Covers: AC-5

- [x] **S2**: Add the engines record reader and the roots (`engine_roots.py`), with the G-FAIL-05 text
  - Files:
    - `lib/sdlc_engine/engine_roots.py` (create, with the Write tool, as in the Approach sketch);
    - `lib/sdlc_engine/core/errors.py` (modify: `EngineRecordUnusable(path, reason)`, a `GuardError` beside
      `ListUnusable`, `:8-15`);
    - `lib/sdlc_engine/core/port.py` (modify: `RECORD_REASON` and `RECORD_PROCEDURE` beside `LIST_PROCEDURE`, `:10-14`,
      with spec contract 5's text, and a `from_error` branch for `EngineRecordUnusable`, `:21-38`);
    - `tests/test_engine_roots.py` (create);
    - the boundary allowlists (`core/errors.py`, `core/port.py`).
  - Test first: `cd tests && python3 -m unittest test_engine_roots -v` is red (no module).
    - `Record::test_absent`: there is nothing at the path, in a home with `.config/` and in one without it → `()`.
    - `Record::test_valid`: the header, blank lines, `#` comments, two entries (one that doesn't exist) → those two,
      in order.
    - `Record::test_unreadable`, one subTest per shape, each `EngineRecordUnusable` with contract 5's `<reason>`:
      - a symbolic link, a dangling link included (not absent);
      - a FIFO and a directory;
      - another owner (`os.geteuid` mocked; uid 0 is accepted);
      - modes `0o664` and `0o646`;
      - 64 KiB + 1 byte;
      - bytes that aren't UTF-8;
      - no header, and the header `zouj-ai-sdlc-engines 2` (a newer version fails closed, ADR 0011);
      - entry lines `rel/x`, `/a/../b`, `/a//b`, `/a/`, `/a\x01b`, a 4,096-byte path, `/`, the home directory, and a
        directory above the home directory;
      - 257 entries;
      - a `.config` that is a regular file (the ancestor isn't a directory).
    - `Record::test_memo`: two reads open the file once (`os.open` counted through a mock). A rewrite with a new mtime
      is read again.
    - `Record::test_non_absolute_home`: `""` and `"rel"` → `()`, and nothing is opened.
    - `Roots::test_kinds_and_order`: `engine` first, which is the `lib/` of this checkout. Then the five interpreter
      paths, realpath'ed. Then `recorded`. A duplicate keeps its first kind.
    - `Roots::test_base_prefix_fixture` (R-12's uv- or pyenv-managed base, simulated): `sys.base_prefix` and
      `base_exec_prefix` are mocked to `<home>/.local/share/uv/python/cpython-3.12-x/` and to
      `<home>/.pyenv/versions/3.12.1`. Both appear as `interpreter`.
    - `Roots::test_too_wide_narrowed`:
      - `sys.prefix` mocked to the home directory → the `sysconfig` paths for it, never the home directory itself;
      - an executable in the home directory → the file;
      - an `engine` root `/` (`__file__` mocked) → `/sdlc_engine`.
      - A recorded `/` is unreadable (above).
    - `Message::test_g_fail_05_text`: `port.from_error(EngineRecordUnusable(...), "guard-files").message()` equals
      contract 5's text, with `~/.config/zouj-ai-sdlc/engines`, the reason, and `sdlc why G-FAIL-05`. No absolute
      home path appears.
    - `Imports::test_stdlib_only_and_lazy`: in a `python3 -I` subprocess that imports the module through
      `importlib` (the name built at run time), `sysconfig` isn't in `sys.modules` after `roots()` on a normal
      prefix. The module imports only `os`, `stat`, `sys` and `.core`.
  - Green: the module, the error class and the port branch. `tests.test_core` passes
    (`test_core_reads_no_harness_shape`, `:112`: the new constants hold no `CLAUDE_`). Then the baseline diff.
  - Covers: AC-2, AC-3

- [x] **S3**: Add `ToolCall.engine_roots` and judge G-TOOL-01 on every root in the core rule
  - Files:
    - `lib/sdlc_engine/core/model.py` (modify: `ToolCall.__slots__` and `__init__`, `:39-54`; the docstring names
      the field);
    - `lib/sdlc_engine/core/rules/files.py` (modify: `_paths`, `:66-103`, as in the Approach sketch; the module
      docstring, `:3`);
    - `tests/test_engine_protection.py` (create);
    - `tests/test_core.py` (modify: `test_core_reads_no_harness_shape`, `:112-126`, also refuses, under `core/`, the
      attributes `prefix`, `exec_prefix`, `base_prefix`, `base_exec_prefix` and `executable` on `sys`, any import of
      `engine_roots`, and the string `zouj-ai-sdlc/engines`);
    - the boundary allowlist (`core/model.py`).
  - Test first: `cd tests && python3 -m unittest test_engine_protection.CoreRule -v` is red. Each test builds a
    `ToolCall` directly, in temp trees.
    - `test_field_default_and_identity`: `engine_roots` defaults to `()`. It is part of `==`, `hash` and `repr`.
      `ToolCall(...)` without it, as `cli_hooks.py:63-67` and `tests/test_audit.py:40` build it, still works.
    - `test_each_kind_refused`: a Write inside an `engine`, an `interpreter` and a `recorded` root (outside the
      project) is G-TOOL-01, with contract 3's reason and procedure for that kind. The root is shown with `~` for
      home.
    - `test_both_resolved_forms`: a link in the project to a root, and a `..` path into it, are each refused.
    - `test_plugin_first`: a root inside `plugin_root` gets the plugin's message, unchanged (`:79-83`).
    - `test_project_code`: a root equal to the project root, and one inside it (a vendored engine, an in-repo
      `.venv`: decision 4), is skipped. A root that is a strict ancestor of the project root (`/x` with the project
      at `/x/src/app`) doesn't refuse targets inside the project, but refuses `/x/other`.
    - `test_unresolvable_root`: a root in a symlink loop → G-FAIL-05 (`PathUnresolvable`).
    - `test_no_roots_as_before`: with `engine_roots=()`, every decision of the `CoreRule` fixtures equals the decision
      without the field.
    The extended boundary test is red against a planted `core/x.py` fixture string (its control case), then green
    on the real `core/`.
  - Green: the slot and `_paths`. Nothing fills the field yet, so `tests.test_core_parity`, `tests.test_core`
    (corpus, `:2907`) and `tests.test_conformance` replay unchanged. Then the baseline diff.
  - Covers: AC-1, AC-2

- [x] **S4**: Fill the field in the Claude Code adapter (Codex and OpenCode through it) and map record errors
  - Files:
    - `lib/sdlc_engine/adapters/claude_code.py` (modify: import `engine_roots` at module top. Both `ToolCall(...)`
      constructions in `to_call`, `:141-146` and `:175-186`, pass `engine_roots=engine_roots.roots(home)`. `main`'s
      `to_call` call, `:331`, catches `errors.GuardError` as `port.from_error(e, hook)`, beside the
      `PayloadError` branch);
    - `lib/sdlc_engine/adapters/codex.py` (modify: `_core`, `:352-355`, the same `GuardError` branch);
    - `tests/test_engine_protection.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_protection.Routes -v` is red. Each case runs the real
    adapter in a `python3 -I` subprocess with `HOME` set to a temp directory, against a separate temp project, with
    no `CLAUDE_PROJECT_DIR` but the project's.
    - Install forms:
      - (a) the plugin tree: `CLAUDE_PLUGIN_ROOT` pointing at a copy of the checkout outside the project;
      - (b) a source checkout outside the project: a copy of `lib/` with no marker, run from its `lib/`;
      - (c) a virtualenv: `python3 -m venv --without-pip`, with `sdlc_engine/` copied into its `site-packages`, run
        with its own python;
      - (d) an installed wheel: `sdlc_engine/` copied into a temp `site/`, run with `-I` and `site/` on `sys.path`,
        as in `ProtectionIdentity.test_wheel_route`.
    - Harnesses:
      - Claude Code: `claude_code.main(["files"])` on a Write;
      - Codex: `adapters.codex pre-tool-use` on an `apply_patch` Add and an Update;
      - OpenCode: `adapters.opencode tool` on `write` and `edit`.
    - Targets: an engine `.py` file (`sdlc_engine/approvals.py`), a `resources/` file, `sys.prefix`, and the
      venv's base prefix (from `sys.base_prefix`, which is never written: the guard refuses before any write).
    - `test_every_form_every_harness`: every combination above is G-TOOL-01. The plugin tree (a) gets the plugin's
      message on all three harnesses. A wheel's `.py` file (d) gets the `engine` kind on all three harnesses (today
      Claude Code allows it: red). The prefixes get the `interpreter` kind. Each harness gives the same rule id and
      reason text.
    - `test_recorded_engine_other_harness`: a record in the temp home lists a fake engine directory (`<tmp>/other/`
      holding `sdlc_engine/`). A Write there is G-TOOL-01 `recorded` under each harness.
    - `test_no_record_as_before`: with no record, `Write src/app.py` in the project and `Read README.md` are allowed.
      The same calls with the record absent and with a valid record naming an unrelated directory are decided
      identically (AC-2, "decided exactly as before").
    - `test_unreadable_record_blocks_every_guard`: a mode `0o666` record → `read`, `files`, `bash`, `deploy` and
      `tests` are each G-FAIL-05 with contract 5's text under Claude Code, and so is a Codex shell call. None of them
      is the G-FAIL-05 "failed internally" text.
    - `CorpusTargets::test_no_write_target_under_a_new_root`: for each `guard-files` and `guard-tests` corpus entry,
      filled by `guard_corpus.Fixture`, the target's real and lexical paths are not under any root of
      `engine_roots.roots(fixture_home)` that isn't already under the fixture's plugin root. So the corpus is
      independent of where the running interpreter lives (WSL `/usr`, CI's tool cache).
    - `Audit::test_roots_not_logged`: a G-TOOL-01 `interpreter` block in an initialized repo writes one audit line
      with the same keys as a G-TOOL-04 line. Neither a root nor the record's path appears in it (0048's closed
      forms).
  - Green: the adapter changes. Then `tests.test_core_parity` (911 entries unchanged), `tests.test_conformance`
    (Codex 758 / 726 / 32 / 153, OpenCode 894 / 861 / 33 / 17), `tests.test_codex_*`, `tests.test_opencode_*`,
    `tests.test_audit`, `tests.test_assets` and the baseline diff.
  - Covers: AC-1, AC-2, AC-3

- [x] **S5**: Judge the gate guard's shell writes and edits against the same roots (`_in_engine`)
  - Files:
    - `lib/sdlc_engine/guards/bounds.py` (modify: `_ENGINE_ROOTS`, a `ContextVar` beside `_PATH_DIRS`, `:87`);
    - `lib/sdlc_engine/guards/commands.py` (modify: `_in_plugin`, `:857-867`, becomes `_in_engine(target, cwd, root)`.
      It returns `(kind, root)` or None: `machine.PLUGIN_ROOT` as kind `plugin` first, then the call's roots, under
      the project-code rule of S3. `_write_safety_problem`, `:870-883`, answers G-TOOL-02 with contract 4's
      per-kind reason; the plugin text, `:878-880`, is unchanged);
    - `lib/sdlc_engine/guards/edit.py` (modify: the import, `:12`, and `check_edit`, `:44-49`: G-TOOL-01 with
      contract 3's text for the kind, the plugin's unchanged);
    - `lib/sdlc_engine/guards/bash.py` (modify: `_check_bash_bounded`, `:164-186`, sets and resets `_ENGINE_ROOTS`
      from `engine_roots.roots(str(Path.home()))` before `_check_bash`, and turns `EngineRecordUnusable` into the
      contract-5 block, hook `zouj-ai-sdlc`);
    - `check_edit` does the same at its start (`guards/edit.py:35`);
    - `_in_engine` reads `_ENGINE_ROOTS`, else computes the roots itself (a caller outside a call, such as
      `cli._agent_blocked`);
    - `lib/sdlc_engine/guards/__init__.py`, and the two guards fixtures (`_in_plugin` leaves `names` and
      `definitions`; `_in_engine` and `_ENGINE_ROOTS` join them, with the `sha256` of `_write_safety_problem`,
      `check_edit` and `_check_bash_bounded`);
    - `tests/test_engine_protection.py`;
    - the boundary allowlists (`guards/bounds.py`, `guards/commands.py`, `guards/edit.py`).
  - Test first: `cd tests && python3 -m unittest test_engine_protection.GateGuard -v` is red. `check_bash` and
    `check_edit` run in-process, with `engine_roots.roots` patched to fixture roots (an engine copy outside the
    project, a fake prefix and a recorded directory) and `HOME` set to a temp directory.
    - `test_shell_writes_each_kind`: `echo x >> <root>/sdlc_engine/a.py`, `cp x <root>/`, `mv x <root>/y`,
      `rm <root>/z`, `tee <root>/t < /dev/null` and `tar -xf a.tar -C <root>` are G-TOOL-02 with the kind's reason,
      in the initialized repo and in a repo without `.aiops/` (`gates=False`). Today they are allowed or G-TOOL-04
      (red).
    - `test_edit_each_kind`: `check_edit` of a Write into each kind is G-TOOL-01, in the initialized repo.
    - `test_plugin_unchanged`: `echo x > {ROOT}/lib/x.py` still gets today's G-TOOL-02 text
      (`tests/test_guards.py:1095`, `:1275`).
    - `test_in_repo_venv_is_project_code`: a root under `<project>/.venv/` → `echo x > .venv/lib/x.py` passes
      G-TOOL-02 and is judged by the lock as any project file is (decision 4).
    - `test_unreadable_record`: a mode `0o666` record gives G-FAIL-05 (contract 5, hook `zouj-ai-sdlc`) for
      `check_bash("ls")` in a repo without `.aiops/` and for `check_edit` of `src/app.py`.
    - `test_roots_once_per_call`: `engine_roots.roots` is called once for a command with ten targets.
  - Green: the changes above. Then `tests.test_guards` (all of it: G-TOOL-02 at `:1095`, `:1275`, `:5410-5413`),
    `tests.test_guards_package`, `tests.test_shell_hooks`, `tests.test_assets.ProtectionIdentity`,
    `tests.test_codex_*`, `tests.test_opencode_*`, `tests.test_core_parity`, `tests.test_conformance`, and the
    baseline diff.
  - Covers: AC-1, AC-2, AC-3

- [x] **S6**: Key the gate guard's project-code exemption on the session root (flag 1) and extend `_holds_toolchain`
  - Files:
    - `lib/sdlc_engine/guards/paths.py` (modify: add `_session_root(cwd)`, which is `CLAUDE_PROJECT_DIR` when set,
      else `project_root(cwd)` (the `machine` import, `:13`). `_holds_toolchain`, `:62-73`, adds every root of the
      call that isn't project code to `inside`, beside `PLUGIN_ROOT`);
    - `lib/sdlc_engine/guards/commands.py` (`_in_engine` compares with `_session_root(cwd)`, not the `root` it is
      given);
    - `lib/sdlc_engine/guards/__init__.py`, and the two guards fixtures (`_session_root` added, the `sha256` of
      `_holds_toolchain` and `_in_engine`);
    - `tests/test_engine_protection.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_protection.SessionRoot -v` is red.
    - `test_cd_into_engine_checkout_is_not_project_code`: `CLAUDE_PROJECT_DIR` is the session repo, and the payload's
      `cwd` is an engine checkout outside it (a git repo whose `lib/` is a fixture `engine` root, and a separate
      plugin-tree copy for kind `plugin`). `echo x > lib/sdlc_engine/a.py` is G-TOOL-02, and so is a `check_edit`
      Write there (G-TOOL-01). Today the checkout counts as the project and both pass (red).
    - `test_session_checkout_is_project_code`: with `CLAUDE_PROJECT_DIR` equal to that checkout, both pass (R-4: this
      repo's own `make dev` route).
    - `test_holds_a_root`: `cp -r x <parent of a recorded root>/` and `tar -xf a.tar -C <parent>` are refused, as
      for the plugin today. The parent of a project-code root is not refused for that reason.
    - `test_codex_session_root_from_payload` (the residual flag 1 names): under the Codex adapter, the root is the
      payload's `cwd`, as today, and the test pins that.
  - Green: the session root and `_holds_toolchain`. Then `tests.test_guards`, `tests.test_assets.ProtectionIdentity`
    (`test_checkout_route` sets the project as the session), `tests.test_shell_hooks`, `tests.test_setup`
    (`:833-854`), `tests.test_guards_package`, and the baseline diff.
  - Covers: AC-1, AC-4

- [x] **S7**: Remove `_protect_engine`: the `engine` root covers Codex and OpenCode (contract 8)
  - Files:
    - `lib/sdlc_engine/adapters/codex.py` (delete `_protect_engine`, `:298-309`, and its calls, `:553`, `:580`);
    - `lib/sdlc_engine/adapters/opencode.py` (delete the call, `:353`);
    - `tests/test_codex_round1.py` (modify: `test_r1_9_outside_the_project`, `:231-243`, expects G-TOOL-01 for the two
      `apply_patch` probes and G-TOOL-02 for the shell probe; the docstring says why);
    - `tests/test_engine_protection.py`.
  - Test first: `cd tests && python3 -m unittest test_codex_round1 test_engine_protection.NoPathJoin -v` is red.
    - The three probes still exit 2, but today they name G-TOOL-04.
    - `NoPathJoin::test_path_unchanged`: `codex._pre_tool_use` (shell and `apply_patch`) and `opencode._tool` (`write`)
      leave `os.environ["PATH"]` byte-equal. Today the engine directory is prepended.
    - `test_inside_the_project_is_project_code` (`:245`) passes unchanged.
  - Green: the deletion. Then `tests.test_codex_*`, `tests.test_opencode_*`, `tests.test_conformance` (counts
    unchanged) and the baseline diff. These are the corpus-adjacent changes this intent lists, as the spec requires:
    exactly these three ids.
  - Covers: AC-1, AC-5

- [x] **S8**: Add the engines record, uv, pyenv and pipx to `toolchain-paths`
  - Files:
    - `lib/sdlc_engine/resources/defaults/toolchain-paths` (modify: append contract 6's five lines after `:23`; the
      header comment, `:1-3`, names the engines record);
    - `tests/test_plugin_tree.py` (modify: `Ownership.LIST_SHA256["toolchain-paths"]`, `:598-603`, set to the new
      file's sha256, with the comment `# 0052 S8: the engines record, uv, pyenv and pipx (ADR 0010 Contract 1)`);
    - `tests/test_engine_protection.py`;
    - the boundary allowlist (`resources/defaults/toolchain-paths`).
  - No human step: the file isn't human-owned (spec contract 6; `resources/defaults/protected-paths` doesn't name it).
  - Test first: `cd tests && python3 -m unittest test_engine_protection.Toolchain -v` is red. The targets are
    `~/.config/zouj-ai-sdlc/engines`, `~/.config/zouj-ai-sdlc/new`, `~/.config/zouj-ai-sdlc` itself,
    `~/.local/share/uv/tools/zouj-ai-sdlc/bin/sdlc`, `~/.pyenv/versions/3.12.1/bin/python3` and
    `~/.local/share/pipx/venvs/zouj-ai-sdlc/x`, with `HOME` set to a temp directory.
    - `test_edit_write_refused`: a Write to each, through `claude_code.main(["files"])`, is G-TOOL-04 naming the
      entry's reason, in a repo with and without `.aiops/`.
    - `test_shell_writes_refused`: `echo x > <each>` through `check_bash` is G-TOOL-04, also with `gates=False`.
    - `test_list_lines`: each new line has at most two `*` and a reason, and nothing listed before is gone (the
      `Toolchain.GLOBS` of `tests/test_opencode_protection.py:59` included).
    - `Ownership.test_protection_lists_unchanged` turns red once the list changes, and green with the new hash.
  - Green: the five lines and the hash. Then `tests.test_core_parity`, `tests.test_conformance`,
    `tests.test_codex_protection`, `tests.test_opencode_protection`, `tests.test_plugin_tree`, and the baseline diff.
  - Covers: AC-2

- [x] **S9**: Make `machine.globs` fail closed on a missing shipped list (contract 7)
  - Files:
    - `lib/sdlc_engine/machine.py` (modify: `globs`, `:100-109`. For `ASSETS / "defaults" / name`, a path that is
      missing, a link or not a regular file (`lstat`), or that raises `OSError` on read, raises
      `core.errors.ListUnusable(name, detail)`. The project list keeps `is_file()`, so a missing one means no
      entries);
    - `lib/sdlc_engine/guards/bash.py` (`_check_bash_bounded` catches `ListUnusable` as
      `G-FAIL-06` with `core/port.py:10-14`'s `LIST_PROCEDURE`, hook `zouj-ai-sdlc`);
    - `lib/sdlc_engine/guards/edit.py` (`check_edit`, the same);
    - `lib/sdlc_engine/cli.py` (modify: `main`, `:1146`. `COMMANDS[...]` raising `ListUnusable` prints `sdlc: <the
      error>. Procedure: reinstall or repair the engine.` on stderr and returns 1);
    - the two guards fixtures (the `sha256` of `_check_bash_bounded` and `check_edit`);
    - `tests/test_engine_protection.py`.
  - Test first: `cd tests && python3 -m unittest test_engine_protection.ShippedLists -v` is red. Each case uses a
    temp copy of `lib/` and `bin/sdlc` (copied by the test's own Python) with one shipped list removed, replaced by
    a link, or replaced by a directory. It runs the copy's `sdlc hook pre-bash` or `pre-edit` (stdin payload,
    `python3 -I`, markers removed) with a call that reads that list:
    - `secret-paths` and `toolchain-paths`: `echo x > <tmp>/outside/f`;
    - `protected-paths`: `echo x > .github/workflows/aiops-gates.yml` in the initialized repo;
    - `readonly-exempt`: a pre-edit Write of `src/app.py` in state 3.
    Each case is G-FAIL-06 naming the list, where today it passes (red).
    - `test_project_list_missing_means_none`: no `.aiops/config/<name>` → decisions as today.
    - `test_cli_exit_1_writes_nothing`: the copy's `sdlc init --force`, with `CLAUDECODE=1` and `protected-paths`
      missing, exits 1 with the one line, and a snapshot of the repo is unchanged.
    - `test_package_lists_present`: this checkout's four lists exist, so the suite itself runs.
  - Green: the changes above. Then the full baseline diff (every caller, spec contract 7's list: `cli.py:653`,
    `:655`, `guards/edit.py:82`, `guards/paths.py:126`, `:221`, `guards/git_ops.py:403`, `:482`, `:1261`, `:1354`,
    `:1480`, `guards/commands.py:889`, `:1120`, `:1269`), `tests.test_shell_hooks` (the `PluginCopyCase` faults,
    `:1141-1159`), `tests.test_lifecycle`, `tests.test_setup` and `tests.test_cli`.
  - Covers: AC-3

- [x] **S10**: Narrow G-GATE-07 for ordinary source edits inside the project (contract 9)
  - Files:
    - `lib/sdlc_engine/guards/human_only.py` (modify: add `_copy_in_project(cmd, plain, cwd, session) -> bool`,
      contract 9's four conditions plus the Approach's heredoc rule. `_human_only`, `:236-283`, gains
      `copy=False`, and when it is set uses contract 9's reason and procedure);
    - `lib/sdlc_engine/guards/bash.py` (modify: `:200-203`, as in the Approach sketch);
    - `lib/sdlc_engine/guards/__init__.py`, and the two guards fixtures (`_copy_in_project` added, the `sha256` of
      `_human_only` and `_check_bash`);
    - `tests/test_human_only_0052.py`.
  - Test first: `cd tests && python3 -m unittest test_human_only_0052.Narrowed test_human_only_0052.StillRefused -v`
    is red. These are `RepoCase` tests in execution state, with `CLAUDE_PROJECT_DIR` set to the repo. Each text is
    written in the test file, never on a command line.
    - `Narrowed::test_lifted`: these forms pass G-GATE-07; today the first five are refused (red):
      - `cp skills/setup/SKILL.md lib/sdlc_engine/resources/skills/setup/SKILL.md`;
      - `cp -p bin/sdlc-worktree lib/sdlc_engine/resources/bin/`;
      - `mv lib/sdlc_engine/a.py lib/sdlc_engine/b.py`;
      - `tee lib/sdlc_engine/x < y > /dev/null`;
      - `python3 - <<'EOF'` whose body edits `lib/sdlc_engine/...` paths beside an `install-state` word;
      - `chmod 755 lib/sdlc_engine/resources/bin/sdlc-worktree` (no pattern refuses it today, and that stays so).
      They run in this repo and in a temp repo without `.aiops/` (every repo, decision 6).
    - `Narrowed::test_other_guards_still_judge`: the same `cp` in state 3 is G-LOCK-01. A `cp` into
      `.aiops/config.json` is still refused (G-ART-05/G-FILE-03). A `cp` to a recorded root is G-TOOL-02 (S5).
    - `StillRefused::test_kept`, each G-GATE-07 with contract 9's new copy message:
      - `cp -r lib/sdlc_engine/resources /tmp/probe/` (S8's probe) and `rsync -a lib/sdlc_engine/ <tmp>/scratch/`
        (review round 2's scratch copy);
      - `cp bin/sdlc /tmp/s`, `cat bin/sdlc > /tmp/s`;
      - `cp ~/lib/sdlc_engine/x lib/`, `cp $X/lib/sdlc_engine/x lib/`, `cp ../other/lib/sdlc_engine/x lib/`;
      - `scp lib/sdlc_engine/x host:y`;
      - `cd lib && cp sdlc_engine/x y`, `CDPATH=. cp lib/sdlc_engine/x y`;
      - `cat lib/sdlc_engine/x.sh | sh`, `bash <<'EOF'` with a `cp lib/sdlc_engine/a lib/b` body;
      - `python3 -m sdlc_engine.cli status`;
      - a heredoc body with `from sdlc_engine import approvals` (S8's form), `grep -rn "import sdlc_engine" tests`
        (flag 8's false positive, kept).
    - `StillRefused::test_human_only_and_hook_feeding`: every `ENGINE_RES[0..6]` fixture from S1's
      `test_hits_cover_every_pattern`, `sdlc uninstall`, and `bash <plugin>/hooks/engine.sh prompt` keep the generic
      message, with and without an inline `CLAUDE_PLUGIN_ROOT=$PWD` prefix. So does `cp x lib/sdlc_engine/y; sdlc
      approve 0001 plan`, where another match outranks the narrowing.
    - `StillRefused::test_s12_unchanged`: S1's three `MakeDevS12` cases pass unchanged.
  - Green: the narrowing. Then `tests.test_guards` (its engine-copy cases, `:644-646`, still blocked; `:654`, `cat
    bin/sdlc`, still allowed), `tests.test_opencode_protection.Marker`, `tests.test_guards_package`, and the
    baseline diff. G-GATE-07 isn't in the 911-entry corpus, so the corpus is unchanged. The decisions that become
    laxer are exactly `Narrowed::test_lifted`'s forms (R-11), listed in `pr.md`.
  - Covers: AC-4, AC-5

- [x] **S11**: Update the rule registry and `rules.md` for the new kinds, the record, the lists and the narrowing
  - Files:
    - `lib/sdlc_engine/resources/defaults/rules` (modify: the G-TOOL-01 title, `:78`, and the G-TOOL-02 title, `:79`,
      as in contracts 3 and 4);
    - `lib/sdlc_engine/resources/defaults/rules.md` (modify:
      - G-TOOL-01 and G-TOOL-02, `:258-264`: why each kind matters (the plugin, the engine, its interpreter, a
        recorded engine) and the procedures;
      - G-FAIL-05, `:333`: the unreadable engines record and its fix;
      - G-FAIL-06, `:348`: a missing shipped list now blocks in the gate guard and ends a CLI command;
      - G-GATE-07, `:32-38`: what the narrowing lifts and what stays refused);
    - `tests/test_engine_protection.py`;
    - the boundary allowlist (`resources/defaults/rules`, `rules.md`).
  - Test first: `cd tests && python3 -m unittest test_engine_protection.Registry -v` is red. It checks the two
    titles, that `sdlc why G-TOOL-01` names all four kinds, that `sdlc why G-FAIL-05` names
    `~/.config/zouj-ai-sdlc/engines`, and that `sdlc why G-GATE-07` names the in-project copy rule. The command runs
    through `bin/sdlc` in a subprocess. `tests.test_rules` (registry and guard sources agree, `:128-143`) must stay
    green: no id is added.
  - Green: the texts. Then `tests.test_rules`, `tests.test_cli` and the baseline diff.
  - Covers: AC-1, AC-3, AC-4

- [x] **S12**: Document F2a: architecture, ADR 0010's split note, the roadmap and the changelog
  - Files:
    - `docs/architecture.md` (modify):
      - the module map: an `engine_roots.py` row after `machine.py`'s, `:244`;
      - the fail-closed contract note: G-TOOL-01 is now on every route;
      - the distribution table's protection row, `:213`: F2a done in 0052, F2b pending;
      - the threat-model rows that name "the installed plugin" (`:426`, `:432`, `:434`) or the `PATH` join
        (`:449`, the R1-9 sentence): the engine, its interpreter and the recorded engines;
      - Known gaps: an at-a-glance row and a detailed "Left open by 0052" entry, holding:
        - an in-repo venv is project code (flag 3);
        - an interpreter write can empty or rewrite the record, and its parent directories aren't checked for links
          (flag 4);
        - `$XDG_CONFIG_HOME` is ignored (flag 5);
        - a too-wide prefix is narrowed to its `sysconfig` paths (flag 2);
        - an in-project copy of `bin/sdlc` under another name (flag 7);
        - `ENGINE_RES[9]`'s false positives (flag 8);
        - `ENGINE_RES[3]` reads across `;` (S1: `bin/sdlc --version; X=$Y` is refused, kept by decision 9);
        - Codex and OpenCode take the session root from the payload's `cwd` (flag 1);
        - the test suite's `RepoCase` reads the real home's record (Risks);
        - the `python3`-on-`PATH` fallback stays until F2b. The "Left open by 0039" note is unchanged (R-13);
    - `docs/adr/0010-unified-distribution-model.md` (modify: one line after the Status note, `:19-21`: `F2 was split
      on 2026-12-28: F2a, the per-call protection, is intent 0052; F2b, the launcher resolution and the record's
      writer, follows.` The status stays `Proposed` (R-13). Nothing else changes: the ADR is `Proposed`, so ADR
      0001's immutability doesn't apply, and the Decision section is untouched);
    - `docs/roadmap.md` (modify: item 2, `:120-126`, gains the same split, with F2a's scope marked done in 0052 and
      F2b's remaining scope named);
    - `CHANGELOG.md` (modify: an `[Unreleased]` entry for 0052, `:6`);
    - `tests/test_docs.py` (modify: a `Docs0052` class).
  - Test first: `cd tests && python3 -m unittest test_docs.Docs0052 -v` is red. It checks:
    - the module map names `engine_roots.py`;
    - "Left open by 0052" is present, with each named residual;
    - the protection row says F2a is done;
    - ADR 0010 still says `Proposed`, and its `## Decision` section hashes to the sha256 recorded in the test, taken
      before S12 (no `main` comparison);
    - the roadmap's F2 item names 0052 and F2b.
    `tests.test_docs` and `tests.test_canonical.Boundaries.test_documented` stay green.
  - Green: the doc edits. Then the baseline diff.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

- [x] **S13**: Verify the whole change on every route
  - Files: none. A failure goes back to its step, with a Deviation log row.
  - Test first: the checks below, with their results recorded in `pr.md`:
    1. `make check` gives the baseline exactly. CI's `check` job is green, with `PackageBuild` and `SmokeScript`
       included (the real wheel route).
    2. `sha256sum -c <scratchpad>/fixtures.sha256`: the corpus and both differences files are unchanged.
    3. `python3 scripts/cold-start.py --runs 20` on this checkout and on `main`'s `lib/`, back to back: (a) under
       25 ms and within 1 ms of `main`.
    4. The per-call cost (the record read and the roots happen at call time, which cold start doesn't see): 20 runs
       of `hooks/guard-files.sh` on a Write payload, with and without a valid record in a temp `HOME`, on this
       branch and on `main`'s tree. The medians must be within 1 ms.
    5. `sdlc why G-TOOL-01`, `G-FAIL-05` and `G-GATE-07` read as S11 set them, from `bin/sdlc`.
    6. The routes, by hand: a temp project bound for Codex and OpenCode (`ZOUJ_SDLC_LIB` on a copy of `lib/`
       outside it) refuses an `apply_patch` into that copy (G-TOOL-01) and `echo x >> <copy>/sdlc_engine/a.py`
       (G-TOOL-02), and allows `cp src/a src/b`. Under Claude Code, `CLAUDE_PLUGIN_ROOT` set to a copy refuses a
       Write into it.
    7. The pinned lists: the `Ownership` hash and `test_opencode_protection.Toolchain` pass.
    8. `bin/sdlc validate 0052` and `make validate` pass.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The new roots refuse legitimate work: `/usr/**` becomes G-TOOL-01/02 under the system Python, and `_holds_toolchain` refuses a copy into a directory that holds a root | medium | false blocks outside the project | roots that are project code, and targets inside the project under an ancestor root, are skipped (S3, S6); a too-wide prefix is narrowed, never dropped (S2); every block states the kind and the procedure; agents have no business writing an interpreter's files |
| An unreadable record blocks every guarded call, Reads included, in every repo, and F2a has no writer or repair | low (F2a writes none, so a record exists only by hand) | the agent is locked out until the human fixes the record | contract 5's message names the file, the reason and the fix; each unreadable shape is tested (S2) and blocks with that text, never the "failed internally" one (S4); a newer header fails closed by design (ADR 0011); stress-test question 1 |
| Corpus or conformance drift that depends on the machine (WSL's `/usr` against CI's tool cache) | low | AC-5 fails on CI only, or a decision changes silently | `CorpusTargets::test_no_write_target_under_a_new_root` (S4) proves no corpus target lies under a new root on the machine running the suite; the fixture hashes are checked at S13; the replays run at S3 to S10 |
| The session-root change (flag 1) breaks a route that relied on the cwd's repo (Codex, OpenCode, `make dev`, tests) | medium | a maintainer or harness route blocked | its own step (S6), with the route tests and `ProtectionIdentity` run there; Codex and OpenCode keep their payload root (pinned); this repo's `make dev` (session = checkout) is pinned allowed |
| The G-GATE-07 narrowing lets a human-only or hook-feeding form through | low | an agent runs a human-only command under `solo` | only `ENGINE_RES[7]`/`[8]` are lifted, and only when no other G-GATE-07 check matches; every other pattern, `UNINSTALL_RE`, `_plugin_engine_sh` and `_dynamic_engine_call` are unchanged in pattern and scope (ADR 0004); `StillRefused` pins each kept form, with and without the inline prefix; the lifted forms are Write-equivalent, and the lock and the G-TOOL checks still judge them |
| `machine.globs` failing closed blocks a dev or test route that runs a partial copy of `lib/` | medium | false G-FAIL-06 blocks, or a crash in a CLI command | S9 runs the whole suite; a missing project list still means no entries; the CLI gets one line and exit 1; the gate guard gets G-FAIL-06, not G-FAIL-01 |
| The guards fixtures (`guards-v0.4.3.json`, `guards-layout.json`) are updated beyond the step's definitions, hiding an unplanned change | low | a gate-guard change slips past review | each step names the definitions whose hash it updates; the reviewer diffs the fixture against that list; anything else goes in the Deviation log |
| The test suite reads the developer's real `~/.config/zouj-ai-sdlc/engines` (`RepoCase` keeps the real `HOME`, `tests/helpers.py:160-187`) | low now, higher once F2b writes records | local results depend on the machine; a broken record fails every gate-guard test | the new tests set `HOME` to a temp directory; no record exists on this machine or on CI today; named in "Left open by 0052" as a prerequisite for F2b (isolate `HOME` in `RepoCase`) |
| Cold start or per-call cost grows | low | slower hooks | one small module of already-loaded stdlib imports; `sysconfig` only when narrowing; one `lstat` and a memoized read per process; S13 checks 3 and 4 |
| The installed 0.7.4 plugin refuses this session's own shell work (engine text on a command line, copies into `lib/sdlc_engine/`), and its post-edit hook reformats the repo | high | slower execution; unrelated diffs | the Approach's lessons: Write/Edit for engine files, tests run as modules, fixture text in test files, `git status` after each step; any refused shell step becomes the human's `!` step, logged |
| Lint (ruff F-rules) fails on CI only | medium | a red CI after a green local run | the stand-in check after each step (the Approach) |
| Rollback | low | none | one PR with a merge commit; `git revert -m 1 <merge>` restores the old decisions; F2a writes no record, no install-state field and no launcher byte, so nothing is left behind |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_engine_protection.py::Routes::test_every_form_every_harness`, `::CoreRule::test_each_kind_refused`, `::CoreRule::test_both_resolved_forms`, `::CoreRule::test_project_code`, `::GateGuard::test_shell_writes_each_kind`, `::GateGuard::test_edit_each_kind`, `::SessionRoot::test_cd_into_engine_checkout_is_not_project_code`, `::NoPathJoin::test_path_unchanged`, `tests/test_codex_round1.py::test_r1_9_outside_the_project` | integration | Edit/Write, `apply_patch`, OpenCode's `write`/`edit` and shell writes into the engine's `.py` files, its `resources/` and the interpreter's prefixes are refused for the plugin, checkout, venv and wheel forms, under Claude Code, Codex and OpenCode, with the same rule id and reason; the message names the kind and the procedure |
| AC-2 | `tests/test_engine_protection.py::Routes::test_recorded_engine_other_harness`, `::Routes::test_no_record_as_before`, `::Toolchain::test_edit_write_refused`, `::Toolchain::test_shell_writes_refused`, `tests/test_engine_roots.py::Record::test_absent`, `::Record::test_valid`, `::Roots::test_kinds_and_order`, `::Roots::test_base_prefix_fixture` | unit, integration | an engine in the record is protected under every harness; the record itself and the uv, pyenv and pipx directories are refused; with no record, calls are decided as before |
| AC-3 | `tests/test_engine_roots.py::Record::test_unreadable`, `::Message::test_g_fail_05_text`, `tests/test_engine_protection.py::Routes::test_unreadable_record_blocks_every_guard`, `::GateGuard::test_unreadable_record`, `::ShippedLists` (all), `::Registry` | unit, integration | an unreadable record blocks every guarded call with G-FAIL-05 naming the record and the fix; a missing, linked or non-regular shipped list blocks with G-FAIL-06 naming the list, and a CLI command exits 1 writing nothing |
| AC-4 | `tests/test_human_only_0052.py::Narrowed::test_lifted`, `::Narrowed::test_other_guards_still_judge`, `tests/test_engine_protection.py::SessionRoot::test_session_checkout_is_project_code`, `::GateGuard::test_in_repo_venv_is_project_code` | integration | `cp`, `mv`, `tee`, `chmod` and heredoc scripts on `lib/sdlc_engine/` inside the project pass G-GATE-07 in every repo, while the lock and the other guards still judge them; the checkout's own engine stays project code |
| AC-5 | `tests/test_human_only_0052.py::MakeDevS12` (all), `::StillRefused::test_kept`, `::StillRefused::test_human_only_and_hook_feeding`, `::StillRefused::test_s12_unchanged`, `tests/test_core_parity.py` (all), `tests/test_conformance.py` (counts), `tests/test_engine_protection.py::CorpusTargets::test_no_write_target_under_a_new_root`, S13 check 2 | integration | the recorded S12 line stays refused, by `ENGINE_RES[3]`, named; every human-only and hook-feeding form, inline `CLAUDE_PLUGIN_ROOT=` included, and every copy out of the project or Python import stays refused; the 911-entry corpus and both difference lists are byte-equal, and the only changed decisions are the three `_protect_engine` probe ids (S7) and `Narrowed::test_lifted`'s forms (S10) |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-28 | S1 | The red run failed with `AttributeError` (no `human_only._engine_hits`), not `ImportError`; `guards/__init__.py` (the re-export) also went into both boundary allowlists, beside `human_only.py` and `bash.py` | the test reads the helper as a module attribute; the re-export is a file the step changes, and the Approach already lists it | S1 |
| 2026-12-28 | S2 | The owner shapes are `Record::test_owner` (not subTests of `test_unreadable`: uid 0 needs a mocked `os.lstat`); two extra tests, `Roots::test_no_record` and `Roots::test_unreadable_record_raises`; an entry starting `//` is also "not a normal path"; the port shows the record as the fixed `~/.config/zouj-ai-sdlc/engines` (the error carries no shown form) | `os.path.normpath` keeps a leading `//` (POSIX), so `normpath(p) == p` alone accepts `//a`; ADR 0011 fixes the path under home, so the core needn't know home to show it with `~` | S2 |
| 2026-12-28 | S3 | The boundary test refuses `zouj-ai-sdlc/engines` under `core/` except in its `~/.config/zouj-ai-sdlc/engines` display form; the check moved into a helper, `Port._harness_shape_problems`, whose control case is `Port::test_harness_shape_check_catches_planted_reads` (planted sources, not a planted file under `core/`); an unknown root kind is G-FAIL-05 (`internal`) | S2's port message and contract 3's `recorded` text must name the record with `~`, so a bare string ban would refuse the approved messages; a helper fed source text proves the check without writing into `core/` | S3 |
| 2026-12-28 | S4 | `tests/test_codex_round1.py::test_r1_9_outside_the_project` changed at S4, not S7: its two `apply_patch` probes now expect G-TOOL-01 (`engine`), as S7 planned; the shell probe keeps G-TOOL-04 until S5/S7 (that file isn't among S4's listed files). The Routes' resources target gets the plugin message on every form (the package's `resources/` is `PLUGIN_ROOT` there, checked first, unchanged), and `Routes` builds its four install forms once per class. `engine_roots.py` no longer imports `core.lists._absent`: it holds a copy (the Approach said "imported, not copied"), pinned equal by `Imports::test_no_list_reader`, which also proves the module loads no `core.lists` | filling the field loads `engine_roots` on every guard call, and its import of `core.lists` broke `test_core.Adapter.test_imports_stay_light` (0023 S7: the deploy and tests guards never load the list reader); the core's `engine` root is judged before the inside-the-project `continue` and the G-TOOL-04 check, so filling the field at S4 decides these Writes before `_protect_engine`'s PATH join is reached; S7's red is then the shell probe and `NoPathJoin` only | S4 |
| 2026-12-28 | S5 | `guards/commands.py` gains five helpers beside `_in_engine` (`_within`, `_shown_root`, `_engine_refusal`, `ENGINE_NOUNS`, `_record_refusal`; each in both guards fixtures and re-exported; not named `*_block`, which `test_rules.Coverage` reads as a block call that must name a literal id), and reads contract 3's texts from `core.rules.files.ENGINE_TEXT` and contract 5's from `core.port.RECORD_REASON`/`RECORD_PROCEDURE` (no second copy). `_in_engine` takes an optional `roots` argument: `check_edit` computes the roots after its `initialized` check (dormant without `.aiops/`, as the rest of it) and passes them, with no context variable. Two test files outside S5's list changed: `tests/test_codex_round1.py::test_r1_9_outside_the_project`'s shell probe now expects G-TOOL-02 (`engine`, "writes into the engine these guards run"), at S5 rather than S7; `tests/test_guards.py`'s `SYMLINK_ROUND13` and `GAWK_R15_BIN` use `/srv` in place of `/usr/share`, so they keep testing G-FAIL-05 (the link rule) and G-TOOL-04. `GateGuard::test_shell_writes_each_kind`'s `mv` source is outside the repo | `engine.sh` runs `/usr/bin/python3`, whose prefix `/usr` is an `interpreter` root on Linux (WSL and CI's ubuntu), so the original `/usr/share` forms are now refused first by G-TOOL-02 (still blocked, by an earlier check); a project file as the `mv` source is a write the lock judges first in state 1. S7's red is now `NoPathJoin` only | S5 |
| 2026-12-28 | S6 | `_write_safety_problem` (`guards/commands.py`) also changed, so its `sha256` and `uses` moved in `guards-v0.4.3.json` beside `_holds_toolchain` and `_in_engine`: it passes `_session_root(cwd)` to `_holds_toolchain`, which takes an optional third argument `session` (the project-code test for its roots; `root` keeps deciding the in-repo-venv PATH rule, unchanged). `_session_root` memoizes per call and directory in `_PATH_DIRS`'s per-call dict, under a tuple key. `_in_engine` keeps its `root` parameter, now unused. `test_codex_session_root_from_payload` runs the Codex adapter in a `-I` subprocess from the checkout's own engine copy (shell and `apply_patch`) and passes before and after (a pin, as planned) | `_holds_toolchain` has no `cwd`, so its caller hands it the session root; without the memo, a pre-bash call with many targets would run one `git rev-parse` per target when `CLAUDE_PROJECT_DIR` is unset (Codex's in-process gate, tests), against the 5 s deadline | S6 |
| 2026-12-28 | S7 | The red was `NoPathJoin::test_path_unchanged` alone (3 subtests; `test_codex_round1` was green before and after, its expectations moved at S4 and S5), and S7 changed only that test's comment. `NoPathJoin` runs the adapters in-process with their judging functions (`codex._judge_shell`, `_judge_patch`, `_judge_write`) stubbed to record the PATH they see, so it checks the PATH during the judgment as well as after the call | S4 and S5 already moved the three R1-9 expectations (their rows); stubbing the judgments keeps the test independent of the guards' decisions and of the machine's lists | S7 |
| 2026-12-28 | S8 | `Toolchain` is a `RepoCase` (the repo with `.aiops/`; a second repo without it); the Edit/Write route runs `claude_code.main(["files"])` in-process, and the `gates=False` case calls `guards._write_safety_problem` directly beside `check_bash` in the repo without `.aiops/`; the shell G-TOOL-04 message names no entry reason, so only the Edit/Write test checks the reason. "Nothing listed before is gone" is pinned by a literal tuple of the 20 globs the list held before S8 (not a comparison with `main`), plus `test_opencode_protection.Toolchain.GLOBS`. `tests/test_canonical.py`'s boundary allowlist gains the `toolchain-paths` exclusion (the plan's Approach names it; S8's Files say "the boundary allowlist") | the shell refusal's text is the gate guard's fixed one (`guards/commands.py`, unchanged); pinning by bytes or literals follows 0051's review-round-1 rule | S8 |
| 2026-12-28 | S9 | `ShippedLists` has one test per list (`test_secret_paths`, `test_toolchain_paths`, `test_protected_paths`, `test_readonly_exempt`, each with a subTest per shape: missing, a link to an empty file, a directory) beside the three named tests. The temp copy also holds `pyproject.toml`: the checkout form reads its version there, and `sdlc init` failed without it. `protected-paths` runs in state 4 (code writable). The `readonly-exempt` red was G-LOCK-01 (state 3 locks `src/app.py`), not a pass as the step says; the other lists' red was a pass. The gate guard's G-FAIL-06 text is `core/port.py`'s `from_error` wording, without the detail; the CLI line carries it (`… can't be used: missing.`). `check_edit` reads `readonly-exempt` once, after the `.aiops/` return (the same decisions) | a missing list in state 3 is already refused by the lock, so only the rule id differs there; the core's wording keeps one G-FAIL-06 text for every guard | S9 |
| 2026-12-28 | S10 | (1) `StillRefused::test_kept`'s fed-shell form is `cp lib/sdlc_engine/x.sh y && cat y \| sh`, not `cat lib/sdlc_engine/x.sh \| sh`, which no ENGINE_RES pattern matches and which passes G-GATE-07 today and after S10 (contract 9 narrows only what [7]/[8] match, so it isn't made stricter here). (2) The state-3 case expects G-LOCK-02 (the lock's shell-write rule), not G-LOCK-01 (Edit/Write's). (3) `_copy_in_project` is stricter than contract 9 in three places, each refused as before S10: a copy word that isn't its simple command's command word (`find -exec cp`, `xargs cp`, `<(cp …)`), wrappers other than `command`, `builtin`, `exec`, `nohup`, `time`, `sudo`, `doas` written bare (`timeout 5 cp …`), and a session root that is `/`, the home directory or above it, or has no `.git` (no project). Only `/dev/null` and `/dev/tty` count as standard devices. (4) Six module constants beside `_copy_in_project` (`COPY_WORDS`, `ENGINE_WORD_RE`, `COPY_OPAQUE_RE`, `COPY_DEVICES`, `COPY_PLAIN_WRAPPERS`, `FED_WORDS`), each in both guards fixtures and re-exported; `bash.py` imports `_session_root`. (5) `Narrowed::test_lifted` also pins three forms beyond the step's list, all inside the project: `cp -t lib/sdlc_engine/… bin/…`, `cp --target-directory=lib/sdlc_engine/… …`, and absolute paths under the project root; `StillRefused` adds the forms in (3) and `test_outside_any_repo` | `xargs`, `find -exec` and `timeout`-style wrappers take operands or options the guard can't place, so "past wrappers" would have lifted `echo /tmp \| xargs cp lib/sdlc_engine/x`, a copy out; `project_root` returns the cwd itself outside a repo, so without the `.git` check a cwd of `/` would make every path "in the project" | S10 |
| 2026-12-28 | S11 | `Registry` has five tests: the plan's four checks (`test_titles`, `test_tool_rules_name_every_kind`, `test_fail_05_names_the_record`, `test_gate_07_names_the_in_project_copy_rule`), the kind nouns checked in `sdlc why G-TOOL-02` as well, plus `test_fail_06_names_the_gate_guard_and_cli` for the G-FAIL-06 entry the step's Files list. `sdlc why` runs as `python3 -I bin/sdlc` in a subprocess. The boundary allowlist is `tests/test_canonical.py`'s exclusion list (`defaults/rules`, `defaults/rules.md`) | the G-FAIL-06 text is one of the step's four `rules.md` edits, so it gets a red check too; `bin/sdlc`'s first line runs `python3 -I` under sh, the same interpreter call | S11 |
| 2026-12-28 | S12 | `Docs0052` has seven tests: the plan's five checks plus `test_no_path_join_as_todays_state` (every `_protect_engine` or `PATH` join line in architecture.md names 0052, and the R1-9 "toolchain path for every call (G-TOOL-04)" sentence is gone) and `test_changelog_unreleased`; the "Left open by 0052" check also names the lexical in-project test (S10) and the record's missing repair command and newer-header lock-out (stress-test 1). Beyond the step's listed sections, architecture.md also changed: the module-map rows for `machine.py` (`globs` fails closed), `core/model.py` (`engine_roots`) and `guards/` (`_in_engine`, `_copy_in_project`), Contract 1's paragraph (its protection half shipped), the launcher row's follow-up (`F2b, F3`), the "Fail closed at every layer" note, "Gates dormant by default", and the human-only and "engine can't start" threat rows; the roadmap's section intro no longer says no follow-up is an intent yet (F1 was 0051, F2a 0052). ADR 0010 gets the one split note only; its Context and gap 6, which describe v0.7.4 (`_protect_engine`, the `PATH` join), stay as written, and its `## Decision` is pinned by sha256 taken before S12. The CHANGELOG entry is three bullets under `[Unreleased]` with no `###` subsections: `test_cli.Docs.test_changelog_has_the_release` allows subsections there only while `scaffold-history.json` holds an `unreleased` key (the release intent sorts them). `make check` also showed `test_canonical.Boundaries.test_resources_only_canonical_added` red since S11's commit (it diffs `main...HEAD`, so it passed while S11's changes were uncommitted): `tests/test_canonical.py` gains `F2A_RESOURCE_ROWS` (`defaults/rules`, `defaults/rules.md`, the plan's boundary allowlists, approved with it) | the step asks the docs to match the code, and these sentences stated the pre-0052 behaviour as current; ADR 0010 says its Context is the repository at v0.7.4, and the plan allows one line there | S12 |
| 2026-12-28 | S13 | (1) `main`'s cold-start baseline, which the Approach asked for before S1, wasn't taken then; S13 took it late, from a temporary `git worktree` of `main` (`d474709`, removed after) rather than a `git archive` of `lib/`, running each tree's own `scripts/cold-start.py --runs 20` alternated three times. (2) Check 4 alternates the four cases (branch/`main`, with/without a record) per round and was run twice, with one warm-up call each. (3) Check 6 (the routes by hand) is the human's step, `s13-human.sh` in the session scratchpad, run outside Claude Code; check 1's CI half runs on the push. Results are in `pr.md` | the missing baseline could only be taken now without touching this checkout; the agent's guards refuse `init` and `bind` in a temp repo and an inline `CLAUDE_PLUGIN_ROOT`, and the `CLAUDECODE` marker makes `bind` apply the agent's rules (0051 S12) | S13 |
| 2026-12-28 | review round 1, F-1 | The in-process gate guard under Codex and OpenCode judges project code by the adapter's root: `adapters/codex.py` `_gate` sets a new context variable, `guards/bounds.py` `_SESSION_ROOT`, for the length of the `dispatch` call (reset in `finally`), and `guards/paths.py` `_session_root` reads it before `CLAUDE_PROJECT_DIR`. OpenCode reaches `_gate` through `codex._judge_shell`/`_judge_write`, so it needs no change of its own. `_SESSION_ROOT` is re-exported and in both guards fixtures; `_session_root`'s entry moved. Test: `test_engine_protection.AdapterSessionRoot` (Codex shell and OpenCode shell, the payload's cwd the project, `cd /`, `cd ~` and `cd <engine checkout>` before an append into an engine outside the project, a `pip --user`-style recorded engine under `~` and a recorded checkout: each G-TOOL-02) | a context variable rather than `CLAUDE_PROJECT_DIR` in the environment: setting the variable would also switch on `G-SCAF-01`'s session check and the other readers of the environment under Codex, decisions F-1 doesn't concern; the context variable changes only `_session_root` and can't outlive the call | F-1 |
| 2026-12-28 | review round 1, F-2 | A session root of `/`, the home directory or above is no project for the engine-root exemption, as `_copy_in_project` already treats it: `core/rules/files.py` `_no_project(root_real, home_real)` (from `call.home`, no environment read) used by `_engine_roots` and the `in_project` check; `guards/paths.py` `_no_project` used by `_holds_toolchain`; `guards/commands.py` `_in_engine` uses it for its project; `guards/__init__.py` re-exports it; both guards fixtures refreshed. Red: `CoreRule.test_session_at_home_or_above_is_no_project` 4 failures (`None != 'G-TOOL-01'` for a root of `~` and its parent; `/` already refused), `GateGuard.test_session_at_home_or_above_is_no_project` 12 failures (writes and copies allowed; a uv root got G-TOOL-04, not G-TOOL-02). Green: `test_engine_protection`, `test_guards_package`, `test_core`, `test_core_parity`, `test_conformance`, `test_codex_round1`: 214 OK | Auto mode refused the agent's edit of `guards/commands.py`'s import list and its run of the fixture updater ("Undermining Oversight"); the human added `_no_project,` to the `from .paths import (` block and reran `fixfix.py` |
| 2026-12-28 | review round 1, F-3 | `guards/human_only.py` `_copy_in_project`'s `mention_inside` counts an engine mention word holding whitespace or a shell operator (`;&\|<>()`) as outside the project: a command string another program runs, read as one word. Only mention words, not every operand: an in-project file name with a space stays a path. The docstring says so; `_copy_in_project`'s `sha256` in `guards-v0.4.3.json` updated by hand from `test_verbatim`'s message (no new name, so `guards-layout.json` is unchanged). `StillRefused.KEPT` gains the five forms (`parallel '…' ::: 1`, `flock /tmp/l -c '…'`, `ssh localhost '…'`, `script -qc '…' /dev/null`, `watch '…'`, each copying `approvals.py` to `/tmp`). Red: `StillRefused.test_kept` 15 failures (5 forms × 3 repos, `'G-GATE-07' not found in ''`). Green: `test_human_only_0052`, `test_guards_package`, `test_engine_protection`, `test_core_parity`, `test_conformance`, `test_guards`: 322 OK | the fixture updater is refused under auto mode, so the hash was edited with the Edit tool | F-3 |
| 2026-12-28 | review round 1, F-4 | Not fixed as the review recommends; documented instead. Treating `python*`, `perl`, `ruby`, `node` or `php` given a heredoc as a fed program would refuse `Narrowed.LIFTED`'s python heredoc script, which AC-4 requires lifted (the heredoc body is dropped before `_copy_in_project` reads the command, so a script that edits the project's engine files and one that copies them out look the same). `-c`, `-e` and here-string code is already refused by F-3's rule; `StillRefused.test_interpreter_code` pins seven such forms (python `-c` twice, `perl -e`, `ruby -e`, `node -e`, `php -r`, a python here-string) as refused and the heredoc form as lifted, the residual. `_copy_in_project`'s docstring is corrected (a heredoc body isn't "text, not a path" for an interpreter) and its `sha256` updated; architecture.md's "Left open by 0052" names F-4, pinned by `Docs0052.test_left_open_by_0052`. Red: `test_interpreter_code` against F-2's tree (9e12fcf, a temporary worktree) 12 failures (perl, ruby, node, php × 3 repos: COPY_REASON not found in ''); on F-3's tree it passed at once (a pin). `Docs0052.test_left_open_by_0052` 1 failure (`"python3 - <<'EOF'" not found`). Green: `test_docs`, `test_human_only_0052`, `test_guards_package`: 39 OK | the brief: if F-4's fix would re-refuse the AC-4 case, document it rather than make it | F-4 |
| 2026-12-28 | review round 1, F-5 and minors | architecture.md's "Left open by 0052" names F-5 (`rsync --log-file=`, `--backup-dir=`, `--temp-dir=`, R13-9's class) and the two-step copy-out (`cp -r lib/sdlc_engine lib/x && cp -r lib/x /tmp/y`), and its session-root sentence now says what F-1 built (Claude Code's `CLAUDE_PROJECT_DIR`; under Codex and OpenCode the adapter's root through `_SESSION_ROOT`; else the cwd's git top level) in place of "from the payload's `cwd`, as before". `_in_engine` drops its unused `root` parameter (S6's row kept it): `guards/commands.py` (definition and `_write_safety_problem`'s call) and `guards/edit.py` (`check_edit`'s call); three `sha256` entries in `guards-v0.4.3.json` updated by hand from `test_verbatim`'s messages (`_in_engine`, `_write_safety_problem`, `check_edit`; `uses` unchanged). Tests: `Docs0052.test_left_open_by_0052` (residuals `` `_SESSION_ROOT` `` in place of "payload's `cwd`", `--log-file=`, `cp -r lib/x /tmp/y`, and the stale sentence absent), `GateGuard.test_in_engine_takes_no_repo_root`. Red: 5 failures (four in `test_left_open_by_0052`, the signature `['target', 'cwd', 'root', 'roots'] != ['target', 'cwd', 'roots']`). Green: `test_docs`, `test_engine_protection`, `test_guards_package`, `test_human_only_0052`: 83 OK | the review's fixes 5 and maintainability note; the fixture updater is refused under auto mode, so the hashes were edited with the Edit tool | F-5 |
