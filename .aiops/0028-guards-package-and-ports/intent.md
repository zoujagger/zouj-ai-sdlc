---
id: 0028
title: Split guards.py into a package and define the port contracts (0.4.4)
status: Draft          # Draft → Approved (human types `Intent Approved 0028`) · Closed
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-12 after the v0.4.3 release (the v0.4.4 milestone); lib/sdlc_engine/guards.py (4,486 lines) and lib/sdlc_engine/core/port.py at v0.4.3 (c1df8b6); docs/architecture.md "The governance core (ports and adapters)"
created: 2026-12-12
---

# Intent: Split guards.py into a package and define the port contracts (0.4.4)

<!-- State 1 BRAINSTORMING. Written from zoujagger's request of 2026-12-12, which fixed the goal, the invariants and the
     two-round review limit. The facts below were checked read-only on main at v0.4.3 (c1df8b6) on 2026-12-12; where
     the request and the repo differ, Open questions says so and proposes an answer. -->

## Problem
`lib/sdlc_engine/guards.py` is the gate guard (`sdlc hook pre-bash`, `pre-edit`): 4,486 lines, 128 functions and
about 135 constants in one module. One function, `_check_command`, is 712 lines. Git handling alone is about 41
functions, mixed in with path resolution, command semantics (`find`, `tar`, `patch`, `ln`, redirects), the human-only
text checks and the time bounds. Every 0026 and 0027 review round had to navigate the whole file. A reviewer or a new
contributor can't see where a concern starts or ends, and a change to one concern risks the others.

The governance core (`lib/sdlc_engine/core/`) has one port, `port.decide(ToolCall) -> Decision`, and one adapter,
`adapters/claude_code.py`. The contracts later work would implement aren't written down anywhere:
- what an adapter for another coding agent must provide;
- what a forge (GitHub today) provides to the CI audit;
- where a structured decision record would go.

So each later intent would have to infer them from the one implementation.

Facts checked at v0.4.3 that shape the work:
- **Callers.** `cli.py` imports `guards`, and so do `tests/test_guards.py`, `test_core.py`, `test_setup.py`,
  `test_playbook.py` and `tests/protected_oracle.py`. `protected_oracle.py` imports private names (`_secret_template`,
  `git`, `glob_hit`, `globs`).
- **Patched internals.** About 17 tests replace guards' internals with `mock.patch.object(guards, "<name>")`, for
  example `_rel`, `_fnmatch`, `_git_bounded`, `_strip_prefix`, `_expand`, `tokenize` and `WATCHDOG_SECONDS`. A patch
  on a package's facade doesn't reach a function that a submodule calls through its own namespace.
- **Import cost.**
  - Importing `guards` costs about 50 ms (`-X importtime`), and a full `python3 -I` import of it about 66 ms.
  - A bare `python3 -I -c pass` takes about 15 ms on the development machine (Python 3.14, WSL2).
  - The hook adapter path (`adapters/claude_code.py`, core only) takes about 24 ms and doesn't load `typing`.
  - `import typing` costs about 8 ms.
- **The forge today.** The CI audit (`sdlc validate --ci --base`, `approvals.audit`) reads git only: signers, config
  and the legacy list from the base ref. The GitHub specifics live in the workflow files. There is no decision log.
- **The Python floor.** The engine supports Python ≥ 3.9 (README, CLAUDE.md, `make typecheck`).

## Desired outcome
- **`guards` is a package of cohesive modules with no behavior change.** `lib/sdlc_engine/guards/` replaces
  `guards.py`, and its `__init__.py` keeps every name callers use today, private ones included. Every decision is
  byte-identical: the 930 tests pass, and the 911-call corpus replays with the same status, rule id and message.
- **The ports are written down.** `AgentAdapter`, `ForgeAdapter` and `AuditSink` are defined as minimal contracts
  next to `core/port.py`. `adapters/claude_code.py` conforms to `AgentAdapter`, and a test checks it. `ForgeAdapter`
  and `AuditSink` are contracts only, with no new runtime behavior.
- **No slower start.** Each split module and the ports add no import to the hook paths. The cold start of the guard
  hooks and of `sdlc hook pre-bash` stays within a stated margin of v0.4.3's, measured before and after the same way.
- **Released as 0.4.4.** The plugin manifest, `CHANGELOG.md`, `docs/architecture.md` (the module map and the ports)
  and `docs/roadmap.md` (the later adapter, forge and audit intents) describe the new layout and nothing more.

## Users & systems affected
- Users: contributors and reviewers of the engine. No change for plugin users: same hooks, rules, messages and CLI.
- Systems:
  - `lib/sdlc_engine/guards.py` becomes `lib/sdlc_engine/guards/`;
  - `lib/sdlc_engine/core/port.py`, plus a contracts module beside it;
  - `lib/sdlc_engine/adapters/claude_code.py`, for conformance only;
  - the tests' patch targets;
  - `docs/architecture.md`, `docs/roadmap.md`, `CHANGELOG.md`, `README.md` pins, `.claude-plugin/plugin.json`,
    `defaults/scaffold-history.json`.

## Constraints
- **Zero decision drift.** No rule, rule id, message, bound or order of checks changes. The 911-call corpus and
  `tests/test_core_parity.py` replay unchanged. A test may change only its import or patch target (a mechanical move,
  each one logged), never an expected decision.
- **Moves, not rewrites.** Code moves between files verbatim, except for imports. No function is renamed,
  re-signatured or merged. `shell.py` stays the tokenizer, and `core/` stays harness-neutral, with no module under
  `core/` reading a payload or the environment.
- **Stdlib only, Python ≥ 3.9.** No dependency is added.
- **Measured latency.** Import and hook timings are taken before the first move and after the last, by the same
  script, and recorded in the plan.
- **Bounded scope.** No new `G-*` rule, and none of 0027's residuals (`>&`/glued `>(…)`, `env -S`, `xargs`, …).
- **Two review rounds at most (anti-spiral rule).**
  - If round 1 finds a code issue or a regression, one bounded step fixes it, then round 2 runs.
  - If round 2 flags something also on main (v0.4.3), or a wording mismatch between docs and code, no more code is
    written. The docs are narrowed and the residual is named for a later intent.
  - A decision drift found in round 2 is reverted, not narrowed.
- Every AC is an explicit, checkable list (module map, preserved names, timings), never "cleaner" or "better".

## Out of scope
- New guard rules, and changes to what any rule decides, including 0027's residuals.
- Implementing another agent's adapter (Gemini CLI, Codex CLI), a GitLab forge, or a decision log: the contracts
  only, for later intents.
- Moving code out of `shell.py`, `secret_scan.py`, `core/` or `cli.py`, except the `guards` imports they need.
- Raising the Python floor.

## Open questions
- [ ] **The cold-start bar.** The request asks for under 15 ms, but a bare `python3 -I -c pass` already takes about
  15 ms here, importing `guards` about 66 ms, and a guard hook about 24 ms. Proposed: no regression against v0.4.3,
  measured by one script (median of 20 runs). The guard adapters and `sdlc hook pre-bash` stay within +2 ms of their
  v0.4.3 median, and the adapter path still never imports `typing` or `guards`. (zoujagger)
- [ ] **Module layout.** The request names `shell_parser.py`, `path_matcher.py`, `git_ops.py`, `env_secrets.py` and
  `archives_bounds.py`. What guards.py actually holds:
  - git handling, about 41 functions;
  - paths, links and globs, about 29;
  - command semantics (`find`, `tar`, `patch`, `ln`, write and delete targets, wrappers, nested shells), about 24;
  - the human-only text checks, a few;
  - bounds, a few;
  - the two entry points and their orchestration: `check_edit` and `check_artifact`, `check_bash`, `_check_command`.

  Secret reading lives in `secret_scan.py` and environment dumps in `core/rules/bash.py`, so `env_secrets.py` would
  hold almost nothing, and `shell_parser.py` would be confused with `shell.py`, the tokenizer.

  Proposed layout:
  - `git_ops.py`
  - `paths.py`
  - `commands.py` (command semantics on tokens)
  - `human_only.py` (G-GATE-06, G-ENV-02, G-GATE-07)
  - `bounds.py` (deadlines, the watchdog, byte and entry budgets)
  - `edit.py` (`check_edit`, `check_artifact`)
  - `bash.py` (`check_bash`, `_check_command`)
  - `__init__.py` (the facade)

  Or keep your five names as given. (zoujagger)
- [ ] **Tests that patch guards' internals** (about 17 `mock.patch.object(guards, …)` calls). Proposed: each patch
  moves to the module that defines the name (`mock.patch.object(guards.paths, "_rel", …)`), a one-line mechanical
  change logged per test, with no expected decision changed. The alternative is to route every internal call through
  the package facade so patches keep working, which adds an attribute lookup to every call and hides where code lives.
  (zoujagger)
- [ ] **Where the contracts live and how.** `typing.Protocol` in `core/port.py` would load `typing` (about 8 ms) on
  every guard hook. Proposed:
  - the three contracts as `typing.Protocol` classes in a new `core/contracts.py`, which nothing on a hook path
    imports;
  - a test that checks `adapters/claude_code.py`'s module interface against `AgentAdapter` structurally;
  - `port.py` keeps `decide()` unchanged.

  Or plain `abc.ABC` classes in `port.py`, since `abc` is already loaded. (zoujagger)
- [ ] **The intent numbers in the request** (0029 GitLab forge, 0030 Gemini/Codex adapters, 0031 audit log) and
  0027's Known gaps, which name their residuals "for 0028". `sdlc new` numbers intents in creation order. Proposed: the
  roadmap names these as planned work without numbers, and this intent renames "for 0028" in `docs/architecture.md`
  and the CHANGELOG to "for a later intent". (zoujagger)
