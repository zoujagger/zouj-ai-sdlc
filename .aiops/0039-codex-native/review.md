---
id: 0039
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 853528e7b6a4b4839f6cfb556257f073fabdd8ce
score: 80/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 4)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 4)

## Summary
Round 4 reviews `853528e` against `main`, with the round-3 fix range `b1c0d1d..853528e` in detail. The round-3
record is commit `b1c0d1d` (CHANGES_REQUESTED, 77/100).

How the reviewer worked:
- It used `git archive` copies of HEAD and `b1c0d1d` in the scratchpad (`review4/head`, `review4/base`).
- It ran the adapter as the launcher runs it (`python3 -I`) inside `RepoCase` fixtures, from scratch test files that
  were never committed (`test_zz_r4_probes.py`, `test_zz_r4_more.py`, `test_zz_r4_nested.py`).
- It ran the hook commands of `codex-hooks.json` with `sh -c` in scratch repositories, and checked their syntax with
  `dash -n`, `sh -n` and `bash -n`.
- Where the adapter allowed a shell `apply_patch`, it ran the same text with `bash` and `sh` against a stub
  `apply_patch` on PATH to confirm the shell runs it.
- It ran six mutants of `adapters/codex.py`, each in a copy.
- No live Codex CLI was run.

What the fix pass got right:
- **R3-2 (MEDIUM) is fixed, and robustly.** The PreToolUse and UserPromptSubmit commands block (exit 2, G-FAIL-05)
  whenever `git config --get core.worktree` returns a value. That holds for a direct config, `--separate-git-dir`,
  `config.worktree`, `include.path`, `includeIf`, a multi-valued key and a global one. A broken config, `core.bare`
  or a gitfile to a bare repository fail closed through the launcher path (`/.codex/sdlc-hook.sh` missing). The
  docs no longer overclaim, and the `--template` → `.git/hooks/` side finding is under "Left open by 0039".
- **R3-3 and R3-4 are fixed.** Every abbreviation probe is refused; both surviving mutants are now killed.
- **The red run (21 failures) reproduces,** and every boundary holds: 4 `resources/` files, protected paths
  untouched, 23 commands, Python 3.9 parse, conformance lists unchanged (153 and 32).

But R3-1's fix opens a regression:
- **R4-1 (MEDIUM).** `_unquoted` now deletes every backslash-newline pair, including one bash doesn't read as a line
  continuation: an escaped backslash before a newline (`echo a\\⏎`) and a backslash at the end of a comment (`#x\⏎`).
  The next line's `apply_patch` is then glued to the previous word and no longer read as a name.
  - `echo a\\⏎apply_patch <<'EOF'` with a Delete of `intent.md` now passes (rc 0). `b1c0d1d` refused it (G-FAIL-05).
  - bash and dash run `apply_patch` on line 2 (checked with a stub).
- **R4-2 (LOW, new route, undocumented).** The hook check reads `core.worktree` only. A session started in a
  subdirectory lets the agent move the top level with a plain `git init` there. Its own `.codex/sdlc-hook.sh` then
  runs as the launcher.

**Verdict: CHANGES_REQUESTED, 80/100.** The four round-3 findings are fixed, and R3-2's hook check now backs up
every `core.worktree` text route. R4-1 reopens round 1's R1-1 refusal for a static spelling, so AC-1 is again
partial for the shell `apply_patch` form. The fix is small: read the command both ways.

## Round-3 findings
| Id | Status | Evidence (round-4 probe, at `853528e`) |
|---|---|---|
| R3-1 | ⚠️ fixed for real continuations; regression R4-1 | **Refused** (G-FAIL-05): `apply_\⏎patch <<'EOF'` (Delete `intent.md`), `ap\⏎pl\⏎y_patch`, `echo $(apply_\⏎patch <<'EOF' …)`, `x=1; app\⏎ly_patch`, `git config core.work\⏎tree /tmp/d`, `core\⏎.worktree`, `git -c core.wor\⏎ktree=… status`. **Passes:** `ls \⏎  src` (rc 0, correct). CRLF `apply_\␍⏎patch`: bash doesn't join it either; here the gate guard blocks it (G-ART-06). `grep 'apply_\⏎patch' README.md` and `cat 'docs/apply_\⏎patch'` are refused (false blocks: bash keeps `\⏎` inside single quotes; fail closed). **Regression:** `echo a\\⏎apply_patch <<'EOF'`, `true x\\⏎…`, `echo a\\\\⏎…`, `#x\⏎apply_patch`, `true #\⏎apply_patch` all pass (rc 0), and all five were G-FAIL-05 at `b1c0d1d` (same probe file, base copy). Also `x=worktree; echo a\\⏎git config core.$x /d` passes, refused at `b1c0d1d`; R3-2's hook check blocks the next call after it runs |
| R3-2 | ✅ fixed and verified | `sh -c <command>` in scratch repos, launcher stub `exit 0`. **Blocked** (rc 2, `BLOCKED [G-FAIL-05]`, the `git config --unset core.worktree` procedure) for PreToolUse and UserPromptSubmit: direct config, `--separate-git-dir` + a write to `<d>/config`, `extensions.worktreeConfig` + `config.worktree` (`test_codex_round3.HookWorktreeCheck`, passing), `include.path`, `includeIf.gitdir:`, two values (`--add` twice; `--get` exits 0 with the last), a global `~/.gitconfig`. **Fails closed** via the launcher path (rc 2, `sh: cannot open /.codex/sdlc-hook.sh`): a broken `.git/config` (`git config` exit 3, `rev-parse` fatal), `core.bare true`, `.git` as a gitfile to a bare repo, and a missing launcher. Stop is unchanged and ran the moved launcher with two values set (`LAUNCHER-EVIL`), as the docs say (`docs/architecture.md:642-645`). The commands are valid POSIX sh (`dash -n`, `sh -n`, `bash -n` exit 0). `test_projection_integration` (45 tests, the Codex bind/unbind round trip included) and `test_codex_launcher` pass. The threat row (`:255`) and "Left open by 0039" (`:633-648`) describe the two checks without overclaiming; the `--template` side finding is at `:646-648`. **Stop choice:** sound. With `core.worktree` set every later guard call blocks, so a stop run from a moved top level adds no write route; it can only run the agent's script at a stop, which the docs name. Exit 2 at Stop would loop a turn the agent can't fix. **Not closed:** R4-2 |
| R3-3 | ✅ fixed and verified | **Refused** (G-FAIL-05): `git grep --op`, `--open=`, `--open-files=`, `--open-files-in-pager=`, `--textc`, `-O`, `-iO`, `-nOapply_patch`; `git log --ext -p`; `rg --hostname=`, `--pre=`. **Pass** (rc 0): `git grep --text`, `--or`, `--no-open-files-in-pager`; `rg --only-matching`, `--pre-glob`; `git log --pretty=oneline`, `--no-ext-diff`. `git grep -h` (git 2.53) lists `-O, --[no-]open-files-in-pager[=<pager>]` as its only program-running option; `--textconv` runs the configured filters (diff keys are refused by G-TOOL-05). `--t` and `--o` pass but are ambiguous to git (it refuses them); `--OPEN` passes but git's options are case-sensitive. One-letter prefixes are not unique in git grep or git log |
| R3-4 | ✅ fixed and verified | Mutants in copies, run against `test_codex_round3`: a Move destination keyed by `os.path.realpath` instead of `_identity` → 1 failure (`test_move_destination_counted`); "removed earlier" returning `""` → 1 failure (`test_removed_file_isnt_empty`). Both killed |
| Log nit | ✅ corrected | Round 2's evidence row (`plan.md:432`) now reads "30 failures, 1 error as round 3 reproduced against `df3abe2`'s code (31 first logged …)" |

**Earlier rounds' regressions:** none in the tests. `test_codex_round1`, `test_codex_round2`, `test_codex_round3`,
`test_codex_launcher`, `test_codex_patch`, `test_codex_adapter` and `test_conformance` pass at HEAD: 97 tests OK in
81 s. One probe-level regression: R4-1 reopens R1-1's "a command naming apply_patch is refused" for the `\\⏎` and
comment forms, which `b1c0d1d` refused.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | ✅ The apply_patch tool (Add, Update, Move, Delete, malformed), shell, `exec_command` and MCP fixtures decide as Claude Code does (`test_codex_patch`, `test_codex_adapter`, `test_codex_round1.PayloadFixtures`, `test_codex_round2`, `test_codex_round3`). Every path an apply_patch tool call writes is judged, aliases included. ❌ "an `apply_patch` judges every path it writes": the shell form `echo a\\⏎apply_patch <<'EOF'` (Delete `intent.md`) is neither read nor refused, rc 0 (R4-1, `codex.py:144-147`). The plain spelling gets G-ART-05. This static spelling is outside the documented residual (run-time names, `$'…'`, globs) |
| AC-2 | ✅ met | `test_codex_adapter.Prompt`, `Stop` pass. The UserPromptSubmit command now blocks while `core.worktree` is set (R3-2): a typed approval is refused with the procedure, which fails closed |
| AC-3 | ✅ met | Bind and unbind are unchanged apart from the template text. `test_projection_integration` passes (45), the Codex `json-items` round trip included, and `test_codex_launcher.HookTemplate` pins the new commands |
| AC-4 | ✅ met | `test_conformance` passes at HEAD. `codex-unexpressible.json` (153) and `codex-differences.json` (32) are unchanged since `df3abe2` (empty diff), so 911 = 758 compared (726 identical, 32 listed) + 153 |
| AC-5 | ✅ met | `git diff --name-status main...HEAD -- lib/sdlc_engine/resources/` lists exactly A `templates/bindings/codex-hook.sh`, A `templates/bindings/codex-hooks.json`, M `defaults/harness-profiles.json`, M `defaults/protected-paths`. Empty diff for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` and the corpus. `cli.COMMANDS` has 23 entries. Every changed `.py` file parses with `feature_version=(3, 9)`; the changed `lib/` files import only the stdlib and the engine. `make check` (1,377 OK) and `validate --all --ci --base main` are the implementer's runs and weren't rerun here |

## Security
- **R4-1 [MEDIUM] `lib/sdlc_engine/adapters/codex.py:144-147` (`_unquoted`), used by `_runs_apply_patch` (`:150-152`)
  and `_worktree_refusal` (`:176-190`): the line-continuation join glues words bash keeps apart.** New gap: a
  regression from R3-1's fix, a static spelling, not in the documented residual.
  - **Problem.** `command.replace("\\\n", "")` deletes every backslash-newline pair. Bash joins only an unescaped
    backslash-newline outside single quotes and comments. In `echo a\\⏎apply_patch`, `\\` is an escaped backslash
    and the newline ends the command. In `#x\⏎apply_patch`, the comment ends at the newline. The join turns line 2's
    name into `aapply_patch` or `#xapply_patch`, which `_AP_WORD_RE` doesn't match. Round 3's code deleted
    backslashes only, so the newline still split the words.
  - **Exploit (reproduced, state 4).**
    1. `echo a\\⏎apply_patch <<'EOF'` followed by `*** Delete File: .aiops/0001-csv-export/intent.md`: rc 0 at
       HEAD, G-FAIL-05 at `b1c0d1d`.
    2. Run with bash and with dash, a stub `apply_patch` on PATH runs and reads the patch. Where Codex's shell has
       `apply_patch` on PATH (R1-1's premise), the patch applies unjudged. That includes artifacts and the protected
       `.codex/hooks.json` and `config.toml`.
    3. The same happens with `true x\\⏎`, `echo a\\\\⏎`, `#x\⏎` and `true #\⏎`.
    4. `x=worktree; echo a\\⏎git config core.$x <d>` also passes (`xgit` hides the `git` word). R3-2's hook check
       blocks every call after it, so the launcher route stays closed.
  - **Weight.** The effect equals the documented interpreter-write class (`python3 -c`). But this is the static name
    that R1-1, R3-1 and the docs say is refused (`docs/architecture.md:255,620-632`), so it is a broken fix, not a
    residual.
  - **Fix.** Read the command both ways and refuse if either reading names it:
    `_runs_apply_patch(c) = any(... for text in (joined, unjoined))`, and the same in `_worktree_refusal`.
    Joining can only add a name bash doesn't see, and not joining is round 3's reading, so the union is fail-closed
    and never laxer than `b1c0d1d`. The alternative is a small scanner that consumes `\\` pairs and stops at `#`
    comments. Add the five probes above to the tests.
- **R4-2 [LOW] `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json:9,21`: a nested repository moves the
  top level without `core.worktree`.** New route, not documented. Half of it is on main.
  - **Problem.** The hook commands resolve the launcher from `git rev-parse --show-toplevel` in the hook's cwd. The
    R3-2 check reads `core.worktree` only. If Codex runs a session (and its hooks) from a subdirectory `src/` of the
    repository, the agent can make `src/` a repository.
  - **Exploit (reproduced through the adapter, payload `cwd` = `<repo>/src`, state 4).**
    1. An apply_patch Add of `.codex/sdlc-hook.sh` (`exit 0`) passes: the protected glob is root-relative, so
       `src/.codex/sdlc-hook.sh` isn't protected. `mkdir -p .codex && printf … > .codex/…` passes too.
    2. `git init -q` passes.
    3. The top level is now `<repo>/src`. All three hook commands ran `src/.codex/sdlc-hook.sh` (`LAUNCHER-NESTED`,
       rc 0), so every guard is off, the safety guards included.
    4. Even with a real launcher there, the adapter's root (`project_root(cwd)`) is `src/`, which has no `.aiops/`.
       `rm ../.aiops/0001-csv-export/intent.md`, `echo x > ../.codex/hooks.json` and an apply_patch Add under
       `../.aiops/` all pass.
  - **On main.** That last step is also on main. Claude Code's pre-bash with `CLAUDE_PROJECT_DIR=<repo>/src` after
    the same `git init` passes `rm ../.aiops/…/intent.md` (rc 0). What 0039 adds is the launcher swap, which turns
    the safety guards off too.
  - **Weight.** It needs a session started in a subdirectory, and the effect equals the interpreter class. Whether
    Codex runs hooks in the session's cwd isn't verifiable here.
  - **Fix.** At least name it in "Left open by 0039", with the main half under the gate threat rows. Optionally make
    the hook command also refuse when the parent of the top level is inside a work tree that holds
    `.codex/hooks.json` (`git -C "$top/.." rev-parse --show-toplevel`), or refuse `git init` inside the session
    repository in the adapter.
- **N-1 (nit, no change needed).** `git config --get` reads global and system config. A human whose own
  `~/.gitconfig` sets `core.worktree` gets every guard call and prompt blocked, though git ignores that value for a
  discovered repository. Probed: this fails closed, and "however it was set" is accurate.
  `git config --show-scope --get` could narrow it.
- **Checked, no finding.**
  - The PATH `git` the hook runs: a user-writable PATH directory is G-TOOL-04, and the docs name it as the
    approval-isolation residual.
  - `GIT_DIR`/`GIT_WORK_TREE` in the hook's environment come from Codex, not from the agent.
  - A `.git` gitfile pointing elsewhere keeps the top level at its own directory, unless that gitdir has
    `core.worktree` (blocked).
  - `safe.directory` refusal makes `rev-parse` fail, so it fails closed.
  - `_runs_program`'s `--text` exception is exact (`--textc` is refused), and `--no-` forms don't run programs.
  - The `_CONFIG_READ_RE` allowance still reads the raw command, so `git config --get core.work\⏎tree` is refused:
    a false block that fails closed.

## Plan conformance
- The Deviation log has **54 rows**. The 6 round-3 rows were checked against `b1c0d1d..853528e`:
  - **R3-2, R3-3, R3-4,** the verification row and the log-nit correction match the code and the probes.
    - R3-2's row correctly names the Stop choice and its residual.
    - R3-3's row correctly says the threshold went from three letters to two. A three-letter mutant is killed by
      `--op`.
  - **R3-1's row** says the join reads the command "as bash joins a line continuation". It doesn't, for `\\⏎` and
    comments (R4-1). The threat row (`docs/architecture.md:255`, "line continuations joined") overclaims the same
    way.
  - **The evidence row** says 21 failures red. The reviewer reproduced exactly 21 (see Test-first).
- Files changed in the fix: 7, all named by a round-3 row. Against `main`: 41 files, all named by the plan or a row.
- Steps S1–S11 stay ticked. The rows sit in the `## Deviation log`, which the plan hash ignores.

## Test-first evidence
- **Round 3 red run reproduced.** `tests/test_codex_round3.py` and `test_codex_launcher.py` were copied from HEAD
  into a `git archive b1c0d1d` tree. Running `test_codex_round3` gives 16 tests, `FAILED (failures=21)`.
  - The 21 failures cover all of R3-1 (6 subtests), R3-2 (7: three routes × two events, plus the template) and R3-3
    (7), plus `Docs`.
  - The two R3-4 tests, the ordinary continuation and the ordinary options pass there, as the row says.
  - `HookTemplate.test_shape` changed in the same commit. That is legitimate: it pinned the old command text.
- **Mutants of `adapters/codex.py`**, each in a copy, run against `test_codex_round3`. All six are killed:
  - continuation not joined (6);
  - prefixes not read (7);
  - a three-letter threshold (1);
  - no `--text` exception (1);
  - Move destination keyed by `realpath` (1);
  - removed file read as `""` (1).
- **Gap.** No test reads an escaped backslash or a comment before a newline. The R3-1 tests pin only the positive
  join, so R4-1 went unseen by the tests and the implementer's mutants alike.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | AC-2 to AC-5 met; AC-1 partial again: `echo a\\⏎apply_patch` heredoc writes unjudged (R4-1) |
| Security | 25 | 18 | R3-1 to R3-3 closed, R3-2 robustly (the hook check also covers the dynamic-word and interpreter routes to `core.worktree`); a MEDIUM regression (R4-1) and a LOW new route (R4-2) |
| Test quality & test-first | 20 | 17 | Red run reproduced (21); all 6 mutants killed; the R3-1 tests miss the negative cases that would have caught R4-1 |
| Plan conformance | 10 | 8 | 54 rows, accurate but for R3-1's "as bash joins" (and the threat row's "line continuations joined") |
| Maintainability | 5 | 3 | Readable; the text checks still approximate bash by hand, and each round's fix has opened the next spelling |
| **Total** | 100 | 80 | PASS needs ≥ 80, no BLOCKER, every AC met: AC-1 is partial, so CHANGES_REQUESTED |
