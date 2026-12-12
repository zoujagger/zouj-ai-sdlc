<!-- PR description for intent 0027, generated in state 5. `gh pr create --body-file` it. -->
## Close four of 0026's Known gaps under a two-round review limit (0.4.3)

**Intent:** `.aiops/0027-bounded-shell-gaps/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 88/100 at `b5a8c37` (round 2 of 2: a verifier, a code-reviewer and a security-reviewer, in fresh
contexts). Round 1 (9b6cd38) was CHANGES_REQUESTED, answered by S6; round 2's findings were residuals also on main, so
under the two-round rule (spec R-7) S7 narrowed the docs and named them for 0028, with no new code. The branch isn't
pushed yet, so CI hasn't run.

### What and why
The gate guard (`engine.sh pre-bash`) didn't judge four classes of shell write that 0026's Known gaps name, all open on
main (v0.4.2). This patch judges them in the exact forms its tests pin, each as an **extra reading** beside the existing
ones, so no decision is laxer than v0.4.2 (no reviewer found one in either round):
- **`find -exec`, `-execdir`, `-ok`, `-okdir`** of any command, not only a shell: `find out -maxdepth 0 -exec cp evil
  ~/bin/tool \;` gets the rule `cp evil ~/bin/tool` gets.
- **Process substitution**: `cat <(cp evil ~/bin/tool)`, and a substitution after `>`, `>>`, `2>`, `&>`, `&>>`, `>|`,
  `<>` or `<` (`make 2> >(tee ~/bin/tool >&2)`).
- **Git directories in the command's prefix**, wrappers such as `env` included: `GIT_WORK_TREE=<dir>` also read as
  `git -C <dir>`; `GIT_INDEX_FILE=<path>` and `GIT_DIR=<dir>` as write targets (a relative index file from the repo
  top too).
- **`/proc/self/cwd`**: the command is also read with each word-initial, unquoted `/proc/self/cwd` as `.`, so `cd .aiops
  && git -C /proc/self/cwd rm config.json` is judged as `git rm .aiops/config.json`.

It also dates the CHANGELOG's `[0.4.2]` heading 2026-12-12 and releases **0.4.3**. No CLI, hook, config or artifact
format change.

### Acceptance criteria
- [x] AC-1: `find -exec`/`-execdir`/`-ok` of a non-shell command gets its control's rule; everyday `-exec rm {} +` and
  `-exec grep` pass (`tests/test_guards.py::HumanOnlyEveryRepo::test_0027_find_exec`)
- [x] AC-2: the command in `<(…)`/`>(…)` gets its control's rule, a redirect target included; `diff <(ls) <(ls -a)`,
  `exec > >(tee -a build.log) 2>&1` pass (`::test_0027_process_substitution`, `ProcessSubstitutions`)
- [x] AC-3: `GIT_WORK_TREE=`, `env GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and `GIT_DIR=` prefixes judged; `grep -rn GIT_DIR=
  src` passes (`::test_0027_git_directories`)
- [x] AC-4: git paths under `/proc/self/cwd` judged from the shell's cwd (`::test_0027_proc_self_cwd`, `ProcCwdText`)
- [x] AC-5: 0.4.3, the `[0.4.2]` date, the docs naming only the pinned forms and every residual for 0028
  (`tests/test_cli.py::Docs::test_docs_describe_0027`, `::test_changelog_has_the_release`,
  `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`)

`make check`: 930 tests OK (921 + 9); the 911-call guard corpus replays unchanged; `make validate` passes with the known
warnings.

### Deviations from plan
22 rows in the plan's Deviation log; the ones that change what ships:
- Spec rows corrected after the red runs on main: two AC-1 rows run from `find out` (from `find .` they were already
  refused, G-FILE-05), the allowed `find . -type f -exec grep` row is `find src …` (G-ART-04 on main), AC-3's `.aiops`
  row is a `.github` one (already refused on main with another id); two AC-2 rows were already refused on main and
  stay as regression rows.
- S2 checks one flattened reading of the command (each `<(`…`)` read as `; … ;`) instead of each inner list.
- S6 and S7 were added after review rounds 1 and 2 and signed before their code. S6's prefix-only reading of
  `GIT_INDEX_FILE=`/`GIT_DIR=` dropped round 1's false blocks (`grep -rn GIT_DIR= src`) and also round 1's block of
  `find … -exec env GIT_INDEX_FILE=… git add` (allowed on v0.4.2 too; named for 0028).
- The release also touched `README.md` (status and pins) and `defaults/scaffold-history.json`, as 0.4.2 did.

### Risks and rollback
- **Trade-offs** (CHANGELOG): a command refused on its own is refused under `find -exec` and in `<(…)` too
  (`G-LOCK-02` in states 1-3); `GIT_DIR=.git git log -1` and `GIT_INDEX_FILE=.git/tmp-index git add x` are refused in an
  initialized repo; an empty `GIT_DIR=` is refused; two nested `bash -c` holding `<(…)` reach the depth limit
  (`G-BASH-01`); thousands of `GIT_WORK_TREE=` prefixes reach the watchdog (`G-FAIL-03`).
- **Still open, for 0028** (rated HIGH by the security reviewer, also on main): a substitution after `>&`/`N>&` or glued
  to its operator (`echo x >& >(cp evil ~/bin/tool)`, `>&>(`); also `env -S '…'`, a relative `GIT_INDEX_FILE` under
  another work tree, `find -exec env NAME=`, `-execdir`'s own directory, other `/proc/self/cwd` spellings, `xargs`.
  The signed-approval audit in CI is unchanged and remains the guarantee.
- **Rollback:** revert the merge commit on `main` (`git revert -m 1 <merge-sha>`) and release 0.4.4; the `v0.4.3` tag
  never moves. After the merge: an annotated tag `v0.4.3` and a GitHub release from the CHANGELOG section, as for
  v0.4.2.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
