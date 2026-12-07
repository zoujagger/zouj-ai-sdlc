---
id: 0025
title: Bounded guard expansion and parsing, canonical order, test hygiene
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-07T09:27:01Z
approved-via: cli
approved-sha256: eeaf1c3adb2ddb367597f67caec00fd0566486889062ce254224e5751829bd9f
---

# Spec: Bounded guard expansion and parsing, canonical order, test hygiene

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
0.4.0 bounded the secret scan, but two fail-open routes remain in every repo with the plugin: the gate guard's own
glob expansion (`engine.sh pre-bash`) and guard-bash's parsing of the raw command can each run past Claude Code's
hook timeout, which lets the call through with every rule of that hook. This change bounds both (entries and time for
every glob the engine expands, a raw-command byte cap before any tokenizing, a linear heredoc pre-pass), caps
`ancestor_hit`'s listing by entries, makes every expansion's result and message independent of the filesystem's
listing order, and removes two tests that no longer check anything reliably. Released as **0.4.1**: no CLI, hook or
config interface changes; only commands past a bound are newly refused, and each refusal names the bound (intent:
Desired outcome).

## Requirements
- **R-1: the gate guard's glob expansion is bounded** (0023 follow-up 2; Known gaps "The engine's own glob
  expansion").
  - `guards._expand` (`lib/sdlc_engine/guards.py:1071`, today `glob.glob` at `:1088`) expands each glob on a bounded
    walker with the secret scan's limits (`secret_scan.SCAN_ENTRIES = 1024` directory entries traversed per glob,
    `SCAN_SECONDS = 5` per call, the deadline read before every entry), reusing or sharing `secret_scan._walk`
    (`secret_scan.py:125`) rather than a second copy.
  - `_protected_files_under` (`guards.py:1927`): its `glob(…, recursive=True)` (`:1937`) and its `os.walk` (`:1942`,
    which today `break`s silently after 2,000 directories, `:1943`) become one bounded walk per protected glob, from
    its literal prefix, matching what either matches today, with a **listing budget of 65,536 entries per walk**
    (`LIST_ENTRIES`, not 1,024: this repo's own `.git`, walked for the default `.git/*`, already holds 6,833 entries)
    and the call's deadline; running out **blocks** instead of returning a partial list. `_find_hits_aiops`'s
    `aiops.rglob("*")` (`:1118`) gets the same walk and budget.
  - **One clock per call:** the deadline is `time.monotonic()` at `check_bash`'s entry (`guards.py:989`) + 5 s
    (`SCAN_SECONDS`), pre-bash's own clock (a separate process from guard-bash), read before every entry and shared
    by every nested reading (`bash -c`, `eval`, `find -exec`, …) of the same call.
  - **The git lookups are inside the bound.** `_contains_protected`'s `git ls-files` (`:2018`) runs once per segment
    for all its directory targets (not once per target), with the time left before the deadline as its timeout; a
    timeout blocks like a walk past the deadline. Today `machine.git` (`machine.py:52`) turns a timeout into `None`,
    which reads as "nothing tracked" (fail open). A failure that isn't a timeout (not a git repo) keeps today's meaning.
  - Running out → a block with **`G-FAIL-03`** (reused, decided: open question 1), from `engine.sh pre-bash`, in every
    repo, `.aiops/` or not: the reason names the gate guard's expansion, the glob or target cut to 200 bytes
    (`core.model.short`) and the limit reached; the procedure is the scan's (narrow the glob or the path, or name the
    files). `defaults/rules` and `defaults/rules.md` `G-FAIL-03` widen from the secret-read scan to every glob and
    listing the engine bounds.
  - It covers each form listed in Known gaps: a glob in a brace list (`rm /{*,x}/*/…`), behind a variable
    (`d=/; rm $d*/*/…`), inside `bash -c '…'` and `eval '…'` (word and redirect target), attached to a short option
    (`cp -t/*/*/…`), and an argument of a command the scan counts as harmless but the engine as a write (`mkdir`).
  - Results are returned in name (code point) order, as `_walk` does (`secret_scan.py:150`), so `G-FILE-05` and every
    other message built from an expansion is the same whatever the filesystem's listing order.
- **R-2: the raw command is capped before any tokenizing** (0023 follow-up 1; Known gaps "guard-bash's quadratic
  parsing").
  - guard-bash (`core/rules/bash.py`) checks the **raw** command against 65,536 bytes before the fold, any pattern,
    the scan or the tokenizer; the existing folded check (`MAX_BYTES`, `:122`, `:224`) stays. Over it → `G-FAIL-05`
    with today's message shape (the bound named), stricter, logged.
  - `engine.sh pre-bash` (`cli.py:1189`, `guards.check_bash`), which has no cap today, applies the same raw cap first
    in `check_bash` (before `_scaffold_elsewhere`, the regexes and `shell.tokenize`), in every repo, → `G-FAIL-05`
    naming the bound.
  - The raw command is the hook's `command` string as received, measured in UTF-8 bytes (`surrogatepass`, as
    `_blen`). Bytes only (decided: open question 2): a line costs at least one byte, so the byte cap bounds lines too.
    No corpus entry changes: the longest guard-bash command is 19,903 bytes raw and folded alike.
- **R-3: the heredoc pre-pass is linear.** `shell._prescan` (`lib/sdlc_engine/shell.py:147`, run twice by `tokenize`
  at `:327`/`:331`) finds each heredoc delimiter without rescanning the remaining lines once per unmatched `<<`
  marker. Its tokens and heredoc spans are unchanged for every existing tokenizer test and corpus entry.
- **R-4: `ancestor_hit` is bounded by entries** (0023 follow-up 5). `secret_scan.ancestor_hit` (`:100`) stops reading
  a listing after `LIST_ENTRIES` (65,536) entries, every entry counted (the cost is the listing, not the directories
  kept), and blocks with `G-FAIL-03` naming the path and the entry limit, in addition to
  the per-entry deadline; it keeps sorting by name so the secret named is the first in code point order. The test
  docstring that says "bytes" (`tests/test_core.py:2345`) and any doc that says so are reworded to code point order.
- **R-5: listing-order tests.** `test_listing_order_is_canonical` (`tests/test_core.py:2342`, shell scan only) gains
  cases for guard-read's Grep and Glob (`ancestor_hit`) and for the gate guard's expansion (R-1, a `G-FILE-05`
  message), each run with `os.scandir` reversed and in its native order, asserting the same message.
- **R-6: growth tests, no absolute time.** R-2 and R-3 are covered by growth tests that compare sizes (a time ratio per
  doubling of the input, many `<<` markers followed by many lines, one unmatched marker per line, a long run of
  newlines), run on `tokenize` and on `guards.check_bash` (16, 32 and 64 KB), and never assert an absolute time. The
  marker shapes fail against the current quadratic `_prescan` (measured: `tokenize` takes 0.44 s, 1.94 s and 7.0 s at
  11, 22 and 45 KB of `cat <<E0 <<E1 …` then `x` lines, about 4x per doubling). The new `_prescan`'s output equals
  the old one's on every tokenizer test, every corpus command and a generated set of heredoc shapes (the old function
  kept in the tests as the oracle).
- **R-7: test hygiene** (0023 follow-up 4; 0024 follow-up 4).
  - `BashRule.test_constants_are_the_scripts_values` (`tests/test_core.py:1842`) and its helper
    `_script_definitions`, if nothing else uses it, are deleted (decided, intent OQ 2); `test_regexes_equal_bash`
    (`:1861`) and the guard corpus keep covering it.
  - `test_regex_growth_is_bounded` (`:2244`) drops its 0.5 s absolute ceiling (`:2281`, `:2285`) and keeps the
    growth ratio.
  - No test in `make check` skips on a host that has every documented dependency.
- **R-8: same decisions.** Every entry of `tests/fixtures/guard-corpus.json` replays with the same exit status, rule id
  and message; a changed one is only a stricter decision past a new bound, logged in the plan's Deviation log.
  Everyday commands stay allowed with no new message: `rm -rf build/*`, `ls src/**/*.py`, `mkdir -p a/b`, a normal
  heredoc (`cat <<EOF … EOF`), `git add -A`.
- **R-9: docs and release.** `docs/architecture.md`: the "Bounded." bullet says what each bound covers (the raw cap,
  the gate guard's expansion, `ancestor_hit`'s entry cap), the cap's description (`:78`-`:83`, today the folded
  cap only) is updated, and the Known gaps entries "The engine's own glob expansion" and "guard-bash's quadratic
  parsing" are removed or reduced to what stays open. `defaults/rules.md` (`G-FAIL-03`, `G-FAIL-05`) names the new
  bounds. `CHANGELOG.md` gets a **0.4.1** entry (security and DoS hardening, the new refusals, no interface change)
  that says the 0.4.0 cap (`:24`, `:53`, `:89`) bounded the folded command only; the plugin manifests' version is 0.4.1 (decided, intent OQ 3).
- **Non-functional:** stdlib only, Python ≥ 3.9; test-first (each failing case before `lib/` changes, CLAUDE.md rule
  2); every block states the reason and the procedure; regexes in variables in shell; Bash 3.2 behaviour unchanged;
  each new bound ends well before Claude Code's hook timeout on top of the 10 s list deadline
  (`core/lists.py:23`); the median latency of the guard-bash and pre-bash hooks on the corpus is no higher than
  `main`'s (measured in the plan's verification); `make check` and `make validate` pass.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given a repo with or without `.aiops/` and a Bash command whose glob the gate guard expands over a huge
  tree, in any form listed in Known gaps (`rm /{*,x}/*/*/*`, `d=/; rm $d*/*/*`, `bash -c 'rm /*/*/*'`,
  `cp -t/*/*/* f`, `mkdir /*/*/*/x`, each followed by `; rm -rf .aiops`), when `engine.sh pre-bash` checks it, then
  it blocks with a `G-FAIL` message naming the glob and the limit reached, well before the hook timeout, and a
  `G-FILE-05` or `G-FAIL` message is the same whatever order the filesystem lists directories in.
- **AC-2**: Given a command whose raw text is over 65,536 bytes, including one under the cap only after whitespace
  folding (a long run of newlines), when guard-bash and `engine.sh pre-bash` check it, then each blocks it with
  `G-FAIL-05` naming the byte bound, before tokenizing. Given a command under the cap with many unmatched `<<` markers
  followed by many lines, then neither blocks it for its size: it is parsed and decided as today, and the tokenizer's
  time grows linearly with the command's size.
- **AC-3**: Given a Grep or Glob whose root directly holds more entries than the listing's entry limit, or holds two
  secret directories, when guard-read checks it, then it blocks with a `G-FAIL` message naming the path and the limit
  in the first case, and names the same secret (the first by code point) whatever the filesystem's listing order in
  the second.
- **AC-4**: Given the recorded guard corpus and everyday commands (`rm -rf build/*`, `ls src/**/*.py`, a normal
  heredoc), when they run through the hooks, then every corpus entry gets the same exit status, rule id and message
  (or a stricter one logged in the plan) and the everyday commands are allowed as before.
- **AC-5**: Given the release, when a maintainer runs `make check` on WSL, macOS or CI and reads the docs, then no test
  is skipped for want of a removed script and no test fails on a slow host for an absolute time, and
  `docs/architecture.md`, `defaults/rules.md` and the CHANGELOG's 0.4.1 entry describe the new bounds with the two
  closed Known gaps removed.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ **What a new block message shows** (policy-security): a `G-FAIL-03`/`G-FAIL-05` message names the glob, path or
  bound the call itself gave, and the limit reached; never a listed entry's name beyond what 0.4.0's `ancestor_hit`
  already names (the secret directory and its pattern), and never file contents → R-1, R-2 and R-4 build the reason
  from the call's own words and the constants → zoujagger, at the review.
- ⚠️ **A git lookup that times out reads as "nothing tracked"** (architect): `machine.git` (`machine.py:52`-`:58`)
  returns `None` on `TimeoutExpired`, and `_contains_protected` (`guards.py:2018`) then finds no tracked protected
  file, so a delete it should refuse (G-FILE-05) is allowed: a fail-open route next to the ones the intent names →
  R-1 runs the lookup under the call's deadline and blocks on a timeout (G-FAIL-03); a non-zero exit (not a git
  repo) keeps today's meaning → **in scope as R-1** (zoujagger, 2026-12-07: a fail-open bug on G-FILE-05 belongs in this hardening patch).
- ⚠️ **New refusals in every repo** (architect): each bound refuses commands that run today, in repos without `.aiops/`
  too → the limits are chosen so nothing the 0.4.0 scan allows for the same word is newly refused (the same
  1,024-entry `_walk` per glob), listings and protected-file walks get 65,536 entries, everyday commands are pinned
  (R-8), and every new refusal is logged in the plan as stricter → zoujagger, at the plan.
- ⚠️ **Margin rests on an unconfirmed timeout** (architect): the 60 s PreToolUse timeout is an assumption written in
  `core/lists.py:23`, not set in `hooks/hooks.json` → **confirmed 60 s** (zoujagger, 2026-12-07); `hooks.json` unchanged.
- **Risk: medium** (architect). The change is in the always-on safety guards of every repo with the plugin, and closes
  fail-open routes (a hook past its timeout lets the call through, every rule of that hook included). It touches no
  auth, signing, approval, CI audit or stored data, and only adds refusals, so a defect shows as a false block, not as
  a gate opened: the key policy and the signer audit stay the backstop. Not `high`.

## Architecture
```mermaid
flowchart TD
  C[Bash call] --> GB[guard-bash: raw cap, folded cap] --> S[secret scan: _walk, 1,024/glob]
  C --> PB[engine.sh pre-bash: raw cap in check_bash] --> T[tokenize: linear _prescan]
  T --> X[_expand: _walk, 1,024/glob, name order]
  T --> P[protected walks 65,536, one git ls-files per segment]
  X --> D{limit or 5 s deadline passed?}
  P --> D
  D -- yes --> F[BLOCKED G-FAIL-03, exit 2]
  D -- no --> R[rules decide as today]
  GB -- over 65,536 raw bytes --> F5[BLOCKED G-FAIL-05, exit 2]
```

**Components and changes** (each traced to its AC):
- **Raw cap** [AC-2]. guard-bash: `core/rules/bash.py:219` `decide` measures `call.content` before `forms` (`:223`) and
  keeps the folded check (`:224`); the scan's `tokenize` (`secret_scan.py:251`) then only ever sees ≤ 64 KiB.
  pre-bash: the same constant and message at the top of `guards.check_bash` (`guards.py:989`), rendered by
  `guards._block` (`:49`) as `G-FAIL-05`, so `engine.sh` (`hooks/engine.sh:36`) passes exit 2 through.
- **Linear `_prescan`** [AC-2]. Today the body skip (`shell.py:212`-`:223`) rescans the remaining lines once per
  heredoc marker that has no delimiter line, so M markers before L lines cost M×L. The new pass builds, once per call,
  an index from each candidate delimiter line (the stripped text of each logical body line, continuation joins
  applied where the body is unquoted) to its sorted line numbers, and finds a marker's delimiter by a bisect from the
  current line; a marker with no entry is "no delimiter line" at once. Outputs equal the old function's (R-6 oracle).
  `tokenize` (`shell.py:327`, `:331`) still runs it twice: a constant factor.
- **Bounded expansion** [AC-1]. `guards._expand` (`:1071`) replaces `glob.glob` (`:1088`, its only call) with
  `secret_scan._walk` (`secret_scan.py:125`), which returns what `glob.glob` returns, sorted per directory
  (`:150`), with the 1,024-entry budget and a deadline. Probed: in a repo without `.aiops/`, all six Known-gaps forms
  (`rm /{*,x}/*/*/*`, `d=/; rm $d*/*/*`, `bash -c 'rm /*/*/*'`, `cp -t/*/*/* f`, `mkdir /*/*/*/x`,
  `echo x > /*/*/*`) reach this one call, so one change covers them with and without `.aiops/`.
- **Bounded listings** [AC-1, AC-3]. `_protected_files_under` (`:1927`) and `_find_hits_aiops`'s `rglob` (`:1118`)
  walk on a bounded `os.scandir` loop (`LIST_ENTRIES` = 65,536 per walk, the deadline per entry);
  `secret_scan.ancestor_hit` (`:100`) counts every entry of its listing against `LIST_ENTRIES`; all keep sorting by
  name. Both constants live in `secret_scan.py` next to `SCAN_ENTRIES` (`:52`).
- **One deadline per pre-bash call** [AC-1]. Set at `check_bash`'s entry (`time.monotonic()` + `SCAN_SECONDS`, 5 s),
  held for the call (a context variable, reset in `finally`, so in-process tests don't leak it) and read by every
  walk and git lookup, nested `_check_command` readings (`:2053`-`:2168`) included. `errors.ScanBounded` raised
  anywhere is caught in `check_bash` and rendered as `G-FAIL-03` with a gate-guard reason; without that catch it would
  reach `cli.hook` (`cli.py:1044`) as `G-FAIL-01` "the guard crashed", which is closed but names the wrong cause.
- **Git lookups** [AC-1, AC-4]. `_contains_protected`'s per-target `git ls-files` (`:2018`; 2.5 ms each in this repo,
  more on a large index, so 1,000 targets of `rm -rf build/*` would cost seconds) becomes one call per segment over
  its directory targets, attributed to each target in order, so the message is unchanged; its timeout is the time
  left, and a timeout blocks (flag above).
- **Tests** [AC-3, AC-5]. R-5's order cases reverse `os.scandir` (as `tests/test_core.py:2342` does);
  R-7 deletes `test_constants_are_the_scripts_values` (`:1842`) and the 0.5 s ceiling of
  `test_regex_growth_is_bounded` (`:2281`, `:2285`), and R-6 adds the growth tests.

**Bounds and margin** (open questions 3 and 4). guard-bash: its lists' 10 s deadline (`core/lists.py:23`), the scan's
5 s on the same clock, the tokenizer linear on ≤ 64 KiB (today 7.0 s at 45 KB of markers, ~15 s at 64 KiB, unbounded
above). pre-bash: its own 5 s, then at most one entry or the rest of a git call. Matching hooks are separate processes,
so each ends by about 10 s (guard-bash) and 5 s plus startup (pre-bash), against the assumed 60 s timeout: a margin of
6x or more.

**Rule ids** (open question 1). The engine's walk is the scan's walk (`_walk`), with the scan's limit, reason shape
and procedure, so a distinct id would split one bound across two `sdlc why` pages. `G-FAIL-03` is a `safety
every-repo` rule (`defaults/rules:94`) that no allowance reaches, as the new refusals must be. The raw cap is an input
over a bound, `G-FAIL-05`'s existing case (`defaults/rules.md`).

**Alternatives considered:**
- *A hard timer around the whole hook* (`signal.alarm` in `cli.hook`, or `timeout` in `engine.sh`): bounds every path
  at once, but `G-FAIL-04`/`G-FAIL-05` would not name the glob, `signal.alarm` can't interrupt a C-level `scandir`,
  and it hides which step is unbounded. Kept as defence in depth for a later intent, not instead.
- *Skip expansion past the limit and judge the literal word*: fails open (an unexpanded `/*/*/*` names no protected
  directory), the class this intent closes.
- *1,024 entries for every listing*: refuses `find . -name '*.pyc' -delete` in this repo (its `.git` holds 6,833
  entries) and a Grep over a system directory of more than 1,024 entries (`/usr/bin` holds 990 here, more on most
  desktops): new false positives on everyday commands, against R-8.
- *A line cap next to the byte cap*: redundant once `_prescan` is linear (a line costs a byte), and one more message.
- *`glob.glob` with a counting `os.scandir` patch*: global monkey-patching in a hook process; `_walk` already exists,
  is tested, and is the scan's.

**ADRs:** none. Every choice is a constant or a function body, reverted by a patch release, and none changes a
documented interface (exit codes, rule ids, config).

## Rollout & rollback
- **Release 0.4.1** (R-9): the plugin manifests' version, the `CHANGELOG.md` entry, and an annotated tag `v0.4.1` (as `v0.4.0`) after the
  PR merges; consumers get it with `/plugin update` (and a re-pin of `ZOUJ_SDLC_REF` where CI pins it). No migration,
  no config, no feature flag: the bounds are constants.
- **Rollback:** revert the merge commit on `main` and release **0.4.2** (`git revert -m 1 <merge-sha>`); the `v0.4.1` tag
  never moves. A consumer pins `ZOUJ_SDLC_REF=v0.4.0` (or the 0.4.0 plugin) meanwhile; that reopens the fail-open
  routes, so it's a stopgap.
- **Watch:** after release, false blocks reported as `G-FAIL-03`/`G-FAIL-05` on everyday commands (`sdlc feedback`,
  issues), the corpus and `make evals` on CI, and the median guard-bash and pre-bash latency on the corpus against
  `main`'s (R-9's non-functional measure, in the plan's verification).

## Open questions
- [x] **Rule id for an expansion that runs out (R-1, R-4):** **reuse `G-FAIL-03`** (architect): the engine reuses the
  scan's `_walk`, limit, reason shape and procedure, so one id keeps one bound on one `sdlc why` page; `G-FAIL-03` is
  every-repo safety and never allowance-liftable. `defaults/rules` and `rules.md` widen its text to "every glob and
  listing the engine bounds". The reason itself names which guard stopped (the scan or the gate guard's expansion).
- [x] **Raw cap unit (R-2):** **bytes only, 65,536** (architect): each line costs at least a byte, so the byte cap bounds
  the line count, and R-3 makes the pre-pass linear in both. Measured today: 0.44 / 1.94 / 7.0 s at 11 / 22 / 45 KB of
  markers then lines (quadratic); a long run of newlines is already linear (0.13 s at 32 KB).
- [x] **Limits for the gate guard (R-1):** (architect) `_expand` reuses **1,024 entries per glob** (the scan's, so for
  a word both expand the engine refuses nothing the scan allows) and **5 s per call on pre-bash's own clock**, started
  at `check_bash`'s entry. An everyday `rm -rf build` never reaches `_protected_files_under`: a plain delete goes
  through `_contains_protected` (`git ls-files`, no walk); only a filtered `find … -delete` walks. That walk covers the
  protected globs' literal prefixes, `.git` for the default `.git/*` (6,833 entries in this repo), so it gets its own
  **65,536 entries per walk**, as do `_find_hits_aiops`'s walk and `ancestor_hit`'s listing; the git lookups run once
  per segment, inside the deadline.
- [x] **Claude Code's hook timeout:** **60 s, confirmed** (zoujagger, 2026-12-07): Claude Code's default, which
  applies because `hooks/hooks.json` sets no timeout on the PreToolUse hooks (only stop-verify, `"timeout": 600`).
  `hooks.json` stays untouched in 0025 (no interface change). The bounds end by about 10 s (guard-bash) and 5 s
  (pre-bash), a margin of about 6×
