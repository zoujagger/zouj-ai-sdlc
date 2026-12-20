---
id: 0040
title: Full native support for OpenCode (plugin bridge, agents, docs)
status: Approved
spec: ./spec.md
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T07:47:34Z
approved-via: cli
approved-sha256: a035c40b18e6bd705d8ec7f2d2206d532bb67446b0934324023e0386309a700c
---

# Plan: Full native support for OpenCode (plugin bridge, agents, docs)

## Approach
The steps follow 0039's order, from the outside in:
1. **S1–S2:** the launcher, the plugin and guidance templates, the protection of `.opencode/` and the `OPENCODE=1`
   marker. They are small and independent of the adapter. S1 widens the `Boundaries` tests, so `make check` stays
   green from the first commit.
2. **S3–S5:** the adapter, one translation at a time: shell, write, reads and MCP; then `edit`, `patch`, Code Mode and
   the refusals; then idle. Each translation is proven against the Claude Code adapter on the same call.
3. **S6:** the plugin's behavior under `node`.
4. **S7–S8:** the agents mapping, then `desired("opencode")` and `bind opencode`.
5. **S9–S10:** the conformance suite and the round trips.
6. **S11–S12:** docs and verification.

Each step is one TDD cycle: its test is committed red first or, where a test pins wiring that can't fail before it
exists, a mutant run proves the test catches the fault. The mutant is never committed.

**What the source reading for the plan settled (spec R-4's "the plan confirms").** At v2.6.6 (`bd15a6c`):
- **`patch`:** the grammar (`packages/core/src/tool/patch-grammar.txt`) is the one `codex_patch` reads: Begin/End
  Patch, Add/Delete/Update File, Move to, `@@` context, ` `/`-`/`+` lines and End of File. `patch` reuses 0039's
  judgment unchanged.
- **Code Mode:** each call a Code Mode program makes fires `execute.before` with `codemode: true`
  (`packages/core/src/tool.ts:372-384`, and `:402-403`: "A nested call is its own call, with its own before hook").
  A call re-run after a suspend reuses its first run's outcome; a refused call never had one. So `execute` is
  **allowed**, and its calls are judged one by one.
- **`edit`:** OpenCode matches `oldString` exactly first, then line by line, ignoring trailing whitespace and
  normalizing typographic quotes, dashes and spaces (`tool/plugin/edit.ts:43-97`). R-4's rule stands: only a verbatim
  match is predictable, so any other match is refused (`G-FAIL-05`, with the procedure). This is stricter than
  OpenCode and never laxer (Risks).

**Two findings beyond the spec, for the maintainer's approval with this plan.**
- **The packaged copy of `protected-paths`.** As in 0039, the installed engine reads
  `lib/sdlc_engine/resources/defaults/protected-paths`, a byte copy of `defaults/protected-paths`. R-13 therefore
  changes that file under `resources/` too. S1's `Boundaries` widening names it beside the approved files, and S2
  keeps both copies equal with a byte test.
- **Glob syntax.** `protected-paths` uses bash glob syntax, in which `*` also matches `/`. Spec R-13's
  `.opencode/plugins/**` and `.opencode/plugin/**` are written `.opencode/plugins/*` and `.opencode/plugin/*`, which
  cover every depth (as `.git/*` does). S2's test proves a nested path is refused.

`OPENCODE=1` joins `approvals.running_under_agent()` (`lib/sdlc_engine/approvals.py:23`), the one function behind
the CLI's agent checks. So besides `approve`, `close` and `unlock` (`cli.py:368`, `:381`, `:400`), `init`, `setup`,
`bind`, `upgrade` and `repair` also act as they do for an agent when run from OpenCode's shell (`cli.py:469`, `:750`,
`:929`, `lifecycle.py:715`): they skip human-owned files and print the human's command. That follows from spec R-7's
"an agent marker beside `CLAUDECODE`"; S2 tests it.

Existing code reused, none of it rewritten:
- `adapters/codex.py`: `_judge_shell` (`:372`), `_judge_write` (`:385`), `_judge_patch` (`:442`), `_core` (`:332`),
  `_gate` (`:346`), `_env` (`:297`), `_root` (`:129`), `Blocked`, `PayloadError`, `DEADLINE_SECONDS`, read only.
  Codex's own refusals (`_runs_apply_patch`, `_worktree_refusal`, `_nested_repository_refusal`) are not called.
- `adapters/claude_code.py`: `to_call`, `encode_decision`, and the stop-verify wrapper.
- `projections.py`: `desired()` (`:690`), `_codex_hooks` (`:673`) as the pattern for `_opencode_files`, and
  `codex_hooks_note` (`:685`) for `opencode_note`.
- `canonical.py`: `render_projection` (`:556`) and `render_agent` (`:516`).
- `tests/test_conformance.py`'s `run_entry(entry, translate=…)` (`:164`), `problems()` (`:200`) and `Gates` (`:284`),
  and `tests/test_projection_integration.py`'s helpers.

## Steps
- [x] **S1**: The launcher, the plugin and guidance templates, and the `Boundaries` widening (R-8, R-9, R-14).
  - **`lib/sdlc_engine/resources/templates/bindings/opencode-hook.sh`:** 0039's launcher with the module
    `sdlc_engine.adapters.opencode` and the events `tool` and `idle`. At most 40 lines; any status but 0 and 2, a
    missing engine or a signal is exit 2 for `tool` and exit 0 with a message for `idle`.
  - **`lib/sdlc_engine/resources/templates/bindings/opencode-plugin.ts`:** spec R-8's plugin, at most 120 lines,
    no type syntax, one import (`node:child_process`). It spawns `/bin/sh <project>/.opencode/sdlc-hook.sh <event>`
    with `ctx.location.project.directory` as the project, writes `{v: 1, event, tool, input, codemode, sessionID,
    agent, cwd: ctx.location.directory}` on stdin, resolves on exit 0 and throws on anything else or after 25 s (the
    child killed). Idle is started without being awaited and logs its result with `console.warn`.
  - **`lib/sdlc_engine/resources/defaults/harness-profiles.json`:** the `opencode` guidance gains one sentence: with
    `sdlc bind opencode` in an initialized repo, the plugin blocks tool calls once OpenCode loads it. Its
    `capability` stays `passive`, and "advisory" stays (`tests/test_packaging.py:37-40`).
  - **`tests/test_canonical.py::Boundaries`:** widened for exactly the plugin and launcher templates,
    `harness-profiles.json`, `canonical/harnesses/opencode-agents.json` and its byte copy under
    `resources/canonical/`, and `resources/defaults/protected-paths` (Approach). A probe in a scratch clone (another
    file under `resources/` changed) must still fail.
  - Files: the three resources files (create, create, modify), `tests/test_canonical.py` (modify),
    `tests/test_opencode_launcher.py` (create)
  - Test first: `tests/test_opencode_launcher.py::Launcher` runs the launcher with `sh` and a fake `sdlc_engine` in a
    temporary `ZOUJ_SDLC_LIB`: statuses 0 → 0, 2 → 2, 1 → 2, an exception → 2, no engine → 2 with `G-FAIL-04`, TERM →
    2 with `G-FAIL-05`; `idle` with a broken engine → 0 with the message; a working-tree `lib/` that would allow is
    never imported. `::PluginText` checks the line count, the single import, the absence of type syntax and of
    `@opencode/` imports. Red before the files exist.
  - Mutant: drop the launcher's `case` default → a status-1 engine passes `tool`.
  - Covers: AC-1, AC-2, AC-5
- [x] **S2**: Protect `.opencode/` and add the `OPENCODE=1` marker (R-7, R-13).
  - **`defaults/protected-paths` and `lib/sdlc_engine/resources/defaults/protected-paths`:** eight lines beside the
    `.codex/` ones, reason "guardrails are human-owned; propose the change in chat": `.opencode/sdlc-hook.sh`,
    `.opencode/plugins/*`, `.opencode/plugin/*`, `.opencode/agents/sdlc-*`, `opencode.json`, `opencode.jsonc`,
    `.opencode/opencode.json`, `.opencode/opencode.jsonc`.
  - **`cli.HUMAN_OWNED_RE`** gains `\.opencode/sdlc-hook\.sh$|\.opencode/plugins?/|\.opencode/agents/sdlc-|
    (\.opencode/)?opencode\.jsonc?$`.
  - **`approvals.running_under_agent()`** also returns True for `OPENCODE=1`. The refusal messages name the marker
    they saw and keep the procedure (run the command in your own terminal).
  - Files: the two `protected-paths` copies, `lib/sdlc_engine/cli.py`, `lib/sdlc_engine/approvals.py` (modify),
    `tests/test_opencode_protection.py` (create)
  - Test first: `tests/test_opencode_protection.py`, red before the change:
    - through the Claude Code adapter in an initialized repo, a `Write` and shell writes (`echo x >`, `sed -i`, `rm`,
      `cp` into) of each protected path are refused, including a nested `.opencode/plugins/a/b.ts`; a `Write` of a
      user agent `.opencode/agents/mine.md` is not newly refused;
    - `lifecycle.agent_may_write` is False for each path;
    - with `OPENCODE=1` and no Claude marker, `sdlc approve`, `close` and `unlock` exit non-zero with the refusal
      and change nothing; without it (and without the Claude markers) `approve` works as before;
    - the packaged copy equals `defaults/protected-paths` byte for byte; the corpus replays unchanged.
  - Mutant: drop `.opencode/plugin/*` (singular) → the shadowing case passes.
  - Covers: AC-2, AC-3
- [x] **S3**: The adapter: entry point, payload, fail-closed handling, `shell`, `write`, reads and MCP (R-1 to R-4,
  R-6).
  - **`lib/sdlc_engine/adapters/opencode.py`:** `HOOKS = {"tool": "zouj-ai-sdlc", "idle": "stop-verify"}`,
    `CAPABILITIES = {"tool": "blocking"}`, `to_call`, `main`. It reads R-3's payload; the root is `codex._root(cwd)`.
    - `shell` (and V1 `bash`): `command` must be a string; `workdir` resolved against `cwd` as Codex's is; judged by
      `codex._judge_shell`.
    - `write`: `Write {file_path, content}` through `codex._judge_write`; `path`, or V1 `filePath`.
    - `read`, `grep`, `glob`: `Read {file_path}`, `Grep {pattern, path, glob: include}`, `Glob {pattern, path}`
      through guard-read (`codex._core("read", …)`).
    - Any name not in the tool table: `mcp__<name>` through guard-deploy.
    - The tool table, `tests/fixtures/opencode-tools.json`: every built-in tool id of v2.6.6's
      `packages/core/src/tool/plugin/*.ts`, each with its class (judged, allowed, refused) and source file. The
      adapter loads its classes from a module constant, and a test checks the two agree.
    - Failures: R-6. The 25 s deadline (`codex.DEADLINE_SECONDS`) and the gate's watchdog and backstop apply.
  - **`tests/fixtures/opencode-payloads/`:** one payload per tool and shape, each with a `"source"` key citing the
    v2.6.6 file and lines it relies on (R-1); the adapter drops the key.
  - Files: `lib/sdlc_engine/adapters/opencode.py`, `tests/fixtures/opencode-payloads/*`,
    `tests/fixtures/opencode-tools.json`, `tests/test_opencode_adapter.py` (create)
  - Test first: `tests/test_opencode_adapter.py`, red before the module exists:
    - `Contract`: conforms to `contracts.HarnessAdapter`; `blocking_capable` for `tool` only; no import of
      `canonical` or `projections` (`-X importtime`);
    - `Shell`, `Write`, `Reads`, `Mcp`: for 40 corpus commands and every read, write and MCP shape, the result
      (status, rule, message) equals the Claude adapter's on the equivalent call; `workdir` acts as a `cd`;
    - `FailClosed`: malformed stdin, a non-object, a missing or wrong-typed field, `v` ≠ 1, an unknown event each
      exit 2 with their rule; `port.decide` raising gives `G-FAIL-05`; a gate crash gives `G-FAIL-01`;
    - `ToolTable`: every class is valid and matches the module.
  - Mutant: the outer `except` returning 0 → `FailClosed` fails.
  - Covers: AC-1
- [x] **S4**: `edit`, `patch`, Code Mode and the refused tools (R-4).
  - **`edit`:** read the file (≤ 16 MiB, as Codex's limit); `oldString` found verbatim exactly once, or at least once
    with `replaceAll`, → Claude `Edit {file_path, old_string, new_string, replace_all}` through guard-files,
    guard-tests and the gate's `pre-edit`; a missing file, no verbatim match or several without `replaceAll` →
    `G-FAIL-05`, "OpenCode may apply this edit by a looser match the guard can't predict", procedure "re-read the file
    and retry with its exact text".
  - **`patch`:** `patchText` through `codex._judge_patch`.
  - **Code Mode:** a payload with `codemode: true` is judged like any other; `execute` is allowed (Approach).
  - **Refused:** `cd`, and every built-in the table classes as refused, with `G-FAIL-05` naming the tool.
  - **V1 aliases:** `bash`, `task`, `filePath`.
  - Files: `lib/sdlc_engine/adapters/opencode.py`, `tests/fixtures/opencode-payloads/*` (modify),
    `tests/test_opencode_adapter.py` (modify)
  - Test first: `::Edit` (verbatim, `replaceAll`, an artifact's `status:` edited → `G-ART-01` as in Claude Code, a
    whitespace-only or typographic-quote match → `G-FAIL-05`), `::Patch` (Add, Update, Move, Delete of an artifact,
    malformed), `::CodeMode`, `::Refused` (`cd`), `::Aliases`.
  - Mutant: accept a trailing-whitespace match → the looser-match case passes.
  - Covers: AC-1
- [x] **S5**: Idle, and no approvals (R-5, R-7).
  - **`idle`:** runs stop-verify through `claude_code`'s wrapper (`make check`, the `/fix` lock release) and always
    exits 0, printing `sdlc idle check: PASS` or the failure's summary on stdout. A crash prints the error and exits 0.
  - Files: `lib/sdlc_engine/adapters/opencode.py`, `tests/test_opencode_adapter.py` (modify)
  - Test first: `::Idle` (a failing `make check` → exit 0 with the failure printed; a passing one → exit 0 with PASS;
    the `/fix` lock released; a crash → exit 0); `::NoApprovals` (no code path reads a message, and `Plan Approved
    0001` in any payload field opens nothing; a static check that the module never names `approvals.approve`).
  - Covers: AC-2
- [x] **S6**: The plugin's behavior under `node` (R-8, R-16).
  - Files: `tests/test_opencode_plugin.py` (create), `tests/fixtures/opencode-plugin-harness.mjs` (create: imports
    the copied plugin, builds a fake `ctx` with `tool.hook`, `session.hook` and `location`, and a stub launcher
    chosen per case)
  - Test first: with `node` on PATH (CI's `setup-node` 22; skipped locally with a note when absent): `setup`
    registers exactly the two hooks and spawns nothing; exit 0 resolves; exit 2 throws with the engine's stderr;
    exit 1, a missing launcher, a killed child and a hang past the timeout (lowered by an env variable the harness
    sets only in the test) each throw `G-FAIL-04`; idle returns before the launcher finishes and never throws. Red
    while S1's template lacks a case.
  - Mutant: resolve on a non-zero exit → the exit-1 case fails.
  - Covers: AC-2
- [x] **S7**: The agents mapping (R-11).
  - **`canonical/harnesses/opencode-agents.json`** (bind `opencode`, agents only, no `skill` key): path
    `.opencode/agents/sdlc-{id}.md`, front `description`, `mode: subagent` and `permissions`.
  - **`lib/sdlc_engine/canonical.py`:** `render_projection` skips skills for a mapping with no `skill` key;
    `render_agent` renders a `{permissions}` placeholder from the contract's scope and commands as R-11's ordered
    list (YAML block sequence of `action`/`resource`/`effect`). The 0036 scope check rejects a rendering that would
    let a `read-only` contract `edit`.
  - **`make canonical`:** copies the mapping to `lib/sdlc_engine/resources/canonical/harnesses/`; the byte test pins
    it. Claude Code's `agents/` and `skills/` stay byte-identical.
  - Files: `canonical/harnesses/opencode-agents.json` and its copy (create), `lib/sdlc_engine/canonical.py`
    (modify), `tests/test_canonical.py` (modify)
  - Test first: `::OpenCodeAgents`: 12 files; each `read-only` file denies `edit` and `shell` before allowing its
    commands; writers allow `edit` and deny `shell` before their commands; the implementer has no rule; the YAML
    parses (a stdlib reader for this subset) and its body equals the contract's prompt; the other mappings' output is
    byte-identical to `main`.
  - Mutant: emit the `read-only` deny after the allows → the ordering test fails.
  - Covers: AC-3
- [x] **S8**: `desired("opencode")` and `bind opencode` (R-10, R-12, R-14).
  - **`projections.py`:** `_opencode_files()` returns the launcher and the plugin as `file` projections;
    `desired("opencode")` adds them after the mapped files (the 12 agents come through S7's mapping);
    `opencode_note(written)` returns R-14's lines when the plugin or launcher was written. Without `.aiops/`, bind
    stays guidance-only, as since 0037.
  - **`cli.py`:** `bind`, `upgrade` and `repair` print `opencode_note` as they print `codex_hooks_note`.
  - **`harness-profiles.json`'s region wording** for `opencode` is the only `AGENTS.md` change.
  - Files: `lib/sdlc_engine/projections.py`, `lib/sdlc_engine/cli.py` (modify), `tests/test_projections.py`,
    `tests/test_projection_integration.py` (modify)
  - Test first: `test_projections.py::OpenCodeDesired` (the new paths, and `desired()` of `claude`, `codex` and
    `gemini` byte-identical to `main`'s); `test_projection_integration.py::OpenCodeBind` (bind writes the 14 files and
    the note; an agent-run bind refuses the protected paths and prints the human's command).
  - Covers: AC-3
- [x] **S9**: The conformance suite (R-15).
  - **`tests/test_conformance.py`:** `opencode_payload(fx, entry)` translates `Bash` → `shell`, `Write` → `write`,
    `Edit` → `edit`, `Read`/`Grep`/`Glob` → `read`/`grep`/`glob`, `mcp__a__b` → `a_b`, malformed stays malformed;
    `Untranslatable` for `MultiEdit`, `NotebookEdit` and Claude-only fields. `Corpus` runs once per adapter;
    `Gates` runs its states through `opencode` too.
  - Files: `tests/test_conformance.py` (modify), `tests/fixtures/opencode-unexpressible.json`,
    `tests/fixtures/opencode-differences.json` (create)
  - Test first: the suite with empty lists fails on every untranslatable entry; the lists are then filled, each entry
    with its reason, and the counts recorded in the Deviation log.
  - Covers: AC-4
- [x] **S10**: Round trips (R-17).
  - Files: `tests/test_projection_integration.py` (modify)
  - Test first: `::OpenCodeRoundTrip`: a repo with a user `opencode.json` (LF, then CRLF), a user
    `.opencode/plugins/mine.ts` and a user `.opencode/agents/mine.md`; `bind opencode`, the other harnesses, then
    every unbind order leave the tree byte-identical (`install-state.json` aside) and the user files unopened for
    writing (bytes and mtime); an edited plugin or agent is kept and reported `modified`; `repair` restores a deleted
    launcher; unrecorded content at the plugin path is refused.
  - Covers: AC-3
- [x] **S11**: Docs (R-14, AC-5).
  - **`README.md`:** the bind section names native support for `claude`, `codex` and `opencode`; an "OpenCode plugin"
    subsection beside "Codex hooks" (what `bind opencode` writes, R-14's notes, idle warnings in OpenCode's log,
    approvals not accepted, the pinned version); Google Antigravity CLI planned for 0041; the projection table gains
    the agents row.
  - **`docs/install.md`:** the same, shorter, plus the engine install note (package or `ZOUJ_SDLC_LIB`).
  - **`docs/architecture.md`:** the OpenCode adapter in the hook map and the adapters paragraph; threat-model rows
    (the plugin skipped on load failure, shadowing and R-13, the session marker); "Left open by 0040" in Known gaps
    (looser `edit` matches refused, `cd` refused, `webfetch`/`websearch` unguarded, the user's own shell, plugins the
    human installs after ours, OpenCode releases after v2.6.6, source fixtures and no live OpenCode in CI).
  - **`CHANGELOG.md`:** the entry.
  - Files: the four docs (modify)
  - Test first: `tests/test_packaging.py` (modify): the README and `docs/install.md` name `opencode` as native, name
    0041 for Antigravity and v2.6.6; the `opencode` guidance keeps "advisory".
  - Covers: AC-5
- [x] **S12**: Verify the boundaries.
  - `make check` under `python3.12`; `bin/sdlc validate --all --ci --base main`; `git diff main --stat` shows no change
    under `lib/sdlc_engine/core/`, `lib/sdlc_engine/guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`,
    `adapters/claude_code.py`, `adapters/codex.py`, `adapters/codex_patch.py`, the Codex templates or
    `tests/fixtures/guard-corpus.json`; still 23 commands; every changed Python file parses with
    `ast.parse(feature_version=(3, 9))` and imports only the stdlib; the 28 `.agents/` files and the other harnesses'
    projections are byte-identical to `main`'s.
  - Files: none (verification; findings go to the Deviation log)
  - Test first: the checks above, each recorded with its output in the review.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A translation error lets an OpenCode call through that Claude Code blocks | Medium | High | S9 replays all 911 entries; any unlisted difference fails. S3–S4 compare each translation with the Claude path; seeded mutants prove the tests bite. |
| OpenCode skips the plugin after a load error, so the guards are silently off | Medium | High | Pinned to v2.6.6's API, run under `node` in S6, no import beyond `node:child_process`; `bind` says to check OpenCode's log; the docs and Known gaps state it. CI's audit stays the guarantee. |
| An OpenCode release after v2.6.6 changes the hook's payload or `experimental.idle` | High | Medium | An unknown payload shape blocks (`G-FAIL-02`); the docs name v2.6.6; idle failures never block. |
| Refusing non-verbatim `edit` matches annoys users | Medium | Low | The message gives the procedure; it only ever refuses more. Logged as a Known gap. |
| An agent-written plugin shadows or rewrites ours | Low | High | S2's protected paths cover both plugin directories at every depth; the mutant proves the singular one. Plugins the human installs remain a documented residual. |
| `OPENCODE=1` changes how `init`, `setup` and `bind` behave from OpenCode's shell | Medium | Low | It is the agent behavior they already have under Claude Code (Approach); S2 tests it, and the docs say to run them in your own terminal. |
| `node` is missing locally, so S6 skips | Medium | Low | CI runs `setup-node` 22 and S6 fails there if skipped (the test asserts `node` exists when `CI` is set). |
| The integration suite grows past its budget | Medium | Low | Paired runs are the knob (0038, 0039); measured in S10, any change logged. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_opencode_launcher.py::Launcher` | integration | Every launcher or engine failure blocks a tool call; the working-tree `lib/` is never imported |
| AC-1 | `tests/test_opencode_adapter.py::Contract`, `::Shell`, `::Write`, `::Reads`, `::Mcp`, `::FailClosed`, `::ToolTable` | unit | Each OpenCode tool decides as Claude Code does; every error blocks with its `G-FAIL` rule; only `tool` is declared blocking |
| AC-1 | `tests/test_opencode_adapter.py::Edit`, `::Patch`, `::CodeMode`, `::Refused`, `::Aliases` | unit | `edit` and `patch` judge every path they write; unpredictable edits and `cd` are refused; V1 names are read |
| AC-2 | `tests/test_opencode_adapter.py::Idle`, `::NoApprovals`; `tests/test_opencode_protection.py` (marker cases) | integration | Idle runs `make check` and never blocks; no prompt opens a gate; `approve`, `close`, `unlock` refuse under `OPENCODE=1` |
| AC-2 | `tests/test_opencode_plugin.py`, `tests/test_opencode_launcher.py::PluginText` | integration | The plugin throws on every block, failure and timeout, spawns nothing at setup, and imports only `node:child_process` |
| AC-3 | `tests/test_opencode_protection.py` | integration | The agent can't write the plugin directories, launcher, `sdlc-` agents or OpenCode config; both `protected-paths` copies are equal |
| AC-3 | `tests/test_canonical.py::OpenCodeAgents`, `tests/test_projections.py::OpenCodeDesired` | unit | The 12 agents' permissions match their scopes; `desired()` adds only OpenCode's files |
| AC-3 | `tests/test_projection_integration.py::OpenCodeBind`, `::OpenCodeRoundTrip` | integration | `bind opencode` installs and notes; every unbind order restores the tree; user config, plugins and agents are untouched |
| AC-4 | `tests/test_conformance.py::Corpus` (per adapter), `::Gates` | integration | All 911 entries are compared or listed with reasons, for `codex` and `opencode`; the gate cases agree in states 1–5 |
| AC-5 | `make check` (`python3.12`), `bin/sdlc validate --all --ci --base main`, S12's checks, `tests/test_canonical.py::Boundaries`, `tests/test_packaging.py` | verification | The constraints hold; only the approved files change under `resources/`; the docs state native support and its limits |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-20 | S4 | `EditArtifact` expects `G-GATE-04`, not the plan's `G-ART-01`; `Patch`'s delete case deletes `.aiops/config/protected-paths`, not `.aiops/README.md` | An edit of `approved-sha256` is refused by the gate guard as `G-GATE-04` in Claude Code too (the adapter reuses it); `.aiops/README.md` isn't an artifact, so deleting it is allowed on both harnesses. Logged after the S4 commit (b0479b9), not in it | this commit |
| 2026-12-20 | S6 | The plugin passes an exit 2 on as the engine's refusal only when its stderr starts with `BLOCKED [`; any other exit 2 is `G-FAIL-04` quoting it (S1's template changed) | S6 found that `/bin/sh` exits 2 for a missing launcher, so its error reached OpenCode without a rule id or procedure (still a block) | this commit |
| 2026-12-20 | S7 | `desired("opencode")` gains the 12 agents in S7, not S8, so S7 updates the tests that pinned it (`test_projections.HarnessProjections`, `CodexDesired`: the shared files are compared by their `.agents/` prefix; `test_projection_integration.Messages`: the unbind count by pattern) | `desired()` renders every mapping whose `bind` names the harness (0037 R-6), so the new mapping changes it at once | this commit |
| 2026-12-20 | S7 | The agents mapping puts the one template its agents reference (`templates/docs/release-notes.md`, from release-manager) in `.opencode/sdlc-assets/`, not `.agents/sdlc-assets/` | Keeps the 28 shared `.agents/` files exactly the 0037 set (R-10) instead of adding a 29th that only opencode owns | this commit |
| 2026-12-20 | S7 | `test_projections.Boundaries` gains `ALLOWED_0040` (`adapters/opencode.py`) | Its protected-path list includes `lib/sdlc_engine/adapters/`; S3 widened only `test_canonical.Boundaries` and missed this one, which S7's test run found | this commit |
| 2026-12-20 | S8 | The note is printed through a new `projections.hooks_note(written)` (codex's and opencode's notes) at the three sites that printed `codex_hooks_note`: `projections.run_bind` and `lifecycle`'s upgrade and repair; `cli.py` isn't changed. An agent-run bind holds back every blocked `.opencode/` path (`projections._held`), as it holds `.codex/`'s | Those are where 0039 prints its note; the plan named `cli.py` by mistake | this commit |
| 2026-12-20 | S9 | Counts: of the 911 entries, 894 replay through OpenCode (861 decided identically (corrected from 828 after review round 1, R1-8: 894 − 33 = 861), 33 listed differences, all blocks: 11 non-JSON texts and 3 mistyped fields refused by both with each adapter's own G-FAIL-02 message, 8 MCP names spelled `<server>_<tool>`, 7 calls with no tool input and 4 with a non-object input that the adapter refuses as unreadable), and 17 can't be made (`MultiEdit`, `NotebookEdit`, payloads naming no tool, Claude-only fields, guard-deploy-only entries) | Recorded as S9 asks | this commit |
| 2026-12-20 | S9 | `adapters/opencode.py`'s `_judge_edit` runs the guards before the verbatim match, so a refused edit carries the guard's rule (G-LOCK-01, G-FILE-04, G-SEC-04) instead of G-FAIL-05's "re-read and retry"; `Edit.test_unpredictable_edits_refused` moves to a fixture without `.aiops/` | Corpus entries tests-007 and tests-021 showed the misleading procedure; both orders refuse the call | this commit |
| 2026-12-20 | S10 | The round-trip tests passed when first run, so there was no red commit; a mutant (the plugin's path set to the user's `.opencode/plugins/mine.ts`) fails all 24 orders | S7 and S8 had built what they check; the mutant shows the tests can fail | this commit |
| 2026-12-20 | S11 | `tests/test_core.py`'s `Hygiene.ALLOWED_SKIPS` gains the node skip from S6 (a host condition; under `CI` the tests fail instead) | S6 added a skip this hygiene test refuses unless listed; found when S11 ran the doc-reading modules | this commit |
| 2026-12-20 | S11 | The README keeps "Claude Code is its first native adapter, and the only one today" in its opening and positioning lines; Codex and OpenCode are named natively in the bind section, Requirements and the OpenCode plugin section | `test_cli.Docs.test_governance_engine_positioning` pins that wording in the README, both plugin manifests and CLAUDE.md (0024); changing it means editing the manifests and the human-owned CLAUDE.md, outside this plan | this commit |
| 2026-12-20 | S12 | Verification. (1) `make check PY=python3.12`: lint and typecheck pass; 1463 tests, 8 failures, all `test_packaging.PackageBuild`, because this machine's python3.12 has no `build` module; those 8 pass under `python3` (3.14), and CI installs `build`. (2) `bin/sdlc validate --all --ci --base main`: 39 intents, 0 errors. (3) `git diff main` is empty for `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py`, the Codex templates, `resources/hooks/` and the corpus. (4) 23 commands. (5) The 17 changed Python files parse with `feature_version=(3, 9)`; `lib/` imports only the stdlib. (6) `desired()` hashes against main's: `claude`, `codex` and `gemini` are unchanged, opencode's 28 `.agents/` files are unchanged, opencode's guidance region changed (S1's sentence), and 15 opencode files are new (12 agents, 1 asset, the launcher, the plugin) | Recorded as S12 asks. An earlier run failed `OpenCodeAgents` on a stale `__pycache__`: S7's mutant and its restore had the same size and mtime second; the caches were cleared and the rerun passes | this commit |
| 2026-12-20 | Review R1-1, R1-2, R1-7 | `automation_create`, `automation_update`, `opencode_session_create`, `opencode_session_prompt`, `opencode_artifact_create` and `opencode_artifact_update` move from allowed to refused (`TOOL_CLASSES`, `REFUSED_WHY`, `tests/fixtures/opencode-tools.json`) | An automation's shell action runs outside `execute.before`; a session created or prompted elsewhere may not load the plugin; an artifact reads local files unjudged | this commit |
| 2026-12-20 | Review R1-3 | A machine-prefixed shell `workdir` and every `patch` path (`Add`, `Update`, `Delete`, `Move to`) are refused (`G-FAIL-05`, "another machine") before the patch is judged | The adapter judged `local:/abs` as a relative name while OpenCode runs it at `/abs` | this commit |
| 2026-12-20 | Review R1-4, R1-6 | `defaults/protected-paths` (both copies) and `cli.HUMAN_OWNED_RE` cover every depth: `*/opencode.json(c)`, and `.opencode/{plugins,plugin,agents,agent,modes,mode}/*` at the root and under `*/`. `.opencode/agents/sdlc-*` became `.opencode/agents/*`, so the user's own agents are human-owned too (S2's `test_user_agent_stays_writable` became `test_not_targets_stay_writable`) | OpenCode reads config and `.opencode/` from each directory up to the root (`config/discovery.ts:99-108`) and agents from four folder names (`config/plugin/agent.ts:22-27`), where a later agent file of the same name appends rules after ours | this commit |
| 2026-12-20 | Review R1-5 | `~/.config/opencode/` is in `defaults/toolchain-paths` (both copies; `test_canonical`'s `OPENCODE_RESOURCE_ROWS` gains the packaged copy), not in `protected-paths` as the round-2 request said | `protected-paths` is relative to the repo and gated; a path outside the repo, refused in every repo, is what `toolchain-paths` is for (G-TOOL-04) | this commit |
| 2026-12-20 | Review R1-6 | Every restricted scope (read-only, artifact-, docs- and test-writer), not only read-only, denies `*` first, then allows the actions its capabilities map to (`agent.actions`: read, grep, glob, edit) and its commands; the mapping's `permissions` table now names `restricted` or `null` | A writer could also delegate (`subagent`) or use tools outside its contract; deny-first keeps every scope to its capabilities, as OpenCode's own `explore` agent does | this commit |
| 2026-12-20 | Review R1-8 | The corpus count is 861 identical (894 − 33), corrected in `docs/architecture.md`, `CHANGELOG.md` and the S9 row | The S9 arithmetic was wrong | this commit |
| 2026-12-20 | Review R1-9 | The plugin spawns the launcher `detached` and kills its process group on a timeout (S1's template, 115 lines) | Killing only `/bin/sh` left the engine running until its own deadline | this commit |
| 2026-12-20 | Review R2-1 | Every file path (`_path`: write, edit, read, grep, glob, the browser's `path`) and every patch header path has a leading `~` or `~/` expanded to the home directory before it is judged; `~user` stays as given | OpenCode expands them (`file-access.ts:120-129`) while the adapter judged `~/.bashrc` as a relative name, so the always-on toolchain and secret checks missed it | this commit |
| 2026-12-20 | Review R2-2 | `defaults/toolchain-paths` (both copies) gains `*/opencode.json`, `*/opencode.jsonc` and `*/.opencode/{plugins,plugin,agents,agent,modes,mode}/*` spelled out, six lines, not the requested `*/.opencode/{plugin*,agent*,mode*}/*` | A pattern list allows at most two `*` per pattern; the three-star spelling made the whole list unusable (G-FAIL-06, every write refused). Side effect, documented: in a repo without `.aiops/`, a shell write to the repo's own `opencode.json` is refused too | this commit |
| 2026-12-20 | Review R2-3 | The built-in browser plugin's 43 operations and the 4 `console_watch` tools join `TOOL_CLASSES` and the fixture (99 names): `browser_files_upload`/`_drop` refused, `browser_tabs_open`/`browser_navigate` judged (a `path` as a Read), the rest allowed; `ToolTable` accepts sources under `packages/plugin-browser/src/` | They reached the deploy guard as unknown MCP names and were allowed, so an upload of a secret passed the secret-read guard | this commit |
| 2026-12-20 | Review R2-4 | Documented under "Left open by 0040" (a link made earlier reaches a protected `.opencode/` path), with Claude Code's `.claude` parity; no code change | The same class is open on main for every harness | this commit |
| 2026-12-20 | Review R2-5 | A machine path is read as OpenCode reads one (`environment/path.ts:57-90`: a prefix of two characters or more, a rooted rest, not `//`), so `C:\x`, `notes:1.txt` and `local:rel` are local names; the `*** Environment ID:` preamble right after `*** Begin Patch` is dropped, as OpenCode's parser ignores it | False blocks found in round 2 | this commit |
| 2026-12-20 | Review R2-6 | The plugin spawns the idle launcher in OpenCode's process group (`detached: event !== "idle"`); a tool call's launcher keeps its own group for the timeout kill | A Ctrl-C that ends OpenCode now ends an idle `make check` too | this commit |
| 2026-12-20 | Review R2-7 | The S9 row's correction note names R1-8 (review round 1); the render check refuses a capability mapped to `shell` or `*` for any restricted scope (`test_restricted_never_allows_shell_or_everything`) | Wording error; only a contract's command patterns may allow shell | this commit |
| 2026-12-20 | Review R2-1, R2-2 | Two red-test fixes before green: the tilde patch Add targets became files that don't exist yet (`~/.zshrc`, `plugins/y.ts`; `~/.bashrcy` named no toolchain file), and the above-the-repo Write cases accept G-FILE-04 as well as G-TOOL-04 (the nested protected glob matches first in an initialized repo, as in round 1's test) | Test errors, found when the fix went green; both still require a block | this commit |
| 2026-12-20 | Review R3-1 | Paths are placed as OpenCode places them: `~/rest` is `home + "/" + rest` with its leading slashes dropped (`~//bin/tool` keeps the home), any other `~name…` goes to the guards as `normpath(join(cwd, path))` (a relative name to OpenCode; the guards would expand `~user`), and the `workdir` is `realpath(normpath(join(cwd, …)))` with no `expanduser`; `_local`, `_path` and `_patch_text` take the cwd | Round 3 placed `~//bin/tool` at `/bin/tool`, let the guards expand `~root/..`, and followed a `workdir` link before folding `..` (shell.ts:489 folds first), so writes to protected files and `rm -rf .aiops` passed | this commit |
| 2026-12-20 | Review R3-2 | `defaults/toolchain-paths` (both copies) replaces round 2's six `*/.opencode/<folder>/*` lines with `*/.opencode` and `*/.opencode/*`, which cover them; `test_opencode_protection.Toolchain.GLOBS` follows | Moving, copying or linking a whole `.opencode` folder above the repo passed. Side effect, documented in README and architecture: outside an initialized repo, in every session (Claude Code's too), a shell write into any `.opencode/` or to any `opencode.json` is refused, the plain repo's own included | this commit |
| 2026-12-20 | Review R3-3 | `tabs_open`/`navigate` judge every local file the browser plugin would show (`_browser_files`): a `path`, or a `file:` or `workspace:` address in `url` or `path`; raw and percent-decoded, with and without a line suffix, and for `file:` without a root also as `/…` (node's reading); a `workspace:` address with no path is refused; a `file://` of another host is left to the plugin, which refuses it. `urllib.parse` is imported inside the function | Those spellings skipped the read check (plugin-browser tools.ts:325-335, files.ts:74-103) | this commit |
| 2026-12-20 | Review R3-4 | `browser_fill_form` (rpc.ts:400) joins the table and fixture: 44 browser operations, 100 names; docs corrected (the `~user` wording, the wider toolchain side effect); this row supersedes the counts in the R2-2 and R2-3 rows above | Round 3 found the operation missing and the docs short of the real behavior | this commit |
| 2026-12-20 | Review R3-5 | Workspace ids of any length (`wrk_[A-Za-z0-9_-]+`, packages/schema/src/workspace-id.ts:5) are machine prefixes; R2-6's idle group is checked by a run (`test_idle_stays_in_opencode_group`, a stub launcher printing its and its parent's process group). Left as they are, all failing closed: a context line that looks like a header is rewritten too, a heredoc-wrapped patch or a header with leading whitespace is judged as Codex's parser reads it (a block), and the render check stays a deny list (`edit` for read-only, `shell` and `*` for every restricted scope) | The NITs that change no decision are noted rather than reworked | this commit |
| 2026-12-20 | Review R3-6 | Documented under "Left open by 0040": a directory link followed by `..` in a write's path (`homebin/../src/app.py`): the harness writes where the text folds to, while the guards judge where the file system lands, as on main for Claude Code; no code change (corrected in review round 4, R4-4: the first wording had the two reversed; closed for OpenCode by R4-1) | Same on main, for every harness | this commit |
| 2026-12-20 | Review R3-1..R3-3 | Red-test fixes before green: the `~///.bashrc` pair became `~///.zshrc` (an Add of the existing `.bashrc` fails differently from both), the folder commands take their sources from `../outside/` (a source in the repo meets the lock first in an initialized repo), and the fixture's own `homebin` link is reused | Test errors, found while the fix was written and corrected before the red commit (`438a274` holds the final tests; review round 4, R4-5); each still requires the same block as its reference spelling | this commit |
| 2026-12-20 | Review R4-1 | `_home` gives the guards OpenCode's resolved, absolute path only where their reading could differ: after a `~` expansion, when any component starts with `~` (`./~root/..`, `.//~nobody/`), and when a `..` folds elsewhere than `realpath` lands (`homebin/..`, closing R3-6 for OpenCode); any other path goes as written. Not every path, as the request said | Making every path absolute changed 20 adapter-test messages (the guards quote the path) and one rule (`tests-009-init`: G-FILE-04 before G-TEST-01) against Claude Code's corpus decisions, for paths both read the same way | this commit |
| 2026-12-20 | Review R4-2 | In an initialized repo, a shell `workdir` that resolves outside it is refused (`_inside`, G-FAIL-05); a relative `workdir` is joined to the call's cwd. Docs note that Codex and Claude Code from outside the repo behave as before on main | `workdir: "~"` ran `rm -rf <repo>/.aiops` with the gates off. The cwd join is a regression found while narrowing R4-1 (the narrowed `_home` returns a relative path), pinned by a test from `src` with `workdir: ".."`, which passed before this round too | this commit |
| 2026-12-20 | Review R4-3 | `_browser_names` judges each browser spelling with `\` read as `/` too, raw and percent-decoded (`.\.env`, `src\..\.env`, `%5C`) | The plugin reads every `\` as `/` (files.ts:100) | this commit |
| 2026-12-20 | Review R4-4 | The R3-6 text (architecture, the plan row) states the mechanism the right way round; the `~name` claims (README, architecture, CHANGELOG) describe R4-1's behavior | Round 4 found them reversed or ahead of the code | this commit |
| 2026-12-20 | Review R4-5 | `urllib.parse` is imported at module top (pathlib already loads it, on 3.9 too); `test_packaging`'s no-`typing` check imports `opencode` as well, and `Round5.test_import_loads_no_typing` checks it from the tree (the packaging test needs `build`); the R3-1..R3-3 test-fix row is reworded. The browser path's `~/` expansion stays: stricter than the plugin, never laxer | NITs | this commit |
