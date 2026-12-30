---
id: 0053
title: Run every launcher on the engine the human bound (ADR 0010 F2b)
status: Approved
risk: high             # changes which engine runs the guards under Codex and OpenCode, writes a user-level file outside the repo, adds guard refusals (the human, 2026-12-29)
intent: ./intent.md
created: 2026-12-29
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-29T14:57:14Z
approved-via: prompt
approved-sha256: 031461d46df62b2db5922a1452c34fd3e2d694510dbd64a13c30171b18064496
---

# Spec: Run every launcher on the engine the human bound (ADR 0010 F2b)

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
For developers who bind Codex CLI or OpenCode, the launcher `sdlc bind` or `sdlc repair` writes records the engine
the human ran it with (the absolute interpreter, the absolute directory holding `sdlc_engine/`, and the engine's
version), and every hook runs exactly that engine with `-I`, whatever is first on `PATH`, in the working tree or in an
inline variable; a uv tool, a virtualenv, pipx and the system package all count. `bind` and `repair` refuse an engine
inside a project root or a world-writable directory, and a launcher whose engine resolves inside the project root
blocks its calls, `make dev` in this repository excepted, both under one dedicated `G-FAIL-*` rule. The human's
`bind`, `repair`, `upgrade` and `unbind` keep the machine's engines record (ADR 0011) current: they add the engine
they run from and drop only entries whose directory is gone, and `sdlc repair` run by the human backs up an
unreadable record and writes a readable one. The agent can't change which engine judges it: an inline
`ZOUJ_SDLC_LIB` (and the `make dev` variable) is refused in every repo, its `bind`/`repair` under Claude Code's or
OpenCode's markers writes nothing and prints the human's command, and under Codex, which sets no marker, only an
engine under a static toolchain path or already recorded can be bound, and the recorded engine is named in
`.codex/hooks.json` so a re-point triggers Codex's `/hooks` review. Every route that still falls back to the first
`python3` on `PATH`, the Claude Code plugin's hooks and already-written launchers included, keeps working and warns
once per session with the fix. This serves the intent's five desired outcomes (ADR 0010 F2b: Contract 1's launcher
half, Contract 2's integration version, gap 1, security flags 1, 2 and 9), with the 0052 follow-up that isolates
`HOME` in the test suite.

## Requirements
- **R-1 Recorded engine in the Codex launcher** (outcome 1) [AC-1]. `codex-hook.sh` as written by `bind codex`,
  `repair` or `upgrade` holds three fixed constants near its top: the absolute interpreter (`sys.executable` of the
  engine running the command, not resolved further, so a virtualenv's `bin/python` stays the virtualenv's), the
  absolute real directory holding `sdlc_engine/` (the running module's real import directory), and the engine's
  version (`pyproject.toml`'s, as the package reports it). It runs that interpreter with `-I` and that directory on
  `sys.path`, and passes the version to the adapter (Contract 2, *Integration version*); the adapter accepts it and
  decides nothing from it (F3 checks it). Quoting of the constants is safe for any path the location rules (R-4)
  accept; a path the launcher can't hold safely is refused at `bind`.
- **R-2 Recorded engine in the OpenCode plugin and launcher** (outcome 1) [AC-1]. `.opencode/plugins/sdlc-zouj.ts`
  and `.opencode/sdlc-hook.sh` carry the same three constants as fixed values at the top of the generated file
  (the human's direction 9), with no lookup at run time. The plugin's values and the launcher's are written by the
  same command and must agree; a disagreement refuses the tool call (`G-FAIL-04`) and warns on `idle`. Whether the
  plugin spawns the interpreter directly or keeps spawning the launcher is the architect's, within R-17's budget.
- **R-3 Resolution order and its failure** (outcome 1) [AC-1]. Contract 1's order, first hit wins: (1) the recorded
  interpreter and engine directory; (2) `$ZOUJ_SDLC_LIB`, only for a launcher that records none, which no launcher
  F2b writes is, so in practice only launchers written before F2 (unchanged, R-16); (3) the package installed for
  `/usr/bin/python3`, likewise only for pre-F2 launchers. A launcher F2b writes never reads `$ZOUJ_SDLC_LIB`,
  `PYTHONPATH`, the current directory, the user site, the working tree's `lib/` or the first `python3` on `PATH`. If
  its recorded interpreter or engine directory is missing, not executable or fails to start, a guard call blocks with
  `G-FAIL-04` and the prompt, stop and idle hooks only warn (Contract 1, *Failure*), each message naming
  `sdlc repair` from the human's terminal as the fix; there is no fallback.
- **R-4 Refused engine locations at `bind`, `repair` and `upgrade`** (outcome 2) [AC-2]. Before writing anything,
  the command refuses, with exit 1 and nothing written (launcher, ledger, record), an engine whose real engine
  directory or interpreter is inside a project root (the repository being bound, or any directory that is a git
  work tree top above the engine), or inside a world-writable directory: `/tmp`, `/var/tmp`, or any directory on its
  real path (the engine directory and its ancestors, the interpreter's directory and its ancestors) writable by group
  or others without the sticky bit's protection being enough to stop a replacement. The exact ancestor test is in
  API contracts. The refusal names one dedicated `G-FAIL-*` rule (a new id, registered in `defaults/rules` and
  `rules.md`, with `sdlc why`), states the exact reason (which path, and "inside the project root <root>" or
  "world-writable: <dir>") and the fix (install the engine with `uv tool install`, `pipx` or a virtualenv outside the
  project, then run `sdlc bind`/`repair` from it in your terminal). Home is shown as `~` (R-18).
- **R-5 Refused engine location at run time** (outcome 2) [AC-2]. Every guarded call, under Codex, OpenCode and the
  Claude Code plugin, refuses to run on an engine whose real import directory, or on an interpreter whose real path
  (`realpath(sys.executable)`; the human's decision on open question 6, 2026-12-29: e.g. the plugin's `python3`
  fallback landing on an activated in-repo `.venv/bin/python3`), is inside the session's project root
  (the root 0052's `_SESSION_ROOT` / `CLAUDE_PROJECT_DIR` names): the call blocks with R-4's rule id, reason and fix;
  prompt, stop and idle hooks warn. Read in-process from what the engine already knows (no extra process, no extra
  file read beyond R-6's), so the cost stays within R-17.
- **R-6 `make dev`, strictly** (outcome 2) [AC-2, AC-4]. R-5's one exception: the `Makefile`'s `dev` target sets a
  dedicated variable (name in API contracts) for the `claude --plugin-dir .` session it starts, and the call's engine
  directory is exactly the project root's own `lib/` in a zouj-ai-sdlc checkout (its `pyproject.toml` names the
  project `zouj-ai-sdlc` and `lib/sdlc_engine/` exists). Both must hold; the variable alone, or a checkout alone, is
  refused. The variable is in every launcher's and the guards' *Never* list for any other purpose, and the agent's
  inline setting of it is refused as in R-10. The exception never applies to `bind`/`repair` (R-4): a checkout
  engine inside the project is never recorded. The agent running `make dev` itself (a nested session it starts) is a
  documented known gap of the "session the agent starts" class (the human, 2026-12-29); only the inline setting is
  refused.
- **R-7 Recording an engine is the human's terminal step, under every harness** (outcome 4, the human's direction
  1 and decisions 1-2 of 2026-12-29) [AC-4]. `bind`, `repair` and `upgrade` that write an engine-bearing file accept
  without a question an engine under a static toolchain path (uv, pyenv and pipx under the account's home, Homebrew's
  prefixes, and system site directories that aren't world- or group-writable; `pip --user` and other user directories
  excluded) or one already in the engines record. Any other engine is recorded only through the human's own terminal:
  an interactive confirmation (`record` typed at the prompt; `--yes`, `--dry-run` or no terminal refuse), and from an
  agent (R-9) a refusal that prints the exact command. The same experience holds under Claude Code, OpenCode and Codex;
  under Codex, which sets no marker, the confirmation and R-8's `/hooks` review are what enforce it (API contract 6,
  flag 1). A refusal names the dedicated `G-FAIL-*` rule of R-4 and writes nothing.
- **R-8 Codex: the recorded engine in `hooks.json`** (outcome 4, the human's direction 1) [AC-4].
  `codex-hooks.json`'s PreToolUse, UserPromptSubmit and Stop command text names the recorded interpreter and engine
  directory (as arguments the launcher checks, or as literal text; the architect's), so any re-point changes
  `hooks.json` and Codex asks for a `/hooks` review before it runs. If the engine named in `hooks.json` and the one
  the launcher records differ, a guard call blocks (`G-FAIL-04`, naming `sdlc repair` and the `/hooks` review) and
  the prompt and stop hooks warn. The `core.worktree` check stays first in each command, unchanged in meaning.
- **R-9 Human-only writes under Claude Code's and OpenCode's markers** (outcome 3, 4, the human's direction 3)
  [AC-4]. Run under `CLAUDECODE`/`CLAUDE_CODE_CHILD_SESSION` or `OPENCODE=1`, `bind`, `repair`, `upgrade` and
  `unbind` write nothing to the engines record and no launcher or plugin file (as today for the hook files,
  `cli.HUMAN_OWNED_RE`), and print the exact command for the human's own terminal (the absolute interpreter with
  `-I` and the engine's `sdlc`, the subcommand and its arguments). Other projections they may write today are
  unchanged. This is R-7's "same experience" for agents that carry a marker.
- **R-10 Inline `ZOUJ_SDLC_LIB` refused everywhere** (outcome 4, the human's direction 7) [AC-4]. In every repo,
  `.aiops/` or not, under every harness (the always-on human-only text checks, ADR 0004), the agent's shell command
  is refused when it sets, exports or removes `ZOUJ_SDLC_LIB` or R-6's variable, in the forms G-ENV-02 reads for the
  agent markers (`guards/human_only.py:52-63`): a prefix assignment (`ZOUJ_SDLC_LIB=… cmd`), a standalone assignment
  (an already-exported variable keeps its export), `export`/`declare -x`/`typeset -x`/`readonly`/`local`,
  `env ZOUJ_SDLC_LIB=…` (with `env`'s options), `env -u`/`--unset`, `unset`, and the computed-name forms those
  patterns read. A plain read passes (`echo "$ZOUJ_SDLC_LIB"`, `[ -n "$ZOUJ_SDLC_LIB" ]`): it changes no engine
  (settles the intent's "Spec:" note). Rule id (G-ENV-02 widened or a new `G-ENV-*`) and wording are in API
  contracts; the message states the reason (it would change which engine judges the agent's calls) and the procedure
  (the human sets it in their own terminal before starting the harness, or runs `sdlc bind`/`repair` from that
  engine).
- **R-11 The record's writer** (outcome 3) [AC-3]. The human's `bind` and `repair` (and `upgrade` where it rewrites a
  launcher) add the running engine's directory to `~/.config/zouj-ai-sdlc/engines` in ADR 0011's version-1 format:
  creating it (and its directory) with the header when absent; keeping every existing entry, comment and blank line;
  never adding a duplicate; refusing, with nothing written, past 256 entries or 64 KiB (naming the fix). The file and
  its directory are owned by the user and not group- or world-writable; the write is atomic (a temporary file in the
  same directory, then a rename), never through a link, and leaves a record every reader accepts. A record that is
  unreadable is never written over by `bind` or `upgrade`: they refuse and name `sdlc repair` (R-13).
- **R-12 Pruning** (outcome 3, the human's direction 5) [AC-3]. `repair`, `unbind` (and `upgrade`, as repair) drop
  an entry only when its directory no longer exists (nothing at that path); an entry that exists is kept, even when
  the last bound repo the command can see stops using it (there is no registry of the machine's repos). `unbind` of
  the last harness never deletes the record file. Each command reports the entries it added and dropped.
- **R-13 `sdlc repair` for an unreadable record** (outcome 3, the human's direction 6) [AC-3]. Run by the human
  outside the agent's hooks (for example `/usr/bin/python3 -I <engine>/bin/sdlc repair`, or the bound engine's
  `sdlc`), `repair` with an unreadable record (any of ADR 0011's shapes) moves the unreadable file, or link, aside to
  a backup beside it (`engines.bak`; an existing backup is never overwritten, a numbered name is used), then writes a
  readable record holding the header, every line of the old file that is a valid entry whose directory exists (an
  entry only adds protection, so keeping one can't weaken it), and the running engine if a launcher records it; it
  reports the backup's path and the lines it dropped. Under the agent markers it writes nothing and prints the
  command (R-9). Every guard message for an unreadable record (0052's `G-FAIL-05`) names this command.
- **R-14 Hand-edited pre-F2 launcher** (outcome 1, the human's direction 2) [AC-5]. `repair` and `upgrade` find a
  launcher or plugin file whose content matches neither its ledger hash nor a released template: they refuse it,
  printing a unified diff from the file to what they would write and the exact command to overwrite it,
  `sdlc repair --force` (a new flag, or the existing one's meaning extended; API contracts). `--force` is honoured
  only for the human: under the agent markers it is refused with the command printed (R-9). Unedited pre-F2
  launchers are rewritten by `repair`/`upgrade` as any recorded projection is (ADR 0008).
- **R-15 The `python3`-on-`PATH` fallback warns** (outcome 5, the human's direction 8) [AC-5]. Every route that can
  still reach the first `python3` on `PATH` when `/usr/bin/python3` is missing keeps working and warns: the Claude
  Code plugin's `hooks/engine.sh`, the five `guard-*.sh`, `post-edit-format.sh`, `stop-verify.sh` (edited in
  `resources/hooks/`, the root tree regenerated), and launchers written before F2, whose text can't change (the
  engine detects that route itself: no recorded version and an interpreter other than `/usr/bin/python3`). The
  warning goes to stderr (Claude Code: also where its hooks surface stderr to the human; architect's), at most once
  per session or invocation (an empty marker in `/tmp` keyed by a hash of the session id and the route, created
  without an extra subprocess and trusted only when it is the user's own; the human, 2026-12-29; API contract 13), and names the fix: `sdlc repair` for a
  bound Codex or OpenCode repo, installing `/usr/bin/python3` or the plugin's future `sdlc bind claude` (F5) for the
  plugin hooks, in words the deprecation table (ADR 0010) fixes. `sdlc doctor` reports the same fallback. A warning
  never changes a decision.
- **R-16 Existing installs keep working** (constraint) [AC-5]. A launcher written before F2 runs unchanged (its
  `$ZOUJ_SDLC_LIB` or `/usr/bin/python3` package, with R-15's warning); the plugin keeps `$CLAUDE_PLUGIN_ROOT/lib`
  until 1.0 and records no interpreter (out of scope); `sdlc init` still never overwrites an existing file; `bind`,
  `repair`, `upgrade` and `unbind` keep ADR 0008's ledger rules (kept edits, refused unrecorded content); 0052's
  per-call protection, the `core.worktree` check and every always-on guard are unchanged.
- **R-17 Cost** (constraint). No extra process and no network call per guarded call; the constants are read from
  the launcher's own text, never looked up; R-5's check uses what the call already resolves; the Claude hook
  cold-start budget (< 25 ms, 0032) holds, measured with `scripts/cold-start.py` before and after, for the plugin
  hooks and a bound Codex and OpenCode launcher.
- **R-18 Messages** (CLAUDE.md rule 2). Every block and refusal states the reason and the procedure, shows the home
  directory as `~`, and names the human's terminal for every human-only step.
- **R-19 Tests first, without the real record** (the 0052 follow-up, CLAUDE.md rule 2) [AC-3]. `RepoCase`
  (`tests/helpers.py:159-185`) sets `HOME` to a per-test temporary directory before any test runs the engine, and
  every other test that runs `bind`, `repair`, `upgrade`, `unbind` or a guard does the same; a check fails the suite
  if the developer's real `~/.config/zouj-ai-sdlc/engines` changed during it. Failing tests come before `lib/` and
  `hooks/` changes, covering: each install form the tests can build (a virtualenv, an installed wheel, a checkout
  outside the project, a fixture for the uv/pipx/pyenv paths) bound for Codex and OpenCode, with a planted `python3`
  first on `PATH`, a planted `lib/` and `ZOUJ_SDLC_LIB` set; each refused location; `make dev`'s two conditions
  separately; each R-10 form and the reads that pass; the record's add, keep, prune, full and unreadable cases, and
  R-13's backup; R-7 and R-8 under Codex; R-9 under each marker; R-14 with and without `--force`; R-15 on each hook.
- **R-20 Same decisions** (constraint). The 911-decision guard corpus replays unchanged, or each stricter decision
  (R-10's refusals) is logged in the plan; no decision becomes laxer.
- **R-21 Docs.** `docs/architecture.md` (the fail-closed contract note, the distribution table's F2b row, the 0039
  threat-model row's `python3` fallback residual, "Left open by 0052" updated and a "Left open by 0053" entry),
  ADR 0010's lifecycle and deprecation rows and Contract 1's *Run* rule id (G-FAIL-05 there becomes R-4's dedicated
  id), `docs/install.md` (binding from a uv tool, pipx or a virtualenv; repairing the record), `docs/roadmap.md`,
  CHANGELOG. ADR 0010 stays `Proposed` (it flips after F2 and F5); ADR 0012 (`Proposed`) records the launcher format and the
  machine-local files.
- **R-23 Machine-local engine-bearing files** (outcome 1, 4, the human's decision 4 of 2026-12-29) [AC-1, AC-4].
  `.codex/sdlc-hook.sh`, `.codex/hooks.json`, `.opencode/sdlc-hook.sh` and `.opencode/plugins/sdlc-zouj.ts` hold
  this machine's engine and are never committed: `bind` adds their lines to the root `.gitignore`, they are recorded in
  a git-ignored, protected ledger under `.aiops/state/` instead of `install-state.json`, each clone generates its own
  with `sdlc bind` or `sdlc repair`, and a repository that committed them is moved on the human's next `repair`,
  `upgrade` or `bind`, which prints the exact `git rm --cached` command. `protected-paths` and the human-owned rule
  are unchanged (path-based), and Codex's `/hooks` trust stays per user (API contract 15). The committed guidance
  region of each bound harness (`AGENTS.md` for Codex and OpenCode) carries one line telling the agent that, when this
  machine's launcher or hook file is missing, it stops and asks the human to run `sdlc repair` in their terminal (the
  human's decision on open question 7, 2026-12-29). A soft control: the agent reads it, no hook enforces it (flag 4).
- **R-22 No other change.** No version check (`G-VER-01`, the pre-F2 hash list: F3), no CI pin (F4), no
  `sdlc bind claude`, `--user` or recorded interpreter for the plugin (F5), no removal of the fallback (F6), no
  `$XDG_CONFIG_HOME`, no gate, state-machine or approval-route change, no release; `defaults/toolchain-paths` gains only Homebrew's
  prefixes, which R-7 makes static.
- Non-functional:
  - Performance: R-17.
  - Reliability: every new read and write is bounded and fails closed; a write that fails leaves the old record or
    launcher in place, never a half-written one.
  - Portability: stdlib only, Python >= 3.9; Linux, macOS and WSL; POSIX `sh` launchers; the OpenCode plugin stays
    plain JavaScript with one import.
  - Personal data: the record and the machine-local files hold local paths, which can carry an account name; they
    stay on the machine (R-23: never committed), and messages show home as `~`.
  - Accessibility: messages are plain text, one fact per line, no colour-only signal.

## Acceptance criteria
- **AC-1**: Given a repository the human bound for Codex or OpenCode from an engine in a uv tool, a virtualenv, pipx
  or the system package, when the human opens the launcher (and OpenCode's plugin) and the agent then makes calls
  with another `python3` first on `PATH`, a `lib/sdlc_engine/` in the working tree and `ZOUJ_SDLC_LIB` set, then the
  files show that engine's absolute interpreter, engine directory and version, every call is judged by that engine,
  and once that engine is removed the agent's calls are blocked with a message naming `sdlc repair`.
- **AC-2**: Given an engine installed inside a project or in a world-writable directory such as `/tmp`, when the
  human runs `sdlc bind` or `sdlc repair` with it, then the command is refused with the reason and the fix and
  writes nothing; and given a launcher whose engine resolves inside the session's project, the agent's calls are
  blocked the same way, except under `make dev` in a zouj-ai-sdlc checkout.
- **AC-3**: Given the human binds, repairs or unbinds repositories from different engines, when they read
  `~/.config/zouj-ai-sdlc/engines`, then it lists every engine they bound, keeps one that still exists after one repo
  unbinds, and drops one whose directory is gone; and given a record that can't be read, the human's `sdlc repair`
  leaves a backup of it beside a readable record, after which the agent's calls proceed again, and the test suite
  never changes the developer's own record.
- **AC-4**: Given any repository, when the agent sets `ZOUJ_SDLC_LIB` or the `make dev` variable on a command, or
  runs `sdlc bind` or `repair` under Claude Code or OpenCode, then the command is refused or writes nothing and the
  human's exact terminal command is shown; and under Codex, binding an engine outside the static toolchain paths
  and the record is refused, while any change of the recorded engine changes `.codex/hooks.json`, so Codex asks the
  human for a `/hooks` review before the new engine runs.
- **AC-5**: Given a machine without `/usr/bin/python3` and a repository with the Claude Code plugin or a launcher
  written before this change, when a session runs its hooks, then the calls are judged as before and the human sees
  one warning per session on stderr naming the fix; and when the human runs `sdlc repair` on a launcher they edited
  by hand, it is refused with the diff and the exact `--force` command, and nothing is overwritten.

## Data model
No database. F2b writes stored text in the user's home, in `/tmp` and in the repository's untracked state. It also
changes the content of four repo files the ledger records and makes them machine-local (R-23: git-ignored, never
committed). The record keeps [ADR 0011](../../docs/adr/0011-user-level-engines-record.md)'s version-1 format,
unchanged. The launcher constants block, the argument protocol and the machine-local ledger are drafted as
[ADR 0012](../../docs/adr/0012-launcher-engine-constants.md) (`Proposed`), because F3 reads them and F5's
`sdlc bind claude` reuses them.

| Item | Definition | Class |
|---|---|---|
| Engines record, `~/.config/zouj-ai-sdlc/engines` | ADR 0011 version 1. F2b is its only writer (API contract 10). It writes mode `0600`, owned by the user, and creates the directory `~/.config/zouj-ai-sdlc/` as `0700` when absent [AC-3] | personal (paths can hold the account name) |
| Engine entry | `dirname(dirname(realpath(sdlc_engine/__init__.py)))`, the value 0052's `engine_roots.roots()` names `engine` (`lib/sdlc_engine/engine_roots.py:156`), written only when it passes ADR 0011's entry rule (`engine_roots._entry_problem`, `:49-60`) and contract 5 [AC-3] | personal |
| Lock, `~/.config/zouj-ai-sdlc/engines.lock` | an empty regular file, mode `0600`, held with `fcntl.flock(LOCK_EX)` around each read-modify-write of the record. Readers never take it, because the write is a rename [AC-3] | internal |
| Backup, `engines.bak`, else `engines.bak.1` … `engines.bak.9`, beside the record | the unreadable record (file or link) as `sdlc repair` found it, moved aside unchanged and never overwritten. A regular file's mode is set to `0600`. Past `.bak.9` the repair refuses and names the backups to remove. No engine reads a backup. The agent's writes there are already refused by `defaults/toolchain-paths:25` [AC-3] | personal |
| Launcher constants, in `.codex/sdlc-hook.sh` and `.opencode/sdlc-hook.sh` | ADR 0012: a marker line `# sdlc-launcher: 1`, then exactly `engine_py='<abs>'`, `engine_lib='<abs>'` and `engine_version='<v>'`, single-quoted, before any other command (API contract 1) [AC-1] | personal / public |
| Plugin constants, in `.opencode/plugins/sdlc-zouj.ts` | `// sdlc-launcher: 1`, then `const ENGINE = Object.freeze({ py: "<abs>", lib: "<abs>", version: "<v>" })`, each value rendered with `json.dumps(…, ensure_ascii=True)` (API contract 2) [AC-1] | personal / public |
| `.codex/hooks.json` command text | each of the three commands gains ` --engine '<py>' '<lib>' '<version>'` after the event word (API contract 4) [AC-4] | personal / public |
| Machine-local ledger, `.aiops/state/local-projections.json` | ADR 0008's `projections` shape and validation, for the four engine-bearing files only. It records the sha256 of each file's rendered bytes. It is ignored by git through `init`'s `.aiops/state/` line (`cli.py:733-736`) and protected by `.aiops/state/*` (`defaults/protected-paths:13`). It is written by the same commands that write those files (API contract 15) [AC-1] [AC-5] | internal |
| Committed ledger, `.aiops/install-state.json` | the shape is unchanged. It no longer records the four engine-bearing files; it keeps everything else (guidance regions, skills, agents). That the repo is bound for `codex` or `opencode` stays readable from the harness's guidance-region entry [AC-1] | internal |
| `.gitignore` lines | `bind codex` appends `/.codex/sdlc-hook.sh` and `/.codex/hooks.json`; `bind opencode` appends `/.opencode/sdlc-hook.sh` and `/.opencode/plugins/sdlc-zouj.ts`. Each is preceded by one comment line and added only when missing. `unbind` removes exactly those lines, as `uninstall` removes init's (`lifecycle.py:1125-1131`). The file stays the user's (`NOT_OWNED`, `lifecycle.py:27`) [AC-1] | public |
| Fallback warning marker, `/tmp/zouj-ai-sdlc-warned.<euid>.<32 hex>` | an empty **directory**, mode `0700`, one per session that has already shown R-15's warning. The hex is `sha256("<route>\0<project root>\0<session id>")[:32]`, so the name holds no session id or path. Created with `os.mkdir`, which never follows a link and never truncates anything. Never pruned by the engine: `/tmp` is cleared by the system (API contract 13) [AC-5] | internal |

- **Engine paths the launchers accept.** Absolute, lexically normal, valid UTF-8, at most 4,095 bytes, with no
  control character and none of `'` `"` `\` `` ` `` `$`. Spaces and non-ASCII letters are accepted. The version must
  match `^[0-9]+\.[0-9]+\.[0-9]+[0-9A-Za-z.+-]{0,32}$`. Anything else is refused at `bind` (contract 5,
  "unquotable"), so no rendered file needs escaping beyond single quotes and JSON. [AC-1] [AC-2]
- **Migration.** No data migration runs by itself. A repository's files change only when the human runs `bind`,
  `repair` or `upgrade` there.
  - A repo that committed its pre-F2 launchers is moved once (API contract 15). The entries move from install-state
    to the local ledger, the `.gitignore` lines are added, and the human is told the exact `git rm --cached` command.
  - A pre-F2 launcher keeps running unchanged until then (R-16).
  - The record only gains entries, which can only add protection.
  - Reversible: a revert leaves files every 0052 reader accepts (Rollout). [AC-1] [AC-3] [AC-5]

**Queries.** Four access patterns, none indexed (single-user files, no tenant key):
1. *Record read-modify-write* (`bind`, `repair`, `upgrade`, `unbind`): one `flock`, one whole-file read with 0052's
   `read_record` (`engine_roots.py:63-134`), one linear pass and one atomic rename. Pruning costs one `lstat` per
   entry, at most 256, all in the same pass. [AC-3]
2. *Ledgers:* both are read once per command and merged in memory by path. A path in both is refused as a
   tampered ledger (`validate_entry`'s refusal), so there is no per-file re-read. [AC-1]
3. *Per guarded call:* nothing new is read. The constants arrive as arguments, and the location check (contract 7)
   reuses the `engine` root and session root the call already resolves. [AC-1] [AC-2]
4. *Fallback warning:* this runs only on a route that took the fallback. It is one `mkdir`, plus one `lstat` when the
   name exists, per call. [AC-5]

## API contracts
No network endpoint. F2b changes:
- three rendered files and the arguments between them and the adapters;
- four CLI commands;
- two rules;
- the plugin's hook messages;
- where the engine-bearing files live.

Versioning: the launcher format is `sdlc-launcher: 1` (ADR 0012). An adapter receives the integration version as
`--launcher-version` (Contract 2) and decides nothing from it until F3. Messages show the home directory as `~`
(R-18) and state a reason and a procedure.

**1. The Codex and OpenCode launchers** (`resources/templates/bindings/codex-hook.sh`, `opencode-hook.sh`). These
replace `:7-14` of today's template. [AC-1]
- *Rendering.* `{{sdlc:engine-python}}`, `{{sdlc:engine-dir}}` and `{{sdlc:engine-version}}` sit inside single
  quotes. `projections._codex_hooks()` and `_opencode_files()` (`projections.py:673-681`, `:697-703`) render them only
  after contracts 5 and 6 accept the engine. The values are `sys.executable` as is (a virtualenv's `bin/python` isn't
  resolved further), the `engine` root, and `cli.plugin_version()`.
- *Body*, in order:
  1. The `trap` (unchanged).
  2. The argument check: exactly `<event> --engine <py> <lib> <version>`, each value equal to its constant. Anything
     else is a *mismatch*.
  3. `[ -x "$engine_py" ] && [ -d "$engine_lib/sdlc_engine" ]`; if either fails, the engine is *missing*.
  4. `"$engine_py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters.<codex|opencode>
     import main; sys.exit(main(sys.argv[2:]))' "$engine_lib" "$event" --launcher-version "$engine_version"`.
  5. Today's exit mapping: 0 and 2 pass, anything else is `G-FAIL-04`.
- An F2b launcher never reads `ZOUJ_SDLC_LIB`, `PYTHONPATH` or `PATH` (no bare `python3`), nor the working tree.
- *Messages.* The shell shows `$HOME/…` as `~/…`, using `${engine_lib#"$HOME"}`.
  - A mismatch on a guard call: `BLOCKED [G-FAIL-04] by sdlc-hook: the engine named in <.codex/hooks.json | the
    OpenCode plugin> differs from the one this launcher records, so the call is blocked.` / `Procedure: tell the
    human; they run sdlc repair in their own terminal from the engine this repository should run<, then review the
    hooks in /hooks>.`
  - A missing engine, or an exit other than 0 and 2: `BLOCKED [G-FAIL-04] by sdlc-hook: the recorded zouj-ai-sdlc
    engine (<~lib>, <version>, run by <~py>) did not run (<missing | status N>), so the call is blocked.` /
    `Procedure: tell the human; they reinstall that engine, or run sdlc repair in their own terminal from the engine
    this repository should run.`
  - On `user-prompt-submit`, `stop` or `idle`, the same cases print one line, `zouj-ai-sdlc: the recorded engine …
    did not run (…), so its <event> hook was skipped. Run sdlc repair in your own terminal.`, then exit 0.

**2. The OpenCode plugin** (`opencode-plugin.ts`). [AC-1]
- `// sdlc-launcher: 1` and `const ENGINE = Object.freeze({…})` sit under the header comment.
- `run()` spawns `/bin/sh` with `[project + "/.opencode/sdlc-hook.sh", event, "--engine", ENGINE.py, ENGINE.lib,
  ENGINE.version]` (`:41`). It keeps spawning the launcher, so the exit mapping and the 25 s limit stay in one place.
- If the plugin and launcher constants disagree, the launcher's mismatch check refuses a `tool` call (exit 2 with
  `BLOCKED [G-FAIL-04]`, passed on at `:88`) and `idle` warns (R-2).
- `FIX` (`:11`) becomes `Procedure: tell the human; they run sdlc repair in their own terminal.`
- On exit 0, a stderr line that starts `zouj-ai-sdlc: warning:` is passed to `console.warn` (contract 13). Any other
  stderr on exit 0 is dropped, as today.
- Still one import (`node:child_process`) and no type syntax.

**3. Adapter arguments.** `adapters/codex.main` (`codex.py:682`) and `adapters/opencode.main` (`opencode.py:456`)
accept `argv` of exactly `[event]` (a pre-F2 launcher) or `[event, "--launcher-version", v]`, with `v` matching the
version rule. The value is kept as `integration_version` for F3 and decides nothing.
- Any other `argv` on a guard event is `G-FAIL-05`: `the launcher passed arguments this engine doesn't know`,
  procedure `run sdlc repair in your own terminal`.
- On the prompt, stop and idle events, any other `argv` only warns.
- An older engine ignores `argv[1:]` (`codex.py:684`), so a rolled-back engine still runs an F2b launcher. [AC-1]

**4. `.codex/hooks.json`** (`codex-hooks.json:9`, `:21`, `:33`). [AC-4]
- *Command text.* Each command keeps its text and gains the engine after the event word: `… sh "$(git rev-parse
  --show-toplevel)/.codex/sdlc-hook.sh" pre-tool-use --engine '<py>' '<lib>' '<version>' || exit 2`. The same
  goes for `user-prompt-submit` and `stop`. The `core.worktree` check stays first in PreToolUse and
  UserPromptSubmit, byte for byte.
- *Review.* A change of interpreter, directory or version changes the command text. Codex then skips the changed hook
  until the human reviews it in `/hooks`, a trust Codex keeps per user. The file is machine-local (R-23), so each
  machine reviews its own engine.
- *`CODEX_NOTE`* (`projections.py:663-670`) gains: `The hooks name the engine they run (<~lib>, <version>): when you
  review them in /hooks, check that it is an engine you installed. .codex/hooks.json and .codex/sdlc-hook.sh are
  machine-local (git-ignored): each clone runs sdlc bind codex or sdlc repair once.`
- *Last line.* The last line of `CODEX_NOTE`, and of `OPENCODE_NOTE`, becomes `The launcher runs that engine with -I,
  never this working tree's, $ZOUJ_SDLC_LIB or the first python3 on PATH.`

**5. Engine location checks at `bind`, `repair` and `upgrade`** (R-4). These run before any write (files, ledgers,
`.gitignore`, record). A refusal exits 1 with nothing written. They apply to every harness whose files carry the
engine (`codex`, `opencode`). A `claude` or `gemini` bind carries no engine and skips them. [AC-2]
- *Inside a project root.* The engine directory and the interpreter's directory are checked, the latter both as
  written and as resolved. Each is refused if it lies in the repository being bound, or below any ancestor directory
  holding a `.git` entry. Home and the directories above it never count. No git runs.
- *World-writable.* Every directory from each tested path up to `/` is checked. A directory is refused when it:
  - is writable by others (`S_IWOTH`), sticky or not;
  - is group-writable and its group isn't the user's private group (its gid is the user's, its name is the login
    name, and it has no other members);
  - is owned by a user other than the current one or root.
  Also refused, whatever the modes: anything lexically under `/tmp`, `/var/tmp`, `/dev/shm` or
  `tempfile.gettempdir()`.
- *Unquotable.* The path fails the Data model's path rule.
- *Too wide.* An engine directory that is `/`, home or above it.
- *Message:* `<command> refused [G-FAIL-07]: <the engine directory | the engine's interpreter> '<~path>' is <inside
  the project root '<~root>', which the agent can change | in a directory others can write ('<~dir>') | a path the
  launcher can't quote (it holds <char>)>.` / `Procedure: install the engine outside every project and temporary
  directory (uv tool install zouj-ai-sdlc, pipx install zouj-ai-sdlc, Homebrew, or a virtualenv in a directory only
  you can write), then run sdlc <bind <harness> | repair> from it in your own terminal. (details: sdlc why G-FAIL-07)`.

**6. Recording an engine: the human's terminal only, the same under every harness** (R-7, the human's decisions 1
and 2 of 2026-12-29). This runs after contract 5, for every `bind`, `repair` and `upgrade` that would write an
engine-bearing file (`codex` and `opencode` alike). The running engine is accepted when it is *static* or already
*recorded*. Otherwise it is *unplaced*. [AC-4]
- *Static.* Below one of these, as resolved:
  - `<home>/.local/share/uv/`, `<home>/.pyenv/versions/` or `<home>/.local/share/pipx/` (the shipped
    `toolchain-paths` entries `:26-28`, anchored at the account's home from the account record, which must equal
    `$HOME`);
  - a Homebrew prefix: `/opt/homebrew/`, `/usr/local/Cellar/`, `/home/linuxbrew/.linuxbrew/` or
    `<home>/.linuxbrew/`;
  - a *system site directory*: the `purelib` or `platlib` of an interpreter whose `sys.base_prefix` is `/usr` or
    `/usr/local`, with every directory from the engine directory up to `/` owned by root and not group- or
    world-writable.
  `pip install --user` (`~/.local/lib/python3.*`), a checkout and any other user directory are not static.
- *Recorded.* An entry of the record as read at the command's start, before this command adds anything.
- *Unplaced, without an agent marker.* The engine is recorded only through an interactive confirmation on the
  command's terminal. `--yes`, `--dry-run` and a missing TTY (`setup._is_tty`) refuse it. The prompt reads `This
  engine is not in a toolchain directory and not recorded on this machine: <~lib> (version <v>, run by <~py>). Type
  record to record it in ~/.config/zouj-ai-sdlc/engines and bind it:`. Any other answer refuses with exit 1 and writes
  nothing. Once it is recorded, later commands from that engine need no confirmation.
- *Unplaced, under an agent marker.* Refused (contract 9) with the human's exact command.
- *Refusal text:* `<command> refused [G-FAIL-07]: '<~lib>' is not in a toolchain directory (uv, pipx, pyenv,
  Homebrew or a system site directory) and not recorded on this machine, and recording an engine is the human's step
  in their own terminal.` / `Procedure: if you installed this engine, run in your own terminal: <engine_command(sub,
  args)>, and type record when asked.`
- *Homebrew.* `defaults/toolchain-paths` gains `/opt/homebrew/*`, `/usr/local/Cellar/*`,
  `/home/linuxbrew/.linuxbrew/*` and `*/.linuxbrew/*` (Homebrew prefixes: an engine and its interpreter). Without
  them, a Homebrew prefix the user owns would be "static" while the agent's parsed writes there are not refused
  (flag 3).

**7. Run-time location check** (R-5, R-6). [AC-2] [AC-4]
- *The test.* `engine_roots.location_problem(engine_dir, session_root, home, env)` returns `None` or a reason. It reuses
  0052's project-code rule exactly: the engine is inside the session root and `_no_project`
  (`core/rules/files.py:90-93`) is false. So a call blocks exactly when 0052 would have dropped its `engine` root as
  project code. The same test runs on the interpreter, `realpath(sys.executable)` (open question 6, decided yes):
  an interpreter inside the project blocks with the same rule, its message naming the interpreter ('<~python>') in
  place of the engine directory.
- *Where.* It is called where the roots are computed: `claude_code.to_call` (`:146`, `:187`; Codex and OpenCode reach
  it there too) raises `errors.EngineInProject`, which `port.from_error` maps to `G-FAIL-07`. The gate guard
  (`guards/bash.py:177`, `guards/edit.py:49`) raises the same. No process and no read is added.
- *Block:* `BLOCKED [G-FAIL-07] by <hook>: the engine these guards run ('<~lib>') is inside this project ('<~root>'),
  where the agent can change it, so the call is blocked.` / `Procedure: tell the human; they install the engine
  outside the project (uv tool install, pipx, Homebrew or a virtualenv elsewhere) and run sdlc repair from it in
  their own terminal (this repository's own development uses make dev).`
- *Other hooks.* Prompt, stop, idle, session-start and post-edit print the reason as `zouj-ai-sdlc: warning: …`,
  skip their work (no approval commit, no `make check`) and exit 0, as Contract 1's *Failure* rule does.
- *The `make dev` exception.* All four conditions are required:
  - `ZOUJ_SDLC_DEV` in the hook process's environment equals `realpath(session_root)`;
  - the engine directory equals `realpath(session_root)/lib`;
  - `session_root/pyproject.toml`, a regular file of at most 64 KiB read only on this branch, has `name =
    "zouj-ai-sdlc"` under `[project]`;
  - `session_root/lib/sdlc_engine/` is a directory.
  It never applies at `bind`, `repair` or `upgrade`.
- *The `Makefile` `dev` target:* `ZOUJ_SDLC_DEV="$(CURDIR)" claude --plugin-dir .`. The agent running `make dev`
  itself (a nested session it starts) is a documented known gap ("session the agent starts", the human's decision
  5). Only the inline setting is refused (contract 8).

**8. `G-ENV-06`, the engine-choosing variables** (R-10). This is a new always-on human-only text check in
`guards/human_only.py`, after G-ENV-02 (`:338`). It runs in every repo and under every harness (ADR 0004's set gains
it). The names are `ZOUJ_SDLC_LIB` and `ZOUJ_SDLC_DEV`, and the patterns live in variables (CLAUDE.md rule 3). [AC-4]
- *Refused forms:*
  - an assignment or append anywhere (`(?<![\w$])NAME\+?=`), which covers a prefix, a standalone assignment,
    `env NAME=` and `env -S '…NAME=…'`;
  - `unset … NAME`;
  - `env … -u NAME` and `--unset[= ]NAME`;
  - `export`, `declare`, `typeset`, `readonly` or `local … NAME`;
  - `printf -v NAME`, and `read … NAME`;
  - an `export`, `declare`, `typeset`, `readonly` or `local` operand whose name part (before `=`) is computed: it
    holds `$`, `{`, `*`, `?`, `%` or a backquote.
- *Already covered:* the computed `unset` and `env -u` forms are G-ENV-02's (`:58-60`).
- *Passing:* reads (`echo "$ZOUJ_SDLC_LIB"`, `${ZOUJ_SDLC_LIB:-}`, `[ -n "$ZOUJ_SDLC_DEV" ]`) and a bare mention in
  `grep`, `rg` or a path.
- *Message:* `BLOCKED [G-ENV-06] by <hook>: the command sets or clears ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV, which would
  change which engine judges the agent's calls.` / `Procedure: leave them alone; the human sets ZOUJ_SDLC_LIB in
  their own terminal before starting the harness, or runs sdlc bind or sdlc repair from the engine they want
  (ZOUJ_SDLC_DEV is set only by make dev).`

**9. Under the agent markers** (R-9). This covers `CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION` and `OPENCODE=1`
(`approvals.agent_marker`, `:23-30`). [AC-4]
- *What is held.* `bind`, `repair`, `upgrade` and `unbind` neither write nor prune the record. They write no
  engine-bearing file, no local ledger and no `.gitignore` line. `_held` (`projections.py:717-720`) and
  `agent_may_write` (`lifecycle.py:622-629`) already hold the hook files. Other projections are unchanged.
- *Message:* `Not written (the engines record and the machine-local hook files are the human's). Check that this is
  an engine you installed: <~lib>, version <v>, run by <~py>. Then the human runs, in their own terminal:`, then
  `  <engine_command(sub, args)>`.
- *`engine_command`* names the running engine, not the plugin's. It replaces `lifecycle.human_command`
  (`:617-619`) for these four commands. Its form is `<quoted sys.executable> -I <quoted entry> <sub> <args>`, where
  the entry is `<lib>/../bin/sdlc` when that is a regular file (a checkout or the plugin), else `-m sdlc_engine.cli`
  (an installed package; `cli.py` gains `if __name__ == "__main__": sys.exit(main())`).
- *`--force`* under the markers is refused (exit 1) with the same block.

**10. The record writer** (R-11, R-12), a new module `sdlc_engine/engine_record.py`. Only `cli.py`, `lifecycle.py`
and `projections.py` import it, never a hook or `engine_roots.py` (ADR 0011: readers never write). Its entry point is
`update(home, add=None, prune=False) -> Change(added, dropped)`. [AC-3]
- *Directory checks.* Refused (exit 1) when `~/.config/zouj-ai-sdlc` is a link, not a directory, owned by another
  user, or group- or world-writable. Created `0700` when absent.
- *Lock.* Takes `engines.lock` with a 5 s deadline (`LOCK_NB` polling). Past the deadline: `another sdlc command is
  writing the engines record; run the command again`.
- *Read.* With `read_record`. An unreadable record refuses `bind` and `upgrade`: `<command> refused [G-FAIL-05]: the
  engines record can't be read (<reason>).` / `Procedure: run sdlc repair in your own terminal: it backs the record
  up beside it and writes a readable one.`
- *Merge.* Every line, comment and blank line is kept in order; `add` is appended unless it is already an entry. With
  `prune`, an entry is dropped only when `os.lstat` raises `FileNotFoundError` or `NotADirectoryError`; any other
  error keeps it.
- *Bounds.* Refused past 256 entries or 64 KiB, naming the fix: remove unused lines in an editor, or run `sdlc repair`
  to drop the ones whose directory is gone.
- *Write.* A temporary `.engines-*` (`mkstemp`, `0600`) in the same directory, validated with the same parser,
  fsynced, `os.replace`d, then the directory is fsynced. A failure leaves the old record.
- *Callers.*
  - `bind` adds the running engine.
  - `repair` and `upgrade` add it when they write an engine-bearing file, and always prune.
  - `unbind` prunes only, and never deletes the file, even when only the header is left.
- *Report:* `Engines record (~/.config/zouj-ai-sdlc/engines): added <~lib>.`, `…: dropped <~path> (its directory is
  gone).`, or nothing when unchanged.

**11. `sdlc repair` with an unreadable record** (R-13). `repair` deals with the record first, whatever the cwd, under
the lock. Outside a repository it may repair, it stops after the record with exit 0. [AC-3]
- *Backup.* The file, or the link itself, is moved with `os.rename`, which never follows a link, to the first free
  name among `engines.bak` and `engines.bak.1` … `.bak.9`, each checked with `os.path.lexists` under the lock.
- *Salvage.* Only from a regular file: its first 64 KiB, line by line, keeping each line that decodes as UTF-8,
  passes ADR 0011's entry rule and names an existing directory.
- *New record.* The header, the salvaged lines, and the running engine when this repository's launcher records it
  (with contracts 5 and 6).
- *Report:* `Backed up the unreadable engines record (<reason>) to ~/.config/zouj-ai-sdlc/engines.bak; wrote a new
  record with N engines. Dropped lines: 3 (not an absolute path), 7 (directory gone).` Only line numbers and reasons
  are shown, never the dropped text.
- *Guard messages.* `RECORD_PROCEDURE` (`core/port.py:24-27`) becomes `tell the human; they run sdlc repair in their
  own terminal (it backs the record up beside it and writes a readable one), or fix or remove it by hand: …` (the rest
  unchanged).

**12. Re-pointing and hand-edited files** (R-14). [AC-5]
- *Stale files.* `repair` now also rewrites the engine-bearing projections that are *stale*: they match their
  recorded hash but differ from what the running engine renders. Before F2b it restored only *missing* ones
  (`lifecycle.py:734`). Other projections keep repair's restore-only rule.
- *Modified files.* When any engine-bearing file is *modified* (it matches no recorded hash,
  `projections.py:241-242`), `repair` and `upgrade` write nothing and exit 1. For each such file they print
  `show_diff` (`lifecycle.py:664`, 40 lines, from the file to what they would write), then `<file> was edited by hand
  since the engine wrote it, so <command> wrote nothing. To replace it with the version above, run in your own
  terminal: <engine_command(command, "--force")>`.
- *`--force`.* `parse` (`lifecycle.py:607-614`) accepts it for `repair` and `upgrade` only. It overwrites only those
  modified engine-bearing files; every other modified file is still kept (ADR 0008).
- *No hash list.* The recorded hash decides, so no list of released-template hashes ships (flag 10).

**13. The `python3`-on-`PATH` fallback warning** (R-15, the human's decision 3). [AC-5]
- *Detection.* The engine detects the fallback on the two routes that have one: the plugin's hooks
  (`claude_code.main`, `cli_hooks.dispatch`), and a launcher that passed no `--launcher-version`. The test is
  `not os.access("/usr/bin/python3", os.X_OK)`, the shell's own test (`hooks/engine.sh:29`, `guard-bash.sh:12`,
  `codex-hook.sh:8`), so a macOS `/usr/bin/python3` shim is read correctly.
- *Text:* `zouj-ai-sdlc: warning: /usr/bin/python3 is missing, so this hook ran the first python3 on PATH (<~exe>), a
  fallback that is deprecated and goes at 1.0.` Then the fix:
  - Codex or OpenCode: `Fix: run sdlc repair in your own terminal from the engine this repository should run; it
    records the interpreter in the launcher.`
  - the plugin: `Fix: install Python 3.9 or later as /usr/bin/python3 (your system's package manager); sdlc bind
    claude will replace the plugin's hooks later (ADR 0010, F5).`
- *Channels:*
  - always stderr;
  - Claude Code: also stdout `{"systemMessage": "<text>"}` on an allow, which Claude Code shows the human; on a block,
    the line is appended to the block's stderr;
  - OpenCode: `console.warn` (contract 2).
- *Once per session: a marker in `/tmp`.* This runs inside the Python process the hook already started: zero extra
  subprocesses.
  - Key: `sha256(route \0 project root \0 session id)[:32]` (`hashlib`, imported only on this branch). The session id
    is the payload's `session_id` (Claude Code, Codex) or `sessionID` (OpenCode, `opencode.py:270`), when it is 1 to
    128 characters of `[A-Za-z0-9._:-]`. With no usable id the warning shows on every call.
  - `os.mkdir("/tmp/zouj-ai-sdlc-warned.<euid>.<hex>", 0o700)`: success means warn.
  - `FileExistsError`: one `os.lstat`. A directory owned by the effective uid means "already warned", so the hook
    stays silent. Anything else (a link, a file, another owner) means warn, and the entry is never followed, opened,
    changed or removed.
  - Any other error means warn.
  - A warning never changes a decision or an exit status.
- *`sdlc doctor`* gains rows:
  - the fallback: `ok`, or `warn` with the same text and fix;
  - per bound launcher: `records <~lib> <version>`, `written before 0.8: run sdlc repair`, or `missing on this
    machine: run sdlc repair` (contract 15).

**14. Rules registry** (`resources/defaults/rules`, `rules.md`; `tests/test_rules.py` keeps them in sync). Neither
rule is `heuristic`, so no allowance lifts it. Their `rules.md` entries give the *Why* and *Instead* of contracts 5 to
8. [AC-2] [AC-4]
- `G-FAIL-07 safety every-repo an engine location bind or a guard refuses: inside a project, world-writable, unquotable, or unplaced and not confirmed by the human`
- `G-ENV-06 gate every-repo setting or clearing ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV, which choose the engine that judges the agent`

**15. Machine-local engine-bearing files** (R-23, the human's decision 4). The four files are `.codex/sdlc-hook.sh`,
`.codex/hooks.json`, `.opencode/sdlc-hook.sh` and `.opencode/plugins/sdlc-zouj.ts`. [AC-1] [AC-4] [AC-5]
- *Ledger.* `bind`, `repair`, `upgrade` and `unbind` record them in the local ledger (Data model), never in
  install-state. `list-installed`, `status` and `doctor` read both ledgers. A path recorded in both is refused as a
  tampered ledger.
- *`.gitignore`.* Every write of one of the files ensures its two lines in the root `.gitignore`. `unbind` removes
  them.
- *A fresh clone.* install-state's guidance-region entry shows the harness is bound, but the files are absent.
  `repair` creates them from the running engine (contracts 5 and 6), and `doctor` reports `missing on this machine`.
- *A repo that committed them* (every pre-F2 binding). When the human's `repair`, `upgrade` or `bind` meets a tracked
  file (one `git ls-files` per command):
  1. It moves the file's install-state entry into the local ledger, keeping the hash, so R-14's modified test still
     works.
  2. It rewrites the file as contracts 1, 2 and 4 say (or refuses, per contract 12).
  3. It adds the `.gitignore` lines.
  4. It prints: `These files are now machine-local and must leave git: run git rm --cached -- <files>, then commit
     with .gitignore and .aiops/install-state.json. After teammates pull, git deletes these files from their
     working trees; until each of them runs sdlc repair in their own terminal, Codex and OpenCode run no guards
     there.`
  The engine runs no `git rm` itself.
- *`.codex/hooks.json` holds the human's own hooks too.* Ignoring the whole file makes those local as well. The note
  says so, and names `~/.codex/hooks.json` as the place for hooks the human wants on every machine.
- *Unchanged:* `protected-paths` and `HUMAN_OWNED_RE`, which are path-based and hold whether a file is tracked or
  not. G-FILE-05 still refuses deleting `.codex/` through the protected glob. Codex's `/hooks` trust stays per user.

**16. Test isolation** (R-19). [AC-3]
- `RepoCase.setUp` (`tests/helpers.py:159-185`) sets `HOME` to `<tmp>/<name>.home` (`0700`), in `self.env` and
  `os.environ`, before the engine runs. A `HomeIsolation` mixin does the same for other test classes that run
  `bind`, `repair`, `upgrade`, `unbind` or a guard.
- `tests/helpers.py` snapshots the real record at import: `(lexists, st_mtime_ns, size, sha256)` of
  `<pwd.getpwuid(os.getuid()).pw_dir>/.config/zouj-ai-sdlc/engines`. Every `tearDown` compares it and fails the test
  that changed it, and `make test` compares it again after the run.
- Fallback-warning tests use a session id unique to the test and remove the marker they made.

## Security & data-leak flags
**Data flows.**
- The human's terminal writes the record and the machine-local files.
- Every guarded call receives the launcher's constants as arguments, and reads the record (0052).
- Messages, the audit log (0048: rule id and target only) and `sdlc why` print at most the one path a message is
  about, with `~`.
- The machine-local files never enter git, so no account name reaches a commit (the human's decision 4). Install-state
  holds only machine-independent entries.

There is no tenant and no network, so IDOR doesn't apply. The flags are about who can change which engine judges the
agent. `risk: high`.

- ⚠️ **1. Recording or re-pointing an engine under Codex, which sets no agent marker.** The human decided the same
  experience everywhere: recording an engine outside the toolchain paths is the human's terminal step, and from an
  agent it is refused with the command printed. Under Claude Code and OpenCode the markers enforce it (contract 9).
  Under Codex the engine can't tell the agent from the human.
  - *What enforces it there:*
    - (a) Contract 6. A static or already-recorded engine binds silently. Any other engine needs `record` typed on a
      terminal, and `--yes` or no TTY refuses. A copy in the project or in `/tmp` is refused first (contract 5).
    - (b) Contract 4. The engine is named in `.codex/hooks.json`, so after any re-point Codex skips the hooks until
      the human reviews them in `/hooks`, where the new path and version are shown.
  - *Residuals:*
    - Codex's `exec_command` can run with a terminal and the agent can answer it with `write_stdin` (already a 0039
      residual), so (a) is a deterrent against a determined agent, and (b) is the control.
    - A package-manager install into a static directory (`uv tool install --force <local path>`, `pipx install`,
      `brew`) puts the agent's code under the same path, and possibly the same version, so `hooks.json` doesn't
      change. That is the unparsed-writer class beside `python -c`.
    - While the hooks are skipped, before the review, no guard runs: 0039's residual. CI's audit is the guarantee.
  - *Who decides:* the human: **accepted** as documented residuals (2026-12-29).
- ⚠️ **2. The first record.**
  - *Mitigation:* from any harness, the first record of a non-static engine is the human's typed `record` in their
    terminal, or an editor line in `~/.config/zouj-ai-sdlc/engines` (a toolchain path, refused to the agent's
    parsed writes).
  - *Residual:* flag 1's terminal answer under Codex, and an interpreter write to the record (0052 flag 4).
  - *Who decides:* the human (decided 2026-12-29).
- ⚠️ **3. Static toolchain paths include Homebrew**, which the user owns. Before F2b no list protected
  `/opt/homebrew`, so the agent could plant a fake engine there with a parsed shell write and bind it as "static".
  - *Mitigation:*
    - contract 6 adds the Homebrew prefixes to `defaults/toolchain-paths`, so those writes are G-TOOL-04 in every
      repo;
    - uv, pyenv and pipx are anchored at the account's home, not the `*/` globs, so `~/evil/.local/share/uv/x`
      isn't static;
    - system site directories must be root-owned and not group- or world-writable all the way up.
  - *Residual:* `brew install` of a local formula (flag 1's package-manager class). The new list lines also refuse the
    agent's shell writes into Homebrew in every repo, so `brew` itself is unaffected, but a script writing there is
    refused.
  - *Who decides:* the human: **accepted**, the Homebrew write refusal in every repo included (2026-12-29);
    maintainers own the list.
- ⚠️ **4. Machine-local files mean a clone has no guards until it is repaired** (the human's decision 4). A fresh
  clone, or a teammate's working tree after the migration commit removes the files, has no `.codex/hooks.json` and no
  OpenCode plugin. Codex and OpenCode then run **no guard** there, silently. Before, a committed `hooks.json` ran
  after the teammate's `/hooks` review.
  - *Mitigation:*
    - The migration message (contract 15) says so and names `sdlc repair`.
    - `sdlc doctor` and `sdlc status` report `missing on this machine`.
    - install-state keeps the binding, so `repair` knows what to write.
    - CI's audit, which doesn't depend on local hooks, is the guarantee, as 0039 states.
  - *Residual:* the window before each clone's `repair`, and a human's own hooks in `.codex/hooks.json` becoming local
    too. A committed stub can't close the window, because Codex runs only what `hooks.json` names.
  - *Who decides:* the human: **accepted**, with the committed guidance line of R-23 added (open question 7,
    2026-12-29).
- ⚠️ **5. The agent's own `make dev`** (the human's decision 5). An inline `ZOUJ_SDLC_DEV=` is G-ENV-06. Through
  `make dev` the Makefile sets it, which the guards don't read, so a nested session the agent starts in this checkout
  runs on the agent-editable `lib/`.
  - *Mitigation:* the exception's four conditions hold only in a real zouj-ai-sdlc checkout, where `lib/` is already
    agent-editable under `make dev` by design.
  - *Residual:* documented under the "session the agent starts" gap.
  - *Who decides:* the human (decided).
- ⚠️ **6. The printed human command can name the agent's engine** (contract 9). Under the markers it names the engine
  the agent ran, possibly a copy under `~`.
  - *Mitigation:* the block states the path and version and asks the human to check it; the confirmation prompt
    (contract 6) repeats them; contract 5 refuses `/tmp` and project copies.
  - *Residual:* a human who types `record` unread records the copy.
  - *Who decides:* the human: **accepted** (2026-12-29).
- ⚠️ **7. The `/tmp` warning marker** (the human's decision 3). `/tmp` is shared and world-writable.
  - *Mitigation:*
    - `mkdir` never follows or truncates an existing entry, a planted link included.
    - An existing entry counts as "already warned" only when it is a directory owned by the effective uid, which
      another local user can't create. So another user can't suppress the warning; a planted entry makes it show on
      every call instead.
    - The name holds the euid and a hash, not the session id or a path.
  - *Residuals:*
    - The agent itself, running as the user, can pre-create the marker and silence one session's warning. The marker
      only ever suppresses a warning, never a decision, and `sdlc doctor` reports the fallback regardless.
    - A pre-F2 OpenCode plugin drops stderr on an allow (`opencode-plugin.ts:86`), so its users see the warning only
      in blocks, the idle log and `doctor`.
  - *Departure from the human's wording:* not *pure shell*. A POSIX `sh` has no hash without a subprocess, a launcher
    written before F2 can't be changed to run one, and the plugin's guard scripts don't read the payload (where the
    session id is). The check therefore runs in the Python process each hook already starts. That keeps "an empty
    marker, test and create, zero extra subprocesses", at one `mkdir` per call, with sha256 only on a machine that
    took the fallback.
  - *Who decides:* the human: **accepted** the departure (the marker made in the running Python process, 2026-12-29).
- ⚠️ **8. Backups hold paths and junk.**
  - *Mitigation:* `engines.bak*` sits in a `0700` directory, is set to `0600`, and is never read or printed; the
    report shows line numbers and reasons only. Moving a link aside never follows it.
  - *Residual:* at most ten backups, then repair refuses and names them.
  - *Who decides:* maintainers.
- ⚠️ **9. Record writes racing.**
  - *Mitigation:* `flock` serializes engine commands, and readers see the old or the new file (rename).
  - *Residual:* a writer outside the lock, such as the human's editor, can lose a concurrent update. Where `fcntl` is
    missing, the writer refuses.
  - *Who decides:* maintainers.
- ⚠️ **10. Pre-F2 launcher hashes versus F3.** R-14 decides "hand-edited" with the recorded hash alone, so F2b ships
  no list of released pre-F2 template hashes; Contract 2's list stays F3's. The `sdlc-launcher: 1` marker lets F3 tell
  F2b launchers apart without one.
  - *Residual:* a pre-F2 launcher with no ledger entry keeps today's "not recorded" refusal.
  - *Who decides:* the architect (decided).
- ⚠️ **11. Availability.**
  - A removed engine, a `hooks.json` and launcher that disagree, or an in-project engine block every guard call of the
    repo (G-FAIL-04, G-FAIL-07), each naming `sdlc repair`. That command runs in the human's terminal, outside the
    hooks.
  - There is deliberately no fallback (Contract 1, *Failure*).
  - *Who decides:* the human (accepted with the intent).
- ⚠️ **12. G-ENV-06 false positives.** An assignment-shaped word in a commit message or heredoc is refused, as for
  G-ENV-02. Reads and greps pass.
  - *Who decides:* maintainers.

## Architecture
```mermaid
flowchart TD
    L["guard call: launcher + event"] --> C{"sdlc-launcher: 1?"}
    C -->|yes| M{"--engine args = constants?"}
    M -->|no| B4["G-FAIL-04 · prompt/stop/idle warn"]
    M -->|yes| X{"recorded python + engine dir present?"}
    X -->|no| B4
    C -->|"no: pre-F2 launcher or plugin"| Z["ZOUJ_SDLC_LIB or plugin lib, else /usr/bin/python3<br/>else python3 on PATH + warning once"]
    X -->|yes| P{"engine inside session project?"}
    Z --> P
    P -->|"yes, not make dev"| B7["G-FAIL-07 · prompt/stop/idle warn"]
    P -->|no| D["core.decide · gate guard (0052 roots)"]
```

**Components.**
- *Templates* (contracts 1, 2 and 4). They carry placeholders, which `projections._codex_hooks()` and
  `_opencode_files()` render. So `desired(harness)` (`projections.py:728-743`) now depends on the running engine, and
  ADR 0008's rules apply to the rendered bytes.
- *A second, machine-local ledger* (contract 15) holds the four engine-bearing files, with the same `Ledger` code
  and a different path.
- *A new `engine_record.py`* holds the record writer, the location and placement checks (5, 6), the confirmation and
  `engine_command`. Only the CLI side imports it, so no hook loads it (the 25 ms budget).
- *`engine_roots.py`*, already imported per call, gains only `location_problem` (7).
- *`human_only.py`* gains G-ENV-06.
- *The adapters* parse `--launcher-version`, and the plugin route detects the fallback (13).
- *Command order.* `run_bind`, `run_unbind`, `cmd_repair` and `cmd_upgrade` run:
  1. location;
  2. placement, with the confirmation;
  3. plan, over both ledgers;
  4. the modified-file refusal;
  5. write the files, the ledgers and `.gitignore`;
  6. the record.
  A failure at the record step exits 1 and names `sdlc repair`. The written launcher runs anyway, because it doesn't
  need the record.

**Data flow.**
- *Binding.* The human's terminal `sdlc bind codex`:
  1. checks the location and placement (5, 6);
  2. renders the launcher and hook items with `sys.executable`, the engine root and the version;
  3. writes them, git-ignored, under the local ledger;
  4. appends the engine to the record under `flock`.
- *A Codex call.* `hooks.json` runs the launcher with `--engine …`. The launcher compares the arguments with its
  constants and runs `engine_py -I`, and the adapter receives `--launcher-version`. `to_call` then computes 0052's
  roots, the record entry included, and checks the location before the core decides.

**Reuse.**
- `projections.atomic_write` (`:85-108`), with a directory fsync added.
- `engine_roots.read_record`, `_entry_problem` and `_too_wide`, so the writer can't write what the reader refuses.
- `core/rules/files.py:_no_project`.
- `lifecycle.show_diff`, `confirm` and `parse`.
- The `.gitignore` append and removal of `init` and `uninstall` (`cli.py:730-739`, `lifecycle.py:1125-1131`).
- G-ENV-02's pattern family.
- `_held` and `agent_may_write`.

**Alternatives considered.**
1. *Commit the launchers* (ADR 0010's assumption). Why not: the human decided against it. It leaks the account name
   and breaks teammates' clones.
2. *A committed launcher reading a git-ignored sidecar* (`.codex/sdlc-engine`). Why not: it adds a read per call, and
   the human's direction 9 asks for fixed constants in the file. `hooks.json` would still have to change to trigger a
   review.
3. *Nested `.codex/.gitignore` and `.opencode/.gitignore` files* in place of root lines. Why not: OpenCode may own a
   `.opencode/.gitignore` already (an unrecorded file the ledger refuses), and init already manages root lines.
4. *`.git/info/exclude`.* Why not: invisible to teammates, who would commit their own copies.
5. *The OpenCode plugin spawns the interpreter itself.* Why not: the exit mapping and checks would be duplicated in
   JavaScript, to save about 1 ms of `sh`.
6. *`hooks.json` names the launcher's sha256.* Why not: the launcher would have to hash itself per call, and the path
   and version are what the human can judge in `/hooks`.
7. *Widen G-ENV-02.* Why not: a different reason and procedure.
8. *Write the warning marker from the shell.* Why not: POSIX `sh` can't hash without a subprocess, and pre-F2
   launchers can't change (flag 7).
9. *The writer in `engine_roots.py`.* Why not: ADR 0011 says readers never write, and the module loads on every call.

**ADRs.** Drafted: [ADR 0012](../../docs/adr/0012-launcher-engine-constants.md), `Proposed`. It covers the launcher
constants block, the `--engine` and `--launcher-version` protocol, and the machine-local files and their ledger, which
amend ADR 0008's single ledger. Updates to ADR 0010 (R-21):
- Contract 1's *Run* rule id becomes `G-FAIL-07`.
- The lifecycle, deprecation and Codex/OpenCode rows say "machine-local, git-ignored".
- It stays `Proposed`.

## Rollout & rollback
- **Flag:** none. The change ships with the next release intent, as 0051 and 0052 did. A repository changes only when
  the human runs `bind`, `repair` or `upgrade` there. The changes everyone sees at once are G-ENV-06, the fallback
  warning, G-FAIL-07 for an in-project plugin, and the Homebrew `toolchain-paths` lines.
- **Order** (the plan's steps, each test-first):
  1. `RepoCase` HOME isolation (16), before anything writes a record.
  2. `engine_record.py` (10, 11).
  3. Location, placement and confirmation (5, 6).
  4. Templates and rendering (1, 2, 4).
  5. The local ledger, `.gitignore` and migration (15).
  6. Adapter arguments (3).
  7. The run-time check and `make dev` (7).
  8. G-ENV-06 (8).
  9. Agent-marker output (9).
  10. `repair`'s stale rewrite and `--force` (12).
  11. The fallback warning and `doctor` (13).
  12. The registry and `toolchain-paths` (14, 6).
  13. Docs (R-21).
- **This repository's own migration:** none needed. It binds no Codex or OpenCode launcher (to be confirmed in the
  plan).
- **Rollback:** `git revert -m 1 <merge commit of the 0053 PR>`. What it leaves on a machine works with the older
  engine:
  - the record's entries (0052 reads them);
  - F2b launchers (older adapters ignore `--launcher-version`, `codex.py:684`, `opencode.py:458`);
  - the backups and markers, which nothing reads.
  One thing an older engine can't do is see the local ledger. Its `repair` treats the four files as unrecorded and
  refuses them, so a user who rolls back runs the newer engine's `sdlc unbind <harness>` first.
- **Metrics to watch:**
  - `scripts/cold-start.py --runs 20` for the plugin's `adapters.claude_code` and an F2b Codex and OpenCode launcher:
    under 25 ms, and within 1 ms of `main`.
  - The 911-decision corpus replays unchanged, apart from G-ENV-06 refusals logged in the plan
    (`tests/test_core_parity.py`).
  - The conformance counts move only by listed differences (`tests/test_conformance.py`).
  - `make check` and `make evals` stay green. Evals scaffold their own project, so the checkout's plugin is outside
    it; the plan verifies that.
  - After release: the audit log's G-FAIL-04, G-FAIL-07 and G-ENV-06 counts, and `doctor`'s `missing on this machine`
    reports.

## Open questions
The human decided questions 1 to 5 on 2026-12-29. Their decisions are folded into R-6, R-7, R-9, R-15 and R-23,
contracts 6, 7, 13 and 15, and flags 1 to 7.
- [x] 1. How does the human first record an engine outside the static toolchain paths? **The same under every
  harness:** only the human's own `sdlc bind` or `sdlc repair` in a terminal records it (contract 6: `record` typed
  at a prompt, never with `--yes`). From an agent it is refused with the exact command (contract 9). Under Codex
  that rests on the placement rule and the `/hooks` review, with flag 1's residual.
- [x] 2. Which directories are static? **Strict:** uv, pyenv and pipx under the account's home, Homebrew's prefixes
  (added to `toolchain-paths`), and system site directories that aren't world- or group-writable. `pip --user` and
  custom user directories go through the human's recording only.
- [x] 3. How does a stateless hook warn once per session? **An empty marker in `/tmp`** keyed by a hash of the session
  id and the route, test-and-create with no extra subprocess (contract 13). It is made with `mkdir` and trusted only
  when owned by the user. It runs in the Python process the hook already starts, not in shell (flag 7 explains the
  departure).
- [x] 4. Are the launchers committed? **No:** the four engine-bearing files are git-ignored and generated locally, and
  recorded in a machine-local ledger. Repos that committed them migrate on the human's next `repair` (contract 15;
  flag 4 names the clone window).
- [x] 5. The agent running `make dev` itself? **A documented known gap** for agent-started sessions. Only the inline
  `ZOUJ_SDLC_DEV=` is refused (G-ENV-06).
- [x] 6. Should R-5's run-time check also refuse an **interpreter** whose real path is inside the session project,
  such as the plugin's `python3` fallback landing on an activated in-repo `.venv/bin/python3`? **Yes** (the human,
  2026-12-29): the same `location_problem` test on `realpath(sys.executable)`, with no I/O; folded into R-5.
- [x] 7. Flag 4's clone window: should the bound harness's committed guidance region tell the agent to stop and ask
  for `sdlc repair` when the launcher is missing on this machine? **Yes** (the human, 2026-12-29): one guidance line,
  a soft control no hook enforces; folded into R-23.

The human also accepted, on 2026-12-29, the two departures from their earlier directions (the typed `record` prompt
of contract 6, with no `--yes` and a refusal without a terminal; the warning marker made in the Python process the
hook already starts, flag 7) and flags 1 to 4 and 6 as documented residuals and trade-offs.
