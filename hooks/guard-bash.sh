#!/usr/bin/env bash
# PreToolUse(Bash): block destructive, exfiltrating, or guardrail-bypassing commands.
# Exit 2 = block; stderr is shown to Claude. Every block states the reason and the procedure.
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
cmd=$(json_get tool_input.command <<<"$input") || fail_closed guard-bash $?
root=${CLAUDE_PROJECT_DIR:-$PWD}
enabled=0; aiops_enabled "$root" && enabled=1   # SDLC rules below only apply in initialized repos

# block <rule-id> <reason> [procedure]: the id is in defaults/rules (`sdlc why <id>` explains it).
block() {
  echo "BLOCKED [$1] by guard-bash: $2" >&2
  echo "Procedure: ${3:-explain why this is needed and ask the human to run it themselves.} (details: \`sdlc why $1\`)" >&2
  _guard_block
}

# Normalise whitespace for matching; u is the same with quotes and backslashes removed ('+main', "--force").
# heuristic <rule-id> <reason> [procedure]: a heuristic rule (defaults/rules class `heuristic`) blocks unless the
# human allowed this exact command for it in .aiops/config/allowed-commands; then only this rule is skipped and the
# checks below still run. Only initialized repos have that file.
heuristic() {
  (( enabled )) && allowance "$root" "$1" "$cmd" && return 0
  block "$@"
}

c=$(printf '%s' "$cmd" | tr -s '[:space:]' ' ')
u=${c//\"/}; u=${u//\'/}; u=${u//\\/}

# Regexes live in variables: inside [[ =~ ]] bash would otherwise parse ; & | as shell syntax.
S='(^|[ ;&|(])'   # start of a command word
E='([ ;&|)]|$)'   # end of a token

re_rm_root="${S}rm -[a-zA-Z]*r[a-zA-Z]* (/|~|\\\$HOME|\\.|\\*)${E}"
re_force_push="git push[^;&|]*( --force| -[a-zA-Z]*f[a-zA-Z]*${E}| --mirror${E}| [+][^ ;&|])"   # -fu, +refspec
re_push_main="git push[^;&|]*( |:)(main|master)${E}"
re_history="git (reset --hard|clean -[a-z]*f|filter-branch|filter-repo)"
re_bypass="(--no-verify|core\\.hooksPath|SKIP_STOP_VERIFY=1|--dangerously-skip-permissions)"
re_pipe_sh="(curl|wget)[^|]*\\| ?(sudo )?(ba|z)?sh${E}"
re_cred_print="(gh auth token|gh auth status[^;&|]*(-t|--show-token)|git( -[cC] [^ ;&|]+)* credential(-[a-z]+)? (fill|get)|aws configure (get [^;&|]*(secret|token)|export-credentials)|gcloud auth [^;&|]*print-[a-z-]*token|az account get-access-token|kubectl config view[^;&|]*--raw|docker-credential-[a-z0-9-]+ get|${S}op read)"
re_dump_env="(${S}printenv|${S}env${E})"                         # as a word, quotes kept: `grep "env" f` isn't one
re_dump_env_cmd="(^|[;&|(\`]) ?([^ ;&|]*/)?(printenv|env)${E}"   # in command position, quotes stripped: e''nv, ./env
re_environ="/proc/[^ ;&|]*/(env|e[^ ;&|/]*[*?[]|[*?[])"           # /proc/<pid>/environ, also as a glob
re_environ_word="(^|[ /])environ${E}"
re_environ_path="/environ${E}"                                     # any path ending in /environ: /dev/fd/../environ
re_proc_ctx="(/proc(/|$|[ ;&|])|(^|[ ])proc/|/p[^ /]*[*?[{][^ /]*/|/dev/fd(/|$|[ ;&|]))"   # a /proc or /dev/fd path
re_env_glob="(^|[ /])[^ ;&|/]*[*?[{]"                             # any glob or brace word in that context
re_ansi="[$]'"                                                     # $'…' (matched on $c: $u has no quotes)
re_proc_dump="(grep +-[a-zA-Z]*[rR]|tar +[^;&|]*c|xargs|rsync|cp +-[a-zA-Z]*[rRa])"   # directory dumps there
re_echo_secret="echo .*\\\$[A-Z_]*(KEY|TOKEN|SECRET|PASSWORD)"
re_system="${S}(sudo|mkfs|dd if=|chmod -R 777)${E}"
re_gate="gh (pr merge|pr review [^;&|]*--approve|release delete|repo delete)"
re_lock="\\.aiops/state/test-lock"
re_write_op="(>|${S}(sed -i|tee|mv|cp|rm|truncate|perl -pi)${E})"

[[ "$c" =~ $re_rm_root ]]    && block G-BASH-02 "recursive delete of root/home/cwd" "name the paths to remove."
[[ "$u" =~ $re_force_push ]] && block G-BASH-03 "force push" "create a new commit (or git revert) and push normally."
(( enabled )) && [[ "$u" =~ $re_push_main ]] && block G-MERGE-03 "direct push to main/master" "push a feature branch and open a PR (/zouj-ai-sdlc:pr)."
[[ "$c" =~ $re_history ]]    && block G-BASH-04 "history/worktree destruction" "use git revert or git stash; ask the human if history must change."
[[ "$c" =~ $re_bypass ]]     && block G-BASH-05 "attempt to bypass hooks or permissions" "fix what the hook reports; ask the human if a hook is wrong."
[[ "$c" =~ $re_pipe_sh ]]    && block G-BASH-06 "piping remote script to shell" "download the script, show it for review, then run it."
# Secret reads: every word of every command (substitutions included; heredoc bodies, message values and grep patterns
# excluded), after ~/$HOME/glob expansion and with `cd` tracked, against defaults/secret-paths + .aiops/config/secret-paths.
# One python pass (lib/sdlc_engine/secret_scan.py) instead of a subshell per word.
secret_scan "$input" || _guard_block
[[ "$u" =~ $re_cred_print ]] && block G-ENV-01 "printing credentials into the session" "use the tool's own auth (gh, git, aws) without printing the token; never read real secrets."
# the secret rule first: a command matching both reports the id that can never be allowed
[[ "$c" =~ $re_echo_secret ]] && block G-ENV-04 "echoing a secret-named variable prints a credential" "check that it's set without printing it ([ -n \"\$VAR\" ])."
{ [[ "$u" =~ $re_environ ]] || [[ "$u" =~ $re_environ_path ]] || { [[ "$u" =~ $re_proc_ctx ]] && { [[ "$u" =~ $re_environ_word ]] || [[ "$u" =~ $re_env_glob ]] || [[ "$u" =~ $re_proc_dump ]] || [[ "$c" =~ $re_ansi ]]; }; }; } && block G-ENV-05 "reading a process environment prints every secret in it" "read the one variable you need by a name that isn't secret, or check that it's set ([ -n \"\$VAR\" ])."
{ [[ "$c" =~ $re_dump_env ]] || [[ "$u" =~ $re_dump_env_cmd ]]; } && heuristic G-ENV-03 "dumping the environment can print secrets" "read the one variable you need by a name that isn't secret, or check that it's set ([ -n \"\$VAR\" ])."
[[ "$c" =~ $re_system ]]     && heuristic G-BASH-07 "privileged or dangerous system command"
(( enabled )) && [[ "$c" =~ $re_gate ]] && block G-MERGE-04 "merging/approving/deleting is a human gate" "a CODEOWNER approves and merges the PR (state 5 is the human's decision); the agent never approves its own work."

(( enabled )) || _guard_allow

# Test lock: the lock may only be released by the Stop hook (make check green) or a human.
if [[ "$c" =~ $re_lock ]] && [[ "$c" =~ $re_write_op ]]; then
  block G-TEST-01 "modifying the test lock" "fix the code until make check passes; the Stop hook releases the lock."
fi
if [[ -f "$(test_lock "$root")" ]] && [[ "$c" =~ $re_write_op ]]; then
  # Each test-paths list is read once per run, not once per token (0020 S29); 2: it can't be read (G-FAIL-06).
  rc=0; tp_default=$(read_list "$PLUGIN_ROOT/defaults/test-paths") || rc=$?
  if (( rc > 0 )); then list_error guard-bash test-paths; fi   # the shipped list is required: absent is an error (0020 S34)
  rc=0; tp_project=$(read_list "$root/.aiops/config/test-paths") || rc=$?
  if (( rc > 1 )); then list_error guard-bash test-paths; fi
  # The globs of both lists, split once: a token is matched against them in this process, with no here-string per
  # token (Bash 3.2 writes a temporary file for each), the same globs and order as match_list (0020 S48).
  tp_globs=()
  while read -r g _; do
    [[ -z "$g" || "$g" == \#* ]] && continue
    tp_globs+=("$g")
  done <<<"$tp_default
$tp_project"
  # is_tp <rel>: 0 when a test-paths glob matches it.
  is_tp() {
    local g
    for g in ${tp_globs[@]+"${tp_globs[@]}"}; do
      # shellcheck disable=SC2053  # unquoted RHS = glob match on purpose
      [[ "$1" == $g ]] && return 0
    done
    return 1
  }
  # Words from the command with quotes and backslashes removed (u) and every redirection or control character made a
  # space, so `>>tests/x`, `2>tests/x`, `x>tests/x` and `'tests'/x` are seen as `tests/x` (0020 S44).
  # One character at a time: on Bash 3.2 a bracket pattern (`${u//[<>|&;()]/ }`) is super-linear, more than 600 s
  # on a 30 KB command, where each of these takes milliseconds (0020 S48).
  words=${u//'<'/ }; words=${words//'>'/ }; words=${words//'|'/ }; words=${words//'&'/ }
  words=${words//';'/ }; words=${words//'('/ }; words=${words//')'/ }
  read -ra toks <<<"$words"   # split without glob expansion
  for tok in "${toks[@]}"; do
    [[ -n "$tok" ]] || continue
    path_bound guard-bash "$tok" word   # before the prefix strip and the list match (0020 S28, S36: a word)
    rel=${tok#"$root"/}; rel=${rel#./}   # rel_path, without a subshell per token
    rc=1
    if is_tp "$rel"; then rc=0; fi
    case $tok in   # `..`, `/./` or `//`: also the form with them removed as text, from the root (0020 S35)
      *..*|*/./*|*//*)
        if (( rc != 0 )); then
          if [[ "$tok" == /* ]]; then lex=$tok; else lex="$root/$tok"; fi   # from the root, as `cd "$root"` did
          lexical_to lex "$lex" || path_error guard-bash "$tok"   # in this process: no subshell per token (0020 S41)
          rel=${lex#"$root"/}
          if is_tp "$rel"; then rc=0; fi
        fi ;;
    esac
    if (( rc == 0 )); then
      block G-TEST-02 "test files are locked during /zouj-ai-sdlc:fix ($(short_path "$tok"))" "change production code only; the approved failing test defines done."
    fi
  done
fi

_guard_allow
