---
id: 0024
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: ac5c9a03ec9f41f39e9fe973476e5f6deb50ef16
score: 96/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-05
---

# Review: Governance engine positioning and release 0.4.0

<!-- State 5 PRE-REVIEW, round 1. Written from the reports of three fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer), each given only the intent folder and the base branch (main = 606b22e), run at
     f8bcbbb, read-only. -->

## Summary
The identity is restated everywhere it appears, and the tree describes 0.4.0. Wording, version and tests only:
nothing under `lib/`, `hooks/`, `skills/`, `agents/`, `templates/`, `schemas/`, `docs/`, the workflows or the config
changed (R-8).
- **Verifier:** VERIFIED. All five ACs pass. `make check` 797 OK, 4 skipped; `make validate` and
  `scaffold-history.py --check` pass.
- **Code reviewer:** no BLOCKER or MAJOR, three MINOR findings.
- **Security reviewer:** PASS, 0 critical or high, one LOW: the gate wording.

**PASS (96/100).** Before the merge, the human decides on the security LOW. The Main features bullet says "only a human
opens a gate", and the Known gaps (an agent-started session typing a phrase, unsigned under `solo`) make that
stronger than the threat model allows. The release date (2026-12-05) is corrected if the merge lands later.

**Fixed before the PR, at zoujagger's request (56c339f, after the reviewers ran at f8bcbbb):** follow-ups 1 and 2.
- The gates bullet now says a gate opens on the human's typed phrase or `sdlc approve`. Under `team` and `strict`,
  CI accepts an approval only with the human's signature; under `solo`, a session the agent starts could type a
  phrase too, linked to Known gaps.
- The Current implementation bullet no longer repeats itself.

The commit changes only `README.md` and the plan's Deviation log. `make check` passes (797 OK, 4 skipped), and the
README checks hold: 34 links resolve, and the setup part is byte-equal to main's apart from the pin. `commit:` is
re-pinned to 56c339f. The scores stay as the reviewers gave them.

**Release date, at zoujagger's request (ac5c9a0, after PR #46 opened):** the CHANGELOG's `[0.4.0]` date moves
from 2026-12-05 to 2026-12-07; nothing else changed outside `.aiops/` (deviation logged). `tests/test_cli.py::Docs` and
`test_version_matches_changelog` pass. `commit:` is re-pinned to ac5c9a0.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_cli.py:1263` `test_governance_engine_positioning`: the phrase, "first native adapter" and "the only one today" (whitespace folded) in `plugin.json:4`, `marketplace.json:9`, `CLAUDE.md:3-5` and the README; no orchestration, guarantee, sandbox or zero-dependency in the manifests; in the README, no zero-dependency and "guarantee" only as "the hard guarantee". The `**Objective:**` bullet (deterrent, not a sandbox) is kept; "deterministic" is said of the core, never the agent |
| AC-2 | ✅ met | The same test (`:1283-1293`): the `**Main features**` lead line (`README.md:52-65`) comes before `## Start using` (`:67`), with exactly four top-level bullets, a link in each, and the core's names (`core.decide`, `ToolCall`, `Decision`, `adapters/claude_code.py`, `G-TEST-02`, `G-FAIL-`, the anchor, `docs/state-machine.md`, `docs/enforcement.md`, the gate chain). The README from `## Start using` on equals main's byte for byte with `v0.3.0` read as `v0.4.0` (verifier and code reviewer, by script); every relative link and anchor resolves; `## Start using` is still the first `##` heading |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:605` `test_version_matches_changelog`; `tests/test_cli.py:1421` `test_changelog_has_the_release` (README part: `**Status: 0.4.0.**`, "stable within 0.4.x", `@v0.4.0` twice, `checkout v0.4.0`, `"ref": "v0.4.0"`, no `v0.3.0`); `test_release_banner_is_not_prerelease` (`:1237`) green |
| AC-4 | ✅ met | `tests/test_cli.py:1421`: the `[0.4.0]` section names 0022, 0023 and 0024, the Upgrading list (jq, python3 >= 3.9, `G-FAIL-04`, name order); the `[0.3.0]` slice keeps 0021's checks; `[Unreleased]` holds no `### `; the compare links. `test_docs_describe_the_governance_core` (`:1307`) and `test_docs_describe_0023` (`:1343`) read `[0.4.0]`, the latter after `### Changed`. The moved entries equal main's `[Unreleased]` except the logged "Bash calls" fix (verifier, by script) |
| AC-5 | ✅ met | The `0.4.0` history entry equals `0.3.0`'s, main's entries unchanged, no other new key (verifier, code reviewer, security reviewer); `scaffold-history.py --check` up to date; the changed files are exactly the planned ones plus `.aiops/0024-*`; `make check` and `make validate` pass |

## Security
- **[LOW] `README.md` ~57, the "Human-in-the-loop gates" bullet: "only a human opens a gate (the typed phrase or
  `sdlc approve`)" says more than the threat model allows.** (security-reviewer)
  - **Scenario:** `docs/architecture.md` Known gaps ("A command or phrase typed into a session the agent starts"): an
    agent can run `claude -p "Plan Approved 0001"`, and the prompt hook can't tell it from a human's. Under `solo`
    no signature catches it. A `solo` adopter reading only the feature list may think no further control is needed.
  - **Mitigated in part:** the `**Objective:**` bullet still says the local hooks are a deterrent and the
    signed-approval CI audit is the hard guarantee.
  - **Fix:** qualify the sentence (for example "…; under `team` and `strict` the approval commit must also carry
    the human's signature"), or link it to the Known gaps entry.
- No other finding. The diff adds no injection, authz, secret, dependency or CI attack surface. The scaffold history
  entry is byte-identical to 0.3.0's, so `upgrade`/`repair`/`uninstall` still judge consumer files correctly. No
  workflow or permissions change. The `CLAUDE.md` diff is its opening sentence only.

| Spec flag | Mitigated? | Evidence |
|---|---|---|
| Overclaiming in the new positioning | Mostly | the manifest and README word bans in `test_governance_engine_positioning`; the Objective bullet kept; "the only one today" in all four places; the gate sentence is the LOW above |
| The scaffold CI pin names `v0.4.0` before the tag | Yes, by procedure | R-9 tags the merge commit and checks `git rev-parse v0.4.0^{commit}`; until then the audit fails closed |
| Upgrade: python3 for more hooks, jq for none | Yes | the `### Upgrading from 0.3.0` list; the "Bash calls" fix logged; an availability risk, not a safety one |
| Tag, release and repository description are public | Yes, by procedure | after the merge and the human's read of the rendered README; notes from the reviewed CHANGELOG section |
| `CLAUDE.md` is agent instruction | Yes | only lines 3-5 changed |
| CODEOWNERS and config | Yes | no CODEOWNERS, workflow, `.aiops/config*` or settings change |

## Other findings
- **[MINOR] `README.md:29-31`:** the Current implementation bullet repeats itself. "Claude Code, its first native
  adapter and the only one today, …" is followed by "Claude Code is the only execution environment supported today."
  → drop the trailing sentence. (code-reviewer)
- **[MINOR] `README.md:27`, `plugin.json:4`: "its core decides each guarded tool call" can read as though the SDLC
  gate checks also go through `core.decide`.** They don't yet: `engine.sh` → `sdlc hook pre-edit/pre-bash` →
  `guards.py` sits outside `core/`. The `plugin.json` text is the spec's own R-1 and holds if "core" means the Python
  engine: a precision note for a later wording pass. (code-reviewer)
- **[MINOR] Old wording outside this change's scope.** "AI-native SDLC workflow" remains in `hooks/engine.sh:18`,
  `lib/sdlc_engine/cli.py:1140` and `skills/using-zouj-ai-sdlc/SKILL.md:8`. R-8 rightly keeps them out of scope;
  this is a candidate follow-up. (code-reviewer)
- **[INFO] An unlogged wording addition:** the CHANGELOG hardening bullet adds "redirect targets included" beyond the
  plan's sketch. It is accurate (it matches 0023's entry). (verifier, code-reviewer)

## Plan conformance
- S1-S3 match the diff, with no out-of-scope changes (R-8). The Deviation log covers the real deviations:
  - the Main features lead line in place of a heading (`test_onboarding_docs`);
  - the red test's bullet-split bug;
  - "Bash calls" dropped from the moved 0023 entry (stress-test decision 1);
  - the S3 results, including the fourth, permanent skip of `BashRule.test_constants_are_the_scripts_values` since
    0023 merged (a candidate for the next intent).
- Open: the release date, 2026-12-05, is corrected and logged if the merge lands later (spec R-6).

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | 8695fd5 (`tests/test_cli.py` only; `'deterministic ai sdlc governance engine' not found`) | 0d32925 |
| S2 | 1d399ea (the two test files only; `'0.3.0' != '0.4.0'`, IndexError for the missing `[0.4.0]` section) | 00ff107 |
| S3 | n/a (verification) | f8bcbbb |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | every AC met; −1 for the "core decides every guarded call" precision note |
| Security | 25 | 24 | the gate sentence overstates the threat model (LOW); everything else wording-only with no new surface |
| Test quality & test-first | 20 | 19 | structural tests (four linked bullets, byte-equal setup part) and a clean red → green history; the AC-2 name checks scan everything above `## Start using`, not just the list |
| Plan conformance | 10 | 10 | every deviation logged |
| Maintainability | 5 | 4 | the repeated sentence in the Current implementation bullet |
| **Total** | 100 | **96** | PASS needs ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Follow-ups (not blocking)
1. ~~**LOW:** qualify "only a human opens a gate"~~: done in 56c339f.
2. ~~**MINOR:** drop the repeated sentence in the Current implementation bullet~~: done in 56c339f.
3. **MINOR:** a later wording pass on "core decides every guarded tool call" once the gate checks move onto the core,
   and on "AI-native SDLC workflow" in `engine.sh`, `cli.py` and the `using-zouj-ai-sdlc` skill.
4. **Next intent:** the fourth skip, `BashRule.test_constants_are_the_scripts_values`, which can't run now that no
   bash `guard-bash.sh` is left.
