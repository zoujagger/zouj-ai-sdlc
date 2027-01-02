---
id: 0057
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 0872400d8bc2c009bf9be29aa255213ca19f38c4
score: 93/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2027-01-01
---

# Review: Close the launcher and pipx routes to a gate before the release

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
The agent can no longer run a Codex launcher's prompt event by hand, or call a human-only command through
`pipx run zouj-ai-sdlc`, in the forms the spec names, and Codex's prompt event approves nothing under another harness's
marker. PASS, in the fourth round: the first three found forms that got through and ordinary commands that were refused, and
each was fixed. **Nobody has tried any of this in a live Codex session; the human does that before the release (plan, stress
test 1).**

Three fresh reviewers read the whole change at `6fae2ec`. A fourth read the one later commit,
`0872400`, which changes only tests, documentation and the plan's log, and would not block the merge.

## Spec conformance
Tests are in `tests/test_human_only_0057.py` unless noted.

| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `LauncherDecisions::test_refused`: rule, reason and procedure, with `.aiops/`, without, and in no repo. `LauncherRoutes`: the three real hook entries. `tests/test_human_only_0056.py::test_codex_launcher_by_hand_is_refused`: the real engine arguments. Met for the forms the guard reads; the others are documented by class |
| AC-2 | ✅ met | `PipxDecisions::test_same_message_as_sdlc`, `test_every_spelling`: the message `sdlc` gets; `PipxRoutes`. Residual to accept: a substitution inside another one as an option's value (Security, 2) |
| AC-3 | ✅ met | `tests/test_codex_adapter.py::Prompt`, `test_agent_marker_approves_nothing`: three markers by three routes, the 0.7.4 launcher included, each with a control without a marker that opens the gate; `test_marker_changes_no_other_prompt`, `test_claude_code_keeps_its_own_event`. By test only: no live Codex |
| AC-4 | ✅ met | `LauncherDecisions::test_as_before`, `PipxDecisions::test_as_before`, `Launcher::test_allowed_inside_a_compound_command`, both `test_bounded_at_the_cap`; the 0054 to 0056 lists and the 911 recorded decisions. It was not met in the second round and partial in the third |
| AC-5 | ✅ met | `RuleText::test_why`, `tests/test_docs.py::Docs0057`, `Docs0056` |

## Security
PASS, no critical or high finding. No reviewer found a refusal weaker than on `main`. The change adds no logging, storage,
network call or dependency.

Open, documented and pinned in `GAPS` ("Left open by 0057"):
1. `[LOW] lib/sdlc_engine/guards/human_only.py`, `_quotes_as_words`: a quoted space inside a nested command,
   `bash -c '"./my dir/x.sh" user-prompt-submit'`, and a line break inside a quoted assignment hide the event.
2. `[LOW]` same file, `_pipx_end`: a substitution inside another one before the package's name hides it,
   `pipx run --python $(dirname $(which python3))/python3 zouj-ai-sdlc …`.

**Two choices for the human.** Stress-test decision 3 says to fix a form the spec says is read, and an ordinary command that is
refused. By the letter, two things that the authoring session documented could be fixed instead:
- **The forms above, and `A='a b' sh -c '…'`.** The spec lists quotes, assignments, `bash -c` and `$(…)` one by one. But each
  form combines several unusual spellings, and a script the agent writes does the same more easily. The code reviewer offered
  both ways, and has a fix that it tried in memory only.
- **A search that is refused:** `sudo -E rg -g '*.py' user-prompt-submit`. The guard can't tell whether the word after `-E` is its
  value. `sdlc why G-GATE-07` gives the rewording: drop the wrapper, or put the event before the path or glob. The verifier
  found that the spec doesn't list this false positive.

Spec flags: 1 to 6 are mitigated or accepted as they say. Flag 4's live check is pending. Under Codex with `solo`, nothing
stops a script the agent writes; under `team`, CI's review is the control.

## Plan conformance
S1 to S5 match the diff, and every deviation is logged. The largest: the launcher scan tracks nesting with a small class,
where the plan sketched one function. `docs/install.md` changed too. Nothing out of scope ships; `_unbind_scan`, `core/`, the
launchers and `guards/bash.py` are untouched.

Left as they are, three `[MINOR]` notes on `0872400`, for the next change to these files:
- `docs/architecture.md:1339` names a line break inside a quoted assignment; by reading, one inside any quoted string passes.
- `docs/architecture.md:1338` says "a nested command"; the pinned `x="$(A='a b' sh …)"` is a quoted substitution.
- `tests/test_docs.py:676`: no test holds the sentence about the line break.

Not chased further: `_Words.end` in `guards/human_only.py` holds about ten flags and a branch chain whose order matters. The
next intent that touches it should first replace the flags with one named state.

## Test-first evidence
Failures before the code: S1 177 decisions and 3 hook routes, S2 181 and 6, S3 nine openings of the gate, S4 16; then 276, 202
and 91 in review rounds 1 to 3. Tests and code share each commit. The code reviewer ran HEAD's tests on `main`'s code, and they
failed there as they should. The rows for the gaps above passed when they were added: they pin what the guard does.

Checks at `0872400`: the full suite ran 2,042 tests in parallel parts, with 14 failures. 13 are `test_packaging.PackageBuild`, as
this machine's `/usr/bin/python3` has no `build` module; the class passes (14 tests) under another Python that has it. One is
a timing test, `test_core.BashRule::test_env_dump_scan_is_linear`, which failed while the machine was busy; alone it passed five
times out of five, and this branch doesn't change what it measures. The verifier's own `make check` at `6fae2ec` had only the
13. **So no single run was fully green here: CI, which installs `build`, has to show one.** Lint, type checks and ruff (0.15.1
here) pass, and `make validate` passes with warnings. On 677,000 random texts, no refusal of `main` got weaker (run on
`6fae2ec`'s engine code, which is the final one).

**Not verified:** a live Codex or OpenCode session, both halves of AC-3 included; a real `pipx run` (only pipx 1.8.0's source and
help were read); macOS; Python 3.9; shellcheck. `c3d9313`'s message says the full suite was green, but one timing test had
failed in that parallel run; it passed three times alone. The installed 0.7.4 guard blocked some of the reviewers' probes, and
auto mode's check blocked one of the security reviewer's, so the security findings were traced by reading. The authoring
session then ran the findings' commands as rows of the test files, and they held.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | a quoted space inside a nested command isn't read; a misleading sentence, fixed since |
| Security | 25 | 23 | two open forms, documented since; no live Codex |
| Test quality & test-first | 20 | 19 | the open forms had no row, fixed since |
| Plan conformance | 10 | 10 | |
| Maintainability | 5 | 3 | size and state of `_Words.end` |
| **Total** | 100 | 93 | PASS needs ≥ 80, no BLOCKER, every AC met |
