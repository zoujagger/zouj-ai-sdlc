---
id: 0037
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: a7aa127fc2fb23818d2a32aac8f58d41cfd13b1e
score: 93/100
reviewers: code-reviewer, security-reviewer, verifier (fresh-context subagent, round 2); the implementing session reran N-1, make check and the CI audit
created: 2026-12-18
---

# Review: First harness projections from canonical sources (round 2)

## Summary
Round 2 reviews `a7aa127` against `main`, focusing on the round-1 fix commits `440d247` (red tests) through
`a7aa127`. History: round 1 was CHANGES_REQUESTED, 77/100, at `60cfa94`.

The reviewer reproduced each fix independently: scratch repos, the in-process `cli.main` with a patched
`projections._version`, and a scratch worktree at `440d247`. It didn't trust commit messages or plan rows.

All eight round-1 findings are fixed:
- co-owned `.agents/` files upgrade across a version bump;
- a 0.6.0-style ledger gets its missing projected files from `upgrade` and `repair`;
- the new tests exercise `upgrade`, `repair` and `list-installed`, and mutants fail them;
- the warning, unbind and hint messages are truthful.

No MEDIUM or higher finding is open. Round 2 adds three LOWs and two INFO notes:
- R-13 can be sidestepped by a wildcard in the first word (N-1, reproduced by the implementing session too);
- M-1 reads its harnesses from ledger entries that fail validation (N-2);
- H-1's refusal branch has no test (N-3).

**Verdict: PASS, 93/100.** The human decides the merge.

## Round-1 findings
| Finding | Status | Evidence |
|---|---|---|
| H-1 co-owned upgrade | ✅ fixed | Setup: `init`, `bind codex`, `bind opencode`, `_version` patched to 0.7.0. `list-installed` shows `stale` for both owners of `sdlc-onboard/SKILL.md`. `upgrade --yes` writes `tree/v0.7.0` and re-records both owners (sha equals the disk, version 0.7.0). `bind codex` then says "already current". An edited shared file is kept by upgrade, bind and repair. A co-owner wanting other bytes, or owners with different recorded shas, are refused with nothing written. Fake and md-region-only co-owners are refused. With all 28 shared files stale: `upgrade --yes` 0.42 s, `list-installed` 0.16 s. |
| M-1 missing projections | ✅ fixed (creation); removal deferred and logged | From a 0.6.0-style ledger: `upgrade --dry-run` lists `+ project` lines and writes nothing. `upgrade --yes` and `repair --yes` create and record the files. An unrecorded user file is named (`! not projected …`) and kept. A rerun says "Nothing to upgrade". All three harnesses together give 97 files (28 + 28 + 41). Run by the agent in a locked state, it writes nothing and prints the human's command. After `unbind codex`, `repair` creates nothing. Removing files a release no longer wants is deferred (Deviation row, "Left open by 0037"). |
| M-2 lifecycle tests | ✅ fixed | `CoOwnedUpgrade`, `MissingProjections` and `LifecycleOnProjections` run `upgrade`, `repair` and `list-installed`, asserting the output text. Mutants fail them: dropping `also`, dropping the missing-file planning (4 tests), suppressing `stale` (2 tests). |
| L-1 plugin detection | ✅ fixed | `enabledPlugins` only. No settings, `false`, a symlinked file or `.claude` folder, a file over 1 MiB, or the string `"true"` all give False. A project, local or user `true` gives True. Two edge cases under N-4. |
| L-2 interpreter check | ✅ fixed for the listed forms; N-1 open | `/bin/sh *`, `python3.12 *`, `sudo *`, `nohup bash *`, `timeout 5 sh *`, `find * -exec *`, `..` paths, `busybox sh *`, `parallel *` and `PYTHON3 *` are refused. The real tree validates (0 problems), with 77 generated files in sync. |
| L-3 unbind summary | ✅ fixed | Unbinding codex with opencode bound prints "Released 28 shared files (still used by opencode): …". Unbinding the last owner prints "Removed 28 projected files", and `.agents/` is gone. |
| L-4 Deviation log | ✅ fixed | 12 rows; each of the 7 fix commits carries its own. The L-4 row covers R-3's wording, the assets data model and S5's narrowing. |
| L-5 no-`.aiops/` hint | ✅ fixed | The hint prints after "Bound codex guidance". A refused bind (malformed markers) exits 1 with no hint, and `--dry-run` prints none. |

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | Unchanged since round 1: `canonical/` and its package copy match, and `lib/sdlc_engine/resources/` has only `canonical/` additions against `main`. |
| AC-2 | ✅ met | Renderings and counts per harness are unchanged. The warning depends on `enabledPlugins`; the departure from R-10a's plugin-root wording is logged (R1 L-1 row). |
| AC-3 | ✅ met | R-7 (replace a current file, keep a modified one, restore a missing one, refuse unrecorded content) and R-8 (co-ownership) hold through `bind`, `unbind`, `upgrade`, `repair` and `list-installed`, and are tested. The Rollout is met for added files. |
| AC-4 | ✅ met | R-12 to R-14 hold, and R-13 is widened in round 1. The 77 generated files are in sync. Wildcarded first words are still open (N-1). |
| AC-5 | ✅ met | `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths` are unchanged against `main`. `cli.COMMANDS` has 23 entries. The changed modules parse as Python 3.9, with stdlib imports only. With `-X importtime`, no hook loads `canonical` or `projections`. Results: 235 targeted tests pass; the implementing session's `make check` passes (see Test-first evidence); `bin/sdlc validate --all --ci --base main` reports 36 intents, 0 errors. |

## Security
- **R-9 holds.** Run by the agent in a read-only state, `upgrade` and `repair` write no projected file and print the
  human's command. `bind claude` stays refused.
- **The co-owner path can't reach `.claude/`.** A co-owner is re-recorded only when its own `desired()` wants the
  same path and bytes. No mapping co-owns a `.claude/` path, and a fake or md-region-only owner is refused.
- **Confinement is unchanged.** Every create goes through `FileKind.plan` → `_confined`, and unrecorded content is
  never overwritten.
- **N-1 (LOW, reproduced twice) R-13 is sidestepped by a wildcard in the first word** (`canonical.py`,
  `_runs_anything`).
  - For a read-only scope these pass: `sh*`, `bash*`, `python3*`, `env*`, `sudo*`, `/bin/sh*`, `s*`, `*sh *` and
    `find *-exec *`. `Bash(sh*)` also matches `sh -c …`.
  - Interpreters outside the list also pass: `py`, `pythonw`, `ipython`, `awk`, `Rscript`, `julia`.
  - The implementing session confirmed `sh*`, `python3*`, `sudo*` and `find *-exec *` all read as allowed.
  - Fix: refuse a first word with `*` whose prefix could begin an interpreter or a runner, and match the `-exec`
    family as prefixes; consider `py`, `awk` and `gawk`.
  - Defense in depth only: the sources are reviewed.
- **N-2 (LOW, reproduced) M-1 widens what the ledger can ask for** (`lifecycle.py`, `_desired_projections` and
  `plan_projections`).
  - An entry `{"kind": "bogus", "owners": {"codex": {}}}` is reported `modified`, yet `repair --dry-run` still
    plans 28 `+ project` files for codex.
  - The ledger can now add `sdlc-` files where nothing exists, so the threat model's "only narrows" no longer holds
    in full.
  - Fix: take the harnesses from entries that pass `validate_entry`, or from the guidance regions only, and reword
    the threat-model row.
  - `install-state.json` stays protected from the agent.

## Plan conformance
Every fix commit carries its Deviation row (12 rows in all), and the rows match the code. The deferred removal half
of M-1 is logged and named in the README and in `docs/architecture.md`.

## Test-first evidence
- **Red commit.** In a scratch worktree, `440d247` gives exactly 22 failures (89 tests), each for the intended
  reason:
  - `bind` refused ("shared with opencode");
  - `'current' != 'stale'`;
  - no `+ project` line, and no `not projected` line;
  - "appears twice" shown without the plugin;
  - `plugin_enabled` returned True;
  - "Removed 28" printed for shared files;
  - the hint printed before a refused bind;
  - the 13 R-13 subtests.
- **Passing from the start.** `LifecycleOnProjections` and `test_modified_shared_file_kept` passed on the red commit;
  both are integration coverage, declared as such.
- **Mutants.** Dropping `also`, the missing-file planning or `stale` each fails tests.
- **N-3 (LOW, reproduced) H-1's refusal branch has no test.** With `if not (current and all(_wants…))` replaced by
  `if False`, all 165 tests in four modules stay green. R-8's "if the two would ever want different bytes, the bind
  is refused" is untested, and so is "owners' recorded shas differ". Both work by hand: refused, nothing written. Fix:
  one test with `_wants` patched to other bytes, one with differing owner shas.
- **`make check`:** run by the implementing session at `a7aa127` after the review: 1,228 tests, OK. `bin/sdlc validate --all --ci --base main`: 36 intents, 0 errors.

## New findings
- **N-1, N-2 (LOW):** see Security. **N-3 (LOW):** see Test-first evidence.
- **N-4 (INFO, reproduced) L-1 edge cases.**
  - A project or local `false` doesn't override a user `true`, so the warning still prints. Claude Code applies
    local, then project, then user.
  - A symlinked `~/.claude/settings.json`, which dotfile managers commonly create, is skipped, so the warning is
    missed.
  - The note is advisory either way.
- **N-5 (INFO) Message and doc details.**
  - `! not projected …` prints before upgrade's `Upgrade X → Y` header.
  - `repair` says "Repaired: N file(s) restored" for files it projects for the first time.
  - The refusal for differing owner shas still says "they want different content".
  - When a co-owner wants different bytes (unreachable with the shipped mappings), `list-installed` still says
    `current`.
  - The "Left open by 0035" entry still says `unbind` reports shared files as removed, which L-3 closed.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | All ACs met. R-7, R-8 and the Rollout hold for upgrades and additions; removal of files no longer wanted is deferred and logged |
| Security | 25 | 23 | R-9, confinement and co-owner scoping hold. N-1 bypass (defense in depth); N-2 ledger widening (on a protected file) |
| Test quality & test-first | 20 | 18 | Red commit confirmed (22 failures, intended reasons). Mutants caught, except H-1's refusal branch (N-3) |
| Plan conformance | 10 | 10 | Twelve rows, one per fix commit, matching the code |
| Maintainability | 5 | 4 | Small, clear changes; a few message and doc inaccuracies (N-5) |
| **Total** | 100 | **93** | **PASS** |

## Recommended before merge (not blocking)
1. N-3: add the two negative H-1 tests (a co-owner wanting other bytes; owners with differing recorded shas).
2. N-1: refuse wildcarded first words that could expand to an interpreter or a runner, and match the `-exec` family
   as prefixes.
3. N-2: build M-1's harness set from validated entries only, and reword the install-state threat-model row.
4. N-5: update the stale "Left open by 0035" line, and the `repair` and refusal wording.
5. Or record N-1, N-2 and N-4 under "Left open by 0037".
