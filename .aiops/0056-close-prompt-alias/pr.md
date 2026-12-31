<!-- PR description for intent 0056, generated in state 5. `gh pr create --body-file` it. -->
## Close the prompt alias and what 0055 left for before the release

**Intent:** `.aiops/0056-close-prompt-alias/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 92/100 at `30a65a1`

### What and why
`sdlc prompt`, an old alias of `sdlc hook prompt`, let an agent open its own gate under `solo` with a made-up approval phrase.
0055's review found it, with three smaller faults.

- **The aliases are gone.** `sdlc pre-edit`, `pre-bash`, `prompt`, `session-start` and `post-edit` are unknown commands. No
  released hook file calls them.
- **The guard** (`G-GATE-07`) refuses the agent's `sdlc prompt`, as an older `sdlc` on the machine still has it, and a variable as
  the subcommand after a hidden `sdlc`, such as `sdlc 2>/dev/null $x`.
- **The printed command** of `sdlc where`, `sdlc status` and setup runs when pasted. It named a `bin/sdlc` that doesn't work in a
  pip, uv or pipx install, and that an agent could have planted.
- **Two review records** (0054, 0055) now say what CI really runs.

### Acceptance criteria
Tests are in `tests/test_human_only_0056.py` unless noted.
- [x] AC-1: the aliases run nothing, `sdlc prompt` is refused under the three harnesses, and 0.7.x hook files still work
  (`Aliases`, `Routes`)
- [x] AC-2: a variable or a substitution after a hidden `sdlc` is refused (`Recogniser`, `Decisions`)
- [x] AC-3: the printed command works from six layouts and names no planted file (`tests/test_engine_record.py::Command`)
- [x] AC-4: nothing refused before passes, and ordinary scripts pass (`Decisions::test_as_before`, `Recogniser`, the 911 recorded
  decisions)
- [x] AC-5: the help, README, rule text, threat model and changelog are updated (`RuleText`, `tests/test_docs.py::Docs0056`)

### What reviewers should know
- **An older hole is still open and must be closed before the next release.** In a repo bound to Codex, an agent can run
  `.codex/sdlc-hook.sh` by hand with a made-up approval phrase. By the code that opens a gate under `solo`. It is in 0.7.4 too, and
  its fix is outside this intent's approved scope: the next intent closes it.
- **Some harmless commands are now refused**, only where the text names `sdlc`: `sudo cp $(which sdlc) $dir`, a wrapper line
  `sdlc 2>/dev/null "$@"`, or a commit message with `sdlc prompt`. `sdlc why G-GATE-07` says how to reword each.
- **Rare spellings still pass**, and so does a script the agent writes. "Left open by 0056" in `docs/architecture.md` lists them.
- **Longer printed command** from a checkout or the plugin. It needs `/usr/bin/python3` to be 3.9 or later there, as before.
- **Worth a close look:** `_unbind_scan` in `guards/human_only.py`. The review rounds reworked it twice.
- **Not run:** a live Codex or OpenCode session, and real uv, pipx or plugin installs. Codex, uv and pipx are checked by hand before
  the release.

### Deviations from plan
The scan tracks where a command starts differently from the plan's sketch, which refused ordinary `if` and `for` lines. The
plan's Deviation log has every row.

### Risks and rollback
- An ordinary command could be refused, in every repo. The way back is a patch release that takes out the variable check alone;
  `sdlc prompt` stays refused.
- Codex and OpenCode users are covered only after they upgrade the engine and run `sdlc repair` in each bound repo.
- Full rollback, for a crash only, as it brings the alias back: `git revert -m 1 <merge commit>` and a patch release.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
