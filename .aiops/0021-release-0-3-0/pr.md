<!-- PR description for intent 0021, generated in state 5. `gh pr create --body-file` it. -->
## Release 0.3.0

**Intent:** `.aiops/0021-release-0-3-0/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 95/100 at `272bc9b` (written in the implementing session, as in 0018 and 0019)

### What and why
Releases intent 0020 (PR #41): the PreToolUse bash guards fail closed on internal errors. A **minor** release because
the guards now refuse calls they used to let through when they failed, so an upgrade can surface `G-FAIL-03`,
`G-FAIL-05` or `G-FAIL-06` blocks in an environment that was silently failing open.
- `plugin.json` `version` `0.3.0`.
- CHANGELOG: `## [0.3.0] - 2026-12-01` with a lead line and 0020's entry moved unchanged from `[Unreleased]`; the
  compare links.
- README: the status line (`0.3.0`, stable within 0.3.x) and the four pins (`@v0.3.0` twice, `checkout v0.3.0`, the
  settings `"ref"`).
- `defaults/scaffold-history.json`: a `0.3.0` entry equal to 0.2.1's (no scaffold file changed).
- The two release tests expect 0.3.0; 0019's checks move to the `[0.2.1]` slice.

No engine, hook, skill, template or schema change.

### Acceptance criteria
- [x] AC-1: `plugin.json` `0.3.0`, newest CHANGELOG release and both compare links (`tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`, `tests/test_cli.py::Docs::test_changelog_has_the_release`)
- [x] AC-2: `[Unreleased]` empty; the 0.3.0 section names 0020 and `G-FAIL-03/05/06` (`::test_changelog_has_the_release`)
- [x] AC-3: the README status line and every pin name 0.3.0, no `v0.2.1` (`::test_changelog_has_the_release`)
- [x] AC-4: the history entry; only the planned files changed; `make check` (662 OK, 3 skipped), `make validate`, `scaffold-history.py --check`

### Deviations from plan
None.

### Risks and rollback
- **The README pins name `v0.3.0`**, which exists only once the merge commit is tagged; until then an install from
  the README fails closed.
- **The CHANGELOG date** is 2026-12-01; if the merge lands later, it's corrected in this PR first.
- **After the merge** (at your request): an annotated tag `v0.3.0` on the merge commit, pushed, and a GitHub release
  `0.3.0` marked latest, with the CHANGELOG section as notes.
- **Rollback:** revert the PR, and delete the tag and the release if they were published.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
