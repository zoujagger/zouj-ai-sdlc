---
id: 0050
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 9016ec578e6d7eceeb6ef7e95255863718cff368
score: 80/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-27
---

# Review: Unified Distribution Model (round 2)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 2 checks the round-1 fixes (`2a0b082`, `9016ec5`) to ADR 0010 and the three docs. Every round-1 item landed,
the citations all match the code, and nothing reads as shipped. The verifier finds every AC met. The code reviewer
finds three new MAJOR contradictions in the ADR (Contract 2's legacy rule misses the projections, flag 9's
G-GATE-07 scope, Contract 3's wheel hash) and two round-1 divergences missing from the Deviation log. The security
reviewer finds one MEDIUM (a second bound engine left unprotected) and three LOW. Verdict CHANGES_REQUESTED: AC-3 is
partial, and MAJOR findings remain, although the total reaches 80.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | Context table `docs/adr/0010-unified-distribution-model.md:30-38`; one build, one source per file group `:104-124` (root `templates/` "Generated, then removed" `:111-117`); responsibilities `:126-143`; Contracts 1-3 `:145-219`; lifecycle table 6 × 5 `:221-236`; guarantees per route `:293-307`; `docs/architecture.md` "Distribution model (target, ADR 0010)". Internal contradictions remain (findings 2, 5, 6 below) |
| AC-2 | ✅ met | seven answers in the intent's order `:274-291`, matching `intent.md:121-139`; (c) with the reason, (a) and (b) rejected `:238-268`; R-10 facts dated `:79-85`; Gemini `:270-272`; Contract 2 messages and provisional `G-VER-01` `:180-202` |
| AC-3 | ⚠️ partial | compatibility table `:411-421`; legacy launchers warn `:184-190`; `docs/install.md` "If a repo is bound for Codex or OpenCode today". The verifier rates it met; the code reviewer shows the exemption covers the launcher only: the projected skills and agents of a 0.7.x bind record `version: 0.7.x` in the ledger (`projections.py:233`), and Contract 2 counts them as integrations, so an F3-minor upgrade still blocks every guard call in such a repo (finding 1) |
| AC-4 | ✅ met | ADR gaps 1-12 `:426-463`, follow-ups `:465-484`; `docs/roadmap.md` F1-F6 in order, each naming its gaps; the S4 cross-check prints `ok` with and without the roadmap (verifier) |
| AC-5 | ✅ met | `git diff --name-only main...HEAD`: the ADR, three docs, `.aiops/0050-…/` only. `make check`: lint and typecheck pass; 1591 tests, 18 failures, exactly the logged environmental set (`PackageBuild` 13, `SmokeScript` 5); `make build` exit 0; `sdlc validate 0050` clean. No CI run yet (no PR) |

## Security
No exploit path today (documents only). For the follow-ups that copy the ADR:
- [MEDIUM] ADR `:169-175`, `:314-321`, `:349-355`, `:303`: Contract 1 protects only the engine that runs the call. With Claude Code bound to a pip-venv or pipx engine (`~/.venvs/…`, `~/.local/share/pipx/…`) and Codex bound to another, a Codex agent can write into the Claude engine; the user-level hooks and the approval phrase then run it in every repo. At v0.7.4 the Claude engine sits in `*/.claude/plugins/*`, refused under every harness, so this is a regression in the target. → Protect every engine location recorded on the machine (one user-level record under a toolchain path, within the one-read budget), or let `bind` record only engines under a static toolchain glob (add `*/.local/share/pipx/*` and a documented venv location) and refuse others; state the cross-harness case in flag 8 and the G-TOOL-01 row.
- [LOW] ADR `:362-367`, `:305`: "human-only" `bind`/`unbind claude` doesn't hold under Codex (no marker; no hooks outside bound repos), so a Codex agent can `sdlc unbind claude` or `bind claude` from an engine copy under `~`. Same class as today's direct `~/.claude` writes. → Name the residual in flag 9 and the human-only row; F5 must not treat `bind`'s location check as the protection.
- [LOW] ADR `:184-190`: how a legacy launcher is recognised is undefined; "no version argument = legacy" would let a tampered launcher downgrade every minor mismatch to a warning. → Legacy = no version argument **and** bytes equal to a released pre-F3 template hash shipped with the engine (not the per-repo ledger: user-level launchers have none); anything else with no version is `G-VER-01`.
- [LOW] ADR `:207`, `:216-217`, `:330-333`: the CI pin's hash is trusted on first use when `sdlc upgrade` writes it. → F4 states the hash's source and check (the release's Trusted Publishing attestation or the GitHub release asset) and shows version and source in the pin pull request.

## Plan conformance
S1-S8 match the plan, one commit each, each touching only its listed file; `2a0b082` touches only allowed files; the three Contract divergences are logged with `2a0b082`, and the Commit column now holds shas.
- [MAJOR] `plan.md` Deviation log: two divergences from the approved spec and plan in `2a0b082` aren't logged (code reviewer MAJOR; verifier LOW): (a) root `templates/` moved from "removed" (spec Target model, plan S2 item 1) to "Generated, then removed (1.0)", and `marketplace.json`/`icon.png` made "hand-edited until 1.0" where the spec says `.claude-plugin/` is generated; (b) the plan's S1 proof requires `- Amends (proposed):`, now `- Supersedes in part (proposed, …)`. → Add rows for both, commit `2a0b082`.

## Test-first evidence
- S1-S4 (`fceb0cd`, `f2dd93a`, `852afd3`, `f4d3116`): ✅ `Red:`/`Green:` lines.
- S5-S7 (`2ffeedc`, `03ea43c`, `b16ea92`): ⚠️ no `Red:` line recorded; reconstructible from history.
- S8 (`159a223`): ⚠️ no proof output in the body.
- Round-1 fix (`2a0b082`): ✅ `Red:` and `Green:` counts per item, the cross-check, 525 doc-reading tests OK.
- Proofs remain scratchpad checks (R-14 allows no test change), so nothing in the repo guards the numbers against drift.

## Fixes requested
1. [MAJOR] ADR `:181-190`, `docs/install.md`, roadmap F3: one rule for everything bound before F3, launcher and projections alike (warn through 0.x, minor from 1.0), with the legacy launcher recognised by a released template hash shipped with the engine (security LOW).
2. [MAJOR] ADR `:363-367` (flag 9), `:229`, `:305`: say which layer refuses what. G-GATE-07 matches text and can't tell user-level from per-repo work; either the CLI refuses the user-level part under the agent markers and G-GATE-07 refuses only `unbind claude` and an explicit user-level flag, or G-GATE-07 refuses every `bind claude` and the "run by the agent" clauses go. Keep the agent's per-repo `upgrade`/`repair`. Name the Codex no-marker residual (security LOW).
3. [MAJOR] ADR `:207`, `:216` (Contract 3): an installed engine can't know its own wheel's hash. State the source (a hash list the release publishes, a PyPI lookup in the human's terminal as a stated network call, or the human pasting it), what `init` writes without one, and how the hash is checked (security LOW).
4. [MAJOR] Deviation log: the two unlogged divergences above.
5. [MEDIUM] the second bound engine (security finding above), in Contract 1, flag 8, the G-TOOL-01 row and F2's scope.
6. [MINOR] ADR `:211`: `python -I -m sdlc_engine.cli` runs nothing today (no `__main__`); say F4 adds it or uses the console script, and that the job fails unless the audit ran.
7. [MINOR] ADR `:188-190` vs `:176`: the legacy check's reads exceed "no I/O beyond what the hook reads" and Cost; budget them or use the shipped hash list.
8. [MINOR] "interpreter prefix" singular at ADR `:276`, `:303`, `:370`, `docs/architecture.md:183`, `:209` → "the interpreter's prefixes (Contract 1)".
9. [MINOR] ADR `:43-50`, `:435-437`, `:107-108`: the lookup inventory misses `secret_scan.py:29`, `stacks.py:28`, `audit.py:176`, `rules.py:11-12`, `lifecycle.py:138`, `:499`, and the tooling reading the root copies (`Makefile:19`, `scripts/scaffold-history.py:68`, `.github/CODEOWNERS:4`, tests): list them for F1 or say "at run time".
10. [MINOR] ADR `:58`: `sdlc --version` reads `plugin.json` through the plugin-root lookup, not the packaged copy only.
11. [MINOR] carry F3's `sdlc approve` warning and F2's location refusal and `toolchain-paths` entries into the ADR's follow-up list and the roadmap.
12. [MINOR] `docs/architecture.md` `:184-186`: mention the legacy-launcher warning and that the user-level binding is human-only.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-3 partial (fix 1); contradictions F3, F4 and F5 would copy (fixes 2, 3, 7) |
| Security | 25 | 21 | one MEDIUM, three LOW in the target model |
| Test quality & test-first | 20 | 15 | S5-S8 lack recorded red; the fix commit's evidence is good |
| Plan conformance | 10 | 7 | two unlogged divergences |
| Maintainability | 5 | 4 | singular "prefix" drift; tables repeated across four files |
| **Total** | 100 | 80 | PASS needs ≥ 80, no BLOCKER, every AC met: AC-3 partial and MAJOR findings, so CHANGES_REQUESTED |
