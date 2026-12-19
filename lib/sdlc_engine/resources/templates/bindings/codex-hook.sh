#!/bin/sh
# zouj-ai-sdlc's Codex hook launcher, written by `sdlc bind codex` (human-owned: change it in your own terminal).
# It runs the engine's Codex adapter on the hook's stdin and parses nothing itself. The engine is found in
# $ZOUJ_SDLC_LIB (a directory holding sdlc_engine/), else in the package installed for python3, never in this
# working tree. A guard call the engine can't decide is blocked (exit 2).
trap 'echo "BLOCKED [G-FAIL-05] by sdlc-hook: interrupted, so the call is blocked." >&2; exit 2' TERM INT HUP
py=/usr/bin/python3
[ -x "$py" ] || py=python3
if [ -n "${ZOUJ_SDLC_LIB:-}" ]; then
  "$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters.codex import main
sys.exit(main(sys.argv[2:]))' "$ZOUJ_SDLC_LIB" "$1"
else
  "$py" -I -m sdlc_engine.adapters.codex "$1"
fi
rc=$?
case $rc in
  0 | 2) exit "$rc" ;;
esac
fix="Procedure: install the zouj-ai-sdlc engine for $py, or set ZOUJ_SDLC_LIB to the directory holding sdlc_engine/."
case $1 in
  user-prompt-submit | stop)
    echo "zouj-ai-sdlc: the engine did not run (status $rc), so its $1 hook was skipped. $fix" >&2
    exit 0 ;;
esac
echo "BLOCKED [G-FAIL-04] by sdlc-hook: the zouj-ai-sdlc engine did not run (status $rc), so the call is blocked." >&2
echo "$fix" >&2
exit 2
