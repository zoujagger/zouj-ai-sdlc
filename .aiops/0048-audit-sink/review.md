---
id: 0048
verdict: PASS
commit: 55fce51cd76b11f4944bc5722bf8a08bad8cc86a
score: 95/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-23
---

# Review: Append-only audit log of guard decisions

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Each guard decision under Claude Code, Codex CLI and OpenCode now adds one JSON line to `.aiops/logs/audit.jsonl`, with
names and paths only. Risk is low: the line is written after the decision, and no reviewer found a way for it to turn a
block into an allow. PASS after three rounds: every AC is met. **Still to do before merging: the maintainer's live check**
(steps in [pr.md](pr.md)).

## Spec conformance
Tests are in `tests/test_audit.py`.

| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | `test_event_v1_shape`, `test_claude_code_logs_each_guard` (all seven guards through the real hook scripts), `test_codex_logs_each_guard`, `test_opencode_logs_each_guard`, `test_unreadable_payloads_and_crashes_are_logged`, `test_no_line_in_a_repo_without_aiops` |
| AC-2 | ✅ met since round 3 | `test_planted_secrets_never_reach_the_log`, `test_program_after_quoted_assignments`, `test_real_hooks_never_log_the_secret`; the verifier compared the word rule with real bash on 12,000 random commands, with no mismatch |
| AC-3 | ✅ met | `test_decisions_are_identical_without_a_log` under the three harnesses, `test_failures_are_silent`, `test_links_and_special_files_are_refused`, `test_a_broken_log_module_never_blocks` |
| AC-4 | ✅ met | `test_parallel_writers_and_rotation` (8 processes, 800 events, none lost), `test_rotation_keeps_three_old_files`, `test_a_held_lock_never_delays_a_write` |
| AC-5 | ✅ met | `test_settings`, `test_the_log_goes_where_it_is_set`, `test_git_never_shows_the_log`, `test_agent_cannot_write_the_log`, and the doctor tests |

Test runs:
- **Verifier:** `make check` at `116348f`: `Ran 1586 tests`, `OK`. At `55fce51`: 332 targeted tests, all OK.
- **Author, not a reviewer:** the whole suite in parallel on the exact tree committed as `55fce51`: 1,591 of 1,591
  tests green, ruff included. shellcheck isn't installed there.

Not proven: rotation at the real 5 MiB size (the tests lower the limit), and the overhead, which only the author
measured (at most +2.0 ms per guard call; the limit is 5 ms).

## Security
None open.

| Spec flag | Status |
|---|---|
| Secrets reaching the log | mitigated; a secret used as a file *name* is logged (accepted in the spec) |
| A cloned repo's config writes elsewhere | mitigated: config paths stay inside the repo and links are refused. A repo's Claude Code settings may be able to set `SDLC_AUDIT_LOG` (not tested, documented) |
| A stuck write lets a call through | mitigated; a hung network disk remains, documented |
| The agent edits the log | mitigated as a deterrent: the new block on `.aiops/logs/`. The spec marks it "Maintainer to confirm"; the maintainer approved the spec with that text |
| Personal data in shared logs | mitigated: git ignores the log and `sdlc doctor` warns when it doesn't. An account name can still be part of some paths, documented |

For the maintainer: under Codex and OpenCode, log writes count towards the 25 s allowed for a call, so a patch of very
many files near that limit could be refused where it would just have passed. It fails closed and is documented.

## Findings by round
- **Round 1** (`116348f`): changes requested. AC-2 failed: `PASSPHRASE="my cat fluffy" ls` logged `cat`. Also one
  MEDIUM (a repo could make its log visible to git unnoticed) and several LOW and MINOR, mostly doctor showing a tick
  when it shouldn't. Fixed in `af67b13` or documented as residuals.
- **Round 2** (`af67b13`): AC-2 still failed for spaces bash doesn't split on, such as a no-break space. Doctor could
  crash or show a wrong tick in a crafted repo, and two tests wrote to this repo's log. Fixed in `55fce51`.
- **Round 3** (`55fce51`), open, not blocking:
  - [MINOR] lib/sdlc_engine/cli.py:986: for a custom log path with `[`, `*` or a leading `!`, the ignore rule doctor
    suggests may not match → escape it. Doctor keeps warning, so it errs on the safe side.
  - [MINOR] Commit `6065845` (S4) isn't green by itself: it changes `GUARDED_RE`, whose recorded hash changes in S5.
    History stays as it is; it matters only for a bisect.

## Plan conformance
S1 to S5 are done, one commit each, plus two fix commits from this review. The approved Steps are unchanged, nothing out
of scope shipped, and the differences are in the Deviation log. The CHANGELOG entry waits for the release commit.

## Test-first evidence
Every commit has `Red:` and `Green:` lines. Tests and code share commits, so the order itself rests on those lines.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | -1: the 25 s case, a narrow exception to "logging never changes a decision" |
| Security | 25 | 24 | -1: the documented residuals |
| Test quality & test-first | 20 | 18 | -2: red runs are only stated in commits; S4 isn't green alone |
| Plan conformance | 10 | 10 | every difference found is logged |
| Maintainability | 5 | 4 | -1: doctor's checks have several special cases for the default folder |
| **Total** | 100 | 95 | PASS needs ≥ 80, no BLOCKER, every AC met |
