---
id: 0039
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 43071be16ffcde75b4d8db6538e46d3a484e4412
score: 88/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 5)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 5)

## Summary
Round 5 reviews `43071be` against `main`, with the round-4 fix range `9c1082f..43071be` in detail. The round-4
record is commit `9c1082f` (CHANGES_REQUESTED, 80/100).

How the reviewer worked:
- It used `git archive` copies of HEAD and `9c1082f` in the scratchpad (`review5/head`, `review5/base`).
- It ran the adapter as the launcher runs it (`python3 -I`) inside `RepoCase` fixtures, from a scratch test file
  that was never committed (`test_zz_r5_probes.py`), with the payload `cwd` at the root or at `src/`, and with a
  `workdir`.
- Where the adapter allowed a shell `apply_patch`, it ran the same text with `bash` and `dash` against a stub
  `apply_patch` on PATH. Where it allowed a repository-making command, it ran the command with git 2.53 in a
  scratch repository and read `git rev-parse --show-toplevel` from the subdirectory.
- It ran eleven mutants of `adapters/codex.py` against `tests/test_codex_round4.py`, each in a copy.
- No live Codex CLI was run.

What the fix pass got right:
- **R4-1 (MEDIUM) is fixed.** All five round-4 probes and the `core.$x` probe are refused again (G-FAIL-05).
  Round 3's split forms stay refused, and ordinary continuations pass.
- **R4-2 (LOW) is fixed as the maintainer decided.** `git init`, `init-db` and `clone` into a subdirectory are
  refused (G-FAIL-05, "nested"), and so are the unplaceable forms the tests pin. The root, directories outside the
  repository and a commit message that names `git init` pass. No parent-directory hook check was added:
  `codex-hooks.json` is byte-identical to `853528e`'s.
- **The red run reproduces, and every boundary holds.** The red run gives 29 failures: the logged 27, plus the two
  `<outside>/$x` cases added after the red run, as the row says. Every boundary is unchanged: the 4 `resources/`
  files, the protected paths, 23 commands, the Python 3.9 parse, and the conformance lists (153 and 32).

What is left, all LOW:
- **R5-1.** A third reading of line continuations, mixing an escaped backslash with a split name
  (`echo a\\⏎apply_\⏎patch`), is neither read nor refused. It has never been refused in any round, so it is not a
  regression. It gives the agent nothing that the documented `$'\x61pply_patch'` doesn't (also rc 0 at HEAD).
- **R5-2.** The nested-repository reader misses some command positions, wrappers and git forms (`if git init src`,
  `{ git init src; }`, `GIT_DIR=src/.git git init`, `git --git-dir src/.git init`, `git init $(echo src)`). The docs
  claim two of these forms are refused. Each form is no worse than the documented "repository written file by
  file", which the reviewer confirmed passes.
- **R5-3.** No test pins the maintainer's "not its root" allowance. A mutant that refuses the root survives.

**Verdict: PASS, 88/100.** The R4 findings are closed, every AC is met, and nothing new is above LOW. Each new gap
is no worse than a residual already documented in "Left open by 0039". The local guards are a deterrent, and CI's
audit stays the guarantee. The three LOWs are worth a short follow-up (docs first) but don't block the merge.

## Round-4 findings
| Id | Status | Evidence (round-5 probe, at `43071be`) |
|---|---|---|
| R4-1 | ✅ fixed and verified (one form left, R5-1) | **Refused** (rc 2, G-FAIL-05), each with a Delete of `intent.md`: `echo a\\⏎apply_patch <<'EOF'`, `true x\\⏎…`, `echo a\\\\⏎…`, `#x\⏎…`, `true #\⏎…`; `x=worktree; echo a\\⏎git config core.$x /tmp/d`; round 3's `apply_\⏎patch <<'EOF'` and `git config core.work\⏎tree /tmp/d`; also `ap\⏎ply_patch x\\⏎<<'EOF'` and `echo a\\⏎git config core.work\⏎tree`. **Pass** (rc 0): `ls \⏎ src`, `echo a\\⏎ls src`. CRLF `apply_\␍⏎patch`: G-ART-06 from the gate guard (bash doesn't join it either). **Not refused:** a line that mixes the two (R5-1). `_readings` (`codex.py:144-152`) returns exactly the two readings the row describes |
| R4-2 | ✅ fixed and verified (parser gaps left, R5-2) | **Refused** (G-FAIL-05, "nested"): `git init src`, `init-db src`, `git clone ../x src/v`, `cd src && git init`, `pushd src; git init`, `git -C src init`, `--git-dir=src/.git init`, `--work-tree=src init`, `git init $D`, `git init sr*`, `command -p git init src`, `timeout --signal=KILL 5 git init src`, `nohup env git init src`, `xargs -I{} git init {}`, `git -c init.defaultBranch=x init src`, `git --bare init src`, `init --bare src`, `clone --bare`/`--mirror`, `clone /x src/`, `clone -- /x src/z`, `clone --recurse-submodules=x`, `clone -n`, a symlink into `src` (`<out>/lnin`), `git init newdir/deeper` (not existing yet), `git i\⏎nit src`. From a `src/` session or a `workdir: src`: `git init`, `git init .`, `git clone /x .`. **Pass:** `git init`/`git init .`/`git clone /x .` at the root, `git init ..` from `src/`, `git init <outside>/a`, `git init lnout/a` (a link out), `git init ~/x`, `git status`, `git commit --allow-empty -m "git init src"`. `git worktree add src/x` and `git submodule add /x src/x` pass: they matter only if the session's own directory is replaced, and so belong to the documented "made by another program". `codex-hooks.json`: empty diff against `853528e`; no parent-directory check. "Left open by 0039" (`docs/architecture.md:647-656`) names the route and the residuals, but overclaims two forms (R5-2) |
| N-1 | ✅ unchanged, as accepted | The hook still runs `git config --get core.worktree` (both commands), so a human's global value fails closed. No change was asked |

**Earlier rounds' regressions:** none. `test_codex_round1` to `round4`, `test_codex_patch`, `test_codex_adapter`,
`test_codex_launcher`, `test_codex_protection` and `test_conformance` pass at HEAD: 109 tests OK in 89 s.
`test_projection_integration` was also rerun (see AC-3). Round 3's R3-1 to R3-3 probes give the same results as in
round 4. The R3-4 mutant-killing tests still pass.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | The apply_patch tool (Add, Update, Move, Delete, malformed), shell, `exec_command` and MCP fixtures decide as Claude Code does (`test_codex_patch`, `test_codex_adapter`, `test_codex_round1.PayloadFixtures`, `test_codex_round2`-`4`, all passing). Every path an apply_patch tool call writes is judged. The shell `apply_patch` forms the adapter can't read are refused, apart from the static spellings "Left open by 0039" names (`$'\x61pply_patch'`, `${a}_patch`, both rc 0 at HEAD) and R5-1's mixed continuation, which is no stronger than them. A crash, a missing engine or launcher, a malformed payload or an unknown tool exits 2 (`test_codex_launcher`, `test_codex_round1`) |
| AC-2 | ✅ met | `test_codex_adapter.Prompt` and `Stop` pass. The UserPromptSubmit command still blocks while `core.worktree` is set (hook template unchanged since `853528e`) |
| AC-3 | ✅ met | `test_projection_integration` passes at HEAD (45 tests OK in 24 s), including the Codex `json-items` bind/unbind round trip and the agent's refused `.codex/` writes. `test_codex_launcher.HookTemplate` pins the commands. Bind and unbind code is unchanged in this round |
| AC-4 | ✅ met | `test_conformance` passes. `codex-unexpressible.json` (153) and `codex-differences.json` (32) have an empty diff against `df3abe2`: 911 = 758 compared (726 identical, 32 listed) + 153 |
| AC-5 | ✅ met | `git diff --name-status main...HEAD -- lib/sdlc_engine/resources/` lists exactly A `templates/bindings/codex-hook.sh`, A `templates/bindings/codex-hooks.json`, M `defaults/harness-profiles.json`, M `defaults/protected-paths`. Empty diff for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` and `guard-corpus.json`. `cli.COMMANDS` has 23 entries. Every changed `.py` file parses with `feature_version=(3, 9)`; `codex.py` and `codex_patch.py` import only the stdlib and the engine. The docs state the trust model, the missing `CLAUDECODE` equivalent and the documentation fixtures. `make check` (1,383 OK) and `validate --all --ci --base main` are the implementer's runs and weren't rerun here |

## Security
- **R5-1 [LOW] `lib/sdlc_engine/adapters/codex.py:144-152` (`_readings`): a line that mixes an escaped backslash
  and a line continuation is read by neither reading.** New gap, not a regression: no round ever refused it. It is
  no worse than the documented ANSI-C residual.
  - **Problem.** In `echo a\\⏎apply_\⏎patch`, bash ends the first command at the escaped backslash and joins
    `apply_\⏎patch`. The joined reading glues all three lines into `aapply_patch`. The as-written reading leaves
    `apply_` and `patch` apart. Neither reading matches `_AP_WORD_RE`.
  - **Exploit (reproduced, state 4).** These pass, rc 0, each with a Delete of `.aiops/0001-csv-export/intent.md`:
    - `echo a\\⏎apply_\⏎patch <<'EOF'`
    - `#x\⏎apply_\⏎patch <<'EOF'`
    - `echo a\\⏎ap\⏎ply_patch <<'EOF'`

    bash and dash both run the stub `apply_patch` and feed it the body.
    - The `core.worktree` twin `x=worktree; echo a\\⏎g\⏎it config core.$x /tmp/d` passes too. The hook check
      (R3-2) blocks every call after it, so that route stays closed.
  - **Weight.** The agent gains nothing it doesn't already have through `$'\x61pply_patch' <<'EOF'` or
    `a=apply; ${a}_patch`. Both are rc 0 at HEAD and listed in "Left open by 0039". The effect is the interpreter
    class (`python3 -c`), and the premise is still that Codex's shell has `apply_patch` on PATH.
  - **Fix.**
    - At least: add the mixed form to "Left open by 0039"'s "Not seen" list. The current sentence, "read both
      joined and as written", is accurate about the mechanism.
    - Better: one left-to-right scanner that drops an unescaped `\⏎` outside single quotes and comments, and
      nothing else, as a third reading.
- **R5-2 [LOW] `lib/sdlc_engine/adapters/codex.py:222-264` (`_repository_targets`) and `docs/architecture.md:647-652`:
  the nested-repository reader misses forms in command position, and the docs overclaim two of them.** New gap.
  It is no worse than the documented "repository written file by file".
  - **Missed (rc 0, from the root, `src/` existing).**
    - Compound commands: `if git init src; then :; fi`, `{ git init src; }`, `! git init src`, and
      `for d in x; do git init src; done`. `before` holds `if`, `{`, `!` or `do`, which aren't in `_WRAPPERS`
      (`:230`). These are in command position, so they aren't the documented "git word out of command position".
    - Wrappers with values: `exec -a x git init src`, `timeout -s KILL 5 git init src`. Wrappers not listed:
      `doas git init src`.
    - Programs that feed the target: `echo src | xargs git init`, `find src -maxdepth 0 -exec git init {} \;`.
    - Git forms:
      - `GIT_DIR=src/.git git init` and `export GIT_DIR=src/.git; git init`: the prefix isn't read.
      - `git --git-dir src/.git init` and `git --work-tree src init`, the space-separated forms. `:235-236` skip one
        word, take the value as the subcommand, and drop the call.
      - `git clone --ref-format files <outside> src`: `--ref-format` is missing from `_CLONE_VALUE_OPTIONS`, so the
        source is read as the target.
    - Substituted targets: ``git init `echo src` `` and `git init $(echo src)`. `_COMMAND_SPLIT_RE` (`:209`) splits
      at the backquote and `$(`, so the target is gone before `:261` can call it unplaceable.
  - **Confirmed with git 2.53.** `GIT_DIR=src/.git git init`, `git --git-dir src/.git init`, the `--ref-format`
    clone and the backquote form each leave `git rev-parse --show-toplevel` in `src/` printing `src`, with no
    `core.worktree`. So R3-2's hook check doesn't catch them, and the launcher route R4-2 describes reopens.
  - **Docs overclaim.** "Left open by 0039" says a directory with `--git-dir`, a `$` or a backquote "in it" is
    refused. That holds for `--git-dir=…`, `$D` and `$x`, but not for `--git-dir <d>`, `$(…)` or a backquote.
  - **Weight.** The documented route needs no parser gap. In a `src/` session, an apply_patch Add of
    `.git/HEAD`, `.git/objects/.k` and `.git/refs/.k` passes (rc 0), and so do the shell `mkdir`/`echo` equivalent
    and `cp -r ../.git .git`. git then reads `src` as the top level. Every form above reaches the same state with no
    more privilege, and needs the same premise: a session started in a subdirectory, with Codex running hooks from
    there. It is LOW, like R4-2.
  - **Fix.**
    - Correct the docs sentence and list the forms the reader doesn't place.
    - Cheaply: treat `if`, `then`, `else`, `elif`, `do`, `while`, `until`, `!`, `{` as command position. Refuse a
      `GIT_DIR=`/`GIT_WORK_TREE=` prefix (and `export` of them) on a repository-making git word, and a
      `--git-dir`/`--work-tree` word with no `=`. Check the target for `$`/backquote before splitting. Add
      `--ref-format` to the clone values.
- **R5-3 [LOW] `tests/test_codex_round4.py:66-72`: no test pins the root allowance.** The maintainer's decision says
  "not its root", but `test_allowed` lists only outside directories and non-init commands.
  - A mutant that refuses `real == real_root` survives (0 failures). So do:
    - `startswith(real_root)` without `os.sep`, which refuses a sibling such as `<repo>2/x`;
    - a mutant that ignores `--`;
    - `target = args[0]` for init;
    - a mutant that skips no option values.
  - **Fix.** Add `git init`, `git init .`, `git clone <url> .` at the root, `git init ..` from `src/`, a sibling
    `<root>2/x`, and `git clone -o up <url> <outside>/x` to `test_allowed`.
- **Nit.** `docs/architecture.md:629` and `:631` run past 120 columns.
- **Checked, no finding.**
  - `_readings` can only add refusals to round 3's reading: the as-written text is that reading. Joining adds
    false blocks inside single quotes, which fail closed (round 4's note).
  - A symlink target is resolved with `realpath`, both a link out (`lnout/a`, allowed) and a link in
    (`<out>/lnin`, refused). A target that doesn't exist yet is placed lexically.
  - `workdir` (absolute or relative) is honoured, so a `workdir: src` with `git init` is refused.
  - `env -C src git init`, `env --chdir=src git init` and `env -u FOO git init src` are refused by G-ENV-03 before
    the nested check.
  - `git init --separate-git-dir=src/g .` at the root passes. It moves the root's git directory into `src/g`, but
    the top level stays the root, and a `core.worktree` written there later is caught by the hook check. The move
    takes the `.git/` write guard (G-TOOL-03) off the git directory. The gate guard decides it as on main (Claude
    Code included), so it is out of 0039's scope. It is worth adding to the round-3 `--template` side note.

## Plan conformance
- The Deviation log has **58 rows**. The four R4 rows were checked against `9c1082f..43071be`:
  - **R4-1's row** matches the code (`_readings`, `_runs_apply_patch`, `_worktree_refusal`/`_worktree_reading`). It
    doesn't claim the readings cover every bash join.
  - **R4-2's row** matches `_nested_repository_refusal` and its call in `_pre_tool_use`. It correctly names the
    stricter clone default. Like the docs, it says a directory after `--git-dir` or with an expansion is refused,
    which holds only for the forms R5-2 doesn't list.
  - **The evidence row** says 27 failures red. With HEAD's test file on `9c1082f`'s code the reviewer gets 29: 22
    in `test_refused`, 5 probes, 1 `core.$x` and `Docs`. The 2 extra are the `<outside>/$x` targets the row says
    were added after the red run, so this is consistent.
    - Of the row's mutants, the reviewer reproduced "joined only" (6), "as written only" (1), "no refusal" (22
      with the added cases), "`cd` not read" (1) and "clone default" (2).
  - **The verification row** (`make check` 1,383 OK, `validate --all`) is the implementer's run.
- Files changed in the fix: 4 (`codex.py`, `test_codex_round4.py`, `docs/architecture.md`, `plan.md`), all named by
  a round-4 row. Against `main`: 42 files, all named by the plan or a row.
- Steps S1–S11 stay ticked. The rows sit in the `## Deviation log`, which the plan hash ignores.

## Test-first evidence
- **Round 4 red run reproduced.** `tests/test_codex_round4.py` from HEAD was run on a `git archive 9c1082f` tree:
  6 tests, `FAILED (failures=29)`. That is 27 plus the two cases the evidence row says were added later. The
  ordinary-continuation test and `test_allowed` pass there, as expected.
- **Mutants of `adapters/codex.py`**, each in a copy, run against `test_codex_round4`.
  - Killed (6):
    - joined reading only (6);
    - as-written reading only (1);
    - `cd` not read (1);
    - clone default read as `.` (2);
    - no wrappers (2);
    - nested check off (22).
  - Survived (5), the gap R5-3:
    - root refused;
    - `os.sep` dropped;
    - `--` ignored;
    - option values not skipped;
    - init's first argument as target.
- **Gap.** The tests pin the refusals well and the allowances thinly, which is why the root mutant lives.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | AC-1 to AC-5 met. AC-1 holds with the documented static-spelling residual, which R5-1 adds to without exceeding |
| Security | 25 | 21 | R4-1 and R4-2 closed. Three LOWs: R5-1 (mixed continuation) and R5-2 (nested-repo reader gaps, two docs overclaims), each no worse than a documented residual |
| Test quality & test-first | 20 | 17 | Red run reproduced (27 + 2); 6 of 11 mutants killed; the root allowance isn't pinned (R5-3) |
| Plan conformance | 10 | 9 | 58 rows, accurate; R4-2's row and the docs overclaim `--git-dir <d>` and `$(…)` |
| Maintainability | 5 | 3 | Readable, but the text checks still approximate bash by hand; a shared word scanner would end the per-round spelling fixes |
| **Total** | 100 | 88 | PASS: ≥ 80, no BLOCKER, every AC met |
