<!-- PR description for intent 0050, generated in state 5. `gh pr create --body-file` it. -->
## docs: unified distribution model (ADR 0010)

**Intent:** `.aiops/0050-unified-distribution-model/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 88/100 at `0a3c8615b6407bab8b2c19fc404a710e55511936` (round 4)

### What and why
Documents only, no code. ADR 0010 (`Proposed`) decides one distribution and lifecycle model for the engine, the same
for Claude Code, Codex CLI and OpenCode: one package build, one source, one version, and every harness bound by
`sdlc bind`. Three contracts govern every integration: engine resolution (Contract 1), version compatibility
(Contract 2, provisional `G-VER-01`) and the CI audit's hash-pinned package read from the base branch (Contract 3).
The marketplace plugin is deprecated through 0.x and replaced by `sdlc bind claude` (option (c)), with the user-level
hooks human-only to write (`--user`). `docs/architecture.md`, `docs/install.md` and `docs/roadmap.md` describe the
target, marked as not shipped, and the roadmap lists follow-ups F1-F6, each naming the ADR's gaps; open questions
are named in the F2-F5 scopes.

### Acceptance criteria
- [x] AC-1: one lifecycle and run-time resolution for every harness, responsibilities, guarantees per route (`docs/adr/0010-unified-distribution-model.md`, `docs/architecture.md`)
- [x] AC-2: the seven open questions answered as decided, the plugin's role with rejected options (ADR)
- [x] AC-3: every existing install keeps working through 0.x, with its step and notice (ADR compatibility table, `docs/install.md`)
- [x] AC-4: F1-F6 with title, scope, order and gaps; every gap named or accepted (`docs/roadmap.md`; the plan's S4 cross-check)
- [x] AC-5: `make check` (lint, typecheck; 18 environmental failures only, logged) and the changed-file list

### Deviations from plan
15 rows in the plan's Deviation log. S1-S8 ran the doc-reading test modules where `make check` couldn't build a
wheel (no `build`/`ensurepip` for `/usr/bin/python3` 3.14 here). Review rounds 1-4 changed the ADR beyond the approved
spec, each by the human's decision: Contracts 1-3 (protected prefixes and every recorded engine, one pre-F3 rule with a
pre-F2 launcher hash list and F2 writing the version, the release's hash list), flag 9 (`--user`, the CLI's refusal,
G-GATE-07, the Codex residual), and the plugin migration order (`/plugin disable` → `sdlc bind claude --user` →
`sdlc doctor` → `/plugin uninstall`). The follow-ups should take the ADR, not the spec, as their source.

### Risks and rollback
Documents only: no flag, no migration, nothing installed changes. Rollback: revert the merge. Risk: a reader takes the
target for today's behavior; every new section is marked "target, not shipped", and README and CLAUDE.md still present
the plugin until F5. Open in the review: wording MINORs (which command is refused while the plugin is enabled, stale
"pre-F3", "no session open" vs in-session slash commands) and three LOW design gaps carried to F2 and F5.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
