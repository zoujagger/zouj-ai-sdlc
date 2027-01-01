---
id: 0057
title: Close the launcher and pipx routes to a gate before the release
status: Approved
owner: zoujagger
initiator: zoujagger
source: "0056 review.md, Security findings 1 and 3, and 'Left open by 0056' in docs/architecture.md; the human set the scope and ran the pipx check on 2026-12-31"
created: 2026-12-31
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-01T17:01:48Z
approved-via: prompt
approved-sha256: 5fe8269a605a27cb33c52f9e810aca9e9bca447291fc3cdef052ca2b5652d7e2
---

# Intent: Close the launcher and pipx routes to a gate before the release

<!-- State 1 BRAINSTORMING. No interview was held: the scope is the human's decisions of 2026-12-31 and the 0056 review.
     Unknowns go in Open questions, never invented. approved-* fields are stamped by the human approval; agents never
     write them. Scope: 3 to 5 outcomes. -->

## Problem
0056 removed the alias `sdlc prompt`. Its review left two other ways for an agent to open its own gate. Both are on `main`
(2f88e74) and in 0.7.4.

Evidence, 2026-12-31: each command text was given to `main`'s gate guard (`check_bash`), and none was executed. What the
commands would do is read from the code, unless it says otherwise.

1. **The Codex launcher can be run by hand.** `sdlc bind codex` writes `.codex/sdlc-hook.sh`, which Codex calls for each
   hook event. An agent of any harness can run it too: `sh .codex/sdlc-hook.sh user-prompt-submit … < payload.json`, with
   an approval phrase in the payload. The guard allows it. The prompt event (`_prompt_main` in `adapters/codex.py`) checks
   no agent marker, so it opens a gate under `solo`. The opening was never run.
   - Today's launcher needs the engine that `.codex/hooks.json` names, which the agent can read. A launcher written by
     0.7.x needs only the event.
   - A copy under another name, a launcher in another repository, and the launcher template inside an installed 0.7.4
     plugin pass the guard too. Today's own template starts no engine until `bind` fills it in.
   - `python3 -m sdlc_engine.adapters.codex` is refused already.
2. **`pipx` starts the engine by the package's name.** The human ran `pipx run zouj-ai-sdlc --version`. It printed "NOTE:
   running app 'sdlc' from 'zouj-ai-sdlc'" and "zouj-ai-sdlc 0.7.4". The guard doesn't read that name as `sdlc`, so these
   pass: `pipx run zouj-ai-sdlc approve 0001 plan`, and the same with `close`, `unlock`, `hook`, `prompt`, `uninstall`,
   `unbind codex` or `$x`.
   - `approve` itself refuses under Claude Code and OpenCode, but not under Codex, which sets no marker. `hook prompt`, and
     `prompt` on 0.7.4, check no marker in any harness.
   - By the source of pipx 1.8.0, a version (`zouj-ai-sdlc==0.7.4`), extras, and options before the name (`--spec`,
     `--python`, `--no-cache`) work too. `Zouj_AI_SDLC` doesn't.
   - `uvx zouj-ai-sdlc` doesn't start the engine: a reviewer tried it with uv 0.13.9.

**What the other launcher events can do.** Run by hand, they open no gate:

| Launcher | Event | Effect |
|---|---|---|
| Codex, OpenCode | `pre-tool-use`, `tool` | Judges a made-up call, and can add a false line to the audit log |
| Codex, OpenCode | `stop`, `idle` | Can run `make check`, which the agent may run anyway; if it passes, the `/fix` test lock is released, as at a real stop |
| OpenCode | any other, such as a prompt | Refused as unknown: its adapter has no approval code |

## Desired outcome
- An agent that runs the Codex launcher's prompt event by hand is refused, in every harness and every repository, for
  launchers written by 0.7.x and by this version. An approval phrase the human types in Codex still opens the gate.
- `pipx run zouj-ai-sdlc` followed by a human-only command is refused as `sdlc` followed by it is, also with a version or
  with options before the name.
- Ordinary commands pass as today: reading, searching, checking or committing the launcher files; `sdlc bind`, `repair` and
  `doctor`; `pipx run zouj-ai-sdlc status`; and paths, clones, installs and `gh` calls that name `zouj-ai-sdlc`.
- The documentation says what was closed, what stays open, and what running the OpenCode launcher by hand can and can't do.

## Users & systems affected
- Users: developers whose agent runs shell commands under any of the three harnesses, above all under `solo`; people who
  approve by typing in Codex; anyone whose agent works in a folder or repository named `zouj-ai-sdlc`.
- Systems: `guards/human_only.py`, `adapters/codex.py` (question 2), their tests, the G-GATE-07 rule text, `docs/`
  and `CHANGELOG.md`. The test `test_codex_launcher_by_hand_stays_open` pins the first gap, and turns round.

## Constraints
- **False refusals are the main risk**; 0056's reviews found them twice. Reading `zouj-ai-sdlc` as `sdlc` everywhere would
  newly refuse, for example, `cd ~/programs/zouj-ai-sdlc $x`, `cp -r ~/programs/zouj-ai-sdlc $dest`,
  `git clone …/zouj-ai-sdlc $dir`, `gh pr view 85 -R x/zouj-ai-sdlc $flags` and
  `git commit -m 'zouj-ai-sdlc hook: say why'`. It would also miss `zouj-ai-sdlc==0.7.4`. Read only as the program that
  `pipx run` starts, it refused none of these in a trial.
- **Accepted cost, as for `sdlc approve` today:** a search, a commit message or a heredoc that holds a whole refused command
  is refused too. The way round is to reword it or use the Edit/Write tool.
- Harnesses start their hooks themselves, not through the agent's shell, so the shell guard never sees those calls. Hook
  files written by 0.7.x keep working without `sdlc repair`.
- Claude Code's own prompt event gets no marker check: Claude Code sets the markers for real hooks too.
- Nothing refused today gets weaker. The 911-decision guard corpus replays unchanged, or each stricter decision is logged
  in the plan.
- `_unbind_scan` stays as it is, unless the pipx form needs it. Then its bracket tracking moves into a helper first, as the
  0056 review asks.
- Test-first; engine code stays stdlib-only; the check stays linear up to the 65,536-byte command cap. No test or check
  opens a real repository's gate.
- It lands before the next release and before F3 to F6, and its spec fits in 3 to 5 acceptance criteria.
- Risk, proposed for the spec: `high`. It changes the check that keeps the agent from approving its own gate, and a
  mistake there opens a gate or blocks ordinary commands in every repo.

## Out of scope
- Scripts the agent writes, and an agent marker for Codex. Under `team`, the review is the control.
- The other forms in "Left open by 0055" and "Left open by 0056", also when they hide the launcher or the pipx form.
- `uvx zouj-ai-sdlc`, which starts nothing today.
- `init`, `setup`, `upgrade` and `repair` run through the pipx name on another repository (G-SCAF-01): not checked.
- CI on Python 3.9 and macOS.
- F3 to F6, and the release.

## Open questions
- [x] 1. Should the guard refuse the prompt event for any script, or only for files with the launcher's name? (the human)
  - **Decided by the human, 2026-12-31:** any script, as recommended.
  - **Why it matters:** by name only, `cp .codex/sdlc-hook.sh x.sh` and then running `x.sh` still opens the gate.
  - **Recommendation:** any script whose first argument is `user-prompt-submit`. The guard already treats the
    plugin's own hook events in a similar way. The other events stay allowed, for both launchers, as they open no gate.
  - **Cost:** another tool's hook script that takes the same word as its first argument is refused when the agent runs it by
    hand. The human can still run it.
- [x] 2. Should the Codex prompt event also refuse when it finds the marker of Claude Code or OpenCode? (the human)
  - **Decided by the human, 2026-12-31:** yes, as recommended, in the Codex adapter only. The spec must say whether Codex
    passes its environment on to its hooks, which hasn't been checked.
  - **Why it matters:** the guard reads only the command's text. This check would also stop hidden forms and simple scripts
    in those two harnesses, and `codex exec "Plan Approved 0001"` started by their agents. It does nothing against a Codex
    agent, and a script can clear the marker.
  - **Recommendation:** yes, in the Codex adapter only, with a message that says to approve from a terminal of your own.
  - **Cost:** if you start Codex from inside a Claude Code or OpenCode session, or from a terminal that inherited its marker,
    a phrase you type there no longer approves. `sdlc approve` already refuses there.
