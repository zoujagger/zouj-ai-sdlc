<!-- PR description for intent 0059, generated in state 5. `gh pr create --body-file` it. -->
## Refuse a hook whose launcher and engine versions don't match (G-VER-01)

**Intent:** `.aiops/0059-version-compatibility-check/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 94/100 at `204cbd1`

### What and why
A Codex or OpenCode launcher and the engine it runs can come from different versions, and so can the files `sdlc bind` wrote
into a repository. Until now nothing noticed. This is F3, Contract 2 of ADR 0010.

| Case | What happens |
|---|---|
| Launcher from another minor or major version, an unreadable version, or an unknown launcher | every guarded call is blocked (`G-VER-01`), and a typed approval is refused |
| Patch difference, or an unedited 0.7.x launcher | one warning per session |
| The repository's files from another minor version, 0.8 or later | a typed approval is refused; guarded calls go on |
| Files edited by hand, or recorded before 0.8 | a warning |
| `sdlc upgrade` from an engine older than the files | refused, nothing written |
| Your own terminal | reports mismatches; only that `upgrade` is refused |

There is no switch to turn it off. The way out is `sdlc repair`, `sdlc upgrade` or `sdlc unbind`, as the message says.

### Acceptance criteria
- [x] AC-1: a launcher that doesn't match blocks calls and typed approvals (`tests/test_compat_routes.py`, `tests/test_compat.py`, `tests/test_launcher_constants.py`)
- [x] AC-2: patch differences and 0.7.x launchers warn once per session, and equal versions change nothing (`tests/test_compat_routes.py`, `tests/test_conformance.py`)
- [x] AC-3: files from another minor version are reported and refuse a typed approval until `sdlc upgrade` (`tests/test_compat_repo.py`, `tests/test_projection_integration.py`)
- [x] AC-4: the messages name both versions and a fix that works, and `sdlc upgrade` doesn't go backwards (`tests/test_compat_repo.py`, `tests/test_lifecycle.py`)
- [x] AC-5: `sdlc doctor` lists the engines and marks launchers that don't match (`tests/test_compat_doctor.py`)

### Deviations from plan
All are in the plan's Deviation log. The main ones:
- Some messages are worded differently from the spec's contracts.
- A 0.7.x Codex launcher costs one more `git` process per call, until `sdlc repair`.
- The review's fixes, in four rounds. One changes shared code: `projections.py` now takes a file it can't read for an edited one.

### Risks and rollback
- **Not tried in a live Codex or OpenCode session.** Before the release, see one block and one warning in each, and run the
  printed command.
- After this ships, each minor upgrade needs `sdlc repair` once per clone and `sdlc upgrade` once per repository.
- It has to ship in 0.8.0: files recorded by a 0.7.x release only warn.
- What the check can't see is under "Left open by 0059" in `docs/known-gaps.md`.
- **Rollback:** `git revert -m 1 <merge commit>` and a patch release. Launchers written by this version then block with
  `G-FAIL-04` until `sdlc repair`. Nothing stored changes format.

Merge with a merge commit, not a squash or a rebase: the audit traces the approval commits.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
