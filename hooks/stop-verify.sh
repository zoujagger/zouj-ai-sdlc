#!/usr/bin/env bash
# Stop: the definition of done (`make check` if the tree changed; green releases the /fix test lock), decided by
# lib/sdlc_engine/inner_loop.py through the Claude Code adapter (0023 R-7). Dormant without .aiops/ (no python3 needed).
# If the engine can't run, it blocks once with G-FAIL-04; a second consecutive stop (the raw payload's
# "stop_hook_active": true, matched here) goes through, so a broken python3 can't loop the stops.
g=stop-verify
block() { printf 'BLOCKED [%s] by %s: %s\nProcedure: %s (details: `sdlc why %s`)\n' "$1" "$g" "$2" "$3" "$1" >&2 || :; exit 2; }
stopped() { block G-FAIL-05 "the hook was stopped by a signal ($1), so it fails closed." "tell the human; a hook that is stopped cannot check the stop."; }
trap 'stopped TERM' TERM
trap 'stopped INT' INT
trap 'stopped HUP' HUP
second_stop_re='"stop_hook_active"[[:space:]]*:[[:space:]]*true'
plugin=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)}
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
input=$(cat)
[[ -d .aiops ]] || [[ -n "$(git ls-files -- .aiops 2>/dev/null | head -n1)" ]] || exit 0   # as hooks/engine.sh
py=/usr/bin/python3; [[ -x "$py" ]] || py=python3   # else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at 1.0
printf '%s' "$input" | "$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))' "$plugin/lib" stop-verify
rc=$?
case $rc in 0|2) exit "$rc" ;; esac
[[ "$input" =~ $second_stop_re ]] && exit 0
block G-FAIL-04 "the hook's engine failed to run (exit $rc), so it fails closed." "tell the human; the plugin needs python3 >= 3.9 (see the error above), or run /plugin disable zouj-ai-sdlc."
