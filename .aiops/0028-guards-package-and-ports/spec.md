---
id: 0028
title: Split guards.py into a package and define the port contracts (0.4.4)
status: Draft          # Draft → Approved (human types `Spec Approved 0028`)
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-12
---

# Spec: Split guards.py into a package and define the port contracts (0.4.4)

<!-- State 2 SPECIFICATION. From the approved intent.md (2026-12-12). Written in-session, not by the product-analyst
     and architect subagents. Every AC is a list or table a test checks; "v0.4.3" means c1df8b6. -->

## Summary
`lib/sdlc_engine/guards.py` (4,486 lines, 264 top-level names) becomes the package `lib/sdlc_engine/guards/`. Its seven
modules are layered, each definition is moved verbatim, and a facade keeps every name callers use. No decision, rule
id, message or bound changes: the tests (with only their patch targets moved) and the 911-call corpus prove it.
`lib/sdlc_engine/core/contracts.py` writes down the three port contracts the later adapter, forge and audit work will
implement, and no hook imports it. The import cost of the hook entry points stays within +2 ms of v0.4.3's. Released
as 0.4.4.

## Requirements
- **R-1 (package)** [AC-1]: `lib/sdlc_engine/guards.py` is removed and `lib/sdlc_engine/guards/` holds exactly the
  eight files below. Each submodule imports only the stdlib, the engine modules `guards.py` imported at v0.4.3
  (`artifacts`, `secret_scan`, `core.errors`, `core.model`, `shell`, `machine`, …), and the submodules on lower
  layers. Layers run in this order, lowest first; a name moves up from its concern's module only when something it
  uses sits higher.

  | Layer | Module | Concern |
  |---|---|---|
  | 0 | `bounds.py` | deadlines, the watchdog, byte, entry and nesting budgets, `_block` (the block builder every module uses) |
  | 1 | `paths.py` | path resolution, links, globs, braces, devices, protected and toolchain paths |
  | 2 | `git_ops.py` | git subcommands and options, refs and main, pathspecs, plumbing, incoming changes, git config and `GIT_*` variables |
  | 3 | `commands.py` | command semantics on tokens: wrappers, nested shells, `find`, `tar`, `patch`, `ln`, write and delete targets |
  | 4 | `human_only.py` | G-GATE-06, G-ENV-02, G-GATE-07: trailers, env markers, human-only engine commands, the plugin's `engine.sh` |
  | 5 | `edit.py` | `check_edit`, `simulate`, `check_artifact` and what only they use |
  | 6 | `bash.py` | `check_bash`, `_check_bash`, `_check_bash_bounded`, `_check_command` and what only they use |
  | – | `__init__.py` | the facade: imports every name, no logic |
- **R-2 (verbatim)** [AC-2]: each of the 264 top-level definitions of v0.4.3's `guards.py` (functions, classes,
  constants) is defined in exactly one submodule. Its source text equals v0.4.3's character for character, as
  `ast.get_source_segment` gives it, decorators and comments inside it included. The only lines a submodule adds are
  imports, its docstring and comments between definitions. No definition is renamed, split, merged or re-signatured.
- **R-3 (facade)** [AC-1]: `sdlc_engine.guards` has every name `dir()` gave on v0.4.3's module, the imported ones
  included (`git`, `glob_hit`, `globs`, `tokenize`, …). Each is the same object as in its defining submodule, so
  `from sdlc_engine.guards import X` and `guards.X` work for every caller (`cli.py`, `tests/`,
  `tests/protected_oracle.py`).
- **R-4 (zero drift)** [AC-3]: every test passes, and the 911-call corpus and `tests/test_core_parity.py` replay with
  the same status, rule id and message. A test may change only:
  - a `mock.patch.object(guards, NAME, …)` target, which moves to each submodule whose code looks NAME up;
  - an assignment to the facade (`guards.WATCHDOG_SECONDS = …`, `guards._check_bash = …`), which moves the same way.

  Each change is logged, and no expected decision changes.
- **R-5 (contracts)** [AC-4]: `lib/sdlc_engine/core/contracts.py` defines three `typing.Protocol` classes, each
  `@runtime_checkable`. They describe what exists today and add no behavior:

  | Contract | Members | Conforms today |
  |---|---|---|
  | `AgentAdapter` | `HOOKS` (hook name → guard), `to_call(name, data, raw, env) -> ToolCall`, `main(argv) -> int` | the module `adapters/claude_code.py` |
  | `ForgeAdapter` | `trust(root, base=None, warnings=None) -> (config, signers, legacy)`, `signature(root, sha, signers)` | the module `approvals.py` (git-based; the CI audit) |
  | `AuditSink` | `record(call: ToolCall, decision: Decision) -> None` | none yet (contract only) |

  No module on a hook path imports `contracts.py` or `typing`. `core/port.py` is unchanged.
- **R-6 (latency)** [AC-4]: `scripts/cold-start.py` reports the median of 20 process runs of three imports, with
  warm bytecode:
  - (a) `sdlc_engine.adapters.claude_code`, the guard hooks' path;
  - (b) `sdlc_engine.cli`, what `engine.sh` runs for `pre-bash` and `pre-edit`;
  - (c) `sdlc_engine.guards`.

  It runs on v0.4.3 before S1 and on the final commit. (a) and (b) must each be within +2 ms of their v0.4.3 median,
  and the numbers go in the Deviation log. A test checks that (a) loads none of `typing`, `sdlc_engine.guards` and
  `sdlc_engine.core.contracts`; timings aren't asserted in CI, where they vary.
- **R-7 (release and docs)** [AC-5]:
  - `.claude-plugin/plugin.json` is 0.4.4, with a `[0.4.4]` CHANGELOG entry ("no behavior change"), README pins and
    a scaffold-history entry.
  - `docs/architecture.md` gets the package's module map and the contracts.
  - `docs/roadmap.md` names the later forge (GitLab), agent-adapter (Gemini CLI, Codex CLI) and audit-log work
    without intent numbers.
  - "for 0028" in 0027's text (`docs/architecture.md`, `CHANGELOG.md` `[0.4.3]`'s lead) reads "for a later intent".
- **R-8 (two review rounds at most)**:
  - If round 1 finds a code issue or a regression, one bounded plan step fixes it and round 2 runs.
  - If round 2 flags something also on main (v0.4.3), or a docs/code wording mismatch, no code is written: the docs
    are narrowed and the residual is named for a later intent.
  - A decision drift found in round 2 is reverted, not narrowed.
- Non-functional: stdlib only, Python ≥ 3.9 (`typing.Protocol` and `runtime_checkable` exist since 3.8); no new rule,
  message or bound.

## Acceptance criteria
- **AC-1**: Given the package, when a test reads it, then it has exactly these files:
  `bounds.py`, `paths.py`, `git_ops.py`, `commands.py`, `human_only.py`, `edit.py`, `bash.py`, `__init__.py`; and
  no `lib/sdlc_engine/guards.py` exists. Every name of v0.4.3's `dir(guards)`, recorded in
  `tests/fixtures/guards-v0.4.3.json`, is an attribute of `sdlc_engine.guards` and is the same object as in its
  defining submodule. Each submodule imports no submodule on its own layer or a higher one (layer table, R-1).
- **AC-2**: Given each of the 264 definitions recorded in `tests/fixtures/guards-v0.4.3.json` (name → sha256 of its
  v0.4.3 source segment), when a test parses the package, then each name is defined in exactly one submodule with the
  same sha256.
- **AC-3**: Given the change, when `make check` runs, then every test passes, and `Parity.test_corpus_matches`,
  `Adapter.test_corpus_through_the_adapter` and `BashRule.test_corpus_through_the_rule` replay the 911 calls with the
  same status, rule id and message. The diff under `tests/` touches only the patch targets and facade assignments
  R-4 allows, the new tests and the new fixture.
- **AC-4**: Given `core/contracts.py`, when a test checks it, then:
  - `isinstance(claude_code, AgentAdapter)` and `isinstance(approvals, ForgeAdapter)` hold, and a recording sink in
    the test satisfies `AuditSink`;
  - a `python3 -I` process that imports `sdlc_engine.adapters.claude_code` has none of `typing`,
    `sdlc_engine.guards` and `sdlc_engine.core.contracts` in `sys.modules`;
  - `scripts/cold-start.py`'s medians for (a) and (b) on the final commit are within +2 ms of v0.4.3's (recorded in
    the plan).
- **AC-5**: Given the 0.4.4 release, when a user reads it, then:
  - `plugin.json` says `0.4.4`;
  - the CHANGELOG has a `[0.4.4]` entry naming the package, its eight files, the three contracts and "no behavior
    change";
  - `docs/architecture.md` lists the package's modules and the contracts;
  - `docs/roadmap.md` names the forge, agent-adapter and audit-log work without intent numbers;
  - neither `docs/architecture.md` nor `CHANGELOG.md` says "for 0028".

  `tests/test_cli.py::Docs` pins these.

## Data model
None (no changes)

## API contracts
- Python module interface only, no CLI, hook, config or file format change. `sdlc_engine.guards` keeps every v0.4.3
  name [AC-1].
- `sdlc_engine.core.contracts`: `AgentAdapter`, `ForgeAdapter`, `AuditSink`, as in R-5 [AC-4]. No caller at runtime.

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ **A move that changes a decision** [AC-2, AC-3]. Python resolves a function's globals in its own module, so a
  name another module defines must be imported there. A missing import raises NameError, and the guard turns that
  into a G-FAIL block, which is fail-closed but a drift. A name defined twice could also diverge silently. →
  - AC-2's per-definition hashes and "exactly one submodule";
  - a test that every name each submodule uses resolves (pyflakes-style, with `ast`, stdlib only);
  - the corpus and the full suite.

  (architect, verified by the reviewers)
- ⚠️ **A test patch that no longer reaches its target** [AC-3]. The slow-path tests (`_rel`, `_fnmatch`, `_expand`,
  …) prove bounds by patching a function. A patch on the facade would pass without exercising anything. → each patch
  moves to every submodule that looks the name up (R-4), and each test keeps an assertion that its patch was called.
  (architect)
- ⚠️ **The watchdog and module state** [AC-3]: `_DEADLINE` (a `contextvars` variable), `WATCHDOG_SECONDS` and the
  signal handler are read by functions in several modules. → each module-level object is defined once (in
  `bounds.py`) and imported, never copied. The watchdog tests (`guards.WATCHDOG_SECONDS = 0.5` in a subprocess
  script) move to `guards.bounds`. (architect)
- No data leak: no message, log or file changes.

## Architecture
```mermaid
flowchart BT
  B[bounds] --> P[paths] --> G[git_ops] --> C[commands] --> H[human_only] --> E[edit] --> X[bash]
  X --> I["__init__ facade"]
  E --> I
  CLI[cli.py, tests] --> I
  K[core/contracts.py] -.-> A[adapters/claude_code.py]
  K -.-> AP[approvals.py]
```
- **Method:**
  - A script (S1) parses v0.4.3's `guards.py` with `ast` and records each top-level name, its source hash and the
    names it uses (264 names, from `tests/fixtures/guards-v0.4.3.json`).
  - It assigns each name to its concern's module, then lifts a name to the lowest layer above everything it uses.
  - It writes the submodules by copying source segments in v0.4.3's order, adding the imports each needs.
  - A first pass, with the heuristic concern map, lifted 45 of 264 names (for example `write_targets` and
    `_judge_targets`, which `check_edit` and `_check_command` both use). The plan fixes the final map and logs each
    lift.
- **Why layers:** they make imports acyclic without lazy imports or function-level imports, which would change the
  verbatim text.
- **The facade** imports with `from .bash import *` and the like, each submodule defining `__all__` as all its
  top-level names, private ones included. A star import skips `_names` without `__all__`.
- **Patched names:** `mock.patch.object` replaces an attribute of one module. A function whose module did
  `from .paths import _rel` looks `_rel` up in its own module. So R-4 retargets each patch to the modules that call
  the name; the plan lists them.
- **Alternatives rejected:**
  - `guards/__init__.py` holding everything with re-export shims: not a split.
  - Internal calls through the package (`from .. import guards; guards._rel(…)`): it edits every call site, against
    R-2.
  - `typing.Protocol` in `core/port.py`: it loads `typing` (about 8 ms) on every guard hook.
- No ADR: the layout is reversible (git revert), and no interface changes.

## Rollout & rollback
- **Release 0.4.4** [AC-5]: the manifest, the CHANGELOG, README pins and a scaffold-history entry in this change.
  After the merge: an annotated tag `v0.4.4` and a GitHub release from the CHANGELOG section, as for v0.4.3.
  Consumers get it with `/plugin update`. Nothing to migrate.
- **Rollback:** `git revert -m 1 <merge-sha>` and release 0.4.5. The `v0.4.4` tag never moves.
- **Watch:** CI's `make check` and corpus; `scripts/cold-start.py` on CI's runner, informational.

## Open questions
- [ ] **`ForgeAdapter`'s members.** The request also names "PR/MR metadata". The engine reads no PR metadata today:
  CI passes the base as `--base`. Proposed: `ForgeAdapter` describes only what the audit uses (`trust`,
  `signature`), so `approvals.py` conforms today, and PR/MR metadata is added by the GitLab intent, which will have a
  second implementation to shape it. (zoujagger)
- [ ] **A `ClaudeCodeAdapter` class.** Proposed: none. The module conforms to `AgentAdapter` structurally (R-5), and
  a class would add code to the hook path with no caller. (zoujagger)
