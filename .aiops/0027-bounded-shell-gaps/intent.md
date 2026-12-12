---
id: 0027
title: Close four of 0026's Known gaps under a two-round review limit
status: Approved
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-12 after the v0.4.2 release; docs/architecture.md Known gaps, entries "Left open by 0026's review round 13" (R13-4, R13-5, R13-7), "round 14" (R14-4), "round 17" (R17-1) and "round 4" (`xargs git rm`); .aiops/0026-shell-parser-gaps/review.md (rounds 13-20)
created: 2026-12-12
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-12T19:58:34Z
approved-via: cli
approved-sha256: 97e86b2a9827f48c26b2b2d697c5de40aae4c61d41633c222a64ce23944307ed
---

# Intent: Close four of 0026's Known gaps under a two-round review limit

<!-- State 1 BRAINSTORMING. Written from zoujagger's request of 2026-12-12, which fixed the scope, the invariants and
     the review limit; no interview was needed beyond the open questions below. Each gap is named in
     docs/architecture.md's Known gaps at v0.4.2 (4ff515b) and was reproduced by 0026's reviewers (rounds 13, 14 and
     17); the spec's red tests re-check each on main before any code changes. -->

## Problem
0026 shipped as v0.4.2 after 20 review rounds. From round 13 on, each round found another spelling or route of a
narrow fix, and two of the fixes (S40, S43) were themselves regressions that later steps undid. Its Known gaps still
name four classes of shell write that the gate guard (`engine.sh pre-bash`) doesn't judge, all also on main before
0026:
1. **`find -exec`/`-execdir` running a command other than a shell** (R13-4): `find out -maxdepth 0 -exec cp evil
   ~/bin/zz \;` and `-exec rm -rf .aiops/0001-csv-export \;` pass; only a shell under `-exec` is read.
2. **Process substitution** (R13-5): `cat <(cp evil ~/bin/zz)` and `cat <(rm -rf .aiops/0001-csv-export)` pass; the
   text inside `<(…)` and `>(…)` is read as words, not as a command.
3. **Git directories named on the command line but not judged** (R13-7, R14-4):
   `GIT_WORK_TREE=.claude git checkout HEAD -- settings.json` judges the pathspec against the repo root, not the work
   tree given; `GIT_INDEX_FILE=$HOME/bin/tool git add x` writes a binary index over a PATH tool; a prefix
   `GIT_DIR=<dir>` isn't judged as a written directory.
4. **Git porcelain paths under `/proc/self/cwd`** (R17-1): `cd .aiops && git -C /proc/self/cwd rm config.json` (also
   `checkout`, `clean`, `mv`, `add`, and `cd`/`pushd /proc/self/cwd` before git) passes, because the guard resolves
   `/proc/self/cwd` in its own process and judges the paths against the repo root.

The CHANGELOG's `[0.4.2]` heading is also dated 2026-12-07, though the release went out on 2026-12-12.

**Backstop today:** the key policy and the CI signer audit keep any of these from opening a gate silently. A write to a
PATH tool or `.git/hooks` could still capture the human's signing step (docs/architecture.md, Approval isolation), so
the local deterrent matters for the toolchain forms.

## Desired outcome
- **`find -exec`/`-execdir` with any command is judged like that command run on its own:** the forms in Problem 1 are
  refused with the rule the same command gets without `find`, in every repo.
- **A process substitution's command is judged like that command run on its own:** the forms in Problem 2 are refused
  with the rule the same command gets outside `<(…)`/`>(…)`, in every repo.
- **Git directories given on the command line are judged:** `GIT_WORK_TREE=<dir>` makes the pathspecs judged under
  that directory, and `GIT_INDEX_FILE=<path>` and a prefix `GIT_DIR=<dir>` are judged as write targets, as the forms in
  Problem 3 show.
- **Git porcelain paths under `/proc/self/cwd` are judged against the tracked cwd** (the forms in Problem 4), not the
  guard's own.
- **The release says exactly what was closed, and no more:** each AC is a table of pinned inputs and expected
  decisions; the threat model, Known gaps and CHANGELOG name only the pinned forms, and whatever stays open is named in
  Known gaps for 0028. The `[0.4.2]` heading reads 2026-12-12, and the change ships as **0.4.3**.

## Users & systems affected
- Users: every team relying on the local guards, including users with the plugin installed user-wide (the forms in
  Problems 1, 2 and 4 reach `~/bin` in every repo).
- Systems: `lib/sdlc_engine/guards.py` and `lib/sdlc_engine/shell.py` (the gate guard), `docs/architecture.md`,
  `CHANGELOG.md`, `.claude-plugin/plugin.json` (version 0.4.3), `tests/`. No hook, CLI, config or artifact-format
  change.

## Constraints
- **Additive only:** every new reading or check is an extra reading or an extra refusal (the union of readings, never a
  replacement), so no decision is laxer than v0.4.2 (4ff515b). The 921 tests and the 911-call guard corpus pass
  unchanged; a changed corpus decision is a stricter one, logged.
- **Hexagonal boundaries:** decisions stay in the core's rules and the gate guard; parsing helpers stay pure and
  deterministic (no environment, no harness payload).
- **Bounded claims:** every AC is a table of explicit inputs and expected decisions, never "all nested commands" or
  "every shell construct". The docs never claim complete Bash emulation.
- **Two review rounds at most (anti-spiral rule):** if round 1 finds a code issue or a regression, one bounded step
  fixes it and round 2 runs. If round 2 flags an unmodeled edge case that is also on main (v0.4.2), or a wording
  mismatch between docs and code, no more code is written: the docs are narrowed to what the passing tests pin, the
  residual form goes to Known gaps for 0028, and 0027 goes to merge.
- Engine code stays stdlib-only, Python ≥ 3.9; guards test-first; every block states its reason and procedure.

## Out of scope
- Every other Known-gaps entry of 0026 (git config files, aliases in the user's git config, `read-tree` without `-u`,
  the descriptor and `/proc` routes the written form doesn't show, exported git directories set by name, commands
  inside a double-quoted `$(…)`, `watch`/`parallel` quoted words, …): next intents.
- Round 20's LOW follow-ups of 0026 (the shared 5 s deadline in the CHANGELOG, private-use characters, rule ids of
  doubled readings): next intent.
- Interpreter writes (`python -c`) and any form static parsing can't see.
- `xargs <writer>` with paths read from input (`xargs git rm`, `xargs rm -rf`): for 0028, so everyday `xargs rm` isn't
  false-blocked (zoujagger, 2026-12-12).

## Open questions
- [x] `xargs <writer>` with paths from input (`xargs git rm`, `xargs rm -rf`, round 4's entry): **out of scope, for
  0028** (zoujagger, 2026-12-12), so everyday `xargs rm` isn't false-blocked.
- [x] Release: **0027 ships as 0.4.3 in this intent** (zoujagger, 2026-12-12), with the same release workflow as 0.4.2:
  the plugin manifest's version, a `[0.4.3]` CHANGELOG entry, and an annotated tag `v0.4.3` with a GitHub release after
  the merge.
