# ADR 0004: The human-only text checks run in every repo

- Status: Accepted
- Date: 2026-12-07
- Deciders: zoujagger (intent 0026 spec gate)

## Context
The SDLC gates stay dormant in a repo without `.aiops/`, so the plugin can be installed user-wide (CLAUDE.md rule 3).
Until 0.4.1 the exceptions were the safety guards (secrets, force-push, deploys, the toolchain, the installed plugin),
G-GATE-07's hook-feeding forms (0007 r7/r8) and the typed `/zouj-ai-sdlc:setup <profile>` (ADR 0003).

The 0005 review found that the other human-only checks don't run from such a repo: a session started in an
unrelated repo can run `cd <initialized repo> && unset CLAUDECODE; sdlc close 0025`, `sdlc unlock` or a commit with an
`AIOps-Approval:` trailer, all refused from inside the initialized repo (`guards._check_bash`, `guards.py:1177`). These
checks read only the command text and need no `.aiops/` state: what they protect is in another repo, so where the
session started says nothing about the risk.

## Decision
The human-only text checks, `G-GATE-06` (approval-trailer commits), `G-ENV-02` (changing or clearing `CLAUDECODE` /
`CLAUDE_CODE_CHILD_SESSION`, `env -i`) and `G-GATE-07` (`approve`, `close`, `unlock`, `hook`, `legacy-approvals`, a real
`uninstall`, the plugin's `hooks/engine.sh`, and their dynamic forms) run in every repo, on the command text, before
the initialized check and before any other parsing. They keep their ids and messages; their registry stage becomes
`every-repo`.

The boundary is then: **what stays dormant without `.aiops/` is what reads the repo's own SDLC state** (artifacts,
the lock, protected paths, the test lock, merges to main). Anything that protects the human's control of a gate, wherever
that gate is, and anything that protects secrets or the toolchain, is always on.

## Consequences
- An unrelated project whose own tool is called `sdlc` can't have the agent run `sdlc close|unlock|approve` through it,
  and an agent-run `env -i …` (a hermetic build) is refused there; the human runs it. Gate rules can't be allowed
  (ADR 0002).
- `G-GATE-06`'s `git commit -F <file>` form stays a gate (it reads a file); only the text forms move.
- The typed setup command and the agent's `sdlc init|setup` in the session's repo are unchanged.
- Hard to reverse: users with the plugin installed user-wide come to rely on it, and removing a check later reopens a
  route silently. Narrowing one (for example `G-ENV-02` to the marker forms in unrelated repos) needs its own ADR.
