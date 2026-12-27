---
id: 0050
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: a7c28162e9973864b5df9e5f2547d5541a4149ec
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-27
---

# Review: Unified Distribution Model (round 5)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
A short round over `git diff 0a3c861..a7c2816`: round 4 passed at 88/100, and `a7c2816` fixes its five wording
findings (13 lines in the ADR, `docs/architecture.md`, `docs/install.md` and one Deviation log row). All three
reviewers confirm each fix, find no new inconsistency across the ADR, the docs and the spec, and find every AC still
met with no BLOCKER, CRITICAL or HIGH finding. Round 4's evidence (full `make check`, `make build`, the S4
cross-check, about forty citations) stands for the unchanged rest. Items still open are carried below for F2 and F5.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | unchanged since round 4 (ADR `docs/adr/0010-unified-distribution-model.md:109-200`, `:277-284`, `:345-359`); citation now `secret_scan.py:27-29` (ADR `:52`), checked against the code |
| AC-2 | ✅ met | Contract 2's pre-F2 wording now consistent: ADR flag 5 `:392`, Contract 2 `:211`, `docs/architecture.md:187` |
| AC-3 | ✅ met | `docs/install.md:129` puts the refusal on `sdlc bind claude --user`; migration `install.md:135-148` (disable, then close the session; `--user` bind; doctor; uninstall; per-repo bind), ADR flag 9 `:437-442`, compatibility table `:493` |
| AC-4 | ✅ met | not in this delta; round 4's cross-check (`ok`) stands |
| AC-5 | ✅ met (environmental) | docs and `.aiops/` only; `sdlc validate 0050` clean; `test_docs test_playbook test_cli` 128 tests OK; round 4's `make check` (1591 tests, 18 failures, the logged `build`/`ensurepip` set) and `make build` (exit 0) stand. CI must confirm the full suite |

## Security
No exploit path (documents only). The reworded migration strengthens the always-on guards story: the refusal sits on
the security-relevant `--user` bind, the steps can now be followed, and the pre-F2 narrowing fails closed. Spec
flags 5 and 9 mitigated in the design with their named residuals. Open for the follow-ups:
- [LOW] `docs/install.md:138`, `:145-146`, ADR `:441`, `:493`: "close the session" names the one session where `/plugin disable` was typed; another open session, or one started before step 3 (an agent's `claude -p` included), may run with no always-on guard. → "close every Claude Code session and start none until `sdlc doctor` shows the user-level hooks" (F5 wording).
- [LOW] carried from round 4, for F2: the engines record fails open when missing, and its directory `~/.config/zouj-ai-sdlc` isn't protected by a file-only `toolchain-paths` entry (`lib/sdlc_engine/guards/paths.py:62-73`, `:212-222`).
- [LOW] carried from round 4, for F5: the session card can't report "no user-level hooks and no plugin", as no hook runs then (ADR `:441-442` still lists it); warn from the commands that do run.

## Plan conformance
`a7c2816` touches only allowed files; Steps unchanged, so the plan gate stays open; the edited Deviation row
(`plan.md:328`) now matches `docs/architecture.md`. Editorial fixes, no new divergence from the spec.
- [LOW] `plan.md:328`: "corrected after review round 4" cites no sha (`a7c2816`).

## Test-first evidence
- `a7c2816`: ✅ `Red:` grep counts 1 per stale string, `Green:` 0 each, re-run by the code reviewer; cross-check,
  doc-reading tests and `validate`.
- Earlier steps as in round 4: S1-S4 ✅; S5-S7 ⚠️ no `Red:` line; S8 ⚠️ no proof output; round fixes ✅.
- The proofs remain scratchpad checks (R-14), accepted.

## Fixes requested
None blocking. Carried to the follow-ups, or a later docs pass:
1. [MINOR] F5: `templates/scaffold/.claude/settings.json:12` commits `enabledPlugins` at project scope, so a user-level `/plugin disable` doesn't stop the plugin there (fails closed: guards twice); drop the project entry and define the scope the `--user` refusal reads.
2. [MINOR] F2: downgrading to a pre-F2 engine may block with `G-FAIL-04` on F2's version argument; note "unbind before downgrading" (precedent 0039).
3. [LOW] the three security LOWs above; `/plugin disable` names no plugin argument, and step 5 implies starting a session again once the user-level hooks run (F5 settles the exact form).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | every AC met; round 4's AC-3 wording fixed; `enabledPlugins` scope open for F5 |
| Security | 25 | 23 | unchanged design gaps for F2 and F5; one new wording LOW |
| Test quality & test-first | 20 | 15 | S5-S8 lack recorded red; fix commits well evidenced |
| Plan conformance | 10 | 9 | log accurate; the corrected row cites no sha |
| Maintainability | 5 | 4 | tables repeated across four files |
| **Total** | 100 | 89 | PASS: ≥ 80, no BLOCKER or CRITICAL/HIGH, every AC met |
