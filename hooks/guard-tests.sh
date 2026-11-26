#!/usr/bin/env bash
# PreToolUse(Edit|MultiEdit|Write): while .aiops/state/test-lock exists (set by `sdlc lock` in /fix after a human
# approved the failing test), test files matching the test-paths lists are read-only.
set -euo pipefail
# Fail closed (0020, G-FAIL-05): Claude Code blocks a PreToolUse call only on exit 2, so any other exit (an
# unexpected error under set -e/-u, a missing lib.sh) becomes 2. Set before `source`, and self-contained for that.
_guard_exit() {
  local rc=$? hook=${0##*/}
  [[ $rc == 0 || $rc == 2 ]] && return 0
  printf 'BLOCKED [G-FAIL-05] by %s: the guard failed internally (exit %s), so it fails closed.\n' "${hook%.sh}" "$rc" >&2
  printf 'Procedure: tell the human; the plugin or its environment is broken (see the error above). (details: `sdlc why G-FAIL-05`)\n' >&2
  exit 2
}
trap _guard_exit EXIT
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"

root=${CLAUDE_PROJECT_DIR:-$PWD}
input=$(cat)
[[ -f "$(test_lock "$root")" ]] || exit 0

path=$(json_get tool_input.file_path <<<"$input") || fail_closed guard-tests $?
rel=$(rel_path "$path" "$root")

if [[ "$rel" == ".aiops/state/test-lock" ]]; then
  {
    echo "BLOCKED [G-TEST-01] by guard-tests: the test lock can only be released by the Stop hook (make check green) or a human."
    echo "Procedure: fix the code until make check passes. (details: \`sdlc why G-TEST-01\`)"
  } >&2
  exit 2
fi
rc=0; is_test_path "$path" "$root" || rc=$?   # 2: the test-paths list can't be read (0020)
if (( rc > 1 )); then list_error guard-tests test-paths; fi
if (( rc == 0 )); then
  {
    echo "BLOCKED [G-TEST-02] by guard-tests: '$rel' is a test file and tests are locked during this fix."
    echo "Reason: the approved failing test defines done; changing it would hide the bug."
    echo "Procedure: change production code only. If the test itself is wrong, stop and ask the human to re-approve it. (details: \`sdlc why G-TEST-02\`)"
  } >&2
  exit 2
fi
exit 0
