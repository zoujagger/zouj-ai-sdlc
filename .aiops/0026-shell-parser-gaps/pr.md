<!-- PR description for intent 0026, generated in state 5. `gh pr create --body-file` it. -->
## Close the shell-parser gaps carried from the 0006 draft (0.4.2)

**Intent:** `.aiops/0026-shell-parser-gaps/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 92/100 at `02e9c41` (round 20 of S44: a verifier, a code-reviewer and a security-reviewer, in fresh
contexts). Rounds 1-19 were CHANGES_REQUESTED, each answered by new plan Steps (S7-S44). The branch isn't pushed yet,
so CI hasn't run.

### What and why
The local guards' static parser missed five classes of shell commands, all open on main (v0.4.1) and listed in the
Known gaps of `docs/architecture.md`. This release closes them for every repo with the plugin, including user-wide
installs. Each newly refused form gets a registered rule id, its reason and its procedure:
- **Git plumbing** (`G-ART-08`, `G-FILE-03`, `G-LOCK-03`): `update-index`, `checkout-index`, `read-tree -u` and
  `hash-object -w` are judged like the porcelain they bypass.
- **Commands that move HEAD** (`G-FILE-06`): `switch`, `checkout <branch>`, `reset`, `revert` and the ref plumbing are
  judged by the diff to their target. Main's refs and replace refs can't be rewritten in the forms the guard reads.
- **Environment dumps** (`G-ENV-03`): `export`, `export -p`, `declare -p`/`-x`, `typeset -x`, a bare `set`, `ps e` and
  `ps -E`, in every repo.
- **Case-insensitive names** (ADR 0005): `.AIOPS`, `.Claude/settings.json` and `.ENV` get the lower-case form's rule.
- **Human-only checks in every repo** (ADR 0004): `G-GATE-06`, `G-ENV-02` and `G-GATE-07` run without `.aiops/`.

The 20 review rounds also closed write routes the reviews found:
- symlinks made and written through in one command;
- writes through `/dev/fd`, `/dev/std…` and `/proc`, and a descriptor device reopening a file opened with `<`;
- exported `GIT_WORK_TREE`/`GIT_DIR`;
- gawk's in-place editing;
- a quoted operator word that hid the real redirect after it (`echo '>' > ~/bin/tool`, also on main).

The key policy and the CI signer audit stay the hard guarantee; this strengthens the deterrent. No runtime, CLI, hook,
config or artifact-format change.

### Acceptance criteria
- [x] AC-1: git plumbing that writes an artifact, an engine file or a protected path is blocked with `G-ART-08`,
  `G-FILE-03` or `G-LOCK-03`; `git hash-object src/x.py` and `git update-index --refresh` pass
  (`tests/test_guards.py::Plumbing`, `::HumanOnlyEveryRepo::test_round13_fixes` to `::test_round19_fixes`,
  `::TokenizerRound18`)
- [x] AC-2: `switch`, `checkout <branch>`, `reset`, `revert`, `symbolic-ref` and `update-ref` to a ref whose
  protected paths differ are `G-FILE-06`; main, new branches and path forms pass (`tests/test_guards.py::HeadMoves`,
  `::HeadMovesRefs`)
- [x] AC-3: the dump forms are `G-ENV-03` in both repos; `export FOO=1`, `set -e` and `ps aux` pass
  (`tests/test_shell_hooks.py::EnvDumps`, `tests/test_core.py::BashRule::test_env_dumps`)
- [x] AC-4: case variants of guarded names get the lower-case form's rule id; `readonly-exempt` stays literal
  (`tests/test_guards.py::CaseFolding`, `tests/test_core.py`)
- [x] AC-5: the human-only checks block in a repo without `.aiops/` as in an initialized one; `sdlc status` and the
  typed `/zouj-ai-sdlc:setup solo` still work (`tests/test_guards.py::HumanOnlyEveryRepo::test_blocked_without_aiops`)

`make check`: 921 tests OK. The 911-call guard corpus replays unchanged.

### Deviations from plan
The [Deviation log](plan.md) has 69 rows. The ones a reviewer should know:
- **Stricter refusals of everyday forms (CHANGELOG `[0.4.2]`):**
  - `sort < in.txt > /dev/stdout` and `while … done < in.txt` writing to `/dev/stderr`;
  - `[[ 1 < 2 ]] && echo x > /dev/stderr`;
  - `echo '<' > /dev/stdout`, `echo x \| tee ~/bin/tool`, `trap 'echo x' '>' …` and `bash -c 'echo x' '>' …`;
  - a symlink made and written through in one command (`ln -s x q && echo y > log`);
  - `git commit -m 'GIT_CONFIG_COUNT=2 was the bug'`;
  - on Linux, a literal `.AIOPS`.

  All fail closed. The way round each is in its block message.
- **Two regressions found in review and undone:**
  - S40 filtered `<` in `[[ ]]`, `(( ))` and comments on the raw text, so S41 counts every `<` again.
  - S43 replaced the tokenizer's reading, so S44 makes the marked reading an extra one, never a replacement.
- **The stopping rule (S40):** from round 16, another route of the descriptor or `/proc` class, of the export class,
  or a quoting form of R18-1 is named in Known gaps, not fixed, unless it is a regression. Rounds 16-18's entries name
  them.
- **A command holding a quoted operator is read twice:** its share of the 1 MiB-per-call substitution budget and of
  the 5 s deadline is halved (`G-FAIL-03`, fail-closed).
- **Probes refused by the session's permission system weren't retried:** each is logged where it happened.

### Risks and rollback
- **Release 0.4.2:** the manifest's version (`.claude-plugin/plugin.json`) and the CHANGELOG entry are in this PR.
  After the merge, an annotated tag `v0.4.2`, as `v0.4.1`. Consumers get it with `/plugin update`, and re-pin
  `ZOUJ_SDLC_REF` where CI pins it. No migration, config or flag.
- **Rollback:** revert the merge commit on `main` (`git revert -m 1 <merge-sha>`) and release 0.4.3; the `v0.4.2` tag
  never moves. Pinning `v0.4.1` meanwhile reopens the five gaps, so it is only a stopgap.
- **Watch:**
  - false blocks reported as `G-ENV-03`, `G-FILE-06`, `G-FAIL-05` (the descriptor and symlink rules), and
    `G-ENV-02`/`G-GATE-07` in repos without `.aiops/`;
  - `G-ART-05`/`G-FILE-01` on Linux case variants;
  - `G-FAIL-03` on very long commands holding a quoted operator;
  - the corpus and `make evals` on CI;
  - pre-bash latency against `main`'s.
- **Follow-ups (Known gaps and round 20's LOW findings, for 0027):**
  - the commands of a double-quoted `$(…)` aren't read;
  - the descriptor and `/proc` routes the written form doesn't show;
  - exported git directories set by name;
  - the git routes named in Known gaps;
  - the shared 5 s deadline, to be named in the CHANGELOG;
  - private-use characters in `_restore_quoted_ops`;
  - rule ids for the doubled-reading forms.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
