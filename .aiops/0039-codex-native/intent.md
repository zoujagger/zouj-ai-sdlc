---
id: 0039
title: Full native support for OpenAI Codex (hooks and config)
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0038 merged (PR #61, 4c3f207); multi-harness roadmap 0035–0040; Codex documentation read 2026-12-19
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T12:54:32Z
approved-via: cli
approved-sha256: 7038a7266e68bad42b96d03603003e79e637caa43b429eb9dc4cb7d859c1a5e3
---

# Intent: Full native support for OpenAI Codex (hooks and config)

## Problem
Since 0037, `sdlc bind codex` projects the SDLC's guidance and skills: the guidance region in `AGENTS.md` and the 25
skills under `.agents/skills/sdlc-<id>/`, co-owned with `opencode` and, since 0038, `gemini`. That is guidance only.
In a Codex session nothing enforces the SDLC:

- **No guard runs.** The governance core (`core.decide`, 0022–0023) is reached only through the Claude Code adapter
  (`lib/sdlc_engine/adapters/claude_code.py`) and the plugin's shell hooks. Under Codex, nothing intercepts the
  following:
  - a shell write to locked code in states 1–3;
  - an edit of an artifact's `status:` or `approved-*` field;
  - a secret read, a force-push or a production deploy.

  `defaults/harness-profiles.json` declares `codex` `passive`, and its guidance says so.
- **The human-only commands are weaker under Codex.** The CLI refuses `sdlc approve`, `close` and `unlock` when it
  sees Claude Code's environment markers (`CLAUDECODE`, `CLAUDE_CODE_CHILD_SESSION`). The Codex documentation names
  no such marker for its sessions. So an agent in a Codex shell is refused only by the pre-bash text checks
  (G-GATE-06/07/08), and those run only if a hook calls them.
- **Codex now has the native hooks to fix this.** According to OpenAI's Codex documentation (`learn.chatgpt.com/docs/hooks`,
  where `developers.openai.com/codex/hooks` redirects, read 2026-12-19):
  - Codex runs command hooks on `PreToolUse`, `UserPromptSubmit`, `Stop`, `SessionStart` and other events.
  - They are configured in a trusted project's `.codex/hooks.json` or inline under `[hooks]` in `.codex/config.toml`.
    Both load if both exist, with a startup warning.
  - Hooks receive JSON on stdin (`tool_name`, `tool_input`, `cwd`, `hook_event_name`, `prompt`, …).
  - `PreToolUse` covers shell and `exec_command` (matched as `Bash`), `apply_patch` (as `apply_patch`, `Edit` or
    `Write`) and model-called MCP tools. It denies with exit code 2 or `permissionDecision: "deny"`.
  - Codex also has project custom agents: `.codex/agents/*.toml` with `name`, `description` and
    `developer_instructions`, plus an `[agents]` table in `config.toml`.
- **There is no multi-harness conformance suite.** The 911-decision guard corpus (`tests/fixtures/guard-corpus.json`)
  is replayed only through the Claude Code adapter. Nothing proves that a second adapter decides the same way.

## Desired outcome
- **A native Codex adapter routes Codex events to the same core.** `lib/sdlc_engine/adapters/codex.py` turns Codex
  hook payloads into a `ToolCall` and asks `core.port.decide()`, the only entry point, as `claude_code.py` does. It
  encodes the `Decision` in Codex's response protocol:
  - **Tool calls:** shell and `exec_command`, `apply_patch` (its patch text read for the paths it writes), and MCP
    tools.
  - **Prompts:** prompt submission.
  - **End of turn:** the stop check.

  Typed gate phrases (`Intent/Spec/Plan Approved NNNN`) open a gate through prompt submission, as in Claude Code.
  Every failure blocks: a crash, a missing engine or an unexpected error becomes exit code 2 or
  `permissionDecision: "deny"`. The adapter conforms to `core/contracts.py`'s `HarnessAdapter`. Its `CAPABILITIES`
  declare `PreToolUse` blocking, and prompt submission and end of turn as `claude_code.py`'s semantics have them.
- **`sdlc bind codex` also installs the hooks, non-destructively.** Through the 0035 projection engine and its
  install-state ledger, `bind codex` adds the hook registration to `.codex/hooks.json` as a minimal, ledger-tracked
  projection. It never touches `.codex/config.toml`, so `[hooks]` there and the user's settings, comments and line
  endings stay as they are. No custom agent is projected: `codex` stays skills-only, as `gemini` did in 0038. A
  user's own hooks, keys and line endings (LF or CRLF) in `.codex/hooks.json` are never changed. `unbind codex` gives
  every file back byte for byte, and `upgrade`, `repair` and `list-installed` act on the new projections as on 0037's.
  The `.agents/skills/sdlc-*` and `AGENTS.md` projections from 0037 are reused as they are, not redone.
- **A conformance suite proves the second adapter.** One suite replays the guard corpus through both adapters and
  finds the same decisions, rule ids and messages for every call both harnesses can express. Calls a harness can't
  express are listed, not silently skipped. The suite also runs `bind codex`/`unbind codex` in temporary git
  repositories, including a fixture repository with an existing, user-written `.codex/config.toml` (LF and CRLF),
  and finds the tree byte-identical after unbind, with `.codex/config.toml` untouched throughout.
- **The limits are stated honestly.** The docs, the threat model and `bind codex`'s output say what Codex enforces
  and what it doesn't:
  - project hooks load only in a trusted project, and only after the human reviews them in `/hooks`; that trust is
    pinned to each hook's hash, so a changed hook is skipped until it is reviewed again;
  - Codex sets no session marker comparable to `CLAUDECODE`, so a typed approval phrase can't be told apart from
    one in a session the agent starts, and the CLI can't recognise an agent's `sdlc approve` by its environment;
  - Codex documents no fail-closed policy for a crashing hook;
  - hosted tools and some MCP paths bypass `PreToolUse`;
  - OpenAI calls tool hooks "a useful guardrail, not a complete enforcement boundary".

  The CI audit stays the guarantee, as it is for Claude Code. The docs also say that 0039 is verified with fixtures
  built from OpenAI's documentation, not by running a live Codex CLI in CI.

## Users & systems affected
- Users:
  - developers who run the SDLC from OpenAI Codex (CLI or IDE), alone or beside Claude Code;
  - maintainers of zouj-ai-sdlc, who get a second adapter and a conformance suite that later harnesses (0040) reuse.
- Systems:
  - new `lib/sdlc_engine/adapters/codex.py`, and its registration where adapters are chosen;
  - `lib/sdlc_engine/projections.py` (`desired("codex")`, and the minimal projection of `.codex/hooks.json`);
  - `defaults/harness-profiles.json` and the `codex` guidance text, under `lib/sdlc_engine/resources/`;
  - `cli.py` only where `sdlc hook` must dispatch Codex events;
  - tests (the conformance suite, adapter and projection tests);
  - `docs/architecture.md` (the adapters, the threat model, Known gaps), README and CHANGELOG.

## Constraints
- Python ≥ 3.9, standard library only, no external runtime dependency.
- No change to `lib/sdlc_engine/core/` or `lib/sdlc_engine/guards/`. Codex is a new adapter on the existing port,
  not a new copy of the rules. If the spec finds a change there unavoidable, it is named, justified and approved
  before the plan.
- The Claude Code plugin is unchanged: `.claude-plugin/`, `hooks/`, `skills/`, `agents/`,
  `lib/sdlc_engine/adapters/claude_code.py`, `canonical/harnesses/claude-code.json` and
  `tests/fixtures/guard-corpus.json`. Any exception needs the same explicit approval.
- The 0037/0038 projections are reused, not redone. The bytes of `.agents/skills/sdlc-*`, `.agents/sdlc-assets/`
  and the `claude`, `gemini` and `opencode` projections stay identical. The `codex` section of the `AGENTS.md` region
  may change only in its wording about enforcement.
- Every 0035–0038 guarantee and boundary test holds:
  - the `sdlc-` prefix on managed names;
  - the ledger checks and tamper refusals;
  - the agent write filter in states 1–3;
  - per-target atomic ledger saves;
  - co-ownership;
  - byte-for-byte `unbind`;
  - no hook importing `canonical` or `projections`.
- The `.codex/` configuration is the human's: the projection engine writes only what it records, and writes it
  nowhere outside the repository (never `~/.codex/`).
- No new CLI command (still 23). Codex events go through the existing `sdlc hook` dispatcher, or through a thin
  adapter entry, as the spec decides.
- Engine and guards are test-first (CLAUDE.md rule 2). Every block message states the reason and the procedure.
- `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with zero
  errors.

## Out of scope
- User-level or system-level Codex configuration (`~/.codex/`, `/etc/codex/`, `requirements.toml`), and managed
  (enterprise) hooks.
- Trusting the project or the hooks on the human's behalf. Codex requires the human's review in `/hooks`, and that
  stays the human's step.
- Codex cloud tasks and cloud-orchestrated hooks.
- Gemini CLI and OpenCode native hooks (0040), and the Claude-specific prose terms in the shared skills (0040).
- Changing how Claude Code loads the plugin, or the Claude adapter's behavior.
- New guard rules. The Codex adapter reuses the core's rules as they are.

## Open questions
Answered by the maintainer (zoujagger) on 2026-12-19, before approval. Kept as one intent (no split).
- [x] **Where do the hooks go, and how does the engine own them?** **In `.codex/hooks.json`, through a minimal
      ledger-tracked projection.** `[hooks]` in `.codex/config.toml` is never changed, so user settings, comments and
      line endings can't be corrupted. The round-trip tests keep an existing `.codex/config.toml` untouched.
- [x] **How does a committed hook command find the engine?** **A portable hook command that fails closed.** Any
      crash, missing engine or unexpected error becomes a block: exit code 2 or `permissionDecision: "deny"`.
      Codex's failure behavior is undocumented. The spec chooses the command's exact form.
- [x] **Which events are in scope?** **`PreToolUse`** (shell, `exec_command`, `apply_patch` with its patch text parsed
      for the paths it writes, MCP tools), **`UserPromptSubmit`** and **end of turn** (`Stop`).
- [x] **Approvals typed in Codex?** **Yes.** `Intent/Spec/Plan Approved NNNN` typed as the prompt opens the gate
      through `UserPromptSubmit`, as in Claude Code. The threat model states that Codex has no session marker
      comparable to `CLAUDECODE`, so the CI audit stays the enforcement guarantee.
- [x] **What does `CAPABILITIES` declare?** **Blocking on `PreToolUse`.** Prompt submission and end of turn mirror
      `claude_code.py`'s semantics.
- [x] **Do the role contracts become Codex custom agents?** **No: skills-only in 0039**, as `gemini` in 0038. Codex
      custom agents can't enforce a per-agent sandbox or command list, so projecting read-only contracts without tool
      restrictions would break the scope guarantees. No `.codex/agents/*.toml` is projected.
- [x] **Target version and evidence?** **Fixtures built from the official Codex documentation are enough**, together
      with the 911-decision corpus replayed through the Codex adapter and the `.codex/config.toml` fixture round-trip.
      The docs state plainly that no live Codex CLI runs in CI.

The Codex trust model is noted in the docs and in `bind codex`'s output: a trusted project, and the human's `/hooks`
review pinned to each hook's hash.
