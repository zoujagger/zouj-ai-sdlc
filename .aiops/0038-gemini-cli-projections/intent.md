---
id: 0038
title: Gemini CLI projections and residual 0037 LOW follow-ups
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0037 merged (PR #60, c9b1d4b); multi-harness roadmap 0035–0040; 0037 review round 2, open LOWs N-1 to N-3
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T10:33:02Z
approved-via: cli
approved-sha256: 3313237902ff9db547408ebdedc636af48011dd822f444d100c2d6a94d770ae5
---

# Intent: Gemini CLI projections and residual 0037 LOW follow-ups

## Problem
0037 made `sdlc bind` project the SDLC's portable skills (and, for Claude Code, its agent contracts) from
`canonical/` through the 0035 projection engine: `claude-project.json` into `.claude/skills/` and `.claude/agents/`,
`agents.json` (bound by `codex` and `opencode`, co-owned) into `.agents/skills/sdlc-<id>/SKILL.md`. Gemini CLI was
left out.

- **`gemini` is guidance-only.** `sdlc bind gemini` writes the guidance region in `GEMINI.md` and nothing else: no
  canonical mapping names `gemini` in its `bind` list, so `projections.desired("gemini")` returns no skill, agent or
  asset. A Gemini CLI user gets the SDLC's rules but none of its skills. 0037's "Left open" list defers the choice
  between `.agents/skills/` and `.gemini/skills/` to this intent.
- **0037's round-2 review left three LOW findings** (`.aiops/0037-first-harness-projections/review.md`):
  - **N-1:** the R-13 check (`canonical.py`, `_runs_anything`) is sidestepped by a wildcard in the first word of a
    command pattern. For a read-only scope `sh*`, `bash*`, `python3*`, `env*`, `sudo*`, `/bin/sh*`, `s*`, `*sh *`
    and `find *-exec *` pass, and `Bash(sh*)` also matches `sh -c …`. Interpreters outside the list (`py`,
    `pythonw`, `ipython`, `awk`, `Rscript`, `julia`) pass too.
  - **N-2:** `upgrade` and `repair` read the harnesses to project for from ledger entries that fail
    `validate_entry`: an entry `{"kind": "bogus", "owners": {"codex": {}}}` is reported `modified`, yet
    `repair --dry-run` plans 28 `+ project` files for codex. The threat model's "the ledger only narrows" no longer
    holds in full.
  - **N-3:** the refusal branch of the co-owned replace (H-1) has no test. Replacing its condition with `if False`
    leaves 165 tests green: neither "a co-owner wants different bytes" nor "owners' recorded shas differ" is pinned.

## Desired outcome
- **`bind gemini` projects the SDLC's skills, non-destructively.** `gemini` joins `codex` and `opencode` in
  `canonical/harnesses/agents.json`'s `bind` list and co-owns the same copied files (no symlinks),
  `.agents/skills/sdlc-<id>/SKILL.md`, from one rendering, recorded in the install-state schema 2 ledger as 0037's
  co-owned files are. Gemini CLI reads them natively (see Open questions). No agent contract is projected for
  `gemini`. `unbind`, `upgrade`, `repair` and `list-installed` act on its projections as on 0037's: user-owned content
  is never changed, unrecorded content at a target is refused, modified content is kept, and the last owner's
  `unbind` gives every file back byte for byte. The shared rendering names `AGENTS.md` as the guidance file, while
  `bind gemini` writes its guidance region to `GEMINI.md`; the spec states how a Gemini CLI user is pointed at the
  right file without changing the shared bytes.
- **Coexistence is proven end to end.** CLI integration tests in real temporary git repositories run
  `bind`/`upgrade`/`repair`/`unbind` for `gemini`, alone and together with `claude`, `codex` and `opencode`, in
  every unbind order, with user-owned files beside the projections, and find the repository byte-identical to its
  state before the first bind. Releasing a shared file keeps it for the owners that remain.
- **N-1 is closed.** For every scope but `implementer`, a command pattern whose first word contains a wildcard that
  could stand for an interpreter, a shell or a runner (`sh*`, `python3*`, `sudo*`, `s*`, `*sh`) is refused, the
  `-exec` family is matched as prefixes, and the interpreters the review named are refused.
- **N-2 is closed.** `upgrade` and `repair` take the harnesses to project for only from ledger entries that pass
  `validate_entry` (or from the guidance regions), so an invalid entry never adds a file; the threat-model row says
  the ledger only narrows again.
- **N-3 is closed.** Tests pin the refusal of a shared-file replace when a co-owner wants different bytes, and when
  the owners' recorded shas differ: nothing written in either case.

Every engine change starts from a failing test (CLAUDE.md rule 2).

## Users & systems affected
- Users:
  - developers who use the SDLC from Gemini CLI, and those who bind several harnesses in one repository;
  - maintainers of zouj-ai-sdlc, who add a harness by adding or extending a mapping, not code paths;
  - the 0039–0040 intents, which build on these projections.
- Systems:
  - `canonical/harnesses/agents.json` (`gemini` added to its `bind` list) and its packaged copy
    `lib/sdlc_engine/resources/canonical/`;
  - `lib/sdlc_engine/projections.py` (`desired()` and the co-owned replace), `lifecycle.py`
    (`_desired_projections`, `plan_projections`), `canonical.py` (`_runs_anything`);
  - `cli.py` only where `bind` and its siblings need it;
  - tests, `docs/architecture.md` (the threat-model row, "Left open by 0037"), the README and `CHANGELOG.md`.

## Constraints
- Python ≥ 3.9, standard library only, no new runtime dependency.
- No change to `lib/sdlc_engine/core/`, `guards/`, `adapters/`, `hooks/`, `tests/fixtures/guard-corpus.json` or
  `defaults/protected-paths`. Under `lib/sdlc_engine/resources/`, only two things may change: `resources/canonical/`,
  as the byte copy of a changed `canonical/` (the parity test holds), and `resources/templates/bindings/gemini.md`,
  the only source of the `GEMINI.md` guidance region, for the pointer to `AGENTS.md` (amended 2026-12-19, at the
  maintainer's decision, while drafting the spec).
- No new CLI command (still 23). A new option only if the spec shows `bind` can't express a choice without it.
- The plugin's generated `skills/` and `agents/` and `canonical/harnesses/claude-code.json` stay byte-identical, and
  so do the bytes of the `claude`, `codex` and `opencode` projections; only the ledger's owner lists grow when
  `gemini` co-owns a file.
- Every 0035–0037 guarantee and boundary test holds: the `sdlc-` prefix on every managed name, the ledger checks
  and tamper refusals, the agent write filter in states 1–3, per-target atomic ledger saves, co-ownership,
  byte-for-byte `unbind`, and no hook importing `canonical` or `projections`.
- `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with zero
  errors.

## Out of scope
- Harnesses other than `gemini`, and any change to how Claude Code loads the plugin.
- Gemini CLI sub-agents (`.gemini/agents/*.md`) and `policy.toml`: a later intent may project the role contracts
  there, together with the `policy.toml` rules (`subagent = "<name>"`) that keep a read-only contract read-only.
- `.gemini/skills/`: Gemini CLI reads `.agents/skills/` too, and with precedence.
- The remaining Claude-specific prose terms in the shared projections ("Stop hook", "Plan mode", permission prompts,
  `claude plugin eval`, "as their whole prompt"): deferred to 0039–0040.
- Changing the governance core, the guards, the hooks or the adapters; a projected skill is guidance, never a guard.
- Removing projected files a release no longer wants (0037's "Left open" entry), invocation control for user-only
  skills in `.agents/`, and the length of the agent's `bind` refusal.
- 0037 review's N-4 (INFO, `enabledPlugins` precedence and a symlinked user settings file).
- Orchestration or scheduling against the role contracts.

## Open questions
Answered by the maintainer (zoujagger) on 2026-12-19, from the Gemini CLI documentation, before approval:
- [x] Where should `gemini` project its skills? Gemini CLI discovers both `.gemini/skills/` and `.agents/skills/` at
      workspace scope, and `.agents/skills/` takes precedence as the interoperable path. **`gemini` co-owns
      `.agents/skills/sdlc-<id>/SKILL.md` through `agents.json`, shared with `codex` and `opencode`.**
- [x] Does Gemini CLI have project-level sub-agents? Yes: `.gemini/agents/*.md`, YAML front matter (`name`,
      `description`, optional `kind`, `tools`, `model`, `temperature`, `max_turns`, `timeout_mins`, `mcpServers`),
      the body as system prompt, invoked as `@<name>`; their command limits live in `policy.toml`
      (`subagent = "<name>"`). **`gemini` stays skills-only in 0038**: without `policy.toml` rules a projected
      read-only contract would run with unrestricted tools.
- [x] Replace the remaining Claude-specific prose terms now? **No: deferred to 0039–0040**, so 0038 stays small and
      the `codex`/`opencode` projections stay byte-identical.
