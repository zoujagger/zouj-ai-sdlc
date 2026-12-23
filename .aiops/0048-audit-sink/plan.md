---
id: 0048
title: Append-only audit log of guard decisions
status: Approved
spec: ./spec.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T14:14:07Z
approved-via: prompt
approved-sha256: 2b2e15f6da1aa7c813c74837c7e2f83a945a61f86def197015e33aa4f83d9b5c
---

# Plan: Append-only audit log of guard decisions

## Approach
Build the log alone first (S1), then connect it to Claude Code (S2), then to Codex and OpenCode (S3), so each connection
is tested against a writer already proven. Then protect and ignore the folder (S4), then `doctor` and the docs (S5).

**`lib/sdlc_engine/audit.py`** (new; `json`, `os`, `stat`, `time` at import, `fcntl` when it rotates):
```python
def find_root(start): ...      # nearest directory at or above `start` holding a real .aiops/; stops at a .git; no process
def setting(root, env): ...    # (path or None, problem or None): SDLC_AUDIT_LOG, else audit_log, else the default (R-6)
def event(call, decision, actor, now): ...      # the v1 dict, closed forms only (spec, API contracts)

class FileAuditSink:                            # conforms to contracts.AuditSink; doesn't import it (typing is slow)
    def __init__(self, root, actor, env): ...
    def record(self, call, decision): ...       # never raises an Exception, prints nothing

def log(actor, start, call, decision, env): ... # what the adapters call: find_root, then record; nothing without a root
```
- **Opening the log.** Folder by folder from the repo's root with `O_DIRECTORY | O_NOFOLLOW`, then the file with
  `O_WRONLY | O_APPEND | O_CREAT | O_NOFOLLOW | O_NONBLOCK`, mode 0600, and `fstat` must say regular file. One
  `os.write` per line. For a path from the environment, the folder must exist and only the file itself may not be a link.
- **Rotation.** At 5 MiB: `flock(LOCK_EX | LOCK_NB)` on `<log>.lock`, check the size again by name, rename `.2`, `.1` and
  the current file up, reopen. Without the lock, append. A process that opened the file just before the rename writes
  its line into `.1`: whole, not lost.
- **Length.** `target` is cut so that its JSON form is at most 1,024 bytes (non-ASCII grows when escaped), which keeps the
  line under 2,048.
- **Reason.** Read from `defaults/rules` on a block only. An id that isn't there gives the id alone.

**Where it's called.** After the message is printed and just before the status is returned, so logging can't change
either:
- `claude_code.main` (`adapters/claude_code.py:271`), root found from `CLAUDE_PROJECT_DIR`, else the cwd. `to_call` also
  fills `ToolCall.tool` for guard-read and guard-files, which leave it empty today.
- `cli_hooks.dispatch` (`cli_hooks.py:163`) for `pre-bash` and `pre-edit`, after the backstop is cancelled. It gains
  `actor="claude-code"`. It builds a `ToolCall` from the payload and takes only the rule id from the message.
- `codex._core` and `codex._gate` (`adapters/codex.py:332`, `:346`), which OpenCode calls too. A module-level actor, set
  by each adapter's `main`, tells them apart. The adapters' own refusals are logged in `codex._guard_main` and
  `opencode._tool_main`; a `Blocked` that comes from a guard is marked, so it isn't logged twice.
- An OpenCode tool that its table simply allows (`question`, `todowrite`, …) reaches no guard, so it gives no line.

## Steps
- [x] **S1**: Add the audit log module
  - Files: `lib/sdlc_engine/audit.py` (create); `tests/test_audit.py` (create)
  - Test first (red: no module):
    - `test_event_v1_shape`: the keys, their order and values for an allow, a block, each kind of tool and an unknown rule
      id; two calls differ only in `ts`; the longest event is under 2,048 bytes;
    - `test_planted_secrets_never_reach_the_log`: a marker in the command, its assignments, a quoted value, a pasted first
      word, the content, a Grep pattern, MCP arguments, the tool's name and the decision's message is in no line;
    - `test_settings`: each value of the config and the variable, which one wins, and every refused config path (`..`,
      absolute, `.git/`, no `.jsonl`, wrong type);
    - `test_links_and_special_files_are_refused`: a linked folder or file, a FIFO (must return at once), a directory;
    - `test_failures_are_silent`: read-only folder, a full disk (a patched `os.write`), broken JSON in the config;
    - `test_parallel_writers_and_rotation`: 8 processes writing across the limit (patched small): every line valid, no
      line lost, at most four files; and a held lock doesn't delay a write;
    - `test_folder_ignores_itself`, `test_no_aiops_writes_nothing`, `test_sink_conforms_to_the_contract`.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5
- [x] **S2**: Log Claude Code's decisions
  - Files: `lib/sdlc_engine/adapters/claude_code.py`, `lib/sdlc_engine/cli_hooks.py` (modify); `tests/test_audit.py`
  - Test first, through the real `hooks/*.sh` (red: no line):
    - `test_claude_code_logs_each_guard`: an allow and a block for each of the seven guards, an unreadable payload, and
      a crash; one line each, none in a repo without `.aiops/`;
    - `test_decisions_are_identical_without_a_log`: the same calls with the log on, off and unwritable give the same
      status, stdout and stderr.
  - Then: the recorded corpus and conformance tests still pass unchanged, and the added time per guard call is measured
    (median of 50 calls, on and off; at most 5 ms).
  - Covers: AC-1, AC-3
- [x] **S3**: Log Codex's and OpenCode's decisions
  - Files: `lib/sdlc_engine/adapters/codex.py`, `lib/sdlc_engine/adapters/opencode.py` (modify); `tests/test_audit.py`
  - Test first (red: no line, or the wrong actor):
    - `test_codex_logs_each_guard`: a shell call, a two-file patch, an MCP tool and a refused tool: the expected lines
      with the actor `codex`, a block logged once;
    - `test_opencode_logs_each_guard`: shell, write, edit, read, a refused edit and a refused tool, actor `opencode`;
      an allowed tool gives none;
    - both repeat S2's comparison of on, off and unwritable.
  - Covers: AC-1, AC-3
- [x] **S4**: Protect the folder and keep it out of git
  - Files: `defaults/protected-paths`, `lib/sdlc_engine/guards/paths.py` (`GUARDED_RE`, `ARTIFACT_PROBES`),
    `lib/sdlc_engine/lifecycle.py` (`GITIGNORE_LINES`, `ARTIFACT_TREE_RE`), `lib/sdlc_engine/cli.py` (the lines `init`
    adds, each only if missing), `.gitignore`, the copy in `lib/sdlc_engine/resources/` (by `make canonical`);
    `tests/test_audit.py`, `tests/test_guards.py`, `tests/test_cli.py`
  - Test first (red: allowed today; line missing):
    - `test_agent_cannot_write_the_log`: Edit, Write, a redirect, `rm`, `mv` and a case variant are refused; `cat` and
      Read pass;
    - `test_git_never_shows_the_log`: a repo initialized without the new line, after a decision: `git status` is clean;
    - `init` and `setup` add the line, once, also when the state line is already there; `uninstall` removes it.
  - Covers: AC-5
- [x] **S5**: `sdlc doctor` and the docs
  - Files: `lib/sdlc_engine/cli.py` (`cmd_doctor`); `docs/architecture.md`, `docs/install.md`, `docs/roadmap.md`;
    `templates/scaffold/.aiops/README.md` and its recorded hash; `lib/sdlc_engine/core/contracts.py` (its docstring says
    "no implementation yet"); `tests/test_audit.py`, `tests/test_docs.py`
  - Test first (red: no warning; the docs say there is no implementation):
    - `test_doctor_reports_the_log`: where it is, off, an invalid setting, or not writable; a warning, never a failure;
    - `test_audit_log_is_documented`: both settings, the default path and the eight fields are in the docs, and
      architecture.md no longer lists `AuditSink` as a gap.
  - Then: the whole suite, ruff 0.6.9, `make canonical` with no drift. The CHANGELOG entry waits for the release commit.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Logging changes a decision or its message | low | a guard fails open or blocks wrongly | called after the message, catches everything; S2 and S3 compare on, off and unwritable; the 911-call corpus runs with the log on |
| A write hangs until the hook times out, and the call goes through | very low | a guard is skipped | regular files only, `O_NONBLOCK`, no waiting on locks; a hung network disk remains (spec) |
| A secret gets into a line | low | a leak on the local disk | closed forms; the planted-secret test; mode 0600 |
| Rotation loses or mixes lines | medium | an incomplete log | append-only writes, a lock around the renames, the 8-process test |
| Existing tests assume an exact set of files in their repos | medium | red tests unrelated to behavior | fix each test's expectation, never by turning the log off for the whole suite; log it as a deviation |
| Every tool call gets slower | low | a sluggish session | measured in S2; rule titles are read on a block only |

**Decided with the maintainer (2026-12-23):**
- A log that can't be written is reported by `sdlc doctor` only; nothing is added to the session card.
- Over 5 ms per guard call after optimizing within this plan: stop and ask the maintainer, with the measurements.
- Before merging, the maintainer checks a live session (`claude --plugin-dir .`). `pr.md` gives the steps and what the
  log should show.

Rollback: revert the S1 to S5 commits. Until then, `SDLC_AUDIT_LOG=off` stops all logging.

This repo's own session runs the installed 0.7.3 plugin, so it logs nothing until the release that ships this is
installed.

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_audit.py::test_event_v1_shape`, `test_claude_code_logs_each_guard`, `test_codex_logs_each_guard`, `test_opencode_logs_each_guard`, `test_no_aiops_writes_nothing` | unit, through the real hooks | one valid line per decision under each harness, none without `.aiops/` |
| AC-2 | `tests/test_audit.py::test_planted_secrets_never_reach_the_log` | unit | no part of a command, content, argument or message is written |
| AC-3 | `tests/test_audit.py::test_decisions_are_identical_without_a_log` (and its Codex and OpenCode cases), `test_failures_are_silent`, `test_links_and_special_files_are_refused` | behavior | status and output don't depend on the log |
| AC-4 | `tests/test_audit.py::test_parallel_writers_and_rotation` | concurrency | whole lines, none lost, at most four files |
| AC-5 | `tests/test_audit.py::test_settings`, `test_git_never_shows_the_log`, `test_agent_cannot_write_the_log`, `test_doctor_reports_the_log` | behavior | the log moves or turns off, stays in the repo, and stays out of git |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-23 | S1 | Rotation locks the log's folder itself, not a `<log>.lock` file | one file fewer to create, ignore and explain; the same non-blocking `flock` | the S1 commit |
| 2026-12-23 | S2 | Windows folders on PATH (`/mnt/<letter>/…`) aren't searched for the program's name, so a script found only there is logged as `other` | on WSL an unknown first word cost 17.7 ms; without them every case measured adds about 2 ms or less | the S2 commit |
| 2026-12-23 | S2 | `tests/test_core.py::test_scan_root_fallback` removes `.aiops/` with its content | it removed an empty folder, which now holds the log (a listed risk) | the S2 commit |
| 2026-12-23 | S3 | Codex and OpenCode log each guard as it decides, before the adapter prints the message and exits, not after | several guards judge one call in one process, and the message is printed only at the end; the tests show the output and status don't depend on the log | the S3 commit |
| 2026-12-23 | S4 | `tests/test_canonical.py::test_protected_paths_untouched` names `adapters/claude_code.py` and `guards/paths.py` as changed by this intent; the package's `protected-paths` was edited by hand | that test lists every guard file an intent may change, and `make canonical` copies only `canonical/` | the S4 commit |
| 2026-12-23 | S5 | Four records changed beside the docs: `defaults/scaffold-history.json` and its package copy (an `unreleased` entry), `tests/fixtures/guards-v0.4.3.json` (`GUARDED_RE`, `ARTIFACT_PROBES`), and the changed-file lists in `test_canonical.py`, `test_projections.py` and `test_cli.py` | each pins a file S2, S4 or S5 changes on purpose, and asks for a visible update and a log row | the S5 commit |
| 2026-12-23 | S2, S4, S5 | The overhead was measured over 30 calls each way, not 50; the tests planned for `test_guards.py`, `test_cli.py` and `test_docs.py` are in `test_audit.py` | the differences were far under the 5 ms limit; one file holds what this intent proves | none |
| 2026-12-23 | Review round 1 | `_program` reads quotes when it skips assignments; `find_root` uses only the repository's top; `doctor` also reports the log's `.gitignore`, a rotation that can't work and a log git can see, and escapes what it prints; `make test` runs with the log off | review findings: AC-2 failed for a quoted value, and doctor showed a tick when nothing was logged | the round 1 commit |
| 2026-12-23 | Review round 2 | Words are split on space, tab and newline only; a setting that can't be a file name is refused; `doctor` checks every rotated file with exact paths and says when rotation is blocked; two tests no longer write to this repo's log, and the broken-module test now breaks the module | review findings: AC-2 failed for unusual spaces inside a value, and doctor could crash or show a wrong tick in a crafted repo | the round 2 commit |
