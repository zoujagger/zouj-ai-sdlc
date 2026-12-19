---
id: 0038
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 1f712819ab5f728835e657941a5a0dc7f7c64aef
score: 91/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 1)
created: 2026-12-19
---

# Review: Gemini CLI projections and residual 0037 LOW follow-ups (round 1)

## Summary
Round 1 reviews `07bf6a8` against `main` (step commits `3d82199..07bf6a8`, S1–S8). The reviewer worked from
`git archive` copies of HEAD and `main` and a `git clone` in the scratchpad. It ran the real CLI (`python3 -I
bin/sdlc`, the agent markers unset) in throwaway git repositories, and ran each mutant in a copy. It didn't rely on
commit messages or Deviation rows.

The change is small and does what the spec asks:
- `gemini` joins `agents.json`'s `bind` list and co-owns the 28 `.agents/` files byte for byte;
- the `GEMINI.md` region gains the `AGENTS.md` pointer, and `upgrade` refreshes an older region without touching
  user text;
- N-1, N-2 and N-3 are closed in the forms 0037's review named.

`claude`, `codex` and `opencode` render byte-identical to `main`, and every boundary holds.

There is no BLOCKER, HIGH or MEDIUM finding. Two LOWs remain, both also present on `main`, so 0038 doesn't make them
worse:
- R1-1: the contract check's interpreter and runner lists are still a denylist with gaps;
- R1-2: N-2's fix is only as strict as `validate_entry`, which accepts some entries the engine never writes.

**Verdict: PASS, 91/100.** The human decides the merge.

**Post-review changes** (added by the implementing session after the round-1 hand-back, at the maintainer's
request; the reviewers' text below is unchanged). The round was run against `07bf6a8`. `1f71281` changes only
`docs/architecture.md` (R1-1 and R1-2 recorded under "Left open by 0038", 9 added lines) and two Deviation-log rows
in `plan.md` (the S4 row now says "Two" tests; the S6 row gives 66 + 6 for the integration module and the review's
69 + 6 for `test_projection*.py`): `git diff --stat 07bf6a8 1f71281` lists those two files and nothing else. No
code or test changed, so `commit:` names `1f71281` to keep the review current. The maintainer accepted the PASS
and deferred R1-1 and R1-2 rather than run round 2.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `desired()` was dumped with `repr()` (which includes the bytes) from `git archive main` and from HEAD. `claude` (42 specs), `codex` and `opencode` (29 each) are identical. Main's `gemini` is the region only (1 spec); HEAD's has 29. HEAD's `gemini` file specs equal `codex`'s and `opencode`'s: 28 files (25 `.agents/skills/`, 3 `.agents/sdlc-assets/`), none under `.gemini/` and no agent. Scratch repo: `bind codex` then `bind gemini` prints "Projected files already current", leaves the mtimes unchanged and records 28 entries owned by `codex, gemini`. With all four bound, unbinding `codex`, `gemini`, `opencode` and then `claude` releases, releases, removes 28 and removes 41. `git status` afterwards shows only `install-state.json`. `bind gemini` without `.aiops/` writes only `GEMINI.md` and prints the hint. `git diff --name-only main` is empty for `skills/`, `agents/`, `canonical/harnesses/claude-code.json`, `canonical/skills`, `canonical/agents`. Tests: `test_projections.py::GeminiProjections`, `test_projection_integration.py::GeminiBind`, `test_bindings.py::GeminiPointer`. |
| AC-2 | ✅ met | `tests/test_projection_integration.py`: 33 tests OK in 17.0 s at HEAD (main: 10.1 s, so within twice). `test_paired_orders` pairs permutation *i* with *(i + 7) mod 24*. That's a bijection with no fixed point, so each of the 24 unbind orders runs once and never against its own bind order. `test_co_owner_product` runs 36 orders. `GeminiLifecycle` covers the version bump, modified file, repair, guidance-only start and rollback. Real rollback: a ledger written by HEAD (`codex` + `gemini`), read by **main's** engine: `list-installed` exits 0, and `unbind gemini` releases 28 files to `codex` and removes `GEMINI.md`. |
| AC-3 | ✅ met | All 16 AC-3 patterns are allowed by main's `_runs_anything` and refused at HEAD. `SH *`, `Find *`, `/usr/bin/find . -name x*` and `FIND *` are refused too. `Residual0037` (4 tests) passes. With S1's code reverted to its parent it fails 92 subtests: 36 first-word, 20 find/exec, 36 interpreter. `canonical.validate(ROOT)` finds 0 problems, and `scripts/canonical.py --check` reports "77 generated files in sync" (exit 0). Residual gaps: R1-1. |
| AC-4 | ✅ met | N-2: a ledger holding only `{"kind": "bogus", "owners": {"codex": {}}}` gives 28 `+ project` lines for both `repair --dry-run` and `upgrade --dry-run` on main, and 0 at HEAD. `list-installed` shows it `modified (bogus, codex)`, and `unbind codex` refuses it ("unknown projection kind", exit 1). An absolute path, `../` escape, symlinked parent and a path with no `sdlc-` part each give 28 on main and 0 at HEAD. Unknown harness, owners as a list and a non-dict entry give 0 on both. A valid `AGENTS.md` codex region with the files removed still plans 28 (the positive control). All three callers pass `root` (`lifecycle.py:378, 390, 472`). The threat-model row is reworded. N-3: see Test-first evidence. Residual gap: R1-2. |
| AC-5 | ✅ met | `make check` was rerun in a pristine HEAD copy; see Test-first evidence. `bin/sdlc validate --all --ci --base main`: 37 intents, and the only errors came from this review's unfilled template, before it was written. `cli.COMMANDS` has 23 entries. `git diff --name-only main` is empty for `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths`. Under `resources/` it lists exactly `canonical/harnesses/agents.json` and `templates/bindings/gemini.md`. All 6 changed Python files parse with `feature_version=(3, 9)`. The only new runtime import is `fnmatch` (stdlib). `-X importtime` of `adapters.claude_code`, `cli`, `guards`, `inner_loop`, `core.port` and `hook session-start` loads neither `canonical` nor `projections`. |

## Security
- **The co-owner path is unchanged.** `gemini` adds no code path, only a `bind` entry. The bytes, `_confined` and the
  `sdlc-` prefix are those of `codex`.
- **The agent can't use `gemini` to get around the write filter.** Run by the agent under the idle lock, `bind
  gemini` refuses the 28 `.agents/` paths and `GEMINI.md` with the human's command, exactly as `bind codex` does.
- **`GEMINI.md` user text is kept.** A region bound by main's engine, between user text before it (with `é`) and
  after it (with no final newline), is reported `stale` by HEAD's `list-installed`. `upgrade --dry-run` lists
  `~ refresh projection GEMINI.md`, and `upgrade --yes` writes 29 files (the region plus R-5's 28). The bytes
  before the begin marker and after the end marker are identical, in an LF file and in a CRLF file (4 CRLFs before
  and after). The pointer appears in no `AGENTS.md` section (`grep -c GEMINI.md AGENTS.md` = 0 with
  `codex`/`opencode`/`claude` bound).
- **R1-1 (LOW, reproduced) The contract check is still a denylist with gaps** (`canonical.py:320`
  `_runs_anything`, `schemas/agent.json`).
  - Reproduction: `_runs_anything(p, heads, schema)` is called directly at HEAD. These patterns are allowed for
    every non-implementer scope, and each one lets an arbitrary program run:
    - shells: `ash *`, `rbash *`, `yash *`;
    - interpreters: `nodejs *`, `pypy3 *`, `R *`, `luajit *`, `irb *`, `sed *` (GNU `e`), `gdb *`, `expect *`;
    - runners: `npx *`, `uv run *`, `flock *`, `unshare *`, `chroot *`, `ssh *`;
    - exec options: `fd -x *`, `rg --pre *`, `tar --to-command*`;
    - `find` clones: `gfind *`, `bfs *` (the find rule compares `_head` with `find` only).
  - Every one of them is allowed on `main` too, so 0038 doesn't regress anything.
  - S1's deviation, which skips a word made only of `*` in `_exec_word`, is sound:
    - on `main` the `-exec` check was literal equality, so no bare-`*` pattern was refused there either;
    - outside `find` a bare `*` names no option, while `find *` is refused by the find-wildcard rule;
    - a mutant without the skip reports 13 problems in 7 shipped contracts (`ls *`, `sdlc *`, `gh pr diff *` …);
    - what a bare `*` lets through (`fd *` → `fd -x sh`, `gfind *`) is the class above, not something the skip
      opens.
  - "Left open by 0038" names only options of an allowed command (`git --ext-diff`, a `make` recipe), not these
    heads.
  - Impact: defense in depth only. The contracts are reviewed under CODEOWNERS, and today only Claude Code's
    rendered agents read the patterns. `gemini`, `codex` and `opencode` get no agents.
  - Fix: name the class in "Left open by 0038", or for non-implementers check the command word against an
    allow-list (`git`, `gh`, `make`, `sdlc`, `ls`, or an interpreter with a repository script) instead of a
    denylist. At least add `gfind`/`bfs` to the find rule, `ash`, `rbash`, `nodejs` and `pypy` to `interpreters`,
    and `flock`, `unshare`, `chroot` and `npx` to `runners`.
- **R1-2 (LOW, reproduced) N-2 is only as strict as `validate_entry`** (`projections.py:448`, `_validate_owner`).
  - Reproduction, in a fresh `sdlc init` repo with a ledger holding only `{"x/sdlc-a": {"kind": "file", "owners":
    {"codex": {}}}}`:
    - `list-installed` reports it `missing`, not `modified`;
    - `repair --dry-run` plans 28 codex `+ project` lines.
  - The same happens with `{"x\u0000/sdlc-a": …}`, which has a NUL byte in its path. Adding
    `{".agents/skills/sdlc-zz/SKILL.md": {"kind": "symlink", "owners": {"claude": {}}}}` makes `repair --yes` write
    69 files: 41 for claude, 28 for codex.
  - None of these entries is one the engine writes. It always records `sha256` and `version` for a file owner, and
    it never writes a symlink or a NUL path there.
  - The spec accepts that "a valid entry still names a bound harness", and `install-state.json` is protected and
    under CODEOWNERS. So this is LOW, and the code inherits it from 0035's `validate_entry`. Still, the
    threat-model row's "checked as the engine would have written it" overstates the check.
  - Fix:
    - require a 64-hex `sha256` and a `version` on every `file`/`symlink` owner in `_validate_owner`;
    - refuse control characters in `_parts`;
    - or take harness names only from `md-region` entries in `guidance_targets()`, and from file entries whose
      path that harness's `desired()` returns.
- **R1-3 (INFO, reproduced) The pointer describes skills a guidance-only bind doesn't project.** Without `.aiops/`,
  `bind gemini` writes `GEMINI.md` saying "The SDLC skills under `.agents/skills/sdlc-*/` call this repository's
  guidance file `AGENTS.md`", but no skill exists there yet. The bind's hint covers this, and the sentence is still
  true once `init` and a second bind have run. Fix (optional): word it conditionally ("If this repository has the
  SDLC skills under …").

## Plan conformance
All eight steps are done in order, one commit each. Each Deviation row is in its own step's commit (checked with
`git show <sha> -- plan.md`), and the rows match the diff:
- **S1.** The bare-`*` skip is reproduced and justified (R1-1). The tests add `mawk`, `nawk` and `git log -o*`
  beyond the plan's list.
- **S2.** No deviation. `docs/architecture.md`'s threat-model row changed in the same commit.
- **S3.** The mutant evidence is reproduced (see below).
- **S4.** The row says "Three 0037 tests … were updated" but names two, `HarnessProjections::test_desired_per_harness`
  and `ProjectionRendering::test_mappings_bind`, then "none in `Messages`". Only the word is wrong; the diff
  updates those two. The `LedgerHarnessNames` move above `__main__` is in the diff.
- **S5.** The upgrade test patches `asset_resources.read_text`, as logged.
- **S6.** The `GeminiLifecycle` class has the 7 logged cases, and `test_through_bin_sdlc` binds all four in two
  orders. The S6 mutant was reproduced in a copy (`gemini` dropped from both `agents.json` files): over
  `test_projection*.py`, 69 failures and 6 errors. That's the logged 66 + 6 plus the three `test_projections.py`
  pins the row didn't count in "across `GeminiBind` … and `GeminiLifecycle`".
- **S7.** README, CHANGELOG (`### Fixed`) and `docs/architecture.md` ("Projection mappings", "Left open by 0037/0038",
  the install-state row) match the code.
- **S8.** The two narrowed `Boundaries` tests were probed in a scratchpad clone, each change committed and then
  undone:

  | Change under `resources/` | Boundary tests |
  |---|---|
  | a line added to `templates/bindings/agents.md` | both fail |
  | a new `templates/bindings/new.md` | both fail |
  | an edited `defaults/harness-profiles.json` | both fail |
  | `canonical/skills/adr/` deleted | `test_resources_only_canonical_added` fails |
  | `gemini.md` deleted | `test_resources_only_canonical_added` fails |
  | an edited or added file in `resources/canonical/` | both pass |

  The last row is backed by the parity check: `scripts/canonical.py --check` exits 1 ("differs from its canonical
  source", "stray"), and 6 `*Script` tests fail. So the widening allows exactly the amended intent's two items. A
  further edit to `gemini.md` also passes, which is inherent: the tests can't judge content.

No out-of-scope change was found. The 16 changed files are the intent, spec, plan, `CHANGELOG.md`, `README.md`,
`docs/architecture.md`, both `agents.json` copies, `canonical.py`, `lifecycle.py`, `gemini.md`,
`schemas/agent.json` and four test files.

## Test-first evidence
Red runs used a HEAD-era copy of each step commit with only its code files taken from the step's parent:
- **S1** (`3d82199`, `canonical.py` and `schemas/agent.json` from the parent): `Residual0037` fails 92 subtests.
- **S2** (`7a4b190`, `lifecycle.py` from the parent): `test_invalid_entry_plans_nothing` fails for `repair` and
  `upgrade`. `test_valid_entry_plans_missing` stays green, as the plan says.
- **S3** (tests only). Mutants in copies of HEAD:
  - with the condition replaced by `if False`, both `SharedReplaceRefused` tests fail;
  - with only the `current` half removed (`True and all(_wants…)`), only `test_owner_shas_differ` fails;
  - with only the `_wants` half removed (`current and True`), only `test_co_owner_wants_other_bytes` fails.

  So each test pins its own branch.
- **S4** (`eedfd9b`, both `agents.json` from the parent): 5 failures across `GeminiProjections` (2) and `GeminiBind`
  (3).
- **S5** (`7de2ebf`, `gemini.md` from the parent): `test_region_names_agents_md` and
  `test_old_region_is_stale_then_refreshed` fail. `test_agents_template_unchanged` is a guard, green throughout, as
  logged.
- **S6**: integration coverage, with the mutant above as its red evidence.

**R1-4 (INFO, reproduced by reading the tests) Some integration assertions are looser than R-9's wording.**
- `run_orders` checks the rendered bytes and the owners once, after the whole bind sequence, and only the owners
  of `sdlc-intent/SKILL.md`, where R-9 says "after every bind".
- `test_guidance_only_start` counts lines ending in `(file, gemini)`, not `+ project` lines. Its "writes nothing"
  checks only that `.agents/` is absent, not that `install-state.json` is unchanged.
- The rollback test patches `_bound_mappings` instead of running main's engine. This review ran main's real
  engine, with the same result.

None hides a defect found here. Fix (optional): assert after each bind and on every shared path, count `+ project`
lines, and compare `install-state.json`'s bytes around the dry run.

**`make check`** was rerun by this review in a pristine `git archive HEAD` copy: lint and compile passed, and 1,252
tests ran in 757 s. It reported 1 failure and 8 errors, all caused by the environment, not by the code:
- **No git history (6 errors, 1 failure).** The archive copy has none. The 6 `test_lifecycle` Adoption/Compat errors
  are `git archive <old sha>` exiting 128, and `Migration0029` fails with "approval is not committed". Rerun in a
  `git clone` of the branch, `test_lifecycle.py` passes in full and `test_cli.py -k Migration0029` passes too.
- **Full disk (2 errors).** `test_packaging.PackageBuild`'s two venv tests (`test_neutral_guidance`,
  `test_clean_installs_run_without_checkout`) hit `ENOSPC`: the scratchpad's `/tmp` tmpfs had 256 MB left. They failed
  the same way on a rerun, so this review couldn't verify them. They build a venv and check the installed CLI's
  output, and 0038 doesn't change packaging. The implementer's S8 run reports the full suite OK (1,252 tests).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | Every AC is met and reproduced. R-9's "after every bind" is checked after each bind sequence (R1-4) |
| Security | 25 | 21 | No regression, and N-1 and N-2 are closed as specified. The denylist gaps (R1-1) and `validate_entry`'s looseness (R1-2) remain, both also on `main` |
| Test quality & test-first | 20 | 18 | Red runs are reproduced for S1, S2, S4 and S5. The S3 and S6 mutants are caught, each N-3 branch independently. Some assertions are loose (R1-4) |
| Plan conformance | 10 | 9 | Every row is in its step's commit and matches the diff. The S4 row's "Three" names two; the S6 count omits three unit pins |
| Maintainability | 5 | 4 | A one-line mapping change. `_exec_word`'s substring test also refuses `make docker-ok*` and `git --ok*` (development time only) |
| **Total** | 100 | **91** | PASS needs ≥ 80, no BLOCKER, every AC met |
