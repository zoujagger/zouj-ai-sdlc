#!/usr/bin/env bash
# PreToolUse(Edit|MultiEdit|Write|NotebookEdit): a thin fail-closed adapter; the rule (test files are read-only while
# `sdlc lock` holds the /fix test lock) lives in the Python core, lib/sdlc_engine/core (0023). Exit 2 = block. Claude
# Code blocks only on exit 2, so the adapter's 0 is the only allow: any other status, no python3, or a signal blocks.
g=guard-tests
block() { printf 'BLOCKED [%s] by %s: %s\nProcedure: %s (details: `sdlc why %s`)\n' "$1" "$g" "$2" "$3" "$1" >&2 || :; exit 2; }
stopped() { block G-FAIL-05 "the guard was stopped by a signal ($1), so it fails closed." "tell the human; a guard that is stopped cannot check the call."; }
trap 'stopped TERM' TERM
trap 'stopped INT' INT
trap 'stopped HUP' HUP
plugin=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "$0")/.." 2>/dev/null && pwd)}
py=/usr/bin/python3; [[ -x "$py" ]] || py=python3   # else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at 1.0
"$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))' "$plugin/lib" tests
rc=$?
case $rc in 0|2) exit "$rc" ;; esac
block G-FAIL-04 "the guard's engine failed to run (exit $rc), so it fails closed." "tell the human; the plugin needs python3 >= 3.9 (see the error above), or run /plugin disable zouj-ai-sdlc."
