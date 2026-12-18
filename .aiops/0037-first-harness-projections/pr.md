<!-- PR description for intent 0037, generated in state 5. `gh pr create --body-file` it. -->
## First harness projections from canonical sources

**Intent:** `.aiops/0037-first-harness-projections/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md)) · [ADR 0009](../../docs/adr/0009-canonical-sources-and-harness-mappings.md)
**Review:** round 1 (fresh-context) **CHANGES_REQUESTED, 77/100** at `60cfa94`. One HIGH and two MEDIUM findings are
open (see "Before merge"). Not ready to merge.

### What and why
0036 made the skills and agents harness-neutral. 0037 is the first time a repo outside the plugin gets them, as
files `sdlc bind` writes and records in the install-state ledger.

- **Claude, without the plugin.** `bind claude` writes:
  - `.claude/skills/sdlc-<id>/SKILL.md` (25 skills, invoked as `/sdlc-<id>`);
  - `.claude/agents/sdlc-<id>.md` (12 agents);
  - the four templates they reference, under `.claude/sdlc-assets/`.
- **Codex and OpenCode.** `bind codex` and `bind opencode` write the same
  `.agents/skills/sdlc-<id>/SKILL.md` files (name and description only, neutral wording) and three templates under
  `.agents/sdlc-assets/`. The two harnesses co-own these files. They get no agents. `gemini` stays guidance-only.
- **Packaged sources.** `lib/sdlc_engine/resources/canonical/` is a byte copy of `canonical/`, kept by
  `make canonical` and pinned by a test, so an installed engine projects without a checkout.
- **S1, 0036's LOWs.** A symlinked stray is reported, wide command patterns are refused for non-implementers, and
  `: ` is refused in any pattern.
- **Unchanged.** The plugin's `skills/`, `agents/` and `claude-code.json`. No command is added (still 23), no hook
  loads the renderer, and `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths` are
  untouched. Under `resources/`, only `canonical/` is added.

### Acceptance criteria
- [x] AC-1: the packaged copy equals `canonical/`, and an installed wheel projects (`tests/test_packaging.py::CanonicalPackaged`, `::PackageBuild::test_installed_reads_canonical`, `tests/test_canonical.py::Packaged`, `::PackagedScript`)
- [x] AC-2: renderings, counts and neutral wording per harness; the plugin's files unchanged (`::ProjectionRendering`, `tests/test_projections.py::HarnessProjections`)
- [ ] AC-3: 36 bind × unbind orders restore the tree and the agent can't write `.claude/` (`tests/test_projection_integration.py`), but `upgrade` of co-owned files fails (H-1) and the `upgrade`, `repair` and `list-installed` cases aren't tested (M-2)
- [x] AC-4: 0036's LOWs closed (`::Residual0036`, `::Residual0036Script`)
- [x] AC-5: `make check` passes 1,214 tests; `bin/sdlc validate --all --ci --base main` reports 36 intents, 0 errors; boundaries held (`::Boundaries`)

### Deviations from plan
- Plan time: without `.aiops/`, bind stays guidance-only with an `sdlc init` hint. At run time a contract is parsed
  without `schemas/agent.json`.
- S1: R-13 allows an interpreter followed by a repository script path, to keep `diagnostician` byte-identical.
- S3: a placeholder can take one value per argument (`setup` renders apart). `agents.json` projects three templates.
- S4: without `.aiops/`, other non-guidance kinds are still refused. The no-renderer-import test exempts
  `projections.py`.

### Before merge (blocking)
1. **H-1:** make files co-owned by codex and opencode upgradable after a release, and report them `stale`.
2. **M-1:** have `upgrade` and `repair` add the projections a harness bound before 0.7 has no record of, or change
   the spec's Rollout to "re-run `sdlc bind`".
3. **M-2:** test `upgrade`, `repair` and `list-installed` on projected files.

Also recommended: the duplicate-skill warning fires always (L-1); R-13 heads compared literally (L-2); a misleading
unbind count for shared files (L-3); three unlogged deviations (L-4); the no-`.aiops/` hint printed too early (L-5).

### Risks and rollback
- **Risk.** Projected files land in user folders. 0035's ledger rules govern them: user content is refused, edits are
  kept, and the agent can't write `.claude/`.
- **Rollback.** Run `sdlc unbind <harness>` for each bound harness, then revert the merge
  (`git revert -m 1 <merge-sha>`). 0.6.0 reads the ledger's `file` entries.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
