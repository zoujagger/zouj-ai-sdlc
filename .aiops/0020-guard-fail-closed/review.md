---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 245b4f700ba7d0a9ce50dff1624b4b5d22d7b99e
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-28
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 7. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base
     (main, merge-base f2e909f), read-only, and told to ignore the round-6 review. The extglob backtracking behind the
     HIGH was reproduced by the reviewing session (2.18 s at 22 characters, about ×3 per 2 more) before this file was
     written. Rounds 1-6: CHANGES_REQUESTED 71, 80, 90; PASS 96; CHANGES_REQUESTED 93, 86. -->

## Summary
**CHANGES_REQUESTED, 89/100.** Round 7 (S27-S32) closes every route that round 6 found:
- **Link chains:** the 8192-byte walk budget holds a 40-link chain to 0.2-0.74 s.
- **Long inputs:** the raw-input bound stops them before any path work.
- **The test lock:** `guard-bash` reads each test-paths list once, so its cost per token is linear (about 0.35 ms).

AC-1 to AC-6 are met on Bash 3.2 (as uid 65534) and bash 5.3. The code-reviewer's differential fuzz found no
regression: about 8000 paths against GNU `realpath -m`. The security reviewer's corpus agreed: 43 paths × 3 tool
shapes, and nothing the base blocked is now allowed. Every path the diff adds blocks.

**But the security reviewer found a cheap timeout route the agent controls, and the E7 flag says no such route remains:**
- **The route:** an agent-written extglob line in `.aiops/config/secret-paths`, in a repo that isn't initialized yet,
  holds `guard-read` until the hook times out. The Grep then runs over `$HOME`.
- **Its origin:** the route existed before this intent, but no residual records it.
- **The spec:** E7 now says only "a slow enough host or filesystem" can still time a guard out, which is false.

A HIGH blocks PASS. Two pre-existing MEDIUMs are also unrecorded:
- a missing shipped `defaults/` list counts as "no rules";
- the `/fix` test lock can be bypassed through `..`.

Commands run by the reviewers:
- `make check` → `Ran 635 tests … OK (skipped=3)`, exit 0 (verifier, code-reviewer, reviewing session).
- `make validate` → passed (the existing root `CLAUDE.md` warning).
- `bin/sdlc validate 0020` → 0 errors (6 ACs warning).
- **Bash 3.2** (verifier): Docker `bash:3.2`, GNU bash 3.2.57 (musl), no `realpath -m`, uid 65534, a read-only
  `git archive` of HEAD. `bash -n` was OK, and the six classes gave 90 OK with none skipped.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1208, :1213, :1220, :1238, :1308, :1331, :1339, :1345, :1351, :1360, :1369, :1376, signals :1429; Bash 3.2 and bash 5.3 |
| AC-2 | ✅ met | `PatternListErrors` :1572-:1819 (status contract, mode 000, FIFO, devices, sparse 2 GB, 1 MiB boundary, every call site × plugin and project list with a readable control); test-lock 4000 tokens :2336 |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | :1243, :1256, :1391, :1704, :1709, :2162, :2447 |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, the six classes under Bash 3.2 (verifier) and bash 5.3 |
| AC-6 | ✅ met | `RealPath` :1895-:2431: the resolution table vs GNU `realpath -m`, the failure rows, byte counting, the 4096-byte input bound :2226, :2370, the 8192-byte link budget :2281, :2293, the raw-input bound :2310, truncated echoes :2354 |

Verifier's own fault probes, identical on both shells, all blocked as specified:
- a failing `head`, `wc`, `dirname` (exit 127) or `readlink`;
- a Write through a repo link to `~/.bashrc`;
- a project `secret-paths` with mode 000, or linked to `/dev/zero`;
- a Read of `/dev/fd/0`.

## Security
Security reviewer: **FAIL, 19/25.** No new finding against the base. One HIGH and one MEDIUM, both pre-existing, are
unrecorded, and the HIGH contradicts E7.

- **[HIGH] PRE-EXISTING, unrecorded, contradicts E7: an agent-written extglob line hangs `guard-read` and
  `guard-files`.**
  - **Location:** `hooks/lib.sh:90-101`. `match_list` runs `[[ "$rel" == $glob ]]`, reached from `config_match`
    (`lib.sh:141-146`) at `guard-read.sh:63` and `guard-files.sh:42`.
  - **Cause:** `[[ == ]]` matches extglob operators even with `shopt extglob` off, and extglob backtracks
    exponentially:
    - `*(?|??|???)*(?|??|???)!` took 2.7 s at 22 characters and more than 30 s at 27 (security reviewer);
    - the reviewing session measured 0.05 s, 0.65 s and 2.18 s at 16, 20 and 22 characters.
  - **Scenario:** the repo has no `.aiops/` yet, so the gates are dormant while the secret guards are on.
    1. The agent Writes `.aiops/config/secret-paths` with that line. Nothing blocks it: protected-paths applies
       only once `.aiops/` exists.
    2. The agent calls Grep `{pattern: "PRIVATE", path: "~/./././././.", output_mode: "content"}`.
    3. The raw candidate misses the defaults, so `config_match` reaches the project list and hangs before
       `secret_scan` can raise `G-SEC-03`.
    4. The hook times out, and the Grep reads `~/.ssh`.
  - **Measured:** `timeout 90` gave rc 124 after 90 s on both HEAD and base. With the list removed, the same call
    gave rc 2 (`G-SEC-03`) in 0.18 s.
  - **Fix:** in `read_list`, refuse a line holding `?(`, `*(`, `+(`, `@(` or `!(` with status 2 (`G-FAIL-06`).
    Alternatively, ignore `.aiops/config/*` while the repo isn't initialized. Also run the defaults, for every
    candidate, and `secret_scan` before any project list. Test it with that line under a 15 s bound. Either way,
    correct E7.
- **[MEDIUM] PRE-EXISTING, unrecorded: the `/fix` test lock can be bypassed through `..`.**
  - **Location:** `guard-tests.sh:38-48` and `guard-bash.sh:117-119` match the unnormalised `rel` against test-paths.
  - **Repro:** with the lock set, an Edit of `tests/test_x.py` gives rc 2. An Edit of `src/../tests/test_x.py`, its
    absolute form, or `sed -i … src/../tests/test_x.py` gives rc 0.
  - **Fix:** match `lexical_path` (and the `real_path` form) relative to the root, as guard-files already does for
    the plugin and toolchain checks. Or record it as a residual.
- **[MEDIUM] PRE-EXISTING (code-reviewer): a missing shipped `defaults/<list>` counts as "no rules".**
  - **Location:** `hooks/lib.sh:77-79`, `:141-145`.
  - **Effect:** `read_list` returns 1, so every secret, toolchain and test-lock rule turns off. The same happens when
    `CLAUDE_PLUGIN_ROOT` points elsewhere: lib.sh comes from `dirname $0`, but the lists are read from `PLUGIN_ROOT`.
  - **Repro:** with `defaults/secret-paths` removed, Read and Write of `.env` both give rc 0.
  - **Agent reach:** small, since G-TOOL-01 and the plugin-root write guard protect those files. It is mostly a broken
    install that fails open, which goes against the intent's "unexpected = block". AC-2 exempts only *optional*
    lists.
  - **Fix:** in `$PLUGIN_ROOT/defaults/`, treat absence as status 2 (`G-FAIL-06`), with a test.
- **[LOW] PRE-EXISTING:** the `G-SEC-06` and `G-SEC-04` messages (`guard-read.sh:66`, `guard-files.sh:45`) echo the
  path uncut: a 3.9 KB Glob gave 4100 bytes on stderr. → Wrap them with `short_path`.
- **[LOW] PRE-EXISTING (verifier):** the credential scan at `guard-files.sh:95` reads a `grep` failure as "no match".
  With a `grep` stub that exits 3, the Write is allowed on both shells. → Use `G-FAIL-05` on status ≥ 2, or record it
  for the future intent.

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | broken lib, `set -u`, closed stderr → rc 2, `G-FAIL-05` |
| E7 (timeouts) | **No: misstated** | the round-6 routes are closed as measured, but the extglob list (HIGH) still holds a guard past the timeout |
| macOS unverified | n/a (stated) | not tested |
| Residual "absent" misreads | As stated | the shipped-list case (MEDIUM) isn't covered by the wording |
| Bash 3.2 status-0 exits | Yes | explicit-allow probe rc 2; Bash 3.2 classes green (verifier) |
| Time of check vs time of use | Stated truthfully | deferred |
| Signals | Stated truthfully | TERM → `G-FAIL-05`; a hook timeout still allows (g) |
| Two path forms | Yes | differential corpus: only extra blocks |
| Not exhaustive (`/proc`, 1024, 4096, 8192) | Yes | `procself/...` → `G-FAIL-05` |
| W17, (c)-(i) | Recorded | the test-lock `..` bypass is missing from the list |
| No secret printed | Yes | no file contents in any new message |

## Plan conformance
- **Steps:** S1-S32 are all ticked, and the commits match each Step's Files list (code-reviewer).
- **Deviation log (30 entries):** it covers every change outside the plan:
  - the README and docs/sdlc.md rows (S4);
  - `defaults/rules` (S3, S15);
  - the S6/S7 test changes and the S8 `..` simplification;
  - S29's inlined `rel_path` and read-first order;
  - S30's `short_path` UTF-8 back-off;
  - S28's tokenizer, descoped as (i).
- **Scope:** the diff holds only the expected files. No inline `=~` was added in `hooks/`, and no Python was added to
  path resolution.
- **Round-6 fixes:**
  1. Walk budget: **fixed**.
  2. Test-lock list read: **fixed**.
  3. Raw-input bound: **fixed**.
  4. Truncated echoes, `lexical_path` rows and NITs: **fixed**.
- [MINOR] `_guard_exit` (`[[ $rc == 2 ]] && return 0`): an internal failure that itself exits 2 blocks with nothing on
  stderr. Repro: a `tr` stub that exits 2. This breaks CLAUDE.md rule 2 in that corner. → Set a `_guard_blocked` flag
  in `block`/`list_error`/`path_error`/`fail_closed`, and have the trap print `G-FAIL-05` without it. Or record it.
- [MINOR] `guard-files.sh:68-88` resolves `home_real` and every writable PATH directory again for each target form
  (0.26 s with 26 entries). → Resolve them once before the loop.
- [MINOR] `guard-bash.sh:89`: under the test lock, `path_bound` also refuses non-path words over 4096 bytes, and the
  message calls them paths. R-12 accepts the block. → Fix the wording.
- [NIT] `lib.sh:57-68`: when `.aiops` is a regular file or a broken link, every call blocks with `G-FAIL-06`, and the
  Procedure doesn't name that ancestor case.

## Test-first evidence
- **Red before green:** every one of the 21 commits that touch `hooks/` (S1-S30) has a `test(hooks): … (0020 Sn, red)`
  commit before it for the same step (code-reviewer). The one exception is 7859417 (S26), a comment re-wrap.
- **Mutation as red evidence:** S21 and the test-only `lexical_path` rows in S30, as logged.
- **Missing trailers:** the S17 and S18 red commits (128c51e, 102962e) have no `Red:` trailer. This is logged and was
  reproduced independently.
- **Test gap (verifier):** AC-2's "the read fails after the open" has no direct test. The code handles it
  (`cat < file || return 2`).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | every AC met; the E7 flag states a closed route that is open (HIGH); the shipped-list case falls outside AC-2's "optional" wording |
| Security | 25 | 19 | security reviewer's score: one HIGH and one MEDIUM, both pre-existing and unrecorded; no regression; code-reviewer proposed 22 |
| Test quality & test-first | 20 | 19 | strong fault injection with controls, Bash 3.2 green; −1 for the S17/S18 trailers and the post-open read gap |
| Plan conformance | 10 | 10 | all steps and deviations logged; round-6 fixes done |
| Maintainability | 5 | 4 | the trap block copied into five guards (needed); the duplicated walks in guard-files; dense lib.sh comments |
| **Total** | 100 | **89** | CHANGES_REQUESTED: a HIGH finding |

### Fixes required before the next review
1. **HIGH:** keep extglob in a pattern list from holding a guard.
   - **The fix:** refuse lines with `?(`, `*(`, `+(`, `@(` or `!(` (`G-FAIL-06`), or ignore `.aiops/config/*` until
     `.aiops/` is initialized.
   - **The test:** that line in a project `secret-paths`, through guard-read (Read, and Grep with `path`) and
     guard-files, each under 15 s.
   - **The spec:** correct E7 and the CHANGELOG.
   - **The alternative:** if you'd rather not fix it in 0020, record it as a residual with a truthful E7 and decide
     whether it is acceptable. The rule needs no HIGH for PASS.
2. **MEDIUM (test lock `..`):** match the normalised path in guard-tests and guard-bash, or record it with (c)-(i).
3. **MEDIUM (missing shipped list):** make an absent `$PLUGIN_ROOT/defaults/*` list fail closed (`G-FAIL-06`), or
   record it.
4. **LOW / MINOR:** `short_path` in `G-SEC-06`/`G-SEC-04`; the credential-scan `grep` status; a message for an
   internal exit 2; one resolve of the PATH directories; the R-12 wording.
