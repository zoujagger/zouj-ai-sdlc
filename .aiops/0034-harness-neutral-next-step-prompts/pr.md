## Harness-neutral next-step prompts

[Intent 0034](intent.md) · [Specification](spec.md) · [Plan](plan.md) · [Review](review.md)

**CHANGES_REQUESTED · 94/100** at `f3f1d709b4a825eae3f2768ccf97f01e34058eb0`. Keep this PR in draft until AC-1 passes a new review.

### What and why
Shared CLI guidance now uses existing terminal commands and plain-language instructions across harnesses. Review drafts tell reviewers how to record a verdict, and repeated drafts preserve the existing file. Setup recipes, scaffold documentation and merge and deployment explanations use the same approach.

### Acceptance criteria
- [ ] AC-1 — Restore the original JSON detail on approved ID mismatches and add baseline assertions for all three gates in `test_cli.Lifecycle.test_gate_hints`.
- [x] AC-2 — Draft, retry and verdict transitions pass the CLI lifecycle tests.
- [x] AC-3 — Setup, rules and packaging tests cover the checkout and clean wheel and sdist installations.
- [x] AC-4 — Registry, Claude hook and guard regression tests pass. All 23 commands remain available.
- [x] AC-5 — `make check` passed 1,068 tests. CI validation reported zero errors across 33 intents.

### Deviations from plan
The approved S8 addition updated the engine test and regenerated both copies of scaffold history. The release test verifies the five changed templates. Tagged release snapshots remain intact.

### Risks and rollback
Consumers reading JSON detail can see a changed mismatch message. Fix this before merge and rerun the gates. Existing projects pick up template changes through normal scaffold maintenance. To roll back a merge commit, run `git revert -m 1 <merge-sha>`. No migration is required.

### Human decision
A CODEOWNER reviews and decides whether to merge after the outstanding finding is resolved.
