---
id: 0053
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: bac56885e349a2ab9b3ca8ba33bd44b807afdded
score: 88/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-30
---

# Review: Run every launcher on the engine the human bound (ADR 0010 F2b)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 9, at `bac5688`: **PASS**, 88/100. No BLOCKER, CRITICAL, HIGH or MAJOR finding. Security is a PASS (22/25), the
code reviewer calls every AC met, and the verifier, which first held back for a live Codex `/hooks` review and a pipx
install, verified all five once it had that evidence. Round 1 (`7eef06b`, 76, CHANGES_REQUESTED) and rounds 2 to 8
each found something to fix; every fix is in the history with its `Red:` test and a Deviation log row, except the
documented gaps.

The full suite has 18 failures on this machine, the same 18 as `main` (13 `test_packaging.PackageBuild`, no `build`
module; 5 `test_smoke_install.SmokeScript`, no `ensurepip`). **CI must show them green.** The verifier's run also had
`test_core.Prescan.test_check_bash_growth_is_linear`, which passed 5 of 5 alone on both trees; the author's run at the
same commit had the 18 only.

**The human accepts or rejects at the merge:** the five items under Plan conformance.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_launcher_constants.py:91`, `:98` (planted `python3`, working-tree `lib/`, `ZOUJ_SDLC_LIB`, `PYTHONPATH`), `:139`, `:244`, `:267`; `tests/test_bind_engine.py:97`, `:515`. By hand: a real `uv tool install` on both launchers (constants, planted `python3` never run, engine removed: G-FAIL-04), a real pipx engine through Codex's (pr.md) |
| AC-2 | ✅ met | `tests/test_bind_engine.py:194`, `:587`; `tests/test_engine_record.py:681` (unpatched); `tests/test_engine_location.py:314`, `:398`, `:183`, `:496`. The verifier's own uv engine under `/tmp`: G-FAIL-07, nothing written |
| AC-3 | ✅ met | `tests/test_bind_engine.py:149`, `:164`, `:474`, `:503`; `tests/test_engine_record.py` `Writer`, `Prune`, `Repair`; `tests/test_home_isolation.py:87`; `tests/test_zz_real_record.py` |
| AC-4 | ✅ met | `tests/test_human_only_0053.py:100`, `:108`, `:115`; `tests/test_bind_engine.py:255`, `:276`, `:335`, `:349`; `tests/test_launcher_constants.py:345`, `:353`. Codex 0.179.0 and 0.180.0, scratch settings: hooks `trusted`, then `modified` after a re-point, and the start screen says "Hooks need review. 3 hooks are new or changed". **Against it:** in the by-hand run the human saw no such notice at the second start (below) |
| AC-5 | ✅ met | `tests/test_fallback_warning.py:93`, `:185`, `:254` (the real 0.7.4 launchers); `tests/test_launcher_constants.py:471`; `tests/test_bind_engine.py:601`, `:615`, `:691`. A missing `/usr/bin/python3` is simulated |

**The unexplained observation (AC-4).** After re-pointing a test repo from the uv to the pipx engine, the human saw
nothing about hooks when Codex started. The approvals Codex had stored match the uv-bound hooks and none of the
pipx-bound ones, so the changed hooks weren't approved. Two scratch captures and the verifier's own rerun show the
notice; it appears after the normal start screen. Codex was updating itself from 0.179.0 to 0.180.0 at that time. The
cause isn't known. One more re-point in a bound repo would settle it.

## Security
22/25. By reading; no exploit was run end to end.
- **[MEDIUM, also on `main`]** `guards/human_only.py:21`, `guards/commands.py:540`: under Codex nothing refuses the
  agent's own `sdlc unbind codex`, which removes the guards for later sessions. The threat model's row "turns Codex's
  guards off (0039)" says it is refused, which holds only under an agent marker. Since 0053 the removed files are
  git-ignored, so `git status` shows only the guidance, install-state and `.gitignore` changes → first follow-up:
  refuse it in the adapters, correct the row.
- **[LOW]** `engine_roots.py:295`, `engine_record.py:385`: for an engine bound from an unpacked source tree without
  `.git`, a session judged by another engine protects its `lib/` but not its `bin/sdlc`, which the printed commands
  name → protect it too.
- **[LOW]** `lifecycle.py` `_launcher_row`: a repository that commits its own launcher and a matching local ledger
  gets a tick from `sdlc doctor` → fail the row when git tracks these files.
- **[LOW]** `engine_record.py:595` `_salvage`: lines kept from a record that others could write count as recorded →
  require `record` again for them.
- All twelve spec flags are mitigated, or accepted and documented in architecture.md's "Left open by 0053". No new
  dependency, workflow or secret; machine paths stay out of git.

## Findings (code reviewer)
All MINOR, left for a follow-up:
- `guards/human_only.py:65`: `env $'ZOUJ_SDLC_LIB=/x' make` and a name split by a line continuation escape G-ENV-06.
  The value reaches that command only, not the hooks.
- `guards/human_only.py:69`: G-ENV-06 refuses text such as `git commit -m "docs: read ZOUJ_SDLC_LIB from …"`;
  architecture.md's "reading or searching for the names passes" is too broad.
- `projections.py:120`: `_refuse` picks the ledger's name by replacing a phrase of the message → pass it in.
- `guards/git_ops.py:1498-1723`: the hook files' git protection is dense, driven by option regexes, and was fixed in
  rounds 2 to 7 → a module and an option table of its own. `git clean -e` is refused though it is safe (documented).
- `resources/hooks/*.sh`: eight comment lines run past 120 columns (round 7).

## Plan conformance
S1 to S22 match the diff, and no unlogged deviation was found. **For the human to accept explicitly at the merge:**
1. The git protection of the hook files (G-FILE-05, G-FILE-03; about 220 lines) is outside the approved spec, whose
   R-22 says "No other change".
2. `G-FAIL-07` also blocks a Claude Code session whose project holds the installed plugin, such as `~/.claude`. That
   worked on 0.7.4.
3. The run-time check also judges the interpreter as written and its prefixes (contract 7 names the resolved one), and
   `record` is asked for more often than contract 6 says, also when `$HOME` isn't the account's own.
4. The fallback warning reaches a pre-0.8 OpenCode plugin's human only on a block or at the idle check, and
   `session-start` doesn't give it.
5. An agent's `git pull` on `main` isn't inspected and can delete the hook files (documented).

Already decided by the human on 2026-12-29: the pyenv and Homebrew exception, with its trade-off on a shared Mac.

## Test-first evidence
S1 to S21 each carry a `Red:` line with a concrete failure, and so do the review fixes that change behaviour. S11 and
S18 took theirs afterwards, on an export of the previous commit, and `1b258ae` was committed with one test red (fixed
in `a325d29`); all are logged. The round-7 verifier broke seven behaviours one at a time and the tests caught each.

## Not proven
- That Codex skips unreviewed hooks: only its screen and the `modified` status were seen. While it does, no guard runs
  there (accepted, flag 1).
- A live OpenCode session, an engine from a system package, and real Homebrew, pyenv and macOS installs.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | Every AC met; behaviour beyond the spec, one unexplained observation |
| Security | 25 | 22 | Three LOWs, one MEDIUM shared with `main` whose documentation is wrong |
| Test quality & test-first | 20 | 18 | Two late reds; bind's success cases mostly patch the location checks |
| Plan conformance | 10 | 8 | Everything logged, sizeable work outside the spec |
| Maintainability | 5 | 3 | `git_ops.py`, `_refuse` |
| **Total** | 100 | 88 | PASS needs ≥ 80, no BLOCKER, every AC met |
