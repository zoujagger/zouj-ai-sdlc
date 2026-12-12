---
id: 0026
title: Close the shell-parser gaps carried from the 0006 draft
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-07T18:44:39Z
approved-via: cli
approved-sha256: 1e465c0764018a4aeaaa735f66f2ecd86a2f731c58f89a3160c7b7e595673ea3
---

# Spec: Close the shell-parser gaps carried from the 0006 draft

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
The local guards' static parser misses five classes of shell commands, all still open on main (v0.4.1) and listed in
`docs/architecture.md` (Known gaps (intent 0006)): git plumbing that writes the index and the working tree, `switch`,
`checkout <branch>`, `reset` and `revert` bringing in another ref's config unchecked, environment dumps by
`export`/`declare`/`typeset`/`set`/`ps e`, guarded names matched case-sensitively (`.AIOPS` reaches `.aiops/` on
macOS and Windows), and human-only checks that don't run from a repo without `.aiops/`. This change closes the five
for every team relying on the local guards, including users with the plugin installed user-wide, so a shell write
can't do through these forms what the guards already refuse in their known forms (intent: Desired outcome). The key
policy and the CI signer audit stay the hard guarantee; this strengthens the deterrent. Released as **v0.4.2**: no
runtime, CLI, hook or config interface changes; only the listed forms are newly refused, each with a registered rule
id, its reason and its procedure.

## Requirements
- **R-1: git plumbing is judged like the porcelain it bypasses** (intent outcome 1; Known gaps "Git commands").
  - `git update-index` (`--add`, `--cacheinfo <mode>,<sha>,<path>`, `--index-info`, plain paths), `git checkout-index`
    (named paths, `-a`/`--all`, `-f`, `--prefix`), `git read-tree -u` (with or without `-m`, any tree-ish) and
    `git hash-object -w <path>` are refused when the path they write or stage (or, for `-a`/`--all` and
    `read-tree -u`, any path they could write) is `.aiops/` or in it, human-owned `.aiops/config*` or install-state,
    a protected path (`defaults/protected-paths` plus the repo's list), or code under the read-only lock.
  - The rule ids are the existing ones for the same target through porcelain: `.aiops/` and engine state →
    the `G-ART` id that `git checkout`/`restore` on an artifact gets today (`G-ART-08`), a protected path → `G-FILE-03`,
    code under the lock → `G-LOCK-03`; a new id only where none fits, registered in `defaults/rules` and `rules.md`.
  - A form whose written paths can't be known statically (`--index-info` or `--stdin` fed from a pipe, a tree-ish the
    guard can't list) is refused fail-closed, like a piped patch (`G-ART-06`/`G-ART-07` precedent).
  - Read-only plumbing stays allowed: `git hash-object <path>` without `-w`, `git read-tree` without `-u`,
    `git update-index --refresh`, `git ls-files`, `git cat-file`.
- **R-2: `switch`, `checkout <branch>`, `reset <ref>` and `revert` are inspected like merges** (intent outcome 2 and
  its resolved questions 1 and 4; `G-FILE-06`, `guards._incoming_git`).
  - `git switch <branch>`, `git checkout <branch>` (no `--`, no paths), `git reset [--hard|--soft|--mixed] <ref>`
    (`--mixed` is the default; `--keep` and `--merge` likewise) and `git revert <commit…>` are refused with
    **`G-FILE-06`** when what they bring into the working tree, the index or HEAD changes `.aiops/config*`,
    install-state, `.claude/settings.json` or a protected path (the protected lockfiles included, as for merges:
    resolved question 6), unless it comes from main. "From main" means **the main refs only** (resolved question 1):
    `<main>`, `origin/<main>` and their `refs/` forms, as `_incoming_git` already trusts them; an older commit merely
    reachable from main (`git reset --hard HEAD~1` on main) is not trusted, and `revert` of a commit touching those
    paths is never "from main". Intent folders (approval commits) pass, as for merges.
  - **Ref plumbing** (resolved question 8) is inspected like a switch: `git symbolic-ref HEAD <ref>` (target `<ref>`)
    and `git update-ref <ref> <new>` when `<ref>` is `HEAD` or the branch HEAD names (target `<new>`, as
    `reset --soft <new>`). `update-ref --stdin` and a `<ref>` or `<new>` the guard can't resolve are refused
    fail-closed. `update-ref` of another branch passes: a later `switch`, `checkout` or `reset` to it is inspected,
    and the same command's later use is caught by `refs_moved`. Read-only forms (`symbolic-ref HEAD` with no target,
    `symbolic-ref --short HEAD`) pass.
  - The comparison is between HEAD and the target (`switch`/`checkout`/`reset`) or the reverted commit's change
    (`revert`), for those paths only. A target the guard can't resolve, or a git lookup that fails or times out in a
    git work tree, is refused fail-closed, as 0025 made the other git lookups.
  - `--soft` and `--mixed` count (resolved question 4): moving HEAD or staging a protected path into the index brings
    in unapproved state.
  - The lock is unchanged: in states 1-3 and idle `reset`, `revert`, `symbolic-ref` and `update-ref` keep
    `G-LOCK-03`.
  - Everyday forms pass: `git switch -c x`, `git checkout -b x`, `git checkout -- <file>` (judged as today),
    `git switch <branch>` and `git reset --hard <ref>` whose target changes none of those paths, `git reset`
    with no ref, `git stash`.
- **R-3: environment dumps are refused by guard-bash in every repo** (intent outcome 3 and resolved questions 5 and
  6; `core/rules/bash.py`, which already refuses `env`/`printenv` as **`G-ENV-03`**).
  - Refused with `G-ENV-03`, with `.aiops/` or without: `export` and `export -p` with no name, `declare -x`,
    `declare -p` and `typeset -x`/`-p` with no name (and the bare `declare`/`typeset`), a bare `set` (no arguments),
    `ps` with the `e` BSD flag (`ps e`, `ps eww $$`, `ps aeux`) and `ps -E`.
  - Allowed, with no message: `export FOO=1`, `export FOO`, `declare -a arr`, `declare -p FOO`, `set -e`,
    `set -euo pipefail`, `set -o`, `set +o`, `set -- a b`, `ps aux`, `ps -ef`.
  - These are whole-environment dumps, so `rules.allowed` never lifts them (as for a bare `env`, `G-ENV-03`'s text);
    no new allowable rule (ADR 0002).
- **R-4: guarded names are compared case-insensitively on every filesystem** (intent outcome 4 and resolved question
  2).
  - The gate guard (`engine.sh pre-bash`, `guards.check_bash`, and `check_edit` for Edit/Write) compares `.aiops`
    and its contents (`_aiops_protected`, `GUARDED_RE`, `INTENT_TREE_RE`), `.git`, the protected-paths globs and the
    read-only lock's paths case-insensitively, so `rm -rf .AIOPS` blocks with `G-ART-05` as `rm -rf .aiops` does, and
    `echo x > .GitHub/workflows/aiops-gates.yml` and `echo x > .Claude/settings.json` block with `G-FILE-01`.
  - The secret-path and protected-path globs (`defaults/secret-paths`, `defaults/protected-paths` and the repo's
    lists) are compared case-insensitively wherever they are matched: the gate guard, guard-bash's secret scan,
    guard-read (Read/Grep/Glob) and guard-files (Edit/Write), all through the core's `ListSet.match` or
    `machine.glob_hit_ci` (resolved question 2). So `Write .AIOPS/config.json` blocks with `G-ART-01`,
    `Write .Claude/settings.json` with `G-FILE-04` and `Read .ENV` with `G-SEC-06`, as their lower-case forms do.
  - No filesystem probe: the comparison is the same on Linux, where a literal `.AIOPS` directory is refused too (the
    intent's accepted consequence). Exemption lists (`readonly-exempt`) stay case-sensitive, so case never widens an
    allowance.
- **R-5: the human-only checks run in every repo** (intent outcome 5).
  - Confirmed from `guards._check_bash` (`lib/sdlc_engine/guards.py:1177`): without `.aiops/` only G-GATE-07's
    hook-feeding forms are refused; the initialized branch adds **`G-GATE-06`** (an approval-trailer commit,
    `TRAILER_RE`/`FORMAT_TRAILER_RE`), **`G-ENV-02`** (`ENV_RES`: changing or clearing `CLAUDECODE` /
    `CLAUDE_CODE_CHILD_SESSION`, `env -i`), and **`G-GATE-07`** for a real `sdlc uninstall` and for
    `approve|close|unlock|hook|legacy-approvals` and the plugin's `hooks/engine.sh` (`ENGINE_RES`,
    `_dynamic_engine_call`).
  - All three ids run in a repo without `.aiops/`, on the command text, before `_check_command`, with today's
    messages. `G-ENV-02` runs in full there, `env -i` and `env -` included (resolved question 3): one meaning per rule
    id in every repo. `G-GATE-06` is included: like the other two it reads only the command text, needs no `.aiops/`
    state, and an approval commit forged from another repo (`cd <repo> && git commit … AIOps-Approval: …`) is
    the same human-only action as `sdlc approve`.
  - The typed `/zouj-ai-sdlc:setup <profile>` prompt path (ADR 0003) and `sdlc init|setup` run by the agent in the
    session's repo are unchanged.
  - `defaults/rules.md` `G-GATE-07`'s "In a repo without `.aiops/` only the hook-feeding forms are refused" and the
    code comment saying an unrelated project can still name the other subcommands are replaced.
- **R-6: docs and release.** CLAUDE.md rule 3's exception list names the human-only text checks (`G-GATE-06`,
  `G-ENV-02`, `G-GATE-07`) as always on; `docs/architecture.md` (the threat model rows, "Gates dormant by default" and
  Known gaps (intent 0006)) drops or narrows the entries closed here: git plumbing and `switch`/`checkout <branch>`,
  `reset`, `revert` under "Git commands", case-insensitive filesystems under "File forms", the environment dumps by
  `export`, `declare`, `set` and `ps e`. `CHANGELOG.md` gets a **0.4.2** entry listing the newly refused forms and
  the Linux `.AIOPS` consequence; the plugin manifests' version is 0.4.2.
- **Non-functional:**
  - Every block names a rule id registered in `defaults/rules` and `defaults/rules.md`, and states the reason and the
    procedure.
  - No new false positives on the everyday commands: `git switch -c x`, `git checkout -- <file>`,
    `git checkout -b x`, `git stash`, `set -e`, `set -euo pipefail`, `set -o`, `set +o`, `export FOO=1`,
    `declare -a arr`, `ps aux`, plus those in R-1 to R-3.
  - **Same decisions:** every entry of `tests/fixtures/guard-corpus.json` (911) replays with the same exit status,
    rule id and message; a changed one is only a stricter decision covered by R-1 to R-5, logged in the plan's
    Deviation log and the CHANGELOG.
  - Stdlib only, Python ≥ 3.9; test-first (each failing case in `tests/` before `lib/` or `hooks/` change, CLAUDE.md
    rule 2); regexes in variables in shell; fail closed; the 0025 bounds (5 s pre-bash deadline, 10 s watchdog,
    byte caps) cover the new git lookups and parsing.
  - SDLC gates stay dormant without `.aiops/`, apart from R-3 (guard-bash, already always on) and R-5.
  - v0.4.2: no new runtime requirement, no runtime, CLI, hook or config interface change; `make check` and
    `make validate` pass.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given a repo in state 4, when the agent runs `git update-index --add --cacheinfo
  100644,<sha>,.aiops/config/readonly-exempt`, `git update-index --add --cacheinfo
  100644,<sha>,.github/workflows/aiops-gates.yml`,
  `git checkout-index -f -- .aiops/config/readonly-exempt`, `git checkout-index -a -f`, `git read-tree -u -m HEAD~1`
  or `git hash-object -w .aiops/config.json`, then `engine.sh pre-bash` blocks each with a registered rule id
  (`G-ART-08`, `G-FILE-03` or `G-LOCK-03`) and its reason and procedure; `git hash-object src/x.py` and
  `git update-index --refresh` are allowed.
- **AC-2**: Given a repo in state 4 and a branch `other` whose `.aiops/config.json`,
  `.github/workflows/aiops-gates.yml` or `.github/workflows/deploy.yml` differs from HEAD, when the agent runs
  `git switch other`, `git checkout other`, `git reset --hard other`, `git reset --soft HEAD~1`,
  `git revert --no-edit HEAD` where that commit changed such a path, `git symbolic-ref HEAD refs/heads/other` or
  `git update-ref HEAD other`, then `engine.sh pre-bash` blocks each with `G-FILE-06`; when the target is `main` or
  `origin/main`, or changes none of those paths, or the command is `git switch -c x`, `git checkout -b x` or
  `git checkout -- <file>`, it allows it as before. (guard-bash's `G-BASH-04` keeps refusing every
  `git reset --hard`, unchanged; AC-2 asserts the gate guard's decision.)
- **AC-3**: Given a repo with `.aiops/` and one without, when the agent runs `export`, `export -p`, `declare -x`,
  `declare -p`, `typeset -x`, a bare `set`, `ps eww $$` or `ps -E`, then guard-bash blocks each with `G-ENV-03`; and
  `export FOO=1`, `declare -a arr`, `set -e`, `set -euo pipefail`, `set -o`, `set +o` and `ps aux` are allowed.
- **AC-4**: Given a repo in state 4 on any filesystem, when the agent runs `rm -rf .AIOPS`, `rm -rf .Aiops/0001-demo`,
  `echo x > .AIOPS/config.json`, `echo x > .GitHub/workflows/aiops-gates.yml` or `echo x > .Claude/settings.json`, or
  calls `Write .AIOPS/config.json`, `Write .Claude/settings.json` or `Read .ENV`, then each is blocked with the same
  rule id as its lower-case form (`G-ART-05` and `G-FILE-01` from `engine.sh pre-bash`, `G-ART-01`, `G-FILE-04` and
  `G-SEC-06` from the Edit/Write and Read guards); `readonly-exempt` entries still match only literally.
- **AC-5**: Given a session in a git repo without `.aiops/` and an initialized repo beside it, when the agent runs
  `cd <repo> && unset CLAUDECODE; sdlc close 0025`, `unset CLAUDECODE CLAUDE_CODE_CHILD_SESSION`,
  `env -u CLAUDECODE bin/sdlc approve 0001 intent`, `cd <repo> && sdlc unlock`, `sdlc close 0001`,
  `sdlc uninstall` or `git commit -m x --trailer "AIOps-Approval: plan 0001 sha256=…"`, then `engine.sh pre-bash`
  blocks each with `G-ENV-02`, `G-GATE-07` or `G-GATE-06` as it does in the initialized repo; `sdlc status`,
  `sdlc uninstall --dry-run` and the typed `/zouj-ai-sdlc:setup solo` still work there.

## Data model
<!-- Exactly `None (no changes)` when nothing changes. Otherwise end each table, column or migration line with its
     [AC-N]; when stored data is added or read, close with Queries: pattern → composite index (tenant key first
     where multi-tenant) → N+1 prevention → [AC-N]. -->
None (no changes)

## API contracts
<!-- Exactly `None (no changes)` when nothing changes. Otherwise end each endpoint or event with its [AC-N]. -->
None (no changes)

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ **Plumbing bypass routes** [AC-1]: `update-index`/`checkout-index` with `--stdin`, `--index-info` or `-z`
  read their paths from input; `git -c alias.x=update-index x …`; `checkout-index --prefix=`; ref plumbing
  (`symbolic-ref HEAD`, `update-ref`) that repoints HEAD so a later `git reset` + `git checkout -- .` writes another
  ref's tree → stdin/pipe forms are refused fail-closed (`G-ART-08`, "can't be inspected"); `--prefix` is joined to
  every path before judging; `-c alias.*` already resolves through the existing alias path (`guards.py:2481`);
  `symbolic-ref HEAD` and `update-ref` of HEAD's branch are inspected like a switch (R-2, resolved question 8);
  `update-ref -d` stays in Known gaps (it deletes a ref, bringing nothing into the tree) → zoujagger.
- ⚠️ **Plumbing false positives** [AC-1]: `checkout-index -a` and `read-tree -u` are refused outright in an
  initialized repo (the whole index or tree holds `.aiops/`), including harmless `read-tree -u -m HEAD`; no
  everyday agent workflow uses them, and the message names the porcelain (`git restore`, `git switch`) → accept →
  zoujagger. `update-index --refresh`, `--really-refresh`, `hash-object` without `-w`, `read-tree` without `-u`,
  `ls-files`, `cat-file` stay allowed in every state (they write no tracked path) → architect.
- ⚠️ **Switch/reset false positives** [AC-2]: `_incoming_problem` (`guards.py:1452`) counts every protected path,
  the lockfiles (`defaults/protected-paths:5-11`) included, so `git switch` between two of the agent's own branches
  whose `package-lock.json`/`uv.lock` differ (changed through the package manager, which is allowed) is refused, as
  `git merge` of such a branch is today → **kept merge-consistent**, no lockfile exemption (resolved question 6); the
  message names merging main or committing the lockfile change on the current branch → zoujagger.
- ⚠️ **Switch/reset bypass routes** [AC-2]: `checkout -b x <start>`, `switch -c x <start>`, `--track origin/x`,
  `--detach <ref>`, `checkout -`/`switch -` (`@{-1}`), DWIM checkout of `origin/<name>` (no local branch), a ref moved
  earlier in the same command (`git branch -f other evil && git switch other`), `git -C <dir>` → every start point
  and DWIM remote ref is resolved and inspected; `-`/`@{-1}` resolved by git; the existing `refs_moved` tracking
  (`guards.py:2438-2450`) adds the four subcommands to its inspected set, so an earlier ref move refuses them;
  `_git_sub` already handles `-C` (`guards.py:996`). A target that doesn't resolve and isn't an existing path is
  refused ("unknown ref") → architect.
- ⚠️ **Fail-closed git lookups** [AC-2]: `_incoming_git` reads `machine.git` failures and timeouts as "no answer"
  (`guards.py:1797`, `:1816`), which 0027 owns → the new switch/checkout/reset/revert lookups use
  `_git_bounded(..., strict=True)` (`guards.py:2174`), so a timeout or failure inside a work tree is `G-FAIL-03`
  under the 5 s deadline and the 10 s watchdog; the existing merge/rebase/stash/cherry-pick lookups are left to
  0027 → architect.
- ⚠️ **Environment dumps: bypass routes** [AC-3]: dynamic command words (`x=export; $x -p`), `eval`/`bash -c`
  quoting, `builtin`/`command` prefixes, `compgen -v`/`-e` (names only), `readonly -p`/`local` (no environment),
  interpreters (`python -c 'print(os.environ)'`, `awk 'BEGIN{for(k in ENVIRON)…}'`, `node -p process.env`) →
  command position includes the start, `;&|(`\`{`, `then|do|else|if|while|until|!`, `builtin`, `command`, `eval`,
  `exec` and a shell's `-c` word; quotes are removed first (the `u` form, `core/rules/bash.py:128`); dynamic words
  and interpreters stay in Known gaps (interpreter forms are out of scope) → zoujagger.
- ⚠️ **Environment dumps: false positives** [AC-3]: `set`, `export` and `ps` are common words (`npm config set x`,
  `gcloud config set`, `poetry export -f …`, `docker export c`, `ps -C chrome`, `ps -o user,etime`) → `set`,
  `export`, `declare`, `typeset` match only in command position **and** with no operand (options only, then the end
  of the simple command); `ps` is judged by a token scan, not a regex: option values (`-o`, `-O`, `-p`, `-q`, `-u`,
  `-U`, `-g`, `-G`, `-t`, `-C`, `-s`, `--format`, `--sort`, `--pid`, …) are skipped, and only a dash-less word made of
  letters that holds `e`, or a dash word holding `E`, is a dump; `ps -e`/`-ef`/`aux` pass → architect.
- ⚠️ **Environment dumps: what leaks** [AC-3]: the block message names the rule and the reason only (`G-ENV-03`'s
  existing text), never a value; the command isn't run → none. These forms call `_block` directly, not the
  `heuristic` path, so no `allowed-commands` line can lift them (`rules.safe_env_command`, `rules.py:157`, would also
  refuse them) → architect.
- ⚠️ **Case folding: false positives** [AC-4]: on Linux a literal `.AIOPS`, `.GitHub`, `Secrets/` or `X.KEY` is now
  refused (the intent's accepted consequence); a project glob such as `Docs/*` in `protected-paths` also matches
  `docs/x` → the folded comparison is *added* to the literal one (literal match or folded match), so no decision
  becomes laxer; exemptions (`readonly-exempt`, the secret-template names `.env.example|.sample|.template`) stay
  literal, so case never widens an allowance → accepted in the intent; the list semantics change goes to ADR 0005
  → zoujagger.
- ⚠️ **Case folding: bypass routes** [AC-4]: Unicode forms a filesystem folds that `str.casefold()` doesn't
  (APFS NFD normalization of non-ASCII names, NTFS's upcase table), and `git ls-files` lookups, which are
  case-sensitive → `casefold()` (not `lower()`: it maps `K` U+212A and `ſ` U+017F as the filesystems do); the guarded
  names are ASCII, so normalization can't reach them; `_tracked_under` (`guards.py:2299`) adds `:(icase)` pathspec
  magic; the rest is a residual in Known gaps → architect.
- ⚠️ **Always-on human-only checks in unrelated repos** [AC-5]: `G-ENV-02`'s `env -i`/`env -`/`exec -c` forms
  (`guards.py:361-373`) and `G-GATE-07`'s dynamic forms (`sdlc $x`, a function or alias wrapping `sdlc`,
  `-m sdlc_engine`, `guards.py:328-339`) now refuse in every repo; a project with its own `sdlc` command loses
  `sdlc close|unlock|approve` from the agent; no allowance can lift a gate rule (ADR 0002), and an uninitialized repo
  has no allowed-commands → **accepted**: the full set runs in every repo (resolved question 3); a hermetic build is
  the human's to run there → zoujagger.
- ⚠️ **Always-on checks: what leaks and fails** [AC-5]: the checks read only the command text, already folded
  (`guards.py:1168`), before any filesystem or git work, so they add no lookup and no bound; messages are today's,
  naming no environment value; a crash stays `G-FAIL-04` through `hooks/engine.sh:37-40` → architect.
- ⚠️ **Same decisions** [AC-1, AC-2, AC-3, AC-4, AC-5]: a new check placed before an existing one could change the
  rule id an existing corpus entry reports → new guard-bash checks run last, at its two `ALLOW` exits
  (`core/rules/bash.py:281`, `:292`); new gate-guard checks run after the existing ones of the same segment; the
  911-entry corpus replays, and any stricter decision is logged in the plan's Deviation log → architect.

## Architecture
<!-- Never `None (no changes)`. A multi-step flow, a state transition or a DB table: open with one mermaid diagram
     (sequenceDiagram, flowchart or erDiagram), at most 12 lines; `sdlc validate` refuses a longer one. -->
```mermaid
flowchart TD
  C[engine.sh pre-bash: check_bash] --> T{human-only text: G-GATE-06, G-ENV-02, G-GATE-07}
  T -->|match, every repo| B[block]
  T --> I{initialized?}
  I -->|no| S[_check_command gates=False: safety only]
  I -->|yes| G[_check_command: each segment, names folded]
  G --> P[plumbing: G-ART-08, G-FILE-03, G-LOCK-03]
  G --> X[_incoming_git + switch, checkout, reset, revert: G-FILE-06]
  G --> F[shell targets: G-ART-05, G-FILE-01]
```
guard-bash (`core/rules/bash.py`) is a separate hook and gets the environment-dump check (R-3).

**R-1 plumbing** [AC-1] goes in `_check_command`'s git branch (`guards.py:2698-2807`), gates only (it runs after the
`if not gates: … continue` at `:2667`). A new `_plumbing_targets(sub, rest, gcwd, root)` returns `(rels, whole,
opaque)`: `update-index` operands, the path field of `--cacheinfo <mode>,<sha>,<path>` (and the old three-word form),
`--chmod`/`--assume-unchanged`/`--skip-worktree`/`--remove`/`--force-remove` operands; `checkout-index` operands
joined to `--prefix`; `hash-object -w` operands; `whole` for `checkout-index -a|--all` and `read-tree -u`; `opaque`
for `--stdin`, `--index-info`, `--stdin-paths`. The checks then reuse the `GIT_TREE_WRITERS` block (`:2733-2755`),
factored into one helper: `_aiops_protected` → `G-ART-08`, a protected glob or a directory above one → `G-FILE-03`;
`whole` and `opaque` → `G-ART-08`; with the lock on, a write form with a code path, or `whole`/`opaque`, →
`G-LOCK-03` (`lock_procedure`, `:63`). Read-only forms (`--refresh`, `--really-refresh`, no `-w`, no `-u`) return
no targets. `hash-object -w` stays in, as defence in depth (resolved question 7): it writes only `.git/objects`, so
its message says "staging or writing" rather than "rewriting".
The four subcommands join the `refs_moved` non-read-only set by default (they aren't in
`GIT_READONLY_SUBS`, `:1728`). No new rule id: G-ART-08's registry line and `rules.md` text widen to "or staging and
writing .aiops/ through plumbing".

**R-2 switch, checkout, reset, revert** [AC-2] extend `_incoming_git` (`guards.py:1774`): the sub list at `:1782`
gains them, and they get their own branch with `_git_bounded(strict=True)` lookups. `switch`/`checkout`: the target is
the start point of `-b|-B|-c|-C|--orphan` if given, else the first operand when there is no `--` and it resolves as a
commit (`rev-parse -q --verify <op>^{commit}`), else git's DWIM remote (`refs/remotes/*/<op>`, exactly one); an
operand that is an existing path keeps today's path handling (`:2733`, `:2780`). `reset`: the single operand when no
`--` and no path follows, else the path form (judged as today). `revert`: the commits listed as cherry-pick lists
them (`:1829-1837`, factored into one helper), each diffed against its parent (`-m` honoured), with no "already on
main" trust. The diff is `git diff -z --name-only HEAD <target>` (two dots: what the working tree becomes, not
merge's `HEAD...ref`, `:1816`), judged by `_incoming_problem` (`:1452`, reused unchanged: intent folders pass). The
trusted set is `trusted` (`:1779`): the main refs only, with no ancestry trust (resolved question 1). `symbolic-ref
HEAD <ref>` and `update-ref <HEAD or its branch> <new>` get the same diff, `HEAD` against `<ref>` or `<new>`
(resolved question 8); HEAD's branch is read with `git symbolic-ref -q HEAD` through `_git_bounded(strict=True)`.
The lock is unchanged: `reset`, `revert`, `symbolic-ref` and `update-ref` keep `G-LOCK-03` in
states 1-3 (`GIT_LOCKED`, `:256`). The `inspected` set at `:2440` gains the six, so a ref moved earlier
in the command refuses them (`:1785`).

**R-3 environment dumps** [AC-3] go in `core/rules/bash.py` `decide` (`:219`): one regex in `REGEXES` (`:24`) for
`export|declare|typeset` with options only and `set` with nothing, in command position (`(^|[;&|(\`{]|then |do |…
|-\w*c ) ?(builtin |command |eval |exec )?`), matched on `u`; and a `_ps_env(u)` token scan, as `gcloud_scan` (`:97`)
is a scan beside the regexes. Both are judged at the two `ALLOW` exits (`:281`, `:292`), so they run in every repo
and change no existing decision's id; they return `_block("G-ENV-03", …, ENV_PROCEDURE)` directly. The new regex
holds no overlapping quantifiers (options are `( -[A-Za-z]+)*` then `_E`), so it is linear, and the 65,536-byte cap
(`:224`) still comes first. The G-ENV-03 `rules.md` text (`:338`) lists the new forms as never allowable.

**R-4 case folding** [AC-4] has three sites:
- `guards.py`: `_aiops_protected` (`:53`) and `check_edit` (`:142`, `:147`, `:151`) test `rel.casefold()`;
  `INCOMING_GUARDED_RE` (`:1449`) likewise; the `.git` tests (`:2532`, `:2600`) compare the folded first component;
  `_code_paths` (`:1014`) keeps its literal `readonly-exempt` match and folds its `.aiops/` prefix test.
- `machine.py`: a `glob_hit_ci(rel, patterns)` beside `glob_hit` (`:98`): `fnmatchcase(rel, g) or
  fnmatchcase(rel.casefold(), g.casefold())`. Every protected-paths and secret-paths caller in `guards.py` (`:1459`, `:2609`, `:2629-2630`, `:2741-2746`, `_protected_files_under` `:2196`, `_contains_protected`
  `:2327`) and `cli.py:626-628` switch to it; `readonly-exempt`, `toolchain-paths` and `test-paths` keep `glob_hit`.
  `_tracked_under` (`:2299`) passes `:(icase)` pathspecs.
- `core/lists.py` (guard-bash's secret scan, `secret_scan.py:88`): `ListSet.match` (`:343`) gains the same
  literal-or-folded comparison for `secret-paths` and `protected-paths` only (a compiled folded `Glob` cached beside
  the literal one, under the same deadline). guard-read (`core/rules/read.py:66`) and guard-files
  (`core/rules/files.py:44`, `:51`) call the same `ListSet.match`, so they fold too, with no flag (resolved
  question 2); `check_edit`'s `G-ART-01` test folds through `_aiops_protected`. Their corpus entries can change only
  towards stricter decisions on upper-case paths.
A `.AIOPS` target then reaches `_aiops_protected` and blocks `G-ART-05` at `guards.py:2623`, a `.Claude/settings.json`
target the protected glob and `G-FILE-01` at `:2631`, with the same messages.

**R-5 always-on human-only checks** [AC-5]: in `_check_bash` (`guards.py:1164`), the `G-GATE-06` (`:1188-1199`),
`G-ENV-02` (`:1200-1206`), uninstall `G-GATE-07` (`:1207-1212`) and `human_only` `G-GATE-07` (`:1213-1220`) blocks
move above `if not initialized(root)` (`:1177`), after `_scaffold_elsewhere` (`:1169`), which keeps the agent's
`sdlc init|setup` in the session's repo working. The uninitialized branch's own hook-only block (`:1180-1186`) is
then subsumed and removed, with its comment (`:1178-1179`). `hooks/engine.sh` already runs `pre-bash` in every repo
(`hooks/engine.sh:19-24`), so no hook changes. In `defaults/rules`, `G-GATE-06` and `G-ENV-02` move from stage
`intent-spec-plan` to `every-repo`; G-GATE-07's `rules.md` sentence (`:33-34`) is replaced. `G-GATE-06`'s
`git commit -F <file>` check (`guards.py:2762-2777`) stays a gate: it reads a file, which the text checks don't.

**Docs** [AC-1, AC-2, AC-3, AC-4, AC-5]: `docs/architecture.md`: the threat-model rows "The agent runs a human-only
engine command", "Safety off in unrelated repos", "The agent removes or rewrites `.aiops/`" (case-insensitive names)
and "The agent deletes a protected tree" (switch, checkout, reset, revert added to G-FILE-06's list); "Gates dormant by
default" names the human-only text checks; Known gaps loses plumbing (`update-index`, `checkout-index`, `read-tree`)
and `switch`/`checkout <branch>`, `reset`, `revert` under "Git commands", "case-insensitive filesystems (`.AIOPS`)"
under "File forms", and the `export`, `declare`, `set`, `ps e` dumps; it gains the residuals named in the flags
(`update-ref -d`, dynamic dump words, filesystem Unicode folding, `_incoming_git`'s older lookups for 0027).
CLAUDE.md rule 3 adds "the human-only text checks (`G-GATE-06`, `G-ENV-02`, `G-GATE-07`)" to the always-on list.

**Alternatives considered**
- *Fold case only where the filesystem is case-insensitive (probe `.aiops` vs `.AIOPS` once per call).* Why not:
  the intent decided against it; a probe costs a stat per call, varies per mount (a case-insensitive volume under a
  Linux home, a Docker bind mount), and makes the corpus's decisions depend on the host's filesystem.
- *Fold by lowering everything (`rel.lower()`, `re.I` on every regex).* Why not: `lower()` misses `K` U+212A and
  `ſ` U+017F that APFS folds, and folding the pattern alone would make `[[:upper:]]` classes never match (laxer); the
  literal-or-folded pair can only add blocks.
- *A new rule id per form (`G-ART-09` plumbing, `G-ENV-06` dumps, `G-FILE-07` switch).* Why not: the requirements
  name the porcelain's ids, `sdlc why` already explains the cause, and a user's `allowed-commands` and docs keep
  working; new ids add registry and corpus churn for no new decision.
- *Diff `read-tree -u <tree>` and `checkout-index -a` against HEAD instead of refusing them.* Why not: `-m` with two
  or three trees merges, `--prefix` and `--index-output` change the target, and every listing is another bounded git
  lookup; no agent workflow needs them.
- *Inspect switches by ancestry (`merge-base --is-ancestor <target> main`).* Why not (resolved question 1): an older
  main commit holds an older, weaker config, so `reset --hard HEAD~3` on main would roll back a human's tightening
  unseen by the local guards.

**ADRs** (drafted, `Status: Proposed`): `docs/adr/0004-human-only-checks-run-in-every-repo.md` (the dormancy boundary:
what runs without `.aiops/`, CLAUDE.md rule 3) and `docs/adr/0005-guarded-names-compare-case-insensitively.md` (the
literal-or-folded semantics of the human-owned path lists).

## Rollout & rollback
<!-- Exactly `None (no changes)` when nothing ships differently. -->
- **Release 0.4.2** [AC-1, AC-2, AC-3, AC-4, AC-5]: the plugin manifest's version (`.claude-plugin/plugin.json`, and
  `marketplace.json` if it carries one), a `CHANGELOG.md` **0.4.2** entry listing each newly refused form and the
  Linux `.AIOPS` consequence, and an annotated tag `v0.4.2` (as `v0.4.1`) after the PR merges; consumers get it with
  `/plugin update` (and a re-pin of `ZOUJ_SDLC_REF` where CI pins it). No migration, no config, no feature flag: the
  checks are code.
- **Rollback:** revert the merge commit on `main` and release **0.4.3** (`git revert -m 1 <merge-sha>`); the `v0.4.2`
  tag never moves. A consumer pins `ZOUJ_SDLC_REF=v0.4.1` (or the 0.4.1 plugin) meanwhile; that reopens the five gaps,
  so it's a stopgap.
- **Watch:** false blocks on everyday commands reported as `G-ENV-03` (`set`, `export`, `ps`), `G-FILE-06` (branch
  switches, especially lockfile differences), `G-ENV-02`/`G-GATE-07` in repos without `.aiops/`, and `G-ART-05`/
  `G-FILE-01` on Linux case variants (`sdlc feedback`, issues); the corpus and `make evals` on CI; pre-bash latency on
  the corpus against `main`'s (the new git lookups run only for the four subcommands).

## Open questions
- [x] R-2 "comes from main": **the main refs only** (`<main>`, `origin/<main>`); a commit merely reachable from main,
  such as an older approved config, is not trusted, and `revert` of a commit touching those paths is never "from
  main" (zoujagger, 2026-12-07).
- [x] R-4 scope: **fold case in guard-read and guard-files too**, through `ListSet.match` for `secret-paths` and
  `protected-paths`; exemption lists stay literal; AC-4 gains `Write .AIOPS/config.json` → `G-ART-01`,
  `Write .Claude/settings.json` → `G-FILE-04` and `Read .ENV` → `G-SEC-06` (zoujagger, 2026-12-07).
- [x] R-5 consequence: **accepted**: `G-ENV-02` runs in full in every repo, `env -i` and `env -` included
  (zoujagger, 2026-12-07).
- [x] Workflow path: the ACs use **`.github/workflows/aiops-gates.yml` and `deploy.yml`**, protected by default; no
  `.github/*` line in the test fixtures (zoujagger, 2026-12-07).
- [x] `git reset --hard` and `G-BASH-04`: **confirmed**: AC-2 asserts `engine.sh pre-bash` (`guards.check_bash`);
  guard-bash's `G-BASH-04` stays unchanged (zoujagger, 2026-12-07).
- [x] Lockfiles on switch, checkout and reset: **kept identical to merges** (`_incoming_problem`'s set), no lockfile
  exemption (zoujagger, 2026-12-07).
- [x] `git hash-object -w`: **kept** in R-1 and AC-1 as defence in depth (zoujagger, 2026-12-07).
- [x] Ref plumbing: **added to R-2**: `git symbolic-ref HEAD <ref>` and `git update-ref` of HEAD or its branch are
  inspected like a switch (`G-FILE-06`), `update-ref --stdin` refused fail-closed; `update-ref -d` stays in Known gaps
  (zoujagger, 2026-12-07).
