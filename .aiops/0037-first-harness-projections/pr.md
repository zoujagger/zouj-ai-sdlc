<!-- PR description for intent 0037, generated in state 5. `gh pr create --body-file` it. -->
## First harness projections from canonical sources

**Intent:** `.aiops/0037-first-harness-projections/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md)) · [ADR 0009](../../docs/adr/0009-canonical-sources-and-harness-mappings.md)
**Review:** round 2 (fresh-context) **PASS, 93/100** at `a7aa127` (round 1: CHANGES_REQUESTED, 77 at `60cfa94`).
Every round-1 finding is fixed; three LOWs are open (see "Before merge").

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
- **Upgrades.** `upgrade` refreshes projected files after a release, including those codex and opencode share, and
  `upgrade` and `repair` add the files of a harness bound under 0.6.x. A path holding content the engine didn't write
  is named and left alone.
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
- [x] AC-3: 36 bind × unbind orders restore the tree; edits kept, deleted files restored, unrecorded content refused; co-owned files upgraded; 0.6.0 ledgers completed; the agent can't write `.claude/` (`tests/test_projection_integration.py`: `BindUnbindOrders`, `UserEdits`, `AgentRun`, `CoOwnedUpgrade`, `MissingProjections`, `LifecycleOnProjections`, `Messages`)
- [x] AC-4: 0036's LOWs closed (`::Residual0036`, `::Residual0036Script`)
- [x] AC-5: `make check` passes (1,228 tests at `a7aa127`); `bin/sdlc validate --all --ci --base main` reports 36 intents, 0 errors; boundaries held (`::Boundaries`)

### Deviations from plan
- Plan time: without `.aiops/`, bind stays guidance-only with an `sdlc init` hint. At run time a contract is parsed
  without `schemas/agent.json`.
- S1: R-13 allows an interpreter followed by a repository script path, to keep `diagnostician` byte-identical.
- S3: a placeholder can take one value per argument (`setup` renders apart). `agents.json` projects three templates.
- S4: without `.aiops/`, other non-guidance kinds are still refused. The no-renderer-import test exempts
  `projections.py`.
- Round 1 fixes:
  - H-1: a shared file is replaced when every owner is current and all want the same bytes; every owner is
    re-recorded.
  - M-1: `upgrade` and `repair` add missing projections (removing ones a release drops is deferred).
  - L-1: the warning reads `enabledPlugins`, the user's settings included.
  - L-2: wider R-13 heads and wrappers.
  - L-3: "Released" for shared files.
  - L-5: the hint only after a successful bind.
  - L-4: three late rows (R-3's wording, the assets data model, S5's narrowing).

### Before merge (recommended, not blocking)
1. N-3: test H-1's refusal branch (a co-owner wanting other bytes; owners with differing recorded shas).
2. N-1: refuse a wildcarded first word that could be an interpreter or a runner (`sh*`, `python3*`, `sudo*`), and
   the `-exec` family as prefixes.
3. N-2: take M-1's harnesses from validated ledger entries only, and reword the install-state threat-model row.
4. Or record them under "Left open by 0037", with N-4's settings edge cases and N-5's message details.

### Risks and rollback
- **Risk.** Projected files land in user folders. 0035's ledger rules govern them: user content is refused, edits are
  kept, and the agent can't write `.claude/`.
- **Rollback.** Run `sdlc unbind <harness>` for each bound harness, then revert the merge
  (`git revert -m 1 <merge-sha>`). 0.6.0 reads the ledger's `file` entries.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
