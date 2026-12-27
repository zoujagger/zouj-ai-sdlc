---
id: 0050
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: da9f8c096a2dc6319f0efaabf78c2b7bbaee7a38
score: 81/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-27
---

# Review: Unified Distribution Model (round 3)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 3 checks the round-2 fixes (`1f8579e`, `da9f8c0`). All twelve landed, about forty citations match the code, and
nothing reads as shipped. The verifier finds every AC met. The code reviewer and the security reviewer both find the
compatibility and migration path still broken in two places: F2's launchers would be blocked by F3, and the plugin
migration order can't be followed and omits `--user`, which would leave no always-on guards. The security reviewer
also finds that a Codex agent can re-point its own launcher. Verdict CHANGES_REQUESTED: AC-3 partial, MAJOR findings.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | Context `docs/adr/0010-unified-distribution-model.md:30-38`; file groups `:109-131`; responsibilities `:133-150`; Contracts 1-3 `:152-252`; lifecycle table 6 × 5 `:254-269`; guarantees per route `:327-341`; `docs/architecture.md` "Distribution model (target, ADR 0010)"; about forty citations re-checked (both reviewers) |
| AC-2 | ✅ met | seven answers `:307-325`; plugin role `:271-301`; Gemini `:303-305`; R-10 facts `:84-90`; Contract 2 messages, provisional `G-VER-01` `:194-223` |
| AC-3 | ⚠️ partial | compatibility table `:462-472`, `docs/install.md:117-150`. The verifier rates it met with a MINOR; the code reviewer (MAJOR) and the security reviewer (MEDIUM) show the Codex/OpenCode path breaks for launchers F2 writes, and the plugin migration path can't be followed and omits `--user` (`install.md:135-137`, ADR `:262`, `:468`) |
| AC-4 | ✅ met | gaps 1-12 `:477-514`, F1-F6 `:516-540`, `docs/roadmap.md:111-143`; the S4 cross-check prints `ok` (named 1-9, 12; accepted 9, 10, 11) |
| AC-5 | ✅ met | only the allowed files changed; `make check`: lint and typecheck pass, 1591 tests, 18 failures, the logged environmental set only (`PackageBuild` 13, `SmokeScript` 5); `make build` exit 0; `sdlc validate 0050` clean. No CI run yet |

## Security
No exploit path today (documents only). For the follow-ups:
- [MEDIUM] ADR `:159-165`, `:182-183`, flag 9 `:405-418` (code: `lib/sdlc_engine/projections.py:2024-2026`, `lib/sdlc_engine/approvals.py:23-30`): a Codex agent copies the engine under `~` (not world-writable, not a toolchain path), edits it, and runs its `sdlc repair`; Codex sets no marker, so the CLI rewrites `.codex/sdlc-hook.sh` with the agent's engine and appends it to the engines record ("only the human's commands write it" doesn't hold); Codex's `/hooks` trust pins `hooks.json`, not the launcher body, so the swap is silent. At v0.7.4 the agent's `bind codex` writes the fixed template. → `bind`, `repair` and `upgrade` record only an engine matching a static `toolchain-paths` glob (uv, pipx, pyenv, the plugin cache) or one already in the human-written record; re-pointing a launcher is human-only like flag 9; put the recorded interpreter and engine path in the `hooks.json` command text so Codex's trust forces a `/hooks` review; correct `:183` and name the residual in flag 9 and the G-TOOL-01 row.
- [MEDIUM] `docs/install.md:135-137` vs ADR `:468`: the plugin migration omits `sdlc bind claude --user`; after F5, a user following it removes the plugin with no user-level hooks, and the always-on guards stop in every repo with no warning. → Add `--user`; state one safe order in both places (`/plugin disable`, `sdlc bind claude --user`, `sdlc doctor` showing the user-level hooks, then `/plugin uninstall`); F5 makes "no user-level hooks and no plugin" an error in `sdlc doctor` and the session card.

## Plan conformance
S1-S8 one commit each in plan order; the round fixes touch only allowed files; the Deviation log holds the four round-3 rows and the two round-1 rows that were missed, with shas.
- [MINOR] two round-3 scope additions aren't logged: F3's `sdlc approve` warning (ADR `:337`, `:529`) and flag 6's procedure moving to `--user` (`:381-383`).

## Test-first evidence
- S1-S4 (`fceb0cd`, `f2dd93a`, `852afd3`, `f4d3116`): ✅ `Red:`/`Green:` lines.
- S5-S7 (`2ffeedc`, `03ea43c`, `b16ea92`): ⚠️ no `Red:` line; reconstructible from history.
- S8 (`159a223`): ⚠️ no proof output in the body.
- Round fixes `2a0b082`, `1f8579e`: ✅ red and green counts per item, the cross-check, 525 doc-reading tests, `validate`.
- The proofs remain scratchpad checks (R-14), so nothing in the repo guards the numbers and citations against drift.
- The verifier's probe running the engine module as `__main__` was refused by G-GATE-07; it read the source instead.

## Fixes requested
1. [MAJOR] ADR `:198-204`, `:470`, `docs/install.md:145-150`: launchers F2 writes record each machine's interpreter and engine directory but no version (that arrives with F3), so their bytes never match the shipped hash list, and after F3 every repo repaired under F2 hits `G-VER-01`. → F2 already writes the version argument, or F2 launchers are hashed with the recorded fields normalised, or F2 and F3 ship together; say which in Contract 2, the compatibility row and the F2/F3 scopes.
2. [MAJOR] the plugin migration order (both reviewers; security MEDIUM above): "`sdlc bind claude` (refused while the plugin is enabled), then `/plugin uninstall`" can't be done in that order, the reverse opens a window without guards, `install.md` omits `--user`, and which command is refused is unclear (ADR `:262` vs `:468`). This text comes from the approved spec's rollout: log the change.
3. [MEDIUM] the Codex launcher re-point (security finding above).
4. [MINOR] ADR `:205-208` vs `:216`: what a minor mismatch does for projections bound at F3 or later, since they're never compared per guard call (R-5 says projected skills fail closed).
5. [MINOR] ADR `:204`, `install.md:145-150`: a pre-F3 launcher the human edited blocks after F3; name the exception and the procedure (`sdlc repair` keeps modified content, ADR 0008).
6. [MINOR] ADR `:217-219` vs `:381-383`: the `G-VER-01` procedure names `sdlc upgrade`; the user-level fix is `--user`.
7. [MINOR] ADR `:233-235`: the network call names one host but checks PyPI too; name both.
8. [MINOR] ADR `:51-53`: "Four more modules" lists five; three test `defaults/`, two read through `PLUGIN_ROOT`, and `secret_scan.py` reads `CLAUDE_PLUGIN_ROOT` first.
9. [MINOR] ADR `:412-414`: "Text can't tell a per-repo `bind claude` from a user-level one" contradicts the `--user` design; reword.
10. [MINOR] ADR `:179-187`: the engines record has no removal rule (`unbind`, `upgrade`), nor says whether the agent's per-repo `bind`/`repair` writes it.
11. [MINOR] `docs/architecture.md` today → target row omits `--user`; ADR `:64-65` double blank line; the two unlogged scope additions.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-3 partial (fixes 1, 2); projection fail-closed undefined |
| Security | 25 | 21 | two MEDIUM in the target model (security reviewer; code reviewer proposed 22) |
| Test quality & test-first | 20 | 15 | S5-S8 lack recorded red; the fix commits' evidence is good |
| Plan conformance | 10 | 8 | two small unlogged scope additions |
| Maintainability | 5 | 4 | module count, the G-GATE-07 rationale, a double blank line; tables repeated across four files |
| **Total** | 100 | 81 | PASS needs ≥ 80, no BLOCKER, every AC met: AC-3 partial and MAJOR findings, so CHANGES_REQUESTED |
