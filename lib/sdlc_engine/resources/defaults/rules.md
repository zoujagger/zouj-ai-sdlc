# zouj-ai-sdlc rules

What `sdlc why <id>` prints for each rule in `defaults/rules`. Each section has a `Why:` line (the reason) and an
`Instead:` line (the safe alternative). Keep one section per id.

## G-GATE-01
Why: the stages run in order. A spec needs an approved intent, a plan an approved spec, a review an approved plan.
Instead: finish the upstream artifact and ask the human to type its approval phrase (e.g. `Intent Approved 0001`).

## G-GATE-02
Why: only a human approval moves an artifact past Draft, so a new one can't start approved.
Instead: write it as `status: Draft`; the human approves it by typing the phrase or running `sdlc approve`.

## G-GATE-03
Why: `approved-*` fields are the record of a human decision; the agent can never stamp them.
Instead: leave them out; `sdlc approve` (or the typed phrase) stamps them.

## G-GATE-04
Why: `approved-*` fields are the record of a human decision; changing them would forge or move an approval.
Instead: leave approval fields untouched. To reopen work, set `status: Draft`; the human approves again.

## G-GATE-05
Why: opening a gate is the human's decision. The agent may only close one (set Draft).
Instead: stop and ask the human to type the approval phrase (e.g. `Plan Approved 0001`).

## G-GATE-06
Why: an approval commit (trailer `AIOps-Approval:`) is the proof CI audits; only the human's approval creates one.
The trailer in the command text is refused in every repo, `.aiops/` or not (0026, ADR 0004): the commit may land in
another repo's history.
Instead: ask the human to approve in the prompt or in their own terminal (`sdlc approve NNNN intent|spec|plan`).

## G-GATE-07
Why: `approve`, `close`, `unlock`, `hook` and `legacy-approvals` decide gates, and a real `uninstall` removes the
workflow's files; they are run by the human (or by Claude Code's hooks), never by the agent. The plugin's
`hooks/engine.sh` feeds `sdlc hook`, so running it is hook-only too. These are refused in every repo, `.aiops/` or
not (0026, ADR 0004): a session started in an unrelated repo can name another repo's gate (`cd <repo> && sdlc close
NNNN`). The command text is matched, so a commit message naming `sdlc close` and `xargs grep sdlc` are refused
too. A copy or an import of the engine can run those commands under another name, so copying the engine
(`sdlc_engine`, `bin/sdlc`) with `cp`, `install`, `rsync`, `ln`, `mv`, `scp`, `cat` or `tee` is refused too, and so
is running it through Python (`-m sdlc_engine`, `import sdlc_engine`, `from sdlc_engine`, `sdlc_engine.`, wherever
the text appears). Since 0052 an ordinary source edit passes this rule when every engine path, every operand and
every redirect target lies inside the session's project, read from the cwd (`cp`, `mv`, `tee` or a heredoc on
`lib/sdlc_engine/` files of this checkout), with no `cd`, `pushd`, `popd`, `CDPATH` or `env -C` and no shell fed by
a pipe, a heredoc, a here-string or `-c`. The read-only lock and the other guards still judge it. A copy to or from
outside the project, an import, and every human-only or hook-feeding form, with or without an inline
`CLAUDE_PLUGIN_ROOT=`, stay refused.
`sdlc unbind codex` and `sdlc unbind opencode` are refused too (0054): they remove the files that make that harness
call the guards. `unbind claude` and `unbind gemini` pass. The text is read without its quotes, so these are refused as
well: a name the guard can't read (`sdlc unbind $h`); the full command in a search, a commit message or a heredoc;
`sdlc unbind` followed by a word the guard can't read, by `<harness>` and then a name, or by a line or a file name that
starts with `codex` or `opencode`; and `unbind codex` right after a word with `$`, a backquote, `*`, `?`, `[` or `{`,
such as `[0054] unbind codex`.
`sdlc approve`, `close`, `unlock`, `hook` and `legacy-approvals` are refused when they are hidden too (0055): in backquotes,
in a here-string, in a variable that holds the command (`c='sdlc close 1'; $c`), behind a redirect
(`sdlc 2>/dev/null close 1`), or split by a line continuation. The guard can't tell a mention from a command, so these
are refused as well: `sdlc close` in backquotes in a search, a commit message or a heredoc; `sdlc` in brackets before the
word, as in `(sdlc) hook`; `sdlc`, a redirect and then the word, even on the next line; `sdlc` right after punctuation
other than `.` or `-`, and then the word, as in `git log --grep=sdlc hook` or `**sdlc close**`; and `xargs` before a line
continuation, with `sdlc` and one of the five in the command.
`sdlc prompt` is refused too, plain or hidden in one of those ways (0056). This version has no such command, but in 0.7.4
and before it does what `sdlc hook prompt` does, so a made-up approval phrase could open a gate. A substitution or
a variable after a hidden `sdlc` is refused when it could become one of these subcommands, as in `sdlc 2>/dev/null $x` or
`$(which sdlc) $x`; after a plain `sdlc` it already was. Harmless text is refused with them:
`sdlc prompt` in a search, a commit message or a heredoc, as in `git commit -m 'the sdlc prompt hook'`; `(sdlc) prompt`;
`sdlc $x` in backquotes; a line that starts with `sdlc` in backquotes and then another word in backquotes; a wrapper's `sdlc 2>/dev/null "$@"` or `exec "$(command -v sdlc)" "$@"`, also in a heredoc that
writes the script;
`which sdlc 2>/dev/null $x` on one line; and a command after a wrapper (`time`, `sudo`, `su`) or a shell, as in
`time echo "$(which sdlc) $x"` or `sudo cp $(which sdlc) $dir`.
A hook launcher's prompt event run by hand is refused too (0057): any script whose first argument is
`user-prompt-submit`, such as `sh .codex/sdlc-hook.sh user-prompt-submit < f`, whatever the file's name. After a
shell it is refused at any place, as in `bash run.sh -k user-prompt-submit`. Codex's launcher
takes its input for what the human typed, so a made-up phrase could open a gate. The file can't be told from another tool's
hook script, so that one is refused as well, and so is any program given by its path or by a variable, as in
`/usr/bin/grep user-prompt-submit docs/x`. In a message or a heredoc, such a line is refused at a line's start, in backquotes
or in brackets, and so is a line that starts with a word in backquotes and then the event.
`grep user-prompt-submit docs/x` and the launchers' other events pass.
`pipx run zouj-ai-sdlc` is read as `sdlc` (0057), since pipx starts the engine by that name: what is refused after `sdlc` is
refused after it, also with a version (`zouj-ai-sdlc==0.7.4`) or options before the name, and in a search or a message. After a
pipx option the guard doesn't know, the next word may be its value, so `pipx run --newopt ruff zouj-ai-sdlc $x` is refused.
The name anywhere else (a path, a clone, `pipx install`) passes.
A check of the text can't be complete (`sdlc ?pprove`, with a glob, isn't read, for example): a form that passes is still
human-only.
Instead: ask the human: they type `Intent|Spec|Plan Approved NNNN`, or run the command in their own terminal. To
change engine files, copy, move or edit them only inside this project (every path inside it, no `cd`), or use the
Edit/Write tool; run the engine as `sdlc <command>`.
If a command only mentions one of these, the Edit/Write tool always works for the text. Or reword it:
- If a command only mentions one of the five, leave out `sdlc` and any word with `$` or a backquote right before the
  subcommand. The same goes for `prompt`, where a colon is enough too (`sdlc: prompt alias`).
- If a variable follows `sdlc`, write the subcommand before it (`sdlc 2>/dev/null status $x`).
- For the path to `sdlc` after a wrapper, use two lines: `S=$(which sdlc)`, then `sudo cp "$S" "$dir"`.
- If it only mentions the launcher's prompt event, leave out the script's path. To search for the event, call the program
  by its bare name (`grep`, not `/usr/bin/grep` or `$GREP`). After a wrapper with an option, as in
  `sudo -E rg -g '*.py' user-prompt-submit`, drop the wrapper or put the event before the path or glob.
- If it only mentions the pipx form, leave out `run` or the subcommand.
- If it only mentions an unbind, leave out the harness name, or `sdlc` and any word like `[0054]` right before `unbind`.

## G-GATE-08
Why: under the `team` profile, CI reads an APPROVED pull request review by a member of the gate's role as that gate's
approval (0029, ADR 0006). The agent often runs `gh` with the human's login, so its review would count as the
human's. Refused in every repo, `.aiops/` or not: `gh pr review` with `--approve` (or `-a`), `gh api` writing a
`pulls/<n>/reviews` path (a method other than GET, set or implied by fields; percent-encoded too), GraphQL (`gh api
graphql`, `/graphql` or the endpoint's URL) naming `addPullRequestReview`, `submitPullRequestReview` or `APPROVE`, or
whose query comes from a file, stdin or a substitution (`-F query=@file`, `@-`, `--input`, `"$(cat q)"`), and
`gh alias set|import` (the alias's name would then run unseen). `gh pr`'s options before `review` (`-R o/r`) are
skipped. Nested forms (`bash -c`, `eval`, wrappers) are read, and so is a command word the guard can't know: a
substitution or variable (`$(which gh)`, `` `command -v gh` ``, `$G`), a glob or a brace (`g[h]`, `{gh,}`). Not read:
a shell function or `hash -p` naming `gh`, `gh${IFS}…`, `curl`, interpreters and other HTTP clients.
On GitLab (0030) a merge request approval is what CI reads, and `glab` is read the same way: `glab mr approve` (past
`mr`'s options, `-R o/r`), `glab api` writing a `merge_requests/<iid>/approve` path (not `unapprove`), GraphQL with
a `mutation` naming an approval or a query not given inline, and `glab alias set|import`, dynamic command words
included (`$(which glab)`, `gl?b`).
The command text is matched, so a body or message that quotes a refused form is refused too
(`gh pr review 1 --request-changes -b 'drop -a'`, a commit message quoting the approve flag): write the body to a
file (`--body-file`, `git commit -F`).
Instead: ask a member of the gate's role to review the PR (approve the merge request on GitLab) in the forge;
`gh pr review --comment`, `--request-changes`, `glab mr note` and `glab mr unapprove` are fine.

## G-ENV-02
Why: the engine refuses human-only commands when it sees `CLAUDECODE` / `CLAUDE_CODE_CHILD_SESSION`; changing or
clearing them (`unset`, `env -u`, `env -i`) would let the agent pass as the human. Refused in every repo, `.aiops/` or
not (0026, ADR 0004).
Instead: leave the environment alone; human-only steps are run by the human.

## G-ENV-06
Why: `ZOUJ_SDLC_LIB` names the engine directory a launcher written before 0053 runs, and `ZOUJ_SDLC_DEV` lets this
repository's checkout judge its own development (`make dev`). An agent that sets or clears one could choose the engine
that judges its calls (0053). Refused in every repo, `.aiops/` or not (ADR 0004): an assignment or append anywhere
(inside `env`, `env -S` and `bash -c` too), `unset`, `env -u`, `export`, `declare`, `typeset`, `readonly` or `local` of
either name, `printf -v`, `read`, and a declaration whose name is computed (`export ${n}=…`), which could be either.
Reading them (`echo "$ZOUJ_SDLC_LIB"`) passes.
Instead: leave them alone; the human sets `ZOUJ_SDLC_LIB` in their own terminal before starting the harness, or runs
`sdlc bind` or `sdlc repair` from the engine they want. A script that exports a computed name can use a literal one.

## G-LOCK-01
Why: states 1-3 are read-only. Code changes only after the human types `Plan Approved NNNN`.
Instead: finish the current artifact (intent, spec or plan) and ask for its approval; `sdlc status` shows which.

## G-LOCK-02
Why: states 1-3 are read-only, and shell writes (redirects, `sed -i`, `cp`, `rm`, ...) count as edits.
Instead: finish the current artifact and ask for its approval; read-only commands stay allowed.

## G-LOCK-03
Why: states 1-3 are read-only; `git restore`, `stash`, `reset`, `merge`, ... change code in the working tree, and so
do `git symbolic-ref HEAD <ref>` and `git update-ref` of HEAD or its branch (they move HEAD as `reset --soft` does) and
the plumbing `update-index`, `checkout-index` and `hash-object -w` on code (0026). `update-ref` of another branch
stays allowed.
Instead: wait for `Plan Approved NNNN`; `git status`, `log` and `diff` stay allowed.

## G-LOCK-04
Why: staging code in states 1-3 prepares a change the plan hasn't approved.
Instead: stage only `.aiops/` and docs until `Plan Approved NNNN`.

## G-LOCK-05
Why: committing code in states 1-3 lands a change the plan hasn't approved.
Instead: commit only `.aiops/` and docs until `Plan Approved NNNN`.

## G-LOCK-06
Why: installing or removing dependencies changes the code base; states 1-3 are read-only.
Instead: put the dependency change in plan.md; it runs in state 4.

## G-LOCK-07
Why: `make format|fix|generate|migrate|...` rewrite code; states 1-3 are read-only.
Instead: run the read-only targets (`make check`, `make test`); rewriting targets run in state 4.

## G-LOCK-08
Why: `patch`, `unzip` and `tar -x` write files; states 1-3 are read-only.
Instead: wait for `Plan Approved NNNN`, or extract outside the repo.

## G-ART-01
Why: `.aiops/config*` is human-owned (signers, guard lists, key policy) and `.aiops/state/` is engine state.
Instead: propose the change in chat; a human edits `.aiops/config`. State changes go through `sdlc`.

## G-ART-02
Why: a gate opens only for the folder it was approved in; a mismatched `id` could reuse another intent's approval.
Instead: keep `id` equal to the folder number.

## G-ART-03
Why: `id` binds an artifact to its folder and its approvals; it never changes.
Instead: keep `id` equal to the folder number; start a new intent for new work.

## G-ART-04
Why: `find -delete` / `-exec` on `.aiops/` would remove artifacts outside the gate guard.
Instead: narrow it (e.g. `-not -path './.aiops/*'`), or ask the human to remove artifacts.

## G-ART-05
Why: artifacts are checked by the Edit/Write guard (status and approval fields); shell writes would skip it. Names
compare without case (0026, ADR 0005): `.AIOPS` or `.Aiops/0001-x` is the same tree on macOS and Windows, so it is
refused on every filesystem, Linux included.
Instead: edit artifacts with the Edit/Write tools; engine state changes go through `sdlc`.

## G-ART-06
Why: a patch can rewrite artifacts outside the gate guard, and a piped patch can't be inspected.
Instead: edit artifacts with the Edit/Write tools, or pass the patch file by name (`-i` or `<`).

## G-ART-07
Why: `git apply` / `git am` can rewrite artifacts outside the gate guard, and stdin can't be inspected.
Instead: edit artifacts with the Edit/Write tools, or apply a patch file by name.

## G-ART-08
Why: `git rm|mv|checkout|restore|...` on an artifact deletes or rewrites it outside the gate guard, and so does git
plumbing (0026): `update-index` (`--cacheinfo`, `--add`, `--remove`), `checkout-index` and `hash-object -w` naming an
artifact or engine file, and the forms that write paths they can't name: `checkout-index -a`, `read-tree -u`,
`update-index -g`, and the ones reading their paths from input (`--stdin`, `--index-info`, `--stdin-paths`).
Instead: edit artifacts with the Edit/Write tools; ask the human to remove one; name the paths through porcelain
(`git restore <path>`, `git switch <branch>`).

## G-ART-09
Why: an artifact must validate against its schema (front matter, sections, AC ids) before anyone approves it.
Instead: fix the listed errors; `sdlc validate NNNN` shows them.

## G-FILE-01
Why: protected paths (`.claude/settings.json`, the CI audit and deploy workflows, lockfiles, `governance/`, the
repo's own `protected-paths`) are human-owned in every state; shell writes count too. Names compare without case,
literal first (0026, ADR 0005): `.GitHub/workflows/aiops-gates.yml` and `.Claude/settings.json` are refused too.
Instead: propose the change in chat; a human edits protected files.

## G-FILE-02
Why: checking out the whole tree from another revision would rewrite protected files and artifacts at once.
Instead: name the paths you need (outside protected paths and `.aiops/`).

## G-FILE-03
Why: a git command restoring or removing a protected path rewrites human-owned files.
Instead: propose the change in chat; a human edits protected files.

## G-FILE-04
Why: protected paths are human-owned in every state (`defaults/protected-paths` plus the repo's own list).
Instead: propose the change in chat; a human edits protected files.

## G-FILE-05
Why: deleting or moving a directory takes everything in it: the whole repo (`.aiops/`, `.git/`), the CI audit
workflow, `.claude/`, or a committed secret. The check counts protected-path globs and git-tracked files, not
untracked build output. `git stash` and `git clean` are refused when they would take the hook files of a bound Codex
or OpenCode, which git doesn't keep (0053).
Instead: name the paths you mean (`rm -rf build/`, `rm src/old.py`), outside `.aiops/`, `.git/` and protected paths.

## G-FILE-06
Why: extracting an archive, popping a stash, or merging, rebasing, cherry-picking or pulling from another branch can
write `.aiops/config*`, `.claude/settings.json` or a protected path without either guard seeing a write. So can the
commands that move HEAD (0026): `git switch`, `git checkout <branch>`, `git reset <ref>` (`--soft` to `--hard`),
`git revert`, `git symbolic-ref HEAD <ref>` and `git update-ref` of HEAD or its branch, each judged by the diff to its
target. Changes from the main branch (human-merged) and to intent folders (approval commits) are allowed; a revert is
judged by its commits' own diffs, wherever they are. An unknown ref, or a target read from input (`--stdin`), can't be
inspected and is refused.
Instead: extract outside the repo and copy what you need; `git fetch`, then `git merge <ref>` (inspected); merge main
into the branch first; ask the human to change human-owned config, or to switch branches themselves.

## G-MERGE-01
Why: merging is the final human gate (state 5); the GitHub API is the same merge by another route.
Instead: leave the PR for a CODEOWNER to review and merge.

## G-MERGE-02
Why: merging into the main branch is the human's decision.
Instead: leave the branch for the human to review and merge.

## G-MERGE-03
Why: main changes only through a reviewed PR; a direct push skips review and the gate audit.
Instead: push a feature branch and open a PR.

## G-MERGE-04
Why: merging, approving a PR, and deleting releases or repos are human decisions.
Instead: a CODEOWNER approves and merges the PR; the agent never approves its own work.

## G-DEPLOY-01
Why: production is a human gate; the agent stops at staging.
Instead: Prepare the deployment handoff note. A named approver approves the `production` environment
in the `deploy` workflow, or runs `make deploy ENV=prod` themselves.

## G-DEPLOY-02
Why: production is a human gate, whatever tool reaches it.
Instead: Prepare the deployment handoff note. A named approver deploys.

## G-TEST-01
Why: the /fix test lock is released only by a green `make check` (the Stop hook) or by the human.
Instead: fix the code until `make check` passes.

## G-TEST-02
Why: during /fix the approved failing test defines done; changing it would hide the bug.
Instead: change production code only. If the test itself is wrong, stop and ask the human to re-approve it.

## G-STOP-01
Why: the definition of done is a green `make check`; the session can't finish red.
Instead: fix the failures shown, then finish.

## G-SCAF-01
Why: the agent's `sdlc init|setup|upgrade|repair|uninstall` may act only on this session's repo, from there.
Instead: run it from the project as a command of its own; another repo is set up by the human in their terminal.

## G-SEC-01
Why: secret material outside the repo (`~/.ssh`, `~/.aws`, ...) is never written by the agent.
Instead: ask the human to change credentials themselves.

## G-SEC-02
Why: secret material in the repo (`.env`, keys) is never written by the agent; shell writes count too.
Instead: use `.env.example` for names; ask the human to change real secrets.

## G-SEC-03
Why: real secrets never enter the session, through a shell command or a search.
Instead: use `.env.example` or the docs for variable names.

## G-SEC-04
Why: secret material is never written by the agent.
Instead: use environment variables or the secret manager; document names in `.env.example`.

## G-SEC-05
Why: the content looks like a credential (a private key, cloud key or token); it must not be committed.
Instead: use environment variables or the secret manager instead.

## G-SEC-06
Why: real secrets never enter the session. `secret-paths` compare without case, literal first (0026, ADR 0005):
`.ENV` or `~/.SSH/config` is refused like `.env`; a template name stays literal (`.ENV.EXAMPLE` is refused).
Instead: use `.env.example` or the docs for variable names.

## G-ENV-04
Why: `echo $GITHUB_TOKEN` (any variable named ...KEY, TOKEN, SECRET or PASSWORD) prints a credential into the session.
Instead: check that it's set without printing it (`[ -n "$GITHUB_TOKEN" ]`).

## G-ENV-05
Why: `/proc/<pid>/environ` holds a process's whole environment, every token included.
Instead: read the one variable you need by a name that isn't secret, or check that it's set (`[ -n "$VAR" ]`).

## G-ENV-01
Why: printing a token (`gh auth token`, `git credential fill`, ...) puts the credential into the session.
Instead: use the tool's own auth (gh, git, aws) without printing the token.

## G-TOOL-01
Why: every call protects four kinds of directory, because each runs when the human approves and changing one could
forge approvals (0052): the installed plugin; the engine these guards run (its import directory: `lib/` of a checkout,
the `site-packages` of a wheel, a virtualenv or a uv tool, or `ZOUJ_SDLC_LIB`; its `.py` files, its `resources/` and
any `.pth` or module beside it); the Python interpreter that runs the engine (`sys.prefix`, `sys.exec_prefix`, their
base prefixes and the executable's directory); and an engine recorded on this machine (each directory listed in
`~/.config/zouj-ai-sdlc/engines`, which a harness runs). The same rule applies under Claude Code, Codex and OpenCode.
A directory inside the session's project is project code and isn't judged (this checkout's `lib/`, an in-repo
`.venv`). The message names the kind and its directory.
Instead: for the plugin or an engine, change it through its own repo, or ask the human to reinstall or upgrade it in
their own terminal (pip, uv tool, pipx); for the interpreter, ask the human to change it with the tool that installed
it (uv, pyenv, pipx, pip or the system's package manager); the engines record is the human's.

## G-TOOL-02
Why: the same four kinds as G-TOOL-01 (the installed plugin, the engine these guards run, the Python interpreter that
runs the engine, an engine recorded on this machine), for shell writes: a redirect, `cp`, `mv`, `tee`, an extraction
or a delete into one, or into a directory that holds one, could forge approvals too. A directory inside the session's
project is project code. The message names the kind and the target.
Instead: as for G-TOOL-01: change the plugin or the engine through its own repo, or ask the human to reinstall or
upgrade it, or to change the interpreter, in their own terminal.

## G-TOOL-03
Why: `.git/` holds config and hooks that run inside the human's approval; writing there could hijack signing.
Instead: use git commands; ask the human for config or hook changes.

## G-TOOL-04
Why: PATH directories, shell startup files, git config and installed plugins run when the human approves.
Instead: ask the human to change it themselves.

## G-TOOL-05
Why: git signing, hook, fsmonitor, filter, include, alias and diff settings decide who signs approvals and what
runs inside one.
Instead: ask the human to change git config themselves (globally).

## G-BASH-03
Why: a force push rewrites shared history and can drop approval commits.
Instead: create a new commit (or `git revert`) and push normally.

## G-BASH-04
Why: `reset --hard`, `clean -f` and history rewrites destroy work and audit history.
Instead: use `git revert` or `git stash`; ask the human if history must change.

## G-BASH-05
Why: `--no-verify`, `core.hooksPath`, `SKIP_STOP_VERIFY=1` and skipped permissions switch the guards off.
Instead: fix what the hook reports; ask the human if a hook is wrong.

## G-FAIL-01
Why: a guard that crashes must never silently allow.
Instead: tell the human; they fix the plugin or run `/plugin disable zouj-ai-sdlc`.

## G-FAIL-02
Why: the hook can't read the call, so it blocks rather than allow blindly. Every guard reads the call through the
Python core's adapter (0022, 0023; no other JSON parser): the hook input isn't a valid JSON object, its `tool_input` isn't
an object, or a path field (`file_path`, `notebook_path`, `path`, `glob`, Glob's `pattern`) or
`guard-bash`'s `command` is not a string (the message names the error; a null command is the empty one). `guard-tests` parses the input first, so this holds with the `/fix` test lock off too.
Instead: tell the human so they can check that the hook input is valid JSON (and python3 >= 3.9 works).

## G-FAIL-03
Why: the secret-read scan couldn't finish, so it blocks rather than allow blindly. That includes a `secret-paths` list
it can't use (the plugin's own `defaults/secret-paths` missing or not a regular file, or a project
`.aiops/config/secret-paths` that exists but isn't a regular file or can't be read: the error above names it), an
internal failure of the scan, and its bound (0023): the scan expands a glob itself and stops after 1,024 directory
entries traversed per glob, or after 5 s for the whole call, on the same clock as the lists' 10 s deadline. The block
names the glob (cut to 200 bytes) and the limit it reached. A glob over a directory of more than 1,024 entries blocks
even if few of them match (`cat src/*.py`), and so does a deep glob that matches nothing (`/*/*/*/*/*/nomatch*`).
A glob as a redirect target (`echo x > build/*`) is expanded the same way, whatever the command. The gate guard
(`engine.sh pre-bash`, in every repo) is bounded the same way since 0025: its glob expansion uses the same walk (1,024
entries per glob), its protected-file and `.aiops` walks and the listings of a recursive read, Grep or Glob stop after
65,536 directory entries, and one 5 s covers each pre-bash call, its git lookups included: a git timeout blocks, and
so does a failed git lookup in a git work tree. Its brace expansion stops after 1,024 brace alternatives per word (or
65,536 bytes once a word's variables are substituted), and a patch file it reads for `git apply`/`am` or `patch` stops
at 1 MiB, or at a path over 4,096 bytes or 256 components, or past 1,024 `-d`/`-i` values. It resolves no path of
4,096 bytes or more ("4,096 bytes per path"), and a filtered `find` takes at most 1,024 name and path tests ("1,024 find
tests", both its checks). A call's substituted variables stop at 1 MiB, a `cd` whose cwd would reach 4,096 bytes
blocks, and more than 1,024 `engine.sh` mentions block ("1,024 engine.sh mentions"). Over all of it, a wall-clock watchdog ends every pre-bash call at 10 s ("10 s per call"), and the hook process
ends itself at 12 s if the watchdog can't fire (one long C call): exit 1, which `engine.sh` blocks as `G-FAIL-04`.
Instead: narrow the glob or the search path, or name the files; for a list, tell the human so they fix or restore it.

## G-FAIL-04
Why: the Python engine couldn't run, so the hook blocks rather than allow blindly: the gate guard (`engine.sh`), and
every hook script, each a thin adapter over the engine: `guard-bash`, `guard-deploy`, `guard-tests` (0023),
`guard-read`, `guard-files` (0022), and in an initialized repo `post-edit-format` and `stop-verify` (0023; without
`.aiops/` they stay dormant and need no python3). No python3, a python3 that exits with anything but 0 or 2 (a crash,
a syntax error on a version below 3.9, a broken plugin), or a missing adapter module. `stop-verify` blocks once: on a
second consecutive stop (the payload's `"stop_hook_active": true`) it lets the stop through, on every engine failure (no
python3, or a crash inside the engine, `G-FAIL-05`), so it can't loop the stops.
Instead: tell the human; they fix the plugin (python3 >= 3.9) or run `/plugin disable zouj-ai-sdlc`.

## G-FAIL-05
Why: the core failed internally (the message names the exception), HOME is not an absolute path, the project directory
(`CLAUDE_PROJECT_DIR`) isn't an existing absolute directory, a path holds a NUL byte, an input is over a bound (a word
of a command over 4096 bytes under the test lock in `guard-bash`, a command over 65536 bytes in `guard-bash` and
`guard-deploy`; a command over 65536 bytes as received, raw, before any parsing, in `guard-bash` and
`engine.sh pre-bash`, 0025), the hook input isn't valid UTF-8 (except under the `C`, `POSIX` and `C.UTF-8` locales,
where its bytes are kept), an `ln` names two destinations for one link name, so what a later path reaches can't be told
(0026 S33), the command makes a symlink and also writes, in any reading of it (0026 S36, S37), a path can't be
resolved (a symlink loop, a parent that isn't a searchable directory, a newline, a link under `/proc` whose target
depends on the process that reads it, a path whose resolved form reaches 1024 bytes, an input of more than 4096 bytes,
or a path whose link targets make the walk exceed 8192 bytes), or the hook script was stopped by a signal (TERM, INT,
HUP). Claude Code would let the call through on any exit other than 2, so the hook blocks. Also when the engines
record `~/.config/zouj-ai-sdlc/engines` exists but can't be read (0052, ADR 0011): a link, not a regular file, owned
by another user, group- or world-writable, over 64 KiB, not UTF-8, without the `zouj-ai-sdlc-engines 1` header, a bad
entry line (not an absolute or normal path, a control character, over 4,095 bytes, `/` or the home directory or
above it), over 256 entries, or an error on open or read. The guard can't tell which engines to protect, so every
guarded call blocks, Reads included, in every repo. A missing record means no recorded engine.
Instead: tell the human; the message shows the signal, the path or the exception, and the reason above it. For a
path, check it; otherwise they repair or reinstall the plugin, or fix the environment. For the engines record, the
human fixes or removes it in their own terminal: a regular file they own, not group- or world-writable, at most
64 KiB, the first line `zouj-ai-sdlc-engines 1`, then one absolute engine directory per line.

## G-FAIL-06
Why: a pattern list the guard consults (`defaults/<list>` in the plugin or `.aiops/config/<list>` in the repo) isn't a
readable regular file: it can't be read (permissions), is a FIFO, a device or a directory (or a link to one), is over
1 MiB, or its path can't be resolved (a dangling link, a loop, a parent that isn't a searchable directory). Also when
it holds an extglob operator (`?(`, `*(`, `+(`, `@(`, `!(`, comments included), which bash matches even with
`shopt extglob` off and can backtrack on until the hook times out, or a pattern with more than two `*`, on which Bash
3.2 (stock macOS) backtracks the same way, and when the plugin's own `defaults/<list>` is
missing (a partial install or a wrong `CLAUDE_PLUGIN_ROOT`). In `guard-read`, `guard-files` and the secret-read scan (the Python core, 0022) also when
a pattern is over 256 bytes, or when reading, compiling and matching the lists take longer than 10 s in one call (the
deadline is read before every entry), so the guard blocks before its hook could time out. Reading it as "no patterns", or waiting on it until the
hook times out, would let calls through that the list was meant to stop, so the guard blocks instead. An absent
optional (project) list still means no rule. Since 0052 the engine's own shipped lists (`protected-paths`,
`secret-paths`, `toolchain-paths`, `readonly-exempt`) are required on every path that reads them: missing, a link or
not a regular file, such a list blocks in the gate guard (`sdlc hook pre-bash`, `pre-edit`) too, and a CLI command
that needs it exits 1 naming the list, writing nothing.
Instead: tell the human; they replace the list with a readable regular file under 1 MiB without extglob operators
and with at most two `*` per pattern,
fix its permissions or path, or reinstall or repair the engine (or the plugin install). The message names the list.

## G-FAIL-07
Why: the engine that judges the agent's calls, or the Python interpreter that runs it, is where the agent or another
user could change it (0053, ADR 0010 Contract 1). A guard blocks every call when either is inside the session's
project; the prompt, stop, idle, session-start and post-edit hooks warn instead and do nothing, so nothing is approved.
`sdlc bind`, `repair` and `upgrade` refuse to write a launcher for an engine or interpreter that is inside a project
(any directory with a `.git` above it), in a directory others can write (a temporary directory included), at a path the
launcher can't quote, or neither in a toolchain directory (uv, pipx, pyenv, Homebrew, a system site directory) nor in
the engines record `~/.config/zouj-ai-sdlc/engines` and not confirmed by the human, or run by a Python that is neither its
own nor the system's and not confirmed. In the standard pyenv and Homebrew folders the tool's own `.git` doesn't count,
and on a Mac neither does Homebrew's `admin` group: any admin account of that Mac can then change the engine.
Instead: tell the human; they install the engine outside every project and temporary directory (`uv tool install
zouj-ai-sdlc`, `pipx install zouj-ai-sdlc`, Homebrew, or a virtualenv in a directory only they can write), then run
`sdlc bind <harness>` or, in a repo already bound, `sdlc repair` from it in their own terminal. For an engine that is in
no toolchain directory they type `record` when asked. This repository's own development runs the checkout through
`make dev`, the one exception, and only for the guards: never at `bind`, `repair` or `upgrade`. The installed Claude Code
plugin can't be moved, so a session whose project holds it (`~/.claude`) has to be started in another directory.

## G-VER-01
Why: the engine and what it works with come from different versions (0059, ADR 0010 Contract 2), so it may misread the
call or the approval. Versions match when their major and minor numbers do. Two cases:
- The Codex or OpenCode launcher is from another minor version, has a version that can't be read, or names none and isn't
  an unedited launcher of a 0.7 release. Every guarded call is blocked, and a phrase typed in Codex opens no gate. A
  patch difference, and an unedited 0.7 launcher (until 1.0), only warn once per session.
- The repository's recorded skills, agents or guidance are from another minor version, or `.aiops/install-state.json`
  can't be read. A typed approval is refused under Claude Code and Codex; calls go on. Files edited by hand or recorded
  before 0.8 only warn.
Instead: tell the human. The message names both versions and the command, for their own terminal. A launcher needs
`sdlc repair` from the engine this repository should run, then, under Codex, a review of the hooks in `/hooks`. Older
repository files need `sdlc upgrade`. When the engine is the older side, they upgrade the engine first. `sdlc doctor`
lists the engines and their versions, and `sdlc approve` in a terminal is never refused for a version.

## G-BASH-01
Why: shells nested more than three deep can't be inspected, so the guard can't tell what they write.
Instead: run the inner command directly.

## G-BASH-02
Why: `rm -r` of `/`, `~`, `$HOME`, `.` or `*` can wipe the repo or the home directory.
Instead: name the paths to remove.

## G-BASH-06
Why: a downloaded script piped into a shell runs code no one has read.
Instead: download the script, show it for review, then run it.

## G-BASH-07
Why: `sudo`, `mkfs`, `dd if=` and `chmod -R 777` change the system or permissions beyond the repo. The toolchain
guard checks only PATH directories you can write, so a command run with `sudo` can also replace root-owned
programs that approvals run (`/usr/local/bin/git`); allow one only if you've read exactly what it writes.
Instead: explain why it's needed and ask the human to run it themselves.

## G-ENV-03
Why: dumping the environment (`env`, `printenv`) can print secrets into the session. The pattern also catches
`env` as a plain word (`ls env`, `python -m venv env`). Those can be allowed; a command that prints the whole
environment (`env`, `printenv` with no variable name) never can. Since 0026 the builtins that print it are refused
too, never allowable, in any command position (after `;`, `|`, a keyword, `bash -c`, `builtin`, an assignment):
`export` or `export -p`, `declare`/`typeset` bare or with only `-p`/`-x`, a bare `set`, and `ps e`/`ps -E`.
`export FOO=1`, `declare -p FOO`, `set -euo pipefail`, `set -o` and `ps aux` pass.
Instead: read the one variable you need by a name that isn't secret, or check that it's set (`[ -n "$VAR" ]`).
