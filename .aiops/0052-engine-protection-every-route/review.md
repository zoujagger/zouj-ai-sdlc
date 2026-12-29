---
id: 0052
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: f503bdba2efdc324149b10718aef15bb8e5530fc
score: 94/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-29
---

# Review: Protect the engine the same way on every route (ADR 0010 F2a)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 2, at `f503bdb`. F2a adds `ToolCall.engine_roots` (the engine, its interpreter's prefixes, every engine in the
user-level record of ADR 0011) judged by G-TOOL-01/02 on every harness, the `toolchain-paths` entries, fail-closed
shipped lists, the removal of Codex/OpenCode's `PATH` join, and the G-GATE-07 narrowing for in-project copies. Round
1 (74, CHANGES_REQUESTED at `1f7640b`) found a BLOCKER and two MAJORs; all three are fixed test-first in `735ba18`,
`9e12fcf`, `44be528`, and the two LOWs are documented (`4366510`, `f503bdb`). The code reviewer (PASS) and the
security reviewer (PASS, 24/25) find no BLOCKER, CRITICAL, HIGH or MAJOR. The verifier found every AC evidenced but
couldn't finish a full `make check` (its runs were stopped while another ran on the same log); the code reviewer's
full run at this commit finished: 1697 tests, the 18 failures identical to the local environmental baseline
(PackageBuild ×13, SmokeScript ×5, which pass in CI). **PASS**, with one item for the human to accept explicitly
(F-4, below) and CI's real-wheel half still to run on the push.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_engine_protection.py:339` `Routes::test_every_form_every_harness` (4 install forms × 3 harnesses, real `-I` subprocess adapters); `:739` `AdapterSessionRoot::test_cd_out_of_the_project_still_refused` (F-1: Codex and OpenCode shell writes after `cd /`, `cd ~`, `cd <checkout>` are G-TOOL-02; no `CLAUDE_PROJECT_DIR` left behind); `:165`, `:570` (F-2: a session at `~`, its parent, `/` is no project); `:525`, `:537`, `:644`, `:787` `NoPathJoin`; `tests/test_codex_round1.py`; the human's by-hand route run 8/8 OK (pr.md check 6) |
| AC-2 | ✅ met | `tests/test_engine_protection.py:348` (recorded engine, every harness), `:369` (no record decides as before), Toolchain `:872`, `:881`, `:897`; `tests/test_engine_roots.py:59`, `:65`, `:175`, `:189` |
| AC-3 | ✅ met | `tests/test_engine_roots.py:69`, `:107`, `:226`; `tests/test_engine_protection.py:377` (every guard and Codex block with the record text), `:559`; ShippedLists `:1002`–`:1049` (G-FAIL-06 per list and shape; the CLI exits 1, writes nothing) |
| AC-4 | ✅ met | `tests/test_human_only_0052.py:165` `Narrowed::test_lifted` (9 forms, 3 repo setups, 8 refused before), `:178` (other guards still judge); `tests/test_engine_protection.py:550`, `:654` |
| AC-5 | ✅ met | `tests/test_human_only_0052.py:58` (the recorded S12 line, `_engine_hits == (3,)`), `:86`, `:256` `StillRefused::test_kept` (43 forms, F-3's quoted strings included), `:283` `test_interpreter_code` (7 inline-code forms refused), `:284`, `:305`; corpus and difference fixtures byte-equal to `main`; `test_core_parity`, `test_conformance`. Wording note: the bare `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` passes (`:78`), as the human decided at plan stress test 2; AC-5's sentence wasn't amended (editing the approved spec would close its gate) |

## Security
Round 1's findings:
- F-1 (BLOCKER), fixed in `735ba18`: `adapters/codex.py:354-375` `_gate` sets `guards/bounds.py:92` `_SESSION_ROOT`
  to the adapter's root for the call (reset in `finally`), read first by `guards/paths.py:63` `_session_root`;
  OpenCode reaches the same `_gate`.
- F-2 (MAJOR), fixed in `9e12fcf`: a session root of `/`, home or above is no project in `core/rules/files.py`,
  `guards/commands.py:866` `_in_engine` and `guards/paths.py` `_holds_toolchain`.
- F-3 (MAJOR), fixed in `44be528`: `guards/human_only.py:265` `mention_inside` reads a mention word holding
  whitespace or `;&|<>()` as outside the project.
- F-4 (LOW), documented in `4366510`, see the decision below.
- F-5 (LOW), documented in `f503bdb`.

Round 2:
- **[LOW]** `lib/sdlc_engine/guards/human_only.py:254-261` (`inside()`, `os.path.normpath`, no realpath): an
  in-project symlink made by an earlier call (`ln -s /tmp lib/out`) lets `cp lib/sdlc_engine/approvals.py lib/out/x`
  past G-GATE-07; the direct `cp … /tmp/x` stays refused. It gains the agent nothing it hasn't already (the Write tool
  can put that content outside the repo; running the copy's `approve` is refused by the markers under Claude Code and
  OpenCode; under Codex it is the "no approval marker" gap), and architecture.md names it. → Optional later: require
  the realpath of each operand's existing parent to lie inside the session.
- **[MINOR] F-4's residual** `lib/sdlc_engine/guards/human_only.py:237-245`: `python3 - <<'EOF'` whose body copies
  `lib/sdlc_engine/…` to `/tmp` is lifted, where `main` refused it and spec contract 9's kept list names copies out.
  Logged in the Deviation log and "Left open by 0052"; fixing it as recommended would have re-refused AC-4's heredoc
  script. → **The human accepts it explicitly at the merge**, or a follow-up refuses a heredoc body given to an
  interpreter only when a line holds a copy word, an engine mention and an operand outside the project.
- **[MINOR]** `guards/human_only.py` `_copy_in_project` (read, not run): a copy word only inside a separate
  substitution segment (`$(true cp) dd if=lib/sdlc_engine/approvals.py of=/tmp/x`) probably meets `ENGINE_RES[7]` and
  is lifted; the same `dd` without the decoy already passes on `main`. → Pin it in a test or list it.
- Checked, nothing found (security reviewer): the record reader (lstat, links, owner and mode, `O_NOFOLLOW` with
  inode re-check, size, entry and header limits, `/` and home refused, memo keyed on dev/inode/size/mtime); a too-wide
  prefix narrowed, never dropped; shipped lists fail closed; `toolchain-paths` covers the record, its directory, uv,
  pyenv, pipx; no data leaks (home as `~`, rule ids and targets only in the audit log, no network); no new
  dependency, workflow or secret. All nine spec flags mitigated, or accepted and documented.

## Plan conformance
S1–S13 match the diff, and every divergence is in the Deviation log. Each round-1 fix has its own commit and log row
with its reason (a context variable rather than setting `CLAUDE_PROJECT_DIR`; F-4 documented; fixture hashes edited
by hand where auto mode refused the updater; the F-2 import edit and fixture refresh made by the human after auto mode
refused the agent's edit). No out-of-scope change. MINOR: S13 is ticked while CI's `PackageBuild`/`SmokeScript` wait
for the push (confirm before the merge); `_no_project` exists three times (`core/rules/files.py`, `guards/paths.py`,
inline in `_copy_in_project`); `tests/test_guards.py`'s `/srv` targets depend on `/usr` being an interpreter root on
Linux.

## Test-first evidence
S1–S12 and each fix commit carry `Red:` and `Green:` lines. Fixes: F-1 red 6 ("Exception not raised", 3 `cd` forms ×
Codex/OpenCode); F-2 red 4 core and 12 gate-guard failures; F-3 red 15 (5 forms × 3 repos); F-4 red 12 against F-2's
tree in a temporary worktree (a pin on F-3's tree) plus 1 docs failure; F-5 red 4 docs failures and the signature
test. The tests check behaviour (rule ids, message text, kind nouns) through real adapter entry points; round 1's gap
(no red for a Codex/OpenCode shell write after an in-command `cd`) is covered.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met; F-4's documented copy-out departs from contract 9's kept list |
| Security | 25 | 24 | Round-2 security reviewer; one LOW (lexical paths), documented |
| Test quality & test-first | 20 | 19 | A red per fix through real routes; the `$(… cp)` shape unpinned; CI's half pending |
| Plan conformance | 10 | 9 | Thorough Deviation log; S13 ticked with CI not yet run |
| Maintainability | 5 | 4 | `_no_project` in three places; `/usr`-dependent fixtures |
| **Total** | 100 | 94 | PASS: ≥ 80, no BLOCKER, CRITICAL, HIGH or MAJOR, every AC met |

## Round 1 (superseded), at `1f7640b`: CHANGES_REQUESTED, 74/100
Spec 27, Security 18, Test 16, Plan 9, Maintainability 4. Findings: F-1 BLOCKER (Codex and OpenCode took the session
root from the command's own `cd`, so a write into an out-of-project engine passed after `cd /`, which the removed
`PATH` join had refused); F-2 MAJOR (a session at `~` or `/` exempted every engine under it); F-3 MAJOR (a quoted
command string read as one in-project path, lifting copies out); F-4 LOW (an interpreter given inline code read as
text); F-5 LOW (copy options that write elsewhere unplaced; the two-step copy-out). All addressed as above.
