---
id: 0048
title: Append-only audit log of guard decisions
status: Approved
owner: zoujagger
initiator: zoujagger
source: maintainer request and clarification answers (2026-12-23), for 0.7.x
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T13:50:11Z
approved-via: prompt
approved-sha256: aedf4a93c1a54c6858a9644e2ee77bb2b254465a9f821d098196ca56857f11cf
---

# Intent: Append-only audit log of guard decisions

## Problem
- **Guard decisions leave no trace.** A block is shown once in the session and an allow isn't shown at all. Afterwards
  nobody can tell which rule blocked a call, how often, or whether a guard ran.
- **The contract exists, the log doesn't.** `AuditSink` has been in `core/contracts.py` as a contract with no
  implementation, `docs/architecture.md` lists that as a known gap, and `docs/roadmap.md` plans it for 0.7.x.

## Desired outcome
- In a repo with `.aiops/`, every guard decision, allow or block, appends one JSON line to `.aiops/logs/audit.jsonl`
  with the v1 fields `ts`, `v`, `guard`, `decision`, `reason`, `actor`, `tool` and `target`. This holds under Claude
  Code, Codex CLI and OpenCode.
- The log never holds file contents, prompts, command text or secrets. `reason` is the rule id and its fixed title,
  `target` is a file path or, for a shell command, only the program's name, and `actor` is the harness.
- Logging never changes a decision: with a log that can't be written, every guard allows and blocks as it does today,
  with the same message.
- The log stays bounded by itself: past a set size it rotates, and only a fixed number of old files is kept.
- The human can move the log or turn it off, by configuration or an environment variable. Git ignores the default
  location, also in repos initialized before this release.

## Users & systems affected
- Users: maintainers and teams who want to see what the guards did; anyone investigating a block.
- Systems: the guard entry points of the three harness adapters and the gate guard (`sdlc hook pre-bash`, `pre-edit`),
  `.aiops/config.json`, the `.gitignore` rules that `sdlc init` and `setup` write, and the docs above.

## Constraints
- No breaking change: same decisions, messages, exit statuses and hook wiring; no migration step after an upgrade.
- On by default where `.aiops/` exists. In a repo without it, nothing is written and no folder is created.
- Stdlib only, Python 3.9 or later. Hooks run on every tool call, so logging must add no noticeable delay and must
  never wait on another process.
- Deterministic: the same call and decision give the same line, except for `ts`.
- Several guards can run at the same time, so their lines must not mix.
- `.aiops/logs/audit.jsonl` replaces the roadmap's `.git/aiops-audit.jsonl`; the roadmap entry is updated.

## Out of scope
- A command to read or query the log (the roadmap's proposed `sdlc audit`), and metrics built on it: later intents.
- Sending events anywhere: the log is local.
- Proof against tampering. The log is a diagnostic record on the developer's machine, not evidence; the guarantee stays
  the CI audit and, under `team`, the pull request review.
- Events other than guard decisions: approvals, prompts, session start, formatting and the stop check.
- Blocks made when the Python engine can't start at all (`G-FAIL-04`): nothing is running that could log them.

## Open questions
None.
