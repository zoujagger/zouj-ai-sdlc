<!-- PR description for intent 0020, generated in state 5. `gh pr create --body-file` it. -->
## Bash guards fail closed on internal errors (F8)

**Intent:** `.aiops/0020-guard-fail-closed/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 90/100 at `cc655b4` (round 9; rounds 1-3 and 5-8 requested changes, all addressed)

### What and why
Claude Code blocks a PreToolUse call only on exit 2; any other exit lets the call through. The five bash guards could
end with 1 or 127 on an internal failure, and an unreadable pattern list read as "no match", so a broken environment
silently failed open. Now:
- **`G-FAIL-05`:** a guard succeeds only through an explicit `_guard_allow`. These all block with exit 2 and say why:
  - any other exit (an error, `set -u`, a missing or broken `lib.sh`, Bash 3.2's fatal errors reported as status 0);
  - an exit 2 that no block printed;
  - a TERM, INT or HUP signal;
  - a path that can't be resolved;
  - an input too long to check (a path over 4096 bytes, a link walk over 8192, a command over 64 KB in
    `guard-deploy`).
- **`G-FAIL-06`:** a pattern list that can't be used blocks through every caller: unreadable, not a regular file,
  over 1 MiB, holding an extglob operator or a pattern with more than two `*`, or the plugin's own list missing. An
  absent project list still means no rule.
- **`G-FAIL-03`:** the secret-read scan also blocks on a `secret-paths` list it can't use.
- **`G-FAIL-02`:** reports the JSON parser's real exit status.
- **Portable paths:** `guard-files` and `guard-read` resolve paths with a new `real_path` (bash and `readlink` only)
  instead of GNU `realpath -m`, which BusyBox and macOS lack.
  - Both the physical and the lexical-then-physical form are checked.
  - These block: a loop, a bad parent, a newline, a link under `/proc`, or a resolved path of 1024 bytes or more.
- **The `/fix` test lock:** it now also sees `..`, `./`, `//`, a repo symlink (`guard-tests`), stuck redirections
  and quotes inside a word.
  - Each test-paths list is read once per run.
  - A command's tokens are matched in-process, linear on Bash 3.2 too.
- **Messages:** list-match and tool blocks echo at most 200 bytes of a path or command.
- Every intentional allow and block is unchanged; an empty `file_path` (NotebookEdit) is skipped as before.

### Acceptance criteria
- [x] AC-1: unexpected exits, unflagged exits 2, exits 0 without `_guard_allow`, and single signals → `G-FAIL-05` (`tests/test_shell_hooks.py::GuardFailClosed`, `::MessagesAndScan`)
- [x] AC-2: unusable pattern lists → `G-FAIL-06` through every caller; the scan's lists → `G-FAIL-03`; the test lock's forms (`::PatternListErrors`, `::TestLockForms`, `::SecretScanLists`)
- [x] AC-3: the parser's exit status in `G-FAIL-02` (`::ParserStatus`)
- [x] AC-4: intentional exits and matching unchanged; structure rules hold; empty `file_path` allowed (`::GuardFailClosed`, `::RealPath`, `::PatternListErrors`, the existing suite)
- [x] AC-5: `make check` (662 OK, 3 skipped), `make validate`, `bash -n`, and 117 tests under Bash 3.2 (Docker `bash:3.2`, uid 65534) and bash 5.3
- [x] AC-6: GNU `realpath -m`'s decisions without it, both path forms, `/proc` links, `readlink` failures and long paths blocked (`::RealPath`)

### Deviations from plan
38 entries in the plan's Deviation log. The main ones:
- **The first verification failed under Bash 3.2:** status-0 fatal exits, and no `realpath -m` on BusyBox. That led
  to the explicit allow and the portable `real_path` (S5-S7).
- **Eight review rounds added S8-S48:**
  - reappearing links and the lexical form;
  - non-regular, oversized, extglob and over-starred lists;
  - signals, `/proc` links, the length bounds and the link-walk budget;
  - the missing shipped list, the test lock's forms, the unflagged exit 2;
  - the credential and secret scans' own failures;
  - the deploy bound.
- **S48's Bash 3.2 run found two super-linear constructs** in the test-lock loop: a bracket-pattern substitution
  and a here-string per token. a5ceab6 fixed them outside the Steps (logged).
- **README and `docs/` corrections** on when the Stop hook runs `make check`, requested by zoujagger.

### Known residuals (recorded in the spec; for a future intent)
- **Signals and hook failures:** SIGKILL, a stream of signals, any other signal, and a hook that can't start or times
  out still let the call through.
- **Pattern lists:**
  - a list swapped by another process between the checks and the read can hold a guard until the hook times out;
  - a 1 MiB project list of legal two-star patterns against a ~4 KB raw path takes 43-52 s in guard-read (39 s
    before). That's under a 60 s timeout here, but close (review round 9 MEDIUM). Fix in the follow-up: one bounded
    read per run and a cap on matching work.
- **(i):** `guard-bash`'s secret-read scan tokenizer is quadratic, so a command of about 100 KB or more outlives a
  60 s timeout. `guard-deploy` is now bounded at 64 KB; `guard-bash` is not.
- **(j):** under the test lock, a shell write through a repo symlink to `tests/` isn't refused by `guard-bash`.
- **Earlier items:** W17, (c)-(h), and case-sensitive matching on a case-insensitive filesystem.
- **Platforms:** tested on Linux (bash 5.3 and Bash 3.2); **native macOS is not verified**.

### Risks and rollback
- **Rollout:** ships in the next release; no configuration or scaffold change. A user whose environment was silently
  failing open will start seeing `G-FAIL-03/05/06` blocks.
- **Rollback:** revert the PR; nothing persistent changes.
- **Watch:** `G-FAIL-03/05/06` reports in issues (`sdlc feedback`). Also false blocks from the 64 KB deploy bound or
  the two-star cap.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
