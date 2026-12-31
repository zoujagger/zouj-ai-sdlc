---
id: 0056
title: Close the prompt alias and what 0055 left for before the release
status: Approved
owner: zoujagger
initiator: zoujagger
source: "0055 review.md, Security findings 1, 2 and 4, and its wrong sentence on CI; the human set the scope on 2026-12-30 and 2026-12-31"
created: 2026-12-31
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T23:29:57Z
approved-via: prompt
approved-sha256: 492d7aab811f6bea9c31202eded8e0292e10805f8880346a4247a095a2933afb
---

# Intent: Close the prompt alias and what 0055 left for before the release

<!-- State 1 BRAINSTORMING. No interview was held: the scope is the human's answers of 2026-12-30 and 2026-12-31 and the
     0055 review. Unknowns go in Open questions, never invented. approved-* fields are stamped by the human approval;
     agents never write them. Scope: 3 to 5 outcomes. -->

## Problem
0055 refused the hidden forms of the human-only commands. Its review found an older, simpler way to open a gate, and
three smaller faults. All four are on `main` (654f5a2); the first three are in 0.7.4 too.

Evidence, 2026-12-31: each command text was given to the gate guard (`check_bash`) in an empty repo, and none was
executed.

1. **`sdlc prompt` can open a gate.** `cli.main` accepts each hook event as a command of its own (`pre-edit`, `pre-bash`,
   `prompt`, `session-start`, `post-edit`), so `sdlc prompt` does what `sdlc hook prompt` does. The guard refuses the
   second and allows the first. The prompt event checks no agent marker, so a made-up approval phrase piped into it would
   open a gate under `solo`, in any harness. The guard's decision was run; the rest was read from the code.
2. **A hidden `sdlc` with an unreadable subcommand passes.** `sdlc $x 0001 plan` is refused, but these pass:
   - after a redirect: `x=approve; sdlc 2>/dev/null $x 0001 plan`, and the same with `$(echo approve)`
   - in backquotes, a here-string or a variable: ``echo `sdlc $x 0001 plan` ``, `c='sdlc $x 0001 plan'; $c`
   - with `sdlc` itself split by a line continuation
3. **Some printed commands are wrong.** `lifecycle.human_command`, setup's profile step (`setup.steps_for_human`) and
   `approvals.approve_command` still build a path to `bin/sdlc`. They serve `sdlc where`, the `Your terminal:` line of
   `sdlc status`, and setup's replies; `approve_command` has no caller but a test.
   - For an engine in a directory of its own, a manifest the agent planted beside it makes them name a `bin/sdlc` that
     the agent can write too.
   - With nothing planted, they name the package's own `resources/bin/sdlc`, which finds no engine: run from a copy of
     the package, it stopped with `ModuleNotFoundError`. By the code, every pip, uv or pipx install gets that path.
4. **Two review records are wrong.** 0054's says "macOS and Python 3.9 run only in CI", and 0055's "macOS and the other
   Python versions run in CI". CI runs Ubuntu with Python 3.12 only (`.github/workflows/ci.yml`).

## Desired outcome
- `sdlc prompt` and the four other aliases run no hook event: each is an unknown command, and only `sdlc hook <event>`
  runs one. The guard also refuses the agent's `sdlc prompt`, so an older installed `sdlc` can't be used for it. The hooks
  of all three harnesses work as before.
- When `sdlc` is hidden in one of the ways 0055 reads, a variable or a substitution as its subcommand is refused, as
  plain `sdlc $x` is.
- Every command the engine prints for the human's terminal names nothing the agent could have written beside the engine,
  and works when pasted, from a checkout, the plugin or an installed package.
- Everything refused today stays refused, and ordinary scripts pass as today: `S=$(command -v sdlc)` on one line and
  `$S status` on the next, or `sdlc 2>/dev/null status $x`.
- The documentation says what was closed and what stays open, and the two review records say what CI really runs.

## Users & systems affected
- Users: developers whose agent runs shell commands under any of the three harnesses, above all under `solo`; anyone who
  pastes a command that `sdlc where`, `sdlc status` or setup prints.
- Systems: `cli.py`, `guards/human_only.py`, `lifecycle.py`, `setup.py` and `approvals.py` in `lib/sdlc_engine/`, their
  tests, the G-GATE-07 rule text, `README.md`, `docs/`, `CHANGELOG.md`, and the two `review.md` files.

## Constraints
- **Nothing shipped calls an alias.** In all 24 tagged releases, `hooks/engine.sh` runs `sdlc hook <event>`, and the Codex
  and OpenCode launchers of 0.7.0 and 0.7.4 run their adapters, not the CLI. Only a test expects the aliases to work (`tests/test_cli.py`,
  `test_canonical_dispatch_and_legacy_aliases`), and it changes with them.
- **The removal is already announced:** since 0.7.0, `sdlc --help`, the README and the roadmap say the aliases go in
  0.8.0. It ships in the next release, whatever its number.
- A user's own script that calls an alias stops working. The error is the usual one for an unknown command, which prints
  the help with `hook <event>` in it.
- The prompt event gets no agent-marker check: Claude Code sets the markers for real hooks too (`docs/architecture.md`).
- Reuse 0055's `engine_record.engine_command` for the printed commands, and 0054's recogniser for the hidden forms. The
  line `sdlc where` prints gets longer from a checkout or the plugin, as 0055 accepted for `bind`; the docs that show the
  short form are updated.
- No existing refusal gets weaker, and 0054's and 0055's decisions stay except for the gaps closed here. The 911-decision
  guard corpus replays unchanged, or each stricter decision is logged in the plan.
- In the two review records, only the wrong sentence changes. No gate or audit depends on it: a review has no approval
  hash, and the check for a stale review ignores `.aiops/`.
- Test-first; engine code stays stdlib-only; the check stays linear up to the 65,536-byte command cap; launchers written
  by 0.7.x keep working.
- It lands before the next release and before F3 to F6, and its spec fits in 3 to 5 acceptance criteria.
- Risk, proposed for the spec: `high`. It changes the check that keeps the agent from approving its own gate, and a
  mistake there opens a gate or blocks ordinary commands in every repo.

## Out of scope
- CI on Python 3.9 and macOS: a separate small intent, not decided yet.
- Scripts and interpreters that run the command, and an agent marker for Codex.
- The other forms in "Left open by 0055": `xargs` with a `&` or `;`, a command built in two assignments, `env -S`, a
  hidden `uninstall`, and the rest of that list.
- The retired `legacy-approvals` notice, which the roadmap removes together with the aliases.
- F3 to F6, and the release.

## Open questions
- [x] Should the guard also refuse the text `sdlc prompt`, besides removing the alias? **Yes, for `prompt` only**, to
  protect against older installed versions such as 0.7.4 (the human, 2026-12-31).
  - **Why it matters:** removing the alias only fixes the new engine. The guard would still allow the text, and an older
    `sdlc` on the machine, such as 0.7.4 in a virtualenv or fetched with `uvx`, still has the alias. That older engine
    would open the gate.
  - **Decided: for `prompt` only,** plain and in the hidden forms the guard already reads. The other four events
    open no gate.
  - **Cost:** a search, a commit message or a heredoc that says `sdlc prompt` is refused in every repo, as `sdlc hook` is
    today. That includes the phrase "the sdlc prompt hook", which 0055 allows. The way round is to reword it or use the
    Edit/Write tool.
