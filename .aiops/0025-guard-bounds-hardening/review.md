---
id: 0025
verdict: CHANGES_REQUESTED
commit: a413f0646274470da031414ce32b69ef909f283f
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-07
---

# Review: Bounded guard expansion and parsing, canonical order, test hygiene (round 2)

<!-- State 5 PRE-REVIEW, round 2 (after S10-S12, the round 1 fixes). Written from the reports of fresh-context reviewer
     personas that did not write the code (verifier, code-reviewer, security-reviewer), each given only the intent
     folder and the base branch. Round 1 (3a40e4b): CHANGES_REQUESTED, 80/100. -->

## Summary
Every round 1 fix is done and tested:
- brace expansion is bounded;
- a failed or over-long `git ls-files` blocks;
- a prefix-less `**/` glob finds what 0.4.0 found;
- patch files are read within 1 MiB;
- the minor items are fixed.

The verifier finds every AC backed by tests. `make check` passes (830 tests, no skips) and so does `make validate`. The code reviewer finds no regression against 0.4.0.

The verdict is still **CHANGES_REQUESTED**, for one new HIGH. `_patch_check` resolves every `-d`/`--directory` and `-i`/`--input` value at each strip level without reading the deadline, and with no cap on their count or size. Variable doubling builds 64 KB values from a few raw bytes each. One 64 KB path costs 5.3 s in `_rel` (measured; quadratic in its components), so about 12 of them hold `engine.sh pre-bash` past the 60 s hook timeout.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `ExpansionBound` (the Known-gaps forms, brace explosion in both repo kinds, shared and reset deadline, name order, substituted words, per-target deadline), `tests/test_shell_hooks.py:1241` `EngineBounds` (with the 20-group brace redirect), `tests/test_guards.py:1322` `ListingBound`, `PatchBound`, `tests/test_core.py:2362` (G-FILE-05 order). The `_patch_check` route (Security, HIGH) still holds pre-bash past the timeout. |
| AC-2 | ✅ met | `tests/test_core.py:2468` `BashRule.test_command_bound`, `tests/test_guards.py:2828` `CommandBound` (with `test_newline_fold_keeps_decisions`), `tests/test_core.py:2550` `Prescan` (0.4.0 oracle, ratio-only growth) |
| AC-3 | ✅ met | `tests/test_core.py:837` `ScanBounds.test_listing_entry_cap`, `:879` `test_walk_names_its_budget`; Grep and Glob name `.aws/` in both listing orders |
| AC-4 | ✅ met | `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule` (911 entries unchanged); `tests/test_guards.py:1536` `EverydayCommands`. Round 1's two looser decisions are fixed (`test_lookup_error_blocks`, `test_lookup_chunks_by_bytes`, `test_prefixless_double_star_untracked`). guard-bash's G-SEC-03 on `rm -rf build/*` is 0.4.0's decision (S7, confirmed by zoujagger). |
| AC-5 | ✅ met | `tests/test_core.py:2736` `Hygiene`, `tests/test_cli.py:1418` `test_docs_describe_0025`, `:1455` `test_changelog_has_the_release` (no "no command can"); `make check`: 830 tests, no `skipped=` |

## Security
- **[HIGH] lib/sdlc_engine/guards.py:1249-1251 and :1266-1270 (`_patch_check`): the `files` and `dirs` loops resolve every value with no deadline, count or size cap → bound them.**
  - Input: `b=a/; b=$b$b` (15 doublings, 65,536 bytes: under the per-word cap), then `git apply -d$b -d$b … /tmp/x.patch; <anything>` in a repo with `.aiops/`.
  - Each `-d$b` is 4 raw bytes. Each resolution takes 5.3 s (measured: 1 path 5.3 s, 4 paths 21.3 s, 16 paths 86.1 s), and the deadline is read only once per strip level.
  - pre-bash passes 60 s, so every later rule of the call is skipped. `--input=$b` and `patch -i$b` take the `files` loop the same way.
  - guard-bash doesn't substitute variables, so it doesn't stop the command first.
  - Fix:
    - read the deadline per value;
    - dedupe the `dirs` and `files` values and cap their count (1,024);
    - apply `PATCH_PATH_LIMIT` (4,096 bytes or 256 components) to each value;
    - better, refuse any path over 4,096 bytes in `_rel` itself, since the OS can't open one (ENAMETOOLONG). That bounds every caller.
  - Red tests: amplified `-d`, `--directory=`, `-i` and `--input=` lists, with a fake clock.
- **[MEDIUM] lib/sdlc_engine/guards.py:1185-1196 (`_find_hits_aiops`): every name and path filter is matched against every `.aiops` entry with no deadline → read the deadline per entry, lower each pattern once, cap the number of tests.**
  - Input: `find . -iname $b -iname $b … -delete`, with about 6,000 doubled 64 KB filters times about 150 `.aiops` entries, estimated at about 90 s.
  - Already unbounded on main, but R-1 claims the filtered-`find` `.aiops` walk is bounded.
- **[LOW] guards.py:2210-2216: substituted words are capped per word, not in total, and by characters, not bytes → cap the running total per segment, in bytes.**
  - `rm $b $b …` builds about 1.4 GB of strings before any check runs.
  - An OOM kill blocks (fail closed), so it costs time and memory, not a bypass. The code reviewer notes the same about a word built from about 16,000 `$d` references.
- **[LOW] guards.py:2362: the `dir_rels` pass runs `_dir_rel` per judged target without reading the deadline → read it there.**
  - It stays well under 60 s, but architecture.md says every expanded target reads the deadline.
- **[LOW] guards.py:1129: `_braces` builds every alternative of one group before counting leaves → count first.**
  - `{` followed by about 32,000 commas allocates about 1 GiB before the 1,024 cap fires. It fails closed, with the wrong message.
  - `BRACE_RE` is quadratic on a `{` followed by commas and no `}`: within the documented quadratic residual.

Round 1 findings:
| Finding | Status |
|---|---|
| Brace explosion (HIGH) | fixed |
| E2BIG fail-open (MEDIUM) | fixed |
| Patch reading (MEDIUM) | partly fixed: the file and header paths are bounded, the `-d`/`-i` values are not (the HIGH above) |
| `**/` parity (LOW) | fixed |
| Per-target deadline (LOW) | mostly fixed (`dir_rels`) |
| Minor items | fixed |

Spec flags:
- **Block messages:** they show only words from the call and the limit constants.
- **Git timeout and failures:** they block.
- **New refusals:** they all fail closed.
- **The 60 s margin:** not yet held. `_patch_check` (HIGH) and `_find_hits_aiops` (MEDIUM) are outside it, and so are the Known-gaps archive members and incoming git.

## Plan conformance
S1-S12 are done and match the diff. Every deviation is logged, S10-S12's included:
- the PATH cache in place of resolving root and home once;
- the 10-group ratio case's weaker assertion;
- no `**`-alone fixture case;
- `_tree(globbing=True)`;
- the limit-name and CHANGELOG additions.

No file is outside the Steps.

The code reviewer adds MINOR items:
- the stale `MAX_BYTES` comment in `core/rules/bash.py:122` ("and the folded one");
- an untested case: `strict` lookups may block a delete inside a submodule if git rejects that pathspec;
- two stricter refusals to name in the docs: a project `**/x` glob walks `node_modules` and blocks past 65,536 entries, and a patch over 1 MiB is refused.

## Test-first evidence
- Each round 1 step has a tests-only red commit before its fix, and each fix carries `Red:` and `Green:` lines: S10 328f96d → 6b5103f, S11 d3fe4f6 → bb003e3, S12 63ade29 → 376f85b.
- The newline-fold pin was green at red, as the plan declares.
- One assertion was loosened in the green commit (`test_guards.py`, the 10-group case: no brace block instead of no block); it is logged as S10 (2).
- S1-S9 are as round 1 found them.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | AC-1 partial: the `_patch_check` values route |
| Security | 25 | 18 | One HIGH (`_patch_check` values, a hook-timeout fail-open), one MEDIUM (`_find_hits_aiops`) |
| Test quality & test-first | 20 | 19 | Red before green everywhere, strong oracles; no submodule or brace-memory case |
| Plan conformance | 10 | 10 | All deviations logged |
| Maintainability | 5 | 4 | Stale `MAX_BYTES` comment; leaves could be counted before they're built |
| **Total** | 100 | **89** | **CHANGES_REQUESTED**: a HIGH finding, and AC-1 not fully met |

## Fixes requested
1. **`_patch_check` values (HIGH).** Refuse a path over 4,096 bytes in `_rel` (or in `_patch_check`'s values), read the deadline per value, and cap the number of distinct `-d`/`-i` values at 1,024. Add red tests with amplified `-d`, `--directory=`, `-i` and `--input=` lists, both through the hook and with a fake clock.
2. **`_find_hits_aiops` (MEDIUM).** Read the deadline per entry, lower each pattern once, and cap the number of name and path tests.
3. **Substituted bytes (LOW).** Cap the running total of substituted bytes per segment, counted in bytes.
4. **`dir_rels` pass (LOW).** Read the deadline per judged target there.
5. **`_braces` (LOW).** Count a group's alternatives before building them.
6. **Minor:**
   - the `MAX_BYTES` comment;
   - a submodule case for strict lookups (allow or log);
   - name the `**/x` walk and the 1 MiB patch cap among the stricter refusals.
