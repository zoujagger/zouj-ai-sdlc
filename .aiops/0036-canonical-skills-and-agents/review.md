---
id: 0036
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 7c05694adda93b4a828da90a4f2c29f835148b83
score: 87/100
reviewers: code-reviewer, security-reviewer, verifier (fresh-context subagent, round 2); the implementing session reran the N-1 reproduction
created: 2026-12-18
---

# Review: Canonical, harness-neutral skills and agent role contracts (round 2)

## Summary
Round 2 checks the fixes since the round-1 review (`40b4e8c`, CHANGES_REQUESTED, 79/100) at `7c05694`.

The four blocking findings are fixed:
- **R3-1:** JSON targets whose owners sit under different parents unbind in any order.
- **R3-2:** a user's TOML line ending is kept.
- **R3-3:** values that would inject tools or front-matter lines are refused, and rendering re-reads its own output.
- **R3-7:** the mapping holds the Claude front-matter keys.

No BLOCKER, CRITICAL or HIGH finding is open, and the score rose to 87.

The verdict stays **CHANGES_REQUESTED** for one MEDIUM, N-1: the R3-2 fix broke byte-identical restore for one TOML shape. Round 1 restored it correctly. The shape is an existing file with no final newline, two owners, and the first-bound owner unbinding first. That leaves AC-1 partial. The implementing session reran the reproduction and confirmed it.

Review method: a fresh-context subagent treated the commit messages and the Deviation log as claims to check. It ran its own stress scripts, and ran the round-2 tests against the tests-only commit `2373edf` and against `main`'s engine.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ⚠️ partial | **JSON fully met:** 48 shapes, every bind and unbind order, 0 failures. Covered: disjoint, nested and shared parents, three owners, new, LF, CRLF, compact and `{}` files, and a 0.6.0 owner-level ledger. **TOML:** R3-2's user-edit cases pass, but **N-1** fails (`tests/test_projections.py::SharedTargetsRound2` doesn't cover it). |
| AC-2 | ✅ met | `tests/test_canonical.py::SkillValidation`, `::ClaudeTree::test_tree_validates`; `scripts/canonical.py --validate` reports 0 problems. |
| AC-3 | ✅ met | `::AgentValidation`, `::Round2::test_command_pattern_injection_refused`, `::test_list_and_front_values_refused`, `::test_render_rechecks_front_matter`. The reviewer's example, `(`, `)`, `,`, `"` and control characters are refused, and `_recheck` catches newline injection through every value and through a mapping placeholder. Hardening gaps N-2 to N-5 are LOW. |
| AC-4 | ✅ met | All 37 generated files equal `git show main:<path>`. `::ClaudeTree`, `::Script` and `::Round2::test_mapping_holds_the_keys` pass; `--check`, `--write` and `--validate` behave as specified. |
| AC-5 | ✅ met | `make check`: 1,160 tests OK, exit 0. `bin/sdlc validate --all --ci --base main`: 35 intents, 0 errors. The CLI still has 23 commands; nothing imports `canonical`; the boundary diff is empty; every changed Python file parses as 3.9. |

## Security
- **Round-1 findings:**

  | Finding | Status | Evidence |
  |---|---|---|
  | R3-1 (HIGH) | **fixed** | `_prune` only removes parent entries that no remaining key needs, so it can't widen what removal deletes. Six tampered entry-level facts are refused with the file's bytes unchanged, nothing saved, and status `modified`. |
  | R3-2 (MEDIUM) | **fixed, regression N-1** | The updated 0035 expectation (`"k = 1\n"`) is correct, and its tamper half still holds. |
  | R3-3 (MEDIUM) | **fixed, gaps N-2 to N-5** | Fullwidth lookalikes render only inside `Bash(…)`, where they do no harm. |
  | R3-7 (MEDIUM) | **fixed** | `skill.front` and `agent.front` hold the keys, their order and the templates. `canonical.py` names no Claude key. |
  | R3-4, R3-5, R3-6, R3-8 (LOW) | open | R3-4 (`created_parents: 5` → TypeError after the write) and R3-6 (`skills/intent/notes.md` not reported) reproduced again. All four are recorded only in this review. |

- **[MEDIUM] N-1 `lib/sdlc_engine/projections.py` `TomlKind._cut`: a no-final-newline file with two owners doesn't restore byte for byte.**
  - **Reproduction (confirmed):** `c.toml` holds `a = 1`. Bind codex, then gemini. Unbind codex, then gemini, and the file is `a = 1\n`. In the other order it is `a = 1`.
  - **History:** round 1 restored this shape; `main` gives `a = 1\n\n`.
  - **Cause:** codex's `\n\n` separator is only partly cut because gemini's table follows. Gemini's own `\n` is then cut whole, and the leftover newline stays.
  - **Fix:** a separator belongs to its position. When the table after ours belongs to another recorded owner, hand our separator to that owner and drop theirs. Alternatively, record "had no final newline" on the entry. Test first, both orders, LF and CRLF.
- **[LOW] N-2 `lib/sdlc_engine/canonical.py` `CONTROL_RE`, `PATTERN_BAD_RE`: only ASCII control characters are refused.**
  - U+2028, U+2029 and U+0085 inside a command pattern pass validation and `_recheck`.
  - PyYAML (YAML 1.1) reads them as line breaks, which would give unrestricted `Bash`. It isn't confirmed whether Claude Code's parser does the same.
  - **Fix:** an allow-list for patterns, and refuse C1 controls and Unicode line separators in every value.
- **[LOW] N-3 `canonical.py` `_recheck`: the tools check splits only on `", "`.** With validation bypassed, `a),Bash,Bash(x` passes it. Values aren't rechecked. **Fix:** compare the tools entry exactly, splitting on `,` and stripping.
- **[LOW] N-4: a backslash in `arguments` isn't refused.** `abc\` renders an unterminated YAML string that swallows the next line. **Fix:** refuse `\` as well as `"`.
- **[LOW] N-5 `canonical.py` `_front`: placeholders are filled inside text that was already filled.**
  - A description containing `{tools}` gets the tool list put into it.
  - A skill description containing `{arguments}`, with no arguments, makes the description line disappear without `_recheck` noticing.
  - **Fix:** fill each template in one `re.sub` pass, or refuse `{` in values.

## Plan conformance
- Steps 7/7; the six Deviation log rows describe the code accurately, including the corrected S1 description and the `adapter_skills` deviation (befee4a's row).
- **[INFO] Separate commit for the Deviation log rows.** The rows were added in `7c05694`, not in the fix commits; CLAUDE.md rule 6 asks for the same commit.
- **[INFO] Claude knowledge left in `canonical.py`:** `PATTERN_BAD_RE`'s `Bash(…)` characters and the `"` rule for `arguments`. This is slightly against R-8, now that the mapping holds the templates.
- **[INFO] Cleanups:**
  - two blank lines before `_cut`;
  - an unreachable second `return sorted(...)` in `validate()`.
- **[LOW] The four round-1 LOWs (R3-4, R3-5, R3-6, R3-8) aren't recorded** in the Deviation log or in `docs/architecture.md`'s "Left open by 0036". Record them there, or fix them.

## Test-first evidence
- **At `2373edf` (tests only):**
  - `SharedTargetsRound2`: 6 errors and 2 failures (subtests);
  - `Round2`: 6 failures and 2 errors.
- **Branch `SharedTargetsRound2` on `main`'s engine:** 3 failures.
- **Fixes:** `8d53fd5` (R3-1, R3-2) and `befee4a` (R3-3, R3-7).
- **[LOW] N-6 (since 0035):** no test fails when `TomlKind._removed_only_owned` is disabled. The tamper half of `test_toml_delete_postcondition` is refused by the `SEP_RE` check before the postcondition runs.
- N-1's shape has no test.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 35 | N-1 leaves AC-1 partial for one TOML shape |
| Security | 25 | 22 | N-2 to N-5 hardening gaps |
| Test quality & test-first | 20 | 17 | Red confirmed independently; N-1 untested; N-6 |
| Plan conformance | 10 | 9 | Deviation rows in a separate commit; LOWs not recorded |
| Maintainability | 5 | 4 | |
| **Total** | 100 | **87** | **CHANGES_REQUESTED**: AC-1 partial (N-1) |

## Required changes (round 3)
1. **N-1 (MEDIUM):** restore an existing no-final-newline TOML byte for byte with two owners in both orders. Test first, LF and CRLF.
2. **Recommended, small:**
   - N-2: allow-list command patterns, and refuse Unicode line separators and C1 controls;
   - N-3: exact tools comparison in `_recheck`;
   - N-4: refuse `\` in `arguments`;
   - N-5: single-pass template fill.
3. **Record R3-4, R3-5, R3-6, R3-8 and N-6** in "Left open by 0036" (or fix them). Put each fix's Deviation log row in the same commit as the fix.
4. Rerun `make check` and `bin/sdlc validate --all --ci --base main`.
