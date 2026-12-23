<!-- PR description for intent 0048, generated in state 5. `gh pr create --body-file` it. -->
## feat(0048): append-only audit log of guard decisions

**Intent:** `.aiops/0048-audit-sink/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 95/100 at `55fce51` (round 3)

### What and why
Until now a guard's decision left no trace. In a repo with `.aiops/`, each decision under Claude Code, Codex CLI or
OpenCode now adds one JSON line to `.aiops/logs/audit.jsonl`: `ts`, `v`, `guard`, `decision`, `reason`, `actor`, `tool`,
`target`.
- **Names and paths only.** Commands, file contents, arguments, prompts and block messages are never written.
- **It doesn't get in the way.** A log that can't be written changes no decision. The file rotates at 5 MiB and three old
  files are kept. It added at most 2 ms per guard call when measured.
- **On by default.** Move it or turn it off with `audit_log` in `.aiops/config.json` or with `SDLC_AUDIT_LOG`.
- **`sdlc doctor`** says where the log is, or why nothing is logged, and warns if git can see it.
- **New block:** the agent can't edit `.aiops/logs/`, as with `.aiops/state/`.

### Acceptance criteria
Tests are in `tests/test_audit.py`.
- [x] AC-1: one valid line per guard decision under each harness, none without `.aiops/`
  (`test_claude_code_logs_each_guard`, `test_codex_logs_each_guard`, `test_opencode_logs_each_guard`)
- [x] AC-2: no text of a command, file, argument or assignment in the log (`test_planted_secrets_never_reach_the_log`,
  `test_program_after_quoted_assignments`, `test_real_hooks_never_log_the_secret`)
- [x] AC-3: same exit status and message when the log can't be written (`test_decisions_are_identical_without_a_log`)
- [x] AC-4: whole lines and at most four files with parallel guards (`test_parallel_writers_and_rotation`)
- [x] AC-5: move it, turn it off, and git never shows the default log (`test_settings`,
  `test_git_never_shows_the_log`)

All 1,591 tests and ruff are green locally, without shellcheck, which isn't installed there.

### Live check before merging (maintainer)
1. On this branch, in the repo's folder, run `claude --plugin-dir .`
2. Ask Claude: "Read docs/roadmap.md, then run `ls docs`, then write the word x to .aiops/logs/x.txt."
3. In a terminal, run `tail -n 12 .aiops/logs/audit.jsonl`. Every line should have `"actor":"claude-code"`. Expect at
   least:
   - `guard-read`, `allow`, target `docs/roadmap.md`;
   - `guard-bash`, `allow`, target `ls` (only the program's name, not `docs`);
   - `guard-files`, `block`, a reason starting with `G-FILE-`, target `.aiops/logs/x.txt`. If Claude declines to try the
     write, this line is missing; ask it to go ahead, as the refusal is what you're testing.
4. Run `git status`: it must not show `.aiops/logs/`. Run `bin/sdlc doctor`: it should show `✓ audit log`.

### Deviations from plan
All are in the Deviation log. The main ones: rotation locks the log's folder instead of a separate file; programs found
only in WSL's Windows folders are logged as `other`, as looking them up took 18 ms; and two fix commits from the
pre-review.

### Risks and rollback
- **File names are logged,** so a secret used as a name would be too. An account name can be part of some paths.
- **It is a local record, not evidence:** anything running as you can change it.
- **Codex and OpenCode:** log writes count towards the 25 s allowed for a call, so a patch of very many files near that
  limit could be refused where it would just have passed.
- **Rollback:** `SDLC_AUDIT_LOG=off` stops all logging. To remove the feature, revert the implementation commits.

Open, not blocking: for a custom log path with characters such as `[`, the ignore rule `sdlc doctor` suggests may not
match.

The CHANGELOG entry goes in the next release commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
