---
id: 0022
title: "Hook governance core: ports and adapters, read and file guards"
status: Approved
risk: high             # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T08:22:27Z
approved-via: cli
approved-sha256: 91589b2cb2967e29f04cf6c5a29c9f8ecda1f429f66613b0f56534e2514fc113
---

# Spec: Hook governance core: ports and adapters, read and file guards

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md (first of three intents: 0022 core + read and
     file guards, 0023 bash/deploy/tests guards, 0024 a second agent adapter). The intent's two questions were accepted
     with its approval as proposed: the layout `lib/sdlc_engine/core/` + `lib/sdlc_engine/adapters/claude_code.py`,
     and fixing the 1 MiB pattern-list timing here. Risk is high: these guards run on every Read, Grep, Glob, Edit and
     Write in every repo, and a regression fails open on secrets. -->

## Summary
`guard-read.sh` and `guard-files.sh` decide in bash, with their own path resolution (`real_path`, `lexical_path`),
pattern-list reader and glob matcher in `hooks/lib.sh`, while the engine reads the same lists with `fnmatch` and no
0020 limits. This change adds a harness-neutral **core** to the engine: a port `decide(ToolCall) -> Decision`, one
path resolver, one pattern-list reader and one bash-compatible glob matcher, plus the read and file rules. A **Claude
Code adapter** turns the hook payload into a `ToolCall` and a `Decision` into an exit status and message. Both shell
scripts become thin fail-closed adapters that hand the payload to it. Decisions, rule ids and messages stay the same,
proven against a corpus recorded from today's scripts (intent: Desired outcome).

## Requirements
- **R-1: the port** (`lib/sdlc_engine/core/`).
  - **`ToolCall`**: a frozen dataclass: `action` (`read` | `search` | `write`), `paths` (each with its role: `target`,
    `search-root`, `glob`), `content` (the text a write would add, every edit included), `cwd`, `project_root`,
    `plugin_root`, `home`, `path_dirs` (the PATH directories), `hook` (the name shown in messages).
  - **`Decision`**: `allow` or `block`, with `rule_id`, `reason`, `procedure`, `hook`. A block's message is rendered
    by one function: `BLOCKED [<id>] by <hook>: <reason>` and `Procedure: <procedure> (details: \`sdlc why <id>\`)`.
  - **`decide(call) -> Decision`**: the only entry point; it never raises for a decision: an internal failure
    becomes a `G-FAIL-05` block naming the cause.
  - **No harness shape in the core:** no module under `core/` reads `tool_name`, `tool_input`, `CLAUDE_*` variables
    or the process environment; everything comes in through `ToolCall`.
- **R-2: the Claude Code adapter** (`lib/sdlc_engine/adapters/claude_code.py`).
  - **Input:** the hook JSON on stdin, `CLAUDE_PROJECT_DIR` (else `$PWD`), `CLAUDE_PLUGIN_ROOT`, `HOME`, `PATH`.
    It maps the fields each script reads today: Read/Grep `file_path`/`path`, Grep `glob`, Glob `pattern` (as a glob;
    Grep's `pattern` stays a regex and is ignored), Edit/MultiEdit/Write/NotebookEdit `file_path` and the raw payload
    for the credential scan. A leading `~` expands to `HOME`, as today.
  - **Output:** allow → exit 0, nothing on stderr; block → exit 2 with the rendered message on stderr.
  - **Failures:** input that isn't JSON (or isn't an object) → `G-FAIL-02` naming the parse error; anything raised
    outside `decide` → `G-FAIL-05`; both exit 2.
  - **Start-up cost:** it imports only `core/` and the stdlib, never `cli`, `approvals`, `lifecycle` or `setup`.
- **R-3: the shell adapters.** `hooks/guard-read.sh` and `hooks/guard-files.sh` each become at most 25 lines that:
  - don't source `lib.sh` and need no jq;
  - run the adapter as `engine.sh` runs the engine: `/usr/bin/python3` when executable, else `python3`, with `-I`,
    the code located from `CLAUDE_PLUGIN_ROOT` or the script's own directory;
  - pass its exit 0 or 2 through; any other status, or no python3 → `G-FAIL-04` (exit 2) naming the status and
    the procedure (install python3 ≥ 3.9 or disable the plugin);
  - keep 0020's guarantees: a TERM, INT or HUP stops the guard with a `G-FAIL-05` block, and exit 0 happens only
    when the adapter returned 0.
  - `hooks.json` is unchanged.
- **R-4: path resolution** (`core/paths.py`), the Python form of `real_path` and `lexical_path` with the same results
  and limits: component-by-component walk from `/` with a physical prefix, a missing tail kept as text only below a
  searchable directory, at most 40 links, a link under `/proc` or `/dev/fd` refused, an input over 4096 bytes, a
  candidate of 1024 bytes or more (outside a missing part for a pattern) and an input plus link targets over 8192
  bytes refused, a newline refused, `readlink` failures refused. A refusal is a `G-FAIL-05` block whose reason names
  the path (at most 200 bytes, cut at a UTF-8 boundary) and the cause, as `path_error` does.
- **R-5: pattern lists** (`core/lists.py`): one reader and one matcher.
  - **The reader** keeps 0020's rules: the plugin's list is required; an absent project list means no rule; a list
    that isn't a regular file, is over 1 MiB, can't be read, holds an extglob operator or a pattern with more than two
    `*`, or whose path can't be resolved → `G-FAIL-06` with today's procedure text. Each list is read at most once per
    call.
  - **The matcher** has bash `[[ x == $glob ]]` semantics for the lists' syntax: `*` and `?` cross `/`; `[...]` with
    `!` or `^` negation, ranges and POSIX classes; `\` escapes the next character. Its time is linear in the path
    length per pattern (no backtracking regex).
  - **The secret-read scan** (`secret_scan.py`, which `guard-read` runs for Grep and Glob) uses this reader and
    matcher instead of its own `patterns()` and `fnmatchcase`.
  - Other engine callers of `machine.globs`/`glob_hit` move in 0023; until then they're unchanged.
- **R-6: the read rules** (`core/rules/read.py`), today's `guard-read.sh`: each path-like field is checked as given,
  physically resolved and lexically-then-physically resolved, and also as a directory (`<path>/x`) unless it's a
  template or public key; a match in `secret-paths` (plugin, then project) blocks with `G-SEC-06`; for `search`, the
  secret-read scan runs (`G-SEC-03`, or `G-FAIL-03` when its list can't be used).
- **R-7: the file rules** (`core/rules/files.py`), today's `guard-files.sh`, in the same order:
  - a raw path over 4096 bytes → `G-FAIL-05` before any other work; an empty path skips the path checks;
  - not a template: `secret-paths` → `G-SEC-04`; in an initialized repo (`.aiops/` on disk or tracked in git),
    `protected-paths` → `G-FILE-04`;
  - both resolved forms of the path: inside the installed plugin (when it isn't the repo) → `G-TOOL-01`; outside the
    repo, a `toolchain-paths` match, `~/bin`, or any user-writable absolute PATH directory → `G-TOOL-04`;
  - the credential patterns over the raw payload → `G-SEC-05`.
- **R-8: same decisions, same messages.**
  - **The recorded corpus:** before any rule moves, a fixture `tests/fixtures/guard-corpus.json` records, for every
    payload in it, today's script's exit status and its stderr's `[rule id]`. It holds at least the payloads of the
    existing guard-read and guard-files tests plus cases for every rule id above, templates, symlinks to secrets,
    `..` forms, `~`, plugin and toolchain paths, PATH directories, Grep/Glob globs and directories, and each `G-FAIL`
    cause the scripts can reach.
  - **After the move** every corpus entry gives the same exit status and rule id; every existing test that asserts a
    guard-read or guard-files verdict passes unchanged.
  - Tests of bash mechanics that no longer exist in these two guards (a jq stub, a `realpath` stub, Bash 3.2's
    status 0) are replaced for them by core tests of the same cause; they stay as they are for the guards that still
    use `lib.sh` (0023).
  - **A stricter decision is allowed only where today's scripts fail open** and is logged in the Deviation log.
- **R-9: performance.**
  - **Latency:** the median wall time of 20 Read calls and of 20 Write calls through the new adapters is no higher
    than through today's scripts on the same machine (measured in the plan's verification, recorded in the log).
  - **Bounded matching:** a 1 MiB project `secret-paths` list of legal two-star patterns against a 4096-byte raw path
    decides in under 5 s in `guard-read` (0020 measured 43-52 s).
- **R-10: docs and rules.** `docs/architecture.md` describes the core, the port and the adapters (diagram updated,
  the threat-model rows for secrets and toolchain name the core); `defaults/rules.md` updates `G-FAIL-02` (no jq for
  these two guards), `G-FAIL-04` (now also for guard-read and guard-files) and `G-FAIL-05`; the CHANGELOG's
  `[Unreleased]` says python3 ≥ 3.9 is now required for Read, Grep, Glob, Edit and Write calls.
- **Non-functional:** stdlib only, Python ≥ 3.9; `make check`, `make validate`; the shell adapters pass `bash -n` and
  their tests under Bash 3.2 (Docker `bash:3.2`) and bash 5.

## Acceptance criteria
- **AC-1**: Given the core, when its modules are inspected, then none reads `tool_name`, `tool_input`, a `CLAUDE_*`
  variable or `os.environ`; and a test drives `decide()` with hand-built `ToolCall`s (no JSON) to every read and file
  rule id.
- **AC-2**: Given the recorded corpus, when each payload runs through the new `guard-read.sh` and `guard-files.sh`,
  then the exit status and rule id equal the recorded ones (or a logged stricter one, R-8), and the existing
  guard-read and guard-files verdict tests pass unchanged.
- **AC-3**: Given a broken environment (no python3, a python3 that exits 1 or crashes, a TERM/INT/HUP, input that
  isn't JSON, an unusable list, an unresolvable path), when either adapter runs, then it exits 2 with `G-FAIL-04`,
  `G-FAIL-05`, `G-FAIL-02` or `G-FAIL-06` as R-2 to R-5 say, and it exits 0 only when the Python adapter allowed.
- **AC-4**: Given the R-4 path cases of 0020's `RealPath` tests (links, loops, `/proc`, bad parents, newlines, the
  length limits), then `core/paths.py` gives the same result or refusal; and given a 1 MiB list of two-star patterns
  and a 4096-byte path, `guard-read` decides in under 5 s.
- **AC-5**: Given the change, then each shell adapter is at most 25 lines and sources no `lib.sh`; `make check`,
  `make validate` and the adapters' tests under Bash 3.2 pass; the Read and Write latency medians (R-9) are recorded
  and no higher than today's; `docs/architecture.md`, `defaults/rules.md` and the CHANGELOG describe the change.

## Data model
- `ToolCall`, `Decision` (R-1): in-memory only. No file format, schema or artifact changes.
- `tests/fixtures/guard-corpus.json`: `[{"hook": "guard-read"|"guard-files", "payload": {...}, "setup": "<fixture
  name>", "rc": 0|2, "rule": "<id>"|null}]`, test data only.

## API contracts
- **Hook contract (unchanged):** stdin hook JSON → exit 0 (allow) or 2 (block, message on stderr).
- **New internal entry:** `python3 -I` running `sdlc_engine.adapters.claude_code` from `<plugin>/lib`, with the guard
  name (`read` | `files`) as its only argument. It is not an `sdlc` subcommand, so G-GATE-07 (which refuses an agent
  running `sdlc hook`) is unaffected; an agent running the adapter by hand only gets a decision about its own payload.

## Security & data-leak flags
- ⚠️ **A parity gap fails open on secrets.** Mitigation: the recorded corpus is committed and green against today's
  scripts before any rule moves; a decision may only get stricter (R-8). (zoujagger)
- ⚠️ **python3 becomes a single point of failure** for Read/Grep/Glob/Edit/Write in every repo. Mitigation: no
  python3 blocks (`G-FAIL-04`), never allows; `/usr/bin/python3` is preferred over PATH, as in `engine.sh`; `-I`
  ignores the cwd, `PYTHONPATH` and user site. (zoujagger)
- ⚠️ **A planted module.** The adapter imports from the plugin's `lib/` only, located from `CLAUDE_PLUGIN_ROOT` or the
  script's directory, never from the cwd. (zoujagger)
- **Matcher semantics change for the secret scan** (`fnmatch` → bash semantics): for the shipped lists, which use
  only `*`, `?` and literals, the results are identical; for project lists with `[^…]`, `\` or `[[:class:]]` the scan
  now agrees with guard-read. Covered by matcher tests against bash. (zoujagger)
- No change to approvals, signing, the lock, the CI audit or `hooks.json`.

## Architecture
```mermaid
flowchart LR
  CC[Claude Code hook JSON] --> SH[guard-read.sh / guard-files.sh: fail-closed shell adapter]
  SH --> AD[adapters/claude_code.py: JSON to ToolCall]
  AD --> PORT[core.decide: the port]
  PORT --> RR[rules/read.py]
  PORT --> RF[rules/files.py]
  RR --> PL[paths.py + lists.py]
  RF --> PL
  RR --> SS[secret_scan.py] --> PL
  PORT --> D[Decision: exit 0 or 2 with message]
```
- **Why ports and adapters:** the rules decide on a normalized call, so 0024 adds an adapter, not another copy of the
  rules; 0023 moves the remaining guards onto the same port.
- **Why keep the shell scripts:** `hooks.json`, hook ids and the shell test harness stay, so the existing tests prove
  parity, and a missing python3 still gets a fail-closed answer from a process that can always start.
- **Why not one engine entry per event:** declined in the interview; fewer processes, but it would rewrite the tests
  that are the parity proof.
- **Not taken:** a shell fallback without python3 (two copies of the rules); keeping `fnmatch` in the scan (the drift
  this change removes); a subprocess per path (the cost 0020 removed from the bash loops).

## Rollout & rollback
- **Rollout:** one PR, released later as a minor version (a new runtime requirement). Upgraders without python3 get
  `G-FAIL-04` on Read/Grep/Glob/Edit/Write, with the procedure.
- **Rollback:** revert the PR; nothing persistent changes.
- **Watch:** `G-FAIL-04`/`G-FAIL-05` reports from these two guards (`sdlc feedback`), and false blocks from the
  matcher.

## Open questions
- [ ] **Risk `high` asks for a second reviewer:** this repo has one maintainer; proposed: zoujagger approves alone and
  the review runs the three fresh-context personas (not the in-session review used for releases). (zoujagger)
