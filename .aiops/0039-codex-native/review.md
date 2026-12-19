---
id: 0039
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 2e5debe0b963bce7d042df5b37d0a63b3616a108
score: 91/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 7)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 7, CI fix)

## Summary
Round 7 reviews `2e5debe` against `main`, with `df7b17a..2e5debe` in detail: one commit, the fix for PR #62's CI
failure. The round-6 record is commit `df7b17a` (PASS, 91/100, at `44f96c6`); its whole-intent evidence is carried
forward below, since nothing it rests on changed.

What changed:
- **`tests/test_codex_launcher.py`**: `Launcher.test_signal_blocks` feeds the launcher its `{}` payload from a file
  (`payload.json`, opened in a `with` around `Popen`) instead of writing to `p.stdin` and closing it by hand. On
  Python 3.12, `communicate()` then flushed the closed pipe and raised `ValueError: I/O operation on closed file`
  (CI run 50532497289 at `df7b17a`: 1,389 tests, `errors=1`, this test only).
- **`.aiops/0039-codex-native/plan.md`**: one Deviation-log row (S5) recording that.

**Verdict: PASS, 91/100.** The fix is test-only, sound on 3.12 and 3.14, still catches a launcher without its signal
trap, and its Deviation row is accurate. Round 6's PASS carries to `2e5debe`. R6-1 [NIT] stays deferred to 0042.

## Round 7: CI fix
| Check | Result |
|---|---|
| Scope | `git diff --stat df7b17a..2e5debe`: `tests/test_codex_launcher.py` (+5/−4) and `plan.md` (+1). No engine, launcher, hook template, `resources/`, protected-path or fixture change |
| Same assertion | Unchanged: `os.killpg(p.pid, SIGTERM)` while the fake engine sleeps, then `returncode == 2` and `BLOCKED [G-FAIL-05]` in stderr; `LAUNCHER` is `lib/sdlc_engine/resources/templates/bindings/codex-hook.sh` |
| File-backed stdin | Sound. `Popen` dups the descriptor into the child, so closing the parent's handle at the end of the `with` (before the wait loop and `communicate()`) is safe; `p.stdin` is `None`, so `communicate()` sends nothing and closes nothing on any 3.x. The fake engine still starts before the signal: an instrumented scratch copy printed the log as `'ran pre-tool-use\n'` on 3.12 and 3.14. (`ran` is logged before `sys.stdin.read()`, as before the change; the read now gets EOF at once, as it did from the closed pipe) |
| 3.12.16 | `test_codex_launcher`: 10 tests OK, 3 runs out of 3 (~1 s each) |
| 3.14.6 | `test_codex_launcher`: 10 tests OK, 3 runs out of 3 |
| Red on 3.12 | `df7b17a`'s test in a scratch copy, on 3.12: `FAILED (errors=1)`; on 3.14: OK. Reproduces CI |
| Mutant | Scratch copy of HEAD with the `trap … TERM INT HUP` line deleted from `codex-hook.sh`: `test_signal_blocks` fails on 3.12 and 3.14 (`AssertionError: -15 != 2`). The test still guards the trap |
| Deviation row | S5 row accurate: the change, the cause, the 3.12 reproduction and "no engine or launcher change" all match the diff. It sits in `## Deviation log`, which the plan hash ignores: `bin/sdlc status` shows intent ✓ · spec ✓ · plan ✓, Steps 11/11, 64 rows |
| Full suite on 3.12 | The implementer's log (`test-312.log`): 1,389 tests, 8 failures, all `test_packaging.PackageBuild`, each from `python3.12: No module named build` (the local uv Python lacks `build`/`setuptools`). On CI at `df7b17a` those passed; its only error was this test |
| Lines | One line of `test_codex_launcher.py` passes 120 columns; it predates this commit |

**New finding:** none. **Not verified:** CI at `2e5debe` (not pushed yet: PR #62's head is still `df7b17a`); the
full suite wasn't rerun here (the implementer's 3.12 run and round 6's 3.14 evidence stand).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | The apply_patch tool (Add, Update, Move, Delete, malformed), shell, `exec_command` and MCP fixtures decide as Claude Code does (`test_codex_patch`, `test_codex_adapter`, `test_codex_round1.PayloadFixtures`, `test_codex_round2`-`4`). Shell `apply_patch` forms the adapter can't read are refused, apart from the static spellings "Left open by 0039" names, R5-1 among them. A crash, a missing engine or launcher, a signal (`test_signal_blocks`, re-verified this round on 3.12 and 3.14, mutant killed), a malformed payload or an unknown tool exits 2 |
| AC-2 | ✅ met | `test_codex_adapter.Prompt` and `Stop`. Hook template unchanged since round 5 |
| AC-3 | ✅ met | Bind and unbind code unchanged; round 5's `test_projection_integration` run (45 OK) stands. `test_codex_launcher.HookTemplate` passes at HEAD on 3.12 and 3.14 |
| AC-4 | ✅ met | `test_conformance` (round 6). `tests/fixtures/codex-*.json` unchanged since (153 unexpressible, 32 differences: 911 = 758 compared + 153) |
| AC-5 | ✅ met | `resources/` against main: exactly M `defaults/harness-profiles.json`, M `defaults/protected-paths`, A `templates/bindings/codex-hook.sh`, A `templates/bindings/codex-hooks.json` (round 6; nothing under `resources/` in `df7b17a..2e5debe`). No change to `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` or `guard-corpus.json`. `cli.COMMANDS` has 23 entries; changed `.py` files parse with `feature_version=(3, 9)` |

## Security
- **No new finding in round 7.** The change is test-only; no decision path changed.
- **R6-1 [NIT], deferred to 0042** (maintainer's decision): in "Left open by 0039" (nested-repository entry) and
  plan's first R5 row, the "backquote in the target word" refusal clause is vacuous, because `_COMMAND_SPLIT_RE`
  (`codex.py:209`) splits at every backquote and `$(` before `_repository_targets` sees a word. The same entry's
  "Not seen" list names substituted targets, so nothing is weaker than documented.
- **Carried forward, still open, documented:** R5-1 (mixed continuation, no stronger than `$'\x61pply_patch'`),
  R5-2's forms (no stronger than a repository written file by file), and every round-1 to round-4 residual in
  "Left open by 0039" and the threat-model rows. The local guards are a deterrent; CI's audit is the guarantee.

## Plan conformance
- The Deviation log has **64 rows** (round 6's 63 + S5). The S5 row matches `df7b17a..2e5debe` exactly.
- Steps S1–S11 stay ticked; the plan gate stays open (`bin/sdlc status`, `bin/sdlc validate 0039`).
- Round 6's checks of the 63 earlier rows stand: no file they cover changed.

## Test-first evidence
- **Round 7:** red reproduced (`df7b17a`'s test on 3.12: `errors=1`), green at HEAD on 3.12 and 3.14 (3 runs each);
  the trap-removed launcher mutant fails the test on both.
- **Round 6, carried forward:** HEAD's `test_codex_round4.py` red on `e5ef689`'s code (2 failures); 12 of 12
  mutants of `adapters/codex.py` killed; 115 Codex and conformance tests OK.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | AC-1 to AC-5 met; AC-1 holds with the documented static-spelling residuals |
| Security | 25 | 22 | No new gap; documented residuals as round 6; R6-1 (NIT) deferred to 0042 |
| Test quality & test-first | 20 | 19 | The CI fix runs on 3.12 and 3.14 (no 3.9–3.11 here; file stdin is plain `Popen` use) and kills the trap mutant |
| Plan conformance | 10 | 9 | 64 rows, accurate; R5-2's row still repeats R6-1's clause |
| Maintainability | 5 | 3 | Readable, but the text checks still approximate bash by hand |
| **Total** | 100 | 91 | PASS: ≥ 80, no BLOCKER, every AC met |
