---
id: 0059
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 30be191ac3f261a3c956f56197e5b5f7074bbad2
score: 94/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2027-01-02
---

# Review: Refuse a hook whose launcher and engine versions don't match

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
A launcher from another minor version than the engine now blocks every guarded call, and files from another minor version
refuse a typed approval. Patch differences and 0.7.x launchers only warn. PASS, in the fourth round: the earlier rounds found
advice that didn't clear its case, tracebacks on files that can't be read, and a crafted file name shown in the state card. All
were fixed, but for the low points below. **Nobody has tried this in a live Codex or OpenCode session; the human does that
before the release.**

What each reviewer read last:
- verifier and security-reviewer: `b577626`.
- code-reviewer: `b04cba5`, which stops one needless warning.
- nobody: `204cbd1`, which rewords two sentences in `docs/known-gaps.md`, as the code-reviewer asked, and `30be191`, the commit
  named above, which removes an unused import from `tests/test_compat_routes.py` that `ruff` refused in CI.

The same three reviewers did every round, so rounds 2 to 4 weren't a first look.

## Spec conformance

| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_compat_routes.py::Blocks`, `::Approval`; `tests/test_compat.py::Launcher`; `tests/test_launcher_constants.py::test_older_engine` |
| AC-2 | ✅ met | `tests/test_compat_routes.py::Warnings`; `tests/test_conformance.py`, the 911 recorded decisions |
| AC-3 | ✅ met | `tests/test_compat_repo.py::Approval`, `::Card`, `::Doctor`, `::Calls`; `tests/test_projection_integration.py::Relabel` |
| AC-4 | ✅ met | `tests/test_compat.py::Messages`, `tests/test_compat_routes.py::WayOut`, `tests/test_compat_repo.py::Advice`, `tests/test_lifecycle.py::Backwards`. The verifier excepts one case: a guidance file whose permissions make it unreadable (Security, 1) |
| AC-5 | ✅ met | `tests/test_compat_doctor.py::Engines`, `::Launchers`, `::Unrecorded`, `::OtherLaunchers` |

R-11 was partly unmet in round 1 (`sdlc approve` didn't mention 0.7.x or unidentified launchers) and is met now.

## Security
PASS, no critical, high or medium finding open. No gate or guard is weakened, and all seven flags of the spec are mitigated or
accepted as written there. Round 2's MEDIUM, a recorded path shown unescaped in the terminal and the session context, came from
round 1's fix and is closed.

Open points, all low:
1. `[LOW] lib/sdlc_engine/projections.py`, `adopt_regions`: with an unreadable `AGENTS.md` or `GEMINI.md`, `upgrade`, `repair` and
   `list-installed` end in a traceback, even where a message advises one of them. `repair` refuses an unreadable bound launcher,
   and `unbind` refuses both. The reviewers say the code is the same on `main`; they didn't run it there.
2. `[LOW] lib/sdlc_engine/compat.py`, `moved`, `engines`: `doctor` and `approve` print the engine directory a committed launcher
   holds. Control characters are replaced and it is cut to 200 bytes, so it can't forge a line.
3. `[LOW] lib/sdlc_engine/compat.py`, `repository`: on an older Python, a path of more than 255 characters in install-state might
   show, escaped, in an error's text. Not reproduced.

An unreadable file from another minor version only warns, where a readable one refuses the phrase. The security reviewer finds
it gives the agent nothing new: editing the file already does the same. All of this is under "Left open by 0059".

## Plan conformance
All ten steps are done, and the code-reviewer found no feature outside the plan. The Deviation log covers the differences,
including round 1's claim that turned out too wide and round 2's small change to shared code in `projections.py`.

## Test-first evidence
- Each step's commit and each fix commit that changes behaviour has a `Red:` line. The tests share a commit with their code, and
  the reviewers didn't replay those red runs.
- In round 1 the verifier put older code back, and the tests turned red.
- At `b04cba5` the whole suite passed: 2,113 tests, and the 22 of `test_packaging` run separately under `uv`. At `204cbd1`, only
  `test_docs` and `test_plugin_tree` were run again, and for `30be191` only `test_compat_routes` and `test_core.Hygiene`.
- `make lint` passes at `30be191` with CI's `ruff` 0.6.9 and with `shellcheck`. `make typecheck` last passed just before `b04cba5`
  was committed, on the same content.

Not verified:
- A live Codex or OpenCode session.
- The printed `repair` command, run as printed from an installed engine.
- Python 3.9, which isn't installed here (the files parse as 3.9).
- `make check` as one command: its parts were run one by one.
- The verifier couldn't confirm the "under 1 ms added" target.

## Score

| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC is met; small message gaps around unreadable files remain, documented |
| Security | 25 | 24 | Fails closed; repository text can still appear, escaped, in two messages |
| Test quality & test-first | 20 | 18 | Real processes, and most tests follow the printed advice; the red runs are stated, not committed on their own |
| Plan conformance | 10 | 10 | All steps done; the log corrects itself |
| Maintainability | 5 | 4 | `compat._repository` is long, with many ordered branches |
| **Total** | 100 | 94 | PASS needs ≥ 80, no BLOCKER, every AC met |
