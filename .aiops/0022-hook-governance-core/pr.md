<!-- PR description for intent 0022, generated in state 5. `gh pr create --body-file` it. -->
## Hook governance core: ports and adapters, read and file guards

**Intent:** `.aiops/0022-hook-governance-core/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 91/100 at `75f6008`, review round 3

### What and why
Today `guard-read.sh` and `guard-files.sh` make their decisions in bash. They use their own path resolution, list
reader and glob matcher in `hooks/lib.sh`. The engine reads the same lists with `fnmatch` and without 0020's limits.

This PR adds a harness-neutral **core** to the engine (`lib/sdlc_engine/core/`):
- the port `decide(ToolCall) -> Decision`;
- one path resolver;
- one pattern-list reader;
- one bash-compatible glob matcher with a bounded cost and a 10 s deadline per call;
- the read and file rules.

A **Claude Code adapter** (`adapters/claude_code.py`) turns the hook payload into a `ToolCall`, and the core's
`Decision` back into an exit status. Both shell scripts become 17-line fail-closed adapters (`G-FAIL-04/05`).

Decisions, rule ids and messages stay the same. `tests/fixtures/guard-corpus.json` is a corpus of 217 payloads
recorded from the bash scripts before the move, and it replays with the same results. Every decision that changed is
logged and stricter.

### Acceptance criteria
- [x] AC-1: no core module reads the harness shape or the environment, and every rule id is reachable from
  hand-built `ToolCall`s (`tests/test_core.py` `Port`, `Rules`)
- [x] AC-2: corpus parity through the new adapters (`tests/test_core_parity.py`, `tests/test_core.py` `Adapter`,
  `Payloads`)
- [x] AC-3: fail closed on a broken environment (`tests/test_shell_hooks.py` `ShellAdapters`, `tests/test_core.py`)
- [x] AC-4: path parity with `lib.sh`, and bounded matching on 1 MiB lists (`tests/test_core.py` `Paths`, `Lists`;
  `tests/test_shell_hooks.py` `PathologicalLists`)
- [x] AC-5: thin adapters; `make check` (720 OK) and `make validate` green; Bash 3.2 green (55 tests); latency
  guard-read 146 → 38 ms and guard-files 51 → 36 ms; docs updated

### Deviations from plan
The plan's Deviation log has 17 entries. The main ones:
- **Added files:** `core/errors.py` and `core/rules/common.py`, outside the plan.
- **Stricter checks:** NotebookEdit's `notebook_path`, non-string path fields, NUL bytes, HOME and project-root checks,
  `~user` paths, a git failure counting as initialized, and the credential scan over decoded strings.
- **Narrowed tests:** bash-mechanics tests narrowed to the guards that still source `lib.sh`.
- **Performance:** a fix after the first latency run.
- **Review round 1 (S11-S14):** POSIX classes, `~user`, payload checks.
- **Review round 2 (S15-S16):** the deadline now covers reading and compiling; ranges cost the same at any width; the
  plugin list is matched first; the scan uses `call.home`.

The plan was re-approved after each review round.

### Risks and rollback
- **Rollout:** released later as a minor version, because python3 ≥ 3.9 becomes a runtime requirement. Upgraders
  without it get `G-FAIL-04` on Read/Grep/Glob/Edit/Write, and the message gives the procedure.
- **Rollback:** revert the PR. Nothing persistent changes.
- **Watch:** `G-FAIL-04`/`G-FAIL-05` reports from these two guards (`sdlc feedback`), and false blocks from the
  matcher.
- **Known, not blocking:** the review lists two MEDIUM gaps that main already has, plus LOW follow-ups:
  - a template-named symlink to a secret directory lets Grep and Glob through;
  - `secret_scan` glob expansion runs outside the deadline (guard-bash, moving in 0023).

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
