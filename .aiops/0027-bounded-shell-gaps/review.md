---
id: 0027
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 9b6cd38
score: 84/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-12
---

# Review: Close four of 0026's Known gaps under a two-round review limit (round 1)

<!-- State 5 PRE-REVIEW, round 1 of at most 2 (spec R-7), at 9b6cd38 (S1-S5). Written from the reports of three
     fresh-context personas that did not write the code; each compared the branch with main 4ff515b in scratch
     repos (about 110 commands for the security reviewer). -->

## Summary
S1 to S5 add four extra readings (the command `find -exec` runs, process substitutions, a leading `GIT_WORK_TREE=`,
`GIT_INDEX_FILE=` and `GIT_DIR=`, and `/proc/self/cwd` read as `.`) and release 0.4.3. All three reviewers found
**no decision laxer than v0.4.2** and no fail-open path; `make check` is green (930 tests) and the corpus unchanged.
But a process substitution that is a redirect target (`echo x > >(…)`, `2> >(tee …)`) isn't judged though the docs say
the class is, the prefix variables are read anywhere in a segment (new false blocks), and the residuals list misses
several spellings. Under R-7 that is a code issue in round 1: **CHANGES_REQUESTED**, one bounded step (S6), then
round 2.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py:2052` `HumanOnlyEveryRepo.test_0027_find_exec` (4 refused rows with their control's id and `Procedure:`, 2 allowed); rows moved off `find .`, logged |
| AC-2 | ⚠️ partial | `tests/test_guards.py:2072` `test_0027_process_substitution`, `:3564` `ProcessSubstitutions`: the pinned rows hold, but R-2's "each `<(` or `>(` token" doesn't for a redirect target (R1-1) |
| AC-3 | ✅ met | `tests/test_guards.py:2087` `test_0027_git_directories`; the `.github` row replaces the `.aiops` one, logged |
| AC-4 | ✅ met | `tests/test_guards.py:2111` `test_0027_proc_self_cwd`, `:3602` `ProcCwdText` |
| AC-5 | ⚠️ partial | `tests/test_cli.py:1458` `Docs.test_docs_describe_0027`, `:1655` `test_changelog_has_the_release`, `tests/test_shell_hooks.py:605`: 0.4.3, the `[0.4.2]` date; the docs over-claim `>(…)` (R1-1) and miss residuals (R1-5) |

## Security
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

## Plan conformance
S1 to S5 match the diff; 15 Deviation-log rows cover the row changes, S2's flattened reading, the shared S2-S4 red
commit and the release files. Two gaps: R-3's "a prefix" became any word of the segment for `GIT_DIR=` and
`GIT_INDEX_FILE=` without a row (R1-4), and the S1 row says both `find .` rows were already refused where
`find . -maxdepth 0 -ok tee ~/bin/tool \;` was allowed in the plain repo at 4ff515b (verifier). Nothing out of scope.

## Test-first evidence
Each red commit precedes its green and fails as its message says, re-run by the verifier in archives: 55b2476 (S1,
7 subtests exit 0) → 33c129f; 7a3e13a (S2-S4: 13 failures, 3 errors for the missing helpers) → e160abc, 6195c8e,
a874cc5; ae6b2f5 (S5, the version tests) → 9b6cd38. Missing cases: a substitution as a redirect target, and a row
where the `/proc/self/cwd` text and the original disagree (a `cd /tmp` before it).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-2 partial (R1-1); AC-5's docs over-claim |
| Security | 25 | 22 | No laxer decision; R1-1 HIGH (also on main), R1-2/R1-3 MEDIUM residuals |
| Test quality & test-first | 20 | 16 | Strict red then green; misses the redirect-target and union-order rows |
| Plan conformance | 10 | 9 | R-3's prefix widened without a row; one S1 row's wording |
| Maintainability | 5 | 4 | Small pure helpers; `join_tokens` safe only as an extra reading (worth a comment) |
| **Total** | 100 | **84** | **CHANGES_REQUESTED**: R1-1 HIGH, AC-2 partial |

## Fixes requested (one bounded step, S6, then round 2)
1. R1-1: keep a redirect's target when `<(`/`>(` follows it; pin `echo x > >(rm -rf .aiops/0001-csv-export)`,
   `make 2> >(tee ~/bin/tool >&2)`, `echo x >> >(cp evil ~/bin/tool)` refused and `exec > >(tee -a build.log) 2>&1`
   allowed.
2. R1-2, R1-4: read `GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and `GIT_DIR=` from the assignments of the command's prefix,
   wrappers included (`env`, `nice`), and nowhere else for the two new ones; pin `env GIT_WORK_TREE=.claude …`
   refused and `grep -rn GIT_DIR= src`, `git log --grep GIT_DIR=.git` allowed.
3. R1-3: judge a relative `GIT_INDEX_FILE` from the repo top as well.
4. R1-5, R1-6: name the residuals and trade-offs; deduplicate `prefix_trees`; fix the S1 row's wording.
