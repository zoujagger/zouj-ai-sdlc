---
id: 0054
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 30c6d99a4b3dafdf06e985badeb6fea9bb070930
score: 96/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-30
---

# Review: Refuse the agent's own unbind of a guarded harness

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
The gate guard now refuses the agent's `sdlc unbind codex` and `sdlc unbind opencode` under Claude Code, Codex and
OpenCode, says why, and prints the command for the human. PASS: every criterion is met and nothing above LOW is open.
Three reviewers read the whole change at `809bc2a`; the code and security reviewers then read the two rounds of fixes
(`982a8ae`, `30c6d99`). What is left is a set of rare hidden forms, listed below, that `main` doesn't refuse either.

## Spec conformance
Tests are in `tests/test_human_only_0054.py` unless noted. The verifier's evidence is from `809bc2a`; the same tests pass
at `30c6d99`.

| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `Routes::test_three_harnesses` runs each harness's real hook entry with no agent marker: exit 2, the same text, and no file changed. `Routes::test_other_directories`, `Decisions::test_refused_everywhere`, `Message::test_text`; `Message::test_printed_command_unbinds` pastes the printed line into `sh` and it unbinds. On `main`'s engine the first three fail (6, 24 and 240 failures) |
| AC-2 | ✅ met | `Recogniser::test_refused`, `test_earlier`, `test_gaps`, `test_bounded_at_the_cap`. Every form the criterion names is refused; scripts and interpreters are documented. Finding 1 is a rare spelling beyond them |
| AC-3 | ✅ met | `Human::test_unbinds_all_four`, `Routes::test_claude_and_gemini_pass`, `Decisions::test_allowed_as_before`, `Recogniser::test_mentions`, `test_corpus_untouched`. The verifier also ran an unbind in a throwaway repo: it works with no marker and is refused with one |
| AC-4 | ✅ met | `RuleText::test_why`, `tests/test_docs.py::Docs0054` (6 tests); the verifier read `sdlc why G-GATE-07` and the documentation changes |

## Security
No critical, high or medium finding. No existing refusal got weaker, the agent's text never reaches the printed command,
and the check stays linear (88 ms of CPU at worst at the 65,536-byte cap).

Open, for the follow-up intent on the hidden forms of `approve`:
1. `[LOW] lib/sdlc_engine/guards/human_only.py:479`: three spellings of an empty here-string still hide the name:
   a line continuation before or inside the quotes (`sdlc unbind <<< \⏎"" codex`), and quotes nested in quotes
   (`bash -c 'sdlc unbind <<<'\'\'' codex'`). Traced by both reviewers, not run; not in "Left open by 0054" → remove the
   continuation before `EMPTY_HERE_RE` is applied, and pin and document the nested one.
2. `[LOW] lib/sdlc_engine/engine_record.py:383`, from 0053, documented in "Left open by 0054": for an engine put by hand
   in a directory of its own (`pip install --target ~/x/lib`), the agent can write `~/x/bin/sdlc`, and the message then
   prints that path. Spec flag 3's mitigation doesn't hold for that layout, so **merging accepts it** → print `bin/sdlc`
   only for a recognised checkout.
3. `[MINOR] human_only.py:477`: `sdlc {a[0]}>/dev/null unbind codex` passes (an array element as the descriptor).

Spec flags: 1 is met but for the forms in 1 and 3; 2, 4 and 5 are met; 3 is met but for the layout in 2.

Found and fixed in the rounds: an empty here-string or heredoc delimiter, `~` as the name, `$s unbind${IFS}codex`,
`xargs` before a line continuation, `{fd}` before a redirect, and a false refusal of `sdlc 0054 unbind codex` in a
message. Round 1's fix let `sdlc <<<unbind unbind codex` through; round 2 replaced it.

## Plan conformance
All six steps match the diff. The deviations are logged, those of the review rounds included; the reviewer found
none unlogged and nothing out of scope: `ENGINE_RES`, `HUMAN_SUBS`, `UNINSTALL_RE`, `projections.py`, `core/` and the
adapters are untouched.

MINOR wording left as it is: the spec says "at most four readings" and the code does up to six; one `MENTIONS` case
(`xargs \⏎ grep -n sdlc`) isn't named in the rule text; the review-round rows stand above the last S5 row in the log.

## Test-first evidence
Each commit holds its tests with its code and quotes the red run. The code reviewer ran the new tests on the previous
code: S1 (errors), S2 (270 failures), S3 (the named `Message` tests), S4 (8 phrases), round 1 (11) and round 2 (5) match
the commit messages. S1's second red and S5 weren't re-run; the verifier saw S5's tests fail on `main` (25 failures).

Checks at `30c6d99`: the full suite ran 1961 tests in parallel. 18 failures are this machine's known ones
(`test_packaging.PackageBuild`, `test_smoke_install.SmokeScript`: no `build` or `ensurepip` here; they passed in CI for
PR #82). One more, the timing test `test_core.py::BashRule::test_env_dump_scan_is_linear`, failed while two reviewers ran
tests at the same time; alone it passed 5 times out of 5, and the branch doesn't touch the code it measures. Lint and
type checks pass.

**Not verified:** no live Codex or OpenCode session was run; that they honour the hook's exit status is their documented
behavior. The human's live Codex check comes before the release (plan, stress-test answer 3). CI runs Ubuntu with Python 3.12 only: it covers neither macOS nor Python 3.9. The installed 0.7.4 guard blocked the reviewers' own probe scripts, so they traced some forms by hand; those
of the first round were then run by the authoring session.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | finding 1 is a rare spelling of a form R-3 covers |
| Security | 25 | 24 | finding 1, undocumented |
| Test quality & test-first | 20 | 20 | red reproduced in every round checked |
| Plan conformance | 10 | 10 | |
| Maintainability | 5 | 4 | twelve new names for one rule |
| **Total** | 100 | 96 | PASS needs ≥ 80, no BLOCKER, every AC met |
