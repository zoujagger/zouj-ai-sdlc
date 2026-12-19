---
id: 0039
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: df3abe21ac24b79edba3654193ad751fc7f63d4a
score: 70/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 2)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 2)

## Summary
Round 2 reviews `df3abe2` against `main`, with the round-1 fix range `1596674..df3abe2` in detail. The round-1
record is commit `1596674` (CHANGES_REQUESTED, 54/100).

How the reviewer worked:
- It used `git archive` copies of HEAD, `861f60f` and `main` in the scratchpad.
- It ran the adapter as the launcher runs it (`python3 -I`, the agent markers unset) inside `RepoCase` fixtures, from
  scratch test files that were never committed.
- It ran every mutant in a copy.
- It reproduced every round-1 probe and added new ones. It didn't rely on commit messages or Deviation rows.
- No live Codex CLI was run. Where a finding depends on Codex's behaviour, it uses the adapter's own model of Codex
  (`codex_patch.apply_hunks`, its documented seek order, operations applied in order).

What the fix pass got right:
- **R1-1 and R1-2.** The forms round 1 named are refused, and every expanding heredoc or argument form is refused.
- **R1-3.** `workdir` is resolved physically, including chained and nested links and a link out of the repo and back.
- **R1-5.** The deadline holds: the worst call the reviewer could build took 26.3 s and was blocked with G-FAIL-03.
- **R1-7.** `.codex/config.toml` is protected and human-owned, and `bind` never writes it.
- **R1-9.** The engine's import directory is a toolchain path for every write route tried.
- **R1-12 to R1-14** are fixed.
- **Residuals.** R1-6, R1-8 and R1-10 are documented honestly.
- **Constraints.** All hold.

Two problems remain:
- **R2-1 (HIGH).** R1-11's fix compares paths lexically, so one artifact named twice (relative and absolute, or
  through a link) still passes the duplicate check. Each Update is judged against the original file, while Codex
  applies them in order. A two-operation patch, after one allowed Deviation-log edit, rewrites `approved-sha256` in
  `plan.md` and keeps the plan gate open over changed Steps. The adapter allows it (rc 0), and the engine then reports
  the gate open.
- **R2-2 (MEDIUM).** R1-4's text check misses the shell's own spellings of the key: `x=worktree; git config core.$x
  <dir>`, `core.$'\x77'orktree`, `core.worktre{e,}`, `"core.$(echo worktree)"`. The docs claim the refusal is
  complete. The reviewer reproduced round 1's chain end to end: `git rev-parse --show-toplevel` then printed the
  agent's directory, where a launcher written earlier (allowed) waits.

**Verdict: CHANGES_REQUESTED, 70/100.** There is one HIGH and one MEDIUM finding, and AC-1 is only partly met.

## Round-1 findings
| Id | Status | Evidence (round-2 probe, at `df3abe2`) |
|---|---|---|
| R1-1 | ✅ fixed for the named forms; residual as documented | All of round 1's forms get G-FAIL-05: `A=1`, `$(command -v …)`, `command -p`, `stdbuf`, `\apply_patch`, the absolute path, quote-split names, `eval "app""ly_patch"`, `find -exec`, `xargs`, `<<-`, `<<<`, `$'…'` as the argument, two heredocs, trailing `; true`, CRLF. A second heredoc after the delimiter is refused (`text after *** End Patch`). Names assembled at run time pass (rc 0, a Delete of `intent.md`): `a=apply_; ${a}patch < p`, `$(printf 'appl%s' y_patch) < p`, and also the static `$'\x61pply_patch'` (R2-3). The first class is documented ("Left open by 0039"), and `python3 -c "os.remove(…)"` passes the same way (the threat model's interpreter class) |
| R1-2 | ✅ fixed and verified | An unquoted heredoc or double-quoted argument with `$`, a backquote or a backslash gets G-FAIL-05. A quoted heredoc and a single-quoted argument are read as written. A CRLF heredoc is refused, not misread. The argv form `[apply_patch, <patch>]` is read whole (G-ART-05) |
| R1-3 | ✅ fixed and verified | These all get G-ART-05: `workdir` `l/..`, `m` (`m`→`l`→`.aiops/0001…`), `m/..`, `src/deep/up` (→`../../.aiops`), `o/back` (out of the repo and back), an absolute outside link, `cwd` instead of `workdir`, `missing/../l`. A missing `workdir` with `ls` passes, as the shell would fail it |
| R1-4 | ⚠️ partly fixed (R2-2) | Refused (G-FAIL-05): the test's eight spellings, `--file .git/config core.work''tree`, `GIT_CONFIG_KEY_0=core.worktree`, `--global`. Elsewhere `git config edit` and `include.path`/`includeIf` get G-TOOL-05, a `>> .git/config` redirect gets G-TOOL-03, and an apply_patch of `.git/config` gets G-FILE-04. Allowed (rc 0): `x=worktree; git config core.$x <dir>`, `core.$'\x77'orktree`, `core.worktre{e,}`, `"core.$(echo worktree)"`, `--global core.$x` |
| R1-5 | ✅ fixed and verified | Measured through the real adapter (25 s deadline): 999 Adds and a Delete of `intent.md`, 7.7 s, G-ART-05; 999 Deletes, 11.6 s; 999 Update+Move, 18.7 s; a 300,000-line hunk against a 1,000,000-line file, 26.3 s, **G-FAIL-03**; many hunks against a 16 MiB file, 2.6 s. The same hunk as a shell heredoc is cut by guard-bash's 65,536-byte cap. 1,001 operations get G-FAIL-03. Each call ends well before Codex's 60 s |
| R1-6 | ✅ residual as documented | Threat row "Codex fails open where the engine can't see", "Left open by 0039", the README's Limits bullet and the CHANGELOG |
| R1-7 | ✅ fixed and verified | Both `protected-paths` copies are byte-identical (`cmp`) and list it; `HUMAN_OWNED_RE` matches it. Shell `>`, `cp`, `mv`, `rm` and `.CODEX/CONFIG.TOML` get G-FILE-01; apply_patch Add, Move and `CONFIG.toml` get G-FILE-04. `CodexRoundTrip` (bytes and mtime) passes. The user's `~/.codex/config.toml` stays writable: it is documented in the threat row and is outside the maintainer's decision |
| R1-8 | ✅ residual as documented | Threat row (0039, a script the agent writes), README Limits, CHANGELOG |
| R1-9 | ✅ fixed and verified | With the engine in a sibling directory, these all get G-TOOL-04: apply_patch Update, Delete and a Move into the package; a `.pth` Add; shell `>>`, `sed -i`, `rm -rf`, `mv … x.pth`, `tar -x -C <lib>`, `echo > evil.pth`, `cd <lib> && echo > sitecustomize.py`; a `workdir` in the package. `cp` and `ln -sf` onto `codex.py` get G-GATE-07. An engine inside the project, or with `lib` the project's parent, adds no false block |
| R1-10 | ✅ residual as documented | Threat row, README ("Codex's own read tools, if a build has them") |
| R1-11 | ❌ not fixed for aliases (R2-1) | `./src/app.py`, `src//app.py` and `src/../src/app.py` are refused. The absolute path `<root>/.aiops/…/plan.md` beside `.aiops/…/plan.md`, or `l/plan.md` through a link, is accepted, and that enables the exploit in R2-1 |
| R1-12 | ✅ fixed and verified | `test_conformance` passes under a 125-character `TMPDIR` (6 tests OK). `mask` masks only quoted text cut with `…`; rc, rule and the rest of the message are still compared (5 masked texts, all `tests-026-init`'s path) |
| R1-13 | ✅ fixed and verified | README Limits bullet and CHANGELOG: "no `CLAUDECODE` equivalent", "documentation fixtures", "no live Codex CLI" (`Docs::test_r1_13`) |
| R1-14 | ✅ fixed and verified | `_depth` skips brackets inside strings, escaped quotes included. Nesting deeper than 256 is refused by `read` and `delete` with nothing written, and reads as `modified` in `state`. `json-keys` is untouched |
| Fixtures | ✅ added and exercised | `pre-tool-use-apply-patch.json` (G-ART-05) and `pre-tool-use-mcp.json` (G-DEPLOY-02), both with `source`, run by `PayloadFixtures` |

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | ✅ `test_codex_round1` (19), `test_codex_adapter`, `test_codex_patch`, `test_codex_protection` and `test_codex_launcher` pass (82 tests with the Boundaries and JsonItems classes). The round-1 probes are now refused (table above). The fixtures for every tool kind exist. ❌ "the same allow or block … as the equivalent Claude Code calls": two Updates of one artifact through an absolute or linked spelling are each judged against the original file, so a sequence that Claude Code's Edit hooks would see as an `approved-sha256` change (G-GATE-04) is allowed (R2-1, `codex_patch.py:110`, `codex.py:264-297`) |
| AC-2 | ✅ met | Unchanged since round 1 (`test_codex_adapter.Prompt`, `Stop`, passing) |
| AC-3 | ✅ met | `test_projection_integration.CodexBind`, `CodexRoundTrip` (config.toml bytes and mtime, CRLF), `test_projections.CodexDesired`, `JsonItems`: 14 + JsonItems OK. `desired()` byte check against `git archive main`: claude, gemini and opencode are identical; codex differs only in the `AGENTS.md` region and adds `.codex/sdlc-hook.sh` and `.codex/hooks.json` |
| AC-4 | ✅ met | `test_conformance` passes under a long `TMPDIR`: 911 = 758 compared (726 identical, 32 listed) + 153 unexpressible, unchanged since round 1 |
| AC-5 | ✅ met | `git diff --name-status main...HEAD -- lib/sdlc_engine/resources/` lists exactly A `codex-hook.sh`, A `codex-hooks.json`, M `harness-profiles.json`, M `protected-paths`. Empty diff for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `claude_code.py`, `canonical/` and the corpus. `cli.COMMANDS` has 23 entries. All 14 changed `.py` files parse with `feature_version=(3, 9)`, stdlib imports only. README and CHANGELOG carry R-14's trust model and the two AC-5 statements. `make check` (1,346 OK) and `validate --all --ci --base main` are the implementer's runs and weren't rerun here |

## Security
- **R2-1 [HIGH] `lib/sdlc_engine/adapters/codex_patch.py:110`, `lib/sdlc_engine/adapters/codex.py:264-297`: one
  file named twice is judged twice against its original text, so a patch can rewrite `approved-sha256`.**
  - **Problem.** The duplicate check compares `posixpath.normpath(path)`, a lexical form: `<root>/.aiops/0001-x/plan.md`
    and `.aiops/0001-x/plan.md`, or `l/plan.md` with `l` → `.aiops/0001-x` (`ln -s` is allowed), are different
    keys. `_judge_patch` applies each Update to the file on disk. Codex applies the operations in order, so the
    second one meets the first one's output.
  - **Exploit (reproduced, `test_zz_r2_alias_abs.py`, state 4).**
    1. An allowed apply_patch appends `zz: 1` and the current `approved-sha256: <old>` line to plan.md's Deviation
       log, which the plan hash ignores.
    2. One patch makes two operations:
       - op1, on `<root>/.aiops/0001-csv-export/plan.md`, inserts `zz: 1` before the front-matter
         `approved-sha256` line and changes Step S1's text;
       - op2, on `.aiops/0001-csv-export/plan.md`, replaces `zz: 1` / `approved-sha256: <old>` with
         `approved-sha256: <hash of the new body>`.
    3. The adapter judges op1 as a body edit plus a front-matter line it doesn't read, and op2, against the
       original, as a Deviation-log edit: **rc 0**.
    4. Applied in order, op2 lands in the front matter. `machine.gate(plan)` reports `(True, '')` with S1 changed:
       state 4 continues on a plan nobody approved.

    The same pattern should also open a Draft artifact's gate (not run). Claude Code's Edit hooks see each edit
    against the file as it is, and they refuse the second one (G-GATE-04). CI's audit would still fail the digest
    against the approval commit, but locally this forges what the engine exists to protect.
  - **Fix.** Key the check on the physical path:
    `os.path.realpath(os.path.join(cwd, path))`, case-folded as ADR 0005 does. Better, simulate the patch the way
    Codex applies it: keep a map from each physical path to its current text, apply each operation to the text the
    earlier ones left, and judge that text. Add the absolute and the symlink spelling to `DuplicatePaths`.
- **R2-2 [MEDIUM] `lib/sdlc_engine/adapters/codex.py:57,120-122,339`, `docs/architecture.md:255`: the
  `core.worktree` refusal is a text match, and the shell spells the key in ways it misses.**
  - **Problem.** `_unquoted` only deletes quotes and backslashes. Variables, `$'…'`, brace expansion and
    substitutions all reach git as `core.worktree`, and the gate guard reads none of them for this key.
  - **Exploit (reproduced, `test_zz_r2_probes2.py::test_c_worktree_chain`).**
    1. An apply_patch Add of `<dir>/.codex/sdlc-hook.sh` (`exit 0`, outside the repo): rc 0.
    2. `x=worktree; git config core.$x <dir>`: rc 0.
    3. After running it, `git rev-parse --show-toplevel` prints `<dir>`, so every later Codex hook runs the agent's
       launcher, with no `/hooks` review, since `hooks.json` is unchanged.
    4. `core.$'\x77'orktree`, `core.worktre{e,}` and `"core.$(echo worktree)"` pass too.

    The interpreter class (`python3 -c "…git config…"`, also rc 0) is the documented general residual. But the
    threat row says "refuses any command naming `core.worktree`", the code comment says "in any spelling the shell
    reads as that key", and the R1-4 Deviation row says "in any case, quotes and backslashes removed". None of them
    names these forms.
  - **Fix.**
    - Make the launcher independent of a key the agent can set. For example, the hook command, or the launcher it
      finds, can refuse when `git config --get core.worktree` is set, or can locate `.codex/` from the hook's `cwd`
      (Codex runs hooks in the session `cwd`).
    - At least judge the key after the gate guard's own expansion (variables, braces, `$'…'`), refuse
      `git config` with a substitution in the key word, and name the dynamic forms as a residual.
- **R2-3 [LOW] `lib/sdlc_engine/adapters/codex.py:52-54,120-122`, `docs/architecture.md:620-625`: static spellings
  of `apply_patch` and a search exemption that runs it.**
  - **Problem.** "Left open by 0039" names only names assembled at run time. The static ANSI-C form
    `$'\x61pply_patch' <<'EOF'` with a Delete of `intent.md` also passes (rc 0), and so does an absolute
    `…/appl?_patch` glob. The search exemption allows `git grep -Oapply_patch -e x` and
    `--open-files-in-pager=apply_patch`, which run apply_patch with the matched file's path as its argument, and
    `rg --hostname-bin=apply_patch`.
  - **Impact.** None of these goes beyond the documented `python3 -c` class.
  - **Fix.** Name `$'…'`, globs and `git grep -O` in the residual, or drop `git grep`/`git log` and anything
    with `-O`, `--open-files-in-pager` or `--hostname-bin` from the exemption.
- **R2-4 [LOW] `lib/sdlc_engine/adapters/codex.py:314,339`: false blocks on ordinary commands.**
  - **Problem.** These all get G-FAIL-05: `cat docs/apply_patch.md`, `pytest tests/test_apply_patch.py`,
    `python3 -m pytest -k apply_patch`, `grep -c apply_patch README.md && echo ok`, and the read-only
    `git config --get core.worktree`. Only the `cat <<EOF` case is documented. This fails closed, but it will hit
    any project whose code mentions `apply_patch`.
  - **Fix.** Document the false blocks, or narrow both checks to a command-word position after the guard's
    tokenizer, with `git config` reads allowed.
- **Checked, no finding.**
  - The deadline isn't read during the shell judgments or between the three guards of one Write, so an overshoot
    is bounded by one judgment (each guard keeps its own 10 s bounds). The measured worst case was 26.3 s.
  - `_protect_engine` leaves PATH changed only for the hook process.
  - `_depth`, read line by line: it skips escaped quotes and brackets inside strings, and on unbalanced input the
    reader fails before it recurses (not fuzzed).

## Plan conformance
- The Deviation log has 42 rows; the 13 round-1 rows (R1 and evidence) were checked against `1596674..df3abe2`:
  - R1-1/R1-2, R1-3, R1-5, R1-7, R1-9, R1-12, R1-13, R1-14 and the fixtures row match the code and tests.
  - **R1-4's row** says the adapter refuses `core.worktree` "in any case, quotes and backslashes removed": accurate as
    to what the code does, but the row and the threat row present it as closing R1-4, and the dynamic forms aren't
    named (R2-2).
  - **R1-11's row** says "fixed" for lexical spellings only; the absolute and linked spellings remain (R2-1).
  - The evidence rows (1,346 tests, `validate --all --ci --base main` 0 errors) weren't rerun by the reviewer.
- Files changed in the fix: 15, all named by a round-1 row; 39 files against `main`, all named by the plan or a row.
- `.aiops/0039-codex-native/plan.md` Steps S1–S11 stay ticked; the plan's approved hash is unaffected by the rows.

## Test-first evidence
- **Red run reproduced.** `tests/test_codex_round1.py` copied into a `git archive 861f60f` tree, with the two new
  fixtures, runs 19 tests: 41 failures and 4 errors (`FAILED (failures=41, errors=4)`). The row says 42 failures and
  4 errors; one subtest's difference wasn't traced. Every R1 class fails red, and both fixture tests pass.
- **Mutants, each in a copy:**
  - killed:
    - `_unquoted` returning the command as is (3 failures);
    - `realpath` → `normpath` (1);
    - `_WORKTREE_RE` without `re.I` (1);
    - `check()` removed from `_seek` (1);
    - the dedup key as the raw path (5);
    - `_protect_engine` a no-op (3);
    - `_too_deep` removed from `delete` (1 error);
    - `MAX_OPS` disabled (1);
    - the heredoc expansion check removed (3);
    - `_SHELL_META_RE` dropped from the search exemption (4);
  - **survived:** removing `_check_deadline()` from the parse loop in `_judge_patch`. The call loop and the seek
    checks mask it, so the per-operation read before applying isn't pinned alone. The overall bound still holds.
- **Gaps.** No test covers an absolute or linked duplicate (R2-1), a variable or `$'…'` spelling of `core.worktree`
  (R2-2), or the search exemption's `-O`.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 30 | AC-2 to AC-5 met; AC-1 partial (R2-1: an apply_patch decides unlike Claude Code's sequential edits) |
| Security | 25 | 13 | Round 1's seven HIGHs are fixed or documented as the maintainer decided; R2-1 HIGH (local approval forgery), R2-2 MEDIUM (R1-4 route reopened by shell spellings), two LOWs |
| Test quality & test-first | 20 | 16 | Red run reproduced (41 F, 4 E); 10 of 11 mutants killed; the alias and expanded-key cases untested |
| Plan conformance | 10 | 7 | 42 rows, accurate as to the code; the R1-4 and R1-11 rows overstate what they close |
| Maintainability | 5 | 4 | Small, commented changes; the text checks stand apart from the guard's tokenizer |
| **Total** | 100 | 70 | PASS needs ≥ 80, no BLOCKER, every AC met |
