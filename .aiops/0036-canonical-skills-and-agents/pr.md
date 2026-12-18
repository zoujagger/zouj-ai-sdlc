<!-- PR description for intent 0036, generated in state 5. `gh pr create --body-file` it. -->
## Canonical, harness-neutral skills and agent role contracts

**Intent:** `.aiops/0036-canonical-skills-and-agents/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md)) · [ADR 0009](../../docs/adr/0009-canonical-sources-and-harness-mappings.md)
**Review:** round 3 (fresh-context) **PASS, 93/100** at `9ee1f26` (round 1: 79 at `57a85f3`; round 2: 87 at `7c05694`).
Every blocking finding is fixed; three LOWs are open (see "Before merge").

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
- [x] AC-1: shared targets restored in any order, byte for byte: JSON (48 shapes) and TOML (510 + 12 shapes, 1–3 owners, LF and CRLF, with and without a final newline) (`tests/test_projections.py::SharedTargets`, `::SharedTargetsRound2`, `::SharedTargetsRound3`)
- [x] AC-2: canonical skills validate; forbidden tokens (any case, across lines) and bad placeholders refused with line and procedure (`tests/test_canonical.py::SkillValidation`, `::Round3`, `::ClaudeTree::test_tree_validates`)
- [x] AC-3: role contracts, consistency rules, allow-listed command patterns and a post-render recheck (`::AgentValidation`, `::Round2`, `::Round3`, `::ClaudeTree::test_scopes_match_spec`)
- [x] AC-4: the 37 generated files are byte-identical to `main`; drift, missing and stray files fail `make check`; the mapping holds the front-matter keys (`::ClaudeTree`, `::Rendering`, `::Script`, `::Round3Script`)
- [x] AC-5: `make check` passes 1,177 tests; `bin/sdlc validate --all --ci --base main` reports 35 intents, 0 errors; 23 commands; boundaries untouched (`::Boundaries`)

### Deviations from plan
- S2 (plan time): canonical front matter is read verbatim, not with `artifacts.parse`, which cuts `#` values.
- S1: `created_parents` and `empty_inner` also moved to the entry; a TOML separator is removed with its table wherever
  it sits.
- S7: there was no 0035 LOW-5 Known-gaps line to close; a "Left open by 0036" entry was added.
- Round 1 fixes: stale JSON parents pruned (R3-1); a user's TOML line ending kept, which changes one 0035 test
  expectation (R3-2); injecting values refused and rendering re-checked (R3-3); the mapping holds the front-matter
  keys, while `adapter_skills` stays beyond R-8's "nothing else" (R3-7).
- Round 2 fixes: a TOML separator is handed to the next owner's table (N-1); allow-listed command patterns, Unicode
  line breaks refused, an exact tools recheck, single-pass templates (N-2 to N-5); a postcondition test (N-6); the
  entry is validated before a bind (R3-4); a case-insensitive, cross-line token scan and a new `{{sdlc:cli}}`
  placeholder (R3-5); strays anywhere under `skills/` (R3-6); CRLF and duplicate keys named (R3-8).

### Before merge (recommended, not blocking)
1. Report a symlinked skill folder under `skills/` as a stray (a small R3-6 regression).
2. Refuse an all-wildcard command pattern (`["*"]`) for non-implementers, and `": "` in any pattern.
3. Or record both under "Left open by 0036", with the remaining token-scan bypasses (zero-width characters, HTML
   entities, `Sub agent`).

### Risks and rollback
- **Risk.** A rendering bug could widen an agent's tools. Byte identity and the scope rules guard it; R3-3 added input constraints
  and a post-render recheck.
- **Rollback.** Revert the merge (`git revert -m 1 <merge-sha>`). The generated files equal 0.6.0's, so the plugin's
  behavior doesn't change; the S1 ledger shape is readable by 0.6.0.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
