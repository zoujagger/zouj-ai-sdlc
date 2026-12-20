---
id: 0040
title: Full native support for OpenCode (plugin bridge, agents, docs)
status: Approved
risk: high             # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T07:43:30Z
approved-via: cli
approved-sha256: ed5c0bc411bd8886a485e3c12b051a9f057dd320e4d71e74fc896f96bd75c23e
---

# Spec: Full native support for OpenCode (plugin bridge, agents, docs)

## Summary
The intent asks for the SDLC to be enforced inside OpenCode, not only described there, and for the role contracts to
reach it as OpenCode agents. This spec does four things:

- **An OpenCode adapter that translates, not re-implements.** `lib/sdlc_engine/adapters/opencode.py` reads what the
  plugin relays and turns each OpenCode tool call into the call Claude Code would have made (`Bash`, `Write`, `Edit`,
  `Read`, `Grep`, `Glob`, an MCP name), then runs the decision paths 0039's Codex adapter already runs: the core
  (`claude_code.to_call` → `core.port.decide`), the gate guard (`guards.check_bash`, `check_edit`) and stop-verify.
- **A zero-dependency plugin and a fail-closed launcher.** `bind opencode` projects `.opencode/plugins/sdlc-zouj.ts`,
  which registers `tool.execute.before` and `experimental.idle` and hands each event to `.opencode/sdlc-hook.sh`,
  which runs the adapter module directly (decisions 2 and 3). A block, a crash, a missing engine or a timeout throws
  from the hook, which OpenCode turns into a refused call. The idle check runs `make check` and only warns (decision
  6). Typed approval phrases are not accepted in OpenCode (decision 5).
- **Role contracts as OpenCode agents.** `.opencode/agents/sdlc-<id>.md`, one per contract, whose ordered
  `permissions` keep read-only contracts read-only (decision 4).
- **Conformance and honest limits.** The 911-decision corpus replays through `opencode` beside `claude` and `codex`.
  The docs name native support for all three, Google Antigravity CLI as planned for 0041, and what OpenCode can't
  guarantee (decision 7).

**Pinned target (decision 1).** OpenCode **v2.6.6**, tag commit `bd15a6c20e7fc1af357e209f5627f184e644c40c` of
`github.com/anomalyco/opencode`, released 2026-12-20. Every protocol fact below was read in that tag's source on
2026-12-20 and is cited as `packages/…:line`. V1 names are accepted on input where noted; only V2 names are emitted.

Risk is **high**: an error in the adapter or the plugin would let an OpenCode agent pass a gate, and OpenCode skips a
plugin that fails to load (R-2). The maintainer (zoujagger) is the tech-lead reviewer, as for 0039.

## Requirements
### What v2.6.6 provides (verified in source, decision 1)
- **R-1 The verified protocol.** The plan's first step pins each fact in a payload fixture with its citation:
  - **Discovery.** OpenCode loads direct `.ts`/`.js` files from `.opencode/plugin/` and `.opencode/plugins/`
    (`packages/core/src/plugin/source-directory.ts:7`, sorted by path, `:19`).
  - **Definition.** A plugin is a default export `{ id, setup(ctx) }`; `Plugin.define` is the identity function
    (`packages/plugin/src/promise/plugin.ts`, end of file), so the file needs no import of `@opencode/plugin`.
  - **The tool hook.** `ctx.tool.hook("execute.before", cb)` receives `{ tool, info?, codemode, sessionID, agent,
    messageID, id, input }` (`packages/plugin/src/promise/tool.ts`, `ToolHooks`; built at
    `packages/core/src/tool.ts:248-257`). It is the only hook that may fail: a rejection fails that call alone
    (`packages/core/src/plugin/hooks.ts:25`, `packages/plugin/src/promise/adapter.ts:273-291`), and any thrown value
    becomes a `Tool.Error` carrying its message (`adapter.ts:786-789`).
  - **Tool inputs.** `shell` `{ command, workdir?, timeout?, background? }` (`tool/plugin/shell.ts:93-103`); `edit`
    `{ path, oldString, newString, replaceAll? }` (`edit.ts:21-28`); `write` `{ path, content }` (`write.ts:18-23`);
    `patch` `{ patchText }` (`patch.ts:22`); `read` `{ path, … }` (`read.ts:19-20`); `grep` `{ pattern, path?, … }`
    (`grep.ts:19-25`); `glob`; `cd` `{ path | null }`, present only under the `machines` flag (`cd.ts:13-28`). Paths
    are under `packages/core/src/`.
  - **Session end.** `ctx.session.hook("experimental.idle", cb)` runs before a session goes idle; it is experimental,
    and a failing hook fails the execution (`packages/plugin/src/README.md`, "Runtime Hooks").
  - **Session marker.** The `shell` tool sets `OPENCODE=1`, `AGENT=1` and `OPENCODE_SESSION_ID` in the command's
    environment (`tool/plugin/shell.ts:672-676`).
  - **Failure modes.** A plugin that fails to load is logged and skipped (`plugin/supervisor.ts:54-60`): OpenCode then
    runs **without** the guards. Two plugins with one id keep the first in boot order (`supervisor.ts:100-104`).

### The adapter (`lib/sdlc_engine/adapters/opencode.py`)
- **R-2 Entry point.** Run as `python3 -I -m sdlc_engine.adapters.opencode <event>`, `<event>` being `tool` or
  `idle`, reading one JSON object from stdin and exiting 0 (allow) or 2 (block), never another status. `HOOKS` maps
  the two events; `CAPABILITIES = {"tool": "blocking"}`; `to_call` and `main` match `core/contracts.HarnessAdapter`.
  It imports the core, `adapters.claude_code`, `adapters.codex` (its judgment helpers and `codex_patch`, read-only:
  `codex.py` is unchanged), `cli_hooks` and the stdlib; never `canonical` or `projections`.
- **R-3 The relayed payload.** `{ "v": 1, "event": "tool", "tool": str, "input": object, "codemode": bool,
  "sessionID": str, "agent": str, "cwd": str }`, where `cwd` is `ctx.location.directory`. The project root is the git
  work tree's top found from `cwd` (as 0039 R-2). A missing or wrong-typed field is `G-FAIL-02`.
- **R-4 Tool classification.** `tests/fixtures/opencode-tools.json` lists every built-in tool id of v2.6.6
  (`packages/core/src/tool/plugin/*.ts`) with one class, and a test pins it against that list:
  - **Judged**, as the Claude call shown:
    - `shell` (V1 `bash`) → `Bash`, with `workdir` resolved against `cwd`; then guard-bash, guard-deploy and the gate
      guard, in Claude Code's order, first block wins (0039 R-3's judgment, without its Codex-only refusals of
      `apply_patch`, `core.worktree` and nested repositories, which concern how Codex finds its launcher);
    - `write` → `Write { file_path, content }`;
    - `edit` → `Edit { file_path, old_string, new_string, replace_all }`. When `oldString` isn't found verbatim in
      the current file (exactly once unless `replaceAll`), the guard can't predict OpenCode's result, so the call is
      refused (`G-FAIL-05`, procedure: re-read the file and retry with its exact text);
    - `patch` → 0039's `apply_patch` judgment (`codex_patch`: each Add, Update, Move and Delete judged as a `Write`
      or an `rm`), provided the plan confirms v2.6.6's grammar (`tool/patch-grammar.txt`) is the one `codex_patch`
      reads; any construct it doesn't read is refused;
    - `read`, `grep`, `glob` → `Read`, `Grep`, `Glob` (guard-read: secret reads blocked, as in Claude Code);
  - **Allowed without judgment**: tools that read nothing local and write nothing (for example `question`,
    `todowrite`, `skill`, `websearch`, `webfetch`, `wait`, `subagent`, whose child session's own calls reach the hook);
  - **Refused** (`G-FAIL-05`, naming the tool): `cd`, since the adapter can't track the session's directory; and any
    built-in that writes files or runs code by a route the adapter doesn't read. Code Mode's `execute` is allowed only
    if the plan confirms in source that each tool call it makes reaches `execute.before` with `codemode: true`;
    otherwise it is refused;
  - **Any other name** is an MCP tool (`<server>_<tool>`) and is judged by guard-deploy as `mcp__<name>`, as Claude
    Code's `mcp__.*deploy.*` matcher does.

  V1 aliases are read on input: `bash` → `shell`, `task` → `subagent`, and `filePath` for `path`.
- **R-5 Idle.** `idle` runs stop-verify (`inner_loop`, `make check`, the `/fix` lock release) and always exits 0,
  printing the result on stdout as a warning. It never blocks and never feeds input back to the session.
- **R-6 Fail closed.** For `tool`: unreadable stdin, a non-object payload, an unknown event or tool shape is
  `G-FAIL-02`; any exception is `G-FAIL-05`; a gate-guard crash is `G-FAIL-01`. Each exits 2 with `BLOCKED [rule]
  by <guard>: <reason>` and `Procedure: …` on stderr, `claude_code.encode_decision`'s encoding.
- **R-7 No approvals.** Nothing in the adapter reads user messages or calls `approvals.approve`. The docs say that
  approvals happen in Claude Code, Codex or the terminal (decision 5). As a deterrent, the CLI also treats
  `OPENCODE=1` as an agent marker beside `CLAUDECODE` and `CLAUDE_CODE_CHILD_SESSION`, so `sdlc approve`, `close` and
  `unlock` refuse there with the reason and the procedure (run it in your own terminal). This is a `cli.py` change
  only; the guards are unchanged, so an agent that unsets the variable isn't caught (maintainer, 2026-12-20).

### The plugin and the launcher
- **R-8 `.opencode/plugins/sdlc-zouj.ts`.** At most 120 lines, a `file` projection, written in the subset of
  TypeScript that is also plain JavaScript (no type syntax), so a test can run it under `node`. It:
  - imports only `node:child_process` (zero npm dependencies; no `package.json`);
  - exports `default { id: "sdlc-zouj", setup }`; `setup` only registers the two hooks and spawns nothing, so it adds
    no cold-start cost;
  - on `execute.before`, spawns `/bin/sh <project>/.opencode/sdlc-hook.sh tool` (the project directory from
    `ctx.location.project.directory`), writes R-3's payload to stdin, and resolves only on exit 0; on exit 2 it throws
    an `Error` carrying the engine's stderr, and on any other status, a spawn error, a signal, unparseable input, or
    25 s without an answer (the child killed) it throws a `G-FAIL-04` message naming the cause;
  - on `experimental.idle`, starts the launcher with `idle` without awaiting it (the session goes idle at once), and
    writes its output to OpenCode's log as a warning; a failure there is logged, never thrown.
- **R-9 `.opencode/sdlc-hook.sh`.** 0039 R-8's launcher with the module `sdlc_engine.adapters.opencode` and the
  events `tool` and `idle`: `$ZOUJ_SDLC_LIB`, else the installed package, never the working tree; exits 0 and 2 pass
  through; every other status, a missing engine or a signal is exit 2 for `tool` and exit 0 with a message for
  `idle`. The template lives in `lib/sdlc_engine/resources/templates/bindings/opencode-hook.sh`, the plugin's in
  `…/bindings/opencode-plugin.ts`.

### The projection (`sdlc bind opencode`)
- **R-10 What `desired("opencode")` returns** in a repo with `.aiops/`: 0037's specs unchanged (the `AGENTS.md` region,
  whose `opencode` wording about enforcement may change, and the 28 `.agents/` files), plus three groups of `file`
  projections: the plugin, the launcher, and the 12 agents. Without `.aiops/`, `bind opencode` stays guidance-only.
  `desired("claude")`, `desired("codex")` and `desired("gemini")` are byte-identical to `main`.
- **R-11 Agents.** A new mapping, `canonical/harnesses/opencode-agents.json` (bound by `opencode`, agents only),
  renders each contract into `.opencode/agents/sdlc-<id>.md` with front matter `description`, `mode: subagent` and an
  ordered `permissions` list (the last matching rule wins), the body being the contract's prompt:
  - `read-only`: deny `edit` `*`, deny `shell` `*`, then allow `shell` for each of the contract's command patterns;
  - `artifact-writer`, `docs-writer`, `test-writer`: allow `edit` (where they may write stays the gate guard's
    decision, as in the Claude projection), deny `shell` `*`, then allow each command pattern;
  - `implementer`: no restriction beyond OpenCode's defaults.

  0036's scope check holds: a `read-only` rendering never allows `edit`. A test reads every rendered file back and
  checks its rules against its contract's scope.
- **R-12 Lifecycle.** `bind`, `unbind`, `upgrade`, `repair` and `list-installed` treat the new files as 0037's:
  current, stale, modified or missing, every 0035 rule included. A user's `opencode.json`/`opencode.jsonc`, their own
  plugins and agents are never opened for writing. `unbind opencode` restores every file byte for byte.
- **R-13 Who may write `.opencode/`.** The plugin and the launcher decide what OpenCode enforces, and OpenCode loads
  any `.ts` in either plugin directory, keeping the first plugin of an id (R-1). So (approved by the maintainer,
  2026-12-20) `defaults/protected-paths` and `cli.HUMAN_OWNED_RE` gain `.opencode/sdlc-hook.sh`,
  `.opencode/plugins/**`, `.opencode/plugin/**`, `.opencode/agents/sdlc-*`, and the project config files
  `opencode.json`, `opencode.jsonc`, `.opencode/opencode.json`, `.opencode/opencode.jsonc` (a config can disable a
  plugin). An agent-run `bind`, `upgrade` or `repair` prints the human's command for them, as for `.codex/`.
- **R-14 What `bind opencode` says** after writing the plugin: OpenCode loads project plugins with no review step;
  a plugin that fails to load is skipped, so the guards are off until it loads (check OpenCode's log); idle checks
  only warn, in OpenCode's log alone; approvals are not accepted in OpenCode; CI's approval audit is the guarantee.

### Conformance
- **R-15 Corpus replay.** `tests/test_conformance.py` replays `tests/fixtures/guard-corpus.json` (unchanged) through
  `opencode` as it does through `codex`: `Bash` → `shell`, `Write` → `write`, `Edit` → `edit`, `Read`/`Grep`/`Glob` →
  `read`/`grep`/`glob`, `mcp__a__b` → `a_b`, malformed stays malformed. Not expressible (`MultiEdit`, `NotebookEdit`,
  Claude-only fields) goes in `tests/fixtures/opencode-unexpressible.json`, translation-only message changes in
  `opencode-differences.json`, each with its reason. The test fails on any unlisted difference, stale listing or
  uncounted entry. The plan records the counts. 0039's gate cases (R-16 there) also run through `opencode`.
- **R-16 Plugin behavior.** A test copies the plugin to a temporary `.mjs` and runs it under `node` (≥ 18, present on
  CI's runner; skipped locally with a note when absent) with a fake `ctx` and a stub launcher: exit 0 resolves; exit
  2, exit 1, a missing launcher, a killed child and a hang past the timeout each throw; `setup` spawns nothing; idle
  never throws. A static test checks that its only import is `node:child_process`.
- **R-17 Round trips.** In temporary git repositories holding a user `opencode.json` (LF and CRLF), a user plugin in
  `.opencode/plugins/` and a user agent in `.opencode/agents/`: `bind opencode`, the other harnesses, then every
  unbind order leave the tree byte-identical (`install-state.json` aside), the user files unopened for writing (bytes
  and mtime); an edited plugin or agent is kept and reported `modified`; `repair` restores a deleted launcher.
- Non-functional:
  - **Performance.** A `tool` decision for a plain shell command stays under 300 ms on the CI runner, as 0039's does;
    `setup` spawns nothing; no hook imports `canonical` or `projections`.
  - **Reliability.** Every failure of a tool call blocks (R-6, R-8, R-9); the idle path never blocks.
  - **Observability.** Every block names its rule, guard and procedure, shown by OpenCode as the call's error.

## Acceptance criteria
- **AC-1** The OpenCode adapter decides as Claude Code does: fixture payloads from v2.6.6's source for `shell`,
  `write`, `edit`, `patch`, `read`, `grep`, `glob` and an MCP tool get the same allow or block, rule id and message as
  the equivalent Claude Code calls; `cd`, an unreadable payload, an unpredictable `edit`, a crash or a missing engine
  exits 2. (R-1 to R-4, R-6, R-9)
- **AC-2** The plugin relays and fails closed: a block, any launcher failure or a timeout throws from
  `execute.before`; `setup` spawns nothing; `experimental.idle` runs `make check` and only logs a warning; no prompt
  opens a gate in OpenCode, and `sdlc approve`, `close` and `unlock` refuse under `OPENCODE=1`; the plugin imports
  only `node:child_process`. (R-5, R-7, R-8, R-16)
- **AC-3** `sdlc bind opencode` in a repository with a user `opencode.json` (LF and CRLF), plugin and agent adds the
  plugin, the launcher and the 12 `sdlc-` agents, recorded in the ledger, with permissions matching each contract's
  scope, and prints R-14's notes; the user files and the other harnesses' projections stay byte-identical; every
  unbind order restores the tree; `upgrade`, `repair` and `list-installed` handle the new files; run by the agent,
  the writes R-13 protects are refused with the human's command. (R-10 to R-14, R-17)
- **AC-4** The conformance suite passes for `claude`, `codex` and `opencode`: every corpus entry is compared, listed
  as not expressible, or listed as a difference, each with a reason, and the plan records the counts; the gate cases
  agree in every state. (R-15)
- **AC-5** The constraints and the docs: `make check` under `python3.12` and `bin/sdlc validate --all --ci --base
  main` pass with zero errors; `core/`, `guards/`, the Claude plugin files, `adapters/codex.py` and its hook files, and
  the corpus are unchanged; still 23 commands; every changed Python file parses as 3.9, stdlib only; `README.md` and
  `docs/install.md` document native support for `claude`, `codex` and `opencode`, Google Antigravity CLI as planned for
  0041, and the limits (R-14, the session marker, the pinned version, documentation and source fixtures instead of a
  live OpenCode CLI in CI); `docs/architecture.md` (adapters, threat model, Known gaps) and `CHANGELOG.md` follow.
  (Constraints, R-14)

## Data model
- **Install-state ledger (schema 2):** no new kind. The plugin, the launcher and the agents are `file` projections
  owned by `opencode`, recorded as 0037's are. An older engine reads them as files it knows. [AC-3]
- **New resources:** `lib/sdlc_engine/resources/templates/bindings/opencode-plugin.ts` and `opencode-hook.sh`;
  `canonical/harnesses/opencode-agents.json` (and its byte copy under `resources/canonical/`); the `opencode` guidance
  sentence in `harness-profiles.json`. 0038's `Boundaries` tests widen for exactly these (Open questions). [AC-3, AC-5]
- **`defaults/protected-paths` and `cli.HUMAN_OWNED_RE`:** R-13's entries (approved). [AC-3]
- **`cli.py` agent markers:** `OPENCODE=1` joins `CLAUDECODE` and `CLAUDE_CODE_CHILD_SESSION` for the human-only
  commands (R-7, approved). [AC-2]
- **Test fixtures (new):** `tests/fixtures/opencode-payloads/` (each with its `source` citation at v2.6.6),
  `opencode-tools.json`, `opencode-unexpressible.json`, `opencode-differences.json`. `guard-corpus.json` is
  unchanged. [AC-1, AC-4]

## API contracts
- **OpenCode plugin API v2.6.6** (consumed): R-1's default export, `ctx.tool.hook("execute.before")`,
  `ctx.session.hook("experimental.idle")`, `ctx.location`. A throw from `execute.before` refuses the call with its
  message. [AC-1, AC-2]
- **Plugin → launcher:** `/bin/sh .opencode/sdlc-hook.sh <tool|idle>`, R-3's JSON on stdin; `tool` answers exit 0
  (allow) or 2 (block, reason on stderr); `idle` always exits 0. [AC-1, AC-2]
- **`python3 -I -m sdlc_engine.adapters.opencode <tool|idle>`:** exit 0 or 2, never another status. [AC-1]
- **CLI:** no new command or option; `bind`, `unbind`, `upgrade`, `repair`, `list-installed` keep their syntax and
  exit codes. [AC-3, AC-5]

## Security & data-leak flags
- ⚠️ **The guards are off when the plugin doesn't load.** OpenCode logs and skips a plugin that fails to load
  (`supervisor.ts:54-60`), with no review step, so a syntax error, a missing runtime API after an OpenCode upgrade or
  a deleted file turns the guards off silently. Mitigation: the plugin is small and pinned to v2.6.6's API, the node
  test runs it, `bind` says to check OpenCode's log, and the docs name the pinned version. Residual, documented; CI's
  audit stays the guarantee. (maintainer)
- ⚠️ **An agent replaces or shadows the plugin.** OpenCode loads every `.ts` in `.opencode/plugin/` and
  `.opencode/plugins/`, sorted by path, keeps the first plugin of an id, and runs hooks in order, so an agent-written
  plugin could take the id `sdlc-zouj` first (`.opencode/plugin/` sorts before `plugins/`) or rewrite a call's input
  after our hook; a project config can disable the plugin. Mitigation: R-13. Residual: a later plugin the human
  installs can still rewrite inputs after ours. (decided: the maintainer approved R-13 on 2026-12-20)
- ⚠️ **The engine is imported from the agent's reach.** As 0039 R-8: `$ZOUJ_SDLC_LIB`, then the installed package,
  never the working tree. (decided in 0039)
- ⚠️ **The session marker.** `OPENCODE=1` is set only in the `shell` tool's environment, and the agent can unset it
  (`env -u OPENCODE`), which G-ENV-02 doesn't read (guards unchanged). Typed approvals stay off (decision 5), and
  the CLI refuses `approve`, `close` and `unlock` under `OPENCODE=1` as a deterrent (R-7). (decided: maintainer,
  2026-12-20)
- ⚠️ **Calls the hook doesn't see or can't predict.** Decision 7's residuals, narrowed by the source reading:
  `subagent` child sessions' calls do reach the hook (hooks are per server, not per session) and Code Mode's do if
  the plan confirms it (R-4); `webfetch` and `websearch` are unguarded, as in Claude Code; the `cd` tool and
  unpredictable `edit`s are refused; the user's own `!` shell and the TUI's terminal never pass a tool hook. The
  engine never writes `opencode.json` policies. Documented in Known gaps. (maintainer: accepted by the intent)
- ⚠️ **Overwriting user configuration.** No user file is opened for writing; unrecorded content at a projected path
  is refused; modified files are kept (0035). (owner)
- [ ] Data leak: none. Payloads go from the plugin to a local process on stdin; nothing is stored or sent; the idle
  check's output stays in OpenCode's local log.

## Architecture
```mermaid
sequenceDiagram
  participant O as OpenCode v2.6.6
  participant P as plugins/sdlc-zouj.ts
  participant L as sdlc-hook.sh
  participant A as adapters/opencode.py
  O->>P: tool.execute.before {tool, input}
  P->>L: spawn, JSON on stdin (25 s limit)
  L->>A: python3 -I -m … tool
  A->>A: claude_code.to_call → core.decide, guards
  A-->>P: exit 0 allow / 2 block
  P-->>O: resolve, or throw → call refused
```
- **One source of truth.** As 0039, the adapter builds the payloads Claude Code would send and calls the existing
  functions (`adapters/claude_code.py` `to_call`, `cli_hooks` gate hooks, `adapters/codex.py` judgment helpers);
  `core/`, `guards/` and `codex.py` don't change, and the conformance suite proves the translation.
- **Why a launcher and a plugin.** The plugin stays a dumb relay in the one language OpenCode loads; the launcher is
  0039's tested pattern for finding the engine outside the working tree and turning every failure into exit 2.
- **Alternatives considered.**
  - A plugin importing `@opencode/plugin`: rejected, an npm dependency the zero-dependency constraint forbids, and
    not needed (`define` is the identity).
  - The plugin calling `sdlc hook …`: rejected by decision 3; `sdlc` on PATH is plantable and G-GATE-07 refuses it.
  - OpenCode `policies` or `permissions` in `opencode.json` instead of a plugin: rejected by decision 7; they can't
    run the engine's rules and the file is the user's.
  - V1's plugin shape (a function returning `{"tool.execute.before": …}`): rejected; v2.6.6's docs mark V1
    deprecated (decision 1).

## Rollout & rollback
- **Rollout.** The next minor release. Nothing changes until a human runs `sdlc bind opencode` (or `upgrade --yes`
  where `opencode` is bound) in a repo with `.aiops/`; OpenCode loads the plugin at its next start.
- **Rollback.** `sdlc unbind opencode` removes the plugin, the launcher, the agents and its share of the skills; then
  revert the release. No ledger kind is added, so an older engine can unbind them too.
- **What to watch.** OpenCode releases after v2.6.6 that change the plugin API or `experimental.idle`, and reports of
  the plugin failing to load.

## Open questions
Answered by the maintainer (zoujagger), the tech-lead reviewer, on 2026-12-20, before approval:
- [x] **Protect `.opencode/`?** **Approved:** `.opencode/sdlc-hook.sh`, `.opencode/plugins/**`, `.opencode/plugin/**`,
      `.opencode/agents/sdlc-*`, `opencode.json`, `opencode.jsonc`, `.opencode/opencode.json` and
      `.opencode/opencode.jsonc` join `defaults/protected-paths` and `cli.HUMAN_OWNED_RE` (R-13).
- [x] **Refuse human-only commands under `OPENCODE=1`?** **Approved, as a deterrent:** `sdlc approve`, `close` and
      `unlock` refuse when `OPENCODE=1` is set, in `cli.py` only; the guards are untouched (R-7).
- [x] **The `cd` tool.** **Refused** (R-4).
- [x] **Where does the idle warning go?** **OpenCode's log only**, and the docs say so (R-8, R-14).
- [x] **Widen 0038's `Boundaries` tests?** **Approved**, strictly for the exact new resources: the plugin template,
      the launcher template, `opencode-agents.json` and its byte copy, and the `opencode` guidance sentence.
- [x] **Who reviews this high-risk spec?** **The maintainer is the tech-lead reviewer**, as for 0039.
