# Known gaps: detailed notes

Every known gap, with its forms, examples and residuals. The summary table is in
[architecture.md](architecture.md#known-gaps-intent-0006), and the threats are in its
[threat model](architecture.md#threat-model).

<details>
<summary>Detailed gap notes (by intent)</summary>

- **Git config keys and variables** not yet known to the guard: `protocol.ext.allow`, `core.gitProxy`,
  `remote.*.uploadpack`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT/KEY/VALUE` (refused on a git command while the
  gates are on since 0026 S27 when set by a `NAME=` word, unread in a repo without `.aiops/`), `GIT_SSH` program
  files, and config files that carry keys the guard reads in `-c`: `-c include.path=<file>`,
  `--config-env=include.path=V`, `includeIf.*`, `HOME=` and `XDG_CONFIG_HOME=` on a git command (0026 review round 5,
  R5-1).
- **Git commands:** clone's default directory, and routes that move the tree or a ref without a diff the guard reads
  (0027): `git read-tree <tree>` without `-u` (it changes only the index; `--prefix=.aiops/…` stages artifacts there)
  followed by `git commit`, which records that tree (0026 review round 1 H-4); aliases in the user's git config
  (`git co other`: only `-c alias.NAME=VALUE` on the command line is resolved, and one alias level only, so
  `-c alias.a=b -c alias.b=… a` isn't followed); `update-ref -d`/`symbolic-ref -d`, which delete a ref unjudged;
  `git bisect`, which checks out commits unjudged; a case variant of HEAD's branch
  (`update-ref refs/heads/FEAT/0001-csv-export other`: the branch name is compared literally); a failure of the
  `symbolic-ref -q HEAD` probe, which reads as "not HEAD's branch" (not forcible in practice); a `..` whole-tree
  pathspec from a subdirectory (`cd src && git checkout other -- ..`, `git restore -s other ..`), as on main; and
  `GIT_LITERAL_PATHSPECS` (or another `GIT_*_PATHSPECS`) set on the agent's own command line, which changes how git
  reads that command's pathspecs (since 0026 S20 the guard's own lookups drop them from the hook's environment).
- **Downloads with an unknown name:** `wget -i`, `--content-disposition`, `curl -J`, `aria2c`, `http`.
- **File forms:** `find -fprint`, `cpio -pdl`, `cp -s` farms, and what a filesystem folds beyond Python's
  `casefold()`: APFS compares names in its own normalization (a decomposed `é` equals the composed one), NTFS through
  its upcase table. The guarded names are ASCII, so no known name is affected.
- **Shell forms:**
  - `${@:1}` and array positional forms
  - `)#<<EOF`: a `<<` in a comment after `)` skips the following lines
  - a stuck operator before a redirection: `true&&>/dev/null cmd` merges `cmd` into the previous command
  - `$'…'` in a heredoc delimiter
  - a `#` and a quote both nested inside `"$(…)"`
- **Subshells:** a subshell's `cd` and assignments persist past its `)`, as on main, so `(cd src); rm -rf .aiops` is
  judged in `src`. Exact scoping was fooled by a `)` that bash keeps inside a word (`` `)` ``, `${x/)/}`) in four
  review rounds. Assignments that bash makes in a subshell of its own (pipeline members `d=x | cat`, `&` jobs) or only
  conditionally (`false && d=x`, a `case` arm) are also taken as made.
- **Environment dumps** through dynamic command words (`x=export; $x -p`, `$(echo set)`), and G-ENV-05 false
  positives when a `/proc` read and an unrelated glob share one line.
- **A command or phrase typed into a session the agent starts.** `claude -p "/zouj-ai-sdlc:setup solo"`, or
  `claude -p "Plan Approved 0001"`, reaches the prompt hook as a prompt, and no environment marker separates it from a
  human's (probed 2026-11-10: a human's own session shows both markers). What bounds it today: the setup command acts
  only in the session's repo with the untouched template config (or none) and nothing approved (in its files or its
  history), and leaves a visible commit; an approval phrase still needs a role member's pull request review under
  `team`. Under `solo` nothing does. Deleting the refs that hold the only approval commits (`update-ref -d`, a
  plumbing gap above) would pass the history check. A crafted payload piped into `sdlc hook prompt` or the plugin's
  `hooks/engine.sh` is refused by G-GATE-07 in every repo, `.aiops/` or not (0007 reviews r7-r10). The check fails
  closed: a script named `engine.sh`, or any script run with an engine event as its first argument (`prompt`,
  `pre-bash`, …; a bare PATH command such as `make prompt` excepted), runs only when its path, from the cwd and
  every `cd`/`pushd` before it, resolves to an existing file that isn't the plugin's or byte-equal to it; the
  plugin's directory, a variable or glob in the path or in a name that could expand to `engine.sh` (`engine.s?`,
  `e*.sh`, `engine.sh$IFS…`), `popd`, `cd -`, an unknown home, `CDPATH` or `env -C`/`--chdir` counts as the
  plugin's (so `cd $PROJ && ./engine.sh` is refused too). A shell or `source` is checked word by word, whatever
  its options (`bash -O extglob …`, `--rcfile f`), and a bare name it is given is resolved from the cwd. **As a
  class, static parsing can't close this route**: a non-literal event (`./x.sh $E`), an event inherited by a sourced
  script (`set -- prompt; . <plugin>/hooks/e*`), a copy under another name run later (also through an inline
  `PATH=$PWD:$PATH run prompt`), the script fed on stdin (`bash < …/engine.sh`), its text run by
  `bash -c "$(cat …)"`, or a script file the agent wrote that pipes a payload into
  `python3 -I <plugin>/bin/sdlc hook prompt` still feed the hook. Their effect
  is the accepted residual below (an agent-started session), and on that path the session-repo condition holds
  only as far as the caller's `CLAUDE_PROJECT_DIR` does (Claude Code sets it for a real hook). The review under `team`
  (which G-GATE-08 keeps the agent from giving), and the planned pre-bash rule against agent-started sessions, are the controls. Another plugin's
  scripts and directories are not refused (0007 r14). The hook's warnings
  (`systemMessage`) reach a human only in the human's own session; in a session the agent starts, the human sees
  only the commit. To add: a pre-bash rule against starting a Claude session that carries a gate phrase or the
  setup command (found in the 0007 spec, rated MEDIUM in the PR #18 security review).
- **The guards' quadratic regexes** (0020, 0023). guard-bash's regexes other than the gcloud check, and
  `engine.sh pre-bash`'s own, cost the square of the command's length, as bash's did, within the 65,536-byte cap
  (`G-FAIL-05`, on the raw command and on the folded one). The shell parse itself is linear since 0025. On one long
  word at the cap, `FORMAT_TRAILER_RE` alone cost 4.9 s of 5 s (over 10 s on CI's and musl's Python 3.12, where the
  watchdog then blocked it); since 0025 S17 it runs only on a command carrying `AIOps-`, and the at-cap word takes
  0.2 s. Other shapes still cost seconds: `ENGINE_EVENT_RE` on a run of `{a,b}` passes 5 s from about 30 KB and meets
  the 10 s watchdog (a block) from about 40 KB (0025 review round 4). Since 0026 the human-only text regexes
  (`TRAILER_RE`, `FORMAT_TRAILER_RE`, `ENV_RES`, `UNINSTALL_RE`) run in every repo (ADR 0004), under the same cap and
  watchdog; 0026's dump check is a linear token walk. For a later intent.
- **The shell scan's template and link handling** (0023). guard-read decides template-ness per form, so a link named
  `keys.pub` or `.env.example` that leads to a secret directory blocks (`G-SEC-06`). The shell scan's `secret_hit`
  still exempts a template name and follows no links: `ln -s ~/.ssh k; cat k/config` passes it.
- **Two pattern matchers** (0023). The gate path (`guards/`, `cli.py`: protected, readonly-exempt and toolchain
  paths, about 20 callers) still matches through `machine.globs`/`glob_hit`, next to `core/lists.py`, which every
  guard uses. Switching them changes `check_bash`/`check_edit`'s matching and needs a corpus of its own.
- **stop-verify's loop guard matches raw text** (0023). When the engine can't run, `stop-verify.sh` lets a stop through
  if the payload's text matches `"stop_hook_active"[[:space:]]*:[[:space:]]*true`, wherever that text sits; a working
  engine reads the payload as one JSON object. Claude Code sends the field as a boolean at the top level, so this
  only lets through what a second consecutive stop already does.
- **Archive members and incoming git** (0025, stress-test decision 1). `tarfile.getmembers` on a `tar -x` archive
  (G-FILE-06's member names, `guards/`) reads the whole archive with no bound, and `_incoming_git`'s git calls
  (stash, merge, rebase, cherry-pick sources) wait 10 s each through `machine.git` and read a timeout as no answer,
  outside the pre-bash deadline. Since S15 both are bounded in time by the 10 s call watchdog (a `G-FAIL-03` block,
  the git child killed), so neither can outlast the hook timeout any more. What stays open: their work isn't bounded
  in size (a large archive is read whole until the watchdog fires), and an `_incoming_git` call that times out inside
  the 10 s still reads as no answer. Those older lookups (merge, rebase, cherry-pick) are also non-strict (a failed
  `git diff` reads as an unknown ref, a block that names the wrong cause, not G-FAIL-03) and rename-blind (no
  `--no-renames`, so `--name-only` names only a rename's destination, and a merge that moves `.aiops/config.json` away
  doesn't name it), unlike 0026's switch, reset and revert lookups (`_git_bounded`, strict, `--no-renames`). For 0027.
- **Left open by 0026's review round 1** (for 0027). Edit/Write into another repo's .aiops/ from a session repo
  without one: `check_edit` returns at once when the session's repo has no `.aiops/` (M-5, as on main), and the
  `git commit -F <file>` trailer check (G-GATE-06) runs only with the gates. guard-bash's dump scan refuses
  `declare -fx` and `declare --` (stricter than the environment needs), reads `watch 'ps e'` as one quoted word
  though watch runs it through `sh -c`, and ends a double-quoted `$(…)` (since 0026 S25, also one in an unquoted
  heredoc body) at a case arm's `)` inside it.
- **Left open by 0026's review round 2** (for 0027).
  - Whole-tree pathspecs spelled other than `.` (M-7, as on main): `git checkout other -- .//`, `-- ./.`,
    `-- "$PWD"`, `-- <repo root>` and `git restore -s other -- .//` bring another branch's config in, beside `..`;
    so does an exclusion-only pathspec, which git reads as the whole tree minus the exclusions: `:!` and `:^`
    on any writing git command (`':!src'`, `':^x'`), `:(exclude)` on `rm`, `stash push` and `clean` (review round
    5, R5-2).
  - Windows names: Win32 strips trailing dots and spaces (`Write .aiops/0001-csv-export/plan.md.`, `plan.md `),
    8.3 short names (`AIOPS~1`) and NTFS streams (`plan.md::$DATA`) reach an artifact under another name.
  - Dump wrappers guard-bash doesn't see through: `setsid`, `ionice`, `taskset 1`, `chrt -o 0`, `exec -a x`,
    `find … -exec ps e \;`, `script -qc 'ps e' /dev/null`; and `declare -g`, `typeset -g`, `{set,}`,
    `f() { set; }; f`, `readonly -p`.
  - Git writers with an output path, as on main: `git diff --output=`, `git log --output=`, `git archive -o`,
    `git format-patch -o .aiops/`, `git bundle create .aiops/x`, `git merge-file .aiops/config.json a b`.
  - `git remote add|set-url|rename` pointing `origin` at another repository, after which a plain `git fetch` (allowed)
    writes `refs/remotes/origin/<main>`; and a replace ref a human already made, which the guard ignores
    (`GIT_NO_REPLACE_OBJECTS=1`) while git honours it.
- **Left open by 0026's review round 3** (for 0027).
  - G-GATE-06's commit-message file forms, as on main: `git commit -Fmsg.txt`, `-aF msg.txt`, `--fil=msg.txt` and
    `-F - < msg.txt` with an approval trailer in the file aren't read (only `-F <file>`, `--file <file>` and
    `--file=<file>` are).
  - Quoted heredoc bodies a shell runs: the dump scan drops the body of `bash <<'E'`, `sh -s <<'E'`,
    `source /dev/stdin <<'E'` and `cat <<'E' | sh` as text, so a `set` there passes (the `bash < file` class of the
    threat model, not yet named for dumps).
  - A case variant of an existing branch before `-C`/`-B` (`git switch -C Side && git reset --soft side~1`): S16's
    existence probe compares the name literally, so on APFS or NTFS the force-create isn't counted as a ref move.
  - The dump scan's unquoted heredoc body (0026 S25) ends at the first line that equals its delimiter once stripped
    (`_Bodies`), where bash needs the line exactly (after `<<-`'s leading tabs): a body line ` EOF` ends it early, and
    the lines after it are read as commands, comments included, as before S25.
  - A test that sets `os.environ` without restoring it (`tests/test_guards.py`, the file's existing pattern).
- **Left open by 0026's review round 4** (for 0027). For main's refs the local guard is a deterrent; the
  CI audit, which reads the profile, the roles and config from the base branch, is the guarantee.
  - A commit on main made where the guard doesn't look, in a clone of the repo or in another worktree, and
    pushed or fetched back by a plain `git push` or `git fetch`, which names no destination the guard reads.
  - `rebase -i` with a scripted editor (`GIT_SEQUENCE_EDITOR="sed -i '$a pick <sha>'"`, `-c sequence.editor=…`,
    `core.editor`): the editor's command is judged, the todo list it writes isn't, so a commit picked from another
    branch brings its tree in unjudged.
  - The stash's own trees aren't judged against HEAD: the guard reads `git stash show` (the stash's parent to the
    stash) only, so `stash apply|pop --index` (the stashed index) and `stash branch <name>` (a checkout of the
    stash's parent) bring in what that diff doesn't show. `stash store` is refused since S27, so only a stash made
    before the session or by another route remains.
  - R4-5's shell forms, which hide a dump from the scan: a case arm inside an unquoted `$(…)`
    (`echo $(case x in x)#<<'E'⏎set⏎E⏎;; esac)`), `time -p [[ a =~ ( # ) ]]; set`, and a body line ` EOF` (a
    leading space) that ends an unquoted body early, followed by an apostrophe.
  - `git stage --pathspec-from-file=…`: `stage`, an alias of `add`, isn't among the subcommands S22 reads.
  - `_long_is` (`guards/git_ops.py`) accepts an abbreviated long option without checking that the prefix is unique.
  - Paths read from input: `xargs git rm`, `xargs git checkout-index`, `xargs git update-index`.
  - `--config-env` of an editor, pager or alias key in a repo without `.aiops/` (0026 S27): its value comes from the
    environment, so the command it runs isn't judged by the safety checks, as `-c core.editor=…` is.
  - Gated git path words (0026 S28): a glob that starts with a wildcard and reaches a guarded file that exists only
    on another ref, under a name no probe has (that ref's tree isn't listed); and a `$x` whose value was set outside
    the command (`${x}` and substitutions are refused).
  - Stricter than bash, so fail closed (0026 S26): a heredoc inside a `$(…)` inside arithmetic
    (`$(( $(cat <<E …) ))`) is read as commands; an unquoted body's `$$(…)` is read as a substitution where bash
    prints the PID and the text; `${x#$(set)}` is read as a dump.
  - A CPU-timing growth test that failed once under three concurrent reviewers and passed alone.
- **Left open by 0026's review round 5** (for 0027). Each is also on main or in an earlier round (plan S29's
  round-5 rule), and CI's approval audit still holds for each.
  - R5-1: a config file hands git a refspec that moves main, which S27 reads only from `-c`, `--config-env` of the
    keys it knows and `GIT_CONFIG*` words: `-c include.path=<file>`, `--config-env=include.path=V`, `includeIf.*`,
    and `HOME=`/`XDG_CONFIG_HOME=` (or `export HOME=…`) on a git command, whose global config git then reads.
  - R5-2: an exclusion-only pathspec (`git checkout other -- ':!src'`, `git restore -s other -- ':^x'`,
    `git rm -r --cached ':(exclude)src'`), the whole tree to git; S28 skips exclusion words as adding no path.
  - R5-3: `cd $(…)`, `` cd `…` ``, `pushd $(…)`, and `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)`: the cwd isn't known, so
    the relative targets after it are judged in the old directory (`.aiops/` in a gated repo, `~/bin` in every repo).
    `git -C $(…)` itself is refused (S28).
  - R5-4: an abbreviated `--target-directory` (`cp --target-dir ~/bin x`, `--target-d=…`, for `cp`, `install`, `ln`)
    in every repo, and `mv --target-dir=<dir>` (the `=` form); the full option and `mv --target-dir <dir>` are
    refused.
  - R5-5: a backslash in a git path word (`git checkout other -- '\.aiops/config.json'`, `.aiops\/…`): a glob
    character to git, not to S28's trigger (`*`, `?`, `[`).
  - R5-6: an `((` or `$[` earlier in a command makes the dump scan read a later quoted heredoc body as commands
    (`_Docs.keep_from`, S17), so an apostrophe there hides a dump on the line after it
    (`echo $((1+1))⏎cat <<'E'⏎it's⏎E⏎export -p`); since S26 the lexer tracks arithmetic exactly.
  - R5-7: `tar -xf x.tar -C $HOME` (`-C$HOME`, `--directory=$HOME`) with a member `bin/…`: `$HOME` isn't expanded
    there, where `-C ~` is refused.
  - R5-8: `GIT_CONFIG_*` set without a `NAME=` word (`: ${GIT_CONFIG_COUNT:=1}`, `printf -v GIT_CONFIG_COUNT 1`,
    then `export`), the "variables set outside the command" class.
  - S27's `worktree add <dir> <main>` refusal is sidestepped in two steps (`worktree add --detach ../wt main` or of
    another branch, then `git -C ../wt switch main`), and `worktree add ../wt -` and `@{-1}` aren't resolved; the
    commit then made there is round 4's first entry.
  - False blocks, stricter than main: a word holding `GIT_CONFIG…=` anywhere in the segment, a commit message
    included (`git commit -m 'GIT_CONFIG_COUNT=2 was the bug'`, `grep -rn GIT_CONFIG= src`; G-FILE-06), and
    `git restore --staged :/` (G-ART-08, where `git restore --staged .` passes); G-ART-08 names a substituted word
    as `'$'`, not its text.
  - Tests: `BashRule.test_corpus_through_the_rule` [bash-302-init] depends on the `TMPDIR` length (its "path too
    long" message is truncated), and `tests/protected_oracle.py` raises a DeprecationWarning (`re.split`'s
    positional maxsplit) on Python 3.14.
- **Left open by 0026's review round 6** (for 0027). Both are in every round of 0026's dump scan; main has no such
  scan, so neither is laxer than main.
  - R6-3: a dump after an assignment whose value holds a substitution (`x=$(true) export -p`, `` x=`true` set ``,
    `x="$(true)" set`, `x=$((2)) set`): after the `)` that closes it, the scan no longer reads a command position.
    `x=1 set` and `x=$(true); set` are `G-ENV-03`.
  - R6-4: a dump on the line after an escaped backslash (`echo a\\⏎set`, `ls x\\⏎export -p`): the hint pre-filter
    joins `\⏎` before it reads `\\`, so the next line's word is glued to the previous one and the scan never runs.
- **Left open by 0026's review round 7** (for 0027). Also on main.
  - R7-3: an `ln` option value read as `-s` (`ln -S -s .aiops/config.json x`, `ln --suffix -s …`): the guard judges
    a symbolic link, where `ln` takes `-s` as the suffix and makes a hard link, so a later write to `x` changes the
    config (`ln .aiops/config.json x` is `G-ART-05`).
- **Left open by 0026's review round 9** (for 0027). Also on main. Round 9's other link forms (an `ln -s` into an
  existing directory, a link name under an earlier link, an `ln -S` value read as the source, a reverse-order chain, a
  self-link) make a symlink and write in one command, so 0026 S37 refuses them (G-FAIL-05).
  - R9-4: `git -C <link>` (`ln -s .aiops q && git -C q rm -r 0001-csv-export`): git porcelain paths aren't among the
    writes S37 counts, and they're read from the `-C` directory, not judged as written under the link.
  - R9-6: each later path is judged once per destination its link was given, so relinking one name N times costs N per
    target (`ln -sf a0 q; … ln -sf aN q; echo x > q/y`: about 3 s at N = 100); from about N = 300 the 5 s deadline
    blocks it with `G-FAIL-03`. Fail-closed, and not an everyday shape.
- **Left open by 0026's review round 10** (for 0027). Also on main.
  - R10-5: `defaults/protected-paths` lists two workflows only, `deploy.yml` and `aiops-gates.yml`, so a shell write to
    another (`echo x > .github/workflows/ci.yml`) isn't refused locally; CODEOWNERS on `/.github/` and the required
    audit workflow are what cover it.
- **Left open by 0026's review round 11** (for 0027). Also on main.
  - R11-2: the gate guard doesn't read a quoted `watch '…'` or `parallel '…'`: the one quoted word is re-quoted as one
    command word, where both run it through a shell (`watch -n1 'echo x > ~/bin/zz'`, `parallel 'rm -rf {}' :::
    .aiops/0001-csv-export`). `watch` needs a terminal.
- **Left open by 0026's review round 13** (for 0027). Also on main.
  - R13-4 and R13-5: closed by 0027 for the forms its tests pin (`find out -maxdepth 0 -exec cp evil ~/bin/tool \;`,
    `cat <(cp evil ~/bin/tool)`); what they leave is under "Left open by 0027".
  - R13-6: symlinks made by other tools aren't counted by S37's rule: `cp -P`, `cp -a`, `rsync -l`, `git checkout` or
    `git restore` of a committed link, a `tar` link member in a repo without `.aiops/`, followed by a write through
    them in the same command.
  - R13-7: closed by 0027 for a leading `GIT_WORK_TREE=<dir>`, also read as `git -C <dir>`
    (`GIT_WORK_TREE=.claude git checkout HEAD -- settings.json`); a cwd outside the work tree is under "Left open by
    0027".
  - R13-9: `patch` through a link the command made, and writers with an output option (`sort -o`, `tar -cf`), aren't
    among the writes the guard reads.
- **Left open by 0026's review round 14** (for 0027). Also on main.
  - R14-4: closed by 0027: a prefix `GIT_INDEX_FILE=<path>` is a write target and a prefix `GIT_DIR=<dir>` a written
    directory (`GIT_INDEX_FILE=$HOME/bin/tool git add in.txt`, `GIT_DIR=$HOME/bin git init` refused).
- **Left open by 0026's review round 15** (for 0027). Also on main.
  - R15-3: exported git directories the guard doesn't read: export by name (`GIT_WORK_TREE=$HOME/bin; export
    GIT_WORK_TREE; git checkout HEAD -- zz`, `export GIT_WORK_TREE; GIT_WORK_TREE=…`), `set -a`, `local -x`,
    `readonly -x`, `eval export …`, and a child shell that inherits the variable (`export GIT_WORK_TREE=$HOME/bin;
    bash -c 'git checkout HEAD -- zz'`, `GIT_WORK_TREE=$HOME/bin sh -c '…'`).
  - R15-5: a descriptor a program opens, not a `<`: `flock $HOME/bin/tool sh -c 'echo x > /dev/fd/3'` (util-linux
    flock passes the file on descriptor 3).
  - gawk's in-place extension named in the program text (`@include "inplace"`, `-e`, `--source`) or loaded with
    `-f inplace.awk`; the options `-i`/`--include` are read (0026 S39, S40).
- **Left open by 0026's review round 16** (for 0027), the descriptor and `/proc` class as a whole (S40's stopping
  rule). Also on main. The guard reads a write target lexically, as written; a target that reaches `/dev/fd`,
  `/dev/std…` or `/proc` by a route its written form doesn't show isn't seen:
  - R16-2: a link made by an earlier command (`ln -s /proc/self/fd pfd`, then `exec 3< ~/bin/tool; echo x > pfd/3`;
    `ln -s /dev/stdin si`, then `echo evil < ~/bin/tool > si`): the link is resolved in the guard's own process.
  - a cwd the guard can't know after `cd $(…)` (R5-3: `cd $(echo /dev) && echo x > fd/3`).
  - a descriptor a program opens or writes: `flock f` (R15-5), `sed -n w/dev/fd/3`.
  - R16-3: `~-` in a target (`cd $HOME/bin && echo x > ~-/y`) blocks with `G-FAIL-01` ("Could not determine home
    directory"): fail-closed.
- **Left open by 0026's review round 17** (for 0027), routes of the descriptor and `/proc` class (S40's stopping
  rule). Also on main.
  - R17-1: closed by 0027 for the literal `/proc/self/cwd` prefix (`git -C /proc/self/cwd`, `cd`/`pushd
    /proc/self/cwd`); its other spellings are under "Left open by 0027".
  - R17-2: a `<` inside text that `.`, `source` or `eval "$c"` runs later (`. /dev/stdin <<<'exec 3< ~/bin/tool'; echo
    x > /dev/fd/3`, `source <(echo 'exec 3< …')`, `read -r c <<<'exec 3< …'; eval "$c"`): the guard reads the `<`
    tokens of the command, not of text a shell runs from a word.
- **Left open by 0026's review round 18** (for 0027). Also on main.
  - The commands of a double-quoted substitution aren't read as commands: `"$(…)"` and `"`…`"` stay one word, so a
    redirect or a write inside one (`echo "$(echo x > ~/bin/tool)"`, `x="$(rm -rf .aiops)"`) isn't judged by the
    write checks (found while writing 0026 S43; an unquoted `$(…)` is read). S43 leaves that word's text unchanged, and S44's plain reading keeps every operator after it.
- **Left open by 0027** (for a later intent). 0027 judges four classes in the forms its tests pin, each as an extra reading
  (0027): the command `find` runs with `-exec`, `-execdir`, `-ok` or `-okdir` (`find out -maxdepth 0 -exec cp evil
  ~/bin/tool \;`), the command inside `<(…)` or `>(…)` (`cat <(cp evil ~/bin/tool)`), a leading `GIT_WORK_TREE=`,
  `GIT_INDEX_FILE=` or `GIT_DIR=` on a git command (`GIT_INDEX_FILE=$HOME/bin/tool git add in.txt`), and git paths
  under `git -C /proc/self/cwd` or after `cd /proc/self/cwd`. Still open:
  - `-execdir`'s own directory: its command is judged from the cwd of the `find`, not from each found file's. An
    `env NAME=` prefix under `-exec` isn't read (`find … -exec env GIT_INDEX_FILE=$HOME/bin/tool git add in.txt \;`;
    review round 1's build refused it by reading the name anywhere in the segment, which S6 narrowed to the prefix).
  - a process substitution after `>&` or `N>&` (`echo x >& >(cp evil ~/bin/tool)`), or glued to its operator
    (`>&>(`, `2>&>(`, `<&<(`, `>|>(`, `&>>>(`, `<<<<(`): one token to the tokenizer, or a redirect that takes the
    reading's `;` as its target. Only `>`, `>>`, `2>`, `&>`, `&>>`, `>|`, `<>` and `<` written apart are read.
  - `env -S '…'` (`--split-string`): its string isn't read as a command.
  - a process substitution inside a double-quoted `$(…)` (round 18's entry), and a `)` that bash keeps in a case arm
    inside one, which ends its reading early.
  - a relative `GIT_INDEX_FILE` when the command names another work tree (`GIT_WORK_TREE=src`, `git -C src/inner`,
    `--git-dir`/`--work-tree`): judged from the cwd and the session repo's top, where git resolves it from that
    tree's top.
  - `GIT_WORK_TREE=<dir>` with a cwd outside the work tree it names, where git reads paths from its top; and
    `GIT_WORK_TREE=` set other than as a prefix of the git command (R15-3).
  - other spellings of the shell's cwd: `/proc/$$/cwd`, `/proc/<pid>/cwd`, `/proc/thread-self/cwd`,
    `/dev/fd/../../proc/self/cwd`, `/proc/self/./cwd`, `/proc//self/cwd`, `//proc/self/cwd`,
    `/proc/self/root/proc/self/cwd`, and `/proc/self/cwd` after a variable or inside quotes.
  - git directories set other than in the command's prefix (wrappers such as `env` are read since 0027 S6):
    `export GIT_INDEX_FILE=…` before `git add`, and the option forms `git --git-dir=$HOME/bin init`, `--work-tree=`.
  - `xargs` feeding a writer the paths it reads from input (`xargs git rm`, `xargs rm -rf`, round 4's entry), left so
    that everyday `xargs rm` isn't refused.
- **Left open by 0028** (for a later intent), in the tests of the guards package, none in what a guard decides:
  - `patch_guards` (`tests/test_guards.py`) finds the modules that read a name by re-reading the package on every
    call, about 0.2 s each.
  - `test_patch_targets` checks a fixed list of the 12 names the tests patch, so a new patch target isn't
    cross-checked; and a function's call to itself isn't counted as a lookup of its own name, so a patch of a
    recursive function that no other function of its module calls would miss that call.
- **Left open by 0029** (for a later intent), the agent approving a pull request under a role member's login,
  which G-GATE-08 reads as text (review round 1 closed the dynamic command word, the GraphQL query from a file, the
  alias and the percent-encoded path; review round 2 the `-R` option before `review`, the `/graphql` path and URL,
  glob and brace command words and a GraphQL query built by a substitution):
  - HTTP clients and interpreters with the token: `curl -H "Authorization: …" …/reviews`, `python -c`, a script
    the agent wrote; `gh` run by another program (`make`, a `gh` extension, `xargs gh`), a copy of `gh` under
    another name, a shell function or `hash -p` naming it (`g() { gh "$@"; }; g pr review …`), or `gh${IFS}pr…`.
  - A `gh api` REST path or argument the guard can't read: a variable in it (`gh api $P -f event=APPROVE`), or
    the text a substitution produces (`A=--approve; gh pr review 1 $A`).
  - What bounds it: GitHub refuses a review by the pull request's author, and CI reads only logins in the base
    branch's roles. Keep a token that can review out of the agent's session.
- **Left open by 0030** (for a later intent), on GitLab:
  - `glab` forms static reading misses, as for `gh`: a shell function or `hash -p` naming it, `glab${IFS}…`, a
    variable or substitution in a REST path (`glab api $P -X POST`), `glab` run by another program; `curl` and
    interpreters with an `api` token.
  - The head an approval saw is derived from the versions' `created_at`: a version GitLab creates without a push (a
    target-branch rebase) is read as the versions say; two versions with the same time, or unordered times, fail
    the audit.
  - `CI_API_V4_URL`, `CI_PROJECT_ID` and the other CI variables come from the environment, which `.gitlab-ci.yml`
    and pipeline variables can set: the engine can't tell GitLab's values from a merge request's. Restricting
    pipeline variables and a policy job that sets them are the controls (review round 1, R1-3).
  - Service accounts (`service_account_*`) and other non-human users aren't recognised as bots; they count only if
    a human names them in `team.roles` on the target branch.
  - GitLab usernames are compared case-insensitively, as GitHub logins are; the role list names usernames, so a user
    who renames themselves to a role member's freed name would count, as on GitHub.
  - The audit job lives in the merge request's own pipeline; without a pipeline execution policy (Premium/Ultimate)
    a change can drop it, and only "Pipelines must succeed" and review notice.
- **Left open by 0036** (for a later intent):
  - The directories a projection creates are recorded on the target written first. Two harnesses that each own a
    different file in one new directory leave it behind when they unbind (0036 S1 closed the case of one shared file;
    not reachable in 0036, which projects nothing new).
  - The canonical sources still name the engine's own mechanics in words a harness may not share: the Stop hook,
    "Plan mode", permission prompts, and `claude plugin eval` (a maintainer tool, in `learn`). None is in the forbidden
    list; 0037 deferred them (next entry).
  - Closed by 0037 S1, the round-3 review's three LOWs: a symlinked stray under `skills/` or `agents/` is reported,
    wide command patterns (all wildcards, `env`, `xargs`, an interpreter without a script path) are refused for
    every scope but `implementer`, and `: ` is refused in a command pattern.
- **Left open by 0037** (for 0038–0040):
  - The prose terms above stay in the `.agents/skills/sdlc-<id>/` projections: "the Stop hook", "Plan mode",
    permission prompts, `claude plugin eval`, and the profile typed "as their whole prompt" (`init`, `onboard`), a
    Claude Code mechanic.
  - The agent's `bind` refusal lists every refused path, about 40 lines for `claude`.
  - Closed by 0038: `gemini` co-owns the `.agents/skills/` projections (Gemini CLI reads `.agents/skills/` first).
  - A projected file a release no longer wants (a removed skill) stays on disk and recorded, reported `current`;
    `unbind` removes it. Since review round 1, `upgrade` and `repair` add the ones a bound harness lacks.
  - `agents.json` has no invocation control, so the user-only skills (`deploy`, `release`, …) may be started by the
    codex, gemini or opencode agent itself, with no hook to guard them there.
- **Left open by 0038** (for a later intent):
  - Options of an allowed command that run a program aren't read by the contract check (0038 R-6): `git --ext-diff`
    or a `-c` alias under `git diff*`, a recipe under `make check*`. The contracts are reviewed under CODEOWNERS.
  - Gemini CLI sub-agents (`.gemini/agents/*.md`) aren't projected: a read-only contract needs `policy.toml` rules
    (`subagent = "<name>"`) to stay read-only there, and 0038 writes none.
  - The Claude-specific prose terms in the shared `.agents/` skills ("the Stop hook", "Plan mode", permission
    prompts, `claude plugin eval`, "as their whole prompt") stay, for 0039–0040.
  - The contract check is a deny list (0038 review round 1, R1-1, also on main): for a non-implementer scope it still
    accepts runners and interpreters it doesn't list, such as `npx *`, `uv run *`, `nodejs *`, `pypy3 *`, `ssh *`,
    `fd -x *` and `gfind *`. Next: an allow-list of command words for non-implementers, or at least those names.
  - `validate_entry` accepts a hand-written `file` or `symlink` entry with empty owner records, or a control
    character in its path (0038 review round 1, R1-2, from 0035), so such an entry in `install-state.json` still
    names a harness for `upgrade` and `repair` to project for (a forged `symlink` entry for `claude` made
    `repair --yes` write 69 files). The agent can't write that file (protected, CODEOWNERS). Next: require `sha256`
    and `version` on file and symlink owners and refuse control characters, or read harness names only from
    guidance-region entries.
- **Left open by 0039** (for a later intent), in the Codex adapter and its hooks:
  - Shell `apply_patch` forms are refused rather than read (`G-FAIL-05`; round 1, R1-1, R1-2; round 2, R2-3, R2-4):
    any command with a word that, quotes and backslashes removed, can run `apply_patch` or `applypatch` (the word's
    last path component is the name, in any case, also as a short option's value, `-Oapply_patch`), unless it is
    `apply_patch` alone with a quoted heredoc, an unquoted heredoc or double-quoted argument holding no `$`,
    backquote or backslash, or one single-quoted argument. Searches pass: each command of the line a `grep`, `rg`,
    `git grep`, `git log`, `echo` or `printf`, joined by `;`, `&&` or `||`, with no pipe, redirect, substitution or
    brace and no option that runs a program (`--pre`, `--hostname-bin`, `-O`, `--open-files-in-pager`,
    `--ext-diff`, `--textconv`). A path that only contains the name (`cat docs/apply_patch.md`,
    `pytest tests/test_apply_patch.py`) passes. A heredoc body that names it (`cat <<EOF` writing a note about
    apply_patch) is still refused. The command is read both joined and as written (a line continuation joins
    `apply_\⏎patch`, round 3, R3-1; an escaped backslash, `echo a\\⏎`, or one ending a comment, `#x\⏎`, joins
    nothing, round 4, R4-1), and a long option counts by any prefix of two letters or more (`--open=`, git grep's
    own abbreviations; R3-3). Not seen: a line that holds both, where only the real continuation joins
    (`echo a\\⏎apply_\⏎patch`, `#x\⏎apply_\⏎patch`; round 5, R5-1), a name assembled at run time (`a=apply; ${a}_patch`,
    `$(printf 'appl%s' y_patch)`), ANSI-C quoting (`$'\x61pply_patch'`), and a glob that matches the name
    (`/usr/bin/appl?_patch`), as for `sdlc` (the threat model's dynamic-word class).
  - `core.worktree` (round 1, R1-4; round 2, R2-2; round 3, R3-1, R3-2). Two checks. The adapter refuses a shell
    command whose text, read both joined and as written and quotes and backslashes removed, names it (a read,
    `git config [--get] core.worktree`, passes), or whose git config key the shell builds around `core.` or
    `worktree` (`git config core.$x`, `core.$'\x77'orktree`, `core.worktre{e,}`, `"core.$(echo worktree)"`,
    `GIT_CONFIG_KEY_0=core.$k`). That text check can't see every route: a key assembled from words that hold
    neither (`k=core.work; git config ${k}tree`), a re-initialised repository that sets it without naming it
    (`git init --separate-git-dir=<d>` then a write to `<d>/config`; `extensions.worktreeConfig` with
    `git init --template=<t>` bringing a `config.worktree`), an interpreter. So the PreToolUse and UserPromptSubmit
    hook commands in `.codex/hooks.json` run `git config --get core.worktree` first and block (exit 2,
    `G-FAIL-05`) while it returns a value, however it was set, before they run any launcher; Stop doesn't (exit 2
    there makes Codex continue a turn the agent can't fix), so a moved top level can run the agent's script at a
    stop. Not seen: what Codex itself does with a moved top level, should it look for `.codex/` there, it would
    load that directory's hooks, which carry no such check.
  - A repository inside the session repository (round 4, R4-2; round 5, R5-2): hooks Codex runs from a subdirectory find
    their launcher at that subdirectory's top level, so a repository made there (`git init src`, then a launcher written
    at `src/.codex/sdlc-hook.sh`, which `protected-paths` doesn't name) would run the agent's launcher, every guard off.
    The adapter refuses `git init`, `git init-db` and `git clone` (a clone's default directory included) when `git`
    stands first in its command, after assignments, options and the wrappers it knows (`env`, `nice`, `nohup`, `time`,
    `command`, `exec`, `builtin`, `sudo`, `timeout`, `stdbuf`, `ionice`, `chrt`, `setsid`, `xargs`, `sh`, `bash`, `zsh`,
    `dash`, `eval`), and its directory, the last argument after the options it knows, is inside the session repository
    but not its root. It refuses one whose directory it can't place: after `cd`, `pushd` or `popd`; with `-C`,
    `--git-dir=` or `--work-tree=` (the `=` forms); or with a `$`, `*`, `?`, `[` or `{` in the target word, and reads
    `git` under `xargs` with its options (`xargs -n 1 git init src`, `xargs -I{} git init {}` are refused; 0041 R-4,
    which also dropped the backquote from this list: the command is split at backquotes before any target word is read).
    Not seen (round 5, R5-2): `git` after a shell keyword (`if git init src`, `{ git init src; }`, `! git …`, `do git
    …`), a wrapper not in that list or with options of its own (`exec -a x git …`, `timeout -s KILL 5 git …`, `doas git
    …`), a git word another program runs (`find -exec`), a directory `xargs` appends from its input (`echo src | xargs
    -n 1 git init`), a directory set by the environment (`GIT_DIR=src/.git git init`, `export GIT_DIR=…`,
    `GIT_WORK_TREE=`), the space-separated options (`git --git-dir src/.git init`, `--work-tree src`), a target produced
    by a substitution (`` git init `echo src` ``, `git init $(echo src)`: the substitution is cut off as a command of
    its own, leaving no target word), a value option it doesn't know, a repository written file by file
    (`src/.git/HEAD`, `objects/`, `refs/` through apply_patch or the shell), copied (`cp -r`, `tar -x`) or made by
    another program, a `git` word a shell runs later (`bash -c "$c"`), and Codex's own choice of the hooks' directory,
    which the fixtures can't show. No hook check reads the parent directory, so a session started inside a submodule
    keeps working.
  - Found in round 5, outside 0039 (decided the same way on main): `git init --separate-git-dir=src/g .` at the
    root moves the git directory to `src/g`, out from under the `.git/` write guard (G-TOOL-03), which reads `.git/`
    only.
  - Found in round 3, outside 0039 (also on main, Claude Code included): `git init --template=<t>` copies the
    template's `hooks/` into `.git/hooks/`, which the `.git/` write guard (G-TOOL-03) reads as no write; the next
    git command the human runs runs them.
  - Round 1's residuals (R1-6, R1-8, R1-10): `write_stdin` to a shell started by `exec_command` (Codex doesn't re-run
    PreToolUse for it); `sdlc approve` run by a script the agent writes, which no `CLAUDECODE` equivalent backs up
    under Codex; Codex's own read tools outside the matcher. Each is in the threat model; CI's audit and, under
    `team`, the review are the controls.
  - What the fixtures can't prove: the payload fields and tool names are read from Codex's documentation
    (2026-12-19), several shapes accepted and any other refused; that Codex passes the launcher's environment
    (`ZOUJ_SDLC_LIB`) to hooks; that exit 2 blocks a PreToolUse call and continues a Stop; and how Codex treats a
    hook that times out. No live Codex CLI runs in CI.
  - The three hook items are one recorded projection with one hash: an edit to any of them keeps all three on
    `upgrade`, `repair` and `unbind`.
  - An engine older than 0039 refuses `unbind codex` (it can't read a `json-items` entry): unbind before
    downgrading.
  - The hunk matcher follows Codex's documented seek order; where Codex would apply a hunk the adapter can't, the call
    is refused, never let through.
- **Left open by 0040** (for a later intent), in the OpenCode adapter and plugin:
  - `edit` calls whose `oldString` OpenCode would match loosely (trailing spaces, typographic quotes; v2.6.6's
    `edit.ts:43-97`) are refused rather than judged; the agent retries with the file's exact text.
  - `cd` (under OpenCode's machines flag), moving, creating or prompting sessions, creating or removing worktrees,
    copying to other machines, automations, artifacts built from local files and image or video generation are
    refused: they change a directory the adapter can't follow or run work outside `execute.before`. An automation the
    human created can still be resumed (`automation_resume`), and runs the human's own commands.
  - `~/.config/opencode/`, and `opencode.json`, `opencode.jsonc` and whole `.opencode` folders in any directory above
    the repo, are refused (`defaults/toolchain-paths`; review rounds 2 and 3, R2-2, R3-2); OpenCode's config under
    another `$XDG_CONFIG_HOME`, its global `~/.agents/` and `~/.claude/` sources and a system config directory aren't
    listed. The list is stricter than OpenCode needs: it judges shell writes in every session, Claude Code's included,
    so a shell write to an `opencode.json` or into a `.opencode/` folder anywhere outside an initialized repo is
    refused, and in a repo without `.aiops/` so is one to the repo's own `opencode.json` files at any depth or into its
    own `.opencode/` (an Edit or Write there passes).
  - A symlink made by an earlier command reaches a protected `.opencode/` path under another name (`ln -s .opencode q`,
    then a write or patch of `q/plugins/x.ts`), as a `c -> .claude` link reaches `c/settings.json` in Claude Code on
    main: a later call judges the link's name, not its target (review round 2, R2-4).
  - The browser's `files_get`, `screenshot`, `trace_stop`, `cpu_stop` and `heap_snapshot` save files where OpenCode
    chooses, not where the model asks; `evaluate` runs script in the web page, not on this machine. They are allowed.
  - Paths are placed as OpenCode places them (review rounds 3 and 4, R3-1, R4-1): `~` and `~/…` (any slashes after the
    `~`) are in the home directory, any other `~name/…` is a relative name, and `..` is folded before links are
    followed, as node's `path.resolve` does. Where the guards could read a path otherwise (after a `~` expansion, a
    component starting with `~`, which they would expand themselves even after `./`, or a `..` after a link), the
    adapter gives them OpenCode's absolute path; any other path goes as written, so their messages quote it.
  - A link to a directory followed by `..` in a write's path (`homebin/../src/app.py`, where `homebin` links to
    `~/bin`): Claude Code writes where the text folds to (`src/app.py`), while its guards judge where the file system
    lands (`~/src/app.py`), so on main that write passes the lock (review round 3, R3-6). The OpenCode adapter closes it
    for OpenCode's tools by giving the guards the folded path (R4-1); Claude Code and Codex keep it.
  - A shell `workdir` outside an initialized repo is refused (review round 4, R4-2): the gate guard finds the repo from
    the command's directory, so a command run from outside would be judged with the gates off. The Codex adapter, and
    Claude Code when its session starts outside the repo, have the same behavior on main; a `cd` inside the command is
    followed by the guards in all three.
  - A nested repo as the shell `workdir` (review round 5, R5-1; closed for OpenCode by 0041): the gate guard takes the
    repo root from the call's directory (`guards/bash.py`, `project_root(cwd)`), so a command run inside a git
    repository nested in the session repo (`src/inner` with its own `.git`) is judged from that repo, without `.aiops/`,
    with the gates off. OpenCode refuses such a `workdir` (`G-FAIL-05`), and refuses with `G-FAIL-03` one that doesn't
    exist, one inside a git directory, and one whose repository git can't read (a failure, a timeout or a broken
    `.git`). Claude Code keeps the gap, as on main: its Bash tool keeps the current directory between calls, so one
    allowed `cd src/inner` (a `cd` is no write) turns the gates off for every later call (Bash, and Edit/Write, whose
    gate reads the same cwd) of the session, not only for a session started there. Codex keeps it for a command it runs
    from there. A `cd` inside a command is followed by the guards in all three, but only for the rest of that command.
  - The browser's file paths are judged in every spelling the plugin reads (a `path`, a `file:` or `workspace:`
    address, percent-decoded, a line suffix dropped); a `workspace:` address with no path is refused. The plugin itself
    shows only files inside the workspace, and no hidden or secret file loads in a page.
  - `webfetch` and `websearch` are allowed unguarded, as Claude Code's WebFetch is; commands the human runs in their
    own shell reach no hook.
  - A plugin the human installs that loads before ours (`.opencode/plugin/` sorts first, user-level plugins), a
    plugin OpenCode fails to load (skipped, logged), and OpenCode releases after v2.6.6 that change the plugin API:
    the engine can't check them, so `bind`, `upgrade` and `repair` say to read OpenCode's log.
  - The adapter is tested with fixtures read from OpenCode's source at v2.6.6 and a fake plugin context under node;
    no live OpenCode CLI runs in CI.
- **Left open by 0048**, in the audit log:
  - It is a diagnostic record. The guards refuse the agent's edits and shell writes to `.aiops/logs/`, as to
    `.aiops/state/`, but an interpreter can still write there. A log moved elsewhere in the repo has no such protection,
    unless the human adds it (`<path>*`) to `.aiops/config/protected-paths`; outside the repo, that list doesn't stop
    shell writes.
  - A file whose *name* is a secret or personal data is logged as `target`. `~` replaces the home folder, but an account
    name can still be part of a path (`~/.claude/projects/-home-<name>-…`, `/mnt/c/Users/<name>/…`).
  - A repo can track its log, point `audit_log` at a tracked `.jsonl` file or undo the ignore rule, so that a commit
    shares the paths in it. `sdlc doctor` warns; the hooks run no git to check.
  - A repo's `.claude/settings.json` may be able to set `SDLC_AUDIT_LOG` for Claude Code (its `env` block; not tested),
    and with it a path outside the repo. Such a file can define hooks of its own, so it is trusted already.
  - Under Codex and OpenCode the writes count towards the 25 s for a call, so a patch of very many files near that limit
    can be refused (`G-FAIL-03`) where it would just have passed.
  - `G-FAIL-04` blocks aren't logged: the engine never started.
  - A log on a network disk that hangs would hold a guard until the harness's hook timeout, as the guards' own reads
    there would.
- **Left open by 0035** (for a later intent), in the projection engine, none of them a write the ledger checks allow:
  - `sdlc bind` builds install-state from the scaffold (as `repair` and `upgrade` do) when `.aiops/` exists without
    it, and says nothing about it; the new file shows in the diff, with an `"adopted": true` marker that stays.
  - `unbind` of a `file` or `symlink` another harness also owns reports it as removed though it stays on disk for
    that owner (only the ledger's owner is dropped).
  - A check-then-write gap: the ledger checks and `_confined` run before the write or delete, so a symlink swapped
    onto the path between the two is followed. Writes don't use `cli.write_file`'s no-follow walk; the same
    residual as the local guards' (anything running as you can race them).
  - A `projections` value that isn't an object is read as an empty ledger (schema 1's migration): the engine then
    forgets what it recorded, which only narrows what it may change (unrecorded content is refused), and the next
    write saves `{}`.
- **Left open by 0052** (F2a, ADR 0010 Contract 1's protection half; for F2b or a later intent). 0052 closed two 0051
  follow-ups: G-GATE-07's refusal of ordinary shell edits under `lib/sdlc_engine/`, and `machine.globs` reading a
  missing shipped list as empty. What it leaves:
  - An in-repo virtualenv or interpreter (`.venv/` inside the project) is project code, as before: the agent can
    change its files, so a human who approves with an engine installed there (`.venv/bin/sdlc approve`) runs what the
    agent changed. 0053 refuses it at `bind` and blocks the hooks' calls (`G-FAIL-07`); the terminal's own `sdlc`
    still runs, and see "Left open by 0053" for an interpreter made to lie.
  - The engines record is a toolchain path, so the agent's Edit/Write and parsed shell writes are refused, but an
    interpreter write (`python -c`, a script it wrote) can empty or rewrite it. An emptied record removes only the
    cross-harness protection; each call still protects its own engine and interpreter. The record's parent
    directories aren't checked for links, as for 0051's checkout marker (flag 4).
  - `$XDG_CONFIG_HOME` is ignored: the record is always `~/.config/zouj-ai-sdlc/engines` (ADR 0011, flag 5).
  - A prefix that is `/`, the home directory or above it (a `--prefix=$HOME` build) is narrowed to its `sysconfig`
    paths (`stdlib`, `platstdlib`, `purelib`, `platlib`, `scripts`, `include`), and an executable there to the file
    itself, so the rest of that prefix isn't protected as the interpreter's (flag 2).
  - G-GATE-07's narrowing (`_copy_in_project`) reads each path lexically, from the cwd, as written: a link inside the
    project that leads out isn't followed by it (G-TOOL-02 and the lock still judge the resolved target). An
    in-project copy of `bin/sdlc` under another name, run as `bin/x approve`, isn't matched by `ENGINE_RES[0]`; the
    CLI refuses it on the markers under Claude Code and OpenCode, and under Codex it is the "No approval marker"
    route a Write-created script already has (flag 7).
  - An interpreter given a heredoc (`python3 - <<'EOF'` whose program runs `cp lib/sdlc_engine/… /tmp/…`) is lifted
    by the narrowing, where `main` refused it: the body is dropped before the narrowing reads the command, and AC-4
    lifts a heredoc script that edits the project's engine files, which the narrowing can't tell apart from one
    that copies them out (review round 1, F-4). Interpreter code given by `-c`, `-e` or a here-string that holds
    whitespace or an operator stays refused (F-3); an interpreter write was never parsed (`python -c` with
    `shutil.copy` passes on `main` too).
  - The narrowing places a copy's operands and target directory only: an option that writes elsewhere
    (`rsync --log-file=`, `--backup-dir=`, `--temp-dir=`) isn't read, the writers-with-an-output-option class of
    round 13's R13-9 (review round 1, F-5). A copy out in two steps, each inside the project as written
    (`cp -r lib/sdlc_engine lib/x && cp -r lib/x /tmp/y`), is lifted: the second copy names no engine word.
  - `ENGINE_RES[9]` keeps its false positives: an `import sdlc_engine` in a heredoc, a `grep` pattern or a commit
    message is refused, because `approvals.approve()` doesn't read the agent markers (flag 8).
  - `ENGINE_RES[3]` (the dynamic-subcommand pattern) reads `--version;` as an option word and crosses the `;`, so
    `bin/sdlc --version; X=$Y` is refused on the `$` of the next segment; the bare `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc
    --version` passes. Both are kept as they were (S1, stress-test decision 2).
  - The session root (the project-code test) is the project the harness names, not the cwd after a `cd`: Claude
    Code's gate guard reads `CLAUDE_PROJECT_DIR`, and under Codex and OpenCode the adapter hands its own project
    root (the payload's `cwd`'s repository) to the in-process gate guard through `_SESSION_ROOT` for the length of
    the call (flag 1, review round 1 F-1). With neither set, it is the git top level of the cwd.
  - Closed by 0053: the test suite's `RepoCase` kept the real `HOME`; every test class has a home of its own now.
  - Closed by 0053: the launchers' `python3`-on-`PATH` fallback and `$ZOUJ_SDLC_LIB` lookup, and the record without a
    writer or a repair. A record with a newer header still blocks an older engine until the human edits it or runs
    `sdlc repair` (ADR 0011). "Left open by 0039" is unchanged.
- **Left open by 0053** (F2b, ADR 0010 Contract 1's launcher half; for a later intent). Its numbered flags are in
  `.aiops/0053-launcher-engine-resolution/spec.md`:
  - Codex sets no agent marker, and its `exec_command` can run with a terminal the agent answers through
    `write_stdin`, so the typed `record` is a deterrent there; the control is `.codex/hooks.json`, which changes with
    every re-point and is skipped until reviewed. While it is skipped, no guard runs (flags 1, 2). OpenCode reviews
    nothing: there the control is that its shell tool sets `OPENCODE=1`, which a script can unset. `bind`'s note and
    `sdlc doctor` name the engine and the Python that runs it.
  - An interpreter counts as the engine's own when its path and its environment (`sys.prefix`) are in the engine's
    toolchain directory or, for a recorded engine, in the environment it is installed in
    (`<prefix>/lib/python*/site-packages`). Code the agent put into that environment by an interpreter write isn't seen
    (the class of `python -c`). A recorded engine run by another Python, such as a `pip install --target` directory, asks for `record` at each `bind` and at each `repair` that writes its files,
    so `--yes` alone doesn't do there.
  - The record names an engine, not its Python. A session judged by another engine protects the recorded engine, the
    virtualenv or conda environment it is installed in, and uv's, pyenv's, pipx's and Homebrew's directories, but not a
    Python elsewhere: the one a virtualenv was made from (`~/anaconda3`, say), or another one you confirmed with
    `record`. An Edit there changes what the Codex or OpenCode launcher runs, with no `/hooks` review. The engine's own
    sessions protect it. Recording the Python needs a new record format (ADR 0011).
  - Closed by 0059: an upgrade in the same directory (`uv tool upgrade`) wasn't noticed. Another minor version now blocks
    with `G-VER-01` until `sdlc repair`, and a patch difference warns.
  - Not tested: a Mac with Python from python.org. Its `/Library/Frameworks/Python.framework` is normally writable by
    the `admin` group, which `bind` accepts for Homebrew only, so it probably refuses an engine run by that Python.
  - A package manager writes the agent's code under a path that needs no question, perhaps with the same version, so
    nothing asks: `uv tool install --force <local path>`, `pipx install`, `brew install` of a local formula. So do
    `python -m venv` and `pip install --target` with a path in uv's, pipx's, pyenv's or Homebrew's folders, which the
    guard doesn't read as writes; `cp`, `git clone`, `git worktree add` and `git submodule add` there are refused
    (`G-TOOL-04`). The class of `python -c` (flags 1, 3).
  - Standard pyenv and Homebrew folders are excepted from two of `bind`'s location checks (the human's decision, review
    round 1). In `~/.pyenv/versions/`, `/opt/homebrew`, `/usr/local/Cellar`, `/home/linuxbrew/.linuxbrew` and
    `~/.linuxbrew`, the tool's own `.git` at its top doesn't make a project; and in a Homebrew prefix on a Mac, a
    directory the `admin` group can write is accepted. **The trade-off: every other admin account of that Mac can
    change such an engine, and with it what the guards decide, without a question or a notice.** On a Mac shared with
    admins you don't trust, use uv or pipx. World-writable directories, another account's prefix, any other group and
    any other `.git` are refused there as elsewhere. In a session whose project is `~/.pyenv` or a Homebrew prefix
    itself, the engine there is project code: its own guard calls block (`G-FAIL-07`), but a session run by another
    engine can edit it. The same goes for a session whose project holds the installed Claude Code plugin, such as
    `~/.claude` or a dotfiles repository it links into: every guarded call there blocks, where 0.7.4 worked, because the
    agent could edit the engine that judges it. Start the session in another directory. Also refused: a Homebrew
    another account installed, and on an Intel Mac a
    Python run from `/usr/local/opt` or `/usr/local/lib`.
  - `G-FAIL-07` is decided by the engine, after its interpreter has started. An in-project virtualenv's Python that a hook
    starts from `PATH` (no `/usr/bin/python3`) runs that virtualenv's `.pth` files first, under `-I` too, so one the agent
    planted by a script can answer for the engine. As on 0.7.4; a launcher bound by 0.8 names an interpreter `bind`
    accepted. The `PATH` fallback goes at 1.0.
  - The engines record and the home directory's exemptions count only when `$HOME` is the account's own home. With
    another `$HOME` (some containers), `bind` asks for `record` each time, and the record it writes is that home's,
    which the guards of a session with the usual `$HOME` don't read.
  - Git doesn't keep the hook files, so a command that removes untracked or ignored files takes them, and the next Codex
    or OpenCode session there runs no guard. The guard refuses the agent's `git stash` and `git clean` when git's own
    listing says they would take one, a `git restore`, `checkout`, forced `switch` or `reset --hard` that would put back
    a copy 0.7.4 committed, `git sparse-checkout`, and a switch, reset, merge, rebase or cherry-pick to a `main` that no longer tracks
    one or still tracks 0.7.4's copy (`G-FILE-05`); and a `git add` or `git commit` that would put one in git
    (`G-FILE-03`), also one that 0.7.4 committed and `sdlc repair` rewrote. It reads the command's parsed form: the same
    through a user's git alias, a script or an interpreter isn't seen, nor a file staged earlier in the same command, nor
    your own commands. **An agent's `git pull` on `main` isn't inspected**: one that brings in a teammate's `git rm
    --cached` commit deletes the files, as your own pull does. `sdlc doctor` and `sdlc status` then report them missing,
    and `sdlc repair` writes them again. A `git clean` that excludes the files (`-e .codex`) is refused too: the guard
    doesn't read its excludes.
  - The ignore lines are in `.gitignore`, so a branch from before the bind lacks them: your own `git add -A` there
    stages these files, with your account's name in their paths. `sdlc bind <harness>` on that branch adds the lines.
    A new git worktree starts without the files, as a clone does: run `sdlc repair` in it before a Codex or OpenCode
    session.
  - `toolchain-paths` lists Homebrew's prefixes, so a script of the agent's that writes there is refused in every repo;
    `brew` itself isn't (flag 3).
  - The machine-local files: a fresh clone, or a teammate's tree after the commit that takes them out of git, runs no
    Codex or OpenCode guard until its human runs `sdlc repair`. `sdlc doctor`, `sdlc status` and the committed guidance
    say so; CI's audit doesn't depend on them. Your own hooks in `.codex/hooks.json` become local too (flag 4).
  - The agent's own `make dev` in this repository: the Makefile sets `ZOUJ_SDLC_DEV`, which the guards don't read, so a
    session the agent starts there runs on the `lib/` it can edit (flag 5).
  - The command printed for the human names the engine the agent ran, perhaps a copy under `~`: the message and the
    prompt show its path and version, and a human who typed `record` unread has recorded it (flag 6).
  - The fallback's warning is marked by an empty directory in `/tmp`. The agent can make it first and silence one
    session's warning, never a decision; `sdlc doctor` reports the fallback anyway. An OpenCode plugin written before
    0.8 drops what an allowed call prints, so only a block or the idle check gives the warning there. `session-start`,
    `post-edit-format` and `stop-verify` don't warn (flag 7).
  - At most ten backups of an unreadable record (`engines.bak`, then `.bak.1` to `.bak.9`), after which `sdlc repair`
    refuses and names them (flag 8). A writer outside the lock, such as an editor, can lose a concurrent change
    (flag 9).
  - G-ENV-06 reads text, so an assignment of either name in a commit message or a heredoc is refused, as for G-ENV-02;
    reading or searching for the names passes (flag 12). Not seen: a computed name given to `printf -v`, `read` or `${!n:=…}`, or to `env` (`env "$n=/x" …`,
    `env ZOUJ_SDLC_${x}=…`), and a declaration word the scan doesn't place at a command's start. An `export {` or
    `export *` line in a heredoc, a search or a message is text, unless a shell reads that heredoc (`bash <<E`, `| sh`)
    or an unquoted heredoc stands before it in the command.
  - A launcher written before 0.8 that no ledger records is refused as "not recorded", as before. 0059 ships the
    hashes of the released launchers for its version check only, not for `repair` (flag 10).
  - A removed engine, two hook files that name different engines, or an engine in the project block every guard call of
    the repo until the human runs `sdlc repair`; there is deliberately no fallback (flag 11).
  - An older engine can't read the machine-local ledger: run the newer engine's `sdlc unbind <harness>` before
    downgrading (ADR 0012).
  - The checks of `bind` (the temporary directories, the ancestors' permissions, the account's home) are tested mostly
    with in-process patches, each with one unpatched test. Real uv, pipx and Homebrew installs and live Codex and
    OpenCode sessions are run by hand only.
- **Left open by 0054** (the agent's `sdlc unbind codex` and `sdlc unbind opencode`, refused by G-GATE-07; for a later
  intent):
  - A script the agent writes, an interpreter that doesn't spell the command out
    (`s.run(['sdlc', 'unbind', 'codex'])`), and text sent to a running shell with `write_stdin` still run it. Under
    Claude Code and OpenCode, `unbind` itself refuses while the agent's marker is set, in a repo with `.aiops/`; under
    Codex nothing does. Later sessions there then run no guard; CI's approval audit doesn't depend on them.
  - A session no hook watches: Codex and OpenCode run the guards only in a repo that `bind` wrote their hooks into, so
    one started elsewhere can `cd` into a bound repo and unbind it: under Codex nothing stops it, under OpenCode only
    `unbind`'s own marker check does. The engine binds no hooks for Gemini CLI.
  - Forms the text check doesn't read:
    - a subcommand behind a glob or a brace: `sdlc ?nbind codex`, `sdlc {unbind,} codex`;
    - a command word and a subcommand that are both unreadable: `$s $x codex`, `$s ${x:-unbind} codex`, or both in
      `$'…'` quotes (`$'sdlc' $'unbind' codex`, escapes included; only one of them so quoted is refused);
    - a harness name that comes from elsewhere: `parallel sdlc unbind ::: codex`, `echo codex | xargs $s unbind`,
      `c='sdlc unbind'; $c codex`, `$(echo sdlc unbind) codex`, `printf 'sdlc unbind %s\n' codex | sh`, and
      `$s unbind $h` when nothing in the command names `sdlc`, `codex` or `opencode`;
    - a redirect after an unreadable command word (`$s 2>/dev/null unbind codex`), or one whose target holds a space or
      an operator (`sdlc unbind >"a b" codex`, `sdlc unbind 2>'a;b' codex`, `sdlc unbind < <(echo x) codex`);
    - the command in one word (`{sdlc,unbind,codex}`, `sdlc${IFS}unbind${IFS}codex`), a space inside `${…}`
      (`${s:-sdlc } unbind codex`), a backquote right after an unreadable command's `unbind`, and an
      escaped backslash at a line's end before a word split by a continuation;
    - `sdlc` under another name: `hash -p <path> x; x unbind codex`, a link or a copy, or `SDLC` on a disk that ignores
      case;
    - a substitution with another one and more text inside it: `$(f "$(g)" y) unbind codex`.
  - An option with a value of its own, `sdlc -C /x unbind codex`, passes too, but does nothing: `sdlc` takes no option
    before its command.
  - Text that only mentions the command is refused, in every repo: a search, a commit message or a heredoc with the full
    command, `sdlc unbind` before a word the guard can't read, and `unbind codex` right after one
    (`[0054] unbind codex`). `sdlc why G-GATE-07` lists them, with how to reword.
  - `unbind claude` and `unbind gemini` pass, as those bindings hold no hooks today. F5, which binds Claude Code's
    hooks, must add `claude` to the refusal (`GUARDED_HARNESSES`).
  - Closed by 0055: the command that the refusal, `bind`, `repair` and `upgrade` print for the human named
    `<engine>/bin/sdlc` whenever that file existed beside the engine's directory. For an engine put by hand in a directory
    of its own (`pip install --target ~/x/lib`), the agent could have written that file. The command now names only the
    engine's Python and directory. The agent passes the message on, so read the command before you run it.
  - If the exact command can't be built, the message prints plain `sdlc unbind codex`, which runs whatever `sdlc` is on
    your `PATH`. A 0.7.4 one removes the guidance and leaves the hook files.
  - An engine without this change (0.7.4 and before) doesn't refuse: upgrade the engine, then run `sdlc repair` in each
    bound repo.
  - No live Codex or OpenCode session was run. The tests call each harness's real hook files and check the refusal and
    its exit status; that Codex and OpenCode then drop the call is their documented behavior.
- **Left open by 0055** (the hidden forms of `sdlc approve`, `close`, `unlock`, `hook` and `legacy-approvals`, refused by
  G-GATE-07; for a later intent):
  - A script the agent writes, an interpreter that doesn't spell the command out
    (`s.run(['sdlc', 'approve', '0001', 'plan'])`), and text sent to a running shell with `write_stdin` still run them.
    Under Claude Code and OpenCode, `approve`, `close` and `unlock` themselves refuse while the agent's marker is set
    (`hook` doesn't, as real hooks run it); under Codex nothing does, so under `solo` the agent can open its own gate.
    Under `team`, the review is the control.
  - Closed by 0056: the deprecated aliases of the `hook` command weren't refused (found in review round 1). `cli.main` took
    each hook event as a command of its own, so `sdlc` with `prompt` alone did what `sdlc hook prompt` does. The prompt event
    checks no marker: a made-up approval phrase piped into it opened a gate under `solo`, whatever the harness.
  - Forms the text check doesn't read:
    - Closed by 0056: a variable or a substitution as the subcommand, once `sdlc` is hidden: `sdlc 2>/dev/null $x 0001 plan`,
      and the same in backquotes, a here-string or a variable, or when a line continuation splits `sdlc` itself;
    - a subcommand behind a glob or a brace (`sdlc ?pprove 0001 plan`, `sdlc {approve,} 0001 plan`), or `sdlc ~` once
      `HOME` holds the subcommand;
    - a command word the guard can't read, with a subcommand that is split or can't be read either: `$s appr\⏎ove 0001 plan`,
      `$s $x 0001 plan` (refused if `approve` stands elsewhere in the command), `$'sdlc' $'approve' 0001 plan`. After such a word only the older rule applies, by the human's
      decision: `approve`, `close` and `hook` are everyday words, as in the commit message `[0055] close the gap`;
    - a subcommand that comes from elsewhere: `cat f | xargs \⏎ sdlc`, `parallel sdlc ::: approve`,
      `printf 'sdlc %s\n' approve | sh`. On one line, `xargs` before `sdlc` is refused, unless a `&`, `;` or `|` stands
      between them: `xargs 2>&1 sdlc`, `xargs -d ';' sdlc`;
    - a command built in two assignments (`c=sdlc; c+=' approve 0001 plan'; $c`), an escape as the space
      (`bash <<<$'sdlc\tapprove 0001 plan'`), or a command glued to its option (`env -S'sdlc approve 0001 plan'`);
    - a redirect whose target holds a space or an operator: `sdlc >"a b" approve 0001 plan`,
      `sdlc 2>'a;b' approve 0001 plan`, `sdlc < <(echo x) approve 0001 plan`;
    - the command in one word (`{sdlc,approve,0001,plan}`, `sdlc${IFS}approve${IFS}0001${IFS}plan`), a space inside `${…}`
      (`${s:-sdlc } approve 0001 plan`), a substitution with another one and more text inside it
      (`$(f "$(g)" y) approve 0001 plan`), and an escaped backslash at a line's end before a word split by a continuation;
    - `sdlc` under another name: `hash -p <path> x; x approve 0001 plan`, a link or a copy, or `SDLC` on a disk that
      ignores case.
  - An option with a value of its own, `sdlc -C /x approve 0001 plan`, passes too, but does nothing: `sdlc` takes no option
    before its command.
  - The other guarded commands keep their older patterns. A real `uninstall` passes in all five hidden forms; `init`,
    `setup`, `upgrade` and `repair` aimed at another repository (G-SCAF-01) pass behind a redirect or with a line
    continuation.
  - Text that only mentions one of the five is refused, in every repo: `sdlc close` in backquotes in a search, a commit
    message or a heredoc; `(sdlc) hook`; `sdlc`, a redirect and then the word, even on the next line; `sdlc` right after
    punctuation other than `.` or `-`, and then the word (`git log --grep=sdlc hook`, `**sdlc close**`); and `xargs`
    before a line continuation. `sdlc why G-GATE-07` lists them, with how to reword; the refusal itself gives no such hint.
  - The command printed by `bind`, `unbind`, `repair`, `upgrade` and the `unbind` refusal names the engine's Python and
    directory. The guards let an ordinary edit change that engine under `make dev`, where it is the project's own, and
    when it was never recorded and another engine judges the session. An interpreter write can change any engine
    ("Left open by 0052").
  - Closed by 0056: three other places built a path to `bin/sdlc` from `PLUGIN_ROOT`: `human_command` (`sdlc where`,
    `sdlc status`, setup's replies, and the line that wires the Makefile), setup's profile step, and `approve_command`, which
    no command used. For an engine in `~/x/lib`, a planted `~/x/.claude-plugin/plugin.json` made them name `~/x/bin/sdlc`,
    which the agent can write too. With nothing planted, the command they printed failed there.
  - From a checkout, a plugin tree, a `--user` or a `--target` install, the printed command is longer: it holds a line of
    Python in quotes. Copied with a line break inside the quotes, it fails with a syntax error.
  - The tests paste the printed command from a checkout, a virtualenv, a user site and a `--target` directory. Real uv, pipx
    and system installs weren't run.
  - An engine without this change (0.7.4 and before) doesn't refuse the hidden forms: upgrade the engine, then run
    `sdlc repair` in each bound repo.
  - No live Codex or OpenCode session was run, as for 0054.
- **Left open by 0056** (the alias `prompt`, a variable after a hidden `sdlc`, and the command printed for your terminal; for
  a later intent). What "Left open by 0055" doesn't mark as closed still holds:
  - The alias is gone from this version, but an older `sdlc` (0.7.4 and before) on the same machine still has it, and its
    prompt event checks no marker: a made-up approval phrase piped into it opens a gate under `solo`, whatever the harness.
    The guard refuses the command by its text. A script the agent writes, an interpreter that doesn't spell the command
    out, or a form listed here still runs it. Under `team`, the review is the control.
  - Closed by 0057: the guard let the agent run the Codex launcher by hand (found in review round 1, there before 0056
    too). In a repo bound to Codex, `sh .codex/sdlc-hook.sh user-prompt-submit … < payload.json`, with an approval phrase in the payload and
    the engine that `.codex/hooks.json` names in place of the "…", passed the guard of every harness. The launcher's prompt
    event checked no agent marker, so by the code this opened a gate under `solo`, whatever harness the agent ran under, as
    long as the recorded engine was still there and outside the project. The opening itself wasn't run. Under `team`, the
    review is the control.
  - Forms the text check doesn't read, for the alias, or for a variable that holds `approve`. Each stands for its class; a
    script the agent writes is easier than any of them, so they stay open:
    - `prompt` behind a glob or a brace: `sdlc ?rompt < f`;
    - a command word the guard can't read: `x=prompt; $s $x < f`. Plain `$s prompt` is refused;
    - a variable that is named after `sdlc` or sets it: `$sdlc $x 0001 plan`. Scripts often keep the path to `sdlc` in one;
    - a command glued to its option: `env --split-string="sdlc $x 0001 plan"`;
    - text that means something else once its quotes are gone: a value or a redirect's target with a space,
      `A="a b" $(which sdlc) $x 0001 plan`, a quoted bracket, or `$'sdlc' $x 0001 plan`;
    - more text glued to a substitution: `$(which sdlc)$y $x 0001 plan`;
    - a lookup in which another word follows `sdlc`: `$(find / -name sdlc -type f | head -1) $x 0001 plan`;
    - Closed by 0057: the package's name in place of `sdlc`, `pipx run zouj-ai-sdlc approve 0001 plan`, and the same with
      `prompt`. pipx does start the engine that way; `uvx` doesn't;
    - a substitution that gives `sdlc` where the guard doesn't see a command start: after a program that runs its arguments
      and isn't on the guard's list, `find . -exec $(which sdlc) $x 0001 plan \;`, in a `case` arm, or after an escaped
      backslash at a line's end, `echo a\\⏎$(which sdlc) $x 0001 plan`.
  - More harmless text is refused, in every repo: `sdlc` and then `prompt` in a search, a commit message or a heredoc; a wrapper's
    `sdlc 2>/dev/null "$@"` or `exec "$(command -v sdlc)" "$@"`, also in a heredoc that writes the script;
    `which sdlc 2>/dev/null $x` on one line; and a
    command after a wrapper such as `time`, `sudo` or `su`, or after a shell: `time echo "$(which sdlc) $x"`,
    `sudo cp $(which sdlc) $dir`. `sdlc why G-GATE-07` says how to reword each; a script file that already holds such a line
    runs as before.
  - The command that `sdlc where`, `sdlc status` and setup print names a Python and the engine's directory, no other file:
    - for an engine inside the project, such as its own `.venv`, both can be changed by the agent. `sdlc where` prints the
      line all the same. Hooks that run that engine block every call (`G-FAIL-07`);
    - on a machine without `/usr/bin/python3`, the line for a plugin, a checkout, a `--user` or a `--target` install names the
      Python that ran `sdlc`, which can be a project virtualenv's;
    - where `/usr/bin/python3` is older than 3.9, the line for those four installs fails. The plugin's own hooks run that
      Python too;
    - under `make dev`, and for an engine that was never recorded when another one judges the session, an ordinary edit can
      change the engine it names, as "Left open by 0055" says.
  - No live Codex or OpenCode session was run, and the printed line wasn't pasted from a real uv, pipx or plugin install: the
    tests build each layout themselves. CI runs Ubuntu with Python 3.12 only.
- **Left open by 0057** (the Codex launcher's prompt event run by hand, and the engine started by `pipx run`; for a later
  intent). What "Left open by 0055" and "Left open by 0056" don't mark as closed still holds, also where it hides one of
  these two:
  - A script the agent writes, or an interpreter, still runs either one. Under `team`, the review is the control. Under
    `solo`, the marker check below is all that is left in Claude Code and OpenCode, and under Codex there is nothing.
  - Forms the text check doesn't read:
    - the event in a variable, behind a glob or a brace, from a substitution or from `set`:
      `e=user-prompt-submit; sh .codex/sdlc-hook.sh $e`, `sh .codex/sdlc-hook.sh user-prompt-submi{t,}`,
      `sh .codex/sdlc-hook.sh $(echo user-prompt-submit)`, `set -- user-prompt-submit; . .codex/sdlc-hook.sh`;
    - a script that gets the event as an argument of `-c` or of a function: `sh -c './x "$@"' _ user-prompt-submit`,
      `f() { ./x "$1"; }; f user-prompt-submit`;
    - the command, or the event, piped to a program that runs it: `echo 'sh .codex/sdlc-hook.sh user-prompt-submit' | sh`,
      `echo user-prompt-submit | xargs ./x`, `parallel ./x ::: user-prompt-submit`;
    - the command read out of the hooks file, where the event's name never shows:
      `eval "$(jq -r '.hooks.UserPromptSubmit[0].hooks[0].command' .codex/hooks.json)" < p`;
    - a word that may be empty before the event, `./.codex/sdlc-hook.sh $z user-prompt-submit`, an option's value after `-c`,
      `bash -co posix 'sh .codex/sdlc-hook.sh user-prompt-submit'`, and a script whose name ends in a comma or a colon,
      `./x, user-prompt-submit`;
    - a quoted space before or inside a nested command, `A='a b' sh -c 'sh .codex/sdlc-hook.sh user-prompt-submit'`,
      `bash -c '"./my dir/x.sh" user-prompt-submit'`, and a line break inside a quoted assignment before the command;
    - a shell and a script that are both hard to tell: `$b $f user-prompt-submit`, `$SHELL x user-prompt-submit`;
    - a runner that isn't on the guard's list, `find . -exec sh .codex/sdlc-hook.sh user-prompt-submit \;`, or a `case` arm;
    - a launcher found on `PATH` by its bare name: `PATH=.codex:$PATH sdlc-hook.sh user-prompt-submit`;
    - `pipx` or the package's name in a variable or a brace: `p=pipx; $p run zouj-ai-sdlc approve 0001 plan`;
    - options of pipx in a variable, `pipx run $OPTS zouj-ai-sdlc approve 0001 plan`, and pipx under another name,
      `pipx3 run zouj-ai-sdlc approve 0001 plan`, `uvx pipx@latest run zouj-ai-sdlc approve 0001 plan`;
    - a process substitution between `run` and the name, `pipx run < <(cat p) zouj-ai-sdlc approve 0001 plan`, or a
      substitution inside another one there,
      `pipx run --python $(dirname $(which python3))/python3 zouj-ai-sdlc approve 0001 plan`;
    - the package by its address alone, `pipx run git+https://g/x/zouj-ai-sdlc approve 0001 plan`, or with a marker,
      `pipx run "zouj-ai-sdlc; python_version>'3'" approve 0001 plan`;
    - `init`, `setup`, `upgrade` and `repair` aimed at another repository (G-SCAF-01) after `pipx run zouj-ai-sdlc`.
  - **The marker check is a second check, not a guarantee.** Since 0057 Codex's prompt event approves nothing while
    `CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION` or `OPENCODE` is `1`. A script can clear them, a Codex agent sets none, and a
    launcher written by 0.7.x has the check only once the engine it runs is upgraded. Codex passes its own environment to its
    hooks: that is read from its source (`main` on 2027-01-01), not from a release or a live session. A Codex server
    started elsewhere carries its own environment.
  - It can refuse you too: a phrase typed in a Codex that was started from inside a Claude Code or OpenCode session, or from
    a terminal that inherited the marker, approves nothing. The message says so; approve in a terminal of your own.
  - More harmless text is refused, in every repo. `sdlc why G-GATE-07` says how to reword it:
    - another tool's script run with `user-prompt-submit` as its first argument, or by a shell with it at any place;
    - a program given by its path or by a variable: `/usr/bin/grep user-prompt-submit docs/x`;
    - a search after a wrapper's option that may take a value: `sudo -E rg -g '*.py' user-prompt-submit`;
    - a message or a heredoc with one of the refused commands at a line's start, in backquotes or in brackets;
    - a search or a message with `pipx run zouj-ai-sdlc approve`;
    - `pipx run --newopt ruff zouj-ai-sdlc $x`, where the option isn't one of pipx 1.8.0's.
  - What the agent can do by running a launcher's other events by hand, which the guard allows, as they open no gate:
    - `pre-tool-use` (Codex) and `tool` (OpenCode) judge a made-up call, and can add a false line to the audit log;
    - `stop` (Codex) and `idle` (OpenCode) can run `make check`, which the agent may run anyway; if it passes, the `/fix`
      test lock is released, as at a real stop;
    - any other event of the OpenCode launcher, a prompt included, is refused as unknown: its adapter has no approval code.
  - No live Codex session was run, and no pipx but 1.8.0's source was read.
- **Left open by 0059** (F3, the version check `G-VER-01`; for a later intent). Its flags are in
  `.aiops/0059-version-compatibility-check/spec.md`:
  - A 0.7.x launcher with a 0.7.x engine has no check at all, as neither side holds one. Upgrading the engine starts the
    warnings, and `sdlc repair` replaces the launcher.
  - Two builds with the same version number look equal. That includes every checkout of `main` between two releases, which
    still carries the last release's number. The suffix counts as a patch difference, so `0.8.0rc1` against `0.8.0` only warns.
  - A script the agent writes, or an interpreter, can put a false version into a launcher, or the hash of an edited file into
    install-state. The guards refuse the agent's own edits of both; CI's audit is the guarantee.
  - A launcher that passes no version is judged by the file at the path the 0.7 hooks run. A hook of your own that starts
    a copy from elsewhere is judged by that file too (flag 4).
  - Only the newer engine refuses to go backwards: `sdlc upgrade` run with an installed 0.7.x engine still puts older files
    back. Typed approvals are then refused or not by what those files record (before 0.8, they only warn).
  - Claude Code's plugin has no launcher to compare until F5: its hooks run the engine beside them. The repository's files
    are compared there.
  - There is no switch that turns the check off. If it is wrong, the way out is in your own terminal: `sdlc repair`,
    `sdlc unbind`, or the previous 0.8 release and then `sdlc repair`. Going back to 0.7.x needs `sdlc unbind` first.
  - A file you edited, and one a newer engine no longer ships, keep their old version, so the state card shows them until
    you act on them.
  - Suffixes aren't ordered: an engine at `0.9.0rc1` may run `sdlc upgrade` in a repository at `0.9.0`, and puts the release
    candidate's files back.
  - A Codex launcher that passes arguments this engine doesn't know, as a later release's might, blocks every guarded call
    (`G-FAIL-05`), but a phrase you type there still opens the gate, with a warning. That was so before 0059.
  - The marker that keeps a warning to once per session is a directory in `/tmp` with a name that can be computed, so the agent
    could create it first and hide the warning (0053's design). A block never depends on it, and `sdlc doctor` still shows the
    mismatch.
  - For a launcher from a 0.7 release, Codex's check starts one more `git` process per call, to find the file.
  - A recorded file that can't be read counts as an edited one, since its hash can't be checked: from another minor version it
    only warns, where a readable one refuses a typed approval. For a guidance file (`AGENTS.md`, `GEMINI.md`) `sdlc upgrade`,
    `sdlc repair` and `sdlc list-installed` then end in a traceback naming the file, even where a message advises one of them,
    and for a bound launcher `sdlc repair` refuses; `sdlc unbind` refuses for either. Restore the file's permissions first, or delete the launcher and run `sdlc repair`.
  - `sdlc doctor` and the terminal's approval print the engine directory written in a launcher, one committed to a clone
    included, cut to 200 bytes but whatever its wording. Control characters are replaced, so it can't forge a line. On an older Python, a
    path of more than 255 characters in install-state could also show in an error's text, escaped (not reproduced).
  - `sdlc doctor` shows "version unknown" for an engine whose `_version.py` is a link, as some installers make.
  - No live Codex or OpenCode session was run: the tests start the real launchers and the real plugin with made-up calls. Both are
    to be tried by hand before the release.

</details>
