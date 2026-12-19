---
id: 0039
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 44f96c681ae00263c68c8cfa1004805157139fee
score: 91/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 6)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 6, final)

## Summary
Round 6 reviews `44f96c6` against `main`, with the round-5 fix range `e5ef689..44f96c6` in detail. The round-5
record is commit `e5ef689` (PASS, 88/100, at `43071be`), whose whole-intent evidence is carried forward below
where the fix pass left it true.

How the reviewer worked:
- `git archive` copies of HEAD and `e5ef689` in the scratchpad (`review6/head`, `review6/base`).
- The adapter was run inside the `RepoCase` fixtures (`_Outside` from `tests/test_codex_round4.py`), from a scratch
  test file that was never committed (`test_zz_r6.py`): 49 shell probes for the docs' "refused" and "not seen"
  claims, R5-1's two forms and the `--separate-git-dir` side note.
- Twelve mutants of `adapters/codex.py` (round 5's eleven plus `--ref-format` dropped), each in a copy, against
  `test_codex_round4`.
- HEAD's `test_codex_round4.py` run on `e5ef689`'s code, for the red run.
- No live Codex CLI was run, and `make check` wasn't rerun (the implementer's run: 1,389 OK).

What the fix pass did:
- **R5-2's docs overclaim is corrected.** "Left open by 0039" now says what `_repository_targets` reads and lists
  what it misses; every claim checked against the code and the adapter holds, apart from a vacuous clause (R6-1).
- **R5-1 and the `--separate-git-dir=src/g .` side note are documented**, as decided (documentation only; both
  still rc 0, as the docs say).
- **`--ref-format` is in `_CLONE_VALUE_OPTIONS`**, and the clone probe from round 5 is now refused.
- **R5-3 is fixed.** The six `NestedRepositoryReading` tests kill all five round-5 survivors and the
  `--ref-format` mutant; all twelve mutants are now killed.
- **Nit fixed.** No line of the 0039 entries passes 120 columns.

**Verdict: PASS, 91/100.** Every round-5 item is closed as the maintainer decided, every AC is met, every boundary
holds, and the only new finding is a docs-precision NIT. The remaining gaps (R5-1, R5-2's forms) are documented
residuals, each no worse than the "repository written file by file" or `$'\x61pply_patch'` routes already listed.
The local guards are a deterrent; CI's audit stays the guarantee.

## Round-5 findings
| Id | Status | Evidence (round-6 probe, at `44f96c6`) |
|---|---|---|
| R5-1 (LOW) | ✅ documented, as decided (still open) | `docs/architecture.md`, apply_patch entry: "Not seen: a line that holds both, where only the real continuation joins (`echo a\\⏎apply_\⏎patch`, `#x\⏎apply_\⏎patch`; round 5, R5-1)". Probe: both forms with a Delete of `intent.md` rc 0, as documented. `Docs.test_named` pins the phrase |
| R5-2 (LOW) | ✅ docs corrected, `--ref-format` added; forms stay residual, as decided | Every "refused" claim reproduced (rc 2, G-FAIL-05): `cd src && git init`, `pushd src; git init`, `popd; git init x`, `git -C src init`, `--git-dir=src/.git init`, `--work-tree=src init`, `git init $D`, `sr*`, `sr?`, `sr[c]`, `{src,x}`, and each listed wrapper tried (`env`, `nice`, `timeout 5`, `stdbuf -o0`, `sh`, `eval`, `builtin`, `chrt 1`, `xargs -n 1`, `xargs -I{}`); the wrapper list in the docs equals `_WRAPPERS` (`codex.py:210-211`). Every "not seen" claim reproduced (rc 0): `if …`, `{ …; }`, `! …`, `do …`, `exec -a x`, `timeout -s KILL 5`, `doas`, `find -exec`, `xargs -a f`, `GIT_DIR=src/.git git init`, `export GIT_DIR=…; git init`, `GIT_WORK_TREE=src git init`, `git --git-dir src/.git init`, `--work-tree src init`, `` git init `echo src` ``, `git init $(echo src)`, an unknown clone value option. The docs no longer say `--git-dir <d>`, `$(…)` or a backquote target is refused in general (but see R6-1). `git clone --ref-format files <out>/r src` and `--ref-format=files` now G-FAIL-05 |
| R5-3 (LOW) | ✅ fixed | `NestedRepositoryReading` (6 tests). Mutants in a copy, all killed: root refused (4 failures, `test_root_allowed`), no `os.sep` (1, sibling), `--` ignored (1), no value skip (2), init's first argument (1), `--ref-format` dropped (1). Round 5's six killed mutants stay killed (joined only 6, as written only 1, `cd` not read 1, clone default 2, no wrappers 2, nested off 25) |
| Nit | ✅ fixed | Lines 629/631 rewrapped. The 70 lines of the "Left open by 0039" bullet are all ≤ 120 columns. The file's other long lines: main's 42, plus 3 threat-model table rows added by 0039 (tables, exempt) |
| Side note | ✅ documented | "Found in round 5, outside 0039 (decided the same way on main): `git init --separate-git-dir=src/g .` …". Probe: rc 0, as stated. `Docs.test_named` pins the phrase |

**Earlier rounds' regressions:** none. `test_codex_round1` to `round4`, `test_codex_patch`, `test_codex_adapter`,
`test_codex_launcher`, `test_codex_protection` and `test_conformance` at HEAD: 115 tests OK in 97 s (round 5: 109;
the six new tests account for the difference). The only `codex.py` change is the one tuple entry.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | The apply_patch tool (Add, Update, Move, Delete, malformed), shell, `exec_command` and MCP fixtures decide as Claude Code does (`test_codex_patch`, `test_codex_adapter`, `test_codex_round1.PayloadFixtures`, `test_codex_round2`-`4`, all passing at HEAD). Every path an apply_patch tool call writes is judged. Shell `apply_patch` forms the adapter can't read are refused, apart from the static spellings "Left open by 0039" names, R5-1 now among them. A crash, a missing engine or launcher, a malformed payload or an unknown tool exits 2 (`test_codex_launcher`, `test_codex_round1`) |
| AC-2 | ✅ met | `test_codex_adapter.Prompt` and `Stop` pass. Hook template unchanged in `e5ef689..44f96c6` |
| AC-3 | ✅ met | Bind and unbind code unchanged in this round; round 5's `test_projection_integration` run (45 OK) stands. `test_codex_launcher.HookTemplate` passes at HEAD |
| AC-4 | ✅ met | `test_conformance` passes. `tests/fixtures/codex-*.json` have an empty diff in `e5ef689..44f96c6` (153 unexpressible, 32 differences: 911 = 758 compared + 153) |
| AC-5 | ✅ met | `git diff --name-status main -- lib/sdlc_engine/resources/` lists exactly M `defaults/harness-profiles.json`, M `defaults/protected-paths`, A `templates/bindings/codex-hook.sh`, A `templates/bindings/codex-hooks.json`. Empty diff against main for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` and `guard-corpus.json`. `cli.COMMANDS` has 23 entries. Every `.py` file changed against main parses with `feature_version=(3, 9)` |

## Security
- **R6-1 [NIT] `docs/architecture.md` ("Left open by 0039", nested-repository entry) and plan's first R5 row: the
  "backquote in the target word" refusal clause is vacuous.** Documented residual, not a new gap.
  - `_COMMAND_SPLIT_RE` (`codex.py:209`) splits at every backquote and `$(` before `_repository_targets` sees a
    word, so the `` ` `` in `re.search(r"[$`*?\[{]", target)` (`:261`) is never reached. A `$(…)` target is cut
    off the same way.
  - Probes: `` git init src/`x` `` is refused only because `src/` is inside; ``git init ../`echo zz` ``,
    `` git init "`echo src`" `` and ``git init .`echo /src` `` pass (rc 0).
  - The same entry's "Not seen" list names "a target produced by a substitution", with both examples, so a reader
    who reads the whole entry isn't misled. Nothing is weaker than documented.
  - Also underclaimed (stricter, not a risk): "`xargs` with options" is listed as not seen, but `xargs -n 1 git
    init src` and `xargs -I{} git init {}` are refused; only options with a non-numeric value (`xargs -a f`) slip.
  - **Fix (optional):** drop "backquote" from the refused clause, or check the target before splitting (round 5's
    suggestion).
- **Carried forward, still open, documented:** R5-1 (mixed continuation, no stronger than `$'\x61pply_patch'`),
  R5-2's forms (no stronger than a repository written file by file), and every round-1 to round-4 residual in
  "Left open by 0039" and the threat-model rows.
- **Checked, no finding:** the `_Outside` refactor moves only `setUp` (no test removed: 6 → 12 tests, the six
  originals unchanged); `_Outside` holds no test method, so it adds no test run. `test_root_allowed` checks the
  `cd` spelling as refused, consistent with `test_refused`. The `--ref-format` tuple entry can only add refusals.

## Plan conformance
- The Deviation log has **63 rows** (58 + 5 R5 rows). The R5 rows match `e5ef689..44f96c6`:
  - R5-2's row: the docs change and `--ref-format`, as in the diff. It repeats the docs' "a `$`, backquote or glob
    in the target word" (R6-1).
  - R5-1's row: the "Not seen" addition, the side note and the rewrapped lines, as in the diff.
  - R5-3's row: the six tests and `_Outside`, as in the diff.
  - Evidence row: reproduced. HEAD's `test_codex_round4.py` on `e5ef689`'s code fails exactly `test_ref_format_value`
    and `Docs.test_named` (2 failures); the five behaviour tests pass there. The six listed mutants are caught with
    the stated counts.
  - Verification row (`make check` 1,389 OK, `validate --all --ci --base main`): the implementer's run, not rerun.
- Files changed in the fix: 4 (`codex.py`, `test_codex_round4.py`, `docs/architecture.md`, `plan.md`), each named
  by an R5 row. Steps S1–S11 stay ticked; the rows sit in the `## Deviation log`, which the plan hash ignores.

## Test-first evidence
- **Red run reproduced:** 12 tests, `FAILED (failures=2)` on `e5ef689`'s code (`--ref-format`, docs), green at
  HEAD. The five behaviour tests pin existing code, so their red evidence is the mutants, as the row says.
- **Mutants of `adapters/codex.py`:** 12 of 12 killed against `test_codex_round4` (round 5: 6 of 11).
- **Regression suites:** 115 tests OK at HEAD.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | AC-1 to AC-5 met; AC-1 holds with the documented static-spelling residuals, R5-1 now listed |
| Security | 25 | 22 | No new gap; R5-1 and R5-2's forms are now accurately documented residuals; one vacuous docs clause (R6-1, NIT) |
| Test quality & test-first | 20 | 19 | Red run reproduced; all 12 mutants killed; the allowances are now pinned |
| Plan conformance | 10 | 9 | 63 rows, accurate; R5-2's row repeats R6-1's clause |
| Maintainability | 5 | 3 | Readable, but the text checks still approximate bash by hand; a shared word scanner would end the spelling rounds |
| **Total** | 100 | 91 | PASS: ≥ 80, no BLOCKER, every AC met |
