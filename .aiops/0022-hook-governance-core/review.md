---
id: 0022
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 75f600805a87fcfdee3b95359f989773f5b367a6
score: 91/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-01
---

# Review: Hook governance core: ports and adapters, read and file guards

<!-- State 5 PRE-REVIEW, round 3. Written from the reports of three new fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer), each given only the intent folder (with round 2's review) and the base branch
     (main), run at 75f6008, read-only. Round 1 (CHANGES_REQUESTED 72) and round 2 (CHANGES_REQUESTED 80) are in git
     history (80a8a63, d84804a). -->

## Summary
Round 2's HIGH is fixed. The deadline now starts before the list is read. Each pattern compiles lazily, inside the
per-entry deadline, and the plugin list is matched before the project list is read. Ranges and POSIX classes compile
to the probed string's characters, so their cost doesn't depend on their width. All three reviewers confirmed this,
and tests cover it. The round 2 MINORs are fixed too.

The verifier says VERIFIED. The code reviewer finds no BLOCKER, CRITICAL, HIGH or MAJOR issue. The security reviewer
says PASS: it found no new exploit path, and every behaviour change it found from main is stricter.

The remaining findings are two MEDIUM security gaps that main already has, plus LOW and MINOR items. They are listed
below as follow-ups. Two LOW findings (matcher items 1 and 2) are narrow cases on project-list syntax where the
branch is looser than main.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core.py:86` `Port.test_core_reads_no_harness_shape` (AST scan); `tests/test_core.py:501-598` `Rules.*` reach G-SEC-03/04/05/06, G-FILE-04, G-TOOL-01/04 and G-FAIL-03/05/06 from hand-built `ToolCall`s. Caveats (LOW): the scan bans the names only as string constants and `environ`/`getenv`; `aiops_enabled` reaches the environment implicitly through `subprocess` |
| AC-2 | ✅ met | `tests/test_core_parity.py:30,36` replays all 217 corpus entries (fixture unchanged since 7cc730d) byte for byte; `tests/test_core.py:602` (adapter), `:540`/`:569` (`~user`, `call.home`), `:699-803` `Payloads`. Every logged drift is stricter (R-8) |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:1550-1658` `ShellAdapters` (no python, exit 1/3/127, TERM/INT/HUP, only 0 allows, missing module); `tests/test_core.py:630` (G-FAIL-02), `:639` (G-FAIL-05), `Lists` (G-FAIL-06), `SecretScanLists` (G-FAIL-03) |
| AC-4 | ✅ met | `tests/test_core.py:409` `Paths` differential against `lib.sh`, `:430` readlink; `:220` 1 MiB two-star list; `:237-347` bounded-list cases (256-byte cap, POSIX classes, deadline per entry, wide ranges, lazy compile, plugin list first); `tests/test_shell_hooks.py:1660` `PathologicalLists` end to end. The 1 MiB bound is tested at `ListSet` level; the end-to-end guard-read timing (1.25 s vs 37 s on main) is the S10 log measurement |
| AC-5 | ✅ met | `ShellAdapters.test_adapters_are_thin` (17 lines each, no `lib.sh`, no jq); `hooks/hooks.json` unchanged; `tests/test_cli.py` Docs; `make check` 720 OK (3 skipped), rerun by the verifier and the code reviewer; `make validate` (= `make build`) rc 0, with only the existing root `CLAUDE.md` warning. Bash 3.2 (55 tests) and latency medians (guard-read 146 → 38 ms, guard-files 51 → 36 ms) come from the S16 log; reviewers could not rerun them (no Docker, permissions) |

## Security
No CRITICAL or HIGH. Every behaviour change from main is stricter:
- `notebook_path` is checked.
- A non-string path is refused, and so is a NUL byte.
- `aiops_enabled` treats the repo as initialized when git fails.
- `~user` paths are checked.
- The credential scan also covers the decoded strings.
- The scan refuses extglob and 3-star patterns.

The matcher agreed with bash 5.3 on a fuzz of about 12,000 random glob and string pairs, with 0 mismatches.

- **[MEDIUM, pre-existing on main] `lib/sdlc_engine/core/rules/read.py:217-218`: a symlink with a template name lets
  Grep and Glob through.** The template check runs on the path as given, so a link like `keys.pub` → `~/.ssh` (or
  `.env.example` → a secret directory) skips the `<form>/x` directory probe for every resolved form. `check_search`
  checks only roots outside the repo. Reproduced on HEAD and main: Grep and Glob on `keys.pub` exit 0, the same link
  under a plain name gives G-SEC-06, and Read `keys.pub/id_ed25519` is blocked. → decide template-ness per form (probe
  `<form>/x` unless that form's own rel is a template), and add a corpus or test case. This is stricter, so R-8
  allows it.
- **[MEDIUM, pre-existing on main] `lib/sdlc_engine/secret_scan.py` `_expand` / `ancestor_hit`: glob expansion runs
  outside the deadline.** In `grep -l zz /*/*/*/*/*/*; cat ~/.ssh/id_ed25519`, `glob.glob` expands the first word
  before any `ListSet.match`. Measured: depth 5 (272k paths) took 4.4 s and was then blocked by G-FAIL-03; depth 6 ran
  past 115 s, beyond the 60 s hook timeout (fail-open). The end-to-end timeout was not run. This contradicts
  `docs/architecture.md`'s "blocks before Claude Code's hook timeout". guard-bash moves onto the core in 0023. → use
  `iglob` and check the deadline every N results, or cap results and return G-FAIL-03; bound the `ancestor_hit`
  scandir the same way; otherwise narrow the doc wording and list the residual in `docs/enforcement.md`.
- **[LOW, as on engine.sh and main's scan] `hooks/guard-read.sh:12`, `hooks/guard-files.sh:12`.** Without
  `/usr/bin/python3`, the guards run the first `python3` on PATH, which a shell write into a user-writable PATH
  directory could plant. Also (verifier): an old `/usr/bin/python3` blocks every call even when a newer one is on
  PATH. This fails closed and is an availability issue only.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| A parity gap fails open on secrets | Yes | corpus replay green; matcher fuzz shows no divergence; the `.pub` link gap is shared with main, not a parity gap |
| python3 is a single point of failure | Yes | any status but 0/2 → G-FAIL-04; TERM/INT/HUP → G-FAIL-05; `/usr/bin/python3` first, `-I`; a python older than 3.9 fails on syntax and is blocked |
| A planted module | Yes | `-I`, `sys.path.insert(0, "$plugin/lib")`; no cwd entry on `sys.path` (checked) |
| Matcher semantics change for the secret scan | Yes | results equal bash; the scan shares `ListSet` (stricter on extglob and 3-star patterns) |
| No change to approvals, signing, the lock, the CI audit or hooks.json | Yes | `approvals.py`, `machine.py`, `hooks/hooks.json` untouched |

## Other findings
1. **[LOW] `lib/sdlc_engine/core/lists.py:88-97`: a multi-character collating symbol is read as a set of letters.**
   `[[.space.]]` means a space in bash but the letters `s p a c e` in the core. Checked: `a[[.space.]]b` against
   `"a b"` matches in bash and not in the core. A human-written project pattern using it would be looser than main.
   → refuse names longer than one character (`ListUnusable`) or map the POSIX names; add such atoms to the
   differential at `tests/test_core.py:186`.
2. **[LOW] `lib/sdlc_engine/core/lists.py:7-8`, `tests/test_core.py:211`: `?` and ranges count code points, and the
   differential runs only under `LC_ALL=C.UTF-8`.** Main matched in the inherited locale. Under C/POSIX, `id_rsa??`
   matched `id_rsaé` on main but not on the branch. The shipped lists contain no `?` or `[`. → document this (the plan's
   "byte order (C locale)" is wrong for `?`), or also run the differential under `LC_ALL=C`.
3. **[LOW] `lib/sdlc_engine/core/rules/common.py:30`: `aiops_enabled` runs `git` via the process PATH with inherited
   `GIT_*` variables.** That is an implicit environment read under `core/` (R-1, architecture). It behaves as on main
   and fails closed. → use a fixed environment and `call.path_dirs`, or record it as a residual.
4. **[LOW] Test strength (verifier).**
   - The AC-1 AST scan misses identifiers and attributes named `tool_input`, and `os.getenvb`. The code is clean
     today.
   - There is no end-to-end 1 MiB test in CI.
   - The signal test uses a 1 s stub, not a slow adapter.
5. **[MINOR] `lib/sdlc_engine/core/lists.py:67-68`: dead code.** The static range branch in `_Class.regex` is
   unreachable since S15, and `compile_glob` (line 243) is a bare alias of `Glob`. → remove both.
6. **[MINOR] Bookkeeping.**
   - Green commit 27d7167 widened the matcher differential's atoms without a log entry (strengthening only).
   - `secret_scan.py:14,110` still uses `fnmatchcase` for the `.env` word check (pre-existing, 0023).

## Plan conformance
- S1-S16 are present and match the diff. The plan was re-approved after each review round: d58a892 for S11-S14 and
  a87612c for S15-S16.
- Files outside the plan are exactly the logged ones (`core/errors.py`, `core/rules/common.py`,
  `tests/test_rules.py`) plus `.aiops/0022-*`. `hooks.json` and `hooks/lib.sh` are untouched.
- The Deviation log matches the code:
  - `(glob, reason)` pairs
  - lazy compile inside the per-entry deadline
  - plugin list first
  - range and class compile to the probed characters
  - `check_search(home=)`
  - `raw` renamed to `given`
- The only unlogged change is the 27d7167 test widening.

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | n/a (baseline corpus) | 7cc730d |
| S2-S9 | 90e4cfc, 858ee1f, 1b53614, e7439ee, 8b1322a, 3fd104e, 6f7ca90, 50535b9 | 64f9450, 27d7167, d63ac65, 6e28654, dce30a3, 09a7ccd, dbec799, 3b28d3e |
| S10 | n/a (verification) | 10b89de, 247203c (perf fix with its test, logged) |
| S11-S14 | de70f91, c9b7fa9, 554b264, 04cb6eb | 8b6fb74, b87ddb6, c914808, be9668d |
| S15-S16 | e98f262, 7deec70 | c77fb19, 6b01a71 (the positive `re` assertion couldn't be red; logged) |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | every AC met; two narrow project-list syntax cases looser than main (LOW 1, 2) |
| Security | 25 | 21 | no CRITICAL/HIGH, no new exploit path; two MEDIUM gaps shared with main; one LOW |
| Test quality & test-first | 20 | 18 | real differentials and end-to-end pathological runs; one locale only; one unlogged test widening; AC-4's bound proven at `ListSet` level |
| Plan conformance | 10 | 10 | steps, two re-approvals and deviations in order |
| Maintainability | 5 | 4 | dead range branch, trivial alias |
| **Total** | 100 | **91** | PASS: ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Recommended follow-ups (not blocking)
1. MEDIUM: decide template-ness per resolved form in the read rule (the `.pub` link to a secret directory).
2. MEDIUM: bound `secret_scan` glob expansion and `ancestor_hit` by the deadline, or narrow the architecture wording
   and list the residual (could ride with 0023, which moves guard-bash onto the core).
3. LOW: refuse multi-character collating names; document, or test, the locale semantics of `?` and ranges.
4. LOW: fixed environment for `aiops_enabled`'s git; the PATH-python fallback in the two adapters.
5. MINOR: remove the dead range branch and the `compile_glob` alias; widen the AC-1 AST scan.
