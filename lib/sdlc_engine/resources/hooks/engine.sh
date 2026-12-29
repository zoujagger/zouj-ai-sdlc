#!/usr/bin/env bash
# Hook entry for the state engine: engine.sh <pre-edit|pre-bash|prompt|session-start|post-edit>.
# Dormant (exit 0, no python) without .aiops/. Guards (pre-*) fail closed: if the engine can't even start
# (python3 missing, syntax error, broken schema), exit 2 rather than the non-blocking 1/127.
set -uo pipefail
event=${1:-}
root=${CLAUDE_PROJECT_DIR:-$PWD}
plugin=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}
input=$(cat)

# The one prompt that acts in a repo without .aiops/: the human's typed `/zouj-ai-sdlc:setup <profile>` (0007 R-2a).
# Matched on the raw JSON, so only the plain form wakes python; the engine's PROFILE_RE still decides.
setup_command_re='"prompt"[[:space:]]*:[[:space:]]*"[[:space:]]*/zouj-ai-sdlc:setup[[:space:]]+[A-Za-z0-9_-]+[[:space:]]*"'

# Initialized = .aiops/ on disk or tracked in git (deleting the folder must not switch the gates off).
if [[ ! -d "$root/.aiops" ]] && [[ -z "$(git -C "$root" ls-files -- .aiops 2>/dev/null | head -n1)" ]]; then
  # session-start still announces the plugin so people know how to switch it on.
  [[ "$event" == session-start ]] && echo "zouj-ai-sdlc is installed but this repo is not initialized (no .aiops/), so its gates are off here. To use the AI-native SDLC workflow, type: /zouj-ai-sdlc:setup solo|team"
  # pre-bash still runs: the safety checks (toolchain, plugin, secrets outside the repo) are on in every repo.
  # prompt runs only for the typed setup command; every other prompt stays dormant.
  if [[ "$event" == prompt ]]; then
    [[ "$input" =~ $setup_command_re ]] || exit 0
  elif [[ "$event" != pre-bash ]]; then
    exit 0
  fi
fi

errf=$(mktemp 2>/dev/null || echo "${TMPDIR:-/tmp}/zouj-ai-sdlc-hook.$$")
py=/usr/bin/python3; [[ -x "$py" ]] || py=python3   # else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at 1.0
out=$(printf '%s' "$input" | "$py" -I "$plugin/bin/sdlc" hook "$event" 2>"$errf")   # -I: no cwd/PYTHONPATH/user site
rc=$?
err=$(cat "$errf" 2>/dev/null); rm -f "$errf"
[[ -n "$out" ]] && printf '%s\n' "$out"
[[ -n "$err" ]] && printf '%s\n' "$err" >&2

case "$event:$rc" in
  *:0|*:2) exit "$rc" ;;
  pre-*:*)
    {
      echo "BLOCKED [G-FAIL-04] by zouj-ai-sdlc: the state engine failed to run (exit $rc), so the guard fails closed."
      echo "Procedure: tell the human. They can fix the plugin (python3 >= 3.9 required) or run /plugin disable zouj-ai-sdlc. (details: \`sdlc why G-FAIL-04\`)"
    } >&2
    exit 2 ;;
  *) exit 0 ;;
esac
