---
id: 0020
title: Bash guards fail closed on internal errors (F8)
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-11-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-11-26T12:08:23Z
approved-via: cli
approved-sha256: 84dc76e06dd1f121645be7130fb4b79b12f661dcc5902fa643af8a5e963c35b2
---

# Spec: Bash guards fail closed on internal errors (F8)

<!-- State 2 SPECIFICATION. From the approved intent.md (2408020), whose design decisions were settled before
     approval: option (b) with `cat < file` and `list_absent`, Bash 3.2 verified locally in Docker, G-FAIL-05/06.
     risk: medium because the change touches every always-on safety guard; it only adds blocks.
     Amended 2026-11-27 after the S5 verification failed under Bash 3.2: explicit authorization (R-1, C1-C2),
     portable path resolution (R-11 to R-13, C3-C4), AC-1/AC-4/AC-5 extended, AC-6 added. -->

## Summary
Claude Code blocks a PreToolUse call only on exit 2; any other non-zero exit lets the call through. The five
PreToolUse bash guards can end with 1 or 127 on an internal failure, and `glob_match` reads an unreadable pattern
list as "no match" (exit 0). This change makes every unexpected exit of those guards a block (`G-FAIL-05`), makes a
pattern-list read error a block through every caller (`G-FAIL-06`), and makes `fail_closed` report the parser's real
status. A guard now succeeds only through an explicit allow, which closes the Bash 3.2 fatal errors that reach the
EXIT trap as status 0, and `guard-files`/`guard-read` resolve paths with a portable `real_path` instead of GNU
`realpath -m`, failing closed when a path can't be resolved. Every intentional allow and block stays as it is
(intent: Desired outcome).

## Requirements
- **R-1: explicit authorization at the boundary.** In `guard-bash.sh`, `guard-files.sh`, `guard-read.sh`,
  `guard-tests.sh` and `guard-deploy.sh`, directly after `set -euo pipefail` and **before**
  `source "$(dirname "$0")/lib.sh"`, in this order: `_guard_allowed=0`;
  `_guard_allow() { _guard_allowed=1; exit 0; }`; the EXIT trap `_guard_exit`. The trap:
  - keeps status 2 (an intentional block);
  - keeps status 0 **only if `_guard_allowed` is 1**;
  - otherwise prints, to stderr, `BLOCKED [G-FAIL-05] by <hook>: the guard failed internally (exit N), so it fails
    closed.` for a status `N` other than 0 and 2, or `BLOCKED [G-FAIL-05] by <hook>: the guard exited 0 without an
    explicit allow, so it fails closed.` for an unauthorized 0, then
    `Procedure: tell the human; the plugin or its environment is broken (see the error above). (details: \`sdlc why
    G-FAIL-05\`)`, and exits 2;
  - **C1:** every write in the trap is `printf … >&2 || :`, so a closed or broken stderr can't stop it before
    `exit 2`.

  The 8 intentional successes call `_guard_allow`: `guard-bash` ×2, `guard-files` ×1, `guard-read` ×1,
  `guard-tests` ×2, `guard-deploy` ×2. **C2:** no bare `exit 0` and no `exec` in the five guards; `_guard_allow`
  appears only alone on a line or after a `[[ … ]] ||` / `(( … )) ||` test (never after a command that can fail); no
  `source … ||` / `if source …`. The trap is self-contained (it can't call `lib.sh`). No ERR trap anywhere. Not added
  to `engine.sh`, `post-edit-format.sh` or `stop-verify.sh`.
- **R-2: `list_absent <path>`** (new, `hooks/lib.sh`): returns 0 only when the path is not a symlink (`! [[ -L ]]`),
  doesn't exist, and its nearest existing ancestor (walking up with `${d%/*}`) is a searchable directory
  (`[[ -d && -x ]]`); otherwise 1.
- **R-3: `glob_match <rel> <file>`** keeps its output (the matching `<glob> <reason>` line) and its matching loop
  (`while read -r glob rest` with the `#`/blank skip and `[[ "$rel" == $glob ]]`), and changes only its input:
  if `! [[ -e "$file" ]]`, return 1 when `list_absent` says absent, else 2; then `content=$(cat < "$file") || return
  2`; the loop reads `<<<"$content"`. Status contract: **0** match, **1** no match or absent, **2** read error.
- **R-4: `config_match`** returns 0 on a match in `$PLUGIN_ROOT/defaults/<name>`, 2 at once on an error there, and
  only on 1 consults `<root>/.aiops/config/<name>`, returning its status. Written with `|| rc=$?`, safe under `set -e`.
- **R-5: `is_test_path`** returns `config_match`'s status unchanged.
- **R-6: the call sites.** Each of `guard-read.sh` (secret-paths), `guard-files.sh` (secret-paths, protected-paths,
  toolchain-paths), `guard-tests.sh` (test-paths) and `guard-bash.sh` (test-paths, in the test-lock loop) captures the
  status (`rc=0; hit=$(…) || rc=$?`), calls `list_error <hook> <list>` when `rc > 1`, and keeps its existing block
  on `rc == 0`. The `protected-paths` check still runs only when `aiops_enabled`.
- **R-7: `list_error <hook> <list>`** (new, `hooks/lib.sh`): prints
  `BLOCKED [G-FAIL-06] by <hook>: the pattern list '<list>' exists but can't be read, so the guard fails closed.` and
  a `Procedure:` line, then exits 2. Called only at a guard's top level (never inside `$(…)`).
- **R-8: `fail_closed <hook> [status]`**: with a status (the guards pass `$?` from `json_get`), the message says the
  JSON parser failed with that status; 127 (no parser) keeps today's "neither jq nor python3 is installed" wording.
  Exit stays 2, id stays `G-FAIL-02`.
- **R-9: the registry.** `defaults/rules`: `G-FAIL-05 safety every-repo a bash guard failed internally, so it fails
  closed` and `G-FAIL-06 safety every-repo a pattern list can't be read, so the guard fails closed`;
  `defaults/rules.md`: `## G-FAIL-05` and `## G-FAIL-06` with `Why:` and `Instead:` lines in the G-FAIL-03 style.
- **R-10: Bash 3.2.** Every changed line avoids Bash 4+ features (`${var,,}`, associative arrays, `mapfile`,
  `local -n`, `;&`, `${x@Q}`, `{fd}` redirections, negative indices), and never relies on the EXIT trap's `$?` to
  report a fatal shell error (Bash 3.2 reports 0: R-1 handles it by explicit authorization).
- **R-11: `real_path <path>`** (new, `hooks/lib.sh`), the canonical absolute path in the sense of GNU
  `realpath -m`:
  - a relative input is resolved from `$PWD`;
  - final and intermediate symlinks are followed with `readlink` (no options), relative targets from the link's own
    directory, the whole path re-walked after each link, at most 40 links;
  - the existing part is resolved physically (`cd -P -- <dir> && pwd -P`; an existing file through its directory),
    so `..` crossing existing components follows the filesystem, not the text;
  - a missing tail is kept and normalised lexically (`.`, `..`), only below an existing **searchable directory**;
  - the result is printed on one line; status 0.
  - **Failures** return 1, print nothing on stdout, and print `zouj-ai-sdlc: can't resolve '<path>': <reason>` on
    stderr (**C4**), with `<reason>` one of: `too many levels of symbolic links` (a loop); `'<dir>' is not a
    searchable directory` (a non-directory or unsearchable parent above a missing tail); `the path contains a
    newline`; `a symlink target contains a newline` or `a symlink target is empty` (**C3**: never a truncated or
    altered path); `readlink failed`; `cd failed`.
- **R-12: the call sites.** In `guard-files.sh`: `plugin_real=$(real_path "$PLUGIN_ROOT")`,
  `root_real=$(real_path "$root")`, `path_real=$(cd "$root" && real_path "$path")`,
  `home_real=$(real_path "$HOME")`, and each writable PATH directory resolved with `real_path` **before** the
  comparison (never inside `[[ … ]]`). In `guard-read.sh`: `real=$(cd "$root" && real_path "$v")`. All are plain
  assignments under `set -e`, so a failure ends the guard and the trap turns it into `G-FAIL-05` after the
  `can't resolve` line. No fallback to the unresolved path; no `realpath` call remains in `hooks/`.
- **R-13: no new dependency.** No Python and no GNU-only tool in the Edit/Write or Read guards for path resolution:
  `real_path` uses bash 3.2 builtins and `readlink` (GNU, BusyBox, macOS).

- **Non-functional:** no new dependency (`cat` and `readlink` are on every supported platform; R-13); one extra
  `cat` per consulted list; `make check`
  green; CHANGELOG `[Unreleased]` entry; no README/CHANGELOG claim of macOS compatibility for this change.

## Acceptance criteria
- **AC-1**: Given a PreToolUse bash guard and an injected internal failure (a command exiting 1 or 127, `set -u`; a
  missing, unreadable or syntactically broken `lib.sh`; a sourced `lib.sh` that runs `exit 0`; a bare `exit 0`; any
  exit that didn't go through `_guard_allow`, including the fatal errors Bash 3.2 reports to the EXIT trap as
  status 0), when it runs, then it exits 2 and stderr names `G-FAIL-05` and the guard (and the original status where
  the shell provides one), also when stderr is closed. An allow inside a subshell, a command substitution or a
  pipeline doesn't authorize the guard, and an allow flag preset in the environment is ignored. An intentional
  `_guard_allow` exits 0 and an intentional block exits 2, unchanged (E1, E2, E5, E6, S5 investigation).
- **AC-2**: Given a pattern list (`defaults/*` or `.aiops/config/*`) that exists but can't be read (can't be opened,
  is a directory, or the read fails after the open), or whose path can't be resolved (an unsearchable or
  non-directory ancestor, a dangling symlink, a symlink loop), when any caller consults it, then the guard exits 2
  with `G-FAIL-06`, and no caller reads that error as a normal non-match (`config_match` doesn't fall through; each
  call site of R-6 fails closed; tests drive an error through every one of them). Given a genuinely absent optional
  list, or a readable empty one, behaviour is unchanged (E3).
- **AC-3**: Given a JSON parser that fails, when `fail_closed` runs, then the message includes the parser's exit
  status (E4) and the exit is still 2.
- **AC-4**: Given the existing test suite, then every intentional exit 0 and 2 is unchanged; a structure test shows,
  in all five guards, `_guard_allowed=0`, `_guard_allow` and the EXIT trap before `source`, no bare `exit 0`, no
  `exec`, `_guard_allow` only alone or after a `[[ … ]] ||` / `(( … )) ||` test, no ERR trap, and no `realpath` in
  `hooks/`; matching on the shipped `defaults/` lists is identical to today's, except that a last line without a final
  newline is now matched.
- **AC-5**: Given the change, then `make check` and `make validate` pass, and the five guards and `lib.sh` pass
  `bash -n` and the E1-E6, read-error, baseline, explicit-allow and path-resolution scenarios under Bash 3.2, run
  locally in Docker (`bash:3.2`) as a non-root user, and under bash 5.3.
- **AC-6**: Given a system whose `realpath` rejects `-m`, or that has no `realpath`, then `guard-files` and
  `guard-read` make the same decisions as with GNU `realpath -m` for existing files and directories, `..` (resolved
  physically where it crosses existing components), intermediate and final symlinks, symlink chains, relative and
  absolute targets, dangling links (also with missing parents), symlinks out of the repository, missing tails, and
  names with spaces or glob characters. A symlink loop, a non-directory or unsearchable parent above a missing tail,
  or a newline in the path or in a symlink target blocks with `G-FAIL-05` after a `can't resolve` message. No
  resolution failure falls back to the unresolved path.

## Data model
None (no changes)

## API contracts
The hook contract with Claude Code (exit status and stderr), per guard:
- exit **0**: allow (unchanged cases only) [AC-4];
- exit **2** + `BLOCKED [<id>] by <hook>: <reason>` + `Procedure: <steps> (details: \`sdlc why <id>\`)`: block. New ids:
  `G-FAIL-05` (internal failure, the original status in the reason) [AC-1], `G-FAIL-06` (unreadable list, the list
  name in the reason) [AC-2]; `G-FAIL-02`'s reason now carries the parser status [AC-3];
- any other status, and an exit 0 without `_guard_allow`: no longer reachable from these five guards; they become
  exit 2 with `G-FAIL-05` [AC-1].

Internal `lib.sh` contract: `glob_match`/`config_match`/`is_test_path` return 0 match · 1 none or absent · 2 read
error [AC-2]. `real_path` prints one canonical path and returns 0, or prints nothing, writes `zouj-ai-sdlc: can't
resolve '<path>': <reason>` to stderr and returns 1 [AC-6].

## Security & data-leak flags
- ⚠️ **More blocks in a broken environment:** a path that can't be resolved, an unreadable list or a damaged plugin now blocks
  every Bash/Edit/Read call instead of silently allowing it. Intended (fail closed); the messages name the cause and
  `sdlc why G-FAIL-05/06` explains the fix. (zoujagger)
- ⚠️ **Not covered by this change:** a hook script that can't start or times out (E7) still lets the call through;
  only `onFailure: "block"` can cover it, investigated separately. (zoujagger)
- ⚠️ **macOS unverified:** the design relies on POSIX `cat` exit status; Linux GNU and BusyBox `cat` are verified,
  BSD `cat` and macOS `/bin/bash` are not (intent: Read-error detection). (zoujagger)
- ⚠️ **Residual "absent" misreads:** a `stat` failure under searchable ancestors (`ENAMETOOLONG`, filesystem faults)
  still reads as absent; the here-string temp-file failure before bash 5.1 is covered by the earlier `json_get`
  failing first except for a transient fault. Accepted. (zoujagger)
- ⚠️ **Bash 3.2's status-0 fatal exits:** covered by explicit authorization (R-1). A future success path that forgets
  `_guard_allow` blocks (fail closed); the structure test of AC-4 catches it. (zoujagger)
- ⚠️ **Time of check vs time of use:** the hook resolves and checks the path; Claude Code performs the call afterwards,
  and a concurrent process (for example a background command) can swap a symlink or a parent in between. No hook can
  close this; it is the same with GNU `realpath`. Documented, not tested (a timing test would be flaky). (zoujagger)
- ⚠️ **Signals:** SIGKILL and a hook timeout can't be trapped, and SIGTERM ends the guard with 143 even though the
  trap runs; Claude Code then lets the call through. Same residual as E7. (zoujagger)
- ⚠️ **Not exhaustive:** the path cases are the ones listed in AC-6 and tested on Linux (GNU and BusyBox tools);
  macOS's `readlink`, `cat` and `/bin/bash` are not run. (zoujagger)
- **Out of scope, recorded for a future intent (W17):** `guard-files` checks `secret-paths` and `protected-paths`
  against the unresolved relative path, so a Write through a repo symlink to a secret or protected file isn't blocked
  by them. Exists today; unchanged by 0020. (zoujagger)
- No secret is printed: messages name the hook, the status, the list name or the unresolvable path, never file
  contents.

## Architecture
```mermaid
flowchart TD
  T["_guard_allowed=0 · _guard_allow · EXIT trap (before source)"] --> S["source lib.sh"]
  S --> G["guard checks"]
  G -->|"real_path"| P["resolved path, or 'can't resolve' → exit 1"]
  P --> G
  G -->|"config_match / is_test_path"| M["glob_match: absent→1 · read error→2 · match→0"]
  M -->|"rc 2"| E["list_error: G-FAIL-06, exit 2"]
  M -->|"rc 0"| B["existing block, exit 2"]
  G -->|"status ≠ 0/2, or 0 without _guard_allow"| T2["trap: G-FAIL-05, exit 2"]
  G -->|"_guard_allow, or a block (2)"| X(["unchanged"])
```
- **Files:** the five guards (the flag, `_guard_allow` and the trap; `_guard_allow` at 8 sites; call-site rewrites in
  four), `hooks/lib.sh` (`list_absent`, `glob_match`, `config_match`, `is_test_path`, `list_error`, `fail_closed`,
  `real_path`), `guard-files.sh`/`guard-read.sh` (the `real_path` call sites), `defaults/rules`, `defaults/rules.md`,
  `tests/test_shell_hooks.py`, `CHANGELOG.md`. Possibly `docs/enforcement.md` (the fail-closed paragraph).
- **Why an EXIT trap, not ERR:** measured in the F8 investigation, an ERR trap misses `set -u`, a failed `source` and
  failures inside functions without `-E`; an EXIT trap set before `source` sees every status at the boundary.
- **Why `cat < file`:** the only reader that reports an open failure and a read failure after the open, the same in
  Bash 5.3 and 3.2, with no option parsing (intent: Read-error detection).
- **Why explicit authorization:** the S5 investigation showed that under Bash 3.2 the EXIT trap sees 0 after a failed
  `source`, a syntax error or `set -u`, and that `source … ||` / `if source …` can't catch them (and, under bash 5.3,
  turn `set -e` off inside the sourced file). Only "0 counts when the guard said so" holds in both versions.
- **Why `real_path` in bash, not Python:** `os.path.realpath` resolves a loop or an inaccessible path as plain text
  without an error, Python isn't guaranteed (macOS's `/usr/bin/python3` is a stub until the Command Line Tools are
  installed; it isn't in the `bash:3.2` image), and it would add a Python start to every Edit/Write.
- **Not taken:** an upfront readability check only (misses read-after-open errors); `onFailure: "block"` (separate
  intent); a guard rewrite; a `trap … TERM` (only affects SIGTERM from other sources than Claude Code's timeout).

## Rollout & rollback
- **Rollout:** ships in the next release; no configuration or scaffold change, so `sdlc upgrade` has nothing new to
  write. A user whose environment was silently failing open will start seeing `G-FAIL-05/06` blocks.
- **Rollback:** revert the PR; nothing persistent changes.
- **Watch:** `G-FAIL-05/06` reports in issues (`sdlc feedback`).

## Open questions
None. The intent's questions were settled before its approval.
