<!-- PR description for intent 0036, generated in state 5. `gh pr create --body-file` it. -->
## Canonical, harness-neutral skills and agent role contracts

**Intent:** `.aiops/0036-canonical-skills-and-agents/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md)) · [ADR 0009](../../docs/adr/0009-canonical-sources-and-harness-mappings.md)
**Review:** round 1 (fresh-context) **CHANGES_REQUESTED, 79/100** at `57a85f3`. One HIGH and three MEDIUM findings are
open; see "Before merge".

### What and why
The adapters planned for 0037–0040 need one neutral source for the SDLC's skills and agents, instead of parsing Claude
Code's syntax back out.

- **Canonical skills.** 25 portable skills move to `canonical/skills/<id>/SKILL.md`, with neutral front matter (`id`,
  `description`, `arguments`, `invocation`). A `{{sdlc:…}}` placeholder stands where Claude syntax was (73 of them).
- **Role contracts.** Each of the 12 agents gets a contract in `canonical/agents/<id>.md`: mission, inputs, outputs, a
  permission scope, capabilities, command patterns and skills. `schemas/agent.json` and the consistency rules validate
  it: `read-only` never writes, and only `implementer` runs any command.
- **Generated Claude files.** `canonical/harnesses/claude-code.json` renders them into Claude Code's `skills/` and
  `agents/`, through `make canonical` and `scripts/canonical.py`. The output is byte-identical to 0.6.0's, and
  `make check` fails on drift. `setup`, `using-zouj-ai-sdlc` and `configure` stay hand-maintained.
- **S1, 0035's LOW-5.** The facts that describe a shared target (`created_file`, `created_dirs`, `created_parents`,
  `empty_inner`) move to its ledger entry, so a JSON or TOML file shared by two harnesses is restored whichever unbinds
  first. A 0.6.0 ledger is still read.
- **Unchanged.** Nothing changes for Claude Code users: no command is added (still 23), no hook loads the renderer, and
  `core/`, `guards/`, `adapters/`, `hooks/`, `resources/`, the corpus and `defaults/protected-paths` are untouched.

### Acceptance criteria
- [ ] AC-1: shared targets restored in any order (`tests/test_projections.py::SharedTargets`). **Not yet for disjoint JSON parents or a user-edited TOML** (review R3-1, R3-2)
- [x] AC-2: canonical skills validate; forbidden tokens and bad placeholders refused with line and procedure (`tests/test_canonical.py::SkillValidation`, `::ClaudeTree::test_tree_validates`)
- [ ] AC-3: role contracts and consistency rules (`::AgentValidation`, `::ClaudeTree::test_scopes_match_spec`). **The rules can be bypassed by command-pattern injection** (review R3-3)
- [x] AC-4: the generated files are byte-identical; drift, missing and stray files fail `make check` (`::ClaudeTree::test_generated_equals_committed`, `::Rendering`, `::Script`)
- [x] AC-5: `make check` passes 1,152 tests; `bin/sdlc validate --all --ci --base main` reports 35 intents, 0 errors; 23 commands; boundaries untouched (`::Boundaries`)

### Deviations from plan
- S2 (plan time): canonical front matter is read verbatim, not with `artifacts.parse`, which cuts `#` values.
- S1: `created_parents` and `empty_inner` also moved to the entry; a TOML separator is removed with its table wherever
  it sits.
- S7: there was no 0035 LOW-5 Known-gaps line to close; a "Left open by 0036" entry was added.
- Not yet logged (review R3-7): the Claude front-matter keys are hardcoded in `canonical.py`, not held in the mapping.

### Before merge (review round 2)
1. R3-1 (HIGH): prune entry-level `created_parents` and `empty_inner` when an owner is removed.
2. R3-2 (MEDIUM): keep the user's line terminator when stripping a TOML separator.
3. R3-3 (MEDIUM): refuse command patterns and front-matter values that can inject tools or lines.
4. R3-7 (MEDIUM): move the front-matter keys into the mapping, or log the deviation.

Each fix comes with a failing test first, then a fresh-context round-2 review.

### Risks and rollback
- **Risk.** A rendering bug could widen an agent's tools. Byte identity and the scope rules guard it; R3-3 shows the
  rules need input constraints.
- **Rollback.** Revert the merge (`git revert -m 1 <merge-sha>`). The generated files equal 0.6.0's, so the plugin's
  behavior doesn't change; the S1 ledger shape is readable by 0.6.0.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
