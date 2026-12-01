#!/usr/bin/env bash
# PreToolUse(Bash | mcp__.*deploy.*): the production gate.
# "The agent does everything up to the production gate and nothing past it."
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

input=$(cat)   # the production gate applies in every repo, initialized or not
tool=$(json_get tool_name <<<"$input") || fail_closed guard-deploy $?

# block <rule-id> <what>: the id is in defaults/rules (`sdlc why <id>` explains it).
block() {
  {
    echo "BLOCKED [$1] by guard-deploy: $2 targets production."
    echo "Reason: production is a human gate. The agent stops at staging."
    echo "Procedure: run /zouj-ai-sdlc:deploy to produce the handoff note; a named approver then approves the 'production'"
    echo "environment in the GitHub 'deploy' workflow, or runs 'make deploy ENV=prod' themselves. (details: \`sdlc why $1\`)"
  } >&2
  _guard_block
}

P='(prod|production|prd|live)([^a-z]|$)'

# bytes <string>: its length in bytes, whatever the locale.
bytes() { local LC_ALL=C; printf '%s' "${#1}"; }

if [[ "$tool" == "Bash" ]]; then
  c=$(json_get tool_input.command <<<"$input" | tr -s '[:space:]' ' ' | tr -d "\"'\\\\")   # quotes out: ENV="prod"
  # The regexes below are quadratic in the command's length (63.7 s at 252 KB), so a longer command is refused before
  # them: a guard that outlives the hook timeout lets the call through (0020 S45).
  if (( $(bytes "$c") > 65536 )); then
    echo "BLOCKED [G-FAIL-05] by guard-deploy: the command is too long to check (over 65536 bytes), so it fails closed." >&2
    echo "Procedure: split the command, or write long content to a file with the Write tool first. (details: \`sdlc why G-FAIL-05\`)" >&2
    _guard_block
  fi
  re_make="make [^;&|]*(deploy|rollback|release|promote)[^;&|]*ENV=${P}"
  re_wf="gh workflow run [^;&|]*deploy[^;&|]*(environment|env)=${P}"
  re_tools="(kubectl|helm|terraform|pulumi|serverless|vercel|flyctl|fly|gcloud|aws|az|eb|cdk)[^;&|]*(apply|deploy|up|upgrade|install|--prod)[^;&|]*${P}"
  re_tools2="(kubectl|helm|terraform|pulumi|vercel|flyctl|fly)[^;&|]*${P}[^;&|]*(apply|deploy|up|upgrade|install)"
  re_vercel="vercel[^;&|]*--prod"
  for re in "$re_make" "$re_wf" "$re_tools" "$re_tools2" "$re_vercel"; do
    [[ "$c" =~ $re ]] && block G-DEPLOY-01 "'$(short_path "$c")'"
  done
  _guard_allow
fi

# MCP deploy tools: block when any argument mentions production.
if [[ "$tool" == mcp__* ]]; then
  args=$(json_get tool_input <<<"$input" | tr '[:upper:]' '[:lower:]')
  [[ "$args" =~ $P ]] && block G-DEPLOY-02 "MCP tool $tool"
fi
_guard_allow
