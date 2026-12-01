---
id: 0022
title: "Hook governance core: ports and adapters, read and file guards"
status: Approved
spec: ./spec.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T08:26:38Z
approved-via: cli
approved-sha256: 7cbe4d90f072eb991955e17bdec92a7260701839334c6a99962e752d85b7bce6
---

# Plan: Hook governance core: ports and adapters, read and file guards

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Parity first, then the core bottom-up, then the switch:
1. **S1 records the baseline.** A corpus of payloads with today's exit status and rule id, recorded from the current
   `guard-read.sh` and `guard-files.sh`, and a parity test that is green against them. It is committed before any
   rule moves, so every later step is judged against today's behaviour (spec R-8).
2. **S2-S7 build the core** without touching a hook: the port and decision type, the list reader and bash-compatible
   matcher, the path resolver, the secret scan's switch to the shared lists, the read and file rules, and the Claude
   Code adapter. Each is proven by unit tests and, where a bash original exists, a differential test against it:
   `lib.sh`'s `real_path`, `lexical_path` and `[[ == ]]` stay until 0023 because `guard-bash` and `guard-tests` use them.
3. **S8 switches the two scripts** to thin adapters; the corpus and the existing verdict tests must stay green.
4. **S9 documents; S10 verifies** (Bash 3.2, latency, the 1 MiB bound).

Existing code reused: the guards' logic in `hooks/guard-read.sh:43-79` and `hooks/guard-files.sh:36-121`;
`hooks/lib.sh:75-130` (list rules), `:215-338` (path rules); `secret_scan.py:44-58` (`patterns`, replaced), `:73-96`
(`secret_hit`, `ancestor_hit`), `:185-230` (`check_search`, `main`); `hooks/engine.sh:31-45` (the python selection and
exit mapping the shell adapters copy); the `PluginCopyCase` harness (`tests/test_shell_hooks.py:1128`).

## Steps
- [x] **S1**: Record today's decisions as a parity corpus.
  - **Files:**
    - `tests/guard_corpus.py` (create): fixture builders (a repo with `.aiops/` or without, secret files, symlinks to
      secrets, `..` forms, a fake plugin root, a home with `bin/`, a user-writable PATH directory, templates, public
      keys) and the payload list: every payload of the existing guard-read and guard-files tests, plus at least one
      case per rule id (`G-SEC-03/04/05/06`, `G-FILE-04`, `G-TOOL-01/04`, `G-FAIL-02/05/06`) and per Grep/Glob form
      (`path`, `glob`, Glob `pattern`, a directory holding a secret directory).
    - `tests/fixtures/guard-corpus.json` (create): the recorded `{hook, setup, payload, rc, rule}` entries, written by
      `python3 tests/guard_corpus.py --record` against the current scripts.
    - `tests/test_core_parity.py` (create): runs every entry through `hooks/<hook>.sh` and compares exit status and
      `[rule id]`; also checks that the corpus holds every rule id above.
  - **Test first:** the parity test is green against today's scripts (the baseline), and red when one entry's
    expected rule is altered by hand (shown once, not committed).
  - Covers: AC-2
- [x] **S2**: Add the port: `ToolCall`, `Decision`, `decide`, the message renderer.
  - **Files:**
    - `tests/test_core.py` (create): `Decision` rendering is byte-equal to today's two-line block format; `decide`
      turns an exception inside a rule into a `G-FAIL-05` block naming the cause; an AST check that no module under
      `lib/sdlc_engine/core/` mentions `tool_name`, `tool_input`, `CLAUDE_` or `os.environ`.
    - `lib/sdlc_engine/core/__init__.py`, `core/model.py`, `core/port.py` (create).
  - **Test first:** `tests/test_core.py` fails on the missing package.
  - Covers: AC-1
- [x] **S3**: Add the pattern-list reader and the bash-compatible matcher.
  - **Files:**
    - `tests/test_core.py` (modify): reader cases from `PatternListErrors` (absent project list, missing plugin list,
      not a regular file, a FIFO never opened, over 1 MiB, an extglob operator, more than two `*`, unresolvable path,
      a last line without newline); a differential matcher test against bash `[[ "$x" == $g ]]` (run in `bash`) over
      generated pairs with `*`, `?`, `[...]`, `[!...]`, `[^...]`, ranges, `[[:alpha:]]`-style classes, `\` escapes and
      `/`; the 1 MiB two-star list against a 4096-byte path decides in under 5 s.
    - `lib/sdlc_engine/core/lists.py` (create): `read_list(path, required)`, `match(rel, patterns)`, `ListError`;
      the matcher compiles each glob into segments and matches without backtracking.
  - **Test first:** the new tests fail on the missing module.
  - Covers: AC-3, AC-4
- [x] **S4**: Add the path resolver.
  - **Files:**
    - `tests/test_core.py` (modify): every `RealPath` case (`tests/test_shell_hooks.py:2289` onward) run against both
      `lib.sh`'s `real_path`/`lexical_path` and `core.paths`, same result or both refused; plus the cases bash can't
      fake in Python the same way (an `os.readlink` failure, patched).
    - `lib/sdlc_engine/core/paths.py` (create): `real_path(path, cwd, pattern=False)`, `lexical_path(path, cwd)`,
      `short(text)`, `PathError` with today's reasons.
  - **Test first:** the differential tests fail on the missing module.
  - Covers: AC-4
- [x] **S5**: Switch the secret-read scan to the shared lists.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify, `SecretScanLists`): an oversized, extglob or three-star `secret-paths`
      list now gives `G-FAIL-03` from the scan too; a project glob with `[^…]` or `\` matches as bash does.
    - `lib/sdlc_engine/secret_scan.py` (modify): `patterns()` delegates to `core.lists.read_list`, `secret_hit` to
      `core.lists.match`; `ListError` becomes `core.lists.ListError`.
  - **Test first:** the new `SecretScanLists` cases fail (the scan reads those lists today).
  - Covers: AC-3
- [x] **S6**: Add the read and file rules behind the port.
  - **Files:**
    - `tests/test_core.py` (modify): hand-built `ToolCall`s reach every rule id of R-6 and R-7 (`G-SEC-03/04/05/06`,
      `G-FILE-04`, `G-TOOL-01/04`, `G-FAIL-03/05/06`) and the allows (templates, `.pub`, empty path, the plugin being
      the repo, an uninitialized repo for `G-FILE-04`), with no JSON involved.
    - `lib/sdlc_engine/core/rules/__init__.py`, `core/rules/read.py`, `core/rules/files.py` (create); `core/port.py`
      (modify): route `read`/`search` and `write` actions.
  - **Test first:** the rule tests fail (`decide` has no rules yet).
  - Covers: AC-1
- [x] **S7**: Add the Claude Code adapter.
  - **Files:**
    - `tests/test_core.py` (modify): the adapter run as `python3 -I` with each corpus payload gives the recorded status
      and rule; non-JSON and non-object input → `G-FAIL-02`; a crash outside `decide` → `G-FAIL-05`; after import,
      `sys.modules` holds none of `sdlc_engine.cli`, `.approvals`, `.lifecycle`, `.setup`.
    - `lib/sdlc_engine/adapters/__init__.py`, `adapters/claude_code.py` (create): payload → `ToolCall` (fields of R-2,
      `~` expansion, `CLAUDE_PROJECT_DIR`/`$PWD`, `CLAUDE_PLUGIN_ROOT`, `HOME`, `PATH`), `Decision` → exit status and
      stderr; `main(argv)` for `read` | `files`.
  - **Test first:** the adapter tests fail on the missing module.
  - Covers: AC-2, AC-3
- [x] **S8**: Replace `guard-read.sh` and `guard-files.sh` with thin adapters.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): new `ShellAdapters` cases: each script is at most 25 lines and sources no
      `lib.sh`; no python3 on PATH and no `/usr/bin/python3` (a copied plugin with `PY` overridable for the test) →
      `G-FAIL-04`; a python3 stub exiting 1 or 3 → `G-FAIL-04` naming the status; TERM/INT/HUP → `G-FAIL-05`; exit 0
      only when the adapter returned 0. The bash-mechanics cases that no longer apply to these two guards
      (`test_missing_lib_sh_in_every_guard`, the jq stub in `test_intentional_blocks_print_one_message`,
      `test_readlink_failure_blocks`' guard-read call) keep their other guards and drop these two, each pointing to
      the S3/S4/S7 test that now covers the cause.
    - `hooks/guard-read.sh`, `hooks/guard-files.sh` (rewrite).
  - **Test first:** the `ShellAdapters` cases fail against today's scripts (too long, source `lib.sh`, no
    `G-FAIL-04`). The S1 parity test and every other existing test stay green after the rewrite.
  - **A corpus entry where today's script allows and the core blocks** (a real fail-open) ships as the stricter
    decision: its recorded expectation is updated in the same commit, and the payload and reason go in the Deviation
    log and the CHANGELOG entry (zoujagger, 2026-12-01). A looser decision is never accepted.
  - Covers: AC-2, AC-3, AC-5
- [x] **S9**: Document the core.
  - **Files:**
    - `tests/test_cli.py` (modify, `Docs`): `docs/architecture.md` names `core.decide` and `adapters/claude_code.py`;
      `defaults/rules.md`'s `G-FAIL-04` names guard-read and guard-files; the CHANGELOG's `[Unreleased]` says python3
      ≥ 3.9 is required for Read, Grep, Glob, Edit and Write.
    - `docs/architecture.md` (modify): the diagram, the module list, the secrets and toolchain threat-model rows.
    - `defaults/rules.md` (modify): `G-FAIL-02`, `G-FAIL-04`, `G-FAIL-05`.
    - `CHANGELOG.md` (modify): `[Unreleased]` `### Changed` entry.
  - **Test first:** the new `Docs` checks fail.
  - Covers: AC-5
- [x] **S10**: Prove the change.
  - **Commands:**
    - `make check`; `make validate`;
    - the shell-adapter and parity tests under a throwaway image built `FROM bash:3.2` with `apk add python3`, run as
      uid 65534, and under bash 5;
    - latency: 20 Read and 20 Write payloads through the old scripts (from `main`) and the new ones, median wall time
      each, same machine; a higher median fails AC-5: stop, profile the adapter's import path and fix it before the
      review (zoujagger, 2026-12-01);
    - the 1 MiB two-star list against a 4096-byte path through `guard-read.sh`;
    - `git diff --name-only main...HEAD`: only the files above and `.aiops/0022-*`.
  - **Files:** none. The results go in the Deviation log and in review.md.
  - **Test first:** none; this step is the verification.
  - Covers: AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A parity gap lets a secret read or write through | medium | high | S1's corpus is committed green before any rule moves; S8 must keep it green; a stricter decision is logged (R-8) |
| The matcher differs from bash on an edge (locale ranges, classes, escapes) | medium | medium | S3's differential test runs real bash; ranges are byte order (C locale), as the shipped lists use none; documented |
| `/usr/bin/python3` is older than 3.9 | low | high: every Read/Edit blocks | the adapter exits non-0 on a syntax error → `G-FAIL-04` names python ≥ 3.9; README already requires it |
| Python start is slower than bash on some hosts (WSL, macOS) | medium | medium | S10 measures; the adapter imports only `core/`; if slower, the step logs it and the review decides |
| A test stubs a command the Python code no longer calls (readlink, jq), so a fault test silently passes | medium | medium | S8 lists each such case and moves its cause to an S3/S4/S7 test |
| The secret scan's matcher change alters `guard-bash`'s decisions | low | medium | shipped lists use only `*`, `?`, literals; S5's tests and the full suite cover guard-bash |
| Anaconda `ruff` on PATH reformats the repo when the hooks load | high if the hooks load | high | `git status` after each edit; restore anything outside the step |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_core.py::Port::test_core_reads_no_harness_shape`; `::Rules::test_every_rule_id_without_json` | unit | the core is harness-neutral and reaches every read/file rule id |
| AC-2 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `::test_corpus_covers_every_rule`; the existing guard-read/guard-files verdict tests | integration | same exit status and rule id as today's scripts |
| AC-3 | `tests/test_shell_hooks.py::ShellAdapters` (no python, bad status, signals, exit 0 only on allow); `tests/test_core.py::Adapter::test_bad_json`; `::Lists` errors; `SecretScanLists` | integration, unit | every broken environment blocks with the right `G-FAIL` id |
| AC-4 | `tests/test_core.py::Paths` (differential against `lib.sh`); `::Lists::test_one_mib_list_is_bounded`; S10 timing | unit, repo | path results equal `real_path`'s; matching is bounded |
| AC-5 | `ShellAdapters::test_adapters_are_thin`; `tests/test_cli.py::Docs` (S9); S10 `make check`, `make validate`, Bash 3.2, latency | unit, repo | thin adapters, docs, green checks, no added latency |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-01 | S2 | Added `core/errors.py` (`ListUnusable`, `PathUnresolvable`), and `short()` lives in `core/model.py` instead of S4's `core/paths.py` | The port renders list and path failures as today's G-FAIL-06/05 blocks, so it needs the error types and `short()` before S3/S4 exist; S4 imports `short` from `model` | S2 green commit |
| 2026-12-01 | S3 | `ListSet` has a 20 s matching deadline: past it the list counts as unusable (`G-FAIL-06`); and the matcher reproduces bash's `*\\` quirk (a lone trailing backslash right after a star matches nothing) | A hook that outlives Claude Code's timeout lets the call through, so a bound on time is what keeps an adversarial list fail-closed; the quirk was found by the differential test (stricter or equal, never looser) | 27d7167 |
| 2026-12-01 | S5 | `secret_scan.patterns()` now returns a `ListSet` subclass (with `__len__`) and `ListError` is an alias of `core.errors.ListUnusable`; a missing or broken-link list's detail now reads "is missing, a broken link, or under a path that isn't a directory" (was "is missing or a broken link") | Keeps the scan's interface for its callers and the existing `SecretScanLists` helper; the reader's wording covers the third cause it detects. Rule ids and exit statuses unchanged (corpus green) | S5 green commit |
| 2026-12-01 | S6 | Added `core/rules/common.py` (`rel_path`, `secret_template`, `aiops_enabled`), and the read rule calls `secret_scan.check_search` with the call's `ListSet`; the green commit also fixes the red test `test_plugin_as_the_repo_is_not_the_installed_plugin`, whose plugin-as-repo fixture had no `defaults/` (a missing plugin list is `G-FAIL-06`, correctly) | Both rules need the same helpers; one `ListSet` per call keeps "each list read once per call" across the rule and the scan | S6 green commit |
| 2026-12-01 | S7 | The credential scan's `content` is the raw payload plus every decoded string of it (keys included), not only the written text; G-FAIL-02 now reads "the hook input isn't a valid JSON object (<error>)" | The raw payload is what guard-files scanned (parity); the decoded strings add a key hidden behind a JSON escape (`\\u0041KIA…`), which the raw scan missed: stricter, never looser (R-8). G-FAIL-02's wording may change (spec R-2) | S7 green commit |
| 2026-12-01 | S8 | Bash-mechanics tests narrowed to the three guards that still source `lib.sh` (`BASH_GUARDS`): the 13 `GuardFailClosed` loops of the 0020 trap structure and `lib.sh` loading, and `ParserStatus.test_failing_parser_reports_its_status`; `test_unexpected_exit_127` stubs `cat` for guard-deploy; `test_unset_home` expects the core's `G-FAIL-05` ("HOME is not set") instead of `set -u`'s exit 1; the jq part of `test_intentional_blocks_print_one_message` runs on guard-bash; `test_credential_scan_failure_blocks` shows a failing `grep` no longer matters; `test_readlink_failure_blocks` keeps its `lib.sh` part. Also `tests/test_rules.py`'s `Coverage.SOURCES` scans `lib/sdlc_engine` recursively. No corpus entry changed: all 217 give the recorded status, rule and stderr through the new scripts, so no stricter decision needed logging | The two adapters have none of those bash mechanisms; each cause is covered by `ShellAdapters` (no python, failing python incl. 127, signals, a broken module) or `tests/test_core.py` (`Adapter.test_bad_json`, `Paths.test_readlink_failure_is_a_refusal`, `Port.test_decide_fails_closed_on_a_crash`); the rule ids moved into `core/rules/`, which the registry test must see | S8 green commit |
| 2026-12-01 | S10 | First latency run failed AC-5: guard-files 57 ms vs bash 51 ms (guard-read 53 vs 145). Fixed in 247203c per the stress-test decision (stop and optimise): plain immutable classes instead of `dataclasses` (which imports `inspect`, ~10 ms), the port imports only the action's rule, the adapter uses `os.path`; `Adapter.test_imports_stay_light` pins it (added with the fix, not red first; checked to fail on the pre-fix modules) | The spec's "no higher than today's" latency (R-9) | 247203c |
| 2026-12-01 | S10 | The matcher differential under Bash 3.2 (musl) disagreed with bash 5 on four pairs, all in forms Bash 3.2 handles differently: equivalence classes (`[[=a=]]`) and a lone trailing backslash. The core follows bash >= 4 on every platform; the test drops those atoms when the running bash is older than 4. No shipped list uses these forms; on macOS's Bash 3.2 a project list using them now matches as on Linux | One matcher for every platform is the point of the core; the difference is bash 3.2's, and only for exotic project-list syntax | 247203c |
| 2026-12-01 | S10 | Corpus harness: `/usr/local/bin` on the fixture PATH, and placeholders restored only where a path starts (a plugin root `/src` was replaced inside `{root}/src/app.py` in the container) | Test harness only; found by the Bash 3.2 run | 10b89de |
| 2026-12-01 | S10 | Results: `make check` OK (701 tests, 3 skipped) on 247203c; `make validate` passed with the one existing warning (root `CLAUDE.md`); `ShellAdapters`, `test_core_parity` and `test_core` OK under a `FROM bash:3.2` image with `apk add python3 git openssh-keygen` as uid 65534 (36 tests) and under bash 5.3; latency medians of 20 calls: guard-read 146 ms (main, bash) → 38 ms, guard-files 51 ms → 36 ms; 1 MiB `.aiops/config/secret-paths` of `*a*b` lines against a 4095-byte raw Read path that resolves short (`x/../`×817): 37.03 s (main) → 1.25 s, and of `*` + 40 dots + `*z` lines: 7.42 s → 0.41 s (both allow, as on main); `git diff --name-only main...HEAD`: the planned files plus `core/errors.py`, `core/rules/common.py` and `tests/test_rules.py` (logged above) and `.aiops/0022-*` | The verification itself | 247203c |
