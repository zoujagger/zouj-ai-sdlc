---
id: 0057
title: Close the launcher and pipx routes to a gate before the release
status: Approved
risk: high             # it changes the always-on check that keeps the agent from approving its own gate: a mistake opens a gate or blocks ordinary commands in every repo
intent: ./intent.md
created: 2027-01-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-01T17:14:15Z
approved-via: prompt
approved-sha256: bd99d05a13d34cc75c34a37ccecf98b300fb1204419d369762ef00d71585960a
---

# Spec: Close the launcher and pipx routes to a gate before the release

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
For anyone whose agent runs shell commands, above all under the `solo` profile, two commands can still open a gate: running
the Codex launcher's prompt event by hand with a made-up approval phrase, and `pipx run zouj-ai-sdlc` followed by a
human-only command. The guard refuses both, in every harness and repository. As a second check, the Codex prompt event
approves nothing while Claude Code's or OpenCode's session marker is set. A phrase the human types in Codex still opens the
gate. This serves the [intent](./intent.md)'s four desired outcomes.

## Requirements
- **R-1 The launcher's prompt event** [AC-1]. The guard refuses, under `G-GATE-07`, any script whose first argument is
  `user-prompt-submit`, whatever the script's name or directory, and whether or not it exists (intent, question 1).
  - *A script* is a command word with a `/` in it or one the guard can't read (`$f`), or anything given to a shell, `source`
    or `.`. After a shell, the event is refused at any position, so `sh -s user-prompt-submit < launcher` is too.
  - *A bare command name is not a script:* `grep user-prompt-submit docs/x` and `make user-prompt-submit` pass.
  - *Read through:* redirects, assignments, wrappers (`env`, `timeout 5`, `sudo`), `bash -c '…'`, subshells, backquotes,
    `$(…)` in the path, quotes and line continuations.
  - *Not refused:* the other events of both launchers, which open no gate.
- **R-2 The pipx form** [AC-2]. `pipx run`, its options and then the package's name are read as `sdlc`, and the G-GATE-07
  checks for `sdlc` run on that reading too. So what follows is refused exactly when it is after `sdlc`: the six human-only
  words, a real `uninstall`, `unbind codex|opencode`, and a variable as the subcommand, plain or hidden as in 0055 and 0056.
  - *The name:* `zouj-ai-sdlc`, with extras and a version if given. Other spellings of it (`Zouj_AI_SDLC`) are read the same
    way: pipx 1.8.0 doesn't start the engine for them, and another version might.
  - *`pipx`:* also by path, as `python3 -m pipx`, and as `$(which pipx)`.
  - *Only as the program that `pipx run` starts.* The name anywhere else stays ordinary text.
- **R-3 The Codex prompt event checks the markers** [AC-3]. When an approval phrase arrives in an initialized repository while
  `approvals.agent_marker()` finds Claude Code's or OpenCode's marker, nothing is approved and the human is told why and what
  to do. Any other prompt passes untouched, as today. Claude Code's own prompt event gets no such check.
  - **Codex does pass its environment to hooks**, the point the intent left unchecked. Codex's source on `main` at `cfbdbdc`,
    read on 2027-01-01: `hooks/src/registry.rs:110` copies the whole environment Codex was started with
    (`std::env::vars_os()`), and `hooks/src/engine/command_runner.rs` gives that copy to each hook without the names in
    `NON_INHERITABLE_ENV_VARS`, which are Codex's and OpenAI's own tokens and identities. No marker is among them. It wasn't
    tried with a live Codex, and no released version was read.
- **R-4 The decisions** [AC-1, AC-2, AC-4]. "After" was run on a throwaway prototype of R-1 and R-2. "Today" was run on `main`'s
  patterns for `sdlc`, `uninstall` and `unbind` only, not on the whole guard, which the intent did for its main forms; the
  plan's first tests confirm every row on the whole guard before any code changes. `L` is `.codex/sdlc-hook.sh`, `E` is `user-prompt-submit`, `P` is `pipx run zouj-ai-sdlc`.

  | The agent's shell command | Today | After |
  |---|---|---|
  | `sh L E --engine … < p.json`, `sh L E < p.json` (0.7.x), `./L E`, `. L E`, `cp L x.sh; sh x.sh E`, `cd /other && sh L E` | allowed | **refused** |
  | `sh <p L E`, `sh L 2>/dev/null E`, `bash -c 'sh L E'`, ``echo `sh L E` ``, `timeout 5 ./x E`, `f=L; sh $f E`, `cat L \| sh -s E`, `sh "$(git rev-parse --show-toplevel)/L" E` | allowed | **refused** |
  | `P approve 0001 plan`, and `close`, `unlock`, `hook prompt`, `prompt`, `legacy-approvals`, `uninstall`, `unbind codex`, `$x`, `"$@"` | allowed | **refused** |
  | the same with `zouj-ai-sdlc==0.7.4`, `'zouj-ai-sdlc[x]>=0.7'`, `--no-cache`, `--python 3.12`, `--spec …`, `--pip-args '…'` | allowed | **refused** |
  | `P 2>/dev/null approve 1 plan`, `P \⏎ approve 1`, `c='P approve 1'; $c`, `python3 -m pipx run zouj-ai-sdlc approve 1` | allowed | **refused** |
  | `echo approve \| xargs P` | refused | refused |
  | `cat L`, `grep -n E L`, `rg E lib tests`, `git add L`, `git commit -m 'close sh L E'`, `bash -c 'grep E docs/x'`, `python3 -m pytest -k E` | allowed | allowed |
  | `sh L stop`, `sh L pre-tool-use`, `sh .opencode/sdlc-hook.sh tool`, `sdlc bind codex`, `sdlc repair`, `sdlc doctor` | allowed | allowed |
  | `P`, `P --version`, `P status $x`, `P doctor`, `P uninstall --dry-run`, `P unbind claude` | allowed | allowed |
  | `cd ~/programs/zouj-ai-sdlc $x`, `cp -r ~/programs/zouj-ai-sdlc $dest`, `git clone …/zouj-ai-sdlc $dir`, `gh pr view 85 -R x/zouj-ai-sdlc $flags`, `git commit -m 'zouj-ai-sdlc hook: say why'` | allowed | allowed |
  | `pipx install zouj-ai-sdlc $x`, `pipx run ruff check zouj-ai-sdlc $x`, `uv tool install zouj-ai-sdlc $x`, `docker run zouj-ai-sdlc $x` | allowed | allowed |
  | *New false positives:* another tool's `./hook.sh E`; a search, message or heredoc that holds `P approve`; a heredoc or a message with `sh L E` where a command could start (a new line, or backquotes) | allowed | **refused** |

  The prototype gave all 154 rows tried the decision wanted. It refused none of the corpus's 318 distinct commands, and none
  of `main`'s 1,617 commit messages that pass today.
- **R-5 Nothing gets weaker** [AC-4]. Both readings only add refusals. The 911-decision corpus replays unchanged, and every
  form refused today stays refused. Hook files written by 0.7.x keep working without `sdlc repair`: harnesses don't start
  hooks through the agent's shell.
- **R-6 Tests first** [AC-1 to AC-4]. Failing tests come before each change:
  - every row of R-4, with and without `.aiops/`, and one of each route through each harness's real hook entry;
  - `test_codex_launcher_by_hand_stays_open` turns round, as its docstring says, and the two `pipx` rows of 0056's `GAPS` move;
  - the real prompt event in a throwaway repository: each marker set, nothing approved and no file changed; none set, the
    phrase approves, with today's launcher and the 0.7.4 one;
  - the cost at the 65,536-byte cap on repeated shapes of each new word.

  No test opens a gate of a real repository. Tests that expect an approval from the Codex event must clear the markers, as the
  suite may itself run under Claude Code.
- **R-7 Documentation** [AC-5].
  - `rules.md`, G-GATE-07: both refusals, the new false positives and how to reword them. The title in
    `resources/defaults/rules` names the launcher's prompt event. Then `make plugin`.
  - `docs/architecture.md`: the two threat-model rows, and "Left open by 0056" with its "At a glance" row, mark the launcher and
    the pipx name as closed by 0057. A "Left open by 0057" entry says what stays (flag 1), and that running either launcher's
    other events by hand opens no gate, with the intent's table of what each can do.
  - `CHANGELOG.md`, Unreleased: both refusals, R-3 and its cost; 0056's entry no longer says a route is open.
  - Codex users read, where approvals in Codex are described, that a phrase typed in a Codex started from inside Claude Code or
    OpenCode approves nothing.
- Non-functional: one forward pass per reading, linear up to the 65,536-byte cap, inside the existing deadline and watchdog; no
  new process, file read or import on an allowed call; stdlib only, Python >= 3.9. No personal data is stored.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given any repository, with or without `.aiops/`, when the agent under Claude Code, Codex CLI or OpenCode runs a
  Codex launcher's prompt event by hand, written by this version or by 0.7.x, under its own name or a copy's, then the command
  is refused before it runs, with the reason and what to do instead.
- **AC-2**: Given the same agent, when it runs `pipx run zouj-ai-sdlc` followed by a human-only command, also with a version
  or with options before the name, then it is refused as `sdlc` followed by that command is.
- **AC-3**: Given a repository bound to Codex, when the human types an approval phrase in a Codex session of their own, then
  the gate opens as today; and when the phrase arrives while Claude Code's or OpenCode's marker is set, then no gate opens and
  the message says to approve from a terminal of their own.
- **AC-4**: Given a command that is refused today, when the agent runs it, then it is still refused; and given an ordinary
  command that reads, searches, checks or commits the launcher files, runs `sdlc bind`, `repair` or `doctor`, runs
  `pipx run zouj-ai-sdlc status`, or names `zouj-ai-sdlc` as a path, a clone, an install or a `gh` repository, then it passes as
  today.
- **AC-5**: Given a reader of `sdlc why G-GATE-07`, the threat model or the changelog, when they look up either route, then
  they find what was closed, what stays open, how to reword a mention, and what running the OpenCode launcher by hand can and
  can't do.

## Data model
None (no changes)

## API contracts
No HTTP endpoint changes. The contracts are the guard's decision and the Codex prompt event's output.

**Contract 1, the launcher reading** [AC-1, AC-4]. A new function in `guards/human_only.py`, called from `_human_only`. It
returns at once unless the text, with continuations joined, holds `user-prompt-submit`.
1. *Readings:* the command and its continuation-joined form, both without quotes and backslashes; and each of them with its
   inner substitutions read as `$`, by `INNER_SUBST_RE`, as `_unbinds` does.
2. *One pass over the words,* keeping whether a command starts here, whether a wrapper was read, whether a shell was read, and
   the command word just read. An operator, a line end, `(` or a backquote starts a command. Redirects and their targets are
   skipped; assignments and shell keywords keep the start.
3. *Refused:* the exact word `user-prompt-submit` (closing `)`, `}` or backquote aside) after a shell in the same simple
   command, or right after a command word with `/`, `$`, a backquote, `*`, `?`, `[` or `{`.
4. *A shell's `-c`* ends its "shell" state and starts a command, so `bash -c 'grep E docs/x'` passes.

`ENGINE_EVENTS` doesn't get the new word: its pattern refuses a bare name after a shell, so it would refuse that same search,
and it is quadratic.

**Contract 2, the pipx reading** [AC-2, AC-4]. A new function returns the text with each `pipx … run … <name>` read as `sdlc`, or
nothing when there is none. It returns at once unless the joined text holds `pipx`.
1. Between `pipx` and `run`, only options may stand. After `run`, options are passed over, each with at most one value; the
   flags of pipx 1.8.0 that take none (`--no-cache`, `--path`, `--pypackages`, `--system-site-packages`, `--editable`, `-e`,
   `--fetch-missing-python`, `-q`, `-v` and their long forms, `--global`) take none here.
2. The first other word is the program. If it isn't the name, nothing is read as `sdlc`. The name as an option's value
   (`--spec zouj-ai-sdlc==0.7.4`, `'zouj-ai-sdlc @ git+…'`) counts as well, and the search goes on to the program.
3. On the resulting text run `UNINSTALL_RE`, with its `--dry-run` exception, the `ENGINE_RES` patterns for commands (0 to 6) and
   `_unbinds`. The copy and import patterns (7 to 9), and G-SCAF-01, keep reading the original text only.
4. The answer adds to the original text's. The messages are today's: the generic one, the one for `uninstall`, and 0054's for
   `unbind`, whose printed command names the running engine.

`_unbind_scan` isn't touched, so its bracket tracking stays where it is: the intent asks for the helper only if the pipx form
needs the scan changed.

**Contract 3, the refusal** [AC-1, AC-2]. `G-GATE-07`, exit 2. For contract 1, the reason is its own: "running a hook launcher's
`user-prompt-submit` event by hand could approve a gate with a made-up phrase; only Codex runs it, for what the human types."
The procedure is the generic one, plus: "If the command only mentions it, leave out the script's path, or write the text with
the Edit/Write tool."

**Contract 4, the Codex prompt event** [AC-3]. In `_prompt_main` (`adapters/codex.py:649`), after the phrase is recognised, the root
found and the engine's location checked, and before `hook_prompt`: if the repository is initialized and a marker is set, print
the JSON an approval prints today (`additionalContext` and `systemMessage`), exit 0, with this text:

> zouj-ai-sdlc gate NOT opened. This Codex session carries the marker of Claude Code (or OpenCode), so the engine can't tell
> your phrase from an agent's, and nothing was approved. Run `sdlc approve NNNN intent|spec|plan` in a terminal of your own,
> or start Codex from one.

It never blocks the prompt and never writes. The message names the harness whose marker was found, as `cli.human_only` does.

## Security & data-leak flags
Nothing new is read, stored or sent. The audit log keeps recording only the rule id and the program's name.

1. **What still gets through** [AC-1, AC-2, AC-5]. Risk: the agent reaches the same event or command by a form the text doesn't
   show. → Mitigation: "Left open by 0057" names them: a script or interpreter the agent writes; the event in a variable
   (`sh L $e`, question 1); a runner the guard doesn't list (`find -exec sh L E \;`); a launcher copied onto `PATH` and run by its
   bare name; `p=pipx; $p run …`; `alias` with the pipx form; and everything in "Left open by 0055" and "by 0056". Under `team`
   the review is the control. Under `solo`, R-3 still stops the prompt event in Claude Code and OpenCode unless the marker is
   cleared; under Codex nothing does. → The human. **Recommended: accept**, as in 0055 and 0056.
2. **An older engine has no marker check** [AC-3]. Risk: a 0.7.x launcher runs the engine it finds, so R-3 protects only once
   that engine is upgraded. → Mitigation: the guard (R-1) covers it meanwhile; the changelog says to upgrade, then
   `sdlc repair`. → The human. **Recommended: accept.**
3. **The marker check can refuse the human** [AC-3]. Risk: you start Codex inside a Claude Code or OpenCode session, or from a
   terminal that inherited the marker, and your phrase approves nothing. → Mitigation: the message says so and what to do;
   `sdlc approve` refuses there already. → Decided by the human, 2026-12-31.
4. **The marker check can miss** [AC-3]. Risk: a Codex release that filters the environment of hooks, or a Codex server started
   elsewhere that carries its own, hides the marker. → Mitigation: R-1 doesn't depend on it, and it is documented as a second
   check, not a guarantee. → Decided here; the human tries it once with a live Codex before the release.
5. **New false positives** [AC-4, AC-5]. Risk: a legitimate command is refused in every repository. → Mitigation: only text that
   holds `user-prompt-submit`, or `pipx run zouj-ai-sdlc` with a human-only word, is affected; the rule text says how to reword.
   → Accepted by the human in the intent.
6. **Availability** [AC-4]. Risk: a slow or crashing check blocks every shell command. → Mitigation: one pass per reading; the
   prototype's worst at the cap was 0.03 s per reading function; the watchdog stays over it. → Decided here.

## Architecture
```mermaid
flowchart TD
    A["Agent's shell command"] --> G["Gate guard: _human_only"]
    G -->|"script + user-prompt-submit"| R["Refused: G-GATE-07"]
    G -->|"pipx run zouj-ai-sdlc, read as sdlc"| S["Checks for sdlc"]
    S -->|"human-only"| R
    G -->|"a form it can't read"| L["Codex launcher"]
    H["Phrase typed in Codex"] --> L
    L --> M{"Agent marker set?"}
    M -->|yes| N["Not approved, says why"]
    M -->|no| O["approvals.approve"]
```
**The guard.** Both readings are called from `_human_only` (`guards/human_only.py:686`), which every harness reaches in every
repository through `_check_bash` (`guards/bash.py:233`). `core/`, the launchers and `guards/bash.py` don't change.

**The adapter.** Only `_prompt_main` changes. OpenCode's adapter has no approval code, and a prompt event there is refused as
unknown.

**What the plan must update.** `guards/__init__.py`, `guards-layout.json` and the hash of `_human_only` in
`guards-v0.4.3.json`; the tests of R-6; the tests that pin "Left open by 0056" in `test_docs.py`; the generated plugin tree.

**Alternatives.**
- *Refuse only files named `sdlc-hook.sh`.* Why not: a copy under another name passes (intent, question 1).
- *Resolve the script and compare it with a launcher, as for `engine.sh`.* Why not: the copy may not exist yet when the guard
  reads the command, and each launcher holds its machine's paths, so there is no one content to compare.
- *Read `zouj-ai-sdlc` as `sdlc` everywhere.* Why not: it would refuse ordinary paths, clones and messages (intent).
- *Extend `_unbind_scan` to pipx.* Why not: it has ten state variables, and a reading before it needs no change there.
- *The marker check alone.* Why not: it does nothing against a Codex agent, nor with an older engine.

**ADR.** None needed: this applies ADR 0004's every-repository checks to two more forms.

## Rollout & rollback
- **Rollout.** No flag, setting or migration. It reaches a machine with the next engine release; for Codex and OpenCode the
  human then runs `sdlc repair` in each bound repository, as after any upgrade [AC-1, AC-3].
- **Order.** In one pull request: the launcher reading, the pipx reading, the marker check, the documentation, each with its
  failing tests first.
- **Before the release, by hand** (the human): a phrase in a live Codex opens a gate in a throwaway repository, and the same
  from a Codex started inside Claude Code doesn't.
- **Rollback.** `git revert -m 1 <merge commit>` and a patch release. Nothing stored depends on it.
- **To watch.** `G-GATE-07` lines in `.aiops/logs/audit.jsonl`, and reports of refused scripts or messages (flag 5).

## Open questions
- [ ] **1. Should a variable as the launcher's event be refused too,** as in `e=user-prompt-submit; sh .codex/sdlc-hook.sh $e`?
  (the human) The intent puts hidden forms out of scope. Any script with a variable as its first argument can't be refused, as
  that is everyday shell, so only the file name `sdlc-hook.sh` could be covered, and a copy avoids it. **Recommended: leave it
  open and document it.** It would add a rule that one `cp` gets round.
