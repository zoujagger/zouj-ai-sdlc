---
id: 0026
title: Close the shell-parser gaps carried from the 0006 draft
status: Approved
spec: ./spec.md
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-12T11:40:37Z
approved-via: cli
approved-sha256: b8e34694769f9dd742f1f83f5d2cf588edcb889c6935bc91ee8deef0089dede7
---

# Plan: Close the shell-parser gaps carried from the 0006 draft

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
R-5 comes first: it is the smallest change (four blocks move up in one function), it is isolated from the parser, and
it flips one decision an existing test pins (0007 r8), which the human settles before anything else builds on it.
Then the two riskiest pieces, in the order their uncertainty is highest: R-2 (new git lookups on everyday branch
commands, the likeliest source of false positives and of latency) and R-4 (a semantic change to the human-owned path
lists in every guard, the likeliest source of corpus churn). R-1 and R-3 are mechanical after that. Docs, the release
and the verification close:
1. **S1 (R-5): the human-only text checks run in every repo.** In `_check_bash` (`guards.py:1164-1224`) the G-GATE-06
   (`:1188-1199`), G-ENV-02 (`:1200-1206`), uninstall G-GATE-07 (`:1207-1212`) and `human_only` G-GATE-07
   (`:1213-1220`) blocks move into one helper called before `if not initialized(root)` (`:1177`) and after
   `_scaffold_elsewhere` (`:1169`). The uninitialized hook-only block (`:1178-1186`) and its comment go.
2. **S2 (R-2): `switch`, `checkout <branch>` and `reset <ref>` are inspected like merges.** A new `_incoming_head`
   beside `_incoming_git` (`guards.py:1774`), reusing `_incoming_problem` (`:1452`) unchanged, `_git_operands`
   (`:1651`) with new `GIT_VALUE_OPTS` (`:1633`) entries, and `_git_bounded` (`:2174`).
3. **S3 (R-2): `revert`, `symbolic-ref HEAD <ref>` and `update-ref` of HEAD or its branch.** The cherry-pick commit
   listing (`:1825-1835`) is factored into one helper that takes its lookup function, so cherry-pick keeps
   `machine.git` (0027 owns it) and revert uses `_git_bounded`.
4. **S4 (R-4): case folding in the gate guard** (`engine.sh pre-bash`, `engine.sh pre-edit`, `cli._agent_blocked`):
   `machine.glob_hit_ci` beside `glob_hit` (`machine.py:98`), `_aiops_protected` (`guards.py:53`), `check_edit`
   (`:142-152`), the `.git` tests (`:1898`, `:2532`, `:2600`), `INCOMING_GUARDED_RE` (`:1449`), `_dest_guarded`
   (`:1566`), `_tracked_under`'s `:(icase)` pathspecs (`:2299`).
5. **S5 (R-4): case folding in the core**: `ListSet.match` (`core/lists.py:343`) for `secret-paths` and
   `protected-paths`, so guard-read (`core/rules/read.py:66`), guard-files (`core/rules/files.py:44`, `:51`) and
   guard-bash's secret scan (`secret_scan.py:88`) fold with no flag. The corpus replays here first.
6. **S6 (R-1): git plumbing** in `_check_command`'s gated git branch (`guards.py:2698-2807`), with the
   `GIT_TREE_WRITERS` checks (`:2725-2756`) factored into one helper both use, and `-c alias.NAME=VALUE` resolved.
7. **S7 (R-3): environment dumps** in guard-bash (`core/rules/bash.py`), judged at its two `ALLOW` exits (`:281-282`,
   `:292`) by one linear scanner.
8. **S8 (R-6): everyday commands, docs and ADRs** (architecture, CLAUDE.md rule 3, `defaults/rules`, `rules.md`,
   `docs/install.md`, ADRs 0004 and 0005 to Accepted), with their docs test.
9. **S9 (R-6): release 0.4.2.**
10. **S10: verification** (`make check`, `make validate`, the corpus, latency against `main`, end to end, PR and CI).

Each TDD step is two commits, as in 0023-0025: a tests-only red commit (`test(guards): … (0026 Sn, red)`), then the
change, whose body carries `Red: <sha> (<the failure>)` and `Green: make check OK (<n> tests)`.

**Code reused, not changed:** `_incoming_problem` (`guards.py:1452-1461`, intent folders pass; lockfiles count, as for
merges: resolved question 6), `_git_operands` (`:1651`), `_git_bounded` (`:2174`, strict and non-strict),
`_rel` (`:98`), `_block` (`:58`), `lock_procedure` (`:63`), `errors.ScanBounded` → G-FAIL-03 in
`_check_bash_bounded` (`:1139-1161`), the watchdog (`:1083-1136`), `ENV_RES` (`:361-373`), `ENGINE_RES` (`:328-339`),
`UNINSTALL_RE` (`:1030`), `tests/helpers.py` `RepoCase` (`:159`), `to_execution` (`:226`), `hook` (`:247`),
`tests/test_guards.py` `Incoming.commit_on`/`assertBlocked` (`:1703`, `:1671`), `Uninitialized.engine` (`:1200`),
`tests/test_core.py` `BashRule.fx`/`decide` (`:1844`, `:1856`), `Rules.read`/`write` (`:469`, `:472`),
`tests/test_shell_hooks.py` `PluginCopyCase.guard` (`:1159`), `tests/guard_corpus.py` `Fixture`.

**Facts checked while planning** (line numbers re-read on `11f668e`; the spec's were right unless named here):
- **Spec correction 1 (R-2, the lock).** `symbolic-ref` and `update-ref` are not in `GIT_LOCKED` (`:256-270`), so
  "keep `G-LOCK-03`" isn't true today. S3 adds their HEAD-moving forms (the ones R-2 inspects) to the lock, as
  `reset --soft` already is: `update-ref` of another branch keeps passing in states 1-3 as it does now.
- **Spec correction 2 (R-2, `inspected`).** Adding the six subcommands to the `inspected` set (`:2440`) alone would make
  `git switch -C benign HEAD~1 && git merge benign` laxer: today the switch sets `refs_moved` (it isn't in
  `GIT_READONLY_SUBS`, `:1728`), and `Round3.test_tar_abbreviations_and_time_of_check`
  (`tests/test_guards.py:2359-2362`) pins the refusal. They join `inspected` (so they don't refuse themselves)
  **and** set `refs_moved` for the segments after theirs, through a flag applied at the next segment.
- **Spec correction 3 (R-4, `_code_paths`).** Its `.aiops/` prefix (`:1016`) is a lock *exemption*. Folding it would
  let `git add .AIOPS/x.py` pass in states 1-3 on Linux (G-LOCK-04 today), against ADR 0005 ("allowances stay
  literal", "folding can only add a block"). It stays literal, like `readonly-exempt`, and so does `check_edit`'s
  `.aiops/` prefix (`:152`): a case variant is blocked before it (S4).
- **Spec correction 4 (flag "plumbing bypass routes").** Only `-c alias.x='!cmd'` is resolved today (`:2481-2487`);
  `GIT_RUNS_RE` (`:1681`) re-checks a plain alias's value as a command (`update-index …`), not as `git update-index …`.
  S6 resolves `-c alias.NAME=VALUE` (no `!`) when NAME is the subcommand. Aliases in the user's git config
  (`git co other`) stay a Known gap (S8).
- **Spec note (R-3).** `REGEXES` (`core/rules/bash.py:25`) are the values bash set, each proven equal to bash by
  `BashRule.test_regexes_equal_bash` (`tests/test_core.py:1880`, over `BASH_NAMES`, `:1720`). The dump check is a
  scanner of its own (`_env_dump`), as `gcloud_scan` (`:97`) is, not a new `REGEXES` entry.
- **Spec note (R-2, renames).** The new diffs pass `--no-renames`: with git's default rename detection,
  `--name-only` names only a rename's destination, so a target that moves `.aiops/config.json` away would not name
  it. The existing merge lookup (`:1816`) has the same gap; it is 0027's (`_incoming_git`'s older lookups).
- `git checkout feat/x` in `BashGuard.test_review_round6_forms` (`tests/test_guards.py:797`) names a branch that
  doesn't exist; R-2 refuses an unknown ref, so S2 creates `feat/x` there first (the case stays an allowed switch).
- `PromptAndSessionHooks.test_hook_only_commands_blocked_without_aiops` (`tests/test_guards.py:897-920`) asserts that
  `git commit -m "docs: the sdlc close step"` and `git ls-files | xargs grep -l sdlc` pass without `.aiops/` (0007 r8
  MINOR). Under R-5 both are G-GATE-07, as in an initialized repo today (`ENGINE_RES[0]` and the `xargs` form). S1
  moves them to the blocked list; CHANGELOG names them (stress-test question 2).
- The corpus (911: guard-bash 554, guard-read 130, guard-files 95, guard-deploy 86, guard-tests 46) holds no
  guard-bash command with `export`, `declare`, `typeset`, `set` or `ps` in command position, and no upper-case guarded
  name outside entries already blocked (`HOME/.aws/credentials`, `SECRET`, `AWS_SECRET_*`). No decision is expected to
  change; S5, S7 and S10 replay it. `engine.sh pre-bash` has no corpus entries: its decisions are pinned by
  `tests/test_guards.py`.
- `hooks/engine.sh` already runs `pre-bash` in every repo (`:16-26`) and blocks on any status but 0 and 2 (`:36-42`):
  no hook file changes, so no Bash 3.2 risk.
- `.claude-plugin/marketplace.json` has no `version`; only `plugin.json` (`:3`) does. README pins: `:3`, `:96`,
  `:104`, `:113`, `:185`. `git log v0.4.1..HEAD -- templates/scaffold templates/stacks` is empty, so the `0.4.2`
  scaffold-history entry equals 0.4.1's.

**Stress-test decisions (zoujagger, 2026-12-07).** The spec is not reopened:
1. Feature-branch switches: the strict rule stands, only the main refs are trusted (spec R-2, resolved question 1);
   no content-equals-main exemption.
2. The text refusals in repos without `.aiops/` (`sdlc close|approve|unlock` in any command text, `env -i` builds)
   are accepted, as ADR 0004 says; S9's CHANGELOG 0.4.2 names the forms.
3. The residual routes, `git read-tree <tree>` without `-u` then `git commit`, aliases in the user's git config
   (`git co other`), and `update-ref -d`/`symbolic-ref -d`, go into `docs/architecture.md` Known gaps in S8, for 0027.

**Fixture lesson (CLAUDE.md Lessons):** the payloads naming `.aiops/config.json`, workflows, lockfiles, merges or
`rm -rf .AIOPS` live in test files written with the Edit and Write tools, never in a heredoc or `echo … |` on the
command line; S10's end-to-end probes read their payloads from files in the scratchpad.

## Steps
- [x] **S1**: Run the human-only text checks in every repo (R-5, ADR 0004).
  - Files:
    - `lib/sdlc_engine/guards.py` (modify) `_check_bash` (`:1164`): a helper holding today's four blocks in today's
      order, with today's texts, called after `_scaffold_elsewhere` and before the initialized check:
      ```python
      def _human_only(cmd, plain, hook_sh, human_only, initialized_):
          """G-GATE-06, G-ENV-02, G-GATE-07 on the command text, in every repo (0026 R-5, ADR 0004): what they protect
          may be another repo's gate, so where the session started says nothing about the risk."""
          ...  # the blocks of :1188-1220, unchanged; G-GATE-07's human_only procedure keeps the
               # uninitialized repo's setup hint (:1184-1185) when not initialized_, today's text otherwise
      ```
      The `if not initialized(root)` branch keeps only `_check_command(…, gates=False)`. The hook-only block
      (`:1180-1186`) and the comment "an unrelated project can still name the other subcommands" (`:1178-1179`) go.
      `G-GATE-06`'s `git commit -F <file>` check (`:2762-2777`) stays in `_check_command`'s gates.
    - `defaults/rules` (modify) `:16`, `:18`: `G-GATE-06` and `G-ENV-02` stage `intent-spec-plan` → `every-repo`.
    - `tests/test_guards.py` (modify):
      - new class `HumanOnlyEveryRepo(RepoCase)`: a sibling git repo without `.aiops/` (`self.root.parent /
        f"{self.root.name}.plain"`, `git init`, removed in cleanup) is the session (`cwd` and `CLAUDE_PROJECT_DIR`),
        `self.root` (state 4) is the repo beside it; every call goes through `hooks/engine.sh pre-bash`, as
        `Uninitialized.engine` does (`:1200`).
        - `test_blocked_without_aiops`: AC-5's commands with `<repo>` = `self.root`: `cd <repo> && unset CLAUDECODE;
          sdlc close 0025` (G-ENV-02), `unset CLAUDECODE CLAUDE_CODE_CHILD_SESSION` (G-ENV-02),
          `env -u CLAUDECODE bin/sdlc approve 0001 intent` (G-ENV-02), `cd <repo> && sdlc unlock` (G-GATE-07),
          `sdlc close 0001` (G-GATE-07), `sdlc uninstall` (G-GATE-07),
          `git commit -m x --trailer "AIOps-Approval: plan 0001 sha256=abc"` (G-GATE-06), `env -i PATH=/usr/bin make`
          (G-ENV-02, resolved question 3). Each exits 2 with its id, `Procedure:` and `sdlc why`.
        - `test_same_rule_as_initialized`: each of those commands gets the same rule id from the plain repo and from
          `self.root` (run from `self.root`, without the `cd`).
        - `test_still_allowed_without_aiops`: `sdlc status`, `sdlc uninstall --dry-run`, `sdlc where`,
          `sdlc setup --profile solo --dry-run`, `unset FOO`, `export FOO=1`, `echo hello` exit 0.
      - `PromptAndSessionHooks.test_hook_only_commands_blocked_without_aiops` (`:897-920`): the two 0007 r8 MINOR
        cases move to the blocked list (G-GATE-07), the comment says why (0026 R-5, ADR 0004).
    - `tests/test_rules.py` (modify) new class `Stages0026`: `why("G-GATE-06")` and `why("G-ENV-02")` print
      `in every repo` and keep `class: gate`.
  - Test first: `test_blocked_without_aiops` fails (exit 0 for all but the hook-feeding forms), and so do
    `test_same_rule_as_initialized`, the moved 0007 cases and `Stages0026`. `test_still_allowed_without_aiops` passes
    at red (the regression pin); so does `SafetyPassFuzz.test_common_commands` (`:2134`).
  - Covers: AC-5
- [x] **S2**: Inspect `git switch`, `git checkout <branch>` and `git reset <ref>` like a merge (R-2).
  - Files:
    - `lib/sdlc_engine/guards.py` (modify):
      - `GIT_VALUE_OPTS` (`:1633`) gains `switch` (`-c`, `-C`, `--create`, `--force-create`, `--orphan`,
        `--conflict`), `checkout` (`-b`, `-B`, `--orphan`, `--conflict`, `--pathspec-from-file`) and `reset`
        (`--pathspec-from-file`).
      - `HEAD_MOVERS = {"switch", "checkout", "reset", "revert", "symbolic-ref", "update-ref"}` and a new
        `_incoming_head(sub, rest, root, refs_moved)`, called first in `_incoming_git` (`if sub in HEAD_MOVERS:
        return _incoming_head(…)`), before its `--abort` and sub filters. Sketch:
        ```python
        EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

        def _head_target(sub, rest, root):
            """(target, why) for a switch/checkout/reset that moves HEAD, the index or the tree to another commit;
            (None, None) for its path forms (judged as today) and for no move."""
            if "--" in rest or any(a.startswith("--pathspec-from-file") or a in ("-p", "--patch") for a in rest):
                return None, None                                   # the path form
            ops, vals = _git_operands(sub, rest)
            new = next((k for k in ("-b", "-B", "-c", "-C", "--create", "--force-create", "--orphan") if k in vals),
                       None)
            if new:                                                 # a new branch: its start point, if any
                if ops:
                    return ops[0], None
                return (EMPTY_TREE, None) if sub == "switch" and new == "--orphan" else (None, None)
            if not ops:
                return None, None                                   # `git reset`, `git checkout`: HEAD
            if len(ops) > 1 and sub != "switch":
                return None, None                                   # `checkout <rev> <paths>`, `reset <rev> <paths>`
            op = "@{-1}" if ops[0] == "-" else ops[0]
            if _git_bounded(root, "rev-parse", "-q", "--verify", f"{op}^{{commit}}", word=op) is not None:
                return op, None                                     # non-strict: a miss is None, a timeout raises
            if sub != "switch" and _is_path(root, op):
                return None, None                                   # an existing or tracked path (a deleted file)
            dwim = _dwim_remote(root, op) if sub != "reset" else None
            if dwim:
                return dwim, None
            return None, f"`git {sub} {op}` can't be inspected (unknown ref: fetch it first)"
        ```
        `_is_path` is `(root / op).exists()` or a non-empty `git ls-files -z -- <op>` (`_git_bounded`, strict);
        `_dwim_remote` lists `for-each-ref --format=%(refname) refs/remotes/*/<op>` (strict) and returns the one
        ref, else None. `_incoming_head` then: a `refs_moved` call with a target → the existing "an earlier part of
        this command moves a ref" reason; a target in `trusted` (the main refs, `:1779`) → None; else
        `git diff -z --name-only --no-renames HEAD <target>` through `_git_bounded(strict=True)` and
        `_incoming_problem` → `` `git {sub} {target}` would bring in '{hit}', which is human-owned or protected ``.
        `--soft`, `--mixed`, `--keep`, `--merge` and `--hard` all count (resolved question 4).
      - `_check_command` (`:2438-2450`): the six join `inspected`, and a segment whose `gsub` is in `HEAD_MOVERS` sets
        `refs_moved_next = True`, applied at the start of the next segment (beside `prior_written`), so a later
        merge or switch in the same command still reads its own HEAD as moved.
      - The G-FILE-06 procedure (`:2706-2707`) is unchanged; the reason names the subcommand.
    - `tests/test_guards.py` (modify):
      - new class `HeadMoves(Incoming)` (state 4; `commit_on`, `assertBlocked`, `bash` reused). `setUp` makes
        branch `other` changing `.aiops/config.json`, `wf` changing `.github/workflows/aiops-gates.yml`, `dep`
        changing `.github/workflows/deploy.yml`, `lock` changing `package-lock.json`, `clean` changing
        `src/app.py`, and `main` plus `refs/remotes/origin/main` at a commit changing `.aiops/config.json`
        (as `test_merge_rebase_cherry_pick` does, `:1729-1731`).
        - `test_blocked` (AC-2): `git switch other`, `git checkout other`, `git switch wf`, `git checkout dep`,
          `git reset --hard other`, `git reset other` (`--mixed`), `git reset --keep wf`, `git switch --detach dep`,
          `git checkout -b x other`, `git switch -c y wf`, `git checkout -B z dep`, `git switch lock` (resolved
          question 6) → G-FILE-06. Then on the current branch a commit changing `.aiops/config.json`, and
          `git reset --soft HEAD~1` and `git reset --hard HEAD~1` → G-FILE-06.
        - `test_allowed` (AC-2): `git switch main`, `git checkout origin/main`, `git reset --hard origin/main`,
          `git switch clean`, `git switch -c x`, `git checkout -b y`, `git checkout -- src/app.py`,
          `git checkout src/app.py`, `git reset`, `git reset --hard` (gate guard), `git stash`, `git switch -`
          after a clean switch, `git checkout --orphan o` → exit 0.
        - `test_bypass_forms`: DWIM (`git update-ref refs/remotes/origin/dw other`, then `git checkout dw`),
          `git checkout -` back to `other` (`@{-1}`), `git -C . switch other`, `git switch --orphan o` (the empty
          tree deletes `.aiops/config.json`), `git branch -f clean other && git switch clean` (refs moved),
          `git switch clean && git merge clean` (a later merge after a switch: still refused, as today) →
          blocked.
        - `test_unknown_ref_blocked`: `git switch nosuch`, `git checkout nosuch`, `git reset --hard nosuch` →
          G-FILE-06 naming `unknown ref`. `test_deleted_tracked_file_is_a_path`: with `src/app.py` deleted on disk,
          `git checkout src/app.py` → exit 0.
        - `test_lookup_failure_fails_closed`: in-process `guards.check_bash`; `subprocess.run` patched to raise
          `TimeoutExpired` for `git diff` → G-FAIL-03 naming the target; a `git diff` exiting 128 (strict) →
          G-FAIL-03 `a failed git lookup`.
      - `BashGuard.test_review_round6_forms` (`:754`, the case at `:797`): `git(self.root, "branch", "feat/x")`
        before the allowed list.
  - Test first: `test_blocked`, `test_bypass_forms` (but the two refs-moved cases, which pass today) and
    `test_unknown_ref_blocked` fail (exit 0); `test_lookup_failure_fails_closed` fails (no lookup). `test_allowed`,
    `test_deleted_tracked_file_is_a_path` and `Round3.test_tar_abbreviations_and_time_of_check` pass at red: the pins.
  - Covers: AC-2
- [x] **S3**: Inspect `git revert`, `git symbolic-ref HEAD <ref>` and `git update-ref` of HEAD or its branch (R-2).
  - Files:
    - `lib/sdlc_engine/guards.py` (modify):
      - `_listed_commits(root, ops, lookup)`: the commit listing of `:1825-1831` (ranges through `rev-list`, else
        `rev-parse -q --verify <op>^{commit}` each), with `lookup` = `git` for cherry-pick (unchanged) and a
        `_git_bounded` wrapper for revert. `GIT_VALUE_OPTS` gains `revert` (`-m`, `--mainline`, `-X`, `--strategy`,
        `--strategy-option`, `--cleanup`), `update-ref` and `symbolic-ref` (`-m`).
      - `_incoming_head` for `revert`: `--abort`/`--continue`/`--skip`/`--quit` → None; `--stdin` → "reads its
        commits from input"; no commits → "unknown commit"; each commit diffed against its parent (`-m` honoured,
        a root commit through `show --name-only`), `--no-renames`, strict, with **no** main trust (resolved question
        1); a hit → `` `git revert {c[:10]}` would bring in '{hit}' … ``.
      - `symbolic-ref`: `-d`/`--delete`, `--short`, `-q` and one operand → None (read forms; `-d` is a Known gap);
        `HEAD <ref>` → target `<ref>`. `update-ref`: `--stdin` → refused fail-closed; `-d` → None (Known gap);
        `<ref> <new> [<old>]` with `<ref>` = `HEAD` or the branch HEAD names (`symbolic-ref -q HEAD`,
        non-strict: detached → only `HEAD` counts) → target `<new>`; any other ref → None (a later switch to it is
        inspected, and `refs_moved` covers the same command). An unresolvable target → refused.
      - The lock (`:2778-2785`): `sub in GIT_LOCKED or … or _moves_head(sub, rest, root)`, where `_moves_head` is
        true for the `symbolic-ref HEAD <ref>` and HEAD-branch `update-ref` forms (spec correction 1). `reset` and
        `revert` are in `GIT_LOCKED` already.
    - `tests/test_guards.py` (modify) new class `HeadMovesRefs(HeadMoves)` (the S2 tests not re-run):
      - `test_revert` (AC-2): a commit on the branch changing `.github/workflows/aiops-gates.yml`, then
        `git revert --no-edit HEAD` and `git revert --no-commit HEAD` → G-FILE-06; a commit changing `src/app.py` →
        `git revert --no-edit HEAD` exit 0; a range `HEAD~2..HEAD` holding the first → blocked; a merge commit with
        `-m 1` → judged against its first parent; `git revert --abort` → exit 0; `git revert nosuch` → blocked.
      - `test_ref_plumbing` (AC-2): `git symbolic-ref HEAD refs/heads/other`, `git update-ref HEAD other`,
        `git update-ref refs/heads/feat/0001-csv-export other`, `echo x | git update-ref --stdin`,
        `git symbolic-ref HEAD refs/heads/nosuch` → G-FILE-06; `git symbolic-ref HEAD`,
        `git symbolic-ref --short HEAD`, `git update-ref refs/heads/scratch other`,
        `git update-ref refs/heads/feat/0001-csv-export origin/main` → exit 0.
      - `test_locked_states` (state 1, `.aiops/` intent only): `git reset --soft HEAD~1`, `git revert HEAD` →
        G-LOCK-03 (unchanged); `git symbolic-ref HEAD refs/heads/main`, `git update-ref HEAD main` → G-LOCK-03 (new);
        `git update-ref refs/heads/scratch main`, `git symbolic-ref HEAD` → exit 0.
  - Test first: `test_revert` and `test_ref_plumbing` fail on every blocked case (exit 0); `test_locked_states` fails
    on the two new G-LOCK-03 cases. The allowed cases pass at red.
  - Covers: AC-2
- [x] **S4**: Compare guarded names case-insensitively in the gate guard (R-4, ADR 0005).
  - Files:
    - `lib/sdlc_engine/machine.py` (modify): beside `glob_hit` (`:98`):
      ```python
      def glob_hit_ci(rel, patterns):
          """glob_hit, literal first, then casefolded on both sides (0026 R-4, ADR 0005): folding only adds a match.
          For the protected-paths and secret-paths lists only; allowances (readonly-exempt) stay literal."""
          folded = rel.casefold()
          return next(((g, r) for g, r in patterns
                       if fnmatchcase(rel, g) or fnmatchcase(folded, g.casefold())), None)
      ```
    - `lib/sdlc_engine/guards.py` (modify):
      - `_aiops_protected` (`:53`): matches `rel` or `rel.casefold()`. `INCOMING_GUARDED_RE` (`:1449`) is matched on
        the folded rel in `_incoming_problem`; `_dest_guarded` (`:1566-1574`) compares folded prefixes.
      - `check_edit` (`:142-152`): G-ART-01 when `GUARDED_RE` matches the rel or its folded form, or when the folded
        rel is in the `.aiops` tree (`INTENT_TREE_RE`) and the literal rel isn't under `.aiops/` (a case variant of
        an artifact: reason "'{rel}' is a case variant of .aiops/ …", procedure "edit the lower-case path"). The
        literal `.aiops/` exemption and `readonly-exempt` stay as they are (spec correction 3).
      - A helper `_in_git_dir(rel)` (folded `.git` or `.git/…`) at `:1898`, `:2532`, `:2600`.
      - `glob_hit` → `glob_hit_ci` for protected-paths and secret-paths: `:1459`, `:2221`, `:2225`, `:2230`,
        `:2345`, `:2347`, `:2586`, `:2609`, `:2629-2630`, `:2746`; the `g.startswith(prefix)` tests at `:1572`,
        `:2340` and `:2746` compare folded. `_code_paths` (`:1014`), `check_edit`'s `readonly-exempt` (`:152`) and
        `toolchain-paths` (`:1939`) keep `glob_hit`.
      - `_tracked_under` (`:2299`) and the single lookups in `_protected_files_under` (`:2229`) and
        `_contains_protected` (`:2343`) pass `:(icase)<rel>`; the batched attribution bisects git's output sorted by
        `casefold()` with `r.casefold() + "/"` keys, so a `.GitHub` target finds `.github/…` entries.
    - `lib/sdlc_engine/cli.py` (modify) `_agent_blocked` (`:626-628`): `glob_hit_ci`.
    - `tests/test_guards.py` (modify) new class `CaseFolding(RepoCase)` (state 4 unless named):
      - `test_shell_targets_fold` (AC-4): `rm -rf .AIOPS`, `rm -rf .Aiops/0001-demo` → G-ART-05 with the message of
        `rm -rf .aiops`; `echo x > .AIOPS/config.json` → G-ART-05; `echo x > .GitHub/workflows/aiops-gates.yml`,
        `echo x > .Claude/settings.json` → G-FILE-01; `echo x > .GIT/config` → G-TOOL-03;
        `git checkout -- .GitHub/workflows/deploy.yml` → G-FILE-03; `rm -rf .GitHub` with a real `.GitHub/` dir
        holding a tracked `workflows/aiops-gates.yml` → G-FILE-05.
      - `test_edit_write_fold` (AC-4, `pre-edit`): `Write .AIOPS/config.json` → G-ART-01; `Write
        .Aiops/0001-csv-export/plan.md` → G-ART-01; `Write .aiops/0001-csv-export/notes.md` → exit 0 (literal).
      - `test_exemptions_stay_literal` (AC-4, state 1): with `docs/*` in `.aiops/config/readonly-exempt`,
        `Write DOCS/x.py` → G-LOCK-01 and `echo x > DOCS/x.py` → G-LOCK-02; `git add .AIOPS/x.py` → blocked.
      - `test_glob_hit_ci`: literal hit first; `.ENV` hits `.env*`; `Docs/*` hits `docs/x`; the Kelvin sign
        (`K`) folds to `k`; `[[:upper:]]*` still matches `A` literally; `readonly-exempt` callers unchanged.
      - `test_tracked_under_icase`: `_tracked_under(root, [".GITHUB", "src"])` returns the tracked
        `.github/workflows/…` files under `.GITHUB` and `src/app.py` under `src`, from one lookup.
      - `test_agent_blocked_folds`: `cli._agent_blocked(root, ".Claude/settings.json")` and
        `(root, ".ENV")` are True.
  - Test first: every blocked case in `test_shell_targets_fold`, `test_edit_write_fold` and the folded cases of
    `test_glob_hit_ci` (`AttributeError`: no `glob_hit_ci`), `test_tracked_under_icase` and `test_agent_blocked_folds`
    fail. `test_exemptions_stay_literal` passes at red: the pin.
  - Covers: AC-4
- [x] **S5**: Compare `secret-paths` and `protected-paths` case-insensitively in the core lists (R-4, ADR 0005).
  - Files:
    - `lib/sdlc_engine/core/lists.py` (modify) `ListSet.match` (`:343`):
      ```python
      FOLDED = frozenset({"secret-paths", "protected-paths"})  # ADR 0005; test-paths and toolchain-paths stay literal

      def match(self, name, rel):
          folded = rel.casefold() if name in FOLDED else None
          for source in self.SOURCES:
              for k, (glob, reason) in enumerate(self._source(name, source)):
                  # the deadline, then the literal Glob, as today; then, when folding changes either side:
                  if folded is not None and (folded != rel or glob.casefold() != glob):
                      g = self._globs.get((name, source, k, "ci")) or self._globs.setdefault(
                          (name, source, k, "ci"), Glob(glob.casefold()))
                      if g.match(folded):
                          return glob, reason
          return None
      ```
      The deadline check stays before every entry, both compilations included; the plugin list is still matched
      before the project list is read.
    - `tests/test_core.py` (modify):
      - `Lists.test_secret_and_protected_fold`: `.ENV` and `A.PEM` match the secret list, `.Claude/settings.json`
        a protected list; a project `Docs/*` matches `docs/x`; a `test-paths` list doesn't fold; a folded pattern over
        256 bytes (`ß` × 200 folds to 400 bytes) compiles and matches under the deadline; the order (plugin first) and
        "each list read once" hold (`test_each_list_is_read_once`, `:206`, unchanged).
      - `Rules.test_case_variants` (AC-4): `Read .ENV` → G-SEC-06; `Read .ENV.EXAMPLE` → G-SEC-06 (template names
        stay literal); `Write .Claude/settings.json` (initialized) → G-FILE-04; `Write .AIOPS/config.json`
        (initialized) → G-FILE-04 (guard-files; `engine.sh pre-edit` gives G-ART-01, S4); `Read README.md`,
        `Write src/App.py` → allowed.
      - `BashRule.test_scan_folds_case`: `cat .ENV`, `cat ~/.SSH/id_ed25519` → G-SEC-03 in both fixtures.
  - Test first: the folded cases fail (None or allowed); the allowed cases and the corpus classes pass at red.
    After green, `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter` and
    `BashRule.test_corpus_through_the_rule` must still pass; a changed entry is logged here as stricter.
  - Covers: AC-4
- [x] **S6**: Judge git plumbing like the porcelain it bypasses (R-1).
  - Files:
    - `lib/sdlc_engine/guards.py` (modify):
      - `PLUMBING = {"update-index", "checkout-index", "read-tree", "hash-object"}` and
        `_plumbing_targets(sub, rest) -> (paths, whole, opaque)`:
        - `update-index`: `--stdin`, `--index-info` → opaque; `-g`/`--again` → whole; `--cacheinfo <mode>,<sha>,<path>`
          (and `--cacheinfo=…`) → its path field, the old three-word form → its third word; `--index-version`
          skips its value; every other operand (after `--` too) is a path; `--refresh`, `--really-refresh` and the
          other option-only forms → no targets.
        - `checkout-index`: `--stdin` → opaque; `-a`/`--all` (also in a cluster: `-fa`) → whole; operands joined to
          `--prefix=<p>` (`<p>` + path, so `--prefix=.git/hooks/ x` targets `.git/hooks/x`).
        - `read-tree`: `-u` (also with `-m`, `--reset`, any tree-ish) → whole; without `-u` → nothing.
        - `hash-object`: without `-w` → nothing; with it, `--stdin`/`--stdin-paths` → opaque, operands → paths
          (`-t` skips its value).
      - `_tree_write_problem(sub, rels, root, verb)`: the `GIT_TREE_WRITERS` checks (`:2734-2756`) as one helper →
        G-ART-08 (`_aiops_protected`) or G-FILE-03 (protected glob, or a directory above one); the porcelain calls it
        with its verb, unchanged messages. In the gated git branch, after `_patch_check` (`:2715-2724`): for
        `sub in PLUMBING`, `whole` or `opaque` → G-ART-08 ("`git {sub}` … writes paths it can't name (`.aiops/`
        included)"; procedure: name the paths through porcelain, `git restore <path>`, `git switch <branch>`), else
        `_tree_write_problem(…, "stage or write")`. After `if not locked: continue` (`:2778`): `sub in PLUMBING` with
        a code path (`_code_paths`) → G-LOCK-03.
      - In the git block (`:2438`): a `-c alias.NAME=VALUE` with no `!` whose NAME is `gsub` is re-checked as
        `git VALUE <rest>` one level down (`_check_command`, `depth + 1`), as the `!` form is (`:2481-2487`).
    - `defaults/rules` (modify) `:38`: `G-ART-08 gate artifacts a git command (porcelain or plumbing) deleting,
      rewriting, staging or writing an artifact or engine file`.
    - `tests/test_guards.py` (modify) new class `Plumbing(RepoCase)`, the blob sha from `git hash-object` in setUp:
      - `test_blocked_state_4` (AC-1): `git update-index --add --cacheinfo 100644,<sha>,.aiops/config/readonly-exempt`
        → G-ART-08; `… 100644,<sha>,.github/workflows/aiops-gates.yml` → G-FILE-03; `git checkout-index -f --
        .aiops/config/readonly-exempt` → G-ART-08; `git checkout-index -a -f` → G-ART-08; `git read-tree -u -m HEAD~1`
        → G-ART-08; `git hash-object -w .aiops/config.json` → G-ART-08. Each message has `Procedure:` and `sdlc why`.
      - `test_read_only_forms_pass` (AC-1): `git hash-object src/app.py`, `git update-index --refresh`,
        `git update-index --really-refresh`, `git read-tree HEAD`, `git ls-files`, `git cat-file -p HEAD`,
        `git update-index --add src/app.py` (state 4) → exit 0.
      - `test_opaque_and_bypass_forms`: `git update-index --index-info < f`, `git ls-files | git update-index
        --stdin`, `git checkout-index --stdin < f`, `git hash-object -w --stdin-paths < f` → G-ART-08;
        `git update-index --cacheinfo 100644 <sha> .aiops/config.json` (old form) → G-ART-08;
        `git checkout-index -f --prefix=.git/hooks/ pre-commit` → G-FILE-03; `git -c alias.ui=update-index ui --add
        --cacheinfo 100644,<sha>,.claude/settings.json` → G-FILE-03; `git -c alias.sw=switch sw other` (S2's
        fixture branch) → G-FILE-06.
      - `test_lock` (AC-1, state 1): `git update-index --add src/app.py`, `git checkout-index -f -- src/app.py`,
        `git hash-object -w src/app.py` → G-LOCK-03; `git update-index --refresh` → exit 0.
  - Test first: every blocked case fails (exit 0); `test_read_only_forms_pass` passes at red (the pin).
  - Covers: AC-1
- [x] **S7**: Refuse the environment dumps by `export`, `declare`, `typeset`, `set` and `ps e` in guard-bash (R-3).
  - Files:
    - `lib/sdlc_engine/core/rules/bash.py` (modify): a scanner beside `gcloud_scan` (`:97`), run on `u`:
      ```python
      # a command word's position (0026 R-3): the start, after ;&|(`{, a keyword, `!`, a shell's -c, and the
      # builtin/command/eval/exec prefixes and assignments; `u` is folded to single spaces, so each piece is literal
      _DUMP_POS = re.compile(
          r"(^|[;&|(`{] ?|\b(then|do|else|if|elif|while|until) |! |\s-\w*c )"
          r"((builtin|command|eval|exec) |\w+=\S* )*(?P<w>export|declare|typeset|set|ps)(?= |$|[;&|)}`])"
      )
      _SIMPLE_END = re.compile(r"[;&|)}`]")
      PS_VALUE = {"-o", "-O", "-p", "-q", "-u", "-U", "-g", "-G", "-t", "-C", "-s", "--format", "--sort", "--pid",
                  "--ppid", "--user", "--group", "--tty", "--sid", "--cols", "--rows", "--quick-pid"}
      PS_BSD_VALUE = set("oOpqtU")  # BSD letters taking the next word (`ps o user`); BSD `u` takes none

      def _env_dump(u):
          """True for a command that prints the whole environment: `export`/`export -p` (options only),
          `declare`/`typeset` bare or with only options holding p or x, a bare `set`, `ps` with the BSD `e` letter
          or `-E`. Linear: one finditer, then one token pass per match up to the simple command's end."""
      ```
      In `decide`: `if not enabled: return _dump_block(u) or ALLOW` (`:281-282`) and `return _dump_block(u) or ALLOW`
      (`:292`), `_dump_block` returning `_block("G-ENV-03", "dumping the environment can print secrets",
      ENV_PROCEDURE)` directly (never `heuristic`: no allowance lifts it, ADR 0002).
    - `defaults/rules` (modify) `:101`: `G-ENV-03 heuristic every-repo dumping the environment (env or printenv as a
      word; export, declare, typeset, set or ps e with no name, never allowable)`.
    - `tests/test_core.py` (modify) in `BashRule`:
      - `test_env_dumps` (AC-3): in `fx("init")` and `fx("plain")`, `export`, `export -p`, `declare -x`,
        `declare -p`, `declare`, `typeset -x`, `typeset -p`, `set`, `ps eww $$`, `ps aeux`, `ps e`, `ps -E`,
        `export -p | grep TOKEN` → G-ENV-03 with `ENV_PROCEDURE`; `export FOO=1`, `export FOO`, `declare -a arr`,
        `declare -p FOO`, `set -e`, `set -euo pipefail`, `set -o`, `set +o`, `set -- a b`, `ps aux`, `ps -ef`,
        `ps -e`, `ps -C chrome`, `ps -o user,etime`, `ps o user`, `ps -p 1 -o comm=`, `npm config set x y`,
        `gcloud config set project p`, `poetry export -f requirements.txt`, `docker export c`, `echo set`,
        `git commit -m export` → allowed.
      - `test_env_dump_positions`: `builtin export -p`, `command declare -x`, `eval set`, `bash -c 'export -p'`,
        `x; set`, `if true; then set; fi`, `(set -o posix; set)`, `FOO=1 export`, `{ export; }` → G-ENV-03.
      - `test_env_dump_not_allowable`: an `allowed-commands` holding `G-ENV-03 export -p` and `G-ENV-03 set` leaves
        both blocked (`fx("init", files=…)`), while `G-ENV-03 ls env` still lifts `ls env`.
      - `test_env_dump_scan_is_linear`: `"export" + " -p" * n + " x"` and `"ps " + "a" * n` at 16, 32 and 64 KB
        (under the cap), CPU time in a child, best of three, each doubling under 3×, as `Prescan` does (0025 S2).
    - `tests/test_shell_hooks.py` (modify) new class `EnvDumps(PluginCopyCase)`: `test_guard_bash_blocks_dumps`
      (AC-3) sends `export -p`, `set` and `ps -E` through `hooks/guard-bash.sh` with and without `.aiops/` (exit 2,
      `[G-ENV-03]`), and `set -euo pipefail` (exit 0).
  - Test first: the blocked cases fail (allowed today); the allowed cases pass at red; the growth test passes at
    red (no scanner yet) and pins the scanner after green. The corpus classes are re-run after green.
  - Covers: AC-3
- [x] **S8**: Pin the everyday commands, and say in the docs what is closed and what stays open (R-6).
  - Files:
    - `tests/test_guards.py` (modify) `EverydayCommands.COMMANDS` (`:1603`) gains `git switch -c x`,
      `git checkout -b y`, `git stash`, `set -euo pipefail`, `set -o`, `set +o`, `export FOO=1`, `declare -a arr`
      and `ps aux` (all three Bash hooks, state 4 and uninitialized).
    - `tests/test_cli.py` (modify) new `Docs.test_docs_describe_0026`:
      - Known gaps: "Git commands" no longer names `update-index`, `checkout-index`, `read-tree`,
        `` `switch` `` or `revert`, and names `update-ref -d`, `read-tree` without `-u` and aliases from git config;
        "File forms" no longer names `.AIOPS`; "Environment dumps" no longer names `` `export` `` or `ps e` and names
        dynamic command words; a line names filesystem folding beyond `casefold()`;
      - the threat-model rows: "The agent runs a human-only engine command" names `every repo` and `ADR 0004`;
        "The agent removes or rewrites `.aiops/`" names `.AIOPS` and `ADR 0005`; "The agent deletes a protected
        tree" names `switch`, `reset`, `revert`, `update-ref` and `update-index`;
      - "Gates dormant by default" names `G-GATE-06`, `G-ENV-02` and `G-GATE-07`;
      - CLAUDE.md rule 3 names `G-GATE-06`, `G-ENV-02` and `G-GATE-07`;
      - `docs/adr/0004-*.md` and `0005-*.md` read `Status: Accepted`;
      - `rules.md`: G-GATE-07 no longer holds "only the hook-feeding forms are refused"; G-ENV-03 names `export`,
        `set` and `ps e`; G-FILE-06 names `switch`, `reset`, `revert`; G-ART-08 names `plumbing`; G-LOCK-03 names
        `update-ref`; G-ART-05, G-FILE-01 and G-SEC-06 name `case`;
      - `docs/install.md`'s always-on list names environment dumps and the human-only engine commands.
    - `docs/architecture.md` (modify): "Gates dormant by default" (`:119-127`); the threat-model rows `:143`
      (in every repo, ADR 0004), `:149` (case-insensitive names, ADR 0005), `:150` (G-FILE-06 adds switch,
      checkout <branch>, reset, revert, `symbolic-ref`/`update-ref` of HEAD; plumbing through G-ART-08/G-FILE-03),
      `:154` (adds the dumps and the human-only text checks), and "Secrets read into the session" (the dumps);
      Known gaps (`:174-247`): the intro count; "Git commands" keeps clone's default directory and gains
      `update-ref -d`/`symbolic-ref -d`, `read-tree <tree>` without `-u` then `git commit`, and aliases in the
      user's git config (`git co other`),
      each marked for 0027 (stress-test decision 3); "File forms" drops `.AIOPS` and gains APFS/NTFS folding beyond
      `casefold()`; "Environment dumps" keeps dynamic command words (`x=export; $x -p`) and the G-ENV-05 false
      positives; "Archive members and incoming git" adds that `_incoming_git`'s merge lookups are non-strict and
      rename-blind (0027).
    - `CLAUDE.md` (modify) rule 3 (`:16-20`): the always-on list adds "the human-only text checks (G-GATE-06,
      G-ENV-02, G-GATE-07)".
    - `defaults/rules.md` (modify): G-GATE-06 (`:26-28`), G-GATE-07 (`:30-35`), G-ENV-02 (`:37-40`), G-LOCK-03
      (`:50-52`), G-ART-05 (`:90-92`), G-ART-08 (`:102-104`), G-FILE-01 (`:110-113`), G-FILE-06 (`:133-138`),
      G-SEC-06 (`:201-203`), G-ENV-03 (`:338-342`).
    - `defaults/rules` (modify) `:46`: G-FILE-06's summary adds switch, reset, revert and ref plumbing.
    - `docs/adr/0004-human-only-checks-run-in-every-repo.md` and
      `docs/adr/0005-guarded-names-compare-case-insensitively.md` (modify): `Status: Accepted`.
    - `docs/install.md` (modify) `:86-92`: the always-on list adds environment dumps and the human-only engine
      commands.
  - Test first: `test_docs_describe_0026` fails on the current docs; the extended `EverydayCommands` passes at red and
    stays green (the pin).
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S9**: Release 0.4.2.
  - Files:
    - `tests/test_shell_hooks.py` (modify) `ShellHooks.test_version_matches_changelog` (`:605-609`): `"0.4.2"`
      (0026, the 0006 parser gaps, a patch release).
    - `tests/test_cli.py` (modify) `Docs.test_changelog_has_the_release` (`:1458`): `version == "0.4.2"`; the newest
      section names `.aiops/0026-shell-parser-gaps/`, `G-FILE-06`, `G-ART-08`, `G-ENV-03`, `G-ENV-02`, `G-GATE-07`,
      `G-GATE-06`, `update-index`, `switch`, `revert`, `export`, `ps e`, `.AIOPS`, `Linux`, `casefold`, `ADR 0004`,
      `ADR 0005`, `sdlc close` and `no interface change`; the 0.4.1 checks move to an explicit `## [0.4.1]` slice;
      `assertNotIn("v0.4.1", readme)`.
    - `.claude-plugin/plugin.json` (modify): `version` `0.4.2`.
    - `CHANGELOG.md` (modify): `## [0.4.2] - <merge date>` above `[0.4.1]`: a lead (the five 0006 gaps closed, no
      CLI, hook, config or artifact change); `### Changed` lists each newly refused form with its id, the Linux
      `.AIOPS` and widened project-glob consequences (ADR 0005), the human-only checks in every repo with the two
      text forms now refused there (ADR 0004), the lockfile-on-switch decision; links
      `[Unreleased]: …/compare/v0.4.2...HEAD`, `[0.4.2]: …/compare/v0.4.1...v0.4.2`.
    - `README.md` (modify): `**Status: 0.4.2.**` (`:3`) and the pins (`:96`, `:104`, `:113`, `:185`).
    - `defaults/scaffold-history.json` (regenerate, `python3 scripts/scaffold-history.py`): `0.4.2` equal to 0.4.1.
  - Test first: both version tests fail (`'0.4.1' != '0.4.2'`); the section test errors (no `## [0.4.2]`).
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S10**: Prove the change.
  - Commands, with results in the Deviation log and review.md:
    - `make check` twice: OK, no `skipped=`; `make validate` (the known warnings) and
      `python3 scripts/scaffold-history.py --check`.
    - The corpus: `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`,
      `BashRule.test_corpus_through_the_rule`: 911 entries, every changed one logged as stricter (none expected).
    - Latency, as 0025 S9: medians of 20 Bash payloads × 5 rounds through `hooks/guard-bash.sh` and
      `hooks/engine.sh pre-bash` (with `git switch clean`, `git reset --hard origin/main`, `git checkout -b x`
      among them), branch against a `main` worktree in the scratchpad, interleaved, two passes, initialized and not.
      Target: no command over `main` by more than the new git lookups (≈ 2-4 git calls, each under 50 ms).
    - End to end through `hooks/engine.sh pre-bash` and `hooks/guard-bash.sh`, payloads from scratchpad files, in a
      scratchpad state-4 repo and a plain one beside it: every AC-1, AC-2, AC-3 and AC-5 form, and AC-4's shell
      forms plus `Read .ENV`, `Write .Claude/settings.json` through `guard-read.sh`/`guard-files.sh`.
    - If docker is available: the 0025 S15 image (`bash:3.2` + musl `python3 git`) runs `HeadMoves`,
      `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo` and `test_core_parity`, for the git lookups'
      time on the slower Python; otherwise logged.
    - `git diff --name-only main...HEAD`: only the files named in the Steps and `.aiops/0026-*`.
    - Push, open the PR (`/zouj-ai-sdlc:pr`), and wait for CI green (`aiops-gates`, `make check` on 3.9 and 3.12).
  - Files: none.
  - Test first: none; this step is the verification.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S11**: Take `<ref> --` as the ref form, and inspect `-p` and `reset <ref> <pathspec>` from another revision
  (review round 1: H-1, M-2).
  - Files:
    - `tests/test_guards.py` (modify) `HeadMoves.test_bypass_forms` (`:3011`) gains, each G-FILE-06:
      `git checkout other --`, `git checkout -f other --`, `git switch other --`, `git checkout -b x other --`,
      `git checkout --detach other --`, `git reset other --`, `git reset --soft other --`, `git reset --keep wf --`,
      `git -c alias.sw=checkout sw other --`; new `HeadMoves.test_patch_and_pathspec_from_a_revision`:
      `yes | git checkout -p other`, `yes | git reset -p other`, `git restore -p -s other`, `git reset other .`,
      `git reset other -- .`, `git reset other -- .aiops/config.json` → blocked (G-FILE-06 or G-FILE-02, as the
      matching `checkout <rev> -- <pathspec>` form is today); `git checkout -- src/app.py`, `git checkout HEAD --
      src/app.py`, `git reset -- src/app.py`, `git reset HEAD src/app.py`, `git checkout -p`, `git reset -p`,
      `git checkout -p -- src/app.py` (no revision, or a clean path) → exit 0.
    - `lib/sdlc_engine/guards.py` (modify) `_head_target` (`:1820`): the path form only when a word follows `--`
      (a bare trailing `--` is dropped and the command judged as the ref form); with `-p`/`--patch` and a revision
      operand, that revision is the target (the diff limited to the pathspec when one is given); `reset <rev>
      <pathspec>` gets the same pathspec-limited `git diff -z --name-only --no-renames HEAD <rev> -- <pathspec>`
      (strict) judged by `_incoming_problem`, or G-FILE-02 for a whole-tree pathspec, as `checkout`/`restore` get.
  - Test first: the new `test_bypass_forms` cases and `test_patch_and_pathspec_from_a_revision`'s blocked cases fail
    (exit 0); its allowed cases pass at red (pins).
  - Covers: AC-2
- [x] **S12**: Refuse case variants of an artifact under a lower-case `.aiops/` in `check_edit` (H-2).
  - Files:
    - `tests/test_guards.py` (modify) `CaseFolding.test_edit_write_fold` (`:3225`) gains, in state 4 and state 1:
      `Write .aiops/0001-csv-export/PLAN.md`, `Write .aiops/0001-csv-export/Spec.md`,
      `Write .aiops/0001-CSV-EXPORT/plan.md`, `Edit .aiops/0001-Csv-Export/intent.md` → G-ART-01 naming "case
      variant"; `Write .aiops/0001-csv-export/plan.md` with a changed `approved-by` keeps its G-GATE-04 (pin);
      `Write .aiops/0001-csv-export/notes.md` keeps today's decision (pin).
    - `lib/sdlc_engine/guards.py` (modify) `check_edit` (`:155-168`): when `ARTIFACT_RE` or `INTENT_TREE_RE` matches
      the folded path but `ARTIFACT_RE` doesn't match `rel` literally, or the folded intent folder differs from the
      literal one, block G-ART-01 "case variant" before the `.aiops/` exemption.
    - `docs/architecture.md` (modify) the threat-model row "The agent edits `status:`/`approved-*`/`id`": its
      residual names case variants refused since 0026 (`none for Edit/Write` stays true).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: that row names `case variant`.
  - Test first: the new case-variant cases fail (exit 0, no G-ART-01); the pins pass at red.
  - Covers: AC-4
- [x] **S13**: Judge `checkout-index --prefix` targets outside the repo like shell write targets, in every repo (H-3).
  - Files:
    - `tests/test_guards.py` (modify) `Plumbing.test_opaque_and_bypass_forms` (`:3335`) gains, in state 4:
      `git checkout-index -f --prefix=$HOME/.ssh/ src/app.py` → G-SEC-01, `--prefix=$HOME/bin/` → G-TOOL-04,
      `--prefix=<the plugin's dir>/` → G-TOOL-02, `--prefix=../elsewhere/` (outside the repo, no secret or
      toolchain) → exit 0 as `cp src/app.py ../elsewhere/` is; new `Plumbing.test_prefix_without_aiops`: the same
      three blocked forms from a git repo without `.aiops/` → the same ids.
    - `lib/sdlc_engine/guards.py` (modify): the `checkout-index` prefix-joined targets (`:3025-3038`) are also run,
      before the `if not gates` branch, through the same outside-repo checks the shell write targets use
      (`_in_plugin` → G-TOOL-02, secret-paths → G-SEC-01, `_toolchain_path`/`_holds_toolchain` → G-TOOL-04,
      `:2864-2910`), factored into one helper both call; targets inside the repo keep the gated checks.
  - Test first: the new blocked cases fail (exit 0) in both repos; the `../elsewhere/` pin passes at red.
  - Covers: AC-1
- [x] **S14**: Scan for environment dumps outside quotes, and add the missed command positions (H-5, M-4).
  - Files:
    - `tests/test_core.py` (modify) `BashRule.test_env_dumps` (`:2139`) gains allowed, in both fixtures:
      `echo 'step one; set'`, `git commit -m "fix: handle the (set) case"`, `python3 -c "print(set([1, 2]))"`,
      `python3 -c 'import sys; print(len(set(sys.argv)))'`, `wc -c set`, `echo "a (export) b"`, `set() { :; }`;
      blocked (G-ENV-03): `set>/tmp/f`, `export>f`, `ps e>f`, `time set`, `time export -p`, `coproc set`,
      `case x in x) set;; esac`, `command -p set`, `sh -c -- set`, `bash -c 'set'`, `eval "export -p"`,
      `nohup export -p`, `nice ps e`, `timeout 5 ps e`, `stdbuf -oL ps e`, `xargs ps e`, `watch ps e`.
      `tests/test_shell_hooks.py` `EnvDumps` gains `git commit -m "fix: handle the (set) case"` → exit 0 through
      `hooks/guard-bash.sh`.
    - `lib/sdlc_engine/core/rules/bash.py` (modify) `_env_dump` (`:186`), `_TOKEN` (`:119`), `_PREFIXES` (`:124`):
      tokenize the quoted form, so quoted text is one word and never a command position, except the argument of a
      shell's `-c` (after an optional `--`) or of `eval`, which is scanned as a command; `<`/`>` redirections split
      from a stuck word; `time`, `coproc`, `nohup`, `nice`, `stdbuf`, `xargs`, `watch` and `timeout <n>` (with their
      options) and `command -p` start a command position; a `case` arm's `)` is a command position; a word directly
      followed by `(` (a function definition) is not a dump. Still linear: `test_env_dump_scan_is_linear` gains a
      quoted shape.
  - Test first: the quoted allowed cases fail (G-ENV-03), and the new blocked forms fail (None); the existing cases
    pass at red.
  - Covers: AC-3
- [x] **S15**: Mark refs moved only by a segment that moves one, trust main by its resolved commit, and record the
  rest for 0027 (M-1, M-3, H-4, M-5, the LOW items).
  - Files:
    - `tests/test_guards.py` (modify) `HeadMoves`: new `test_compound_commands_ending_on_main` → exit 0:
      `git reset --hard && git switch main`, `git checkout -- src/app.py && git checkout main`,
      `git reset && git checkout clean`, `git switch -c y && git reset --hard origin/main`,
      `git branch -D old && git switch main` (with `old` created first); still blocked:
      `git switch -C b HEAD~1 && git merge b`, `git branch -f clean other && git switch clean`,
      `git switch other && git merge other`. New `test_main_trusted_by_its_commit`: after `git tag main other`
      (made in the fixture), `git reset --keep main`, `git reset --soft main`, `git update-ref HEAD main` →
      G-FILE-06; `git reset --hard origin/main` with no such tag → exit 0.
    - `lib/sdlc_engine/guards.py` (modify): `head_moved` (`:2723`) is set only when `_head_target`/`_ref_move` found
      a target (or `revert` a commit), not for path forms, a bare `reset`/`checkout` or a new branch at HEAD;
      `_main_refs` (`:1804`) and the trust in `_incoming_head` (`:1909`) compare the target's resolved commit
      (`rev-parse -q --verify <target>^{commit}`, already read) with the commits of `refs/heads/<main>` and
      `refs/remotes/origin/<main>` (one `rev-parse` each, strict), not the ref's name.
    - `docs/architecture.md` (modify) Known gaps, for 0027: M-5 (Edit/Write into another initialized repo's
      `.aiops/` from a session repo without one; the `git commit -F` trailer check runs only with the gates),
      `git bisect`, case-variant branch refs (`update-ref refs/heads/FEAT/…`), `GIT_*_PATHSPECS` in the hook's
      environment, chained `-c alias` (one level), `_ref_move`'s `symbolic-ref -q HEAD` failure read as "not HEAD's
      branch"; `declare -fx`/`declare --` refused (stricter); `read-tree <tree>` without `-u` (already listed: H-4,
      the human's stress-test decision 3) also names `--prefix=.aiops/…`.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: Known gaps names `bisect`, `GIT_LITERAL_PATHSPECS`
      and `another repo's .aiops/`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the review round 1 fixes (S11-S15) and the new Known gaps;
      `Docs.test_changelog_has_the_release` names `<ref> --` and `case variant`.
  - Test first: `test_compound_commands_ending_on_main`'s allowed cases fail (G-FILE-06), `test_main_trusted_by_its_
    commit`'s blocked cases fail (exit 0), the docs and changelog tests fail on the missing words; the still-blocked
    compound cases pass at red (pins).
  - Then: S10's checks again (`make check` twice, `make validate`, corpus, latency, end to end with the review's
    forms, the Bash 3.2 image), results in the Deviation log; review round 2.
  - Covers: AC-2, AC-1, AC-3, AC-4, AC-5
- [x] **S16**: Count a force-create of an existing branch as a ref move (review round 2: N-1).
  - Files:
    - `tests/test_guards.py` (modify) `HeadMoves.test_compound_commands_ending_on_main` gains still-blocked cases
      (a branch `side` = HEAD plus a code-only commit, HEAD's own last commit changing `.aiops/config.json`):
      `git switch -C side && git revert --no-edit side`, `git checkout -B side && git revert --no-edit side`,
      `git switch -C side && git reset --hard side~1`, `git checkout -B side && git reset --soft side~1`,
      `git checkout -B side; git reset --hard side~1`, `git switch --force-create side && git reset --soft side~1`
      → G-FILE-06; `git switch -c fresh && git reset --hard origin/main` and `git checkout -b fresh2` stay allowed.
    - `lib/sdlc_engine/guards.py` (modify) `_head_target`/`_incoming_head` and `_check_command`'s `head_moved`:
      `-C`/`-B`/`--force-create` with no start point marks refs moved when the branch already exists
      (`rev-parse -q --verify refs/heads/<name>`, non-strict; a timeout raises); `-c`/`-b` don't (git refuses an
      existing branch).
  - Test first: the new blocked cases fail (exit 0); the allowed ones pass at red.
  - Covers: AC-2
- [x] **S17**: Scan the raw command for environment dumps, skip quoted heredoc bodies, and read `\t` as bash does
  (N-2, N-3, M-6).
  - Files:
    - `tests/test_core.py` (modify) `BashRule.test_env_dumps` gains, in both fixtures, blocked (G-ENV-03):
      `true⏎set`, `echo hi⏎export -p`, `cd /tmp⏎ps eww 1`, `true⏎  declare -x`, `se\t | grep KEY`, `expor\t -p`,
      `\typeset -x`, an unquoted heredoc whose body has `$(set)`; allowed:
      ``git commit -m "$(cat <<'EOF'⏎fix(core): refuse a bare `set` and `export -p`⏎EOF⏎)"``,
      `git commit -m "$(cat <<'EOF'⏎fix: handle the (set) case⏎EOF⏎)"`,
      ``gh pr create --body "$(cat <<'EOF'⏎- refuse `ps e` dumps⏎EOF⏎)"``, ``cat > notes.md <<'EOF'⏎Run `set`⏎EOF``,
      `cat <<"EOF"⏎(set)⏎EOF`. These newline cases are built in the test file (Write/Edit), never on a command line.
      `test_env_dump_scan_is_linear` gains a many-lines shape and a many-heredocs shape. `tests/test_shell_hooks.py`
      `EnvDumps` gains the heredoc commit form → exit 0 and `true⏎set` → exit 2, through `hooks/guard-bash.sh`.
    - `lib/sdlc_engine/core/rules/bash.py` (modify) `_env_dump`/`_dump_block`: lex the raw command (after the
      65,536-byte cap), so newlines separate commands; drop the bodies of quoted-delimiter heredocs before lexing (an
      unquoted body keeps its `$(…)` and backticks, which bash runs), with a linear marker scan as `shell.py`'s
      0025 pre-pass (reused if `core/` may import it, else mirrored); the `\t`/`\n` hint is computed over both the
      replaced and the unreplaced text (or the replacement applied inside `$'…'` only).
  - Test first: the newline and `\t` dumps fail (None), the heredoc forms fail (G-ENV-03); the existing cases pass.
  - Covers: AC-3
- [x] **S18**: Resolve plumbing paths from the work-tree top, and judge an `-a`/`--stdin` prefix itself (N-4, N-6).
  - Files:
    - `tests/test_guards.py` (modify) `Plumbing` gains `test_paths_from_a_subdirectory` (state 4; a tracked top-level
      `config.json` committed in the fixture): `cd src && git checkout-index -f --prefix=.aiops/ ../config.json`
      → G-ART-08, `cd src && git update-index --add --cacheinfo 100644,<sha>,.aiops/config.json` → G-ART-08,
      `git -C src update-index --add --cacheinfo 100644,<sha>,.github/workflows/aiops-gates.yml` → G-FILE-03,
      `git -C src checkout-index -f --prefix=$HOME/bin/ ../README.md` (fake home) → G-TOOL-04,
      `git -C src checkout-index -f --prefix=yy/ app.py` → exit 0 (writes `yy/src/app.py`);
      `test_prefix_without_aiops` gains `git checkout-index -a -f --prefix=$HOME/.ssh/` → G-SEC-01,
      `-fa --prefix=$HOME/bin/` → G-TOOL-04, `--all --prefix=<plugin root>/` → G-TOOL-02, and
      `git ls-files | git checkout-index --stdin --prefix=$HOME/bin/` → G-TOOL-04, in both repos.
    - `lib/sdlc_engine/guards.py` (modify) `_plumbing_targets` and the plumbing branch: a `--cacheinfo` path (both
      forms) is an index path, resolved from the work-tree top; a `checkout-index` name is resolved from git's cwd to
      its index path, and the written path is `<top>/<prefix><index path>`; with `whole` or `opaque`, the prefix
      directory itself goes through `_write_safety_problem` in every repo.
  - Test first: the new blocked cases fail (exit 0); the `yy/` case passes at red.
  - Covers: AC-1
- [x] **S19**: Expand abbreviated long options before parsing, and refuse ambiguous ones (N-5).
  - Files:
    - `tests/test_guards.py` (modify) new `Plumbing.test_abbreviated_options` and `HeadMoves.test_abbreviated_options`:
      blocked, each with the id its full spelling gets:
      `git update-index --add --cachei=100644,<sha>,.aiops/config.json`,
      `--cachei 100644,<sha>,.aiops/config.json`, `git update-index --index-i < f`, `--stdi < f`,
      `git checkout-index --al -f`, `git checkout-index -f --pre=$HOME/.ssh/ src/app.py` (both repos),
      `git checkout-index -f --stdi < f`, `git update-ref --std < f`, `git switch --force-c clean other`,
      `git checkout --orph zz other`, `git revert --mainl=2 <merge>` (judged against parent 2); allowed:
      `git update-index --refr`, `git switch --det main`, `git checkout --qu -- src/app.py`.
    - `lib/sdlc_engine/guards.py` (modify): a per-subcommand table of long options for `update-index`,
      `checkout-index`, `read-tree`, `hash-object`, `update-ref`, `symbolic-ref`, `switch`, `checkout`, `reset`,
      `revert` and `restore` (git's own spellings); before `_plumbing_targets`, `_git_operands`, `_head_target` and
      revert's parsing, a `--xyz[=v]` word that uniquely prefixes one long option is rewritten to it; an ambiguous
      prefix of a value-taking or input-reading option is refused fail-closed ("can't tell which option `--xyz` is").
  - Test first: the blocked cases fail (exit 0, or revert diffed against parent 1); the allowed ones pass at red.
  - Covers: AC-1, AC-2
- [x] **S20**: Refuse writes to main's refs and to replace refs (M-8), record M-7 and the LOW items for 0027, and
  update the CHANGELOG.
  - Files:
    - `tests/test_guards.py` (modify) new `HeadMoves.test_main_refs_are_read_only` (state 4): blocked (G-FILE-06):
      `git update-ref refs/heads/main other`, `git update-ref refs/remotes/origin/main other`,
      `git branch -f main other`, `git branch -M other main`, `git fetch . other:refs/remotes/origin/main`,
      `git fetch . other:main`, `git replace main other`, `git replace HEAD other`,
      `git update-ref refs/replace/<sha> other`; allowed: `git fetch`, `git fetch origin`, `git fetch origin main`,
      `git branch -f scratch other`, `git update-ref refs/heads/scratch other`, `git branch -D old`,
      `git replace -l`. New `test_replace_objects_ignored`: with a replace ref planted by the fixture (git itself,
      not the guard), `git reset --keep main` is still judged by main's real commit.
    - `lib/sdlc_engine/guards.py` (modify): a write whose destination is `refs/heads/<main>`,
      `refs/remotes/origin/<main>` or `refs/replace/*` (`update-ref`, `branch -f|-M|-C|-m|-c` onto main, a `fetch`
      or `push .` refspec with such a destination, any `git replace` but its read forms) → G-FILE-06, with the
      procedure "ask the human to move main; merge or fetch from the remote instead"; `_git_bounded` runs git with
      `GIT_NO_REPLACE_OBJECTS=1`, and drops `GIT_LITERAL_PATHSPECS`/`GIT_GLOB_PATHSPECS`/`GIT_NOGLOB_PATHSPECS`/
      `GIT_ICASE_PATHSPECS` from its environment.
    - `docs/architecture.md` (modify) Known gaps, for 0027: M-7 (`.//`, `./.`, `"$PWD"`, the repo root as whole-tree
      pathspecs, beside `..`); Windows trailing dots and spaces, 8.3 names and `::$DATA` in artifact names; the dump
      wrappers `setsid`, `ionice`, `taskset`, `chrt`, `exec -a`, `find -exec`, `script -c`, `declare -g`,
      `typeset -g`, `{set,}`, `f() { set; }; f`, `readonly -p`; git writers with an output path (`diff --output`,
      `log --output`, `archive -o`, `format-patch -o`, `bundle create`, `merge-file`). The threat-model row "The agent
      deletes a protected tree" says main's refs and replace refs are read-only to the agent.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `merge-file`, `setsid` and `.//`;
      `Docs.test_changelog_has_the_release` names `refs/replace` and `GIT_NO_REPLACE_OBJECTS`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the review round 2 fixes (S16-S20) and the new Known gaps.
  - Test first: `test_main_refs_are_read_only`'s blocked cases fail (exit 0), `test_replace_objects_ignored` fails,
    the docs and changelog tests fail on the missing words; the allowed cases pass at red.
  - Then: S10's checks again (`make check` twice, `make validate`, corpus, latency, end to end with round 1's and
    round 2's forms, the Bash 3.2 image), results in the Deviation log; review round 3.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S21**: Refuse the routes that move main's refs without a refspec on the command line (review round 3: R3-1).
  - Files:
    - `tests/test_guards.py` (modify) new `HeadMoves.test_main_moved_without_a_refspec` (state 4): blocked
      (G-FILE-06): `git worktree add -B main ../wt other`, `git worktree add -b main ../wt other`,
      `git branch -D main`, `git branch -d main`, `git config remote.self.fetch +refs/heads/other:refs/heads/main`,
      `git config --add remote.origin.fetch +refs/heads/x:refs/replace/<sha>`, `git config remote.self.push …`,
      `git config remote.self.mirror true`, `git remote add --mirror=fetch ev ../bare`,
      `git send-pack --force . other:refs/heads/main`, `git fast-import --force < f`, and the chains the reviewers ran
      (`git remote add self . && git config remote.self.fetch … && git fetch self`); allowed: `git worktree add ../wt
      other`, `git worktree add -b scratch ../wt other`, `git worktree remove ../wt`, `git remote add up ../bare`,
      `git remote -v`, `git config --get remote.origin.fetch`, `git branch -D old`.
    - `lib/sdlc_engine/guards.py` (modify) `_ref_destinations`/`_main_ref_write`: `worktree add -b|-B <main>` is a
      main destination; `git config` writes (any spelling: set, `--add`, `--replace-all`, `set`, `-f`) of
      `remote.*.fetch`, `remote.*.push` and `remote.*.mirror`, `remote add --mirror[=…]`, `send-pack` and
      `fast-import` are refused when gated (fail-closed: their refs can't be read from the command line); deleting
      main (`branch -d|-D|--delete`) is refused like `update-ref -d` of it.
    - `docs/architecture.md`, `CHANGELOG.md` (modify): "read-only to the agent" names the routes now refused and what
      remains (a remote's refspecs set before the session, by the human).
  - Test first: the blocked cases fail (exit 0); the allowed ones pass at red.
  - Covers: AC-2
- [x] **S22**: Refuse `--pathspec-from-file` while the gates are on (R3-2).
  - Files:
    - `tests/test_guards.py` (modify) new `HeadMoves.test_pathspec_from_file` (state 4, a file `ps.txt` naming
      `.aiops/config.json` written by the fixture): blocked (G-ART-08):
      `git checkout other --pathspec-from-file=ps.txt`,
      `git checkout --pathspec-from-file ps.txt other`, `git restore --source=other --pathspec-from-file=ps.txt`,
      `git reset other --pathspec-from-file=ps.txt`, `git stash push --pathspec-from-file=ps.txt`,
      `git rm --pathspec-from-file=ps.txt`, `git add --pathspec-from-file=ps.txt`,
      `git commit --pathspec-from-file=ps.txt`, `--pathspec-from-file=-`, `--pathspec-from-f=ps.txt`; allowed in a repo
      without `.aiops/`: `git checkout other --pathspec-from-file=ps.txt`.
    - `lib/sdlc_engine/guards.py` (modify): in the gated git branch, `--pathspec-from-file` (any spelling, after
      S19's expansion) on checkout, restore, reset, rm, add, stash and commit → G-ART-08, "can't tell which paths
      `<file>` names" / "name the paths on the command line".
  - Test first: the blocked cases fail (exit 0); the plain-repo case passes at red.
  - Covers: AC-2
- [x] **S23**: Treat the root directory as holding the home directory and the toolchain (R3-3).
  - Files:
    - `tests/test_guards.py` (modify) new `HumanOnlyEveryRepo.test_root_holds_everything` (or a new class
      beside it; fake home, both repos): blocked (G-TOOL-04): `cp -r stage/. /`, `cp -r stage/ /`,
      `tar -xf x.tar -C /`, `unzip -o x.zip -d /`,
      `rsync -a stage/ /`, `git checkout-index -a -f --prefix=/t`, `git checkout-index -a -f --prefix=/`; allowed:
      `cp -r stage/. ./out/`, `tar -xf x.tar -C ./out`.
    - `lib/sdlc_engine/guards.py` (modify) `_holds_toolchain`: compare with `real.rstrip("/") + "/"`, so `/` holds
      everything (the same check for every `startswith(real + "/")` in the file).
  - Test first: the blocked cases fail (exit 0).
  - Covers: AC-1
- [x] **S24**: Refuse a gated plumbing word split at `$(` (R3-4).
  - Files:
    - `tests/test_guards.py` (modify) `Plumbing.test_substitution_in_a_path_word` (state 4): blocked (G-ART-08):
      `git update-index --add --cacheinfo 100644,$(git hash-object -w src/app.py),.aiops/config.json`, the three-word
      form `--cacheinfo 100644 $(…) .aiops/config.json`, `git checkout-index -f --prefix=$(echo .aiops)/ src/app.py`,
      `git hash-object -w $(echo .aiops/config.json)`; still blocked as today: `$s` and backtick forms; allowed:
      `git update-index --refresh`, `git hash-object src/app.py`.
    - `lib/sdlc_engine/guards.py` (modify) `_plumbing_targets` and the plumbing branch: a plumbing segment whose
      words were split at `$(` or hold a substitution is opaque → G-ART-08, "a path built by a substitution can't be
      inspected" / "name the path literally".
  - Test first: the `$(…)` cases fail (exit 0).
  - Covers: AC-1
- [x] **S25**: Read `#` as bash does in the dump scan, scan an unquoted heredoc body for substitutions only (R3-5,
  R3-6), and record the LOW items for 0027.
  - Files:
    - `tests/test_core.py` (modify) `BashRule.test_env_dumps` gains, in both fixtures, blocked (G-ENV-03):
      `cat <<EOF⏎# $(set)⏎EOF`, ``cat <<EOF⏎x #`export -p`⏎EOF``, `cat <<EOF⏎it's $(set)⏎EOF`,
      `(true)#<<'E'⏎set⏎E`, `true&&(:)#<<'E'⏎ps eww 1⏎E`, `: ${x/ #/}; set`, `echo ${x:-a #}; export -p`,
      `[[ a =~ ( #) ]]; set`; allowed: `cat <<EOF⏎set⏎EOF`, `cat <<EOF⏎export⏎EOF`, `cat <<EOF⏎it's fine⏎EOF`,
      `echo $(( 1 )) # set`, `x=(a) # set`, every S17 allowed form. Built in the test file, never on a command line.
      `test_env_dump_scan_is_linear` keeps its shapes. `tests/test_shell_hooks.py` `EnvDumps` gains `(true)#<<'E'⏎set⏎E`
      → exit 2 through `hooks/guard-bash.sh`.
    - `lib/sdlc_engine/core/rules/bash.py` (modify) `_lex`/`_Docs`: no comment inside an unquoted heredoc body, a
      `${…}` or a `[[ … ]]`; `#` after a subshell's `)` starts a comment (not after `$(…)`, `$((…))`, `<(…)`,
      `>(…)` or `a=(…)`); an unquoted body is scanned for `$(…)` and backticks only (their contents lexed as
      commands), with quotes and apostrophes in the body read as text.
    - `docs/architecture.md` (modify) Known gaps, for 0027: G-GATE-06's commit-message file forms (`-Fmsg.txt`,
      `-aF`, `--fil=`, `-F -`); quoted heredoc bodies a shell runs (`bash <<'E'`, `sh -s`, `source /dev/stdin`,
      `cat <<'E' | sh`) for dumps; a case variant of an existing branch before `-C`/`-B` (`switch -C Side`); a test
      that sets `os.environ` without restoring it.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `-Fmsg.txt` and `sh -s`;
      `Docs.test_changelog_has_the_release` names `pathspec-from-file` and `worktree add`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the review round 3 fixes (S21-S25) and the new Known gaps.
  - Test first: the blocked forms fail (None), the allowed `set`/`export` body lines fail (G-ENV-03), the docs and
    changelog tests fail on the missing words; the other allowed forms pass at red.
  - Then: S10's checks again (`make check` twice on a quiet host, `make validate`, corpus, latency, end to end with
    rounds 1-3's forms, the Bash 3.2 image), results in the Deviation log; review round 4.
  - Covers: AC-1, AC-2, AC-3
- [x] **S26**: Fix S25's lexer regressions: arithmetic `<<`, `$${`, and a continuation in an unquoted heredoc body
  (review round 4: R4-2).
  - Files:
    - `tests/test_core.py` (modify) `BashRule.test_env_dumps` gains, in both fixtures, blocked (G-ENV-03):
      `echo $((1<<2))⏎set`, `((x<<1))⏎set`, `echo $[1<<2]⏎set`, `((x<<1))⏎export -p`, `echo $((1<<2))⏎ps e`,
      `echo $${ # <<'E'⏎set⏎E`, `echo $${ # it's⏎set`, `cat <<EOF⏎$\⏎(set)⏎EOF`, `cat <<EOF⏎`\⏎set`⏎EOF`; allowed:
      `echo $((1<<2))`, `((x<<=1))`, `echo $$`, `echo $${x}`, every S17 and S25 allowed form. Built in the test file,
      never on a command line. `test_env_dump_scan_is_linear` gains an arithmetic-shift shape.
      `tests/test_shell_hooks.py` `EnvDumps` gains `echo $((1<<2))⏎set` → exit 2 through `hooks/guard-bash.sh`.
    - `lib/sdlc_engine/core/rules/bash.py` (modify) `_lex`: no heredoc marker inside `((…))`, `$((…))` or `$[…]`;
      `$$` consumed as one token before `${` is tested; a backslash-newline in an unquoted heredoc body is joined before
      `$(`/backtick detection, as bash does.
  - Test first: the blocked forms fail (None); the allowed ones pass at red.
  - Covers: AC-3
- [x] **S27**: Refuse the command-line routes that still move main's refs or bring a crafted tree in (R4-1, R4-3's
  `stash store`).
  - Files:
    - `tests/test_guards.py` (modify) `HeadMoves.test_main_moved_without_a_refspec` gains, blocked (G-FILE-06):
      `V=+refs/heads/other:refs/heads/main git --config-env=remote.self.fetch=V fetch self`,
      `git --config-env remote.self.fetch=V fetch self`, `GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.self.fetch
      GIT_CONFIG_VALUE_0=… git fetch self`, `GIT_CONFIG_PARAMETERS=… git fetch`, `GIT_CONFIG=f git fetch`,
      `export GIT_CONFIG_COUNT=1; git fetch`, `git branch -m main x`, `git branch -M main x`,
      `git branch --move main x`,
      `git stash branch main`, `git stash store <sha>`, `git worktree add ../wt main`, `git worktree add -f ../wt main`,
      `git rebase --update-refs clean`, `git -c rebase.updateRefs=true rebase clean`; allowed: `git branch -m old new`,
      `git stash branch scratch`, `git stash`, `git stash pop`, `git worktree add ../wt other`, `git rebase clean`,
      `git fetch origin`, `git config --get remote.origin.fetch`.
    - `lib/sdlc_engine/guards.py` (modify) `_ref_destinations`/`_main_ref_write`: `--config-env` read as `-c` (its value
      names a variable, so a gated key is refused whatever it holds); `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_*`,
      `GIT_CONFIG_VALUE_*`, `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG` set on a gated git command line (prefix, `env`,
      `export`) refused; `branch -m|-M|--move` with main as the old name is a deletion of main; `stash branch <name>`
      creates `<name>`; `stash store` refused while gated (a stash the guard can't judge); `worktree add <dir> <main>`
      refused (a checkout of main outside the session root); `rebase --update-refs` and `-c rebase.updateRefs`
      refused. Each with a reason and a procedure.
  - Test first: the blocked cases fail (exit 0); the allowed ones pass at red.
  - Covers: AC-2
- [x] **S28**: Read `cp -…t` and `tar -P` in every repo, and refuse gated git path words the guard can't expand (R4-4).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_root_holds_everything` gains (fake home, both repos),
      blocked (G-TOOL-04): `cp -rt ~/bin x`, `cp -vt ~/bin x`, `cp -rt / stage/.`, `tar -xPf abs.tar` (members under
      the fake home's `bin/`); allowed: `cp -rt ./out x`, `tar -xf x.tar`. New `HeadMoves.test_unexpanded_path_words`
      (state 4): blocked (G-ART-08): `git rm -q .aiop?/0001-csv-export/plan.md`, `git rm .aiops/*/plan.md`,
      `git checkout-index -f -- .aiop[s]/config.json`, `git checkout-index -f -- {.aiops,x}/config.json`,
      `git update-index --force-remove -- .aiop?/config.json`,
      `git update-index --add --cacheinfo 100644,<sha>,${x:-.aiops}/config.json`,
      `git checkout other -- ${u:-.aiops}/config.json`, `git -C $(echo .aiops) checkout-index -f -- config.json`;
      allowed: `git add src/*.py`, `git rm src/old.py`, `git checkout -- src/app.py`, `git diff -- '*.py'`.
    - `lib/sdlc_engine/guards.py` (modify): `_target_directory` reads a short-option cluster ending in `t` (its value
      the next word, or the rest of the cluster); `tar -P` (and `--absolute-names`) members judged in every repo by
      the safety checks; in the gated git branch, a path word of a writing git command (rm, mv, add, checkout,
      restore, reset, stash, update-index, checkout-index, hash-object -w, apply) holding an unquoted glob, a brace
      list or `${` is refused (G-ART-08, "a path the guard can't expand" / "name the path literally"), and a `-C`
      value holding a substitution is opaque. Read-only git commands (`diff`, `log`, `ls-files`, `grep`) keep
      today's decision.
  - Test first: the blocked cases fail (exit 0); the allowed ones pass at red.
  - Covers: AC-1, AC-2
- [x] **S29**: Narrow the docs to what the guard enforces, record what stays open for 0027, and update the CHANGELOG.
  - Files:
    - `docs/architecture.md` (modify): the threat-model row "The agent deletes a protected tree" and the 0.4.2 text no
      longer say main's refs are "read-only to the agent"; they name the forms refused (S20, S21, S27) and say the
      local guard is a deterrent there, the signed-approval audit (CI reads config from the base branch) the
      guarantee. Known gaps, a new entry "Left open by 0026's review round 4" (for 0027): a commit on main made in a
      clone or another worktree and pushed or fetched back; `rebase -i` with a scripted editor
      (`GIT_SEQUENCE_EDITOR`, `-c sequence.editor`, `core.editor`); the stash's own trees not judged against HEAD
      (`stash apply|pop --index`, `stash branch`); R4-5's shell forms (a case arm inside an unquoted `$(…)`,
      `time -p [[ a =~ ( # ) ]]`, a ` EOF` line ending a body early); `git stage --pathspec-from-file`; `_long_is`
      prefix uniqueness; `xargs git rm|checkout-index|update-index`.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `GIT_SEQUENCE_EDITOR`, `stash apply`,
      `git stage` and `pushed or fetched back`, and checks that "read-only to the agent" no longer appears;
      `Docs.test_changelog_has_the_release` names `--config-env`, `update-refs` and `Review round 4 fixes`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the review round 4 fixes (S26-S28), the narrowed main-ref wording, and
      the new Known gaps.
  - Test first: the docs and changelog tests fail on the missing words and on the old phrase.
  - Then: S10's checks again (`make check` twice on a quiet host, `make validate`, corpus, latency, end to end with
    rounds 1-4's forms, the Bash 3.2 image), results in the Deviation log; review round 5. **Rule for round 5:** a
    finding that is also present on `main` goes to Known gaps for 0027, not to a round 6; only a regression against
    `main` or against an earlier round of 0026, or an AC not met as written, can return the intent to execution.
  - Covers: AC-1, AC-2, AC-3
- [x] **S30**: Record review round 5's findings as Known gaps for 0027 and narrow the docs to what 0026 blocks (round-5
  rule: every round 5 finding is also on `main` or in an earlier round, and every AC is met as written, so docs only,
  no code change).
  - Files:
    - `docs/architecture.md` (modify): Known gaps, a new entry "Left open by 0026's review round 5" (for 0027):
      R5-1 `-c include.path=<file>`, `--config-env=include.path=V`, `includeIf.*`, and `HOME=` / `XDG_CONFIG_HOME=`
      on a git command, which hand git a refspec that moves main (also named under "Git config keys and variables");
      R5-2 an exclusion-only pathspec (`':!src'`, `':^x'`, `':(exclude)x'`), which git reads as the whole tree (also
      under round 2's whole-tree pathspecs, M-7); R5-3 `cd $(…)`, `` cd `…` ``, `pushd $(…)` and
      `GIT_WORK_TREE=$(…)` / `GIT_DIR=$(…)`, after which relative write targets are judged in the wrong directory
      (`.aiops/` in a gated repo, `~/bin` in every repo); R5-4 an abbreviated `--target-directory`
      (`cp --target-dir ~/bin x`, `install`, `ln`) in every repo; R5-5 a backslash in a git path word
      (`'\.aiops/config.json'`), a glob character to git but not to the guard; R5-6 an `((` or `$[` earlier in a
      command, after which a quoted heredoc body is read as commands and an apostrophe there hides a dump
      (`_Docs.keep_from`); R5-7 `tar -C $HOME` (`-C$HOME`, `--directory=$HOME`), unexpanded where `-C ~` is
      refused; R5-8 `GIT_CONFIG_*` set without a `NAME=` word (`${GIT_CONFIG_COUNT:=1}`, `printf -v`); and the
      LOWs: S27's `worktree add` refusal sidestepped in two steps (`--detach`, then `git -C <dir> switch main`;
      `worktree add <dir> -` and `@{-1}` unresolved), the false blocks on a word holding `GIT_CONFIG…=` anywhere in
      the segment (`git commit -m 'GIT_CONFIG_COUNT=2 was the bug'`, `grep -rn GIT_CONFIG= src`; G-FILE-06), on
      `git restore --staged :/` (G-ART-08), the substituted word named `'$'` in G-ART-08's message, the corpus test's
      dependence on the `TMPDIR` length, and `tests/protected_oracle.py`'s DeprecationWarning. The threat-model rows
      narrowed to match: the `.aiops/` row's residual no longer reads "none for the parsed forms" without naming R5-2,
      R5-3 and R5-5; the deletes row names R5-1 beside the S27 forms; the static-parsing row names `cd $(…)`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`, "Review round 4 fixes": the `GIT_CONFIG_*` bullet says "set by a
      `NAME=` word on a git command" and names `include.path` and `HOME`/`XDG_CONFIG_HOME` as open; the gated path
      words bullet says which globs are read (`*`, `?`, `[`) and names exclusion-only pathspecs and `\` as open, and
      `git -C $(…)` as refused while a `cd $(…)` before the command isn't; the `cp -…t` bullet names the
      abbreviated `--target-directory` and `tar -C $HOME` as open; the leftovers list adds round 5's findings and the
      `GIT_CONFIG…=` false block.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `Left open by 0026's review round 5`,
      `include.path`, `XDG_CONFIG_HOME`, `':!src'`, `cd $(`, `--target-dir`, `'\.aiops/config.json'`, `keep_from`,
      `-C $HOME` and `GIT_CONFIG_COUNT=2`; `Docs.test_changelog_has_the_release` names `include.path`,
      `exclusion-only`, `--target-dir` and `cd $(`.
  - Test first: the docs and changelog tests fail on the missing words.
  - Then: `make check`, `make validate`, `sdlc validate 0026`; the Deviation log records the results; review round
    6. **Rule for round 6**, as for round 5: a finding also present on `main` or in an earlier round of 0026 and
    named in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim
    in the docs the code doesn't hold does. If nothing of the latter kind is found, round 6 records PASS and writes
    `pr.md`.
  - Covers: AC-1, AC-2, AC-3
- [x] **S31**: Fix S28's regression in `_target_directory` (review round 6: R6-1), record R6-3 and R6-4 as Known gaps
  for 0027, and correct S30's wording (R6-2 and the round 6 LOWs).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo`: a new `test_cluster_after_an_option_value` asks, in both
      repos with the fake `HOME`, for G-TOOL-04 on `cp -S -rt git ~/bin`, `cp --suffix -at git ~/bin`,
      `ln -sS -rt git ~/bin`, `install -m 755 -o -at git ~/bin`, `install -g -vt git ~/bin`,
      `cp -- -rt git ~/bin`, `ln -- -st git ~/bin`, `install -- -Dt git ~/bin` and `cp -- -t git ~/bin`, and in the
      initialized repo for G-ART-05 on `cp -S -rt README .aiops/0001-csv-export` and `cp -- -rt README .aiops`; each
      with `Procedure:`. Still allowed: `cp -S .bak -rt ./out x`, `cp -rt ./out x`, `install -m 755 -Dt ./out x`.
      Nothing here is run: the guard is only asked for its decision.
    - `lib/sdlc_engine/guards.py` (modify) `_target_directory` (:975): stop at `--` (a later word is an operand,
      never an option); skip the value of `-S` and `--suffix` (cp, ln, mv, install) and of install's `-m`, `-o`,
      `-g` (and `--mode`, `--owner`, `--group`), both as the next word and as the rest of a cluster (`-S.bak`,
      `-m755`); read a `-…t` cluster only in an option position. No change to `core/rules/bash.py`.
    - `docs/architecture.md` (modify):
      - Known gaps, a new entry "Left open by 0026's review round 6" (for 0027): R6-3, a dump after an assignment
        whose value holds a substitution (`x=$(true) export -p`, `` x=`true` set ``, `x=$((2)) set`); R6-4, a dump
        on the line after an escaped backslash (`echo a\\⏎set`: the hint pre-filter joins `\⏎` before reading `\\`).
      - The "Secrets read into the session" row (the env-dump text, "in any command position (… an assignment)")
        narrowed so it doesn't claim R6-3 or R6-4 are blocked.
      - The `.aiops/` row's residual: "except the forms in Known gaps" (round 2's whole-tree pathspecs `.//`, `./.`,
        `..` from a subdirectory and git writers with an output path; round 5's exclusion-only pathspecs,
        `cd $(…)`, `` cd `…` ``, `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)` and a backslash), not "except three
        spellings".
      - The round-2 entry's R5-2 cross-listing: `:!` and `:^` on any writing git command, `:(exclude)` on `rm`,
        `stash push`, `clean`.
      - R5-4: `mv --target-dir=…` (the `=` form) passes too.
      - The deletes row: `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` "set by a `NAME=` word" on a git command.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: R6-1's fix, under the round 4 bullet on `cp -…t` clusters (an option
      value or `--` before a cluster no longer hides the destination); the dump bullets (an assignment, a dump on its
      own line) narrowed for R6-3 and R6-4; `` cd `…` `` and `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)` beside `cd $(…)`;
      the leftovers list adds round 6's two gaps.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `Left open by 0026's review round 6`,
      `x=$(true) export -p` and `echo a\\` in the new entry, `.//` and `GIT_WORK_TREE=$(` in the `.aiops/` row, and
      `mv --target-dir=` in round 5's entry, and checks that "except three spellings" no longer appears;
      `Docs.test_changelog_has_the_release` names `cp -S`, `x=$(true)` and `GIT_WORK_TREE=$(`.
  - Test first: `test_cluster_after_an_option_value` fails (the forms exit 0 at 180e81a); the docs and changelog
    tests fail on the missing words and on "except three spellings".
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 7.
    **Rule for round 7**, as for rounds 5 and 6: a finding also present on `main` or in an earlier round of 0026 and
    named in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim
    in the docs the code doesn't hold does. If nothing of the latter kind is found, round 7 records PASS and writes
    `pr.md`.
  - Covers: AC-1, AC-3
- [x] **S32**: Make the target-directory reading monotone over main's (review round 7: R7-1, R7-2), record R7-3 as a
  Known gap for 0027, and fix the edits row's wording.
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_cluster_after_an_option_value`: `CLUSTER_AFTER_VALUE`
      adds round 7's forms, G-TOOL-04 in both repos: `cp --suf -rt git ~/bin`, `cp --su -rt git ~/bin`,
      `install --suf -Dt git ~/bin`, `install --mo 755 -Dt git ~/bin`, `install --strip-program -Dt git ~/bin`,
      `install --strip-prog -Dt git ~/bin`, `ln -s --suf -vt $PWD/git ~/bin`, `ln --suf -srt git ~/bin`,
      `POSIXLY_CORRECT=1 cp git -rt x ~/bin`, `cp --suf -- -t ~/bin git`, `install --strip-program -- -t ~/bin git`,
      and `cp -S.bak -rt git ~/bin` (round 7's INFO: blocked as on main); `CLUSTER_AFTER_VALUE_AIOPS` adds, G-ART-05
      in the initialized repo: `cp --suf -vt README .aiops/config.json`, `cp --suf -rt README
      .aiops/0001-csv-export`, `install --strip-program -- -t .aiops README`. `CLUSTER_ALLOWED` keeps
      `cp -S .bak -rt ./out x`, `cp -rt ./out x`, `install -m 755 -Dt ./out x` and adds `cp -t out x`,
      `cp -vt out -- x`, `mv -S .old -bt out x`, `install -Dm755 -t ./out x` (each still passes). Nothing is run.
    - `lib/sdlc_engine/guards.py` (modify): the destination is the **union** of main's reading and S28/S31's, so the
      cluster reading can only add targets. Main's reading is kept as a function of its own (`_main_target_directory`:
      `-t DIR`, `-tDIR`, `--target-directory[=]DIR`, no `--` stop, no clusters, no value tables). For `DEST_TARGET`
      (cp, install, ln) `write_targets` returns the S28/S31 directory, plus main's directory, plus the last operand
      whenever main's reading finds no directory (`main_dir or nonopt[-1:]`); for `mv`, hard `ln` and `cp -l` it adds
      main's directory to `nonopt + target_dir`. The same union in `delete_targets`' operand split (:2864-2866: the
      whole operand list when either reading finds a directory) and in the `ln -s` pending-links registration
      (:3652: a link under each directory either reading finds). S31's value tables and `--` stop stay as an
      addition, never as the only reading. No change to `core/rules/bash.py`.
    - `docs/architecture.md` (modify): Known gaps, a new entry "Left open by 0026's review round 7" (for 0027): R7-3,
      an `ln` option value read as `-s` (`ln -S -s .aiops/config.json x`, `ln --suffix -s …`; also on main): the
      guard judges a symlink where `ln` makes a hard link, so a later write to `x` changes the config. The edits row
      (:148): "none for Edit/Write" becomes the Windows names round 2 left open (trailing dots and spaces, 8.3 names,
      NTFS streams, on NTFS only). The deletes row's "option values … are seen through or refused" names R7-3's
      exception. The `.aiops/` row's "all also on main" holds again once R7-1 is fixed, and stays.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the S31 clause under the `cp -…t` bullet says the cluster reading only
      adds targets: main's reading is kept beside it, so an option value, an abbreviation (`--suf`), install's
      `--strip-program` or a `--` before the cluster never hides the destination; the leftovers add R7-3. "Every
      change is a stricter decision" (:13) holds again and stays.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `Left open by 0026's review round 7` and
      `ln -S -s` in the new entry, and `8.3` (or `NTFS`) in the edits row, which no longer reads "none for
      Edit/Write"; `Docs.test_changelog_has_the_release` names `--strip-program` and `--suf`.
  - Test first: the new forms in `test_cluster_after_an_option_value` fail (they exit 0 at 615a9cd); the docs and
    changelog tests fail on the missing words and on "none for Edit/Write".
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 8. **Rule
    for round 8**, as for rounds 5 to 7: a finding also present on `main` or in an earlier round of 0026 and named in
    Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the docs
    the code doesn't hold does. If nothing of the latter kind is found, round 8 records PASS and writes `pr.md`.
  - Covers: AC-1
- [x] **S33**: Make the same-command link map monotone (review round 8: R8-1, R8-4, R8-2), and log R8-3.
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo`: a new `test_link_map_is_monotone`, with the fake `HOME`
      and an external directory `{ext}` beside the repos (nothing is run: the guard is only asked for its decision).
      Blocked, each with its rule id and `Procedure:`:
      - one `ln` naming two destinations for one link name, G-FAIL-05 in both repos: `ln -st d
        ../.aiops/config.json d/config.json/x/..; echo pwn > d/config.json` (R8-1), `ln -st d ~/bin/zz d/zz/x/..;
        echo pwn > d/zz` (R8-1), `ln -s -t d ../.aiops/config.json d/config.json/.; echo pwn > d/config.json` and
        the `d/./config.json`, `./d/config.json`, `d//config.json` spellings (R8-4);
      - a link remade by a later segment, G-ART-05 in the initialized repo: `ln -s .aiops q && ln -s --suf -vt .
        {ext}/q && rm -rf q/0001-csv-export`, `ln -s ../.aiops X/q && ln -s --suf -vt X {ext}/q && echo x >
        X/q/config.json` and `… && rm -rf X/q` (R8-1, with `X/` made first).
      Still allowed in both repos: `ln -s ../x y`, `ln -sf ../x y`, `ln -st out a b`, `ln -s --suf -vt out x`,
      `ln -s a b && ln -s b c && echo x > c`, `ln -s src/app.py p && cat p`.
    - `lib/sdlc_engine/guards.py` (modify):
      - The link map (`links`, `pending_links`, `check_bash` :3608, :3667-3686, :3870-3871) maps each link name to
        a **set** of destinations: a segment's pairs from both readings and every source are added, never assigned,
        and `links` merges `pending_links` by union, so no later pair can replace an earlier one.
      - `_via_links` (:3142) becomes `_via_links_all(target, cwd, links)`, which returns the target as written plus
        its rewrite through **every** destination of every link it is under (chains included, each candidate once);
        every caller (:1907, :1920, :3686, :3789, :3822, :3831, :3909, :3912) judges each candidate.
      - An `ln` segment whose pairs give one link name two different destinations (from its two readings or from
        two sources) is refused with G-FAIL-05 ("`ln` names two destinations for one link name"; procedure: make one
        link per `ln` call with an explicit link name). Real `ln` refuses the second link too ("will not overwrite
        just-created").
    - `defaults/rules.md` (modify) G-FAIL-05's "Why" names the `ln` refusal.
    - `docs/architecture.md` (modify): the deletes row's "symlinks made in the same command" says a link keeps every
      destination given to it in the command and a later path is judged through each, and that an `ln` giving one
      link name two destinations is refused (G-FAIL-05).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: under the S31/S32 clause, the link map keeps every destination (S33),
      and an `ln` with two destinations for one link name is G-FAIL-05; R8-3's trade-off: with main's reading kept,
      the last operand of `cp -rt DIR … src` is judged as a target again, as on main (`cp -rt /tmp src/app.py` is
      G-TOOL-04, copying a locked file out under the lock is refused), which rounds 4 to 7 allowed.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `every destination` in the deletes row;
      `Docs.test_changelog_has_the_release` names `one link name` and `cp -rt /tmp src/app.py`.
    - `tests/test_rules.py` (modify, if G-FAIL-05's documentation test reads the section): the `ln` refusal named.
  - Test first: `test_link_map_is_monotone` fails (the blocked forms exit 0 at 340f5cd); the docs and changelog
    tests fail on the missing words.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log (with R8-3's
    trade-off, the last operand of `cp -rt DIR … src` judged as on main); review round 9. **Rule for round 9**, as
    for rounds 5 to 8: a finding also present on `main` or in an earlier round of 0026 and named in Known gaps
    doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the docs the code
    doesn't hold does. If nothing of the latter kind is found, round 9 records PASS and writes `pr.md`.
  - Covers: AC-1
- [x] **S34**: Judge gated plumbing paths through the same-command link map (review round 9: R9-1), and narrow the
  docs to what the link map models (R9-2 to R9-6).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_link_map_is_monotone`: a new tuple
      `LINK_PLUMBING`, blocked in the initialized repo, each with its rule id and `Procedure:`: `ln -s
      .aiops/0001-csv-export q && git checkout-index -f --prefix=q/ plan.md` (G-ART-08), `ln -s .aiops q && git
      checkout-index -f --prefix=q/ config.json` (G-ART-08), `ln -s .git q && git checkout-index -f --prefix=q/hooks/
      pre-commit` (G-FILE-03), `ln -s .git/hooks q && git checkout-index -f --prefix=q/ pre-commit` (G-FILE-03).
      Still allowed: `ln -s out q && git checkout-index -f --prefix=q/ README.md`. The guard is only asked for its
      decision: nothing here is run.
    - `lib/sdlc_engine/guards.py` (modify) the gated plumbing check (:4111): `plumbing_rels` take each of
      `_plumbing_targets`' paths through `_via_links_all(p, top, links)`, as `ci_targets` already do (:3929-3939),
      so `_tree_write_problem`, `_unexpanded_problem` and the lock check (:4141) judge the path as written and
      through every destination. No other code change; R9-2 to R9-6 stay as they are.
    - `docs/architecture.md` (modify):
      - The deletes row's "symlinks made in the same command (…) … are seen through or refused" is narrowed to what
        the link map models: a link named by `-t DIR` or by its last operand, resolved from the current directory
        when it is made, every destination kept; and its "option values" exception names both `ln` value forms
        (R7-3's value read as `-s`, R9-3's value read as the source).
      - Known gaps, a new entry "Left open by 0026's review round 9" (for 0027), all also on main:
        - R9-2: `ln -s SRC DIR` into an existing directory, where `ln` makes `DIR/basename(SRC)` and resolves a
          relative SRC from inside DIR (`ln -s ../.aiops/config.json d && echo pwn > d/config.json`, `ln -s ../.aiops
          d && rm -rf d/.aiops/0001-csv-export`), and a link name under an earlier link (`ln -s sub q && ln -s
          ../.aiops/config.json q/c && echo pwn > sub/c`);
        - R9-3: an `ln -S`/`--suffix` value read as the link's source (`ln -s -S d ../.aiops/config.json
          d/config.json; echo pwn > d/config.json`, `ln -s -S x ~/bin/zz p; echo pwn > p`);
        - R9-4: a reverse-order chain (`ln -s q r && ln -s .aiops q && echo x > r/config.json`: a chain resolves
          only when a link is made), a self-link (`ln -s . q && echo x > q/q/.aiops/config.json`: the rewrite is one
          pass), and `git -C <link>` (`ln -s .aiops q && git -C q rm -r 0001-csv-export`);
        - R9-6: each later path is judged once per destination its link was given, so relinking one name N times
          costs N per target (`ln -sf a0 q; … ln -sf aN q; echo x > q/y`: about 3 s at N = 100), and G-FAIL-03
          blocks it at the 5 s deadline from about N = 300: fail-closed, not an everyday shape.
      - The Known-gaps lead says rounds 1 to 9 and "the last nine".
    - `CHANGELOG.md` (modify) `## [0.4.2]`: R8-3's example no longer depends on the test layout: with main's reading
      kept, the last operand of `cp -rt DIR … src` is judged as a written path again, as on main, so `cp -rt out
      src/app.py` is G-LOCK-02 under the read-only lock (rounds 4 to 7 allowed it); the S34 fix (`checkout-index
      --prefix` through a link made in the command is judged); the leftovers name round 9's gaps and R9-6's cost.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) the S33 Deviation-log row's R8-3 example is corrected the same
      way, in a new row (the old row stays as written).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `Left open by 0026's review round 9`,
      `ln -s SRC DIR`, `ln -s -S d`, `ln -s q r`, `git -C q` and `N = 100` in the new entry, and `R9-3` in the deletes
      row; `Docs.test_changelog_has_the_release` names `cp -rt out src/app.py` and `--prefix=q/`, and checks that
      `cp -rt /tmp src/app.py` no longer appears.
  - Test first: `LINK_PLUMBING`'s four forms fail (they exit 0 at 205c5b3); the docs and changelog tests fail on the
    missing words and on the old example.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 10. **Rule
    for round 10**, as for rounds 5 to 9: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 10 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S35**: Complete the same-command link map: brace words on plumbing, `ln -r` sources, nested readings
  (review round 10: R10-1, R10-3, R10-2), the R8-3 example (R10-4), and record R10-5; a stopping rule for links.
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo`, a new `test_link_map_reaches_nested_readings`, with
      `Procedure:` checked on each block; the guard is only asked for its decision, nothing is run:
      - `LINK_BRACES` (R10-1), initialized repo, G-ART-08: `ln -s .aiops q && git checkout-index -f --prefix=q/
        {config.json,x}`, `ln -s .aiops q && git checkout-index -f --prefix=q/ {0001-csv-export/plan.md,x}`,
        `ln -s .aiops q && git checkout-index -f --prefix={r,q}/ config.json`.
      - `LINK_RELATIVE` (R10-3), with `sub/` present: in the initialized repo `ln -sr .aiops sub/q && echo pwn >
        sub/q/config.json`, `ln -s --relative .aiops sub/q && rm -rf sub/q/0001-csv-export`, `ln -sr -t sub .aiops &&
        rm -rf sub/.aiops/0001-csv-export` (G-ART-05); in both repos `ln -sr <home>/bin sub/b && echo pwn >
        sub/b/evil`, with `<home>/bin` spelled relative to the repo (G-TOOL-04).
      - `LINK_NESTED` (R10-2): in the initialized repo `ln -s .git q && git -c alias.ci=checkout-index ci -f
        --prefix=q/hooks/ pre-commit` (G-FILE-03), `ln -s .aiops q && git -c alias.ci=checkout-index ci -f
        --prefix=q/ config.json` (G-ART-08), `ln -s .git q && sh -c 'git checkout-index -f --prefix=q/hooks/
        pre-commit'` (G-FILE-03), `ln -s .aiops q && bash -c 'echo x > q/config.json'`, `ln -s .aiops q && eval rm -rf
        q/0001-csv-export`, `ln -s .aiops q && timeout 5 sh -c 'rm -rf q/0001-csv-export'`, `bash -c 'ln -s .aiops q'
        && echo x > q/config.json` (G-ART-05); in both repos `ln -s ~/bin q && bash -c 'echo x > q/zz'`, `ln -s ~/bin
        q && eval 'cp README.md q/zz'`, `sh -c 'ln -s ~/bin q' && echo x > q/zz` (G-TOOL-04).
      - Still allowed, in both repos: `ln -sr src/app.py sub/a && cat sub/a`, `ln -s out q && bash -c 'echo x >
        q/y'`, `ln -s out q && git -c alias.ci=checkout-index ci -f --prefix=q/ README.md` (initialized repo),
        `bash -c 'ln -s out q' && echo x > q/y`.
    - `lib/sdlc_engine/guards.py` (modify):
      - R10-1: the gated plumbing check hands `_unexpanded_problem` the paths through `_via_links_all(p, top, links)`,
        as S34 planned (S34 changed only `plumbing_rels`).
      - R10-3: an `ln` with `-r` in a short cluster or `--relative` (or an unambiguous abbreviation, `--rel…`)
        resolves a relative source from the current directory, not from the link's directory. Both are recorded when
        it can't be told which applies, so the change only adds destinations.
      - R10-2: `_check_command` takes the link map as a keyword argument (`links=None`, a new map at the top level);
        every nested reading (`bash -c`/`sh -c`/`eval` and the wrappers that reach them, `xargs … sh -c`, git
        `-c alias`, rebase `--exec`, `find -exec`, the `GIT_EDITOR=`-style variables) gets the same map object, so it
        sees the outer links and the links it makes are added to the outer map. The map is only ever added to, never
        cleared or assigned, so no outer check becomes weaker.
    - `docs/architecture.md` (modify): the deletes row names `ln -r` (a relative source read from the current
      directory) and nested readings (a link is seen inside them, and one made inside them outside); a new Known-gaps
      entry "Left open by 0026's review round 10" (for 0027) records R10-5 (the row "A PR rewrites the workflow that
      audits it" says `protected-paths` holds `.github/workflows/*`, where `defaults/protected-paths` lists only
      `deploy.yml` and `aiops-gates.yml`, so `echo x > .github/workflows/ci.yml` passes, as on main), and that row is
      reworded to name the two files; the lead says rounds 1 to 10 and "the last ten". R10-6 is left as it is (an
      over-block from S28-S31 that fails closed).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: R8-3's example becomes `cp -rt out .aiops/config.json` (`G-ART-05`, the
      last operand judged as a written path, as on main); S35's three fixes.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026` names `Left open by 0026's review round 10` and
      `.github/workflows/ci.yml` in it, and `ln -r` and `nested` in the deletes row;
      `Docs.test_changelog_has_the_release` names `cp -rt out .aiops/config.json` and `--relative`, and checks that
      `cp -rt out src/app.py` no longer appears.
  - Test first: `LINK_BRACES`, `LINK_RELATIVE` and `LINK_NESTED` fail (each exits 0 at 0f8a8d6); the allowed forms
    pass; the docs and changelog tests fail on the missing words and on the old example.
  - **Stopping rule for links.** If review round 11 finds any further same-command symlink-tracking gap (a form the
    link map doesn't model, at HEAD), no more `ln` modelling is added: the next step replaces it with a blunt
    fail-closed rule instead, which refuses any later write or delete, in any reading of the command, under a link
    name the command creates. That step, too, is planned and approved before it is written.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 11. **Rule
    for round 11**, as for rounds 5 to 10: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 11 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S36**: The blunt fail-closed rule for links made in the command (review round 11: R11-1, by S35's stopping
  rule), and name `watch`/`parallel` (R11-2).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo`, a new `test_write_through_a_made_link`, with
      `Procedure:` checked on each block; the guard is only asked for its decision, nothing is run:
      - `MADE_LINK_R11` (R11-1), `G-FAIL-05` with "writes through a link it made": in the initialized repo
        `ln -s .aiops q && bash -c 'd=q/config.json; (d=out); echo x > $d'`, `ln -s .aiops q && eval
        'd=q/0001-csv-export; (d=out); rm -rf $d'`, `ln -s .git q && sh -c 'd=q/hooks/pre-commit; (d=out); cp
        README.md $d'`, `ln -s .aiops q && git -c 'alias.x=!d=q/config.json; (d=out); echo x > $d' x`, `ln -s .aiops
        q && bash -c 'echo "$(echo " #")"; rm -rf q/0001-csv-export'`, `bash -c 'd=.aiops; (d=out); ln -s $d q' &&
        echo x > q/config.json`; in both repos `ln -s ~/bin q && bash -c 'd=q/zz; (d=out); echo x > $d'` and `bash
        -c 'd=~/bin; (d=out); ln -s $d q' && echo x > q/zz`.
      - `MADE_LINK_ROUND9` (the round-9 and round-7 forms the rule covers), initialized repo, `G-FAIL-05`, with `d/`
        and `sub/` present: `ln -s ../.aiops/config.json d && echo pwn > d/config.json`, `ln -s ../.aiops d && rm -rf
        d/.aiops/0001-csv-export` (R9-2), `ln -s sub q && ln -s ../.aiops/config.json q/c && echo pwn > sub/c` (R9-2,
        a link name under an earlier link), `ln -s -S d ../.aiops/config.json d/config.json; echo pwn > d/config.json`
        (R9-3), `ln -s q r && ln -s .aiops q && echo x > r/config.json` (R9-4, reverse chain), `ln -s . q && echo x >
        q/q/.aiops/config.json` (R9-4, self-link), `ln -S -s .aiops/config.json x && echo pwn > x` (R7-3); in both
        repos `ln -s -S x ~/bin/zz p; echo pwn > p` (R9-3).
      - `MADE_LINK_ALLOWED`, both repos: `ln -s out q && rm q`, `ln -s out q && cat q/x`, `ln -sr src/app.py sub/a &&
        cat sub/a`, `ln -s out q && ln -sfn src q` (remakes the link), `ln -s out q; echo x > out/y` (a write
        that doesn't go through the link).
      - Forms allowed until now that become `G-FAIL-05` (the trade-off; each test moves from allowed to blocked):
        `ln -s a b && ln -s b c && echo x > c` (`LINK_ALLOWED`), `ln -s out q && bash -c 'echo x > q/y'` and `bash -c
        'ln -s out q' && echo x > q/y` (`LINK_NESTED_ALLOWED`), `ln -s out q && git checkout-index -f --prefix=q/
        README.md` (S34) and `ln -s out q && git -c alias.ci=checkout-index ci -f --prefix=q/ README.md` (S35).
    - `lib/sdlc_engine/guards.py` (modify):
      - A set of the link names the command makes (`made`): every link name of every `ln -s` pair, in both readings
        of its target, plus each name's candidates through `_via_links_all` (a name under an earlier link), added when
        the `ln` segment is registered. `_check_command` takes it as a keyword argument (`made=None`, a new set at the
        top level), and all 8 nested calls pass the same object; no `RESET` or anything else clears or reassigns it.
      - Every write, delete or extract target that already goes through `_via_links_all` is also checked against
        `made`: the archive members and extract directories (`_incoming_archive`, tar `-P`), delete targets, write
        targets, `_extract_dirs`, the `checkout-index` paths and prefix, the gated plumbing paths and their brace
        words. A target at or under a made name is a hit. Two exceptions: a delete target equal to a made name, with
        no trailing slash, in a command with no `-r`/`-R`/`--recursive` (`rm q` removes the link itself), and an `ln`
        whose link name equals a made name, with `-n`, `-T`, `--no-dereference` or `--no-target-directory` (it
        replaces the link). Reads aren't judged.
      - The refusal comes after every other check: the first hit is kept, and `_check_command` returns it as
        `G-FAIL-05` only when the command has no other block, so a form already blocked keeps its rule id. Message: "the
        command writes through a link it made ('q'), so what it reaches can't be told."; procedure: "make the link in
        its own command, then write."
      - The link map (`links`) and its per-reading reset at `RESET` are unchanged: an extra reading that only adds
        blocks. S35's docstring is corrected: the map is shared with nested readings and reset at a new reading; the
        made set is never reset.
      - Known over-block, fail-closed: a command read twice (a subshell or a comment) judges its earlier writes
        against names made later in its first reading.
    - `docs/architecture.md` (modify):
      - The deletes row: symlinks made in the same command are refused as write or delete targets (a later write or
        delete at or under a link name the command makes, in any reading, nested and second readings included, is
        G-FAIL-05, 0026 S36; deleting the link itself and reading through it stay allowed); the link map is named as
        an extra reading; `watch` and `parallel` leave the list of nested commands seen through.
      - Known gaps: the round-9 entry keeps `git -C <link>` (R9-4) and R9-6 only, and says the rest is covered by S36;
        round 7's R7-3 entry says S36 refuses the later write; a new "Left open by 0026's review round 11" entry
        (for 0027) records R11-2: `watch '…'` and `parallel '…'` aren't read by the gate guard (one quoted word is
        re-quoted as one command word, where both run it through a shell: `watch -n1 'echo x > ~/bin/zz'`,
        `parallel 'rm -rf {}' ::: .aiops/0001-csv-export`), as on main; `watch` needs a terminal. The lead says rounds
        1 to 11 and "the last eleven".
    - `CHANGELOG.md` (modify) `## [0.4.2]`: S36's rule; the trade-off, `ln -s x q && echo y > q/z` in one command is
      refused (make the link in its own command); the round-9 link forms leave its Known-gaps list; `watch`/`parallel`
      join it.
    - `defaults/rules.md` (modify) G-FAIL-05's "Why" names a write or delete through a link the command made.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) a Deviation-log row corrects S35's "never cleared or
      assigned" (the old row stays as written).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: `Left open by 0026's review round 11` with
      `watch -n1` and `parallel`, the deletes row with "writes through a link" or "a link name the command makes" and
      without `watch`; the round-9 entry without `ln -s SRC DIR`; `Docs.test_changelog_has_the_release`:
      `ln -s x q && echo y > q/z`. The checks of S34/S35 that named the round-9 forms are updated to the new text.
  - Test first: `MADE_LINK_R11` and `MADE_LINK_ROUND9` fail (each exits 0 at 2ffb980), the five forms that flip fail
    as newly asserted blocks, `MADE_LINK_ALLOWED` passes, and the docs tests fail on the missing words.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 12. **Rule
    for round 12**, as for rounds 5 to 11: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 12 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S37**: A command that makes a symlink writes nothing else: a blunt flag in place of S36's path matching
  (review round 12: R12-1 to R12-5, R12-7 to R12-11), and redirects on skipped segments (R12-6).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_write_through_a_made_link` becomes
      `test_symlink_command_writes_nothing_else`, with `Procedure:` checked on each block; the guard is only asked for
      its decision, nothing is run:
      - Every form the S36 test refuses stays `G-FAIL-05` ("makes a symlink", "in its own command").
      - `SYMLINK_ROUND12`, `G-FAIL-05`, in the initialized repo unless noted, with `out/`, `L -> .` and an archive
        `a.tar` holding `q/zz` present: in-place editors (`ln -s .aiops q && sed -i s/a/b/ q/config.json`, `… perl -pi -e
        s/a/b/ q/config.json`); globs (`ln -s .aiops q && rm -rf [q]/0001-csv-export`, `ln -s ~/bin q && echo x >
        q*/zz`, both repos); `..` after the link (`ln -s .aiops/0001-csv-export q && echo x > q/../config.json`, `ln -s
        ~/bin q && echo x > q/../bin/zz`, both repos); archive members (`ln -s ~/bin q && tar -xf a.tar`, both repos;
        `ln -s .aiops q && bash -c 'tar -xf a.tar'`); `--sym` (`ln --sym q r && ln -s .aiops q && echo x >
        r/config.json`); an existing link in the prefix (`ln -s ~/bin q && echo x > L/q/zz`, both repos); a
        backgrounded write (`sleep 1 && echo x > q/zz & ln -s ~/bin q`, both repos); `~` against `$HOME` (`ln -s ~/bin
        ~/q && echo x > $HOME/q/zz`, both repos); `mv`/`shred` destinations and `-t` (`ln -s ~/bin q && bash -c 'd=q;
        (d=out); mv evil $d'`, `… mv -t $d evil'`, `ln -s .aiops/config.json q && bash -c 'd=q; (d=out); shred $d'`,
        `ln -s q r && ln -s .aiops q && mv config.json r`); a redirect on `rm` (`ln -s .aiops/config.json q && bash -c
        'd=q; (d=out); rm -f x > $d'`); and the trade-off, writes that don't go through the link (`ln -s x q && echo y >
        log`, `ln -s out q; echo x > out/y`, a second `ln -s`: `ln -s a q && ln -s b r`).
      - `SYMLINK_ALLOWED`, both repos: `ln -s out q && rm q`, `ln -s out q && unlink q`, `ln -s out q && ln -sfn src
        q`, `ln -s out q && ln -sfT src q`, `ln -s out q && cat q/x`, `ln -s out q 2>/dev/null`, `ln -st out a b`,
        `ln -s out q && ls q`.
      - `ln -s out q && rm -r q`, `ln -s out q && rm q/`, `ln -s out q && rm q > log` are `G-FAIL-05` (not the
        exception).
    - `tests/test_guards.py` (modify) a new `test_redirect_on_a_skipped_segment` (R12-6), in both repos:
      `sh -c 'cat evil' > ~/bin/zz`, `eval cat evil > ~/bin/zz`, `cd . > ~/bin/zz`, `pushd . > ~/bin/zz` are
      `G-TOOL-04`; in the initialized repo `bash -c 'cat evil' > .aiops/config.json`, `cd . 2>
      .aiops/0001-csv-export/plan.md` are `G-ART-05`; `cd . > /dev/null`, `bash -c 'true' > out/log` pass.
    - `lib/sdlc_engine/guards.py` (modify):
      - `made` becomes `{"symlink": False, "names": set(), "writes": None}`, shared with every nested reading and never
        reset. `symlink` is set by any segment that makes a symlink: `ln` with `-s` in a short cluster, `--symbolic`
        or a prefix of it of 4 characters or more (`--sym`, `--symb`, …), in any reading. `names` keeps that segment's
        link names as written and normalized, for the exceptions only.
      - `writes` records the first write the guard reads in the command, in any reading and order: a redirect (other
        than to `/dev/`), a write, delete or extract target, a `tar -x`/`unzip` (members included), an in-place
        editor run (`sed -i`, `perl -i`, `awk -i inplace`, whether the file exists or not), a `checkout-index` or
        plumbing path. Not counted: the link names of the command's one `ln -s` invocation (identified by its words, so a second
        reading of the same segment is the same invocation; a second, different `ln -s` is a write); `rm`/`unlink` whose
        only operands are exact link names (no trailing slash, no `-r`/`-R`/`--recursive`, no redirect on the
        segment); `ln -sfn`/`-sfT` (`-n`/`-T`/`--no-dereference`/`--no-target-directory`, no `-t`) whose link name
        operand is an exact link name.
      - At depth 0, when `symlink` and `writes` are both set and nothing else blocked, the command is `G-FAIL-05`:
        "the command makes a symlink and also writes ('…'), so what the write reaches can't be told."; procedure:
        "make the link in its own command, then write." S36's `_made_link_hit` and its four noting sites are
        replaced by this; the link map (`links`) stays as an extra reading.
      - R12-6: before the `continue` of a `cd`/`pushd`/`popd` segment and of a nested-command segment, its redirect
        targets are judged as write targets, by the same checks the target loop runs (`_write_safety_problem`, the
        gated `.aiops/`, protected-path and lock checks).
    - `docs/architecture.md` (modify): the deletes row says a command that makes a symlink may write nothing else the
      guard reads (the rule, its two exceptions, every reading and order; G-FAIL-05, 0026 S37) and that writes by
      programs the guard doesn't parse aren't counted; the `.aiops/` and shell-write rows say redirects on `cd`,
      `pushd` and nested-command segments are judged (0026 S37). Known gaps: the round-9 entry keeps `git -C <link>`
      and drops R9-6 (the destination sets stay, but every write after a link is now refused); no entry names R12's
      forms.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: S36's bullet is replaced by S37's rule and its trade-off (`ln -s x q &&
      echo y > log` is refused: make the link in its own command), and R12-6's fix.
    - `defaults/rules.md` (modify) G-FAIL-05's "Why": a command makes a symlink and also writes.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) a Deviation-log row corrects S36's row (1): the exception
      covered every target of a segment with a delete target, and archive members weren't checked (the old row stays
      as written).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the deletes row names "makes a symlink" and not "a
      link name the command makes"; `Docs.test_changelog_has_the_release`: `ln -s x q && echo y > log` and not `ln -s
      x q && echo y > q/z`; `section("G-FAIL-05")`: "makes a symlink".
  - Test first: `SYMLINK_ROUND12`, the three non-exception `rm` forms and R12-6's blocked forms fail (each exits 0 at
    e0be7ce, or blocks with another message); `SYMLINK_ALLOWED` and R12-6's allowed forms pass; the docs tests fail on
    the new words.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 13. **Rule
    for round 13**, as for rounds 5 to 12: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 13 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S38**: Three narrow fixes after review round 13 (R13-1, R13-2, R13-3, R13-8), and the rest named for 0027
  (R13-4 to R13-7, R13-9); `find -exec` and process substitution stay unparsed in 0026.
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo`, `Procedure:` checked on each block; the guard is only asked
      for its decision, nothing is run:
      - `SYMLINK_ROUND13`, `G-FAIL-05` in both repos unless noted, with `src/`, `out/` and `d/` present: R13-1
        (`ln -s src q && GIT_WORK_TREE=q git checkout HEAD -- README.md`, `ln -s ~/bin q && bash -c 'd=q; (d=out);
        GIT_WORK_TREE=$d git checkout HEAD -- zz'`, `ln -s out q && GIT_DIR=q git status`); R13-2 (`cd d && ln -s ../src
        target.txt && rm target.txt/../target.txt`, the same with `unlink`, `ln -s out q && rm ./q/.`, `ln -s ~/bin q
        && ln -sfn /usr/bin/true q/`, `… ln -sfn /usr/bin/true q/.`, `… ln -sfT /usr/bin/true q/`, and the second
        reading `ln -st sub ~/bin /usr/share && bash -c 'd=sub/bin; (d=sub/share); ln -sfn /usr/bin/true $d/'`).
      - `DEV_PREFIX` (R13-3), both repos: `echo x > /dev/..$HOME/bin/zz`, `cp evil /dev/../$HOME/bin/zz`, `cd . >
        /dev/..$HOME/bin/zz` are `G-TOOL-04`; in the initialized repo `echo x > /dev/..$PWD/.aiops/config.json`, `rm
        -rf /dev/..$PWD/.aiops` are `G-ART-05`. Allowed in both: `echo x > /dev/null`, `echo x 2> /dev/stderr`,
        `echo x >> /dev/stdout`, `echo x > /dev/fd/2`, `echo x > /dev/tty`, `ln -s out q 2>/dev/null`.
      - `SED_ABBREV` (R13-8): `sed --in s/a/b/ $HOME/bin/tool` and `sed --i=.bak s/a/b/ $HOME/bin/tool` are
        `G-TOOL-04` in both repos (with `tool` present); `sed --in s/a/b/ .aiops/config.json` is `G-ART-05` in the
        initialized repo; `ln -s out q && sed --in s/a/b/ x` is `G-FAIL-05` in both.
      - The S37 allowed forms (`rm q`, `unlink q`, `ln -sfn src q`, `ln -sfT src q`, `rm -f q`, `rm -- q`, reads)
        stay allowed.
    - `lib/sdlc_engine/guards.py` (modify):
      - R13-1: `_segment_write` also counts the values of the segment's `GIT_WORK_TREE=` and `GIT_DIR=` words, read
        before `_strip_prefix` drops them (an over-block accepted: `ln -s x q && GIT_DIR=.git git log` is refused).
      - R13-2: both exceptions compare the operand **as written**: it is exempt only if it has no trailing `/`, no `.`
        or `..` component (`./q` is allowed: a leading `./` only), and its normalized path is a made link name;
        otherwise the operand is a write (`rm`/`unlink`) or the `ln` is a second invocation (`ln -sfn`/`-sfT`).
      - R13-3: one helper `_device(p)` is true only for `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/stdin`,
        `/dev/tty` and `/dev/fd/<digits>`, compared on the word as written; it replaces every `startswith("/dev/")`
        test in `guards.py` (`_judge_targets`, `_segment_write`, the `rm`/`unlink` exception, the `ln -s` redirect
        note). Every other `/dev/…` path is judged like any write target, so `/dev/..$HOME/bin` resolves to
        `~/bin` and `/dev/shm/<link>/…` through its link.
      - R13-8: `sed`/`gsed` read a long option that is a prefix of `--in-place` of 3 characters or more (`--i`,
        `--in`, `--in-pl=.bak`, …) as in-place, in `write_targets` and in `_segment_write`.
    - `docs/architecture.md` (modify):
      - The deletes row: the nested commands seen through name a shell under `find -exec`, not `find -exec` itself;
        the symlink rule counts symlinks made by `ln` only, and names the exceptions as "the exact link name as
        written".
      - The `.aiops/` row's residual and the "Static shell parsing misses a form" row name process substitution
        (`<(…)`, `>(…)`) and `find -exec <command>`.
      - Known gaps, a new "Left open by 0026's review round 13 (for 0027)" entry: R13-4 `find -exec`/`-execdir`
        running anything but a shell (`find out -maxdepth 0 -exec cp evil ~/bin/zz \;`, and an `ln -s` there never
        sets the flag); R13-5 process substitution (`cat <(cp evil ~/bin/zz)`); R13-6 symlinks made by other tools
        (`cp -P`, `cp -a`, `rsync -l`, `git checkout`/`restore` of a committed link, a `tar` link member in a repo
        without `.aiops/`) followed by a write through them; R13-7 `GIT_WORK_TREE=<dir>` with no link
        (`GIT_WORK_TREE=.claude git checkout HEAD -- settings.json`: the pathspec is judged against the repo root);
        R13-9 `patch` through a made link, and writers with an output option (`sort -o`, `tar -cf`).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the trade-off adds the everyday refusals (`rm -f q && ln -s x q`, use
      `ln -sfn`; `mkdir -p d && ln -s ../x d/q`; `touch x && ln -s x q`; `ln -s x q 2> err.log`; `ln -s x q && chmod
      +x q`), says the exceptions apply only after the `ln` and only to the name as written, and that `rm q` can still
      be refused by the link map's reading of the target (`ln -s .aiops q && rm q` is `G-ART-05`); R13-1, R13-2,
      R13-3 and `sed --in` are fixed.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) a Deviation-log row records S37's unlogged over-block
      (R13-11: `bash -c 'd=x; (d=y); ln -s $d q'` is `G-FAIL-05`, its two readings substituting different `ln` words)
      and S37's two unlogged differences from its plan (R13-1, R13-2).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the round-13 Known-gaps entry names `<(`,
      `find out -maxdepth 0 -exec cp`, `cp -P`, `GIT_WORK_TREE=.claude`, `sort -o`;
      `Docs.test_changelog_has_the_release`: `rm -f q && ln -s x q`.
  - Test first: `SYMLINK_ROUND13`, `DEV_PREFIX`'s and `SED_ABBREV`'s blocked forms and the docs tests fail (each
    exits 0 at 05792ee or lacks the words); the allowed forms pass.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 14. **Rule
    for round 14**, as for rounds 5 to 13: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 14 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S39**: Descriptor devices, exported git directories and gawk `--include` after review round 14 (R14-1, R14-2,
  R14-3), and the rest named or stated (R14-4 to R14-6).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_round14_fixes`, `Procedure:` checked on each block; the
      guard is only asked for its decision, nothing is run; a fake HOME holds `bin/tool`, each repo `in.txt` and `src/`:
      - `FD_REOPEN` (R14-1), `G-FAIL-05` ("reopens") in both repos: `echo evil < $HOME/bin/tool > /dev/stdin`, `echo
        evil 3< $HOME/bin/tool > /dev/fd/3`, `exec 3< ~/bin/tool; echo x > /dev/fd/3`, `exec 2< ~/bin/tool; cat evil >
        /dev/stderr`, `echo x 1< ~/bin/tool >> /dev/stdout`, `sh -c 'echo evil > /dev/stdin' < $HOME/bin/tool`, `ln -s
        ~/bin/tool q && echo evil < q > /dev/stdin`, `echo x 3<> in.txt > /dev/fd/3`, and the trade-off `sort < in.txt
        > /dev/stdout`; in the initialized repo `echo evil < .aiops/config.json > /dev/stdin`.
      - `FD_PATH` (R14-1), `G-FAIL-05` in both repos whatever the redirects: `exec 3< ~/bin; echo x > /dev/fd/3/zz`,
        `echo x > /dev/fd/3/zz`, `echo x > /proc/self/fd/3/zz`, `echo x > /proc/self/fd/1`, `echo x > /dev/stdin/zz`,
        `echo x > /dev//fd/3/zz`, `cp evil /dev/fd/3/zz`; in the initialized repo `exec 3< .aiops; echo x >
        /dev/fd/3/config.json`.
      - `FD_ALLOWED`, both repos: `echo x > /dev/null`, `echo x > /dev/tty`, `echo x > /dev/stdout`, `echo x 2>&1`,
        `echo x > /dev/fd/2`, `echo x >> /dev/stderr`, `sort < in.txt > /dev/null`, `sort < in.txt > out.txt`, `cat
        <<'E' > /dev/stdout` (a heredoc body `x`), `cat <<< x > /dev/stdout`, `cat <(sort in.txt) > /dev/null`.
      - `GIT_EXPORT` (R14-2): in both repos `export GIT_WORK_TREE=$HOME/bin && git checkout HEAD -- zz`, `declare -x
        GIT_DIR=$HOME/bin; git status`, `typeset -x GIT_WORK_TREE=$HOME/bin; git checkout HEAD -- zz` are `G-TOOL-04`
        (as the prefix form `GIT_WORK_TREE=$HOME/bin git …` is); `ln -s out q && export GIT_WORK_TREE=q && git
        checkout HEAD -- README.md` and the second reading `ln -s out q && bash -c 'd=q; (d=out); export
        GIT_WORK_TREE=$d; git checkout HEAD -- README.md'` are `G-FAIL-05`; in the initialized repo `export
        GIT_WORK_TREE=.aiops && git checkout HEAD -- config.json` is `G-ART-05`. Allowed: `export GIT_WORK_TREE=out &&
        git status`, `export FOO=x && git status`.
      - `GAWK_INCLUDE` (R14-3), `G-TOOL-04` in both repos: `gawk --include inplace 1 $HOME/bin/tool`, `gawk
        --incl=inplace 1 $HOME/bin/tool`, `gawk --inc inplace.awk 1 $HOME/bin/tool`, `gawk -i inplace.awk 1
        $HOME/bin/tool`; `G-ART-05` in the initialized repo: `gawk --include inplace 1 .aiops/config.json`; `G-FAIL-05`
        in both: `ln -s out q && gawk --incl=inplace 1 in.txt`. Allowed: `gawk --include lib.awk 1 in.txt`, `gawk 1
        in.txt`.
    - `lib/sdlc_engine/guards.py` (modify):
      - R14-1: `_device(p)` keeps only `/dev/null` and `/dev/tty` unconditionally; `/dev/stdin`, `/dev/stdout`,
        `/dev/stderr` and `/dev/fd/<digits>`, as written, are exempt from the target checks as today, and the first
        one written is recorded in the shared `made` (`made["fd_dev"]`), in any reading and order, nested readings
        included. Every reading notes in `made["fd_in"]` whether its command text opens a descriptor from a file: a
        `<` or `<>` token in `tokenize(cmd)` (so `N<`, `exec N<`, `0<`; not a heredoc `<<`, a here-string `<<<` or a
        process substitution `<(`). At depth 0, when both are set and nothing else blocked: `G-FAIL-05` "the command
        opens a descriptor from a file and writes to '<device>', which reopens that file, so what it writes can't be
        told."; procedure: "write to the file by its name, or read and write the device in separate commands." A write
        target (redirect, write, delete or extract target) whose form as written (repeated slashes collapsed,
        `os.path.normpath`) is under `/dev/fd/<digits>/`, `/dev/stdin/`, `/dev/stdout/`, `/dev/stderr/` or
        `/proc/<anything>/fd/`, or is `/proc/<anything>/fd/<digits>`, is `G-FAIL-05` at once, in every repo: "'…'
        depends on the descriptors the shell has open, so what it writes can't be told."; procedure: "write to the
        file by its name."
      - R14-2: a segment of declarations only (`export`, or `declare`/`typeset` with `x` in an option cluster) that
        sets `GIT_WORK_TREE=` or `GIT_DIR=` makes those values apply to every later segment of the same reading whose
        command is `git`, as if they were its prefix: judged as write targets (`extra_targets`, the work tree as a
        directory) and counted as writes for the symlink rule (`git_dirs`). A later plain `GIT_WORK_TREE=…`
        assignment or `unset` doesn't lift them (only adds).
      - R14-3: `_awk_inplace` reads `-i inplace`, `-iinplace`, `-i inplace.awk`, `-iinplace.awk`, and `--include` or a
        prefix of it of 4 characters or more (`--in`, `--inc`, …), with the value `inplace` or `inplace.awk` after `=`
        or as the next word; `_segment_write` uses `_awk_inplace` in place of its own check.
    - `docs/architecture.md` (modify): the deletes row's "a redirect other than to `/dev/`" says "other than to a
      standard device", and its S38 clause says `/dev/null` and `/dev/tty` are exempt, the descriptor devices only when
      the command opens no descriptor from a file, and a path through a descriptor (`/dev/fd/N/…`, `/proc/*/fd/…`) is
      refused (0026 S39); the `.aiops/` row's "`VAR=value` set earlier in the command" names `export GIT_WORK_TREE=…`.
      Known gaps, a "Left open by 0026's review round 14 (for 0027)" entry: R14-4 `GIT_INDEX_FILE=<path>` (git writes
      its index there: `GIT_INDEX_FILE=$HOME/bin/tool git add x`).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the device sentence becomes S39's rule; the trade-off adds `sort < in.txt
      > /dev/stdout` (refused: write to the file by name) and the stray-word over-block (`ln -s src q && git commit -m
      'GIT_WORK_TREE=x fix'` is refused); `export GIT_WORK_TREE=…` and gawk `--include inplace` are read (S39).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the round-14 Known-gaps entry names
      `GIT_INDEX_FILE`; the deletes row doesn't say "other than to `/dev/`"; `Docs.test_changelog_has_the_release`:
      `sort < in.txt > /dev/stdout` and `GIT_WORK_TREE=x fix`.
  - Test first: `FD_REOPEN`, `FD_PATH`, `GIT_EXPORT`'s and `GAWK_INCLUDE`'s blocked forms and the docs tests fail (each
    exits 0 at ddb4f6a, or blocks with another message, or lacks the words); the allowed forms pass.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 15. **Rule
    for round 15**, as for rounds 5 to 14: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 15 records PASS and writes
    `pr.md`.
  - Covers: AC-1
- [x] **S40**: Descriptor and `/proc` targets by any spelling, the gawk regression, and the rest named (review round
  15: R15-1 to R15-6).
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_round15_fixes`, `Procedure:` checked on each block; the
      guard is only asked for its decision, nothing is run; a fake HOME holds `bin/tool`, each repo `in.txt`:
      - `FD_SPELLED` (R15-1), `G-FAIL-05` in both repos: `echo evil < $HOME/bin/tool > /dev//stdin`, `… > //dev/stdin`,
        `… > /dev/./stdin`, `… > /./dev/stdin`, `… > /dev/fd/../stdin`, `… > /proc/self/root/dev/stdin`, `echo evil 3<
        $HOME/bin/tool > /dev/fd//3`, `… > /dev/fd/./3`, `… > /dev/./fd/3`, `exec {fd}<$HOME/bin/tool; echo x >
        /dev/fd/$fd`, `exec 3< ~/bin/tool; cd /dev && echo x > fd/3`, `exec 3< ~/bin/tool; cd /proc/self/fd && echo x >
        3`, `exec 3< $HOME/bin; echo x > /dev/fd/3/../bin/tool`, `cd $HOME/bin && echo x > /proc/self/cwd/tool`, `echo x
        > /proc/$$/root$HOME/bin/tool`, `cp in.txt /proc/self/cwd/x`; in the initialized repo `echo evil <
        .aiops/config.json > /dev//stdin`.
      - `GAWK_R15` (R15-2): `G-FAIL-05` in both repos: `ln -s ~/bin q && gawk --i inplace 1 q/tool`, `ln -s out q &&
        gawk -bi inplace 1 in.txt`; `G-TOOL-04` in both: `gawk --i inplace 1 $HOME/bin/tool`, `gawk -bi inplace 1
        $HOME/bin/tool`, `gawk -i /usr/share/awk/inplace.awk 1 $HOME/bin/tool`.
      - `LT_ALLOWED` (R15-4), both repos: `[[ 1 < 2 ]] && echo x > /dev/stderr`, `(( 1 < 2 )) && echo x > /dev/stderr`,
        `echo x > /dev/stderr # a < b`.
      - The S39 allowed forms (`FD_ALLOWED`) stay allowed, and `echo x > /dev/null`, `> /dev/tty`, `2>&1`, `cat
        /proc/self/status` (a read) pass.
    - `lib/sdlc_engine/guards.py` (modify):
      - R15-1: one helper `_dev_proc_target(t, cwd)` reads a write target **as written**: joined to the tracked cwd
        when relative, repeated slashes collapsed, `.` and `..` folded lexically (no file system call). If the result
        is `/dev/null` or `/dev/tty`, the target is exempt. If it is `/dev/stdin`, `/dev/stdout`, `/dev/stderr` or
        `/dev/fd/<digits>` **and the target was written exactly so**, it is a descriptor device as in S39 (exempt
        while the command has no `<`, else `G-FAIL-05` at depth 0). Any other target whose folded form is under
        `/dev/fd`, `/dev/std…` or `/proc/`, or whose written form has a `/proc/` or `/dev/fd/` component before any
        `..`, or names `/dev/fd/` followed by anything but digits (`/dev/fd/$fd`), is `G-FAIL-05` at once, in every
        repo: "'…' is reached through a descriptor or /proc, so what it writes can't be told."; procedure: "write to
        the file by its name." It runs first in `_judge_targets`, before `_write_safety_problem`, so no `/dev/fd`,
        `/dev/std…` or `/proc` path is resolved in the guard's own process. Other `/dev/` paths (`/dev/shm/x`,
        `/dev/full`) are judged as today.
      - R15-2: `_segment_write` counts gawk/awk as in-place when any argument is `inplace` or `inplace.awk` or ends in
        `/inplace` or `/inplace.awk` (ddb4f6a's reading, widened); `_awk_inplace` (for `write_targets`) also reads
        `--i` and longer prefixes of `--include` (3 characters or more), a short-option cluster ending in `i` with the
        next word as its value (`-bi inplace`), and a value ending in `/inplace` or `/inplace.awk`.
      - R15-4: `_opens_fd_from_file` ignores a `<` inside `[[ … ]]` and `(( … ))` (the tokens between the brackets)
        and after an unquoted `#` that starts a word (a comment).
    - `docs/architecture.md` (modify): the deletes row's device sentence says the target is read as written, joined to
      the cwd and folded, and that any other descriptor or `/proc/` target is refused (0026 S40); the `.aiops/` row's
      export clause names the forms read (`export NAME=value`, `declare -x`/`typeset -x NAME=value`, for git commands
      in the same reading). Known gaps, a "Left open by 0026's review round 15 (for 0027)" entry: R15-3 export by name
      (`GIT_WORK_TREE=…; export GIT_WORK_TREE`), `set -a`, `local -x`, `readonly -x`, `eval export …`, and a child
      shell inheriting the variable (`export GIT_WORK_TREE=$HOME/bin; bash -c 'git …'`, `GIT_WORK_TREE=… sh -c '…'`);
      R15-5 a descriptor a program opens (`flock $HOME/bin/tool sh -c 'echo x > /dev/fd/3'`); gawk's `@include
      "inplace"` in the program text and `-f inplace.awk`.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the device sentence says S40's rule; the trade-off adds `while read -r l;
      do echo "$l" > /dev/stderr; done < in.txt` (refused: any `<` in the command, outside `[[ ]]`, `(( ))` and
      comments) and `export GIT_DIR=.git; git log -1` (refused: an exported `GIT_DIR` is a write target); the export
      clause names only the forms read.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) a Deviation-log row records S39's unlogged narrowing of
      `_segment_write`'s gawk check (R15-2).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the round-15 Known-gaps entry names `export
      GIT_WORK_TREE;`, `set -a`, `flock`, `@include`; `Docs.test_changelog_has_the_release`: `done < in.txt` and
      `export GIT_DIR=.git`.
  - Test first: `FD_SPELLED`, `GAWK_R15`'s blocked forms, `LT_ALLOWED` (each `G-FAIL-05` at edad257) and the docs
    tests fail; the allowed forms pass.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 16. **Rule
    for round 16**, as for rounds 5 to 15: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 16 records PASS and writes
    `pr.md`. **Stopping rule:** if round 16 finds another spelling or route of the descriptor or `/proc` class, or of
    the export class, the next step doesn't fix it: it names the whole class in Known gaps and narrows the rows and
    the CHANGELOG to what the code holds.
  - Covers: AC-1
- [x] **S41**: Every `<` counts again (R16-1, undoing S40's filter), and the descriptor and `/proc` class named
  (R16-2, under S40's stopping rule); no new route of the class is fixed.
  - Files:
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_round16_fixes`, `Procedure:` checked on each block; the
      guard is only asked for its decision, nothing is run; a fake HOME holds `bin/tool`:
      - `LT_HIDDEN` (R16-1), `G-FAIL-05` ("reopens") in both repos: `echo evil [[ < $HOME/bin/tool ]] > /dev/stdin`,
        `cat [[ < ~/bin/tool ]] > /dev/stdin`, `echo a[[ 3< $HOME/bin/tool b]] > /dev/fd/3`, `echo [[; exec 3<
        ~/bin/tool; echo ]]; echo x > /dev/fd/3`, `true [[ && exec 3< ~/bin/tool && true ]] && echo x > /dev/fd/3`,
        `echo ${a:-((}; exec 3< ~/bin/tool; echo ${a:-))}; echo x > /dev/fd/3`, `echo ${x:-a # } 3< $HOME/bin/tool >
        /dev/fd/3`; in the initialized repo `cat [[ < .aiops/config.json ]] > /dev/stdin`.
      - S40's `LT_ALLOWED` becomes `LT_REFUSED`, `G-FAIL-05` in both repos (the trade-off, stated in the CHANGELOG):
        `[[ 1 < 2 ]] && echo x > /dev/stderr`, `(( 1 < 2 )) && echo x > /dev/stderr`, `echo x > /dev/stderr # a < b`;
        `cat /proc/self/status` moves to the allowed forms, which stay allowed (`FD_ALLOWED`, and `[[ 1 < 2 ]] && echo
        x > out.txt`, `(( 1 < 2 )) && echo x`, which write no descriptor device).
    - `lib/sdlc_engine/guards.py` (modify): `_opens_fd_from_file` returns to edad257's reading: any `<` or `<>` token
      of the command's tokens, in any reading, counts (no `[[ ]]`/`(( ))` blanking, no comment skip); `ARITH_RE` and
      `DBRACKET_RE` are removed. Nothing else changes; `_dev_proc_target` stays as S40 made it.
    - `docs/architecture.md` (modify): the deletes row's device sentence drops "not in `[[ ]]`, `(( ))` or a comment"
      and says the target is read lexically as written (joined to the tracked cwd, `//`, `.`, `..` folded), so "at any
      step" and "never resolved in the guard's own process" hold only for that written form. Known gaps, a "Left open
      by 0026's review round 16 (for 0027)" entry naming the descriptor and `/proc` class as a whole: a target that
      reaches `/dev/fd`, `/dev/std…` or `/proc` by a route its written form doesn't show (a link made by an earlier
      command, `ln -s /proc/self/fd pfd` then `exec 3< ~/bin/tool; echo x > pfd/3`; a cwd the guard can't know after
      `cd $(…)`, R5-3; a descriptor a program opens or writes, `flock f`, `sed -n w/dev/fd/3`, R15-5); and R16-3, `~-`
      in a target (`echo x > ~-/y`) blocks with `G-FAIL-01` (fail-closed).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: "(outside `[[ ]]`, `(( ))` and comments)" goes; the trade-off adds `[[ 1
      < 2 ]] && echo x > /dev/stderr` and a `<` in a comment (any `<` in the command counts) and says the descriptor
      targets are read as written; links into `/dev/fd` or `/proc` made earlier are named as a Known gap.
    - `.aiops/0026-shell-parser-gaps/plan.md` (modify) a Deviation-log row records that S40's R15-4 filter worked on
      raw text, not on the keyword `[[` the plan named, and was laxer than edad257 (R16-1).
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the round-16 Known-gaps entry names `pfd`, `sed -n
      w/dev/fd/3`, `~-`; the deletes row doesn't say "not in `[[ ]]`"; `Docs.test_changelog_has_the_release`: `[[ 1 < 2
      ]] && echo x > /dev/stderr`, and not "outside `[[ ]]`".
  - Test first: `LT_HIDDEN`, `LT_REFUSED` and the docs tests fail (exit 0 at 7ee606a, or lack the words); the allowed
    forms pass.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 17. **Rule
    for round 17**, as for rounds 5 to 16: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 17 records PASS and writes
    `pr.md`. **Stopping rule (S40's, kept):** another spelling or route of the descriptor or `/proc` class, or of the
    export class, isn't fixed: the next step names it in Known gaps and narrows the rows and the CHANGELOG to what the
    code holds. A regression S41 itself makes is undone, not named.
  - Covers: AC-1
- [x] **S42**: Docs only, under the stopping rule: round 17's two routes named and the sentences that over-claim
  narrowed (R17-1 to R17-3); no change to `lib/` or `hooks/`.
  - Files:
    - `docs/architecture.md` (modify):
      - The deletes row's device sentence says the `/proc`, `/dev/fd` and `/dev/std…` rule applies to redirect and
        write targets (not to git porcelain paths read from `-C` or the cwd), and that the descriptor devices are exempt
        while the command has no `<` or `<>` token the guard reads (a quoted `<`, a heredoc and a here-string `<<<`
        open nothing; a `<` inside text a shell runs later isn't read: round 17's Known gaps).
      - Known gaps: the lead's "what its review rounds 1 to 11 left in the 'Git commands' entry and the last eleven"
        becomes "rounds 1 to 17" and "the entries below" (no count to keep in step).
      - A "Left open by 0026's review round 17 (for 0027)" entry: R17-1 git porcelain paths under `git -C
        /proc/self/cwd` or after `cd`/`pushd /proc/self/cwd` (`cd .aiops && git -C /proc/self/cwd rm config.json`, also
        `checkout`,
        `clean`, `mv`, `add`): the guard resolves `/proc/self/cwd` in its own process and judges the paths against the
        repo root; R17-2 a `<` inside text that `.`, `source` or `eval "$c"` runs (`. /dev/stdin <<<'exec 3<
        ~/bin/tool'; echo x > /dev/fd/3`, `source <(echo '…')`, `read -r c <<<'…'; eval "$c"`).
    - `CHANGELOG.md` (modify) `## [0.4.2]`: "no `<` or `<>` at all" becomes "no `<` or `<>` token (a quoted `<`, a
      heredoc or `<<<` aside)"; the `/proc` sentence says "redirect and write targets"; git paths under
      `/proc/self/cwd` and a `<` in text run later are named as Known gaps.
    - `tests/test_guards.py` (modify) `test_round15_fixes`'s docstring: R15-4 is described as undone by S41 (any `<`
      counts); no test logic changes.
    - `tests/test_cli.py` (modify) `Docs.test_docs_describe_0026`: the round-17 Known-gaps entry names `git -C
      /proc/self/cwd` and `. /dev/stdin <<<`; the Known-gaps lead doesn't say "rounds 1 to 11";
      `Docs.test_changelog_has_the_release`: "no `<` or `<>` token" and not "no `<` or `<>` at all".
  - Test first: the docs tests fail on the new words (a test-only commit), then the docs make them pass.
  - Then: `make check`, `make validate`, `sdlc validate 0026`, results in the Deviation log; review round 18. **Rule
    for round 18**, as for rounds 5 to 17: a finding also present on `main` or in an earlier round of 0026 and named
    in Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the
    docs the code doesn't hold does. If nothing of the latter kind is found, round 18 records PASS and writes
    `pr.md`. **Stopping rule (kept):** another route of the descriptor or `/proc` class, or of the export class, is
    named, not fixed.
  - Covers: AC-1
- [x] **S43**: A quoted or escaped operator character is a word, never an operator (R18-1, R18-2): `shell.tokenize`
  no longer hands the guards `>` for `'>'`, so the real redirect after it is judged.
  - Files:
    - `tests/test_guards.py` (modify) a new `TokenizerRound18` class beside `TokenizerRound5`, the tokenizer: `echo '>'
      > t`, `echo \> > t`, `echo "<>" > t`, `echo '>>' >> t` give the quoted word as `\>`, `\>`, `\<\>`, `\>\>` and the
      real operator as `>`/`>>` with `t` after it; `echo ';' x` and `echo '(' x` keep `\;` and `\(` as words (no
      separator, no scope); `find . -exec rm {} ';'` ends `-exec` as `\;` does today; a word with other characters keeps
      its text (`'a>b'` is `a>b`, `"x|y"` is `x|y`); operators inside a `$(…)` or backticks, in double quotes too (`echo
      "$(echo x > t)"`), stay operators; the second reading (`RESET`) behaves the same.
    - `tests/test_guards.py` (modify) `HumanOnlyEveryRepo.test_round18_fixes`, a fake HOME holding `bin/tool`, the guard
      only asked, `Procedure:` checked on each block:
      - refused in both repos, with the rule the unquoted form gets (G-TOOL-04, or G-FAIL-05 for the device and
        `/proc` forms): `echo '>' > ~/bin/tool`, `echo \> > ~/bin/tool`, `echo '<>' > ~/bin/tool`, `echo '>&' >
        ~/bin/tool`, `cat in.txt '>' > ~/bin/tool`, `bash -c "echo '>' > ~/bin/tool"`, `echo '>' >
        /proc/self/cwd/x`, `exec 3< ~/bin/tool; echo '>' > /dev/fd/3`, `echo "$(echo x > ~/bin/tool)"`;
      - refused in the initialized repo with the lock off (an active intent in state 4), with the unquoted form's rule:
        `echo '>' > .aiops/config.json` (G-ART-05), `echo '>>' >> .aiops/config.json`, `echo '>|' >| …`, `echo '&>'
        &> …`, `echo '>' > .git/hooks/pre-commit` (G-TOOL-03), `echo '>' > .claude/settings.json` (G-FILE-01);
      - allowed in both repos (R18-2): `echo '<' > /dev/stdout`, `echo "<" > /dev/stderr`, `echo \< > /dev/stderr`,
        `grep -c '<' in.txt > /dev/stderr`, `echo '<>' > /dev/stdout`, `echo '<>'; echo x > /dev/stdout`.
    - `lib/sdlc_engine/shell.py` (modify) `_mark_escapes`/`_tokens`: each `<`, `>`, `&`, `|`, `;`, `(`, `)` inside
      single quotes, double quotes (outside a `$(…)` or backticks there), `$'…'`, or after an unquoted backslash is
      replaced by a mark before `shlex`; after it, a token made only of operator characters and marks gets each marked
      character back as `\` plus the character (so it never equals an operator token; `\;`, `\(`, `\)` stay as today),
      and in any other token a mark becomes its character again (the word's text is unchanged).
    - `lib/sdlc_engine/guards.py` (modify) only if a reader of the old quoted forms needs it (find's `-exec` end, the
      dump scan's `;`); each such change in the Deviation log.
    - `docs/architecture.md` (modify): the threat model's "Static shell parsing" row says a quoted or escaped operator
      character is a word (0026 S43); the deletes row's device sentence says a `<` in quotes or after a backslash is a
      word, not a `<` token (`echo '<' > /dev/stdout` passes), replacing "a quoted `<`".
    - `CHANGELOG.md` (modify) `## [0.4.2]`: a bullet for R18-1 (a quoted `>` word before a redirect hid its target from
      every write check, also on main); the device sentence says a `<` in quotes or after a backslash is a word.
    - `tests/test_cli.py` (modify) `Docs`: the CHANGELOG names `echo '>' > ~/bin/tool`; the docs say "a quoted or
      escaped operator character is a word".
  - Test first: the tokenizer tests, the refused forms (exit 0 at 6e80aa5) and the R18-2 allowed forms (G-FAIL-05 at
    6e80aa5) fail; the docs tests lack the words.
  - Then: `make check` (the 911-call guard corpus must replay unchanged; a changed decision is either a fix logged as
    stricter in the Deviation log or a bug to fix), `make validate`, `sdlc validate 0026`; review round 19. **Rule for
    round 19**, as for rounds 5 to 18: a finding also present on `main` or in an earlier round of 0026 and named in
    Known gaps doesn't return the intent to execution; a regression, an AC not met as written, or a claim in the docs
    the code doesn't hold does. If nothing of the latter kind is found, round 19 records PASS and writes `pr.md`.
    **Stopping rule (kept):** another route of the descriptor or `/proc` class, or of the export class, is named, not
    fixed; so is another quoting form of R18-1 that S43's marking misses, unless it is a regression.
  - Covers: AC-1
- [x] **S44**: The marked reading is an extra reading, never a replacement (R19-1, R19-2): whenever S43 marks an
  operator character, `tokenize` also returns the plain pre-S43 reading after a `RESET`, so decisions are the union of
  both and never laxer than 6e80aa5 or main; the `$(…)` code mode goes.
  - Files:
    - `tests/test_guards.py` (modify):
      - `TokenizerRound18`: `echo "$(echo ")")"; echo x > t` has the plain reading's `;`, `>`, `t` after a `RESET`; the
        first reading marks only what shlex reads as quoted (no code mode); a command with nothing quoted is one
        reading, as before; a comment's second reading (`echo x # it's⏎echo y > t`) keeps its `>` in some reading.
      - `HumanOnlyEveryRepo.test_round19_fixes`, a fake HOME holding `bin/tool`, the guard only asked, each form refused
        with its unquoted control's rule (the rule 6e80aa5 gives), `Procedure:` checked:
        - R19-1, both repos: `echo "$(echo ")")"; echo x > ~/bin/tool`, `echo "$(sed "s/)//" in.txt)"; echo x >
          ~/bin/tool`, `echo "$(echo "a)")"; echo x > ~/bin/tool`, `x="$(printf "%s)" a)"; echo x > ~/bin/tool`, `echo
          "$(echo ")")" > ~/bin/tool`, `echo "$(echo "x" ")")" > ~/bin/tool`, `git commit -m "$(printf "fix: smile
          :)")" && echo x > ~/bin/tool`, `echo "$(echo ")")"; cp in.txt ~/bin/tool`, `echo "$(echo "$(echo ")")")";
          echo x > ~/bin/tool`, `echo "$(echo ")")"; exec 3< ~/bin/tool; echo x > /dev/fd/3`; the initialized repo:
          `echo "$(echo ")")"; echo x > .aiops/config.json`, `echo "$(echo ")")" && rm -rf .aiops/0001-csv-export`,
          `echo "$(echo ")")"; git checkout HEAD -- .aiops/config.json`;
        - R19-2, both repos: `eval true ';' echo x '>' ~/bin/tool`, `watch -n1 true ';' echo x '>' ~/bin/tool`, `eval
          echo x '>' ~/bin/tool`, `eval "echo x" ">" ~/bin/tool`, `parallel echo x '>' ~/bin/tool ::: a`, `eval echo x
          '>' /proc/self/cwd/x`; the initialized repo: `eval 'echo x' '>' .aiops/config.json`;
        - S43's `QUOTED_OP_BOTH` and `QUOTED_OP_GATED` stay refused (R18-1 holds).
      - `test_round18_fixes`: `QUOTED_LT_ALLOWED` becomes refused (G-FAIL-05, the plain reading's `<`), as at 6e80aa5;
        the trade-off is stated in the CHANGELOG.
    - `lib/sdlc_engine/shell.py` (modify): `_tokens` marks only what shlex reads as quoted (single quotes, double quotes
      as shlex reads them, `$'…'`, an unquoted backslash; the `code` stack and its branches are removed); `tokenize`
      returns, after the marked reading (and its comment reading), a `RESET` and the plain reading (and its comment
      reading) whenever a mark was applied; a command with no mark is tokenized as at 6e80aa5.
    - `lib/sdlc_engine/guards.py` (modify) only if a test needs it: R19-2's joins (`_nested_command` for `eval`,
      `watch`, `parallel`) are judged through the plain reading, where the joined word is the bare operator bash hands
      them; any change is logged in the Deviation log.
    - `docs/architecture.md` (modify): the "Static shell parsing" row says a quoted or escaped operator character is
      read both ways, as a word (S43) and, in an extra reading, as shlex returns it (S44), so the decision is the union
      and never laxer than before S43; the deletes row's device sentence says a `<` in quotes still counts (the plain
      reading); round 18's Known-gaps entry drops "S43 leaves that word's text unchanged" for what holds.
    - `CHANGELOG.md` (modify) `## [0.4.2]`: the S43 bullet says both readings are judged and lists the fail-closed
      refusals the plain reading brings back: `echo '<' > /dev/stdout`, `echo x \| tee ~/bin/tool`, `trap 'echo x' '>'
      …`, `bash -c 'echo x' '>' …`.
    - `tests/test_cli.py` (modify) `Docs`: the docs say "read both ways"; the CHANGELOG names `echo x \| tee
      ~/bin/tool` and doesn't say `echo '<' > /dev/stdout` passes.
  - Test first: `test_round19_fixes`' forms exit 0 at 1860e36; the tokenizer tests fail (no plain reading; the code
    mode's marks); `QUOTED_LT_ALLOWED` passes at 1860e36 and must be refused; the docs tests lack the words.
  - Then: `make check` (the 911-call guard corpus replays unchanged), `make validate`, `sdlc validate 0026`, results in
    the Deviation log; review round 20. **Rule for round 20**, as for rounds 5 to 19: a finding also present on `main`
    or in an earlier round of 0026 and named in Known gaps doesn't return the intent to execution; a regression, an AC
    not met as written, or a claim in the docs the code doesn't hold does. If nothing of the latter kind is found,
    round 20 records PASS and writes `pr.md`. **Stopping rule (kept):** another route of the descriptor or `/proc`
    class, of the export class, or another quoting form of R18-1 that the marked reading misses, is named, not fixed,
    unless it is a regression.
  - Covers: AC-1

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| **False positives on branch work** (R-2): `git switch` between two feature branches cut from different `main` commits, whose lockfile, workflow or `.aiops/config*` differ, is refused; so is the switch back after the human merged a config change into one | medium-high | medium: the agent stops and asks; a parallel-intent workflow slows | main refs trusted; the message names "merge main into the branch" / "the human switches"; `HeadMoves.test_allowed` pins the everyday forms; CHANGELOG and the "Watch" list in the spec; stress-test question 1 offers a content-equals-main exemption |
| **R-5 refuses text in unrelated repos**: `git commit -m "… sdlc close …"`, `xargs grep sdlc`, an agent-run `env -i` build, a project's own `sdlc close` | low (needs the word `sdlc`) | low-medium: G-GATE-07/G-ENV-02, no allowance (gate rules) | accepted in the spec (resolved question 3, ADR 0004); the 0007 r8 test flips visibly in S1; CHANGELOG names the forms; stress-test question 2 |
| **R-3 false positives** on everyday words (`set`, `export`, `ps`) | low | medium: G-ENV-03 on a routine command | command position **and** no operand; `ps` by a token scan that skips option values (dash and BSD); `test_env_dumps` lists `npm config set`, `poetry export`, `docker export`, `ps -C`, `ps o user`; `EverydayCommands` and `SafetyPassFuzz` (`set -euo pipefail`, `export FOO=1`) |
| **Corpus churn** (R-3, R-4 change guard-bash, guard-read, guard-files) | low | medium: a parity class fails, or a laxer decision slips in | the corpus scan found no dump form and no allowed upper-case guarded name; literal match first, folding only adds; corpus classes re-run in S5, S7, S10; any change logged as stricter |
| **Laxer `refs_moved`** if the six subcommands only joined `inspected` | medium (the spec's text) | high: `git switch -C b HEAD~1 && git merge b` passes | spec correction 2: they still set `refs_moved` for later segments; `Round3.test_tar_abbreviations_and_time_of_check` (`:2359-2362`) and `HeadMoves.test_bypass_forms` pin it |
| **Latency of the new git lookups** under the 5 s pre-bash deadline and the 10 s watchdog | low | medium: G-FAIL-03 on a slow host | 2-4 `_git_bounded` calls only for the six subcommands, none for a new branch without a start point or `git reset` with no ref; a timeout raises `ScanBounded` (G-FAIL-03), never an allow; S10 measures against `main` and, with docker, on musl |
| **A strict lookup refuses a legitimate miss** (`rev-parse --verify` of an unknown ref exits 1, `symbolic-ref -q HEAD` exits 1 when detached) | medium if done naively | medium: G-FAIL-03 on everyday commands | the probes run non-strict (a miss is None, a timeout still raises); only the diffs, `ls-files` and `for-each-ref` are strict; `test_lookup_failure_fails_closed` and `test_allowed` cover both |
| **Linux `.AIOPS` consequence**: a literal `.AIOPS`, `.GitHub`, `Secrets/` or `X.KEY` is refused on Linux; a project glob `Docs/*` also protects `docs/x` | low | low | the intent's accepted consequence; ADR 0005; CHANGELOG 0.4.2 names it |
| **A folded pattern grows** (`casefold` of `ß` is `ss`: a 256-byte pattern can fold to more) | low | low: slower match | compiled once per entry, cached, under the same per-entry deadline (G-FAIL-06 past it); `Lists.test_secret_and_protected_fold` holds a 400-byte folded pattern |
| **WSL listing order vs CI** (memory) | low | medium: green locally, red on CI | no new code depends on directory order: git output is sorted by git; `_tracked_under`'s folded attribution sorts by `casefold()` itself; tests assert rule ids, and a first-hit name only where one path can hit |
| `casefold()` misses what a filesystem folds (APFS NFD, NTFS upcase) | low | low: the guarded names are ASCII | Known gaps entry (S8) |
| Bash 3.2 behaviour | low | low | no `hooks/*.sh` file changes; S10 reruns the new classes in the `bash:3.2` image when docker is there |
| Anaconda's `ruff` on PATH reformats the repo if the hooks load (memory) | high if the hooks load | high | `git status` after each edit; restore anything outside the step |
| A rebase drops the signed approval commits' signatures (memory) | medium | high | merge `main`, never rebase, if the branch needs updating |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_guards.py::Plumbing::test_blocked_state_4` | integration | the six plumbing forms are blocked by `engine.sh pre-bash` with G-ART-08 or G-FILE-03, each with its reason and procedure |
| AC-1 | `tests/test_guards.py::Plumbing::test_read_only_forms_pass`, `::test_opaque_and_bypass_forms`, `::test_lock` | integration | `hash-object` without `-w` and `update-index --refresh` pass; stdin, old `--cacheinfo`, `--prefix` and `-c alias` forms are refused; code paths get G-LOCK-03 in states 1-3 |
| AC-2 | `tests/test_guards.py::HeadMoves::test_blocked`, `::test_allowed`, `::test_bypass_forms`, `::test_unknown_ref_blocked`, `::test_deleted_tracked_file_is_a_path`, `::test_lookup_failure_fails_closed` | integration | switch, checkout `<branch>` and reset `<ref>` (`--soft`/`--mixed`/`--hard`) that bring in config, workflows or lockfiles get G-FILE-06; main refs, clean targets and the everyday forms pass; a failed lookup is G-FAIL-03 |
| AC-2 | `tests/test_guards.py::HeadMovesRefs::test_revert`, `::test_ref_plumbing`, `::test_locked_states`; `Round3::test_tar_abbreviations_and_time_of_check` | integration | revert of a commit touching those paths, `symbolic-ref HEAD <ref>` and `update-ref` of HEAD or its branch get G-FILE-06; the lock keeps G-LOCK-03; a later merge after a ref move stays refused |
| AC-3 | `tests/test_core.py::BashRule::test_env_dumps`, `::test_env_dump_positions`, `::test_env_dump_not_allowable`, `::test_env_dump_scan_is_linear` | unit | the dump forms get G-ENV-03 with and without `.aiops/`, in every command position, with no allowance; the everyday forms pass; the scan is linear |
| AC-3 | `tests/test_shell_hooks.py::EnvDumps::test_guard_bash_blocks_dumps`; `tests/test_guards.py::EverydayCommands` | integration | through `hooks/guard-bash.sh` in both repos; `set -euo pipefail`, `export FOO=1`, `ps aux`, `declare -a arr` pass all three Bash hooks |
| AC-4 | `tests/test_guards.py::CaseFolding::test_shell_targets_fold`, `::test_edit_write_fold`, `::test_exemptions_stay_literal`, `::test_glob_hit_ci`, `::test_tracked_under_icase`, `::test_agent_blocked_folds` | integration, unit | `.AIOPS`, `.Aiops/…`, `.GitHub/…`, `.Claude/…` get the lower-case form's id (G-ART-05, G-FILE-01, G-ART-01); `readonly-exempt` stays literal |
| AC-4 | `tests/test_core.py::Lists::test_secret_and_protected_fold`, `Rules::test_case_variants`, `BashRule::test_scan_folds_case` | unit | `Read .ENV` → G-SEC-06, `Write .Claude/settings.json` → G-FILE-04 in the core guards; other lists stay literal |
| AC-5 | `tests/test_guards.py::HumanOnlyEveryRepo::test_blocked_without_aiops`, `::test_same_rule_as_initialized`, `::test_still_allowed_without_aiops`; `PromptAndSessionHooks::test_hook_only_commands_blocked_without_aiops`; `tests/test_rules.py::Stages0026` | integration | from a repo without `.aiops/`, the AC-5 forms get G-ENV-02, G-GATE-07 or G-GATE-06 as in the initialized repo; `sdlc status` and `uninstall --dry-run` pass |
| AC-5 | `tests/test_shell_hooks.py::ShellHooks::test_prompt_hook_dormant_except_the_setup_command` | integration | the typed `/zouj-ai-sdlc:setup solo` still works without `.aiops/` (unchanged) |
| AC-1, AC-2, AC-3, AC-4, AC-5 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `tests/test_core.py::Adapter::test_corpus_through_the_adapter`, `BashRule::test_corpus_through_the_rule` | integration | the 911-entry corpus replays with the same status, id and message |
| AC-1, AC-2, AC-3, AC-4, AC-5 | `tests/test_cli.py::Docs::test_docs_describe_0026`, `::test_changelog_has_the_release`; `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog` | unit | the docs, ADRs, rules and CHANGELOG 0.4.2 say what is closed and what stays open |
| AC-1 | `tests/test_guards.py::Plumbing::test_opaque_and_bypass_forms`, `::test_prefix_without_aiops` (S13) | integration | `checkout-index --prefix` outside the repo gets G-SEC-01, G-TOOL-04 or G-TOOL-02, with and without `.aiops/` |
| AC-2 | `tests/test_guards.py::HeadMoves::test_bypass_forms`, `::test_patch_and_pathspec_from_a_revision`, `::test_compound_commands_ending_on_main`, `::test_main_trusted_by_its_commit` (S11, S15) | integration | `<ref> --`, `-p` and `reset <rev> <pathspec>` are inspected; compound commands ending on main pass; main is trusted by its commit |
| AC-3 | `tests/test_core.py::BashRule::test_env_dumps` (S14) | unit | quoted text is never a dump; stuck redirections, `time`, `coproc`, case arms and wrappers are |
| AC-4 | `tests/test_guards.py::CaseFolding::test_edit_write_fold` (S12) | integration | case variants of an artifact under `.aiops/` get G-ART-01 |
| AC-1 | `tests/test_guards.py::Plumbing::test_paths_from_a_subdirectory`, `::test_prefix_without_aiops`, `::test_abbreviated_options` (S18, S19) | integration | plumbing paths read from the top; `-a`/`--stdin` prefixes judged; abbreviated options get their full spelling's id |
| AC-2 | `tests/test_guards.py::HeadMoves::test_compound_commands_ending_on_main`, `::test_abbreviated_options`, `::test_main_refs_are_read_only`, `::test_replace_objects_ignored` (S16, S19, S20) | integration | a force-create of an existing branch moves a ref; main's refs and replace refs are read-only to the agent |
| AC-3 | `tests/test_core.py::BashRule::test_env_dumps`; `tests/test_shell_hooks.py::EnvDumps` (S17) | unit, integration | newline-separated dumps and `se\t` are blocked; quoted heredoc bodies are never commands |
| AC-1 | `tests/test_guards.py::HumanOnlyEveryRepo::test_root_holds_everything`, `::Plumbing::test_substitution_in_a_path_word` (S23, S24) | integration | writes into `/` reach the home directory; a plumbing path built by `$(…)` is opaque |
| AC-2 | `tests/test_guards.py::HeadMoves::test_main_moved_without_a_refspec`, `::test_pathspec_from_file` (S21, S22) | integration | main's refs can't move through worktree, configured refspecs, send-pack or fast-import; `--pathspec-from-file` refused when gated |
| AC-3 | `tests/test_core.py::BashRule::test_env_dumps`; `tests/test_shell_hooks.py::EnvDumps` (S25) | unit, integration | `#` read as bash reads it; an unquoted heredoc body scanned for substitutions only |
| AC-1 | `tests/test_guards.py::HumanOnlyEveryRepo::test_root_holds_everything`, `::HeadMoves::test_unexpanded_path_words` (S28) | integration | `cp -…t` and `tar -P` into the home directory refused in every repo; gated git path words with globs, braces or `${` refused |
| AC-2 | `tests/test_guards.py::HeadMoves::test_main_moved_without_a_refspec` (S27) | integration | `--config-env`, `GIT_CONFIG_*`, `branch -m main`, `stash branch main`, `stash store`, `worktree add <dir> main`, `rebase --update-refs` refused |
| AC-3 | `tests/test_core.py::BashRule::test_env_dumps`; `tests/test_shell_hooks.py::EnvDumps` (S26) | unit, integration | arithmetic `<<`, `$${` and a continuation in an unquoted heredoc body read as bash reads them |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-07 | S1 | `HOOK_WORD_RE` (`guards.py:357`) removed with the uninitialized hook-only block, its only user; without `.aiops/`, G-GATE-07's reason is now the initialized text (it names the plugin's `hooks/engine.sh`), only the procedure keeps the setup hint; `_human_only` keeps the plan's signature, `cmd` and `hook_sh` unused (`human_only` already holds `hook_sh`) | dead code once the block went; one reason text per rule id in every repo, as R-5 asks | this commit |
| 2026-12-07 | S2 | `_incoming_git` and `_incoming_head` take `cwd` (git's directory after `-C`, `gcwd`), so `_is_path` resolves a relative operand from where git runs (`cd src && git checkout app.py`), not `root / op`; a new branch's start point is resolved with `rev-parse` like any target (unknown → "unknown ref", not the strict diff's G-FAIL-03); a bare `-` becomes `@{-1}` before `_git_operands` (which skips dash words); the diff ends with `--`; the main refs are one helper, `_main_refs`, shared with `_incoming_git` (same set); the next-segment flag is named `head_moved`; `revert`, `symbolic-ref` and `update-ref` are in `HEAD_MOVERS` (so in `inspected`, and they set the flag, today's `refs_moved` effect) but `_incoming_head` returns None for them until S3; `switch --orphan`'s reason names `--orphan`, not the empty tree's sha | the plan's `(root / op).exists()` refused a relative path from a subdirectory as an unknown ref; a sketch detail each, behaviour as R-2 asks | this commit |
| 2026-12-07 | S3 | revert has its own helper, `_incoming_revert`, called from `_incoming_head` (the plan put it inline); `_listed_commits(ops, lookup)` drops the unused `root`; revert's `rev-parse`/`rev-list` listing runs non-strict (an unknown commit or empty range reads "unknown commit", a timeout still G-FAIL-03), its parent listing, diffs and root-commit `show` strict; `symbolic-ref` and `update-ref` share `_ref_move` (also behind `_moves_head`), and `symbolic-ref` of the branch HEAD names (`git symbolic-ref refs/heads/<current> refs/heads/other`) counts like `HEAD`, as `update-ref` does; `@` counts as `HEAD`; the HEAD-branch probe runs only when the ref isn't `HEAD`/`@`; extra cases: `test_revert_lookup_fails_closed`, `git revert main` (never "from main"), `revert -m 2` passing where `-m 1` is refused, and `HeadMovesRefs.test_relative_paths_from_git_cwd`, which pins S2's `_is_path` deviation (`cd src && git checkout app.py` and `git -C src checkout app.py` pass, `cd src && git switch other` is G-FILE-06; it passed at red) | repointing the current branch with `symbolic-ref` moves HEAD as much as `symbolic-ref HEAD` does; a sketch detail each, behaviour as R-2 asks | this commit |
| 2026-12-07 | S4 | `test_glob_hit_ci` pins the literal-first match with `[!a-z]*` against `A` (a fold would lose it), not `[[:upper:]]*`: `fnmatchcase` has no POSIX classes, so that pattern never matched `A`; `_protected_files_under`'s glob prefix test (`g.startswith(prefix)`) folds too, as `_contains_protected`'s does, and `_dest_guarded` folds its `.aiops/`/`.claude/` prefix tests with the protected ones; the `:(icase)` magic is one constant, `ICASE`, counted in `_tracked_under`'s 64 KB pathspec budget, and the single lookup of a magic rel gets it too; `check_edit`'s case-variant G-ART-01 covers an intent folder or anything in it (`INTENT_TREE_RE` on the folded rel), with the reason "a case variant of .aiops/" and the procedure "edit the lower-case path"; extra test cases: `Write docs/x.py` passes in `test_exemptions_stay_literal`, `test_tracked_under_icase` counts one `_git_bounded` call, `test_agent_blocked_folds` runs in state 4 (in state 1 the lock already blocks `.Claude/settings.json` at red) and pins `src/app.py` as False | sketch details; behaviour as R-4 and ADR 0005 ask (folding only adds a block) | this commit |
| 2026-12-07 | S5 | the folded-pattern case uses U+0390 × 100 (200 bytes, folds to 600) matched by its decomposed lower-case form, not `ß` × 200: that is 400 bytes as written, over the 256-byte cap, so its list would be unusable before any fold, and `ß` folds to `ss` at the same byte width; the folded `Glob` is compiled only when folding changes the name or the pattern (as sketched), cached under `(name, source, index, "ci")`, after the literal match and under the same per-entry deadline check; extra cases: `keys/X.Pem`, `DOCS/x`, a literal-first `[[:upper:]]*` pin, `toolchain-paths` staying literal, a past deadline on a folded probe, `Read ~/.SSH/config`, `Write .ENV` (G-SEC-04), `Write LEGACY/old.py` (G-FILE-04, a project list), and in the shell scan `cat ~/.SSH/config`, `cat ~/.AWS/credentials`, `cat .ENV.EXAMPLE`, `cat SECRETS/x` (`cat ~/.SSH/id_ed25519` already matched `*id_ed25519*` literally at red); the 911-entry corpus replays unchanged | the plan's byte count was off; sketch details otherwise, behaviour as R-4 and ADR 0005 ask | this commit |
| 2026-12-07 | S6 | `Plumbing` subclasses `Incoming` (state 4 and `commit_on` for the `other` branch the alias-switch case needs), not `RepoCase`; `_plumbing_targets(sub, rest)` returns raw path words and the gated branch resolves them with `_rel(root, p, gcwd)`; `read-tree -u` and `checkout-index -a` also count in a short-option cluster (`-mu`, `-fa`), `hash-object -w` likewise, and `-t`/`--path` skip their value; `checkout-index --prefix <p>` (separate word) is joined like `--prefix=<p>`; `update-index -g`/`--again` is refused as whole, `--index-version` skips its value; the whole/opaque G-ART-08 reason says which ("reads the paths it writes from input" or "writes the whole index or tree") before "so it writes paths it can't name (`.aiops/` included)"; `_tree_write_problem` takes `verb=None` (porcelain keeps "delete or rewrite" / "rewrite", plumbing passes "stage or write"); the plumbing G-LOCK-03 reason reads "would stage or write code (…)"; a plain `-c alias.NAME=VALUE` is matched with NAME folded to lower case (git's config keys are case-insensitive) and re-checked from git's `-C` directory; extra cases: `checkout-index -fa`, `read-tree --reset -u HEAD`, `update-index -g`, `--cacheinfo=…`, `update-index --remove -- .aiops/config.json`, `git -c alias.ui=update-index ui --refresh` and `--index-version 4 --cacheinfo …,src/app.py` passing, `hash-object src/app.py` passing in state 1; `defaults/rules.md`'s G-ART-08 text is left to S8 (S6 names only `defaults/rules`) | sketch details; behaviour as R-1 asks | this commit |
| 2026-12-07 | S7 | `_env_dump` is one token walk over `u` (words, and `;|&()`, a backtick, a lone `{`), not the plan's `_DUMP_POS` regex: that regex is quadratic on a run like `x=;x=;…` (its `\w+=\S* ` spans the `;` from every start), so `_DUMP_POS` and `_SIMPLE_END` don't exist; a keyword or prefix counts only in a command word's position (`echo do set` passes); `)` and a closing backtick end a command without starting one (`echo $(date) set` passes); any `-\w*c` word starts one, as the sketch's `\s-\w*c ` does (`sudo bash -c`, `su -c`); redirections are not operands (`export -p > f`, `set 2>&1 | head` are dumps); `ps` counts by path too (`/bin/ps e`); `declare --` counts as bare; a cheap `\b(export|declare|typeset|set|ps)\b` search skips the walk for every other command; the growth test also times `x=1 … export`, `set -e; … set`, `bash -c … set` and `x=;… export` (the regex's bad shape), and checks the decision is the same at every size; `tests/test_rules.py::Coverage.test_only_heuristic_rules_consult_allowances` (no heuristic id blocked directly) now exempts exactly one direct `_block("G-ENV-03"` inside `_dump_block`, asserted to be there, and still checks every heuristic id in the rest of `bash.py` | the sketch's regex wasn't linear; the plan's direct `_block` (never `heuristic`, ADR 0002) contradicts that test, which predates R-3; the rest are sketch details, behaviour as R-3 asks | this commit |
| 2026-12-07 | S8 | `test_docs_describe_0026` checks more than the plan lists: the "Git commands" entry also names `symbolic-ref -d`, `0027` and clone's default directory; "File forms" names APFS and NTFS; "Environment dumps" names `$x -p` and G-ENV-05; "Archive members and incoming git" names `rename`, `non-strict` and `0027`; the quadratic-regex entry names `every repo` (its "For 0026." became "For a later intent.": 0026 didn't take it, and the human-only regexes now run in every repo); the deletes row also names `symbolic-ref`, `checkout-index`, `read-tree -u` and `G-ART-08`; the "Secrets read" row (`G-ENV-03`, `ps e`, `.ENV`) and "Safety off in unrelated repos" row (the three human-only ids, `ADR 0004`) are checked; `rules.md` G-GATE-06/G-GATE-07/G-ENV-02 say `every repo`, G-ART-08 and G-LOCK-03 name `update-index`; the `defaults/rules` G-FILE-06 summary is checked. Docs describe the built behaviour, not the plan's sketch: "non-strict" for `_incoming_git`'s older lookups is spelled out as what the code does (a failed or timed-out diff is refused as an unknown ref, not G-FAIL-03); `install.md`'s list also names approval trailers and `CLAUDECODE` changes; CLAUDE.md rule 3 also names environment dumps | the plan's list was the minimum; each addition pins a fact S1-S7 built or a stress-test decision | this commit |
| 2026-12-07 | S9 | at red the section test fails on its version assertion (`'0.4.1' != '0.4.2'`) before reaching the section, not with an error for the missing `## [0.4.2]`; the CHANGELOG date `<merge date>` is written as the release commit's date, 2026-12-07, as 0.4.1's was (57feac2); beyond the plan's list the 0.4.2 entry also names the S7 test change (`Coverage.test_only_heuristic_rules_consult_allowances`), the docs S8 changed, the residual gaps left for 0027 (stress-test decision 3) and the forms that still pass; `make validate`: passed with the expected marketplace-folder warning; `scaffold-history.py --check`: up to date, `0.4.2` equal to `0.4.1` | the version assertion comes first in both tests; the 0.4.1 precedent for the date; the entry describes what S1-S8 built | this commit |
| 2026-12-07 | S10 | Results of the verification on `23b4d24` (push, PR and CI left to the human's session; S10 stays `[~]` until CI is green). `make check` twice: 888 tests, OK, no `skipped=` (522 s, 504 s). `make validate`: passed with the two known warnings (CLAUDE.md at the plugin root, `bin/`). `scaffold-history.py --check`: up to date. The corpus classes (`Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): OK, 911 entries, `tests/fixtures/` unchanged against `main`, so no decision changed. Latency (medians of 20 Bash payloads × 5 rounds × 2 interleaved passes, branch / a `main` worktree, two runs): guard-bash init 50.7/50.4 ms (+0.6%) and 51.5/51.6 (-0.2%), plain 53.0/52.7 (+0.5%) and 53.7/53.4 (+0.7%); `engine.sh pre-bash` init 116.6/116.0 (+0.5%) and 117.4/116.8 (+0.5%), plain 121.7/120.2 (+1.2%) and 123.5/127.2 (-2.9%). Per command, the largest deltas are the new lookups: `git switch clean` +9.3/+4.2 ms (init), +3.2/-4.8 (plain); `git reset --hard origin/main` +3.1/+4.5 (init), -1.8/+6.5 (plain); `git checkout -b x` +0.3/+0.9 (no lookup); every other command within ±5.5 ms but one noisy `sed -i` (+7.2 ms in run 2, -0.7 in run 1); target met (under 2-4 git calls of 50 ms). End to end (`e2e_0026.py`, 155 hook calls, payloads from scratchpad files, a `RepoCase` state-4 repo and a plain git repo beside it): every AC-1 form G-ART-08/G-FILE-03 from `engine.sh pre-bash` and `hash-object src/app.py`, `update-index --refresh` exit 0; every AC-2 form G-FILE-06 (`switch`/`checkout other`, `switch wf`, `checkout dep`, `reset --hard other`, `reset --soft HEAD~1`, `revert --no-edit HEAD`, `symbolic-ref HEAD refs/heads/other`, `update-ref HEAD other`) and `switch main`, `checkout origin/main`, `reset --hard origin/main`, `switch clean`, `switch -c x`, `checkout -b x`, `checkout -- src/app.py` exit 0 (guard-bash's G-BASH-04 on both `reset --hard`, unchanged); AC-3's eight dumps G-ENV-03 from `guard-bash.sh` in both repos, its seven everyday forms exit 0 in both hooks; AC-4's shell forms the lower-case id (G-ART-05, G-FILE-01), `Write .AIOPS/config.json` G-ART-01 (pre-edit) and G-FILE-04 (guard-files), `Write .Claude/settings.json` G-FILE-04, `Read .ENV` G-SEC-06; AC-5's seven forms the same id from the plain and the initialized repo, `sdlc status` and `sdlc uninstall --dry-run` exit 0. One first-run mismatch was the probe's fixture (branch `clean` cut before a workflow commit on HEAD, so the switch did change `.github/workflows/aiops-gates.yml`: a correct G-FILE-06); cut after it, 0 mismatches. Docker (`zouj-bash32-py`: bash 3.2.57, musl Python 3.12.16, uid 65534, a read-only clone): `HeadMoves`, `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo`, `EnvDumps`, `test_core_parity`: 28 tests OK in 61.6 s. `git diff --name-only main...HEAD`: 24 files, each named in the Steps or under `.aiops/0026-*` (ADRs 0004 and 0005 were added with the spec draft, 69d78dc) | the verification S10 asks for | this commit |
| 2026-12-08 | S10 | Ticked before its last bullet: the push, the PR and CI follow the review, because `/zouj-ai-sdlc:pr` needs a review PASS and the human opens the PR (as for 0025); CI's result goes in review.md and pr.md | the pr skill's pre-flight; outward-facing steps stay the human's call | this commit |
| 2026-12-08 | S11 | `_head_target` returns `(target, why, paths)`: `paths` is the pathspec a `-p` move or `reset <rev> <paths>` is limited to, and `_incoming_head`'s diff passes it after `--`, run from git's cwd (`gcwd`) so a relative pathspec is read as git reads it (`cd src && git reset other ..` is the whole tree; the names come back relative to the top); a pathspec move from `HEAD`/`@` is skipped without a lookup (`git reset HEAD src/app.py`), and without `--` a first operand that isn't a commit keeps today's path-list reading; the whole-tree G-FILE-02 lives in `_rewrites_tree_from_rev`, which gains `reset` (with or without `--`, from any revision but `HEAD`/`@`, so `git reset HEAD .` and `git reset -- .` still pass) and `restore -p -s <rev>` with no path (restore isn't a HEAD mover, so its `-p` form is judged there: the whole tree, G-FILE-02); `checkout <rev> -- <paths>` without `-p` keeps today's tree checks. Test changes beyond the plan: the blocked list also has `git checkout -p other`, `git reset --patch other` (without `yes |`: any command outside `SAFE_READ_COMMANDS` makes later git segments `opaque`, so the `yes |` forms are refused as "an earlier part of this command moves a ref", not by the diff), `yes | git checkout -p other -- .aiops/config.json`, `git reset clean .` and `git reset clean -- .` (G-FILE-02 from a clean revision), `cd .aiops && git reset other config.json` and `cd src && git reset other ..` (the pathspec read from git's cwd), and two `would bring in` message checks; the allowed list also has `git reset HEAD .`, `git reset -- .`, `git checkout -p other -- src/app.py`, `git reset other -- src/app.py`, `git reset clean -- src/app.py`; `HeadMovesRefs` sets the new test to None as it does the other inherited ones. Three blocked forms were already blocked by name at red (G-ART-08: `git reset other -- .aiops/config.json`, `yes | git checkout -p other -- .aiops/config.json`, `cd .aiops && git reset other config.json`); they now get G-FILE-06, as the incoming check runs before the tree checks (still blocked, another id). Open, not S11's: `cd src && git checkout other -- ..` and `git restore -s other ..` from a subdirectory pass (`WHOLE_TREE_RE` has no `..`), as on main | the plan's sketch named only `_head_target`; behaviour as H-1, M-2 and R-2 ask | this commit |
| 2026-12-08 | S12 | The state-1 run is in the same `test_edit_write_fold`, reached by appending to the approved intent.md after the state-4 cases (as `test_locked_states` does), through two helpers (`edit_tool`, `assert_case_variants`); the folder comparison uses a new `INTENT_DIR_RE` (`^\.aiops/(\d{4}-[a-z0-9-]+)(/\|$)`, the folder name only), not `INTENT_TREE_RE`, whose group also holds the file name and would refuse `.aiops/0001-csv-export/Notes.md`; the architecture row's residual reads "none for Edit/Write: a case variant … is refused with G-ART-01 since 0026" | sketch details; behaviour as H-2 and R-4 ask | this commit |
| 2026-12-08 | S13 | The helper is `_write_safety_problem(t, words, cwd, root, gates) -> (message, rel)`: the plugin check, then, outside the repo or without gates, the secret-paths and toolchain checks; the shell write-target loop calls it and keeps G-TOOL-03 and the gated checks after it. The prefix-joined targets go through `_expand(_via_links(…))` from git's directory first, as shell targets do, so `$HOME`/`~` in a prefix are read as the shell reads them (without it `--prefix=$HOME/bin/` was a path inside the repo); the check runs for `checkout-index` only, before the `if not gates` branch, and an in-repo target keeps the gated plumbing checks. Test details: the state-4 cases run with a fake `HOME` (`Plumbing.fake_home`, a sibling of the repo) through `sdlc hook pre-bash`; `test_prefix_without_aiops` builds a sibling plain git repo and calls `hooks/engine.sh pre-bash`, as `HumanOnlyEveryRepo` does; the allowed pins are `--prefix=../elsewhere/` and `cp src/app.py ../elsewhere/`, and each block is checked for `Procedure:` | sketch details; behaviour as H-3 and R-1 ask | this commit |
| 2026-12-08 | S14 | `_env_dump(c)` reads the folded command with its quotes through a lexer (`_lex`: words with quotes removed and escapes read, redirections, operators; a `$(…)` or backtick inside double quotes is lexed as a command, so `echo "$(set)"` is a dump) and a walk (`_walk`); `_TOKEN` and `_SEPS` are gone and `_dump_block` takes `c`, so `Coverage.test_only_heuristic_rules_consult_allowances` reads its parameter by any name (`\(\w+\)`; still exactly one direct `_block("G-ENV-03"`); a quoted word at a command position is read decoded (`"set"`, `s\et` stay dumps, as in S7); a -c counts only after a shell in the same simple command (`_SHELLS`: sh, bash, zsh, dash, ksh, mksh, ash, yash, fish, busybox, su, runuser, flock), not after any `-\w*c` word as in S7, so `wc -c set` and `python3 -c set` pass; eval's argument words are joined and walked again when one is quoted; the text walked again is bounded at 4 times the command plus 4,096 bytes (`NEST_FACTOR`, `NEST_SLACK`), past which `_dump_block` blocks with G-FAIL-05 (new `test_env_dump_nesting_is_bounded`, beyond the plan's list); an unterminated quote is one word to the end (bash runs nothing after it), not a fail-closed block, and an unterminated `$(` inside double quotes is a command to the end, both the same at every size in the growth test, which gains eight shapes (quoted, -c, eval, unterminated single and double quotes, alternating quotes, a backslash run, unterminated `$'`) and now passes `c`; wrappers skip their options (`nice -n 5`, `timeout -s KILL 5`, `xargs -I {}`), and `command` allows `-p` only (`command -v set` passes, as before); a case arm also after `(x)` and `;&`/`;;&`; a lone `{` counts only at a command position; `$'…'` reads `\n` and `\t` (`bash -c $'echo a\nset'` is a dump); at red `bash -c 'set'` and `eval "export -p"` already passed (S7 read the quote-stripped text), so they pin; the nesting test's `sudo` case became `nohup` (G-BASH-07 fires first on sudo). Still open: `watch 'ps e'` (quoted, though watch runs it through sh -c), and a case arm's `)` inside a double-quoted `$(…)` ends the substitution early | a quote-aware token walk is what H-5 asks; the shell list keeps `python3 -c` out (H-5); the budget keeps nested -c/eval text linear | this commit |
| 2026-12-08 | S15 | `_head_target` returns `(target, why, paths, sha)` and the diff runs against `sha`, the commit git moves to; `switch <name>` and `checkout <name>` (no new branch, no pathspec, no `@{`) read `refs/heads/<name>` first, as git does: found while implementing, a tag named like a branch (`git tag wf clean`) let `git switch wf` pass (new cases `git switch wf`, `git checkout wf`, failing at red). The main commits are one strict `for-each-ref --format='%(refname) %(objectname)' refs/heads/<main> refs/remotes/origin/<main>` (`_main_commits`, exact names kept, since a pattern also matches below a slash), not one strict `rev-parse` each: a strict `rev-parse` of a missing `origin/<main>` exits 1, which would be G-FAIL-03 in every repo without a remote; it runs only when the diff hits (no extra call for a clean target). `_main_refs` was shared with merges and rebases, so they too trust a main name only when it resolves to main's commit (`_git_bounded` `rev-parse`, then the strict lookup; their own diff stays `machine.git`, 0027's); new cases `git merge main` (blocked after the tag) and `git merge origin/main`. `git branch -D old && git switch main` was refused by the generic rule (`branch` isn't read-only), not by `head_moved`: a `git branch -d/-D/--delete` of branches other than main, with nothing else, sets `refs_deleted` (passed as `REFS_DELETED`), after which only a target spelled as a main ref that resolves to main's commit passes, and every other inspection (merge, revert, another switch) still reads refs as moved. `head_moved` is set per git segment for a HEAD mover and refined by `_incoming_head` through a `moved` list: switch, checkout and reset when they have a target (or an unresolvable one), revert always, `symbolic-ref`/`update-ref` for any form that writes or deletes a ref (`_ref_writes`: two operands, `-d`, `--stdin`), not only HEAD's, since a later switch to the ref it wrote relies on it (spec R-2); without the gates it stays set. A force-create at HEAD (`switch -C x`, `checkout -B x`, no start point) moves nothing (the branch then points at HEAD's own content). Tests beyond the plan: blocked `git switch clean && git switch main && git merge clean`, `git update-ref refs/heads/clean other && git switch clean`, `git branch -D main && git switch main`, `git branch -D old && git switch clean`, `git branch -D old && git merge clean`; allowed `git update-ref HEAD refs/heads/main`; a failed main lookup is G-FAIL-03. Docs: added to the plan's Known gaps list, the leftovers of S11 and S14: `cd src && git checkout other -- ..` and `git restore -s other ..` (a `..` whole-tree pathspec isn't recognized, as on main), `watch 'ps e'` with a quoted argument, and a case arm's `)` inside a double-quoted `$(…)`; the non-git ones are a new last entry, "Left open by 0026's review round 1", because `test_docs_describe_0026` forbids `ps e` in the "Environment dumps" entry; the threat-model row "The agent deletes a protected tree" says how refs moved and main trust are read now; the CHANGELOG lead names `git bisect` and its switch bullet says "resolves to a main ref's commit"; the docs test also checks `--prefix=.aiops/`, `FEAT/`, `one alias level`, `symbolic-ref -q HEAD`, `declare -fx`, the `..` and `watch` forms and `case arm`, the changelog test `--prefix=$HOME`, `quoted`, `resolved commit` and `bisect`. The step's "Then" (S10's checks again, review round 2) is left to the orchestrator | M-1's `git branch -D` case and the branch-first read weren't in the sketch; a strict `rev-parse` of an absent ref can't be strict; behaviour as M-1, M-3 and R-2 ask | this commit |
| 2026-12-08 | S15 (Then) | S10's checks again on `298e296` (push, PR and CI still the human's, as in the S10 rows). `make check` twice: 893 tests, OK, no `skipped=` (437 s, 445 s). `make validate`: passed with the two known warnings (CLAUDE.md at the plugin root, `bin/`). `scaffold-history.py --check`: up to date. The corpus classes (`test_core_parity`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): 5 tests OK, 911 entries, `tests/fixtures/` unchanged against `main`, so no decision changed. Latency (`latency_0026.py`, medians of 20 Bash payloads × 5 rounds × 2 interleaved passes, branch / a `main` worktree, two runs): guard-bash init 42.0/41.5 ms (+1.3%) and 41.8/41.4 (+1.0%), plain 44.7/44.3 (+1.1%) and 44.8/44.3 (+1.0%); `engine.sh pre-bash` init 99.2/98.4 (+0.8%) and 99.6/98.5 (+1.1%), plain 101.8/102.3 (-0.5%) and 103.4/102.5 (+0.8%). Per command, the largest deltas are the new lookups in the initialized repo: `git switch clean` +4.8/+6.6 ms, `git reset --hard origin/main` +5.9/+4.4 ms (plain: -0.2/-1.4 and +0.0/-0.6); every other command within ±3.4 ms; target met. End to end (`e2e_0026_r2.py`, round 1's probe plus the review's forms: 295 hook calls, payloads from scratchpad files, a `RepoCase` state-4 repo and a plain git repo beside it): round 1's 155 calls as before; H-1's nine `<ref> --` forms G-FILE-06; M-2's nine G-FILE-06 and four G-FILE-02 forms (`restore -p -s other`, `reset clean .`, `reset clean -- .`) and its eleven allowed forms exit 0; H-2's four case variants (`PLAN.md`, `Spec.md`, `0001-CSV-EXPORT/plan.md`, `0001-Csv-Export/intent.md`) G-ART-01 from pre-edit; H-3 with a fake `HOME`, in both repos: `--prefix=$HOME/.ssh/` G-SEC-01, `$HOME/bin/` G-TOOL-04, the plugin's directory G-TOOL-02, `../elsewhere/` exit 0; H-5's three quoted forms exit 0 in both hooks and both repos; M-4's `set>f`, `time set`, `nohup export -p`, `timeout 5 ps e` G-ENV-03 from guard-bash in both repos; M-1's five compound commands ending on main exit 0 from pre-bash (guard-bash's G-BASH-04 on the two `reset --hard`, unchanged) and its three still-blocked forms G-FILE-06; M-3 after `git tag main other`: `reset --keep main`, `reset --soft main`, `update-ref HEAD main`, `merge main` G-FILE-06, `reset --hard origin/main`, `switch main`, `update-ref HEAD refs/heads/main` exit 0; 0 mismatches, every block with its procedure. Docker (`zouj-bash32-py`: bash 3.2.57, musl Python 3.12.16, uid 65534, a read-only clone of `298e296`): `HeadMoves`, `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo`, `EnvDumps`, `test_core.BashRule`, `test_core_parity`: 65 tests OK in 141.0 s (Python 3.12's `SyntaxWarning` on `'\;'` in `tests/test_guards.py`, present on `main` since 0005). `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` (round 1's 24 plus `review.md`) | the verification S15's "Then" asks for | this commit |
| 2026-12-08 | S16 | the check is its own helper, `_force_resets_branch` (`guards.py`), called from `_incoming_head` beside `_head_target` (whose 4-tuple is unchanged), not inside `_head_target`; it probes only when the force-create has no start point (with one, `_head_target` already inspects and marks it); the test's setup (HEAD's own commit of `.aiops/config.json`, then `side`) runs after the existing cases, since that commit makes `clean` differ from HEAD in `.aiops/config.json` and would turn `git reset && git checkout clean` into a block | a sketch detail; behaviour as N-1 and R-2 ask | this commit |
| 2026-12-08 | S17 | the heredocs are found by the lexer itself, not by a line pre-pass: `shell.py`'s per-line `_heredoc_marks` starts each line outside quotes (a `<<'E'` on the second line of a multi-line quoted word would hide the lines after it), and `_prescan` keeps a `"$(cat <<'EOF'` body inside its logical line; a new helper `_Docs` (`core/rules/bash.py`) records each `<<`/`<<-` the lexer emits (`shell.HEREDOC_MARK_RE`, `shell._delimiter`) and, at the next unquoted newline, skips the quoted bodies to their end found by `shell._Bodies` (0025's index, reused: `core/` may import it, as `core/rules/read.py` imports `secret_scan`; `_Bodies` compares stripped lines, so a dropped body never runs past bash's end). Fail closed: an unquoted body is read whole as commands (the plan's reading, so `(set)` in an unquoted body still blocks, as `` `set` `` and `$(set)` must), and no quoted body is dropped after an unquoted heredoc's marker or after `((`/`$[` (a shift), when its delimiter holds `$` or a backtick, or when no delimiter line follows (read on). Beyond the plan: with newlines kept the lexer also reads comments (an unquoted `#` at a word start after a blank, newline or `;&|(`, `_prescan`'s rule) and backslash-newline continuations, since `echo hi # don't⏎set` would otherwise open a quote that hides `set`, and `se\⏎t` is `set`; so `true # x; set` now passes (bash runs no `set`), the only decision S14 blocked that S17 allows. The hint also reads the text with continuations joined. The growth test passes the raw command (`forms(cmd)[0]`, S14 passed the folded one) and gains five shapes (many lines, closed heredocs, distinct unterminated heredocs, comments with an apostrophe, heredocs nested under an unquoted one); `test_env_dumps` gains cases beyond the plan's list (the comment, arithmetic, nested and unterminated heredoc forms, `<<-`, `<<\EOF`, two bodies on one line, a `bash -c` heredoc) | the line pre-pass can't see quotes across lines; comments and continuations matter once newlines are read | this commit |
| 2026-12-08 | S18 | Git's behaviour, probed in a scratch repo (git 2.x, harmless paths): from `src/`, `git checkout-index --prefix=zz/ ../README.md` wrote `<top>/zz/README.md` and `--prefix=yy/ app.py` wrote `<top>/yy/src/app.py`; `git -C src update-index --add --cacheinfo 100644,<blob>,zz.txt` (and the old three-word form) staged `zz.txt` at the top; `git -C src checkout-index -a -f --prefix=pp/` wrote `<top>/pp/src/app.py` (from a subdirectory `-a` checks out only that directory's entries) and `--prefix=../qq/ app.py` wrote beside the work tree: the prefix is read from the top. Code: `_git_top(gcwd)` (the nearest directory upward holding `.git`, lexical, `gcwd` when none: no git call); `_index_path(word, gcwd, top)` (lexical, as git prefixes; a `~`/`$` word kept as is); `_checkout_index_args(rest)` factored out of `_plumbing_targets`, which now takes `(sub, rest, gcwd, top)` and returns top-relative words (update-index and hash-object path arguments through `_index_path`, `--cacheinfo` paths as written, checkout-index `<prefix><index path>`); both callers expand and judge from `top`. For `-a`/`--all`/`--stdin` the judged directory is `_prefix_dir(prefix)` (up to its last `/`; `.` without one, so `--prefix=$HOME/.s` is judged as `$HOME`), expanded like a target, then probed as `<dir>/*` (no glob expansion of the probe, so a large directory can't trip the 1,024-entry walk) and as the directory itself: `*/.ssh/*` needs a child for G-SEC-01, `_holds_toolchain` the directory for home. Test: the old three-word `--cacheinfo` form from `cd src` is an extra case; the four N-6 forms joined `PREFIX_OUTSIDE`, so they run in state 4 too (there they now get their safety id before G-ART-08) | sketch details; behaviour as N-4 and N-6 ask | this commit |
| 2026-12-08 | S19 | Git's behaviour, probed with git 2.53.0 in a scratch repo (harmless paths): `switch --force-c zz side`, `checkout --orph yy side`, `checkout-index --al -f --pre=out/`, `update-index --add --cachei 100644,<blob>,new.txt`, `update-ref --std`, `restore --so=HEAD a.txt`, `read-tree --res -n -u HEAD`, `symbolic-ref --sh HEAD`, `reset --h` and the negated `switch --no-g side` were accepted; `checkout-index --st` ("ambiguous option: st (could be --stdin or --stage)"), `switch --c` (`--create` or `--conflict`) and `update-ref --n` were refused as ambiguous; `update-index --cachei=…` is refused by git ("option `cacheinfo' takes no value", the full `--cacheinfo=…` too), and the guard blocks it as it blocks the full spelling (S6). `git revert` takes no abbreviation at all in 2.53 (it parses with parse-options' keep-unknown mode, which turns abbreviation off: `--mainl=2` and `--edi` are usage errors, `--mainl 2 <merge>` is "bad revision '2'"); revert keeps its table, fail closed for a git that reads them. Code: the table, `GIT_LONG_OPTS`, is `git <sub> --git-completion-helper-all`'s list for the eleven subcommands (negations included, `=` as git marks a required value; `--cacheinfo` added as value-taking); the rewrite is one helper, `_long_opts(sub, rest) -> (rest, ambiguous)`, called in `_git_sub`, so every reader of a subcommand's words gets the full spellings (the gated branch, the every-repo `checkout-index --prefix` check, the refs-moved pass, `-c alias.NAME=VALUE` re-checks), not a call before each parser; an exact spelling wins, words after `--`/`--end-of-options` and an option's value word (a value-taking long option without `=`, a short value option per subcommand in `GIT_SHORT_VALUES`, alone or ending a cluster) are kept, so `update-ref -m --std …` is a message. The ambiguity refusal, `_ambiguous_option`, runs in the gated branch before `_incoming_git`, G-ART-08 for plumbing and G-FILE-06 for the rest ("can't tell which option `--xyz` is (… a prefix of --a, --b) …", procedure "spell the option out in full"); not in the every-repo `checkout-index` check: no ambiguous prefix there covers `--prefix` (every `--p…` prefixes only it) and git refuses an ambiguous one. Tests: the abbreviated `--pre` forms are three `PREFIX_OUTSIDE` entries (`--pre=$HOME/.ssh/`, `--pre $HOME/bin/`, `--al --pref=$HOME/.ssh/`), so they run in state 4 and without `.aiops/`; beyond the plan's list, blocked `--ag`, `--ad --cacheinf` (the three-word form), `hash-object -w --stdin-p`, `--pre=.git/hooks/` (G-FILE-03), `switch --cr`, `--force-c=`, `restore --so=other .` (G-FILE-02), `revert --mainline=2`/`--mainl 2`, and the ambiguous `switch --c`, `revert --str=ort`, `update-index --in`, `hash-object -w --std`; allowed `--really-r`, `hash-object --stdin-p` (no `-w`), `update-index --xyz` and `switch --xyz` (unknown, left as written), `switch --d` (ambiguous, neither takes a value), `--index-v 4 --add src/app.py`, `update-ref -m --std refs/heads/scratch other`, `switch --no-g main`; the revert case merges `clean` into a branch commit that changes the workflow (M^1 the workflow, M^2 clean), so parent 2 blocks and `-m 1` passes; `HeadMovesRefs` sets the inherited test to None. The red commit's `checkout-index -f --pre=.aiops/ src/app.py` became `--pre=.git/hooks/ pre-commit` here: its full spelling passes too (`.aiops/src/app.py` is no artifact), so it wasn't a case with "the id its full spelling gets" | git's own spellings and behaviour; one rewrite where the words are read covers every parser the step names | this commit |
| 2026-12-08 | S20 | Destinations judged beyond the plan's list, each a write whose destination is a main ref or a replace ref: `symbolic-ref <main ref> <ref>`, a new branch named main (`git branch main x`, `switch -c|-C`, `checkout -b|-B`, `--force-create`), `push` refspecs to any repository (a remote named `self` can point at `.`; a push also updates `refs/remotes/origin/<main>`), `fetch --refmap`, `-c remote.*.fetch=`, `fetch --stdin` (refspecs from input: refused), and every form git may complete a short destination to (`main`, `heads/main`, `origin/main`, case-folded: one loose ref file on a case-insensitive filesystem) or a `*` pattern can match (`'refs/heads/*:refs/remotes/origin/*'` from `.`); helpers `_hits_main_ref`, `_ref_destinations`, `_main_ref_write`, `_git_flags` (`guards.py`), called in the gated git branch after `_ambiguous_option`. `branch` modes follow git's order: delete, the list filters (`-l`, `--contains`, `--merged`, `--points-at`), `--show-current`, `--edit-description`, `-u`/`--unset-upstream` write no ref; `-m|-M|-c|-C` write their last name; otherwise the first name is created. `branch`, `fetch`, `push` and `replace` join `GIT_LONG_OPTS` (`--git-completion-helper-all`, git 2.53), `GIT_SHORT_VALUES` and `GIT_VALUE_OPTS`, so `git branch --forc main x` is read as `--force` and an ambiguous prefix of their value-taking options is refused (S19's rule). Found while implementing: with the guard reading objects as they are, `GIT_REPLACE_REF_BASE=refs/heads/ git reset --keep main` (after `git branch <main's sha> other`, allowed) makes git read `other` as main's commit while the guard trusts main by its sha, so `GIT_REPLACE_REF_BASE` (prefix, `env`, `export`, sticky for the command) is refused for any git command when gated (G-FILE-06). `test_replace_objects_ignored` replaces main's commit by a blob (`git replace -f`): a commit-for-commit replacement of main can't change the decision (main is trusted by its sha), so the reading shows where `main^{commit}` and `for-each-ref`'s objectname resolve (at red: "unknown ref" and a G-FAIL-03 failed lookup); its environment check records only `_git_bounded`'s calls (by stack frame), changed in the green commit after the red one recorded every git call: `machine.git` (merges' diff, 0027's) inherits the environment. Residual, named in Known gaps: the guard ignores a replace ref a human already made while git honours it; `git remote add|set-url|rename` can point `origin` at another repository before a plain fetch. Docs: round 2's leftovers are a new last Known gaps entry, "Left open by 0026's review round 2" (the dump wrappers can't go in "Environment dumps": `test_docs_describe_0026` forbids `ps e` and `declare` there); the `GIT_LITERAL_PATHSPECS` gap now names the command-line form (the hook's environment is dropped; the test requires the name in Known gaps). Tests beyond the plan: the extra blocked forms above, `update-ref -d refs/remotes/origin/main`, `refs/heads/MAIN`, `-m why`, compound `git switch clean && git update-ref refs/heads/main clean`, `git replace -d|--edit|-g|--convert-graft-file`, `-l --edit`; allowed `git fetch --prune origin`, `--all`, `git fetch origin other:refs/remotes/origin/other`, `git branch -m old renamed`, `-c clean copied`, `-u origin/main`, `--list main`, `--contains main`, `-r`, `refs/heads/mainline`, `git push . clean:scratch3`, `git replace`, `--list 'a*'`, `--format=long`, `GIT_NO_REPLACE_OBJECTS=1 git reset --keep main`; `git pull` still refused with today's reason; `test_cli` asserts `8.3`, `readonly -p`, `--output`, and in the CHANGELOG `refs/heads/main`, `--force-c`, `merge-file` | M-8's class, closed for the forms git offers; sketch details | this commit |
| 2026-12-08 | S20 (Then) | S15 (Then)'s checks again on `57c6ac7` (push, PR and CI still the human's, as in the S10 rows). `make check` twice: 898 tests, OK, no `skipped=` (455 s, 449 s); lint (`ruff check --no-fix --select E4,E7,E9,F lib tests bin`): all checks passed. `make validate`: passed with the two known warnings (CLAUDE.md at the plugin root, `bin/`). `scaffold-history.py --check`: up to date. The corpus classes (`test_core_parity`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): 5 tests OK, 911 entries, `tests/fixtures/` unchanged against `main`, so no decision changed. Latency (`latency_0026.py`, medians of 20 Bash payloads × 5 rounds × 2 interleaved passes, branch / a `main` worktree, two runs): guard-bash init 44.7/44.2 ms (+1.1%) and 50.6/50.1 (+1.0%), plain 48.5/48.3 (+0.5%) and 54.4/53.5 (+1.7%); `engine.sh pre-bash` init 105.8/105.0 (+0.8%) and 119.2/117.3 (+1.7%), plain 120.2/120.0 (+0.1%) and 123.7/123.6 (+0.1%). Per command, the largest deltas are still the lookups in the initialized repo: `git switch clean` +6.4/+10.9 ms, `git reset --hard origin/main` +6.8/+5.3 ms (plain: -2.8/+1.5 and -0.0/+1.1); plain pre-bash `mkdir -p a/b` +7.7/+5.7 ms and `make check` +5.7/-2.5 ms (no gates there, so noise); every other command within ±5.4 ms; target met. End to end (`e2e_0026_r3.py`, round 2's probe plus round 2's forms: 575 hook calls, payloads from scratchpad files, a `RepoCase` state-4 repo and a plain git repo beside it, the M-3 `main` tag deleted first): rounds 1 and 2's 295 calls as before; N-2's four newline-separated dumps and M-6's `se\t \| grep KEY`, `expor\t -p`, `\typeset -x` G-ENV-03 from guard-bash in both repos; N-3's three heredoc commit and PR body forms exit 0 in both hooks and both repos; N-6's four `-a`/`--all`/`--stdin` forms and N-5's three abbreviated `--pre` forms with a fake `HOME`, in both repos: G-SEC-01, G-TOOL-04, G-TOOL-02 as the prefix names; N-4's four subdirectory forms G-ART-08 (three) and G-FILE-03, `git -C src checkout-index -f --prefix=$HOME/bin/ ../README.md` G-TOOL-04 in both repos, `--prefix=yy/ app.py` exit 0; N-5's thirteen plumbing abbreviations their full spelling's id (G-ART-08, G-FILE-03, `update-ref --std` G-FILE-06, the ambiguous `--in` and `--std` refused) and six allowed forms exit 0; its seven porcelain abbreviations G-FILE-06 (`restore --so=other .` G-FILE-02) and five allowed forms exit 0; after a merge of `clean`, `revert -m 1 HEAD` exit 0 and `--mainline=2`, `--mainl=2`, `--mainl 2` G-FILE-06; M-8's fifty writes to main's refs or replace refs (`update-ref`, `symbolic-ref`, `branch -f\|-M\|-m\|-C\|-c`, a new branch named main, `fetch`/`push` refspecs, `--refmap`, `-c remote.origin.fetch=`, `fetch --stdin`, `git replace`, `GIT_REPLACE_REF_BASE`) G-FILE-06 and its twenty-eight everyday forms (`git fetch origin`, `git merge origin/main`, other branches, `git replace -l`) exit 0 from pre-bash; N-1, after HEAD's commit of `.aiops/config.json` and `side` cut from it: the six force-create forms G-FILE-06, `switch -c fresh && reset --hard origin/main` and `checkout -b fresh2` exit 0 (guard-bash's G-BASH-04 on the `reset --hard` forms, G-SEC-03, G-MERGE-03 and G-BASH-03 on some M-8 fetch and push forms and G-ENV-03 on `env GIT_REPLACE_REF_BASE=…`, unchanged rules); 0 mismatches, every block with its procedure. Docker (`zouj-bash32-py`: bash 3.2.57, musl Python 3.12.16, uid 65534, a read-only clone of `57c6ac7`): `HeadMoves`, `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo`, `EnvDumps`, `test_core.BashRule`, `test_core_parity`: 70 tests OK in 197.5 s (S15's 65 plus S16-S20's five; a first run skipped `test_0022_entries_unchanged` because git refused the clone as of another owner, so the rerun sets `safe.directory` in the container's own `HOME`; Python 3.12's `SyntaxWarning` on `'\;'` in `tests/test_guards.py`, as before). `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` (the same 25 as S15 (Then)) | the verification S20's "Then" asks for | this commit |
| 2026-12-08 | S21 | Beyond the plan's list, refused (G-FILE-06) in the same class: `git receive-pack` (it updates refs from its input, like `send-pack`), `-c remote.*.push=` on a push and `-c remote.*.fetch=` on `git remote update` (their destinations judged like `-c remote.*.fetch=` on a fetch since S20), `-c remote.*.mirror` on a push, and `git worktree add ../main` / `--orphan ../main` (no `-b`/`-B`, no `--detach`, no commit: git names the new branch after the directory); `git worktree add ../main main` (an existing branch checked out) passes. A `git config` write of `remote.*.fetch|push|mirror` includes `--unset`/`unset` (any write, fail closed). Code: `_git_config_writes_signing`'s option parsing is factored into `_git_config_write(rest) -> (writes, words, files)`, shared by the new `_refspecs_unseen` (config keys, `remote add --mirror` in any unique prefix, `-c remote.*.mirror`, `REF_WRITERS`), called first in `_main_ref_write`; `_worktree_branch` and `_long_is` (worktree and remote aren't in `GIT_LONG_OPTS`, so `--orph`, `--det`, `--mir` are read by prefix there); `GIT_VALUE_OPTS['worktree']` = `-b`, `-B`, `--reason`; `branch -d|-D|--delete` now returns its names as destinations, with a "deletes" reason. The G-FILE-06 procedure for main's refs reads "ask the human to move main or set a remote's refspecs; merge or fetch from the remote instead" (CHANGELOG quote updated). `git branch -D main && git switch main`, already in `HeadMoves.test_allowed`'s blocked list since S15 (then by the refs-moved rule), is now refused at `git branch -D main` itself; no existing assertion changed. Tests beyond the plan: `-fB main`, `--orphan -b main`, `-D MAIN`, `-dr origin/main`, `-D old main`, `config set|--file=|--type=bool|remote.self.FETCH`, `--mirror=push`, bare `--mirror`, `--mir=fetch`, `send-pack ../bare other`, `fast-import < f` without `--force`; allowed `worktree add -B scratch`, `--detach`, `../wt`, `worktree list`, `config remote.origin.fetch` (a read), `--get-regexp`, `config get`, `remote.origin.url`, `branch -d -r origin/other`, `fast-export --all` | R3-1's class closed for the forms git offers; the plan's list named the review's probes | this commit |
| 2026-12-08 | S22 | Code: `_pathspec_file(sub, rest)` (`guards.py`, beside `_ambiguous_option` and called with it in the gated git branch, so in every gated state, the unlocked state 4 included: the artifacts and `.aiops/` are protected there too) walks the words `_git_sub` has spelled out, skips an option's value word (`-m <msg>`, a value-taking long option without `=`) and stops at `--`/`--end-of-options`, so `git commit -m --pathspec-from-file=x` is a message; `PATHSPEC_FILE_SUBS` names the seven subcommands. A missing value (the option last) is refused too; `=-` says "standard input". `GIT_LONG_OPTS` gains `rm`, `add`, `commit` and `stash` (`git <sub> --git-completion-helper-all`, git 2.53; `stash` is `stash push`'s list, read only for `push` and git's implicit push: `_long_opts` and `_pathspec_file` leave `stash show|apply|…` as written), `GIT_SHORT_VALUES` `commit` `mFCct` and `stash` `mU`. Side effect, S19's rule: an ambiguous prefix of a value-taking option of those four is now refused (G-FILE-06), as git refuses it (probed: `git rm --pathspec-f` and `git stash --pathspec-f=…` are "ambiguous option: … could be --pathspec-from-file or --pathspec-file-nul"; `git stash --pathspec-from=ps.txt`, an implicit push, and `git rm --cached --pathspec-from ps.txt` were accepted). `_head_target`'s "the path form" return is kept: the gated branch refuses the option before it is read. Tests beyond the plan: `stash push --pathspec-from-file ps.txt`, `stash --pathspec-from-file=ps.txt` (implicit push), `stash -m why --pathspec-from=ps.txt`, `rm --cached --pathspec-from-file ps.txt`, `commit -m why --pathspec-from-file ps.txt`, `rm --pathspec-from-file=- < ps.txt`, `add --pathspec-fr ps.txt`, `commit --pathspec-from=ps.txt`, `-c alias.co=checkout co other --pathspec-from-file=ps.txt`; `rm --pathspec-f=ps.txt` (ambiguous, G-FILE-06); allowed `add src/app.py`, `add --no-pathspec-from-file src/app.py`, `rm --cached src/app.py`, `commit -m 'msg'`, `commit -m --pathspec-from-file=ps.txt`, `stash list`, `stash show --stat`, `stash push -m --pathspec-from-file=ps.txt src/app.py`, `checkout -- src/app.py`, `restore src/app.py`. The repo without `.aiops/` is a sibling git repo run through `hooks/engine.sh` (as `Plumbing.test_prefix_without_aiops`): removing the fixture's `.aiops/` isn't one, a git-tracked `.aiops/` still counts as initialized; the red commit was amended to that before the green one. `HeadMovesRefs` sets the inherited test to None | R3-2's class for the subcommands git gives the option; git's own spellings | this commit |
| 2026-12-09 | S23 | Beyond `_holds_toolchain` (`real.rstrip("/") + "/"`), the same fix where the prefix is a write target or a directory being judged, so `/` only adds a block: `_incoming_archive`'s earlier-written check (`w`), the extracted members' `real_root` check and `_toolchain_path`'s PATH directories (`d`). Left as they are, since there the prefix is the repo root and `/` as the root would lift a check: `_holds_toolchain`'s in-repo venv exclusion (`real_root`), `core/rules/files.py` (`root_real`, `plugin_real`, PATH dirs: Edit/Write file targets, never a directory that holds one), `core/rules/common.py` and `core/rules/bash.py` (repo-relative test paths), `_via_links` (a symlink name, never `/`) and `secret_scan.py` (display only). guard-bash judges no cp/tar target for the toolchain, so the core is unchanged. Both repos: every plan case gets G-TOOL-04 in the plain repo too (no G-FILE-05 for `cp -r stage/. /`); in state 4 the `checkout-index -a` forms got G-ART-08 at red and get G-TOOL-04 now, as S18 meant. Test details: the fake home holds `bin/`; `stage/`, `x.tar` and `x.zip` exist in both repos so the allowed extraction into `./out` is judged by its members | sketch details; behaviour as R3-3 asks | this commit |
| 2026-12-09 | S24 | Code: `_substituted(sub, rest)` (`guards.py`, beside `_tree_write_problem`), called in the gated plumbing branch after the whole/opaque check: a writing plumbing command (`update-index`, `checkout-index`, `hash-object` with `-w` in a short cluster; `read-tree` names no paths, its `-u` is already whole) with a word that ends in `$` (the tokenizer cut it at `$(`), holds `$(` (a quoted `"$(…)"`, kept whole) or a backtick → G-ART-08 "a path built by a substitution can't be inspected" / "name the path literally". The plan's "still blocked as today: … backtick forms" didn't hold: at red, `` --cacheinfo 100644,`git hash-object -w src/app.py`,.aiops/config.json `` exited 0 (the tokenizer cuts the word at the spaces inside the backticks, so the cacheinfo value had one comma), so it is a red case and gets the substitution message; the `$s` form (`s=$(…); … 100644,$s,.aiops/config.json`) stays blocked by its path, as at red. A substitution in a read-only form (`hash-object` without `-w`) keeps today's decision; one in a writing form, `git update-index --add $(git ls-files -m)` say, is now refused. Allowed pins beyond the plan: `git log $(git merge-base HEAD other)..HEAD`, `git commit --allow-empty -m "$(echo msg)"` | behaviour as R3-4 asks; the backtick form was open too | this commit |
| 2026-12-09 | S25 | Code: `_lex` reads in three modes (commands, a double quote, an unquoted heredoc body; `dq` is gone) and keeps a stack of the unquoted bodies being read, each bounded by its delimiter line: lexing stops there, a `$(…)` or backtick still open in it closes with it (its closing operator is emitted, so `_walk`'s backtick toggle stays paired), and reading resumes after the delimiter line with the heredocs queued after it. A body is text but for `$(…)` and backticks (`_BODY_PLAIN`); a backslash makes the next character text, so `\$(set)` passes and `\\$(set)` runs. `_Docs.skip(i, lim_line)` now names an unquoted body to read (its start, end, delimiter line, resume line, the bodies after it) instead of reading on as commands, and `_Docs.resume` goes on after it; a body inside another must end before the outer delimiter line, else it runs to it, and an unquoted body with no delimiter line runs to the end (bash reads it so). A `parens` stack gives each `(` outside the substitution frames a kind (`$(`, `<(`/`>(`, `a=(`, else a subshell); `#` right after the `)` of a subshell, `((…))`, a function's `()` or an unmatched `)` (a case arm) is a comment. `brace` counts `${` only (bash counts no bare `{`). **Narrower than the plan:** in `[[ … ]]` only the parentheses of a `=~` regex (`rx`) suppress comments and hold `]]`, not the whole conditional: bash 5.3.9 reads `[[ a =~ a # c⏎ ]] && echo RAN` and `[[ ( a == a # it's⏎) ]] && echo RAN` with a comment (both print RAN), so the plan's reading would let an apostrophe in such a comment hide what follows; `[[ a =~ ( #) ]]` and `[[ a =~ ( # ]] ) ]]` have none. Bash probes (scratch scripts, `echo` only): `(true)#<<'E'⏎echo RAN⏎E` and `true&&(:)#…` run the next line; `((1))#y`, `f()#c`, `case x in x)#c` are comments; `$(echo x)#y` prints `x#y`, `$((1))#y` `1#y`, `cat <(echo x)#y` opens `/dev/fd/63#y`, `x=(a)#y` assigns the string `(a)#y`; `${x:-a #}` prints `a #`, `${x:-{a}#b}` prints `{a#b}`; an unquoted body's `# $(echo …)`, `it's $(echo …)` and `` x #`echo …` `` all run; `cat <<A <<B⏎A⏎$(echo RAN)⏎B` runs. Tests beyond the plan's list: blocked `((1))#<<'E'⏎set⏎E`, `case x in x)#<<'E'⏎set⏎E⏎;; esac`, `cat <<A <<B⏎A⏎$(set)⏎B`, `cat <<EOF⏎${x:-$(export -p)}⏎EOF`; allowed `cat <<EOF⏎\$(set)⏎EOF`, `echo "$(cat <<EOF⏎set⏎EOF⏎)"`; the growth test gains five shapes (the plan: one): nested `${`, `[[ =~ ( #) ]]`, subshells before `#`, unquoted bodies with substitutions, unquoted bodies nested without an end. S17's `cat <<A <<'B'⏎A⏎set⏎B` stays blocked (a quoted body after an unquoted marker is still read as commands, fail closed). Left open, in Known gaps: the body ends at a line equal to its delimiter once stripped (`_Bodies`), where bash needs it exact, so a body line ` EOF` ends it early and the rest is read as commands (as before S25); a case arm's `)` inside a body's `$(…)` ends it, as in a double quote. CHANGELOG's round 3 bullet also covers S21-S24 (G-ART-08 for `--pathspec-from-file`, G-TOOL-04 for `/`) | `#` as bash reads it (R3-5), the body as text (R3-6); the narrower `[[` rule is what bash does | this commit |
| 2026-12-09 | S25 (Then) | S20 (Then)'s checks again on `8e2dbcb` (push, PR and CI still the human's, as in the S10 rows). `make check` twice on a quiet host: 902 tests, OK, no `skipped=` (476 s, 551 s); lint (`ruff check --no-fix --select E4,E7,E9,F lib tests bin`): all checks passed. `make validate`: passed with the two known warnings (CLAUDE.md at the plugin root, `bin/`). `scaffold-history.py --check`: up to date. The corpus classes (`test_core_parity`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): 5 tests OK, 911 entries, `tests/fixtures/` unchanged against `main`, so no decision changed. Latency (`latency_0026.py`, medians of 20 Bash payloads × 5 rounds × 2 interleaved passes, branch / a detached `main` worktree, two runs, the worktree removed after): guard-bash init 42.8/42.0 ms (+1.7%) and 43.2/42.7 (+1.2%), plain 51.1/50.1 (+1.9%) and 50.8/49.9 (+1.8%); `engine.sh pre-bash` init 107.7/105.8 (+1.8%) and 105.9/103.9 (+1.9%), plain 117.2/117.3 (-0.1%) and 121.0/123.9 (-2.4%). Per command, the largest deltas are still the lookups in the initialized repo: `git reset --hard origin/main` +8.7/+15.7 ms, `git switch clean` +7.1/+5.0 ms; in the plain repo (no gates there, so noise) pre-bash `cp src/app.py src/b.py` -10.4 ms, `git status` -12.6 ms, `python3 -m unittest` +12.5 ms, `sed -i` +9.8 ms, guard-bash `rm -rf build/out` +7.3 ms; every other command within ±5.4 ms; target met (each lookup under 50 ms). End to end (`e2e_0026_r4.py`, round 3's probe plus round 3's forms: 808 hook calls, payloads from scratchpad files, the same state-4 and plain repos, a fake `HOME` with `bin/`): rounds 1 and 2's 575 calls as before; R3-1's thirty-one forms (`worktree add -B\|-b\|-fB main`, `--orphan -b main`, `worktree add ../main`, `git config` writes of `remote.*.fetch\|push\|mirror` including `--add`, `--replace-all`, `set`, `--unset`, `remote add --mirror[=fetch\|push]`, `--mir=fetch`, `-c remote.*.push\|mirror` on a push, `send-pack`, `receive-pack`, `fast-import` with and without `--force`, `branch -D\|-d\|--delete main`, `-D MAIN`, `-dr origin/main`, the configured-refspec and worktree chains) G-FILE-06 from pre-bash, and its fourteen allowed forms (`worktree add ../wt other`, `-b scratch`, `--detach`, `../main main`, `worktree list`, `remote add up ../bare`, `remote -v`, `config --get remote.origin.fetch`, `config remote.origin.fetch`, `--get-regexp`, `remote.origin.url`, `git fetch origin`, `branch -D old`, `fast-export --all`) exit 0; R3-2's fifteen `--pathspec-from-file` forms (checkout, restore, reset, rm, add, stash, commit, `=-`, abbreviations, an alias) G-ART-08 in state 4 and exit 0 in the plain repo, four everyday forms exit 0; R3-3's seven writes into `/` (`cp -r stage/. /`, `cp -r stage/ /`, `tar -C /`, `unzip -d /`, `rsync … /`, `checkout-index -a --prefix=/t` and `=/`) G-TOOL-04 in both repos and the two `./out` forms exit 0 (decisions only, nothing run); R3-4's six substitution forms (`$(…)` and backticks in `--cacheinfo`, `--prefix`, `hash-object -w`, and the `$s` form) G-ART-08, `git log $(git merge-base …)..HEAD` and `commit -m "$(echo msg)"` exit 0; R3-5/R3-6's twelve forms (`# $(set)` and `` #`export -p` `` and `it's $(set)` in an unquoted body, `(true)#<<'E'`, `true&&(:)#<<'E'`, `${x/ #/}`, `${x:-a #}`, `[[ a =~ ( #) ]]`, `((1))#`, a case arm's `)#`, a second unquoted body, `${x:-$(export -p)}` in a body) G-ENV-03 from guard-bash in both repos, and seven forms (`cat <<EOF⏎set⏎EOF`, `⏎export⏎`, `it's fine`, `\$(set)`, a body in `"$(…)"`, `$(( 1 )) # set`, this repo's `git commit -m "$(cat <<'EOF' … EOF)"` with its trailers) exit 0 in both hooks and both repos; 0 mismatches, every block with its procedure. Docker (`zouj-bash32-py`: bash 3.2.57, musl Python 3.12.16, uid 65534, a read-only clone of `8e2dbcb`, `safe.directory` set in the container's own `HOME`): `HeadMoves`, `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo`, `EnvDumps`, `test_core.BashRule`, `test_core_parity`: 74 tests OK in 265.9 s (S20's 70 plus S21-S24's four; a first run from the clone's top failed to import `helpers`, so the rerun runs from `tests/` as `make test` does). `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` (the same 25 as S20 (Then)) | the verification S25's "Then" asks for | this commit |
| 2026-12-09 | S26 | Code: `_lex` counts every `(` read as a command (`depth`, a `$(` frame entered from a double quote or a body included) and keeps `ar`, the depths at which arithmetic opened: a `(` right after a `$(`'s or a subshell's `(` (`((`, `$((`, `"$((`, also through a backslash-newline: `$(\⏎(`; never after `<(` or `a=(`) is arithmetic up to its own `)`; `sq` counts the brackets of `$[…]` (`$[a[1]<<2]` nests). A `<<` while either is open marks no heredoc. Bodies save and reset both. `$$` is one token, read before `${`, `$[` and `$'`. A new `_join` skips backslash-newlines before `$(` is looked for in a body and in a double quote, and before `$$`, `${`, `$[` and `$'` on the command line; the `(` after a joined `$` reads its kind across them. **Beyond the plan:** the double-quote and command-line continuations (`"$\⏎(set)"`, `: $\⏎{x/ #/}; set`, `echo $\⏎'\''⏎set` passed at red), `$$'…'` read as `$$` and a plain quote (`echo $$'\'; set; echo ''` passed: the `$'…'` reading ran past bash's quote), arithmetic in `[[ … ]]` and `${…}` (no `parens` entry there, so `depth` is kept apart from `parens`); tests beyond the plan's list: blocked `echo "$((1<<2))"⏎set`, `[[ $((1<<2)) == 4 ]]⏎set`, `echo $(( (1<<2) ))⏎set`, `echo $(( $(echo 1)<<2 ))⏎set`, `echo $(\⏎(1<<2))⏎set`, `a=(1 2); echo $[a[1]<<2]⏎set`, `echo $[ $[1] <<2 ]⏎set`, the three above, `cat <<EOF⏎$\⏎\⏎(set)⏎EOF`; allowed `cat <<EOF⏎$((1<<2))⏎set⏎EOF`, `echo "$((1<<2))"`, `echo $[1<<2]`, `echo $((1<<2)); cat <<EOF⏎set⏎EOF`; the growth test gains four shapes (the plan: one): shifts opened and closed, `$((` nested without an end, `$$` runs, continuations in a body. `cat <<EOF⏎`\⏎set`⏎EOF` already blocked at red (the backtick opens before the continuation). Bash 5.3.9 probes (scratch scripts, `echo` only): `echo $((1<<2))`, `((x<<1))`, `$[1<<2]`, `"$((1<<2))"`, `[[ $((1<<2)) == 4 ]]`, `$[a[1]<<2]`, `$(\⏎(1<<2))` open no heredoc (the next line runs); `echo $${ # <<'E'` and `echo $${ # it's` print the PID and `{`, then run the next line; `echo $$'\'; echo RAN; echo ''` runs `echo RAN`; an unquoted body's `$\⏎(echo RAN)` and `$\⏎\⏎(…)`, a double quote's `"$\⏎(…)"`, `: $\⏎{x/ #/}; echo RAN` and `echo $\⏎'\''⏎echo RAN` all run; a body's `$$(echo x)` prints the PID and `(echo x)` (still read as a substitution here: stricter); `((cat <<E⏎it's⏎E⏎) )` is read by bash as arithmetic first and fails on the open quote (so `((` taken as arithmetic, heredoc unmarked, is bash's reading); `cat <((echo x))` runs a process substitution (not arithmetic, as `_lex` reads it); a body line ending in one backslash joins its delimiter line (`ab\⏎EOF` is the text `abEOF`), which `_Bodies` (0025) already reads so. Left open (fail closed): a heredoc inside a `$(…)` inside arithmetic (`$(( $(cat <<E …) ))`) is read as commands | the R4-2 regressions; the joined `$` forms and `$$'` are the same reading in the other modes | this commit |
| 2026-12-09 | S27 | Beyond the plan's list, refused (G-FILE-06) in the same class: `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_SYSTEM` (they hand `git fetch` a config file as `GIT_CONFIG` does), any `GIT_CONFIG_KEY_*`/`GIT_CONFIG_VALUE_*` suffix; `--config-env` of any key the guard reads in `-c` (`remote.*` whole, `branch.*`, `url.*`, `rebase.updateRefs`, and `GIT_RUNS_KEYS`: `alias.*`, editors, pagers, hooks path), not only refspec keys, since its value is unread; `git branch -m|-M|--move <new>` on main (one name: the current branch is the old one, read with `current_branch`); `git config rebase.updateRefs …` (a later plain rebase follows it: `REMOTE_REFSPEC_KEY_RE` gains the key); `worktree add <dir> <ref>` for every form `_hits_main_ref` reads as main (`heads/main`, `origin/main`), `--detach`/`-d` excepted (a detached HEAD moves no branch); `rebase --update-refs` whatever follows it (a later `--no-update-refs` too, fail closed) and any prefix git reads as it; `-c rebase.updateRefs` without `=` or not false/no/off/0, on a rebase or a pull. Code: `_git_sub` skips `--config-env`'s value word (the space form read `key=VAR` as the subcommand, in every repo; a repo without `.aiops/` gets no new block, it only reads the right subcommand); new `_git_config_env_keys`, `CONFIG_ENV_UNREAD_RE`, `GIT_CONFIG_VARS_RE`, `_update_refs`, `FALSE_WORDS`; `GIT_RUNS_RE` is now built from `GIT_RUNS_KEYS` (same pattern). The GIT_CONFIG_* variables are read like `GIT_REPLACE_REF_BASE` (any word of a segment, sticky for the command: prefix, `env`, `export`), and `git config` itself is exempt, so `GIT_CONFIG=… git config gpg.program` keeps G-TOOL-05 (`test_git_config_forms`). The variables, `--config-env`, `stash store` and `--update-refs` have their own procedures (`git -c key=value`, `git stash` push, rebase without `--update-refs`), so they are blocks of their own in the gated git branch before `_main_ref_write`; a rename of main reads "renames away, so deletes,". Tests: `git worktree add ../main main` moves from the allowed list to the blocked one (S27 refuses a checkout of main outside the session root; `worktree add --detach ../wt main` is the new allowed form); beyond the plan, blocked `--config-env=Remote.Self.Push`, `remote.self.mirror`, `rebase.updateRefs`, `alias.co`, `GIT_CONFIG_GLOBAL=f`, `env GIT_CONFIG_COUNT=…`, `export GIT_CONFIG_KEY_0=… &&`, `branch --mov main x`, `-fm MAIN x`, `stash branch main stash@{0}`, `stash store -m why`, `worktree add --force ../wt heads/main`, `../wt origin/main`, `rebase --update-ref`, `--no-update-refs --update-refs`, `-c rebase.updaterefs`, `git config rebase.updateRefs true`, and on main `branch -m x`, `-M x`, `--move x`; allowed `branch -c main copied`, `stash push -m wip`, `rebase --no-update-refs clean`, `-c rebase.updateRefs=false rebase clean`, `--config-env=user.name=V commit`, `--config-env user.email=V commit`, `git config --get rebase.updateRefs`, a commit message naming `GIT_CONFIG_COUNT`, `branch -m renamed-feature` off main | R4-1's and R4-3's class closed for the forms git offers; the plan's list named the review's probes | this commit |
| 2026-12-09 | S28 | Code: `_target_directory(args, name)` reads a cluster reaching `t` (`TARGET_DIR_CLUSTER_RE`) only for cp, mv, ln and install (rsync's `-t` is `--times`; the old `-tDIR` reading stays for every name), stopping at `S` and install's `g`/`m`/`o`. `_tar_absolute_members` (every repo, before the gated `_incoming_archive`): with `-P`/`--absolute-names` (or an old-style first word holding `P`) each member is judged by `_write_safety_problem` where it lands (an absolute name as is, a relative one under the extraction directory, with and without `--strip-components`); an unreadable archive, or one an earlier segment wrote, is refused (G-FILE-06 with the gates, G-TOOL-04 without). In the gated git branch: `_git_dir_unread` refuses a `-C`/`--work-tree`/`--git-dir` value holding `${`, `$(`, a backtick or cut at `$(` (G-ART-08) unless the subcommand is in a new `GIT_READS` set (`GIT_READONLY_SUBS` means "moves no ref" and holds `rm`, `add`, `""`, so it couldn't be reused); the unquoted `git -C $(…) x` is cut by the tokenizer into a segment with no subcommand, so it is refused whatever follows. `_unexpanded_problem` runs after the literal checks (so G-FILE-02/G-FILE-06 keep their messages: `checkout other -- '.aiop*/…'`, `restore -s other`, `reset other` stay as they were) on the operands of `rm`, `mv`, `checkout`, `restore`, `reset`, `clean`, `stash` (option values skipped, `PATH_WORD_VALUE_OPTS`: stash `-m`, restore `-s`, clean `-e`) and on the plumbing paths. **Quoting decision:** the tokenizer drops quotes, so the guard can't tell a shell glob from git's own pathspec glob; it reads every glob as git's (`*` crosses `/` and matches a leading dot), a superset of the shell's, and reads git's pathspec magic (`:/`, `:(top,glob)`, `:(literal)`) as a glob from the top; `:!`/`:^`/`:(exclude)` words add no path and are skipped. `${…}` and substitutions are refused outright. A brace list is expanded as bash does (not refused, as the plan said): a literal alternative is judged as a named path (`_tree_write_problem`), a glob one by `_glob_reach`. **Glob choice:** refused only when the glob could reach a guarded path (`_glob_reach`): a pattern starting with a literal is run against the literal prefixes of `.aiops` and each protected glob (`.aiop?/…`, `.*`); every pattern is matched against probes (the `.aiops` tree on disk, at most 4,096 names, an intent's artifact names, each protected glob with its wildcards filled) and against `git ls-files -- ':(top,icase)<pattern>'`, judged by `_aiops_protected` and `protected-paths`. So `src/*.py`, `'*.pyc'` pass and `'*plan.md'`, `'*.json'` (a lockfile) are refused. **`add` is left out:** a literal `git add .aiops/…` or protected path is allowed today (only the lock judges `add`, and it already counts an unexpanded word as code), so a glob can reach nothing a literal couldn't; `git add '*.md'` stays allowed. `apply`/`am` (beyond the plan: `am` shares the call): `${…}` in a word refused; a glob or brace word expanded with `_expand` and each file read as a patch. `_git_operands` takes `extra` value options. Residual for 0027: a glob starting with a wildcard reaching a guarded file that exists only on another ref under a name no probe has (the ref's tree isn't listed), and `$x` (not `${x}`) set outside the command | behaviour as R4-4 asks; braces expanded, `add` left out, `am` added | this commit |
| 2026-12-09 | S29 | Beyond the plan's list: the tests also ask for the round-4 entry's other items (`-c sequence.editor`, `core.editor`, `stash branch`, `case arm`, `time -p`, ` EOF`, `_long_is`, `xargs git rm`, `--config-env`, `another ref`, `$x`), the S27 forms in the deletes row (`--config-env`, `GIT_CONFIG_COUNT`, `branch -m`, `stash branch`, `worktree add <dir> <main>`, `--update-refs`) with `deterrent`, `signed-approval audit` and `base branch`, and in the CHANGELOG `stash store`, `tar -P`, `$((1<<2))`, `deterrent`, `GIT_SEQUENCE_EDITOR`, `git stage`. The round-4 entry also names S26's stricter-than-bash forms (a heredoc in a `$(…)` in arithmetic, a body's `$$(…)`) and review round 4's LOW `${x#$(set)}` (still read as a dump; its `$(( (1) ))#` and `$[1]#` pass since S26, probed on the dump scan), and the LOW timing-test flake. Also narrowed: the deletes row's residual (main's local refs, "which the agent can't write since 0026", now: the guard refuses the forms above, a commit pushed or fetched back from a clone or worktree still moves them) and the "Git config keys and variables" entry (`GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT/KEY/VALUE` refused on a gated git command since S27, unread without `.aiops/`); the Known-gaps lead says rounds 1 to 4 and "the last four". README, `docs/install.md`, the ADRs and `defaults/rules.md` make no main-ref claim, so they are unchanged | the docs say what the guard enforces | this commit |
| 2026-12-09 | S29 (Then) | S25 (Then)'s checks again on `9b59527` (push, PR and CI still the human's, as in the S10 rows). `make check` twice on a quiet host: 903 tests, OK, no `skipped=` (472 s, 473 s); lint (`ruff check --no-fix --select E4,E7,E9,F lib tests bin`): all checks passed. `make validate`: passed with the two known warnings (CLAUDE.md at the plugin root, `bin/`). `scaffold-history.py --check`: up to date. The corpus classes (`test_core_parity`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`): 5 tests OK, 911 entries, `tests/fixtures/` unchanged against `main`, so no decision changed. Latency (`latency_0026.py`, medians of 20 Bash payloads × 5 rounds × 2 interleaved passes, branch / a detached `main` worktree, two runs, the worktree removed after): guard-bash init 41.2/40.6 ms (+1.5%) and 41.1/40.5 (+1.6%), plain 44.0/43.3 (+1.5%) and 44.2/43.4 (+1.8%); `engine.sh pre-bash` init 98.9/96.6 (+2.4%) and 98.5/96.6 (+2.0%), plain 100.6/99.8 (+0.8%) and 101.2/99.6 (+1.6%). Per command, the largest deltas are still the lookups in the initialized repo: `git switch clean` +8.6/+7.7 ms, `git reset --hard origin/main` +7.9/+7.7 ms; every other command within ±4.0 ms; target met (each lookup under 50 ms). End to end (`e2e_0026_r5.py`, round 4's probe plus round 4's forms: 912 hook calls, payloads from scratchpad files, the same state-4 and plain repos, a fake `HOME` with `bin/`): rounds 1 to 3's 808 calls as before, except R3-1's allowed `worktree add ../main main`, refused since S27 (moved to R4-1's blocked list; `worktree add --detach ../main main` takes its place, exit 0); R4-2's four forms (`echo $((1<<2))⏎set`, `((x<<1))⏎set`, `echo $${ # <<'E'⏎set⏎E`, `cat <<EOF⏎$\⏎(set)⏎EOF`) G-ENV-03 from guard-bash in both repos, `echo $((1<<2))` and `echo $$` exit 0 in both hooks and both repos; R4-1/R4-3's sixteen S27 forms (`--config-env=remote.self.fetch=V` and its space form, `GIT_CONFIG_COUNT/KEY/VALUE`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG=f`, `export GIT_CONFIG_COUNT=1;`, `branch -m\|-M\|--move main x`, `stash branch main`, `stash store <sha>`, `worktree add [-f] ../wt main`, `worktree add ../main main`, `rebase --update-refs`, `-c rebase.updateRefs=true`) G-FILE-06 from pre-bash, six of them checked for their own message (`--config-env`, `GIT_CONFIG_COUNT`, `deletes`, `stash store`, `worktree`, `update-refs`), and nine allowed forms (`git stash`, `branch -m old new`, `worktree add ../wt other`, `rebase clean`, `-c user.name=x commit`, `stash branch scratch`, `stash pop`, `fetch origin`, `config --get remote.origin.fetch`) exit 0; R4-4's four S28 forms (`cp -rt ~/bin x`, `cp -vt ~/bin x`, `cp -rt / stage/.`, `tar -xPf abs.tar` with a member under the fake home's `bin/`) G-TOOL-04 in both repos and `cp -rt ./out x`, `tar -xf x.tar` exit 0 (decisions only, nothing run); its eight unexpanded path words (`.aiop?`, `.aiops/*`, `.aiop[s]`, `{.aiops,x}`, `update-index --force-remove`, `${x:-.aiops}` in `--cacheinfo` and in `checkout other --`, `git -C $(echo .aiops)`) G-ART-08 with "a path the guard can't expand" / "name the path literally", and `git add src/*.py`, `git rm src/old.py`, `git checkout -- src/app.py`, `git diff -- '*.py'` exit 0; 0 mismatches, every block with its procedure. Docker (`zouj-bash32-py`: bash 3.2.57, musl Python 3.12.16, uid 65534, a read-only clone of `9b59527`, `safe.directory` set in the container's own `HOME`, run from `tests/` as `make test` does): `HeadMoves`, `HeadMovesRefs`, `Plumbing`, `CaseFolding`, `HumanOnlyEveryRepo`, `EnvDumps`, `test_core.BashRule`, `test_core_parity`: 75 tests OK in 256.0 s (S25's 74 plus S28's `test_unexpanded_path_words`). `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` (the same 25 as S25 (Then)) | the verification S29's "Then" asks for | this commit |
| 2026-12-11 | S30 | Beyond the plan's list: the docs test also asks for `':(exclude)`, `pushd $(`, `GIT_WORK_TREE=$(`, `includeIf`, `${GIT_CONFIG_COUNT:=1}`, `printf -v`, `@{-1}`, `restore --staged :/`, `TMPDIR` and `DeprecationWarning` in the round-5 entry, `include.path` in "Git config keys and variables" and the deletes row, `':!src'` in the round-2 entry and the `.aiops/` row (with `cd $(` and `'\.aiops/`), and `cd $(` in the static-parsing row; the changelog test also asks for `XDG_CONFIG_HOME`, `-C $HOME`, "set by a `NAME=` word" and `GIT_CONFIG_COUNT=2`. The Known-gaps lead says rounds 1 to 5 and "the last five". Docs only, no code change | each word the plan names in the Files list is pinned by a test | this commit |
| 2026-12-11 | S30 (Then) | `make check`: 903 tests OK in 522.6 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; red at 26941d6: `test_docs_describe_0026` (no round-5 entry) and `test_changelog_has_the_release` (no `include.path`), 2 failures; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S30's "Then" asks for | this commit |
| 2026-12-11 | S31 | `_target_directory` reads the value letters per tool (`TARGET_DIR_VALUE_SHORT`: `S` for cp, mv, ln; `Sgmo` for install) and the long value options per tool (`TARGET_DIR_VALUE_LONG`); a value attached with `=` is one word, so only the spaced long form skips the next word. The docs test also asks for "Known gaps" in the `.aiops/` row and "set by a `NAME=` word" in the deletes row; the CHANGELOG example for R5-4's `=` form is `mv --target-dir=$HOME/bin` (bash doesn't expand `~` after `=` in an argument); three CHANGELOG bullets were reflowed to 120 columns. No change to `core/rules/bash.py` | what the tools read as an option value; the docs say exactly what the code does | this commit |
| 2026-12-11 | S31 (Then) | Red at ba35f13: `test_cluster_after_an_option_value` 20 failures (9 forms × 2 repos, 2 `.aiops/` forms; the 3 allowed forms passed), `test_docs_describe_0026` and `test_changelog_has_the_release` 2 failures. Green: `make check` 904 tests OK in 503.2 s (exit 0, the corpus classes included, `tests/fixtures/` unchanged); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S31's "Then" asks for | this commit |
| 2026-12-11 | S32 | `_union` (order-keeping, each word once) joins the two readings; `write_targets` adds main's directory to `mv`, hard `ln` and `cp -l`'s targets and, for `DEST_TARGET`, returns `(target_dir or nonopt[-1:]) ∪ (main_dir or nonopt[-1:])`; the `ln -s` pending links take the pairs of both readings, each once. Beyond the plan's test words: the docs test asks for both `8.3` and `NTFS` in the edits row, `ln -S -s` in the deletes row, and `ln -S -s` in the CHANGELOG; the `cp -…t` CHANGELOG bullet was reflowed to 120 columns | the union is main's decision plus the cluster reading's, so no form is laxer than main | this commit |
| 2026-12-11 | S32 (Then) | Red at e0b3dec: `test_cluster_after_an_option_value` 27 failures (12 forms × 2 repos, 3 `.aiops/` forms; the 7 allowed forms passed), the two docs tests 2 failures. Green: `make check` 904 tests OK in 499.4 s (exit 0; the corpus classes replay `tests/fixtures/` unchanged); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S32's "Then" asks for | this commit |
| 2026-12-11 | S33 | `_via_links` is replaced by `_via_links_all` (no caller of the old name is left); the refusal compares each link's direct destinations (before chains), and the set keeps every chained candidate. `tests/test_rules.py` needed no change: G-FAIL-05's section is pinned by `Docs.test_docs_describe_0026` ("one link name") instead. G-FAIL-05's "Instead" (tell the human) is unchanged; the `ln` block carries its own procedure (one link per `ln` call). The G-FAIL-05 "Why" paragraph in `defaults/rules.md` and the `cp -…t` CHANGELOG bullet were reflowed to 120 columns. R8-3's trade-off, as planned: with main's reading kept (S32), the last operand of `cp -rt DIR … src` is judged as a target again, as on main (`cp -rt /tmp src/app.py` is G-TOOL-04; copying a locked file out is refused under the lock), which rounds 4 to 7 allowed; logged in the CHANGELOG | a set per link is monotone where an assignment wasn't; the docs say what the code does | this commit |
| 2026-12-11 | S33 (Then) | Red at 07a140b: `test_link_map_is_monotone` 15 failures (6 forms × 2 repos, 3 remade links; the 6 allowed forms passed), the two docs tests 2 failures. Green: `make check` 905 tests OK in 507.3 s (exit 0; the corpus classes replay `tests/fixtures/` unchanged); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S33's "Then" asks for | this commit |
| 2026-12-11 | S34 | One code change, as planned: `plumbing_rels` (`guards.py`, the gated plumbing check) take each path through `_via_links_all(p, top, links)`, so `_tree_write_problem`, `_unexpanded_problem` and the lock check judge it as written and through every destination. The S33 row's R8-3 example is corrected here (that row stays as written): `cp -rt /tmp src/app.py` is `G-TOOL-04` only where the plugin root or `HOME` is under `/tmp` (the tests' layout); in any layout, under the read-only lock, `cp -rt out src/app.py` and `cp -rt /tmp src/app.py` are `G-LOCK-02` (probed in `Ids`' locked repo). The CHANGELOG bullet's line that reached 127 columns was rewrapped. R9-2 to R9-4 and R9-6 are docs only (Known gaps, the deletes row), no code | the plan's scope; the docs say what the code does | this commit |
| 2026-12-11 | S34 (Then) | Red at 2550fdc: `test_link_map_is_monotone` 4 failures (the four `--prefix` forms exit 0; the allowed form passes), the docs and changelog tests 2 failures. Green: `make check` 905 tests OK in 506.0 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S34's "Then" asks for | this commit |
| 2026-12-11 | S35 | R10-1: a brace in the `--prefix` (`--prefix={r,q}/`) still passed with the planned one-line change, which runs the link map before the braces are expanded; so `_unexpanded_problem` takes the link map (`links=None`) and judges each brace alternative through `_via_links_all`, and the call site passes the raw paths plus the map. R10-2: `_check_command(…, links=None)`, and all 8 nested calls pass `links=links` (one map object, never cleared or assigned). R10-3: with `-r` in a short cluster or a prefix of `--relative` (3 letters or more: `ln` has no other `--r…` option), a relative source is recorded from the link's directory **and** from the cwd, so the change only adds destinations; the G-FAIL-05 two-destinations check still compares the link-relative reading. The R10-5 threat-model row now names the two listed workflows. A test-only fix after the red commit: `test_docs_describe_0026` used its `row()` helper above its definition (an UnboundLocalError once the round-10 entry existed); the check moved below it, unchanged. CHANGELOG lines rewrapped to 120 columns | the plan's three fixes, each only adding what is judged; the brace case needed the expansion first | this commit |
| 2026-12-11 | S35 (Then) | Red at 7ebfff4: `test_link_map_reaches_nested_readings` 21 failures (3 brace words, 3 `ln -r` into `.aiops`, 7 nested `.aiops` forms, and in both repos `ln -sr` to `~/bin` and the 3 nested `~/bin` forms; the allowed forms passed), the docs and changelog tests 2 failures. Green: `make check` 906 tests OK in 510.9 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S35's "Then" asks for | this commit |
| 2026-12-11 | S35 (correction) | S35's plan, its Deviation rows and its docstring said the shared link map is "only ever added to, never cleared or assigned"; the per-reading reset at `RESET` (`cwd, dirstack, assigned, links = …`) still rebinds it, which review round 11 found (R11-1). S36 corrects the docstring (the map is shared with nested readings and starts afresh at a new reading) and adds the made-link set, which nothing resets. The S35 rows stay as written | the record says what the code did | S36 |
| 2026-12-11 | S36 | As planned: `made` (`{"names", "hit"}`) is passed to all 8 nested readings and never reset; names are registered with the link map, after the segment's own checks, with each name's candidates through earlier links; the four target sites (deletes, writes with extract directories, `checkout-index` paths and prefix, gated plumbing paths, each with `_expand`, so brace words count) note the first hit, and `_check_command` returns it as G-FAIL-05 at depth 0 only when nothing else blocked. Deviations: (1) `rm`'s operands are write targets too, so the "deleting the link itself" exception (exact name, no trailing slash, no `-r`/`-R`/`--recursive`) applies at the write site as well as the delete site; `rm -rf q` stays refused. (2) R7-3's form in one command (`ln -S -s .aiops/config.json x && echo pwn > x`) was already G-ART-05 through the link map, so it left the red test before the red commit and R7-3's Known-gaps entry is unchanged: its gap is a write in a later command, which no same-command rule sees. (3) The round-9 Known-gaps entry keeps only `git -C <link>` (probed: still exits 0) and R9-6. (4) `defaults/rules.md`'s G-FAIL-05 paragraph and the CHANGELOG bullet were rewrapped to 120 columns | the rule as planned; the two exceptions where the code needed them | this commit |
| 2026-12-11 | S36 (Then) | Red at 3f530cc: `test_write_through_a_made_link` 29 failures (6 R11-1 forms, 6 round-9 forms, 5 flipped forms in the initialized repo; 3 `~/bin` and 3 nested flipped forms in each repo), the docs tests 2 failures; the allowed forms passed. Green: `make check` 907 tests OK in 516.1 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S36's "Then" asks for | this commit |
| 2026-12-11 | S36 (correction) | S36's row (1) said the "deleting the link itself" exception applied to `rm`'s operands; the code exempted every target of any segment with a non-recursive delete target (`mv`/`ln` destinations, `-t DIR`, `shred`, a redirect on `rm`) and every target of an `ln -n`/`-T`, `-t DIR` included (review round 12, R12-1). Archive members, promised by S36's Files list, weren't checked (R12-5). S37 replaces both. The S36 rows stay as written | the record says what the code did | S37 |
| 2026-12-11 | S37 | As planned: `made` is `{"symlink", "ln", "names", "writes"}`, shared with every nested reading and never reset; `_ln_symbolic` reads `-s` in a cluster or a prefix of `--symbolic` of 4 characters or more (the link map too, which only adds links); `_segment_write` gives a segment's first write the guard reads (a redirect not to `/dev/`, write, delete and extract targets, `unzip` but its listing modes, `sed -i`, `perl -i` in a switch cluster, `awk -i inplace`), noted for every segment but the `ln -s` ones, before the `cd`/`pushd`/`popd` and nested `continue`s; the command's one `ln -s` (by its words) registers its link names, a different `ln -s` is a write unless it is `-n`/`-T` without `-t` remaking only made names; `rm`/`unlink` is exempt when every operand is a made name, no `-r`, no trailing slash, no redirect; `checkout-index` and the gated plumbing paths note their first path. The depth-0 refusal is G-FAIL-05 "makes a symlink and also writes". S36's `_made_link_hit` and its four sites are gone. R12-6: the main target loop's body became `_judge_targets`, also run on the redirects of `cd`/`pushd`/`popd` segments (before the directory changes) and of nested-command segments (before the inner command). Deviations: (1) R9-6 stays in Known gaps: the link map still runs before the refusal, so relinking one name many times still costs what it did. (2) `ln -s ~/bin q && tar -xf a.tar` is G-FILE-06 where the gates run (the archive counts as written after an `ln`, as before), G-FAIL-05 without them; the test pins both (fixed before the red commit). (3) The R9-4 Known-gaps entry says git porcelain paths aren't among the writes counted (probed: `git -C q rm …` still exits 0) | the plan's flag and redirect fix; the docs say what the code does | this commit |
| 2026-12-11 | S37 (Then) | Red at 4d021a1: 77 failures across `test_symlink_command_writes_nothing_else`, `test_redirect_on_a_skipped_segment` and the two docs tests (S36's forms expected the new message; round 12's forms, the trade-off forms and R12-6's redirects exited 0); the allowed forms passed. Green: `make check` 908 tests OK in 524.0 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S37's "Then" asks for | this commit |
| 2026-12-11 | S37 (correction) | Three differences S37's rows didn't log (review round 13): `writes` didn't count the `GIT_WORK_TREE=` targets S36 had noted, though the plan counts write targets (R13-1, a regression against e0be7ce); both exceptions compared the normalized name, not the operand as written, so `rm X/../X` and `ln -sfn … q/` passed (R13-2); and `bash -c 'd=x; (d=y); ln -s $d q'`, one link and no write, is `G-FAIL-05`: its two readings substitute different `ln` words, so the second counts as a different `ln` (R13-11, fail-closed, kept). The S37 rows stay as written | the record says what the code did | S38 |
| 2026-12-11 | S38 | As planned: `_device` (the standard devices, as written) replaces every `startswith("/dev/")` test in `guards.py`; `_exact_operand` gates both exceptions (no trailing `/`, no `.`/`..` component but a leading `./`); the segment's `GIT_WORK_TREE=`/`GIT_DIR=` values, read before `_strip_prefix`, are writes (`_segment_write`'s `git_dirs`, and on an `ln -s` segment), and a segment with one isn't the `rm` exception; `_sed_inplace` reads `-i` or a prefix of `--in-place` of 3 characters or more for `sed`/`gsed`, in `write_targets` and `_segment_write`. Deviations: (1) the three top-level `ln -s ~/bin q && ln -sfn /usr/bin/true q/` (`q/.`, `-sfT`) forms were already `G-TOOL-04` through the link map at 05792ee, so the test pins them as `G-TOOL-04` (`SYMLINK_ROUND13_BIN`; fixed before the red commit); the second-reading `$d/` form is the one that passed and is `G-FAIL-05`. (2) An `export GIT_WORK_TREE=…` in an earlier segment isn't counted (the "variables set outside the segment" class, as at e0be7ce) | the plan's four fixes; the docs say what the code does | this commit |
| 2026-12-11 | S38 (Then) | Red at b747dad: 31 failures in `test_round13_fixes` and the two docs tests (R13-1's, R13-2's, R13-3's and `sed --in` forms exited 0; the docs lacked the words); the allowed forms passed. Green: `make check` 909 tests OK in 533.2 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S38's "Then" asks for | this commit |
| 2026-12-11 | S39 | As planned, with these readings: (1) `_device` keeps its six names for the symlink rule's notes and the `rm` exception (so `ln -s out q > /dev/stdout` stays allowed); the descriptor devices are told apart by a new `_fd_device`, recorded in `made["fd_dev"]` by `_judge_targets` (now given `made` at its three call sites) and refused at depth 0 with `made["fd_in"]`, set per reading from `_opens_fd_from_file` on the reading's own tokens (`<`, `<>`); the plan's "`_device` keeps only `/dev/null` and `/dev/tty`" is that split. (2) `_fd_path` refuses a write target under `/dev/fd/N/`, `/dev/std*/` or `/proc/<pid>/fd` (itself included) after collapsing slashes and `normpath`, before every other target check. (3) An exported `GIT_DIR` is judged as a write target like an exported `GIT_WORK_TREE` (both into `extra_targets`), where a prefix `GIT_DIR=` isn't: stricter than the prefix form, as the plan's `declare -x GIT_DIR=$HOME/bin; git status` test asks; the prefix `GIT_DIR=` form is named with R14-4 in Known gaps. (4) A probe of the prefix form through the plugin's `engine.sh` was refused by the session (a payload piped into the hook); the code was read instead | the plan's three fixes; the docs say what the code does | this commit |
| 2026-12-11 | S39 (Then) | Red at 4d2c624: 58 failures in `test_round14_fixes` and the two docs tests (R14-1's reopen and descriptor-path forms, R14-2's exported forms, R14-3's gawk forms exited 0; the docs lacked the words); the allowed forms passed. Green: `make check` 910 tests OK in 541.1 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S39's "Then" asks for | this commit |
| 2026-12-11 | S39 (correction) | S39 made `_segment_write` use `_awk_inplace` for gawk, which was narrower than ddb4f6a's "any argument `inplace`" reading, so `ln -s ~/bin q && gawk --i inplace 1 q/tool` went from G-FAIL-05 to allowed (review round 15, R15-2, a regression). The S39 rows stay as written | the record says what the code did | S40 |
| 2026-12-11 | S40 | As planned: `_dev_proc_target` folds a write target component by component (joined to the tracked cwd, `//`, `.`, `..`, no file system call) and returns "refuse" if any step passes through `/proc`, `/dev/fd` or `/dev/std…` unless the target is written exactly as a descriptor device ("fd", S39's rule); it runs first in `_judge_targets` and replaces S39's `_fd_path` and `_fd_device`. `_opens_fd_from_file` takes the command text: one-line `(( … ))`, `$(( … ))` and `[[ … ]]` spans with no quote or parenthesis inside are blanked before tokenizing, and a `<` after a `#` word in a reading after the first (the tokenizer's comment reading) doesn't count. `_awk_inplace` reads `-…i` clusters, `--include` prefixes of 3 characters or more and values ending in `/inplace(.awk)`; `_segment_write` also counts any `inplace` argument again. Deviations: (1) the refusal's message says "reached through the shell's descriptors or /proc" (the plan: "through a descriptor or /proc"), so S39's tests, which look for "descriptors", hold. (2) `/dev/null` and `/dev/tty` stay exempt only as written; a respelling (`/dev//null`) is judged as any target (and passes) rather than exempted: the plan's "exempt" after folding wasn't needed. (3) `[[ ]]` or `(( ))` spanning lines or holding a quote or a parenthesis still counts its `<` (fail-closed) | the plan's three fixes; the docs say what the code does | this commit |
| 2026-12-11 | S40 (Then) | Red at e566979: 51 failures in `test_round15_fixes` and the two docs tests (R15-1's spellings and R15-2's gawk forms exited 0, R15-4's forms were G-FAIL-05, the docs lacked the words); the S39 allowed forms passed. Green: `make check` 911 tests OK in 552.9 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S40's "Then" asks for | this commit |
| 2026-12-12 | S40 (correction) | S40's R15-4 filter blanked `[[ … ]]` and `(( … ))` spans of the raw text and skipped a `<` after a `#` in a later reading, where the plan named "the tokens between the brackets" of the keyword `[[` and "an unquoted `#` that starts a word"; bash reads `[[` as the keyword only in command position, so a real `<` disappeared and descriptor reopens edad257 refused passed again (review round 16, R16-1, a regression). The S40 rows stay as written | the record says what the code did | S41 |
| 2026-12-12 | S41 | As planned: `_opens_fd_from_file` is edad257's reading again (any `<` or `<>` token of `tokenize(cmd)`, any reading), `ARITH_RE` and `DBRACKET_RE` are gone, `_dev_proc_target` is unchanged. The docs read the target lexically, as written, and name the descriptor and `/proc` class as a whole (a link made earlier, a cwd after `cd $(…)`, a descriptor a program opens or writes, `~-`) under S40's stopping rule; no route of the class was fixed. Deviation: none | the plan's one code change and its docs | this commit |
| 2026-12-12 | S41 (Then) | Red at b34b424: 23 failures in `test_round16_fixes`, `test_round15_fixes` and the two docs tests (R16-1's hidden `<` forms and the `[[ ]]`, `(( ))` and comment forms before a descriptor-device write exited 0; the docs lacked the words); the allowed forms passed. Green: `make check` 912 tests OK in 580.3 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors; `git diff --name-only main...HEAD`: 25 files, each named in the Steps or under `.aiops/0026-*` | the verification S41's "Then" asks for | this commit |
| 2026-12-12 | S42 | As planned, docs only: the deletes row and the CHANGELOG say the `/proc` rule reads redirect and write targets (not git porcelain paths) and the descriptor devices are exempt while the command has no `<` or `<>` token (a quoted `<`, a heredoc or `<<<` aside); a round-17 Known-gaps entry names R17-1 (git paths under `/proc/self/cwd`) and R17-2 (a `<` in text `.`, `source` or `eval "$c"` runs); the Known-gaps lead says "rounds 1 to 17" and "the entries below it"; `test_round15_fixes`'s docstring says R15-4 was undone by S41. No change to `lib/` or `hooks/`. Deviation: the CHANGELOG's 0.4.2 bullet was reflowed to stay within 120 columns (words unchanged but the planned ones) | the wording the round-17 rule asks for | this commit |
| 2026-12-12 | S42 (Then) | Red at f78b4a4: 2 failures (`Docs.test_docs_describe_0026`, `test_changelog_has_the_release`). Green: `make check` 912 tests OK in 557.4 s (exit 0); `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors | the verification S42's "Then" asks for | this commit |
| 2026-12-12 | S43 | As planned: `shell._mark_escapes` marks each `<`, `>`, `&`, `|`, `;`, `(`, `)` in single quotes, double quotes, `$'…'` or after an unquoted backslash, and `_restore_quoted_ops` gives a word made only of operator characters back as `\` plus each character (any other word keeps its text); `guards.py` needed no change (find's `-exec` end already reads `\;`). Deviation: the plan said operators inside a double-quoted `$(…)` "stay operators"; they never were, at HEAD or on main: `tokenize('echo "$(echo x > t)"')` is one word, and the control `echo "$(echo x > ~/bin/tool)"` exits 0 in both repos. Under S43's stopping rule (another quoting form, not a regression) it is named in a round-18 Known-gaps entry, not fixed; the tests pin that word's text as unchanged and the engine pair was dropped. Two probes of it (one through an archived main's `engine.sh`, one in-process) were refused by the session's permission system and not retried; main's reading comes from its `shell.tokenize` alone | what the code read; the stopping rule | this commit |
| 2026-12-12 | S43 (Then) | Red at b989bce: 43 failures (`TokenizerRound18` 9; `test_round18_fixes`: R18-1's quoted forms exited 0 where the unquoted control is refused, R18-2's lone quoted `<` was G-FAIL-05; the two docs tests). Green: `make check` 917 tests OK in 559.4 s (exit 0), the 911-call guard corpus unchanged; `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors | the verification S43's "Then" asks for | this commit |
| 2026-12-12 | S44 | As planned: `_mark_escapes(cmd, quoted_ops)` tracks quotes as shlex does (the `code` stack and its branches are gone), and `tokenize` appends a `RESET` and the plain reading (`quoted_ops=False`, the pre-S43 text, its comment reading too) whenever marking changed a reading's text; a command with no mark is one reading, as at 6e80aa5. `guards.py` is unchanged: R19-2's `eval`, `watch` and `parallel` joins are judged through the plain reading. Deviations: (1) after the red commit, `test_round19_fixes` also pins the CHANGELOG's three refused trade-offs (`echo x \| tee ~/bin/tool`, `trap 'echo x' '>' …`, `bash -c 'echo x' '>' …`, G-TOOL-04), so the claim is tested; they pass at this commit and were allowed at 1860e36. (2) `ExpansionBound.test_cd_chain_is_bounded` failed in `make check`: its `bash -c 'echo $b; '` holds a quoted `;`, so the plain reading draws a second time on the 1 MiB of substituted variables per call, and the form at 688 KiB a reading now blocks with G-FAIL-03 (stricter, fail-closed). The test keeps its intent with 10 echoes under the cap and pins 20 as G-FAIL-03; the CHANGELOG states the halved budget | the plan's code change; what `make check` showed | this commit |
| 2026-12-12 | S44 (Then) | Red at da99642: 54 failures (`TokenizerRound18`, `test_round19_fixes`, `test_round18_fixes`' lone quoted `<` forms, the two docs tests). First `make check`: 921 tests, 1 failure (`test_cd_chain_is_bounded`, deviation 2). Green: `make check` 921 tests OK in 585.7 s (exit 0), the 911-call guard corpus unchanged; `make validate`: passed with the known warnings; `sdlc validate 0026`: 0 artifacts with errors | the verification S44's "Then" asks for | this commit |
