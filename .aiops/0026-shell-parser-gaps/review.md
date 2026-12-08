---
id: 0026
verdict: CHANGES_REQUESTED
commit: e3d9e5ec86567b8fc805249398335d9832e83c04
score: 77/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-08
---

# Review: Close the shell-parser gaps carried from the 0006 draft

<!-- State 5 PRE-REVIEW, round 1 (e3d9e5e). Written from the reports of three fresh-context reviewer personas that
     did not write the code (verifier, code-reviewer, security-reviewer), each given only the intent folder and main.
     The orchestrator re-ran two single-reviewer findings (H-5's quoted forms) before writing this. -->

## Summary
S1-S10 add the five 0006 gaps' checks, test-first, and `make check` is green (888 tests, no skips; the 911-entry
corpus replays unchanged; no decision is laxer than main). The reviewers found ways around three requirements and one
new false positive that every user of the plugin would meet:
- **H-1 (all three reviewers):** `git checkout other --`, `git switch other --`, `git reset --soft other --` pass
  R-2: a trailing `--` with no path after it is taken as the path form.
- **H-2 (code-reviewer and security-reviewer):** `Write .aiops/0001-csv-export/PLAN.md` and
  `Write .aiops/0001-CSV-EXPORT/plan.md` skip the artifact checks, so on APFS/NTFS the agent could forge `status:` and
  `approved-*` (R-4; CI's signed audit still stops it).
- **H-3 (security-reviewer):** `git checkout-index --prefix=$HOME/.ssh/ …` (or `~/bin`, the installed plugin) writes
  outside the repo unchecked: paths outside the repo are dropped, and plumbing is judged only with the gates (R-1).
- **H-5 (code-reviewer, confirmed):** guard-bash's dump scan reads the quote-stripped command, so `echo 'step one;
  set'`, `git commit -m "fix: handle the (set) case"` and `python3 -c "print(set([1, 2]))"` are blocked with G-ENV-03
  in every repo, with no allowance (R-3, "no new false positives").

**CHANGES_REQUESTED**, 77/100: four HIGH findings, AC-2, AC-3 and AC-4 partial.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py` `Plumbing` (:3287; `test_blocked_state_4` :3304, `test_read_only_forms_pass` :3322, `test_opaque_and_bypass_forms` :3335, `test_lock` :3357). The six AC forms get G-ART-08/G-FILE-03 with `Procedure:` and `sdlc why`; probes also block `--chmod`, `--assume-unchanged`, `--skip-worktree`, `.AIOPS/…`, `--cacheinfo=…`. The `--prefix` route outside the repo (H-3) is beyond the AC's forms |
| AC-2 | ⚠️ partial | `HeadMoves` (:2939; `test_blocked` :2962, `test_allowed` :2988, `test_bypass_forms` :3011, `test_unknown_ref_blocked` :3031, `test_lookup_failure_fails_closed` :3041), `HeadMovesRefs` (:3074). The AC's forms pass their tests, but `<ref> --` (H-1), `reset <ref> .`/`-p` (M-2) get around it, and compound commands ending on main are refused (M-1) |
| AC-3 | ⚠️ partial | `tests/test_core.py` `BashRule.test_env_dumps` :2139, `test_env_dump_positions` :2149, `test_env_dump_not_allowable` :2160, `test_env_dump_scan_is_linear` :2167; `tests/test_shell_hooks.py` `EnvDumps` :3192; `EverydayCommands` :1672. The listed forms behave, but quoted text is scanned as commands (H-5) |
| AC-4 | ⚠️ partial | `CaseFolding` (:3186; `test_shell_targets_fold` :3202, `test_edit_write_fold` :3225, `test_exemptions_stay_literal` :3234); `tests/test_core.py` `Lists.test_secret_and_protected_fold` :212, `Rules.test_case_variants` :576, `BashRule.test_scan_folds_case` :2002. A case variant under a lower-case `.aiops/` is open (H-2) |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` (:1243; through `hooks/engine.sh` from a sibling plain repo), `PromptAndSessionHooks.test_hook_only_commands_blocked_without_aiops` :898, `tests/test_rules.py` `Stages0026` :395; the typed setup command unchanged (`test_shell_hooks.py:705`). The security probes also block the AC-5 forms outside any git repo |

## Security
Score 16/25. No decision is laxer than main (every bypass below also passes on main; corpus parity green).

HIGH:
- **[HIGH] H-1 `lib/sdlc_engine/guards.py:1823` (`_head_target`): `"--" in rest` → the path form even with no path
  after `--`.** Git reads `<ref> --` as the ref form. Allowed: `git checkout other --`, `git checkout -f other --`,
  `git switch other --`, `git checkout -b x other --`, `git checkout --detach other --`, `git reset other --`,
  `git reset --soft|--keep other --`, `git -c alias.sw=checkout sw other --`. G-BASH-04 catches only `--hard`.
  → take the path form only when a word follows `--`; add the forms to `HeadMoves.test_bypass_forms`.
- **[HIGH] H-2 `guards.py:157-168` (`check_edit`): case variants of an artifact under a lower-case `.aiops/`.**
  `ARTIFACT_RE` is literal and the folded G-ART-01 check skips paths starting `.aiops/`, so
  `Write .aiops/0001-csv-export/PLAN.md` or `.aiops/0001-CSV-EXPORT/plan.md` falls into the `.aiops/` exemption, in
  every state (the lower-case path gets G-GATE-04). `docs/architecture.md:148` still says "none for Edit/Write".
  → match `ARTIFACT_RE`/`INTENT_TREE_RE` on the folded path; a case variant of an artifact → G-ART-01 (or
  `check_artifact` under the canonical path); add `PLAN.md` and `0001-CSV-EXPORT` cases.
- **[HIGH] H-3 `guards.py:3037` (plumbing targets): `checkout-index --prefix` outside the repo.** Targets that resolve
  outside the repo are dropped, and plumbing is judged only with the gates. Allowed:
  `git checkout-index -f --prefix=$HOME/.ssh/ src/app.py`, `--prefix=$HOME/bin/`, `--prefix=<plugin dir>/`; the
  equivalent `cp` gets G-SEC-01/G-TOOL-04. → route prefix-joined targets through the outside-repo write checks
  (secret-paths, toolchain, plugin) in every repo, or refuse an absolute or `..` prefix.
- **[HIGH] H-4 `git read-tree <tree>` without `-u` (security-reviewer).** It replaces the index (a `reset --mixed`),
  so `git read-tree other` then `git checkout -- .` brings `other`'s config in; `--prefix=.aiops/0002-x/` stages
  artifacts. **Already decided:** the human accepted this route as a Known gap for 0027 (plan stress-test decision 3;
  `docs/architecture.md` Known gaps "Git commands"). Recorded, not counted against the verdict; the human may move it
  into this round.

MEDIUM:
- **[MEDIUM] M-1 `guards.py:2639`, `:2723`, `:1928` (`head_moved`): every HEAD_MOVERS segment marks refs moved,
  including ones that move nothing, and `refs_moved` runs before the main trust.** New false positives (G-FILE-06):
  `git reset --hard && git switch main`, `git checkout -- src/app.py && git checkout main`,
  `git switch -c y && git reset --hard origin/main`, `git branch -D old && git switch main`. Not in the Risks or the
  CHANGELOG. → set `head_moved` only when the segment has a target.
- **[MEDIUM] M-2 `guards.py:1823`, `:1831`: `reset <ref> <whole-tree pathspec>` and `-p`/`--patch`.**
  `git reset other .`, `git reset other -- . && git checkout -- .`, `yes | git checkout -p other`,
  `yes | git reset -p other`, `git restore -p -s other` (on main too; not in Known gaps). → G-FILE-02 (or the
  pathspec-limited diff) for `reset <rev> <pathspec>`; `-p` with a revision → that revision's target.
- **[MEDIUM] M-3 `guards.py:1804`, `:1930`: main is trusted by the ref's name, not what it resolves to.** After
  `git tag main other` (allowed), `git reset --keep main`, `git update-ref HEAD main` resolve to `refs/tags/main` first.
  → compare the resolved sha with `refs/heads/<main>` / `refs/remotes/origin/<main>`, or pass qualified refs.
- **[MEDIUM] M-4 `lib/sdlc_engine/core/rules/bash.py:119`, `:124` (`_env_dump`): missed command positions.**
  `set>/tmp/f`, `export>f`, `time set`, `coproc set`, `case x in x) set;; esac`, `command -p set`, `sh -c -- set`,
  and wrappers (`nohup`, `nice`, `timeout 5`, `stdbuf`, `xargs`, `watch`) before `ps e`. → split stuck redirections,
  add the keywords and wrappers, or name them in Known gaps.
- **[MEDIUM] M-5 (pre-existing, out of scope) `guards.py:138-140`:** `check_edit` returns None when the session repo
  has no `.aiops/`, even for another initialized repo's `.aiops/0001-*/spec.md`. → a follow-up intent.

LOW:
- **[LOW] `guards.py:1899`:** `update-ref refs/heads/FEAT/0001-csv-export other` (a case variant of HEAD's branch)
  passes. → compare folded, or `rev-parse --symbolic-full-name`.
- **[LOW]** `git bisect start other HEAD` checks out commits unchecked. → a HEAD mover, or refused when initialized.
- **[LOW]** `_git_bounded` should unset `GIT_LITERAL_PATHSPECS`/`GIT_*_PATHSPECS` so `:(icase)` is read as magic.
- **[LOW]** `declare -fx` and `declare --` are refused (stricter, not environment).
- **[LOW]** `-c alias.a=b -c alias.b=update-index a …`: one alias level only; note it in Known gaps.
- **[LOW]** `_ref_move`'s `symbolic-ref -q HEAD` failure reads as "not HEAD's branch" (not forcible in practice).

Fail-closed and bounds hold: the diffs, `ls-files`, `for-each-ref` and `rev-list --parents` are strict (G-FAIL-03),
every timeout raises under the 5 s deadline and 10 s watchdog, an unresolved ref is refused, `_env_dump` takes
0.002-0.025 s on 60 KB adversarial inputs, and folded globs compile under the per-entry deadline.

## Plan conformance
S1-S10 are ticked; the 24 changed files match the Steps plus the two ADRs drafted with the spec. The Deviation log
has 11 rows and covers the S2 `_is_path` cwd change, S7's token walk and the `Coverage` test exemption (LOW,
acceptable: exactly one direct `_block("G-ENV-03"` inside `_dump_block`, asserted), S5's byte-count fix, and S10's
push/PR/CI after the review. Not logged: M-1's compound-command false positives. `_human_only`'s unused `cmd` and
`hook_sh` parameters (logged in S1) remain.

## Test-first evidence
Every step S1-S9 has a red commit that touches only `tests/*` (17a4cf9, 077e8f4, 7710728, 690c36a, 8e5095e,
eb91556, 5461874, 865121b, bd6f0b1), followed by a green commit carrying `Red: <sha>` and `Green: make check OK (n)`.
The verifier re-ran three red commits in scratch worktrees against their red code: S2 077e8f4 (18 failures), S6
eb91556 (23 failing subtests), S7 5461874 (52 failing subtests); the pins passed at red as planned. `make check` at
e3d9e5e: 888 tests OK, no skips (verifier and code-reviewer); `make build` passes with the known warnings. Missing
negative cases: `<ref> --`, case-variant artifact paths, quoted `set`.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | AC-1 and AC-5 met; AC-2 (H-1, M-1, M-2), AC-3 (H-5) and AC-4 (H-2) partial |
| Security | 25 | 16 | H-1, H-2, H-3 open; H-4 decided by the human for 0027; nothing laxer than main |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; the bypass and false-positive negatives are missing |
| Plan conformance | 10 | 9 | Everything done and logged but M-1 |
| Maintainability | 5 | 4 | `_human_only`'s unused parameters; `_check_command` keeps growing |
| **Total** | 100 | **77** | **CHANGES_REQUESTED**: four HIGH findings, three ACs partial |

## Fixes requested
New plan Steps (they void the plan approval, so the human re-approves), each test-first:
1. **H-1:** `<ref> --` with no path is the ref form (switch, checkout, reset, alias forms).
2. **H-2:** case variants of `.aiops/<id>/*.md` in `check_edit` → G-ART-01; `docs/architecture.md:148` corrected.
3. **H-3:** `checkout-index --prefix` targets outside the repo judged by the outside-repo write checks in every repo
   (or an absolute/`..` prefix refused).
4. **H-5:** `_env_dump` sees command positions outside quotes only (quoted text only as a `-c`/`eval` argument);
   `set(` never a dump; the quoted and `python -c` cases pinned as allowed.
5. **M-1:** only a segment with a target marks refs moved.
6. **M-2, M-3, M-4:** fix, or name in Known gaps for 0027, as the human decides.
H-4, M-5 and the LOW items: the human decides between this round and 0027.
