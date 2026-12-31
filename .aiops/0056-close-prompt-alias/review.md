---
id: 0056
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 30a65a1f4da3fc8a319843421fd112b8b7a6b5ca
score: 92/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-31
---

# Review: Close the prompt alias and what 0055 left for before the release

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
The five hook aliases are gone, the guard refuses the agent's `sdlc prompt` and a variable after a hidden `sdlc`, and every
command printed for the human runs when pasted. PASS, in the third round: the first two found ordinary scripts refused and
hidden forms that passed, and the scan was partly rewritten. **The first round also found an older hole outside the approved
scope, finding 1: it can open a gate, it is still open, and the human decided that the next intent closes it before any
release.**

Three reviewers read the whole change at `8281f74`; a fresh code reviewer read it again at `48d64f3`, and another at
`cfe7c0c`.

## Spec conformance
Tests are in `tests/test_human_only_0056.py` unless noted.

| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `Aliases::test_unknown_command`, with `test_the_payload_is_a_real_approval` as the control: the same input opens a gate through the real event. `Recogniser::test_hidden`; `Routes::test_three_harnesses`, `test_other_directories`: each harness's real hook entry, no agent marker. `test_released_engine_sh_still_works`, `test_released_codex_launcher_still_approves` |
| AC-2 | ✅ met | `Decisions::test_same_message_as_the_plain_command`: the plain command's exact text, with `.aiops/`, without, and in no repo. `Recogniser::test_command_starts`. Met for the forms the guard reads; the others are documented by class |
| AC-3 | ✅ met | `tests/test_engine_record.py::Command::test_where_runs_from_each_layout` pastes the line from six layouts, with planted files; `test_human_command`. `tests/test_cli.py::Where`, `Card`; `tests/test_setup.py`. Real uv, pipx and plugin installs weren't run |
| AC-4 | ✅ met | `Decisions::test_as_before`, `Recogniser::test_allowed_and_gaps`, `test_allowed_inside_a_compound_command`, `test_bounded_at_the_cap`; the 0054 and 0055 lists and the 911 decisions. On 3,035,400 random texts, all 31,349 refusals of `main` kept their answer; the third reviewer ran 1,398,400 more, with the same result. It was not met in the first round and partial in the second |
| AC-5 | ✅ met | `RuleText::test_why`, `tests/test_docs.py::Docs0056`, `Docs0055`, `tests/test_cli.py::Docs` |

## Security
No reviewer found a refusal weaker than on `main`, a slow path or an exception, and no planted file changes the printed
command.

Open, and not caused by this change:
1. `[HIGH, on main and in 0.7.4] lib/sdlc_engine/adapters/codex.py:649`: in a repo bound to Codex, the agent of any harness
   can run `.codex/sdlc-hook.sh` by hand with a made-up approval phrase. The guard allows it, and the launcher's prompt event
   checks no agent marker, so by the code it opens a gate under `solo`. The guard's decision was run, the opening wasn't →
   refuse the launcher's run in the guard. The approved spec leaves that check as it is. **The human decided (2026-12-31):
   the next intent, before the release.** Under `team`, CI's review is the control. Documented and pinned
   (`Routes::test_codex_launcher_by_hand_stays_open`).
2. `[LOW, on main too]` Rare spellings still pass, such as `find . -exec $(which sdlc) $x …`. `GAPS` pins them and "Left open
   by 0056" names each class. The human accepted this class of gap; a script the agent writes is easier.
3. `[Unverified, on main too]` `pipx run zouj-ai-sdlc approve …` passes the guard. Whether pipx starts the engine by that name
   wasn't tried → check it with pipx by hand before the release.

Spec flags: 1 to 4 are documented as they say, and 5 is met. Flag 2's list grew: the changes after the first round also
refuse, for example, a line that starts with `` `sdlc` `` and then another word in backquotes.

## Plan conformance
S1 to S5 match the diff. S1's scan no longer matches the plan's sketch: rounds 1 and 2 replaced how it tracks where a command
starts, because the sketch refused ordinary scripts. The Steps are unchanged, and every deviation is logged. Nothing out of
scope ships.

Not chased further: `_unbind_scan` is about 100 lines with ten state variables, hard to change safely. The next intent that
touches it should first move the bracket tracking into a helper.

The third round's three MINOR findings are fixed in `30a65a1` (documentation and tests only). No reviewer has read that last
commit; the authoring session checked it with the affected tests and the full suite.

## Test-first evidence
Failures before the code: S1 426, S2 24, S3 25, S4 34, round 1 252 and 22, round 2 64 and 21, round 3 2. Tests and code share
each commit; the second reviewer of the first round ran HEAD's tests on `main`'s code and got the plan's numbers. Three
rows of round 2 were added together with their fix.

Checks at `30a65a1`: the full suite ran 2,012 tests; the 18 failures are this machine's known ones
(`test_packaging.PackageBuild`, `test_smoke_install.SmokeScript`), which passed in CI for 0055. Lint, type checks and ruff (0.15.1
here, 0.6.9 in CI) pass, and the generated plugin tree has no drift. `make validate` passes with warnings. Start-up
time equals `main`'s within the noise. Nine of the changed test files pass on Python 3.9 (467 tests).

**Not verified:** no live Codex or OpenCode session, and no real uv, pipx or plugin install; the human checks Codex, uv and
pipx by hand before the release (plan, stress test 3). CI runs Ubuntu with Python 3.12 only. The installed 0.7.4 guard blocked
some of the reviewers' probes, so they traced those forms by hand; the authoring session judged the ones they reported as
findings in the first and third rounds with the branch's guard, and they held, but for a function body, which an older rule
already refuses.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | third round, before its findings were fixed |
| Security | 25 | 23 | open routes, documented |
| Test quality & test-first | 20 | 19 | two classes without a row, fixed since |
| Plan conformance | 10 | 9 | the scan was reworked twice beyond the sketch |
| Maintainability | 5 | 3 | size and state of `_unbind_scan` |
| **Total** | 100 | 92 | PASS needs ≥ 80, no BLOCKER, every AC met |
