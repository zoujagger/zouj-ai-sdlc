#!/bin/sh
# sdlc-launcher: 1
engine_py='{{sdlc:engine-python}}'
engine_lib='{{sdlc:engine-dir}}'
engine_version='{{sdlc:engine-version}}'
# zouj-ai-sdlc's Codex hook launcher, written by `sdlc bind codex` for this machine (human-owned and git-ignored:
# change it with `sdlc repair` in your own terminal). It runs the engine recorded above on the hook's stdin and parses
# nothing itself; no environment variable, PATH or file of this working tree chooses another one. .codex/hooks.json
# names the same engine. A guard call the engine can't decide is blocked (exit 2), as is one by an engine without _version.
trap 'echo "BLOCKED [G-FAIL-05] by sdlc-hook: interrupted, so the call is blocked." >&2; exit 2' TERM INT HUP
event=${1:-}
if [ "$#" -ne 5 ] || [ "$2" != --engine ] || [ "$3" != "$engine_py" ] || [ "$4" != "$engine_lib" ] ||
  [ "$5" != "$engine_version" ]; then
  why=mismatch
elif [ ! -x "$engine_py" ] || [ ! -d "$engine_lib/sdlc_engine" ]; then
  why=missing
else
  "$engine_py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); import sdlc_engine._version; from sdlc_engine.adapters.codex import main
sys.exit(main(sys.argv[2:]))' "$engine_lib" "$event" --launcher-version "$engine_version"
  rc=$?
  case $rc in 0 | 2) exit "$rc" ;; esac
  why="status $rc"
fi
tilde() {
  case ${HOME:+$1} in "${HOME:-/}"/*) echo "~${1#"$HOME"}" ;; *) echo "$1" ;; esac
}
engine="engine ($(tilde "$engine_lib"), $engine_version, run by $(tilde "$engine_py")) did not run ($why)"
case $event in
  user-prompt-submit | stop)
    echo "zouj-ai-sdlc: the recorded $engine, so its $event hook was skipped. Run sdlc repair in your own terminal." >&2
    exit 0 ;;
esac
if [ "$why" = mismatch ]; then
  echo "BLOCKED [G-FAIL-04] by sdlc-hook: the engine named in .codex/hooks.json differs from the one this launcher records, so the call is blocked." >&2
  echo "Procedure: tell the human; they run sdlc repair in their own terminal from the engine this repository should run, then review the hooks in /hooks." >&2
  exit 2
fi
echo "BLOCKED [G-FAIL-04] by sdlc-hook: the recorded zouj-ai-sdlc $engine, so the call is blocked." >&2
echo "Procedure: tell the human; they reinstall that engine, or run sdlc repair in their own terminal from the engine this repository should run." >&2
exit 2
