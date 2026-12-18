---
id: 0037
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 60cfa945bbc7f79f60dae9a6cac1d590b419a600
score: 77/100
reviewers: code-reviewer, security-reviewer, verifier (fresh-context subagent, round 1); the implementing session reran H-1
created: 2026-12-18
---

# Review: First harness projections from canonical sources (round 1)

## Summary
Round 1 reviews the whole branch against `main` at `60cfa94` (S1 to S6).

Most of the work is solid:
- the packaged copy matches `canonical/` byte for byte;
- the renderings and the render recheck are correct;
- symlinked parents are refused;
- the agent can't write `.claude/`;
- all 36 bind × unbind orders restore the tree byte for byte;
- no hook loads the renderer.

The reviewer's targeted tests pass (80 tests in 16 s). The implementing session's `make check` passed 1,214 tests.

**One HIGH finding (H-1), reproduced by the reviewer and by the implementing session:** files that codex and opencode
both own can't be upgraded. Every release changes at least one of them: the `onboard` docs URL holds `v<version>`. After a
release:
- `list-installed` still says `current`;
- `upgrade` writes nothing;
- `bind` of either harness is refused.

**Two MEDIUM findings:**
- M-1: `upgrade` and `repair` never add projections a harness bound earlier has no record of, though the spec's
  Rollout says they do.
- M-2: the integration tests leave out `upgrade`, `repair` and `list-installed`, which R-11 names.

**Verdict: CHANGES_REQUESTED, 77/100.**

## Spec conformance
| AC | Verdict | Evidence |
|---|---|---|
| AC-1 | ✅ met | `canonical/` and `lib/sdlc_engine/resources/canonical/` don't differ, and `git diff --name-status main...HEAD -- lib/sdlc_engine/resources` lists only `canonical/` additions. Covered by `CanonicalPackaged::test_canonical_packaged_parity`, `::test_installed_reads_canonical` and `PackagedScript::test_packaged_drift`. With `lib/sdlc_engine` copied alone, `packaged()` resolves to the package copy, and `desired()` returns 42 projections for claude and 29 for codex. |
| AC-2 | ✅ met, with a note | `HarnessProjections` and `ProjectionRendering` pass. Projected files: claude 25 skills + 12 agents + 4 templates, codex and opencode 25 skills + 3 templates (byte-equal), gemini none. `claude-code.json`, `skills/` and `agents/` are unchanged. The plugin warning is tested only where it should fire, and it fires always (L-1). |
| AC-3 | ⚠️ partial | `BindUnbindOrders::test_every_order` runs 6 × 6 = 36 orders, asserted, with LF and CRLF alternating. `AgentRun` refuses `.claude/` and prints the human's command. Not tested: R-11's modified file kept by `upgrade` and `repair` and shown `modified` by `list-installed`, and a deleted file recreated by `repair` (M-2). Co-owned files can't be upgraded (H-1). |
| AC-4 | ✅ met | `Residual0036` and `Residual0036Script` pass, red-first reproduced (43 failures against `b444ca3`; the commit counts 39). The 77 generated files are in sync. R-13's interpreter list can be sidestepped (L-2). |
| AC-5 | ✅ met | `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths` are unchanged. The CLI has 23 commands. The changed Python parses as 3.9. `-X importtime` for session-start, pre-bash, pre-edit, prompt and post-edit loads neither `canonical` nor `projections`. The implementing session ran `make check` (1,214 tests OK) and `validate --all --ci --base main` (0 errors). |

R-items that fail:
- **R-7** ("upgrade replaces a current file whose rendering changed") fails for co-owned files (H-1).
- **R-8** expects the codex and opencode renderings never to differ "with the shipped mappings". They differ across
  versions (H-1).
- **Rollout**: "Users who bound … in 0.6.x get the new files from upgrade" isn't implemented (M-1).

Spec deviations not in the Deviation log (L-4):
- R-3's `agents` command wording: it renders `sdlc-x`, not "the `sdlc-x` skill". The sources already put it in
  backticks, so the result reads well.
- The Data model's `"assets": {"root", "files"}` became a string plus a `plugin_root` prefix table, with the assets
  collected during rendering.

## Security
No path lets the agent write `.claude/`. No ledger or symlink route writes outside the repo or to a non-`sdlc-` path.
- **R-9 holds on every path.**
  - `bind` and `unbind` go through `_blocked` → `agent_may_write`; `upgrade` and `repair` through
    `plan_projections`.
  - Reproduced: under the agent markers, `bind claude` and `unbind claude` are refused with the human's command.
  - `.agents/` is writable by the agent in state 4, as R-9 allows.
- **Ledger tampering.**
  - `validate_entry` refuses `..`, absolute paths and symlinked parents, so `.claude/sdlc-assets/../settings.json` is
    refused.
  - `created_dirs` must be ancestors of the entry's path.
  - INFO: 0035's "any component starts with `sdlc-`" rule, which `.claude/sdlc-assets/templates/…` relies on, still
    lets a hand-crafted entry with a matching sha aim `unbind` at a user file below an `sdlc-` directory. The residual
    is 0035's, and `install-state.json` is protected from the agent.
- **Symlinks** (reproduced): with `.agents` linked outside, `bind codex` is refused. With
  `.claude/skills/sdlc-intent` linked outside, `bind claude` is refused. Nothing is written in either case.
- **Injection.**
  - Every projected output goes through `_recheck`, and body placeholders can't reach the front matter.
  - Rendering without `schemas/agent.json` gives identical bytes.
  - Run time doesn't validate contracts. The sources are the plugin's or the package's, as trusted as its code (INFO).
  - `asset_resources.resource` refuses `..`.
  - `packaged()` prefers `PLUGIN_ROOT/canonical`. `PLUGIN_ROOT` follows `CLAUDE_PLUGIN_ROOT`, which already steers
    every asset (INFO).
- **L-1 (LOW, reproduced) `plugin_enabled()` is always true** (`projections.py`, `plugin_enabled`).
  - Cause: `PLUGIN_ROOT` is the plugin checkout or the package's `resources/`, and both hold
    `.claude-plugin/plugin.json`.
  - Effect: every `bind claude` warns about duplicate skills, even for a pip user without the plugin.
  - Also: the settings file is read without a size bound, and a symlinked `.claude` parent isn't checked.
  - Fix: decide from `enabledPlugins` only, and add a test where no warning is expected.
- **L-2 (LOW, reproduced) R-13 compares the first word literally** (`canonical.py`, `_runs_anything`).
  - For a `read-only` scope these patterns pass: `/bin/sh *`, `/usr/bin/python3 *`, `python3.12 *`, `dash *`,
    `pwsh *`, `nohup bash *`, `timeout 5 sh *`, `sudo *`, `find * -exec *`.
  - `SCRIPT_PATH_RE` accepts `python3 ../../tmp/x.py`, a path outside the repo.
  - Fix: compare by basename with any version suffix stripped, add wrappers (`nohup`, `timeout`, `nice`, `sudo`,
    `exec`, `command`) to `runners`, and refuse `..` in the script path.
  - Defense in depth only: the sources are reviewed.
- **INFO.** `agents.json` drops `invocation`, as the spec says. So skills that only the user can invoke in Claude
  (`deploy`, `release`, …) can be invoked by the model under codex and opencode, where no hook guards them. Worth a
  line in the README.

## Plan conformance
- Every step's files and tests landed as planned. The extra `test_unmatched_plugin_root_refused` was split out of a
  planned test, and Boundaries was extended as planned.
- The Deviation log has 2 plan-time rows plus S1, S3 and S4. These cover the R-13 narrowing, the per-argument command,
  the three `agents` assets, the no-`.aiops/` refusal kept for other kinds, and the boundary test's narrowing.
- Missing rows (L-4, against CLAUDE.md rule 6):
  - R-3's command wording and the assets data model;
  - S5 recreating a deleted file with `bind` instead of R-11's `repair`, and leaving out R-11's upgrade and repair
    cases (M-2).

## Test-first evidence
- **S1:** the S1 tests applied to `b444ca3` fail 43 times in a scratch worktree. Confirmed red.
- **S4:** the S4 tests applied to `6b0b375` give 6 failures and 1 error, as the commit says. Confirmed red.
- **S2, S3 and S6:** each commit records its red run; the reviewer didn't rerun them.
- **S5:** integration over S4's code, declared as such. A mutant whose unbind never deletes a file fails the order
  sweep.
- **Test quality:**
  - the 36-order sweep is real and asserts its count;
  - `desired() < 0.5 s` has a wide margin (0.04 s for claude, cold), so it isn't flaky;
  - `test_plugin_enabled_warns` can't fail on detection (L-1);
  - no test covers a co-owned file across a version change (H-1), upgrade from a 0.6.0 ledger (M-1), or
    `repair`/`upgrade`/`list-installed` on projected files (M-2).

## Other findings
- **H-1 (HIGH, reproduced twice) Co-owned `.agents/` files can't be upgraded, and their status is misreported.**
  - Where: `projections.py`, `FileKind.plan` (refuses "shared with … want different content") and `status()` (catches
    that refusal and keeps `current`). `lifecycle.plan_projections` then never plans the file.
  - Reproduction (the implementing session's run):
    1. In a scratch repo: `sdlc init`, `bind codex`, `bind opencode`.
    2. With `projections._version` patched to `0.7.0`, `upgrade --yes` prints "Upgraded: 0 file(s) written", and
       `.agents/skills/sdlc-onboard/SKILL.md` keeps its `v0.6.0` URL.
    3. `bind codex` exits 1: "it is shared with opencode and they want different content".
    The reviewer also saw `list-installed` report `current`, and `bind codex` still refused after `unbind codex`.
    Only unbinding both harnesses and binding again recovers.
  - Effect: every codex + opencode user, on every release. A codex-only repo upgrades correctly (reproduced).
  - Fix:
    - when every owner's recorded sha equals the disk, and every co-owner wants the same new bytes, plan one `replace`
      that re-records every owner;
    - have `status()` report `stale` there;
    - add a test with two owners and a patched `_version()`.
- **M-1 (MEDIUM, reproduced) `upgrade` and `repair` never add projections missing from the ledger.**
  - Cause: `plan_projections` iterates only ledger rows.
  - Reproduction: `bind codex` with main's engine (0.6.0), then this branch's `upgrade --dry-run`, `upgrade --yes`
    and `repair --yes`. Nothing is listed or written, and no `.agents/` appears.
  - Effect: it contradicts the spec's Rollout. A skill added in a later release is never projected by `upgrade`, and
    a removed one is never removed (it stays `current` with no desired spec). Re-running `sdlc bind <harness>`
    works around it.
  - Fix: for each harness the ledger records, plan the desired `file` projections it has no row for as creates,
    shown by `--dry-run`, and remove recorded `current` files no longer desired. Or amend the spec and docs to
    "re-run `sdlc bind`", through the spec gate.
- **M-2 (MEDIUM) R-11 test gaps** (`tests/test_projection_integration.py`).
  - `UserEdits` checks a modified file only through `bind` and `unbind`, and recreates a deleted file with `bind`,
    not `repair`.
  - No test runs `upgrade`, `repair` or `list-installed` on projected files, though R-11 and AC-3 name them. The
    single-owner behavior is right by hand.
  - Fix: add those cases, with H-1's co-owned upgrade and M-1's 0.6.0 ledger.
- **L-3 (LOW, reproduced) The unbind summary is misleading.** `unbind codex` while opencode still owns the files
  prints "Removed 28 projected files" though nothing was deleted (0035's residual, now in 0037's main scenario).
  Count only the files actually unlinked, and say how many shared files stay for the other harness.
- **L-4 (LOW) Unlogged deviations:** R-3's wording, the assets data model, and S5's narrowing.
- **L-5 (LOW) The no-`.aiops/` hint prints too early.** It prints before `bindings.bind` runs, so it also shows when
  that bind is then refused. Print it after a successful guidance bind.
- **INFO:**
  - The agent's `bind claude` refusal lists about 42 paths (recorded under "Left open by 0037").
  - The `agents` renderings keep some Claude prose: `claude plugin eval`, "Claude Design", and
    `<your-agent-cli> "sdlc-implement <id> <step>"` (deferred).
  - A dev checkout renders `tree/v<unreleased>` URLs.
  - 0036's "two harnesses each own a different file in one new directory" is still unreachable: `.claude/` is
    claude-only, and `.agents/` holds one co-owned set.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 29 | AC-1, AC-2, AC-4 and AC-5 met. R-7 and R-8 fail for co-owned upgrades (H-1), the Rollout is unmet (M-1), AC-3 partial (M-2) |
| Security | 25 | 22 | R-9, confinement, the ledger checks and the recheck hold; L-1 detection is meaningless; L-2 is defense in depth |
| Test quality & test-first | 20 | 14 | Red confirmed for S1 and S4, and the sweep is real. No upgrade, repair, list-installed or version-change tests; no negative warning test |
| Plan conformance | 10 | 8 | Steps landed; the Deviation log misses R-3's and S5's changes |
| Maintainability | 5 | 4 | Clear and small; `plugin_enabled` has a clause that never decides |
| **Total** | 100 | **77** | **CHANGES_REQUESTED** |

## Recommended fixes (blocking first)
1. **H-1:** make co-owned files upgradable, report them `stale`, and test it with two owners and a version change.
2. **M-1:** let `upgrade` and `repair` create the projections a bound harness has no record of, and remove the ones no
   longer desired. Or change the Rollout to "re-run `sdlc bind`" through the spec gate. Test it from a 0.6.0 ledger.
3. **M-2:** add R-11's cases: a modified file kept by `upgrade` and `repair` and shown `modified` by
   `list-installed`, and a deleted file restored by `repair`.
4. **L-1:** decide the duplicate-skill warning from `enabledPlugins`, with a no-warning test.
5. **L-2:** compare interpreter heads by basename without version suffixes, add the wrapper runners, refuse `..`.
6. **L-3, L-5:** a truthful unbind summary for shared files; the no-`.aiops/` hint after a successful bind.
7. **L-4:** log R-3's wording, the assets data model and S5's narrowing in the Deviation log.
