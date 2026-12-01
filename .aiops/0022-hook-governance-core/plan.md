---
id: 0022
title: "Hook governance core: ports and adapters, read and file guards"
status: Approved
spec: ./spec.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T10:10:02Z
approved-via: cli
approved-sha256: e465e0fb463af1b9d9d731c61650639df692654819ade549ad34a7932a94f09b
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

- [x] **S11**: Bound matching for every list size and pattern shape (review round 1 HIGH).
  - **Files:**
    - `tests/test_core.py` (modify, `Lists`): a list of 300 lines `*[[:print:]]` + 2000 `?` + `\x01* x` (legal: ≤ 2 `*`,
      no extglob, under 1 MiB) against a 4000-byte path makes `ListSet.match` finish or raise `ListUnusable` within the
      deadline, for a list of 10 entries too (the deadline is no longer read only every 1024 entries); a pattern over 256
      bytes is `ListUnusable`; POSIX classes keep their results (the S3 differential, unchanged) while no segment uses a
      Python predicate loop.
    - `tests/test_shell_hooks.py` (modify, new `PathologicalLists`): with that list as `.aiops/config/secret-paths` in a
      repo without `.aiops/` otherwise, each of the security reviewer's three calls blocks (exit 2) in under 20 s:
      guard-read on a ~4000-byte path through a symlink to a fixture `~/.ssh/id_rsa`, guard-files on a ~4000-byte path
      to `~/bin/git`, and guard-bash on `cat <4000 a> ; cat ~/.ssh/id_rsa`.
    - `lib/sdlc_engine/core/lists.py` (modify):
      - the deadline is checked before every entry and every 256 positions of any remaining scan loop;
      - `DEADLINE` drops from 20 s to 10 s per call (one `ListSet` per call, shared by every candidate);
      - a pattern over 256 bytes makes the list unusable (`G-FAIL-06`);
      - a bracket expression with a POSIX class compiles to an explicit regex class built from the characters of
        the probed string that satisfy the class (exact, cached per string), so every segment runs in `re`.
  - **Test first:** the `Lists` and `PathologicalLists` cases fail on today's code (the first two shell calls run past
    60 s: the test's own 30 s bound fails them).
  - Covers: AC-3, AC-4
- [x] **S12**: `~user` search roots reach the secret scan as `expanduser` reads them (review round 1 MAJOR).
  - **Files:**
    - `tests/test_core.py` (modify): `Adapter.test_maps_the_payload` checks that a Grep/Glob `path` of `~someone` keeps
      its raw form for the scan; a `Rules` case with `os.path.expanduser` patched to map `~someone` to a fixture home
      holding `.ssh/` blocks Grep and Glob with `G-SEC-03`, and a Read of `~someone/.ssh/id_rsa` with `G-SEC-06`.
    - `lib/sdlc_engine/core/model.py` (modify): `PathArg` gains `raw` (the value as the harness sent it).
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): sets `raw`; the bash-style `~` → `$HOME` form stays the
      checked `value`.
    - `lib/sdlc_engine/core/rules/read.py` (modify): the scan gets the raw search root and glob; for a raw value
      starting with `~`, the `expanduser` form is also checked against `secret-paths` (stricter, logged).
  - **Test first:** the new cases fail (the scan sees `$HOME` + `someone`).
  - **Not in the corpus:** what `~<user>` resolves to depends on the machine's user database, so a recorded
    expectation wouldn't be portable; the unit tests fake `expanduser` instead.
  - Covers: AC-2
- [x] **S13**: Malformed payloads and a broken environment fail closed; NotebookEdit's `notebook_path` is checked
  (review round 1 MINOR, LOW).
  - **Files:**
    - `tests/test_core.py` (modify, `Adapter` and `Rules`):
      - a `tool_input` that isn't an object, or a path field (`file_path`, `notebook_path`, `path`, `glob`, Glob
        `pattern`) that is present but not a string, gives `G-FAIL-02`;
      - a NUL byte in a path gives `G-FAIL-05`;
      - an unset, empty or relative HOME gives `G-FAIL-05` in both guards;
      - a `CLAUDE_PROJECT_DIR` that isn't an existing absolute directory gives `G-FAIL-05` in both guards;
      - an `aiops_enabled` git timeout or OSError counts as initialized, so `protected-paths` applies;
      - NotebookEdit with `notebook_path` `.env`, a protected path, a plugin path or `~/bin/x` gives `G-SEC-04`,
        `G-FILE-04`, `G-TOOL-01` or `G-TOOL-04`; with no path it is still allowed.
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): the payload checks; `notebook_path` is the target when
      `file_path` is absent.
    - `lib/sdlc_engine/core/paths.py` (modify): a NUL is refused as a newline is.
    - `lib/sdlc_engine/core/rules/common.py`, `read.py`, `files.py` (modify): the HOME and project-root checks;
      `aiops_enabled` treats a git failure as initialized.
  - **Test first:** each new case fails on today's code (allowed, or the wrong id).
  - **Logged as stricter:** NotebookEdit's `notebook_path` (main never checked it), a numeric path (main read it as
    text), HOME required in guard-files outside the outside-repo branch too, a git failure counting as initialized.
  - Covers: AC-2, AC-3
- [x] **S14**: Document the fixes, tidy the review nits, prove the change.
  - **Files:**
    - `tests/test_cli.py` (modify, `Docs.test_docs_describe_the_governance_core`): the toolchain and "Safety off"
      threat-model rows name `core/rules/files.py`; `defaults/rules.md` `G-FAIL-06` names the 256-byte pattern cap and
      the 10 s deadline, and `G-FAIL-05` the NUL, HOME and project-root causes.
    - `docs/architecture.md`, `defaults/rules.md`, `CHANGELOG.md` (modify): those rows and entries; the CHANGELOG's
      `[Unreleased]` entry names NotebookEdit's `notebook_path` and the other stricter decisions.
    - `tests/test_core.py` (modify): the `if __name__ == "__main__"` block moves to the end of the file.
  - **Commands:** `make check`; `make validate`; the shell-adapter, parity, core and `PathologicalLists` tests under
    the `FROM bash:3.2` image (uid 65534) and bash 5; latency medians against `main` (no higher); the security
    reviewer's three calls timed end to end on the branch and on `main`; `git diff --name-only main...HEAD`.
  - **Test first:** the `Docs` checks fail before the docs change; the commands are the verification.
  - Covers: AC-4, AC-5

- [x] **S15**: The deadline covers reading and compiling; ranges match like POSIX classes; the plugin list first
  (review round 2 HIGH).
  - **Files:**
    - `tests/test_core.py` (modify, `Lists`):
      - a project list of 600 legal wide-range patterns (`[q-\uffff&-\uffff2-\uffff…]Q`, 50 ranges, no star, under 256
        bytes, the ranges' order varied so `re`'s cache can't help) makes `ListSet.match` decide or raise
        `ListUnusable` within the deadline;
      - with a fake clock, the deadline is read while a list is still being compiled (not only once it is built);
      - reading a list compiles no pattern: `Glob` objects are built on first use inside `match`;
      - a match in the plugin's list never reads the project list (a project list that is a FIFO or over 1 MiB is
        not even opened when the shipped list matches);
      - a bracket range matches through `re` built from the probed string's characters (its compile cost doesn't grow
        with the range's width), with the S3 differential against bash unchanged.
    - `tests/test_shell_hooks.py` (modify, `PathologicalLists`): the wide-range list as `.aiops/config/secret-paths`;
      the three calls (guard-read, guard-files, guard-bash) block (exit 2) in under 20 s, and a Read or Write of `.env`
      in under 2 s (the plugin list matches first, as on main).
    - `lib/sdlc_engine/core/lists.py` (modify):
      - `read_list` keeps the 0020 checks (regular file, 1 MiB, extglob, two stars, 256 bytes) but stores the pattern
        text; `ListSet` compiles each `Glob` on first use, inside the per-entry deadline loop;
      - the clock starts when the `ListSet` is made, before any list is read;
      - `ListSet.match` matches the plugin list's entries before it reads the project list;
      - a bracket expression with a range compiles, like a POSIX class, to the explicit characters of the probed
        string it matches (cached per string).
  - **Test first:** the new `Lists` and `PathologicalLists` cases fail on today's code (the wide-range calls run past
    the test's 30 s bound; the project list is read before the plugin list matches).
  - Covers: AC-2, AC-4
- [x] **S16**: Review round 2 MINOR items, docs, and the verification.
  - **Files:**
    - `tests/test_core.py` (modify): `test_no_segment_uses_a_python_loop` asserts the positive: after a match, every
      non-literal segment's matcher for that string is an `re.Pattern` (a predicate loop under any name fails it); a
      `Rules` case shows the scan expands `~` with `call.home`, not the process HOME (HOME in the environment pointed
      elsewhere).
    - `lib/sdlc_engine/secret_scan.py` (modify): `check_search` takes the home to expand `~` with; the read rule
      passes `call.home` (guard-bash keeps the process HOME, as it always had).
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): the per-field `raw` loop variable is renamed.
    - `tests/test_cli.py` (modify, `Docs`): the CHANGELOG and the architecture "Bounded" note say the deadline is read
      before every entry and covers reading and compiling, and name the guard-bash tokenizer residual (0020) instead of
      "whatever the list's size or pattern shape".
    - `CHANGELOG.md`, `docs/architecture.md`, `defaults/rules.md` (`G-FAIL-06`) (modify): that wording.
  - **Commands:** `make check`; `make validate`; the shell-adapter, parity, core and `PathologicalLists` tests under the
    `FROM bash:3.2` image (uid 65534) and bash 5; latency medians against `main` (no higher); the round 2 security
    reviewer's wide-range calls and the round 1 POSIX calls timed end to end on the branch and on `main`;
    `git diff --name-only main...HEAD`. Then review round 3.
  - **Test first:** the new `Rules` and `Docs` cases and the positive `re` assertion fail before the change; the
    commands are the verification.
  - Covers: AC-1, AC-4, AC-5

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
| A pathological list still outlives the hook timeout through a path S11 misses | low | high: fail-open | the deadline is checked per entry and inside every scan loop; `PathologicalLists` times all three guards end to end; S14 repeats the security reviewer's calls |
| Explicit POSIX classes built per probed string change a result | low | medium | the S3 differential against bash runs unchanged (POSIX classes included) |
| A stricter S13 check blocks a real Claude Code payload | low | medium | Claude Code always sends an object `tool_input`, string paths, an absolute existing `CLAUDE_PROJECT_DIR` and HOME; the parity corpus (real payload shapes) must stay green |
| Another `re` compile path whose cost grows with the pattern (repetition, case folding) outlives the deadline | low | high: fail-open | every pattern is compiled lazily inside the per-entry deadline loop; ranges and POSIX classes compile to the probed string's characters; S15's wide-range tests and S16's timed runs of both reviewers' lists |
| The flaky `TestLockForms.test_dotted_tokens_cost_like_plain_ones` (guard-tests, unchanged here) turns `make check` red | medium | low | out of scope by zoujagger's decision (2026-12-01): intent 0023; a red run is rerun and logged |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_core.py::Port::test_core_reads_no_harness_shape`; `::Rules::test_read_rules`, `::test_read_list_failures`, `::test_file_rules`, `::test_file_list_failures`, `::test_unset_home_fails_closed` | unit | the core is harness-neutral and reaches every read/file rule id |
| AC-2 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `::test_corpus_covers_every_rule`; the existing guard-read/guard-files verdict tests; S12's `~user` cases; S13's payload cases | integration, unit | same exit status and rule id as today's scripts, and no looser decision outside the corpus |
| AC-3 | `tests/test_shell_hooks.py::ShellAdapters` (no python, bad status, signals, exit 0 only on allow); `tests/test_core.py::Adapter::test_bad_json`; `::Lists` errors; `SecretScanLists`; S13's HOME, project-root, NUL and non-object cases | integration, unit | every broken environment blocks with the right `G-FAIL` id |
| AC-4 | `tests/test_core.py::Paths` (differential against `lib.sh`); `::Lists::test_one_mib_list_is_bounded` and S11's pathological-list cases; `tests/test_shell_hooks.py::PathologicalLists` (POSIX-class and wide-range lists); S15's lazy-compile and plugin-first cases; S10, S14 and S16 timing | unit, integration, repo | path results equal `real_path`'s; reading, compiling and matching a list are bounded by the deadline, in all three guards |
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
| 2026-12-01 | S11 | No "every 256 positions" check was needed: once POSIX classes compile to regex classes, no Python scan loop is left (every segment is `str.find`/`startswith` or `re`), so the per-entry deadline bounds each step; the six `PathologicalLists` calls take 1.76 s in total (the security reviewer measured 141-169 s per call) | The plan's in-loop check had nothing left to guard | S11 green commit |
| 2026-12-01 | S12 | The `~name` form is resolved with `pwd.getpwnam` (what `os.path.expanduser` does for `~name`), and the test patches `pwd.getpwnam`, not `os.path.expanduser`; the rule's per-path check moved into `_check()` | `expanduser` reads `HOME` from the environment for a bare `~`, which the core must not do; one patch then fakes both the rule's lookup and the scan's own `expanduser`. Verified live: Grep and Glob on `~zoujagger` block with `G-SEC-03`, as on main | S12 green commit |
| 2026-12-01 | S13 | The HOME and project-root checks are one `environment_problem()` in `core/rules/common.py`, called first by both rules (not separately in `read.py` and `files.py`); the payload checks raise a `PayloadError` in the adapter, rendered as `G-FAIL-02`; its message names the coding agent generically (the harness-neutrality test refused `CLAUDE_PROJECT_DIR` in a core string). Stricter than main, as planned: NotebookEdit's `notebook_path` checked by the file rules; a numeric path field refused (main read it as text); HOME required by guard-files for paths inside the repo too; a git failure counting as initialized | One check for both rules; the core stays harness-neutral | S13 green commit |
| 2026-12-01 | S14 | Results: `make check` OK (714 tests, 3 skipped) on be9668d; `make validate` rc 0 with the one existing warning (root `CLAUDE.md`); `ShellAdapters`, `PathologicalLists`, `test_core_parity` and `test_core` OK under the `FROM bash:3.2` image (uid 65534, 49 tests) and bash 5.3; latency medians of 20 calls: guard-read 148 ms (main) → 38 ms, guard-files 52 ms → 37 ms; the security reviewer's three calls with 300 `*[[:print:]]`+2000 `?` patterns: main 4.96 / 4.71 / 0.18 s (G-SEC-06, G-TOOL-04, G-SEC-03), branch 0.04 / 0.04 / 0.06 s (G-FAIL-06, G-FAIL-06, G-FAIL-03: the list is refused); with 230 `?`: main 1.05 / 1.01 / 0.17 s, branch 0.37 / 0.36 / 0.81 s, same rules as main; `git diff --name-only main...HEAD`: the planned files plus the logged extras and `.aiops/0022-*` | The verification itself | be9668d |
| 2026-12-01 | S15 | `read_list` returns `(glob, reason)` pairs and `ListSet.entries()` returns them without compiling; two test drafts were corrected before the red commit e98f262: `test_reading_a_list_compiles_nothing` expects exactly `['.env']` compiled, and `test_range_cost_does_not_grow_with_width` times compiling as well as matching (the first draft compiled before its timer and passed vacuously on the old code) | The plan's design; the corrected drafts make the red evidence real | c77fb19 |
| 2026-12-01 | S16 | The positive `re` assertion in `test_no_segment_uses_a_python_loop` was not red first: the code already matched every non-literal segment through `re` (it repairs a vacuous test, as the review asked); the other S16 tests were red at 7deec70 | A test repair has no behaviour to fail on | 6b01a71 |
| 2026-12-01 | S16 | Results: `make check` OK (720 tests, 3 skipped) on 6b01a71; `make validate` rc 0 (the existing root `CLAUDE.md` warning); `ShellAdapters`, `PathologicalLists`, `test_core_parity` and `test_core` OK under the `FROM bash:3.2` image (uid 65534, 55 tests) and bash 5.3; latency medians of 20 calls: guard-read 146 ms (main) → 38 ms, guard-files 51 → 36 ms; the reviewers' lists timed end to end, main → branch: round 1's 2000-`?` POSIX list 4.96 / 4.68 / 0.18 s → 0.04 / 0.04 / 0.06 s (G-FAIL-06/06/03, the list refused), its 230-`?` list 1.03 / 0.99 / 0.18 s → 0.36 / 0.36 / 0.81 s (same rules), round 2's 600-line wide-range list 0.33 / 0.32 / **109.66** s → 0.06 / 0.05 / 0.16 s (same rules; main's guard-bash scan outlived the hook timeout, pre-existing, now bounded); a Read of `.env` 0.04 s with each list on both | The verification itself | 6b01a71 |
