#!/usr/bin/env bash
# PreToolUse(Read|Grep|Glob): secret material (defaults/secret-paths + .aiops/config/secret-paths) is never read into
# the session, in every repo where the plugin is installed. .env.example / .sample / .template stay readable.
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

input=$(cat)
root=${CLAUDE_PROJECT_DIR:-$PWD}
tool=$(json_get tool_name <<<"$input") || fail_closed guard-read $?

block() {   # the rule is G-SEC-06 (defaults/rules)
  echo "BLOCKED [G-SEC-06] by guard-read: $1" >&2
  echo "Procedure: use .env.example or the docs for variable names; real secrets never enter the session. (details: \`sdlc why G-SEC-06\`)" >&2
  exit 2
}

# Path-like inputs: Read/Grep file_path|path, Grep glob, Glob pattern (Grep's pattern is a regex, not a path).
fields="tool_input.file_path tool_input.path tool_input.glob"
[[ "$tool" == Glob ]] && fields+=" tool_input.pattern"
for field in $fields; do
  v=$(json_get "$field" <<<"$input") || fail_closed guard-read $?
  [[ -z "$v" ]] && continue
  v=${v/#\~/$HOME}
  # Check the path as given AND its symlink-resolved target (a docs/x.md -> ../.env link is still .env).
  real=$( (cd "$root" 2>/dev/null && realpath -m -- "$v") 2>/dev/null || printf '%s' "$v")
  # A Grep/Glob path that is a secret directory (~/.ssh, ~/.aws, secrets/) would read everything inside it, so also
  # probe "<path>/x" (not for templates or public keys, which are files).
  candidates=("$v" "$real")
  secret_template "$(rel_path "$v" "$root")" || candidates+=("${v%/}/x" "${real%/}/x")
  for candidate in "${candidates[@]}"; do
    rel=$(rel_path "$candidate" "$root")
    rel=${rel#\*\*/}   # **/.env → .env
    secret_template "$rel" && continue
    rc=0; hit=$(config_match "$rel" "$root" secret-paths) || rc=$?   # 2: the list can't be read (0020)
    if (( rc > 1 )); then list_error guard-read secret-paths; fi
    if (( rc == 0 )); then
      block "'$v' is secret material (${hit#* })"
    fi
  done
done
# Grep/Glob on a directory that holds a secret directory (`~`, a repo with secrets/), or whose glob reaches one.
if [[ "$tool" == Grep || "$tool" == Glob ]]; then
  secret_scan "$input" || exit 2
fi
exit 0
