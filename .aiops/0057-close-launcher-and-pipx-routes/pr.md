<!-- PR description for intent 0057, generated in state 5. `gh pr create --body-file` it. -->
## Close the launcher and pipx routes to a gate before the release

**Intent:** `.aiops/0057-close-launcher-and-pipx-routes/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 93/100 at `0872400`

### What and why
Under `solo`, an agent had two more ways to open its own gate. It could run Codex's hook launcher by hand with a made-up
approval phrase, or call the human-only commands as `pipx run zouj-ai-sdlc approve`.

- **The guard** (`G-GATE-07`) refuses both, under Claude Code, Codex and OpenCode: any script whose first argument is
  `user-prompt-submit`, and after `pipx run zouj-ai-sdlc` whatever is refused after `sdlc`.
- **Codex's prompt event** approves nothing when Claude Code's or OpenCode's session marker is set. This is a second check, not
  a guarantee.

### Acceptance criteria
Tests are in `tests/test_human_only_0057.py` unless noted.
- [x] AC-1: a launcher's prompt event run by hand is refused under the three harnesses, whatever the file's name
  (`LauncherDecisions`, `LauncherRoutes`)
- [x] AC-2: `pipx run zouj-ai-sdlc` and a human-only command gets the same refusal as `sdlc` (`PipxDecisions`, `PipxRoutes`)
- [x] AC-3: a phrase typed in Codex opens the gate as before, and opens none under another harness's marker
  (`tests/test_codex_adapter.py::Prompt`); not tried in a live Codex
- [x] AC-4: nothing refused before passes, and ordinary commands pass (both `test_as_before`, the 911 recorded decisions)
- [x] AC-5: the rule text, threat model and changelog are updated (`RuleText`, `tests/test_docs.py::Docs0057`)

### What reviewers should know
- **Before the release, try a live Codex by hand**, in a throwaway repo: a typed phrase opens a gate, and the same phrase in a
  Codex started inside Claude Code doesn't.
- **Start Codex from a terminal of your own.** Started inside Claude Code or OpenCode, it no longer accepts an approval phrase; the
  message says to use `sdlc approve`.
- **Some harmless commands are now refused**, only where the text names `user-prompt-submit` or the pipx form: another tool's hook
  script run with that event, or `/usr/bin/grep user-prompt-submit docs/x`. `sdlc why G-GATE-07` says how to reword each.
- **Rare spellings still pass**, and so does a script the agent writes, which nothing stops under Codex with `solo`. "Left open by
  0057" in `docs/architecture.md` lists them.
- **Two choices for you** (review, "Security"): a few of those spellings, and the refused search
  `sudo -E rg -g '*.py' user-prompt-submit`, are documented but could be fixed instead.
- **Worth a close look:** `_Words` and `_launcher_scan` in `guards/human_only.py`. The review rounds reworked them three times.
- **Not run:** a live Codex or OpenCode session, a real `pipx run`, macOS and Python 3.9.

### Deviations from plan
The launcher scan tracks nesting with a small class, where the plan sketched one function: the sketch let some forms through
and refused ordinary ones. The plan's Deviation log has every row.

### Risks and rollback
- An ordinary command could be refused, in every repo. `G-GATE-07` lines in `.aiops/logs/audit.jsonl` show it.
- Codex and OpenCode users are covered only after they upgrade the engine and run `sdlc repair` in each bound repo.
- Rollback: `git revert -m 1 <merge commit>` and a patch release. Nothing stored depends on the change.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
