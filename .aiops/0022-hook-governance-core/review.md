---
id: 0022
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 163b3c7
score: 72/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-01
---

# Review: Hook governance core: ports and adapters, read and file guards

<!-- State 5 PRE-REVIEW, round 1. Written from the reports of three fresh-context reviewer agents (verifier,
     code-reviewer, security-reviewer). Each was given only the intent folder and the base branch (main = d70ac74),
     ran at 163b3c7, and was read-only. -->

## Summary
`guard-read` and `guard-files` now decide in a harness-neutral Python core behind `core.decide()`, with thin
fail-closed shell adapters. The port is faithful on all 217 recorded calls (the corpus was confirmed green against
main's bash scripts by two reviewers), the path resolver and matcher agree with bash on differential tests, and both
hooks are faster. **CHANGES_REQUESTED (72/100):** the security reviewer found a **HIGH regression**: a project
`secret-paths` list the agent can write makes the new matcher run past Claude Code's 60 s hook timeout, so the call
goes through (fail-open), in guard-read, guard-files and the guard-bash scan. The code reviewer found a **MAJOR**
looser decision (`~user` Grep/Glob roots) and further looser edge cases outside the corpus. R-8 ("never looser") and
the S3 deadline claim don't hold yet.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_core.py:86` `Port.test_core_reads_no_harness_shape` (AST of every `core/**/*.py`); `tests/test_core.py:392-446` `Rules` reach G-SEC-03/04/05/06, G-FILE-04, G-TOOL-01/04, G-FAIL-03/05/06 and the allows from hand-built `ToolCall`s. Nit: `read.py` → `secret_scan.check_search` → `os.path.expanduser` reads HOME (outside `core/`) |
| AC-2 | ⚠️ partial | `tests/test_core_parity.py:30,36` and `tests/test_core.py:451`: the 217-entry corpus matches (status, rule, stderr), and the corpus is green against main (verifier, code-reviewer). **Outside the corpus** the branch allows calls main blocks: `~user` Grep/Glob roots (G-SEC-03 on main), non-object `tool_input` (G-FAIL-02 on main), non-string Grep `path`, a NUL in `file_path`, HOME unset or a missing/relative `CLAUDE_PROJECT_DIR`; and the timeout route below makes three more decisions effectively looser |
| AC-3 | ✅ met | `tests/test_shell_hooks.py:1550+` `ShellAdapters` (no python, exit 1/3/127, only 0 allows, TERM/INT/HUP, broken module); `tests/test_core.py:479` bad JSON (G-FAIL-02), `:488` crash outside `decide` (G-FAIL-05), `:143` unusable lists; security reviewer re-checked no python, `null`/array JSON, lone surrogate, unset HOME, closed stderr, SIGTERM |
| AC-4 | ⚠️ partial | `tests/test_core.py:300` `Paths.test_agrees_with_lib_sh` (differential with `lib.sh`), `:321` readlink failure: met. The 1 MiB two-star bound holds (1.25-1.60 s end to end, three measurements), but the bounded-matching requirement (R-9, and S3's deadline) fails for POSIX-class patterns: 141-169 s (security reviewer, HIGH below); `test_matching_past_the_deadline_fails_closed` uses `deadline=0`, which trips at the first entry and misses the gap |
| AC-5 | ⚠️ partial | `ShellAdapters.test_adapters_are_thin` (17 lines each, no `lib.sh`, no jq); `Docs.test_docs_describe_the_governance_core`; Bash 3.2 run OK (verifier reran it: 36 tests); latency below main (both reviewers reproduced). Gap: R-10's toolchain threat-model row (`docs/architecture.md`, toolchain and "Safety off" rows) doesn't name the core. `make check` passed for the verifier (701 OK); one code-reviewer run failed the unrelated timing test `TestLockForms.test_dotted_tokens_cost_like_plain_ones` under load (1 in 3 runs alone) |

## Security
- **[HIGH] REGRESSION `lib/sdlc_engine/core/lists.py` `ListSet.match` (`k & 1023 == 0`) and `_Segment.find`/`at` (Python
  predicate loop for POSIX classes): an agent-written list outlives the hook timeout → fail-open.** In a repo without
  `.aiops/` the agent may write `.aiops/config/secret-paths` (main and branch allow it). ~220-500 lines of
  `*[[:print:]]???…(2000 ?)…\x01* x` pass the list rules; a ~4000-byte path or word not matched by the shipped list then
  costs minutes with no deadline check (under 1024 entries the deadline is read only at entry 0). Measured: Read through
  a symlink to a fixture `~/.ssh/id_rsa` blocks in 10 s on main, 169 s on the branch; a `~/bin/git` Write 8 s → 141 s;
  a Bash `cat … ; cat ~/.ssh/id_rsa` 0 s → 142 s (the scan now uses this matcher instead of C `fnmatch`). Each block
  arrives after Claude Code's 60 s timeout. → check the deadline on every entry and inside the segment loops; compile
  POSIX classes to regex classes so every segment runs in `re`; cap pattern length (e.g. 256 bytes → G-FAIL-06);
  lower the per-call deadline; add a pathological-list case for guard-read, guard-files and the guard-bash scan that
  must block in under ~20 s.
- **[MAJOR] `lib/sdlc_engine/adapters/claude_code.py:65-66`, `core/rules/read.py:44-46,71`: `~user` search roots are no
  longer refused by the scan.** The adapter rewrites `~zoujagger` to `$HOME` + `zoujagger` before the scan's
  `os.path.expanduser`; Grep/Glob `{"path": "~zoujagger"}` is G-SEC-03 on main, allowed on the branch. → pass the raw
  value to the scan (or expand `~name` as `expanduser` does) and add `~<user>` entries to the corpus.
- **[MINOR] `claude_code.py:56,58-66`: malformed payloads main refused are allowed** (non-object `tool_input` → main
  G-FAIL-02; non-string Grep `path` → main G-FAIL-03; NUL in `file_path` → main G-SEC-04/06; HOME unset on any Read →
  main G-FAIL-05). → G-FAIL-02 for a non-object `tool_input` or a non-string path field, G-FAIL-05 for a NUL, HOME
  required where `~` is expanded; log what remains.
- **[MINOR] `core/rules/read.py:23-33`, `files.py:26,66-70`: a missing or relative `CLAUDE_PROJECT_DIR` is no longer a
  failure** (main's `cd "$root"` failed closed); a relative root resolves against `/`. → refuse a `project_root` that
  isn't an existing absolute directory (G-FAIL-05).
- **[MINOR] `core/rules/common.py:23-33`: an `aiops_enabled` git timeout or OSError reads as "not initialized"**, skipping
  protected-paths. → treat it as initialized.
- **[LOW] pre-existing: NotebookEdit's `notebook_path` is never checked** (main mapped only `file_path` too). → map it to
  the target for NotebookEdit.

Spec flags:
| Flag | Mitigated? | Evidence |
|---|---|---|
| A parity gap fails open on secrets | **Partly** | corpus green on main and branch; 286,500-case matcher fuzz shows no looser result; but the timeout route and the `~user`/malformed-payload cases above are looser |
| python3 is a single point of failure | Yes | `hooks/guard-read.sh:12-17`, `guard-files.sh:12-17`; no python3 → G-FAIL-04 (tested and re-checked) |
| A planted module | Yes | `-I -c` with `sys.path.insert(0, "$plugin/lib")`; plugin from `CLAUDE_PLUGIN_ROOT` or the script's directory |
| Matcher semantics change for the secret scan | Results yes, **cost no** | identical results on shipped lists (fuzz); the Python predicate path is what makes the guard-bash scan time out |

## Plan conformance
- S1-S10 are present with the planned files; the extra files are logged (`core/errors.py`, `short()` in `model.py`,
  `core/rules/common.py`, recursive `tests/test_rules.py` sources). `hooks.json` and `hooks/lib.sh` are unchanged.
- Logged deviations check out (verifier): corpus size, 17-line adapters, no `lib.sh`/jq, 701 tests, latency and 1 MiB
  figures.
- **Unlogged:** the looser decisions above, the HOME-unset behaviour change for guard-read, and the S3 claim that the
  20 s deadline keeps an adversarial list fail-closed (it doesn't for lists under 1024 entries).
- Nits: the plan's test-definitions table names `Rules::test_every_rule_id_without_json`, which doesn't exist (the
  coverage is split across `Rules`' tests); `R-1` says "frozen dataclass" (logged S10 change to plain classes).

## Test-first evidence
| Step | Red (tests only) | Green |
|---|---|---|
| S1 | n/a (baseline corpus, green by design; the altered-entry demo wasn't committed, as planned) | 7cc730d |
| S2 | 90e4cfc | 64f9450 |
| S3 | 858ee1f | 27d7167 |
| S4 | 1b53614 | d63ac65 |
| S5 | e7439ee (rerun by the code reviewer: 5 failures) | 6e28654 |
| S6 | 8b1322a | dce30a3 |
| S7 | 3fd104e | 09a7ccd |
| S8 | 6f7ca90 (rerun by the code reviewer: 22 failures) | dbec799 |
| S9 | 50535b9 | 3b28d3e |
| S10 | n/a (verification); `test_imports_stay_light`'s new assertions added with the fix 247203c (logged, checked to fail on the pre-fix modules) | 10b89de, 247203c, 163b3c7 |

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 30 | AC-1, AC-3 met; AC-2, AC-4, AC-5 partial (looser decisions outside the corpus, the unbounded POSIX-class route, R-10's toolchain row) |
| Security | 25 | 15 | one HIGH regression (fail-open by timeout), one MAJOR looser decision; flags partly mitigated |
| Test quality & test-first | 20 | 16 | real differentials against bash, corpus proven on main, red commits verified; no timing case for a pathological list, the deadline test can't see the gap, corpus lacks `~user` and several G-FAIL causes and was recorded without jq |
| Plan conformance | 10 | 7 | steps and most deviations logged; the looser decisions and the S3 deadline claim aren't |
| Maintainability | 5 | 4 | small, clear modules; mid-file `__main__` in `tests/test_core.py:242`, `call.cwd` unused by the rules |
| **Total** | 100 | **72** | PASS needs ≥ 80, no BLOCKER, no CRITICAL/HIGH, every AC met |

## Fixes requested
1. **HIGH:** bound matching for every list size and pattern shape: deadline checked per entry and inside segment
   scans; POSIX classes compiled to regex classes (no Python predicate loop); a pattern length cap (G-FAIL-06); a
   per-call deadline well under 60 s; tests with a pathological POSIX-class list that must block quickly in guard-read,
   guard-files and the guard-bash scan.
2. **MAJOR:** `~user` search roots reach the scan as `expanduser` would read them; corpus entries for `~<user>` Grep/Glob.
3. **MINOR:** malformed payloads fail closed as on main (non-object `tool_input`, non-string path fields, NUL in a path,
   HOME needed for `~`); a missing or relative project root fails closed; an `aiops_enabled` git failure counts as
   initialized.
4. **MINOR:** R-10's toolchain and "Safety off" threat-model rows name the core; move `tests/test_core.py`'s
   `__main__` block to the end; correct the plan's test-definitions name.
5. **LOW (pre-existing, optional):** check NotebookEdit's `notebook_path`.
6. **Not this change:** the timing-flaky `TestLockForms.test_dotted_tokens_cost_like_plain_ones` (guard-tests,
   unchanged here) for a later intent, or a wider margin if the human prefers.
