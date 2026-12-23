---
id: 0048
title: Append-only audit log of guard decisions
status: Approved
risk: medium
intent: ./intent.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T14:02:46Z
approved-via: prompt
approved-sha256: f4e9b5b7a16d5da7dd9c4dd613bcde7ad57af2a9890d19b9437ae98423ac1df7
---

# Spec: Append-only audit log of guard decisions

## Summary
In a repo with `.aiops/`, each guard decision (allow or block) appends one JSON line to `.aiops/logs/audit.jsonl`, under
Claude Code, Codex CLI and OpenCode. The line holds metadata only. Logging is on by default, bounded in size, and can
never change what a guard decides. This implements the `AuditSink` contract that `core/contracts.py` already defines.

## Requirements
- **R-1 What is logged.** One line per guard decision: `guard-read`, `guard-files`, `guard-tests`, `guard-bash`,
  `guard-deploy`, and the gate guard's `pre-bash` and `pre-edit`. A shell command judged by three guards gives three
  lines; a Codex or OpenCode patch gives the lines of each file it changes. A refusal the adapter makes itself (an
  unreadable payload, a tool it refuses, an internal failure) is logged as a block. Not logged: prompts, approvals,
  session start, post-edit, the stop check, and `G-FAIL-04` (the engine never started).
- **R-2 Metadata only.** Every value comes from a closed form (see API contracts). No command text, file content, tool
  argument, prompt, environment value or block message is ever passed to the writer.
- **R-3 Never in the way.** Any failure to log (no permission, full disk, a bad setting, a link in the path) is
  swallowed: the guard's exit status and output are byte for byte what they are without the log. The writer never waits
  for a lock or another process, and never opens anything but a regular file.
- **R-4 Whole lines.** A line is at most 2,048 bytes and written by one `write` on a file opened for append, so guards
  running at the same time don't mix their lines.
- **R-5 Rotation.** When the file has reached 5 MiB, the next event first renames it to `audit.jsonl.1` (`.1` → `.2`,
  `.2` → `.3`, the old `.3` dropped). So at most four files, about 20 MiB. Only one process rotates: it takes a
  non-blocking lock, and a process that doesn't get it appends without rotating. Both limits are fixed.
- **R-6 Where.** The setting `audit_log` in `.aiops/config.json` is `true` (the default), `false`, or a path; the
  environment variable `SDLC_AUDIT_LOG` is `off`, `on`, or a path, and wins over the config.
  - A path ends in `.jsonl`. A relative one starts at the repo's root.
  - From the **config**, it must be relative, stay inside the repo and not be under `.git/`. From the **environment**, it
    may be anywhere.
  - No component of the log's path below the repo's root, and never the log file itself, may be a symbolic link.
  - An invalid value logs nothing. `sdlc doctor` warns about it, and about a log it can't write.
- **R-7 Ignored by git.** The engine creates `.aiops/logs/` with a `.gitignore` holding `*`, so a repo initialized before
  this release needs no change. `sdlc init` and `setup` also add `.aiops/logs/` to the repo's `.gitignore`, `uninstall`
  removes that line again, and this repo's `.gitignore` gets it. For a custom path, ignoring it is up to the human.
- **R-8 Guarded.** The agent's edits and shell writes to `.aiops/logs/` are refused like those to `.aiops/state/`.
  Reading the log is allowed.
- **R-9 Docs.** `docs/architecture.md` (the known gap, the contracts, the module map), `docs/install.md` and the
  scaffold's `.aiops/README.md` (the setting), and `docs/roadmap.md` (the entry and its path).
- Non-functional: stdlib only, Python 3.9 or later; no new process and no `typing` or `dataclasses` import on the hook
  path; at most 5 ms added to a guard call (median, measured on the maintainer's machine).

## Acceptance criteria
- **AC-1**: Given a repo with `.aiops/`, when a guard allows or blocks a call under Claude Code, Codex CLI or OpenCode,
  then `.aiops/logs/audit.jsonl` gains one valid v1 line per guard decision; in a repo without `.aiops/`, nothing is
  written.
- **AC-2**: Given calls whose command, file content, tool arguments or environment assignments hold a secret, when the
  guards decide them, then no part of that text is in the log: only the closed forms of API contracts are.
- **AC-3**: Given a log that can't be written, when a guard decides, then its exit status and message are identical to
  those with logging off.
- **AC-4**: Given many guards writing at once past the size limit, when they finish, then every line is whole and valid,
  and at most the current file and three older ones exist.
- **AC-5**: Given the config or the environment variable, when the human sets another path or turns the log off, then
  the engine does so, refuses a config path that leaves the repo, and `git status` never shows the default log.

## Data model
No database. One local file of JSON lines, `.aiops/logs/audit.jsonl`, with up to three rotated ones [AC-1] [AC-4].
Classification: internal. File paths can contain personal data (a person's name in a file name); a path under the home
directory is written with `~`, so the account name isn't recorded [AC-2]. No migration: the files appear on the first
decision and can be deleted at any time.

**Queries**: none. Reading the log is out of scope.

## API contracts
**Event, v1** [AC-1] [AC-2]. Keys always in this order, all present; compact JSON, ASCII only.

| Field | Value |
|---|---|
| `ts` | UTC time with milliseconds, `2026-12-23T14:05:09.123Z` |
| `v` | `1` |
| `guard` | one of the seven guards of R-1, or the adapter (`codex`, `opencode`) for its own refusals |
| `decision` | `allow` or `block` |
| `reason` | for a block, the rule id and its summary from `defaults/rules`; for an allow, `null` |
| `actor` | `claude-code`, `codex` or `opencode` |
| `tool` | the tool's name as the guards see it (`Bash`, `Write`, `mcp__x__deploy`): at most 128 characters of `[A-Za-z0-9_.-]`, else `other` |
| `target` | see below, or `null` |

`target`:
- **A file tool:** the file's path, relative to the repo when inside it, with `~` for the home directory otherwise, cut at
  1,024 bytes. For Grep and Glob, the directory searched; never the pattern.
- **A shell command:** the name of its first program, after any `NAME=value` words, only if it is a shell builtin or
  keyword, or a bare name found on PATH; anything else is `other`. A mistyped or pasted secret can't pass this test.
- **An MCP tool:** `null`. Its arguments are never read for the log.

```json
{"ts":"2026-12-23T14:05:09.123Z","v":1,"guard":"pre-edit","decision":"block","reason":"G-LOCK-01 editing code before Plan Approved","actor":"claude-code","tool":"Write","target":"src/app.py"}
```
Versioning: a new field keeps `v: 1`; removing one or changing its meaning raises it. A reader skips lines it can't
parse (a full disk can cut one short).

**Settings** (R-6) [AC-5]: `audit_log` in `.aiops/config.json`; `SDLC_AUDIT_LOG`. The contract `AuditSink.record(call,
decision)` doesn't change.

## Security & data-leak flags
- ⚠️ **Secrets reaching the log** through a command, argument or message → closed forms only, checked by a test that plants
  secrets in every field (R-2). Residual: a secret used as a file *name* is written as a path (decided: accept, as paths
  were chosen for `target`).
- ⚠️ **A cloned repo's config makes a hook write elsewhere** (`"audit_log": "../../.bashrc"`, or `.aiops/logs` committed as
  a link) → config paths stay inside the repo, end in `.jsonl`, and links are refused (R-6). Only the human's own
  environment can name a path outside.
- ⚠️ **A stuck write lets a call through**, since a hook that times out doesn't block → regular files only, opened without
  waiting, no waiting on locks (R-3). Residual: a hung network file system, which would hang the guards' own reads too.
- ⚠️ **The agent edits the log** → refused by the guards (R-8). This is the one new block in this release, on a folder
  that didn't exist before. It is a deterrent: an interpreter can still write there, and the log is not evidence.
  **Maintainer to confirm.**
- ⚠️ **Personal data in shared logs** → the log is local, ignored by git, holds no user name or email, and is sent
  nowhere.

## Architecture
```mermaid
flowchart LR
    CC[claude_code.main] --> D[core.decide]
    CX[codex adapter] --> D
    OC[opencode adapter] --> D
    CC -. sdlc hook .-> G[gate guard]
    CX --> G
    OC --> G
    D --> S[audit.FileAuditSink.record]
    G --> S
    S --> R{5 MiB?} -->|rotate, append| L[(.aiops/logs/audit.jsonl)]
```
- **One new module, `lib/sdlc_engine/audit.py`,** outside `core/`, whose modules never read the environment.
  It holds the settings, the closed forms, the writer and the rotation. A sink is made with the repo's root and the
  actor, so `record(call, decision)` keeps the contract's signature.
- **Recorded where a decision becomes an exit status**, after it is final: `claude_code.main` for the five core guards,
  `cli_hooks.dispatch` for the gate guard, and `codex.py`'s shared helpers (`_core`, `_gate`), which OpenCode reuses,
  with each adapter's own refusals recorded in its main function. `core.decide` stays pure.
- **The gate guard returns a message, not a `Decision`.** Only its rule id (`BLOCKED [G-…]`) is taken from it; the text
  is dropped.
- **Alternatives.** The roadmap's `.git/aiops-audit.jsonl` needs no ignore rule, but it is hidden and is a file inside
  git's own folder; the maintainer chose `.aiops/logs/`. Python's `logging` handlers rotate, but not safely with several
  processes, and importing them slows every hook. Logging inside `core.decide` would miss the gate guard and break the
  core's rule of no side effects.
- No ADR: the format is versioned, and the log can be removed without touching a decision.

## Rollout & rollback
On by default from the release that ships it, in repos with `.aiops/`; no migration. To turn it off, set
`"audit_log": false` in `.aiops/config.json`, or `SDLC_AUDIT_LOG=off`. Rollback: revert the implementation commits;
leftover files in `.aiops/logs/` stay ignored by git and can be deleted.

## Open questions
None.
