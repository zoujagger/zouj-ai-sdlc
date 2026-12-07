---
id: 0025
title: Bounded guard expansion and parsing, canonical order, test hygiene
status: Approved
spec: ./spec.md
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-07T16:42:52Z
approved-via: cli
approved-sha256: 6986a8ff6b09e1dc6fd15981212c87c494ee23b6ba447cec18ee18336ba0bc65
---

# Plan: Bounded guard expansion and parsing, canonical order, test hygiene

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
The two input bounds come first: they're the smallest change, and they bound everything later steps measure. Then the
riskiest step, the gate guard's expansion and its single deadline, which every later bound reuses. Then the listings
and the git lookup, the guard-read cap, test hygiene, docs, the release and the verification:
1. **S1 (R-2): the raw cap.** One constant and one check in each hook: guard-bash (`core/rules/bash.py:219-228`,
   before `forms`) and `engine.sh pre-bash` (`guards.check_bash`, `guards.py:989`, first line). Two of
   `test_command_bound`'s "at the bound" cases are over the raw cap, so their decisions change. They're logged as
   stricter.
2. **S2 (R-3, R-6): the linear `_prescan`.** The 0.4.0 function is copied into the tests and serves as the oracle.
   The new pass must give exactly the same output on the corpus and on generated heredoc shapes, and its growth tests
   (tokenize and `check_bash`, 16/32/64 KB) compare time ratios per doubling, never absolute times. It comes before
   S3 so the growth test of `check_bash` measures the parse alone, before any walk changes.
3. **S3 (R-1): one deadline and a bounded `_expand`.** A context variable holds the deadline
   (`secret_scan._now() + SCAN_SECONDS`), set at `check_bash`'s entry and reset in `finally`. `ScanBounded` is caught
   there and rendered as `G-FAIL-03`. `guards._expand`'s `glob.glob` (`:1088`) is replaced by `secret_scan._walk`
   (`secret_scan.py:125`), already proven equal to `glob.glob` by `ScanBounds.test_walker_equals_glob`
   (`tests/test_core.py:663`). This one change covers the six Known-gaps forms (spec, Architecture). The step also
   checks them end to end through `hooks/engine.sh pre-bash`.
4. **S4 (R-1, the flag): the protected listings and the git lookup.** `_protected_files_under` (`:1927`) and
   `_find_hits_aiops`'s `rglob` (`:1118`) move onto one bounded tree walk (`LIST_ENTRIES` = 65,536, the deadline per
   entry). Running out blocks; today the walk stops silently after 2,000 directories. `_contains_protected`'s
   `git ls-files` (`:2018`) runs once per segment for all its targets, with the time left as its timeout, and a timeout
   blocks. The 0.4.0 `_protected_files_under` is copied into the tests and serves as the oracle.
5. **S5 (R-4, R-5): `ancestor_hit`'s entry cap** and the listing-order cases (Grep, Glob, the gate guard's
   `G-FILE-05`).
6. **S6 (R-7): test hygiene.** Delete the always-skipped test and its helpers, drop the 0.5 s ceiling, and make
   Playbook's "run once" test exist only where it runs. A `Hygiene` test makes each of these red first.
7. **S7 (R-8, R-9 docs):** everyday commands through all three Bash hooks, the corpus replay, and the docs
   (architecture, enforcement, `defaults/rules`, `rules.md`) with their docs test.
8. **S8 (R-9): release 0.4.1.**
9. **S9:** verification: `make check` three times, `make validate`, latency against `main`, the Known-gaps forms
   through the hooks with timings, and the Bash 3.2 image if docker is available.

Each TDD step is two commits, as in 0023 and 0024: a tests-only red commit (`test(guards): … (0025 Sn, red)`), then
the change, whose body carries `Red: <sha> (<the failure>)` and `Green: make check OK (<n> tests)`.

**Code reused, not changed:** `secret_scan._walk` (`:125-170`, returns `glob.glob`'s result in name order, budget
and deadline per entry), `secret_scan._check_time` (`:95`), `errors.ScanBounded` (`core/errors.py:29`),
`core.model.short` (`core/model.py:81`), `guards._block` (`guards.py:49`), `core/rules/bash.py` `_blen` (`:186`),
`tests/helpers.py` `LockWork.fake_clock` (`:256`, patches `secret_scan._now`), `tests/test_core.py` `_CountingScandir`
(`:603`), the `Listing` reversal helper of `test_listing_order_is_canonical` (`:2354`), `PluginCopyCase.run_bounded`
(`tests/test_shell_hooks.py:1141`), `scripts/scaffold-history.py`.

**Facts checked while planning:**
- `strip_heredocs` (`shell.py:121`) has the same M×L loop but no caller. It's left alone, outside R-3.
- `machine.git` (`machine.py:52`) returns `None` on a timeout. It's used by about 20 callers, so S4 doesn't change it
  and adds a bounded lookup in `guards` instead.
- `.claude-plugin/marketplace.json` has no `version` field. Only `plugin.json` holds one.
- `sdlc init` writes the scaffold's `ZOUJ_SDLC_REF` from `plugin.json`, so no template changes.
- `git log v0.4.0..HEAD -- templates/scaffold templates/stacks` is empty, so the `0.4.1` history entry equals 0.4.0's.
- No corpus entry holds a `G-FAIL-03` bound message or a command over 19,903 bytes, so neither the procedure change
  nor the raw cap touches the corpus.
- The gate guard has no corpus entries (the corpus covers the five guard scripts). Its decisions are pinned by
  `tests/test_guards.py` (127 tests) and S7's everyday-commands test.

**Fixture lesson (CLAUDE.md Lessons):** the payloads that name `rm -rf .aiops`, `.git` or lock paths live in test files
written with the Edit and Write tools, never in a heredoc or `echo … |` on the command line. The S9 probes read their
payloads from files in the scratchpad.

**Stress-test decisions (zoujagger, 2026-12-07):**
1. **Archive members and `_incoming_git` stay out of 0025.** `tarfile.getmembers` on a `tar -x` archive
   (`guards.py:1276`, unbounded) and `_incoming_git`'s git calls (`machine.git`'s 10 s each, a timeout read as no
   answer) can still outlast the hook timeout. S7 lists both in `docs/architecture.md` Known gaps for the next
   hardening intent.
2. **Fixed constants, no per-repo override.** 1,024 entries per glob, 65,536 per walk or listing, 65,536 raw bytes
   and 5 s per pre-bash call are constants. A false block in a real repo is fixed in a 0.4.2 (a constant change or a
   revert), never by a config key in 0.4.1.
3. **S6 as planned.** R-7's two tests, Playbook's three "run once" skips and the `Hygiene` class. The other
   absolute-time assertions stay as they are (`Round2Timing`'s 0.2 s, `test_guards.py:1304`/`:1309`/`:1798`,
   `test_shell_hooks.py:220`, `test_core.py:258-371`, `test_stacks.py:503`): a follow-up, named in S9's report.

## Steps
- [x] **S1**: Cap the raw command at 65,536 bytes in guard-bash and in `engine.sh pre-bash`, before any tokenizing.
  - Files:
    - `lib/sdlc_engine/core/rules/bash.py` (modify): in `decide` (`:219`), before `forms` (`:223`), check
      `_blen(call.content) > MAX_BYTES` and return the existing G-FAIL-05 message (`:225-228`), unchanged. The
      folded check (`:224`) stays. A comment on `MAX_BYTES` (`:122`) says it applies to the raw command and to the
      folded one.
    - `lib/sdlc_engine/guards.py` (modify): a module constant `MAX_COMMAND_BYTES = 65536` (the same bound) and, as
      `check_bash`'s first statement after reading `cmd` (`:990`), the cap, rendered with `_block`. It runs before
      `_scaffold_elsewhere`, the regexes and `tokenize`, in every repo:
      ```python
      if isinstance(cmd, str) and len(cmd.encode("utf-8", "surrogatepass")) > MAX_COMMAND_BYTES:
          return _block("G-FAIL-05", f"the command is too long to check (over {MAX_COMMAND_BYTES} bytes), so it "
                        "fails closed.", "split the command, or write long content to a file with the Write tool first.")
      ```
    - `tests/test_core.py` (modify) `BashRule.test_command_bound` (`:2412`): two `at` cases move to `over`:
      `"echo" + " \t" * 40000 + "x"` (80,005 bytes raw) and `"echo " + "a" * 65531 + "\n" * 9` (65,545 bytes raw).
      Two new `over` cases: `"echo x" + "\n" * 70000 + "y"` (a long run of newlines, 7 bytes folded) and the same
      with `<<E` markers. `"rm -rf / ; echo " + "a" * 65520` (65,536 bytes) stays at the bound. The docstring names
      0025 R-2.
    - `tests/test_guards.py` (modify) new class `CommandBound(RepoCase)`: `test_raw_cap_initialized` and
      `test_raw_cap_uninitialized` (`.aiops/` removed). Each sends the newline run, a 65,537-byte `é` command and a
      65,536-byte command through `self.hook("pre-bash", …)`. The first two get exit 2 with the G-FAIL-05 line
      naming `65536 bytes`. The third is decided as before. A `mock.patch` on `guards.tokenize` raising proves the cap
      comes first (in-process `guards.check_bash`).
  - Test first: all of them fail on today's code. The newline run and the raw-only cases are allowed by guard-bash
    (`None != 'G-FAIL-05'`) and by pre-bash (exit 0), and pre-bash tokenizes them.
  - Covers: AC-2
- [x] **S2**: Make the heredoc pre-pass linear.
  - Files:
    - `tests/prescan_oracle.py` (create): 0.4.0's `shell._prescan` copied verbatim (`shell.py:147-226`, with
      `_heredoc_marks` imported from `sdlc_engine.shell`), named `old_prescan`, with a docstring saying it's the oracle
      for 0025 R-6 and must not change.
    - `tests/test_core.py` (modify) new class `Prescan(unittest.TestCase)`:
      - `test_equals_the_old_prescan`: `shell._prescan(c, comments)` equals `old_prescan(c, comments)` for both
        `comments` values on:
        - every `command` string in the corpus;
        - every command literal in `tests/test_guards.py`'s tokenizer classes (`TokenizerKeywords`,
          `TokenizerRound5`, `TokenizerRecheck`, `ReviewRound6`, `CommentsWhenLocked`), collected by `ast` from the
          file, not by running it;
        - 5,000 generated shapes (`random.Random(25025)`). They combine 1 to 4 markers (`<<E`, `<<-E`, `<<'E'`,
          `<<"E"`, `<<\E`, two on one line, a marker inside `'…'`, `"…"`, `$'…'` or after `#`) with bodies whose
          lines include the delimiter (exact, indented, with a trailing space, missing), a lone `\`, a line ending in
          `\`, `\\` or `\\\`, quotes and `#`.
      - `test_tokenize_growth_is_linear`: three shapes at 16, 32 and 64 KB (marker count = line count = n):
        `"cat " + " ".join(f"<<E{i}" for i in range(n)) + "\n" + "x\n" * n` (many markers, then many lines),
        `"cat <<E\n" * n` (one unmatched marker per line) and `"echo a" + "\n" * n + "b"` (a long run of newlines).
        It runs `shell.tokenize` in a child (`sys.executable -I -c`), best of three CPU times (`time.process_time`)
        per size, with a 60 s hang guard and two retries. Each doubling must cost under 3× (linear ≈2×,
        quadratic ≈4×). No absolute time is asserted.
      - `test_check_bash_growth_is_linear`: the same shapes and sizes (64 KB = 65,000 bytes, under S1's cap) through
        `guards.check_bash` in the child, in a throwaway initialized repo and in an uninitialized one. The same ratio
        rule and the same decision at every size.
    - `lib/sdlc_engine/shell.py` (modify) `_prescan` (`:147`): the body skip (`:212-223`) finds a delimiter through
      an index built lazily once per call, not by rescanning the remaining lines for each marker. Sketch:
      ```python
      class _Bodies:
          """Where each heredoc body ends, found in O(log n) per marker. Quoted bodies compare each line's
          stripped text. Unquoted ones compare continuation-joined chains: the joins follow the old loop's rule
          (`endswith('\\') and not endswith('\\\\')` on the joined text). Chains are cut once from line 0, and a
          start inside a chain is joined from there and memoized."""
          def __init__(self, lines): ...
          def end(self, start, delim, quoted):
              """The index after the delimiter line or chain at or after `start`, else None (read on: fail closed)."""
      ```
      Each logical line's markers then do `i = bodies.end(i, delim, quoted) or i`. The comment pass, quotes and
      `_heredoc_marks` are unchanged, and `tokenize` (`:327`) still runs it twice.
  - Test first: `test_tokenize_growth_is_linear` fails on the two marker shapes (≈4× per doubling, or the 60 s hang
    guard at 64 KB: 7.0 s at 45 KB today). `test_check_bash_growth_is_linear` fails the same way.
    `test_equals_the_old_prescan` passes at red (oracle against itself), which shows the generator and the harvest
    work.
  - Covers: AC-2
- [x] **S3**: Give `engine.sh pre-bash` one deadline and expand its globs on the bounded walker, in name order.
  - Files:
    - `lib/sdlc_engine/secret_scan.py` (modify): new constants `LIST_ENTRIES = 65536` and
      `LIST_LIMIT = "65,536 directory entries"` next to `SCAN_ENTRIES` (`:52`), used from S4 on. `BOUNDED_PROCEDURE`
      (`:329`) becomes: "narrow the glob or the search path (a glob is walked for at most 1,024 directory entries
      and a listing for at most 65,536, within 5 s per call), or name the files." It keeps "narrow the glob", which
      `GlobBound` and `Docs` check.
    - `lib/sdlc_engine/guards.py` (modify):
      - a module context variable `_DEADLINE = contextvars.ContextVar("zouj_sdlc_deadline", default=None)` and a
        helper `_deadline()` that returns it;
      - in `check_bash` (`:989`), after S1's cap, the body is wrapped:
        ```python
        token = _DEADLINE.set(secret_scan._now() + secret_scan.SCAN_SECONDS)  # pre-bash's own 5 s (R-1)
        try:
            return _check_bash(data, cmd)  # today's body, unchanged
        except errors.ScanBounded as e:
            return _block("G-FAIL-03", f"the gate guard stopped at '{short(e.word)}' after {e.limit} (its glob "
                          "expansion, protected-file listings and git lookups are bounded), so it fails closed.",
                          secret_scan.BOUNDED_PROCEDURE)
        finally:
            _DEADLINE.reset(token)
        ```
        `secret_scan._now` is looked up at call time, so `LockWork.fake_clock` moves it.
      - `_expand` (`:1071`): `glob.glob(pattern) or [t]` (`:1088`) becomes
        `secret_scan._walk(pattern, secret_scan.SCAN_ENTRIES, _deadline(), word=target) or [t]`. `target` is the
        word as the engine read it, after variable substitution and before braces. Each brace alternative is its
        own walk with its own 1,024 entries, as `glob.glob` was called once per alternative. The `glob` import goes
        if nothing else uses it.
    - `tests/test_guards.py` (modify) new class `ExpansionBound(RepoCase)`, in-process `guards.check_bash`:
      - `test_huge_glob_blocks`, in an initialized repo (state 4) and an uninitialized one. `big/` holds 1,100
        directories, and `rm -rf big/*/x; rm -rf .aiops`, `d=big; rm $d/*/x`, `rm {big,x}/*/x`,
        `bash -c 'rm big/*/x'`, `eval 'rm big/*/x'`, `cp -tbig/*/x f`, `mkdir big/*/x` and `echo x > big/*/x` each
        get G-FAIL-03 naming the glob and `1,024 directory entries`, with the procedure.
      - `test_deadline_is_shared`: with `LockWork.fake_clock` advancing 0.01 s per `os.scandir` entry on a
        600-entry tree, `rm a/*/x; bash -c 'rm b/*/x'` passes 5 s inside the nested reading and blocks with
        `after 5 s`.
      - `test_deadline_is_reset`: `guards._DEADLINE.get()` is `None` after a call that blocked and after one that
        allowed.
      - `test_expansion_in_name_order`: `_expand("d/*", root)` on a tree created in reverse order, with `os.scandir`
        reversed, returns name order.
    - `tests/test_shell_hooks.py` (modify) new class `EngineBounds(GlobBound)`: the six Known-gaps forms of AC-1
      (`rm /{*,x}/*/*/*`, `d=/; rm $d*/*/*`, `bash -c 'rm /*/*/*'`, `cp -t/*/*/* f`, `mkdir /*/*/*/x`,
      `echo x > /*/*/*`, each followed by `; rm -rf .aiops`) run through `hooks/engine.sh pre-bash` via
      `run_bounded` (timeout 30 s, half the 60 s hook timeout: the AC's margin, not a speed ceiling), in an
      initialized and an uninitialized repo. Each must return, exit 2 and name `G-FAIL-03` and the glob.
      `GlobBound`'s own tests are set to `None` there, as `BashBounds` does (`:1231`).
  - Test first: in-process, every form is decided today with no G-FAIL-03 (`rm -rf .aiops` gives G-ART-05 in the
    initialized repo; the uninitialized repo allows), and `_DEADLINE` doesn't exist. Through `engine.sh`, the `/`
    forms are still running at 30 s (`run_bounded` returns `None`).
  - Covers: AC-1
- [x] **S4**: Bound the protected-file listings and run `git ls-files` under the deadline, once per segment.
  - Files:
    - `tests/protected_oracle.py` (create): 0.4.0's `guards._protected_files_under` (`guards.py:1927-1952`) copied
      verbatim as `old_protected_files_under`, the oracle.
    - `lib/sdlc_engine/secret_scan.py` (modify): `_tree(base, budget, deadline, word)`, a bounded top-down walk that
      yields `(relpath, is_dir)` the way `os.walk(base)` sees entries: symlinked directories are listed but not
      entered, unreadable directories are skipped, and each directory is listed in name order. Every entry counts
      against `budget` after the deadline is read, and past either limit it raises `ScanBounded(word, LIST_LIMIT)`
      or `ScanBounded(word, TIME_LIMIT)`.
    - `lib/sdlc_engine/guards.py` (modify):
      - `_protected_files_under` (`:1927`). Per protected glob under `rel`:
        - a literal glob: `os.path.lexists`, as `glob` does;
        - a glob with magic: `_walk(root/g, LIST_ENTRIES, _deadline(), word=g)` (`glob`'s per-segment semantics),
          plus, when its literal prefix is a directory, one `_tree` walk of that prefix that adds every file
          matching `glob_hit` (today's `os.walk` part, with no 2,000-directory cut);
        - a glob holding `**` is also matched on that walk with each `**/` removed, so `a/**/b` still names `a/b`
          as `glob(recursive=True)` did.

        The result is unchanged: `sorted(found)`.
      - `_find_hits_aiops`: `[aiops] + list(aiops.rglob("*"))` (`:1118`) becomes `[aiops]` plus the `_tree` walk of
        `.aiops` (65,536 entries, the deadline). `rglob` follows no symlinked directory, and neither does `_tree`.
      - `_git_bounded(root, *args)`: `subprocess.run([machine.GIT, …], timeout=left)`, where `left` is the time to
        the deadline (10 s with no deadline, as `machine.git`). It raises `ScanBounded(word, TIME_LIMIT)` on
        `TimeoutExpired` or if the deadline has already passed, and returns `None` on any other failure (not a git
        repo: today's meaning). `_protected_files_under`'s `ls-files` (`:1949`) uses it.
      - `_contains_protected(root, target, cwd, tracked=None)` (`:1992`): the target is resolved as today. With
        `tracked` given, it reads the files under `rel` from that map, else it does one `_git_bounded` lookup. The
        delete loop (`:2182`) first expands the segment's targets, then `_tracked_under(root, rels)` runs
        `git ls-files -z --` over every directory target's `rel` in chunks of 256 pathspecs (one call for an
        everyday command). The files are attributed to each `rel` by prefix with `bisect` on git's sorted output, so
        each target sees the same files, in the same order, as its own call gave. A `rel` holding pathspec magic
        (`*?[`, a leading `:`) is looked up alone, as today. The messages don't change.
    - `tests/test_guards.py` (modify) new class `ListingBound(ProtectedTree)`:
      - `test_equals_the_old_listing`: `_protected_files_under` equals `old_protected_files_under` for `rel` in
        `("", ".", ".github", "docs", "zz")`. The fixture tree has a `.git` of 3,000 entries, a project list holding
        `governance/*`, `a/**/b`, `x/*/y*` and `*.lock`, with matching hidden and nested files, a symlinked
        directory and an unreadable one.
      - `test_listing_cap`: with `secret_scan.LIST_ENTRIES` patched to 500 and a 600-entry `.git/objects`,
        `find . -name '*.pyc' -delete` blocks with G-FAIL-03 naming `.git/*` and the limit. With the real 65,536 it
        is allowed. The same for a find filtered on `.aiops`.
      - `test_one_git_lookup_per_segment`: `rm -rf build/*` over 300 tracked build directories starts one
        `git ls-files` (counted by wrapping `subprocess.run`) and gives the message of today's per-target loop. The
        expected message is computed with `old_protected_files_under`'s sibling, the 0.4.0 `_contains_protected`
        loop, copied into `tests/protected_oracle.py`.
      - `test_git_timeout_blocks`: `subprocess.run` raising `TimeoutExpired` for `ls-files` turns
        `rm -rf docs` (a tracked protected file inside) into G-FAIL-03 naming `docs` and `5 s`. Today it's allowed.
        A non-zero exit (outside any git repo) is still "nothing tracked".
    - `tests/test_guards.py` (unchanged, must stay green): `ProtectedTree.test_allows_ordinary_deletes`
      (`:1300-1309`) and `Round2Timing` (`:1785`).
  - Test first: `test_listing_cap` and `test_git_timeout_blocks` are allowed today. `test_one_git_lookup_per_segment`
    counts 300 calls. `test_equals_the_old_listing` passes at red (oracle against itself).
  - Covers: AC-1, AC-4
- [x] **S5**: Cap `ancestor_hit`'s listing by entries, and pin listing order for Grep, Glob and `G-FILE-05`.
  - Files:
    - `lib/sdlc_engine/secret_scan.py` (modify) `ancestor_hit` (`:100`): a counter over every entry the listing
      yields (before the `is_dir` filter). Past `LIST_ENTRIES` it raises `ScanBounded(word or path, LIST_LIMIT)`.
      The limit text is built from the constant at raise time, so a patched constant names itself. The deadline
      still applies per entry, and the name-order check is unchanged. The docstring says "code point order" (no
      "bytes"), and so does the module docstring (`:6-11`), which also names the new cap.
    - `tests/test_core.py` (modify):
      - `ScanBounds.test_listing_entry_cap`: with `LIST_ENTRIES` patched to 100 and a directory outside the repo
        holding 101 entries, a Grep and a Glob on it through `port.decide` (guard-read) block with G-FAIL-03 naming
        the path and `100 directory entries`. With 100 entries they're allowed. A 65,537-entry fake listing (a
        `scandir` stub yielding fake entries, no files created) with the real constant gives `65,536 directory
        entries`.
      - `BashRule.test_listing_order_is_canonical` (`:2342`): the docstring says code point order (not "bytes").
        New cases:
        - a guard-read Grep and a Glob on a directory outside the repo holding `.aws/` and `.ssh/` name `.aws/` in
          both orders;
        - the gate guard: `rm -rf b*` in a state-4 repo whose project protected-paths list `b1/p` and `b2/p` gives
          the same G-FILE-05 message (`'b1' contains a protected path (b1/p)`) in both orders. `os.scandir` is
          patched globally there, since `glob` and `_walk` both call it.
  - Test first: `test_listing_entry_cap` is allowed today. The Grep and Glob order cases pass already (PR #45 sorts),
    and the G-FILE-05 case passes since S3. Both are regression pins, listed so AC-3 and R-5 have their tests.
  - Covers: AC-3, AC-1
- [x] **S6**: Make every test run and check something on every host.
  - Files:
    - `tests/test_core.py` (modify):
      - delete `BashRule.test_constants_are_the_scripts_values` (`:1842-1848`), `_script_definitions` (`:1782`),
        `_script_text` (`:1767`) and `BASH_SH` (`:1659`). Nothing else uses them (checked: `grep -n` in `tests/`).
        `BASH_NAMES`' order stays checked by `test_regexes_equal_bash`, which iterates it.
      - `test_regex_growth_is_bounded` (`:2244`): drop the 0.5 s ceiling. The retry condition becomes
        `5 * max(d4, 0.001) < d8` (`:2281`), and the failure condition `d8 > 5 * max(d4, 0.001)` (`:2285`). The
        docstring drops "and under 0.5 s".
      - new class `Hygiene(unittest.TestCase)`:
        - `test_no_unconditional_skip`: every `skipTest(`, `skipIf(` and `skipUnless(` in `tests/*.py` (found by
          `ast`) has a condition from an allow-list: no `/proc`, root, `make` missing, not a git checkout with main.
          The test lists the ones it accepts.
        - `test_no_absolute_ceiling_in_growth_tests`: the source of `test_regex_growth_is_bounded` (by `inspect`)
          holds no `0.5`.
    - `tests/test_playbook.py` (modify): `Playbook.test_detection_changes_only_the_makefile` (`:123`) loses its
      `skipTest("run once, on the full scaffold")` (`:127-128`). `CoreWalk` (`:383`), `CommandWalk` (`:389`) and
      `Mutation` (`:434`) set `test_detection_changes_only_the_makefile = None`, as `Mutation` already does for its
      walks (`:438`), so the test is collected once, where it runs.
  - Test first: `Hygiene.test_no_unconditional_skip` fails on the `"no guard-bash.sh …"` skip and on Playbook's
    `"run once …"` skip. `test_no_absolute_ceiling_in_growth_tests` fails on `0.5`.
  - Covers: AC-5
- [x] **S7**: Pin the everyday commands and the corpus, and say in the docs what the bounds now cover.
  - Files:
    - `tests/test_guards.py` (modify) new class `EverydayCommands(RepoCase)`: `rm -rf build/*` (build holds 200
      entries), `ls src/**/*.py`, `mkdir -p a/b`, `cat <<EOF > notes.txt` / `hello` / `EOF` and `git add -A`. They
      run through `self.hook("pre-bash", …)` in a state-4 repo and in an uninitialized one, and through
      `port.decide` for guard-bash and guard-deploy. Each exits 0 with empty stderr.
    - `tests/test_cli.py` (modify):
      - `Docs.test_docs_describe_0023` (`:1342`): drop the assertions on the two Known gaps this intent closes
        (`guards._expand`, `_protected_files_under` and the glob-expansion gap's `fail-open`/`brace`/`bash -c`
        pieces, `:1355` and `:1412-1414`). Keep the rest.
      - new `Docs.test_docs_describe_0025`:
        - the architecture "Bounded." bullet names `raw`, `65,536`, `linear`, `_walk`, `65,536 directory entries`,
          `git ls-files` and `ancestor_hit`;
        - Known gaps no longer holds `**The engine's own glob expansion**` or `guards._expand`, and its parsing
          entry (if kept) names only the regexes' residual, with no `tokenizer` and no `_prescan`;
        - Known gaps names `getmembers` and `_incoming_git` (stress-test decision 1);
        - `rules.md` G-FAIL-03 names `gate guard`, `65,536` and `git`, and G-FAIL-05 names `engine.sh pre-bash`
          and `raw`;
        - the `defaults/rules` G-FAIL-03 line names `glob` and `listing`;
        - `docs/enforcement.md` no longer lists the engine's expansion or the tokenizer as "Not covered".
    - `docs/architecture.md` (modify):
      - the "Bounded." bullet (`:63-83`): the raw cap in both Bash hooks, before any tokenizing; the linear heredoc
        pre-pass; the gate guard's expansion on `_walk` (1,024 entries per glob, name order); the protected-file
        walks, `.aiops` walk and `ancestor_hit` at 65,536 entries; one 5 s deadline per pre-bash call, git lookups
        included (a timeout blocks). "The shell tokenizer reads the raw command, which the cap doesn't bound" goes.
      - Known gaps intro (`:148-151`): the 0023 count.
      - Delete "The engine's own glob expansion" (`:197-205`).
      - Reduce "guard-bash's quadratic parsing" (`:206-…`) to what stays open: the regexes are quadratic within the
        65,536-byte cap, and so are `engine.sh pre-bash`'s own regexes.
      - Add a Known gaps entry, "Archive members and incoming git" (stress-test decision 1): `tarfile.getmembers`
        on a `tar -x` archive (`guards.py:1276`) is unbounded, and `_incoming_git`'s git calls wait 10 s each and
        read a timeout as no answer, outside the pre-bash deadline. For the next hardening intent.
      - The threat-model row "The engine can't start" and the "Fail closed" line are unchanged.
    - `docs/enforcement.md` (modify) (`:29-37`): the bounds as above. The "Not covered" list drops the tokenizer
      and the engine's expansion, and keeps the regexes' residual.
    - `defaults/rules` (modify) `:94`: `G-FAIL-03 safety every-repo the secret-read scan failed, or a glob or listing the engine bounds hit its limit (redirect targets too), so it fails closed`.
    - `defaults/rules.md` (modify):
      - G-FAIL-03 (`:261-270`) adds the gate guard: its glob expansion (1,024 entries per glob, the same walk), the
        protected-file and `.aiops` walks and the listings of a recursive read, Grep or Glob (65,536 entries), one
        5 s per `engine.sh pre-bash` call with git lookups included. A timeout blocks.
      - G-FAIL-05 (`:285`) adds `a command over 65536 bytes as received, before any parsing, in guard-bash and engine.sh pre-bash`.
  - Test first: `test_docs_describe_0025` fails on the current docs. `EverydayCommands` passes at red and is the
    regression pin.
  - Covers: AC-4, AC-5
- [x] **S8**: Release 0.4.1.
  - Files:
    - `tests/test_shell_hooks.py` (modify) `ShellHooks.test_version_matches_changelog` (`:609`): `"0.4.1"` (comment:
      0025, bounds hardening, a patch release).
    - `tests/test_cli.py` (modify) `Docs.test_changelog_has_the_release` (`:1421`):
      - `version == "0.4.1"`;
      - the newest section names `.aiops/0025-guard-bounds-hardening/`, `G-FAIL-03`, `G-FAIL-05`, `65,536`,
        `1,024`, `5 s`, `folded` (the 0.4.0 cap's scope) and `no interface change`;
      - the 0.4.0 checks (0022, 0023, 0024, `### Upgrading from 0.3.0`, `jq`, `python3 >= 3.9`, `G-FAIL-04`,
        `name order`) move to an explicit `## [0.4.0]` slice;
      - `assertNotIn("v0.4.0", readme)`;
      - `stable within 0.4.x` unchanged.
    - `.claude-plugin/plugin.json` (modify): `version` `0.4.1`.
    - `CHANGELOG.md` (modify): `## [0.4.1] - <merge date>` above `[0.4.0]`. Its lead says it's a security and DoS
      hardening patch with no CLI, hook or config interface change. `### Changed` holds the raw cap (G-FAIL-05,
      both hooks; the 0.4.0 cap at `:24`, `:53`, `:89` bounded the folded command only), the linear pre-pass, the
      gate guard's bounded expansion and listings (G-FAIL-03, in every repo), the git lookup timeout (a fail-open
      fixed), `ancestor_hit`'s cap, name order for G-FILE-05, and the new refusals (each named with its bound). The
      test hygiene goes in a short line. The links become `[Unreleased]: …/compare/v0.4.1...HEAD` and
      `[0.4.1]: …/compare/v0.4.0...v0.4.1`.
    - `README.md` (modify): the status line `**Status: 0.4.1.**` (`:3`) and the four pins (`:96`, `:104`, `:113`,
      `:185`).
    - `defaults/scaffold-history.json` (regenerate with `python3 scripts/scaffold-history.py`): a `0.4.1` entry
      equal to 0.4.0's.
  - Test first: both version tests fail (`'0.4.0' != '0.4.1'`). The section test errors (no `## [0.4.1]`).
  - Covers: AC-5
- [x] **S9**: Prove the change.
  - Commands, with results in the Deviation log and review.md:
    - `make check` three times in a row: all OK, with **no** `skipped=` in the summary (R-7). One run goes alongside a
      second `make check` (load).
    - `make validate` (the existing warnings are expected) and `python3 scripts/scaffold-history.py --check`.
    - The corpus through the scripts and the adapter (`Parity.test_corpus_matches`,
      `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): 911 entries, every
      stricter entry logged (none expected).
    - Latency, as 0023 S15: medians of 20 Bash payloads × 5 rounds through `hooks/guard-bash.sh` and
      `hooks/engine.sh pre-bash`, branch against a `main` worktree in the scratchpad, interleaved, two passes, in an
      initialized and an uninitialized repo. The target is no higher than `main` (spec non-functional).
    - End to end through the three Bash hooks, payloads from scratchpad files, 90 s cap: the six AC-1 forms,
      `find / -name x -delete`, the S2 marker shapes at 64 KB, and a 70,000-newline command. Each is timed on the
      branch and on `main` (expected: `main` past 12 s on the AC-1 forms, the branch under 6 s with G-FAIL-03 or
      G-FAIL-05).
    - If docker is available: the S15 image (`bash:3.2` + `python3 git make openssh-keygen`, uid 65534, a read-only
      clone) runs `test_core`, `test_core_parity`, `GlobBound`, `EngineBounds`, `ExpansionBound`, `ListingBound`
      and `Prescan`. The growth tests must hold on the musl Python too. If docker isn't available, that's logged.
    - `git diff --name-only main...HEAD`: only the files named in the Steps and `.aiops/0025-*`.
  - Files: none.
  - Test first: none; this step is the verification.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S10**: Bound brace expansion and read the deadline in the per-target loops (review round 1: HIGH, LOW).
  - Files:
    - `tests/test_guards.py` (modify) `ExpansionBound`:
      - `test_brace_explosion_blocks`: `echo x > {a,b}{a,b}…` (20 groups), `rm -rf {a,b,c,d,e,f,g,h,i,j}` × 6, and the
        same groups after `d={a,b}; d=$d$d; …` (variable doubling), each followed by `; rm -rf .aiops`, in a repo
        with `.aiops/` (state 4) and without. Each blocks with G-FAIL-03 naming the word and `1,024 brace
        alternatives`, with a CPU-time bound by ratio (20 groups no more than 3× 10 groups' `process_time`), never
        an absolute time.
      - `test_braces_under_the_cap_unchanged`: `cp a.{txt,md} b/`, `mkdir -p src/{a,b}/{c,d}` and the corpus's brace
        words expand to the same list, in the same order, as 0.4.0's `_braces` (a copy in `tests/protected_oracle.py`).
      - `test_substituted_word_cap`: `d=x; d=$d$d` repeated 20 times, then `rm -rf $d`: G-FAIL-03 once a substituted
        word passes 65,536 bytes (the command cap), before any expansion.
      - `test_per_target_loops_read_the_deadline`: a fake clock past the deadline after the walk returns, with
        1,000 expanded targets: G-FAIL-03 from the delete loop and from the write-target loop.
    - `tests/test_shell_hooks.py` (modify) `EngineBounds`: the 20-group redirect through `hooks/engine.sh pre-bash`
      in both repo kinds, 30 s cap, exit 2 with G-FAIL-03.
    - `lib/sdlc_engine/guards.py` (modify):
      - `_braces(word, budget, deadline)`: builds alternatives iteratively, dedupes with a dict (insertion order, so
        the output order is 0.4.0's), reads `secret_scan._check_time(deadline, word)` per alternative, and raises
        `errors.ScanBounded(word, BRACE_LIMIT)` past `secret_scan.SCAN_ENTRIES` (1,024) alternatives.
        `BRACE_LIMIT = "1,024 brace alternatives"`.
      - `_expand` passes the call's deadline; a word's brace alternatives and its glob walk share the deadline.
      - `_check_command`: after `VAR_RE` substitution, a word over `MAX_COMMAND_BYTES` raises
        `ScanBounded(word[:80], "65,536 bytes after its variables")`.
      - The delete-target, `judged` and write-target loops call `secret_scan._check_time(_deadline(), t)` per target;
        `_rel`/`_dir_rel` take root and home resolved once per call (no behaviour change, checked by the oracle).
  - Test first: `test_brace_explosion_blocks` and the `EngineBounds` case run past the 30 s cap on the current code
    (recorded as the red, the child killed); `test_substituted_word_cap` and the per-target test allow.
  - Covers: AC-1, AC-4
- [x] **S11**: Keep the batched `git ls-files` under ARG_MAX, fail closed on its errors, and restore `**/` parity
  (review round 1: MEDIUM, LOW).
  - Files:
    - `tests/test_guards.py` (modify) `ListingBound`:
      - `test_lookup_chunks_by_bytes`: 300 directory rels of about 1,000 bytes each: `git ls-files` is called more
        than once, no call's argv passes `LS_FILES_BYTES` (65,536), and the messages equal the per-target oracle.
      - `test_lookup_error_blocks`: `subprocess.run` raising `OSError(errno.E2BIG)`, and a non-zero exit in a git repo,
        each give G-FAIL-03 naming the word, not "nothing tracked". `rev-parse` first tells "not a git repo" (still
        nothing tracked, 0.4.0's meaning) from a failed lookup.
      - `test_equals_the_old_listing`: the fixture gains `**/b`, `**/secrets.yaml` (a file two and three levels
        deep, untracked) and `**` alone; the bounded listing equals 0.4.0's.
      - `test_prefixless_double_star_untracked`: `.aiops/config/protected-paths` holds `**/secrets.yaml`, an untracked
        `deploy/prod/secrets.yaml`, state 4: `find . -name secrets.yaml -delete` is G-FILE-05, as on 0.4.0.
    - `lib/sdlc_engine/guards.py` (modify):
      - `_tracked_under`: a chunk closes at 1,024 rels **or** `LS_FILES_BYTES` (65,536) bytes of pathspecs, whichever
        comes first; a single rel over the limit is looked up alone.
      - `_git_bounded(..., strict=False)`: with `strict=True` (the `ls-files` callers), an `OSError` or a non-zero
        exit raises `ScanBounded(word, "a failed git lookup")` unless `rev-parse --is-inside-work-tree` says the root
        isn't a git repo (then None, as before). Other callers keep None.
      - `_protected_files_under`: a glob holding `**` with no literal prefix walks the root with the bounded
        `_tree` and matches with `glob_hit`, as a glob with a prefix does.
      - `re.split(r"[*?\[]", g, maxsplit=1)` (the DeprecationWarning).
  - Test first: `test_lookup_chunks_by_bytes` fails (one call over 65,536 bytes); `test_lookup_error_blocks` and
    `test_prefixless_double_star_untracked` allow; the oracle test differs on `**/secrets.yaml`.
  - Covers: AC-1, AC-4
- [x] **S12**: Bound the patch-file reading, and the minor review items (review round 1: MEDIUM, minor).
  - Files:
    - `tests/test_guards.py` (modify) new `PatchBound`:
      - `test_patch_file_cap`: a patch file over `PATCH_BYTES` (1 MiB) named to `git apply` or `patch`: G-FAIL-03
        naming the file and `1 MiB`, in state 4; under the cap the 0.4.0 decisions hold (the existing patch tests).
      - `test_patch_header_path_cap`: a header path over 4,096 bytes or 256 components: G-FAIL-03; a fake clock past
        the deadline inside the strip-level loop: G-FAIL-03.
      - `test_patch_then_aiops`: a slow patch (the review's 2,000-component headers) followed by
        `git apply` of a patch touching `.aiops/`: blocks (G-FAIL-03 or G-ART-06), never allows.
    - `tests/test_core.py` (modify):
      - `ScanBounds.test_walk_names_its_budget`: `_walk` called with `LIST_ENTRIES` names `65,536 directory entries`,
        with `SCAN_ENTRIES` `1,024 directory entries`.
    - `tests/test_guards.py` (modify) `CommandBound.test_newline_fold_keeps_decisions`: `unset\n\n\nCLAUDECODE`,
        `bash\n\n\n\n./hooks/engine.sh prompt`, a heredoc body of blank lines and a `cd` across a newline run give
        the same exit and rule as the same command with the run kept (the fold patched out).
    - `tests/test_cli.py` (modify) `Docs.test_changelog_has_the_release`: the 0.4.1 lead doesn't say `no command can`
      and names `Known gaps`; `test_docs_describe_0025`: architecture.md names the patch cap, the brace cap and the
      `**/` walk, and its Known gaps keep only what stays open.
    - `lib/sdlc_engine/guards.py` (modify) `_patch_check`: reads at most `PATCH_BYTES` + 1 bytes (over it,
      ScanBounded), skips no header but refuses a path over 4,096 bytes or 256 components (ScanBounded), and reads
      the deadline per strip level. The file read and the resolutions count against the call's 5 s.
    - `lib/sdlc_engine/secret_scan.py` (modify): `_walk` names `_list_limit()` or `ENTRY_LIMIT` by its budget.
    - `lib/sdlc_engine/core/rules/bash.py` (modify): remove the folded-length check, now dead (the raw check comes
      first and folding only shrinks the command); its test cases stay in `test_command_bound`.
    - `CHANGELOG.md` (modify) 0.4.1: the lead says the bounds 0025 adds keep the forms it names under the hook
      timeout and points to the Known gaps for what stays open; `### Changed` gains the brace cap, the substituted-word
      cap, the byte-chunked lookup and its fail-closed errors, the `**/` walk and the patch cap.
    - `docs/architecture.md` (modify): the Bounded bullet names the brace cap, the patch cap and the lookup's byte
      chunks; the threat-model `.aiops` row no longer says "none" for patches; Known gaps keep the archive members
      and incoming git, and any residual of the patch reading.
    - `defaults/rules.md` (modify) G-FAIL-03: brace alternatives, a failed git lookup and a patch file join the list.
  - Test first: the patch tests allow or run long, `test_walk_names_its_budget` fails on the 65,536 case, the docs and
    changelog tests fail on the wording. `test_newline_fold_keeps_decisions` is a regression pin (green at red, as S7's).
  - Then the round-1 verification, results in the Deviation log and the next review.md: `make check` twice (no
    `skipped=`), the corpus classes (911 entries, every change logged), the S9 probes plus the review's brace, patch
    and E2BIG inputs through the three Bash hooks (90 s cap), latency against `main` as S9, and `test_core`,
    `ExpansionBound`, `ListingBound`, `PatchBound` and `EngineBounds` in the Bash 3.2 image.
  - Covers: AC-1, AC-4, AC-5
- [x] **S13**: Refuse a path over 4,096 bytes before resolving it, and read the deadline per patch option value (review
  round 2: HIGH).
  - Files:
    - `tests/test_guards.py` (modify) `PatchBound`:
      - `test_amplified_option_values_block`: `b=a/; b=$b$b` × 15 (65,536 bytes, under the per-word cap), then
        `git apply -d$b -d$b … x.patch; rm -rf .aiops`, and the same with `--directory=$b`, `-i$b`, `--input=$b` and
        `patch -d$b -i$b`, in a state-4 repo: each blocks with G-FAIL-03 naming `4,096 bytes per path`, in a child
        process within 30 s (`ExpansionBound.decide_child`), never allows.
      - `test_option_values_read_the_deadline`: 50 distinct short `-d` values with `_rel` moving the fake clock one
        second per call: G-FAIL-03 `after 5 s` (the deadline is read per value, not only per strip level).
      - `test_option_values_cap`: 1,025 distinct `-d` values: G-FAIL-03 naming `1,024 patch option values`;
        duplicates count once.
    - `tests/test_guards.py` (modify) new `PathCap`:
      - `test_long_path_blocks_before_resolving`: `rm -rf $b`, `echo x > $b/f`, `cp f $b`, `mkdir -p $b` and
        `find $b -name x -delete` with the 65,536-byte `$b`, in a state-4 repo and in one without `.aiops/`: G-FAIL-03
        naming `4,096 bytes per path`, with `os.path.realpath` and `Path.resolve` patched to fail if called on it.
      - `test_paths_at_the_cap_unchanged`: a 4,096-byte path and the existing ProtectedTree and patch cases decide
        as before.
    - `tests/test_core.py` (modify) `Hygiene.test_guards_resolve_through_the_cap`: no `os.path.realpath(` or
      `.resolve(` in `lib/sdlc_engine/guards.py` outside the two wrappers (an AST walk of the calls).
    - `lib/sdlc_engine/guards.py` (modify):
      - `PATH_BYTES = 4096` (PATH_MAX: the OS refuses a longer path with ENAMETOOLONG, so no real command needs
        one), `PATH_LIMIT = "4,096 bytes per path"`.
      - `_realpath(p, word=None)` and `_resolved(p, word=None)`: raise `errors.ScanBounded(word or p, PATH_LIMIT)`
        when the path passes `PATH_BYTES`, else `os.path.realpath` / `Path.resolve()`. The 19 resolution sites
        (`_rel`, `_dir_rel`, `_toolchain_path`, `_find_hits_aiops`, `_writable_path_dirs`, …) call them.
      - `_patch_check`: the `-d`/`--directory` and `-i`/`--input` values are deduplicated (order kept), more than
        1,024 of them raise `ScanBounded(…, "1,024 patch option values")`, each value is checked against
        `PATCH_PATH_LIMIT`, and the deadline is read per value in the `files` loop and inside the `dirs` loop.
  - Test first: the amplified forms run past 30 s in the child; the deadline and count tests allow; the long-path
    forms call `realpath`/`resolve` on the 64 KB path; the hygiene test lists the 19 sites.
  - Covers: AC-1, AC-4
- [x] **S14**: Bound the `find` filter loop, the substituted bytes, the `dir_rels` pass and the brace groups, and the
  round 2 minor items (review round 2: MEDIUM, LOW, minor).
  - Files:
    - `tests/test_guards.py` (modify):
      - `ExpansionBound.test_find_filters_read_the_deadline`: `find . -iname x1 … -iname x60 -delete` with the
        `.aiops` tree's entries and `_fnmatch` moving the fake clock: G-FAIL-03 `after 5 s`; more than 1,024 name and
        path tests: G-FAIL-03 naming `1,024 find tests`.
      - `ExpansionBound.test_substituted_total_cap`: `b` doubled to 32,768 bytes, then `rm $b $b $b`: G-FAIL-03 naming
        `65,536 bytes of substituted variables` per segment, counted in bytes (a 2-byte character counts 2).
      - `ExpansionBound.test_per_target_loops_read_the_deadline`: a third case, the `dir_rels` pass (`_dir_rel`
        moving the clock).
      - `ExpansionBound.test_brace_group_counted_first`: `echo x > {` + `,` × 32,000 + `}`: G-FAIL-03 naming
        `1,024 brace alternatives`, with `str.split` on the group not producing more than the budget (a counting
        stub around `_braces`'s builder).
      - `ListingBound.test_delete_inside_a_submodule`: a repo with a submodule `vendor/sub` (a local bare repo,
        `protocol.file.allow=always` for the test's own git only); `rm -rf vendor/sub/build` and `rm -rf vendor/sub`
        give 0.4.0's decision (`protected_oracle.old_contains_protected`) or, if git rejects the pathspec, the
        G-FAIL-03 "a failed git lookup" refusal, whichever the run shows, recorded in the Deviation log as allowed or
        a stricter refusal.
    - `tests/test_cli.py` (modify) `Docs.test_changelog_has_the_release` and `test_docs_describe_0025`: the 0.4.1
      section and architecture.md name `4,096 bytes per path`, the `find` test cap, and the two stricter refusals
      (`node_modules` under a project `**/x` glob past 65,536 entries; a patch over 1 MiB).
    - `lib/sdlc_engine/guards.py` (modify):
      - `_find_hits_aiops`: each pattern lowered once, more than 1,024 name and path tests raise
        `ScanBounded(…, "1,024 find tests")`, and the deadline is read per entry.
      - `_check_command`: a running total of substituted bytes per segment (UTF-8 bytes, after each word's
        substitution) past `MAX_COMMAND_BYTES` raises `ScanBounded(…, SUBSTITUTED_LIMIT)`; the per-word check
        counts bytes too.
      - The `dir_rels` comprehension becomes a loop that reads the deadline per target.
      - `_braces`: a group's alternatives are counted (`group.count(",") + 1`) and checked against the remaining
        budget before any string is built.
      - If the submodule test shows a rejected pathspec, the outcome chosen there (see the test) and nothing else.
    - `lib/sdlc_engine/core/rules/bash.py` (modify): the `MAX_BYTES` comment no longer says "and the folded one".
    - `CHANGELOG.md`, `docs/architecture.md` (modify): the path cap, the `find` test cap, the per-segment substituted
      total, and the two stricter refusals with their bounds; `defaults/rules.md` G-FAIL-03 names the path cap and
      the `find` test cap.
  - Test first: the `find`, substituted-total, `dir_rels` and brace-group tests allow or exceed the budget; the docs
    tests fail on the wording; the submodule test is a pin (green or red at red, as the run shows: logged).
  - Then the round-2 verification, results in the Deviation log and the next review.md: `make check` twice (no
    `skipped=`), the corpus classes (911 entries), the round 2 inputs (the amplified patch options, the `find` filter
    list) through the three Bash hooks on the branch and on `main` (90 s cap), latency against `main` as S9, and
    `test_core`, `ExpansionBound`, `ListingBound`, `PatchBound`, `PathCap` and `EngineBounds` in the Bash 3.2 image.
  - Covers: AC-1, AC-4, AC-5
- [x] **S15**: A 10 s wall-clock watchdog over every `engine.sh pre-bash` call (review round 3: closes the class).
  - Files:
    - `tests/test_guards.py` (modify) new `Watchdog` (each case patches `guards.WATCHDOG_SECONDS` to 0.5 s and asserts
      the call returns within 3 s of wall time, never an absolute ceiling on the guard's own work):
      - `test_hung_loop_blocks`: `guards._check_bash` replaced by an endless pure-Python loop: `check_bash` returns
        G-FAIL-03 naming `0.5 s per call` (the limit text comes from the constant: `10 s per call` unpatched), in a
        repo with `.aiops/` and in one without.
      - `test_not_swallowed`: the loop sits inside `try: … except Exception: pass`: still G-FAIL-03 (the watchdog's
        exception derives from `BaseException`).
      - `test_subprocess_interrupted`: a patched `_git_bounded` runs `sleep 30` through `subprocess.run`: G-FAIL-03,
        and the child is gone afterwards (`subprocess.run` kills it on the exception).
      - `test_timer_and_handler_restored`: after a normal call, a blocked call and a watchdog block,
        `signal.getitimer(signal.ITIMER_REAL)` is `(0.0, 0.0)` and the SIGALRM handler is the one set before the
        call; a timer armed by the caller beforehand is restored with its remaining time.
      - `test_off_the_main_thread`: `check_bash` called from a worker thread decides as on the main thread (no
        signal there; the CLI backstop below covers the hook process).
      - `test_cli_backstop`: in a child process, `cli._arm_backstop(0.5)` followed by an endless loop on a worker
        thread's behalf exits 2 within 3 s with the G-FAIL-03 block on stderr (`os._exit(2)` from a
        `threading.Timer`, for a call the signal can't reach).
    - `tests/test_core.py` (modify) `Hygiene.test_no_broad_base_exception_handlers`: no bare `except:` or
      `except BaseException` in `lib/sdlc_engine/guards.py`, `shell.py` or `secret_scan.py` (AST), so nothing between
      the watchdog and `check_bash` can swallow it.
    - `lib/sdlc_engine/guards.py` (modify):
      - `WATCHDOG_SECONDS = 10.0` (twice pre-bash's own 5 s deadline, a sixth of Claude Code's 60 s hook timeout),
        `class WatchdogExpired(BaseException)`.
      - `check_bash`: on the main thread of a platform with `SIGALRM`, saves the current handler and
        `getitimer(ITIMER_REAL)`, installs a handler raising `WatchdogExpired`, arms `setitimer(ITIMER_REAL,
        WATCHDOG_SECONDS)`; catches `WatchdogExpired` as G-FAIL-03 ("the gate guard stopped after 10 s per call");
        in `finally` disarms the timer and restores the handler and any earlier timer. Elsewhere it runs as before.
    - `lib/sdlc_engine/cli.py` (modify) `hook()`: for `pre-bash`, `_arm_backstop(WATCHDOG_SECONDS + 2)` first: a
      daemon `threading.Timer` that writes the G-FAIL-03 block and calls `os._exit(2)`, cancelled when the hook
      returns. It catches what the signal can't: a call not on the main thread, a C call that ignores signals.
    - `docs/architecture.md` (modify): the Bounded bullet names the 10 s watchdog and the 12 s backstop; Known gaps:
      "Archive members and incoming git" says `tarfile.getmembers` and `_incoming_git` are now bounded in time by the
      watchdog (a G-FAIL-03 block at 10 s), keeping what stays open (their work isn't bounded in size, `_incoming_git`
      still reads a git timeout under 10 s as no answer); the watchdog's limit: one C call (a regex within the
      quadratic residual) delays it until it returns, the backstop then ends the process at 12 s.
    - `defaults/rules.md` G-FAIL-03, `CHANGELOG.md` 0.4.1: the watchdog and its limit.
  - Test first: the hung-loop, swallowed and subprocess cases never return within the 3 s (each run in a child with a
    30 s cap, recorded as the red, the child killed); the restore test errors (no watchdog); the backstop test errors
    (`_arm_backstop` missing); the hygiene test passes if no such handler exists (a pin).
  - Covers: AC-1, AC-4
- [x] **S16**: Bound the three loops round 3 found, and the round 3 minor items.
  - Files:
    - `tests/test_guards.py` (modify):
      - `ListingBound.test_find_protected_tests_cap`: `find . -path a … (1,025 tests) -delete` in a state-4 repo:
        G-FAIL-03 `1,024 find tests` before any listing (`_protected_files_under` patched to fail if called).
      - `ListingBound.test_find_protected_reads_the_deadline`: 60 tests, `_fnmatch` moving the fake clock 0.1 s per
        call, `_find_hits_aiops` patched to fail if reached: G-FAIL-03 `after 5 s` from `_find_hits_protected`.
      - `ExpansionBound.test_find_filters_read_the_deadline`: `_find_hits_protected` patched to return None, so the
        block comes from `_find_hits_aiops`'s per-entry read (it names `.aiops`); removing that read turns it red.
      - `ExpansionBound.test_cd_chain_is_bounded`: `b=a/;b=$b$b` ×9 (1,024 bytes), then `cd $b;` ×5 and `rm -rf .aiops`:
        G-FAIL-03 `4,096 bytes per path` once the cwd reaches 4,096 bytes; a fake clock past the deadline at segment
        10 of a 50-segment `cd x;` chain: G-FAIL-03 `after 5 s`; the substituted total over two segments of 40,000
        bytes each: G-FAIL-03 `65,536 bytes of substituted variables` (per call now, not per segment).
      - `CommandBound.test_engine_sh_mentions_are_linear`: `cd /tmp;` ×N then `. ./engine.sh;` ×N against a harmless
        `/tmp/<scratch>/engine.sh`, N = 250, 500, 1,000: CPU time per doubling under 3× (ratio, no absolute time), the
        same decision at every size, in a repo without `.aiops/`; more than 1,024 mentions: G-FAIL-03 naming
        `1,024 engine.sh mentions`.
    - `lib/sdlc_engine/guards.py` (modify):
      - `_find_name_filters` (shared by `_find_hits_protected` and `_find_hits_aiops`): more than `FIND_TESTS`
        tests raise `ScanBounded(…, FIND_TESTS_LIMIT)`, each `-i*` pattern lowered once; `_find_hits_protected` reads
        the deadline per file.
      - `_check_command`: the substituted-bytes total runs per call (nested readings included, kept in a context
        variable set by `check_bash`), the deadline is read at the top of every segment, and a `cd`/`pushd` whose
        new cwd reaches `PATH_BYTES` raises `ScanBounded(…, PATH_LIMIT)` before it is joined.
      - `_plugin_engine_sh`: one forward pass builds the cwd at each `cd` offset; each mention bisects it instead of
        re-walking the earlier text; the deadline is read per mention; more than 1,024 mentions raise
        `ScanBounded(…, "1,024 engine.sh mentions")` (fail closed, as the plugin's).
    - `.aiops/0025-guard-bounds-hardening/plan.md` (modify): the Deviation log's S14 (3) line is corrected with an
      S16 row (`_find_hits_protected` lowered the pattern per file × test until S16); the Test definitions row for
      S14 names `test_dir_rels_pass_reads_the_deadline`.
    - `docs/architecture.md`, `CHANGELOG.md`, `defaults/rules.md` (modify): the find cap covers both `find` checks,
      the per-call substituted total, the cwd cap, the `engine.sh` mention cap.
  - Test first: the protected-find cap and deadline tests allow; the strengthened `_find_hits_aiops` test fails with
    the per-entry read removed (checked once by hand, logged); the `cd` chain tests allow; the mentions test grows
    about 4× per doubling and allows 1,025 mentions.
  - Then the round-3 verification, results in the Deviation log and the next review.md: `make check` twice (no
    `skipped=`), the corpus classes (911 entries), round 3's three inputs through the three Bash hooks on the branch
    and on `main` (90 s cap) under `/usr/bin/python3` and, if docker is there, the Bash 3.2 image's Python, latency
    against `main` as S9, and `test_core`, `ExpansionBound`, `ListingBound`, `PatchBound`, `PathCap`, `Watchdog`,
    `CommandBound` and `EngineBounds` in the image.
  - Covers: AC-1, AC-4, AC-5
- [x] **S17**: Skip the quadratic `FORMAT_TRAILER_RE` scan when its literal can't match (CI on PR #47).
  - Files:
    - `tests/test_guards.py` (modify) `CommandBound.test_format_trailer_scan_needs_its_literal`: with
      `guards.FORMAT_TRAILER_RE` replaced by a stub whose `search` fails the test, `check_bash` decides the at-cap
      `echo a…` (65,536 bytes), `git commit -m "Approval x"` and `ls` exactly as before, in a repo with `.aiops/` and
      in one without; a command that does carry `AIOps-` (`printf 'AIOps-%s:' Approval | git commit -F -`) still
      reaches the real regex and blocks as before (G-GATE-06 or its current rule id, read from the 0.4.0 decision).
    - `lib/sdlc_engine/guards.py` (modify) `:1189`: `"AIOps-" in plain` and the existing `"Approval" in plain` and
      `\bgit\b` checks run before `FORMAT_TRAILER_RE.search(plain)`; both of its alternatives need the literal
      `AIOps-`, so no decision changes.
    - `docs/architecture.md` (modify) Known gaps "The guards' quadratic regexes": the at-cap cost on a single word
      is gone (it was `FORMAT_TRAILER_RE`: 4.9 s of the 5 s); what stays quadratic is listed as measured.
    - `.aiops/0025-guard-bounds-hardening/plan.md` Deviation log: the CI result and the human's earlier acceptance of
      the musl at-cap block, now superseded.
  - Test first: the stub's `search` is reached by the at-cap command (the test fails).
  - Then: `make check`, `CommandBound` in the Bash 3.2 image (the at-cap command allowed on musl Python 3.12), push
    to PR #47 and watch CI, and review round 5 of this change.
  - Covers: AC-2, AC-4

### After the merge (spec Rollout; not plan steps)
An annotated tag `v0.4.1` (`zouj-ai-sdlc 0.4.1`) on the merge commit, pushed, checked with
`git rev-parse v0.4.1^{commit}`. A GitHub release `0.4.1` marked latest, whose notes are the CHANGELOG section. At
zoujagger's request, as 0024 did.

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| **New false positives**: a glob the gate guard expands that passes 1,024 entries, or a repo whose `.git` passes 65,536 entries on a filtered `find -delete` | medium | medium: a refused everyday command in every repo | 1,024 is the scan's own bound on the same word (guard-bash already refuses it, so pre-bash adds nothing new there); 65,536 is about 10× this repo's `.git`; `EverydayCommands` pins the R-8 list; the message names the bound and says to narrow the glob; each new refusal is logged; rollback is a 0.4.2 revert |
| A large monorepo's `.git` (packs, many loose objects) passes 65,536 entries | low | medium: `find . -name … -delete` refused | only a *filtered* find walks (`rm -rf x` uses `git ls-files`); the walk of `.git` is for the default `.git/*` glob. Raising `LIST_ENTRIES` is a constant change in a patch release; reported through `sdlc feedback` |
| The 5 s deadline under a slow CI or the Bash 3.2 musl Python (about 2.5× slower) blocks a legitimate command | low | medium | only a walk or a git lookup counts against it (the parse is linear after S2); the tests use a fake clock or the entry count, never the host's clock; S9 runs the image |
| The linear `_prescan` differs from the old one on a shape the generator misses (a fail-open in the parser) | medium | high: a body read as commands or the reverse | the old function stays in the tests as the oracle, on the corpus, every tokenizer test literal and 5,000 generated shapes, both `comments` modes; the lone-`\` and `\\\` joins are generated on purpose; a difference is fixed toward the old output |
| The new `_protected_files_under` misses a file the old one found (a looser G-FILE-05) | low | high | the 0.4.0 function is the oracle on a fixture with hidden, nested, `**`, symlinked and unreadable entries; the `**` collapse is explicit |
| The batched `git ls-files` attributes a file to the wrong target, changing a G-FILE-05 message | low | medium | prefix ranges by `bisect` on git's byte-sorted output; magic pathspecs looked up alone; `test_one_git_lookup_per_segment` compares with the per-target oracle; the existing ProtectedTree classes stay green |
| A corpus or test message changes (the procedure text, the raw cap) | low | low | no corpus entry carries a bound message or a command over 19,903 bytes; the two `test_command_bound` cases that change are logged as stricter |
| Growth-ratio tests flake on a loaded host | medium | low: a red CI run | CPU time (`process_time`) in a child, best of three, two retries, threshold 3× (linear 2×, quadratic 4×); 0023's `test_cred_print_gcloud_is_linear` uses the same pattern and held on the host and the Bash 3.2 image |
| **WSL vs CI listing order** (memory: local green can fail on CI when output depends on scandir/glob order) | medium | medium | every walk sorts per directory; the order tests force reversed and native `os.scandir` instead of trusting the host's order; `_tree` lists in name order; CI runs on ext4 |
| Bash 3.2 behaviour | low | low | no `hooks/*.sh` file changes; S9 reruns the hook classes in the `bash:3.2` image when docker is there |
| The context variable leaks a deadline between in-process calls (tests, evals) | low | medium: spurious G-FAIL-03 | `reset(token)` in `finally`; `test_deadline_is_reset` |
| Anaconda's `ruff` on PATH reformats the repo if the hooks load (memory) | high if the hooks load | high | `git status` after each edit; restore anything outside the step |
| A rebase drops the signed approval commits' signatures (memory) | medium | high | merge `main`, never rebase, if the branch needs updating |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_guards.py::ExpansionBound::test_huge_glob_blocks`, `::test_deadline_is_shared`, `::test_deadline_is_reset`, `::test_expansion_in_name_order` | unit | the gate guard's expansion stops at 1,024 entries or the call's 5 s on every Known-gaps form, nested readings included, with or without `.aiops/`, in name order, and the deadline never leaks |
| AC-1 | `tests/test_shell_hooks.py::EngineBounds` (the six `/` forms through `hooks/engine.sh pre-bash`) | integration | the forms block with G-FAIL-03 naming the glob, well before the 60 s hook timeout, in both repo kinds |
| AC-1 | `tests/test_guards.py::ListingBound::test_listing_cap`, `::test_git_timeout_blocks`, `::test_one_git_lookup_per_segment`, `::test_equals_the_old_listing` | unit | protected and `.aiops` walks block past 65,536 entries; a git timeout blocks instead of reading "nothing tracked"; one lookup per segment with the same messages; the bounded listing equals 0.4.0's |
| AC-1 | `tests/test_core.py::BashRule::test_listing_order_is_canonical` (the G-FILE-05 case) | unit | a G-FILE-05 message is the same in either listing order |
| AC-2 | `tests/test_core.py::BashRule::test_command_bound`; `tests/test_guards.py::CommandBound::test_raw_cap_initialized`, `::test_raw_cap_uninitialized` | unit, integration | a raw command over 65,536 bytes (a newline run included) is G-FAIL-05 in guard-bash and pre-bash, before tokenizing |
| AC-2 | `tests/test_core.py::Prescan::test_tokenize_growth_is_linear`, `::test_check_bash_growth_is_linear`, `::test_equals_the_old_prescan` | unit | many markers then many lines, one marker per line and a newline run are parsed in time linear in size (ratio per doubling, no absolute time), with the old pre-pass's exact output |
| AC-3 | `tests/test_core.py::ScanBounds::test_listing_entry_cap`; `BashRule::test_listing_order_is_canonical` (Grep and Glob cases) | unit | Grep and Glob on a root with more entries than the limit block with G-FAIL-03 naming the path and the limit; the secret named is the first by code point in either order |
| AC-4 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `tests/test_core.py::Adapter::test_corpus_through_the_adapter`, `BashRule::test_corpus_through_the_rule`; `tests/test_guards.py::EverydayCommands` | integration | the 911 corpus entries keep exit status, rule and message; `rm -rf build/*`, `ls src/**/*.py`, `mkdir -p a/b`, a heredoc and `git add -A` pass all three Bash hooks |
| AC-5 | `tests/test_core.py::Hygiene::test_no_unconditional_skip`, `::test_no_absolute_ceiling_in_growth_tests`; S9's `make check` with no `skipped=` | unit, repo | no test skips for a removed script or by design, and no growth test has an absolute ceiling |
| AC-5 | `tests/test_cli.py::Docs::test_docs_describe_0025`, `::test_changelog_has_the_release`; `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog` | unit | architecture, enforcement, `rules`/`rules.md` and the 0.4.1 CHANGELOG entry describe the new bounds; the two closed Known gaps are gone; version 0.4.1 everywhere |
| AC-1 | `tests/test_guards.py::ExpansionBound::test_brace_explosion_blocks`, `::test_braces_under_the_cap_unchanged`, `::test_substituted_word_cap`, `::test_per_target_loops_read_the_deadline`; `tests/test_shell_hooks.py::EngineBounds` (the brace redirect) | unit, integration | brace lists stop at 1,024 alternatives under the call's deadline, in both repo kinds, with 0.4.0's output below the cap; variable doubling and the per-target loops are bounded (S10) |
| AC-1, AC-4 | `tests/test_guards.py::ListingBound::test_lookup_chunks_by_bytes`, `::test_lookup_error_blocks`, `::test_equals_the_old_listing` (`**/` cases), `::test_prefixless_double_star_untracked` | unit | the batched lookup stays under 65,536 bytes of pathspecs, a failed lookup blocks instead of reading "nothing tracked", and a prefix-less `**/` glob finds what 0.4.0 found (S11) |
| AC-1, AC-4 | `tests/test_guards.py::PatchBound`, `CommandBound::test_newline_fold_keeps_decisions`; `tests/test_core.py::ScanBounds::test_walk_names_its_budget` | unit | a patch file is read within 1 MiB, 4,096-byte paths and the deadline; the newline fold changes no decision; a walk names its own budget (S12) |
| AC-1, AC-4 | `tests/test_guards.py::PatchBound::test_amplified_option_values_block`, `::test_option_values_read_the_deadline`, `::test_option_values_cap`; `::PathCap`; `tests/test_core.py::Hygiene::test_guards_resolve_through_the_cap` | unit | no path over 4,096 bytes is resolved, every resolution goes through the cap, and patch option values are deduplicated, capped and read the deadline (S13) |
| AC-1, AC-4 | `tests/test_guards.py::ExpansionBound::test_find_filters_read_the_deadline`, `::test_substituted_total_cap`, `::test_dir_rels_pass_reads_the_deadline`, `::test_brace_group_counted_first`; `ListingBound::test_delete_inside_a_submodule` | unit | the `find` filter loop, the substituted bytes per segment, the `dir_rels` pass and a brace group are bounded; a delete inside a submodule is decided as recorded (S14) |
| AC-1, AC-4 | `tests/test_guards.py::Watchdog`; `tests/test_core.py::Hygiene::test_no_broad_base_exception_handlers` | unit | every pre-bash call ends within its 10 s watchdog (12 s backstop in the hook process), a hung loop, a swallowing handler or a child process included, and the timer and handler are restored (S15) |
| AC-1, AC-4 | `tests/test_guards.py::ListingBound::test_find_protected_tests_cap`, `::test_find_protected_reads_the_deadline`; `ExpansionBound::test_find_filters_read_the_deadline`, `::test_cd_chain_is_bounded`; `CommandBound::test_engine_sh_mentions_are_linear` | unit | both `find` checks cap their tests and read the deadline, a `cd` chain is bounded in length, time and substituted bytes, and the `engine.sh` mention check is linear and capped (S16) |
| AC-2, AC-4 | `tests/test_guards.py::CommandBound::test_format_trailer_scan_needs_its_literal` | unit | the trailer regex runs only on a command carrying `AIOps-`; the at-cap command is decided as before without it (S17) |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-07 | S2 | `lib/sdlc_engine/guards.py` also changes in S2 (the plan names `shell.py` only): `check_bash` folds a whitespace run holding three or more newlines to its leading part, two newlines and its trailing part (`SPACE_RUN_RE`, `_fold_newline_run`) before its regexes run | with the linear `_prescan`, `test_check_bash_growth_is_linear` still timed out on the newline-run shape: `CMD_POS`'s `\s*` after each `\n` made five gate-guard regexes (`ENGINE_RES[1]`, `[2]`, `ENGINE_EVENT_RE`, `ENGINE_SH_RE`, `SHELL_RUN_RE`) cubic on it (18 s at 4 KB, hours at 64 KB: a fail-open past the hook timeout). Two newlines keep every decision: a differential of 8,722 commands (test literals, corpus, whitespace variants) decided with and without the fold gives 0 differences (folding to one newline gave 6 stricter ones, `unset\n\nCLAUDE*`) | 71cfe61 |
| 2026-12-07 | S3 | `test_deadline_is_shared`'s tree is `a/` 100 and `b/` 500 directories (the plan: 600 entries), and `rm a/*/x` alone is checked under the same clock | the engine expands a target more than once per call, so 300 + 300 entries at 0.01 s crossed 5 s inside `a/`, before the nested reading | 7bf823f |
| 2026-12-07 | S4 | `_tracked_under` looks up 1,024 pathspecs per `git ls-files` (`LS_FILES_CHUNK = SCAN_ENTRIES`), not 256; `test_git_timeout_blocks` deletes `conf/` (a tracked `.env` inside), not `docs` | the plan's own `test_one_git_lookup_per_segment` expects one lookup for 300 targets, which 256 splits in two; 1,024 is one glob's bounded expansion (about 100 KB of arguments at most). `docs` holds `docs/CODEOWNERS`, a project protected-paths glob, so it blocks before git runs | da6c140 |
| 2026-12-07 | S7 | `EverydayCommands` pins guard-bash's `rm -rf build/*` to its 0.4.0 decision (G-SEC-03, `'build/*' matches */.env*`) instead of expecting an allow; the gate guard and guard-deploy allow it, and every other everyday command passes all three hooks | guard-bash's secret scan counts any glob whose name could match `.env` as a read of it (`secret_scan._expand`, since before 0025), whatever the command; the spec's "allowed as before" holds for the gate guard 0025 changes. Changing the secret rule is outside 0025: flagged to zoujagger | be2ecac |
| 2026-12-07 | S9 | A code change in the verification step: `shell._prescan` blanks a logical line's heredoc markers in one rebuild of the line, not one per marker | the Bash 3.2 image's musl Python failed `Prescan.test_tokenize_growth_is_linear` (shape "many markers, then many lines": 2.17x then 4.24x per doubling) and `test_check_bash_growth_is_linear` (3.43x): `logical[:start] + " " + logical[end:]` per marker is O(markers x line) on one long marker line. On the host it showed only past the cap (tokenize: 2.7x, 3.1x at 130-520 KB). A host test at those sizes didn't fail reliably (best of three stayed under 3x), so none was added; the red is the image run. After: 0.12/0.23/0.44/0.92 s at 65-520 KB, the 200,000-case fuzz against the 0.4.0 oracle has 0 differences, `Prescan` passes in the image | 2608dbc |
| 2026-12-07 | S9 | Results (the verification; a finding, not a code deviation). **`make check`**: four full runs after S8, all `OK` with no `skipped=` (816 tests; 394 s alone, 454 s alongside the Bash 3.2 container, 411 s after the S9 fix). `make validate`: passed with the expected marketplace-folder warning; `scaffold-history.py --check`: up to date. **Corpus**: `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter` and `BashRule.test_corpus_through_the_rule` pass in every run (911 entries, none changed). **Probes** (three Bash hooks, 90 s cap, branch / `main`): the six Known-gaps forms (each followed by `; rm -rf .aiops`) in `engine.sh pre-bash`: branch G-FAIL-03 in 0.1 s each, both repo kinds; `main` without `.aiops/` 27-84 s (four of six past the 60 s hook timeout: the fail-open), in the initialized repo 0.2-8.8 s (decided by the read-only lock first). 70,000-newline command: branch G-FAIL-05 in 0.0-0.1 s in guard-bash and pre-bash; `main` pre-bash still running at 90 s, both repo kinds. 64 KB marker shapes: branch 0.4-0.6 s, `main` 5.8-7.2 s. `find / -name x -delete`: allowed in 0.2 s on both. **Latency** (medians, 20 payloads x 5 rounds x 2 passes, interleaved): guard-bash 42.8 vs 42.5 ms (init) and 45.0 vs 45.1 ms (plain); pre-bash 97.9 vs 96.3 ms and 104.2 vs 103.6 ms: within noise (+1.6% at most). **Bash 3.2 image** (`zouj-bash32-py`: GNU bash 3.2.57 musl, Python 3.12.16, uid 65534, this checkout mounted read-only): `test_core`, `test_core_parity`, `GlobBound`, `EngineBounds`, `ExpansionBound`, `ListingBound`, `CommandBound`, 134 tests: the two `Prescan` growth failures led to the S9 fix above (after it, `Prescan` passes in the image); the other 17 failures and errors are `InnerLoopUnit`'s, all `make` missing from the image (`FileNotFoundError: 'make'`, "make not installed"), not 0025 code. **Diff**: `git diff --name-only main...HEAD` lists only the files the Steps name (and `guards.py` in S2, logged) and `.aiops/0025-*`. Left as planned (stress-test decision 3): the absolute-time assertions `Round2Timing` 0.2 s, `test_guards.py` `test_allows_ordinary_deletes` 2.0/0.2 s and its siblings, `test_shell_hooks.py:220`, `test_core.py:258-371`, `test_stacks.py:503`, for a follow-up | the verification itself | S9 |
| 2026-12-07 | S10 | (1) `_writable_path_dirs` is computed once per pre-bash call (a `ContextVar` cache keyed by PATH, set and reset in `check_bash`) instead of `_rel`/`_dir_rel` taking root and home resolved once. (2) The ratio test's 10-group command (1,024 redirect targets) is checked for no *brace* block, not for an allow. (3) The `rm many/f*` subcase of `test_per_target_loops_read_the_deadline` passed at red. (4) `_fold_newline_run`'s docstring (S2) becomes a raw string | (1) profiling the 10-group case showed the per-target cost is `_writable_path_dirs` (an `access` and a `realpath` per PATH entry, per target: 25 ms each here, 256 targets past 5 s), not root and home; once per call it's 0.43 s for 1,024 targets. Root and home stay per target: the per-target deadline already bounds them. (2) in a repo without `.aiops/` the 1,024 targets met the new per-target deadline before (1); a redirect to 1,024 brace targets may still meet it on a slow host, which blocks (fails closed). (3) a later lookup under the deadline already blocked it; the `touch` subcase was the red. (4) Python 3.12's `SyntaxWarning` for `\s` | 6b5103f |
| 2026-12-07 | S11 | (1) The oracle fixture gains `**/b` and `**/secrets.yaml` (at the root, two and three levels deep, and under a hidden directory) but not `**` alone. (2) `_tree` gains `globbing=True` for the prefix-less walk: it doesn't enter a hidden directory, and it enters a symlinked one unless that leads back to a directory above it. (3) `test_git_timeout_blocks`'s last assertion (a non-zero `ls-files` exit read as "nothing tracked") now expects G-FAIL-03. (4) `tests/protected_oracle.py` keeps its positional `maxsplit` (0.4.0's verbatim copy), so `make check` still prints that one DeprecationWarning, from the oracle | (1) `glob(root/**, recursive=True)` returns the root itself as `.`, which no walk lists; no protected-paths list names `**` alone. (2) 0.4.0's `glob(recursive=True)` follows symlinked directories and skips hidden ones: the first oracle run missed `governance/link/b` (a link to `a/`) until the walk followed links; a loop stops at its first repeat instead of at ELOOP. Where `glob_hit`'s `*` (it crosses `/`) matches more than glob, the listing is a superset: stricter. (3) the S11 rule: in a git repo, a failed lookup blocks. (4) the oracle must not change | bb003e3 |
| 2026-12-07 | S12 | (1) `_tree` also names its own budget (it named `_list_limit()`, the constant), and the pre-bash G-FAIL-03 message now says its "brace and glob expansion, protected-file listings, git lookups and patch reading are bounded". (2) The CHANGELOG's 0.4.1 section also gains the S10 and S11 changes (brace cap, substituted words, the byte-chunked lookup that fails closed, the `**/` walk), and architecture.md's guard-bash sentence says folding only shrinks the command (the second check is gone) | (1) the same mislabel as `_walk`'s; the message lists what the bounds now cover. (2) one release section for the whole intent | 376f85b |
| 2026-12-07 | S12 | Results of the round-1 verification (a finding, not a code deviation). `make check` twice: 830 tests, OK, no `skipped=` (387 s, 393 s); the corpus classes pass (911 entries, none changed). The review's inputs end to end (90 s cap; branch / `main`): `echo x > {a,b}`×20 `; rm -rf .aiops`: pre-bash G-FAIL-03 in 0.1 s / still running at 90 s, both repo kinds; `git apply slow.patch; git apply aiops.patch` (30 headers of 2,000 components): G-FAIL-03 in 0.1 s / still running at 90 s in the initialized repo (without `.aiops/` the patch check doesn't run: allowed in 0.1 s on both); `rm -rf conf L00…/s*` (520 directories under a 3.8 KB path, `conf/.env` tracked): G-FILE-05 in 0.4 s / 0.1 s (`main` looks each target up alone). guard-bash and guard-deploy allow all three in at most 0.1 s, as on `main`. Latency (medians, as S9): guard-bash 41.3 vs 41.1 ms and 43.8 vs 43.7 ms, pre-bash 96.7 vs 94.7 ms and 103.7 vs 101.9 ms (+2.2% at most: noise). Bash 3.2 image (`test_core`, `ExpansionBound`, `ListingBound`, `PatchBound`, `CommandBound`, `EngineBounds`: 143 tests): the only failures are `InnerLoopUnit`'s 17, `make` missing from the image, as in S9. `main` is merged into the branch (11fca98) | the verification | S12 |
| 2026-12-07 | S13 | (1) The amplified value is 32,768 bytes (14 doublings), not 65,536. (2) The 4,096-byte cap applies to the path as resolved, joined to the cwd: `test_paths_at_the_cap_unchanged` sizes its at-the-cap path so `root/path` is 4,096 bytes, not the relative word. (3) `test_option_values_read_the_deadline` passed at red: a pin. (4) The cap's check is `_path_capped`, shared by the two wrappers `_realpath` and `_resolved` | (1) 15 doublings make the assignment word `b=…` 65,538 bytes, which S10's substituted-word cap already refuses; at 32 KB each resolution still cost about 1.3 s, so 60 values held the child past 30 s at red. (2) resolution sees the joined path, and so does the kernel's PATH_MAX for the absolute form. (3) with one strip level and 50 values, the per-strip-level read plus a later deadline read in the same call already blocked; it stays as a regression pin for the per-value read. (4) one check, two call shapes | 7aeb1cd |
| 2026-12-07 | S14 | (1) The path cap refuses 4,096 bytes **or more** (S13 refused only more): `PATH_BYTES` stays 4,096, the check is `>=`, the at-the-cap test is 4,095 bytes, and the docs say "4,096 bytes or more". (2) S13's `test_amplified_option_values_block` accepts either refusal (`4,096 bytes per path` or `65,536 bytes of substituted variables`, which S14's per-segment total now reaches first) and gains three single-value cases that pin the path cap. (3) `_fnmatch` takes its `-i*` pattern lowered by the caller (both callers lower it once). (4) The submodule test builds the submodule as a gitlink to a nested repo (`update-index --cacheinfo 160000`), not with `git submodule add` and `protocol.file.allow`; it passed at red: git accepts the pathspec inside it, so the strict lookup keeps 0.4.0's decision (allowed), and no code change was needed for it. (5) The `dir_rels` and `find` deadline tests count calls on a fake clock. (6) The round-2 `find` probe with 6,000 tests is over the raw 65,536-byte cap, so it measures G-FAIL-05; the 1,024-test cap is pinned by the unit test only | (1) the Bash 3.2 image's musl `lstat` raised ENAMETOOLONG on S13's 4,096-byte at-the-cap path (an uncaught OSError, a G-FAIL crash, closed but wrong): PATH_MAX counts the terminating NUL. (2) both are the bound working; the single-value cases keep S13's own cap covered. (3) lowering once was the plan's point. (4) the shell form with the protocol override was refused by the permission check; a gitlink is what git sees for a submodule. (5) a count is host-independent. (6) a probe within the raw cap can't carry 6,000 tests of a useful size | b08c277 |
| 2026-12-07 | S14 | Results of the round-2 verification. `make check` twice: 842 tests, OK, no `skipped=` (396 s, 395 s). The corpus classes pass (911 entries unchanged). The round-2 inputs end to end (90 s cap; branch / `main`): 60 doubled 32 KB `-d` values: pre-bash G-FAIL-03 in 0.1 s / still running at 90 s (initialized); 60 `--input=` values: G-FAIL-03 in 0.1 s / G-ART-07 after 79.8 s; without `.aiops/` the branch blocks both in 0.1 s (the per-segment substituted total, in every repo) where `main` allows them in 0.2 s: a new refusal of a command no one types. guard-bash and guard-deploy allow them in 0.1 s on both. Latency (medians, as S9): guard-bash 40.9 vs 40.7 ms and 43.8 vs 43.7 ms, pre-bash 96.9 vs 94.9 ms and 107.6 vs 107.7 ms (+2.1% at most: noise). Bash 3.2 image (`test_core`, `ExpansionBound`, `ListingBound`, `PatchBound`, `PathCap`, `CommandBound`, `EngineBounds`: 155 tests): after (1) above, the only failures are `InnerLoopUnit`'s 17, `make` missing from the image | the verification | S14 |
| 2026-12-07 | S15 | (1) `check_bash` is now the watchdog wrapper: the former body is `_check_bash_bounded` (raw cap, deadline, ScanBounded), and the arm/disarm are `_arm_watchdog`/`_disarm_watchdog`, the latter idempotent and called again when the alarm fires between the return and the disarm. (2) The message helper is `_watchdog_message`, not `_watchdog_block`. (3) In `test_hung_loop_blocks` the repo kind doesn't change the path (the test replaces `_check_bash`); both kinds still run | (1) one place arms and one disarms, and a late alarm can't escape check_bash. (2) `test_rules.Coverage.test_every_block_call_names_an_id` reads `_block(` in `def _watchdog_block():` as a block call without a rule id. (3) the watchdog sits outside every repo check by design | 009dfba |
| 2026-12-07 | S16 | (1) The call-wide substitution cap is 1 MiB of bytes *added* by substitution ("1 MiB of substituted variables per call", nested readings included), next to each segment's 65,536, not 65,536 per call. (2) The deadline is read at the top of every segment after the first. (3) `_plugin_engine_sh` counts `engine.sh` in the text once (more than 1,024: G-FAIL-03) and builds its forward pass over the `cd`s, and the `CDPATH`/`env -C` search, only on the first mention; a `cd` the mention cuts is read as `plain[:start]` read it, and the pass refuses a cwd of 4,096 bytes or more too. (4) S15's backstop is now `faulthandler.dump_traceback_later(exit=True)`, not a `threading.Timer`: exit 1 with "Timeout" and the stack, blocked by `engine.sh` as G-FAIL-04, not exit 2 with G-FAIL-03; `Watchdog.test_cli_backstop` changed in this green commit (a catastrophic regex instead of a sleep loop, exit 1 and "Timeout", and a cancelled backstop that lets the process live). (5) `ListingBound.test_find_protected_reads_the_deadline` counts the match calls (≤ 170): at red it passed through a later deadline read, so it was tightened before the red commit. (6) Correction to S14 (3): `_find_hits_protected` lowered each `-i*` pattern per file × test, not once, until this step | (1) doubling a variable to 32 KB alone substitutes about 65.5 KB, and a nested reading counts its words again, so 65,536 per call would refuse commands `test_substituted_total_cap` pins as allowed; 1 MiB still stops round 3's amplification (thousands of 32 KB segments) after about 32. (2) the at-cap 65,536-byte command (`CommandBound.test_raw_cap_initialized`, AC-2) spends 4.9 s in the quadratic-regex residual before the first segment, so a read there blocked it; chains amplify only from the second segment. (3) the pass and the search on every command cost hook latency (5 ms in the hook process). (4) a Python timer thread needs the GIL, which one regex C call holds: a bare `threading.Timer(0.5)` fired 4.2 s later, when `re.match(r"(a\|a)*b", "a"*26)` returned (scratch probe), so it covered no case the SIGALRM watchdog misses (check_bash runs on the hook's main thread), and it cost about 3 ms per pre-bash call (latency 2.1-2.3% above `main` without it, 4.4-5.7% with it); faulthandler's C thread needs no GIL. (6) review round 3 | 5c57dab |
| 2026-12-07 | S16 | Results of the round-3 verification. `make check` three times: 853 tests, OK, no `skipped=` (402 s, 400 s, 435 s); the corpus classes pass (911 entries unchanged). The strengthened `.aiops` find test fails with `_find_hits_aiops`'s per-entry read removed by hand (it names `'.'`, not `'.aiops'`), and passes with it. Round 3's inputs through `hooks/engine.sh pre-bash` (90 s cap; branch / `main`), host Python 3.14: `find . -path a`×7,000 `-delete`: G-FAIL-03 in 0.3 s / allowed after 34.6 s; `cd $b`×7,000 with a 32 KB `$b`, then `rm -rf .aiops`: G-FAIL-03 in 0.3 s / G-ART-05 after 3.4 s; 700 `cd`s and 1,000 `. ./engine.sh` (harmless): allowed in 0.6 s / 11.7 s; 2,300 mentions: G-FAIL-03 in 0.1 s / allowed after 18.0 s. Bash 3.2 image (musl Python 3.12): 0.7 s / 59.6 s, 0.6 s / 22.5 s, 1.2 s / 25.3 s, 0.2 s / 31.8 s. Image classes (`test_core`, `ExpansionBound`, `ListingBound`, `PatchBound`, `PathCap`, `Watchdog`, `CommandBound`, `EngineBounds`, 166 tests): `InnerLoopUnit`'s 17 (`make` missing) and **`CommandBound.test_raw_cap_initialized`**: the at-cap `echo a…` (65,536 bytes) spends 10.1 s in the quadratic-regex residual on musl Python 3.12, so S15's watchdog blocks it (G-FAIL-03 "10 s per call"; the host takes 5.2 s and allows it). Latency (medians, as S9, two passes): guard-bash +0.3%/+0.4% (init), -0.0% (plain); pre-bash +2.2%/+3.5% (init) and +2.9%/+2.7% (plain), 2-3 ms above `main`, while in-process `check_bash` over the corpus's 610 commands has the same median (14.0 vs 13.8 and 14.9 ms): above R-9's "no higher than `main`'s", as S14's +2.1% was | a finding for the review and the human: the musl at-cap block and the 2-3 ms latency | 5c57dab |
| 2026-12-07 | S16 | The human's decisions on the round-3 verification's two findings: the at-cap command blocked by the watchdog on musl Python 3.12 is accepted (the watchdog failing closed), and the slow regexes are named in `docs/architecture.md` Known gaps for 0026; the 2-3 ms pre-bash latency above `main` (in-process median unchanged) is accepted as per-process overhead and kept here | human decision before review round 4 | 5585f25 |
| 2026-12-07 | S17 | Results: CI on PR #47 (Python 3.12) failed `CommandBound.test_raw_cap_initialized`, the at-cap `echo a…` passing the 10 s watchdog; one regex, `FORMAT_TRAILER_RE`, cost 4.9 s of the host's 5.2 s (each other pattern under 0.01 s). With its literal checked first the at-cap command takes 0.2 s. This supersedes the human's earlier acceptance of the musl at-cap block (S16 decision row): the command is now decided as before on every host measured. The "uninitialized" half of the new test deletes `.aiops/` as the other `CommandBound` tests do, so the repo still counts as initialized (a tracked `.aiops/`); the condition runs only in an initialized repo | CI result; the human approved S17 | (this commit) |
