---
id: 0050
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 0a3c8615b6407bab8b2c19fc404a710e55511936
score: 88/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-27
---

# Review: Unified Distribution Model (round 4)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 4 checks the round-3 fixes (`4ea981a`, `0a3c861`). Both MAJORs are fixed in substance: F2 writes the launcher
version from the start, so the shipped hash list covers only today's fixed pre-F2 templates (checked: the template
has no substitutions), and the plugin migration order is one followable sequence naming `--user`
everywhere. The Codex re-point MEDIUM and the implementation MINORs are now stated requirements, named residuals and
open questions for F2, F3, F4 and F5, as the human decided. All three reviewers find every AC met and no BLOCKER,
CRITICAL or HIGH finding. What remains is wording-level MINORs and three LOW design gaps for the follow-ups.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | resolution order `docs/adr/0010-unified-distribution-model.md:157-200`; file groups `:109-131`; responsibilities `:133-150`; lifecycle 6 × 5 `:277-284`; guarantees per route `:345-359` (G-TOOL-01 row names the Codex residual `:354`); `docs/architecture.md` "Distribution model (target, ADR 0010)" |
| AC-2 | ✅ met | seven answers `:325-343`; plugin role (c), (a)/(b) rejected `:289-319`; Gemini `:321-323`; R-10 facts `:84-90`; Contract 2 `:203-237` (F2 writes the version, pre-F2 hash list, F3 open question, provisional `G-VER-01` naming `--user`); Contract 3 hosts an F4 open question `:252-253` |
| AC-3 | ✅ met | compatibility table `:491-497`; `docs/install.md:116-161`: every route keeps working through 0.x with its step and notice; migration `/plugin disable` → `sdlc bind claude --user` → `sdlc doctor` → `/plugin uninstall` → per-repo bind (`install.md:135-148`, ADR flag 9 `:437-442`, Consequences `:464-466`, F5 `:565`, roadmap); edited pre-F2 launcher exception `install.md:159-161`, ADR `:495`. Wording MINORs below |
| AC-4 | ✅ met | gaps 1-12 `:502-539`; F1-F6 `:541-569`; `docs/roadmap.md` "Unified distribution (ADR 0010)" with the open questions; the S4 cross-check prints `ok` (verifier and code reviewer, each re-extracted from plan.md) |
| AC-5 | ✅ met (environmental) | only the ADR, the three docs and `.aiops/0050-…/` changed; `make check` (two runs): lint and typecheck pass, 1591 tests, 18 failures, exactly the logged environmental set (`PackageBuild` 13 "No module named build", `SmokeScript` 5 "ensurepip is not available", `plan.md:314`); `make build` exit 0; `sdlc validate 0050` clean. CI must confirm |

## Security
No exploit path today (documents only). Both round-3 MEDIUMs closed (one fixed, one a requirement, residual and F2
open question: F2's spec should treat it as blocking, since under Codex it turns every guard off). Spec flags 1-11
mitigated in the design, flag 8 partly with its residual named. For the follow-ups:
- [LOW] ADR `:186-195`, flag 8 `:410-415` (code: `lib/sdlc_engine/guards/paths.py:62-73`, `:212-222`): a missing engines record means "no engine bound", and a file-only `toolchain-paths` entry doesn't protect `~/.config/zouj-ai-sdlc` itself, so the agent can remove the directory and drop the cross-harness protection. → For F2: list the directory and its contents (as the `*/.opencode` pair), and treat a missing record as `G-FAIL-05` on a call from a launcher that passes a recorded engine.
- [LOW] ADR `:441-442`, F5 `:566`: "the session card reports no user-level hooks and no plugin" can't fire, as no hook runs then. → For F5: warn from the commands that do run (per-repo `bind claude`, `upgrade`, `repair`, `status`) and the projected `using` skill.
- [LOW] `docs/install.md:135-136`, ADR `:440-441`, `:493`: "with no Claude Code session open" contradicts `/plugin disable` and `/plugin uninstall`, which are in-session commands (both reviewers). → "close the session after `/plugin disable`", or the terminal forms if F5 confirms them; name the plugin argument.

## Plan conformance
S1-S8 one commit each in plan order; the round fixes touch only allowed files; Steps unchanged, so the plan gate stays
open. The Deviation log holds 15 rows, the missed round-3 row (`plan.md:325`) and the three round-4 rows (`:326-328`)
with `4ea981a`. The approved spec and the ADR now differ in those 15 logged places, each the human's decision: F2, F3
and F5 should take the ADR, not the spec, as their source.
- [MINOR] `plan.md:328` says the migration order is mirrored in `docs/architecture.md`; that file names `--user` only.

## Test-first evidence
- S1-S4 (`fceb0cd`, `f2dd93a`, `852afd3`, `f4d3116`): ✅ `Red:`/`Green:` lines.
- S5-S7 (`2ffeedc`, `03ea43c`, `b16ea92`): ⚠️ no `Red:` line; reconstructible from history.
- S8 (`159a223`): ⚠️ no proof output in the body.
- Round fixes `2a0b082`, `1f8579e`, `4ea981a`: ✅ red and green counts per item (`4ea981a`: 0 → 1, 3, 4, 1, 1 and
  1 → 0, 0, 0), the cross-check, 525 doc-reading tests, `validate`.
- The proofs remain scratchpad checks (R-14), so nothing in the repo guards the citations against drift (accepted).

## Fixes requested
None blocking. Wording fixes worth a follow-up commit, or carried into F2-F5:
1. [MINOR] `docs/install.md:129`: move "(refused while the plugin is enabled)" from the per-repo `sdlc bind claude` to `--user` (ADR `:280`, `:437`; all three reviewers).
2. [MINOR] ADR flag 5 `:392-393` and `docs/architecture.md:187` still say "pre-F3" template/launcher; Contract 2 says pre-F2.
3. [MINOR] `templates/scaffold/.claude/settings.json:12`, `README.md:175`: `init` and `setup` commit `enabledPlugins` at project scope, so a user-level `/plugin disable` doesn't stop the plugin there (fails closed: guards twice). → An F5 requirement: drop the project entry and define the scope the `--user` refusal reads.
4. [MINOR] the `secret_scan.py:28-29` citation is `:27-29`; a pre-F2 engine downgrade may block with `G-FAIL-04` on F2's version argument (precedent: "unbind before downgrading", 0039); the `plan.md:328` row above.
5. [LOW] the three security LOWs above, for F2 and F5.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | every AC met; wording MINORs on AC-3 (session, project scope, pre-F2) |
| Security | 25 | 23 | both MEDIUMs closed; three LOW design gaps for F2 and F5 |
| Test quality & test-first | 20 | 15 | S5-S8 lack recorded red; fix commits well evidenced |
| Plan conformance | 10 | 9 | all divergences logged with shas; one row overstates its reach |
| Maintainability | 5 | 4 | tables repeated across four files (the stale "pre-F3" shows the cost) |
| **Total** | 100 | 88 | PASS: ≥ 80, no BLOCKER or CRITICAL/HIGH, every AC met |
