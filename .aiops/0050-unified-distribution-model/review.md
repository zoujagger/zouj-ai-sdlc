---
id: 0050
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 159a22331773a49dab77f139a16e55844f51ffaf
score: 78/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-27
---

# Review: Unified Distribution Model

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
A documents-only change: ADR 0010 (new, `Proposed`), and target sections in `docs/architecture.md`,
`docs/install.md` and `docs/roadmap.md`. Nothing runs differently, and nothing reads as shipped. The verifier found
every AC met. The code reviewer found two MAJOR problems in the ADR: a statement contradicted by the code (root
`templates/`), and a contradiction between Contract 2 and the compatibility promise. The security reviewer found
two MEDIUM omissions that F2 and F5 would copy. Verdict CHANGES_REQUESTED: two ACs are partial and the total is
below 80.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | Context table `docs/adr/0010-unified-distribution-model.md:32-37`, responsibilities `:117-134`, Contracts 1-3 `:136-195`, lifecycle table `:202-209` (6 × 5, no empty cell), guarantees per route `:273-282`; `docs/architecture.md` "Distribution model (target, ADR 0010)". Weakened by factual errors at `:105-106` (root `templates/` "only the engine reads them") and `:109-113` (`.claude-plugin/` generated from `resources/`): code-reviewer findings 1 and 3 |
| AC-2 | ✅ met | seven answers in the intent's order `:250-266`; (c) with the reason, the table, (a) and (b) rejected `:214-244`; R-10 facts dated `:78-84`; Gemini `:246-248` |
| AC-3 | ⚠️ partial | compatibility table `:379-385`, `docs/install.md` "If you use … today". Contradicted by Contract 2 `:167` (an integration with no version counts as a minor mismatch, so today's Codex/OpenCode launchers, `codex-hook.sh:13`, would be blocked once F3 ships, against `:383` "an old launcher keeps running"), and by F1 removing root `templates/`, which the plugin's `/adr`, `/review`, `/retro` skills read |
| AC-4 | ✅ met | `docs/roadmap.md` "Unified distribution (ADR 0010)", F1-F6 in order with gaps; ADR gaps 1-12 `:390-424`; the S4 cross-check with the roadmap prints `ok` (named 1-9, 12; accepted 9, 10, 11) |
| AC-5 | ✅ met | `git diff --name-only main...HEAD`: the ADR, three docs, `.aiops/0050-…/` only. `make check`: lint and typecheck pass; 1591 tests, the 18 logged environmental failures (`PackageBuild`, `SmokeScript`); a 19th, `test_cli.Migration0029.test_this_repos_done_intents_still_pass`, came only from this file's unfinished draft and passes in a clean clone at 159a223 (verifier). `sdlc validate 0050` clean at 159a223 |

## Security
No exploit path today (documents only). For the follow-ups that copy the ADR:
- [MEDIUM] `docs/adr/0010-unified-distribution-model.md:205`, `:207`, `:209`, `:141-145`, `:325-332`: the agent's `sdlc bind claude`, `unbind claude`, `upgrade` and `repair` of the user-level hooks and launcher aren't stated as human-only. An agent's `unbind claude` would turn the guards off in every repo, and a `bind` run from an engine copy it wrote (`/tmp/e`) would record that engine (Contract 1 step 1, `sys.executable`). → In flags 9 and 11 and the guarantees table's human-only row (F5): user-level writes, removals and re-pointing are human-only (CLI refusal under the agent markers, G-GATE-07); run by the agent, `bind claude` writes only per-repo projections; step 1 records an engine only outside every project root and outside world-writable directories.
- [MEDIUM] `:154-157`, `:289-294`: Contract 1 protects `sys.prefix` but not the base interpreter of a venv or uv tool (uv-managed Python, pyenv: user-writable, outside `toolchain-paths`); an edited stdlib module would run in every hook and in `sdlc approve`. → Add `sys.base_prefix`, `sys.base_exec_prefix`, `sys.exec_prefix` and the real `sys.executable` directory to the protected roots; F2 adds `*/.local/share/uv/*`, `*/.pyenv/versions/*` to `defaults/toolchain-paths`.
- [LOW] `:278`, `:208-209`, `:321-324`: G-TOOL-01 "kept" for the human's terminal `sdlc` holds only when it is the bound engine; `uvx` does cache an environment (`~/.cache/uv/`). → Name the residual in the cell and flag 8; fix the uvx cells; F3's `doctor`/`approve` warn when the running engine isn't the recorded one (code-reviewer finding 5 concurs).

## Plan conformance
S1-S8 done, one commit each in plan order, each touching only its listed file and the plan's ticks; S5-S7 sections placed as planned. Both deviations logged. No out-of-scope file. [MINOR] `plan.md` Deviation log's Commit column says "S1", "S8" rather than shas (`fceb0cd`, `159a223`).

## Test-first evidence
- S1-S4 (`fceb0cd`, `f2dd93a`, `852afd3`, `f4d3116`): ✅ `Red:`/`Green:` lines in each commit body.
- S5-S7 (`2ffeedc`, `03ea43c`, `b16ea92`): ⚠️ no `Red:` line in the commits; the red is reconstructible from history (the `grep -c` checks return 0 before each commit) and was run in session, but isn't recorded.
- S8 (`159a223`): ⚠️ no proof output in the commit body; the reviewers' own runs confirm it.
- The proofs are scratchpad checks and `grep` lines (no test file may change), so nothing in the repo guards the gap and follow-up numbers against drift.

## Fixes requested
1. [MAJOR] ADR `:105-106`: root `templates/` is read by the plugin's skills and agents through `${CLAUDE_PLUGIN_ROOT}/templates/…` (`skills/adr/SKILL.md:12`, `skills/review/SKILL.md:20`, `skills/retro/SKILL.md:14`, `agents/release-manager.md`); move it to "Generated, then removed (1.0)", or have F1 point the claude-code mapping's assets at `resources/templates/`; carry it into F1's roadmap scope.
2. [MAJOR] ADR `:167` vs `:383`: state that a pre-F3 launcher with no version argument warns with the `sdlc repair` notice until 1.0, and only an unreadable version from an F3-or-later integration counts as minor; mirror it in `docs/install.md`.
3. The two security MEDIUMs and the LOW above.
4. [MINOR] ADR `:109-113`: `marketplace.json` and `icon.png` have no source in `resources/`; name it or keep them hand-edited until 1.0.
5. [MINOR] ADR `:139` vs `:146`: say whose environment counts, and whether `ZOUJ_SDLC_LIB` still outranks the recorded location.
6. [MINOR] ADR `:186-188`: the install line needs `-r <pin file>`.
7. [MINOR] ADR `:48`, `:73`: cite `adapters/claude_code.py:32-34`, not `:34-36`; `cli.py:531-536` should be `:531-537`.
8. [MINOR] ADR `:419-424`: gaps 11 and 12 cite no evidence in the intent's Problem; cite the spec's decisions or ADR 0003/0004, and say so.
9. [MINOR] ADR `:6`: "Amends (proposed)" is a new term; precedent is "Supersedes in part:" (ADR 0006 → 0003).
10. [MINOR] ADR `:88`: rewrap the 162-character line; Deviation log commit shas; `Red:`/`Green:` lines in the fix commits.

Fixes 2, 5 and 6 change text copied from the approved spec (Contract 2's rule, Contract 1's input, Contract 3's install line): whether the spec is amended first is the human's decision.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | AC-1 and AC-3 partial (fixes 1, 2, 4) |
| Security | 25 | 20 | two MEDIUM and one LOW omissions in the target model (security reviewer; code reviewer proposed 23) |
| Test quality & test-first | 20 | 14 | S5-S8 lack recorded red runs; proofs are scratchpad checks |
| Plan conformance | 10 | 9 | Deviation log commit column |
| Maintainability | 5 | 4 | one overlong line; tables repeated across the ADR and three docs |
| **Total** | 100 | 78 | PASS needs ≥ 80, no BLOCKER, every AC met |
