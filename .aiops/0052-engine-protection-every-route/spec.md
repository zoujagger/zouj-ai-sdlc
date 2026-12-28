---
id: 0052
title: Protect the engine the same way on every route (ADR 0010 F2a)
status: Approved
risk: high             # changes what the always-on guards protect under every harness (G-TOOL-01, G-GATE-07, fail-closed lists): infrastructure and security
intent: ./intent.md
created: 2026-12-28
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-28T12:57:37Z
approved-via: prompt
approved-sha256: 584ca292d38bc83fe4a088bb96e6c1615db5ce782f84d2f6e9afa7de5be7d0cb
---

# Spec: Protect the engine the same way on every route (ADR 0010 F2a)

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
The engine the human runs to approve, and the interpreter that runs it, get the same protection under every harness
and every install form. For developers whose agent runs under Claude Code, Codex CLI or OpenCode, with the engine
from the plugin, a source checkout, a virtualenv, a uv tool, pipx or an installed wheel: every guarded call carries
the engine's own directory (its `.py` files, not only `resources/`), the interpreter's prefixes (the base
interpreter's included) and every engine listed in the machine's user-level engines record as protected roots, so
the agent's Edit/Write and shell writes there are refused with the same decision on every route. The record and the
uv, pyenv and pipx install directories become toolchain paths; a missing record means no other engine is bound, an
unreadable one blocks. A missing shipped guard list blocks instead of reading as "nothing protected". For
maintainers of this repository: ordinary shell work on `lib/sdlc_engine/` (`cp`, `mv`, `chmod`, a heredoc script
editing a file there) is no longer refused as a human-only engine command, while the human-only commands, the
hook-feeding forms and the `make dev` refusal stay. This serves the intent's four desired outcomes and closes ADR
0010's gap 6 and the per-call half of security flags 1, 8 and 10 (F2a); the launcher resolution and the writer of
the engines record are F2b's.

## Requirements
- **R-1 Protected engine roots on the call** (outcome 1, 2). `ToolCall` (`core/model.py:45-53`) gains a field next
  to `plugin_root` (name and type in API contracts) holding the call's protected engine roots, each a real
  (resolved) absolute directory: the running engine's import directory (the whole `sdlc_engine` package, so an
  installed wheel's `.py` files are covered, not only `resources/`, `adapters/claude_code.py:32-36`); `sys.prefix`,
  `sys.exec_prefix`, `sys.base_prefix`, `sys.base_exec_prefix`; the directory of `realpath(sys.executable)`; and
  every engine directory in the engines record (R-5). The adapters fill it (`adapters/claude_code.py`, `codex.py`,
  `opencode.py`); no module under `core/` reads the environment, `sys` paths, a harness payload or the record
  itself (the existing test that checks `core/` keeps passing). Duplicates are folded; order doesn't change a
  decision.
- **R-2 G-TOOL-01 on every root, every route** (outcome 1, 2). G-TOOL-01 (`core/rules/files.py:66-83`) refuses an
  Edit/Write (Codex `apply_patch` operations, OpenCode `edit`/`write`/`patch` included, as they reach it through
  the adapters) whose path, in either resolved form (real and lexical, as today), is inside any R-1 root, under every
  harness and install form. The block message states the reason (which kind of root: the engine, its interpreter, an
  engine recorded on the machine) and the procedure (change it through its own repo or package manager, from the
  human's terminal); the exact rule id per kind and the wording are API contracts (open question 5). The plugin
  cache keeps its coverage until 1.0 (ADR 0010, security flag 10).
- **R-3 Shell writes judged against the same roots** (outcome 1, 2). The gate guard's shell-write checks, which
  today read `machine.PLUGIN_ROOT` (`guards/paths.py:69`, `guards/commands.py:859`), refuse a redirect, write,
  delete, move or extract target inside any R-1 root, in every repo (the always-on safety checks run without
  `.aiops/`, `gates=False`), with the same rule id and message kind as R-2. How the gate guard receives the roots is
  the architect's (open question 3).
- **R-4 The project's own code stays the project's** (outcome 1, constraint "this repository's own development").
  A root equal to the project root stays unprotected, as today (`core/rules/files.py:79`), so this repository's
  checkout engine (`make dev`, ADR 0010 gap 11) and edits under its `lib/sdlc_engine/` pass G-TOOL-01. Whether an
  interpreter or virtualenv inside the project root (an activated in-repo `.venv`, `guards/paths.py:69`) is
  protected or project code is open question 4; the rule chosen applies to R-2 and R-3 alike.
- **R-5 The engines record, read only** (outcome 2). Every guarded call reads the user-level engines record
  (proposed `~/.config/zouj-ai-sdlc/engines`; path and format are open question 1) at most once, in-process, with
  no extra process and no network. Absent (no file and no link at that path): no recorded engine, and the call
  proceeds. Present but unreadable (the definition is open question 1: a link, not a regular file, a bad line, a
  path that isn't absolute, over a size bound): the call blocks with `G-FAIL-05`, naming the record and the
  procedure (fix or remove it from the human's terminal; F2b's `sdlc repair` once it exists). Reads follow the
  bounded, no-follow, non-blocking style of `core/lists.py:278-290`. This intent writes and prunes nothing (F2b).
- **R-6 New toolchain paths** (outcome 2). `resources/defaults/toolchain-paths` gains the engines record and
  `*/.local/share/uv/*`, `*/.pyenv/versions/*`, `*/.local/share/pipx/*` (ADR 0010, Contract 1), each with its
  reason, so the agent's Edit/Write and shell writes there are refused in every repo (G-TOOL-04). Nothing listed
  today is removed. The plan names the step the human takes for any human-owned file this touches.
- **R-7 Codex and OpenCode's `PATH` join** (outcome 1). Under Codex and OpenCode the engine directory is covered by
  R-1 to R-3; whether `_protect_engine` (`adapters/codex.py:298-309`, `:553`, `:580`; `adapters/opencode.py:353`)
  is removed or kept beside the field is open question 2. Either way no write it refuses today becomes allowed.
- **R-8 Shipped lists fail closed** (outcome 3). `machine.globs` (`machine.py:100-109`) no longer skips a missing
  shipped list (`ASSETS / "defaults" / <name>`): reading one that is missing, a link or not a regular file blocks
  the call that needs it with `G-FAIL-06`, naming the list and the procedure (reinstall or repair the engine), as
  `core/lists.py:284` already does for the core's required lists. A missing project list
  (`.aiops/config/<name>`) still means no project entries. Which shipped lists this covers (every name, or only
  the protection lists) is open question 8; at least `protected-paths` and `toolchain-paths` are covered.
- **R-9 G-GATE-07 narrowed for ordinary source edits** (outcome 4). The "copying the engine" text checks
  (`guards/human_only.py:31-33`) no longer refuse, as a human-only engine command, a `cp`, `mv`, `install`,
  `rsync`, `chmod` or a heredoc script whose only engine mention is a file path under `lib/sdlc_engine/` it reads
  or edits (the 0051 S5, S7 and S8 commands, and review round 2's copy into a scratch tree, are the reference
  cases). Still refused, in every repo: the human-only subcommands in every spelling `ENGINE_RES` reads today
  (`human_only.py:22-30`), the hook-feeding forms (`ENGINE_SH_RE`, `ENGINE_EVENT_RE`, `_plugin_engine_sh`), and
  the forms open question 6 keeps (copying the engine out to run it elsewhere, `-m sdlc_engine`,
  `import sdlc_engine`, and whether the narrowing is limited to this repository's own source). The narrowing lifts
  only G-GATE-07: the read-only lock, G-TOOL-01/04 and every other guard still judge the same command. A refusal
  that stays keeps a message stating the reason and the procedure.
- **R-10 The `make dev` refusal stays** (outcome 4, the human's decision of 2026-12-28). The 0051 S12 command
  `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` stays refused until the architect confirms whether narrowing it
  would weaken the hook-feeding / human-only command protection (open question 7b). The spec records which
  `human_only.py` pattern refused each 0051 command, reproduced against the current patterns (open question 7a).
- **R-11 No weakening** (constraint). Fail closed at every layer; `-I`; the always-on safety guards and human-only
  text checks (G-GATE-06, G-ENV-02, G-GATE-07's hook-feeding check, G-GATE-08; ADR 0004); G-TOOL-04's toolchain,
  `~/bin` and user-writable `PATH` coverage. The 911-decision guard corpus replays unchanged, or each stricter
  decision is logged in the plan; no decision becomes laxer except R-9's narrowed forms, each listed.
- **R-12 Tests first** (CLAUDE.md rule 2). Failing tests before `lib/` changes, covering: each harness (Claude Code,
  Codex, OpenCode) by each install form the tests can build (a source checkout outside the project, a virtualenv,
  an installed wheel; the plugin tree; a uv-managed or pyenv base prefix simulated by a fixture) for an engine
  `.py` file, a `resources/` file and each interpreter prefix, through Edit/Write and a shell write; the record
  absent, listing another engine, and each unreadable shape; a missing shipped list; R-9's narrowed forms and every
  form R-9 and R-10 keep refused.
- **R-13 Docs.** `docs/architecture.md`: the threat model rows that name "the installed plugin" or `_protect_engine`,
  the distribution table's F2 protection row (F2a delivered, F2b pending), the "Left open by 0039" `python3`
  fallback note unchanged (F2b), and a "Left open by 0052" Known gaps entry for what stays open; the rule registry
  title of G-TOOL-01 (`resources/defaults/rules:78`, "editing the installed plugin") if its meaning widens. ADR 0010
  stays `Proposed` (it flips after F2 and F5).
- **R-14 No other change.** No launcher change, no writing or pruning of the engines record, no `python3`-on-`PATH`
  deprecation (all F2b); no version check (F3), CI pin (F4), `sdlc bind claude` (F5); no gate, state-machine or
  approval-route change; no release.
- Non-functional:
  - Performance: at most one small file read per call for the record, no extra process, no network; the Claude
    hook cold-start budget (< 25 ms, 0032) holds, measured with `scripts/cold-start.py` before and after.
  - Reliability: every new read is bounded and fails closed (R-5, R-8); a guard call never outlasts the existing
    deadlines and watchdog.
  - Portability: stdlib only, Python >= 3.9; Linux, macOS and WSL paths (the record's location under
    `$XDG_CONFIG_HOME` is part of open question 1).
  - Personal data: the record holds local paths, which can carry an account name; block messages show home as `~`
    as `short()` does today (`core/rules/files.py`), and the audit log keeps its closed forms (0048).
  - Accessibility: none affected (no user interface).

## Acceptance criteria
- **AC-1**: Given the engine running from the plugin, a source checkout outside the project, a virtualenv, a uv
  tool or an installed wheel, under Claude Code, Codex CLI or OpenCode, when the agent edits, writes or shell-writes
  a file in the engine's own code (a `.py` file, not only its `resources/`) or in the interpreter that runs it (its
  prefixes, the base interpreter's included), then the call is refused as the engine the human runs to approve,
  with the same decision on every route, and the message says why and what to do instead.
- **AC-2**: Given a user-level engines record listing an engine another harness is bound to, when the agent under a
  different harness writes into that engine, into the record itself, or into a uv, pyenv or pipx install directory,
  then the call is refused; and given no record at all, the agent's calls are decided exactly as before.
- **AC-3**: Given an engines record that can't be read, or a shipped guard list that is missing, when the agent makes
  a guarded call, then the call is blocked with a message naming the file and how to fix it, instead of running
  with nothing protected.
- **AC-4**: Given this repository in its execution state, when the agent copies, moves, `chmod`s or edits a file
  under `lib/sdlc_engine/` with an ordinary shell command or a heredoc script, then the command is no longer
  refused as a human-only engine command, and the checkout's own engine stays editable as project code.
- **AC-5**: Given any repository, when the agent runs a human-only engine command, feeds the engine's hooks, or runs
  the `make dev` form `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version`, then the command is still refused, and the
  recorded guard corpus decides as before except for the narrowed forms the plan lists.

## Data model
No database. F2a adds one stored file it only **reads**, the user-level engines record; F2b writes and prunes it.
Its format is drafted as [ADR 0011](../../docs/adr/0011-user-level-engines-record.md) (`Proposed`), so F2b and F3
inherit it. Open question 1 asks the human to confirm it.

| Item | Definition | Class |
|---|---|---|
| Path | `<home>/.config/zouj-ai-sdlc/engines`, `<home>` being the call's home (the `ToolCall.home` the adapters pass, `Path.home()` in the gate guard). `$XDG_CONFIG_HOME` isn't read (flag 5) [AC-2] [AC-3] | internal |
| Header | line 1 is exactly `zouj-ai-sdlc-engines 1`; any other first line, an unknown version included, makes the record unreadable [AC-3] | public |
| Entry line | an engine directory, meaning the directory that holds `sdlc_engine/` (its import directory). It is absolute and lexically normal (`os.path.normpath(p) == p`: no `.` or `..` component, no `//`, no trailing `/`), at most 4,095 bytes, with no control character (U+0000 to U+001F, U+007F). It may not be `/`, the home directory or a directory above it. It needn't exist. Blank lines and lines starting with `#` are skipped [AC-2] | personal (a path can hold the account name) |
| Bounds | at most 64 KiB and 256 entries; a regular file owned by the engine's user (or root), not group- or world-writable (`st_mode & 0o022 == 0`) [AC-3] | n/a |
| Absent | nothing at the path (`os.path.lexists` is false, so a dangling link isn't absent) and its nearest existing ancestor is a searchable directory, the same rule as `core/lists.py:256` `_absent`. Read as "no engine recorded"; the call proceeds and is decided as before [AC-2] | n/a |
| Unreadable | everything else that isn't a valid version-1 file: a link, not a regular file (FIFO, directory, device; checked again on the open descriptor, `O_NOFOLLOW \| O_NONBLOCK \| O_CLOEXEC`, as `core/lists.py:286-291` does), another owner, group- or world-writable, over a bound, not UTF-8, a bad header, a bad entry line, an `OSError` on open or read, or an ancestor that isn't a directory. Every guarded call blocks (`G-FAIL-05`, API contract 5) [AC-3] | n/a |

- Migration: none. F2a creates no file, and an absent record reads as today's behavior, so a revert leaves nothing
  behind. Reversible. [AC-2]
- The record is listed in `defaults/toolchain-paths` (API contract 6), so the agent's Edit/Write and shell writes
  there are refused in every repo. [AC-2]

**Queries.** One access pattern: a whole-file read, then a linear parse. No index applies (a single user-level file
with no tenant key; the 256-entry bound caps the parse). N+1 is avoided with one `lstat` per lookup and one read per
process while the file's `(st_dev, st_ino, st_size, st_mtime_ns)` stays the same. So a Codex or OpenCode call, which
runs several guards and the gate guard in one process, reads it once. Under Claude Code each hook process (the
guard script, then `engine.sh`) reads it once. [AC-2] [AC-3]

## API contracts
No network endpoint or event. F2a changes eight in-process contracts of the engine and one shipped list. Versioning:
none. The engine ships them with the next release intent, and no harness payload or launcher byte changes (F2b's).

**1. `ToolCall.engine_roots`** (`core/model.py:39-54`). It is a new slot after `scan_root`, keyword `engine_roots=()`,
so every existing construction (`cli_hooks.py:63-67`, `tests/test_audit.py:40`, the fixtures) stays valid. Value: a
tuple of `(kind, path)` pairs. `kind` is `"engine"`, `"interpreter"` or `"recorded"`. `path` is an absolute
directory as the adapter computed it, resolved again by the rule with `paths.real_path`, so a root that can't be
resolved is `G-FAIL-05`, as a target is today. It joins `__eq__`/`__hash__`/`__repr__` through `__slots__`.
`plugin_root` stays as it is: it still covers the plugin cache until 1.0 (ADR 0010 flag 10) and a checkout's
`hooks/` and `bin/`. No module under `core/` computes the roots. [AC-1] [AC-2]

**2. The roots reader, `sdlc_engine/engine_roots.py`** (new, stdlib `os`, `stat`, `sys` only; outside `core/`).
[AC-1] [AC-2] [AC-3]
- `roots(home) -> tuple[(kind, path), ...]`, in this order, duplicates folded with the first kind kept:
  1. `engine`: the running engine's import directory, `dirname(dirname(realpath(engine_roots.__file__)))`. That is
     `lib/` for a checkout, `site-packages` for a wheel, a virtualenv or a uv tool, and the `ZOUJ_SDLC_LIB` directory
     for a vendored copy. It covers the package's `.py` files, its `resources/`, and a `.pth` or shadowing module
     beside it, which is what `_protect_engine` covered (`adapters/codex.py:298-309`).
  2. `interpreter`: `sys.prefix`, `sys.exec_prefix`, `sys.base_prefix`, `sys.base_exec_prefix`, and
     `dirname(realpath(sys.executable))`, each `realpath`ed.
  3. `recorded`: each entry of the engines record (Data model), in file order.
- **Too wide.** A root that is `/`, the home directory or a directory above it would refuse every write outside the
  project. Such a root is narrowed, never dropped: an `engine` root becomes its `sdlc_engine/` package directory; an
  `interpreter` prefix becomes the paths `sysconfig.get_paths(vars={"base": p, "platbase": p, "installed_base": p,
  "installed_platbase": p})` names for it (`stdlib`, `platstdlib`, `purelib`, `platlib`, `scripts`, `include`;
  `sysconfig` is imported only on this branch); an executable directory becomes the executable file itself. A
  recorded entry that wide makes the record unreadable (F2b never writes one).
- `read_record(home) -> tuple[str, ...]`: the record's entries, `()` when absent; raises
  `core.errors.EngineRecordUnusable(path, reason)`, a new `GuardError` subclass, when unreadable. Memoized per process
  as the Queries above say.
- Callers: `adapters/claude_code.to_call` (`:133-187`, both `ToolCall(...)` constructions) with `env["HOME"]`. Codex
  and OpenCode reach it through `cc.to_call` (`adapters/codex.py:343`, `:353`), so one call site covers all three
  harnesses. The gate guard (contract 4) also calls it. `EngineRecordUnusable` from `to_call` is mapped by
  `claude_code.main` (`:331`) and `codex._core` (`:353`) through `port.from_error` (contract 5), not
  `port.internal`.

**3. G-TOOL-01 on every root** (`core/rules/files.py:66-103`). Both resolved forms of the target are judged as today.
For each form: first the `plugin_root` check, unchanged in condition and message (`:79-83`), then each
`engine_roots` pair in order, before the inside-the-project `continue` at `:84`. [AC-1] [AC-2]
- **Project code (R-4, open question 4).** A root equal to the project root, or inside it, is skipped (this checkout's
  `lib/`, a vendored engine, an in-repo `.venv`). Where a root is a strict ancestor of the project root (a prefix of
  `/usr` with the project in `/usr/src/app`), targets inside the project root aren't judged against that root. The
  project root is `call.project_root`, the session's (`CLAUDE_PROJECT_DIR`, else the cwd, `adapters/claude_code.py:137`).
- Messages, `<root>` being `short()` of the root with the home prefix shown as `~`:

| kind | Reason (after `'<path>' `) | Procedure |
|---|---|---|
| plugin (unchanged) | `is inside the installed plugin, which the human runs to approve.` | `change it through its own repo.` |
| engine | `is inside the engine these guards run (<root>), which the human runs to approve.` | `change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal (pip, uv tool, pipx).` |
| interpreter | `is inside the Python interpreter that runs the engine (<root>), which runs when the human approves.` | `ask the human to change it in their own terminal, with the tool that installed it (uv, pyenv, pipx, pip or the system's package manager).` |
| recorded | `is inside an engine recorded on this machine (<root>, listed in ~/.config/zouj-ai-sdlc/engines), which a harness runs to approve.` | `change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal; the record is the human's.` |

- Rule id: G-TOOL-01 for every kind (open question 5). The registry title (`resources/defaults/rules:78`) becomes
  `editing the engine, its interpreter, a recorded engine or the installed plugin`, and `rules.md`'s G-TOOL-01 entry
  (`:258-260`) says why each kind matters.

**4. The gate guard's shell and edit checks on the same roots** (open question 3). [AC-1] [AC-2]
- `guards/commands.py:857` `_in_plugin(target, cwd, root)` becomes `_in_engine(target, cwd, root) -> (kind, root) |
  None`. It checks `machine.PLUGIN_ROOT` first (kind `plugin`), then the call's `engine_roots.roots(home)`. Both use
  contract 3's project-code rule, with the project root taken as the **session's**: `CLAUDE_PROJECT_DIR` when set,
  else `project_root(cwd)`. Today's `_in_plugin` uses the cwd's repo (`:859`), so a `cd` into an engine's own checkout
  makes it project code (flag 1).
- Its callers keep their ids. `_write_safety_problem` (`:875`) answers G-TOOL-02 (shell writes, every repo), with the
  reason `` `<command, 80 chars>` writes into <the kind's noun: the installed plugin | the engine these guards run |
  the Python interpreter that runs the engine | an engine recorded on this machine> (<target>). `` and contract 3's
  procedure for that kind; the plugin's text stays as it is (`:878-880`). `check_edit` (`guards/edit.py:44`) answers
  G-TOOL-01 with contract 3's text. The G-TOOL-02 registry title (`rules:79`) becomes `a shell write into the engine,
  its interpreter, a recorded engine or the installed plugin`.
- `_holds_toolchain` (`guards/paths.py:62-73`) adds every non-project root to `inside`, so a copy, extraction,
  delete or move into a directory that holds one is refused as it is for the plugin today.
- The roots are computed once per gate-guard call: in `_check_bash_bounded` (`guards/bash.py:164`) and `check_edit`
  (`guards/edit.py:35`), held in a context variable as `_PATH_DIRS` is (`guards/bounds.py`), before any target is
  judged and in every repo (`gates=False` included).

**5. `G-FAIL-05`, the engines record unreadable.** One message for the adapters (through `port.from_error`, hook =
the guard's) and the gate guard (hook `zouj-ai-sdlc`) [AC-3]:
`BLOCKED [G-FAIL-05] by <hook>: the engines record '~/.config/zouj-ai-sdlc/engines' can't be read (<reason>), so the
guard can't tell which engines to protect and fails closed.`
`Procedure: tell the human; they fix or remove the record in their own terminal: a regular file they own, not group-
or world-writable, at most 64 KiB, the first line 'zouj-ai-sdlc-engines 1', then one absolute engine directory per
line. (details: `sdlc why G-FAIL-05`)`
`<reason>` is one of: `a symbolic link`, `not a regular file`, `owned by another user`, `group- or world-writable`,
`over 64 KiB`, `not UTF-8`, `no 'zouj-ai-sdlc-engines 1' header`, `line N: <what>` (`not an absolute path`, `not a
normal path`, `a control character`, `over 4,095 bytes`, `/ or the home directory or above it`), `over 256
entries`, `<strerror>`. A path in it is shown with `~` for home.

**6. `resources/defaults/toolchain-paths` gains, each with its reason** (ADR 0010 Contract 1; at most two `*`, as
`core/lists.py:313` requires) [AC-2]:
```
*/.config/zouj-ai-sdlc engines record directory (every call protects the engines it lists)
*/.config/zouj-ai-sdlc/* engines record (every call protects the engines it lists)
*/.local/share/uv/* uv tools and uv-managed Pythons (an engine and its interpreter)
*/.pyenv/versions/* pyenv Pythons (an engine's interpreter)
*/.local/share/pipx/* pipx virtualenvs (an engine and its interpreter)
```
Nothing is removed. The file isn't human-owned in this repo (it is engine source under `lib/`), so the plan needs no
human step for it. Matching is literal, as for the other toolchain entries.

**7. `machine.globs` fails closed on a missing shipped list** (`machine.py:100-109`, open question 8) [AC-3]
- For the package's list, `ASSETS / "defaults" / name`, a path that is missing, a link or not a regular file, or that
  raises `OSError` on read, raises `core.errors.ListUnusable(name, detail)` instead of being skipped. Parsing is
  unchanged (`partition(" ")`). The project list (`.aiops/config/<name>`) keeps today's rule: not a regular file, no
  entries.
- Covers every name `machine.globs` reads: `protected-paths`, `secret-paths`, `toolchain-paths` and
  `readonly-exempt` (the callers `cli.py:653`, `:655`, `guards/edit.py:82`, `guards/paths.py:126`, `:221`,
  `guards/git_ops.py:403`, `:482`, `:1261`, `:1354`, `:1480`, `guards/commands.py:889`, `:1120`, `:1269`).
- Surfaces as `G-FAIL-06` with `core/port.py:21-28`'s wording (`LIST_PROCEDURE`), hook `zouj-ai-sdlc`. The gate guard
  catches `ListUnusable` in `_check_bash_bounded` and `check_edit`. Without that, `cli_hooks._dispatch` would answer
  `G-FAIL-01` "crashed" (`cli_hooks.py:215-224`). CLI callers (`cli.agent_may_write`) end the command with exit 1 and
  `sdlc: <the ListUnusable message>. Procedure: reinstall or repair the engine.`, writing nothing.

**8. `_protect_engine` is removed** (`adapters/codex.py:298-309`; callers `:553`, `:580`, `adapters/opencode.py:353`;
open question 2). Contract 2's `engine` root covers the same directory, the import directory, with the same
project-code exemption (`:304-305`), on every harness. Codex and OpenCode then stop changing `os.environ["PATH"]`.
`tests/test_codex_round1.py:231-243` keeps all three probes refused; its expected id changes from G-TOOL-04 to
G-TOOL-01 (the two `apply_patch` probes) and G-TOOL-02 (the shell probe). No write it refuses today is allowed. [AC-1]

**9. G-GATE-07's narrowing, before and after** (`guards/human_only.py:23-34`, applied at `guards/bash.py:201`;
open questions 6, 7) [AC-4] [AC-5]
- **Before.** `ENGINE_RES[7]` (`:31`) refuses any line holding a `cp|install|rsync|ln|mv|scp` word, anywhere before
  a `bin/sdlc` or `sdlc_engine` word with no `;&|` or newline between. `ENGINE_RES[8]` (`:32`) does the same for
  `cat|tee` with a later `>`. `ENGINE_RES[9]` (`:33`) refuses `-m sdlc_engine`, `sdlc_engine.` and `import|from
  sdlc_engine` anywhere in the text, heredoc bodies, search strings and commit messages included. Each uses the
  generic message ("`sdlc approve|close|…` and the plugin's `hooks/engine.sh` are human-only", `:265-273`).
- **After.** `ENGINE_RES[0..6]`, `ENGINE_RES[9]`, `UNINSTALL_RE`, `_plugin_engine_sh` (`ENGINE_SH_RE`,
  `ENGINE_EVENT_RE`, `SHELL_RUN_RE`) and `_dynamic_engine_call` are unchanged in pattern, scope (every repo, ADR 0004)
  and message. A command that `[7]` or `[8]` matches, and that nothing else in G-GATE-07 matches, passes G-GATE-07
  only when all four of these hold:
  1. *Every engine mention is in the project.* Each word holding `bin/sdlc` or `sdlc_engine`, read by the tokenizer
     (`shell.segments(tokenize(cmd))`, as `_dynamic_engine_call` reads it, `:194`), is a path that, read lexically
     from the call's cwd, lies inside the session project root (`CLAUDE_PROJECT_DIR`, else the cwd's repo top). A
     word with `$`, a backquote, `*?[{`, a leading `~` or a `..` component counts as outside.
  2. *Every operand of each copy command is in the project.* For every simple command whose command word, past
     wrappers and assignments, is `cp`, `install`, `rsync`, `ln`, `mv`, `scp`, `cat` or `tee`, and whose words or
     redirects hold a mention, each source, destination, `-t`/`--target-directory` value and redirect target lies
     inside the project by the same reading. A `host:path` operand counts as outside.
  3. *The cwd is known.* The command has no `cd`, `pushd` or `popd` (`DIR_CMD_RE`) and no `CDPATH` or `env -C`
     (`DIR_ELSEWHERE_RE`, `guards/paths.py:56-57`).
  4. *No shell is fed.* `SHELL_FED_RE` doesn't match, and no shell, `source`, `.` or `eval` is given a heredoc, a
     here-string or `-c`. Text a shell runs later is read as today.
  If any fails, the command is refused as before.
- **Message for what stays refused** when `[7]`, `[8]` or `[9]` is the only G-GATE-07 match (the other forms keep
  `:265-273`): reason `the command copies the engine (sdlc_engine, bin/sdlc) to or from outside this project, or
  runs it through Python (-m sdlc_engine, import sdlc_engine, sdlc_engine.): a copy or an import can run its
  human-only commands under another name, so it is human-only.`; procedure `copy, move or edit engine files only
  inside this project (every path inside it, no cd), or use the Edit/Write tool; run the engine as `sdlc <command>`;
  the human runs anything else in their own terminal.`
- **What this lifts**, the reference cases, each pinned by a test: S5's `cp skills/setup/SKILL.md
  lib/sdlc_engine/resources/skills/setup/SKILL.md` and `cp -p bin/sdlc-worktree lib/sdlc_engine/resources/bin/`;
  `mv lib/sdlc_engine/a.py lib/sdlc_engine/b.py`; `tee lib/sdlc_engine/x < y > /dev/null` (the redirect target
  `/dev/null` is a standard device, read as in the project for this rule only); a heredoc whose only engine
  mentions are path words like `lib/sdlc_engine/...` beside a word such as `install` (S7's likely form, open question
  7a). `chmod` is listed for AC-4 but no pattern refuses it today: a test pins that it still passes.
- **What stays refused**, each pinned: S8's probe copy `cp -r lib/sdlc_engine/resources /tmp/probe/` and review
  round 2's scratch copy (operands outside the project); `python3 -m sdlc_engine.cli …`; any text with `import
  sdlc_engine`, `from sdlc_engine` or `sdlc_engine.`, the S7/S8 heredocs that hold them included; every human-only
  subcommand and hook-feeding form, with or without an inline `CLAUDE_PLUGIN_ROOT=` (`CLAUDE_PLUGIN_ROOT=$PWD
  bin/sdlc hook pre-bash` matches `[0]`).
- The read-only lock, G-TOOL-01/02/04, the `.aiops/` and protected-path checks and every other guard still judge a
  narrowed command (R-9).

## Security & data-leak flags
Data flows: the record is read from the user's home on every guarded call; the roots go into a `ToolCall` and into
block messages; nothing is sent anywhere. The audit log (0048) keeps its closed forms: it records the rule id and
the target, never `engine_roots` or the record's entries. `sdlc why` texts hold no path. There is no tenant and no
other user's data. The record's paths are internal, and personal where they hold an account name (`/home/<name>/…`),
so messages show home as `~` (contract 5). IDOR doesn't apply. The flags concern which writes the guards see and
which they let through. `risk: high`.

- ⚠️ **1. A `cd` into an engine's own checkout made it project code.** The gate guard takes the project root from
  the Bash cwd, which persists across calls (`guards/bash.py:196`, `guards/commands.py:859`), so after `cd
  ~/src/zouj-ai-sdlc` the checkout the human approves with would be "the project". → Contract 4 keys the exemption on
  the session root (`CLAUDE_PROJECT_DIR`), as Edit/Write already do (`adapters/claude_code.py:137`), for the plugin
  root too: stricter, not laxer. Residual: Codex and OpenCode sessions take the root from the payload's `cwd`, as
  today. (architect: decided here; the human confirms at the gate)
- ⚠️ **2. Interpreter prefixes that are too wide.** `sys.prefix` is `/usr` for the system Python, so `/usr/**` becomes
  G-TOOL-01/02. That is stricter, and those paths are root-owned. A prefix of `/` or `$HOME` (a `--prefix=$HOME`
  build) would refuse every write outside the project. → Contract 2 narrows such a root to its `sysconfig` paths,
  never dropping it. Residual: files under that home prefix outside those paths aren't protected as the interpreter's.
  (maintainers)
- ⚠️ **3. An in-repo interpreter or virtualenv** (open question 4). An activated `.venv` inside the project is skipped
  as project code, as today (`guards/paths.py:69`, `adapters/codex.py:304`). → The agent can change that venv's
  files. If the human approves with an engine installed there, the agent changed what runs at the approval. ADR 0010
  has F2b refuse to bind an engine in a project root, but a human typing `.venv/bin/sdlc approve` stays exposed.
  Recommended: accept, and name it in "Left open by 0052". (the human)
- ⚠️ **4. The record's trust.** It is a toolchain path, so the agent's parsed writes are refused, but an interpreter
  write (`python -c`) can still empty or rewrite it, the class ADR 0010 flag 1 names. → An emptied record removes only
  the cross-harness protection: each call still protects its own engine and interpreter. A record naming `/` or home
  is refused rather than obeyed, and the owner and mode checks stop another local user from steering it. Residual:
  the parent directories aren't checked for links (as 0051's marker note). (the human)
- ⚠️ **5. `$XDG_CONFIG_HOME` is ignored.** A user whose config lives elsewhere still gets the record at
  `~/.config/…`. → One fixed path, so a hook and the human's terminal can't disagree (ADR 0011). (the human, with ADR
  0011)
- ⚠️ **6. Availability: fail closed now blocks more.** An unreadable record blocks every guarded call, Reads
  included, in every repo. A missing shipped list now blocks every Bash and gated Edit call where it used to read as
  empty (`secret-paths` is read by the always-on checks). → Each block names the file and the procedure (contracts 5
  and 7). This is the intent's decision, and stricter. (the human: accepted with the intent)
- ⚠️ **7. G-GATE-07's narrowing** (open question 6). Lifted: copy, move and `cat`/`tee` commands whose every engine
  mention and every operand is inside the session project, with a known cwd and no shell fed. → Each lifted form is
  something the agent can already do there with the Write tool, and the lock, G-TOOL-01/02/04 and the `.aiops/` checks
  still judge it. Kept: copies to or from outside the project, every Python import or `-m` form, every human-only
  subcommand and every hook-feeding form. Residual: an in-project copy of `bin/sdlc` under another name, run as
  `bin/x approve`, isn't matched by `ENGINE_RES[0]`. Under Claude Code and OpenCode the CLI still refuses it on the
  markers (`cli.py:55-57`). Under Codex, with no marker, it is the same route a Write-created script already has
  (the "No approval marker under Codex" gap). The narrowing applies in every repo, not only an engine checkout: a
  checkout test would protect nothing, because the lifted forms are Write-equivalent anywhere. (the human)
- ⚠️ **8. `ENGINE_RES[9]` is kept whole, false positives included.** It refuses an `import sdlc_engine` in a heredoc,
  a `grep` pattern or a commit message. This spec's own research was refused on a `grep` for those words. It has to
  stay: `approvals.approve()` doesn't check the agent markers, only the CLI does (`approvals.py:133`, `cli.py:55`),
  so `python3 - <<EOF` importing it would make an approval commit with no text check left, under `solo`. → The
  message now says why and points to the Edit/Write tool. Residual: a script file written with Write and run is the
  known `python -c` class. (maintainers)
- ⚠️ **9. Removing Codex's `PATH` join.** It made the engine directory a G-TOOL-04 `PATH` entry. → Contract 2's
  `engine` root covers the same directory as G-TOOL-01/02 on every harness, checked even inside the repo. Each R1-9
  probe stays refused (contract 8). (architect)

## Architecture
```mermaid
flowchart LR
    H["harness call<br/>Claude Code · Codex · OpenCode"] --> A["claude_code.to_call"]
    H --> G["gate guard<br/>pre-bash · pre-edit"]
    A --> R["engine_roots.roots(home)<br/>import dir · sys prefixes · record"]
    G --> R
    REC[("~/.config/zouj-ai-sdlc/engines")] -->|"absent: none · unreadable: G-FAIL-05"| R
    R --> TC["ToolCall.engine_roots"] --> F["core/rules/files.py<br/>G-TOOL-01"]
    R --> S["_in_engine · _holds_toolchain<br/>G-TOOL-01 · G-TOOL-02"]
```
- **Components.** A new `sdlc_engine/engine_roots.py` (contract 2) is the only place that reads `sys`, the engine's
  location and the record. Two consumers call it. The adapters' one `to_call` (Codex and OpenCode already build
  Claude-shaped payloads through it, `adapters/codex.py:343`, `:353`) puts the roots on the `ToolCall` for the core
  (contract 3). The gate guard, which takes a payload and not a `ToolCall` (`guards/bash.py:164`) and runs in another
  process under Claude Code (`engine.sh`), calls it for its own shell and edit checks (contract 4). `core/` stays
  harness-neutral: it reads only the field.
- **Reuse.** The record reader copies `core/lists.py`'s read discipline (`:256-318`: absent versus unreadable, the
  descriptor check, bounds). The project-code exemption extends `core/rules/files.py:79` and `adapters/codex.py:304`.
  The gate guard's per-call cache follows `_PATH_DIRS`. The G-GATE-07 narrowing reuses the tokenizer and
  `DIR_CMD_RE`/`DIR_ELSEWHERE_RE`, so it adds no new shell parser.
- **Alternatives considered.**
  1. *Keep and widen the `PATH` join* (prefixes and recorded engines pushed onto `PATH` for G-TOOL-04). Why not:
     G-TOOL-04 is skipped for targets inside the repo (`core/rules/files.py:84`) and counts only directories
     `os.access(W_OK)` finds; it mutates the process environment; and ADR 0010 decided a `ToolCall` field.
  2. *The core reads the record and `sys` itself.* Why not: it breaks the boundary test that no module under `core/`
     reads the environment or a harness context (`docs/architecture.md`, "One source of truth").
  3. *The adapter hands the roots to the gate guard in an environment variable.* Why not: under Claude Code the gate
     guard is a separate process started by the harness, so the adapter can't set its environment. Contract 1 also
     says not to trust environment-borne engine locations (an inline variable, a settings `env` block).
  4. *A new rule id (`G-TOOL-06`) for interpreter and recorded roots.* Why not: ADR 0010 names G-TOOL-01, the
     registry and docs would gain an id for the same act, and the kind already reads in the message.
  5. *Drop `ENGINE_RES[7]`/`[8]` entirely* instead of narrowing them. Why not: a copy out of the project under
     another name evades `ENGINE_RES[0]`'s `sdlc` word. Copies out stay the deterrent they are (git, `tar` and
     interpreters copying out are the existing residual).
- **ADRs.** Drafted: [ADR 0011](../../docs/adr/0011-user-level-engines-record.md), the engines record (`Proposed`;
  F2b and F3 build on it). No amendment to ADR 0004: the narrowed check still runs in every repo. ADR 0010 stays
  `Proposed` (R-13).

## Rollout & rollback
- **Flag:** none. The guards ship whole with the next release intent, like 0051. An absent record behaves as today,
  so nothing changes for a user until F2b writes one, apart from the new roots and lists.
- **Order (the plan's steps, each test-first):** `engine_roots.py` and `EngineRecordUnusable`; the `ToolCall` field
  and G-TOOL-01 (contracts 1-3); the gate guard (contract 4); `_protect_engine` removed (contract 8);
  `toolchain-paths` (contract 6); `machine.globs` (contract 7); G-GATE-07 (contract 9); registry, `rules.md` and
  `docs/architecture.md` (R-13). No data migration.
- **Rollback:** `git revert -m 1 <merge commit>` of the 0052 PR, which leaves no file to clean up: F2a writes no
  record.
- **Metrics to watch:** `scripts/cold-start.py --runs 20` for `adapters.claude_code` stays under 25 ms and within
  1 ms of `main`. The 911-decision corpus replays unchanged (`tests/test_core_parity.py`). The conformance counts
  (Codex 758 / 726 / 32 / 153, OpenCode 894 / 861 / 33 / 17, `tests/test_conformance.py`) move only by listed
  differences. `make check` stays green on CI. After release, watch the audit log for G-FAIL-05 and G-FAIL-06 counts
  (a broken record or install) and for G-TOOL-01/02 with the new kinds.

## Open questions
<!-- Carried over from the approved intent (1 to 8). Decided items are ticked; 7 is split in two: 7a is the spec's
     reproduction, 7b waits on the architect, as the human decided on 2026-12-28. 9 and 10 were raised by the
     architect. -->
- [ ] 1. Does the engines record's format, path and "unreadable" definition (a link, not a regular file, bad lines,
  a path that isn't absolute, a size bound; `~/.config` or `$XDG_CONFIG_HOME`) get fixed in this spec, given F2b
  writes it? (the architect, with the human) (R-5) **Recommended: yes, as the Data model and ADR 0011 state it**
  (fixed `~/.config/zouj-ai-sdlc/engines`, header `zouj-ai-sdlc-engines 1`, one import directory per line, 64 KiB /
  256 entries, owner and mode checked). F2a needs "unreadable" defined to block on it, and a versioned header lets an
  old reader fail closed on F2b's later formats.
- [x] 2. Does the new field replace `_protect_engine`'s `PATH` join under Codex and OpenCode, or keep it beside the
  field? (the architect) (R-7) **Replace it** (contract 8). The `engine` root is the same import directory
  `_protect_engine` adds (`adapters/codex.py:302`), with the same project-code exemption (`:304-305`). As a G-TOOL-01/02
  root it is checked even for targets inside the repo, where G-TOOL-04 isn't (`core/rules/files.py:84`), and for
  directories `os.access` reports read-only. No refused write becomes allowed; `tests/test_codex_round1.py:231-243`'s
  three probes stay refused, with G-TOOL-01/02 in place of G-TOOL-04.
- [x] 3. The gate guard judges shell writes against `machine.PLUGIN_ROOT` (`guards/paths.py:69`,
  `guards/commands.py:859`), not the `ToolCall`: how do its shell-write checks get the same protected roots?
  (the architect) (R-3) **Through the same reader** (contract 4). `guards/` calls `engine_roots.roots(home)` once per
  call, since it gets a payload, not a `ToolCall` (`guards/bash.py:164`), and runs as its own process under Claude
  Code. `_in_plugin` becomes `_in_engine` for `_write_safety_problem` (`commands.py:875`) and `check_edit`
  (`edit.py:44`), and `_holds_toolchain` (`paths.py:69`) adds the roots.
- [ ] 4. An interpreter or virtualenv inside the project root (an activated in-repo `.venv`; `guards/paths.py:69`
  says it "isn't the human's toolchain"): protected, or project code as the checkout is? (the architect, with the
  human) (R-4) **Recommended: project code**, one rule for every root (contract 3), as `guards/paths.py:69` and
  `adapters/codex.py:304` decide today. ADR 0010 has F2b refuse to bind an engine there, and the residual (the human
  approving with an in-repo venv's `sdlc`) is flag 3.
- [x] 5. Which rule id and message cover the interpreter's prefixes and a recorded engine: G-TOOL-01 with a new
  message, or G-TOOL-04? And does G-TOOL-01's registry title ("editing the installed plugin") change? (the
  architect) (R-2, R-13) **G-TOOL-01 for Edit/Write and G-TOOL-02, its existing shell twin, for shell writes**, the
  kind named in the message (contracts 3 and 4). G-TOOL-04 is skipped inside the repo (`core/rules/files.py:84`),
  and ADR 0010 names G-TOOL-01. Both registry titles change (`resources/defaults/rules:78-79`). See 10 for R-3's
  wording.
- [ ] 6. Which G-GATE-07 forms stay refused after the narrowing (copying the engine *out* to run it elsewhere,
  `-m sdlc_engine`, `import sdlc_engine`), and is the narrowing limited to this repository's own source? (the
  architect, with the human) (R-9) **Recommended: contract 9.** Lift `ENGINE_RES[7]`/`[8]` only where every engine
  mention and every operand is inside the session project, with a known cwd and no shell fed. Keep copies to or
  from outside the project, every `-m`/`import`/`sdlc_engine.` form (`ENGINE_RES[9]`, flag 8), and every human-only
  and hook-feeding form. Apply it in every repo, with no "engine checkout" condition, because the lifted forms are
  Write-equivalent (flag 7). This keeps **review round 2's scratch copy and S8's probe copy refused**, which R-9
  lists as narrowed. They copy the engine out of the project, which the intent keeps refused. The human decides
  whether R-9's reference list drops them.
- [x] 7. Which `guards/human_only.py` pattern refused each of the 0051 commands, and is
  `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` a false positive to narrow or a refusal to keep?
  **Decided (the human, 2026-12-28): narrow G-GATE-07 for the ordinary source edits under `lib/sdlc_engine/`
  (`cp`, `chmod`, heredoc scripts editing a file there); keep the S12 `make dev` refusal
  (`CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version`) blocked until the architect confirms whether narrowing it
  would weaken the hook-feeding / human-only command protection** (R-9, R-10). What remains is split out below.
- [x] 7a. Which `human_only.py` pattern matched each 0051 command (S5 `cp` into `resources/`, S7 and S8 heredoc
  edits, S8's scratch copy, S12, review round 2's scratch copy)? To be reproduced against the current patterns
  and recorded here before approval. (the architect) **Reproduced by evaluating verbatim copies of the patterns
  (`guards/human_only.py:21-42`, `guards/commands.py:172-183`) on each text with plain `re`, without importing the
  engine.** The 0051 records don't keep the exact S7, S8 and round-2 texts, so those rows use their recorded
  shape:

| 0051 command | Matched by | Note |
|---|---|---|
| S5 `cp <src> lib/sdlc_engine/resources/…` (four copies) | `ENGINE_RES[7]`, `:31` | a copy word and `sdlc_engine` on one line; `cp -p bin/sdlc-worktree …` also matches through `\bbin/sdlc\b` (`-` is a word boundary) |
| S7 `python3 - <<'EOF'` editing `scripts/plugin-tree.py` | `ENGINE_RES[9]`, `:33`, when the body holds `sdlc_engine.`, `import sdlc_engine` or `from sdlc_engine`; otherwise `ENGINE_RES[7]`, `:31`, when a body line holds `cp`/`install`/`mv`/`ln`/`rsync`/`scp` as a word (an `install-state` string counts) before a `sdlc_engine` path | a body naming only `lib/sdlc_engine/…` paths, with no such word, matches nothing |
| S8 heredoc editing test files | `ENGINE_RES[9]`, `:33` | the tests' `from sdlc_engine import …` lines, in strings too |
| S8 probe `cp -r lib/sdlc_engine/resources <scratch>` | `ENGINE_RES[7]`, `:31` | stays refused after contract 9 (operand outside) |
| S12 `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` | **none** | see 7b |
| Review round 2, the pre-fix engine copied to a scratch tree | `ENGINE_RES[7]`, `:31`, for a `cp`/`rsync` form | a `git show main:lib/sdlc_engine/… > <scratch>` form matches nothing |
| `chmod … lib/sdlc_engine/…` (expected, never run) | **none** | no pattern names `chmod` |

- [x] 7b. Would narrowing the S12 `make dev` refusal (`CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version`) weaken
  the hook-feeding / human-only command protection? Until answered, it stays refused (R-10). (the architect)
  **Confirmed: no, and there is nothing in G-GATE-07 to narrow.** By reading, no G-GATE-07 pattern matches that text:
  - `ENGINE_RES[0..3]` need a human-only or dynamic subcommand after `sdlc`, and `--version` is neither.
  - `[7..9]` need a copy word or an import form.
  - `ENGINE_SH_RE` matches the word `CLAUDE_PLUGIN_ROOT=$PWD` as a path with a `$`, but its name reads as
    `CLAUDE_PLUGIN_ROOT=*`, which can't expand to `engine.sh` (`:169-178`).
  - `ENGINE_EVENT_RE` needs an event word, `SHELL_RUN_RE` needs a shell, and `_dynamic_engine_call` stops without a
    human-only word (`:188`).

  **Correction (the orchestrating session's record, 2026-12-28):** the refused text was recorded. It was one command
  line: `cd <repo>; echo "== 3"; git diff --stat main -- hooks bin skills agents templates .claude-plugin; git diff
  --stat main -- tests/fixtures/guard-corpus.json; echo "(empty above = ok)"; echo "== 5"; bin/sdlc --version;
  CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version; echo "== validate"; make validate 2>&1 | tail -1`, refused as G-GATE-07,
  and the same line without the `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` segment passed. So that segment, in that
  line, triggered a check the reading above doesn't explain (a later segment read with the prefix's variable, `make
  validate` under a changed plugin root, or the hook-feeding check's cwd tracking are candidates). The plan's first red
  test reproduces this exact line and names the check; until then R-10 stands and the form stays refused. The
  reading's conclusion that the exact single form weakens nothing is therefore unproven.
  Superseded reading: the 0051 refusal came from a text that wasn't recorded, such as the same prefix on `bin/sdlc hook …`
  (`ENGINE_RES[0]`) or on a hook script (`UNREADABLE_PATH_RE` counts a `CLAUDE_PLUGIN_ROOT` path as the plugin's,
  `guards/paths.py:59`). Allowing the exact form weakens nothing. The prefix changes only that one `sdlc` process's
  `PLUGIN_ROOT` (`machine.py:28`), never the session hooks' environment. Every human-only subcommand and hook-feeding
  form is matched whatever the prefix, and `--version` is not human-only. **This spec doesn't change its decision**:
  contract 9 doesn't touch it, and making it refused would need a new, stricter pattern that no AC needs. The plan's
  first red test pins its decision through `check_bash` before any change, which also checks this reading. See 9.
- [x] 8. Which shipped lists does the fail-closed `machine.globs` cover (all, or only the protection lists), and
  what does a missing project list mean (R-8 assumes still none)? (the architect) (R-8) **Every list it reads**:
  `protected-paths`, `secret-paths`, `toolchain-paths`, `readonly-exempt` (contract 7). A missing shipped file means a
  broken install whichever list it is. `readonly-exempt` missing would only lock more, but one rule is simpler. **A
  missing project list still means no entries** (`machine.py:104`).
- [ ] 9. AC-5 and R-10 say the `make dev` form `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` is "still
  refused", but by 7b's reading G-GATE-07 doesn't refuse it today. (the human) **Recommended:** reword the clause to
  "is decided as today (G-GATE-07 doesn't refuse it; `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc hook …` and the
  hook-feeding forms with that prefix stay refused)", pinned by tests. The alternative, a new refusal of an inline
  `CLAUDE_PLUGIN_ROOT=`, would be unrequested stricter scope (ADR 0010 gives F2b an inline `ZOUJ_SDLC_LIB=` refusal,
  not this). **Superseded by 7b's correction:** the recorded S12 line *was* refused, by a check not yet named, so the
  recommendation is now to keep R-10 and AC-5 as written (the form stays refused, the human's decision) and let the
  plan's first red test reproduce the exact line and name the check; any narrowing of it is a later decision.
- [ ] 10. R-3 says shell writes get "the same rule id" as R-2's Edit/Write (G-TOOL-01), but the gate guard's shell
  twin is G-TOOL-02 (`guards/commands.py:875-881`, `rules:79`). (the human) **Recommended:** read R-3 as "the same
  rule pair". Shell writes keep G-TOOL-02 for every root kind (contract 4), so no existing G-TOOL-02 block changes
  id.
