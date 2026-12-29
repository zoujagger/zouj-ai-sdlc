#!/usr/bin/env bash
# PostToolUse(Edit|MultiEdit|Write): `make format`, then `make lint`, after every edit, decided by
# lib/sdlc_engine/inner_loop.py through the Claude Code adapter (0023 R-7). Dormant without .aiops/ (no python3 needed).
# Exit 2 feeds a failure back to Claude. If the engine can't run (no python3, an exit other than 0 or 2, a signal), it
# blocks with the reason and the procedure. SDLC_HOOK_PROFILE: strict = format failures block too · spike = lint doesn't.
g=post-edit-format
block() { printf 'BLOCKED [%s] by %s: %s\nProcedure: %s (details: `sdlc why %s`)\n' "$1" "$g" "$2" "$3" "$1" >&2 || :; exit 2; }
stopped() { block G-FAIL-05 "the hook was stopped by a signal ($1), so it fails closed." "tell the human; a hook that is stopped cannot check the edit."; }
trap 'stopped TERM' TERM
trap 'stopped INT' INT
trap 'stopped HUP' HUP
plugin=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)}
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
cat >/dev/null  # drain stdin: the engine reads no payload here
# Initialized = .aiops/ on disk or tracked in git, tested in shell first (as hooks/engine.sh does).
[[ -d .aiops ]] || [[ -n "$(git ls-files -- .aiops 2>/dev/null | head -n1)" ]] || exit 0
py=/usr/bin/python3; [[ -x "$py" ]] || py=python3   # else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at 1.0
"$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))' "$plugin/lib" post-edit-format
rc=$?
case $rc in 0|2) exit "$rc" ;; esac
block G-FAIL-04 "the hook's engine failed to run (exit $rc), so it fails closed." "tell the human; the plugin needs python3 >= 3.9 (see the error above), or run /plugin disable zouj-ai-sdlc."
