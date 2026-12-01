---
id: 0020
title: Bash guards fail closed on internal errors (F8)
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-11-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-11-30T14:19:14Z
approved-via: cli
approved-sha256: a4decb5b943ec8249e5164babc62666f9086697e83ba42eba741306a0a1ebe30
---

# Spec: Bash guards fail closed on internal errors (F8)

<!-- State 2 SPECIFICATION. From the approved intent.md (2408020), whose design decisions were settled before
     approval: option (b) with `cat < file` and `list_absent`, Bash 3.2 verified locally in Docker, G-FAIL-05/06.
     risk: medium because the change touches every always-on safety guard; it only adds blocks.
     Amended 2026-11-27 after the S5 verification failed under Bash 3.2: explicit authorization (R-1, C1-C2),
     portable path resolution (R-11 to R-13, C3-C4), AC-1/AC-4/AC-5 extended, AC-6 added.
     Amended again 2026-11-27 after the review (2d4173a, CHANGES_REQUESTED): component-by-component `real_path` and the
     lexical-then-physical form (R-11, R-12, AC-6); non-regular lists refused (R-3, AC-2); an empty `file_path` skips
     path resolution (R-12, AC-4); signals exit 2 (R-1, AC-1); `path_error` wording (R-12); `list_absent` (R-2).
     Amended a third time 2026-11-27 after review round 2 (b490b3c, CHANGES_REQUESTED): `/proc` links and resolved
     paths of 1024 bytes or more refused (R-11, AC-6); pattern lists over 1 MiB refused (R-3, AC-2); `list_error`
     wording (R-7); E7 flag corrected; pre-existing (c)-(e) recorded for a future intent.
     Amended a fourth time 2026-11-27 after review round 3 (ebf9b23, CHANGES_REQUESTED): the 1024-byte check covers
     every component, missing ones included (R-11, so AC-6's wording holds); `path_error` names every reason (R-12);
     the E7, time-of-check and Signals flags state what the code does; the pattern-list swap race and agent-sent
     signals recorded for the future intent.
     Amended a fifth time 2026-11-27 after review round 4 (2e09b74, PASS 96 with four MINOR items): a pattern mode in
     `real_path` for Glob `pattern` and Grep `glob`, whose tail never exists, so the 1024-byte limit applies there only
     to the parts looked up on disk (R-11, AC-6, the "Not exhaustive" flag); S17 had made long patterns a false block.
     Amended a sixth time 2026-11-27 after review round 5 (c5056b2, CHANGES_REQUESTED 93): `real_path` and
     `lexical_path` refuse an input over 4096 bytes before walking it, in both modes, because their walk is quadratic
     in the input's length and a long input made a path guard run until the hook timed out (R-11, AC-6, E7); the
     pre-existing Glob `path`/`pattern` gap recorded as (h).
     Amended a seventh time 2026-11-27 after review round 6 (40e0ba9, CHANGES_REQUESTED 86): `real_path` caps the input
     plus every symlink target it splices in at 8192 bytes (a link chain re-grew the walk past the input bound); the
     guards bound a raw path before any path work, and guard-bash a token under the test lock; guard-bash reads each
     test-paths list once per run (R-3, R-6); echoed paths are truncated; E7 corrected.
     Amended an eighth time 2026-11-27 during S28: the shell tokenizer behind the secret-read scan
     (`lib/sdlc_engine/shell.py`) is quadratic in a command's length, so guard-bash times out on a command of about
     100 KB before its token loop runs, the same at the base; recorded as (i) for a separate intent, by zoujagger's
     decision; S28's guard-bash case uses an 8 KB token.
     Amended a ninth time 2026-11-28 after review round 7 (ddd5d93, CHANGES_REQUESTED 89), by zoujagger's decision
     ("fix the findings"): a pattern list holding an extglob operator is refused (R-3: `[[ == ]]` backtracks
     exponentially on one, and an agent-written project list held guard-read past the hook timeout); a missing shipped
     `defaults/` list fails closed (R-4, R-6); the test lock checks the lexical and physical forms (R-12); an internal
     exit 2 without a block message becomes `G-FAIL-05` (R-1); the credential scan's `grep` errors fail closed, block
     messages echo short paths, and `list_error` names every cause (R-7, R-12); E7 corrected.
     Amended a tenth time 2026-11-30 after review round 8 (ef3e56c, CHANGES_REQUESTED 89), by zoujagger's decision
     ("fix the findings"): guard-bash computes a token's lexical form without a subshell (S35 had lowered the test
     lock's timeout threshold); `read_list` refuses a pattern with more than two `*` (Bash 3.2 backtracks on them: R-3
     and E7 were wrong); the secret-read scan fails on a missing or non-regular list (R-15); the test lock splits a
     command at redirections and removes quotes inside words (R-6); `guard-deploy` refuses a command over 64 KB and
     echoes it cut (R-14); `G-TOOL-01`/`G-TOOL-04` echo short paths; the `G-FAIL-06` summary and the docs corrected. -->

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
  `source "$(dirname "$0")/lib.sh"`, in this order: `_guard_allowed=0`; `_guard_blocked=0`;
  `_guard_allow() { _guard_allowed=1; exit 0; }`; `_guard_block() { _guard_blocked=1; exit 2; }`; the EXIT trap
  `_guard_exit`. Every intentional block ends with `_guard_block` (in the guards) or `_guard_blocked=1; exit 2` (in
  `lib.sh`, which other hooks source too), after its message (0020 S37). The trap:
  - keeps status 2 **only if `_guard_blocked` is 1** (an intentional block, whose message is already out); a status 2
    without it (a tool such as `grep` or `jq` exiting 2 under `set -e`) is reported as `failed internally (exit 2)`
    below, so every block names a reason and a procedure (CLAUDE.md rule 2);
  - keeps status 0 **only if `_guard_allowed` is 1**;
  - otherwise prints, to stderr, `BLOCKED [G-FAIL-05] by <hook>: the guard failed internally (exit N), so it fails
    closed.` for a status `N` other than 0 (2 included, when unflagged), or `BLOCKED [G-FAIL-05] by <hook>: the guard exited 0 without an
    explicit allow, so it fails closed.` for an unauthorized 0, then
    `Procedure: tell the human; the plugin or its environment is broken (see the error above). (details: \`sdlc why
    G-FAIL-05\`)`, and exits 2;
  - **C1:** every write in the trap is `printf … >&2 || :`, so a closed or broken stderr can't stop it before
    `exit 2`.

  Also before `source`: `trap '_guard_signal TERM' TERM`, and the same for `INT` and `HUP`. `_guard_signal <SIG>`
  prints `BLOCKED [G-FAIL-05] by <hook>: the guard was stopped by a signal (<SIG>), so it fails closed.` and the
  `Procedure:` line (both `|| :`), sets `_guard_blocked=1`, then exits 2; the EXIT trap then sees a flagged 2 and adds
  nothing. SIGKILL can't be trapped.

  The 8 intentional successes call `_guard_allow`: `guard-bash` ×2, `guard-files` ×1, `guard-read` ×1,
  `guard-tests` ×2, `guard-deploy` ×2. **C2:** no bare `exit 0` and no `exec` in the five guards; `_guard_allow`
  appears only alone on a line or after a `[[ … ]] ||` / `(( … )) ||` test (never after a command that can fail); no
  `source … ||` / `if source …`; the only `trap` lines are the EXIT trap and the three signal traps. The trap is
  self-contained (it can't call `lib.sh`). No ERR trap anywhere. Not added
  to `engine.sh`, `post-edit-format.sh` or `stop-verify.sh`.
- **R-2: `list_absent <path>`** (new, `hooks/lib.sh`): returns 0 only when the path is not a symlink (`! [[ -L ]]`),
  doesn't exist, and its nearest existing ancestor (walking up with `${d%/*}`) is a searchable directory
  (`[[ -d && -x ]]`); otherwise 1. A relative path is first made absolute from `$PWD`; its callers pass absolute
  paths, and the comment says so.
- **R-3: `glob_match <rel> <file>`** keeps its output (the matching `<glob> <reason>` line) and its matching loop
  (`while read -r glob rest` with the `#`/blank skip and `[[ "$rel" == $glob ]]`), and changes only its input:
  if `! [[ -e "$file" ]]`, return 1 when `list_absent` says absent, else 2; then **`[[ -f "$file" ]] || return 2`**
  before anything reads it (a FIFO, a socket, a device, a directory, or a symlink to one is never opened, so it can't
  hang the guard until the hook times out); then the size, without reading the whole file:
  `size=$(head -c 1048577 < "$file" | wc -c) || return 2; (( size <= 1048576 )) || return 2` (a list over 1 MiB,
  such as a sparse file of any apparent size, is refused at once); then `content=$(cat < "$file") || return 2`; the
  loop reads `<<<"$content"`. Status contract: **0** match, **1** no match or absent, **2** read error. It is built
  from two parts (0020 S29): **`read_list <file>`** prints a list's content with those checks and statuses (1 and no
  output when absent), and **`match_list <rel>`** runs the loop on content given on stdin; `glob_match` is read then
  match, unchanged for its callers. **`read_list`** also returns 2 for a list whose content holds an extglob operator
  (`?(`, `*(`, `+(`, `@(` or `!(`), comments included (0020 S33): bash's `[[ == ]]` matches extglob operators even
  with `shopt extglob` off, and backtracks exponentially on some (`*(?|??|???)*(?|??|???)!` takes seconds at 22
  characters and minutes at 30), so an agent-written project list could hold a guard until the hook times out. No
  shipped list uses one. It also returns 2 for a list in which a pattern (the first field of a line that isn't a
  comment) holds **more than two `*`** (0020 S42): Bash 3.2's matcher (stock macOS `/bin/bash`) backtracks on plain
  stars, `*a*a*b` taking 62 s against 4096 characters there, while two stars take 0.05 s; bash 5 stays linear. No
  shipped list has more than two. `?` and `[…]` match one character and don't backtrack.
- **R-4: `config_match`** returns 0 on a match in `$PLUGIN_ROOT/defaults/<name>`, 2 at once on an error there, and
  only on 1 consults `<root>/.aiops/config/<name>`, returning its status. Written with `|| rc=$?`, safe under `set -e`.
  The shipped list is not optional: a `$PLUGIN_ROOT/defaults/<name>` that is absent returns 2 (0020 S34), so a partial
  install or a `CLAUDE_PLUGIN_ROOT` naming another directory blocks instead of turning every rule of that list off.
- **R-5: `is_test_path`** returns `config_match`'s status unchanged.
- **R-6: the call sites.** Each of `guard-read.sh` (secret-paths), `guard-files.sh` (secret-paths, protected-paths,
  toolchain-paths), `guard-tests.sh` (test-paths) and `guard-bash.sh` (test-paths, in the test-lock loop) captures the
  status (`rc=0; hit=$(…) || rc=$?`), calls `list_error <hook> <list>` when `rc > 1`, and keeps its existing block
  on `rc == 0`. The `protected-paths` check still runs only when `aiops_enabled`. **`guard-bash.sh`** reads each
  test-paths list once per run, before its token loop (`read_list`, `list_error` on status 2), and matches every token
  against that content, so a long command costs one read per list, not one per token (review round 6); an absent
  plugin `defaults/test-paths` is an error there too (R-4). A token holding `..`, `/./` or `//` is matched in its
  `lexical_path` form, from the root, as well as as written (0020 S35), so `src/../tests/test_x.py` is a test path;
  that form is computed in the guard's own process (`lexical_to <var> <path>` in `hooks/lib.sh`, which sets the
  variable instead of printing; `lexical_path` prints through it), never in a subshell per token (0020 S41: S35's
  `$(…)` per token made 15000 tokens take 55.6 s against 40.1 s at the base). The tokens are taken from the command
  with quotes and backslashes removed (as guard-bash's `u`) and every redirection or control character (`<`, `>`,
  `|`, `&`, `;`, `(`, `)`) replaced by a space (0020 S44), so `>>tests/x`, `2>tests/x`, `&>tests/x`, `>|tests/x`,
  `echo x>tests/x` and `'tests'/x` are seen as `tests/x`.
- **R-7: `list_error <hook> <list>`** (new, `hooks/lib.sh`): prints
  `BLOCKED [G-FAIL-06] by <hook>: the pattern list '<list>' can't be used, so the guard fails closed.` and
  `Procedure: tell the human; they fix defaults/<list> in the plugin or .aiops/config/<list> in the repo: it must be
  a readable regular file of at most 1 MiB, under directories (a parent that is a file or a broken link counts), and
  hold no extglob operator ('?(', '*(', '+(', '@(', '!('); the plugin's own list must exist. (details: \`sdlc why
  G-FAIL-06\`)`, then exits 2 (0020 S33-S34: the wording names every cause). Called only at a guard's top level
  (never inside `$(…)`).
- **R-8: `fail_closed <hook> [status]`**: with a status (the guards pass `$?` from `json_get`), the message says the
  JSON parser failed with that status; 127 (no parser) keeps today's "neither jq nor python3 is installed" wording.
  Exit stays 2, id stays `G-FAIL-02`.
- **R-9: the registry.** `defaults/rules`: `G-FAIL-05 safety every-repo a bash guard failed internally, so it fails
  closed` and `G-FAIL-06 safety every-repo a pattern list can't be used, so the guard fails closed` (0020 S47: it
  covers an unreadable, non-regular, oversized, extglob, over-starred or missing shipped list);
  `defaults/rules.md`: `## G-FAIL-05` and `## G-FAIL-06` with `Why:` and `Instead:` lines in the G-FAIL-03 style.
- **R-10: Bash 3.2.** Every changed line avoids Bash 4+ features (`${var,,}`, associative arrays, `mapfile`,
  `local -n`, `;&`, `${x@Q}`, `{fd}` redirections, negative indices), and never relies on the EXIT trap's `$?` to
  report a fatal shell error (Bash 3.2 reports 0: R-1 handles it by explicit authorization).
- **R-11: `real_path <path>`** (new, `hooks/lib.sh`), the canonical absolute path in the sense of GNU
  `realpath -m`, resolved **component by component**:
  - a relative input is resolved from `$PWD`; the walk starts from `/` and keeps a resolved prefix;
  - each component in turn: `.` and empty components are skipped; `..` takes the text parent of the prefix, which is
    its **physical** parent while the prefix exists (the prefix never contains a link; no `cd` is run) and its text
    parent inside a missing part; a name: **first**, a candidate `prefix/name` of **1024 bytes or more** fails, whether
    or not it exists and before the searchable-directory check (`lstat` could fail with ENAMETOOLONG and hide a later
    link; 1024 is macOS's PATH_MAX and below Linux's; bytes are counted, not characters, with `LC_ALL=C`; a genuinely
    new path that long is refused too, which is rare and fails closed; **pattern mode** (`real_path <path> pattern`, used
    by `guard-read` only for Glob `pattern` and Grep `glob`, whose tail never exists): the limit applies only to
    candidates looked up on disk, i.e. outside a missing part, so every `lstat` still gets fewer than 1024 bytes;
    everything else, the `/proc`, newline, loop and parent rules included, is the same in both modes); **before the
    walk**, in both modes, an input of **more than 4096 bytes** (Linux's PATH_MAX; bytes, with `LC_ALL=C`) fails with
    "the path is too long to check (over 4096 bytes)": the walk copies the rest of the string for each component, so
    its time grows with the square of the input's length, and an unbounded input could hold the guard until the hook
    times out; **during the walk**, the input's length plus the length of every symlink target spliced into it may not
    exceed **8192 bytes**, else it fails with "the path and its link targets are too long to check (over 8192 bytes)"
    (a chain of up to 40 links with 4 KB targets would otherwise re-grow the walk to about 160 KB; within the budget
    one walk takes about a second at most);
    when `prefix/name` is a
    symlink **under `/proc/`** it fails (its target depends on the process that reads it: `/proc/self`,
    `/proc/thread-self`, `/proc/<n>/…`; `/dev/fd` is a link into `/proc/self/fd`, so it is caught on the way); any
    other symlink is replaced by its target (read with `readlink`, no options; a relative target counts from the
    prefix), the remaining components are appended and the walk restarts (at most 40 links in all); when it exists
    it becomes the prefix (a directory resolved physically); when it doesn't, the prefix keeps it as text, but only
    below a **searchable directory**;
  - every component is checked, including those that exist again after a `..` leaves a missing part, so
    `missing/../<link>` resolves through the link;
  - the result is printed on one line; status 0.
  - **Failures** return 1, print nothing on stdout, and print `zouj-ai-sdlc: can't resolve '<path>': <reason>` on
    stderr (**C4**), with `<reason>` one of: `too many levels of symbolic links` (a loop); `'<dir>' is not a
    searchable directory` (a non-directory or unsearchable parent above a missing tail); `the path contains a
    newline`; `a symlink target contains a newline` or `a symlink target is empty` (**C3**: never a truncated or
    altered path); `a link under /proc depends on the process that reads it`; `the resolved path is too long to check
    (1024 bytes or more)`; `readlink failed`.
- **R-12: the call sites.**
  - **`lexical_path <path>`** (new, `hooks/lib.sh`): makes the path absolute from `$PWD` and removes `//`, `.` and
    `..` as text, with no filesystem access (the form Claude Code's path normalisation gives before the kernel follows
    links). An input of more than 4096 bytes fails before the walk, as in `real_path`. Its output (the root plus the
    input) goes to `real_path`, so a relative input just under 4096 bytes can still be refused under a long project
    root (fails closed).
  - **The raw input** (0020 S28): `guard-files.sh` and `guard-tests.sh` check a non-empty `file_path` against 4096
    bytes before `rel_path` or any list match (`path_bound <hook> <path>`, new in `hooks/lib.sh`: the `can't resolve`
    reason, then `path_error`); `guard-bash.sh`, under the test lock, refuses a token over 4096 bytes the same way.
    `rel_path`'s prefix strip is quadratic in its input too. The guard-bash case is tested with an 8 KB token: a much
    longer command is held first by the secret-read scan's tokenizer, which is out of scope ((i)).
  - **Echoed paths** (0020 S30): every `can't resolve` reason and `path_error` print at most the first 200 bytes of a
    path, then `…`; so do the list-match blocks (`G-SEC-06` in guard-read, `G-SEC-04` and `G-FILE-04` in guard-files,
    `G-TEST-02` in guard-tests and guard-bash: 0020 S36). Under the test lock, guard-bash's bound on a token says
    "a word of the command is too long to check (over 4096 bytes)", since the token need not be a path.
  - **`guard-tests.sh`** (0020 S35): with the lock set and a non-empty `file_path`, three forms are matched against
    test-paths, and either blocks: the path as written (relative to the root), its `lexical_path` form from the root,
    and its `real_path` form relative to `real_path "$root"`; a resolution failure is `path_error` (G-FAIL-05).
  - **The credential scan** in `guard-files.sh` (0020 S36): its `grep -qE` status is captured; 0 is `G-SEC-05` as
    before, 1 passes, and any other status blocks with `G-FAIL-05` ("the credential scan failed (exit N)"). Its
    regex stays in a variable.
  - **Once per call** (0020 S38): `guard-files.sh` resolves `$HOME` and every writable PATH directory once, before the
    loop over the two target forms, not once per form.
  - **`guard-files.sh`:** `plugin_real=$(real_path "$PLUGIN_ROOT")`, `root_real=$(real_path "$root")`,
    `home_real=$(real_path "$HOME")`, each writable PATH directory resolved with `real_path` **before** the comparison
    (never inside `[[ … ]]`), and **two forms of the target**: `path_real=$(cd "$root" && real_path "$path")` and
    `path_lex=$(cd "$root" && real_path "$(lexical_path "$path")")`. G-TOOL-01 and the outside-repo toolchain checks
    (`toolchain-paths`, `$HOME/bin`, writable PATH directories) run on **each** form, and the guard blocks if **either**
    matches; "outside the repo" holds if either form is outside. An **empty `$path`** (NotebookEdit has no
    `file_path`) skips everything from the plugin check to the end of the toolchain checks, as the code before S6 did
    in effect.
  - **`guard-read.sh`:** `real=$(cd "$root" && real_path "$v")` and `lex=$(cd "$root" && real_path "$(lexical_path
    "$v")")`; both, and their `/x` probes, join the candidates checked against `secret-paths`.
  - **A resolution failure** is caught at the call site: `x=$(…) || path_error <hook> "<path>"`. `path_error` (new,
    `hooks/lib.sh`) prints `BLOCKED [G-FAIL-05] by <hook>: the path '<path>' can't be resolved (see the reason above),
    so it fails closed.` and `Procedure: check the path: a symlink loop, a parent that isn't a searchable directory,
    a newline, a link under /proc, a path of 1024 bytes or more, or a link chain too long to walk can't be checked.
    (details: \`sdlc why G-FAIL-05\`)`, then exits 2; it is called only at a guard's top level. No fallback to the unresolved path; no
    `realpath` call remains in `hooks/`.
- **R-13: no new dependency.** No Python and no GNU-only tool in the Edit/Write or Read guards for path resolution:
  `real_path` uses bash 3.2 builtins and `readlink` (GNU, BusyBox, macOS).
- **R-14: `guard-deploy`'s bound** (0020 S45): a Bash command of more than 65536 bytes is refused before the deploy
  regexes, with `BLOCKED [G-FAIL-05] by guard-deploy: the command is too long to check (over 65536 bytes), so it fails
  closed.` and a Procedure (split the command, or put long content in a file with the Write tool first): its
  `[^;&|]*` regexes are quadratic in the command's length (16 s at 126 KB, 63.7 s at 252 KB, the same at the base).
  `G-DEPLOY-01` echoes the command cut to 200 bytes (`short_path`), and `G-TOOL-01`/`G-TOOL-04` in `guard-files` the
  path likewise.
- **R-15: the secret-read scan's lists** (`lib/sdlc_engine/secret_scan.py`, `patterns()`, 0020 S43): the plugin's
  `defaults/secret-paths` must be a regular file, and a project `.aiops/config/secret-paths` that exists (or is a
  link) must be one too; otherwise `patterns()` raises, the scan exits with an error, and `secret_scan` in
  `hooks/lib.sh` blocks with `G-FAIL-03` (guard-bash, and guard-read for Grep/Glob). An absent project list still
  means no rule.

- **Non-functional:** no new dependency (`cat` and `readlink` are on every supported platform; R-13); one extra
  `cat` per consulted list; `make check`
  green; CHANGELOG `[Unreleased]` entry; no README/CHANGELOG claim of macOS compatibility for this change.

## Acceptance criteria
- **AC-1**: Given a PreToolUse bash guard and an injected internal failure (a command exiting 1 or 127, `set -u`; a
  missing, unreadable or syntactically broken `lib.sh`; a sourced `lib.sh` that runs `exit 0`; a bare `exit 0`; any
  exit that didn't go through `_guard_allow`, including the fatal errors Bash 3.2 reports to the EXIT trap as
  status 0), when it runs, then it exits 2 and stderr names `G-FAIL-05` and the guard (and the original status where
  the shell provides one), also when stderr is closed. An allow inside a subshell, a command substitution or a
  pipeline doesn't authorize the guard, and an allow flag preset in the environment is ignored. A guard stopped by
  SIGTERM, SIGINT or SIGHUP exits 2 with a `G-FAIL-05` message naming the signal (SIGKILL and Claude Code's own
  timeout handling remain residuals). A command exiting 2 inside a guard (not an intentional block) also gives
  `G-FAIL-05` with "exit 2", and a block flag preset in the environment is ignored. An intentional `_guard_allow`
  exits 0 and an intentional block exits 2 with only its own message, unchanged (E1, E2, E5, E6, S5 investigation).
- **AC-2**: Given a pattern list (`defaults/*` or `.aiops/config/*`) that exists but can't be read (can't be opened,
  is a directory, or the read fails after the open), **or isn't a regular file (a FIFO, a socket, a device, a
  directory, or a symlink to one), which is refused before anything reads it**, **or is larger than 1 MiB (checked
  without reading the whole file), which is refused before `cat` reads it**, or whose path can't be resolved (an unsearchable or
  non-directory ancestor, a dangling symlink, a symlink loop), when any caller consults it, then the guard exits 2
  with `G-FAIL-06`, and no caller reads that error as a normal non-match (`config_match` doesn't fall through; each
  call site of R-6 fails closed; tests drive an error through every one of them). Given a genuinely absent optional
  list, or a readable empty one, behaviour is unchanged (E3). `guard-bash` under the test lock decides a command of
  4000 tokens within seconds, and still fails closed on a list error. A list holding an extglob operator (`?(`, `*(`,
  `+(`, `@(`, `!(`) gives `G-FAIL-06` within seconds through every caller, also as an agent-written project
  `secret-paths` in a repo without `.aiops/` reached by a Grep on `~`. A **shipped** `defaults/` list that is absent
  gives `G-FAIL-06` through every caller. Under the test lock, `guard-tests` and `guard-bash` refuse a test file named
  through `..`, `.` or `//` (`src/../tests/test_x.py`), and `guard-tests` one reached through a repo symlink, with
  `G-TEST-02`; `guard-bash` also refuses one named after a stuck redirection (`>>`, `2>`, `&>`, `>|`, `x>`) or with
  quotes inside the word (`'tests'/x`). Under the lock, a `..` token costs about as much as a plain one: the time
  the lock adds to a command of 3000 `../x<i>` tokens is at most 1.5 times what it adds to 3000 `x<i>` tokens, plus
  1 s (the 4000-token wording above holds for plain tokens; the total time of a very long command is dominated by the
  tokenizer, (i)). A pattern with more than two `*` gives `G-FAIL-06` through every
  caller. A missing or non-regular plugin `secret-paths`, or a non-regular project one, makes the secret-read scan
  block (`G-FAIL-03`) in guard-bash.
- **AC-3**: Given a JSON parser that fails, when `fail_closed` runs, then the message includes the parser's exit
  status (E4) and the exit is still 2.
- **AC-4**: Given the existing test suite, then every intentional exit 0 and 2 is unchanged; a structure test shows,
  in all five guards, `_guard_allowed=0`, `_guard_allow` and the EXIT trap before `source`, no bare `exit 0`, no
  `exec`, `_guard_allow` only alone or after a `[[ … ]] ||` / `(( … )) ||` test, no ERR trap, no `exit 2` outside
  `_guard_block`, `_guard_signal` and `_guard_exit` (and, in `lib.sh`, none without `_guard_blocked=1` before it), and no `realpath` in
  `hooks/`; matching on the shipped `defaults/` lists is identical to today's, except that a last line without a final
  newline is now matched; an `Edit`/`Write`/`NotebookEdit` call with an **empty `file_path`** (NotebookEdit has none)
  is allowed as before: the path-resolution checks don't run on it.
- **AC-5**: Given the change, then `make check` and `make validate` pass, and the five guards and `lib.sh` pass
  `bash -n` and the E1-E6, read-error, baseline, explicit-allow and path-resolution scenarios under Bash 3.2, run
  locally in Docker (`bash:3.2`) as a non-root user, and under bash 5.3.
- **AC-6**: Given a system whose `realpath` rejects `-m`, or that has no `realpath`, then `guard-files` and
  `guard-read` make the same decisions as with GNU `realpath -m` for existing files and directories, missing tails,
  `..` (resolved physically where it crosses existing components), intermediate and final symlinks, symlink chains,
  relative and absolute targets, dangling links (also with missing parents), symlinks out of the repository,
  **components that exist again after a `..` leaves a missing part** (`missing/../<link>`, `missing/../<linkdir>/x`,
  resolved through the link), and names with spaces or glob characters. They also check the **lexical-then-physical
  form** (`.` and `..` removed as text first, as Claude Code's path normalisation does, then symlinks resolved) and
  **block when either form** reaches a plugin, toolchain or secret path. A symlink loop, a non-directory or
  unsearchable parent, or a newline in the path or in a symlink target blocks with `G-FAIL-05` and a message saying the
  path can't be resolved, after the `can't resolve` reason. No resolution failure falls back to the unresolved path.
  A path through a symlink under `/proc/` (including `/proc/self`, `/proc/thread-self`, `/proc/<n>/…`, and `/dev/fd`,
  which links there), whose target depends on the process that reads it, and a path whose resolved form reaches 1024
  bytes, block with `G-FAIL-05` after a `can't resolve` reason. For a Glob `pattern` or a Grep `glob`, whose tail never
  exists, the 1024-byte limit applies only to the parts looked up on disk; a long pattern is checked as before 0020
  S17. An input of more than 4096 bytes (a `file_path`, a `path`, a Glob `pattern` or a Grep `glob`) blocks with
  `G-FAIL-05` within seconds, before either path form is walked, and before any list match in `guard-files` and
  `guard-tests`. A short path through a chain of symlinks whose targets, with the input, exceed 8192 bytes blocks with
  `G-FAIL-05` within seconds in `guard-read` (Read, and Grep with `path` and `glob`) and `guard-files`. Guard-level
  tests also cover a newline in `file_path` and a lexical-only route into the plugin.

## Data model
None (no changes)

## API contracts
The hook contract with Claude Code (exit status and stderr), per guard:
- exit **0**: allow (unchanged cases only) [AC-4];
- exit **2** + `BLOCKED [<id>] by <hook>: <reason>` + `Procedure: <steps> (details: \`sdlc why <id>\`)`: block. New ids:
  `G-FAIL-05` (internal failure, the original status in the reason) [AC-1], `G-FAIL-06` (unreadable list, the list
  name in the reason) [AC-2]; `G-FAIL-02`'s reason now carries the parser status [AC-3];
- any other status, an exit 0 without `_guard_allow`, and an exit 2 without `_guard_block`: no longer reachable from
  these five guards as such; they become exit 2 with `G-FAIL-05` [AC-1].

Internal `lib.sh` contract: `glob_match`/`config_match`/`is_test_path` return 0 match · 1 none or absent · 2 read
error [AC-2]. `real_path` prints one canonical path and returns 0, or prints nothing, writes `zouj-ai-sdlc: can't
resolve '<path>': <reason>` to stderr and returns 1 [AC-6].

## Security & data-leak flags
- ⚠️ **More blocks in a broken environment:** a path that can't be resolved, an unreadable list or a damaged plugin now blocks
  every Bash/Edit/Read call instead of silently allowing it. Intended (fail closed); the messages name the cause and
  `sdlc why G-FAIL-05/06` explains the fix. (zoujagger)
- ⚠️ **Not covered by this change:** a hook script that can't start or times out (E7) still lets the call through;
  only `onFailure: "block"` can cover it, investigated separately. Through a pattern list, R-3 refuses a **static**
  FIFO, device, directory, or list over 1 MiB (a sparse one included). A process that **swaps** the list between the
  checks and the read (a regular file and a FIFO, or a small and a huge file, from a background loop) can still make
  the guard wait until the hook times out (about 60% of tries in the round-3 review; the base code hung every time on
  a plain FIFO). Recorded for the future intent: one bounded read with a deadline, from which both the size and the
  patterns are taken, would close it. Through a **path**, the agent could also make `guard-read` or `guard-files` run
  until the hook timed out with one long input (`x/../` repeated, then the target: 26.5 s at 40 KB in the round-5
  review, against 0.4 s at the base). R-11's 4096-byte input bound closed the direct route, but a short path through
  a chain of symlinks with long targets re-grew the walk (204 s through 40 links in the round-6 review, against
  0.27 s at the base), and `guard-bash` under the test lock read the test-paths lists once per token (0.9 s at the
  base, 7.3 s at 500 tokens). Round 7's 8192-byte walk budget, the raw-input bound and the single list read close
  those routes as measured. Through a **pattern**, the round-7 review found that an agent-written project list (in a
  repo without `.aiops/`, where `.aiops/config/*` isn't protected yet) with an extglob line held `guard-read` past a
  90 s timeout, the same at the base; R-3 now refuses such a list (0020 S33). The round-8 review found the same with
  **plain stars under Bash 3.2** (`*a*a*a*a*a*b*` against a 160-character path held guard-read 161 s, the base was
  killed at 90 s); R-3 now refuses a pattern with more than two `*` (0020 S42). It also found that S35's subshell per
  `..` token lowered the size at which a padded write under the test lock passes the hook timeout (about 54 KB
  against 66 KB at the base); S41 removes it. Any guard can still time out on a slow enough host or filesystem, and
  through the tokenizer (i) below, which only `onFailure: "block"` covers. **Not closed by 0020 ((i), pre-existing):** `guard-bash` runs the secret-read scan on
  every command, and its shell tokenizer (`lib/sdlc_engine/shell.py`) is quadratic in the command's length, so a
  command of about 100 KB or more holds `guard-bash` past a 60 s hook timeout in every repo (21.8 s at 64 KB and 86.9 s
  at 128 KB at the base, the same at HEAD); the engine's `pre-bash` hook likely shares that tokenizer (not measured).
  `guard-deploy`'s regexes are quadratic too, so a padded production deploy of about 250 KB went through it as well;
  R-14's 64 KB bound closes that part (0020 S45). guard-bash itself is not bounded by 0020.
  (zoujagger)
- ⚠️ **macOS unverified:** the design relies on POSIX `cat` exit status; Linux GNU and BusyBox `cat` are verified,
  BSD `cat` and macOS `/bin/bash` are not (intent: Read-error detection). (zoujagger)
- ⚠️ **Residual "absent" misreads:** a `stat` failure under searchable ancestors (`ENAMETOOLONG`, filesystem faults)
  still reads as absent; the here-string temp-file failure before bash 5.1 is covered by the earlier `json_get`
  failing first except for a transient fault. Accepted. (zoujagger)
- ⚠️ **Bash 3.2's status-0 fatal exits:** covered by explicit authorization (R-1). A future success path that forgets
  `_guard_allow` blocks (fail closed); the structure test of AC-4 catches it. (zoujagger)
- ⚠️ **Time of check vs time of use:** the hook resolves and checks the path; Claude Code performs the call afterwards,
  and a concurrent process (for example a background command) can swap a symlink or a parent in between. For the
  **target path** no hook can close this; it is the same with GNU `realpath`. For a **pattern list's type and size**
  (checked, then read by separate opens) it could be closed by one bounded read; deferred to the future intent (see
  E7). Documented, not tested (a timing test would be flaky). (zoujagger)
- ⚠️ **Signals:** a **single** SIGTERM, SIGINT or SIGHUP exits 2 (R-1). A **stream** of signals (a second TERM lands
  while bash exits), any other signal (USR1 ends the guard with 138), or SIGKILL lets the call through; the agent can
  send them itself (a background `pkill -f hooks/guard-files.sh` loop; neither `guard-bash` nor the engine refuses
  `kill`/`pkill`). Claude Code also doesn't block on a hook that times out. Recorded for the future intent: a
  `guard-bash` safety rule refusing `kill`, `pkill` and `killall` aimed at the plugin's hooks. (zoujagger)
- ⚠️ **Two path forms:** a path that only one form (physical, or lexical-then-physical) brings to a protected file
  blocks. Conservative: it can block a call the tool would have sent elsewhere; the review reports any false block.
  (zoujagger)
- ⚠️ **Not exhaustive:** the path cases are the ones listed in AC-6 and tested on Linux (GNU and BusyBox tools);
  macOS's `readlink`, `cat`, `head` and `/bin/bash` are not run. Round 2 found two classes the fuzzing missed and R-11
  now refuses: links under `/proc/` (resolved in the wrong process) and resolved paths long enough for `lstat` to
  fail. The 1024-byte limit can block a genuine path that long (fail closed, rare). Glob `pattern` and Grep `glob` are
  exempt from the limit inside their missing tail (pattern mode, R-11): no `lstat` happens there, and S17's wider rule
  made a 1200-byte pattern a false `G-FAIL-05` block (review round 4). (zoujagger)
- **Out of scope, recorded for a future intent (W17):** `guard-files` checks `secret-paths` and `protected-paths`
  against the unresolved relative path, so a Write through a repo symlink to a secret or protected file isn't blocked
  by them. Exists today; unchanged by 0020. Also for that intent, both found in the 0020 review and existing before
  it: `guard-files` doesn't expand `~/` or trim whitespace in `file_path` (Claude Code does), and it ignores
  `tool_input.notebook_path`. Recorded for the same future intent from the round-2 review, all pre-existing: (c) with
  a project root reached through a symlink, `guard-read` compares physical candidates with the logical root, so a repo
  link to a project-only secret passes; (d) a pattern list that links to a secret file echoes its lines in block
  messages; (e) Grep with `path` set to a symlink to `$HOME` isn't caught by the secret scan. From the round-3 review,
  both pre-existing: (f) a pattern list swapped between the checks and the read (see E7); (g) agent-sent signals that
  end a guard (see Signals). From the round-5 review, pre-existing: (h) `guard-read` resolves a Glob `pattern` from the
  project root, not from the call's `path`, so `{path: "src", pattern: "keys/*"}` with `src/keys` → `~/.ssh` lists the
  file names there (not their contents). Found during S28, pre-existing: (i) the secret-read scan's shell tokenizer is
  quadratic in a command's length (see E7); a separate intent, next. From the round-7 review, pre-existing and only
  partly closed by S35: (j) under the test lock, `guard-bash` normalises a token's `..` as text but doesn't follow
  links, so a write through a repo symlink to `tests/` (`sed -i … t/test_x.py` with `t` → `tests`) isn't refused by
  it (`guard-tests` resolves both forms). Noted from the round-8 review, not testable on ext4: on a case-insensitive
  filesystem (macOS APFS), `~/.SSH/ID_RSA` misses the case-sensitive match of the bash guards. (zoujagger)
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
