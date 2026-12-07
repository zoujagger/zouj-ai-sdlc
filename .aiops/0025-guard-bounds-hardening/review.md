---
id: 0025
verdict: CHANGES_REQUESTED
commit: c4b93c1579d3ed7a000db95498f6686c574bcb67
score: 84/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-07
---

# Review: Bounded guard expansion and parsing, canonical order, test hygiene (round 3)

<!-- State 5 PRE-REVIEW, round 3 (after S13-S14, the round 2 fixes). Written from the reports of fresh-context reviewer
     personas that did not write the code (verifier, code-reviewer, security-reviewer), each given only the intent
     folder and the base branch. Round 1 (3a40e4b): CHANGES_REQUESTED, 80/100. Round 2 (a413f06): CHANGES_REQUESTED,
     89/100. -->

## Summary
Every round 2 fix is done, tested and committed test-first:
- no path of 4,096 bytes or more is resolved;
- patch option values are deduplicated, capped and checked against the deadline;
- `_find_hits_aiops` caps its tests and checks the deadline per entry;
- the substituted bytes, the `dir_rels` pass and brace groups are bounded.

The verifier finds every AC backed by tests. `make check` passes (842 tests, no skips) and so does `make validate`. No decision is looser than 0.4.0.

The verdict is still **CHANGES_REQUESTED**. Two HIGH findings and one MEDIUM remain: three more loops in `engine.sh pre-bash` that read no deadline. None is new to 0025 (main has the same code) or listed in the Known gaps, and each breaks R-1's one deadline per call:
- the code-reviewer and the security reviewer both name `_find_hits_protected`;
- the security reviewer alone names the `cd` chain and `_plugin_engine_sh`.

Three rounds have each found further loops that miss the deadline. Each fix so far has bounded one loop, which suggests a check that covers the whole call.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `PatchBound` (amplified option values, per-value deadline, value cap), `PathCap`, `ExpansionBound` (find tests, substituted total, `dir_rels`, brace groups, and rounds 1-2's), `ListingBound`, `tests/test_shell_hooks.py:1241` `EngineBounds`, `tests/test_core.py:2741` `Hygiene.test_guards_resolve_through_the_cap`. Three loops still read no deadline (Security). |
| AC-2 | ✅ met | `tests/test_core.py:2468` `test_command_bound`, `tests/test_guards.py:2852` `CommandBound`, `tests/test_core.py:2615` `Prescan` |
| AC-3 | ✅ met | `tests/test_core.py:837` `test_listing_entry_cap`, `:879` `test_walk_names_its_budget`, `:2362` (Grep and Glob order) |
| AC-4 | ✅ met | `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule` (911 entries); `tests/test_guards.py:1560` `EverydayCommands`; `:1535` `test_delete_inside_a_submodule` (0.4.0's decision) |
| AC-5 | ✅ met | `tests/test_core.py:2791` `Hygiene`, `tests/test_cli.py:1418` `test_docs_describe_0025`, `:1458` `test_changelog_has_the_release`; `make check`: no `skipped=` |

## Security
- **[HIGH] lib/sdlc_engine/guards.py:2124-2147 (`_find_hits_protected`): every name or path test is matched against every protected file, with no cap and no deadline.**
  - It runs before `_find_hits_aiops`, so S14's 1,024-test cap never reaches it.
  - The protected list includes every file under `.git/` (the default `.git/*` glob), up to 65,536.
  - Input: `find . -path a -path a … (≈7,000-8,000 tests, within the raw cap) -delete; rm -rf .aiops`, in a repo with `.aiops/`.
  - Cost: about 7,000 tests × thousands of `.git` files, each one or two `fnmatchcase` calls plus a `lower()`. Estimated at 50-75 s or more, growing with `.git`.
  - Fix: apply S14's treatment here (`FIND_TESTS` before listing, the deadline per file, patterns lowered once), sharing the test list with `_find_hits_aiops`.
  - The code-reviewer rates the same finding MAJOR.
- **[HIGH] guards.py:2256-2296 (the `cd`/`pushd` chain): the working directory grows without a bound, and no deadline is read per segment.**
  - The substituted-bytes total resets every segment, so a 32 KB `$b` can be reused in each one.
  - Input: `b=a/;b=$b$b` ×14, then `cd $b;` thousands of times, then `cd /repo; rm -rf .aiops`.
  - Cost: each segment parses and joins a path of 16k or more components. On Python 3.9-3.11 (the system `/usr/bin/python3` on macOS, Ubuntu 22.04 and Debian 12), pathlib's join copies the whole parts list, quadratic in the segments: minutes and about 1 GB, estimated. On 3.12 it's an estimated 15-20 s, still past the 5 s budget.
  - Fix:
    - cap the substituted bytes per call, not per segment;
    - read the deadline at the top of every segment;
    - refuse a `cd`/`pushd` whose cwd would reach 4,096 bytes.
- **[MEDIUM] guards.py:388-458 (`_plugin_engine_sh`): each `engine.sh` mention re-walks and re-joins every earlier `cd`, in every repo, with no deadline.**
  - Input: `cd /tmp;` ×4,000, then `. ./engine.sh;` ×2,300 against a harmless `/tmp/engine.sh`.
  - Cost: about 19 million inner iterations, estimated at 40-150 s.
  - Fix:
    - one forward pass over the `cd`s, bisected per mention;
    - the deadline per mention;
    - a cap on the number of mentions (fail closed as the plugin's).

Round 2 findings:
| Finding | Status |
|---|---|
| `_patch_check` values (HIGH) | fixed |
| `_find_hits_aiops` (MEDIUM) | fixed there; the same loop in `_find_hits_protected` is still open (HIGH above) |
| Substituted bytes | fixed per segment; can still be amplified across segments (the `cd` HIGH) |
| `dir_rels` | fixed |
| `_braces` | fixed |
| Minor items | fixed |

Spec flags:
- **Block messages:** they show only words from the call and the limit constants.
- **Git lookups:** they block on a timeout or a failure.
- **New refusals:** they all fail closed. `_path_capped` reached from `check_edit` blocks as G-FAIL-01, with the wrong cause named.
- **The 60 s margin:** not yet held, because of the three loops above.

## Plan conformance
S1-S14 are done and match the diff. Every deviation is logged, S13's and S14's included:
- the `>=` path cap after musl's ENAMETOOLONG;
- the gitlink submodule;
- the amplified-values assertion that now accepts either refusal.

No file is outside the Steps.

MINOR items:
- The Deviation log's S14 (3) says both `_fnmatch` callers lower the pattern once; `_find_hits_protected` lowers it once per file × test.
- The plan's Test definitions name the `dir_rels` case inside `test_per_target_loops_read_the_deadline`; it is a separate test, `test_dir_rels_pass_reads_the_deadline`.
- The verifier notes that the amplified-option tests run `check_bash` in a child process, not `hooks/engine.sh`. The end-to-end evidence is the logged S14 probe.

## Test-first evidence
- S13: red 8140bdd (tests only) → 7aeb1cd (`Red:` and `Green:` lines, 837 tests).
- S14: red 7e42039 (tests only) → b08c277 (842 tests, twice). The submodule pin was green at red, as declared.
- Every test edit in a green commit is logged: S13 (2), S14 (1) and (2).
- MINOR: the deadline half of `ExpansionBound.test_find_filters_read_the_deadline` doesn't pin S14's per-entry read. The patched `_fnmatch` already moves the clock past 5 s inside `_find_hits_protected`, so `_find_hits_aiops`'s walk blocks first.
- S1-S12 are as rounds 1 and 2 found them.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-1 partial: three loops without a deadline; the docs' "1,024 find tests" doesn't hold on the G-FILE-05 path |
| Security | 25 | 16 | Two HIGH (`_find_hits_protected`, the `cd` chain), one MEDIUM (`_plugin_engine_sh`); all already on main |
| Test quality & test-first | 20 | 18 | Red before green throughout; one deadline assertion doesn't pin its fix |
| Plan conformance | 10 | 10 | All done and logged; one inaccurate log line |
| Maintainability | 5 | 4 | Two find-filter loops with different bounds |
| **Total** | 100 | **84** | **CHANGES_REQUESTED**: two HIGH findings, and AC-1 not fully met |

## Fixes requested
1. **A wall-clock watchdog for the whole pre-bash call (recommended, closes the class).** For example, `signal.setitimer` in `check_bash` raising ScanBounded at a hard limit well under 60 s, blocking with G-FAIL-03.
2. **`_find_hits_protected` (HIGH).** Share `FIND_TESTS` with `_find_hits_aiops`, read the deadline per file, lower patterns once.
3. **The `cd` chain (HIGH).** Cap the substituted bytes per call, read the deadline per segment, refuse a cwd of 4,096 bytes or more.
4. **`_plugin_engine_sh` (MEDIUM).** One forward pass over the `cd`s, the deadline per mention, a cap on mentions.
5. **Minor:**
   - pin `_find_hits_aiops`'s per-entry read in its test;
   - correct the S14 (3) log line and the Test definitions name.
