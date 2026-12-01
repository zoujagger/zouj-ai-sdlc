#!/usr/bin/env bash
# PreToolUse(Read|Grep|Glob): secret material (defaults/secret-paths + .aiops/config/secret-paths) is never read into
# the session, in every repo where the plugin is installed. .env.example / .sample / .template stay readable.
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

input=$(cat)
root=${CLAUDE_PROJECT_DIR:-$PWD}
tool=$(json_get tool_name <<<"$input") || fail_closed guard-read $?

block() {   # the rule is G-SEC-06 (defaults/rules)
  echo "BLOCKED [G-SEC-06] by guard-read: $1" >&2
  echo "Procedure: use .env.example or the docs for variable names; real secrets never enter the session. (details: \`sdlc why G-SEC-06\`)" >&2
  _guard_block
}

# Path-like inputs: Read/Grep file_path|path, Grep glob, Glob pattern (Grep's pattern is a regex, not a path).
fields="tool_input.file_path tool_input.path tool_input.glob"
[[ "$tool" == Glob ]] && fields+=" tool_input.pattern"
for field in $fields; do
  v=$(json_get "$field" <<<"$input") || fail_closed guard-read $?
  [[ -z "$v" ]] && continue
  v=${v/#\~/$HOME}
  mode=""   # a Glob pattern or Grep glob never exists past its literal part: real_path's pattern mode (0020 S20)
  [[ "$field" == tool_input.glob || "$field" == tool_input.pattern ]] && mode=pattern
  # Check the path as given AND its symlink-resolved target (a docs/x.md -> ../.env link is still .env).
  real=$(cd "$root" && real_path "$v" "$mode") || path_error guard-read "$v"   # no fallback (G-FAIL-05)
  lex=$(cd "$root" && lexical_path "$v") || path_error guard-read "$v"   # the form Claude Code reads (0020 S8)
  lex=$(real_path "$lex" "$mode") || path_error guard-read "$v"
  # A Grep/Glob path that is a secret directory (~/.ssh, ~/.aws, secrets/) would read everything inside it, so also
  # probe "<path>/x" (not for templates or public keys, which are files).
  candidates=("$v" "$real" "$lex")
  secret_template "$(rel_path "$v" "$root")" || candidates+=("${v%/}/x" "${real%/}/x" "${lex%/}/x")
  for candidate in "${candidates[@]}"; do
    rel=$(rel_path "$candidate" "$root")
    rel=${rel#\*\*/}   # **/.env → .env
    secret_template "$rel" && continue
    rc=0; hit=$(config_match "$rel" "$root" secret-paths) || rc=$?   # 2: the list can't be read (0020)
    if (( rc > 1 )); then list_error guard-read secret-paths; fi
    if (( rc == 0 )); then
      block "'$(short_path "$v")' is secret material (${hit#* })"
    fi
  done
done
# Grep/Glob on a directory that holds a secret directory (`~`, a repo with secrets/), or whose glob reaches one.
if [[ "$tool" == Grep || "$tool" == Glob ]]; then
  secret_scan "$input" || _guard_block
fi
_guard_allow
