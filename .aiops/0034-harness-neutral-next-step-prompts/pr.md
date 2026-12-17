## Harness-neutral next-step prompts

[Intent 0034](intent.md) · [Specification](spec.md) · [Plan](plan.md) · [Review](review.md)

**PASS · 98/100** at `eaedb417f1bc723f53a46d93a62421a1b3e56ec7` after the second review.

### What and why
Shared CLI guidance now uses existing terminal commands and plain-language instructions across harnesses. Review drafts tell reviewers how to record a verdict, and repeated drafts preserve the existing file. Setup recipes, scaffold documentation and merge and deployment explanations use the same approach.

### Acceptance criteria
- [x] AC-1 — `test_cli.Lifecycle.test_gate_hints` verifies the original JSON detail on approved ID mismatches at all three gates in both object and array responses.
- [x] AC-2 — Draft, retry and verdict transitions pass the CLI lifecycle tests.
- [x] AC-3 — Setup, rules and packaging tests cover the checkout and clean wheel and sdist installations.
- [x] AC-4 — Registry, Claude hook and guard regression tests pass. All 23 commands remain available.
- [x] AC-5 — `make check` passed 1,068 tests. CI validation reported zero errors across 33 intents.

### Deviations from plan
The approved S8 addition updated the engine test and regenerated both copies of scaffold history. The release test verifies the five changed templates. Tagged release snapshots remain intact.

### Risks and rollback
Consumers parsing next-step prose should use the structured state and gate fields for control flow. Existing projects pick up template changes through normal scaffold maintenance. To roll back a merge commit, run `git revert -m 1 <merge-sha>`. No migration is required.

### Human decision
A CODEOWNER reviews and decides whether to merge.
