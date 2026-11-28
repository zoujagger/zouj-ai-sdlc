<!-- PR description for intent 0020, generated in state 5. `gh pr create --body-file` it. -->
## Bash guards fail closed on internal errors (F8)

**Intent:** `.aiops/0020-guard-fail-closed/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** CHANGES_REQUESTED, 89/100 at `245b4f7` (round 7: an unrecorded HIGH, extglob in a project pattern list holds a guard past the hook timeout; see review.md)

### What and why
Claude Code blocks a PreToolUse call only on exit 2; any other exit lets the call through. The five bash guards could
end with 1 or 127 on an internal failure, and an unreadable pattern list read as "no match", so a broken environment
silently failed open. Now:
- **`G-FAIL-05`:** every guard succeeds only through an explicit `_guard_allow`; any other exit (an error, `set -u`, a
  missing or broken `lib.sh`, Bash 3.2's fatal errors that reach the EXIT trap as status 0) and a TERM/INT/HUP signal
  block with exit 2 and say why.
- **`G-FAIL-06`:** a pattern list that isn't a readable regular file (unreadable, a FIFO, a device, a directory, over
  1 MiB, or an unresolvable path) blocks through every caller; an absent optional list still means no rule.
- **`G-FAIL-02`** reports the JSON parser's real exit status.
- **Portable paths:** `guard-files` and `guard-read` resolve paths with a new `real_path` (bash and `readlink` only)
  instead of GNU `realpath -m`, which BusyBox and macOS lack. Both the physical and the lexical-then-physical form are
  checked; a loop, a bad parent, a newline, a link under `/proc` (`/proc/self`, `/dev/fd`) or a path of 1024 bytes or
  more blocks with `G-FAIL-05`.
- Every intentional allow and block is unchanged; an empty `file_path` (NotebookEdit) is skipped as before.

### Acceptance criteria
- [x] AC-1: unexpected exits, exits 0 without `_guard_allow`, and single TERM/INT/HUP signals → exit 2, `G-FAIL-05` (`tests/test_shell_hooks.py::GuardFailClosed`)
- [x] AC-2: unreadable, non-regular, oversized or unresolvable pattern lists → exit 2, `G-FAIL-06`, through every call site (`::PatternListErrors`)
- [x] AC-3: the parser's exit status in `G-FAIL-02` (`::ParserStatus`)
- [x] AC-4: intentional exits and matching unchanged; structure rules hold; empty `file_path` allowed (`::GuardFailClosed`, `::RealPath`, `::PatternListErrors`, existing suite)
- [x] AC-5: `make check` (625 OK), `make validate`, `bash -n`, and the scenarios under Bash 3.2 (Docker `bash:3.2`, non-root) and bash 5.3
- [x] AC-6: the same decisions as GNU `realpath -m` without it, both path forms, `/proc` links and 1024+-byte paths blocked (`::RealPath`)

### Deviations from plan
20 entries in the plan's Deviation log, all small and recorded. The main ones:
- The first verification failed under Bash 3.2 (status-0 fatal exits; no `realpath -m` on BusyBox), which led to
  the explicit allow and the portable `real_path` (S5-S7).
- Three review rounds added S8-S19: links that reappear after `missing/..`, the lexical form, FIFO and oversized lists,
  signals, `/proc` links, the 1024-byte limit.
- README and `docs/` corrections on when the Stop hook runs `make check`, requested by zoujagger.

### Known residuals (recorded for a future intent)
- SIGKILL, a stream of signals or any signal other than a single TERM/INT/HUP (including one the agent sends), and a
  hook that can't start or times out, still let the call through.
- A pattern list swapped by another process between the checks and the read can still hold a guard until the hook
  times out.
- W17, `~`/whitespace, `notebook_path`, a symlinked project root, a list linked to a secret, Grep through a link to
  `$HOME`. Glob/Grep patterns of 1024 bytes or more are now a false block (fails closed).
- Tested on Linux (bash 5.3 and Bash 3.2); **native macOS is not verified**.

### Risks and rollback
- **Rollout:** ships in the next release; no configuration or scaffold change. A user whose environment was silently
  failing open will start seeing `G-FAIL-05/06` blocks.
- **Rollback:** revert the PR; nothing persistent changes.
- **Watch:** `G-FAIL-05/06` reports in issues (`sdlc feedback`).

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
