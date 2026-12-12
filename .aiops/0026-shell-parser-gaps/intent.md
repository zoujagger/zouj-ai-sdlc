---
id: 0026
title: Close the shell-parser gaps carried from the 0006 draft
status: Approved
owner: zoujagger
initiator: zoujagger
source: the 0006 draft (branch feat/0006-parser-gaps, 3a3f590), from the 0005 security review round 1 (2026-11-06); re-verified on main 9999e96 (v0.4.1) on 2026-12-07; docs/architecture.md (Known gaps (intent 0006)); scope split by zoujagger on 2026-12-07
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-07T17:20:34Z
approved-via: cli
approved-sha256: c3700927b066bb3dc2712051ca70f682ed2adaf5a43f7d630233b32a588a2900
---

# Intent: Close the shell-parser gaps carried from the 0006 draft

<!-- State 1 BRAINSTORMING. Supersedes the 0006 draft, which never reached main (its id was never used there). Each gap
     below was re-checked on main 9999e96 (v0.4.1) on 2026-12-07, with `guards.check_bash` in a state-4 scratch repo
     and `hooks/guard-bash.sh`. zoujagger split the scope on 2026-12-07: the 0025 bounds follow-ups are intent 0027. -->

## Problem
The 0005 security review found five classes of shell commands the guards' static parser doesn't model at all. 0025
left them out as coverage gaps, not bounds, and all five are still open on main (v0.4.1), as `docs/architecture.md`
(Known gaps (intent 0006)) still lists:
1. **Git plumbing writes the index and the working tree.** `git update-index --add --cacheinfo …,.aiops/config/readonly-exempt`
   (and the same for `.github/workflows/ci.yml`), `git checkout-index -f -- .aiops/config/readonly-exempt`,
   `git checkout-index -a -f`, `git read-tree -u -m HEAD~1` and `git hash-object -w .aiops/config.json` are all
   allowed.
2. **Switching what's checked out brings in another ref's config unchecked.** `git switch other`,
   `git checkout other`, `git reset --hard other`, `git reset --hard HEAD~1`, `git reset --soft HEAD~1` and
   `git revert --no-edit HEAD` are allowed in state 4. In states 1-3 and idle the lock already blocks `reset` and
   `revert` (G-LOCK-03), but not `switch` or `checkout`. G-FILE-06 inspects merges and cherry-picks this way, not these.
3. **Environment dumps outside `env`/`printenv`.** `export`, `export -p`, `declare -x`, `declare -p`, `typeset -x`,
   a bare `set`, `ps eww $$` and `ps -E` all pass guard-bash (exit 0), and they print the whole environment, tokens
   included.
4. **Guarded names are matched case-sensitively.** In state 4, `rm -rf .AIOPS`, `rm -rf .Aiops/0001-demo`,
   `echo x > .AIOPS/config.json`, `echo x > .GitHub/workflows/ci.yml` and `echo x > .Claude/settings.json` are
   allowed, while `rm -rf .aiops` blocks (G-ART-05). On a case-insensitive filesystem (default macOS, Windows), they
   reach the real `.aiops/`, `.github/` and `.claude/`.
5. **Human-only checks don't run from a repo without `.aiops/`.** From an uninitialized git repo,
   `cd <initialized repo> && unset CLAUDECODE; sdlc close 0025`, `cd <repo> && sdlc unlock`,
   `unset CLAUDECODE CLAUDE_CODE_CHILD_SESSION`, `sdlc close 0001`, `sdlc unlock` and
   `env -u CLAUDECODE bin/sdlc approve 0001 intent` are all allowed. From the initialized repo the same forms block
   (G-ENV-02, G-GATE-07). Signing still protects `approve`.

**Backstop today:** the key policy and the CI signer audit keep any of these from opening a gate silently, and CI
reads config from the base branch. The local guards are the deterrent this intent strengthens.

## Desired outcome
- **Git plumbing can't write what a shell write can't.** `update-index`, `checkout-index`, `read-tree -u` and
  `hash-object -w` are refused when they would write `.aiops/`, human-owned config, a protected path or code under the
  read-only lock.
- **`git switch`/`git checkout <branch>`, `git reset <ref>` (`--hard`, `--soft` and `--mixed`, the default) and
  `git revert` are inspected like merges (G-FILE-06):**
  refused when what they bring in changes `.aiops/config*`, install-state, `.claude/settings.json` or a protected
  path, unless it comes from main. Everyday switches that bring in no such change still pass.
- **Environment dumps by `export`, `declare`, `typeset`, a bare `set` and `ps e`/`ps -E` are refused by guard-bash**
  like `env`/`printenv`, in every repo with `.aiops/` or without, while setting a variable or a shell option still
  passes (`export FOO=1`, `set -e`, `set -o`, `set +o`).
- **Guarded names are compared case-insensitively on every filesystem:** `.AIOPS`, `.Aiops`, `.GitHub`, `.Claude`, and
  the protected and secret path globs, with no filesystem probe.
- **The human-only checks run in every repo:** G-ENV-02 (the env-marker forms) and G-GATE-07 (`close`, `unlock`,
  `approve`), the two rules the probe saw block in an initialized repo; the spec confirms whether any other human-only
  rule id belongs here. A session started in a repo without `.aiops/` can then no longer reach them in another repo, and
  the Known gaps entries this intent closes leave `docs/architecture.md`.

## Users & systems affected
- **Users:** every team relying on the local guards; macOS and Windows users (case-insensitive filesystems); anyone
  with the plugin installed user-wide (the human-only checks will run without `.aiops/`).
- **Systems:** `lib/sdlc_engine/guards.py`, `lib/sdlc_engine/core/rules/bash.py` (guard-bash), `hooks/engine.sh`
  dispatch for repos without `.aiops/`, `defaults/rules` and `rules.md` if a rule id is added, the guard tests,
  `tests/fixtures/guard-corpus.json` only if a decision becomes stricter, `docs/architecture.md` (Known gaps, threat
  model), CLAUDE.md rule 3, CHANGELOG.

## Constraints
- Test-first for `lib/` and `hooks/` (CLAUDE.md rule 2); regexes in variables in shell; Python stdlib only (≥ 3.9);
  fail closed.
- **SDLC gates stay dormant without `.aiops/`**, apart from the human-only text checks this intent adds. CLAUDE.md
  rule 3's exception list (today: the typed setup command, the safety guards, G-GATE-07's hook-feeding forms) must be
  widened to name them.
- Every block names a registered rule id and states the reason and the procedure.
- **No new false positives on everyday commands:** `git switch -c x`, `git checkout -- <file>`, `git checkout -b x`,
  `git stash`, `set -e`, `set -euo pipefail`, `set -o`, `set +o`, `export FOO=1`, `declare -a arr`, `ps aux`.
- **Same decisions** on the 911-entry guard corpus, or stricter ones logged in the plan.
- No new allowable rules (ADR 0002).
- Accepted consequence of the case decision: on Linux, a literal `.AIOPS` (a different directory there) is refused too.
- Released as **v0.4.2**: no runtime requirement and no runtime, CLI, hook or config interface changes.

## Out of scope
- **The 0025 bounds follow-ups, next intent (0027):** bounding `tarfile.getmembers` for `tar -x`; putting
  `_incoming_git` under the pre-bash deadline; the remaining quadratic regexes (`FORMAT_TRAILER_RE` when `AIOps-`,
  `Approval` and `git` are present, `ENGINE_EVENT_RE` on brace runs); the `cd` cap's absolute-path and `..` edge cases;
  the watchdog handler restore order; the two round-5 `CommandBound` test cleanups.
- The other Known gaps: git config keys and variables, downloads with an unknown name, the other file forms
  (`find -fprint`, `cpio -pdl`, `cp -s`), shell and subshell forms, the agent-started session, the shell scan's
  template and link handling, the two pattern matchers.
- Interpreter forms (`python -c`, `node -e`) and anything static parsing can't see.
- **Housekeeping:** once this intent is approved, the stale branch `feat/0006-parser-gaps` holds nothing it doesn't;
  the human can delete it (`git branch -D feat/0006-parser-gaps`).

## Open questions
- [x] `git switch|checkout <branch>` that changes `.aiops/config*`: **refuse** unless it comes from main, as G-FILE-06
  does for merges; switches with no such change pass (zoujagger, 2026-12-07).
- [x] Case-insensitivity: **always compare the guarded names case-insensitively**, no filesystem probe (zoujagger,
  2026-12-07).
- [x] Scope and release: **the five 0006 gaps only, in v0.4.2**; the 0025 bounds follow-ups are intent 0027
  (zoujagger, 2026-12-07).
- [x] `git reset --soft` and `--mixed` (the default) **count**, checked with `--hard`: moving HEAD or staging
  protected paths into the index brings in unapproved state, so they are checked fail-closed (zoujagger, 2026-12-07).
- [x] `ps e`/`ps -E` are judged by **guard-bash**, alongside `env`/`printenv`, so the leak protection applies in every
  repo, with `.aiops/` or without (zoujagger, 2026-12-07).
- [x] `set -o` and `set +o` are **allowed** (option toggles and listings, like `set -e`); only a bare `set` (no
  arguments) and the `export`/`declare`/`typeset` dump forms are refused (zoujagger, 2026-12-07).
