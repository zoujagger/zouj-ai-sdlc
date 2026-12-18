---
id: 0036
title: Canonical, harness-neutral skills and agent role contracts
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T09:47:32Z
approved-via: cli
approved-sha256: e1674ccca2c33d2f17ea34f3dcd0c2ccc4449900b50ef2617dc65affd087f296
---

# Spec: Canonical, harness-neutral skills and agent role contracts

## Summary
The intent asks for one neutral source for the SDLC's skills and agents, so that later adapters (0037–0040) project
that source instead of parsing Claude Code's syntax back out. This spec does five things:

- **Fixes 0035's LOW-5 first:** a JSON or TOML file the engine created for several harnesses is restored byte for byte
  whichever order they unbind in.
- **Moves 25 portable skills into `canonical/skills/<id>/SKILL.md`**, with neutral front matter and `{{sdlc:…}}`
  placeholders where Claude syntax was.
- **Adds a role contract for each of the 12 agents** in `canonical/agents/<id>.md`, validated by a new schema.
- **Generates Claude's `skills/` and `agents/` from those sources** with a Claude mapping, byte-identical to today's
  files. A test in `make check` fails on any drift.
- **Changes nothing for Claude Code users,** and projects nothing into any harness directory.

The intent's five open questions were accepted with its approval; their recommended answers are decisions here:
- the generated files are byte-identical;
- generation is a development-time step, not an `sdlc` command;
- command allowances are neutral command patterns, mapped per harness;
- `canonical/` doesn't ship in the package until 0037;
- the portable set is every skill except `setup`, `using-zouj-ai-sdlc` and `configure`.

## Requirements
### Shared projections (0035 LOW-5, the entry step)
- **R-1 Restore in any order.** When several harnesses own names in one `json-keys` or `toml-tables` target, removing
  every owner, in any order, restores the target and its directories exactly as they were before the first `apply`:
  - a file the engine created is deleted once its last owner is removed;
  - a directory the engine created is removed once no recorded target under it remains;
  - a file that existed before keeps its original bytes.

  The facts that decide this (`created_file`, `created_dirs`) belong to the target, not to an owner: they are kept
  on the target's ledger entry, beside `kind` and `owners`, and never copied to the remaining owners. An entry
  recorded by 0.6.0 with these facts on its owners is read as before and moved to the entry the next time the engine
  writes it. The facts stay validated as in 0035 rounds 1–2, wherever they are found. The ledger stays readable by
  0.6.0, whose reader ignores keys it doesn't know.
- **R-2 Test-first.** R-1's tests fail on `main` before the fix: both removal orders, for `json-keys` and
  `toml-tables`, LF and CRLF, a new file under new directories, and an existing file. The same check holds for `file`
  and `symlink`, where 0035 already behaves this way.

### Canonical skills
- **R-3 The portable set.** `canonical/skills/<id>/SKILL.md` exists for each of these 25 skills:
  - lifecycle: `intent`, `spec`, `plan`, `implement`, `review`, `pr`, `parallel`, `status`;
  - maintenance: `fix`, `triage`, `incident`, `postmortem`, `learn`, `retro`, `release`, `deploy`, `security-check`,
    `adr`;
  - adoption: `init`, `onboard`, `help-me`;
  - policy: `policy-brand`, `policy-compliance`, `policy-security`, `policy-ux`.

  `setup`, `using-zouj-ai-sdlc` and `configure` stay only in `skills/`, hand-maintained, because they describe
  Claude-only mechanics: the typed setup prompt, the session-start body, and the settings Claude reads.
- **R-4 Neutral front matter.** A canonical skill's front matter has:
  - `id`: kebab-case, equal to its folder name, unique, and not starting with `sdlc-`;
  - `description`;
  - `arguments`: optional, the usage text;
  - `invocation`: optional; `user` (only a person starts it), `model` (only the agent starts it), or, by default,
    both.

  No other key is allowed.
- **R-5 A neutral body.** A canonical skill (front matter and body) contains none of these forbidden tokens:
  - `$ARGUMENTS`;
  - `/zouj-ai-sdlc:`;
  - `${CLAUDE_PLUGIN_ROOT}` or any other `CLAUDE_*` variable;
  - `CLAUDE.md` and `.claude/`;
  - the harness tool names `AskUserQuestion`, `TodoWrite`, `WebFetch`, `WebSearch`, `NotebookEdit`;
  - `Claude Code`;
  - the word `subagent`;
  - the tool names `Edit and Write`.

  Where the meaning is needed, a placeholder from R-7 stands in. Text that merely names a product of the vendor
  (`Claude Design` in `policy-ux`) is allowed. The validator lists every forbidden token it finds, with the file and
  line, and the procedure.

### Canonical agents
- **R-6 One role contract per agent.** `canonical/agents/<id>.md` exists for each of the 12 agents. Its front matter is
  validated by `schemas/agent.json`:
  - `id`: as in R-4, equal to the file name;
  - `description`;
  - `mission`: one sentence;
  - `inputs` and `outputs`: non-empty lists of what the role reads and what it produces, in words;
  - `scope`: one of `read-only`, `artifact-writer`, `docs-writer`, `test-writer` or `implementer`;
  - `capabilities`: an ordered list from `read`, `search`, `find`, `write`, `edit`;
  - `commands`: an ordered list of command-line glob patterns (`git diff*`, `gh pr diff *`), or the word `any`;
  - `skills`: canonical or Claude-side skill ids it uses, possibly empty.

  The body holds the instructions and follows R-5.

  The validator checks consistency:
  - a `read-only` scope has neither `write` nor `edit`;
  - only `implementer` may have `commands: any`;
  - every listed skill exists.

  Planned assignment:

  | Scope | Agents |
  |---|---|
  | `read-only` | `code-reviewer`, `security-reviewer`, `verifier` |
  | `artifact-writer` | `product-analyst`, `architect`, `planner`, `diagnostician` |
  | `docs-writer` | `docs-writer`, `release-manager`, `incident-responder` |
  | `test-writer` | `test-engineer` |
  | `implementer` | `implementer` |

### Placeholders and the Claude mapping
- **R-7 Placeholder vocabulary.** A placeholder is `{{sdlc:<name>}}` or `{{sdlc:<name>:<arg>}}`. Other `{{` text, such
  as GitHub's `${{ github.event.* }}`, isn't a placeholder. An unknown name, a missing or extra argument, or a command
  naming a skill that doesn't exist is refused.

  | Placeholder | Meaning | Claude Code renders |
  |---|---|---|
  | `{{sdlc:args}}` | the arguments the person gave | `$ARGUMENTS` |
  | `{{sdlc:command:<skill-id>}}` | how a person starts that skill | `/zouj-ai-sdlc:<skill-id>` |
  | `{{sdlc:plugin-root}}` | the installed plugin's directory | `${CLAUDE_PLUGIN_ROOT}` |
  | `{{sdlc:guidance-file}}` | the project's agent guidance file | `CLAUDE.md` |
  | `{{sdlc:settings-file}}` | the harness's project settings file | `.claude/settings.json` |
  | `{{sdlc:ask-tool}}` | the structured question tool | `AskUserQuestion` |
  | `{{sdlc:delegate}}` | a role run in a fresh context | `subagent` |
  | `{{sdlc:harness}}` | the harness's name | `Claude Code` |
  | `{{sdlc:write-tools}}` | the file-writing tools | `Edit and Write` |
- **R-8 The Claude mapping.** `canonical/harnesses/claude-code.json` holds Claude's rendering of the placeholders, the
  front matter and the tools, and nothing else:
  - **skills:** `name` from `id`, then `description`, then `argument-hint` from `arguments` (double-quoted), then
    `disable-model-invocation: true` for `invocation: user` or `user-invocable: false` for `invocation: model`;
  - **agents:** `name`, `description`, then `tools` (each capability as Read, Grep, Glob, Write, Edit, in the
    contract's order, then each command as `Bash(<pattern>)`, or `Bash` for `any`), then `model: inherit`. `mission`,
    `inputs`, `outputs`, `scope` and `skills` aren't rendered for Claude.

  The validator excludes `canonical/harnesses/` from R-5: it is adapter data, the one place harness syntax lives.
- **R-9 Byte-identical generation.** Rendering every canonical source with the Claude mapping produces today's
  `skills/<id>/SKILL.md` and `agents/<id>.md` (at `main` `41a8f32`) byte for byte, line endings included.
  - `skills/` then holds exactly the 25 generated skills plus the 3 Claude-side ones; `agents/` holds exactly the 12
    generated agents. A stray file is reported.
  - Rendering is deterministic, and running it again on unchanged sources changes nothing.

### Tooling and compatibility
- **R-10 Development-time generation.** `lib/sdlc_engine/canonical.py` (stdlib, Python ≥ 3.9) loads, validates and
  renders.
  - `scripts/canonical.py --check` and `--write`, with `make canonical` running `--write`, are the only entry points.
    No `sdlc` command is added (the surface stays at 23) and no hook imports the module.
  - `tests/test_canonical.py` (in `make check`) fails when a generated file differs from its source's rendering. Its
    message names each file and gives the procedure: edit `canonical/`, then run `make canonical`.
- **R-11 Compatibility.**
  - `make check` (the 911-decision corpus included), `make validate` (`claude plugin validate .`) and
    `bin/sdlc validate --all --ci --base main` pass.
  - `core/`, `guards/`, `adapters/`, `hooks/`, `tests/fixtures/guard-corpus.json`, `defaults/protected-paths` and
    `lib/sdlc_engine/resources/` are unchanged. The resources keep mirroring `skills/using-zouj-ai-sdlc`, which this
    intent doesn't touch.
  - The hook cold start stays below 25 ms.
  - Every 0035 guarantee holds: the ledger, `bind`, `unbind`, `upgrade`, `repair`, `list-installed`, the agent write
    filter in states 1–3, and per-target saves.
- Non-functional: stdlib only. Validation of all 37 sources takes under 1 s. Each refusal names the file, the line or
  the key, the reason and the procedure (CLAUDE.md rule 2).

## Acceptance criteria
- **AC-1**: Given two harnesses that own names in one JSON file and one TOML file, each created by the engine under new
  directories (and, separately, in files that already existed), with LF and CRLF line endings, when both are unbound
  in either order, then the repository is byte-identical to before the first bind. These tests fail on `main` before
  the fix (R-1, R-2).
- **AC-2**: Given the 25 canonical skills, when the validator runs, then each passes R-4 and R-5. Given a canonical
  skill holding a forbidden token, an unknown key, an id that differs from its folder, or an unknown placeholder, then
  the validator refuses it and names the file, the line or key, the reason and the procedure (R-3 to R-5, R-7).
- **AC-3**: Given the 12 role contracts, when the validator runs, then each passes `schemas/agent.json` and the
  consistency rules. Given a `read-only` contract with `write`, a non-implementer with `commands: any`, an unknown
  scope or capability, or a skill that doesn't exist, then it is refused with the reason and the procedure (R-6).
- **AC-4**: Given the canonical sources and the Claude mapping, when they are rendered, then every generated
  `skills/<id>/SKILL.md` and `agents/<id>.md` equals today's file byte for byte, and a second render changes nothing.
  Given a generated file edited by hand, or a stray file in `skills/` or `agents/`, then `make check` fails, names the
  file and says to edit `canonical/` and run `make canonical` (R-8 to R-10).
- **AC-5**: Given the branch, when `make check`, `make validate` and `bin/sdlc validate --all --ci --base main` run,
  then all pass. The 23-command surface, the hook cold start, the protected paths and `resources/`, and the 0035
  ledger guarantees are unchanged (R-11).

## Data model
- **The install-state ledger** (`.aiops/install-state.json`, schema 2): a target's `created_file` (bool) and
  `created_dirs` (list) are entry-level keys, beside `kind` and `owners`, kept until the last owner is removed (R-1).
  An owner-level copy written by 0.6.0 is still read and validated, and moves to the entry on the next write. No
  schema bump: 0.6.0 reads the result [AC-1].
- **A canonical skill:** `canonical/skills/<id>/SKILL.md`, a front-matter block (`id`, `description`, `arguments`,
  `invocation`), then the Markdown body with placeholders. The front matter is parsed the way the engine parses
  artifacts (`artifacts.parse`); every value is a plain string [AC-2].
- **A role contract:** `canonical/agents/<id>.md`. Its front-matter list values are JSON-compatible flow lists
  (`["git diff*", "git log*"]`), parsed with the stdlib `json`. The schema `schemas/agent.json` follows the shape of
  the existing artifact schemas [AC-3].
- **The Claude mapping:** `canonical/harnesses/claude-code.json`, a JSON object with three parts:
  - `placeholders`: name → text; `command` takes the skill id;
  - `skill`: the front-matter key names and their order;
  - `agent`: capability → tool name, the command wrapper (`Bash(%s)`), `any` → `Bash`, and the trailing
    `model: inherit` line [AC-4].
- No stored user data. Every source is public plugin content.

## API contracts
- **CLI:** None (no changes): no `sdlc` command or option is added; the surface stays at 23 [AC-5].
- **Development-time script:** `scripts/canonical.py`, run as `make canonical` [AC-4]:
  - `--check`: exit 0 when the tree is in sync, 1 listing each differing, missing or stray file;
  - `--write`: renders and writes only the generated files, then prints what it wrote;
  - `--validate`: runs the validator alone.
- **Module** `lib/sdlc_engine/canonical.py`, imported only by the script and the tests [AC-2, AC-3, AC-4]:
  - `load_skills(root)` and `load_agents(root)`;
  - `validate(root) → [Problem]`, each problem holding path, line, key, reason and procedure;
  - `render(source, mapping) → bytes`;
  - `generated(root, mapping) → {path: bytes}`.
- **Engine** (`projections.py`): unchanged signatures. `remove()` and `status()` keep their contract; R-1 changes only
  which record holds `created_file` and `created_dirs` [AC-1].

## Security & data-leak flags
- ⚠️ **Generated files steer the agent.** `skills/` and `agents/` are its instructions and tool allowances. A rendering
  bug could widen an agent's tools, for example `Bash` instead of `Bash(git diff*)`.
  - Mitigations: byte-identical generation, checked in `make check` (AC-4); the consistency rules (only `implementer`
    gets `commands: any`, `read-only` never writes); the mapping file reviewed like code.
  - Who decides: the CODEOWNER.
- ⚠️ **Placeholder injection.** A placeholder renders only from the fixed vocabulary of R-7, and a command only for an
  existing skill id. Unknown or malformed placeholders are refused, never passed through, and text outside
  `{{sdlc:…}}` is copied as it is (zoujagger).
- ⚠️ **The read-only lock.** `canonical/` is new code-like content. It isn't in `readonly-exempt`, so states 1–3 keep it
  locked, as they already lock `skills/` and `agents/` (CLAUDE.md "The agent edits its own instructions"). Nothing in
  `defaults/protected-paths` or the guards changes (zoujagger).
- ⚠️ **Shared-target removal (R-1).** Moving `created_file` and `created_dirs` between records mustn't reopen 0035's
  rounds 1–2:
  - the facts stay validated (a proper ancestor of the path, a strict bool) wherever they are recorded;
  - a target is deleted only when its last owner goes and its content is recorded and unmodified (zoujagger).
- ⚠️ **The `sdlc-` prefix.** Canonical ids must not start with `sdlc-`, so a projection's `sdlc-<id>` is never doubled
  and the prefix rule lives in one place. 0036 projects nothing; 0037–0040 apply 0035's `sdlc-` rule unchanged
  (zoujagger).
- No secrets and no personal data. The sources and the generated files are public plugin content.

## Architecture
```mermaid
flowchart LR
  CS[canonical/skills/*/SKILL.md] --> V[canonical.validate]
  CA[canonical/agents/*.md + schemas/agent.json] --> V
  V --> R[canonical.render]
  M[canonical/harnesses/claude-code.json] --> R
  R --> CL["skills/ + agents/ (Claude Code plugin)"]
  T[tests/test_canonical.py] -. drift check .-> CL
  R -. 0037-0040 .-> H[".agents/skills/sdlc-*, other harnesses"]
```
- **Why `canonical/` beside `skills/`:** the Claude Code plugin loads `skills/` and `agents/` from the plugin root, and
  0032's layout and the `/zouj-ai-sdlc:*` commands are protected. The neutral source therefore can't replace them; it
  generates them.
- **Why a development-time step:** Claude's files ship pre-built in the plugin, so a consumer's install needs no
  renderer. The future adapters will need `canonical/` at runtime, and 0037 decides how it is packaged. The cold start
  stays as it is, because no hook imports `canonical.py`.
- **Why placeholders, not prose rewrites:** byte-identical output is the proof that nothing changed for Claude. A
  placeholder records exactly where a harness differs, which is also what 0037–0040 must render.
- **Alternatives considered:**
  - canonical metadata as an overlay inside today's files: the source would still carry Claude syntax, which the
    intent forbids;
  - one JSON file per agent: two files per role, rejected in the clarification interview;
  - normalizing the order of tools in the generated files: it breaks byte identity, so the order is recorded instead.
- **LOW-5 (R-1):** `projections.remove()` (`lib/sdlc_engine/projections.py`, the loop over owners and `_rmdirs`) and
  each kind's `delete()` read `created_file` from the removed owner. The fix keeps those facts with the target until
  its last owner goes.
- **ADR:** ADR 0009, "Canonical sources and harness mappings", records the layout, the placeholder vocabulary, and the
  rule that harness syntax lives only in `canonical/harnesses/`.

## Rollout & rollback
- **Rollout:** a normal minor release. Consumers see no change: the Claude files are byte-identical. `CONTRIBUTING.md`
  states that every skill and agent edit goes through `canonical/`, followed by `make canonical`; `CHANGELOG.md`
  records the new layout.
- **Rollback:** revert the merge (`git revert -m 1 <merge-sha>`). The generated files equal today's, so reverting
  leaves the plugin's behavior unchanged. The R-1 ledger change is readable by 0.6.0.
- **To watch:** drift failures in CI (a hand edit to a generated file), and AC-4's check after any rebase onto a `main`
  that changed `skills/` or `agents/`.

## Open questions
- [x] Where does R-1 keep `created_file`/`created_dirs` when the first owner goes? Decided (zoujagger, 2026-12-18): on the target's ledger entry, never copied to the remaining owners.
- [x] Is a `docs-writer` scope right for `release-manager` and `incident-responder`? Decided (zoujagger, 2026-12-18): yes.
- [x] Should `CONTRIBUTING.md` require that every change to a skill or agent go through `canonical/`? Decided (zoujagger, 2026-12-18): yes; `CONTRIBUTING.md` states that all skill and agent edits go through `canonical/`, followed by `make canonical`.
