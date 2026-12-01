#!/usr/bin/env bash
# PreToolUse(Edit|MultiEdit|Write): in every repo, block secret paths (defaults/secret-paths) and credential-looking
# content. In initialized repos also protect defaults/protected-paths + .aiops/config/protected-paths.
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

input=$(cat)
path=$(json_get tool_input.file_path <<<"$input") || fail_closed guard-files $?
[[ -z "$path" ]] || path_bound guard-files "$path"   # before rel_path and the list matches (0020 S28)
root=${CLAUDE_PROJECT_DIR:-$PWD}
rel=$(rel_path "$path" "$root")

# block <rule-id> <reason> <procedure>: the id is in defaults/rules (`sdlc why <id>` explains it).
block() { printf 'BLOCKED [%s] by guard-files: %s\nProcedure: %s (details: `sdlc why %s`)\n' "$1" "$2" "$3" "$1" >&2; _guard_block; }

if ! secret_template "$rel"; then
  rc=0; hit=$(config_match "$rel" "$root" secret-paths) || rc=$?   # 2: the list can't be read (0020)
  if (( rc > 1 )); then list_error guard-files secret-paths; fi
  if (( rc == 0 )); then
    block G-SEC-04 "'$(short_path "$rel")' is secret material (${hit#* })." "use env vars / the secret manager; document names in .env.example."
  fi
  if aiops_enabled "$root"; then
    rc=0; hit=$(config_match "$rel" "$root" protected-paths) || rc=$?
    if (( rc > 1 )); then list_error guard-files protected-paths; fi
    if (( rc == 0 )); then
      block G-FILE-04 "'$(short_path "$rel")' is protected (${hit#* })." "propose the change in chat; a human edits protected files."
    fi
  fi
fi

# The installed plugin is the code the human runs to approve: never edited from a session in another repo.
# Resolved with real_path (0020: no GNU `realpath -m`); a path that can't be resolved ends the guard (G-FAIL-05), never
# a check on the unresolved path.
# An empty path (NotebookEdit has no file_path) has nothing to resolve: it would read as the repo root (0020 S10).
if [[ -n "$path" ]]; then
  plugin_real=$(real_path "$PLUGIN_ROOT") || path_error guard-files "$PLUGIN_ROOT"
  root_real=$(real_path "$root") || path_error guard-files "$root"
  # Two forms of the target, and either one blocks (0020 S8): the physical one, and the one Claude Code effectively
  # writes to (`..` removed as text first, then the links followed).
  path_real=$(cd "$root" && real_path "$path") || path_error guard-files "$path"
  path_lex=$(cd "$root" && lexical_path "$path") || path_error guard-files "$path"
  path_lex=$(real_path "$path_lex") || path_error guard-files "$path"
  home_ready=0 path_ready=0   # $HOME and the PATH directories are resolved once per call, when first needed (0020 S38)
  for target in "$path_real" "$path_lex"; do
    if [[ "$plugin_real" != "$root_real" && "$target/" == "$plugin_real/"* ]]; then
      block G-TOOL-01 "'$(short_path "$path")' is inside the installed plugin, which the human runs to approve." "change it through its own repo."
    fi

    # Outside the repo: shell startup, git's global config, user PATH and installed plugins run inside the human's approval.
    if [[ "$target" != "$root_real"/* ]]; then
      if (( ! home_ready )); then
        home_real=$(real_path "$HOME") || path_error guard-files "$HOME"
        home_ready=1
      fi
      toolchain=""
      rc=0; hit=$(config_match "$target" "$root" toolchain-paths) || rc=$?
      if (( rc > 1 )); then list_error guard-files toolchain-paths; fi
      if (( rc == 0 )); then toolchain=${hit#* }
      elif [[ "$target" == "$home_real/bin/"* ]]; then toolchain="$home_real/bin"
      else
        if (( ! path_ready )); then
          w_dirs=() w_reals=()
          IFS=: read -ra path_dirs <<<"${PATH:-}"
          for d in "${path_dirs[@]}"; do   # every user-writable PATH directory
            [[ "$d" == /* && -w "$d" ]] || continue
            d_real=$(real_path "$d") || path_error guard-files "$d"   # before the comparison: inside [[ ]] a failure reads as no match
            w_dirs+=("$d"); w_reals+=("$d_real")
          done
          path_ready=1
        fi
        i=0
        while (( i < ${#w_reals[@]} )); do
          [[ "$target" == "${w_reals[i]}"/* ]] && { toolchain="PATH: ${w_dirs[i]}"; break; }
          i=$((i + 1))
        done
      fi
      [[ -n "$toolchain" ]] && block G-TOOL-04 "'$(short_path "$path")' is part of what runs when the human approves ($toolchain)." "ask the human to change it."
    fi
  done
fi

# Credential patterns: scan the raw payload so content, new_string, and MultiEdit edits are all covered.
re_credential='-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{36}|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}'
rc=0; grep -qE -- "$re_credential" <<<"$input" || rc=$?   # 1 is grep's "no match"; anything else is its failure (0020 S36)
if (( rc == 0 )); then
  block G-SEC-05 "content looks like a credential." "use env vars / the secret manager instead."
fi
if (( rc > 1 )); then
  block G-FAIL-05 "the credential scan failed (exit $rc), so it fails closed." "tell the human; check that grep works."
fi

_guard_allow
