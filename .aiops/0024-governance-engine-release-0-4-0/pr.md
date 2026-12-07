<!-- PR description for intent 0024, generated in state 5. `gh pr create --body-file` it. -->
## Governance engine positioning and release 0.4.0

**Intent:** `.aiops/0024-governance-engine-release-0-4-0/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 96/100 (three fresh-context reviewers at `f8bcbbb`: verifier, code-reviewer, security-reviewer);
its security LOW and a wording MINOR fixed in `56c339f`, where the review is pinned

### What and why
Releases intents 0022 (PR #43) and 0023 (PR #45), plus the Dependabot bump (PR #44), as **0.4.0**: every guard now
decides in a harness-neutral Python core, no hook uses jq, and more hooks need python3 >= 3.9. A **minor** release
because what the hooks require and refuse changed.

It also restates the project as a **deterministic AI SDLC governance engine, with Claude Code as its first native
adapter (the only one today)**, everywhere the identity is stated:
- `plugin.json` and `marketplace.json` descriptions, `CLAUDE.md`'s first sentence;
- the README intro and its Category and Current implementation bullets;
- a **Main features** list above `## Start using`: the governance core (`core.decide(ToolCall) -> Decision`, with
  adapters), the human-in-the-loop gates, the test lock (TDD) and fail closed, each linked to its reference.

The claims stay accurate: "fails closed", never "guarantees"; "stdlib only, no third-party packages", never
"zero-dependency"; the local hooks a deterrent and the signed-approval CI audit the hard guarantee.

The release:
- `plugin.json` `version` `0.4.0`;
- CHANGELOG `## [0.4.0] - 2026-12-07` with a lead, an **Upgrading from 0.3.0** list (no hook uses jq; python3 >= 3.9
  for Read/Grep/Glob/Edit/Write, MCP deploy tools and the inner-loop hooks; the secret scan's name-ordered listing;
  0023's hardening), the positioning entry, and 0023's and 0022's entries moved; `[Unreleased]` empty; compare links;
- the README status line (`0.4.0`, stable within 0.4.x) and four pins;
- `defaults/scaffold-history.json`: a `0.4.0` entry equal to 0.3.0's (no scaffold file changed).

No engine, hook, skill, template, schema or config change.

### Acceptance criteria
- [x] AC-1: one identity in both manifests, `CLAUDE.md` and the README, no overclaiming (`tests/test_cli.py::Docs::test_governance_engine_positioning`)
- [x] AC-2: the four main features, each linked, before the setup routes; the setup part byte-equal to main's except the pin (`::test_governance_engine_positioning`; S3's structural and link checks)
- [x] AC-3: version `0.4.0`, every pin `v0.4.0`, no `v0.3.0` (`tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`, `tests/test_cli.py::Docs::test_changelog_has_the_release`)
- [x] AC-4: the `[0.4.0]` section and its upgrade notes, `[Unreleased]` empty (`::test_changelog_has_the_release`, `::test_docs_describe_the_governance_core`, `::test_docs_describe_0023`)
- [x] AC-5: the history entry; only the planned files changed; `make check` (797 OK, 4 skipped), `make validate`, `scaffold-history.py --check`

### Deviations from plan
- **Main features is a bold lead line, not a `## Main features` heading:** an existing onboarding test keeps
  `## Start using` the README's first `##` heading (task-first).
- **0023's moved entry no longer says python3 is required for "Bash calls"** (they already needed it in 0.3.0), by
  the human's stress-test decision.
- The new test's bullet count dropped the first bullet; fixed in the green commit.
- A fourth test, `BashRule.test_constants_are_the_scripts_values`, now always skips: since 0023 merged, `main` has no
  bash `guard-bash.sh` left to compare with (a follow-up).

### Risks and rollback
- **The README pins and the scaffold's `ZOUJ_SDLC_REF` name `v0.4.0`**, which exists only once the merge commit is
  tagged; until then an install from the README, and the CI audit of a repo scaffolded from main, fail closed.
- **The CHANGELOG date** is 2026-12-07 (moved from 2026-12-05 when the PR opened); if the merge lands later, it's corrected in this PR first.
- **Review follow-ups:** the security LOW (the gates bullet now matches the threat model, with the `solo` gap linked)
  and the repeated sentence are fixed; two wording MINORs remain for a later pass (see review.md).
- **After the merge** (at your request, once you've read the rendered README): an annotated tag `v0.4.0` on the merge
  commit, a GitHub release `0.4.0` marked latest with the CHANGELOG section as notes, and the repository description.
- **Rollback:** revert the PR. After the tag, a wording rollback is a 0.4.1 release (the tag never moves), and the
  repository description is edited in place.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
