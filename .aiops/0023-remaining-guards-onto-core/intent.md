---
id: 0023
title: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups
status: Approved
owner: zoujagger
initiator: zoujagger
source: request to move guard-bash, guard-deploy and guard-tests onto the governance core, delete hooks/lib.sh, fix the flaky timing test and close 0022's two MEDIUM security follow-ups, 2026-12-01; .aiops/0022-hook-governance-core/intent.md (Out of scope, "Next intent (0023)"); .aiops/0022-hook-governance-core/review.md (round 3, Recommended follow-ups 1 and 2); .aiops/0022-hook-governance-core/plan.md (risk row on the flaky TestLockForms timing test)
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T12:28:34Z
approved-via: cli
approved-sha256: 6a63b872dd7a0fb37678cb5f3008f45678fa725afe8ae4ce22c8234720aee685
---

# Intent: Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

<!-- State 1 BRAINSTORMING. Written from a clarification interview (2026-12-01). The second of the three intents
     zoujagger split from the hook-governance request (0022 → 0023 → 0024). Decisions taken in the interview: one
     intent with exactly five outcomes; post-edit-format.sh and stop-verify.sh, which also source lib.sh, move too,
     so lib.sh is deleted outright here; 0022 review's LOW pattern-syntax items stay out.
     approved-* fields are stamped by the human approval; agents never write them. -->

## Problem
0022 moved the read and file guards onto the harness-neutral core (`lib/sdlc_engine/core/`), but half of the runtime
governance is still in bash, and its review left two MEDIUM security findings and one flaky test. Evidence:

- **The rules still live in two languages.** `hooks/guard-bash.sh` (161 lines), `guard-deploy.sh` (80) and
  `guard-tests.sh` (77) each `source hooks/lib.sh` (340 lines: `json_get`, `real_path`, `lexical_path`, `read_list`,
  `match_list`, `glob_match`, `secret_scan`, `allowance`, `is_test_path`, `aiops_enabled`, …) and parse Claude Code's
  hook JSON themselves. The core already has its own `paths.py` and `lists.py`, so path resolution and pattern-list
  matching now exist twice, the drift 0022 set out to end. A second-agent adapter (intent 0024) can't reuse these
  three guards' rules while they're bash.
- **lib.sh has two more users.** `hooks/post-edit-format.sh` and `hooks/stop-verify.sh` source it for
  `aiops_enabled`, `hook_profile` and `json_get`, so the file can't simply be deleted once the guards move.
- **[MEDIUM, 0022 review round 3, pre-existing on main] the bash secret scan's glob expansion is unbounded.** In
  `lib/sdlc_engine/secret_scan.py`, `_expand` calls `glob.glob` and `ancestor_hit` calls `os.scandir` outside the
  deadline. For `grep -l zz /*/*/*/*/*/*; cat ~/.ssh/id_ed25519` the review measured depth 5 (272k paths) at 4.4 s
  before G-FAIL-03 blocked it, and depth 6 running past 115 s, beyond Claude Code's 60 s hook timeout: the call goes
  through (fail open). This contradicts `docs/architecture.md`'s "a guard blocks before Claude Code's hook timeout".
- **[MEDIUM, 0022 review round 3, pre-existing on main] a template-named symlink lets Grep and Glob through.**
  `core/rules/read.py` `_check` (the review's lines 217-218) decides template-ness (`*.pub`, `.env.example`) on the
  path as given, so a link `keys.pub` → `~/.ssh` skips the `<form>/x` directory probe for every resolved form.
  Reproduced on 0022's HEAD and on main: Grep and Glob on `keys.pub` exit 0, the same link under a plain name gives
  G-SEC-06, and Read of `keys.pub/id_ed25519` is blocked.
- **A flaky timing test turns `make check` red.** `TestLockForms.test_dotted_tokens_cost_like_plain_ones`
  (`tests/test_shell_hooks.py`, around line 2294; it runs `guard-bash.sh`) subtracts two wall-clock runs and bounds
  the result at 1.5 × plain + 1 s. The 0020 review flagged it (1.08 s against a 1.39 s bound: "may flake on a loaded
  CI runner"), and the 0022 plan logged it as a medium-likelihood risk deferred to this intent, a red run being
  rerun and logged.

## Desired outcome
- **guard-bash, guard-deploy and guard-tests are decided by the core.** Every call they allow or block today gets the
  same verdict, rule id and message after the change; a decision may only become stricter, and each such change is
  logged (as 0022's R-8 required).
- **`hooks/lib.sh` is gone.** No hook sources it, and what `post-edit-format.sh` and `stop-verify.sh` needed from it
  is provided by the engine or the core.
- **The test suite has no timing flake.** `TestLockForms.test_dotted_tokens_cost_like_plain_ones`, or what replaces
  it, gives the same result on every run while still catching the slowdown it was written for.
- **A short glob can't outlast the hook timeout.** A command whose words expand to a huge tree (`/*/*/*/*/*/*`) is
  blocked with G-FAIL-03 well before Claude Code's 60 s hook timeout instead of being let through.
- **A template-named link to a secret directory is refused.** Grep and Glob on a path such as `keys.pub` or
  `.env.example` that resolves to a secret directory (`keys.pub` → `~/.ssh`) are blocked with G-SEC-06, as the same
  link under a plain name is today.

## Users & systems affected
- **Users:** everyone with the plugin enabled (guard-bash's and guard-deploy's safety rules run in every repo,
  `.aiops/` or not); agents and humans under the `/fix` test lock (guard-tests); maintainers who change a rule; later,
  users of a second coding agent (intent 0024).
- **Systems:** `hooks/guard-bash.sh`, `guard-deploy.sh`, `guard-tests.sh`, `lib.sh`, `post-edit-format.sh`,
  `stop-verify.sh`, `hooks/hooks.json` (entries kept), `lib/sdlc_engine/core/` (rules, lists, paths),
  `core/rules/read.py`, `adapters/claude_code.py`, `secret_scan.py`, `guards.py`, `cli.py`'s hook dispatcher,
  `defaults/rules*`, `tests/test_shell_hooks.py`, `tests/test_core*.py`, `tests/fixtures/guard-corpus.json`,
  `docs/architecture.md`, `docs/enforcement.md`.

## Constraints
- **Stdlib only, Python ≥ 3.9** (CLAUDE.md rule 3); the adapters run the engine as 0022's do (`/usr/bin/python3 -I`).
- **Test-first** (CLAUDE.md rule 2): the failing case or the parity case exists in `tests/` before `lib/` or `hooks/`
  changes.
- **Fail closed** at every layer (G-FAIL-*): a guard that can't run the engine, crashes or is signalled blocks.
- **Shell adapters stay thin;** what remains in shell runs on Bash 3.2.
- **Safety guards always on** without `.aiops/` (secrets, force-push, history, production deploys); the SDLC gate
  rules stay dormant there.
- **No weaker decision:** same verdicts, rule ids and messages; stricter only if logged. Every block states the reason
  and the procedure, and keeps its `sdlc why` entry.
- **Latency no worse than today** for a Bash, Edit or Write call through the moved guards.

## Out of scope
- 0022 review's LOW pattern-syntax items: multi-character collating symbols (`[[.space.]]`) and the locale semantics
  of `?` and ranges.
- 0022's other LOW and MINOR follow-ups (a fixed environment for `aiops_enabled`'s git, the PATH-python fallback in
  the adapters, the dead range branch and `compile_glob` alias), unless trivially on the way.
- **Next intent (0024):** an adapter for a second coding agent.
- Collapsing `hooks.json` to one engine entry per event.
- Intent 0006's shell-parse residuals, and the quadratic guard-bash tokenizer residual unless the move fixes it on
  the way.

## Open questions
- [ ] **The corpus for the three moved guards:** extend `tests/fixtures/guard-corpus.json` by recording guard-bash,
  guard-deploy and guard-tests on main before the move (as 0022 did for read and files), or rely on the existing
  shell-hook tests alone? (zoujagger)
- [ ] **What happens to `post-edit-format.sh` and `stop-verify.sh`:** they run `make`, so do they stay as thin shell
  scripts calling the engine for `aiops_enabled`, the profile and the payload, or does the engine run `make` itself?
  Decided in the spec. (zoujagger)
- [ ] **The glob bound's shape:** a deadline check while expanding, a cap on the number of expanded paths, or both;
  and what limit (time or count) counts as "well before" the 60 s hook timeout. (zoujagger)
- [ ] **The flaky test's replacement:** compare medians over several runs, an absolute ceiling, or a deterministic
  measure of the work done (no wall clock) — and whether the same treatment applies to the other wall-clock tests
  in `TestLockForms` (e.g. `test_guard_bash_many_dotted_tokens_are_quick`). (zoujagger)
- [ ] **guard-deploy's 65536-byte refusal (G-FAIL-05) and its regexes:** keep the same cap and patterns byte for
  byte, or may the Python version lift the cap since its matching isn't quadratic? Lifting it would allow more, so
  it would need an explicit decision. (zoujagger)
