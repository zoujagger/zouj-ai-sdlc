---
id: 0052
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 1f7640b5d8507bef8059f03dfe4f5b82a9c3fcad
score: 74/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-28
---

# Review: Protect the engine the same way on every route (ADR 0010 F2a)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 1, at `1f7640b`. F2a adds `ToolCall.engine_roots` (the engine, its interpreter's prefixes, every engine in the
user-level record of ADR 0011) judged by G-TOOL-01/02 on every harness, the `toolchain-paths` entries, fail-closed
shipped lists, the removal of Codex/OpenCode's `PATH` join, and the G-GATE-07 narrowing for in-project copies. The
verifier found every AC evidenced and the suite green apart from the 18 known local environmental failures; the
security reviewer passed it (23/25, two LOWs). The code reviewer found one **BLOCKER** and two **MAJOR** findings by
reading the code (not run: the probes need engine imports on the command line, which the installed 0.7.4 plugin's
G-GATE-07 refuses): a shell write into an out-of-project engine that `main` refused under Codex and OpenCode passes
after an in-command `cd`, breaking contract 8 / R-7 and AC-1. **CHANGES_REQUESTED.**

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | Edit/Write on 4 install forms × 3 harnesses: `tests/test_engine_protection.py:325` `Routes::test_every_form_every_harness` (real `-I` subprocess adapters; id, kind and procedure asserted); shell writes under Claude Code `:511` GateGuard, `:599` SessionRoot; `:679` NoPathJoin; `tests/test_codex_round1.py:231`. Gaps: F-1 (Codex/OpenCode shell write after an in-command `cd`) and F-2 (session root at `~` or `/`) |
| AC-2 | ✅ met | `tests/test_engine_protection.py:334` (recorded engine, every harness); `:355` (no record decides as before); `:764`, `:773`, `:789` Toolchain; `tests/test_engine_roots.py:59`, `:65`, `:175` |
| AC-3 | ✅ met | `tests/test_engine_roots.py:69` (every unreadable shape), `:107` (owner), `:226` (G-FAIL-05 text); `tests/test_engine_protection.py:363` (every guard and Codex block with the record text), `:545`; ShippedLists `:894`–`:941` (G-FAIL-06 per list and shape on a real `lib/` copy; the CLI exits 1, nothing written) |
| AC-4 | ✅ met | `tests/test_human_only_0052.py:165` `Narrowed::test_lifted` (3 repo setups; 8 of 9 refused before), `:178` (G-LOCK-02, G-ART-05/G-FILE-03, G-TOOL-02 still judge); `tests/test_engine_protection.py:609`, `:536` |
| AC-5 | ⚠️ partial | Met: `tests/test_human_only_0052.py:58` (the recorded S12 line, `_engine_hits == (3,)`), `:86`, `:250` `StillRefused::test_kept` (38 forms), `:272`; corpus and difference fixtures byte-equal (S13 check 2), `test_core_parity`, `test_conformance`. Gap: F-3 (quoted-string copy-outs lifted, an unlisted laxer decision). Wording note: the bare `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` passes (`:78`), as the human decided at plan stress test 2; the approved spec's AC-5 sentence wasn't amended (editing it would close the gate) |

## Security
- **[BLOCKER] F-1** `lib/sdlc_engine/guards/paths.py:63` (`_session_root`), `guards/commands.py:865` (`_in_engine`),
  cause `lib/sdlc_engine/adapters/codex.py:354` (`_gate`): Codex and OpenCode run the gate guard in-process without
  `CLAUDE_PROJECT_DIR`, so `_session_root` falls back to `project_root()` of the cwd tracked after the command's own
  `cd`. With an engine outside the project (`ZOUJ_SDLC_LIB=/opt/eng/lib`, a `pip --user` or venv engine under `~`),
  `cd / && echo x >> opt/eng/lib/sdlc_engine/approvals.py` (or `cd ~ …`, or `cd <engine checkout> …`) makes every
  root "project code" and passes; `main` refused it (G-TOOL-04, the removed `PATH` join). Breaks contract 8 / R-7 and
  AC-1. The docs' "from the payload's `cwd`, as before" is wrong for this case. → Give the in-process gate the
  adapter's root (set `CLAUDE_PROJECT_DIR` for the length of `_gate`, or a context variable), and add Codex and
  OpenCode shell tests whose payload cwd is the project and whose command `cd`s to `/`, `~` and an engine checkout.
- **[MAJOR] F-2** `lib/sdlc_engine/core/rules/files.py` (`_engine_roots`, the `_inside(real, root_real)` filter) and
  `guards/commands.py` `_in_engine`: a session root of `/`, home or above (a Claude Code session started in `~`)
  exempts every engine root under it (uv tool, pipx, `pip --user` engines; pyenv/uv interpreters) as project code.
  `_copy_in_project` already treats such a root as no project; the plugin check isn't exempted. → Apply the same
  rule to the engine-root exemption in the core and the gate guard, with tests.
- **[MAJOR] F-3** `lib/sdlc_engine/guards/human_only.py:407` (`inside()` in `_copy_in_project`): a quoted command
  string is read as one in-project path, so `parallel 'cp lib/sdlc_engine/approvals.py /tmp/x' ::: 1`,
  `flock /tmp/l -c 'cp …'`, `ssh localhost 'cp …'`, `script -qc 'cp …' /dev/null`, `watch 'cp …'` copy the engine out
  and are lifted (R-9, contract 9 condition 2, flag 7, R-11). → Count a mention word holding whitespace or a shell
  operator as outside the project; add these forms to `StillRefused.KEPT`.
- **[LOW] F-4** `lib/sdlc_engine/guards/human_only.py:236` (`FED_WORDS`): a heredoc, here-string or `-c`/`-e` given
  to an interpreter (`python3 - <<'EOF'` running `subprocess.run(['cp', …, '<outside>/sdlc_engine/…'])`) is read as
  text and lifted, where `main` refused it; pinned as allowed at `tests/test_human_only_0052.py:157`. Small in
  practice (`shutil.copy` already passed on `main`; `ENGINE_RES[9]` is never lifted). → Treat `python*`, `perl`,
  `ruby`, `node`, `php` given a heredoc, here-string, `-c` or `-e` as fed programs, or keep it, correct the docstring
  and name it in "Left open by 0052".
- **[LOW] F-5** same function: copy options that write elsewhere (`rsync --log-file=`, `--backup-dir=`,
  `--temp-dir=`) aren't placed. Not a regression (R13-9). → One line in "Left open by 0052".
- Checked, nothing found (security reviewer): the record reader (lstat, link and regular-file checks, owner and mode,
  `O_NOFOLLOW` with inode re-check, size, entry and header limits); an unreadable record blocks on every route;
  the agent can't make the record unreadable with a parsed command (toolchain-paths); no data leaks (home as `~`, the
  audit log holds rule ids only, no network). All nine spec flags mitigated or documented as accepted.

## Plan conformance
S1–S13 match the diff, and every divergence the reviewers found is in the Deviation log (`_absent` copied, the R1-9
expectations moved at S4/S5, helpers added in `commands.py`, the `_session_root` memo, `_copy_in_project` stricter in
three places, the extra architecture.md sections, the late cold-start baseline). No unlogged out-of-scope change.
Open: `pr.md` uncommitted at review time (the human's by-hand route run, 8/8 OK, committed with this review); S13
ticked while CI's `PackageBuild`/`SmokeScript` wait for the push. MINOR: a two-step copy-out
(`cp -r lib/sdlc_engine lib/x && cp -r lib/x /tmp/y`) passes, as the spec allows: name it in "Left open by 0052";
`_in_engine` keeps an unused `root` parameter; `tests/test_guards.py:1840`, `:1938` depend on `/usr` being an
interpreter root on Linux.

## Test-first evidence
Each step is one commit with its test and code; every body S1–S12 carries `Red:` (count and cause) and `Green:`
lines. Behavioural reds: S3 (the field), S4 (Write into a wheel's `.py` allowed), S5 (41 failures, shell writes
allowed), S6 (cd into a checkout), S8 (36), S9 (13), S10 (145 subtests), S11, S12. Mechanism-only reds, as planned:
S1 (`_engine_hits`) and S7 (`NoPathJoin`). No red covered a Codex/OpenCode shell write after an in-command `cd`,
which is how F-1 was missed.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 27 | AC-1 and AC-5 partial (F-1 breaks contract 8 / R-7; F-3 an unlisted laxer decision) |
| Security | 25 | 18 | Security reviewer 23 (F-4, F-5 LOW); −5 for F-1 and F-2/F-3, exploit paths found by the code reviewer |
| Test quality & test-first | 20 | 16 | Strong real-adapter tests, a red per step; missing in-command `cd` under Codex/OpenCode, a session at `~`, quoted copy-outs |
| Plan conformance | 10 | 9 | Thorough Deviation log; pr.md uncommitted, S13 ticked with CI pending |
| Maintainability | 5 | 4 | Unused `root` parameter; platform-dependent `/usr` fixtures |
| **Total** | 100 | 74 | CHANGES_REQUESTED: below 80, one BLOCKER, two MAJOR, AC-1 and AC-5 partial |

## Fixes required (round 1)
1. F-1 (BLOCKER): the in-process gate under Codex and OpenCode uses the adapter's project root; tests with an
   in-command `cd` to `/`, `~` and an engine checkout, under both harnesses.
2. F-2 (MAJOR): a session root of `/`, home or above is no project for the engine-root exemption (core and gate guard).
3. F-3 (MAJOR): a mention word holding whitespace or a shell operator counts as outside the project; the five forms
   added to `StillRefused.KEPT`.
4. F-4 (LOW): interpreters given inline code treated as fed programs (recommended), or documented.
5. F-5 and the two-step copy-out: named in "Left open by 0052"; drop `_in_engine`'s unused `root`.
Each fix test-first, logged in the Deviation log; then review again.
