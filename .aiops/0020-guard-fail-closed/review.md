---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 588f7ec8a1ef86bdef540480cf50c45f7238a42b
score: 86/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 6. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only. The verifier re-ran the Bash 3.2 verification in Docker. The symlink-chain MEDIUM and the
     guard-bash LOW were reproduced by the implementing session before this file was written.
     Rounds 1-5: CHANGES_REQUESTED 71, 80, 90; PASS 96; CHANGES_REQUESTED 93 (c5056b2). -->

## Summary
**CHANGES_REQUESTED, 86/100.** S24's 4096-byte bound closes the route round 5 tested (one long input: a 200 KB Read now
blocks in 0.07 s, where the base allowed it after 14.8 s), and AC-1 to AC-5 are met on Bash 3.2 and bash 5.3. **But all
three reviewers found, and the implementing session reproduced, that the round-5 MEDIUM is only partly fixed:**
- **The gap:** the bound checks the input, not the string the walk builds. A short path through a chain of up to 40
  symlinks, each target about 4 KB, grows `real_path`'s `rest` back to about 160 KB.
- **The effect:** the quadratic walk again runs for minutes, the hook times out, and the call goes through. The base
  stays linear.
- **The spec:** E7 says the bound "closes that route", which is false.

The security reviewer also found a LOW regression from S9/S14: with the `/fix` test lock set, `guard-bash` spends about
8× more time per command token, so a long command can time out the `G-TEST-02` check. Neither finding is CRITICAL or
HIGH, but this intent exists to close agent-triggered fail-open routes, and its own spec flag misstates one.

Commands run by the reviewers: `make check` → `Ran 630 tests … OK (skipped=3)`, exit 0 (verifier, code-reviewer);
`make validate` → passed (existing root `CLAUDE.md` warning); `bin/sdlc validate 0020` → 0 errors (6 ACs warning);
**Bash 3.2** (verifier: `bash:3.2`, GNU bash 3.2.57 musl, no `realpath -m`, uid 65534, read-only export of HEAD) →
`bash -n` OK, the six classes 85 OK, none skipped; bash 5.3 → 85 OK. Red commit 5be4bd6 re-run (code-reviewer) → 8
failures, as its `Red:` line says.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1208, :1213, :1220, :1238, :1308, :1331, :1339, :1345, :1351, :1360, :1369, :1376, signals :1429; Bash 3.2 and bash 5.3 |
| AC-2 | ✅ met | `PatternListErrors` :1572-:1819 |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | :1243, :1256, :1391, :1704, :1709, :2162, :2328 |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, the classes under Bash 3.2 (verifier) and bash 5.3 |
| AC-6 | ⚠️ partial | all tests pass, incl. S24's `test_path_walk_is_bounded` :2226 and `test_guard_long_inputs_block_quickly` :2251 (a 200 KB Read, Glob, Grep `glob` and Write → `G-FAIL-05` within 15 s). Its wording on long inputs holds; the purpose its amendment states (no path guard held until the hook times out) does not, through a symlink chain (Security) |

## Security
Security reviewer: **FAIL on the same grounds as round 5 (0 CRITICAL/HIGH), 19/25.** Checked and fine:
- **The bound itself:** counted in bytes in both functions (4205 bytes in 2105 characters refused under C.UTF-8), and
  applied before the walk in both modes.
- **The other loops are linear:** `rel_path`, `glob_match`, `list_absent`, `json_get` and `secret_scan` grow linearly
  at the sizes an agent can send (but see the LOW on `rel_path`).
- **No new allow:** a preset allow flag, an exported `_guard_allow` or an allow in a subshell authorizes nothing.
- **No secret contents in messages:** messages echo only the agent's own input, never link targets or file contents.

- **[MEDIUM] NEW against the base (open since S6; S24 closed only the direct route): a symlink chain re-grows the walk.**
  - **Location:** `hooks/lib.sh:230`. `rest="$t${rest:+/$rest}"` puts each link target in front of what is left, with no
    length check; the 40-link cap allows about 40 × 4 KB.
  - **Callers:** `guard-read.sh:52-54` makes two walks per field (four for Grep with `path` and `glob`);
    `guard-files.sh:64-66` makes two.
  - **Scenario:** the agent creates `L1..L40` with plain `ln -s` in `/tmp`, where `L_i` points to `L_{i+1}/` followed
    by about 4 KB of `x/../`. Then it Reads `/tmp/d/L1/.env`. The kernel resolves it in one step.
  - **Measured:**

    | Who | What | HEAD | Base |
    |---|---|---|---|
    | implementing session | `real_path`, 5/10/15 links | 1.6/5.9/16.2 s | — |
    | verifier | guard-read, 5/10/20/40 links | 2.8/11.7/45.8/204 s | 40 links: 0.27 s |
    | verifier | guard-files, 40 links | 167 s | 0.34 s |
    | verifier | Read of a fake `~/.ssh` key through 40 links | `G-SEC-06` only after 143 s | 0.28 s |
    | security reviewer | Read of a fake `.env` under a 60 s hook timeout | rc 124: killed, the call goes through | rc 2, `G-SEC-06` |
    | security reviewer | Grep through the chain | 389 s | — |

  - **Fix:** a budget on everything the walk consumes, not only the input. A per-splice limit of 4096 bytes isn't
    enough on its own: the worst walk under the bound takes about 0.3 s, so 40 splices give about 12 s per call and
    about 48 s for a Grep. So either cap the input plus all spliced targets together (for example 8192 bytes), or make
    the walk linear. Test with a chain of 20-40 links of about 4 KB targets, guard-read (Read, and Grep with `path` and
    `glob`) and guard-files, each under a 15 s bound. Correct E7, the S26 claim and the CHANGELOG.
- **[LOW] NEW against the base (from S9/S14): `guard-bash` under the test lock calls `is_test_path` once per command
  token**, and each call now runs `head | wc` and `cat` on each test-paths list (`hooks/guard-bash.sh:107-117`,
  `hooks/lib.sh:76-81`).
  - **Reproduced** by the implementing session, 500 tokens: base 0.9 s, HEAD 7.3 s, both `G-TEST-02`. The security
    reviewer measured 4000 tokens (about 25 KB): base 11 s, HEAD killed at 60 s, so the write into the test file goes
    through.
  - **Fix:** read and size-check each test-paths list once per run, or refuse above a token cap with `G-FAIL-05`.
- **[LOW] PRE-EXISTING, the same at the base: `rel_path` is quadratic** (`lib.sh:48`). guard-files calls it before the
  bound (`guard-files.sh:35`): 2.1 s at 200 KB, 87 s at 1 MB; guard-tests takes 24 s at 500 KB, then allows. That size
  is probably beyond one model output, but E7's "closes that route" overstates it. → Bound the raw input in the guards
  before any path work, or record it.

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | unchanged |
| E7 (timeouts; list swap; long path) | **No: misstated** | "the 4096-byte bound closes that route" is false through a link chain (MEDIUM) and for MB-scale input to `rel_path` (LOW); the swap race is stated truthfully |
| macOS unverified | Not verifiable | Bash 3.2 would likely be slower, which worsens the MEDIUM |
| Residual "absent" misreads | As described | unchanged |
| Bash 3.2 status-0 fatal exits | Yes | unchanged |
| Time of check vs time of use | Stated truthfully | unchanged |
| Signals | Stated truthfully | a single TERM → 2 in every timeout run |
| Two path forms | Yes | unchanged |
| Not exhaustive (`/proc`, 1024, pattern mode, 4096) | Partly | the input is bounded in bytes; the link-expanded length is not |
| W17, `~`, whitespace, `notebook_path`, (c)-(h) | Recorded | (h) added truthfully |
| No secret printed | Yes | no file contents in any message |

## Plan conformance
- S24-S26 match the diff: green commit 7957165 changed only `hooks/lib.sh`; the S25 docs and the S26 results (with the
  comment-only 7859417) are logged. Since approval (0ae04aa, 6b01f12), plan.md changed only in ticks and the Deviation
  log, and spec.md not at all. No out-of-scope file, no unlogged deviation.
- Round-5 findings:
  - quadratic walk MEDIUM: **partly fixed** (direct input closed; link chain open);
  - (h): **recorded**;
  - the AC-6 test-definition MINOR: **fixed**;
  - the CHANGELOG pattern NIT: **fixed**.
- [MINOR] `hooks/lib.sh:187`, `:240`: a refused 200 KB input is printed in full twice on stderr (`can't resolve …` and
  `path_error`), about 400 KB back into the session. → Truncate the echoed path, for example to 200 bytes plus "…".
- [MINOR] Mutants that survive (verifier, code-reviewer): `LC_ALL=C` removed from `lexical_path`, and `lexical_path`'s
  limit moved to 4097. Harmless today, since `real_path` runs first on the same input in both guards. → Add a boundary
  and a multi-byte row for `lexical_path`, or accept.
- [NIT, fails closed] The lexical form passes `lexical_path`'s absolute output (root plus input) to `real_path`, so a
  relative input just under 4096 bytes can be refused under a long project root. → State it in R-11, or accept.
- [NIT] `path_error`'s Procedure (`lib.sh:240`) names "1024 bytes or more" but not the 4096-byte bound; the reason line
  above it does.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S1-S23 | as in rounds 1-5 | | ✅ (rounds 1-5) |
| S24 | 5be4bd6 (`Red:` line: 8 failures) | 7957165 | ✅ 8 failures (code-reviewer) |
| S25, S26 | docs, verification | 9354c46, 7859417, 588f7ec | n/a |

The green commit touches no test file. Mutants of the S24 code (verifier):

| Mutant | Failures |
|---|---|
| Bound removed from `real_path` | 7 |
| Bound removed from `lexical_path` | 1 |
| `real_path` limit moved to 4097 | 1 |
| `lexical_path` limit moved to 4097 | survives |
| `LC_ALL=C` removed from `lexical_path` | survives |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-6 partial: the timeout route is open through links, and E7 says it is closed |
| Security | 25 | 18 | security reviewer proposed 19; −1 for the reproduced guard-bash LOW regression |
| Test quality & test-first | 20 | 18 | clean red-then-green; no link-chain test; two `lexical_path` mutants survive |
| Plan conformance | 10 | 10 | all steps and deviations logged; round-5 items addressed |
| Maintainability | 5 | 4 | the bound sits on the input, not the walk; refused inputs echoed twice in full |
| **Total** | 100 | **86** | CHANGES_REQUESTED |

### Fixes required before the next review
1. Bound the whole walk (the input plus every spliced link target, or a linear walk), tested with a long link chain
   through guard-read (Read; Grep with `path` and `glob`) and guard-files, each within 15 s; correct E7, the S26 claim
   and the CHANGELOG.
2. guard-bash under the test lock: read each test-paths list once per run, or cap the tokens; test a long command.
3. Bound the raw path input in the guards before `rel_path`, or record the MB-scale `rel_path` case in E7.
4. MINOR: truncate echoed inputs; `lexical_path` boundary and multi-byte rows; NITs (R-11 wording, `path_error`).
