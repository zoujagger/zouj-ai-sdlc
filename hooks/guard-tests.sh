#!/usr/bin/env bash
# PreToolUse(Edit|MultiEdit|Write): while .aiops/state/test-lock exists (set by `sdlc lock` in /fix after a human
# approved the failing test), test files matching the test-paths lists are read-only.
set -euo pipefail
# Fail closed (0020, G-FAIL-05): Claude Code blocks a PreToolUse call only on exit 2. So the guard succeeds only
# through _guard_allow; every other exit becomes 2, including the status 0 that Bash 3.2 reports after a fatal shell
# error (a missing or broken lib.sh, set -u). Set before `source`, self-contained, and its writes can't fail.
_guard_allowed=0
_guard_allow() { _guard_allowed=1; exit 0; }
# _guard_block: every intentional block ends with it, after its message (0020 S37)
_guard_blocked=0
_guard_block() { _guard_blocked=1; exit 2; }
_guard_exit() {
  local rc=$? hook=${0##*/} why
  # an unflagged 2 is a tool failing under set -e (grep, jq), not a block with a message (0020 S37)
  [[ $rc == 2 && $_guard_blocked == 1 ]] && return 0
  [[ $rc == 0 && $_guard_allowed == 1 ]] && return 0
  if [[ $rc == 0 ]]; then why="exited 0 without an explicit allow"; else why="failed internally (exit $rc)"; fi
  printf 'BLOCKED [G-FAIL-05] by %s: the guard %s, so it fails closed.\n' "${hook%.sh}" "$why" >&2 || :
  printf 'Procedure: tell the human; the plugin or its environment is broken (see the error above). (details: `sdlc why G-FAIL-05`)\n' >&2 || :
  exit 2
}
trap _guard_exit EXIT
_guard_signal() {   # a stopped guard can't check the call: block, and say so (0020 S11)
  local hook=${0##*/}
  printf 'BLOCKED [G-FAIL-05] by %s: the guard was stopped by a signal (%s), so it fails closed.\n' "${hook%.sh}" "$1" >&2 || :
  printf 'Procedure: tell the human; a guard that is stopped cannot check the call. (details: `sdlc why G-FAIL-05`)\n' >&2 || :
  _guard_blocked=1; exit 2
}
trap '_guard_signal TERM' TERM
trap '_guard_signal INT' INT
trap '_guard_signal HUP' HUP
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

root=${CLAUDE_PROJECT_DIR:-$PWD}
input=$(cat)
[[ -f "$(test_lock "$root")" ]] || _guard_allow

path=$(json_get tool_input.file_path <<<"$input") || fail_closed guard-tests $?
[[ -z "$path" ]] || path_bound guard-tests "$path"   # before rel_path and the list match (0020 S28)
rel=$(rel_path "$path" "$root")

# check_form <path> <root>: block if it is the lock itself or a test path (never inside $(…): it exits).
check_form() {
  local rc=0
  if [[ "$(rel_path "$1" "$2")" == ".aiops/state/test-lock" ]]; then
    {
      echo "BLOCKED [G-TEST-01] by guard-tests: the test lock can only be released by the Stop hook (make check green) or a human."
      echo "Procedure: fix the code until make check passes. (details: \`sdlc why G-TEST-01\`)"
    } >&2
    _guard_block
  fi
  is_test_path "$1" "$2" || rc=$?   # 2: the test-paths list can't be read (0020)
  if (( rc > 1 )); then list_error guard-tests test-paths; fi
  if (( rc == 0 )); then
    {
      echo "BLOCKED [G-TEST-02] by guard-tests: '$(short_path "$rel")' is a test file and tests are locked during this fix."
      echo "Reason: the approved failing test defines done; changing it would hide the bug."
      echo "Procedure: change production code only. If the test itself is wrong, stop and ask the human to re-approve it. (details: \`sdlc why G-TEST-02\`)"
    } >&2
    _guard_block
  fi
  return 0
}
# Three forms, and any one blocks (0020 S35): the path as written (first, so a plain test path never needs resolving:
# S36), `..`/`.`/`//` removed as text (what Claude Code writes), and the links followed (relative to the resolved
# root). A path that can't be resolved fails closed.
check_form "$path" "$root"
if [[ -n "$path" ]]; then
  lex=$(cd "$root" && lexical_path "$path") || path_error guard-tests "$path"
  check_form "$lex" "$root"
  root_real=$(real_path "$root") || path_error guard-tests "$root"
  phys=$(cd "$root" && real_path "$path") || path_error guard-tests "$path"
  check_form "$phys" "$root_real"
fi
_guard_allow
