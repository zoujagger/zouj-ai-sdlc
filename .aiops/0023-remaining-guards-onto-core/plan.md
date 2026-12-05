---
id: 0023
title: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups
status: Approved
spec: ./spec.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T23:29:43Z
approved-via: cli
approved-sha256: ff44a728813cffe14303d852dcb58c4f5bf58e8c86a6b9e801bb069b22e22170
---

# Plan: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Baseline first, the two security fixes next (small, independent, highest value), then the core bottom-up, then the
switch, then the inner loop and the deletion of `lib.sh`:
1. **S1 records the baseline** for guard-bash, guard-deploy and guard-tests while `hooks/` and `lib/` still equal
   `main` (`git diff main -- hooks lib` empty), appended to 0022's 217 entries without touching them (R-1).
2. **S2 (R-9) and S3 (R-8)** fix 0022's two MEDIUM follow-ups in code that already exists (`core/rules/read.py`,
   `secret_scan.py`). S3 reaches guard-bash through today's `lib.sh` `secret_scan` → `secret_scan.main()`, so the
   DoS fix is in place before anything moves and can be reverted alone.
3. **S4-S7 build the core** without touching a guard script: the deploy rule and its linear scanner (riskiest new
   code, so first), the tests rule, the bash rule, then the adapter and the `(hook, action)` port. Each rule is driven
   in-process with hand-built `ToolCall`s; the deploy and bash patterns are proven against real bash `[[ =~ ]]`.
4. **S8 switches the three guard scripts** to thin adapters; the corpus and every existing verdict test must stay
   green, and latency is measured at once (R-12) so a miss is found before more work builds on it.
5. **S9 replaces the flaky timing tests** with a work count on the new in-process rule (R-10).
6. **S10-S11 move the inner loop**: characterisation tests of today's `post-edit-format.sh`/`stop-verify.sh` are
   committed green first (they have almost no tests today), then `inner_loop.py` and the two thin adapters.
7. **S12-S13 retire `lib.sh`**: its differential tests become recorded values while it still exists, then it is
   deleted with `secret_scan.main()` and every comment in `lib/` that names it.
8. **S14 documents; S15 verifies** (make check repeatedly, make validate, Bash 3.2, latency against `main`, corpus).

Existing code reused:
- the rules: `hooks/guard-bash.sh:36-161`, `hooks/guard-deploy.sh:36-80`, `hooks/guard-tests.sh:36-77`;
- `hooks/lib.sh:6-19` (`json_get`: string as is, else JSON, missing ""), `:24-29` (`hook_profile`), `:137-139`
  (`aiops_enabled`), `:163-170` (`test_lock`, `is_test_path`), `:188-196` (`allowance`), `:297-307` (`path_bound`);
- `core/rules/common.py:9-35` (`rel_path`, `aiops_enabled`), `core/paths.py:28-104`, `core/lists.py:315-353`
  (`ListSet`), `core/model.py:39-85`, `core/port.py:21-71`;
- `secret_scan.py:82-112` (`ancestor_hit`, `_expand`), `:131-203` (`check_shell`, `check_search`), `:206-230` (`main`,
  removed in S13); `rules.py:190` (`allowed`);
- `adapters/claude_code.py:16-141` and `hooks/guard-read.sh:1-17` (the shape every new adapter copies);
  `hooks/engine.sh:13,16` (a regex in a variable; the shell `.aiops/` test);
- `tests/guard_corpus.py:36-233`, `tests/test_core_parity.py`, `tests/test_shell_hooks.py:1132-1203`
  (`PluginCopyCase`), `:1550-1657` (`ShellAdapters`), `:2240-2323` (`TestLockForms`).

**Fixture lesson (CLAUDE.md Lessons):** the repo's own guards match command *text*. Every payload that mentions a
production deploy, a merge or the lock path (`make deploy ENV=prod`, `gh pr merge`, `.aiops/state/test-lock`) lives in
`tests/guard_corpus.py` or a test file written with the Write/Edit tool, never in a heredoc or `echo … | hooks/…` on
the command line; recording and replay run as `python3 tests/guard_corpus.py --record guard-deploy` and
`python3 -m unittest …`, whose command text names no such string.

**Planning probes** (scratchpad, not committed): a prototype of the S4 scanner agreed with bash `[[ =~ ]]` (`LC_ALL=C`)
on 200,000 generated commands (two seeds, five patterns) and took ≤ 0.06 s on each 64 KB worst case (`az up ` and
`kubectl prod;` repeated, …). The guard-bash regexes compile in Python `re` with warnings as errors and none took
> 0.2 s on 64 KB adversarial inputs. Latency medians here (30 runs): guard-bash 53.5 ms, guard-deploy 26.7 ms,
guard-tests (lock off) 13.5 ms, guard-read (0022 adapter) 38.6 ms, `engine.sh pre-bash` 95.8 ms; a bare
`python3 -I` that parses the payload and tests the lock file takes 23.4 ms (`-I -S`: 21.1 ms). So guard-tests with the
lock off can't match `main` alone once python parses first (R-11); see Risks and the stress-test decisions below.

**Stress-test decisions** (zoujagger, 2026-12-01):
1. **guard-tests latency (R-12):** judged against the slowest parallel Edit/Write hook (`engine.sh pre-edit`, ~96 ms
   here), as the spec allows for guard-deploy; guard-tests alone is still measured and both figures are logged. No
   shell lock pre-check: R-11's `G-FAIL-02` tightening stays.
2. **Rollback of the 1,024-entry glob bound:** ship it. S3 stays its own commit (code and its tests only), so
   `git revert <S3 sha>` rolls back the bound alone without touching the move; no configurable limit (it would be an
   agent-reachable way to weaken the bound). Watch `sdlc feedback` for `G-FAIL-03` false positives.
3. **Differentials under Bash 3.2:** S15 also runs S4's deploy and S6's bash regex differentials inside the
   `bash:3.2` image; any case where bash matches and Python doesn't is a defect, fixed by widening the Python side to
   the stricter form and logged. Collation-dependent ranges in other locales are covered by "stricter or equal"
   reasoning only.
4. **NotebookEdit under the test lock:** closed here. guard-tests also checks `notebook_path` (fail-open on `main`),
   as 0022 did for guard-files; stricter, logged under R-11, with a unit and a corpus case (S5, S7).

## Steps
- [x] **S1**: Record guard-bash, guard-deploy and guard-tests on `main` into the parity corpus (R-1).
  - **Files:**
    - `tests/guard_corpus.py` (modify):
      - `Fixture` gains a `files` map (`.aiops/state/test-lock`, `.aiops/config/test-paths`,
        `.aiops/config/allowed-commands`, `tests/test_x.py`, a `src/t` → `../tests` link) and `{lock}` for the lock
        path in payloads;
      - `cases()` keeps its 0022 list unchanged; a new `cases_0023()` adds, with ids `bash-NNN-<setup>`,
        `deploy-NNN-<setup>`, `tests-NNN-<setup>` (so 0022's `NNN-<setup>` ids never shift):
        - every payload of the existing guard-bash, guard-deploy and guard-tests tests in
          `tests/test_shell_hooks.py` (`ShellHooks`, `Ids`, `Allowance`, `EnvSpellings`/`EnvRound1-4`,
          `TestLockForms`, `MessagesAndScan`, `SecretScanLists`, `RealPath`'s guard-bash/guard-tests calls) and
          `tests/test_playbook.py`'s guard calls;
        - every rule id of R-1: guard-bash `G-BASH-02..07`, `G-MERGE-03/04`, `G-SEC-03`, `G-ENV-01/03/04/05`,
          `G-TEST-01/02`; guard-deploy `G-DEPLOY-01` once per pattern (make, workflow, tools, tools2, vercel) and
          `G-DEPLOY-02`; guard-tests `G-TEST-01/02`;
        - each reachable `G-FAIL`: `G-FAIL-02` (raw "not json"), `G-FAIL-03` (`secret-paths` a directory),
          `G-FAIL-05` (a word over 4096 bytes under the lock; a 4090-byte `..` word whose root-joined form passes
          4096 bytes; a command over 65,536 bytes; an unresolvable guard-tests path: newline, loop, 5000 bytes),
          `G-FAIL-06` (`test-paths` a directory, under the lock);
        - the init and plain setups; an `allowed-commands` entry for `G-ENV-03` and one for `G-BASH-07` (each lifts
          only that rule; a second rule in the same command still blocks), and one for `G-BASH-02` (never lifted);
        - the lock on and off, with `..`, `//`, `.`, the `src/t` link, the lock file itself (Edit and `echo x >`),
          and a project `test-paths` entry;
        - quoted (`'tests'/x`, `ENV="prod"`), backslashed and whitespace-folded (tabs, newlines, trailing newlines)
          commands; a NUL-free non-ASCII command; MCP payloads (`mcp__x__deploy` with `PROD` upper case, with
          `production`, with neither, a non-object `tool_input`); a tool that is neither Bash nor MCP;
        - the order of two matching rules (`git push --force origin main` → `G-BASH-03` before `G-MERGE-03`;
          `echo $AWS_SECRET_KEY; env` → `G-ENV-04` before `G-ENV-03`; a secret read plus a credential printer →
          `G-SEC-03` first);
      - `--record [HOOK…]` re-records only the named hooks' entries and keeps every other entry byte for byte.
    - `tests/fixtures/guard-corpus.json` (modify): the 217 entries unchanged, the new ones appended, recorded with
      `python3 tests/guard_corpus.py --record guard-bash guard-deploy guard-tests` while
      `git diff main -- hooks lib` is empty.
    - `tests/test_core_parity.py` (modify): `RULES` gains the three hooks' ids; `WORDING_MAY_CHANGE` stays
      `{"G-FAIL-02"}` for all five (R-11); a new `test_0022_entries_unchanged` compares the first 217 entries with
      `git show main:tests/fixtures/guard-corpus.json` (skipped outside a git checkout).
    - `tests/test_core.py` (modify): `Adapter.test_corpus_through_the_adapter` runs only the hooks the adapter knows
      (`claude_code.HOOKS`), so it stays green until S7 adds the three.
  - **Test first:** `test_corpus_matches` and `test_corpus_covers_every_rule` are green against today's scripts (the
    baseline), and red when one new entry's expected rule is altered by hand (shown once, not committed).
  - Covers: AC-1
- [x] **S2**: A template-named link to a secret directory is no exemption (R-9).
  - **Files:**
    - `tests/test_core.py` (modify, `Rules`): `test_template_named_link_is_checked_per_form`: in a fixture home with
      `.ssh/id_ed25519`, a link `keys.pub` → `~/.ssh` and a link `.env.example` → a directory matched by
      `secret-paths` give `G-SEC-06` for Grep (`path`) and Glob (`path`), as the links `keys` and `envdir` do; a real
      `id.pub` file, a real `.env.example` file and `Read` of `keys.pub/id_ed25519` keep their decisions.
    - `tests/guard_corpus.py`, `tests/fixtures/guard-corpus.json` (modify): the two links in `Fixture` and four
      guard-read entries (Grep and Glob on each), recorded on `main` as allowed and updated in the same commit to
      `G-SEC-06` (stricter, logged in the Deviation log and the CHANGELOG).
    - `lib/sdlc_engine/core/rules/read.py` (modify, `_check`): the `<form>/x` probe is added per form, unless that
      form's own `rel_path` is a template.
  - **Test first:** the new `Rules` case fails (both links allowed today, as the 0022 review reproduced).
  - Covers: AC-4
- [x] **S3**: Bound the secret scan's glob walk and listings (R-8).
  - **Files:**
    - `tests/test_core.py` (modify, new `ScanBounds`):
      - `test_walker_equals_glob`: on a fixture tree (hidden names, `[...]`, `?`, `**`, literal and magic segments,
        broken links, a trailing `/`, an unreadable directory) the new walker returns what `glob.glob` returns;
      - `test_entry_cap`: a glob that traverses 1,025 entries raises `ScanBounded(word, "1,024 directory entries")`,
        1,024 doesn't; a deep glob that matches nothing (`<tmp>/*/*/*/nomatch*` over 1,100 directories) raises after
        at most 1,025 entries (a counting `os.scandir` proves it);
      - `test_deadline_per_entry`: with a fake clock past the shared start + 5 s, the walker and `ancestor_hit` raise
        `ScanBounded(word, "5 s")` on the next entry, not after the listing;
      - `test_scan_deadline_shares_the_lists_clock`: the scan's deadline is `ListSet.started + 5`;
      - `test_grep_and_glob_bounded`: the read rule renders `ScanBounded` as `G-FAIL-03` by `zouj-ai-sdlc` naming the
        word (cut to 200 bytes) and the limit, with a procedure that says to narrow the glob.
    - `tests/test_shell_hooks.py` (modify, new `GlobBound(PluginCopyCase)`): `grep -l zz /*/*/*/*/*/*; cat
      ~/.ssh/id_ed25519` and `cat /*/*/*/*/*/nomatch*` through `guard-bash.sh` block with `G-FAIL-03`, name the
      glob, and return in under 10 s (bounded run, 60 s hang guard); `cat src/*.py` in a 50-file `src` is allowed.
    - `lib/sdlc_engine/core/errors.py` (modify): `ScanBounded(GuardError)` with `word` and `limit`.
    - `lib/sdlc_engine/core/lists.py` (modify): `ListSet.started` (the clock the 10 s deadline already uses).
    - `lib/sdlc_engine/secret_scan.py` (modify): `_walk(pattern, budget, deadline)` replaces `glob.glob` in `_expand`
      (`os.scandir` per magic segment, `fnmatchcase` per name, `glob`'s hidden-name rule, a literal segment joined
      without listing, each traversed entry counted, the deadline read per entry); `ancestor_hit` reads the deadline
      per entry; `check_shell(cmd, cwd, root, pats=None, home=None, deadline=None)` and `check_search(…, deadline=None)`
      (default: `pats.started + 5`); `main()` (still lib.sh's entry) maps `ScanBounded` to exit 3 with a stderr line
      naming the word and the limit, which `lib.sh` prints above its `G-FAIL-03`.
    - `lib/sdlc_engine/core/rules/read.py` (modify, `_scan`): passes the deadline; `ScanBounded` → `G-FAIL-03`.
  - **Test first:** `ScanBounds` fails on the missing walker and error; `GlobBound`'s first call outlives 10 s today
    (the review measured 4.4 s at depth 5 and > 115 s at depth 6).
  - **Logged as stricter:** a glob word whose walk passes 1,024 entries now blocks even if few match.
  - Covers: AC-3
- [x] **S4**: The deploy rule with a linear scanner, behind a `(hook, action)` port (R-4, R-5).
  - **Files:**
    - `tests/test_core.py` (modify, new `Deploy`):
      - `test_constants_are_the_scripts_patterns`: the five regex strings and `P` in `core/rules/deploy.py` equal
        `guard-deploy.sh:50,64-68` byte for byte (S13 freezes the strings into the test when the script goes);
      - `test_scanner_equals_bash`: for each constant, the scanner and `bash -c '[[ $l =~ $R ]]'` agree on every
        corpus command and on 20,000 seeded generated commands per pattern (tokens: each pattern's literals, `prod`,
        `production`, `prodx`, `prd`, `live`, `PROD`, `;`, `&`, `|`, space, `-`, `x`, `é`), under `LC_ALL=C` and
        `C.UTF-8`; a disagreement where bash matches and the scanner doesn't fails, the reverse is listed for the log;
      - `test_p_bridges_a_delimiter`: `kubectl prod;apply` and `kubectl prod live;apply` match (P's `[^a-z]` may be the
        delimiter, and the later P occurrence is the one that bridges);
      - `test_worst_case_is_linear`: five 65,536-byte adversarial commands (`az up ` repeated, `kubectl prod;`
        repeated, `kubectl prodx …`, `fly ;up prod` repeated, `make ` + `deploy ` repeated) each decide in < 1 s;
      - `test_bound_and_messages`: 65,537 normalised bytes → `G-FAIL-05` with today's text; `G-DEPLOY-01` quotes the
        normalised command (trailing space kept) cut to 200 bytes; MCP `G-DEPLOY-02` names the tool; ASCII-only
        lowercasing (`K` U+212A stays); `other` → allow;
      - `Port.test_rules_are_keyed_by_hook_and_action`: `(guard-deploy, shell)` and `(guard-bash, shell)` reach
        different rules; an unknown pair → `G-FAIL-05`.
    - `lib/sdlc_engine/core/rules/deploy.py` (create): the constants; `normalise(cmd)` (trailing newlines removed, ASCII
      whitespace runs to one space, `"`, `'`, `\` and NUL removed, the pipeline's trailing space added); the scanner:
      each pattern is a sequence of literal alternations joined by `[^;&|]*` gaps; within one `;&|`-free run the
      earliest end of each part (`str.find`) decides, and a part ending in `P` also keeps the occurrence that ends
      exactly at the run's delimiter (its `[^a-z]` consumes it and the next part continues in the next run); imports
      only the model.
    - `lib/sdlc_engine/core/model.py` (modify): `ToolCall.tool` (default `""`); actions `shell`, `mcp`, `other`.
    - `lib/sdlc_engine/core/port.py` (modify): `RULES` keyed by `(hook, action)` with 0022's entries
      (`(guard-read, read|search)`, `(guard-files, write)`) and `(guard-deploy, shell|mcp|other)`; `decide(call,
      rules=None)` keeps its test injection (keyed the same way).
  - **Test first:** `Deploy` and the port test fail on the missing module and the action-keyed table.
  - Covers: AC-1
- [x] **S5**: The test-lock rule (R-3).
  - **Files:**
    - `tests/test_core.py` (modify, new `TestsRule`): with the lock off, `decide` allows before any path work
      (`paths` and `ListSet` patched to raise); with it on: a 4097-byte path → `G-FAIL-05` before any other work; the
      lock file named as written, through `..`, `//` and the `src/t`-style link → `G-TEST-01`; a test path in each
      of the three forms → `G-TEST-02` with today's three-line message; production code → allow; an empty path →
      checked as today (rel `""`); a loop, newline or `/proc` link → `G-FAIL-05` with today's note line; a
      `test-paths` directory → `G-FAIL-06`; a project `test-paths` entry matches; a NotebookEdit call whose
      `notebook_path` is a test path → `G-TEST-02` (stress-test decision 4).
    - `lib/sdlc_engine/core/rules/common.py` (modify): `test_lock(root)` and `test_path_hit(lists, rel)` (plugin list
      required, project optional), shared with S6.
    - `lib/sdlc_engine/core/rules/tests.py` (create): `guard-tests.sh:36-77` over `paths.real_path`/`lexical_path`.
    - `lib/sdlc_engine/core/port.py` (modify): `(guard-tests, write)`.
  - **Test first:** `TestsRule` fails on the missing module.
  - **Logged as stricter:** `test-paths` now follows 0022's list rules (256-byte pattern cap, 10 s deadline).
  - Covers: AC-1
- [x] **S6**: The bash rule (R-2).
  - **Files:**
    - `tests/test_core.py` (modify, new `BashRule`):
      - each rule id of R-1 reached with a hand-built `ToolCall`, in an initialized and a plain root; the
        first-match order of `guard-bash.sh:86-102`; the SDLC rules (`G-MERGE-03/04`, allowance, lock) only when
        initialized;
      - `test_regexes_equal_bash`: each of the 21 pattern constants against bash `[[ =~ ]]` on the corpus commands and
        5,000 generated strings each (`LC_ALL=C`, `C.UTF-8`), same rule as S4 for disagreements;
      - the allowance: imported only on a heuristic block path (an allowed command loads neither `sdlc_engine.rules`
        nor `.machine`); an exception inside it means no allowance (blocked, as `lib.sh` did);
      - the scan in-process with the call's `ListSet`, `home` and deadline: an unusable `secret-paths` → `G-FAIL-03`
        with today's text ("failed to run (exit 3)" and the note line); `ScanBounded` → S3's `G-FAIL-03`;
      - under the lock: the 4096-byte word bound (`G-FAIL-05`, naming the word), a 4090-byte `..` word whose
        root-joined form passes 4096 bytes (`G-FAIL-05`, path error), `test-paths` read once per call.
    - `lib/sdlc_engine/core/rules/bash.py` (create): `guard-bash.sh:57-158` in order; `c` and `u` built as R-5's
      normalisation contract; the lock words split on whitespace after `<>|&;()` become spaces; `..`/`/./`/`//`
      words re-checked through `paths.lexical_path` from the root; messages and procedures copied verbatim.
    - `lib/sdlc_engine/core/port.py` (modify): `(guard-bash, shell)`.
  - **Test first:** `BashRule` fails on the missing module.
  - **Logged as stricter:** a `git` failure while checking for `.aiops/` counts as initialized (0022 S13's
    `aiops_enabled`), so `G-MERGE-03/04` and the lock rules apply.
  - Covers: AC-1, AC-3
- [x] **S7**: The Claude Code adapter for the three guards (R-5).
  - **Files:**
    - `tests/test_core.py` (modify, `Adapter`): `test_corpus_through_the_adapter` runs every entry (all five hooks)
      as `python3 -I`; `test_bad_json` covers `bash`, `deploy`, `tests`; `test_maps_the_payload` checks Bash →
      `shell` (`content` the command as `json_get` printed it, a non-string as JSON; `cwd` the payload's `cwd`, else
      the project root), `mcp__*` → `mcp` (`content` compact JSON, non-ASCII kept, `tool` set), anything else →
      `other`, guard-tests' `file_path` and NotebookEdit's `notebook_path` (as 0022's guard-files adapter maps it);
      `test_imports_stay_light`: a Bash allow loads neither `sdlc_engine.rules`, `.machine`, `.cli` nor `.guards`; a
      guard-deploy call loads no `secret_scan`, `shell` or `core.lists`; guard-tests with the lock off loads no
      `core.paths` or `core.lists`.
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): `HOOKS` gains `bash`, `deploy`, `tests`; `to_call` per hook.
  - **Test first:** the widened corpus run and the new mapping cases fail (`bash` is an unknown guard today).
  - **Logged as stricter:** guard-tests now parses the payload first, so unparseable input with the lock off is
    `G-FAIL-02` where `main` allowed it unread (R-11, decided); and under the lock it reads NotebookEdit's
    `notebook_path`, which `main` never read (stress-test decision 4), with a corpus entry recorded on `main` as
    allowed and updated to `G-TEST-02` in this commit.
  - Covers: AC-1
- [x] **S8**: Replace `guard-bash.sh`, `guard-deploy.sh` and `guard-tests.sh` with thin adapters (R-6).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify):
      - `ShellAdapters.ADAPTERS` gains the three scripts (thin: ≤ 25 lines, no `lib.sh`, no jq; no python3 →
        `G-FAIL-04`; status 1, 3, 127 → `G-FAIL-04`; TERM, INT, HUP → `G-FAIL-05`; exit 0 only on the adapter's 0;
        a broken adapter module → `G-FAIL-04`);
      - the bash-mechanics tests that loop `BASH_GUARDS` (`GuardFailClosed`'s 0020 trap-structure cases,
        `ParserStatus`, the jq part of `test_intentional_blocks_print_one_message`, `test_unexpected_exit_*`) are
        removed or narrowed, each with a comment naming the `ShellAdapters`/`tests/test_core.py` case that now covers
        its cause (as 0022 S8 did); `BASH_GUARDS` is removed.
    - `tests/test_core_parity.py` (modify): nothing beyond S1 (the corpus replays through the new scripts).
    - `hooks/guard-bash.sh`, `hooks/guard-deploy.sh`, `hooks/guard-tests.sh` (rewrite): `guard-read.sh`'s 17 lines
      with `g=` and the adapter argument changed.
  - **Test first:** the widened `ShellAdapters` cases fail against today's scripts (too long, source `lib.sh`, no
    `G-FAIL-04`). The corpus (all entries), `Ids`, `Allowance`, `Env*`, `TestLockForms`' verdict tests,
    `MessagesAndScan`, `SecretScanLists`, `RealPath`'s guard calls and `test_playbook` stay green unchanged.
  - **Commands:** the R-12 latency medians (20 payloads each, branch against a `main` worktree in the scratchpad);
    a miss stops the step: profile the import path first (0022 S10's fix); guard-deploy and guard-tests are then
    judged against the slowest parallel hook of their matcher (stress-test decision 1), both figures logged.
  - A corpus entry where `main` allows and the core blocks ships as stricter: its expectation is updated in the same
    commit and logged; a looser one is a defect.
  - Covers: AC-1, AC-2
- [x] **S9**: Replace the `TestLockForms` wall-clock tests with a work count (R-10).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify, `TestLockForms`):
      - `test_dotted_tokens_cost_like_plain_ones`: runs `core.rules.bash.decide` in-process on `cat <3000 tokens> >
        out.txt` under the lock, for `../x<i>` and for `xx<i>`, with `subprocess.run`/`Popen` patched to fail and
        `ListSet.match`, `paths.lexical_path` and `paths.real_path` counted; asserts per token at most 2 list matches
        (plugin and project list), at most 1 `lexical_path`, 0 `real_path`, 0 subprocesses, and dotted ≤ plain + 1
        `lexical_path` per token; no clock;
      - `test_work_count_catches_a_per_token_cost`: the same helper on the rule with `paths.lexical_path` wrapped to
        also call `paths.real_path`, and once to start a subprocess, per token: the helper's assertion fails both
        times (a committed mutant check, so the test can't go vacuous);
      - `test_guard_bash_many_dotted_tokens_are_quick` becomes the same work count on 1,000 `a/../b<i>` tokens, plus
        one end-to-end run through `guard-bash.sh` that asserts exit 0 (its 60 s bound is a hang guard, the hook
        timeout, not a performance claim).
  - **Test first:** `test_work_count_catches_a_per_token_cost` is written first and shown red against a helper stub
    that counts nothing; reintroducing a `subprocess.run(["true"])` per `..` token in `bash.py` turns
    `test_dotted_tokens_cost_like_plain_ones` red (shown once, not committed; logged).
  - **Commands:** `make check` five times in a row, two of them under `stress-ng --cpu $(nproc)` or a parallel
    `make check`; results logged.
  - Covers: AC-5
- [x] **S10**: Characterise the inner-loop hooks, then move their logic to `inner_loop.py` (R-7).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify, new `InnerLoop(PluginCopyCase)`), committed green against today's scripts
      before any code: a fixture Makefile whose `format`, `lint`, `check` targets succeed, fail with 40 lines, or
      print `not configured`:
      - dormant without `.aiops/` (and with `.aiops/` only tracked, active);
      - post-edit-format: unconfigured targets skipped; format failure → non-blocking line (standard, spike), exit 2
        with the last 30 lines (strict); lint failure → exit 2 with the last 30 lines (standard, strict), exit 0 with
        the spike line; an unknown `SDLC_HOOK_PROFILE` counts as standard; no `make` → exit 0;
      - stop-verify: `stop_hook_active` true (boolean and the string `"true"`) → exit 0; `SKIP_STOP_VERIFY=1` → 0; no
        `make` → today's message, 0; spike without the lock → today's message, 0; spike with the lock → runs; nothing
        changed outside `.aiops/state` and no lock → 0 without running `make`; red `make check` → `G-STOP-01` with the
        lock line when locked, `---` and the last 60 lines; green → the lock released with today's message; empty and
        non-JSON stdin are read as no payload (today `json_get` errors are ignored).
    - `tests/test_core.py` (modify, new `InnerLoopUnit`): `inner_loop.post_edit_format(root, profile)` and
      `stop_verify(root, profile, lock)` return `(status, message)` for the same cases, `make` and `git` started with
      an argument list (a patched `subprocess.run` sees no `shell=True`).
    - `lib/sdlc_engine/inner_loop.py` (create).
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): `main` gains `post-edit-format` and `stop-verify`: reads
      `CLAUDE_PROJECT_DIR` (else the cwd), `SDLC_HOOK_PROFILE`, `SKIP_STOP_VERIFY` and `stop_hook_active`; a payload
      that isn't JSON is no payload here (never `G-FAIL-02`, as today).
  - **Test first:** `InnerLoopUnit` fails on the missing module (the `InnerLoop` characterisation is the baseline).
  - Covers: AC-2
- [x] **S11**: Make `post-edit-format.sh` and `stop-verify.sh` thin fail-closed adapters with the loop guard (R-7).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `InnerLoop` unchanged (green through the new scripts); new
      `InnerLoopAdapters`: each script ≤ 25 lines, no `lib.sh`, `"$py" -I`, the `stop_hook_active` regex in a
      variable; without `.aiops/` and with a PATH that has no python3 → exit 0 (dormant, no python needed); in an
      initialized repo with no python3, or python exiting 1/3/127 → exit 2 `G-FAIL-04` by `post-edit-format` /
      `stop-verify`; stop-verify with a broken python3 and `"stop_hook_active": true` → exit 0, without it → exit 2
      once; TERM → `G-FAIL-05`.
    - `hooks/post-edit-format.sh`, `hooks/stop-verify.sh` (rewrite): `cd` to the project (failure → exit 0 as today),
      the `engine.sh:16` `.aiops/` test (stdin drained, exit 0), the python call, `0|2` passed through, the
      `stop_hook_active` fallback (stop-verify), else `G-FAIL-04`.
  - **Test first:** `InnerLoopAdapters` fails against today's scripts (they source `lib.sh`; a missing python3 is a
    silent skip).
  - **Logged as stricter:** the engine failing in an initialized repo blocks with `G-FAIL-04` instead of skipping.
  - Covers: AC-2
- [x] **S12**: Turn the `lib.sh` differential tests into recorded values (R-7, R-11).
  - **Files:**
    - `tests/fixtures/lib-sh-results.json` (create): recorded from today's `lib.sh` by
      `python3 tests/record_lib_sh.py` (create): every `Paths.test_agrees_with_lib_sh` case (`real_path` in both
      modes, `lexical_path`), the `RealPath` tables (`test_real_path_table`, `test_lexical_path_table`,
      `test_real_path_failures`, `test_real_path_counts_bytes`, `test_real_path_walk_budget`,
      `test_real_path_pattern_mode`) and the `PatternListErrors` lib-level cases (`glob_match`, `read_list`,
      `list_absent`, `config_match`, `is_test_path`, `REFERENCE_GLOB_MATCH` on the shipped lists), with the fixture
      base as `{B}`.
    - `tests/test_core.py` (modify, `Paths`): `test_agrees_with_lib_sh` → `test_matches_recorded_lib_sh_results`
      (`core.paths` against the recorded status, output and reason).
    - `tests/test_shell_hooks.py` (modify): the `RealPath` and `PatternListErrors` cases that call `lib.sh` functions
      move to `core.paths`/`core.lists` against the recorded values (cases where `core.lists` is deliberately
      stricter, the 256-byte cap and the deadline, keep 0022's expectation, cited); the call-site cases through the
      hooks stay as they are.
  - **Test first:** the converted tests are green against the recorded values while `lib.sh` still exists, and a
    `--check` mode of the recorder shows the recorded values still equal `lib.sh` (run once, logged); one recorded
    value altered by hand turns them red (shown once).
  - Covers: AC-2
- [x] **S13**: Delete `hooks/lib.sh` and `secret_scan.main()` (R-7).
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): new `NoLibSh.test_lib_sh_is_gone`: `hooks/lib.sh` doesn't exist and no
      file under `hooks/`, `bin/`, `lib/`, `templates/` contains `lib.sh`; `test_hook_scripts_are_executable_and_parse`
      loses its `lib.sh` exception; `ShellHooks`' `/usr/bin/python3` check (line 307) covers the five adapters
      instead of `lib.sh`; the remaining `lib.sh` helpers in tests (`PatternListErrors.lib`, `RealPath`'s runner) go.
    - `tests/test_core.py` (modify, `Deploy`): the S4 constants test compares with the strings frozen in the test.
    - `tests/test_guards.py` (modify, `:1095-1110`): the standalone-scan case runs the adapter (`bash`) as
      `python3 -I` instead of `secret_scan.main()`.
    - `hooks/lib.sh` (delete); `lib/sdlc_engine/secret_scan.py` (modify): `main`, `_main`, `json`/`sys` imports
      removed, docstring reworded; comments naming `lib.sh` reworded in `machine.py:99`, `guards.py:1677`,
      `core/lists.py:3,251`, `core/paths.py:1`, `core/port.py:22`, `core/model.py:76`, `core/rules/common.py:1`,
      `adapters/claude_code.py:4`.
  - **Test first:** `NoLibSh` fails (the file exists and is named in `lib/`).
  - Covers: AC-2
- [x] **S14**: Document the move and the fixes (R-13).
  - **Files:**
    - `tests/test_cli.py` (modify, `Docs`, new `test_docs_describe_0023`): `docs/architecture.md` no longer says "move
      onto the core in 0023", names `core/rules/bash.py`, `deploy.py`, `tests.py` and `inner_loop.py`, and its Known
      gaps name `guards._expand`, the shell scan's `secret_hit` template/link handling and `machine.globs`;
      `defaults/rules.md` `G-FAIL-02` no longer names jq, `G-FAIL-03` names 1,024 entries and 5 s, `G-FAIL-04` names
      all five scripts; the CHANGELOG's `[Unreleased]` names `.aiops/0023-remaining-guards-onto-core/`, jq, python3
      ≥ 3.9 for Bash calls, MCP deploy tools and the inner-loop hooks, and each stricter decision of the Deviation log.
    - `docs/architecture.md` (modify): the hook diagram, the module list, the core diagram, the "Bounded" note (the
      shell scan's hook-timeout sentence now true), the threat-model rows naming `lib.sh` or the bash guards, Known
      gaps.
    - `docs/enforcement.md` (modify): the fail-closed paragraph (`:20-35`): no JSON parser, the scan bound, the shell
      symlink residual kept.
    - `defaults/rules.md` (modify): `G-FAIL-02`, `G-FAIL-03`, `G-FAIL-04`, `G-FAIL-05`.
    - `CHANGELOG.md` (modify): `[Unreleased]` `### Changed` entry.
  - **Test first:** `test_docs_describe_0023` fails.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S15**: Prove the change.
  - **Commands:**
    - `make check` three times; `make validate`;
    - the shell-adapter, parity, core, `GlobBound`, `InnerLoop*` and `PathologicalLists` tests under a throwaway image
      `FROM bash:3.2` with `apk add python3 git make` (uid 65534) and under bash 5, including S4's
      `Deploy::test_scanner_equals_bash` and S6's `BashRule::test_regexes_equal_bash` against Bash 3.2's `[[ =~ ]]`
      (stress-test decision 3);
    - latency (R-12): medians of 20 Bash payloads through guard-bash and guard-deploy, and of 20 Write payloads through
      guard-tests with the lock off and on, branch against a `main` worktree in the scratchpad, same machine; a hook
      over `main` alone is judged against the slowest parallel hook of its matcher (stress-test decision 1);
    - AC-3's two commands through `guard-bash.sh` and a Grep with `path: /`, `glob: */*/*/*/*/*`, timed on the branch
      and on `main`;
    - the corpus (old and new entries) through the scripts and through the adapter;
    - `git diff --name-only main...HEAD`: only the files above and `.aiops/0023-*`.
  - **Files:** none. The results go in the Deviation log and in review.md.
  - **Test first:** none; this step is the verification.
  - Covers: AC-1, AC-3, AC-5

**Review round 1 remediation (S16-S19).** Review round 1 at e8ebe9a returned CHANGES_REQUESTED 78
(`review.md`, commit 829ac23). Each step below fixes named findings in one red-then-green cycle:
- a tests-only commit `… (0023 S<n>, red)` with a `Red:` line quoting the failure;
- then the code in a commit with `Red:`/`Green:` lines;
- `make check` green before the step is ticked.
They run in severity order: HIGH 1, HIGH 2, the MEDIUMs, then the LOWs and the docs. A stricter decision is logged
under R-11 with its justification.

- [x] **S16**: guard-bash's regexes decide in bounded time: a linear gcloud check, a growth sweep, a command bound
  (review HIGH 1).
  - **Files:**
    - `tests/test_core.py` (modify, `BashRule`):
      - `test_regex_growth_is_bounded`: every constant in `REGEXES` runs on adversarial two-unit repeats (each
        constant's literal tokens paired with its gap classes, including the review's `"gcloud auth "*k +
        "print-"*2k`) at 4 KB and 8 KB; the 8 KB time is at most 5× the 4 KB time and under 0.5 s;
      - `test_cred_print_gcloud_is_linear`: the review payload at 64 KB through `decide` in under 1 s, still blocked
        by the rule `gh auth token` reaches on `main`;
      - `test_gcloud_equals_bash`: the gcloud alternative's scanner against bash `[[ =~ ]]` (`LC_ALL=C`, `C.UTF-8`)
        on the corpus commands and 5,000 generated ones, with no disagreement in either direction;
      - `test_command_bound`: a folded command over 65,536 bytes → `G-FAIL-05` before any pattern or scan, naming
        the bound and the procedure (split the command); a benign 65,536-byte command is decided as before;
      - `test_constants_are_the_scripts_values` stays unchanged: the regex texts stay byte for byte.
    - `tests/test_shell_hooks.py` (modify, `GlobBound` → also `BashBounds`): the review's 26 KB payload through
      `hooks/guard-bash.sh` blocks with that same rule in under 10 s (60 s hang guard).
    - `lib/sdlc_engine/core/rules/bash.py` (modify):
      - `re_cred_print`'s gcloud alternative is evaluated by a linear scanner. `gcloud auth `, then inside one
        `;&|`-free run a `print-` followed by `token` with only `[a-z-]` between them: one pass per maximal `[a-z-]`
        stretch, built from the reference text as `deploy.pieces()` does. The rest of the constant stays in `re`.
      - `decide` refuses a folded command over 65,536 bytes with `G-FAIL-05` first, as guard-deploy does.
  - **Logged as stricter (R-11):** the 65,536-byte bound blocks commands `main` decided. Justification: past this size
    `main`'s guard-bash isn't bounded in time (the 0020 tokenizer residual is quadratic and `re` is unbounded), so a
    decision there can outlast the hook timeout and fail open. **Approving this plan approves this stricter decision.**
    The spec's Security flag ("single-gap patterns quadratic, as in bash") and the planning probe were wrong for
    `re_cred_print`; this is recorded in the log.
  - **Test first:** `test_regex_growth_is_bounded`, `test_cred_print_gcloud_is_linear` and `test_command_bound` fail
    on today's code (cubic growth, about 20 s at 19 KB; no bound). The end-to-end payload runs past 60 s.
  - Covers: AC-1, AC-5
- [x] **S17**: stop-verify can't loop on any engine failure; the inner-loop adapter's root and wording (review HIGH 2;
  LOW: relative `CLAUDE_PROJECT_DIR`, the "guard" wording).
  - **Files:**
    - `tests/test_core.py` (modify, `InnerLoopUnit`):
      - `test_second_stop_survives_engine_failure`. `inner_loop`'s import raises ImportError, SyntaxError and
        RuntimeError in turn; then `enabled()` raises; then `subprocess` raises. With `{"stop_hook_active": true}`,
        `main(["stop-verify"])` exits 0. With `false`, `{}` or no payload, it exits 2 with `G-FAIL-05` by
        `stop-verify` and the text "the hook failed internally".
      - `test_relative_project_dir`: with `CLAUDE_PROJECT_DIR=sub` after the shell's `cd sub`, both hooks act on
        `sub`. Today they go dormant.
    - `tests/test_shell_hooks.py` (modify, `InnerLoopAdapters`): `test_broken_inner_loop_module_cannot_loop`, through
      a copied plugin whose `inner_loop.py` raises and then has a SyntaxError: `true` → exit 0; `false` → exit 2 once.
    - `lib/sdlc_engine/adapters/claude_code.py` (modify):
      - for stop-verify, stdin is read and `_second_stop(raw)` decided first, before `inner_loop` is imported or the
        filesystem is touched;
      - the whole inner-loop path is inside one catch;
      - the root is the current directory (the shell already `cd`ed), not `CLAUDE_PROJECT_DIR` resolved again;
      - an inner-loop crash says "the hook failed internally", naming the hook.
  - **Kept:** the order is equivalent to `main`'s. On `main` a second stop exits 0 whether dormant or not, so reading
    it first changes no decision.
  - **Test first:** the new tests fail today (exit 2 on a second stop with a broken `inner_loop.py`; dormant with a
    relative directory; "guard" in the message).
  - Covers: AC-2
- [x] **S18**: the lock words get their own deadline; no wall-clock test left in `BashRule`; corpus entries that fit
  slow hosts (review MEDIUM 1 and 2).
  - **Files:**
    - `tests/test_core.py` (modify, `BashRule`):
      - `test_lock_words_get_their_own_deadline`, with a fake clock (`lists`' and `secret_scan._now`). The scan
        spends 9 s of its 10 s list deadline; the lock words are still decided (allow, or `G-TEST-02`), not
        `G-FAIL-06`.
      - `test_many_dotted_words_are_quick` becomes a work count using S9's `lock_work`/`assertLinearWork` helpers, with
        no clock and only a 60 s hang guard.
    - `lib/sdlc_engine/core/rules/bash.py` (modify): `_lock_words` matches `test-paths` with a `ListSet` created after
      the scan, so it gets a fresh 10 s deadline, as `main` gave each its own process.
    - `tests/guard_corpus.py` (modify): `--record` gains `--scripts-from DIR`, which runs the hooks of another tree
      (a `main` worktree).
    - `tests/fixtures/guard-corpus.json` (modify): `bash-305..308` are re-recorded at 1,000 words or tokens with
      `main`'s scripts (`--scripts-from` a `main` worktree in the scratchpad). Their 3,000- and 4,000-word sizes
      stay covered by S9's and S18's work-count tests. Every other entry stays byte for byte.
  - **Test first:** `test_lock_words_get_their_own_deadline` fails today (`G-FAIL-06`). The converted test fails
    against S9's committed mutants.
  - Covers: AC-1, AC-5
- [x] **S19**: redirect targets go through the bounded walker; the payload LOWs; the logs, CHANGELOG and Known gaps
  (review MEDIUM 3, LOWs, plan-conformance gaps).
  - **Files:**
    - `tests/test_core.py` (modify, `ScanBounds` and `Adapter`):
      - `test_redirect_targets_are_bounded`: `echo x > /*/*/*/*/*/nomatch*`, `cat < /*/*/*/*/*/*` and `: 2>>` a huge
        glob each raise `ScanBounded` naming the glob; `echo x > out.txt` and `> ./build/*.log` on a small tree are
        allowed.
      - `test_non_string_command`: a list, object or number `command` → `G-FAIL-02`; null or missing stays `""`, as on
        `main`.
      - `test_scan_root_fallback`: with `CLAUDE_PROJECT_DIR` unset, the root is the payload's `cwd`, then the process
        cwd, as `main`'s `secret_scan._main` took it.
    - `tests/test_shell_hooks.py` (modify, `GlobBound`): the review's `echo x > /*/*/*/*/*/nomatch*; rm -rf .aiops` in
      an initialized repo through `guard-bash.sh` blocks with `G-FAIL-03` in under 10 s.
    - `lib/sdlc_engine/secret_scan.py` (modify): `check_shell` passes every redirect target (`>`, `>>`, `<`, `>|`,
      `&>`, `N>`, `N>>`, `N<`, attached or separate) of every command, harmless commands included, through
      `_expand`'s bounded walker. Expansion only: a redirect target is judged as a read only where it already is.
    - `lib/sdlc_engine/adapters/claude_code.py` (modify): a non-string, non-null `command` raises `PayloadError`; the
      scan root falls back to the payload's `cwd`, then `os.getcwd()`.
    - `tests/test_cli.py` (modify, `Docs.test_docs_describe_0023`): also asserts the docs below.
    - `CHANGELOG.md`, `docs/architecture.md`, `docs/enforcement.md`, `defaults/rules.md`, `defaults/rules` (modify):
      - the guard-bash 65,536-byte `G-FAIL-05` bound and its linear gcloud check;
      - redirect targets expanded through the walker (`G-FAIL-03`);
      - a non-string `command` → `G-FAIL-02`;
      - strict UTF-8 on stdin → `G-FAIL-05` (stricter, kept);
      - the corrected loop-guard claim (it holds for every engine failure);
      - the lock words' own deadline.
      - Known gaps: the `guards._expand` entry narrowed to the forms guard-bash's scan doesn't cover (engine-only
        expansions, e.g. `-t` targets of `cp`/`mv` built without a glob word), still a fail-open route by timeout;
        the tokenizer residual restated as bounded by the 65,536-byte command bound.
  - **Logged (Deviation log rows):**
    - S6's three test-expectation corrections in 4c581dd: the corpus floor 500 → 300, `sudo ls; printenv` →
      `G-ENV-03`, the home case;
    - the strict UTF-8 decode;
    - the redirect expansion and the non-string `command` (stricter, R-11: `main` blocked the latter through the
      scan's crash, and the former now blocks a route that failed open on `main`).
  - **Test first:** the new tests and the widened docs test fail today.
  - **Commands, after the green commit (verification, results logged as in S15):**
    - `make check` three times; `make validate`;
    - the S15 class set under the `bash:3.2` image (as uid 65534), expected green including `bash-305..308` and the
      ex-wall-clock tests;
    - guard-bash latency against a `main` worktree (R-12);
    - the review's HIGH 1 and MEDIUM 3 payloads, and HIGH 2's probe, end to end.
  - Covers: AC-1, AC-2, AC-3, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A parity gap lets a secret read, force-push or production deploy through (always-on guards) | medium | high | S1's corpus is recorded on `main` and green before anything moves; it holds every rule id, both setups, the allowance and lock forms; S4/S6 prove every pattern against bash; a looser corpus result is a defect, never a log entry |
| guard-tests with the lock off can't reach `main`'s 13.5 ms once python parses first (planning probe: 21-23 ms for a bare `python3 -I` that only parses) | high | medium: R-12 fails as written | measured in S8 at once; decided (stress-test 1): judged against the slowest parallel Edit/Write hook (`engine.sh pre-edit` ~96 ms), as the spec allows for guard-deploy; both figures logged; no shell pre-check |
| The deploy scanner differs from bash on a form the generator doesn't produce | low | high: fail-open on production | the bridging case is explicit; 20,000 generated commands per pattern under two locales plus the corpus; the reference strings are kept; S15 repeats the differential under Bash 3.2 |
| Bash's ERE and Python `re` differ on a guard-bash class in some locale (`[a-z]` collation, multi-byte `.`) | low | medium | S6's differential under `C` and `C.UTF-8` and S15 under Bash 3.2 (musl); any case where bash matches and Python doesn't is widened to the stricter form and logged |
| The 1,024-entry glob bound blocks normal work (`cat src/*.py` in a big directory, `rm build/*`) | medium | medium: friction, `G-FAIL-03` isn't allowable | harmless commands (`ls`, `echo`, …) are never expanded; the message names the glob and says to narrow it; decided (stress-test 2): ship, S3 is its own commit so `git revert <S3 sha>` rolls back the bound alone; no configurable limit; watch `sdlc feedback` |
| The walker differs from `glob.glob` (hidden names, brackets, broken links), changing a secret decision | low | high | `test_walker_equals_glob` on a fixture tree; the corpus and `SecretScanLists` stay green |
| python3 becomes the single point of failure for Bash calls, MCP deploy tools and the inner loop; a broken python3 loops the Stop hook | medium | high | every adapter blocks with `G-FAIL-04`/`G-FAIL-05`; the inner-loop adapters test `.aiops/` in shell first; stop-verify lets `"stop_hook_active": true` through in shell (S11 tests it with a broken python3) |
| Deleting `lib.sh` drops the only check that `core/paths.py` still agrees with bash's path rules | medium | low | S12 records `lib.sh`'s results before deletion and the core is held to them; the call-site tests through the hooks stay |
| Removing the 0020 bash-mechanics tests leaves a fail-open cause untested | low | high | S8 removes each one with a comment naming the `ShellAdapters` or core test that covers its cause, as 0022 S8 did; the reviewer checks the list |
| The corpus differs between hosts (jq present in CI, the python3 fallback here; `G-FAIL-02` wording) | medium | low | recorded with the fixture's fixed PATH; `G-FAIL-02`'s wording is exempt (R-11); the decision, not the text, is compared for MCP payloads |
| guard-bash's Python regexes or the tokenizer outlive the hook timeout on a long command | low | high | S15 times the corpus's longest commands and 64 KB adversarial ones against `main`; unbounded length stays the documented 0020 residual |
| `make check` itself flakes on another wall-clock test (`test_shell_hooks.py:219`, `test_guards.py:1306`, `:1795`) during the repeated runs | low | low | out of scope unless it flakes (spec R-10); then fixed the same way and logged |
| Anaconda `ruff` and `jq` on PATH change behaviour or reformat files when the hooks load | high if the hooks load | medium | `git status` after each edit; the corpus runs with a fixed PATH without anaconda |
| S16's gcloud scanner differs from bash on a form the generator misses (fail-open on a credential print) | low | high | differential against bash `[[ =~ ]]` in two locales plus the corpus, re-run under Bash 3.2 in S19's verification; the reference text stays byte for byte |
| S16's 65,536-byte bound blocks a legitimate long command (a big heredoc, generated SQL) | low | medium | the message names the bound and says to split the command or write a file with the Write tool; logged as stricter and approved with this plan |
| S19's redirect expansion blocks a normal redirect into a large directory glob | low | low | only glob words are walked; a plain file target costs one `stat`; the 1,024-entry message says to narrow the glob |
| S18's re-recorded corpus entries drift from `main` | low | medium | recorded with `main`'s own scripts (`--scripts-from` a `main` worktree); `test_0022_entries_unchanged` and every other entry stay byte for byte |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_core_parity.py::Parity::test_corpus_matches`, `::test_corpus_covers_every_rule`, `::test_0022_entries_unchanged`; `tests/test_core.py::Adapter::test_corpus_through_the_adapter` | integration | every recorded payload of the three guards gives `main`'s exit status, rule id and message through the new scripts and the adapter, or a logged stricter one |
| AC-1 | `tests/test_core.py::Deploy` (`test_scanner_equals_bash`, `test_p_bridges_a_delimiter`, `test_worst_case_is_linear`, `test_bound_and_messages`), `::BashRule` (`test_regexes_equal_bash`, order, allowance), `::TestsRule`, `::Port::test_rules_are_keyed_by_hook_and_action`, `::Port::test_core_reads_no_harness_shape` | unit | the rules are harness-neutral, reach every rule id, keep the order, and equal bash's matching; the deploy scanner is linear (64 KB < 1 s) |
| AC-1 | the existing verdict tests: `tests/test_shell_hooks.py` `ShellHooks`, `Ids`, `Allowance`, `EnvSpellings`/`EnvRound1-4`, `TestLockForms` (verdicts), `MessagesAndScan`, `SecretScanLists`; `tests/test_playbook.py` | integration | the five hooks' behaviour seen by the user is unchanged |
| AC-2 | `tests/test_shell_hooks.py::ShellAdapters` (five scripts), `::InnerLoopAdapters`, `::NoLibSh::test_lib_sh_is_gone` | integration | `lib.sh` is gone; each script is a thin adapter that blocks with `G-FAIL-04`/`G-FAIL-05` when the engine can't run; stop-verify can't loop |
| AC-2 | `tests/test_shell_hooks.py::InnerLoop`; `tests/test_core.py::InnerLoopUnit`; `::Paths::test_matches_recorded_lib_sh_results` and S12's converted `RealPath`/`PatternListErrors` cases | integration, unit | formatting, linting and the definition-of-done check behave as before in every profile; path and list behaviour keep `lib.sh`'s recorded results |
| AC-3 | `tests/test_core.py::ScanBounds` (`test_entry_cap`, `test_deadline_per_entry`, `test_walker_equals_glob`, `test_grep_and_glob_bounded`); `tests/test_shell_hooks.py::GlobBound` | unit, integration | a huge glob blocks with `G-FAIL-03` naming the glob after 1,024 entries or 5 s, under 10 s end to end; a deep no-match glob fails as fast; Grep and Glob are bounded too |
| AC-4 | `tests/test_core.py::Rules::test_template_named_link_is_checked_per_form`; the S2 corpus entries | unit, integration | `keys.pub` → `~/.ssh` and a `.env.example` link to a secret directory get `G-SEC-06` on Grep and Glob; real `*.pub` and `.env.example` files stay allowed |
| AC-5 | `tests/test_shell_hooks.py::TestLockForms::test_dotted_tokens_cost_like_plain_ones`, `::test_work_count_catches_a_per_token_cost`, `::test_guard_bash_many_dotted_tokens_are_quick`; S9's five `make check` runs; S15's latency medians; `tests/test_cli.py::Docs::test_docs_describe_0023` | unit, repo | the timing tests are deterministic and still catch a per-token cost; latency recorded against `main`; docs say what shipped |
| AC-1 | `tests/test_core.py::BashRule` (`test_regex_growth_is_bounded`, `test_cred_print_gcloud_is_linear`, `test_gcloud_equals_bash`, `test_command_bound`); `tests/test_shell_hooks.py::BashBounds`; `tests/test_core.py::Adapter` (`test_non_string_command`, `test_scan_root_fallback`) | unit, integration | (S16, S19) guard-bash decides every command within the bound and in bounded time, equal to bash on the gcloud form; a bad `command` blocks; the scan root falls back as on `main` |
| AC-2 | `tests/test_core.py::InnerLoopUnit` (`test_second_stop_survives_engine_failure`, `test_relative_project_dir`); `tests/test_shell_hooks.py::InnerLoopAdapters::test_broken_inner_loop_module_cannot_loop` | unit, integration | (S17) no failure inside the engine can loop the stops; a relative project directory isn't dormant |
| AC-3 | `tests/test_core.py::ScanBounds::test_redirect_targets_are_bounded`; `tests/test_shell_hooks.py::GlobBound` (redirect payload) | unit, integration | (S19) a huge glob as a redirect target blocks with `G-FAIL-03` naming it, so the engine's unbounded expansion can't be reached that way |
| AC-5 | `tests/test_core.py::BashRule::test_lock_words_get_their_own_deadline`, `::test_many_dotted_words_are_quick` (work count); S19's Bash 3.2 rerun | unit, integration | (S18) no wall-clock assertion left in `BashRule`; the lock words aren't starved by the scan's time on slow hosts |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-01 | S1 | Three payloads are recorded smaller or in one setup: `RealPath.test_raw_input_bound_before_path_work`'s 1 MB guard-tests path is recorded as a 4,100-byte one (plus a 5,000-byte one), and the 60/70 KB guard-deploy commands and the unlocked 3,000-token guard-bash commands run in the `plain` setup only | the same cause (the 4096-byte path bound, the 65,536-byte command bound) at a fraction of the fixture size; their decisions don't depend on `.aiops/` (the fixture is 0.84 MB as it is) | S1 green commit |
| 2026-12-01 | S1 | `test_0022_entries_unchanged` reads `main`, else `origin/main`, before it skips | a CI checkout often has only the remote ref; skipping there would hide a changed 0022 entry | S1 green commit |
| 2026-12-01 | S2 | Stricter (R-9, R-11): four new guard-read cases (Grep and Glob on a link `keys.pub` → `~/.ssh` and on a link `cfg/.env.example` → `secrets/`, both setups: entries `read-000…003`) were recorded on `main`'s code as allowed (rc 0; Glob on `cfg/.env.example` gave G-SEC-03 from the name-based scan) and are updated in the same commit to `G-SEC-06` | a template-named link to a secret directory is no exemption: the `<form>/x` probe is decided per form | S2 green commit |
| 2026-12-01 | S2 | The two links are a per-case `files` entry of the new `read` group in `cases_0023()` (`.env.example` link in `cfg/`), not the base `Fixture` world; the unit test's real `.env.example` Glob keeps its G-SEC-03 | the base world would change other recorded entries, and `.env.example` is already a real file at the fixture root; the scan's name-based `*/.env*` match is unchanged by R-9 | S2 green commit |
| 2026-12-01 | S3 | Stricter (R-8, R-11): a glob word whose walk traverses more than 1,024 directory entries, or a scan past 5 s, now blocks with `G-FAIL-03` (even if few entries match); no corpus entry changed (parity green, the 217 + S1/S2 entries untouched) | the DoS fix decided in R-8; the corpus has no glob over 1,024 entries | S3 green commit |
| 2026-12-01 | S3 | Signatures: `check_shell(cmd, cwd, root, pats=None, home=None, deadline=None, depth=0)` keeps `depth` last; `_walk(pattern, budget, deadline, word=None)` and `ancestor_hit(…, deadline=None, word=None)` take the word the block names; the clock is `secret_scan._now` (`time.monotonic`, the one `ListSet` reads) | the recursion into `$(…)` passes the same home and deadline; tests swap the clock without touching the lists' deadline | S3 green commit |
| 2026-12-01 | S3 | Through guard-bash, `main()` prints `zouj-ai-sdlc: the secret-read scan stopped at '<word>' after <limit>, so it fails closed. Instead: narrow the glob …` above `lib.sh`'s unchanged `G-FAIL-03` block; Grep/Glob (read rule) put the word and limit in the `G-FAIL-03` reason and "narrow the glob" in its procedure. `defaults/rules.md` is left to S14 (R-13) | `lib.sh` is not in S3's files and is deleted in S13; S3 stays code and its tests only (stress-test decision 2) | S3 green commit |
| 2026-12-01 | S4 | G-DEPLOY-01/02 carry the script's `Reason:` line in `Decision.reason`, after a newline (`<what> targets production.\nReason: …`), and the two-line procedure in `procedure`; the port's "no rule" `G-FAIL-05` names the hook as well as the action | `Decision` has no reason-line field and `message()` must stay byte-equal to the corpus; two guards share the `shell` action | S4 green commit |
| 2026-12-01 | S4 | Tests beyond the step's list: `Deploy.test_corpus_through_the_rule` replays the 84 recorded guard-deploy payloads through the rule (an in-test payload mapping, ahead of S7's adapter); `test_scanner_equals_bash` asserts no scanner-only match either (none found: 292 corpus commands + 20,000 generated per pattern, P included, equal in `C` and `C.UTF-8`); its corpus floor is 250 distinct commands (the red commit said 300; there are 292) | a stricter check than "listed for the log" costs nothing while the two agree exactly | S4 green commit |
| 2026-12-01 | S4 | The scanner's parts are compiled at import from the reference constants by `deploy.pieces()`, which raises on any shape it doesn't know (not hand-written part tables) | a changed constant can't silently diverge from what is scanned | S4 green commit |
| 2026-12-01 | S5 | Stricter (R-11, stress-test decision 4): a NotebookEdit target (`notebook_path`) under the test lock is checked like any path; corpus `tests-034-init` (recorded rc 0 on `main`) now gives `G-TEST-02`. `TestsRule.STRICTER` names it; the corpus entry itself is updated with the adapter's mapping in S7 | `main`'s guard-tests read only `file_path`, so it failed open on notebooks | S5 green commit |
| 2026-12-01 | S5 | Stricter (R-11), as the step says: `test-paths` is read through 0022's `ListSet` (256-byte pattern cap, the 10 s deadline per call, the plugin's list matched before the project's is read); one `ListSet` serves all three forms | the lists' 0022 rules; no corpus entry changes | S5 green commit |
| 2026-12-01 | S5 | Tests beyond the step's list: `test_corpus_through_the_rule` replays the recorded guard-tests payloads (43, in their fixture worlds) through the rule with an in-test mapping (`file_path`, else `notebook_path`, non-strings as JSON), ahead of S7; `test_common_helpers` pins `test_lock`/`test_path_hit`; `test_port_has_the_key`. The rule resolves the root (`real_path "$root"`) from `call.cwd`, as the script did from its `$PWD` | as S4 did for deploy; a recorded message that differs is caught here, not in S7 | S5 green commit |
| 2026-12-01 | S6 | A `ScanBounded` through the bash rule is rendered as the read rule does (`G-FAIL-03` by `zouj-ai-sdlc`, `secret_scan.bounded_reason` as the reason, `BOUNDED_PROCEDURE`), not as S3's pair through `lib.sh` (main()'s note line over "failed to run (exit 3)"); any other exception in the scan is `G-FAIL-03` "failed to run (exit 1)" with a note naming the exception, where `lib.sh` showed python's traceback | one rendering for both rules; `GlobBound`'s assertions (the word, "1,024 directory entries", "narrow the glob") hold for either, and no corpus entry has one | S6 green commit |
| 2026-12-01 | S6 | Tests beyond the step's list: `test_constants_are_the_scripts_values` compares the 21 constants with the values bash itself sets from `guard-bash.sh`'s definitions (the work tree's, else `main`'s or `origin/main`'s, so it survives S8); `test_corpus_through_the_rule` replays the 550 recorded guard-bash payloads in their 14 fixture worlds with no stricter id (the 4 `G-FAIL-02` entries, input the adapter can't read, are S7's); the differential's 5,000 commands per constant are mutated per-constant seeds (not S4's generator): 342 corpus forms + 5,000 each, all 21 equal to bash in `C` and `C.UTF-8`, no Python-only match | the S4/S5 pattern; seeds reach both outcomes for every constant (25-70 % hits) | S6 green commit |
| 2026-12-01 | S6 | Both `test-paths` lists are read (`lists.entries`) before any word, as main read them, so an unusable project list is `G-FAIL-06` even when a word hits the plugin's list; one `ListSet` serves the scan and the lock words under one deadline | main's order and decision; `ListSet.match` alone would read the project list lazily | S6 green commit |
| 2026-12-01 | S6 | Noted for R-12/S15, not changed: like bash's regexec, `re` is quadratic on one long `;&|`-free run of a repeated prefix (`git push ` repeated: bash 4.7 s on 64 KB, Python 0.2 s on 16 KB); guard-bash has no command bound on `main` either. The corpus replay takes ~16 s, almost all the shell tokenizer's quadratic cost (the 0020 residual) on the six 3,000-token entries | parity with `main`; a bound would be a new decision outside R-2 | S6 green commit |
| 2026-12-01 | S7 | Stricter (R-11), as the step says: guard-tests parses the payload first, so bad JSON with the lock off (`tests-003-init`, `tests-003-plain`, recorded rc 0 on `main`) is `G-FAIL-02`, and a `tool_input` that isn't an object or null is `G-FAIL-02` lock or not (`main`'s jq failed on it only under the lock); `notebook_path` is read under the lock (`tests-034-init` → `G-TEST-02`, stress-test decision 4) | `main` allowed these unread or failed open on notebooks | S7 green commit |
| 2026-12-01 | S7 | The three corpus entries above keep their recorded `main` values in the fixture until S8; `Adapter.STRICTER` names the decision through the adapter now (`tests-034-init`'s full G-TEST-02 message), and S8 updates the entries when the scripts switch (its "updated in the same commit" rule) | the step said `tests-034-init` is updated in this commit, but `test_corpus_matches` still replays `main`'s `guard-tests.sh` until S8, so an updated entry would turn `make check` red | S7 green commit |
| 2026-12-01 | S7 | Mapping: every field is `json_get`'s jq output (a string as is, null and false as `""`, else compact JSON with non-ASCII kept); the tool name and guard-tests' path lose NULs and trailing newlines (`$(…)`, S5's note); the Bash command and MCP arguments go to the rule raw (the rules apply `$(…)` and `tr`); guard-bash's `cwd` is the payload's, else the project root; guard-deploy reads `tool_input` only for Bash (a non-object is `G-FAIL-02`, as jq) and MCP (as is), anything else is `other` with no content. Tests beyond the step's list: `test_tool_input_shapes` | as the scripts read the payload; the corpus pins it (all 911 entries, five hooks, through `python3 -I`) | S7 green commit |
| 2026-12-01 | S7 | `core/rules/tests.py` (not in the step's files) imports `core.paths` and `core.lists` on use (a module-level `ListSet` wrapper keeps `TestsRule.spies` patching it): with the lock off guard-tests loads neither, as `test_imports_stay_light` requires (R-12) | the step's import test needs it; no decision changes | S7 green commit |
| 2026-12-01 | S7 | Kept: `Deploy`/`TestsRule`/`BashRule.test_corpus_through_the_rule` keep their in-test payload mappings (not switched to `to_call`) | they pin each rule apart from the adapter, in-process and fast; the adapter's mapping is pinned by `test_corpus_through_the_adapter` over the same entries | S7 green commit |
| 2026-12-01 | S8 | Stricter (R-11), logged in S5/S7 and now recorded: corpus `tests-003-init`, `tests-003-plain` (`G-FAIL-02`, bad JSON with the lock off) and `tests-034-init` (`G-TEST-02`, NotebookEdit under the lock) hold the new scripts' decision, edited in place (not re-recorded, so 0022's 217 entries and every other 0023 entry stay byte for byte); `Adapter.STRICTER` and `TestsRule.STRICTER` are removed with them | the step's "updated in the same commit" rule; nothing else in the corpus changed (911 entries green through the scripts) | S8 green commit |
| 2026-12-01 | S8 | Removed with the bash mechanics, each with a comment naming its cover: `GuardFailClosed` `test_unexpected_exit_from_a_failing_command`, `test_unexpected_exit_127` → `ShellAdapters.test_failing_python_blocks`; `test_missing_lib_sh_in_every_guard`, `test_lib_sh_load_failures`, `test_lib_sh_exit_0` → `test_adapters_are_thin`, `test_missing_adapter_module_blocks`, `test_no_python_blocks`; `test_unset_variable_after_source`, `test_bare_exit_0_is_not_an_allow`, `test_error_before_allow`, `test_allow_in_a_child_does_not_authorize`, `test_preset_allow_flag_is_ignored`, `test_explicit_allow_structure` → `test_only_the_adapters_zero_allows`, `test_adapters_are_thin`; `test_unflagged_exit_2_is_reported`, `test_block_flag_structure` (guards' part) → `tests/test_core.py` `Adapter.test_corpus_through_the_adapter`, `test_bad_json`, `test_a_crash_outside_decide_fails_closed`; `test_signal_is_reported` → `ShellAdapters.test_signal_blocks`; `ParserStatus` (both) → `Adapter.test_bad_json`, `test_no_python_blocks`; `Ids.test_secret_scan_failure_carries_id` → `BashRule.test_scan_failure_is_g_fail_03`, `test_unusable_secret_paths_is_g_fail_03`; `Ids.test_fail_closed_paths_carry_ids`' no-jq guard-deploy part → `test_no_python_blocks`. Narrowed: `test_normaliser_before_source_and_no_err_trap` → `test_no_err_trap`; `test_block_flag_structure`'s lib.sh part → `test_lib_sh_block_flag` (skips once S13 deletes lib.sh); `test_closed_stderr_still_blocks`' internal failure is a broken adapter module for the three scripts (E1's `tr` stub no longer reaches them); `test_intentional_blocks_print_one_message`' jq stub → bad JSON through guard-bash (one `G-FAIL-02`) | R-11's "replaced by core or adapter tests of the same cause", as 0022 S8 did | S8 green commit |
| 2026-12-01 | S8 | Tests beyond the step's list: `ShellAdapters.test_adapters_pass_their_own_argument` (`g=` and the adapter argument per script) and blocks of the three in `test_allow_and_block_pass_through` (G-BASH-02, G-SEC-03, G-DEPLOY-01, G-TEST-02); tests that read the old scripts' text read `main`'s (else `origin/main`'s) through `_script_text` (`Deploy.test_constants_are_the_scripts_patterns`, `_script_definitions`) and `test_rules.Coverage.test_only_heuristic_rules_consult_allowances` reads `core/rules/bash.py`'s `heuristic("<id>"` calls (not in the step's files) | they asserted the script text, which is the core's now; the decision they pin is unchanged | S8 green commit |
| 2026-12-01 | S8 | R-12 latency, medians of 20 payloads × 5 rounds, interleaved, branch against a `main` worktree, two runs: guard-bash 40.4/40.2 ms (main 53.8/53.6) ✓; guard-deploy 25.6/25.9 ms (main 25.8/25.5): a tie within noise, so judged against the slowest parallel Bash hook as R-12 allows, `engine.sh pre-bash` 93.4 ms (main 93.3) ✓; guard-tests lock off 31.5/31.8 ms (main 13.6/13.7): over main alone, judged against the slowest parallel Edit/Write hook (stress-test decision 1), `engine.sh pre-edit` 90.7 ms (main 90.9) ✓; guard-tests lock on 32.8/33.0 ms (main 54.8/53.2) ✓. Import profile of guard-deploy (`-X importtime`): `json` (with `re`) is ~6.7 of the adapter's 8 ms, needed to parse | the step's measurement; no miss, so no import-path change | S8 green commit |
| 2026-12-01 | S9 | The work-count bounds are per word, not per token: the command `cat <tokens> > out.txt` has two more words (`cat`, `out.txt`), so `assertLinearWork` allows 2 test-paths matches per word (measured: plain 3,002, dotted 6,002 for 3,000 tokens) and at most 1 `lexical_path` per token (dotted 3,000, plain 0). It also counts the secret scan's `secret-paths` matches (≤ 2 per word; measured 2) and checks the rule allows the command. Subprocesses are refused by patching `subprocess.Popen` (which `run` and the others go through) and `os.system`; each counts and raises, and the helper catches the exception so its count assertion is what fails. The test-first red is its own commit (the mutant test against a stub helper) | the step's "per token" leaves out the command's fixed words; counting the scan too means a per-token cost added there is also caught | S9 red and green commits |
| 2026-12-01 | S9 | Mutation shown once, not committed: a `subprocess.run(["true"])` per `..` token in `_lock_words` turned `test_dotted_tokens_cost_like_plain_ones` and `test_guard_bash_many_dotted_tokens_are_quick` red (`1 != 0 : subprocesses started`); reverted. `make check` five times in a row: runs 1-3 alone (398 s, 390 s, 393 s), runs 4-5 as two parallel `make check` (407 s each); all 759 tests OK (3 skipped) every run. `stress-ng` isn't installed here, so the load was the step's alternative, a parallel `make check`; on 12 cores it slowed the suite by only ~4 %. No other wall-clock test flaked, so none outside `TestLockForms` changed (R-10) | the step's commands; the light load is noted so S15 can repeat it with heavier load if wanted | S9 green commit |
| 2026-12-01 | S10 | Stricter (R-11): the adapter reads `stop_hook_active` from the whole payload as one JSON object (`json.loads`), so a payload with a second value or trailing text after `{"stop_hook_active": true}` runs the check; with jq installed the script took jq's first output (`true`, before jq failed or printed the next value) and skipped. Every other form matches: `true` or `"true"` (trailing newlines and NULs dropped, as `$(…)` did) skip; `false`, other strings, numbers, a non-object, empty or non-JSON stdin run the check (never `G-FAIL-02`) | an unreadable payload no longer lets the stop through unverified; Claude Code sends one JSON object | S10 green commit |
| 2026-12-01 | S10 | Beyond the step's API: `inner_loop.enabled(root)` (lib.sh `aiops_enabled`: a git that can't answer means not initialized, unlike the guards' `core.rules.common.aiops_enabled`, which assumes initialized), `hook_profile(value)` and `LOCK`; the adapter's inner-loop names are a separate `INNER` tuple, not `HOOKS` (`Adapter.test_corpus_through_the_adapter` requires `HOOKS` to equal the corpus's hooks); `lock` is the lock file's path (removed on green). A crash inside the inner-loop entry exits 2 with `G-FAIL-05` by the hook's name; a failing `rm -f` of the lock isn't echoed (bash printed rm's error), and the released message still prints | the step names `post_edit_format(root, profile)` and `stop_verify(root, profile, lock)` only; the rest keeps each script's exact decision. `InnerLoop` also passed (10/10) through a throwaway adapter script (scratchpad probe, not committed), so S11 starts from a matching engine | S10 green commit |
| 2026-12-01 | S10 | Tests: the shared fixture (`inner_makefile`, `bash_tail`, `make_output`, today's messages) lives in `tests/test_shell_hooks.py` and `InnerLoopUnit` imports that module (not its classes); `test_shell_hooks.py` imports `git` from `helpers`. The red commit's `run_main` failed on its own env patch for an unset `CLAUDE_PROJECT_DIR` and didn't reset the make log before the dormant check; both harness bugs are fixed in the green commit (no assertion changed). `InnerLoop` pops `MAKEFLAGS`/`MAKELEVEL`/`MFLAGS`/`MAKEOVERRIDES` so a nested `make check` prints no `Entering directory` lines | one fixture for both levels; the expected make output is computed by running the same target, so it holds across make versions | S10 green commit |
| 2026-12-01 | S11 | Stricter (R-7, as the step says): in an initialized repo, no python3, a python3 exiting other than 0 or 2, or a broken adapter module now blocks with `G-FAIL-04` by `post-edit-format`/`stop-verify` (the lib.sh scripts skipped silently or ran `make` without the engine), and TERM/INT/HUP with `G-FAIL-05`. The loop guard's shell regex `"stop_hook_active"[[:space:]]*:[[:space:]]*true` matches the boolean only: with a broken engine, `"stop_hook_active": "true"` (a string, which the engine itself skips on) blocks once; and, being a raw-text match, it would also pass a stop whose payload holds that text elsewhere, only on the engine-failure path | the decided R-7 loop guard and Security flag; Claude Code sends a boolean, and a working engine reads the payload exactly | S11 green commit |
| 2026-12-01 | S11 | post-edit-format.sh drains stdin in shell before the `.aiops/` test and the engine reads an empty stdin (no `</dev/null`, so the adapter argument ends the line as `test_scripts_are_thin` checks); stop-verify.sh reads it once (`input=$(cat)`, so NULs and trailing newlines are dropped as before) and pipes it to the engine. Both keep `cd "${CLAUDE_PROJECT_DIR:-.}" \|\| exit 0` and compute the plugin root before the `cd`. The G-FAIL-05 wording says "the hook was stopped" / "cannot check the edit\|stop" (not "guard"); `defaults/rules.md` G-FAIL-04/05 still name only the guards: left to S14 (R-13). Tests beyond the step's list: `test_only_the_engines_status_passes` (the engine's stderr passes through), `test_the_payload_reaches_the_engine`, `test_missing_adapter_module_blocks`; `InnerLoopAdapters` borrows `InnerLoop`'s and `ShellAdapters`' helpers rather than subclassing them (their tests would run twice). `InnerLoop.no_make_path()` needed no new tool; `InnerLoop` passed unchanged (10/10) | the step's shape; docs are S14's | S11 green commit |
| 2026-12-01 | S12 | Beyond the step's list, also recorded because they call `lib.sh` functions: `RealPath.test_path_walk_is_bounded` (8 cases), `PatternListErrors.test_list_error_names_every_cause` (`list_error`'s text, held to `port.from_error(ListUnusable).message()`) and the `config_match` part of `test_missing_shipped_list_fails_closed` (its call sites stay). 354 cases in 25 groups, one per converted test (`Paths` 132, the shipped-list match 104). `record_lib_sh.py` also holds each group's fixture builder and `assert_core_matches()`, which the tests import; `REFERENCE_GLOB_MATCH` moved there and is checked against `lib.sh` at record time. Placeholders `{B}` (the group's directory under a base of exactly 100 bytes, so a message cut at 200 bytes cuts alike on every host), `{TOP}` (where `../../..` leads) and `{PID}`; `needs` (`nonroot`, `proc`, `devfd`, `dev`) skips a case on a host without it. Compared: status, output and reason for `real_path`/`lexical_path`; status and the matching line for `glob_match`/`config_match` and `list_error`'s text; status only for `read_list`, `list_absent`, `is_test_path` (their stdout is the raw list, their stderr `cat`'s). The GNU `realpath -m` and `posixpath.normpath` references are kept, against the recorded results. The core agreed with all 354 (no stricter case arose: none reaches the 256-byte cap or the deadline). `--check`, run once: "354 recorded cases in 25 groups; 0 differ from today's hooks/lib.sh"; one value altered by hand (`real_path_table` "symlinked directory mid-path" `{B}/d/f` → `{B}/ld/f`) turned `test_real_path_table` red and `--check` reported it. `Paths.setUp` keeps only what `test_readlink_failure_is_a_refusal` needs. Left for S13 (bash mechanics, not values): `RealPath.test_readlink_failure_blocks`, `test_lexical_to_sets_a_variable` and their `call`/`real_path` helpers, `test_lib_sh_block_flag` | the step's "cases that call `lib.sh` functions move … against the recorded values"; one fixture per test keeps each test's cases together | S12 green commit |
| 2026-12-01 | S13 | Removed with lib.sh (bash mechanics of lib.sh itself, not a hook's behaviour), each with a comment naming its cover: `ShellHooks.test_lib_sh_block_flag` → `NoLibSh.test_lib_sh_is_gone` (nothing sources lib.sh) and `ShellAdapters.test_only_the_adapters_zero_allows`; `RealPath.test_readlink_failure_blocks` (lib.sh's `real_path` with a failing `readlink` command) → `tests/test_core.py` `Paths.test_readlink_failure_is_a_refusal`; `RealPath`'s `real_path`/`call` runners and the unused `GUARDS` tuple. Converted: `RealPath.test_lexical_to_sets_a_variable` → `test_lexical_path_values` (the same paths and refusals through `core.paths.lexical_path`; the "sets a variable in the caller's process" part was lib.sh's `lexical_to`). `PatternListErrors.lib` was already gone in S12 | R-11's "replaced by core or adapter tests of the same cause", as S8 did | S13 green commit |
| 2026-12-01 | S13 | Beyond the step's list: `NoLibSh` matches `lib.sh` as a word (`(?<![\w-])lib\.sh(?!\w)`), since `hashlib.sha256` contains the bare text; it also reads `lib/sdlc_engine/core/rules/bash.py` (87, 111) and `inner_loop.py` (3, 34), reworded too, as are `adapters/claude_code.py:33` and `secret_scan.py`'s comments; `secret_scan.ListError` stays (`SecretScanLists` catches it); the `/usr/bin/python3` check covers all seven adapters (the five guards and the two inner-loop scripts), not five; `Deploy` freezes the strings as `DEPLOY_P`/`DEPLOY_REGEXES` (`_script_text` stays for guard-bash's `test_constants_are_the_scripts_values`, which reads `main`); stale comments in tests reworded (the 0023 S8/S12 history ones kept) | R-7's "no file in `lib/` names it"; one check for every script that pins python3 | S13 green commit |
| 2026-12-01 | S13 | `tests/record_lib_sh.py`: with no `hooks/lib.sh` in the work tree, recording refuses (exit 2: the recorded values are final, never re-recorded) and `--check` runs `main`'s (else `origin/main`'s) copy, only if its sha256 equals the fixture's `recorded_from`, with the copy's path read as the recorded one in bash's error lines; without such a copy it stops with that reason. Run once after the deletion: "354 recorded cases in 25 groups; 0 differ from hooks/lib.sh as main holds it" | the replay (`assert_core_matches`) needs no lib.sh; `--check` keeps its meaning until the merge removes `main`'s copy | S13 green commit |
| 2026-12-01 | S14 | Beyond the step's files: `defaults/rules` (the registry's one-line summaries `sdlc why` prints) for `G-FAIL-02` (no longer "jq or python3"), `G-FAIL-03` (the glob bound), `G-FAIL-04` ("the hook") and `G-FAIL-05` (no longer "a bash guard"). `test_docs_describe_0023` checks `G-FAIL-04` names all seven scripts (the five guards and the two inner-loop hooks, as S13's note found), and that no `G-FAIL-02..06` section names `lib.sh` or `_guard_allow`; `G-FAIL-05` is rewritten without the bash-only causes (a failing command, an unset variable, an exit 0 without `_guard_allow`, an unflagged exit 2), which no hook can reach any more. `docs/architecture.md`'s Known gaps also gain stop-verify's raw-text loop guard (S11) next to the three decided ones, and its "Fail closed" note says an exit 2 from python itself passes without a `BLOCKED` line (S8, as 0022). `docs/install.md` still lists jq as optional (doctor still reports it) and is unchanged | the summaries and sections must say what shipped (R-13); the registry is the same text in short | S14 green commit |
| 2026-12-02 | S15 | Results, host (bash 5.3.9, GNU tools, 12 cores, at 46f506a): `make check` three times in a row: 783 tests OK, 3 skipped (the inherited `test_playbook` ones), all three runs (435.3 s, 400.8 s, 405.8 s; run 1 ran while the Bash 3.2 container below ran too, a heavier load than S9's). No flake. `make validate` passed with the existing root `CLAUDE.md` warning. The S15 classes (`ShellAdapters`, `InnerLoopAdapters`, `InnerLoop`, `GlobBound`, `PathologicalLists`, `NoLibSh`, `test_core_parity`, `test_core`) under bash 5.3.9: 134 tests OK, none skipped (141.9 s). The corpus (911 entries: guard-bash 554, guard-read 130, guard-files 95, guard-deploy 86, guard-tests 46) is green through the scripts (`Parity.test_corpus_matches`) and through the adapter (`Adapter.test_corpus_through_the_adapter`) in every run. `git diff --name-only main...HEAD`: 39 files, all of them named in the Steps or in this log: the step files, `.aiops/0023-*` and `tests/test_rules.py` (S8 row). The Steps name `core/paths.py`, `guards.py` and `machine.py` only by their short paths (S13's comment rewording) | the verification itself | S15 commit |
| 2026-12-02 | S15 | Results, **Bash 3.2** (`bash:3.2` + `apk add python3 git make openssh-keygen`, `/bin/bash` linked; GNU bash 3.2.57 musl, Python 3.12.16; uid 65534; a read-only clone of 46f506a with `main` as a local branch). The first run had 36 errors, all from the image: `ssh-keygen` was missing (`helpers.signing_key`), so `openssh-keygen` was added, as 0020 did. Rerun: 134 tests, **11 failures, all of them the wall clock** of the musl Python, which is about 2.3 times slower than on the host. None of them is a differential. **Both differentials pass under Bash 3.2's `[[ =~ ]]`**: `Deploy.test_scanner_equals_bash` and `BashRule.test_regexes_equal_bash` in `C` and `C.UTF-8`, with no bash-only match and no Python-only match. The failures: (a) corpus `bash-307-plain` and `bash-308-init` (`cat ../x0 … ../x2999`, 3,000 tokens) get `G-FAIL-03` ("the secret-read scan can't use its pattern list: matching it took too long") instead of the recorded allow, in `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter` and `BashRule.test_corpus_through_the_rule`. **`main`'s scripts give the same `G-FAIL-03` in the same image**: its corpus replay with `main`'s `hooks/` and `lib/` fails on 307 and 308 too, plus the logged stricter entries and `bash-237`, because the image has no jq. Times: branch 10.16/10.25 s against main 10.17/10.19 s. (b) `bash-305-init` and `bash-306-init` (`echo a0 … a3999 > tests/test_a.py` under the lock) get `G-FAIL-06` (the test-paths list past the 10 s deadline) on the branch only. A probe in the image: branch 9.86/8.16 s, main 9.22/9.22 s, both at the edge. The branch reads the scan and the lock words under one 10 s deadline (the S6 row), while main gave each process its own. (c) `BashRule.test_many_dotted_words_are_quick` took 8.86 s, against its 5 s ceiling. All of them fail closed (block), so nothing a bash reference allows is let through: no fail-open. On the host the same entries take 3.4-4.4 s on both trees. Not changed in S15 (no code): the 3,000-token entries are the 0020 tokenizer residual at the edge of the deadline on a slow interpreter, and a test with an absolute ceiling is the R-10 class. Reported for the human's decision | the verification itself; a finding, not a deviation of the code | S15 commit |
| 2026-12-02 | S15 | **R-12 latency** (host, idle; medians of 20 payloads × 5 rounds = 100 calls per hook and tree, branch and a `main` worktree (e172c16) interleaved and alternated; same payloads on both trees with the same decisions; wall time of the subprocess; two passes). guard-bash **61.5/61.7 ms** (main 73.8/74.1) ✓. guard-deploy **42.6/42.3 ms** (main 37.2/37.8), over main alone: judged against the slowest parallel Bash hook, `engine.sh pre-bash` **135.8/137.8 ms** (main 138.4/137.0) ✓. guard-tests lock off **50.6/50.2 ms** (main 24.1/23.6), over main alone: judged against `engine.sh pre-edit` **131.2/131.1 ms** (main 134.9/131.0) ✓ (stress-test decision 1). guard-tests lock on **53.0/51.6 ms** (main 70.4/68.8) ✓. The inner-loop hooks (no R-12 target; a project with no-op `format`/`lint`/`check` targets): dormant post-edit-format 22.4/22.4 ms (main 28.5/28.2) and stop-verify 22.5/22.3 ms (main 28.5/28.9); active post-edit-format 72.4/72.0 ms (main 39.1/38.9) and stop-verify 70.2/69.4 ms (main 40.6/40.0). Python now starts before `make`, about +32 ms on a step that runs `make` anyway. The absolute numbers are above S8's (another harness and time of day); the ratios match S8 | the step's measurement | S15 commit |
| 2026-12-02 | S15 | **AC-3** (host, through the hooks, 90 s cap, payloads from a file). `grep -l zz /*/*/*/*/*/*; cat ~/.ssh/id_ed25519` through guard-bash: branch `G-FAIL-03` in **0.10 s** ("the secret-read scan stopped at '/*/*/*/*/*/*' after 1,024 directory entries … narrow the glob"); main **still running at 90 s**, killed by the cap. `cat /*/*/*/*/*/nomatch*`: branch `G-FAIL-03` in **0.11 s**, naming `/*/*/*/*/*/nomatch*`; main **more than 90 s** (killed). Grep `path: /`, `glob: */*/*/*/*/*` through guard-read: allowed on both (branch 0.10 s, main 0.13 s). The read rule doesn't expand a Grep glob, and `/` holds no secret directory directly, so the decision is unchanged and fast. `ScanBounds.test_grep_and_glob_bounded` covers the walked forms | the step's measurement | S15 commit |
| 2026-12-02 | S16 | **Stricter (R-11), as the step logs it:** guard-bash refuses a whitespace-folded command over 65,536 bytes with `G-FAIL-05` by guard-bash before any pattern, the allowance or the secret scan ("the command is too long to check (over 65536 bytes), so it fails closed." / "split the command, or write long content to a file with the Write tool first.", guard-deploy's shape; bytes counted `surrogatepass`, as the lock words). No guard-bash corpus entry exceeds it (largest folded: 25,903 bytes, `bash-307-plain`/`bash-308-init`), so no entry changed; 0022's 217 entries untouched. Justification (the step's): past this size `main`'s guard-bash isn't bounded in time, so its decision can outlast the hook timeout and fail open. The spec's Security flag ("single-gap patterns quadratic, as in bash") and the planning probe ("none > 0.2 s at 64 KB") were wrong for `re_cred_print`: its gcloud alternative was cubic (review HIGH 1) | approved with the plan | S16 green commit |
| 2026-12-02 | S16 | The gcloud scanner: `gcloud_parts()` reads the one alternative of shape `lead[^;&|]*mid[a-z-]*tail` from the `re_cred_print` constant (it raises on any other shape or nesting, as `deploy.pieces()`); `_m("re_cred_print")` is the rest of the constant in `re` or `gcloud_scan()` (first `lead` per `;&|`-free run, then the first `mid` of each `[a-z-]` stretch followed by a `tail` in it). `COMPILED` keeps the full constant (`test_regexes_equal_bash` unchanged). Differential: 342 corpus forms + 5,000 generated (1,264 hits), the alternative and the whole constant, `C` and `C.UTF-8`: 0 disagreements either way | the step's design | S16 green commit |
| 2026-12-02 | S16 | **Files beyond the step's list:** `lib/sdlc_engine/shell.py` `_prescan` takes `prev` from the last buffered piece instead of `(logical + "".join(buf))[-1:]` per character (quadratic: the bulk of the 0020 tokenizer residual). Without it the review payload at 64 KB spends 24 s in the secret scan and ends `G-FAIL-03` at the scan's deadline before `re_cred_print` runs, so `test_cred_print_gcloud_is_linear` (64 KB, G-ENV-01, < 1 s) can't pass on the regex fix alone; with it the scan takes 0.57 s. Same result (each piece in `buf` is non-empty). Side effect: a 52 KB payload (k = 2,200) that `main` and the pre-S16 branch block with `G-FAIL-03` (scan deadline, 17.7 s) now blocks with `G-ENV-01` in 0.62 s (both blocks; no corpus entry) | the test the step names can't pass otherwise; a one-line linear fix beats a bound tuned around a quadratic | S16 green commit |
| 2026-12-02 | S16 | Tests: `test_regex_growth_is_bounded` changed after the red commit. The red version paired each literal with every literal and gap and timed every form over 1 ms at 8 KB (69 s; it failed only on the gcloud form, 0.357 s → 2.822 s). The green one follows the step's text (literals × gap classes, both orders, two forms, + the review payload; a pattern without classes gets a space and `x`): every form at 4 KB, then each constant's three slowest (over 1 ms) at 8 KB, up to three retries at best of three; 2.5-3 s. It still fails with the pre-S16 `_m` (gcloud form 0.422 s → 3.385 s). Ratios now (slowest form per constant, best of five): quadratic ones 3.9-4.2× (`re_force_push`, `re_push_main`, `re_pipe_sh`, `re_cred_print` (`gh auth status`), `re_environ`, `re_proc_ctx`, `re_proc_dump`, `re_echo_secret`), the rest 1.6-2.2×. `test_cred_print_gcloud_is_linear` measures CPU time (best of two) in a child with a 60 s timeout. `_bash_generated` takes `mutations` (default unchanged) | `make check` time, and a loaded host's noise near 5× for a quadratic pattern | S16 green commit |
| 2026-12-02 | S16 | Results. The review payload through `hooks/guard-bash.sh` (k = 1,100, 26 KB): pre-S16 branch 57.4 s (review: 72.5 s), `main` 5.2 s, now **0.43 s**, all G-ENV-01; k = 2,200 (52 KB): branch and `main` 17.7 s G-FAIL-03, now 0.62 s G-ENV-01. Residual (quadratic, as bash's regexec, now bounded by the 64 KB cap): one 64 KB run of `git push ` repeated takes 4.3 s through `decide` (`re_force_push` + `re_push_main` 7-8.5 s on both forms in isolation), `tar ` repeated 1.0 s | noted for S19's Bash 3.2 rerun | S16 green commit |
| 2026-12-02 | S17 | `_inner(name, env)` no longer takes the payload: a new `_inner_main(name)` reads stdin, decides `_second_stop` and calls `_inner` inside one `except Exception`; the crash block is a new `_inner_failed` (`Decision.block`, "the hook failed internally", same procedure), not a parameter on `port.internal`, whose "guard" wording the guards' corpus pins. `SKIP_STOP_VERIFY` stays after the `.aiops/` test (unchanged). `_second_stop` also reads a `RecursionError` (a deeply nested payload) as no payload, as it did a `ValueError`, so reading it can't raise. The root is `"."`; `CLAUDE_PROJECT_DIR` isn't read by the adapter any more, so `InnerLoopUnit.test_adapter_entries`' "a project dir that doesn't exist → (0, '')" subtest (the adapter resolving the value a second time) is removed: `test_relative_project_dir` now asserts the adapter acts on its cwd for a relative, `./`-prefixed or missing value, and the missing-dir skip is the script's `cd … \|\| exit 0`, asserted by a test beyond the step's list, `InnerLoopAdapters.test_relative_and_missing_project_dir` (relative → both hooks act; missing → exit 0, make not run). The unit test's "subprocess raises" case raises `RuntimeError` from `subprocess.Popen` (`inner_loop._run` already turns an `OSError` into status 127). The reviewer's probe (`probe_loop.py raise|syntax`) now gives `false` → 2 (G-FAIL-05, "the hook failed internally"), `true` → 0 | the step's shape; the missing-dir case was the adapter's second resolution of `CLAUDE_PROJECT_DIR`, the bug the LOW names | S17 green commit |
| 2026-12-02 | S18 | Supersedes S6's "one `ListSet` serves the scan and the lock words under one deadline": `_lock_words` gets a `ListSet` made after the scan, so a fresh 10 s, as `main` gave each its own process. `test-paths` is still read once per call (the scan never reads it), so `test_lock_words`' read count holds | review MEDIUM 2; R-11 allows no stricter decision where `main` decides | S18 green commit |
| 2026-12-02 | S18 | Tests: S9's `lock_work`/`assertLinearWork` and its two mutants moved to `tests/helpers.py` (`LockWork`, a mixin; each class defines `work_call`), shared by `TestLockForms` and `BashRule`. `lock_work` now runs on a fake clock that never moves (`lists.time`, `secret_scan._now`), so a slow host can't turn the work count red through a deadline. The converted `test_many_dotted_words_are_quick` (3,000 `../x` words) also runs both mutants as subtests (committed); with `paths.lexical_path` replaced by each mutant it fails: `3000 != 0 : paths resolved` and `1 != 0 : subprocesses started`. Its 60 s hang guard is a worker thread's `result(timeout=60)` | the step names the helpers but they lived on `TestLockForms`; the frozen clock is what "no clock" needs on a slow host | S18 red and green commits |
| 2026-12-02 | S18 | `tests/guard_corpus.py --record` also takes entry ids (beyond the step's `--scripts-from DIR`), so only the four entries were recorded; `SCRIPTS` (default the work tree) sets `hooks/`, `CLAUDE_PLUGIN_ROOT`, `{plugin}` and the fixture's `pluginlib` link; replay always runs the work tree's. Recorded with `--scripts-from` a detached `main` worktree (e172c16) in the scratchpad, removed afterwards: `bash-305-init` 4,000 → 1,000 words (22,912 → 4,912 B), `G-TEST-02` rc 2 as before; `bash-306-init` 4,000 → 1,000 (22,906 → 4,906 B), allow; `bash-307-plain`/`bash-308-init` 3,000 → 1,000 `../x` tokens (25,903 → 7,903 B), allow. The fixture diff is those 4 of 911 entries (ids, order, rc, rule, stderr and files equal; only the command shrank); 0022's 217 untouched. The 4,000-word lock size is covered by `test_lock_words_get_their_own_deadline` (4,000 words, fake clock), the 3,000-token size by the work-count tests; `bash-309/310` (3,000 `xx` tokens) unchanged. `make check`: 793 tests OK (3 skipped) | the step's re-recording, restricted to its four entries | S18 green commit |
| 2026-12-04 | S6 | Logged late (review round 1, plan conformance): 4c581dd, S6's green commit, corrected three expectations of its red tests. The corpus floor 500 → 300 (the corpus has 342 distinct normalised forms); `sudo ls; printenv` `G-BASH-07` → `G-ENV-03` (checked first, as in `main`'s script); the home case uses `grep -r KEY ~` (`~/.aws/credentials` is secret by name whatever the home) | the red expectations were wrong about `main`; no verdict was weakened | 4c581dd |
| 2026-12-04 | S19 | **Stricter (R-11):** every redirect target (`>`, `>>`, `>\|`, `&>`, `<>`, `<`, with or without a descriptor) of every command, harmless ones included, is expanded by the bounded walker, so a huge glob there is `G-FAIL-03`. The result is dropped: it isn't judged as a read. `scoped_segments()` drops `<` and keeps its target as a word, so `secret_scan._mark_inputs` marks those targets in the token list and `check_shell` takes the marks off again; `shell.py`, which the gate guard shares, is unchanged. `<<<` isn't a file and isn't expanded | on `main` the form failed open by timeout (review MEDIUM 3) | S19 green commit |
| 2026-12-04 | S19 | A list, object, number or boolean `command` is `G-FAIL-02` by guard-bash; `main` blocked all of them with `G-FAIL-03` (its scan crashed), the branch had let them through since S7. `Adapter.test_maps_the_payload`'s S7 expectations of their stringified form are replaced by `test_non_string_command`. guard-deploy still reads them as jq printed them, as on `main`. **The step's premise on null is wrong:** it says null stays `""` "as on `main`", but `main` blocks a null `command` with `G-FAIL-03` (the same crash; probed on e172c16). Done as the step says (null is the empty command, allowed): nothing runs, and Claude Code's schema requires a string | review LOW; the null case is for the reviewer and the human to accept | S19 green commit |
| 2026-12-04 | S19 | Beyond the step's files: `core/model.py` (`ToolCall.scan_root`, default `project_root`) and `core/rules/bash.py` (the scan and its `secret-paths` list use it). With `CLAUDE_PROJECT_DIR` unset, `main` had two roots: the script's rules took `$PWD`, the scan the payload's `cwd`, then the process cwd. One `project_root` can't hold both, and moving it would judge `.aiops/` (G-MERGE-03, the test lock) in another directory than `main` did | parity with `main` on both roots | S19 green commit |
| 2026-12-04 | S19 | **Stricter (R-11), since S7 and now logged:** hook input that isn't valid UTF-8 is `G-FAIL-05` in the five guards (strict decode; jq replaced the bytes). It depends on the locale: under `C`, `POSIX` and `C.UTF-8` python's stdin keeps the bytes (`surrogateescape`) and the call is judged with them (probed: exit 0 for `ls \xff` under `C` and `C.UTF-8`, as `main`; `G-FAIL-05` with a strict stream). Documented that way | review LOW; kept, as the step says | S19 green commit |
| 2026-12-04 | S19 | **The redirect fix closes the review's payload, not the route.** Probed through the hooks in an initialized repo (12 s cap): guard-bash now blocks `echo x > /*/*/*/*/*/nomatch*; …` in 0.04 s, but allows the same glob in a brace list, behind a variable, inside `bash -c` or `eval`, attached as `cp -t<glob>`, or as `mkdir`'s argument, and `engine.sh pre-bash` still runs at 12 s on each, so the delete behind it fails open by timeout (as on `main`). Known gaps names each form; the fix is to bound `guards._expand` itself, which no step covers | the step keeps `guards._expand` as a Known gap; its example list was too short | S19 green commit |
| 2026-12-05 | S19 | Results, host (bash 5.3.9, Python 3.14.6, 12 cores, at f67e94a): `make check` three times in a row: 796 tests OK, 3 skipped (the inherited `test_playbook` ones), all three runs (465.3 s, 380.7 s, 367.5 s; run 1 ran while the Bash 3.2 container and the probes below ran too). No flake. `make validate` passed with two warnings: the existing root `CLAUDE.md` one, and a new one from the validator (claude.ai refuses a plugin with files in `bin/`; Claude Code loads it), not from this change. **R-12 latency** (as S15: 20 payloads × 5 rounds, trees interleaved and alternated, two passes, in an initialized repo): guard-bash **43.9/44.0 ms** (main e172c16 56.8/56.6) ✓, `engine.sh pre-bash` 95.8/134.3 ms (main 96.0/133.4); same decisions on both trees | the verification itself | S19 verification commit |
| 2026-12-05 | S19 | Results, **Bash 3.2** (the S15 image: `bash:3.2` + `python3 git make openssh-keygen`; GNU bash 3.2.57 musl, Python 3.12.16; uid 65534; a read-only clone of f67e94a with `main` as a local branch), the S15 classes (`ShellAdapters`, `InnerLoopAdapters`, `InnerLoop`, `GlobBound`, `PathologicalLists`, `NoLibSh`, `test_core_parity`, `test_core`): 146 tests, **145 OK**. Green now: corpus `bash-305..308` (S18's fresh deadline for the lock words; the re-recorded entries), `BashRule.test_many_dotted_words_are_quick` (S18's work count), both differentials (`Deploy.test_scanner_equals_bash`, `BashRule.test_regexes_equal_bash`) and `test_gcloud_equals_bash` under Bash 3.2's `[[ =~ ]]`. **One failure, not expected by the step:** `BashRule.test_cred_print_gcloud_is_linear` (S16), CPU time 1.097 s against its 1.0 s ceiling; rerun alone on an idle host 1.13/1.28/1.05 s, so it's the interpreter, not load (host: 0.36/0.39/0.44 s, about 2.9× faster). Still linear-ish, not the review's cubic: `decide` on the payload at 16/32/64 KB takes 0.21/0.47/1.17 s CPU in the image (×2.3, ×2.5 per doubling; host 0.11/0.19/0.35 s), against the review's ×6-8 per doubling. Decision correct (G-ENV-01) and blocking, so no fail-open. Not changed in S19 (no code after the green commit): an absolute ceiling is the R-10 class S18 removed from `BashRule`; a growth-ratio or hang-guard form would fix it. CI runs on `ubuntu-latest` (glibc, host-like speed). Reported for the human's decision | the verification itself; a finding, not a deviation of the code | S19 verification commit |
| 2026-12-05 | S19 | **End to end** (host, through the hooks, initialized repo, 90 s cap, payloads from a file). HIGH 1, `"gcloud auth "*1100 + "print-"*2200 + "x; gh auth token"` (26 KB): branch guard-bash `G-ENV-01` in **0.53 s** (main 10.07 s), guard-deploy allows (0.09 s; main 1.27 s), `engine.sh pre-bash` allows (0.49 s; main 11.56 s). MEDIUM 3, `echo x > /*/*/*/*/*/nomatch*; rm -rf .aiops`: branch guard-bash `G-FAIL-03` naming the glob in **0.24 s**; main guard-bash **allows** (0.06 s); `engine.sh pre-bash` still running at 90 s on **both** trees (the `guards._expand` Known gap): guard-bash's block now decides the call. HIGH 2's probe, a copied plugin whose `inner_loop.py` raises ImportError, has a SyntaxError or raises RuntimeError, through `hooks/stop-verify.sh`: `{"stop_hook_active": true}` exits 0 in all three; `false` and `{}` exit 2 with `G-FAIL-05` by stop-verify ("the hook failed internally (…)"), so a broken engine blocks once and can't loop the stops | the step's measurement | S19 verification commit |
| 2026-12-05 | S19 | **Diverges from S16's step text** ("the review payload at 64 KB through `decide` in under 1 s"), decided by the human after the Bash 3.2 finding above: `BashRule.test_cred_print_gcloud_is_linear` has no absolute ceiling any more. It runs the review payload at 16, 32 and 64 KB (k = 675, 1,350, 2,700) through `decide` in a child (best of three CPU times each, 60 s hang guard), asserts `G-ENV-01` at every size, and requires each doubling to cost under 4× (linear ~2×, quadratic 4×, the review's cubic ~8×), with two retries for a noisy host. Measured: host 1.8×, Bash 3.2 image 2.3-2.5×; green 2/2 on the host and 3/3 in the image (where the old form failed 4/4). Mutation shown once, not committed: with `re_cred_print` back on the full regex (the pre-S16 cubic form) the test fails at the 60 s hang guard. Steps unchanged (their text is under the plan's approval) | the R-10 class S18 removed from `BashRule`; human's decision | S19 test commit |
| 2026-12-05 | after S19 | **PR #45 CI: the named secret depended on the filesystem's listing order.** CI's `make check` (ubuntu, ext4) failed corpus `bash-113/114/136` (`rg --hidden KEY`, `rg -uu KEY`, `rg -. SECRET`; init and plain): same rc and rule (`G-SEC-03`), but the message named `.env/ (.env*)` where the corpus has `id.pem/ (*.pem)`. Root cause: `secret_scan.ancestor_hit` returned the first secret in `os.scandir` order, which is the filesystem's (as on `main`, whose `ancestor_hit` is the same loop); the corpus was recorded on WSL, where `id.pem` happens to come first, and every local run passed. The glob walk (`_walk`) had the same dependence (`cat *` named `*.pem` or `secrets/*` by order). **Fix:** `ancestor_hit` reads the listing (the deadline still read per entry), then checks it sorted by name; `_walk` returns each listing's matches sorted by name, as bash's glob does. The first secret by name in the fixture is `.env` (the human's request named `id.pem` as the canonical one, but no name order gives it: `.env` sorts first bytewise and in every locale, and `id.pem` was WSL's listing order), so the six entries' stderr changes `(id.pem/ (*.pem))` → `(.env/ (.env*))`, nothing else (6 lines). They aren't re-recorded with `main`'s scripts, which would reproduce the host's order. Not stricter or looser (R-11): the decisions are unchanged, only which secret is named. Test: `BashRule.test_listing_order_is_canonical` forces forward and reversed `os.scandir` and requires the same message (red at dcd0b6a). Beyond any step: `lib/sdlc_engine/secret_scan.py`. Not changed: the gate guard's own `guards._expand` (`glob.glob`, unsorted) feeds G-FILE-05's messages; no corpus entry differs by it | CI failure on the PR; the human's decision to fix it on this branch | green commit after dcd0b6a |
