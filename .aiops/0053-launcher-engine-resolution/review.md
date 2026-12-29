---
id: 0053
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 7eef06b43c6ee6ffd206162a04eb3410b7eda64e
score: 76/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-29
---

# Review: Run every launcher on the engine the human bound (ADR 0010 F2b)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 1, at `7eef06b`: **CHANGES_REQUESTED**, 76/100. The launchers, the record, the markers and `--force` hold up, and
15 of 15 single-behaviour mutations were caught. But `make check` fails from the repository root because of this
change (10 failures, beside the 18 this machine always gives), three criteria are partly met, and the reviewers found
6 MAJOR and 2 MEDIUM problems. Commit `7eef06b`'s message says the suite gives the 18 known failures only; that is
wrong: the author's runner started the tests from `tests/`, where the 10 don't show.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_launcher_constants.py:98`, `:139`, `:244`; `tests/test_bind_engine.py:95`. Engines based on pyenv or Homebrew are refused (C-1), migration is incomplete on other commands (C-2), real installs not run yet |
| AC-2 | ⚠️ partial | `tests/test_engine_location.py:294`, `:378`, `:163`, `:476`; `tests/test_bind_engine.py:172`. An in-project virtualenv passes (C-4) |
| AC-3 | ✅ met | `tests/test_bind_engine.py:127`, `:142`, `:411`; `tests/test_engine_record.py`; `tests/test_home_isolation.py` |
| AC-4 | ✅ met | `tests/test_human_only_0053.py:71`, `:86`; `tests/test_bind_engine.py:272`, `:213`, `:192`; `tests/test_launcher_constants.py:345`, `:353`. A live `/hooks` review isn't run yet |
| AC-5 | ⚠️ partial | `tests/test_fallback_warning.py:93`, `:237`, `:183`; `tests/test_bind_engine.py:536`, `:580`. The warning is lost to `session-start` (C-3) and to an allowed call under a pre-0.8 OpenCode plugin (V-2) |

## Security
No CRITICAL or HIGH finding. By reading; no exploit was run end to end.
- **[MEDIUM] M-1** `lib/sdlc_engine/engine_record.py:212`: `placement` judges the engine directory only, so an agent's
  own interpreter running a genuine uv engine is bound without the typed `record`, and OpenCode has no review step →
  the interpreter must qualify too; show it in `bind`'s note and in `doctor`.
- **[MEDIUM] M-2** `lib/sdlc_engine/engine_roots.py:211`: the same defect as C-4.
- **[LOW] L-1** `lib/sdlc_engine/guards/human_only.py:97`: G-ENV-06 misses computed names after `env`, `for NAME in`
  and `${NAME:=…}` → refuse or document them.
- **[LOW] L-2** `lib/sdlc_engine/lifecycle.py:226`: `doctor` shows a hand-edited or planted launcher as healthy → use
  the file's recorded hash.
- Flags 10 and 11 aren't in architecture.md's "Left open by 0053".

## Findings (verifier, code reviewer)
- **[BLOCKER] V-1** `tests/test_core.py:1168`, `:1252`: from the repository root, as `make check` and CI run them, these
  tests take the checkout as the project, so G-FAIL-07 answers first → give them a project of their own.
- **[MAJOR] V-2** `lib/sdlc_engine/fallback.py:27`: a pre-0.8 OpenCode plugin drops what an allowed call prints, yet
  that call uses up the session's warning (by reading).
- **[MAJOR] C-1** `lib/sdlc_engine/engine_record.py:100`, `:143`: pyenv (`~/.pyenv/.git`) and Homebrew (group-writable)
  are refused though contract 6 calls them static. Contracts 5 and 6 disagree → the human decides.
- **[MAJOR] C-2** `lib/sdlc_engine/lifecycle.py:285`: `bind claude`, `bind gemini` and `init` move a committed Codex
  binding's entries out of install-state with no ignore line and no note.
- **[MAJOR] C-3** `lib/sdlc_engine/cli_hooks.py:208`: `session-start` uses up the warning on stderr.
- **[MAJOR] C-4** `lib/sdlc_engine/engine_roots.py:211`: an activated in-project virtualenv passes; its `.pth` files run
  under `-I`.
- **[MAJOR] C-5** `lib/sdlc_engine/guards/human_only.py:97`: G-ENV-06 refuses ``export NOW=`date +%s` `` and other
  ordinary exports.
- **[MAJOR] C-6** `lib/sdlc_engine/lifecycle.py:226`: `doctor` and `status` say a launcher is healthy when the hooks
  file, the plugin or the engine is gone.
- **[MINOR]** `engine_record.py:70` compares an unresolved temporary directory; `engine_record.py:293` prints a command
  that can't run for a `pip install --user` engine; `guards/bash.py:184` lost a space; `EngineFiles.__init__` is dense;
  every successful bind test patches the location checks out.

## Plan conformance
All 22 steps match the diff; nothing out of scope. The effects of C-3 and C-6 weren't in the Deviation log. S22 is
ticked while its by-hand run is still the human's (a merge condition).

## Test-first evidence
S1 to S21 each carry a `Red:` line with a concrete failure. S11 and S18 took theirs afterwards, on an export of the
previous commit; both are logged and weaker evidence.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 28 | Three criteria partly met |
| Security | 25 | 20 | M-1, M-2, two LOWs, two flags undocumented |
| Test quality & test-first | 20 | 16 | Location checks patched out in bind's success cases; one test pins C-4 |
| Plan conformance | 10 | 8 | Two effects unlogged, S22's open run |
| Maintainability | 5 | 4 | `EngineFiles` is dense |
| **Total** | 100 | 76 | PASS needs ≥ 80, no BLOCKER, every AC met |
