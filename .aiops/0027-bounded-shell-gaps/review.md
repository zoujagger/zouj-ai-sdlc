---
id: 0027
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: b5a8c3756e9bbc60fd1d8f97f802e71300478b2c
score: 88/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-12
---

# Review: Close four of 0026's Known gaps under a two-round review limit (round 2, the last)

<!-- State 5 PRE-REVIEW, round 2 of 2 (spec R-7). The three personas reviewed c19c514 (S1-S6) in fresh contexts, each
     comparing main 4ff515b, round 1's 9b6cd38 and HEAD in scratch repos (75 to 120 commands each). Their findings
     were all residuals also on main or docs over-claims, so under R-7 no code was written: S7 (b5a8c37) narrowed the
     docs and named the residuals for 0028. No round 3. -->

## Summary
S1 to S6 judge the four classes in the forms the tests pin, and S6 closed round 1's R1-1 to R1-4 for the forms it
pinned. **No reviewer found a decision laxer than v0.4.2** (4ff515b) in either round, nor a fail-open path; `make check`
is green (930 tests, the 911-call corpus unchanged). Round 2's findings are forms also open on main (`>&` and glued
substitution operators, `env -S`, a relative `GIT_INDEX_FILE` under another work tree, `find -exec env NAME=`) and three
CHANGELOG sentences that claimed more than the tests pin. R-7 sends that case to the docs: S7 narrowed the sentences
and named each form for 0028. **PASS** under R-7; the security reviewer rated the `>&` form HIGH (see Security).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py:2052` `HumanOnlyEveryRepo.test_0027_find_exec`; probes refuse `-ok`, `-okdir`, chained `-exec`, `env cp`, `-t ~/bin {} +` |
| AC-2 | ✅ met (pinned forms) | `tests/test_guards.py:2072` `test_0027_process_substitution` with S6's redirect-target rows, `:3581` `ProcessSubstitutions`; `>&` and glued operators named for 0028 (R-2's "each token" narrowed in the docs) |
| AC-3 | ✅ met | `tests/test_guards.py:2092` `test_0027_git_directories` with S6's `env GIT_WORK_TREE=`, relative `GIT_INDEX_FILE` and `grep -rn GIT_DIR= src` rows |
| AC-4 | ✅ met | `tests/test_guards.py:2127` `test_0027_proc_self_cwd` (with `cd /tmp && git -C /proc/self/cwd status`), `:3622` `ProcCwdText` |
| AC-5 | ✅ met | `tests/test_cli.py:1458` `Docs.test_docs_describe_0027`, `:1658` `test_changelog_has_the_release` (S6's and S7's names, the narrowed sentences), `tests/test_shell_hooks.py:605`; 0.4.3, `[0.4.2] - 2026-12-12` |

## Security
No regression: every probe at HEAD is equal to or stricter than main, in both repos, including the shared `made`/`links`
orderings across readings (all three reviewers). Round 2's findings, each **also on main** and named for 0028 by S7:
- **[HIGH, residual] R2-1** `lib/sdlc_engine/shell.py:500` `REDIR_OP_RE`, `flatten_substitutions`: a substitution
  after `>&`/`N>&` (`echo x >& >(cp evil ~/bin/tool)`), or glued to its operator (`>&>(`, `2>&>(`, `<&<(`, `>|>(`,
  `&>>>(`, `<<<<(`), isn't judged; bash runs it (checked with marker files). A write to `~/bin` reaches what runs at
  approval, hence HIGH from the security reviewer; MEDIUM from the code-reviewer and verifier. Not introduced by 0027
  (main reads no substitution at all), and the CHANGELOG now names the operators read and these forms as open. The
  reviewers' two-line fix is for 0028.
- **[MEDIUM, residual] R2-2** `guards.py` prefix loop: a relative `GIT_INDEX_FILE` when the command names another
  work tree (`GIT_WORK_TREE=src`, `git -C src/inner`, `--git-dir`/`--work-tree`) is judged from the cwd and the
  session repo's top; git resolves it from that tree's top. Damage, no code run. Named.
- **[MEDIUM, residual] R2-3** `guards.py:721` `WRAPPER_OPTS["env"]`: `env -S '…'` hides any command. Outside 0027's
  classes; named.
- **[MEDIUM, residual] R2-4** `guards.py:3016`: `find … -exec env GIT_INDEX_FILE=$HOME/bin/tool git add in.txt \;`
  passes; round 1's build refused it through the any-word scan S6 removed (R1-4). Not laxer than v0.4.2; logged in the
  Deviation log and named.
- **[LOW] R2-5** stricter only: an empty `GIT_DIR=` reads as `/` (G-TOOL-04); thousands of distinct
  `GIT_WORK_TREE=` prefixes reach the watchdog (G-FAIL-03); a NUL byte in a prefix path is G-FAIL-01, as other
  targets are on main. Named as trade-offs.

## Plan conformance
S1 to S7 match the diff; 22 Deviation-log rows, including the spec rows moved after the red runs, S2's flattened
reading, R-3's prefix widening and its correction, and S6's lost round-1 block. S6 and S7 were added to the plan and
signed before their code, as R-7 requires. Nothing out of scope.

## Test-first evidence
Every step's red commit precedes its green and fails as its message says, re-run from archives by the verifier and the
code-reviewer: 55b2476 → 33c129f (S1); 7a3e13a → e160abc, 6195c8e, a874cc5 (S2-S4); ae6b2f5 → 9b6cd38 (S5);
f1f0109 (11 failures) → 003f032 and 42101a5 → c19c514 (S6); 06a057f → b5a8c37 (S7).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | Every AC met in its pinned forms; R-2's "each token" narrowed in the docs, not the code |
| Security | 25 | 22 | No laxer decision in two rounds; R2-1 (HIGH, also on main) and R2-2 to R2-4 named for 0028 |
| Test quality & test-first | 20 | 17 | Strict red then green in every step; no `>&` or `find -exec env` row |
| Plan conformance | 10 | 9 | Every deviation logged; S6's lost round-1 block found by review, not by S6 |
| Maintainability | 5 | 4 | Small pure helpers; `REDIR_OP_RE` defined after its user |
| **Total** | 100 | **88** | **PASS** under R-7 (round 2's findings are residuals also on main, narrowed in the docs) |

## Follow-ups (for 0028, named in Known gaps)
- R2-1: `>&`/`<&` with an optional descriptor in `REDIR_OP_RE`, and a token ending in `<(`/`>(` split into operator,
  `/dev/null` and `;` (the reviewers' two-line fix).
- R2-4: give S1's reading the unstripped words `find` runs, so an `env NAME=` prefix is read.
- R2-2, R2-3: the other tree's top for a relative `GIT_INDEX_FILE`; `env -S` read as a nested command.

# Round 1 (9b6cd38): CHANGES_REQUESTED, 84/100, answered by S6

### Summary
S1 to S5 add four extra readings (the command `find -exec` runs, process substitutions, a leading `GIT_WORK_TREE=`,
`GIT_INDEX_FILE=` and `GIT_DIR=`, and `/proc/self/cwd` read as `.`) and release 0.4.3. All three reviewers found
**no decision laxer than v0.4.2** and no fail-open path; `make check` is green (930 tests) and the corpus unchanged.
But a process substitution that is a redirect target (`echo x > >(…)`, `2> >(tee …)`) isn't judged though the docs say
the class is, the prefix variables are read anywhere in a segment (new false blocks), and the residuals list misses
several spellings. Under R-7 that is a code issue in round 1: **CHANGES_REQUESTED**, one bounded step (S6), then
round 2.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py:2052` `HumanOnlyEveryRepo.test_0027_find_exec` (4 refused rows with their control's id and `Procedure:`, 2 allowed); rows moved off `find .`, logged |
| AC-2 | ⚠️ partial | `tests/test_guards.py:2072` `test_0027_process_substitution`, `:3564` `ProcessSubstitutions`: the pinned rows hold, but R-2's "each `<(` or `>(` token" doesn't for a redirect target (R1-1) |
| AC-3 | ✅ met | `tests/test_guards.py:2087` `test_0027_git_directories`; the `.github` row replaces the `.aiops` one, logged |
| AC-4 | ✅ met | `tests/test_guards.py:2111` `test_0027_proc_self_cwd`, `:3602` `ProcCwdText` |
| AC-5 | ⚠️ partial | `tests/test_cli.py:1458` `Docs.test_docs_describe_0027`, `:1655` `test_changelog_has_the_release`, `tests/test_shell_hooks.py:605`: 0.4.3, the `[0.4.2]` date; the docs over-claim `>(…)` (R1-1) and miss residuals (R1-5) |

### Security
- **[HIGH] R1-1** `lib/sdlc_engine/shell.py` `flatten_substitutions`: a `<(`/`>(` straight after a redirect operator
  flattens to `echo x > ; cp evil ~/bin/tool ;`, where the redirect takes the `;` and `scoped_segments` folds the inner
  command into the outer one's words, so it is never judged: `echo x > >(rm -rf .aiops/0001-csv-export)` (initialized
  repo), `make 2> >(tee ~/bin/tool >&2)`, `echo x >> >(cp evil ~/bin/tool)`, `echo x &> >(…)` (every repo) pass.
  Also on main; `cat < <(cp …)` is refused. The CHANGELOG and "Left open by 0027" say the class is read → keep the
  redirect's target in the flattened reading (a standard device before the `;`), pin the rows (code-reviewer,
  verifier).
- **[MEDIUM] R1-2** `lib/sdlc_engine/guards.py:3872` `prefix_trees`: `env GIT_WORK_TREE=.claude git checkout HEAD --
  settings.json` skips the `git -C` reading (`itertools.takewhile` stops at `env`; `GIT_WORK_TREE=.claude nice git …`
  is read). Also on main → take the assignments every wrapper `_strip_prefix` skips (security-reviewer).
- **[MEDIUM] R1-3** `guards.py:3858`: git resolves a relative `GIT_INDEX_FILE` from the work tree's top (checked with
  git 2.53), the guard from the shell's cwd: `cd src && GIT_INDEX_FILE=../R.home/bin/tool git add app.py` passes and
  writes `$HOME/bin/tool`. Damage, no code run; also on main → also judge the value from the repo top (code-reviewer).
- **[LOW] R1-4** `guards.py:3858-3861`: `GIT_DIR=` and `GIT_INDEX_FILE=` count anywhere in a segment, not only as a
  prefix (R-3 says "a prefix", unlogged): `grep -rn GIT_DIR= src` is G-TOOL-04 in every repo with a misleading `/`
  target, `git log --grep GIT_DIR=.git` G-TOOL-03, `GIT_INDEX_FILE=$HOME/bin/tool ls` G-TOOL-04. Stricter than main
  (as `GIT_WORK_TREE=` already is there) → only the assignments of the command's prefix (security-reviewer,
  verifier).
- **[LOW] R1-5** residuals not named: `/proc/self/./cwd`, `/proc//self/cwd`, `//proc/self/cwd`,
  `/proc/self/root/proc/self/cwd`, a quoted `"/proc/self/cwd"` (in the CHANGELOG), `export GIT_INDEX_FILE=…`, `git
  --git-dir=$HOME/bin init`; trade-offs not named: `GIT_INDEX_FILE=.git/tmp-index git add x` (G-TOOL-03 in an
  initialized repo), `GIT_DIR=.git git log -1` refused only in an initialized repo, two nested `bash -c` holding
  `<(…)` reach the depth limit (G-BASH-01); "the 921 earlier tests pass unchanged" though two version assertions
  changed. All also on main or stricter (all three).
- **[LOW] R1-6** cost: each extra reading doubles a nested level's work (about 5× on adversarial shapes, within the
  5 s deadline and 10 s watchdog, fail-closed); `prefix_trees` can hold duplicates (security-reviewer).

### Plan conformance
S1 to S5 match the diff; 15 Deviation-log rows cover the row changes, S2's flattened reading, the shared S2-S4 red
commit and the release files. Two gaps: R-3's "a prefix" became any word of the segment for `GIT_DIR=` and
`GIT_INDEX_FILE=` without a row (R1-4), and the S1 row says both `find .` rows were already refused where
`find . -maxdepth 0 -ok tee ~/bin/tool \;` was allowed in the plain repo at 4ff515b (verifier). Nothing out of scope.

### Test-first evidence
Each red commit precedes its green and fails as its message says, re-run by the verifier in archives: 55b2476 (S1,
7 subtests exit 0) → 33c129f; 7a3e13a (S2-S4: 13 failures, 3 errors for the missing helpers) → e160abc, 6195c8e,
a874cc5; ae6b2f5 (S5, the version tests) → 9b6cd38. Missing cases: a substitution as a redirect target, and a row
where the `/proc/self/cwd` text and the original disagree (a `cd /tmp` before it).

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-2 partial (R1-1); AC-5's docs over-claim |
| Security | 25 | 22 | No laxer decision; R1-1 HIGH (also on main), R1-2/R1-3 MEDIUM residuals |
| Test quality & test-first | 20 | 16 | Strict red then green; misses the redirect-target and union-order rows |
| Plan conformance | 10 | 9 | R-3's prefix widened without a row; one S1 row's wording |
| Maintainability | 5 | 4 | Small pure helpers; `join_tokens` safe only as an extra reading (worth a comment) |
| **Total** | 100 | **84** | **CHANGES_REQUESTED**: R1-1 HIGH, AC-2 partial |

### Fixes requested (one bounded step, S6, then round 2)
1. R1-1: keep a redirect's target when `<(`/`>(` follows it; pin `echo x > >(rm -rf .aiops/0001-csv-export)`,
   `make 2> >(tee ~/bin/tool >&2)`, `echo x >> >(cp evil ~/bin/tool)` refused and `exec > >(tee -a build.log) 2>&1`
   allowed.
2. R1-2, R1-4: read `GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and `GIT_DIR=` from the assignments of the command's prefix,
   wrappers included (`env`, `nice`), and nowhere else for the two new ones; pin `env GIT_WORK_TREE=.claude …`
   refused and `grep -rn GIT_DIR= src`, `git log --grep GIT_DIR=.git` allowed.
3. R1-3: judge a relative `GIT_INDEX_FILE` from the repo top as well.
4. R1-5, R1-6: name the residuals and trade-offs; deduplicate `prefix_trees`; fix the S1 row's wording.
