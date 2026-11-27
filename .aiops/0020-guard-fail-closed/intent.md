---
id: 0020
title: Bash guards fail closed on internal errors (F8)
status: Approved
owner: zoujagger
initiator: zoujagger
source: F8 of the 2026-11-26 reliability audit, confirmed by the F8 investigation (experiments E1-E7 on isolated copies of the hooks)
created: 2026-11-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-11-26T12:03:45Z
approved-via: cli
approved-sha256: a99938c3eedec401769a915e27b3600581a6729e84362d66a96d3d25086c0539
---

# Intent: Bash guards fail closed on internal errors (F8)

<!-- State 1 BRAINSTORMING. Scope given by zoujagger (2026-11-26); the scope check passed: one workflow (the
     PreToolUse bash guards' error handling), 4 outcomes. Design decisions recorded by zoujagger on 2026-11-26:
     option (b) for read errors, Bash 3.2 as the target, G-FAIL-05/06. Unknowns go in Open questions, never
     invented. approved-* fields are stamped by the human approval; agents never write them. -->

## Problem
Claude Code blocks a PreToolUse call only on **exit 2**; any other non-zero exit is a "non-blocking error" and the
tool call **goes ahead** (https://code.claude.com/docs/en/hooks, "Exit code output"). The five PreToolUse bash
guards (`hooks/guard-bash.sh`, `guard-files.sh`, `guard-read.sh`, `guard-tests.sh`, `guard-deploy.sh`) run under
`set -euo pipefail` with no trap, so an unexpected internal failure leaves them with the failing command's status.
`hooks/engine.sh` already maps such exits to 2; the bash guards don't.

Evidence (the F8 investigation, run on temporary copies, repository untouched):

| # | Injected fault | Guard | Exit today |
|---|---|---|---|
| E1 | `tr` exits 1 in `c=$(… \| tr …)` | guard-bash, `rm -rf /` | 1: allowed |
| E2 | `realpath` exits 127 | guard-files, write `~/.bashrc` | 127: allowed |
| E3 | `defaults/secret-paths` unreadable | guard-read (read `.env`), guard-files (write `.env`) | **0: allowed silently** |
| E4 | `jq` exits 5 | guard-bash | 2 (blocked), but the message says "neither jq nor python3 is installed" |
| E5 | `lib.sh` missing | guard-bash (all five source it) | 1: allowed |
| E6 | `HOME` unset (`set -u`) | guard-files, write `~/.bashrc` | 1: allowed |

E3's root cause: `lib.sh` `glob_match` returns 1 both for "no match" and for "the list couldn't be read"
(`done < "$file"` fails), and every caller (`config_match`, `is_test_path`, the guards' `if hit=$(…)`) runs in a
conditional context where `set -e` is suspended; even an `exit 2` there would read as "no match".

**Found during the S5 verification (2026-11-26) and its investigation (2026-11-27)**, on temporary copies and
throwaway containers, repository untouched:
- **Bash 3.2 reports fatal shell errors to the EXIT trap as status 0**: a missing, unreadable or syntactically
  broken `lib.sh`, an unset variable (`set -u`), a syntax error. The S1 trap keeps 0, so the call goes ahead.
  `source … ||` and `if source …` don't help: Bash 3.2 exits before the branch runs.
- **With stderr closed**, the committed S1 trap under Bash 3.2 ends with 1 (its own `printf >&2` fails under
  `set -e`), so a block becomes an allow.
- **`guard-files` depends on GNU `realpath -m`**, which BusyBox rejects (and, to our knowledge, macOS's `realpath`
  too): there every Edit/Write failed open before 0020 and is blocked by `G-FAIL-05` after S1. Its PATH-directory
  check silently never matches when `realpath` fails, and `path_real` and `guard-read`'s symlink check fall back to
  the unresolved path.

## Desired outcome
- **Unexpected exits become blocks; only an explicit allow succeeds.** In each of the five PreToolUse bash guards,
  any exit other than an intentional block (2) reaches Claude Code as exit 2 with `G-FAIL-05`, the guard and the
  original status, unless the guard explicitly allowed the call through `_guard_allow`. This covers the fatal shell
  errors that Bash 3.2 reports to the EXIT trap as status 0 (a missing, unreadable or broken `lib.sh`, an unset
  variable, a syntax error) and a closed stderr. The flag, `_guard_allow` and the trap are installed before `lib.sh`
  is sourced.
- **A read failure is never a non-match.** `glob_match` tells a normal non-match from a genuine read error by a
  distinct non-zero status, and every caller, direct or indirect, propagates that error and fails closed. A pattern
  list that is absent keeps today's meaning (no rule). An upfront readability check alone isn't enough.
- **Paths resolve the same way everywhere, or the guard blocks.** `guard-files` and `guard-read` resolve paths with a
  shared `real_path` (Bash 3.2; `cd -P`, `pwd -P` and `readlink`; no GNU coreutils, no Python), so a system whose
  `realpath` lacks `-m` (BusyBox, macOS) gets the same decisions. A path that can't be resolved blocks; an
  unresolved path is never used as a fallback.
- **`fail_closed` tells the truth:** its message reports the parser's real exit status instead of always saying no
  parser is installed.
- **Nothing else moves:** every existing intentional exit 0 and exit 2, every rule and every message outside this
  remediation stay as they are, and the reproduced failures E1-E6 are covered by tests.

## Proposed acceptance criteria (for the spec)
- **AC-1** Given a PreToolUse bash guard and an injected internal failure (a command exiting 1 or 127, `set -u`; a
  missing, unreadable or syntactically broken `lib.sh`; a sourced `lib.sh` that runs `exit 0`; a bare `exit 0`; any
  exit that didn't go through `_guard_allow`, including the fatal errors Bash 3.2 reports to the EXIT trap as
  status 0), when it runs, then it exits 2 and stderr names `G-FAIL-05` and the guard (and the original status where
  the shell provides one), also when stderr is closed. An allow inside a subshell, a command substitution or a
  pipeline doesn't authorize the guard, and an allow flag preset in the environment is ignored. An intentional
  `_guard_allow` exits 0 and an intentional block exits 2, unchanged (E1, E2, E5, E6, S5 investigation).
- **AC-2** Given a pattern list (`defaults/*` or `.aiops/config/*`) that exists but can't be read (it can't be opened,
  it is a directory, or the read fails after the open), or whose path can't be resolved (an unsearchable or
  non-directory ancestor, a dangling symlink, a symlink loop), when any caller consults it, then the guard exits 2
  with `G-FAIL-06`, and no caller interprets that error as a normal non-match: `config_match` doesn't fall through to
  its second list, and each call site in the table below fails closed; tests drive a read error through every one of
  them. Given a genuinely absent optional list, or a readable empty one, behaviour is unchanged (E3).
- **AC-3** Given a JSON parser that fails, when `fail_closed` runs, then the message includes the parser's exit
  status (E4) and the exit is still 2.
- **AC-4** Given the existing test suite, then every intentional exit 0 and 2 is unchanged; a structure test shows,
  in all five guards, `_guard_allowed=0`, `_guard_allow` and the EXIT trap before `source`, no bare `exit 0`, no
  `exec`, `_guard_allow` only alone or after a `[[ … ]] ||` / `(( … )) ||` test, no ERR trap, and no `realpath` in
  `hooks/`; matching on the shipped
  `defaults/` lists is identical to today's, except that a last line without a final newline is now matched like any
  other (today it is silently ignored: see Read-error detection).
- **AC-5** `make check` and `make validate` pass, and the five guards and `lib.sh` pass a syntax check (`bash -n`)
  and the E1-E6, read-error, baseline, explicit-allow and path-resolution scenarios under **Bash 3.2**, run locally in
  Docker as a non-root user during this intent's verification, and under bash 5.3.
- **AC-6** Given a system whose `realpath` rejects `-m`, or that has no `realpath`, then `guard-files` and
  `guard-read` make the same decisions as with GNU `realpath -m` for existing files and directories, `..` (resolved
  physically where it crosses existing components), intermediate and final symlinks, symlink chains, relative and
  absolute targets, dangling links (also with missing parents), symlinks out of the repository, missing tails, and
  names with spaces or glob characters. A symlink loop, a non-directory or unsearchable parent above a missing tail,
  or a newline in the path or in a symlink target blocks with `G-FAIL-05` after a `can't resolve` message. No
  resolution failure falls back to the unresolved path.

**Read-error detection (decided 2026-11-26, from experiments on temporary fixtures, repository untouched).**
`glob_match` keeps its interface (print the matching line, return 0) and its matching loop, and changes only how it
reads the list:

```bash
if ! [[ -e "$file" ]]; then              # stat failed: absent, or an error that only looks like absence
  list_absent "$file" && return 1        # genuinely absent: no rules, as today
  return 2                               # inaccessible or invalid path
fi
content=$(cat < "$file") || return 2     # can't open, a directory, or a read error after the open
while read -r glob rest; do …unchanged… done <<<"$content"
return 1                                 # read fine, no pattern matched
```

`[[ -e ]]` alone is not enough: it is false whenever `stat` fails, for any reason. A new `lib.sh` helper,
`list_absent`, calls a path absent only when it isn't a symlink (`! [[ -L ]]`) and its **nearest existing ancestor
is a searchable directory** (`[[ -d && -x ]]`), walking up with `${d%/*}`, which works in Bash 3.2. Verified on
temporary fixtures under bash 5.3.9 and Bash 3.2.57 (non-root):

| Path condition | `[[ -e ]]` today | Proposed |
|---|---|---|
| absent file in an existing `.aiops/config/` | absent | **1** absent |
| no `.aiops/config/`, or no `.aiops/` at all | absent | **1** absent |
| `.aiops/` not searchable (mode 000) | absent (**fail open**) | **2** |
| an ancestor is a regular file (ENOTDIR) | absent (**fail open**) | **2** |
| the list is a dangling symlink | absent (**fail open**) | **2** |
| the list is a symlink loop | absent (**fail open**) | **2** |
| the list is a directory, or mode 000 | exists | **2** (from `cat`) |
| a readable list | exists | **0**/**1** (match or not) |

Remaining limit: an error that makes `stat` fail while every ancestor is a searchable directory (`ENAMETOOLONG`, a
filesystem fault) still reads as absent. The lists live at short fixed paths (`$PLUGIN_ROOT/defaults/<name>`,
`<root>/.aiops/config/<name>`), so this is accepted and documented.

Status contract: **0** match · **1** read, no match (or the list is absent) · **2** genuine read error. Results of
the comparison, identical under bash 5.3.9 and **Bash 3.2.57** (Docker image `bash:3.2`, run as uid 65534):

| Case | Today's loop | `{ loop; } < file \|\| return 2` | `$(< file)` | **`$(cat -- file)`** (measured; the decision is `cat < file`, below) |
|---|---|---|---|---|
| absent file | 1 | 1 | 1 | **1** |
| empty file | 1 | 1 | 1 | **1** |
| can't open (mode 000) | **1** (fail open) | 2 | 2 | **2** |
| directory at the path | 1 | 1 | 1 on 5.3, 2 on 3.2 | **2** |
| read error after the open (`/proc/self/mem`, EIO) | **1** (fail open) | **1** (missed) | 1 on 5.3, 2 on 3.2 | **2** |
| last line without newline | **1** (pattern ignored) | 1 | 0 | **0** |
| spaces, tab-led line, `*`, `[ab]`, `\`, `#` comment, CRLF | same | same | same | **same** |
| 21 paths × 4 shipped `defaults/` lists (84 checks) | — | — | — | **0 differences from today** |

- **Why `cat`:** it is the only reader whose exit status reports both an open failure and a read failure after the
  open, the same way on both Bash versions. `{ …; } < file` detects only the open. `$(< file)` differs between Bash
  versions. The guards already run `cat` (`input=$(cat)`), so no new dependency.
- **`cat < "$file"`, not `cat -- "$file"`:** the shell opens the file and `cat` reads standard input, so no
  operand or option parsing is involved and the question of whether BSD `cat` honours `--` doesn't arise. (BSD `cat`
  parses options with `getopt(3)`, which treats `--` as the end of options, but that hasn't been run here.) The open
  failure is the redirection's, and `$(cat < f)` returns 1 for it in both Bash versions. A read error after the open
  is `cat`'s: verified with a directory (open succeeds, `read` fails with EISDIR) → 1 in both versions. The
  `/proc/self/mem` vector used above is not valid with a redirection, because the descriptor then points at a memory
  image that `exec` has replaced, and it reads as EOF. The tests use the directory vector instead.
- **What command substitution changes:** trailing newlines are dropped, but blank lines are already skipped. The
  here-string adds one newline, which is why a final line without a newline now counts. That is a behaviour change,
  but it only adds matches: today such a pattern is silently ignored, a small fail-open of its own. NUL bytes are
  dropped (bash 4.4+ warns on stderr), and pattern lists are text. Spaces, tabs, glob characters, backslashes,
  comments and CR are unchanged, because the loop and `read -r` are unchanged.
- **A directory or other non-regular file at a list's path** was "absent" (`[[ -f ]]`) and becomes a read error
  (`[[ -e ]]`, then `cat` fails): fail closed. A dangling symlink stays absent.
- **Limits:** the here-string uses a temp file before bash 5.1. If that fails, the loop doesn't run and the result
  reads as "no match". The same guard has already read its JSON input through a here-string (`json_get <<<`), which
  would fail first and close the guard (`fail_closed`), so only a transient failure between the two remains; this is
  accepted and documented.
- **macOS is not verified.** Only GNU (host) and BusyBox (container) `cat` were run, under Linux. The design relies
  on POSIX: `cat` exits > 0 when an error occurs. Required before claiming macOS portability: on a macOS machine,
  with `/bin/bash` 3.2 and `/bin/cat`, run the E1-E6, read-error (mode 000, directory, unsearchable parent, dangling
  link) and baseline scenarios. Until then the README and CHANGELOG don't claim macOS compatibility for this
  change.

**Propagation.** No `exit` inside `$(…)` (it would end only the subshell). Every layer passes the status on and only
the guard's top level exits:
- `config_match`: `rc=0; glob_match … defaults/<list> || rc=$?`; `0` returns 0, `>1` returns 2 at once, and only `1`
  falls through to `.aiops/config/<list>`, whose status it returns. Today's `a || b` would hide an error in `a`.
- `is_test_path`: returns `config_match`'s status unchanged.
- Each guard call site: `rc=0; hit=$(config_match …) || rc=$?` (or `is_test_path … || rc=$?`), then
  `(( rc > 1 )) && list_error <hook> <list>`, then the existing `(( rc == 0 )) && block …`. A new `lib.sh` helper,
  `list_error`, prints `BLOCKED [G-FAIL-06] by <hook>: the pattern list <list> can't be read` with a `Procedure:` line
  and exits 2. These forms are safe under `set -e` (`||` and `&&` lists) and valid in Bash 3.2.
- The boundary normaliser (`G-FAIL-05`) keeps exit 2, so the two mechanisms don't interfere.

**Callers to cover** (verified with grep on 2026-11-26; `guard-deploy.sh` uses none of them):

| Caller | Where | List |
|---|---|---|
| `config_match` | `hooks/lib.sh:81`: `glob_match <defaults> \|\| glob_match <.aiops/config>`; today an error on the first list falls through to the second | any |
| `is_test_path` | `hooks/lib.sh:91`, through `config_match` | `test-paths` |
| `guard-read.sh:35` | `if hit=$(config_match …)` | `secret-paths` |
| `guard-files.sh:17` | `if hit=$(config_match …)` | `secret-paths` |
| `guard-files.sh:20` | `if aiops_enabled … && hit=$(config_match …)` | `protected-paths` |
| `guard-files.sh:36` | `if hit=$(config_match …)` | `toolchain-paths` |
| `guard-tests.sh:22` | `if is_test_path …` | `test-paths` |
| `guard-bash.sh:86` | `if [[ -n "$tok" ]] && is_test_path …` | `test-paths` |

Each `if hit=$(…)` / `if is_test_path …` site treats every non-zero status as false, so each one changes to an
explicit status check.

**Test scenarios:** E1-E6 on temporary copies of the hooks with stubs first on `PATH` (as in the investigation);
the four baselines (B1 `rm -rf /`, B2 write `~/.bashrc`, B3 read `.env`, B4 write `.env`) still exit 2; a normal
allowed call still exits 0; the trap-placement and no-ERR-trap structure test for all five guards; a read error
(an existing but unreadable list, in `defaults/` and in `.aiops/config/`) driven through each caller in the table
above, each expecting exit 2 and `G-FAIL-06`; an absent `.aiops/config/<list>` still behaving as today; the same
scenarios under Bash 3.2.

**Files expected to change:** `hooks/guard-bash.sh`, `hooks/guard-files.sh`, `hooks/guard-read.sh`,
`hooks/guard-tests.sh`, `hooks/guard-deploy.sh`, `hooks/lib.sh`, `defaults/rules` and `defaults/rules.md`
(`G-FAIL-05`, `G-FAIL-06`),
`tests/test_shell_hooks.py` (and `tests/test_rules.py` if the registry test needs the id), `CHANGELOG.md`,
possibly `docs/enforcement.md`.

## Users & systems affected
- **Users:** everyone with the plugin installed, in every repo (the safety guards are always on); a broken
  environment now blocks loudly instead of allowing silently.
- **Systems:** the five PreToolUse bash guards and `hooks/lib.sh`; `defaults/rules`. Not `engine.sh` (already fails
  closed), `post-edit-format.sh` (non-blocking by design) or `stop-verify.sh` (exit 2 is its own signal).

## Constraints
- **No global ERR trap**: the investigation showed it misses failures in functions (without `-E`), `set -u` and a
  failed `source`.
- **No `onFailure: "block"`** in `hooks/hooks.json` in this change; its plugin support and minimum Claude Code
  version are investigated separately.
- **No broad refactor** of the guards; no rule weakened to make a test pass.
- **Test-first** (CLAUDE.md rule 2): the failing cases land in `tests/` before `hooks/` changes, and every block
  message states the reason and the procedure.
- **Bash 3.2 compatibility target** for every changed line (no `${var,,}`, associative arrays, `mapfile`,
  `local -n`, `;&`, `${x@Q}`, negative array indices or other 4.x+ features). Validated by a syntax check and the
  scenarios under a real Bash 3.2. This environment has only bash 5.3.9; Docker is available, so the plan can use a
  Bash 3.2 container image. If no Bash 3.2 can run, that validation stays an open item and compatibility is not
  claimed.
- **Rule ids:** `G-FAIL-05` (a guard failed internally: exit other than 0 or 2 at the boundary) and `G-FAIL-06` (a
  pattern list exists but can't be read). Checked against `defaults/rules` on 2026-11-26: `G-FAIL-01`..`04` exist,
  05 and 06 are unused and never retired. Same class and stage as `G-FAIL-02`/`03` (`safety every-repo`), with a
  `## G-FAIL-05` / `## G-FAIL-06` entry in `defaults/rules.md` (Why / Instead), and messages in the form
  `BLOCKED [<id>] by <hook>: …` plus `Procedure: …` (CLAUDE.md rule 2), kept in sync by `tests/test_rules.py`.
- **Successful termination requires `_guard_allow`** (added 2026-11-27): each guard starts with `_guard_allowed=0`;
  no bare `exit 0` remains in the five guards; the trap's own writes can't fail (`printf … >&2 || :`); no
  `source … ||` or `if source …` (Bash 3.2 exits before the branch runs).
- **No Python and no GNU coreutils** for path resolution in the Edit/Write and Read guards, and **no unresolved-path
  fallback** (added 2026-11-27).

## Out of scope
- `onFailure: "block"` and hook timeouts (separate investigation); a missing or non-executable hook script (E7),
  which only that setting can cover.
- The other audit findings (F1-F7, F9-F16).
- A Bash 3.2 job in CI (`.github/workflows/ci.yml`): a separate intent if wanted.
- `engine.sh`, `post-edit-format.sh`, `stop-verify.sh`.
- **W17 (found 2026-11-27, for a future intent):** `guard-files` checks `secret-paths` and `protected-paths` against
  the unresolved relative path, so a Write through a repo symlink to a secret or protected file (`docs/x.md →
  ../.env`) isn't blocked by them. This exists today and is unchanged by 0020; `guard-read` does check the resolved
  path.
- **Signals and time of use:** a guard killed by SIGKILL, or by a timeout, or ended by SIGTERM (status 143) lets the
  call through, like E7; and a path swapped between the hook's check and the tool's execution (time of check vs time
  of use) can't be caught by any hook. Both exist today with GNU `realpath` too.

## Open questions
- [x] **Read failure vs non-match:** option (b), decided by zoujagger (2026-11-26): a distinct status from
  `glob_match`, propagated and handled by every caller; not an upfront check alone.
- [x] **Bash minimum:** 3.2, decided by zoujagger (2026-11-26), validated as in Constraints.
- [x] **Rule ids:** `G-FAIL-05` and `G-FAIL-06`, decided by zoujagger (2026-11-26), checked for collisions.
- [x] **The status value and its detection:** `2`, detected by `content=$(cat < "$file") || return 2` before the
  unchanged loop, as in Read-error detection (decided 2026-11-26 after the experiments).
- [x] **Where Bash 3.2 is verified:** locally, in this intent's implementation and verification steps, with the
  `bash:3.2` Docker image run as a non-root user (decided by zoujagger, 2026-11-26). `.github/workflows/ci.yml` is
  out of scope; CI integration, if wanted, is a separate intent.
