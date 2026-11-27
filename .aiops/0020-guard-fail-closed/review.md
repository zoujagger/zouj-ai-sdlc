---
id: 0020
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 3fefd09897e5c862eda7ff75287d9c76ed52f99c
score: 93/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-11-27
---

# Review: Bash guards fail closed on internal errors (F8)

<!-- State 5 PRE-REVIEW, round 5. Written from the reports of three fresh-context reviewers (verifier, code-reviewer,
     security-reviewer), run in parallel as separate subagents, each given only the intent folder and the base commit
     f2e909f, read-only (they were paused by a usage limit and resumed from where they stopped). The verifier re-ran
     the Bash 3.2 verification in Docker. The security MEDIUM was reproduced by the implementing session before this
     file was written. Rounds 1-4: CHANGES_REQUESTED 71, 80, 90; PASS 96 (2e09b74). -->

## Summary
Every AC is met (verifier: VERIFIED, six mutants of the S20/S21 code all caught; code-reviewer: all ✅, no BLOCKER or
MAJOR), every round-4 finding is fixed or recorded, and S20's pattern mode is sound: no `lstat` reaches 1024 bytes in
either mode, and no long pattern reaches a secret. **But the security reviewer found a MEDIUM that is new against the
base** (since S6, not since round 4; no earlier round reported it): `real_path` and `lexical_path` take time quadratic in
the input's length, so the agent can make `guard-read` or `guard-files` run until the hook times out, and a timed-out
hook lets the call through. The base (GNU `realpath -m`) is linear. A change whose purpose is to fail closed shouldn't
add an agent-triggerable fail-open route, and the spec's E7 flag doesn't state it, so the verdict is
**CHANGES_REQUESTED, 93/100**, although the formal PASS criteria (≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met)
hold. The fix is small (an input length limit before the walk).

Commands run by the reviewers: `make check` → `Ran 628 tests … OK (skipped=3)`, exit 0 (verifier, code-reviewer);
`make validate` → passed (existing root `CLAUDE.md` warning); `bin/sdlc validate 0020` → 0 errors (6 ACs warning);
**Bash 3.2** (verifier: `bash:3.2`, GNU bash 3.2.57 musl, no `realpath -m`, uid 65534, read-only export of HEAD) →
`bash -n` OK, the six classes 83 OK, none skipped; bash 5.3.9 → 83 OK. Red commit af69c7d re-run by two reviewers → 4
failures; the S21 mutation (no `LC_ALL=C`) → `test_real_path_counts_bytes` fails.

## Spec conformance
| AC | Verdict | Evidence (tests/test_shell_hooks.py:line) |
|---|---|---|
| AC-1 | ✅ met | `GuardFailClosed` :1208, :1213, :1220, :1308, :1331, :1339, :1345, :1351, :1360, :1369, :1376, signals :1429; green on Bash 3.2 and bash 5.3 |
| AC-2 | ✅ met | `PatternListErrors` :1572, :1633, :1643, :1662, :1673, :1695, :1752, :1796, :1819 |
| AC-3 | ✅ met | `ParserStatus` :1476, :1486 |
| AC-4 | ✅ met | :1243, :1256, structure :1391, :1704, :1709, empty `file_path` :2162, no `realpath` :2286; 8 `_guard_allow` sites, 4 traps per guard, no bare `exit 0`/`exec` |
| AC-5 | ✅ met | `make check`, `make validate`, `bash -n`, the classes under Bash 3.2 (re-run by the verifier) and bash 5.3 |
| AC-6 | ✅ met | `RealPath` :1895, :1958, `test_real_path_counts_bytes` :2006 (S21), :2089, :2129, :2181, :2199, `test_real_path_pattern_mode` :2226 and `test_guard_read_long_patterns` :2240 (S20). Mutants (verifier): limit always on → 4 failures; never on in pattern mode → 2; mode missing on the `lex` call → 2, on the `real` call → 3; `LC_ALL=C` removed → 1; pattern mode for every field → 1 |

## Security
Security reviewer: **PASS, 21/25** (0 CRITICAL/HIGH). Pattern mode (S20), tested with 20 crafted calls at HEAD, 2e09b74
and the base:
- **Field routing:** only Glob `pattern` and any `glob` field use it. Read `file_path` and Grep/Glob `path` keep the
  limit (a 1100-byte tail → `G-FAIL-05`).
- **No `lstat` of 1024 bytes or more:** `-L`/`-e`/`-d` run only outside a missing part, and the first missing component
  is checked while `missing` is still 0.
- **Secrets are still caught:** long patterns whose `..` collapse onto `.env`, onto a link to `~/.ssh` or onto a link to
  `.env` → `G-SEC-06`, as at the base.
- **Still fails closed:** a long first component, and a deep real prefix → `G-FAIL-05`.
- **No change to exits or allows:** no new exit path and no new `_guard_allow`.

Round-4 items: all four closed or recorded truthfully; (f) and (g) still deferred and stated truthfully (now in
`docs/enforcement.md` too).

- **[MEDIUM] NEW against the base (since S6): quadratic path walk → agent-triggered hook timeout.**
  - **Location:** `hooks/lib.sh:187-224` (`real_path`) and `hooks/lib.sh:244-258` (`lexical_path`): `rest=${rest#*/}`
    and `${rest%%/*}` copy the rest of the string for each component. They are called from `guard-read.sh:52-54` and
    `guard-files.sh:64-66`. The guards set no `timeout` in `hooks/hooks.json` (only the Stop hook has `600`), so Claude
    Code's default applies.
  - **Scenario:** the agent sends one long path such as `x/../` repeated, then the target. Claude Code normalises it
    back to the target, but the guard runs past the hook timeout and the call goes through.
  - **Reproduced** by the implementing session, guard-read on a Read of `x/../…/README.md`:

    | Size | HEAD | base |
    |---|---|---|
    | 10 KB | 2.0 s | 0.1 s |
    | 20 KB | 7.1 s | 0.2 s |
    | 40 KB | 26.5 s | 0.4 s |

    The security reviewer measured 73.5 s at 100 KB (Read → `.env`) and 58 s (Write into the plugin's `hooks/lib.sh`),
    against 0.3–0.5 s at the base. At that rate a path of about 60 KB passes a 60 s timeout, and about 190 KB a 600 s
    one.
  - **Fix:** in both functions and both modes, refuse an input over 4096 bytes (Linux PATH_MAX; no path the kernel can
    open, and no sensible Glob pattern, is longer) with a `can't resolve … too long` reason → `G-FAIL-05`. Optionally,
    make the walk linear. Add tests: a 200 KB `file_path` (guard-read, guard-files) and a 200 KB Glob `pattern` each block
    in a couple of seconds. State the bound in the E7 flag.
- **[LOW] PRE-EXISTING, not a finding against this change:** guard-read resolves a Glob `pattern` from the project root,
  not from the call's `path`. Glob `{path: "src", pattern: "keys/*"}`, with `src/keys` → `~/.ssh`, lists the file
  *names* in `~/.ssh` (exit 0 at HEAD and at the base); their contents stay blocked. → Record for the future intent (join
  `path`/`pattern` before resolving).

| Flag | Mitigated? | Evidence |
|---|---|---|
| More blocks in a broken environment | Yes | unchanged |
| E7 (a hook that can't start or times out; the list swap) | **Partly: stated truthfully, incomplete** | the swap race is recorded; the quadratic walk, an agent-triggered timeout route on every path guard, is not (MEDIUM) |
| macOS unverified | Not verifiable | Linux only |
| Residual "absent" misreads | As described | no `lstat` of 1024 bytes or more in either mode |
| Bash 3.2 status-0 fatal exits | Yes | unchanged |
| Time of check vs time of use | Stated truthfully | unchanged |
| Signals | Stated truthfully | spec, CHANGELOG and `docs/enforcement.md` agree |
| Two path forms | Yes | `mode` passed to both `real_path` calls |
| Not exhaustive (`/proc`, 1024 bytes, pattern mode) | Yes | pattern mode limited to Glob `pattern`/`glob`; a deep real prefix → `G-FAIL-05` |
| W17, `~`, whitespace, `notebook_path`, (c)-(g) | Recorded | spec "Out of scope" |
| No secret printed | Yes | no secret contents in any block message across the three revisions |

## Plan conformance
- S20-S23 match the diff: the code changed only in `hooks/lib.sh` (+5/-3) and `hooks/guard-read.sh` (+4/-2). Since its
  re-approval (023ce6d), plan.md changed only in ticks and the Deviation log; S21's moved row and S23's results are
  logged. Nothing is out of scope.
- Round-4 findings:
  - long Glob/Grep patterns: fixed (S20);
  - `docs/enforcement.md` residuals: fixed (S22);
  - multi-byte row locale: fixed (S21);
  - S17/S18 `Red:` trailers: recorded, history not rewritten (the new S20 red commit has one);
  - the intermediate-candidate NIT: moot for patterns; still applies to `file_path`, fails closed as R-11 says.
- [MINOR] `plan.md` Test definitions, AC-6 row: it describes the S20/S21 tests but doesn't name
  `test_real_path_pattern_mode`, `test_guard_read_long_patterns` and `test_real_path_counts_bytes`. → Name them in the
  next amendment (editing the table voids the plan approval).
- [NIT, fails closed] A Glob pattern whose first component that doesn't exist on disk is itself 1024 bytes or more (a
  1200-byte `*.{…}` at the root) still gets `G-FAIL-05`: that component is looked up on disk, as R-11 says and as before
  S17. The CHANGELOG's "since its tail never exists" could read as "every long pattern passes". → Say so in the
  CHANGELOG.

## Test-first evidence
| Step | Red (tests only) | Green | Red re-run (reviewers) |
|---|---|---|---|
| S1-S19 | as in rounds 1-4 | | ✅ (rounds 1-4) |
| S20 | af69c7d (`Red:` line: 4 failures) | 9bc5d96 | ✅ 4 failures (verifier, code-reviewer) |
| S21 | 1290a90 (test only) | no code change | ✅ mutation: no `LC_ALL=C` → fails (bash 5.3, Bash 3.2) |
| S22, S23 | docs, verification | 6f3f25f, 3fefd09 | n/a |

The green commit touches no test file.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 40 | all six ACs met, every new behaviour tested and mutation-checked |
| Security | 25 | 19 | reviewer proposed 21; −2 more: the MEDIUM regresses the base on the property this intent exists for, and E7 doesn't state it |
| Test quality & test-first | 20 | 19 | red-then-green for S20; mutation evidence for S21; S17/S18 trailers missing in history |
| Plan conformance | 10 | 10 | all steps and deviations logged; every round-4 finding addressed |
| Maintainability | 5 | 5 | small, commented changes |
| **Total** | 100 | **93** | CHANGES_REQUESTED: the formal PASS criteria hold, but a new agent-triggerable fail-open route should be closed (or knowingly accepted by the human) before merge |

### Fixes required before the next review
1. Bound the path walk: refuse inputs over 4096 bytes in `real_path` and `lexical_path` (both modes) with `G-FAIL-05`,
   tested with 200 KB inputs on guard-read and guard-files (and a Glob `pattern`) finishing in seconds; state the bound
   in E7 and the CHANGELOG. **Or** the human accepts the route as a recorded residual (then E7 must say so).
2. Name the S20/S21 tests in the plan's AC-6 test definition; clarify the CHANGELOG pattern wording (the NIT).
3. Record the Glob `path`/`pattern` LOW for the future intent.
