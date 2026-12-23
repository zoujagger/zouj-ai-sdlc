<!-- PR description for intent 0049, generated in state 5. `gh pr create --body-file` it. -->
## chore(release): prepare v0.7.4

**Intent:** `.aiops/0049-release-0-7-4/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 97/100 at `753294e`

### What and why
Releases the three intents merged since 0.7.3:
- **0048:** a local audit log of guard decisions, on by default in repos with `.aiops/`. The agent can no longer write to
  `.aiops/logs/`.
- **0047:** CI installs the built wheel with pip, `uv tool install` and `uvx`; the docs name only uv and pip.
- **0046:** `sdlc init`, `setup` and `upgrade` no longer copy `.pyc` files into a repo.

This pull request changes only text, version strings and recorded hashes: the version files and README pins, the
CHANGELOG section (it becomes the GitHub Release notes), the roadmap, the scaffold history, and one sentence in
`docs/architecture.md`.

### Acceptance criteria
- [x] AC-1: every version agrees (`scripts/release.py check-version v0.7.4`, `sdlc --version`,
  `test_changelog_has_the_release`, `test_version_matches_changelog`)
- [x] AC-2: the release notes cover the three intents, the new block and what the audit log may hold
  (`scripts/release.py notes 0.7.4 --out <file>`, checked against the code)
- [x] AC-3: 0.7.4's scaffold is in both copies of the history (`scripts/scaffold-history.py --check`)
- [x] AC-4: all 1,591 tests pass, the package builds and installs three ways, and nothing else changed

### Deviations from plan
Two small text commits after the release commit, from the review: they make the notes on the audit log and on old `.pyc`
files exact.

### Risks and rollback
- **Until the PyPI step is done, the README names a version that isn't published.** Tag soon after the merge.
- **The CHANGELOG is dated 2026-12-23.** If the tag is pushed on a later day, decide first whether to correct it.
- **Rollback before the tag:** revert the release commit. **After publishing:** yank 0.7.4 on PyPI and release 0.7.5.

### After the merge (maintainer)
1. Tag `v0.7.4` on the merge commit and push the tag. `release.yml` checks, tests and builds it.
2. Approve the `pypi` deployment once `verify` is green. The GitHub Release follows by itself.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
