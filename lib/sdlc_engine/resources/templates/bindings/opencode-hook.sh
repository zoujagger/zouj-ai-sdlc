#!/bin/sh
# zouj-ai-sdlc's OpenCode hook launcher, written by `sdlc bind opencode` (human-owned: change it in your own terminal).
# .opencode/plugins/sdlc-zouj.ts runs it with `tool` or `idle` and the event on stdin. It runs the engine's OpenCode
# adapter and parses nothing itself. The engine is found in $ZOUJ_SDLC_LIB (a directory holding sdlc_engine/), else in
# the package installed for python3, never in this working tree. A tool call the engine can't decide is blocked.
trap 'echo "BLOCKED [G-FAIL-05] by sdlc-hook: interrupted, so the call is blocked." >&2; exit 2' TERM INT HUP
py=/usr/bin/python3
[ -x "$py" ] || py=python3
if [ -n "${ZOUJ_SDLC_LIB:-}" ]; then
  "$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters.opencode import main
sys.exit(main(sys.argv[2:]))' "$ZOUJ_SDLC_LIB" "$1"
else
  "$py" -I -m sdlc_engine.adapters.opencode "$1"
fi
rc=$?
case $rc in
  0 | 2) exit "$rc" ;;
esac
fix="Procedure: install the zouj-ai-sdlc engine for $py, or set ZOUJ_SDLC_LIB to the directory holding sdlc_engine/."
if [ "$1" = idle ]; then
  echo "zouj-ai-sdlc: the engine did not run (status $rc), so the idle check was skipped. $fix" >&2
  exit 0
fi
echo "BLOCKED [G-FAIL-04] by sdlc-hook: the zouj-ai-sdlc engine did not run (status $rc), so the call is blocked." >&2
echo "$fix" >&2
exit 2
