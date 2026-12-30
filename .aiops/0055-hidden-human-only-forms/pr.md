<!-- PR description for intent 0055, generated in state 5. `gh pr create --body-file` it. -->
## Refuse the hidden forms of the human-only commands

**Intent:** `.aiops/0055-hidden-human-only-forms/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 91/100 at `2c9e766`

### What and why
The guard refused the agent's `sdlc approve`, `close`, `unlock`, `hook` and `legacy-approvals`, but not when they were
written in backquotes, in a here-string, in a variable, behind a redirect or with a line continuation. Codex sets no agent
marker, so under `solo` one of those was enough for a Codex agent to open its own gate.

- **The guard** now refuses these forms with the plain command's message (`G-GATE-07`), with the check 0054 wrote for
  `unbind`. Four leftover spellings of `sdlc unbind codex|opencode` are closed too.
- **The printed command** of `bind`, `unbind`, `repair` and `upgrade` no longer names a `bin/sdlc` beside the engine. For a
  `pip install --target` engine, the agent could have written that file; the command also failed there.

### Acceptance criteria
Tests are in `tests/test_human_only_0055.py` unless noted.
- [x] AC-1: the hidden forms are refused in any repo under the three harnesses (`Decisions`, `Routes`)
- [x] AC-2: the four spellings of `unbind` are refused (`Recogniser`, `Decisions::test_unbind_spellings`)
- [x] AC-3: the printed command works when pasted and never names a planted file (`tests/test_engine_record.py::Command`)
- [x] AC-4: nothing refused before passes, and everyday text without `sdlc` passes as before (`Decisions::test_as_before`,
  `Recogniser`, the 911 recorded decisions)
- [x] AC-5: the rule text, threat model and changelog say what is refused and what stays open (`RuleText`,
  `tests/test_docs.py::Docs0055`)

### What reviewers should know
- **An older hole is still open and must be closed before the next release.** The deprecated alias `prompt` of
  `sdlc hook prompt` isn't refused under any harness and can open a gate under `solo`. It is in 0.7.4 too, and its fix is
  outside this intent's approved scope. The next intent closes it, together with a variable as the subcommand after a
  hidden `sdlc`, and three other places that print a `bin/sdlc` path.
- **Other forms still pass**, such as a script the agent writes. "Left open by 0055" in `docs/architecture.md` lists them.
- **False refusals, accepted:** a commit message or a search with `sdlc close` in backquotes or in bold.
  `sdlc why G-GATE-07` says how to reword it. `[0055] close the gap` passes.
- **Longer printed command** from a checkout or the plugin, by about 100 characters.
- **Not run:** a live Codex or OpenCode session, and real uv, pipx or system installs. Codex, uv and pipx are checked by
  hand before the release.

### Deviations from plan
None in the code. The review rounds added documentation and tests for forms that still pass. The plan's Deviation log has
every row.

### Risks and rollback
- An ordinary command could be refused: only text naming `sdlc` is affected, and examples pin both sides.
- Codex and OpenCode users are covered only after they upgrade the engine and run `sdlc repair` in each bound repo.
- Rollback: `git revert -m 1 <merge commit>` and a patch release. Nothing stored changes.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
