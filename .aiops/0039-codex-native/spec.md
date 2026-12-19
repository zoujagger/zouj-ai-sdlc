---
id: 0039
title: Full native support for OpenAI Codex (hooks and config)
status: Approved
risk: high             # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T13:09:19Z
approved-via: cli
approved-sha256: 6610335c6ddec22b34a1dc3388adb6220070475094adef447a30758fae01d43d
---

# Spec: Full native support for OpenAI Codex (hooks and config)

## Summary
The intent asks for the SDLC to be enforced inside OpenAI Codex, not only described there. Codex should block what
Claude Code blocks, accept the typed approval phrases, and run the end-of-turn check, using the rules the engine
already has. This spec does four things:

- **A Codex adapter that translates, not re-implements.** `lib/sdlc_engine/adapters/codex.py` reads a Codex hook
  payload and turns each Codex tool call into the call Claude Code would have made: a `Bash` command, or one `Write`
  per file an `apply_patch` changes. It then runs the same decision paths Claude Code's hooks run:
  - the governance core: `core.port.decide()` through `claude_code.to_call`, for guard-bash, guard-deploy,
    guard-files and guard-tests;
  - the gate guards: `guards.check_bash` and `guards.check_edit`, through `cli_hooks`;
  - the prompt approvals: `cli_hooks.hook_prompt`'s approval branch;
  - the stop check: `inner_loop`'s stop-verify.

  Rule ids, messages and procedures are therefore the ones the engine already emits. Every error, missing engine or
  unreadable payload becomes a block.
- **A ledger-tracked projection into `.codex/hooks.json`.** `bind codex` adds:
  - three hook entries: `PreToolUse`, `UserPromptSubmit` and `Stop`;
  - one small, fail-closed launcher, `.codex/sdlc-hook.sh`.

  Both are recorded in the install-state ledger. `.codex/config.toml` is never read or written, no
  `.codex/agents/*.toml` is created, and 0037's `.agents/skills/` and `AGENTS.md` projections keep their bytes.
- **A conformance suite.** The 911-decision guard corpus replays through both adapters. Every call Codex can express
  must get the same exit status, rule id and message. The calls it can't express are listed in a fixture, each with
  its reason. Round trips of `bind`/`unbind codex` run on a repository that already has its own `.codex/config.toml`
  and `.codex/hooks.json`, in LF and CRLF.
- **Honest limits.** The docs, the threat model and `bind codex`'s output state the following:
  - Codex runs project hooks only in a trusted project, after the human's `/hooks` review, which is pinned to each
    hook's hash.
  - Codex has no session marker like `CLAUDECODE`.
  - Codex's own failure handling is undocumented.
  - CI uses fixtures built from OpenAI's documentation, not a live Codex CLI.

The intent's decisions apply here:
- hooks only in `.codex/hooks.json`;
- a portable command that fails closed;
- `PreToolUse`, `UserPromptSubmit` and `Stop`;
- typed gate phrases accepted;
- `PreToolUse` declared blocking;
- skills only, no custom agents;
- documentation fixtures as the evidence.

Risk is **high**: this is the first adapter after Claude Code's, and an error in it would let a Codex agent pass a
gate. The maintainer (zoujagger) is the tech-lead reviewer for this spec.

## Requirements
### The Codex adapter (`lib/sdlc_engine/adapters/codex.py`)
- **R-1 Entry point.** The adapter is run as `python3 -I -m sdlc_engine.adapters.codex <event>`, where `<event>` is
  `pre-tool-use`, `user-prompt-submit` or `stop`. It reads one JSON object from stdin, decides, writes the response,
  and exits 0 (allow) or 2 (block). Its contract:
  - `HOOKS` maps the three events to the names they run under.
  - `CAPABILITIES = {"pre-tool-use": "blocking"}`, so `adapters.blocking_capable` holds for `PreToolUse` only.
  - Prompt submission and end of turn aren't guards. They follow `claude_code.py`'s semantics: a prompt never
    blocks, and a stop is held back as stop-verify decides.
  - `to_call(name, data, raw, env)` and `main(argv)` match `core/contracts.HarnessAdapter`.

  The module imports the core, `adapters.claude_code`, `cli_hooks` (only for the gate and prompt paths) and the
  stdlib. Never `canonical` or `projections`.
- **R-2 The project root.** The project root is the git work tree's top found from the payload's `cwd`, as
  `cli.project_root(cwd)` finds it, and is passed where Claude Code passes `CLAUDE_PROJECT_DIR`. A payload without a
  string `cwd` is unreadable (R-7).
- **R-3 Shell calls.**
  - **Which calls.** A `PreToolUse` payload is a shell call when its `tool_name` is `Bash`, `shell`, `local_shell` or
    `exec_command`.
  - **The command.** `tool_input.command` is read as follows:
    - a string, as is;
    - a list of strings of the form `[<sh|bash|zsh>, -c|-lc, <script>]`, as `<script>`;
    - any other list of strings, as `shlex.join(list)`;
    - anything else, as unreadable.
  - **The working directory.** A string `tool_input.workdir` (or `cwd`) is the call's working directory, resolved
    against the payload's `cwd`.
  - **Judgment.** The adapter builds the Claude-shaped `Bash` payload
    (`{"tool_name": "Bash", "tool_input": {"command": …}, "cwd": …}`) and runs, in Claude Code's order: guard-bash,
    guard-deploy (both `claude_code.to_call` → `core.port.decide`), then the gate guard (`guards.check_bash` through
    `cli_hooks`, with its watchdog and backstop as `sdlc hook pre-bash` arms them). The first block is the answer.
  - **`apply_patch` inside the shell.** A shell command whose first word is `apply_patch` or `applypatch`, with its
    patch as a heredoc body or a single argument, is judged as the `apply_patch` call R-4 describes, in addition to
    the shell checks. Any other mention of `apply_patch` in a command word position (after `;`, `&&`, a pipe, in
    `bash -c`) is refused with `G-FAIL-05`: the adapter can't read that patch.
- **R-4 `apply_patch`.** A `PreToolUse` payload with `tool_name` `apply_patch` (or `Edit` or `Write`, Codex's
  aliases for it) carries the patch text in `tool_input.command` (or `tool_input.input`). The adapter parses Codex's
  patch format strictly: `*** Begin Patch` … `*** End Patch`, with `*** Add File:`, `*** Delete File:` and
  `*** Update File:`, optionally followed by `*** Move to:`. Hunks start with `@@`, and their lines are prefixed with
  ` `, `-` or `+`. An optional `*** End of File` may close one.
  - **Each operation is judged as the call Claude Code would make:**
    - **Add** → a `Write` of the added lines to that path.
    - **Update** → a `Write` of the file's complete new content. The adapter computes it by applying the hunks to
      the current file, as Codex does: context matched exactly, then ignoring trailing whitespace, then ignoring
      surrounding whitespace.
    - **Update with Move** → a `Write` of the new content to the destination, plus the shell command
      `rm -- <source>`.
    - **Delete** → the shell command `rm -- <path>`.

    Each `Write` runs guard-files, guard-tests and the gate's `guards.check_edit`. Each `rm` runs R-3's shell checks
    (so a deleted artifact gets `G-ART-05`, as a shell `rm` does). Paths are quoted with `shlex.quote` and resolved
    against the working directory, as R-3 resolves them. Every operation is judged; the first block is the answer.
  - **A patch that can't be read is a block.** This covers a missing begin or end marker, an unknown header, a hunk
    whose context isn't found, an Update or Delete of a missing file, an Add of an existing file, two operations on
    one path, a path over 4,096 bytes, or a patch over 1 MiB. Such a patch is `G-FAIL-02` (malformed) or `G-FAIL-03`
    (over a bound), naming the cause.
- **R-5 MCP tools.** A `tool_name` starting with `mcp__` is judged by guard-deploy, as Claude Code's
  `mcp__.*deploy.*` matcher does. The adapter runs guard-deploy for every `mcp__` call: the rule itself allows the
  calls that aren't deploys. Any other `tool_name` is refused with `G-FAIL-05`, naming the tool. The hook's matcher
  (R-9) sends only these tools to the adapter.
- **R-6 Prompt submission and end of turn.**
  - **Prompt submission.** `user-prompt-submit` reads `prompt` and `cwd`. An exact `Intent|Spec|Plan Approved
    [NNNN]` typed as the whole prompt (`cli.APPROVE_RE`) is approved through the code `cli_hooks.hook_prompt` runs:
    `approvals.approve(root, intent, kind, via="prompt")`.
    - The approval commit, its trailer and the CI audit are unchanged.
    - The response carries Claude Code's `additionalContext` message, plus a `systemMessage` that shows the human
      whether the gate opened.
    - The `/zouj-ai-sdlc:setup <profile>` command (`cli.PROFILE_RE`) is **not** acted on under Codex: the intent
      decided gate phrases only.
    - Every other prompt passes untouched (exit 0, no output), and nothing happens without `.aiops/`.
  - **End of turn.** `stop` runs stop-verify (`inner_loop`), with the payload's `stop_hook_active` as Claude Code's
    loop guard reads it. A failing `make check` exits 2 with stop-verify's message, which Codex treats as "continue",
    and releases the `/fix` lock as in Claude Code.
- **R-7 Fail closed.** For `pre-tool-use`:
  - Unreadable stdin, a non-object payload, a missing or wrong-typed field, or an unknown event is `G-FAIL-02`.
  - An exception anywhere is `G-FAIL-05` (`port.internal`), and a gate-guard crash is `G-FAIL-01`, as
    `cli_hooks.dispatch` reports it.
  - Each is exit 2 with `BLOCKED [rule] by <guard>: <reason>` and `Procedure: …` on stderr, the same encoding as
    `claude_code.encode_decision`.

  For `user-prompt-submit`, an error approves nothing and exits 0 with the error on stderr, as Claude Code's prompt
  hook does. For `stop`, the engine's failure follows stop-verify's adapter rule: block once, then let a stop through
  whose payload shows `stop_hook_active: true`.
- **R-8 The launcher, `.codex/sdlc-hook.sh`.** A POSIX `sh` script of at most 40 lines, projected as a `file`:
  - It runs the engine with `/usr/bin/python3 -I` (else `python3 -I`) as `-m sdlc_engine.adapters.codex "$1"`,
    stdin passed through.
  - It finds the engine in `$ZOUJ_SDLC_LIB` (a directory holding `sdlc_engine`), if set, else in the installed
    package. It **never** imports from the repository's own working tree, which the agent can edit.
  - It passes exits 0 and 2 through. Every other status, a missing `python3` or engine, or a TERM, INT or HUP signal
    becomes exit 2, with a `G-FAIL-04` or `G-FAIL-05` message naming the cause and the fix: install the engine, or
    set `ZOUJ_SDLC_LIB`.
  - The README's install and quickstart sections say that Codex hooks need the engine installed as a package or
    `ZOUJ_SDLC_LIB` set. In particular, running Codex inside the zouj-ai-sdlc repository itself needs one of the two,
    since the launcher never reads its working-tree `lib/` (maintainer decision, 2026-12-19).
- **R-9 The hook entries.** Each command is `sh "$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh" <event> ||
  exit 2`. The `|| exit 2` turns a missing launcher, a failed `git rev-parse` or any status Codex might mishandle
  into a block, since Codex documents only exit 2 and the JSON deny. The entries are:
  - `PreToolUse`: matcher `^(Bash|shell|local_shell|exec_command|apply_patch|Edit|Write|mcp__.*)$`, `timeout: 60`
    (the engine blocks by itself within 12 s), `statusMessage: "sdlc-guards"`;
  - `UserPromptSubmit`: `timeout: 30`, `statusMessage: "sdlc-approvals"`;
  - `Stop`: `timeout: 600` (as in Claude Code's `hooks.json`), `statusMessage: "sdlc-stop-verify"`.

  The template lives in `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json`.

### The projection (`sdlc bind codex`)
- **R-10 What `desired("codex")` returns.**
  - 0037's specs, unchanged: the `AGENTS.md` region and the 28 `.agents/` files.
  - The launcher `.codex/sdlc-hook.sh`, as a `file`.
  - The three hook entries, as one projection of a new kind, `json-items` (R-11), at `.codex/hooks.json`.

  Nothing touches `.codex/config.toml` or `.codex/agents/`. `desired("claude")`, `desired("gemini")` and
  `desired("opencode")` are byte-identical to `main`, and so are the 28 `.agents/` files.
- **R-11 The `json-items` kind.** It owns array items inside a JSON file the user may share. Each owned item is a
  matcher group at a recorded pointer (`["hooks", "<Event>"]`). Every handler in it runs `.codex/sdlc-hook.sh`, and
  its `statusMessage` starts with `sdlc-`.
  - **Apply.** The kind appends the item to the array, creating the array, the parent keys or the file when they're
    missing, and records what it created. It splices the text: every byte outside the inserted span stays as it
    was, the newline style (LF or CRLF) and the indentation are taken from the file, and a new file uses LF and two
    spaces. Re-parsing must give the old document plus the item, or the write is refused.
  - **Recognising an item.** An item is current when an array element equals the recorded value. It is modified
    when the recorded marker (`statusMessage`) is present with another value; modified items are kept, never
    rewritten. It is missing when neither is present.
  - **Unbind.** It removes exactly the recorded items, and the keys and file the engine created once they're empty.
    The bytes return to what they were before the bind (the postcondition: parse and compare, as `toml-tables` does).
  - **Ledger checks.** `validate_entry` checks a `json-items` entry as the other kinds are checked: the pointer, the
    marker, the created flags. An invalid entry names no harness (0038 R-7).
  - **Refusals.** The file must be a regular JSON object no larger than 1 MiB, with no duplicate keys on the path.
    A file that fails to parse, a pointer that holds a non-array, or a `hooks` that isn't an object is refused with
    nothing written: "fix `.codex/hooks.json` by hand, then run the command again".
- **R-12 Lifecycle.** `bind`, `unbind`, `upgrade`, `repair` and `list-installed` treat the launcher and the hook
  items as they treat 0037's files: current, stale, modified or missing, every 0035 rule included.
  - `upgrade` replaces a stale item or launcher and says that Codex will skip the changed hook until the human
    reviews it in `/hooks`.
  - Without `.aiops/`, `bind codex` stays guidance-only, as since 0037.
  - Run by the agent, a write to `.codex/` follows R-13.
- **R-13 Who may write `.codex/`.** The launcher and `hooks.json` decide what Codex enforces, so the agent must not
  change them. `.codex/hooks.json` and `.codex/sdlc-hook.sh` become human-owned:
  - they join `cli.HUMAN_OWNED_RE`, so an agent-run `bind`, `upgrade` or `repair` prints the human's command, as for
    `.claude/`;
  - they join `defaults/protected-paths` beside `.claude/settings.json`, so the guards refuse the agent's Edit,
    Write and shell writes there.

  The second change is a guard data file outside `core/` and `guards/`. The maintainer approved it on 2026-12-19
  (Open questions).
- **R-14 What `bind codex` says.** After a bind that wrote hooks, three lines, in the output and in the README:
  - Codex runs project hooks only in a trusted project, and only after you review them in `/hooks`.
  - That trust is pinned to each hook's hash, so a hook changed by `upgrade` is skipped until reviewed again.
  - The hooks are a guardrail: CI's approval audit is the guarantee.

  The `codex` guidance section in `AGENTS.md` (`defaults/harness-profiles.json`) says the same in one sentence. Its
  `capability` stays `passive`: the guidance itself never blocks.

### Conformance suite
- **R-15 Corpus replay.** `tests/test_conformance.py` replays every entry of `tests/fixtures/guard-corpus.json`
  (unchanged) through both adapters, in the corpus's setup, and compares exit status, rule id and stderr.
  - **How the Codex side expresses a call:**
    - `Bash` stays `Bash`.
    - `mcp__*` stays as it is.
    - `Write` becomes an `apply_patch` Add, or Delete + Add when the file exists.
    - `Edit` and `MultiEdit` become an `apply_patch` Update built from the file's content before and after.
    - Malformed payloads (`raw`) stay malformed.
  - **Not expressible, listed with their reasons** in `tests/fixtures/codex-unexpressible.json` (id → reason):
    - `Read`, `Grep` and `Glob` (guard-read): Codex has no such tools, and reads happen through the shell;
    - `NotebookEdit`;
    - guard-deploy's `Write` entries;
    - any entry whose meaning depends on a Claude-only field.
  - **Listed differences.** A message that differs only because the call was translated (for example, the tool's
    name in the text) is allowed only if listed in `tests/fixtures/codex-differences.json` (id → old and new text,
    reason).
  - **The test fails** on any unlisted difference, on a listed id that no longer differs or no longer exists, and on
    a corpus entry that is in neither list and not compared.

  The plan records the counts.
- **R-16 Gate conformance.** A second table of hand-written cases puts gate-guard calls through both adapters in a
  repository in each state (1 to 5), with the same decisions:
  - shell writes to locked code;
  - edits of `status:` and `approved-*`;
  - `.aiops/` deletion through `apply_patch` Delete;
  - `apply_patch` Update of an artifact's body.
- **R-17 Projection round trips.** Tests in temporary git repositories:
  - the fixture repository holds a user `.codex/config.toml` (with `[hooks]`, comments and CRLF) and a user
    `.codex/hooks.json` (its own `PreToolUse` group, CRLF);
  - `bind codex`, then the other harnesses, then every unbind order: the tree, `install-state.json` aside, is
    byte-identical to before, and `.codex/config.toml` is never opened for writing (checked by its bytes and its
    mtime);
  - an edited hook item or launcher is kept and reported `modified`;
  - a deleted launcher is restored by `repair`;
  - unrecorded content where the launcher goes is refused.
- **R-18 Payload fixtures.** `tests/fixtures/codex-payloads/` holds one payload per event and tool kind, written from
  OpenAI's documentation (`learn.chatgpt.com/docs/hooks`, read 2026-12-19). Each has a `source` note naming the
  documented fields it relies on. The adapter tests run on them. No live Codex CLI runs in CI. The docs say so, and
  name the Codex behaviours the fixtures can't prove: the timeout handling, the exit-status handling other than 2,
  and the exact `tool_name` of `exec_command`.

- Non-functional:
  - **Performance.**
    - A `PreToolUse` decision for a plain shell command stays under 300 ms on the CI runner, as Claude Code's three
      shell hooks together do.
    - An `apply_patch` of 1 MiB is decided within the engine's 10 s watchdog.
    - No hook imports `canonical` or `projections`.
  - **Reliability.** Every failure blocks (R-7 to R-9). The 0035 atomic writes and ledger saves apply to the new kind.
  - **Observability.** Every block names its rule, its guard and its procedure (CLAUDE.md rule 2). `bind codex` names
    what it wrote and the `/hooks` review it needs.

## Acceptance criteria
- **AC-1** The Codex adapter decides as Claude Code does:
  - fixture payloads for shell, `exec_command`, `apply_patch` (Add, Update, Move, Delete, malformed) and MCP tools
    produce the same allow or block, rule id and message as the equivalent Claude Code calls;
  - an `apply_patch` judges every path it writes, moves or deletes;
  - a crash, a missing engine, a missing launcher, a malformed payload or an unknown tool exits 2.

  (R-1 to R-5, R-7 to R-9, R-18)
- **AC-2** In a Codex `UserPromptSubmit` fixture, `Plan Approved NNNN` typed as the whole prompt opens the gate with
  the same commit and trailer as in Claude Code. Other prompts and `/zouj-ai-sdlc:setup` change nothing. A `Stop`
  fixture with a failing `make check` exits 2, and with `stop_hook_active: true` and a broken engine it lets the stop
  through. (R-6, R-7)
- **AC-3** `sdlc bind codex` in a repository with a user `.codex/config.toml` and `.codex/hooks.json` (LF and CRLF):
  - it adds the three hook items and the launcher, recorded in the ledger, and prints the `/hooks` trust note;
  - `.codex/config.toml` stays byte-identical and unopened for writing, no `.codex/agents/` appears, and the other
    harnesses' projections and the 28 `.agents/` files are byte-identical to `main`'s;
  - `unbind codex` in any order with the other harnesses restores every file byte for byte;
  - `upgrade`, `repair` and `list-installed` handle the new entries;
  - run by the agent, the writes to `.codex/` are refused with the human's command.

  (R-10 to R-14, R-17)
- **AC-4** The conformance suite passes. Every corpus entry is compared, listed as not expressible, or listed as a
  difference, each with a reason. The plan records the counts. The gate cases of R-16 agree in every state.
  (R-15, R-16)
- **AC-5** The constraints and the docs:
  - `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with zero
    errors;
  - `core/`, `guards/`, the Claude plugin files (`.claude-plugin/`, `hooks/`, `skills/`, `agents/`,
    `claude_code.py`, `claude-code.json`) and the corpus are unchanged;
  - still 23 commands; every changed Python file parses as 3.9, stdlib only;
  - `docs/architecture.md` (the adapters, the threat model, Known gaps), the README and the CHANGELOG state R-14's
    trust model, that Codex has no `CLAUDECODE` equivalent, and that CI uses documentation fixtures, not a live
    Codex CLI.

  (Constraints, R-14, R-18)

## Data model
- **Install-state ledger (schema 2):** a new kind, `json-items`, beside the existing five.
  - An owner record holds the `sha256` and `version` (as every kind), `items` (`[{"pointer": [...], "value": {...}}]`)
    and the created facts (`created_file`, `created_keys`).
  - No schema version change. An older engine sees an unknown kind, reports it `modified` and refuses to unbind it,
    which is fail-safe. The rollback therefore says to `unbind codex` first. [AC-3]
- **`.codex/sdlc-hook.sh`:** a `file` projection, as 0037's. [AC-3]
- **New resources:**
  - `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json` (the three items);
  - `lib/sdlc_engine/resources/templates/bindings/codex-hook.sh` (the launcher);
  - the `codex` guidance sentence in `lib/sdlc_engine/resources/defaults/harness-profiles.json`.

  0038's `Boundaries` tests in `tests/test_canonical.py` are widened to allow exactly these three, as they allowed
  0038's two (maintainer approval, 2026-12-19). [AC-3, AC-5]
- **`defaults/protected-paths` and `cli.HUMAN_OWNED_RE`:** two entries each, `.codex/hooks.json` and
  `.codex/sdlc-hook.sh` (R-13, approved). [AC-3]
- **Test fixtures (new):** `tests/fixtures/codex-payloads/`, `codex-unexpressible.json`, `codex-differences.json`.
  `guard-corpus.json` is unchanged. [AC-1, AC-4]

## API contracts
- **Codex hook protocol** (consumed, from OpenAI's documentation):
  - stdin is a JSON object with `hook_event_name`, `cwd`, `session_id`, plus `tool_name` and `tool_input` for
    `PreToolUse`, `prompt` for `UserPromptSubmit`, and `stop_hook_active` for `Stop`;
  - a block is exit 2 with the reason on stderr;
  - `UserPromptSubmit` output is `{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext":
    …}, "systemMessage": …}`.

  [AC-1, AC-2]
- **`python3 -I -m sdlc_engine.adapters.codex <pre-tool-use|user-prompt-submit|stop>`:** exit 0 or 2, never
  another status (R-7, R-8). [AC-1, AC-2]
- **CLI:** no new command or option. `bind`, `unbind`, `upgrade`, `repair` and `list-installed` keep their syntax
  and exit codes. [AC-3, AC-5]

## Security & data-leak flags
- ⚠️ **An agent disables the hooks by editing them.**
  - **The risk.** Codex pins trust to the hook definition's hash, but `.codex/sdlc-hook.sh` is a file the hook only
    names. An agent that rewrote it to `exit 0` would turn the guards off without a new `/hooks` review. An agent
    that edited `hooks.json` would get the hook skipped until the human reviewed it again.
  - **The mitigation.** R-13 puts both paths under `defaults/protected-paths` and `HUMAN_OWNED_RE`.
  - **Decided:** the maintainer approved R-13 on 2026-12-19.
- ⚠️ **The engine is imported from the agent's reach.** The launcher never imports from the repository's working tree,
  only from `$ZOUJ_SDLC_LIB` or the installed package (R-8). What remains:
  - a user-writable site-packages, or a `ZOUJ_SDLC_LIB` pointing at an agent-writable directory, is as weak as
    Claude Code's plugin cache;
  - the docs say to keep the engine outside the agent's write reach.

  (decided: the maintainer approved R-8's order, `$ZOUJ_SDLC_LIB`, then the installed package, never the working
  tree, on 2026-12-19)
- ⚠️ **An approval typed in a session the agent starts.** Codex has no `CLAUDECODE` equivalent, so `codex exec "Plan
  Approved 0001"` reaches the prompt hook like a human's prompt. This is the same residual as Claude Code's
  `claude -p`. Under `solo` the CI audit checks only the commit's structure; under `team` the role member's review is
  the guarantee. The threat model and Known gaps say so. (maintainer: accepted by the intent)
- ⚠️ **Gaps in Codex's own enforcement:**
  - the hooks run only when trusted;
  - hosted tools and MCP Apps calls skip `PreToolUse`;
  - Codex's handling of timeouts and other exit statuses is undocumented;
  - the shell's `apply_patch` forms that R-3 can't read are refused.

  The CI audit stays the guarantee. Documented, not mitigated in code. (maintainer)
- ⚠️ **Overwriting user configuration.** `.codex/config.toml` is never written. `hooks.json` changes only by a
  splice re-parsed against the original (R-11). Unrecorded or modified content is kept or refused. (owner)
- [ ] Data leak: none. Payloads are read on stdin and judged; nothing is stored or sent, and the stop check's output
  stays local.

## Architecture
```mermaid
flowchart LR
  X[Codex hook: .codex/hooks.json] --> S[.codex/sdlc-hook.sh, fail closed]
  S --> A[adapters/codex.py]
  A -->|Bash-shaped, Write-shaped| C[claude_code.to_call, core.port.decide]
  A --> G[guards.check_bash, check_edit]
  A --> P[approvals.approve, prompt]
  A --> V[inner_loop stop-verify]
  B[sdlc bind codex] --> J[projections: file and json-items kinds]
```
- **Translation keeps one source of truth.** The Codex adapter builds the payloads Claude Code would send and calls
  the existing functions. `core/` and `guards/` don't change, and the conformance suite proves the translation
  (`adapters/claude_code.py:131` `to_call`, `cli_hooks.py:155` the gate hooks, `cli_hooks.py:81` `hook_prompt`).
- **Why a launcher file and not an inline command.** The logic that turns every failure into exit 2, and finds the
  engine, is about 30 lines. Inline in JSON it would be unreadable and untestable. The `|| exit 2` stays inline, so
  even a missing launcher blocks.
- **Alternatives considered.**
  - `[hooks]` in `.codex/config.toml`: rejected by the intent, since TOML arrays of tables can't be spliced without
    risk to the user's comments and layout.
  - Owning `.codex/hooks.json` whole: rejected, since a user's own hooks would block the bind.
  - A second copy of the rules for Codex: rejected, since the core is the single source.
  - Running the gate guard through `sdlc hook pre-bash`: rejected, since `sdlc` on PATH is plantable and G-GATE-07
    refuses that form when an agent types it.

## Rollout & rollback
- **Rollout.** The next minor release.
  - Nothing changes in a repository until a human runs `sdlc bind codex` (or `upgrade`/`repair` where `codex` is
    bound) with `.aiops/`.
  - The human then reviews and trusts the hooks in `/hooks`.
  - Repositories bound under 0.6.x or 0037–0038 get the hooks from `upgrade --yes`, listed first by `--dry-run`.
- **Rollback.** `sdlc unbind codex` removes the hook items, the launcher and, as before, its share of the skills.
  Then revert the release. An older engine refuses a `json-items` entry it doesn't know, so unbind before
  downgrading. The README says so.
- **What to watch.** Reports of Codex skipping or mis-running the hooks, since only documentation fixtures run in CI.

## Open questions
Answered by the maintainer (zoujagger), the tech-lead reviewer, on 2026-12-19, before approval:
- [x] **Protect `.codex/`?** **Approved.** `.codex/hooks.json` and `.codex/sdlc-hook.sh` join `defaults/protected-paths`
      (beside `.claude/settings.json`) and `cli.HUMAN_OWNED_RE`, so an agent can't bypass the hooks by editing the
      launcher or the hook file (R-13).
- [x] **Finding the engine?** **Approved:** `$ZOUJ_SDLC_LIB`, then the installed package, never the repository's
      working-tree `lib/` (R-8). The install and quickstart docs state that running Codex inside zouj-ai-sdlc itself
      needs the package installed or `ZOUJ_SDLC_LIB` set.
- [x] **Who reviews a high-risk spec?** **The maintainer is the tech-lead reviewer** for this spec.
- [x] **Widen 0038's `Boundaries` tests?** **Approved**, for exactly the three new resources: the hook template, the
      launcher template and the `codex` guidance line in `harness-profiles.json`.
