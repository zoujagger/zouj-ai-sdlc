---
id: 0020
title: Bash guards fail closed on internal errors (F8)
status: Approved
spec: ./spec.md
created: 2026-11-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-11-30T14:31:06Z
approved-via: cli
approved-sha256: a29e639064cf449dfa2e6dbf44341852ced80311d55e7648b41ddc35ef74ddde
---

# Plan: Bash guards fail closed on internal errors (F8)

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
TDD steps S1-S3, S5, S6, S8-S11, S13-S15, one docs step (S4), verification steps S7, S12 and S16. S5-S7 were added
on 2026-11-27 after the first verification failed under Bash 3.2; S8-S12 after the review (2d4173a) requested
changes; S13-S16 after review round 2 (b490b3c) did (see the Deviation log). Each TDD step commits its tests alone first (red, CLAUDE.md
rule 2), then the code that turns them green. Fault-injection tests run **temporary copies** of the plugin
(`hooks/`, `defaults/`, `lib/` copied into a `tempfile.TemporaryDirectory`) with stub commands first on `PATH`, as
the F8 investigation did, so the real files are never altered; they follow the existing patterns in
`tests/test_shell_hooks.py` (`Ids.test_fail_closed_paths_carry_ids`, `test_secret_scan_failure_carries_id`,
`hook_err`, `assertId`). Fixture content that names deploys or secrets goes in files, not on command lines
(CLAUDE.md Lessons).

1. **S1** `G-FAIL-05`: the EXIT-trap normaliser in the five guards, and the registry.
2. **S2** `G-FAIL-06`: `list_absent`, `glob_match`, `config_match`, `is_test_path`, `list_error`, the six call sites.
3. **S3** `fail_closed` reports the parser status.
4. **S4** docs: CHANGELOG `[Unreleased]`, the fail-closed paragraph in `docs/enforcement.md`.
5. **S5** explicit authorization: `_guard_allowed=0`, `_guard_allow` and the trap in the five guards (Bash 3.2 fatal
   errors, closed stderr).
6. **S6** `real_path` in `lib.sh` and its call sites in `guard-files` and `guard-read` (no GNU `realpath`, no Python).
7. **S7** verification under Bash 3.2 and bash 5.3, `make check`, `make validate`.
8. **S8** `real_path` component by component; `lexical_path`; both path forms checked in `guard-files` and
   `guard-read` (review finding 1).
9. **S9** non-regular pattern lists refused before `cat` (review finding 2).
10. **S10** an empty `file_path` skips path resolution in `guard-files` (review finding 3).
11. **S11** messages and clean-ups: signal traps, `path_error`, `list_absent`, `rules.md`, CHANGELOG, a test docstring.
12. **S12** verification again (Bash 3.2 and bash 5.3, `make check`, `make validate`), then a new review.
13. **S13** `real_path` refuses links under `/proc/` and resolved paths of 1024 bytes or more (review round 2).
14. **S14** pattern lists over 1 MiB fail fast (round 2; the E7 flag).
15. **S15** wording and docs: `G-FAIL-06`, CHANGELOG, `docs/enforcement.md`.
16. **S16** verification again, then a third review.

Code reused: `hook_err`/`assertId` (`tests/test_shell_hooks.py:799-813`), `rules.load()` and the `Coverage` test
(`tests/test_rules.py:112`, which requires every emitted id to be registered and vice versa).

## Steps
- [x] **S1**: Unexpected exits become `G-FAIL-05`.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): new class `GuardFailClosed(RepoCase)` with a helper that copies the plugin
      to a temp dir and runs a copied guard with a given `PATH`/env. Tests:
      `test_unexpected_exit_from_a_failing_command` (E1: stub `tr` exits 1; guard-bash, `rm -rf /` payload from a
      fixture) → `assertId(…, "guard-bash", "G-FAIL-05")` and `"exit 1"` in stderr;
      `test_unexpected_exit_127` (E2: stub `realpath` exits 127; guard-files, write `~/.bashrc`) → G-FAIL-05,
      `"exit 127"`; `test_missing_lib_sh_in_every_guard` (E5: `lib.sh` removed from the copy, each of the five
      guards) → G-FAIL-05; `test_unset_home` (E6: guard-files without `HOME`) → G-FAIL-05;
      `test_normaliser_before_source_and_no_err_trap` (structure: in each of the five guards the `trap … EXIT` line
      precedes the `source` line; no `trap … ERR` in `hooks/*.sh`); `test_intentional_exits_unchanged` (baselines
      B1-B4 still exit 2 with their own ids, and a harmless call such as `ls` / Read `README.md` still exits 0).
    - `hooks/guard-bash.sh`, `hooks/guard-files.sh`, `hooks/guard-read.sh`, `hooks/guard-tests.sh`,
      `hooks/guard-deploy.sh` (modify): the one-line trap after `set -euo pipefail`, before `source` (spec R-1).
    - `defaults/rules`, `defaults/rules.md` (modify): `G-FAIL-05` (and `G-FAIL-06`, registered here only if S2's id
      would otherwise fail `Coverage`; else in S2) (spec R-9).
  - **Test first:** E1, E2, E5, E6 fail today with exit 1/127 instead of 2; the structure test fails (no trap).
  - Covers: AC-1, AC-4
- [x] **S2**: Pattern-list read errors become `G-FAIL-06` through every caller.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): new class `PatternListErrors(RepoCase)`.
      `test_glob_match_status_contract`: sourcing the copied `lib.sh` in `bash -c`, `glob_match` returns 1 for an
      absent file (existing `.aiops/config/`, no `.aiops/config/`, no `.aiops/`), 1 for an empty file, 0/1 for a
      match/no match, **2** for mode 000, a directory, an unsearchable ancestor (mode 000 `.aiops/`), a regular file
      as ancestor, a dangling symlink and a symlink loop (skipped as root, where mode 000 is readable);
      `test_last_line_without_newline_matches`; `test_config_match_does_not_fall_through` (error in the `defaults/`
      copy with a match in `.aiops/config/` → 2); `test_is_test_path_propagates`;
      one test per call site, each expecting `assertId(…, <hook>, "G-FAIL-06")`: guard-read secret-paths,
      guard-files secret-paths, guard-files protected-paths (initialized repo), guard-files toolchain-paths (a path
      outside the repo), guard-tests test-paths (test lock present), guard-bash test-paths (test lock present, a write
      command); each run once with the unreadable list in the `defaults/` copy and once in `.aiops/config/`;
      `test_absent_project_lists_unchanged` (no `.aiops/config/<list>` → today's exits);
      `test_matching_equivalent_on_shipped_lists` (today's `glob_match`, embedded in the test as a reference, vs the
      new one: 21 paths × 4 shipped lists, identical results).
    - `hooks/lib.sh` (modify): `list_absent`, `glob_match`, `config_match`, `is_test_path`, `list_error` (spec R-2
      to R-5, R-7).
    - `hooks/guard-read.sh`, `hooks/guard-files.sh`, `hooks/guard-tests.sh`, `hooks/guard-bash.sh` (modify): the six
      call sites (spec R-6).
    - `defaults/rules`, `defaults/rules.md` (modify): `G-FAIL-06` if not added in S1.
  - **Test first:** the error cases return 1 today (or exit 0 at the call sites); the fall-through and the
    last-line tests fail.
  - Covers: AC-2, AC-4
- [x] **S3**: `fail_closed` reports the parser status.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `test_parser_failure_reports_its_status` (E4: stub `jq` exits 5 →
      G-FAIL-02, `"5"` in the message); the existing `Ids.test_fail_closed_paths_carry_ids` (no parser) stays green.
    - `hooks/lib.sh` (modify): `fail_closed <hook> [status]`; `hooks/guard-*.sh` (modify): pass `$?` at their
      `|| fail_closed` sites (spec R-8).
  - **Test first:** the message says "neither jq nor python3 is installed" for exit 5.
  - Covers: AC-3
- [x] **S4**: Document the change.
  - **Files:** `CHANGELOG.md` (`[Unreleased]` `### Fixed`: the guards fail closed on internal errors and unreadable
    pattern lists, `G-FAIL-05/06`, the last-line behaviour, no macOS claim); `docs/enforcement.md` (the fail-closed
    paragraph names the two new ids and the E7/timeout residual).
  - **Test first:** none (docs).
  - Covers: AC-4
- [x] **S5**: Only an explicit allow succeeds (Bash 3.2 fatal errors, closed stderr).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify), in `GuardFailClosed` (copied plugin, every case in all five guards):
      `test_lib_sh_load_failures` (`lib.sh` missing; mode 000, skipped as root; a syntax error appended) → exit 2;
      `test_lib_sh_exit_0` (a `lib.sh` that runs `exit 0` at top level: Bash 3.2's status-0 fatal exit, reproducible
      on any Bash) → exit 2, `G-FAIL-05`, "without an explicit allow"; `test_unset_variable_after_source` (a line
      `echo "$UNSET"` inserted after `source`) → `G-FAIL-05`; `test_bare_exit_0_is_not_an_allow` (a bare `exit 0`
      inserted) → `G-FAIL-05`; `test_error_before_allow` (`false; _guard_allow` inserted) → `G-FAIL-05`;
      `test_allow_in_a_child_does_not_authorize` (`x=$(_guard_allow)`, `( _guard_allow )` and `_guard_allow | cat`,
      each followed by `exit 0`) → `G-FAIL-05`; `test_preset_allow_flag_is_ignored` (`_guard_allowed=1` in the
      environment, then a bare `exit 0`) → `G-FAIL-05`; `test_closed_stderr_still_blocks` (a block and an internal
      failure with stderr closed) → exit 2 (the C1 case fails only under Bash 3.2: checked in S7);
      `test_explicit_allow_structure` (C2: `_guard_allowed=0`, `_guard_allow` and the trap before `source`; no bare
      `exit 0`; no `exec`; every `_guard_allow` alone on its line or after `[[ … ]] ||` / `(( … )) ||`; no
      `source … ||` / `if source`; no ERR trap). The existing baselines (`test_intentional_exits_unchanged`) keep
      `_guard_allow` → 0 and blocks → 2.
    - `hooks/guard-bash.sh`, `guard-files.sh`, `guard-read.sh`, `guard-tests.sh`, `guard-deploy.sh` (modify): the flag,
      `_guard_allow`, the trap's allow check and its two messages, `printf … >&2 || :` (C1); the 8 intentional
      `exit 0` become `_guard_allow` (spec R-1).
    - `defaults/rules.md` (modify): `G-FAIL-05`'s Why also names an exit that wasn't explicitly allowed.
  - **Test first:** on bash 5.3 the `lib.sh`-`exit 0`, bare-`exit 0`, child-allow, preset-flag and structure tests
    fail today (exit 0, or no `_guard_allow`); the syntax-error message and closed-stderr cases differ only under
    Bash 3.2 and are checked there in S7.
  - Covers: AC-1, AC-4
- [x] **S6**: Portable path resolution.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): new class `RealPath(PluginCopyCase)`.
      `test_real_path_table`: sourcing the copied `lib.sh`, `real_path` over existing dir and file, missing file and
      missing nested dirs, `..` through existing and through missing components, a symlinked dir mid-path, a symlink
      to a file, a chain (c1 → c2 → target), dangling links with absolute and relative targets and with missing
      parents, a relative input, spaces and `*` in a name → the expected canonical path; and where GNU
      `realpath -m` is available, the same output as it (a reference for these cases only, not the specification).
      `test_real_path_failures` (C3, C4): a loop, a regular-file parent, an unsearchable parent (skipped as root), a
      newline in the input, a newline in a symlink target → status 1, empty stdout, stderr
      `zouj-ai-sdlc: can't resolve '<path>': <reason>` with the R-11 reason.
      `test_guard_files_decisions_without_gnu_realpath` (a `realpath` stub that always fails, first on PATH):
      repo file, relative input, spaces/`*` → 0; a final symlink out of the repo to `~/.bashrc`, an intermediate
      symlink out (`out-dir/.bashrc`), a chain, a relative target `../home/.bashrc`, `..` after a symlink
      (`ldeep → ~/sub`, `ldeep/../.bashrc`, resolved physically), a dangling link with missing parents into
      `~/nope/…/.bashrc`, `$HOME/bin/tool`, a writable PATH directory reached directly and through a symlink in
      PATH → `G-TOOL-04`; a symlink into the plugin → `G-TOOL-01`; a loop, a regular-file parent, an unsearchable
      parent → `G-FAIL-05` after the `can't resolve` line.
      `test_guard_read_decisions_without_gnu_realpath`: `docs/x.md → ../.env` and `docs/key → ~/.ssh/id_rsa` →
      `G-SEC-06`; `README.md` and the glob `src/**/*.py` → 0; a loop → `G-FAIL-05`.
      `test_no_realpath_in_hooks` (structure).
    - `hooks/lib.sh` (modify): `real_path` (spec R-11).
    - `hooks/guard-files.sh`, `hooks/guard-read.sh` (modify): the call sites (spec R-12).
  - **Test first:** with the stub, the guard tests fail today (`G-FAIL-05` on every `guard-files` call, the
    `guard-read` link check skipped); `real_path` is undefined.
  - Covers: AC-6, AC-4
- [x] **S7**: Prove the change.
  - **Commands:**
    - Bash 3.2 (`bash:3.2` Docker image; `python3`, `git`, `jq`, `ssh-keygen` added by `apk`; tests run as uid 65534;
      repository mounted read-only): `bash -n` on the five guards and `hooks/lib.sh`; `GuardFailClosed`,
      `PatternListErrors`, `ParserStatus`, `RealPath`, `Ids` and `ShellHooks`, with no permission test skipped;
    - bash 5.3 (host): the same classes; `make check`; `make validate`;
    - `grep` checks: no bare `exit 0` and no `exec` in the five guards; no `realpath` in `hooks/`;
    - `git diff --name-only main...HEAD`: only the files of S1-S6, `.aiops/0020-*`, and the README/docs fixes in the
      Deviation log.
  - **Files:** none. Results, any part that couldn't run, and the outstanding macOS validation go in the Deviation
    log and review.md.
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6

- [x] **S8**: real_path resolves component by component; both path forms are checked.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `RealPath.test_real_path_table` gains `missing/../<link to a file>`,
      `missing/../<linkdir>/x` and `m1/../m2/../c1/new` (a chain after two missing parts), each compared with GNU
      `realpath -m` where present; new `RealPath.test_lexical_path_table` (`a/./b`, `a//b`, `a/x/../b`, `../x` from a
      deep cwd, `/..`, a relative input); `test_guard_files_reappearing_symlinks`: `nope/../out-file` and
      `nope/../out-dir/.bashrc` → `G-TOOL-04`, `nope/../pl/hooks/x` → `G-TOOL-01`; `test_guard_files_lexical_form`: a
      case only the lexical form catches (`<repo>/ld2/../rc` with `ld2 → <elsewhere>/sub`, `<repo>/rc → ~/.bashrc`,
      no `<elsewhere>/rc` → `G-TOOL-04`) and one only the physical form catches (`ldeep/../.bashrc` with
      `ldeep → ~/sub` → `G-TOOL-04`); `test_guard_read_reappearing_and_lexical`: `nope/../docs/key`
      (`docs/key → ~/.ssh/id_rsa`) and the lexical-only analogue → `G-SEC-06`. The existing RealPath tests keep passing.
    - `hooks/lib.sh` (modify): `real_path` (spec R-11), `lexical_path` (R-12).
    - `hooks/guard-files.sh`, `hooks/guard-read.sh` (modify): the two-form checks (R-12).
  - **Test first:** the new table rows return the unresolved path today; the guard cases exit 0 (the base code: 2).
  - Covers: AC-6
- [x] **S9**: Non-regular pattern lists fail fast.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `PatternListErrors.test_glob_match_non_regular_list` (a FIFO made with
      `mkfifo`, a symlink to `/dev/zero`, a directory → status 2; each run with a 10 s subprocess timeout, so a hang
      fails the test instead of stalling the suite); `PatternListErrors.test_fifo_list_at_a_call_site` (a FIFO
      `.aiops/config/secret-paths`, a Write outside the repo → `G-FAIL-06`, within the timeout).
    - `hooks/lib.sh` (modify): `[[ -f "$file" ]] || return 2` in `glob_match` before `cat` (spec R-3).
  - **Test first:** the FIFO and `/dev/zero` cases time out today.
  - Covers: AC-2
- [x] **S10**: An empty file_path skips path resolution.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `RealPath.test_empty_file_path_is_allowed`: the repo's parent directory put
      on PATH as a writable directory; a `NotebookEdit` payload (no `file_path`) and a Write with `file_path: ""` →
      exit 0 (today: `G-TOOL-04`, the repo root taken for the target).
    - `hooks/guard-files.sh` (modify): the empty-path skip (spec R-12).
  - **Test first:** fails today with `G-TOOL-04`.
  - Covers: AC-4
- [x] **S11**: Messages and clean-ups.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `GuardFailClosed.test_signal_is_reported` (SIGTERM to a guard paused by an
      injected `sleep` → exit 2, "stopped by a signal (TERM)"); `RealPath.test_unresolvable_path_message` (a loop →
      "can't be resolved", not "environment is broken"); `PatternListErrors.test_list_absent_relative_path`; the
      structure test (`test_explicit_allow_structure`) allows the `trap … TERM|INT|HUP` lines and no others; the
      syntax-error test's docstring says bash 5.3's block carries no id.
    - `hooks/guard-*.sh` (modify): `_guard_signal` and the three signal traps (spec R-1); `hooks/lib.sh` (modify):
      `path_error`, `list_absent` (R-2); `guard-files.sh`, `guard-read.sh` (modify): call sites use `path_error`
      (R-12).
    - `defaults/rules.md` (modify): `G-FAIL-05`'s Instead without the `realpath` example; it names signals and
      unresolvable paths.
    - `CHANGELOG.md` (modify): `[Unreleased]` bullets for S5 (only an explicit allow succeeds; Bash 3.2's status-0
      fatal exits; closed stderr), S6 and S8 (portable, component-by-component `real_path`; both path forms checked;
      `guard-files` no longer fails open without GNU `realpath`), S9 (non-regular lists), S10 (empty `file_path`), S11
      (signals, messages). No macOS claim.
  - **Test first:** the signal, message and `list_absent` tests fail today; the docs have none.
  - Covers: AC-1, AC-4, AC-6
- [x] **S12**: Prove the change again.
  - **Commands:** as S7, on a clean `git archive` export of HEAD: Bash 3.2 (`bash:3.2`; `python3`, `git`, `jq`,
    `ssh-keygen`, `make` by `apk`; `/bin/bash` linked to `/usr/local/bin/bash`; tests as uid 65534): `bash -n` on the
    five guards and `hooks/lib.sh`; `GuardFailClosed`, `PatternListErrors`, `ParserStatus`, `RealPath`, `Ids` and
    `ShellHooks` with no skips; bash 5.3 (host): the same classes, `make check`, `make validate`; `grep` (no bare
    `exit 0` and no `exec` in the five guards, no `realpath` in `hooks/`, only the EXIT and three signal traps); the
    scope check. If Docker can't run, the Bash 3.2 part is recorded as not verified, never claimed.
  - **Files:** none. Results go in the Deviation log; then a new `/zouj-ai-sdlc:review 0020`.
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6

- [x] **S13**: real_path refuses /proc links and over-long paths.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `RealPath.test_real_path_failures` gains (skipped where there is no `/proc`)
      `/proc/self/root/x`, `/proc/self/cwd/x`, `/dev/fd/x`, `/proc/thread-self/root/x` → status 1 and "a link under
      /proc depends on the process that reads it"; and a resolved path of 1024 bytes or more (nested directories
      reached through a short link) → status 1 and "too long to check". New `RealPath.test_guard_proc_and_long_paths`
      (each `G-FAIL-05`; allowed today): Write `/proc/self/root$HOME/bin/x`, `/proc/self/cwd/../<…>/bin/x` (from the
      repo), `/proc/self/root<plugin>/hooks/x`; Read `/proc/self/cwd/<a project-only secret>`; Write
      `<repo>/t/<long>/h/evil` with `h → ~/bin`. New `RealPath.test_guard_newline_and_lexical_plugin`: a newline in
      `file_path` in `guard-files` and `guard-read` → `G-FAIL-05`; a lexical-only route into the plugin
      (`<repo>/ld4/../pl/hooks/x`, `ld4 → <elsewhere>/sub`, `<repo>/pl → plugin`) → `G-TOOL-01`.
    - `hooks/lib.sh` (modify): `real_path` (spec R-11).
  - **Test first:** the `/proc` and long-path cases resolve (or are allowed) today; the newline and lexical-plugin
    cases may already pass (they record behaviour AC-6 now names).
  - Covers: AC-6
- [x] **S14**: An oversized pattern list fails fast.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `PatternListErrors.test_glob_match_oversized_list` (a sparse 2 GB list made
      with `os.truncate`, no disk used → status 2 within 5 s; a list of exactly 1 MiB of comment lines → still read);
      `PatternListErrors.test_oversized_list_at_a_call_site` (a sparse `.aiops/config/secret-paths`, a Write outside
      the repo → `G-FAIL-06` within 10 s).
    - `hooks/lib.sh` (modify): the size check in `glob_match` (spec R-3).
  - **Test first:** the sparse cases time out today.
  - Covers: AC-2
- [x] **S15**: Wording and docs.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `test_fifo_list_at_a_call_site` and the call-site test assert the new
      `G-FAIL-06` wording ("isn't a readable regular file").
    - `hooks/lib.sh` (modify): `list_error`'s message (spec R-7); `defaults/rules.md` (modify): `## G-FAIL-06` names a
      FIFO, a device, a directory, a dangling link and an oversized list.
    - `CHANGELOG.md` (modify): `real_path` "bash and `readlink` only" (no `cd`, `pwd`); bullets for `/proc` links,
      over-long paths and oversized lists. `docs/enforcement.md` (modify): the fail-closed paragraph names signals and
      unresolvable paths (`G-FAIL-05`) and non-regular or oversized lists (`G-FAIL-06`).
  - **Test first:** the wording assertions fail today; the docs have none.
  - Covers: AC-2, AC-6
- [x] **S16**: Prove the change a third time.
  - **Commands:** as S12, on a clean `git archive` export of HEAD: Bash 3.2 (`bash:3.2`; `python3`, `git`, `jq`,
    `ssh-keygen`, `make` by `apk`; `/bin/bash` linked; uid 65534): `bash -n` on the five guards and `lib.sh`, and the
    six classes with no skips; bash 5.3: the same classes, `make check`, `make validate`; `grep` (no bare `exit 0`, no
    `exec`, no `realpath`, four `trap` lines per guard); the scope check. If Docker can't run, the Bash 3.2 part is
    recorded as not verified, never claimed.
  - **Files:** none. Results in the Deviation log; then a third `/zouj-ai-sdlc:review 0020`.
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6
- [x] **S17**: The 1024-byte check covers every component (review round 3, ebf9b23).
  - **Tests (red first):** in `RealPath::test_real_path_failures`, a 1500-byte path of missing components under a
    missing directory → status 1 and "too long to check"; a multi-byte name (`é`/`€`) whose candidate is 1024 bytes or
    more but fewer than 1024 characters → status 1 (the `LC_ALL=C` byte count). In
    `RealPath::test_guard_proc_and_long_paths`, Write `<repo>/missingdir/<1500 bytes>/x` → exit 2, `G-FAIL-05`.
  - **Code:** `hooks/lib.sh` `real_path`: the length check on `prefix/name` moves before the missing-part branch and
    before the searchable-directory check (R-11).
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-6
- [x] **S18**: `G-FAIL-05` texts name every reason; residuals in the CHANGELOG.
  - **Tests (red first):** `RealPath::test_unresolvable_path_message` asserts the new Procedure line ("a newline, a link
    under /proc, or a path of 1024 bytes or more can't be checked").
  - **Code and docs:** `path_error`'s Procedure line (`hooks/lib.sh`, R-12); `defaults/rules.md` `## G-FAIL-05` (the
    `/proc` and 1024-byte reasons); `CHANGELOG.md` (the 1024-byte rule applies to every path; the pattern-list swap race
    and agent-sent signals listed as known residuals next to SIGKILL and timeouts).
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `defaults/rules.md`, `CHANGELOG.md`.
  - Covers: AC-4, AC-6
- [x] **S19**: Prove the change a fourth time.
  - **Commands:** exactly as S16 (Bash 3.2 in Docker as uid 65534 on a clean `git archive` export, bash 5.3,
    `make check`, `make validate`, the `grep` and scope checks). If Docker can't run, the Bash 3.2 part is recorded as
    not verified, never claimed.
  - **Files:** none. Results in the Deviation log; then a fourth `/zouj-ai-sdlc:review 0020`.
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6
- [x] **S20**: Long Glob/Grep patterns are checked as before S17 (review round 4, 2e09b74).
  - **Tests (red first):** in `RealPath`, a 1200-byte Glob `pattern` and a 1200-byte Grep `glob` → exit 0; a long
    pattern whose `..` collapse it onto a project secret → `G-SEC-06`; a pattern under a real directory more than 1024
    bytes deep (through `long_link`) → `G-FAIL-05`; a `real_path` row: pattern mode on 1500 bytes of missing components
    → status 0, while the default mode still fails. The existing `file_path` and Grep `path` cases stay as they are.
  - **Code:** `hooks/lib.sh` `real_path <path> [pattern]`: in pattern mode the length check runs only when the
    candidate is outside a missing part; `hooks/guard-read.sh` passes `pattern` to its two `real_path` calls for the
    Glob `pattern` and Grep `glob` fields only.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `hooks/guard-read.sh`.
  - Covers: AC-6
- [x] **S21**: The multi-byte length row doesn't depend on `C.UTF-8`.
  - **Test:** the row tries `C.UTF-8`, `C.utf8`, `en_US.UTF-8`, `en_US.utf8` and uses the first in which bash counts
    `€` as one character (a probe); with none, it is skipped with that reason (bash can't count characters, so nothing
    can regress). Shown red on a scratch copy of `lib.sh` without `LC_ALL=C`, under Bash 3.2 (Docker) and bash 5.3.
  - **Files:** `tests/test_shell_hooks.py`.
  - **Test first:** the mutation run is the red evidence (the production code doesn't change); logged.
  - Covers: AC-6
- [x] **S22**: Docs state the residuals and the pattern exception.
  - **Docs:** `docs/enforcement.md` "Not covered" names what the spec and CHANGELOG name (SIGKILL; a stream of signals
    or any signal other than a single TERM/INT/HUP, one the agent sends included; a pattern list swapped between the
    checks and the read; a hook that can't start or times out), claiming no deferred weakness fixed; `CHANGELOG.md`
    names the pattern exception to the 1024-byte rule.
  - **Files:** `docs/enforcement.md`, `CHANGELOG.md`.
  - **Test first:** none (docs only).
  - Covers: AC-6
- [x] **S23**: Prove the corrections.
  - **Commands:** the focused classes, `make check`, `make validate`, the Bash 3.2 suite (as S19) and bash 5.3; the final
    diff inspected for unintended changes. If Docker can't run, the Bash 3.2 part is recorded as not verified.
  - **Files:** none. Results in the Deviation log; then stop for the human (no new review is started by the agent).
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6
- [x] **S24**: Bound the path walk (review round 5, c5056b2).
  - **Tests (red first):** `real_path` (both modes) and `lexical_path` on a 5000-byte input → status 1, "too long to
    check (over 4096 bytes)", and on a 4096-byte pattern with a missing tail (pattern mode) → status 0 (the boundary);
    guard level, each under a 15 s subprocess bound: a 200 KB Read `file_path`, a 200 KB Glob `pattern`, a 200 KB Grep
    `glob` (guard-read) and a 200 KB Write `file_path` (guard-files), all `x/../` repeated → exit 2, `G-FAIL-05`, the
    reason above it.
  - **Code:** `hooks/lib.sh`: `real_path` and `lexical_path` check the input's byte length (`LC_ALL=C`) before the walk.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-6
- [x] **S25**: Docs for the bound and the pattern wording.
  - **Docs:** `CHANGELOG.md`: the 4096-byte bound and why; the pattern sentence says that a pattern's first component
    that doesn't exist, if 1024 bytes or more, is still refused (review NIT). `defaults/rules.md` `## G-FAIL-05`: a path
    over 4096 bytes among the reasons. `hooks/lib.sh` `path_error`'s Procedure already says "a path of 1024 bytes or more",
    which covers it.
  - **Files:** `CHANGELOG.md`, `defaults/rules.md`.
  - **Test first:** none (docs only).
  - Covers: AC-6
- [x] **S26**: Prove the corrections.
  - **Commands:** as S23 (the focused classes, `make check`, `make validate`, Bash 3.2 in Docker as uid 65534 on a clean
    export, bash 5.3), plus the round-5 timing case at 10, 20 and 40 KB and at 200 KB on HEAD, recorded; the diff since
    c5056b2 inspected. If Docker can't run, the Bash 3.2 part is recorded as not verified.
  - **Files:** none. Results in the Deviation log; then stop for the human.
  - **Test first:** none; this step is the verification.
  - Covers: AC-5, AC-6
- [x] **S27**: A budget for the whole walk (review round 6, 40e0ba9).
  - **Tests (red first):** a chain of 40 links (`L_i` → `L_{i+1}/` + about 4 KB of `x/../`) built in the fixture:
    `real_path` on `L1/x` → status 1, "too long to check (over 8192 bytes)", within 15 s; guard level, each under a
    15 s bound → `G-FAIL-05`: Read `L1/x`, Grep with `path` and `glob` through the chain, Write `L1/x`. A chain of 3
    links with 2 KB targets (under the budget) still resolves.
  - **Code:** `hooks/lib.sh` `real_path`: a byte budget starting at the input's length, increased by each target's
    length when it is spliced in, failing over 8192.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-6
- [x] **S28**: Bound the raw input before any path work.
  - **Tests (red first):** each under a 15 s bound → `G-FAIL-05` and the `over 4096 bytes` reason: a 1 MB Write
    `file_path` (guard-files); a 1 MB `file_path` under the test lock (guard-tests); under the test lock, a write command
    with an 8 KB token (guard-bash: a much longer command is held first by the secret-read scan's tokenizer, out of
    scope as (i)). A 4096-byte `file_path` isn't refused by the bound.
  - **Code:** `path_bound <hook> <path>` in `hooks/lib.sh`; called at the top of `guard-files.sh` and `guard-tests.sh`
    (non-empty `file_path`) and on each token in `guard-bash.sh`'s test-lock loop.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `hooks/guard-files.sh`, `hooks/guard-tests.sh`,
    `hooks/guard-bash.sh`.
  - Covers: AC-6
- [x] **S29**: guard-bash reads each test-paths list once per run.
  - **Tests (red first):** under the test lock, a write command of 4000 short tokens ending in a test path →
    `G-TEST-02` within 15 s; the same without a test path → exit 0 within 15 s. The existing call-site tests (an
    unreadable, FIFO or oversized test-paths list → `G-FAIL-06` in guard-bash) stay green.
  - **Code:** `hooks/lib.sh`: `glob_match` split into `read_list` and `match_list` (R-3); `hooks/guard-bash.sh` reads
    the plugin and project test-paths once before the loop and matches each token's `rel_path` against both.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `hooks/guard-bash.sh`.
  - Covers: AC-2, AC-4
- [x] **S30**: Messages and `lexical_path` tests.
  - **Tests (red first):** a refused 200 KB `file_path` gives under 4 KB of stderr, with `…`; `path_error`'s Procedure
    names "a link chain too long to walk". Test-only rows, shown red by mutation: `lexical_path` at 4096 bytes →
    status 0 and at 4097 → 1; a multi-byte input over 4096 bytes in fewer characters → 1 (locale-probed, as S21).
  - **Code:** `hooks/lib.sh`: a 200-byte truncation in `_real_path_fail`, `lexical_path`'s message and `path_error`;
    the Procedure wording.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-6
- [x] **S31**: Docs.
  - **Docs:** `CHANGELOG.md` (the walk budget, the raw-input bound, the single list read; the residual: a slow enough
    host or filesystem); `defaults/rules.md` `G-FAIL-05` (a link chain too long to walk); `docs/enforcement.md` if its
    fail-closed paragraph needs it.
  - **Files:** `CHANGELOG.md`, `defaults/rules.md`, possibly `docs/enforcement.md`.
  - **Test first:** none (docs only).
  - Covers: AC-6
- [x] **S32**: Prove the corrections.
  - **Commands:** as S26, plus timings recorded at HEAD and the base: the 40-link chain (Read, Grep, Write), the test
    lock at 500 and 4000 tokens, a 1 MB `file_path`, and the (i) residual (a 64 KB command) at HEAD and the base. The diff since 40e0ba9 inspected. If Docker can't run, the Bash 3.2
    part is recorded as not verified.
  - **Files:** none. Results in the Deviation log; then stop for the human.
  - **Test first:** none; this step is the verification.
  - Covers: AC-2, AC-4, AC-5, AC-6
- [x] **S33**: Refuse an extglob operator in a pattern list (review round 7 HIGH, ddd5d93).
  - **Tests (red first):** `read_list` on a list holding each of `?(`, `*(`, `+(`, `@(`, `!(` (in a glob, and in a
    comment) → status 2; a list without them → 0. Guard level, each under a 15 s bound, in a repo **without**
    `.aiops/` whose `.aiops/config/secret-paths` holds `*(?|??|???)*(?|??|???)! slow`: Grep `{path: "~/./././././."}`
    and Read of a 30-character path (guard-read), Write of a 30-character path (guard-files) → `G-FAIL-06`. The same
    line in a project `test-paths` under the lock (guard-tests, guard-bash) → `G-FAIL-06`. `list_error`'s new wording
    (reason and Procedure, R-7).
  - **Code:** `hooks/lib.sh`: the check in `read_list` after the read (quoted literals, Bash 3.2 safe); `list_error`'s
    wording.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-2
- [x] **S34**: A missing shipped list fails closed.
  - **Tests (red first):** in a plugin copy, with each of `defaults/secret-paths`, `defaults/toolchain-paths`,
    `defaults/protected-paths` (initialized repo) and `defaults/test-paths` (under the lock) removed, every caller of
    that list → `G-FAIL-06`: Read and Write of `.env`; an outside-repo Write; a Write in the repo; guard-tests and
    guard-bash. Absent project lists still behave as before (the existing tests).
  - **Code:** `hooks/lib.sh` `config_match`: `[[ -e "$PLUGIN_ROOT/defaults/$3" || -L … ]] || return 2` before the
    match; `hooks/guard-bash.sh`: `tp_default`'s status 1 is an error.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `hooks/guard-bash.sh`.
  - Covers: AC-2
- [x] **S35**: The test lock checks the normalised forms.
  - **Tests (red first):** with the lock set: Edit of `src/../tests/test_x.py`, of its absolute form, of
    `tests/./test_x.py` and of `tests//test_x.py`, and of `src/t/test_x.py` with `src/t` → `../tests` → `G-TEST-02`
    (guard-tests); `sed -i s/x/y/ src/../tests/test_x.py` and `tests//test_x.py` → `G-TEST-02` (guard-bash); 1000
    tokens `a/../b<i>` with no test path → exit 0 within 15 s. Without the lock, the same Edits are allowed.
  - **Code:** `hooks/guard-tests.sh`: the lexical and physical forms (R-12), `path_error` on failure;
    `hooks/guard-bash.sh`: a token holding `..`, `/./` or `//` is also matched as `lexical_path` from the root.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/guard-tests.sh`, `hooks/guard-bash.sh`.
  - Covers: AC-2, AC-6
- [x] **S36**: Messages and the credential scan's status.
  - **Tests (red first):** a 3.9 KB Glob `pattern` matching a secret → `G-SEC-06` with under 1 KB of stderr and `…`;
    likewise `G-SEC-04` (a long `.env` path under a deep directory) and `G-TEST-02`. A `grep` stub exiting 3 first on
    PATH → a Write with no credential gives `G-FAIL-05` and "credential scan failed (exit 3)"; with a stub exiting 1,
    the Write is allowed. Under the lock, an 8 KB non-path word → "a word of the command is too long to check".
  - **Code:** `hooks/guard-read.sh`, `hooks/guard-files.sh`, `hooks/guard-tests.sh`, `hooks/guard-bash.sh`:
    `short_path` in those messages; `hooks/guard-files.sh`: the credential regex in a variable, its status captured;
    `hooks/lib.sh` `path_bound`: an optional wording for a word.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/guard-read.sh`, `hooks/guard-files.sh`, `hooks/guard-tests.sh`,
    `hooks/guard-bash.sh`, `hooks/lib.sh`.
  - Covers: AC-1, AC-6
- [x] **S37**: An unflagged exit 2 is reported.
  - **Tests (red first):** in each guard, a stub that exits 2 on an allowed call (`tr` for guard-bash, `jq` for the
    others) → exit 2, `G-FAIL-05`, "failed internally (exit 2)"; `_guard_blocked=1` preset in the environment changes
    nothing; a sample intentional block per guard prints no `G-FAIL-05`; a TERM still prints one message. Structure:
    `_guard_blocked=0` and `_guard_block` before `source`; no `exit 2` in the five guards outside `_guard_block`,
    `_guard_signal` and `_guard_exit`; in `lib.sh`, each `exit 2` follows `_guard_blocked=1`.
  - **Code:** the five guards: the flag, `_guard_block`, the trap's check, `_guard_signal` sets the flag, every
    intentional `exit 2` becomes `_guard_block`; `hooks/lib.sh`: `_guard_blocked=1; exit 2` in `fail_closed`,
    `list_error`, `path_error`.
  - **Files:** `tests/test_shell_hooks.py`, the five guards, `hooks/lib.sh`.
  - Covers: AC-1, AC-4
- [x] **S38**: guard-files resolves `$HOME` and the PATH directories once.
  - **Test first:** a refactor without a behaviour change, so no red: the existing toolchain tests
    (`test_guard_files_decisions_without_gnu_realpath`, the G-TOOL-04 cases) are the net, run before and after.
  - **Code:** `hooks/guard-files.sh`: `home_real` and the resolved writable PATH directories computed once, lazily,
    before the first outside-repo form.
  - **Files:** `hooks/guard-files.sh`.
  - Covers: AC-4
- [x] **S39**: Docs.
  - **Docs:** `CHANGELOG.md` (extglob lists refused, shipped lists required, the test lock's forms, the unflagged exit
    2, the credential scan status, short messages); `defaults/rules.md` `G-FAIL-05` and `G-FAIL-06`; `docs/enforcement.md`
    if its fail-closed paragraph needs it; `docs/architecture.md`'s threat-model rows if they describe list matching.
  - **Files:** `CHANGELOG.md`, `defaults/rules.md`, possibly `docs/enforcement.md`, `docs/architecture.md`.
  - **Test first:** none (docs only).
  - Covers: AC-2
- [x] **S40**: Prove the corrections.
  - **Commands:** as S32, plus timings at HEAD and the base: the extglob list through Grep on `~` (HEAD blocks within
    seconds; the base held past the timeout), 1000 `..` tokens under the lock. The diff since ddd5d93 inspected. If
    Docker can't run, the Bash 3.2 part is recorded as not verified.
  - **Files:** none. Results in the Deviation log; then stop for the human.
  - **Test first:** none; this step is the verification.
  - Covers: AC-1, AC-2, AC-4, AC-5, AC-6
- [x] **S41**: The lexical form of a token without a subshell (review round 8 MEDIUM, NEW in S35).
  - **Tests (red first):** under the lock, the time the lock adds (with the lock minus without it, same command) for
    3000 `../x<i>` tokens is at most 1.5 times that for 3000 `x<i>` tokens, plus 1 s; `lexical_to v <path>` sets `v`
    to `lexical_path`'s output for the existing table rows and returns 1 with the same message on a newline or an
    input over 4096 bytes. `TestLockForms` stays green.
  - **Code:** `hooks/lib.sh`: `lexical_to <var> <path>` (the walk, assigned with `printf -v`), `lexical_path` prints
    through it; `hooks/guard-bash.sh`: a relative token is made absolute from the root and passed to `lexical_to`.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`, `hooks/guard-bash.sh`.
  - Covers: AC-2
- [x] **S42**: Refuse a pattern with more than two `*`.
  - **Tests (red first):** `read_list` on a list with `*a*a*b x` → 2; with `*/.aws/* x` (two) and a comment holding
    `***` → 0; every caller with a project list `*a*a*b x` → `G-FAIL-06` (the call sites of S33). The shipped lists
    hold at most two (checked). Bash 3.2: the S48 run.
  - **Code:** `hooks/lib.sh` `read_list`: after the extglob check, a loop over the content's non-comment lines,
    counting `*` in the first field; `list_error`'s Procedure names "at most two '*' per pattern".
  - **Files:** `tests/test_shell_hooks.py`, `hooks/lib.sh`.
  - Covers: AC-2
- [x] **S43**: The secret-read scan's lists fail closed.
  - **Tests (red first):** `tests/test_secret_scan.py` (or the existing scan tests): with the plugin's
    `defaults/secret-paths` removed, or a directory in its place, `patterns()` raises; a project list that is a
    directory raises; an absent project list doesn't. Guard level (plugin copy): Bash `cat .env` → `G-FAIL-03` with
    the plugin list removed; Grep through guard-read likewise.
  - **Code:** `lib/sdlc_engine/secret_scan.py` `patterns()`.
  - **Files:** the test file, `lib/sdlc_engine/secret_scan.py`.
  - Covers: AC-2
- [x] **S44**: The test lock sees stuck redirections and inner quotes.
  - **Tests (red first):** with the lock set, guard-bash → `G-TEST-02` for `echo x >>tests/test_x.py`,
    `echo x 2>tests/test_x.py`, `echo x &>tests/test_x.py`, `echo x 1>tests/test_x.py`, `echo x >|tests/test_x.py`,
    `echo x>tests/test_x.py`, `cp a 'tests'/test_x.py`, `cp a "tests"/test_x.py`; `echo x > src/app.py 2>&1` → 0.
  - **Code:** `hooks/guard-bash.sh`: the tokens come from `u` with `<>|&;()` replaced by spaces.
  - **Files:** `tests/test_shell_hooks.py`, `hooks/guard-bash.sh`.
  - Covers: AC-2
- [x] **S45**: guard-deploy's bound; short echoes.
  - **Tests (red first):** a Bash command of 70 KB (padding, then a prod deploy) → `G-FAIL-05` "too long to check
    (over 65536 bytes)" within 15 s, stderr under 1 KB; a 60 KB harmless command → 0; a prod deploy with a 3 KB
    padding → `G-DEPLOY-01` with stderr under 1 KB. guard-files: `G-TOOL-01` and `G-TOOL-04` with a 3.8 KB path →
    stderr under 1 KB with `…`.
  - **Code:** `hooks/guard-deploy.sh` (the bound before the regexes, `short_path` in `G-DEPLOY-01`);
    `hooks/guard-files.sh` (`short_path` in `G-TOOL-01`, `G-TOOL-04`).
  - **Files:** `tests/test_shell_hooks.py`, `hooks/guard-deploy.sh`, `hooks/guard-files.sh`.
  - Covers: AC-1, AC-6
- [x] **S46**: Test gaps from the verifier.
  - **Tests (test-only, red by mutation as in S30):** `test_lib_sh_load_failures` asserts `G-FAIL-05` in every case
    (no "if BLOCKED" allowance); a `readlink` stub that fails on a link → `G-FAIL-05` with "readlink failed" (red with
    the `|| _real_path_fail` removed); a link under `/proc/<pid>/` (`/proc/<pid>/cwd/x`) → `G-FAIL-05` (red with the
    `/proc/*` case removed). An empty symlink target can't be made on Linux: recorded, not tested.
  - **Files:** `tests/test_shell_hooks.py`.
  - Covers: AC-1, AC-6
- [x] **S47**: Docs.
  - **Docs:** `CHANGELOG.md` (S41-S45; the two-star cap; the scan's lists; the redirections; the deploy bound; (i)
    narrowed; the case-insensitive note), `defaults/rules` (`G-FAIL-06` summary, R-9), `defaults/rules.md`
    (`G-FAIL-03`, `G-FAIL-05`, `G-FAIL-06`), `docs/enforcement.md` ((j) and the new causes).
  - **Files:** `CHANGELOG.md`, `defaults/rules`, `defaults/rules.md`, `docs/enforcement.md`.
  - **Test first:** none (docs; `tests/test_rules.py` keeps the registry consistent).
  - Covers: AC-2
- [x] **S48**: Prove the corrections.
  - **Commands:** as S40, plus timings at HEAD and the base: 15000 `..` tokens under the lock; a 3-star list on
    Bash 3.2 (guard-read, a 160-character path); a 252 KB padded prod deploy (guard-deploy); the stuck redirections.
    The Bash 3.2 classes plus the scan tests. The diff since ef3e56c inspected.
  - **Files:** none. Results in the Deviation log; then stop for the human.
  - **Test first:** none; this step is the verification.
  - Covers: AC-1, AC-2, AC-4, AC-5, AC-6

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The EXIT trap changes an intentional exit | low | high (an allow becomes a block, or the reverse) | it keeps 0 and 2; `test_intentional_exits_unchanged` and the whole existing suite |
| A call-site rewrite trips `set -e` (an unguarded `rc` capture) | medium | high (exit 1 → now G-FAIL-05: blocks everything) | only `\|\| rc=$?` and `&&` forms; S2 tests per call site |
| mode-000 tests pass vacuously as root | medium in CI containers | medium | skip with a reason when `os.geteuid() == 0`; S5 runs Bash 3.2 as uid 65534 |
| Bash 3.2 container needs packages (`apk add`) | medium | low | fall back to the plain-bash scenario script; log it |
| Anaconda's `ruff` reformats the repo if the hooks load | high if loaded | high | `git status` after each edit; restore anything outside the step |
| macOS behaviour differs (BSD `cat`, `readlink`, `/bin/bash`) | unknown | medium | not claimed; listed as outstanding in review.md |
| A future success path forgets `_guard_allow` | medium | medium (that call blocks: fail closed) | the structure test (no bare `exit 0`) |
| `_guard_allow` placed after a command that can fail turns an error into an allow | low | high | the structure test allows it only alone or after a `[[ … ]]`/`(( … ))` test |
| `real_path` differs from GNU `-m` in an untested case | low | high (a missed plugin or toolchain path) | the table test, compared with GNU where available, and the guard decision tests |
| `readlink` missing or different on a platform | low | medium (resolution fails → blocks) | no options used; part of the outstanding macOS validation |
| The component-by-component `real_path` disagrees with GNU somewhere | low | high (a missed plugin, toolchain or secret path) | the table compared with GNU, plus the guard decision tests (S8) |
| The two-form check blocks a path only one form reaches | medium | low (a false block, fail closed) | accepted design (spec flag "Two path forms"); the review reports any |
| A FIFO test hangs the suite | low | medium | every non-regular-list case runs with a subprocess timeout (S9) |
| Signal traps change an intentional exit | low | high | the existing exit tests, the structure test, `test_signal_is_reported` |
| The 8192-byte walk budget refuses a genuine link chain | very low | low (a false block, fail closed) | real chains are a few short links; S27 keeps a 3-link chain resolving |
| Splitting `glob_match` changes a list decision | low | high | `glob_match` stays read-then-match; the existing call-site and shipped-list tests (S29) |
| The 4096-byte bound blocks a genuine input that long | very low | low (a false block, fail closed) | no path the kernel can open is longer (Linux PATH_MAX); a Glob pattern that long is unusual |
| The 1024-byte limit blocks a genuine long path (since S17 also a new one, missing parts included) | low | low (a false block, fail closed) | accepted (spec flag "Not exhaustive", R-11) |
| Refusing every link under `/proc/` blocks a harmless one | low | low | Write never needs `/proc`; Read of a `/proc` link fails closed |
| The two-star cap refuses a human's pattern | low | low (a `G-FAIL-06` block naming the cap) | no shipped or scaffold list has more than two; the Procedure says so |
| The 64 KB deploy bound blocks a genuine long command | low | low (a false block, fail closed) | a Bash command that long is rare; the Procedure says to split it |
| The ratio timing test is flaky on a loaded machine | medium | low | it compares two runs of the same machine, with a 1 s allowance |
| Refusing extglob operators blocks a human's list | low | low (a G-FAIL-06 block naming the cause) | no shipped or scaffold list uses one; the Procedure names the operators |
| The flag change makes an intentional block print a second message | medium | low (noise) | S37's per-guard sample and the structure test (no unflagged `exit 2`) |
| A required shipped list breaks a test fixture that runs a guard without `defaults/` | medium | low | the fixture copies `defaults/`; the suite shows any |
| The size check slows every list read | low | low | it reads at most 1 MiB + 1 byte of a list; shipped lists are under 2 KB |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_shell_hooks.py::GuardFailClosed::test_unexpected_exit_from_a_failing_command`, `test_unexpected_exit_127`, `test_missing_lib_sh_in_every_guard`, `test_unset_home`; S5: `test_lib_sh_load_failures`, `test_lib_sh_exit_0`, `test_unset_variable_after_source`, `test_bare_exit_0_is_not_an_allow`, `test_error_before_allow`, `test_allow_in_a_child_does_not_authorize`, `test_preset_allow_flag_is_ignored`, `test_closed_stderr_still_blocks`; S11: `test_signal_is_reported`; S36: the credential-scan status; S37: the unflagged exit 2; S45: the deploy bound; S46: the unconditional `lib.sh` ids; S7 and S12 under Bash 3.2 | integration (hook copies) | every unexpected exit, and every exit 0 without `_guard_allow`, → exit 2, G-FAIL-05 |
| AC-2 | `tests/test_shell_hooks.py::PatternListErrors` (status contract, no fall-through, `is_test_path`, six call sites × two list locations, absent lists unchanged); S9: `test_glob_match_non_regular_list`, `test_fifo_list_at_a_call_site`; S11: `test_list_absent_relative_path`; S14: `test_glob_match_oversized_list`, `test_oversized_list_at_a_call_site`; S33: the extglob rows and guard cases; S34: the missing shipped-list cases; S35: the test-lock forms; S41: the `..` token cost; S42: the two-star cap; S43: the scan's lists; S44: the redirections | unit + integration | read errors, non-regular, oversized and extglob lists, and a missing shipped list, fail closed through every caller; absent project lists unchanged; the test lock sees `..`, `.`, `//` and links |
| AC-3 | `tests/test_shell_hooks.py::ParserStatus::test_failing_parser_reports_its_status`, `test_missing_parser_keeps_its_message`; `Ids::test_fail_closed_paths_carry_ids` | integration | the parser status in G-FAIL-02 |
| AC-4 | `GuardFailClosed::test_normaliser_before_source_and_no_err_trap`, `test_intentional_exits_unchanged`, `test_explicit_allow_structure`; `RealPath::test_no_realpath_in_hooks`; `PatternListErrors::test_last_line_without_newline_matches`, `test_matching_equivalent_on_shipped_lists`; S10: `RealPath::test_empty_file_path_is_allowed`; the existing suite; `tests/test_rules.py::Coverage` | unit + structure | exits unchanged (an empty `file_path` too), flag/allow/trap placement, no bare `exit 0`/`exec`/ERR trap/`realpath`, matching identical but for the last line |
| AC-5 | S7, S12, S16, S19, S23, S26, S32, S40 and S48 commands (`make check`, `make validate`, `bash -n` and the classes under `bash:3.2` as non-root and under bash 5.3) | repo + container | green on Linux bash 5.3 and Bash 3.2 |
| AC-6 | `tests/test_shell_hooks.py::RealPath::test_real_path_table`, `test_real_path_failures`, `test_guard_files_decisions_without_gnu_realpath`, `test_guard_read_decisions_without_gnu_realpath`; S8: `test_lexical_path_table`, `test_guard_files_reappearing_symlinks`, `test_guard_files_lexical_form`, `test_guard_read_reappearing_and_lexical`; S11: `test_unresolvable_path_message`; S13: `test_guard_proc_and_long_paths`, `test_guard_newline_and_lexical_plugin` (and the new `test_real_path_failures` rows); S17: the missing-tail and multi-byte rows, the missing-tail Write; S18: the Procedure wording; S20: `test_real_path_pattern_mode`, `test_guard_read_long_patterns`; S21: `test_real_path_counts_bytes`; S24: the over-4096-byte rows and guard cases; S27: the link-chain rows and guard cases; S28: the raw-input cases; S30: the truncation, Procedure and `lexical_path` rows; S36: the short block messages; S45: `G-TOOL-01`/`G-TOOL-04`; S46: `readlink` failure and `/proc/<pid>`; S7, S12, S16, S19, S23, S26, S32, S40 and S48 under Bash 3.2 | unit + integration | the same decisions without GNU `realpath`, reappearing components included; either path form blocks; loops, bad parents, newlines, `/proc` links and over-long paths block with a clear message; no unresolved fallback |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-11-26 | S3 | `defaults/rules` (G-FAIL-02 summary) and `defaults/rules.md` (its Why/Instead) also changed; the plan listed only `hooks/lib.sh` and the guards | the registry and `sdlc why G-FAIL-02` would otherwise describe only the no-parser case the new message no longer covers alone | 6e196ff |
| 2026-11-26 | S4 | `docs/enforcement.md`'s Definition of done row and the Stop entry in Components now describe when the Stop hook runs `make check` and when it doesn't (clean tree, second stop, spike without a test lock, `SKIP_STOP_VERIFY=1`, no `make`); the plan's S4 named only the fail-closed paragraph | requested by zoujagger for S4 (audit finding F3: the doc said the Stop hook "requires `make check` green"); docs only, matching `hooks/stop-verify.sh` | b8f4f63 |
| 2026-11-26 | S4 | `README.md` also changed: the comparison table's Definition of done and the Engineering practices bullet now say when the Stop hook runs `make check`; the plan didn't list the README | requested by zoujagger after S4, to match `docs/enforcement.md` and `hooks/stop-verify.sh`; docs only | 1bb00ce |
| 2026-11-26 | S4 | `README.md` (How it works, state 4, and the note under the table) and `docs/sdlc.md` (Continuous validation) also changed: state 4 ends when the plan's steps are ticked, and the Stop hook runs `make check` only on uncommitted changes or a test lock | requested by zoujagger before S5, to match `lib/sdlc_engine/machine.py` (`_evaluate`) and `hooks/stop-verify.sh`; docs only | ed00ca2 |
| 2026-11-26 | S4 | `README.md`'s state diagram: the 4 → 5 edge reads `all steps [x]` (it also said `make check green`) | requested by zoujagger, same correction as the How it works table; docs only | 7215685 |
| 2026-11-27 | S5-S7 | The old S5 (verification) failed under Bash 3.2 (fatal shell errors reach the EXIT trap as status 0; GNU `realpath -m` is missing on BusyBox; a closed stderr turns a block into exit 1). It is replaced by S5 (explicit authorization, C1-C2), S6 (`real_path`, C3-C4) and S7 (verification). The intent, spec and plan were amended; AC-1, AC-4 and AC-5 extended, AC-6 added; the three gates are re-approved by zoujagger | requested and approved by zoujagger after the S5 investigation and its review | b6b7266 |
| 2026-11-27 | S5 | The closed-stderr fail-open (C1) also occurs on bash 5.3, not only Bash 3.2: the committed S1 `guard-bash` exited 1 on a block with stderr closed in every form tested; the review's probe that showed 2 was flawed. `test_closed_stderr_still_blocks` is red on bash 5.3 (7c792e6) and green after S5 | found while writing the S5 tests; no change to the plan's steps | 725478b |
| 2026-11-27 | S6 | `GuardFailClosed::test_unexpected_exit_127` (E2, an S1 test) changed: it stubbed `realpath` to exit 127, which no longer reaches any guard once S6 removes `realpath`; it now stubs `cat` (run by every guard) to exit 127. Same assertion: exit 2, `G-FAIL-05`, "exit 127" | the S6 code removed the fault the test injected; the test passes before and after S6 (10c3e4f), so it isn't weakened | d768c5b |
| 2026-11-27 | S7 | `GuardFailClosed::test_missing_lib_sh_in_every_guard` (E5, an S1 test) now accepts `exit N` or `exited 0 without an explicit allow`: under Bash 3.2 the failed `source` reaches the trap as 0, so the guard blocks with the second message. Still exit 2 and `G-FAIL-05` in all five guards | the first S7 run under Bash 3.2 failed only on this assertion (the guards blocked correctly); fixed by zoujagger's decision | e8641c2 |
| 2026-11-27 | S7 | Results. **Bash 3.2** (`bash:3.2` sha256:2556c2da…, GNU bash 3.2.57 musl, BusyBox `readlink`, no `realpath -m`; python3 3.12.16, jq 1.8.2, git, ssh-keygen and make added by `apk`; `/bin/bash` linked to `/usr/local/bin/bash`; tests run as uid 65534 on a read-only `git archive` export of e8641c2): `bash -n` OK on the five guards and `lib.sh`; `GuardFailClosed`, `PatternListErrors`, `ParserStatus`, `RealPath`, `Ids`, `ShellHooks`: 66 tests OK, none skipped (the mode-000 cases ran). The first run's two errors and one failure were the container setup (no `make`; `/bin/bash` absent; `.ruff_cache` unreadable to uid 65534 in the working-tree mount), fixed by the setup above. **bash 5.3.9** (host, GNU tools): the same classes OK; `make check` 611 tests OK, 3 skipped (`test_playbook` `CommandWalk`/`CoreWalk`/`Mutation.test_detection_changes_only_the_makefile`, which runs once on the `Playbook` base class by design; unrelated to 0020); `make validate` passed with the existing root `CLAUDE.md` warning. `grep`: no bare `exit 0` and no `exec` in the five guards, no `realpath` in `hooks/`. Scope (`git diff --name-only <merge-base>...HEAD`): S1-S6's files, `.aiops/0020-*`, and the README/docs fixes logged above. **Not verified:** native macOS (`/bin/bash` 3.2, BSD `cat` and `readlink`); a hook that can't start, times out or is killed (outside 0020) | the verification itself | e8641c2 |
| 2026-11-27 | S8-S12 | The review (2d4173a) requested changes: `real_path` left a symlink after `missing/..` unresolved (`G-TOOL-04`/`G-SEC-06` bypass); a FIFO or device pattern list hung the guard; an empty `file_path` resolved to the repo root. S8-S12 added; spec AC-1, AC-2, AC-4, AC-6 and R-1, R-2, R-3, R-11, R-12 amended; zoujagger chose both path forms (either blocks), signal traps that exit 2, and `path_error` under `G-FAIL-05`. Spec and plan re-approved by zoujagger | requested and approved by zoujagger after the review | 8072359 |
| 2026-11-27 | S8 | For `..`, `real_path` takes the text parent of its prefix instead of running `cd -P -- "$prefix/.." && pwd -P` (spec R-11): the prefix is physical at that point (every symlink in it already replaced, every existing directory reached through its real name), so its text parent is its physical parent; this drops a `cd` per `..` and gives the same results (all 18 rows of the table, each compared with GNU `realpath -m` where present) | simpler and equivalent; no behaviour difference | ae428af |
| 2026-11-27 | S12 | `GuardFailClosed::test_signal_is_reported` (an S11 test) now waits for the guard and reads stderr instead of calling `communicate()` after closing stdin, which Python 3.12 rejects ("I/O operation on closed file"; Python 3.14 tolerated it). Same assertions | the first S12 run under Bash 3.2 (Python 3.12 in the container) errored in this harness only, before any signal was sent; fixed by zoujagger's decision | d3b2e7d |
| 2026-11-27 | S12 | Results. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, BusyBox `readlink`, no `realpath -m`; python3 3.12.16, jq 1.8.2, git, ssh-keygen and make added by `apk`; `/bin/bash` linked to `/usr/local/bin/bash`; tests run as uid 65534 on a read-only `git archive` export of d3b2e7d): `bash -n` OK on the five guards and `lib.sh`; `GuardFailClosed`, `PatternListErrors`, `ParserStatus`, `RealPath`, `Ids`, `ShellHooks`: 76 tests OK, none skipped (the mode-000 cases and the TERM/INT/HUP cases ran). **bash 5.3.9** (host, GNU tools): the same classes OK; `make check` 621 tests OK, 3 skipped (`test_playbook` `CommandWalk`/`CoreWalk`/`Mutation.test_detection_changes_only_the_makefile`, run once on `Playbook` by design; unrelated to 0020); `make validate` passed with the existing root `CLAUDE.md` warning. `grep`: no bare `exit 0` and no `exec` in the five guards; no `realpath` in `hooks/`; each guard has exactly four `trap` lines (EXIT, TERM, INT, HUP). Scope (`git diff --name-only <merge-base>...HEAD`): S1-S11's files, `.aiops/0020-*` (with review.md), and the README/docs fixes logged above. **Not verified:** native macOS (`/bin/bash` 3.2, BSD `cat` and `readlink`); SIGKILL, and a hook that can't start or times out (outside 0020). The CHANGELOG still says only "Tested on Linux" (S12 changes no file) | the verification itself | d3b2e7d |
| 2026-11-27 | S13-S16 | Review round 2 (b490b3c) requested changes: `real_path` resolved `/proc/self` in its `readlink` child (new HIGH). S13-S16 added; spec AC-2, AC-6, R-3, R-7, R-11 and the flags amended (the E7 flag corrected). By zoujagger's decision, two pre-existing issues are fixed here (a resolved path long enough to hide links; a huge sparse pattern list) and three are recorded for a future intent with W17 (a symlinked project root, a list linked to a secret, Grep through a link to `$HOME`). Spec and plan re-approved by zoujagger | requested and approved by zoujagger after review round 2 | 3ec2d27 |
| 2026-11-27 | S13 | `real_path` sets `LC_ALL=C` locally so `${#q}` counts bytes, not characters (the spec's 1024-byte limit; in a UTF-8 locale a multi-byte name would be undercounted) | needed to implement R-11's limit in bytes; no other behaviour change (`real_path` runs in `$(…)`) | db07db6 |
| 2026-11-27 | S15 | `defaults/rules` (the `G-FAIL-06` registry line) also changed, to "a pattern list isn't a readable regular file"; the plan named only `defaults/rules.md` | `sdlc why G-FAIL-06` and the registry would otherwise keep the old "can't be read" summary | b53e4f2 |
| 2026-11-27 | S16 | Results. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, BusyBox `readlink` and `head`, no `realpath -m`; python3 3.12.16, jq 1.8.2, git, ssh-keygen and make added by `apk`; `/bin/bash` linked; tests run as uid 65534 on a read-only `git archive` export of 06ea7ce): `bash -n` OK on the five guards and `lib.sh`; `GuardFailClosed`, `PatternListErrors`, `ParserStatus`, `RealPath`, `Ids`, `ShellHooks`: 80 tests OK, none skipped (the mode-000, signal, `/proc` and oversized-list cases ran). **bash 5.3.9** (host): the same 80 tests OK; `make check` 625 tests OK, 3 skipped (`test_playbook` `CommandWalk`/`CoreWalk`/`Mutation.test_detection_changes_only_the_makefile`, run once on `Playbook` by design; unrelated); `make validate` passed with the existing root `CLAUDE.md` warning. `grep`: no bare `exit 0` and no `exec` in the five guards; no `realpath` in `hooks/`; four `trap` lines per guard. Scope (`git diff --name-only <merge-base>...HEAD`): S1-S15's files, `.aiops/0020-*`, and the README/docs fixes logged above. **Not verified:** native macOS (`/bin/bash` 3.2, BSD `cat`, `head`, `readlink`); SIGKILL, and a hook that can't start or times out (outside 0020) | the verification itself | 06ea7ce |
| 2026-11-27 | S17-S19 | Round-3 review CHANGES_REQUESTED (ebf9b23, 90/100): S17-S19 added; spec R-11 (the length check first, missing parts included), R-12 (the Procedure names every reason) and the E7, time-of-check and Signals flags amended; the pattern-list swap race (f) and agent-sent signals (g) deferred to the future intent by zoujagger's decision | AC-6 partial on its wording; three flags overstated two pre-existing MEDIUMs | (this commit) |
| 2026-11-27 | S19 | Results. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, BusyBox tools, no `realpath -m`; packages by `apk`; `/bin/bash` linked; uid 65534; read-only `git archive` export of 408bc80): `bash -n` OK on the five guards and `lib.sh`; the six classes: 80 tests OK, none skipped. **bash 5.3.9**: the same 80 OK; `make check` 625 OK, 3 skipped (the inherited `test_playbook` ones, by design); `make validate` passed (existing root `CLAUDE.md` warning). `grep`: no bare `exit 0`, no `exec`, no `realpath`, four `trap` lines per guard. Scope: unchanged from S16. **Not verified:** native macOS; SIGKILL, signal streams, a swapped list, and hooks that can't start or time out (recorded residuals) | the verification itself | 408bc80 |
| 2026-11-27 | S20-S23 | Review round 4 PASS 96 (2e09b74) with four MINOR items, corrected by zoujagger's decision: S20-S23 added; spec R-11, AC-6 and the "Not exhaustive" flag amended for pattern mode (S17 had made Glob/Grep patterns of 1024+ bytes a false `G-FAIL-05` block, reproduced: rc 2 at HEAD, rc 0 before S17 and at the base). The fourth item: the S17/S18 red commits (128c51e, 102962e) carry no `Red:` trailer; history is not rewritten for it; two reviewers independently re-ran both from `git archive` exports and reproduced the expected failures (3 for S17, 2 for S18) | review round 4 | (this commit) |
| 2026-11-27 | S21 | The multi-byte row moved out of `test_real_path_failures` into its own `test_real_path_counts_bytes` (a skip needs its own test). Red evidence by mutation (production code unchanged): a scratch copy of `lib.sh` without `LC_ALL=C` fails it under bash 5.3 and Bash 3.2.57 (`bash:3.2`, uid 65534); the unchanged copy passes, not skipped, on both (the probe chose `C.UTF-8`) | the plan named only the row; test-only step | 1290a90 |
| 2026-11-27 | S23 | Results. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, no `realpath -m`; packages by `apk`; `/bin/bash` linked; uid 65534; read-only `git archive` export of f495bfa): `bash -n` OK on the five guards and `lib.sh`; the six classes: 83 tests OK, none skipped (the new `test_real_path_counts_bytes` ran). **bash 5.3.9**: the same 83 OK; `make check` 628 OK, 3 skipped (the inherited `test_playbook` ones, by design); `make validate` passed (existing root `CLAUDE.md` warning). `grep`: no bare `exit 0`, no `exec`, no `realpath`, four `trap` lines per guard. Diff since 2e09b74 inspected: only `hooks/lib.sh` (pattern mode), `hooks/guard-read.sh` (mode for the Glob `pattern` and Grep `glob` fields), the tests, `docs/enforcement.md`, `CHANGELOG.md` and the two artifacts. The round-4 review is now stale (code changed after its commit). **Not verified:** native macOS; the recorded residuals | the verification itself | f495bfa |
| 2026-11-27 | S24-S26 | Review round 5 CHANGES_REQUESTED 93 (c5056b2): `real_path` and `lexical_path` are quadratic in the input's length, so a long path made a guard run until the hook timed out (new against the base since S6; reproduced: 2.0/7.1/26.5 s at 10/20/40 KB, base 0.1-0.4 s). S24-S26 added by zoujagger's decision ("fix all"); spec R-11, the `lexical_path` requirement, AC-6 and E7 amended; (h) recorded; the AC-6 test definition now names the S20/S21 tests (round-5 MINOR) | review round 5 | (this commit) |
| 2026-11-27 | S26 | Results. **Timing** (guard-read, Read of `x/../`…`README.md`): HEAD blocks with `G-FAIL-05` in 0.04 s at 10, 20 and 40 KB and 0.07 s at 200 KB (round 5: 2.0, 7.1, 26.5 s); the base allows them (`README.md` isn't secret) in 0.11, 0.19, 0.43 and 13.65 s; the worst case under the bound (a 4094-byte path) takes 0.29 s. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, uid 65534, read-only export of 86d7e02): `bash -n` OK on the five guards and `lib.sh`; the six classes: 85 tests OK, none skipped. **bash 5.3.9**: the same 85 OK; `make check` 630 OK, 3 skipped (the inherited `test_playbook` ones); `make validate` passed (existing root `CLAUDE.md` warning). `grep`: no bare `exit 0`, no `exec`, no `realpath`, four `trap` lines per guard. Diff since c5056b2: `hooks/lib.sh` (the bound in `real_path` and `lexical_path`), the tests, `CHANGELOG.md`, `defaults/rules.md`, the two artifacts. After the verification, 7859417 re-wrapped one comment in `lib.sh` (no code change; `bash -n` and `RealPath` re-run OK). The round-5 review is stale. **Not verified:** native macOS; the recorded residuals | the verification itself | 86d7e02 |
| 2026-11-27 | S27-S32 | Review round 6 CHANGES_REQUESTED 86 (40e0ba9): a symlink chain re-grew `real_path`'s walk past the 4096-byte input bound (reproduced: 1.6/5.9/16.2 s through 5/10/15 links; 204 s at 40 for the verifier), and guard-bash under the test lock read the test-paths lists once per token (reproduced: 0.9 s base vs 7.3 s at 500 tokens). S27-S32 added by zoujagger's decision ("Total budget + fix all"); spec R-3, R-6, R-11, R-12, AC-2, AC-6 and E7 amended | review round 6 | (this commit) |
| 2026-11-27 | S28 | S28's guard-bash case (a 1 MB token) still timed out after `path_bound`: the time is in the secret-read scan (`hooks/guard-bash.sh:91` → `lib/sdlc_engine/secret_scan.py`), whose shell tokenizer is quadratic in the command's length (profile at 16 KB: 1.1 of 1.4 s in `str.join`, likely `lib/sdlc_engine/shell.py:188`); 21.8 s at 64 KB at HEAD and at the base. Stopped and reported; zoujagger chose to keep 0020 to the bash guards: the case uses an 8 KB token, and the tokenizer is recorded as (i) for a separate intent; spec and plan amended. The S28 red commit stays as committed; the test change lands with the green commit | a pre-existing cause outside 0020's scope | (this commit) |
| 2026-11-27 | S29 | guard-bash inlines `rel_path`'s prefix strip (`${tok#"$root"/}`, then `./`) instead of calling it per token, and reads both lists before the loop, so an unreadable project test-paths list now fails closed even when a token would have matched the plugin list first | a subshell per token kept most of the cost; reading first is stricter (fails closed earlier), never looser | 4c31c56 |
| 2026-11-27 | S30 | `short_path` backs off up to 3 bytes to the start of a UTF-8 character (not in the plan): a plain 200-byte cut split a multi-byte character and made stderr invalid UTF-8 (the multi-byte tests failed with a decode error). Red evidence for the test-only `lexical_path` rows, by mutation on scratch copies (bash 5.3): its limit moved to 4097 → the 4097-byte row fails; `LC_ALL=C` removed → the multi-byte row fails | a defect found while implementing; the rows guard existing code | a2073a9 |
| 2026-11-27 | S32 | Results. **Timings**, HEAD vs base (base `f2e909f`), rc and seconds: 40-link chain with about 4 KB targets, Read 2 `G-FAIL-05` 0.05 s vs 0 0.23 s; Grep with `path` and `glob` 2 0.05 s vs 0 0.47 s; Write 2 0.08 s vs 0 0.29 s; a 1 MB Write `file_path` 2 0.15 s vs 0 67.35 s; under the test lock, 500 tokens `G-TEST-02` 0.29 s vs 0.92 s, 4000 tokens 4.23 s vs 9.64 s; residual (i), a 64 KB command without the lock, 0 21.82 s vs 0 21.74 s (unchanged, out of scope). **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, uid 65534, read-only export of 55b9569): `bash -n` OK on the five guards and `lib.sh`; `short_path` keeps a 301-byte multi-byte input to 202 bytes (whole characters, `printf -v` works); the six classes: 90 tests OK, none skipped. **bash 5.3.9**: the same 90 OK; `make check` 635 OK, 3 skipped (the inherited `test_playbook` ones); `make validate` passed (existing root `CLAUDE.md` warning). `grep`: no bare `exit 0`, no `exec`, no `realpath`, four `trap` lines per guard. Diff since 40e0ba9 inspected: only the S27-S31 changes. The round-6 review is stale. **Not verified:** native macOS; residual (i) and the other recorded residuals | the verification itself | 55b9569 |
| 2026-11-28 | S33-S40 | Review round 7 CHANGES_REQUESTED 89 (ddd5d93): an agent-written extglob line in a project pattern list held guard-read past the hook timeout (HIGH, pre-existing; reproduced: 2.18 s at 22 characters, about ×3 per 2 more); a missing shipped list read as no rules and the test lock missed `..` (MEDIUM, pre-existing); short messages, the credential scan's status, an unflagged exit 2, the duplicated resolves (LOW/MINOR). S33-S40 added by zoujagger's decision ("fix the findings"); spec R-1, R-3, R-4, R-6, R-7, R-12, AC-1, AC-2, AC-4, the API contract and E7 amended; (j) recorded | review round 7 | (this commit) |
| 2026-11-28 | S36 | Two existing assertions updated in the green commit, not the red one: `tests/test_rules.py::Coverage::test_every_block_call_names_an_id` now also accepts `block "'$(short_path "$v")'…"` (guard-read's G-SEC-06 call), and `RealPath::test_raw_input_bound_before_path_work` expects guard-bash's new "a word of the command is too long" wording (R-12). Also, S36 moved guard-tests' written-form check before the lexical and physical resolution: S35 resolved first, so a long plain test path gave a false `G-FAIL-05` (shown red in d834d7c) | the red commit missed tests that pinned the old call form and wording; a defect S35 introduced | (this commit) |
| 2026-11-28 | S37 | The red `test_block_flag_structure` read `_guard_signal`'s body with `[^}]*`, which stops at the `}` of `${hook…}`; the green commit reads the lines up to the function's closing `}` instead (a test defect, not a code change) | a bug in the red test | (this commit) |
| 2026-11-28 | S40 | Results. **Timings**, HEAD vs base (`f2e909f`), rc and seconds: an extglob line (`*(?|??|???)*(?|??|???)!`) in a project `secret-paths`, Grep `{path: "~/./././././."}`: 2 `G-FAIL-06` 0.08 s vs 124 (killed at 30 s); under the test lock, 1000 tokens `a/../b<i>` without a test path: 0 3.49 s vs 0 2.32 s; `sed -i … src/../tests/test_x.py`: 2 `G-TEST-02` 0.09 s vs 0 0.07 s; Edit of `src/../tests/test_x.py`: 2 `G-TEST-02` 0.07 s vs 0 0.03 s. **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, no `realpath -m`, uid 65534, read-only `git archive` of 6e0126a): `bash -n` OK on the five guards and `lib.sh`; eight classes (the six of S32 plus `TestLockForms` and `MessagesAndScan`): 104 tests OK, none skipped or failed. **bash 5.3.9**: `make check` 649 OK, 3 skipped (the inherited `test_playbook` ones); `make validate` passed (existing root `CLAUDE.md` warning); `sdlc validate 0020` 0 errors. `grep`: four `trap` lines per guard, `exit 0` only in `_guard_allow`, no `exec`, no `exit 2` after `source` in the guards, no `realpath` in `hooks/`. Diff since ddd5d93 inspected: only the S33-S39 changes and the two artifacts. The implementer subagents of the implement skill were not used: the reviewing session implemented S33-S40 itself, with the same red-then-green commits. The round-7 review is stale. **Not verified:** native macOS; residuals (i) and (j) and the other recorded ones | the verification itself | (this commit) |
| 2026-11-30 | S41-S48 | Review round 8 CHANGES_REQUESTED 89 (ef3e56c): S35's subshell per `..` token lowered the test lock's timeout threshold (MEDIUM, NEW; reproduced: 4000 tokens 21.4 s vs 16.6 s at the base); Bash 3.2 backtracks on plain stars (MEDIUM, pre-existing; reproduced: `*a*a*b` 62 s at 4096 characters on Bash 3.2, two stars 0.05 s); the secret-read scan skips a missing shipped list and the test lock misses stuck redirections (MEDIUM, pre-existing); guard-deploy's quadratic regexes, long echoes, docs (LOW). S41-S48 added by zoujagger's decision ("fix the findings"); spec R-3, R-6, R-9, R-14, R-15, AC-2 and E7 amended; the case-insensitive note recorded | review round 8 | (this commit) |
| 2026-11-30 | S43 | The red tests expected `G-FAIL-03` from `guard-bash`/`guard-read`; it has always been reported `by zouj-ai-sdlc` (`hooks/lib.sh` `secret_scan`), so the green commit asserts that, and adds checks for the reason and the widened Procedure (which now also names a secret-paths list that can't be used). The test file is `tests/test_shell_hooks.py` (`SecretScanLists`, on the plugin copy), not a new `tests/test_secret_scan.py` | a wrong expectation in the red test; the plugin copy is where the scan reads the copied lists | (this commit) |
| 2026-11-30 | S48 | The S48 Bash 3.2 run of 6e0c19b failed 4 timing tests (`test_guard_bash_reads_test_paths_once` ×2, `test_guard_bash_many_dotted_tokens_are_quick`, `test_dotted_tokens_cost_like_plain_ones`): S44's `${u//[<>|&;()]/ }` is super-linear on Bash 3.2 (more than 600 s on a 30 KB command; a single-character substitution takes 0.007 s), and with that fixed, matching each token through two to four `match_list` here-strings (a temporary file each on Bash 3.2) still made a `..` token cost 2.3 times a plain one there (bound 1.5 + 1 s). Fixed in guard-bash, outside the plan's Steps: seven single-character substitutions, and the test-paths globs split into an array once per run and matched in-process (`is_tp`, same globs and order as `match_list`). Red: the 6e0c19b Bash 3.2 run (4 failures, then 1); green: Bash 3.2 117 OK, `make check` 662 OK | defects found by the verification (Bash 3.2 only) | (this commit) |
| 2026-11-30 | S48 | Results (after a5ceab6). **Timings**, HEAD vs base (`f2e909f`), rc and seconds: under the test lock, 15000 `..` tokens 0 103.5 s vs 0 127.5 s (both past a 60 s hook timeout: the tokenizer, (i)); the time the lock adds, 3000 `../x<i>` tokens 1.08 s vs 3000 plain 0.26 s (8.58 s vs 1.15 s at beb6230); `echo x >>tests/test_x.py`, `2>tests/…`, `echo x>tests/…`, `cp a 'tests'/test_x.py`: 2 `G-TEST-02` about 0.08 s each vs 0 at the base; a 252 KB padded production deploy (the deploy first): 2 `G-FAIL-05` 0.06 s vs 2 `G-DEPLOY-01` 0.08 s at the base (the bound comes before the regexes; the reviewer's 63.7 s case had the deploy after the padding). **Bash 3.2** (`bash:3.2`, GNU bash 3.2.57 musl, no `realpath -m`, uid 65534, read-only `git archive` export with a5ceab6's `guard-bash.sh`): `bash -n` OK on the five guards and `lib.sh`; nine classes (S40's eight plus `SecretScanLists`): 117 tests OK; a three-star project list (`*a*a*a*a*a*b*`) with a Read of a 160-character path: 2 `G-FAIL-06` in under 1 s vs the base killed at 90 s (rc 143 after 144 s). **bash 5.3.9**: `make check` 662 OK, 3 skipped (the inherited `test_playbook` ones); `make validate` passed (existing warning); `sdlc validate 0020` 0 errors. `grep`: four `trap` lines per guard, no `exit 2` after `source`, no `realpath` in `hooks/`. Diff since ef3e56c inspected: the S41-S47 changes, a5ceab6, and the two artifacts. The round-8 review is stale. **Not verified:** native macOS; residual (i) for guard-bash, (j), the case-insensitive note and the other recorded residuals | the verification itself | (this commit) |
