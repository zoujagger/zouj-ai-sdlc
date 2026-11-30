#!/usr/bin/env bash
# Shared helpers for hooks. Sourced, not executed.

# json_get <dotted.path>: read hook JSON on stdin and print the value at path ("" if missing).
# Uses jq when available, else python3. Returns 127 if neither exists so guards can fail closed.
json_get() {
  if command -v jq >/dev/null 2>&1; then
    jq -r --arg p "$1" 'getpath($p | split(".")) // "" | if type == "string" then . else tojson end'
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c '
import json, sys
v = json.load(sys.stdin)
for k in sys.argv[1].split("."):
    v = v.get(k) if isinstance(v, dict) else None
print("" if v is None else v if isinstance(v, str) else json.dumps(v))' "$1"
  else
    return 127
  fi
}

# hook_profile: strict | standard (default) | spike, from SDLC_HOOK_PROFILE.
# Only the inner-loop hooks (post-edit-format, stop-verify) read it. The safety guards (guard-bash, guard-files,
# guard-tests, guard-deploy) never do: production, test-lock, secrets and force-push rules hold in every profile.
hook_profile() {
  case "${SDLC_HOOK_PROFILE:-standard}" in
    strict|spike) printf '%s' "$SDLC_HOOK_PROFILE" ;;
    *) printf 'standard' ;;
  esac
}

# fail_closed <hook-name> [status]: block when the JSON input can't be read rather than silently allowing. The
# status is json_get's: 127 (or none) means no parser is installed; any other is the parser's own failure (0020).
fail_closed() {
  local status=${2:-127}
  if [[ "$status" == 127 ]]; then
    echo "BLOCKED [G-FAIL-02] by $1: neither jq nor python3 is installed, so the guardrail cannot inspect this call." >&2
    echo "Procedure: install jq (or python3). (details: \`sdlc why G-FAIL-02\`)" >&2
  else
    echo "BLOCKED [G-FAIL-02] by $1: the JSON parser (jq, else python3) failed (exit $status), so the guardrail cannot inspect this call." >&2
    echo "Procedure: tell the human; check that jq (or python3) works and that the hook input is valid JSON. (details: \`sdlc why G-FAIL-02\`)" >&2
  fi
  _guard_blocked=1; exit 2   # an intentional block (0020 S37)
}

# rel_path <path> <root>: path relative to the project root.
rel_path() {
  local p=$1 root=$2
  p=${p#"$root"/}
  p=${p#./}
  printf '%s' "$p"
}

# list_absent <path>: true only for a genuinely absent optional list: not a symlink (a dangling one included), and
# its nearest existing ancestor is a searchable directory. An unsearchable or non-directory ancestor, a dangling link
# or a loop also makes `[[ -e ]]` false, but those are path errors, never "no patterns" (0020).
list_absent() {   # callers pass absolute paths; a relative one is made absolute from $PWD (0020 S11)
  local d=$1
  [[ "$d" == /* ]] || d="$PWD/$d"
  [[ -e "$d" || -L "$d" ]] && return 1
  while [[ "$d" == */* ]]; do
    d=${d%/*}; [[ -n "$d" ]] || d=/
    if [[ -e "$d" || -L "$d" ]]; then
      [[ -d "$d" && -x "$d" ]] && return 0
      return 1
    fi
    [[ "$d" == / ]] && return 1
  done
  return 1
}

# read_list <patterns-file>: print a pattern list's content. Status: 0 read, 1 absent (nothing printed), 2 it can't be
# read, isn't a regular file, is over 1 MiB, holds an extglob operator, or its path can't be resolved (0020: a read
# error is never a non-match). Non-regular and oversized lists are refused before `cat` reads them; `cat` reports both
# a failed open and a read error after the open (0020 S29: split out of glob_match so a caller can read a list once).
read_list() {
  local file=$1 size content
  if ! [[ -e "$file" ]]; then
    list_absent "$file" && return 1
    return 2
  fi
  [[ -f "$file" ]] || return 2   # a FIFO, a device, a directory (or a link to one) is never opened: it could hang (0020 S9)
  # over 1 MiB is refused, reading at most 1 MiB + 1 byte, so a huge (or sparse) list can't run it out (0020 S14)
  size=$(head -c 1048577 < "$file" | wc -c) || return 2
  (( size <= 1048576 )) || return 2
  content=$(cat < "$file") || return 2
  # [[ == ]] matches extglob operators even with `shopt extglob` off, and backtracks exponentially on some
  # (`*(?|??|???)*(?|??|???)!`), so a list holding one is refused, comments included (0020 S33). Quoted: literal.
  case $content in *'?('*|*'*('*|*'+('*|*'@('*|*'!('*) return 2 ;; esac
  # Bash 3.2's matcher backtracks on plain stars (`*a*a*b`: 62 s against 4096 characters; two stars: 0.05 s), so a
  # pattern with more than two `*` is refused; comments don't count (0020 S42).
  local glob rest
  while read -r glob rest; do
    [[ -z "$glob" || "$glob" == \#* ]] && continue
    case $glob in *\**\**\**) return 2 ;; esac
  done <<<"$content"
  printf '%s\n' "$content"
}

# match_list <rel-path>: print the first line of the list on stdin that matches ("<glob> <reason...>"); status 0 match,
# 1 none. Feed it with <<<"$content", which ends the last line for `read`.
match_list() {
  local rel=$1 glob rest
  while read -r glob rest; do
    [[ -z "$glob" || "$glob" == \#* ]] && continue
    # shellcheck disable=SC2053  # unquoted RHS = glob match on purpose
    if [[ "$rel" == $glob ]]; then
      printf '%s %s\n' "$glob" "$rest"
      return 0
    fi
  done
  return 1
}

# glob_match <rel-path> <patterns-file>: read_list, then match_list. Status: 0 match, 1 no match or the list is absent,
# 2 read_list's error.
glob_match() {
  local rel=$1 content rc=0
  content=$(read_list "$2") || rc=$?
  (( rc == 0 )) || return "$rc"
  match_list "$rel" <<<"$content"
}

# list_error <hook> <list>: block because a pattern list can't be used (G-FAIL-06): it can't be read, isn't a regular
# file, is over 1 MiB, holds an extglob operator, or its path can't be resolved. Only from a guard's top level:
# an `exit` inside $(…) would end only the subshell.
list_error() {
  echo "BLOCKED [G-FAIL-06] by $1: the pattern list '$2' can't be used, so the guard fails closed." >&2
  echo "Procedure: tell the human; they fix defaults/$2 in the plugin or .aiops/config/$2 in the repo: it must be a readable regular file of at most 1 MiB, under directories (a parent that is a file or a broken link counts), hold no extglob operator ('?(', '*(', '+(', '@(', '!(') and at most two '*' per pattern; the plugin's own list must exist. (details: \`sdlc why G-FAIL-06\`)" >&2
  _guard_blocked=1; exit 2   # an intentional block (0020 S37)
}

# Plugin root (hooks run with CLAUDE_PLUGIN_ROOT set; fall back to this file's location for tests).
PLUGIN_ROOT=${CLAUDE_PLUGIN_ROOT:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}

# aiops_enabled <root>: the SDLC rules act only in repos initialized with `sdlc init`: .aiops/ on disk, or tracked in
# git (so deleting the folder can't switch them off). Safety rules (secrets, force-push, prod deploy) never check this.
aiops_enabled() {
  [[ -d "$1/.aiops" ]] || [[ -n "$(git -C "$1" ls-files -- .aiops 2>/dev/null | head -n1)" ]]
}

# secret_template <rel>: .env.example / .sample / .template are documentation, not secrets.
secret_template() {
  case "$1" in
    .env.example|*/.env.example|.env.sample|*/.env.sample|.env.template|*/.env.template) return 0 ;;
    *.pub) return 0 ;;   # public keys are not secret
  esac
  return 1
}

# config_match <rel-path> <root> <name>: glob_match against the plugin default list and .aiops/config/<name>, with
# glob_match's status. Only "no match" (1) moves on to the project list: an error (2) on the first, or its absence,
# is returned at once.
config_match() {
  local rc=0
  # the shipped list is required: absent means a partial install or a wrong CLAUDE_PLUGIN_ROOT, never "no rules" (0020 S34)
  [[ -e "$PLUGIN_ROOT/defaults/$3" || -L "$PLUGIN_ROOT/defaults/$3" ]] || return 2
  glob_match "$1" "$PLUGIN_ROOT/defaults/$3" || rc=$?
  (( rc == 1 )) || return "$rc"
  glob_match "$1" "$2/.aiops/config/$3"
}

# test_lock <root>: path of the /fix test lock.
test_lock() { printf '%s/.aiops/state/test-lock' "$1"; }

# is_test_path <path> <root>: config_match's status for the test-paths lists (0 test path, 1 not, 2 read error).
is_test_path() {
  local rel
  rel=$(rel_path "$1" "$2")
  config_match "$rel" "$2" test-paths >/dev/null
}

# secret_scan <hook-json>: the shell/search secret-read scan (lib/sdlc_engine/secret_scan.py). Returns 0 (allow) or
# 1 after printing the block to stderr; fails closed if python3 can't run it. -I: no cwd, PYTHONPATH or user site.
secret_scan() {
  local rc=0
  local py=/usr/bin/python3; [[ -x "$py" ]] || py=python3   # not the first python3 on PATH
  printf '%s' "$1" | "$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from sdlc_engine.secret_scan import main; sys.exit(main())' "$PLUGIN_ROOT/lib" || rc=$?
  case $rc in
    0) return 0 ;;
    2) return 1 ;;
    *) echo "BLOCKED [G-FAIL-03] by zouj-ai-sdlc: the secret-read scan failed to run (exit $rc), so it fails closed." >&2
       echo "Procedure: install python3 >= 3.9, or tell the human; the error above names the cause (also a secret-paths list that can't be used: the plugin's missing, or one that isn't a regular file). (details: \`sdlc why G-FAIL-03\`)" >&2
       return 1 ;;
  esac
}

# allowance <root> <rule-id> <command>: true if the human listed this exact command for this heuristic rule in
# <root>/.aiops/config/allowed-commands. One definition of "exact" (lib/sdlc_engine/rules.py allowed()); called only
# on the block path. Any failure (no python3, a broken file) means no allowance: the command stays blocked.
allowance() {
  local py=/usr/bin/python3; [[ -x "$py" ]] || py=python3
  printf '%s' "$3" | "$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1])
from sdlc_engine.rules import allowed; sys.exit(0 if allowed(sys.argv[2], sys.argv[3], sys.stdin.read()) else 1)' \
    "$PLUGIN_ROOT/lib" "$1" "$2" 2>/dev/null
}

# real_path <path>: the canonical absolute path, as GNU `realpath -m` gives it, without GNU coreutils or Python (0020
# S6, S8; BusyBox and macOS have no `realpath -m`). It walks the path component by component from `/` (a relative
# path counts from $PWD), keeping a physical prefix: `.` is skipped; `..` takes the prefix's parent (physical while the
# prefix exists, text inside a missing part); a name that is a symlink is replaced by its target (read with
# `readlink`; a relative target counts from the prefix) and the walk goes on through it, at most 40 links; an existing
# name extends the prefix; a missing one is kept as text, only below a searchable directory. Every component is
# checked, also after a `..` leaves a missing part, so `missing/../<link>` resolves through the link. A link under
# /proc fails (its target depends on the process that reads it: /proc/self, /proc/thread-self, /proc/<n>/..., and
# /dev/fd, which links there), and so does a candidate of 1024 bytes or more, checked first and inside a missing part
# too (lstat could fail with ENAMETOOLONG and hide a later link; 1024 is macOS's PATH_MAX, below Linux's) (0020 S13,
# S17). An input of more than 4096 bytes (Linux's PATH_MAX) fails before the walk, which copies the rest of the string
# for each component and so takes time quadratic in its length (0020 S24); the input plus every link target spliced
# into the walk may total 8192 bytes, so a chain of long targets can't re-grow it (0020 S27). `real_path <path>
# pattern` (for a Glob pattern or a Grep glob, whose tail never exists): the limit applies only to candidates looked up
# on disk, outside a missing part, so every lstat still gets fewer than 1024 bytes (0020 S20). On failure:
# status 1, nothing on stdout, and "zouj-ai-sdlc: can't resolve '<path>': <reason>" on stderr. Never a truncated or
# unresolved path.
real_path() {
  local in=$1 mode=${2:-} rest prefix="" comp q t n=0 missing=0 budget nl=$'\n' LC_ALL=C   # C: ${#q} counts bytes
  _real_path_fail() { printf "zouj-ai-sdlc: can't resolve '%s': %s\n" "$(short_path "$1")" "$2" >&2; }
  case $in in *"$nl"*) _real_path_fail "$1" "the path contains a newline"; return 1 ;; esac
  if (( ${#in} > 4096 )); then   # before the walk, whose time grows with the square of the length (0020 S24)
    _real_path_fail "$1" "the path is too long to check (over 4096 bytes)"; return 1
  fi
  budget=${#in}   # the input plus every link target spliced in below: at most 8192 bytes (0020 S27)
  [[ "$in" == /* ]] || in="$PWD/$in"
  rest=$in
  while :; do
    while [[ "$rest" == /* ]]; do rest=${rest#/}; done
    [[ -n "$rest" ]] || break
    comp=${rest%%/*}
    if [[ "$rest" == */* ]]; then rest=${rest#*/}; else rest=""; fi
    case $comp in
      .) continue ;;
      ..)   # the prefix is physical, so its text parent is its physical parent; inside a missing part, text
        prefix=${prefix%/*}
        if (( missing > 0 )); then missing=$((missing - 1)); fi
        continue ;;
    esac
    q="$prefix/$comp"
    if (( ${#q} >= 1024 )) && [[ "$mode" != pattern || $missing == 0 ]]; then   # first, missing parts too (S17, S20)
      _real_path_fail "$1" "the resolved path is too long to check (1024 bytes or more)"; return 1
    fi
    if (( missing > 0 )); then prefix=$q; missing=$((missing + 1)); continue; fi
    if ! [[ -d "${prefix:-/}" && -x "${prefix:-/}" ]]; then
      _real_path_fail "$1" "'${prefix:-/}' is not a searchable directory"; return 1
    fi
    if [[ -L "$q" ]]; then
      if [[ "$q" == /proc/* ]]; then
        _real_path_fail "$1" "a link under /proc depends on the process that reads it"; return 1
      fi
      n=$((n + 1))
      if [[ $n -gt 40 ]]; then _real_path_fail "$1" "too many levels of symbolic links"; return 1; fi
      t=$(readlink "$q" && printf .) || { _real_path_fail "$1" "readlink failed"; return 1; }
      t=${t%.}; t=${t%"$nl"}                                # keep a target's own trailing newline visible
      case $t in
        '') _real_path_fail "$1" "a symlink target is empty"; return 1 ;;
        *"$nl"*) _real_path_fail "$1" "a symlink target contains a newline"; return 1 ;;
      esac
      budget=$((budget + ${#t}))   # a chain of long targets would re-grow the walk past the input bound (0020 S27)
      if (( budget > 8192 )); then
        _real_path_fail "$1" "the path and its link targets are too long to check (over 8192 bytes)"; return 1
      fi
      [[ "$t" == /* ]] && prefix=""                         # an absolute target restarts from /
      rest="$t${rest:+/$rest}"
      continue
    fi
    prefix=$q
    [[ -e "$q" ]] || missing=1
  done
  printf '%s\n' "${prefix:-/}"
}

# path_error <hook> <path>: block because a path can't be resolved (real_path or lexical_path printed the reason just
# before). G-FAIL-05, worded for the path, not as a broken plugin (0020 S11). Only from a guard's top level.
path_error() {
  echo "BLOCKED [G-FAIL-05] by $1: the path '$(short_path "$2")' can't be resolved (see the reason above), so it fails closed." >&2
  echo "Procedure: check the path: a symlink loop, a parent that isn't a searchable directory, a newline, a link under /proc, a path of 1024 bytes or more, or a link chain too long to walk can't be checked. (details: \`sdlc why G-FAIL-05\`)" >&2
  _guard_blocked=1; exit 2   # an intentional block (0020 S37)
}

# short_path <path>: the path for a message, at most its first 200 bytes and then "…" (0020 S30: a refused 200 KB input
# was echoed in full twice). The cut backs off (at most 3 bytes) to the start of a UTF-8 character, so the message
# stays valid text.
short_path() {
  local LC_ALL=C n=200 b   # bytes
  if (( ${#1} <= 200 )); then printf '%s' "$1"; return 0; fi
  while (( n > 197 )); do
    printf -v b '%d' "'${1:n:1}"
    (( b < 0 )) && b=$((b + 256))   # a signed char
    if (( b < 128 || b >= 192 )); then break; fi   # byte n starts a character: cut before it
    n=$((n - 1))
  done
  printf '%s\xe2\x80\xa6' "${1:0:n}"
}

# path_bound <hook> <path>: block (G-FAIL-05) a raw path of more than 4096 bytes before any path work: rel_path and the
# list matches are quadratic in their input too, and run before real_path's own bound (0020 S28). Only from a guard's
# top level (path_error exits).
path_bound() {   # [word]: a word of a shell command, which need not be a path (0020 S36)
  local LC_ALL=C   # bytes
  (( ${#2} <= 4096 )) && return 0
  if [[ "${3:-}" == word ]]; then
    echo "BLOCKED [G-FAIL-05] by $1: a word of the command is too long to check (over 4096 bytes): '$(short_path "$2")', so it fails closed." >&2
    echo "Procedure: split the command, or write long content to a file with the Write tool first. (details: \`sdlc why G-FAIL-05\`)" >&2
    _guard_blocked=1; exit 2   # an intentional block (0020 S37)
  fi
  printf "zouj-ai-sdlc: can't resolve '%s': the path is too long to check (over 4096 bytes)\n" "$(short_path "$2")" >&2
  path_error "$1" "$2"
}

# lexical_path <path>: the path made absolute (a relative one from $PWD) with `//`, `.` and `..` removed as text,
# touching nothing on disk: the form Claude Code's path normalisation gives before the kernel follows links (0020 S8).
# Status 1 and a message for a path with a newline in it, or one of more than 4096 bytes (0020 S24).
lexical_path() {
  local _lexical_out
  lexical_to _lexical_out "$1" || return 1
  printf '%s\n' "$_lexical_out"
}

# lexical_to <var> <path>: lexical_path's walk, its result assigned to <var> with `printf -v` in the caller's own
# process, so a loop can normalise many paths without a subshell each (0020 S41). Same status and messages. <var>
# must not be one of its locals (_v, p, out, comp, nl).
lexical_to() {
  local _v=$1 p=$2 out="" comp nl=$'\n' LC_ALL=C   # C: ${#p} counts bytes
  case $p in *"$nl"*) printf "zouj-ai-sdlc: can't resolve '%s': the path contains a newline\n" "$(short_path "$2")" >&2; return 1 ;; esac
  if (( ${#p} > 4096 )); then   # before the walk, as in real_path (0020 S24)
    printf "zouj-ai-sdlc: can't resolve '%s': the path is too long to check (over 4096 bytes)\n" "$(short_path "$2")" >&2; return 1
  fi
  [[ "$p" == /* ]] || p="$PWD/$p"
  while :; do
    while [[ "$p" == /* ]]; do p=${p#/}; done
    [[ -n "$p" ]] || break
    comp=${p%%/*}
    if [[ "$p" == */* ]]; then p=${p#*/}; else p=""; fi
    case $comp in
      .) ;;
      ..) out=${out%/*} ;;
      *) out="$out/$comp" ;;
    esac
  done
  printf -v "$_v" '%s' "${out:-/}"
}
