---
id: 0040
title: Full native support for OpenCode (plugin bridge, agents, docs)
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0039 merged (PR #62, 05f3ab7); multi-harness roadmap 0035–0040, 0040 pivoted to OpenCode; OpenCode documentation read 2026-12-20
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T07:32:42Z
approved-via: cli
approved-sha256: a72d84f57ea1c3118e81afd5ca67819d7b1416dcbd3fc2014848d1157c633366
---

# Intent: Full native support for OpenCode (plugin bridge, agents, docs)

## Problem
Since 0037, `sdlc bind opencode` projects the SDLC's guidance and skills: the guidance region in `AGENTS.md` and the
25 skills under `.agents/skills/sdlc-<id>/`, co-owned with `codex` and `gemini`. That is guidance only. In an OpenCode
session nothing enforces the SDLC:

- **No guard runs.** The governance core (`core.decide`, 0022–0023) is reached through the Claude Code adapter
  (`adapters/claude_code.py`) and, since 0039, the Codex adapter (`adapters/codex.py`). Under OpenCode nothing
  intercepts a shell write to locked code in states 1–3, an edit of an artifact's `status:` or `approved-*` field, a
  secret read, a force-push or a production deploy. README and `docs/install.md` call OpenCode's binding advisory.
- **No role contract reaches OpenCode.** The 12 agents' role contracts (`canonical/agents/`, 0036) are projected for
  Claude Code only. `agents.json` renders skills and no agents for `codex`, `gemini` and `opencode`, because Codex and
  Gemini CLI couldn't enforce a read-only contract (0038, 0039).
- **OpenCode has the native extension points to fix both.** According to OpenCode's documentation (`opencode.ai/docs`,
  read 2026-12-20):
  - OpenCode loads direct `.ts` and `.js` plugin files from every discovered `.opencode/plugins/` directory;
  - project agents live in `.opencode/agents/<name>.md`, with frontmatter `description`, `mode` and an ordered
    `permissions` list (`action`, `resource`, `effect`; the last matching rule wins), so a read-only agent can deny
    `edit` and `shell`;
  - its tools take named arguments (`edit`: `path`, `oldString`, `newString`; `write`: `path`, `content`; `patch`:
    `patchText` in the same `*** Add/Update/Delete File` format as Codex's `apply_patch`; `read`, `grep`, `glob`;
    `shell`; MCP tools as `<server>_<tool>`).

  The plugin hook reference (`tool.execute.before` and the session events) is linked from the plugins page but
  returned 404 on 2026-12-20. Its exact payloads, how a hook blocks a call, and what OpenCode does when a plugin
  throws are not yet verified (Open questions).
- **The conformance suite covers two adapters.** 0039's `tests/test_conformance.py` replays the 911-decision corpus
  through Claude Code and Codex. A third adapter needs the same proof.

## Desired outcome
- **A native OpenCode adapter routes OpenCode tool calls to the same core.** `lib/sdlc_engine/adapters/opencode.py`
  turns the payload a project plugin relays into the calls the core already judges, and asks `core.decide` and the gate
  guard, as `adapters/codex.py` does. A minimal local TypeScript plugin (`.opencode/plugins/sdlc-zouj.ts`, zero npm
  runtime dependencies, the runtime's built-ins only) relays `tool.execute.before` and the session-end event to a
  committed launcher, `.opencode/sdlc-hook.sh`, which runs the adapter module directly (as Codex's does). Tool calls
  are blocked when the engine says so and on every failure: a crash, a missing engine, a timeout or an unexpected
  output all block. Session end runs `make check` and reports the result as a warning, never a block. Typed approval
  phrases are not accepted in OpenCode. The adapter reads V2 tool names (and the deprecated `bash`/`task` if
  trivial). The plugin adds no rule and no cold-start cost to a repo without
  `.aiops/` beyond one engine process per relayed call. The adapter conforms to `core/contracts.py`'s
  `HarnessAdapter` and declares only what OpenCode really enforces.
- **`sdlc bind opencode` installs the plugin and the agents, non-destructively.** Through the 0035 projection engine
  and its install-state ledger, in a repo with `.aiops/`, `bind opencode` adds the plugin file and the role contracts
  as `.opencode/agents/sdlc-<id>.md`, each with OpenCode `permissions` rules that keep a read-only contract read-only.
  The user's own `opencode.json`/`opencode.jsonc`, plugins and agents are never written. `unbind opencode` gives every
  file back byte for byte, and `upgrade`, `repair` and `list-installed` act on the new projections as on 0037's. The
  plugin and the files it relies on are human-owned (protected paths, CODEOWNERS), as `.codex/` is since 0039.
- **The conformance suite proves the third adapter.** The suite replays the guard corpus through `opencode` too, and
  finds the same decisions, rule ids and messages as Claude Code for every call OpenCode can express. Calls it can't
  express, and stricter or different decisions, are listed with their reason, never silently skipped. Bind/unbind
  round trips run in temporary git repositories with an existing user `opencode.json` (LF and CRLF), user plugins and
  user agents, and find the tree byte-identical after unbind.
- **The docs state native support and its limits honestly.** `README.md` and `docs/install.md` document native
  support across `claude`, `codex` and `opencode`, with Google Antigravity CLI planned for 0041. They list the limits:
  OpenCode's trust model (a project plugin loads without a review step comparable to Codex's `/hooks`, as far as its
  docs say), whether a session marker comparable to `CLAUDECODE` exists, what the plugin can't see (subagent sessions,
  Code Mode, tools outside the relay), and that 0040 is verified with fixtures built from OpenCode's documentation
  and source, not a live OpenCode CLI in CI. `docs/architecture.md` (the adapters, the threat model, Known gaps) and
  `CHANGELOG.md` follow.

## Users & systems affected
- Users:
  - developers who run the SDLC from OpenCode, alone or beside Claude Code or Codex;
  - maintainers of zouj-ai-sdlc, who get a third adapter in the conformance suite.
- Systems:
  - new `lib/sdlc_engine/adapters/opencode.py`, and its registration where adapters are chosen;
  - a new plugin template (TypeScript) in the package resources, and a new harness mapping for OpenCode agents under
    `canonical/harnesses/` (rendered at run time, as 0037's are);
  - `lib/sdlc_engine/projections.py` (`desired("opencode")`);
  - `defaults/protected-paths`, `cli.HUMAN_OWNED_RE` and the scaffold CODEOWNERS for the OpenCode files;
  - `cli.py`/`cli_hooks` only where `sdlc hook` must dispatch OpenCode events;
  - tests (conformance, adapter, plugin text, projection round trips);
  - `README.md`, `docs/install.md`, `docs/architecture.md`, `CHANGELOG.md`.

## Constraints
- Python ≥ 3.9, standard library only. Run the local `make check` with `python3.12`, as CI does.
- The TypeScript plugin has zero npm runtime dependencies (no `package.json` install, no import outside the runtime's
  built-ins), and every failure path blocks.
- No change to `lib/sdlc_engine/core/` or `lib/sdlc_engine/guards/`. OpenCode is a new adapter on the existing port.
  If the spec finds a change there unavoidable, it is named, justified and approved before the plan.
- No regression on `claude`, `codex` or `gemini`. The Claude Code plugin (`.claude-plugin/`, `hooks/`, `skills/`,
  `agents/`, `adapters/claude_code.py`), `adapters/codex.py` and its hooks, and `tests/fixtures/guard-corpus.json`
  are unchanged. The bytes of the `claude`, `codex` and `gemini` projections stay identical.
- The 0037 projections are reused, not redone: `.agents/skills/sdlc-*`, `.agents/sdlc-assets/` and the `AGENTS.md`
  region keep their bytes, except the `opencode` wording about enforcement in that region.
- Every 0035–0039 guarantee and boundary test holds: the `sdlc-` prefix on managed names, the ledger checks and tamper
  refusals, the agent write filter in states 1–3, per-target atomic ledger saves, co-ownership, byte-for-byte
  `unbind`, no hook importing `canonical` or `projections`, and the contract scope check (a `read-only` contract never
  writes).
- The engine writes nothing outside the repository (never `~/.config/opencode/`).
- No new CLI command (still 23).
- Engine and guards are test-first (CLAUDE.md rule 2). Every block message states the reason and the procedure.
- `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with zero
  errors.

## Out of scope
- User-level or managed OpenCode configuration (`~/.config/opencode/`, global or Console `policies`), and npm plugin
  packages.
- Writing the user's `opencode.json`/`opencode.jsonc` (its `plugins`, `permissions`, `agents` or `policies`).
- OpenCode Desktop, its GUI plugin approval, and remote or cloud sessions.
- Google Antigravity CLI (0041); Gemini CLI native hooks.
- The Claude-specific prose terms in the shared `.agents/skills/` projections (left open by 0037): reused as they are.
- New guard rules, and changes to how Claude Code or Codex load the engine.

## Open questions
Answered by the maintainer (zoujagger) on 2026-12-20, before approval. Kept as one intent (no split).
- [x] **Which OpenCode release and schema do we target?** **The current V2 release.** The spec reads OpenCode's
      source at a pinned tag to confirm the `tool.execute.before` payload, the blocking contract, and what happens
      when a plugin throws or hangs. The deprecated V1 names (`bash`, `task`) are accepted on input if that is
      trivial; only V2 names are emitted.
- [x] **Plugin and launcher names.** **`.opencode/plugins/sdlc-zouj.ts`** (the `sdlc-` prefix), paired with a
      committed launcher, **`.opencode/sdlc-hook.sh`**, that fails closed, as 0039's `.codex/sdlc-hook.sh` does.
- [x] **The entry point.** **The launcher runs the adapter module directly**, as Codex does. The internal
      `sdlc hook` dispatcher is unchanged.
- [x] **Do the role contracts become OpenCode agents?** **Yes:** `.opencode/agents/sdlc-<id>.md`, whose per-agent
      `permissions` keep `read-only` contracts read-only (they deny `edit` and `shell`, broad denies first).
- [x] **Typed approvals in OpenCode?** **No, disabled in 0040.** OpenCode documents no reliable session marker, so
      under `solo` an agent-started session could type a phrase. Approvals stay in Claude Code, Codex or the
      terminal (`sdlc approve`), and the docs say so.
- [x] **What does session end do?** **It runs `make check` and reports the result as a warning, never a block.**
- [x] **Unseen calls.** **Documented as residual limits** (`subagent` child sessions, Code Mode, `webfetch`, and any
      other tool the plugin hook doesn't see). The engine never writes `opencode.json` policies.
