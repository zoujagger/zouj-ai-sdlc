<!-- PR description for intent 0054, generated in state 5. `gh pr create --body-file` it. -->
## Refuse the agent's own unbind of Codex and OpenCode

**Intent:** `.aiops/0054-refuse-agent-unbind/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 96/100 at `30c6d99`

### What and why
`sdlc unbind codex` and `sdlc unbind opencode` remove the files that make those harnesses call the guards, so later
sessions run unguarded. The only refusal depended on an agent marker that Codex doesn't set, while the docs said the
command was refused.

The gate guard now refuses both commands (`G-GATE-07`) under Claude Code, Codex and OpenCode, wherever their hooks run.
The message says why and prints the exact command for the human's own terminal. `unbind claude` and `unbind gemini` still
pass, and `sdlc unbind` itself is unchanged.

### Acceptance criteria
Tests are in `tests/test_human_only_0054.py` unless noted.
- [x] AC-1: refused in any repo under the three harnesses, nothing changed, with the reason and the exact command
  (`Routes`, `Decisions::test_refused_everywhere`, `Message`)
- [x] AC-2: forms that hide the command are refused as well; scripts stay a documented gap (`Recogniser`)
- [x] AC-3: the human's own unbind, `claude`, `gemini`, the help and searches work as before (`Human`,
  `Decisions::test_allowed_as_before`, `Routes::test_claude_and_gemini_pass`)
- [x] AC-4: the threat model, README, changelog and `sdlc why G-GATE-07` say what is refused (`RuleText`,
  `tests/test_docs.py::Docs0054`)

### What reviewers should know
- **Still open under Codex:** a script the agent writes, and rare shell forms. "Left open by 0054" in
  `docs/architecture.md` lists them; review.md adds three spellings of an empty here-string and an array descriptor.
- **False refusals, accepted:** a search or a commit message with the full command, or `[0054] unbind codex`. The message
  says how to reword it.
- **Merging accepts one older limit:** for an engine put by hand in a directory of its own (`pip install --target`), the
  printed command can name a file the agent wrote. The code is from 0053.
- **Not run:** a live Codex or OpenCode session. The tests call the real hook files. A live Codex check by hand comes
  before the release.
- **Next intent, proposed:** several hidden forms of `sdlc approve` pass the guard today, and Codex sets no marker to
  stop them.

### Deviations from plan
- The recogniser catches more than the plan's sketch did: names after a redirect or an empty here-string, `~`,
  `unbind${IFS}codex`, `xargs` before a line continuation, and `{fd}` before a redirect.
- The docs say "wherever their hooks run", not "in every repo", and name more open forms.
- Extra tests: only the running engine is named, and the printed command is run in a shell.

The plan's Deviation log has every row.

### Risks and rollback
- An ordinary command could be refused: allowed and refused examples pin both sides, and the 911 recorded guard decisions
  are unchanged.
- Codex and OpenCode users are covered only after they upgrade the engine and run `sdlc repair` in each bound repo.
- Rollback: `git revert -m 1 <merge commit>` and a patch release. Nothing stored changes.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
