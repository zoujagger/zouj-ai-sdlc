<!-- PR description for intent 0029, generated in state 5. `gh pr create --body-file` it. -->
## Two profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)

**Intent:** `.aiops/0029-solo-team-forge-identity/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 93/100 at `37ac6af`. Three personas (a verifier, a code-reviewer and a security-reviewer) reviewed in
fresh contexts, in two rounds:
- Round 1 (ba0d297) was CHANGES_REQUESTED, 87, answered by S9.
- Round 2 (eeb1959) was CHANGES_REQUESTED, 89; zoujagger chose a bounded S10 for R2-1 to R2-5.
- The verifier then re-checked `make check` and the 911-call corpus; its probes found a fragment form of R2-2, closed
  inside S10. There was no round 3.

### What and why
A breaking release, **0.5.0**:
- **Two profiles, `solo` and `team`.** `strict` is gone (read as `team` with a warning).
- **No local signing.** Approval commits are unsigned under both profiles; `allowed-signers`, `legacy-approvals` and
  `require_signed_approvals` are listed for the human to remove.
- **`team`: forge-attested approvals.** In a pull request, each approval commit needs an `APPROVED` review by a GitHub
  login in that gate's role (`team.roles`, read from the target branch), at a head that contains it.
  `forges/github.py` reads it with stdlib `urllib`, https only, never following a redirect, failing closed.
- **`solo`** keeps the structural checks (single-file commit, digest, trailer, no Claude co-author) and needs no token.
- **New guard G-GATE-08**, in every repo: the agent can't approve a pull request through `gh` (`pr review --approve`,
  `api` review writes, GraphQL mutations or queries from a file, `alias set|import`), dynamic command words included.
- **This repo moves to `solo`.** Docs, skills, the scaffold and ADR 0006 describe the new model.

### Acceptance criteria
- [x] AC-1 Two profiles (`tests/test_setup.py` `Profiles0029`)
- [x] AC-2 No signing (`tests/test_engine.py` `NoSigning0029`, `tests/test_cli.py` `NoSigningCli0029`)
- [x] AC-3 The `team` audit (`tests/test_engine.py` `TeamAudit`, `tests/test_forges.py` `Forge`)
- [x] AC-4 The `solo` audit (`tests/test_engine.py` `TeamAudit.test_solo_validate_imports_no_forge`)
- [x] AC-5 G-GATE-08 (`tests/test_guards.py` `test_0029_forge_approval`, `_round1`, `_round2`, `_is_linear`)
- [x] AC-6 Migration (`tests/test_cli.py` `Migration0029`, `tests/test_lifecycle.py`)
- [x] AC-7 Invariants: corpus unchanged (911), cold start within budget, no `typing`/`forges` on the hook path
- [x] AC-8 Docs and release (`tests/test_cli.py` `test_docs_describe_0029`, `test_changelog_has_the_release`)

`make check`: 979 tests OK.

### Deviations from plan
34 rows in the plan's Deviation log, among them: S9 and S10 added after review rounds 1 and 2 (each re-approved);
S9's narrowed `pr review` match (R2-1), logged in S10; the guards fixtures updated for every changed definition; the
docs example audited after approving it through the engine (its stamps are placeholders); two coverage tests that
passed at their red commits.

### Risks and rollback
- **Rollout.** Adopters bump `ZOUJ_SDLC_REF` and follow the CHANGELOG's human steps: set `profile`, fill
  `team.roles` in a PR without approvals, delete the signing files. Under `team`, merge with merge commits.
- **Rollback.** Pin `ZOUJ_SDLC_REF` back to `v0.4.4`; the signer files are in history.
- **Watch.** `aiops-gates` failures on the first PRs after the switch: an empty role, or a token without
  `pull-requests: read`.
- **Residual.** G-GATE-08 reads command text: `curl`, interpreters, shell functions naming `gh` aren't read
  (architecture.md, "Left open by 0029"). Keep a token that can review out of the agent's session.
- **This PR's own audit** runs main's v0.4.4 engine, so its approval commits are SSH-signed.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
