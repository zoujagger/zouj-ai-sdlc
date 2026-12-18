---
id: 0036
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 57a85f3f26f72b9144b6b31066ac7f52f9e7f685
score: 79/100
reviewers: code-reviewer, security-reviewer, verifier (a fresh-context subagent); the implementing session reran the HIGH and two MEDIUM reproductions
created: 2026-12-18
---

# Review: Canonical, harness-neutral skills and agent role contracts

## Summary
The branch adds `canonical/` (25 skills, 12 role contracts, the Claude mapping), `lib/sdlc_engine/canonical.py`,
`scripts/canonical.py`, `make canonical` and `schemas/agent.json`. It also moves shared-target facts onto the ledger
entry (S1, 0035 LOW-5).

The generated `skills/` and `agents/` are byte-identical to `main`'s (all 37 files). The suite is green and nothing
protected moved.

The verdict is **CHANGES_REQUESTED**:
- **HIGH:** S1 breaks R-1 for two harnesses whose JSON keys sit under different parents. The remaining owner can't be
  unbound, a regression from `main`.
- **MEDIUM:** S1's TOML separator change regresses a user-edited file.
- **MEDIUM:** a contract's command pattern can inject tools (unrestricted `Bash` for a `read-only` role) or front-matter
  lines into the Claude output.
- **MEDIUM:** the mapping doesn't hold the front-matter keys, as R-8 says it should, and the deviation isn't logged.

Review method: a fresh-context subagent, given only the intent folder, ADR 0009, the branch and a checklist, treated
plan.md and the commit messages as claims. The implementing session then reran the HIGH and both behavioral MEDIUM
reproductions against the branch and confirmed each one.

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_projections.py::SharedTargets` (6 tests) passes on the branch and fails on `main`'s engine (12 failures, 1 error), so red is confirmed independently. A 22-case stress run passes: nested `a.b.sdlc-x`, two harnesses under one parent, LF, CRLF and compact JSON, and TOML with and without a final newline. **Not met for disjoint parents (R3-1)** or for a user-edited TOML (R3-2). |
| AC-2 | ✅ met | `tests/test_canonical.py::SkillValidation`, `::ClaudeTree::test_tree_validates`. Unknown keys, id mismatches, `sdlc-` ids and unknown or malformed placeholders are refused with file, line and `Procedure:`; `${{ github.event.* }}` and `Claude Design` pass. Case variants of the tokens aren't caught (R3-5, LOW). |
| AC-3 | ⚠️ partial | `::AgentValidation::test_contract_rules`, `::ClaudeTree::test_scopes_match_spec`: the scopes match R-6, and `read-only` plus `write` and a non-implementer `any` are refused. **The rules can be bypassed through command-pattern injection (R3-3).** |
| AC-4 | ✅ met | All 37 generated files equal `git show 41a8f32:<path>` byte for byte; rendering is deterministic. `::ClaudeTree::test_generated_equals_committed` and `::Script` cover `--check` (0 in sync; 1 with the file and procedure on a hand edit, a missing file or a stray agent), `--write` (restores, never deletes, idempotent) and `--validate`. Non-`SKILL.md` strays under `skills/` are missed (R3-6, LOW). |
| AC-5 | ✅ met | `make check`: 1,152 tests OK, exit 0. `bin/sdlc validate --all --ci --base main`: 35 intents, 0 errors. `make validate` passes with the same warning as `main`. 23 commands; no hook, CLI, adapter, core or guard module imports `canonical`; the boundary diff is empty; the 0035 tamper classes pass. Hook cold start 23.6–24.2 ms on an idle machine. |

## Security
- **[HIGH] R3-1 `lib/sdlc_engine/projections.py` (`_lift`, `_record`, `validate_entry`, `remove`): disjoint
  `created_parents` lock the remaining owner.**
  - **Reproduction (confirmed):** codex owns `("x", "sdlc-codex")` and gemini owns `("y", "sdlc-gemini")` in one
    `s.json`. After codex unbinds, the entry keeps `created_parents [["x"], ["y"]]`. `["x"]` is no longer above a
    recorded key, so `validate_entry` refuses the entry and gemini's unbind fails.
  - **Regression:** `main` restores 3 of the 4 combinations.
  - **Reachability:** not through the CLI in 0036 (`desired()` returns only Markdown regions), but it is in the engine
    contract that 0037–0040 rely on.
  - **Fix:** when an owner is removed, prune the entry's `created_parents` and `empty_inner` to what is still above a
    remaining name. Add a disjoint-parents case to `SharedTargets`.
- **[MEDIUM] R3-2 `projections.py` `TomlKind.delete`: separator stripping for non-last tables removes the user's
  line terminator.**
  - **Reproduction (confirmed):** `a = 1\n[sdlc-codex]…[user]\nz = 9\n` (the user deleted the blank line before our
    table). Unbind is refused with a misleading "the TOML scanner can't classify it", where `main` gives
    `a = 1\n[user]\nz = 9\n`.
  - With two owners, the user's final newline is lost.
  - **Fix:** strip a single-newline separator only when the remaining head is empty or still ends in a newline.
- **[MEDIUM] R3-3 `lib/sdlc_engine/canonical.py` (`validate_agent`, `render_agent`): command patterns aren't
  constrained.**
  - **Reproduction (confirmed):** a `read-only` contract with `commands: ["git diff*), Bash, Bash(x"]` validates with
    no problem and renders `tools: …, Bash(git diff*), Bash, Bash(x), …`. That is unrestricted Bash, defeating the
    rule ADR 0009 names as the control against tool widening.
  - A JSON `\n` escape adds `model:` or `tools:` lines to the front matter.
  - `arguments` containing `"` renders invalid YAML.
  - **Fix:** refuse patterns with `(`, `)`, `,`, control characters or newlines (or allow a safe character set);
    refuse `"` and control characters in `arguments` and other front-matter values; optionally re-parse the rendered
    `tools:` line and compare it with the expected list.
- **[LOW] R3-4 `projections.py` `_record`/`_merge_facts`: facts are merged at apply time without validation.** A
  tampered entry `created_parents: 5` crashes the next bind with `TypeError` after the target is written, before the
  save. `created_dirs: "abc"` becomes `["a", "b", "c"]`. Fix: validate the slot before merging, or have
  `_merge_facts` refuse non-lists.
- **[LOW] R3-5 `canonical.py` `FORBIDDEN`: the scan is case-sensitive and line-local.** These all pass:
  - `Subagent`, `subagent_type`, `sub-agent`;
  - `claude code`, `Claude⏎Code` split across lines;
  - `claude.md`, `~/.claude`;
  - `${ARGUMENTS}`.

  The current sources hold none of them. `canonical/skills/parallel/SKILL.md:13` keeps a `claude "…"` CLI
  invocation, which "Left open by 0036" doesn't list.
- Spec flags:
  - placeholder injection: mitigated;
  - read-only lock on `canonical/`: unchanged;
  - shared-target removal: entry-level tampering is refused with zero writes and reported `modified` (5 variants),
    apart from R3-4;
  - `sdlc-` prefix: enforced;
  - tool widening: **partly mitigated** (R3-3).

## Plan conformance
- Steps S1–S7 match the diff; all are ticked; 3 Deviation log rows.
- **[MEDIUM] R3-7 unlogged deviation.** Spec R-8 and its Data model say the mapping's `skill` part holds the
  front-matter key names and their order, and that the mapping holds "nothing else". ADR 0009 says harness syntax lives
  only in the mapping.
  - `canonical.py` (`render_skill`, `render_agent`) hardcodes `name:`, `description:`, `argument-hint:` with its
    quoting, `tools:` and `model:`.
  - `claude-code.json` adds `adapter_skills`.

  Fix: move the keys and their order into the mapping, or log the deviation, with the ADR and spec wording it departs
  from.
- **[INFO]** The plan's S1 says `status()` passes entry facts to `state()` and each kind's `plan()` reads them from the
  entry first. Neither happens, and it is harmless today: `state()` doesn't use them, and `_record`'s merge keeps the
  entry's.
- **[LOW] R3-6 `scripts/canonical.py` and `tests/test_canonical.py::ClaudeTree`:** strays are detected only as
  `skills/*/SKILL.md` and `agents/*`. `skills/intent/notes.md` or `skills/stray.txt` leave `--check` at 0, where R-9
  says a stray file is reported. Fix: walk `skills/` recursively.
- **[LOW] R3-8 `canonical.py` `read_front`:** a CRLF canonical file is refused as "has no front matter", the wrong
  reason. A duplicate front-matter key silently keeps the last value.

## Test-first evidence
Each step's test and code share a commit, so the "Red first" lines in the commit bodies are claims. The reviewer
confirmed red independently:
- **S1:** the branch's `SharedTargets` run against `main`'s `projections.py` gives 12 failures and 1 error (the commit
  says 9 and 4: the same tests, counted differently).
- **S2–S7:** `tests/test_canonical.py` on `main` gives 1 failure and 57 errors, because the module and the sources are
  missing.

The new tests cover neither R3-1's disjoint-parents shape nor R3-2's user-edited TOML.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | R3-1 breaks R-1 for one shape; R3-7 unlogged deviation; R3-6 strays; R3-5 scanner |
| Security | 25 | 20 | R3-3 tool and front-matter injection; R3-4 unvalidated merge |
| Test quality & test-first | 20 | 16 | Red confirmed independently; disjoint parents and user-edited TOML untested |
| Plan conformance | 10 | 8 | R3-7; the S1 plan text overstates the implementation |
| Maintainability | 5 | 4 | |
| **Total** | 100 | **79** | **CHANGES_REQUESTED**: a HIGH open, below 80, AC-1 and AC-3 partial |

## Required changes (round 2)
1. **R3-1:** prune entry-level `created_parents` and `empty_inner` when an owner is removed. Test first: disjoint
   parents, both orders, new and existing files.
2. **R3-2:** keep the user's line terminator when stripping a TOML separator before a non-last table. Test first: the
   reproduction above, with one and two owners.
3. **R3-3:** constrain command patterns and front-matter values. Test first: the injection reproductions are refused.
4. **R3-7:** move the Claude front-matter keys and order into `claude-code.json`, or log the deviation.
5. **Optional (LOW):**
   - R3-4: validate before merging facts;
   - R3-5: case-insensitive tokens, `${ARGUMENTS}`, and the `claude "…"` line;
   - R3-6: recursive stray walk;
   - R3-8: CRLF message and duplicate keys.
6. Log the changes in plan.md's Deviation log. Rerun `make check` and `bin/sdlc validate --all --ci --base main`.
