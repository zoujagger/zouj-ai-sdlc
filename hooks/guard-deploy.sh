#!/usr/bin/env bash
# PreToolUse(Bash | mcp__.*deploy.*): the production gate.
# "The agent does everything up to the production gate and nothing past it."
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
  exit 2
}

P='(prod|production|prd|live)([^a-z]|$)'

if [[ "$tool" == "Bash" ]]; then
  c=$(json_get tool_input.command <<<"$input" | tr -s '[:space:]' ' ' | tr -d "\"'\\\\")   # quotes out: ENV="prod"
  re_make="make [^;&|]*(deploy|rollback|release|promote)[^;&|]*ENV=${P}"
  re_wf="gh workflow run [^;&|]*deploy[^;&|]*(environment|env)=${P}"
  re_tools="(kubectl|helm|terraform|pulumi|serverless|vercel|flyctl|fly|gcloud|aws|az|eb|cdk)[^;&|]*(apply|deploy|up|upgrade|install|--prod)[^;&|]*${P}"
  re_tools2="(kubectl|helm|terraform|pulumi|vercel|flyctl|fly)[^;&|]*${P}[^;&|]*(apply|deploy|up|upgrade|install)"
  re_vercel="vercel[^;&|]*--prod"
  for re in "$re_make" "$re_wf" "$re_tools" "$re_tools2" "$re_vercel"; do
    [[ "$c" =~ $re ]] && block G-DEPLOY-01 "'$c'"
  done
  exit 0
fi

# MCP deploy tools: block when any argument mentions production.
if [[ "$tool" == mcp__* ]]; then
  args=$(json_get tool_input <<<"$input" | tr '[:upper:]' '[:lower:]')
  [[ "$args" =~ $P ]] && block G-DEPLOY-02 "MCP tool $tool"
fi
exit 0
