---
id: 0055
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 2c9e766ec970603628348819667b9738d5489f00
score: 91/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-30
---

# Review: Refuse the hidden forms of the human-only commands

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
The gate guard now refuses the hidden forms of the five human-only commands and four leftover spellings of `unbind`, and
the command printed for the human names nothing the agent could have written beside the engine. PASS: every criterion is
met for the forms the spec lists, and this change opens nothing new. Three reviewers read the whole change at `87f25d2`;
a fresh code reviewer read it again at `d8924be`. **They also found an older hole outside the approved scope, finding 1:
it opens a gate, it is still open, and the human decided that the next intent closes it before any release.**

## Spec conformance
Tests are in `tests/test_human_only_0055.py` unless noted.

| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `Decisions::test_same_message_as_the_plain_command`: 115 pairs of a form and a subcommand get the plain command's exact text, with `.aiops/`, without, and in no repo. `Routes::test_three_harnesses`, `test_other_directories`: each harness's real hook entry, no agent marker, no file changed. `Decisions::test_a_copy_lifts_nothing`. Each harness runs each form with one subcommand, not all 25 pairs. "Behind a redirect" excludes a quoted target with a space, which the human accepted |
| AC-2 | ✅ met | `Recogniser::test_unbind_spellings`, `test_unbind_stays`, `Decisions::test_unbind_spellings`; one spelling through the three harnesses |
| AC-3 | ✅ met | `tests/test_engine_record.py::Command::test_layouts_run` pastes the line from `/` in five layouts, one with files planted; `test_nothing_beside_the_engine_counts`, `test_site_directory`; `test_human_only_0054.py::Message::test_printed_command_unbinds`. `bind`, `repair` and `upgrade` lines are matched as text only. Real uv, pipx and system installs weren't run |
| AC-4 | ✅ met | `Decisions::test_as_before`, `Recogniser::test_only_where_sdlc_shows`, `test_corpus_untouched`, `test_bounded_at_the_cap`. Old and new code agree on every text the old one refuses: 78,923 of 1,000,000 (implementer) and 52,068 of 400,000 (verifier, other seed) |
| AC-5 | ✅ met | `RuleText::test_why`, `tests/test_docs.py::Docs0055`. The first round found it partial: open routes were missing. They are named and pinned now |

## Security
The security reviewer found no refusal weaker than on `main`, no slow path, and no way for a planted file to change the
printed command.

Open, and not caused by this change:
1. `[HIGH, on main and in 0.7.4] lib/sdlc_engine/cli.py:1170`: the deprecated aliases of the `hook` command. `sdlc` with
   `prompt` alone does what `sdlc hook prompt` does, the guard allows it, and the prompt event checks no agent marker: a
   made-up approval phrase piped into it would open a gate under `solo`, whatever the harness. The guard's decision was
   run, the rest is read from the code; nobody executed it → remove the aliases. The spec allows no code change there.
   **The human decided (2026-12-30): the next intent, before the release.** Under `team`, CI's review is the control.
2. `[MEDIUM, on main too] guards/human_only.py`: a variable or a substitution as the subcommand after a hidden `sdlc`
   (`x=approve; sdlc 2>/dev/null $x 0001 plan`). R-3 keeps the older rule there. **The human decided: the next intent.**
3. `[MEDIUM, on main too]` `xargs 2>&1 sdlc` and `xargs -d ';' sdlc`, and `[LOW]` a command built in two assignments,
   `$'…\t…'`, and `env -S'…'`. All were run against the guard, are pinned in `GAPS` and documented.
4. `[LOW]` `human_command`, setup's profile step and `approve_command` still build a `bin/sdlc` path that a planted
   manifest misleads (spec, open question 1: a small intent before the release).

So the intent's outcome on printed commands is met for `bind`, `unbind`, `repair`, `upgrade` and the refusal, not for the
three places in 4. Spec flags: 1 is documented, completed in the first round; 2, 4 and 5 are met; 3 is met.

## Plan conformance
S1 to S4 match the diff, and the code matches the plan's sketch. Under `lib/`, only the four planned files changed. Every
deviation is logged, the review rounds included. Nothing out of scope ships.

The second round's five MINOR findings are fixed in `2c9e766` (documentation and tests only): the refused mentions
described by the rule itself, missing pins, one imprecise phrase, the alias in the threat-model row, formatting. No
reviewer has read that last commit; the authoring session checked it with the affected tests and the full suite.

## Test-first evidence
S1: 379 failures and 2 errors before the code. S2: the planted file ran, and an unplanted `--target` install found no
module. S3: 25 missing phrases. Round 1: 11, round 2: 7. Tests and code share each commit, so the red runs rest on the
commit messages; the verifier confirmed on `main`'s checks that 91 of the 115 forms, the 5 split ones and the 6 mentions
pass there.

Checks at `2c9e766`: the full suite ran 1,982 tests; the 18 failures are this machine's known ones
(`test_packaging.PackageBuild`, `test_smoke_install.SmokeScript`), which pass in CI. Lint and type checks pass, the generated
plugin tree has no drift, and `make validate` passes with warnings. Startup time was within about 1 ms of `main` at `61bd631`;
no engine code has changed since but one comment.

**Not verified:** no live Codex or OpenCode session, and no real uv, pipx or system install; the human checks Codex, uv
and pipx by hand before the release (plan, stress test 3). CI runs Ubuntu with Python 3.12 only: it covers neither macOS
nor other Python versions. The installed 0.7.4 guard blocked some of the reviewers' probes, so they traced those forms by
hand; the ones they asked for were then judged with the branch's guard by the authoring session, and every prediction held
but two, where the guard was the stricter one: a path inside this checkout is refused by another rule (`G-FAIL-07`), and
so is `sdlc >$(cat $(echo f)) approve …`.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | second round, before its findings were fixed |
| Security | 25 | 21 | the security reviewer's figure: forms that pass and weren't documented, fixed since |
| Test quality & test-first | 20 | 18 | documented routes without a pin, fixed since but for `G-SCAF-01`'s forms |
| Plan conformance | 10 | 10 | |
| Maintainability | 5 | 4 | formatting, fixed since |
| **Total** | 100 | 91 | PASS needs ≥ 80, no BLOCKER, every AC met |
