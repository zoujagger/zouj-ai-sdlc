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
     risk: medium because the change touches every always-on safety guard; it only adds blocks. -->

## Summary
Claude Code blocks a PreToolUse call only on exit 2; any other non-zero exit lets the call through. The five
PreToolUse bash guards can end with 1 or 127 on an internal failure, and `glob_match` reads an unreadable pattern
list as "no match" (exit 0). This change makes every unexpected exit of those guards a block (`G-FAIL-05`), makes a
pattern-list read error a block through every caller (`G-FAIL-06`), and makes `fail_closed` report the parser's real
status. Every intentional allow and block stays as it is (intent: Desired outcome).

## Requirements
- **R-1: the boundary normaliser.** In `guard-bash.sh`, `guard-files.sh`, `guard-read.sh`, `guard-tests.sh` and
  `guard-deploy.sh`, directly after `set -euo pipefail` and **before** `source "$(dirname "$0")/lib.sh"`, one EXIT
  trap: it keeps status 0 and 2; any other status `N` prints
  `BLOCKED [G-FAIL-05] by <hook>: the guard failed internally (exit N), so it fails closed.` and a `Procedure:` line
  to stderr, then exits 2. It is self-contained (it can't call `lib.sh`, which may be what failed). No ERR trap
  anywhere. Not added to `engine.sh`, `post-edit-format.sh` or `stop-verify.sh`.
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
  `local -n`, `;&`, `${x@Q}`, `{fd}` redirections, negative indices).
- **Non-functional:** no new dependency (`cat` is already used); one extra `cat` per consulted list; `make check`
  green; CHANGELOG `[Unreleased]` entry; no README/CHANGELOG claim of macOS compatibility for this change.

## Acceptance criteria
- **AC-1**: Given a PreToolUse bash guard and an injected internal failure (a command exiting 1 or 127, `set -u`, a
  missing `lib.sh`), when it runs, then it exits 2 and stderr names `G-FAIL-05`, the guard and the original status
  (E1, E2, E5, E6).
- **AC-2**: Given a pattern list (`defaults/*` or `.aiops/config/*`) that exists but can't be read (can't be opened,
  is a directory, or the read fails after the open), or whose path can't be resolved (an unsearchable or
  non-directory ancestor, a dangling symlink, a symlink loop), when any caller consults it, then the guard exits 2
  with `G-FAIL-06`, and no caller reads that error as a normal non-match (`config_match` doesn't fall through; each
  call site of R-6 fails closed; tests drive an error through every one of them). Given a genuinely absent optional
  list, or a readable empty one, behaviour is unchanged (E3).
- **AC-3**: Given a JSON parser that fails, when `fail_closed` runs, then the message includes the parser's exit
  status (E4) and the exit is still 2.
- **AC-4**: Given the existing test suite, then every intentional exit 0 and 2 is unchanged; a structure test shows
  the normaliser set before `source` in all five guards and no ERR trap; matching on the shipped `defaults/` lists is
  identical to today's, except that a last line without a final newline is now matched.
- **AC-5**: Given the change, then `make check` passes, and the five guards and `lib.sh` pass `bash -n` and the E1-E6,
  read-error and baseline scenarios under Bash 3.2, run locally in Docker (`bash:3.2`) as a non-root user.

## Data model
None (no changes)

## API contracts
The hook contract with Claude Code (exit status and stderr), per guard:
- exit **0**: allow (unchanged cases only) [AC-4];
- exit **2** + `BLOCKED [<id>] by <hook>: <reason>` + `Procedure: <steps> (details: \`sdlc why <id>\`)`: block. New ids:
  `G-FAIL-05` (internal failure, the original status in the reason) [AC-1], `G-FAIL-06` (unreadable list, the list
  name in the reason) [AC-2]; `G-FAIL-02`'s reason now carries the parser status [AC-3];
- any other status: no longer reachable from these five guards [AC-1].

Internal `lib.sh` contract: `glob_match`/`config_match`/`is_test_path` return 0 match · 1 none or absent · 2 read
error [AC-2].

## Security & data-leak flags
- ⚠️ **More blocks in a broken environment:** a missing `realpath`, an unreadable list or a damaged plugin now blocks
  every Bash/Edit/Read call instead of silently allowing it. Intended (fail closed); the messages name the cause and
  `sdlc why G-FAIL-05/06` explains the fix. (zoujagger)
- ⚠️ **Not covered by this change:** a hook script that can't start or times out (E7) still lets the call through;
  only `onFailure: "block"` can cover it, investigated separately. (zoujagger)
- ⚠️ **macOS unverified:** the design relies on POSIX `cat` exit status; Linux GNU and BusyBox `cat` are verified,
  BSD `cat` and macOS `/bin/bash` are not (intent: Read-error detection). (zoujagger)
- ⚠️ **Residual "absent" misreads:** a `stat` failure under searchable ancestors (`ENAMETOOLONG`, filesystem faults)
  still reads as absent; the here-string temp-file failure before bash 5.1 is covered by the earlier `json_get`
  failing first except for a transient fault. Accepted. (zoujagger)
- No secret is printed: messages name the hook, the status and the list name, never file contents.

## Architecture
```mermaid
flowchart TD
  T["EXIT trap (before source)"] --> S["source lib.sh"]
  S --> G["guard checks"]
  G -->|"config_match / is_test_path"| M["glob_match: absent→1 · read error→2 · match→0"]
  M -->|"rc 2"| E["list_error: G-FAIL-06, exit 2"]
  M -->|"rc 0"| B["existing block, exit 2"]
  M -->|"rc 1"| G
  G -->|"unexpected status N"| T2["trap: G-FAIL-05, exit 2"]
  G -->|"0 or 2"| X(["unchanged"])
```
- **Files:** the five guards (one trap line each; call-site rewrites in four), `hooks/lib.sh` (`list_absent`,
  `glob_match`, `config_match`, `is_test_path`, `list_error`, `fail_closed`), `defaults/rules`, `defaults/rules.md`,
  `tests/test_shell_hooks.py`, `CHANGELOG.md`. Possibly `docs/enforcement.md` (the fail-closed paragraph).
- **Why an EXIT trap, not ERR:** measured in the F8 investigation, an ERR trap misses `set -u`, a failed `source` and
  failures inside functions without `-E`; an EXIT trap set before `source` sees every status at the boundary.
- **Why `cat < file`:** the only reader that reports an open failure and a read failure after the open, the same in
  Bash 5.3 and 3.2, with no option parsing (intent: Read-error detection).
- **Not taken:** an upfront readability check only (misses read-after-open errors); `onFailure: "block"` (separate
  intent); a guard rewrite.

## Rollout & rollback
- **Rollout:** ships in the next release; no configuration or scaffold change, so `sdlc upgrade` has nothing new to
  write. A user whose environment was silently failing open will start seeing `G-FAIL-05/06` blocks.
- **Rollback:** revert the PR; nothing persistent changes.
- **Watch:** `G-FAIL-05/06` reports in issues (`sdlc feedback`).

## Open questions
None. The intent's questions were settled before its approval.
