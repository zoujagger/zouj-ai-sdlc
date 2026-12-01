---
id: 0022
title: "Hook governance core: ports and adapters, read and file guards"
status: Approved
owner: zoujagger
initiator: zoujagger
source: request to consolidate the runtime hook governance and path resolution into the Python engine with a ports-and-adapters design, reducing hooks/guard-*.sh to fail-closed adapters, 2026-12-01
created: 2026-12-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-01T08:18:17Z
approved-via: cli
approved-sha256: 30502c63970cd3c2fd748b9a03a7c19382b4e6204aa7cc193bad7753ace9ba0c
---

# Intent: Hook governance core: ports and adapters, read and file guards

<!-- State 1 BRAINSTORMING. Written from a clarification interview (2026-12-01). Scope check: the full request covers
     five guards, a new core and multi-agent preparation; zoujagger chose a split into three intents run one after
     another (this is the first). Decisions taken in the interview: python3 becomes required and its absence fails
     closed; the multi-agent part here is the port only; hooks.json keeps its guard entries, each a thin adapter.
     approved-* fields are stamped by the human approval; agents never write them. -->

## Problem
The security rules live in two languages. `hooks/guard-*.sh` and `hooks/lib.sh` (~860 lines of bash) hold the
secret-path, protected-path, toolchain, test-lock and deploy rules and their own path resolution (`real_path`,
`lexical_path`, list reading and glob matching), while `lib/sdlc_engine/` (`guards.py`, `secret_scan.py`) holds the
gate rules and a second reading of the same pattern lists. Evidence:

- **Two implementations drift.** Intent 0020 needed 48 steps and nine review rounds to make the bash guards fail
  closed, largely on bash-specific hazards: Bash 3.2 reporting fatal errors as status 0, no `realpath -m` on BusyBox
  and macOS, super-linear substitutions in loops, extglob patterns. Each fix had to keep bash and Python in step.
- **Known residuals are bash-shaped** (0020 spec): pattern-list matching that can take 43-52 s on a 1 MiB list, a
  quadratic tokenizer in `guard-bash`'s scan, and case-sensitive matching on case-insensitive filesystems.
- **The rules are tied to Claude Code's payload.** Each guard parses Claude Code's hook JSON (`tool_name`,
  `tool_input.file_path`, …) itself, so supporting another coding agent would mean another copy of every rule.
- **Python is already on the hot path:** every Bash call runs `engine.sh pre-bash`, and importing the engine takes
  about 70 ms here against about 150 ms for `guard-read.sh` on the same Read.

## Desired outcome
- **One harness-neutral core decides.** The engine exposes a port that takes a normalized tool call (an action kind,
  its paths or command, the working directory) and returns allow or block with a rule id, the reason and the
  procedure. The core imports nothing shaped like a Claude Code payload; a Claude Code adapter does the translation.
- **The read and file guards run on the core.** Everything `guard-read.sh` and `guard-files.sh` decide today (secret
  paths, credential-looking content, protected paths, toolchain and plugin paths, path resolution of both the
  physical and the lexical form) is decided in Python, and both scripts become minimal fail-closed adapters that
  pass the hook input to the engine.
- **Same decisions, same messages.** Every call the two guards allow or block today gets the same verdict and rule id
  after the change, proven by the existing shell-hook tests running unchanged against the adapters.
- **Fail closed holds.** A guard that can't run the engine (python3 missing or broken, a crash, a timeout signal)
  blocks with a rule id and procedure, as 0020 required; python3 ≥ 3.9 is now required for Read, Grep, Glob and
  Edit/Write calls too.
- **No new latency.** A Read or Edit call costs no more time through the adapter than through today's guard.

## Users & systems affected
- **Users:** everyone with the plugin enabled (the read and file guards run in every repo, `.aiops/` or not);
  maintainers who add or change a security rule; later, users of other coding agents (intent 0024).
- **Systems:** `hooks/guard-read.sh`, `hooks/guard-files.sh`, `hooks/lib.sh`, `lib/sdlc_engine/guards.py` and
  `secret_scan.py` (plus any new core modules), `bin/sdlc`'s hook dispatcher, `defaults/rules*`,
  `tests/test_shell_hooks.py`, `docs/architecture.md`.

## Constraints
- **Stdlib only, Python ≥ 3.9** (CLAUDE.md rule 3). The adapters run the engine as `engine.sh` does: a fixed
  `/usr/bin/python3` when present, `-I`.
- **Test-first** (CLAUDE.md rule 2): parity tests exist and pass against today's scripts before any rule moves.
- **Safety guards stay always on** in repos without `.aiops/`; the SDLC gates stay dormant there.
- **No weaker decision:** a moved rule may block more (a union with today's reading), never less.
- **`hooks.json` keeps its guard entries;** each `guard-*.sh` stays as a thin adapter, so hook ids and the test
  harness are unchanged.
- **Every block states the reason and the procedure,** and keeps its rule id and `sdlc why` entry.

## Out of scope
- **Next intent (0023):** moving `guard-bash.sh`, `guard-deploy.sh` and `guard-tests.sh` onto the core, and
  removing what is left of `lib.sh`.
- **Next intent (0024):** an adapter for a second coding agent.
- A shell fallback for when python3 is missing (declined: it would keep two copies of the rules).
- Collapsing `hooks.json` to one engine entry per event.
- 0020's other residuals (signals, SIGKILL, the quadratic `guard-bash` scan) unless the move fixes them on the way;
  intent 0006's shell-parse residuals.

## Open questions
- [ ] **The core's module layout:** proposed `lib/sdlc_engine/core/` (the port, the decision type, the rules) and
  `lib/sdlc_engine/adapters/claude_code.py`, with `guards.py` keeping the gate rules and calling the core; decided
  in the spec. (zoujagger)
- [ ] **The 1 MiB pattern-list timing residual:** fix it here (bounded matching in Python) or keep it as a residual
  with its numbers re-measured. Proposed: fix it, since Python matching replaces the bash loop anyway. (zoujagger)
