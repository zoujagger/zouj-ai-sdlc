---
id: 0021
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 272bc9b
score: 95/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-01
---

# Review: Release 0.3.0

<!-- State 5 PRE-REVIEW. As in 0018 and 0019, written in the implementing session, not by a fresh-context reviewer:
     the three personas' checklists were applied to `main...272bc9b` (main = 32c5ea0) and every result was re-run.
     The human may ask for a fresh-context review before merging. -->

## Summary
The release moves to 0.3.0: `plugin.json`, the README status line and four pins, a dated `[0.3.0]` CHANGELOG section
holding 0020's entry with a lead line on why it's a minor release, the scaffold history and the two release tests.
No engine, hook, skill, template or schema changes. **PASS, 95/100**: every AC is met, no BLOCKER and no
CRITICAL/HIGH/MEDIUM finding.

Re-run: `make check` (662 OK, 3 skipped); `make validate` (passed, one existing warning: root `CLAUDE.md`, also on
main); `scaffold-history.py --check` (up to date).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `plugin.json:3` `0.3.0`; `CHANGELOG.md:8` `## [0.3.0] - 2026-12-01` newest; links `[Unreleased]: …/compare/v0.3.0...HEAD` and `[0.3.0]: …/compare/v0.2.1...v0.3.0`; `test_shell_hooks.py::ShellHooks::test_version_matches_changelog`, `test_cli.py::Docs::test_changelog_has_the_release` pass |
| AC-2 | ✅ met | `[Unreleased]` is an empty heading; the 0.3.0 section's lead line names `.aiops/0020-guard-fail-closed/` and `G-FAIL-03/05/06`, and `### Fixed` is 0020's entry moved unchanged (the diff adds only the heading and lead line above it); `test_changelog_has_the_release` checks the folder and the three ids |
| AC-3 | ✅ met | `README.md:3` `**Status: 0.3.0.**` … `stable within 0.3.x`; `@v0.3.0` at `:78` and `:86`, `checkout v0.3.0` at `:95`, `"ref": "v0.3.0"` at `:167`; no `v0.2.1` left; same test |
| AC-4 | ✅ met | the `0.3.0` history entry equals `0.2.1`'s and every `main` entry is unchanged, no other new key; `git diff --name-only main...HEAD` lists only S1's files and `.aiops/0021-*`; checks green (Deviation log, S2) |

**Claims check:** the lead line's causes match 0020's entry: a missing or broken `lib.sh` (`G-FAIL-05`), an
unusable pattern list (`G-FAIL-06`, `G-FAIL-03` for the scan's lists), a path that can't be resolved (`G-FAIL-05`).
An earlier draft also named a crashing parser (that is `G-FAIL-02`, which predates 0020) and a missing GNU
`realpath` (which 0020 makes work, not block); both were removed before the S1 commit.

## Security
None found. No engine, hook, guard, approval, secret-path or CI-audit file changed.

Spec flags:
- **Pins to a tag that doesn't exist yet:** installs fail closed until R-7 tags right after the merge.
- **Unsigned tag:** as in earlier releases; the signed approvals and the CI audit carry the guarantee.

The three approval commits (ab72258, e158ce3, 67e1ef6) each touch one file and carry an `AIOps-Approval` trailer
with the matching digest.

## Plan conformance
- S1 changed exactly the planned files; S2's commands and results are in the Deviation log.
- No deviation logged; the lead-line correction happened before S1's commit, so the plan's description still holds.

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | 6bf6b5c (both release tests fail `'0.2.1' != '0.3.0'`) | e6cc3fd |
| S2 | n/a (verification) | 272bc9b (`plan.md` only) |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | every AC met; the lead line's claims match 0020 |
| Security | 25 | 25 | trust model unchanged |
| Test quality & test-first | 20 | 18 | red before green; the section is pinned by ids, not full text |
| Plan conformance | 10 | 10 | file-by-file as planned |
| Maintainability | 5 | 2 | review written in the implementing session, not fresh context |
| **Total** | 100 | **95** | PASS needs ≥ 80, no BLOCKER, every AC met |
