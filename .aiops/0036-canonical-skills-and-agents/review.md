---
id: 0036
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 9ee1f267b5a37286981cefb2f670c62665e52302
score: 93/100
reviewers: code-reviewer, security-reviewer, verifier (fresh-context subagent, round 3); the implementing session reran the two main LOW reproductions
created: 2026-12-18
---

# Review: Canonical, harness-neutral skills and agent role contracts (round 3)

## Summary
Round 3 checks the fixes made since the round-2 review (`8e96293`, CHANGES_REQUESTED, 87/100) at `9ee1f26`. History:
round 1 scored 79 at `57a85f3`, round 2 scored 87 at `7c05694`.

N-1, the round-2 blocker, is fixed. Every round-2 LOW is fixed as well (N-2 to N-6), along with the round-1 LOWs (R3-4, R3-5, R3-6 and R3-8). All five ACs are met. No BLOCKER, CRITICAL, HIGH or MEDIUM finding is open.

Three LOWs remain:
- a symlinked skill folder isn't reported as a stray, a small regression from the R3-6 change;
- a non-implementer can be given `commands: ["*"]`;
- `": "` is allowed in a command pattern.

The implementing session reran the first two and confirmed both. None of the three changes what ships today, because the
generated files are byte-identical to `main`.

**Verdict: PASS, 93/100.** The human decides the merge.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | **JSON:** 48 shapes, 0 failures (round 2). **TOML:** 510 + 12 shapes, 0 failures. The shapes cover 10 starting files (none, empty, `a = 1`, `a = 1\r\nb = 2`, `a = 1\n`, `a = 1\r\n`, user tables, comments), 1 to 3 owners and owners with two tables, every bind order × every unbind order; each restores byte for byte with an empty ledger. User edits survive, including a user table inserted between two owners' tables, where no handover happens. Tests: `tests/test_projections.py::SharedTargets`, `::SharedTargetsRound2`, `::SharedTargetsRound3::test_no_final_newline_any_owners_any_order`. |
| AC-2 | ✅ met | `validate()` reports 0 problems on the real tree. Covered by `tests/test_canonical.py::SkillValidation`, `::Round2`, `::Round3::test_tokens_any_case_and_across_lines`, `::test_crlf_named`, `::test_duplicate_key_refused`. |
| AC-3 | ✅ met | The real contracts pass, and every refusal case in the AC is refused: `::AgentValidation`, `::Round2`, `::Round3::test_unicode_line_breaks_refused`, `::test_patterns_allow_list`, `::test_tools_recheck_exact`. The `["*"]` LOW below is outside the AC's text. |
| AC-4 | ✅ met | All 37 generated files equal `git show main:<path>`; `--write` never deletes a stray. Covered by `::ClaudeTree`, `::Script`, `::Round3Script::test_strays_anywhere_under_skills`. A symlinked stray folder isn't reported (LOW below). |
| AC-5 | ✅ met | `make check`: 1,177 tests OK, exit 0 (756 s). `bin/sdlc validate --all --ci --base main`: 35 intents, 0 errors, exit 0. `make validate`: exit 0, with the warnings `main` already shows. The CLI still has 23 commands, the protected paths are untouched, and every changed Python file parses as 3.9. |

## Security
| Finding | Status | Evidence |
|---|---|---|
| N-1 (MEDIUM) | **fixed** | `_next_owned` matches only a table that starts exactly after its recorded separator. A tampered separator that isn't newlines is refused with the file unchanged, and the postcondition still covers what is removed. The separator handed to the other owner is saved, passes `validate_entry`, and leaves that owner `current`. |
| N-2 | fixed | U+0085, U+2028, U+2029 and C1 controls are refused in every value. Command patterns must match the allow-list. |
| N-3 | fixed | Crafted contracts and mappings passed straight to `render_agent` get `RenderError`: `x),Bash(`, `a),Bash,Bash(x`, and a placeholder value holding U+2028. |
| N-4 | fixed | A backslash in `arguments` is refused. |
| N-5 | fixed | Literal `{tools}`, `{id}`, `{arguments}` and `{description}` stay as written. A missing field drops only its own line. |
| N-6 | fixed | With `_removed_only_owned` disabled, `SharedTargetsRound3::test_postcondition_refuses_on_its_own` fails. |
| R3-4 | fixed | `_validate_targets` runs in `plan()` and `apply()`. Through `run_bind` (`sdlc bind`), a tampered entry is refused in `plan()` with nothing written. |
| R3-5 | fixed | `Subagent`, `claude.md`, `Claude⏎Code`, `${ARGUMENTS}`, `claude "…"` and `claude -p` are refused. `Claude Design`, `claude-release-notes.yml` and `claude plugin eval` pass. `{{sdlc:cli}}` is used in `parallel` and logged. |
| R3-6 | fixed, with a small regression | See the LOW below. |
| R3-8 | fixed | The CRLF message is accurate for skills and agents; a duplicate key is refused. |

**Open LOW findings:**
- **[LOW] `scripts/canonical.py` `drift`: a symlinked skill folder isn't reported (a regression from R3-6).**
  - **Reproduction (confirmed):** `skills/rogue`, a symlink to a directory that holds `SKILL.md`, leaves `--check` at exit 0. The round-2 script reported it.
  - **Cause:** `rglob("*")` doesn't descend into a symlinked folder, and `is_dir()` skips the link itself. The new `ClaudeTree` check (`is_file()`) misses it the same way.
  - **Fix:** report any symlink under `skills/` as a stray.
- **[LOW] `lib/sdlc_engine/canonical.py` `validate_agent`: `commands: ["*"]` or `["bash *"]` passes for a non-implementer.**
  - **Reproduction (confirmed):** a `read-only` contract with `["*"]` validates with no problem and renders `Bash(*)`, which in effect is the `commands: any` the spec keeps for `implementer`.
  - **History:** this predates round 3 (S3), and the round-3 allow-list accepts it on purpose.
  - **Fix:** refuse a pattern made only of `*` and spaces for non-implementers, and consider a list of interpreter and shell commands that may not lead a pattern.
- **[LOW/INFO] `": "` is allowed in a command pattern.** `["a: b"]` renders `Bash(a: b)`, which PyYAML refuses. How Claude Code's parser reads it is unknown. **Fix:** refuse `": "`.

**INFO:**
- **Token-scan bypasses:** `Sub agent`, zero-width characters, HTML entities, fullwidth letters, `Claude-Code` and `$ ARGUMENTS` still pass.
- **False positives:** case-insensitive matching would flag `claude_code` and prose such as `a Claude "hello"`. Neither occurs in the tree.
- **CRLF:** a CRLF body under an LF front matter isn't reported.
- **Duplicate-key message:** it names the key twice.
- **In-memory `seps` change:** `TomlKind.delete` changes the other owner's `seps` before the postcondition runs. When it refuses, nothing is saved.

## Plan conformance
- Steps 7/7. Each round-3 fix has its Deviation log row in the same commit as the fix (`972b057`, `2d4b78f`, `f39f360`, `9ee1f26`), as CLAUDE.md rule 6 asks. The rows describe the code accurately.
- The `{{sdlc:cli}}` placeholder is logged as an addition to the vocabulary. ADR 0009's list ends in "…", so it doesn't conflict with the ADR.
- `claude plugin eval` stays listed under "Left open by 0036".

## Test-first evidence
- **At `a936130` (tests only):** 17 tests, 52 failures and 2 errors, independently confirmed. Every N-1 permutation that should fail does, and so do the R3-4, R3-5, R3-6, R3-8 and N-2 to N-5 cases.
- **[INFO] N-6:** the test was rewritten in the fix commit `972b057`. Its first mock cut only newlines, so it could never catch a disabled postcondition. The commit message says so; the plan row doesn't.
- **[INFO] R3-6:** the `ClaudeTree` stray assertion was added in the fix commit and checks the real tree. `Round3Script` is R3-6's red-first test.
- **Earlier rounds:** round 2's red commit `2373edf` and S1's red run against `main`'s engine were confirmed in earlier rounds.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | All ACs met; symlinked stray (LOW) |
| Security | 25 | 23 | `["*"]` for non-implementers, `": "`, token-scan bypasses |
| Test quality & test-first | 20 | 18 | Red confirmed independently; N-6 test fixed after red; symlinked stray untested |
| Plan conformance | 10 | 9 | |
| Maintainability | 5 | 4 | |
| **Total** | 100 | **93** | **PASS** |

## Recommended before merge (not blocking)
1. Report symlinks under `skills/` as strays, test first.
2. Refuse an all-wildcard command pattern for non-implementers, and `": "` in any pattern.
3. Or record both under "Left open by 0036", with the token-scan bypasses.
