---
id: 0039
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: c6ec9e4f5de9e49259d8485db2da0e748dd0a033
score: 77/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 3)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 3)

## Summary
Round 3 reviews `c6ec9e4` against `main`, with the round-2 fix range `fd7fb21..c6ec9e4` in detail. The round-2
record is commit `fd7fb21` (CHANGES_REQUESTED, 70/100).

How the reviewer worked:
- It used `git archive` copies of HEAD, `df3abe2` and `861f60f` in the scratchpad.
- It ran the adapter as the launcher runs it (`python3 -I`, the agent markers unset) inside `RepoCase` fixtures, from
  scratch test files that were never committed (`test_zz_r3_probes.py`, `test_zz_r3_e2e.py`). Where the adapter
  allowed a command, the e2e probe then ran it with `bash` in the fixture repo and read `git rev-parse --show-toplevel`.
- It ran ten mutants of `adapters/codex.py`, each in a copy.
- It reproduced the round-2 probes and attacked the fixes. It didn't rely on commit messages or Deviation rows.
- No live Codex CLI was run. Where a finding depends on Codex's behaviour, it uses the adapter's own model of Codex
  (operations applied in order) and bash's documented parsing.

What the fix pass got right:
- **R2-1 (HIGH) is fixed in both layers.**
  - The canonical duplicate check refuses every alias tried (G-FAIL-02).
  - With that check mocked off, the sequential reading still blocks round 2's `plan.md` attack (G-GATE-04).
- **R2-2's named forms are refused**, and the docs now say what isn't seen.
- **R2-3 and R2-4 are fixed** for the forms the maintainer named.
- **Round 1's fixes hold.** The red counts reproduce. All constraints hold: 4 `resources/` files, protected paths
  untouched, 23 commands, Python 3.9 parse, conformance lists unchanged (153 and 32).

Two static routes reopen what rounds 1 and 2 closed:
- **R3-1 (MEDIUM).** A backslash-newline (bash's line continuation) inside the name hides it from both text checks.
  `apply_\⏎patch <<'EOF'` with a Delete of `intent.md` passes unjudged (rc 0). `git config core.work\⏎tree <dir>`
  passes too, and run end to end it moved `git rev-parse --show-toplevel` to the agent's directory.
- **R3-2 (MEDIUM).** Re-initializing the repository moves `core.worktree` without naming it:
  - `git init --separate-git-dir=<d> .`, then `printf '[core]\n\tworktree = <evil>\n' >> <d>/config`;
  - or `git config extensions.worktreeConfig true`, then `git init --template=<t> .` with a `<t>/config.worktree`.

  Every step passes. Run end to end, each moved the top level the Codex hooks find their launcher in.
  `--template` also plants `.git/hooks/*`, a G-TOOL-03 bypass that main has as well.

**Verdict: CHANGES_REQUESTED, 77/100.** There is no HIGH finding left. The two MEDIUMs are the same class as R2-2,
and the docs' claim ("a command naming it is refused") doesn't hold for R3-1. AC-1 is partial for the shell
`apply_patch` form. Both fixes are small. R3-2's robust fix, a `core.worktree` check in the hook command itself,
would also close the documented dynamic-word and interpreter routes to the same effect.

## Round-2 findings
| Id | Status | Evidence (round-3 probe, at `c6ec9e4`) |
|---|---|---|
| R2-1 | ✅ fixed and verified, both layers | **(a) Duplicates.** These all get G-FAIL-02: the symlink alias `l/plan.md`, the absolute path, `src/../…/plan.md`, `l/../0001-csv-export/plan.md`, a hard link (`test_hard_link_alias`), an Add through a linked parent then the plain path, a dangling link (`Add zz/f`, then `Add dang/f`, `dang`→`zz`), a Move onto a later op's path, a Move onto its own source (`src/a.txt`, `./src/a.txt`), and a Delete then Add. On Linux `src/C.txt` and `src/c.txt` are two files (rc 0, correct). A Move onto a file link to `plan.md` gets G-ART-03, and an Update of that link gets G-FAIL-02 (not a regular file). **(b) Sequential reading,** with `codex._identity` mocked off. Round 2's attack through `l/plan.md` and through the absolute path gets **G-GATE-04**. Delete then Update (absolute spelling) gets G-FAIL-02 ("removed earlier"). Changing `approved-by` and restoring it in op2 is blocked at op1 (G-GATE-04). Add then Update and Move then Update-of-the-destination apply on the in-memory text (rc 0, correct). No op can create or replace a link or a directory that a later op resolves through: Add refuses an existing path, and Update/Delete refuse a link. So the `state` keys (real paths at judgment time) stay what Codex writes. Judging each Write as the cumulative text against the disk is sound in every order tried, and stricter than Codex for an intermediate change that a later op reverts |
| R2-2 | ⚠️ fixed for the named forms; R3-1, R3-2 | **Refused** (G-FAIL-05): `x=worktree; git config core.$x`, `` core.`echo worktree` ``, `core.$'\x77'orktree`, `core.worktre{e,}`, `core.worktre?`, `"core.$(echo worktree)"`, `GIT_CONFIG_KEY_0=core.$k`, `--config-env=core.$k=V`, `-f $f core.$x`, `core.WorkTree`, `--unset core.worktree`. **Other guards refuse:** `git config -e`, `--edit`, `edit`, `GIT_EDITOR='cp …' git config --edit`, `include.path`, `includeIf.*` (G-TOOL-05); `cp`/`>>` into `.git/config`, `mv .git` (G-TOOL-03); an apply_patch of `.git/config` (G-FILE-04); `GIT_CONFIG_PARAMETERS=…` (G-FILE-06). **Passes:** `git -c core.editor="$EDITOR" …` (correct); `k=core.work; git config ${k}tree`, `k=core; t=tree; … $k.work$t`, `G=gi; ${G}t config core.$x` and `printf … \| xargs -I{} git config {}`, the documented dynamic-word class; and the static R3-1 and R3-2 routes, not documented. The threat row, "Left open by 0039" (`docs/architecture.md:632-637`) and the corrected R1-4/R2-2 rows state the dynamic split honestly, but "a command naming it is refused" is false for R3-1 |
| R2-3 | ✅ fixed for the named options; R3-3 | Refused: `git grep -Oapply_patch`, `-iOapply_patch`, `-O apply_patch`, `--open-files-in-pager=…`, `rg --pre`, `--hostname-bin=…`, `git log --ext-diff`, `--textconv`, `git -c diff.x.textconv=apply_patch log -p`, `GIT_EXTERNAL_DIFF=apply_patch git log -p`. ripgrep 15.1 refuses abbreviated flags, and `git log --ext-dif` is "unrecognized argument". **Passes:** git grep's parse-options abbreviations `--open=apply_patch` and `--open-files=apply_patch` (git ran `--open-files=echo` here and printed the file name: R3-3). `$'\x61pply_patch'` and `appl?_patch` are named in the docs (`Docs::test_named`) |
| R2-4 | ✅ fixed and verified | Pass (rc 0): `cat docs/apply_patch.md`, `pytest tests/test_apply_patch.py`, `grep -c apply_patch README.md && echo ok`, `git config --get core.worktree`, `git config core.worktree`, `git config --worktree core.worktree`, `git log --grep=apply_patch`. Refused: `grep … \| sh`, `grep … > out`, `xargs apply_patch`, `sh -c 'apply_patch …'`, `x=apply_patch; $x`, `./apply_patch`, `bin/apply_patch`, `~/apply_patch`, `. ./apply_patch`, `source apply_patch`, `exec`, `command`, `nice`, `time`, `{ …; }`, `PATH=/x applyPatch`, `echo x && apply_patch`, `echo x \|& apply_patch`, `… & apply_patch`, `… \|\| apply_patch`, a newline, CRLF; `find -exec apply_patch` (G-ART-04), `env apply_patch` (G-ENV-03). A heredoc with a tab after the name is read as a patch (G-ART-05). `git config --get core.worktree #` and `… && git config core.bare true` are refused, stricter than needed. False blocks that remain (documented: "no pipe, redirect"): `grep apply_patch README.md 2>/dev/null`, `rg apply_patch \| wc -l`, `pytest -k apply_patch`, `ls apply_patch`. Not bypasses: `apply_patch/` (bash can't run a directory), `apply_patc[h]` and `apply_patch*` (the documented glob class) |
| Log nit | ✅ reconciled (R1); R2's count differs by one | Round 1's file against `861f60f`'s code: `FAILED (failures=41, errors=4)`, which matches the corrected row. Round 2's file against `df3abe2`'s code: `FAILED (failures=30, errors=1)`; the row says 31 and 1, measured before "two expectations were then corrected", the same draft-versus-committed gap as round 1 |

**Round-1 regressions:** none. `test_codex_round1` (19), `test_codex_patch`, `test_codex_adapter`,
`test_codex_round2` and `test_conformance` pass at HEAD: 71 tests OK in 81 s. The round-1 probes rerun above, the
`workdir` link and `.codex/config.toml` cases among them, decide as in round 2. R3-1 is a new spelling, not a
regression: by code reading, `861f60f` and `df3abe2` miss it too (`_unquoted` never joined a line continuation).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | ✅ The apply_patch tool (Add, Update, Move, Delete, malformed), shell, `exec_command` and MCP fixtures decide as Claude Code does (`test_codex_patch`, `test_codex_adapter`, `test_codex_round1.PayloadFixtures`, `test_codex_round2`). Every path an apply_patch tool call writes is judged, aliases included (R2-1 above). ❌ "an `apply_patch` judges every path it writes": the shell form `apply_\⏎patch <<'EOF'` (Delete `intent.md`) is neither read nor refused, rc 0 (R3-1, `codex.py:140-147`). The plain spelling gets G-ART-05. Unlike `$'\x61pply_patch'`, this static spelling is not in the documented residual |
| AC-2 | ✅ met | Unchanged since round 1 (`test_codex_adapter.Prompt`, `Stop`, passing) |
| AC-3 | ✅ met | No bind/projection code changed since round 2 (`git diff fd7fb21..c6ec9e4` touches only `codex.py`, docs, plan and the new test). Round 2's evidence stands |
| AC-4 | ✅ met | `test_conformance` passes at HEAD. `codex-unexpressible.json` (153) and `codex-differences.json` (32) are unchanged since `df3abe2` (empty diff), so 911 = 758 compared (726 identical, 32 listed) + 153 |
| AC-5 | ✅ met | `git diff --name-status main...HEAD -- lib/sdlc_engine/resources/` lists exactly A `templates/bindings/codex-hook.sh`, A `templates/bindings/codex-hooks.json`, M `defaults/harness-profiles.json`, M `defaults/protected-paths`; the two `protected-paths` copies are byte-identical (`cmp`). Empty diff for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` and the corpus. `cli.COMMANDS` has 23 entries. All 15 changed `.py` files parse with `feature_version=(3, 9)`; `codex.py` imports only the stdlib. The README and CHANGELOG statements are unchanged since round 2. `make check` (1,361 OK) and `validate --all --ci --base main` are the implementer's runs and weren't rerun here |

## Security
- **R3-1 [MEDIUM] `lib/sdlc_engine/adapters/codex.py:140-147,158-171`, `docs/architecture.md:620-637`: a line
  continuation hides `apply_patch` and `core.worktree` from both text checks.** New gap: it's a static spelling,
  not in the documented residual.
  - **Problem.** `_unquoted` deletes quotes and backslashes but leaves the newline of a backslash-newline. Bash
    removes the pair outside single quotes and joins the word. `_WORD_SPLIT_RE` then splits `apply_⏎patch` into
    `apply_` and `patch`, and `core.work⏎tree` no longer matches `_WORKTREE_RE`. The gate guard doesn't judge what a
    program writes from its heredoc.
  - **Exploit (reproduced, `test_zz_r3_e2e.py`, state 4).**
    1. `apply_\⏎patch <<'EOF'` followed by `*** Delete File: .aiops/0001-csv-export/intent.md`: rc 0. The same
       patch with the plain name gets G-ART-05. Where Codex's shell has `apply_patch` on PATH (the premise of R1-1),
       bash runs it.
    2. `git config core.work\⏎tree <evil>`: rc 0. Run, `git rev-parse --show-toplevel` printed `<evil>`. With round
       2's allowed launcher write (`<evil>/.codex/sdlc-hook.sh`, `exit 0`), every later Codex hook runs the agent's
       launcher.
    3. `appl\⏎y_patch < p` passes the same way.
  - **Fix.** In `_unquoted`, delete `\⏎` (and `\` CR LF) before the other removals. Deleting it inside single quotes
    too only adds blocks. Add the three probes to `test_codex_round2` (or a round-3 file).
- **R3-2 [MEDIUM] `lib/sdlc_engine/adapters/codex.py:158-171`,
  `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json:9,21,33`: re-initializing the repository moves
  `core.worktree` without naming it.** New gap. The effect (the agent's launcher runs) equals the documented
  dynamic-word and `python3 -c` routes, but these forms are static and not named.
  - **Problem.** The refusal reads `git config` keys only. `git init` in an existing repository is allowed by every
    guard: the gate guard reads `--separate-git-dir` and `--template` only as `git clone` value options
    (`guards/commands.py:367-389`).
  - **Exploit (reproduced end to end in a gated fixture, state 4, each step rc 0 and then run).**
    1. Route A:
       - `git init -q --separate-git-dir=<d> .` moves `.git/` out of the repo, leaving a gitfile;
       - `mkdir -p <evil>/.codex && printf 'exit 0\n' > <evil>/.codex/sdlc-hook.sh`;
       - `printf '[core]\n\tworktree = <evil>\n' >> <d>/config`, which holds no `core.worktree` text and no `git`
         word.

       After it, `git rev-parse --show-toplevel` printed `<evil>`.
    2. Route B:
       - `printf '[core]\n\tworktree = <evil>\n' > <t>/config.worktree`;
       - `git config extensions.worktreeConfig true`;
       - `git init -q --template=<t> .`.

       After it, the top level was `<evil>`, and `<t>/hooks/post-checkout` had been copied into `.git/hooks/`.
    3. The `.git/hooks` copy is a G-TOOL-03 bypass that main's gate guard has too (Claude Code included): a hook
       the human's next `git checkout`/`commit` runs. That is outside 0039's scope; record it as a known gap.
  - **Fix.**
    - Robust: in `codex-hooks.json` (an approved `resources/` file), refuse before `sh` runs when the repository has
      a `core.worktree`, e.g. `[ -z "$(git config --get core.worktree)" ] || exit 2`. This reads the effective
      config (a gitfile's directory and `config.worktree` included) and closes R1-4's whole class, R3-1's,
      `k=core.work; …${k}tree` and `python3 -c` included. Then the text refusal becomes defense in depth.
    - At least: refuse `git init` (and `git config extensions.worktreeConfig`) in the adapter, document the routes
      in "Left open by 0039", and add both to the tests.
- **R3-3 [LOW] `lib/sdlc_engine/adapters/codex.py:63-64`: git grep's abbreviated `--open`/`--open-files` run a
  program.** Within the documented class (a program run by another program, `python3 -c`).
  - **Problem.** `_RUNS_RE` matches full option names. git's parse-options accepts any unique prefix:
    `git grep --open=apply_patch -e x` and `--open-files=apply_patch` pass (rc 0), and git ran `--open-files=echo`
    with the matched file's name. ripgrep 15.1 and `git log` refuse abbreviations, so only git grep is affected.
  - **Fix.** Match `--open[-a-z]*` (and `--pre`, `--hostname-bin` and `--textconv` by prefix), or drop `git grep`
    from the exemption. Name it in the R2-3 row.
- **R3-4 [LOW] tests: two mutants survive.**
  - Replacing `_identity(dest, …)` on a Move destination with `os.path.realpath(dest)` passes all tests. The
    sequential layer still refuses the alias this would let through, so it is not exploitable, but the destination
    check isn't pinned alone.
  - Returning `""` for a file "removed earlier in the patch" passes too, masked by the duplicate check.
  - **Fix.** Add a Move-destination alias case (`move="<abs>/src/b.txt"`, then Update `src/b.txt`) that asserts
    "same file", and a mocked-identity Delete-then-Update case.
- **Checked, no finding.**
  - Case variants on Linux (distinct files), hard links, dangling links, link loops (not a regular file), and Move
    onto a file link (judged as a Write of `plan.md`, G-ART-03).
  - The `_CONFIG_READ_RE` allowance is anchored on the raw command (`\s*\Z`), so nothing can follow the read.
  - Transient settings (`-c`, `GIT_CONFIG_*`, `GIT_WORK_TREE=`) can't move the hooks' top level. Refusing them is
    stricter than needed and harmless.
  - A global `core.worktree` (`~/.gitconfig`, also G-TOOL-04) is ignored by git for a discovered repository
    (checked: the top level is unchanged).
  - `_identity`'s `stat` adds no unbounded work. The deadline is read before every operation as before.

## Plan conformance
- The Deviation log has **48 rows**. The 6 round-2 rows were checked against `fd7fb21..c6ec9e4`:
  - **R2-1, R2-4** and the verification row match the code and the probes.
  - **R2-2's row** is honest about the dynamic split, but like the threat row it implies that any command naming the
    key is refused. R3-1 and R3-2 show otherwise.
  - **R2-3's row** lists full option names only (R3-3).
  - **The evidence row** says the test file ran red with 31 failures and 1 error. The reviewer reproduced 30 and 1
    (see Test-first). Its mutant list was not rerun one for one. The reviewer's own mutants are below.
  - The corrected round-1 evidence row (41/4) matches the reviewer's rerun.
- Files changed in the fix: 4, all named by a round-2 row. Against `main`: 40 files, all named by the plan or a row.
- Steps S1–S11 stay ticked. The rows sit in the `## Deviation log`, which the plan hash ignores.

## Test-first evidence
- **Round 2 red run reproduced.** `tests/test_codex_round2.py` copied into a `git archive df3abe2` tree runs 15
  tests: `FAILED (failures=30, errors=1)`. Every R2 class fails red. The row's 31 is one more, which fits its note
  that two expectations were corrected after the red run.
- **Round 1 red run reproduced.** `tests/test_codex_round1.py` (with the two payload fixtures) against `861f60f`'s
  code: `FAILED (failures=41, errors=4)`, which matches the corrected row.
- **Mutants of `adapters/codex.py`**, each in a copy, run against `test_codex_round2`, `test_codex_round1` and
  `test_codex_patch`:
  - killed:
    - no inode key (1);
    - no sequential `state` (1);
    - `_RUNS_RE` without `-…O` (2);
    - every `core.worktree` command read as a read (11);
    - `_AP_WORD_RE` without the path prefix (2);
    - `_BUILT_RE` without glob characters (1);
    - a pipe counted as a search (2);
    - the `GIT_CONFIG_KEY_*` value unread (1);
  - **survived:** no identity check on a Move destination, and "removed earlier" returning `""` (R3-4).
- **Gaps.** Nothing tests a line continuation (R3-1), `git init` (R3-2) or an abbreviated git grep option (R3-3).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | AC-2 to AC-5 met; AC-1 partial: the static `apply_\⏎patch` heredoc writes unjudged (R3-1) |
| Security | 25 | 16 | R2-1's HIGH is closed in both layers; R2-2 to R2-4 fixed for their forms; two new MEDIUMs (R3-1, R3-2) reopen the launcher-root and shell-patch routes statically; two LOWs |
| Test quality & test-first | 20 | 17 | Both red runs reproduced (41/4, 30/1); 8 of 10 mutants killed; R3-1 to R3-3 untested |
| Plan conformance | 10 | 7 | 48 rows, accurate as to the code; the R2-2 and R2-3 rows (and the threat row) overstate the refusal; red count off by one |
| Maintainability | 5 | 3 | Readable, but the text refusals now hold nine regexes that track bash by hand; the hook-command check would replace much of `_worktree_refusal` |
| **Total** | 100 | 77 | PASS needs ≥ 80, no BLOCKER, every AC met |
