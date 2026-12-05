---
id: 0023
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 1ee52e7b7478eecfdd0aadcbbcd099f7c3d4e69f
score: 95/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-05
---

# Review: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

<!-- State 5 PRE-REVIEW, round 2. Written from the reports of three fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer), each given only the intent folder and the base branch (main = e172c16), run at
     de9ebea, read-only. Round 1 (CHANGES_REQUESTED 78/100 at e8ebe9a) is in git history at 829ac23; S16-S19 fixed
     its findings. -->

## Summary
Both round-1 HIGH findings are fixed and tested:
- **guard-bash's `re_cred_print` is linear.** Its gcloud alternative is decided by a scanner that equals bash's
  `[[ =~ ]]`, and a 65,536-byte `G-FAIL-05` bound comes before any pattern. The review's 26 KB payload now blocks in
  0.53 s; main takes 10 s.
- **stop-verify's loop guard holds for every engine failure.** `stop_hook_active` is read before anything else, and
  everything after it is inside one `except`. Probed end to end with an ImportError, a SyntaxError and a RuntimeError.

The three round-1 MEDIUMs are fixed as well:
- the 5 s wall-clock test is now a work count;
- the lock words get their own deadline;
- redirect targets go through the bounded walker. The engine's remaining `_expand` forms stay a documented Known gap.

Every LOW is fixed or logged.
- **Verifier:** VERIFIED; `make check` 796 OK, 3 skipped; `make validate` passes.
- **Code reviewer:** PASS; 4 MINOR findings.
- **Security reviewer:** PASS; 0 critical or high, 1 MEDIUM and 2 LOW.

**PASS (95/100).** Two items still need the human:
1. accept a `null` `command` being allowed (looser than main, where it blocked through a crash; logged at S19);
2. the security MEDIUM: the 65,536-byte bound counts the folded command, so the heredoc pre-pass is not bounded by it.
   The docs overstate the bound. It is not a regression (main behaves the same).

**The human's decisions (2026-12-05), after round 2:**
- The `null` `command` allowance is accepted as implemented: the empty command, a no-op.
- The code follow-ups are deferred to the next hardening intent: the `guards._expand` bound, a raw-length cap before
  whitespace folding, a linear heredoc delimiter search, and the `test_regex_growth_is_bounded` cleanup.
- The docs are corrected before the PR. 49933cb rewrites `docs/architecture.md` (the guard-bash bound and Known gaps)
  and `CHANGELOG.md`: the 65,536-byte cap is measured after whitespace normalization and doesn't bound the tokenizer,
  and a raw-length cap is a tracked follow-up.
- `commit:` is re-pinned to 49933cb. It is a docs-only commit (`docs/architecture.md`, `CHANGELOG.md`) after de9ebea,
  where the reviewers ran. No code or test changed, and the docs test (`tests/test_cli.py` `Docs`) passes. The scores
  stand.

**Targeted re-review (2026-12-05), after PR #45's CI failure.**

*What failed.* CI's `make check` (ubuntu, ext4) failed corpus `bash-113/114/136`. The scan named the first secret
in `os.scandir` order, and that order depends on the filesystem: WSL listed `id.pem` first, ext4 listed `.env/`.

*The fix, decided by the human and test-first:*
- red at dcd0b6a: `BashRule.test_listing_order_is_canonical`, which forces forward and reversed listings;
- green at 1ee52e7: `ancestor_hit` and the glob walk check entries in name order;
- the six corpus messages now name `.env/ (.env*)`, with rc and rule unchanged.

*Results.* `make check` passed: 797 tests OK, 3 skipped, locally and in the code reviewer's run. CI on PR #45 is
green (`check`, `aiops-gates`). A code-reviewer and a security-reviewer, in fresh contexts, reviewed only
8a8bb33..1ee52e7. Both returned PASS and kept the scores, so `commit:` is re-pinned to 1ee52e7. Their findings, none
blocking:
- **[LOW] (security) `lib/sdlc_engine/secret_scan.py:105-121`: memory and a late block on a huge directory.**
  `ancestor_hit` now holds the whole listing and sorts it with no deadline check during the sort. On a directory
  with millions of entries the hook can use a lot of memory and run past the 5 s budget, still far under the hook
  timeout. A crash is a non-0/2 exit, which the adapter turns into a block. A secret listed early used to block at
  once as G-SEC-03; now the call can run to the deadline and block as G-FAIL-03. It never fails open. Optional fix:
  count entries against `SCAN_ENTRIES`, or read the deadline after the sort. (The code reviewer raised the same
  point as MINOR.)
- **[MINOR] (code) "Bytes" order is imprecise.** `tests/test_core.py:2345` says "bytes, as bash's glob under
  `LC_ALL=C`", and `secret_scan.py:150` says "as bash's glob". Python sorts by code point, which equals UTF-8 byte
  order except for undecodable names. Bash sorts with `strcoll`. Only the named secret could differ. Reword to
  "name (code-point) order".
- **[MINOR] (code) Grep and Glob aren't covered by the new test.** guard-read's `check_search` uses the same
  `ancestor_hit`, but no read-hook case checks listing order. Optional.
- **[INFO] (security) Six corpus messages edited, not re-recorded from `main`.** Re-recording would reproduce the
  host's listing order. Acceptable as logged.

The only unsorted listing left is `guards._expand` (`glob.glob`, `guards.py:1088`). It can change which file a
G-FILE-05 message names, never a decision. It is covered by the deferred `_expand` follow-up.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core_parity.py` `test_corpus_matches`, `test_corpus_covers_every_rule`, `test_0022_entries_unchanged`; `tests/test_core.py` `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule` (`:2401`), `Deploy.test_scanner_equals_bash`, `BashRule.test_regexes_equal_bash`. Added in round 2: `test_gcloud_equals_bash` (`:2342`, both directions, `C` and `C.UTF-8`), `test_command_bound` (`:2366`), `Adapter.test_non_string_command` (`:950`), `test_scan_root_fallback` (`:966`). Only `bash-305..308` were re-recorded (S18, with main's scripts). Every stricter decision is logged (the S16 bound, the S19 redirects, non-string `command`, UTF-8) |
| AC-2 | ✅ met | `NoLibSh.test_lib_sh_is_gone`; `ShellAdapters`; `InnerLoopAdapters`, including `test_broken_inner_loop_module_cannot_loop` (`tests/test_shell_hooks.py:1972`) and `:1988`; `InnerLoop`; `InnerLoopUnit`, including `test_second_stop_survives_engine_failure` (`tests/test_core.py:2691`) and `test_relative_project_dir` (`:2725`). `lib.sh` is absent; the scripts are 17/17/17/22/23 lines; `hooks.json` is unchanged |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:1199` `GlobBound.test_huge_and_deep_globs_block_fast` (now also `echo x > /*/*/*/*/*/nomatch*; rm -rf .aiops`, `G-FAIL-03` under 10 s, the glob named); `tests/test_core.py:732` `ScanBounds.test_redirect_targets_are_bounded` (17 blocking redirect forms, 8 allowed) |
| AC-4 | ✅ met | `tests/test_core.py` `Rules.test_template_named_link_is_checked_per_form`; corpus `read-000..003` (unchanged since round 1, still green) |
| AC-5 | ✅ met | `BashRule.test_many_dotted_words_are_quick` (`:2189`, a work count on a frozen clock, S9's mutants as subtests); `test_lock_words_get_their_own_deadline` (`:2210`); `test_cred_print_gcloud_is_linear` (`:2291`, CPU growth under 4× per doubling, no absolute ceiling, by the human's decision); the TestLockForms work counts. Latency (S19 log): guard-bash 43.9/44.0 ms against main 56.8/56.6. Bash 3.2: 145/146, and the remaining failure became the growth form in de9ebea, 3/3 there |

## Security
- **[MEDIUM] `lib/sdlc_engine/core/rules/bash.py:224` (the bound on the folded `c`), `:161-163` (the scan tokenizes
  the raw command), `lib/sdlc_engine/shell.py:212-223` (`_prescan`'s heredoc search): the tokenizer is not bounded by
  the 65,536-byte bound. (security-reviewer, estimated from the code, not measured; the code reviewer found the same
  gap as MINOR)**
  - **Scenario:** `gh auth token; cat <<A <<A …` with about 15,000 heredoc markers, then thousands of newlines and no
    `A` line. A run of newlines folds to one space, so the bound passes. Each unmatched marker rescans every remaining
    line, and `tokenize` runs `_prescan` twice. At about 10,000 lines that could approach the 60 s hook timeout.
    `engine.sh pre-bash` (`guards.check_bash`) tokenizes the same text with no bound. guard-deploy allows. Both guards
    could then fail open by timeout.
  - **Not a regression:** main and e8ebe9a behave the same. But `docs/architecture.md:80` and `:205`,
    `CHANGELOG.md:65` and S16's justification say the tokenizer is bounded "on at most 65,536 bytes", which isn't
    true.
  - **Fix:**
    1. Also bound the raw command (its byte or line count) before the scan.
    2. Make the delimiter search linear.
    3. Add a growth test over N markers × M newlines.
    4. Until then, correct the docs and add the case to Known gaps.
- **[LOW] `guards._expand` is still a fail-open route by timeout (accepted Known gap).** The forms still open: a brace
  list, a variable, `bash -c`/`eval`, `cp -t<glob>`, `mkdir`'s argument. They are documented in `docs/architecture.md`
  Known gaps and the S19 Deviation log. Main behaves the same. Fix in a later intent: bound `_expand` with
  `secret_scan._walk`.
- **[LOW] `lib/sdlc_engine/adapters/claude_code.py:84-87`: a `null` `command` is allowed as the empty command.** Main
  blocked it with `G-FAIL-03` through a crash. Claude Code's schema requires a string and nothing runs. Logged at S19;
  the human accepts it or asks for `G-FAIL-02`.

| Spec flag | Mitigated? | Evidence |
|---|---|---|
| Parity gap fails open | Yes | 911-entry corpus through the scripts and the adapter; stricter decisions logged; the scan root falls back as main did (`ToolCall.scan_root`) |
| Python `re` cubic past 60 s | Yes | guard-deploy's scanner; guard-bash's gcloud scanner (`bash.py:96-110`); `test_regex_growth_is_bounded`; `test_cred_print_gcloud_is_linear` |
| python3 a single point of failure | Yes | unchanged: `G-FAIL-04/05`, `-I`, the shell `.aiops/` test before the inner-loop hooks |
| stop-verify loop | Yes | `_second_stop` read first, all later work caught (`claude_code.py:213-223`); probes for ImportError, SyntaxError and RuntimeError |
| Planted module or program | Yes | unchanged |
| Glob bound (AC-3) | Yes for guard-bash and guard-read | redirect targets walked too; the engine's `_expand` is a Known gap (LOW) |
| Template link (AC-4) | Yes in the read rule | the shell scan's name exemption is a decided Known gap |
| Deadline vs 60 s timeout | **Partly** | regexes bounded, lock words have their own deadline; the heredoc pre-pass is outside the folded bound (MEDIUM) |
| guard-deploy cap and patterns | Yes | unchanged |

## Other findings
- **[MINOR] `lib/sdlc_engine/adapters/claude_code.py:84-87`:** the `null` `command` loosening above (R-11), pending the
  human's acceptance. (code-reviewer)
- **[MINOR] `lib/sdlc_engine/core/rules/bash.py:224`, `:164`:** the bound covers the folded form while the scan reads
  the raw content; the docs overstate the bound. This is the security MEDIUM above. (code-reviewer)
- **[MINOR] `tests/test_core.py:2244` `test_regex_growth_is_bounded`** is still a wall-clock test in `BashRule`: an
  8 KB/4 KB ratio of at most 5×, plus a 0.5 s ceiling at 8 KB. It is mitigated by best of three and three retries,
  and it passed under Bash 3.2. A quadratic pattern's 4× sits near the 5× limit on a noisy host. Consider dropping the
  0.5 s part, or convert it as de9ebea did. (code-reviewer; the verifier noted the same)
- **[MINOR] Residual, documented:** per call, guard-bash can spend about 5 s on the scan, plus a fresh 10 s on the
  lock words, plus quadratic regexes (`git push ` repeated at 64 KB: 4.3 s through `decide` on the host, about 3×
  that on musl). That is still under 60 s. (code-reviewer, verifier)

## Plan conformance
- S16-S19 match their step text. Each divergence is logged:
  - S16's `shell.py` `_prescan` change (behaviour-neutral) and the rewrite of `test_regex_growth_is_bounded`;
  - S17's `_inner_failed`;
  - S18's `--record` entry ids and `tests/helpers.py`;
  - S19's `ToolCall.scan_root` and the step's wrong premise on `null`;
  - de9ebea replacing S16's "under 1 s" with a growth ratio, by the human's decision.
- The plan was re-approved (d5193e3) before S16's red commit.
- Round 1's plan gaps are closed: the S6 test-expectation corrections and the stricter UTF-8 decode are logged; the
  shared-deadline decision is superseded at S18; the CHANGELOG's loop claim is corrected.
- `git diff --name-only main...HEAD`: 42 files, all step files, `.aiops/0023-*` or files the log names. Nothing out of
  scope.
- The Bash 3.2 run and the latency medians come from the S19 Deviation log. The reviewers' tool limits don't let them
  run those.

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1-S15 | as in round 1 (829ac23): every `lib/` and `hooks/` change has a tests-only red commit | e8ebe9a |
| S16 | d58ce37 (0.357 → 2.822 s; G-FAIL-03 != G-ENV-01; no bound) | c1628b1 |
| S17 | 7bee5d1 (a second stop with a broken `inner_loop` exits 2; relative dir dormant) | 662bf4e |
| S18 | 4946627 (G-FAIL-06 != G-TEST-02) | 99b791a |
| S19 | 9c5c96f (ScanBounded not raised; 0 != 2; no `scan_root`; docs piece missing) | f67e94a; then de9ebea (a test-form change by the human's decision; the cubic mutant was shown to fail it once and not committed) |

Every red commit touches only `tests/` (and `tests/helpers.py`), with `Red:`/`Green:` lines in the bodies. No verdict
test of the five hooks was weakened.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | all 5 ACs met; −1 for the `null` `command` loosening (R-11), pending the human's acceptance |
| Security | 25 | 22 | both round-1 HIGHs fixed; MEDIUM: the heredoc pre-pass outside the folded bound and the docs overstating it (not a regression); `_expand` Known gap still open |
| Test quality & test-first | 20 | 19 | red/green on every step; differentials against real bash; growth and end-to-end tests; −1 for the remaining wall-clock sweep in `BashRule` |
| Plan conformance | 10 | 10 | every divergence logged; the plan re-approved before S16 |
| Maintainability | 5 | 5 | the scanner's shape check fails loudly; comments name their step |
| **Total** | 100 | **95** | PASS needs ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Follow-ups (not blocking)
1. **MEDIUM:** bound the raw command (or its line count) before the secret scan, and make `_prescan`'s heredoc
   delimiter search linear, with a growth test. Until then, correct `docs/architecture.md:80`, `:205`,
   `CHANGELOG.md:65` and add the case to Known gaps.
2. **Next intent:** bound `guards._expand` with `secret_scan._walk`, which closes the remaining fail-open route.
3. **Human decision:** accept the `null` `command` allowance, or make it `G-FAIL-02`.
4. **MINOR:** drop the 0.5 s absolute part of `test_regex_growth_is_bounded`.
5. **LOW (targeted re-review):** bound `ancestor_hit`'s listing by entry count (`SCAN_ENTRIES`) or read the deadline
   after its sort; reword "bytes" to code-point order; add a Grep/Glob case for listing order.
