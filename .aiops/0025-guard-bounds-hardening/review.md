---
id: 0025
verdict: CHANGES_REQUESTED
commit: 3a40e4b44d5173daa3506745fc985b2effbda54b
score: 80/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-07
---

# Review: Bounded guard expansion and parsing, canonical order, test hygiene

<!-- State 5 PRE-REVIEW. Written from the reports of fresh-context reviewer personas that did not write the code
     (verifier, code-reviewer, security-reviewer), each given only the intent folder and the base branch. -->

## Summary
0025 bounds the Bash hooks' parsing and expansion:
- a raw 65,536-byte cap in guard-bash and `engine.sh pre-bash`;
- a linear heredoc pre-pass;
- the gate guard's glob expansion on the bounded walker under one 5 s deadline;
- 65,536-entry listings;
- git lookups that block on a timeout;
- test hygiene and release 0.4.1.

The verifier finds every AC backed by tests and `make check` green (816 tests, no skips).

The verdict is **CHANGES_REQUESTED**:
- One HIGH: the gate guard's brace expansion is still unbounded, so a ~110-byte command can hold `engine.sh pre-bash` past the hook timeout in every repo. This is the class R-1 says it closes.
- Two MEDIUM fail-opens, where the gate guard now decides more loosely than 0.4.0 (code-reviewer: MAJOR):
  - the batched `git ls-files` failing with E2BIG reads as "nothing tracked";
  - a project protected glob starting with `**/` misses deep untracked files.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `ExpansionBound` (8 forms, both repo kinds, shared and reset deadline, name order), `tests/test_shell_hooks.py:1241` `EngineBounds` (the six `/` forms through `hooks/engine.sh pre-bash`), `tests/test_guards.py:1322` `ListingBound`, `tests/test_core.py:2343` (G-FILE-05 order). Holds for every tested form, but a brace list alone, with no glob, still expands without a bound (Security, HIGH). |
| AC-2 | ✅ met | `tests/test_core.py` `BashRule.test_command_bound` (7 over-cap cases, the cap before any pattern), `tests/test_guards.py:2727` `CommandBound` (pre-bash, before `tokenize`), `tests/test_core.py:2531` `Prescan` (0.4.0 oracle on the corpus, the tokenizer literals and 5,000 shapes; ratio-only growth tests) |
| AC-3 | ✅ met | `tests/test_core.py:837` `ScanBounds.test_listing_entry_cap`; `:2343` Grep and Glob name `.aws/` in both listing orders |
| AC-4 | ⚠️ partial | `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule` green with no corpus change; `tests/test_guards.py:1463` `EverydayCommands`. Two gate-guard decisions are looser than 0.4.0 (E2BIG, `**/`), which R-8 rules out. guard-bash's G-SEC-03 on `rm -rf build/*` is 0.4.0's decision, logged and confirmed by zoujagger. |
| AC-5 | ✅ met | `tests/test_core.py:2717` `Hygiene`, `tests/test_cli.py:1418` `test_docs_describe_0025`, `:1452` `test_changelog_has_the_release`, `tests/test_shell_hooks.py:605`; `make check`: 816 tests, no `skipped=` |

## Security
- **[HIGH] lib/sdlc_engine/guards.py:1107-1115 (`_braces`), called from `_expand` (:1134) before any bounded walk: brace expansion is unbounded in the always-on gate guard → bound it.**
  - The cost is exponential in the number of `{…,…}` groups, times the quadratic `w not in out` dedupe.
  - It reads no deadline and has no limit on the number of alternatives.
  - `echo x > {a,b}{a,b}…` (20 groups, ~110 bytes) followed by any segment holds `engine.sh pre-bash` past 60 s in every repo, so every rule of that hook is skipped for the whole command.
  - guard-bash doesn't expand braces, so it doesn't stop the command first.
  - Measured during the review: 13 groups 0.36 s, about 4× per group.
  - Pre-existing on main, but it is the brace-list form that R-1 and the deleted Known-gaps entry claim closed.
  - Fix: stop after 1,024 alternatives per word and read `_deadline()` per alternative (ScanBounded → G-FAIL-03). Dedupe with a set or dict. Add a red test in both repo kinds.
- **[MEDIUM] lib/sdlc_engine/guards.py:2092-2108 (`_tracked_under`) with :1980-1995 (`_git_bounded`): a fail-open on E2BIG → chunk by bytes, block on OSError.**
  - Up to 1,024 repo-relative pathspecs go into one exec.
  - Long directory names push the arguments past ARG_MAX (about 2 MB), `subprocess.run` raises `OSError` (E2BIG), and `_git_bounded` returns `None`, read as "nothing tracked".
  - A segment that also deletes a directory with a tracked secret or protected file is then allowed.
  - main made one call per target, so it couldn't hit this: looser than 0.4.0. Limited (git can restore tracked files), but it is a fail-open the spec rules out.
  - Fix: chunk by total bytes (≤ 64 KB) as well as count. Treat `OSError` as a block (ScanBounded), keeping `None` for a non-zero exit only. Add a test.
- **[MEDIUM] lib/sdlc_engine/guards.py:1233-1246 (`_patch_check`): a patch file is read and resolved with no bound → bound it or list it in Known gaps.**
  - It reads every patch file whole and resolves each header path at every strip level, outside the deadline.
  - A patch written to `/tmp` with a few dozen ~4 KB, ~2,000-component header lines can hold pre-bash past 60 s, and a second `git apply` in the same command then skips G-ART-06.
  - Pre-existing, and not in Known gaps (the threat model says "none for the parsed forms").
  - Fix: a byte cap on the patch file, a cap on a header path's length or depth, and `_deadline()` in the strip loop. Or list it in Known gaps with the archive and incoming-git entry.
- **[LOW] lib/sdlc_engine/guards.py:2003-2021 (`_protected_files_under`): a `**/` glob with no literal prefix misses untracked files two or more levels deep → walk the root.**
  - The code-reviewer rates this MAJOR, as a regression against 0.4.0. The prefix is empty, so the tree walk is skipped, and `_walk` reads `**` as one level.
  - A project `protected-paths` entry `**/secrets.yaml` and an untracked `deploy/prod/secrets.yaml`: `find . -name secrets.yaml -delete` is refused by 0.4.0 and allowed here.
  - Tracked files are still caught through `ls-files`. The plugin's own list has no `**` entry.
  - Fix: when the glob holds `**` and has no prefix, run the bounded `_tree` from the root. Add `**/b` to the oracle fixture.
- **[LOW] lib/sdlc_engine/guards.py:2292-2313: per-target work after expansion doesn't read the deadline → check the deadline in those loops.**
  - `_rel`, `_dir_rel` (several `realpath` calls per target, root and home each time) and `_contains_protected` run on every expanded target.
  - Estimated at 25-35 s for an extreme command: under 60 s, but with no guaranteed margin.
  - Fix: `secret_scan._check_time(_deadline(), word)` in those loops, and resolve root and home once per call.

Spec flags:
- **New block messages:** they show only the word and the limit. One exception: `_tracked_under` names `chunk[0]`, an expanded directory name, with no contents.
- **Git timeout:** fixed, except for the OSError case above.
- **New refusals:** they all fail closed.
- **Timeout margin:** it holds for the bounded paths; brace expansion, patch files, archive members and incoming git are outside it.

## Plan conformance
S1-S9 are done and match the diff. No file in the diff is outside the Steps or the Deviation log.

Logged deviations:
- S2: the gate guard's newline-run fold, in `guards.py`;
- S3: the fixture sizes;
- S4: `LS_FILES_CHUNK` = 1,024 and the `conf/` fixture;
- S7: guard-bash's `rm -rf build/*` pin, confirmed by zoujagger;
- S9: the `_prescan` single rebuild, found on the Bash 3.2 image;
- S9: the results.

The `_dir_rel` refactor (S4) is internal and not logged. The 1,024 chunk size is what makes the E2BIG fail-open reachable.

Minor items:
- `_walk` names "1,024 directory entries" even when called with `LIST_ENTRIES` (secret_scan.py:147).
- The CHANGELOG lead ("no command can hold a hook past … 60 s") claims more than the Known gaps allow.
- The folded-length check in `core/rules/bash.py:228-233` can no longer fire (the raw check comes first): a backstop to comment or remove.
- `re.split(..., g, 1)` at guards.py:2016 raises a DeprecationWarning (pass `maxsplit=`).

## Test-first evidence
- Each of S1-S8 has a tests-only red commit before its change, and every change commit carries `Red:` and `Green:` lines: df7bb2f→abc9d3a, 4dc0c3e→71cfe61, e2f03c7→7bf823f, 674d3e2→da6c140, b06112d→498745b, dafa069→54bd724, a3c8cd5→be2ecac, 5c91c91→57feac2.
- Exceptions:
  - The S2 fold was driven by the growth test, not a test of its own. Its decision equivalence (an 8,722-command differential) is only in the log, with no committed pin.
  - S9's 2608dbc has no host red test. Its red is the Bash 3.2 image run, which is logged.
  - S5's order cases and S7's `EverydayCommands` passed at red; the plan declares them regression pins.
- Gaps the reviewers name:
  - the oracle fixture has no prefix-less `**/` glob;
  - no test covers brace explosion or an over-ARG_MAX lookup.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-1 and AC-4 partial: two decisions looser than 0.4.0; the brace-list form of R-1 is still open |
| Security | 25 | 17 | One HIGH (brace explosion, a hook-timeout fail-open), two MEDIUM (E2BIG fail-open, unbounded patch reading) |
| Test quality & test-first | 20 | 17 | Strong oracles and ratio-only growth tests; missing `**/` and fold pins; S9 has no host red |
| Plan conformance | 10 | 9 | All deviations logged except the small `_dir_rel` refactor |
| Maintainability | 5 | 4 | Dead folded check, mislabelled limit text, DeprecationWarning |
| **Total** | 100 | **80** | **CHANGES_REQUESTED**: a HIGH finding, and AC-1 and AC-4 not fully met |

## Fixes requested
1. Bound `_braces` (≤ 1,024 alternatives per word, the deadline per alternative, a set for the dedupe), with a red test in both repo kinds (HIGH).
2. Chunk `_tracked_under` by bytes as well as count, and make an `OSError` in `_git_bounded` block. Add a test over ARG_MAX (MEDIUM).
3. Walk the root with `_tree` for a prefix-less `**` glob, and add `**/b` to the oracle fixture (LOW / MAJOR).
4. Bound `_patch_check` (a byte cap on the file, a cap on a path's length or depth, the deadline), or list it in Known gaps and the threat model (MEDIUM).
5. Read the deadline in the per-target loops, and resolve root and home once (LOW).
6. Minor:
   - `_walk`'s limit text from its budget;
   - CHANGELOG lead wording;
   - a committed pin for the newline-run fold;
   - comment or remove the dead folded check;
   - `maxsplit=` at guards.py:2016.
