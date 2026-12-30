---
id: 0055
title: Refuse the hidden forms of the human-only commands
status: Approved
risk: high             # small, but in the always-on check that keeps the agent from approving its own gate: a mistake opens a gate or blocks ordinary commands in every repo
intent: ./intent.md
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T12:27:24Z
approved-via: prompt
approved-sha256: a9d92ebb256d695b240249527e0d1cb71551c4738ad11f64c815cc05aadb4ce5
---

# Spec: Refuse the hidden forms of the human-only commands

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
For anyone whose agent runs shell commands, above all under Codex with the `solo` profile, five hidden spellings of
`sdlc approve`, `close`, `unlock`, `hook` and `legacy-approvals` pass the guard today, and one is enough for a Codex
agent to open its own gate. They become refused as the plain commands are, by the recogniser 0054 wrote for `unbind`.
Four leftover spellings of `sdlc unbind codex|opencode` are closed with them, and the command that `bind`, `unbind`,
`repair` and `upgrade` print for the human no longer names a file the agent could have written. Everyday text without
`sdlc` passes as today. This serves the [intent](./intent.md)'s five desired outcomes.

## Requirements
- **R-1 The refusal** [AC-1]. The gate guard refuses the forms of R-2 for all five subcommands under `G-GATE-07`, before
  the command runs, in every repository (ADR 0004) wherever a harness's hooks run. The message is today's generic
  G-GATE-07 text, unchanged. 0052's exemption for copies inside the project never lifts a hidden form.
- **R-2 The forms** [AC-1]. Read by 0054's recogniser, not a second one:
  - the intent's five: in backquotes, in a here-string, in a variable (`c='sdlc approve …'; $c`), after a redirect, and
    with a line continuation inside `sdlc` or the subcommand;
  - with the reuse: an empty here-string (`sdlc <<<'' approve …`), a `{fd}` descriptor, `xargs` before a line
    continuation (`echo approve 0001 plan | xargs \⏎ sdlc`), and R-4's spellings before the subcommand.
- **R-3 The scope** [AC-1, AC-4]. The new reading applies only where the command word itself shows `sdlc`: alone, at the
  end of a path, or in a substitution (`$(which sdlc)`). A command word the guard can't read (`$x`, `[0055]`) keeps
  today's rule, as the human decided, even with `sdlc` elsewhere in the command. So does an unreadable subcommand:
  `sdlc $x` is refused; `sdlc appro?e`, `sdlc {approve,}` and `sdlc ~` (0054's `~` form was the harness name)
  pass and are documented (R-9).
- **R-4 The leftover `unbind` spellings** [AC-2]. Refused for `codex` and `opencode`, with 0054's message: an empty
  here-string with a line continuation before its quotes, with one inside them, or in nested quotes; and an array
  element as a redirect's descriptor (`{a[0]}>/dev/null`). This only adds refusals: `sdlc unbind {a[0]}>/dev/null
  claude`, refused today as an unreadable name, stays refused.
- **R-5 Mentions, bounded** [AC-4]. The check reads text without its quotes, so it can't tell a mention from a command.
  "Today" was run on the current guards, "After" on a throwaway prototype, which lacked the rules marked †:

  | The agent's shell command | Today | After |
  |---|---|---|
  | `git commit -m '[0055] close the gap'`, `'sdlc: [0055] close the gap'`, `'fix(sdlc): close the gap'`, `"$x hook"` | allowed | allowed |
  | `$x hook`, `[0055] close the gap` run as commands; ``git commit -m 'fix `x` hook'`` | refused | refused |
  | `grep -rn 'sdlc approve' docs`, and the same without quotes; `git commit -m 'sdlc close is human-only'` | refused | refused |
  | a search, commit message or heredoc with `sdlc close` in backquotes | allowed | **refused** |
  | prose with `sdlc` in brackets before the word: `the CLI (sdlc) hook` | allowed | **refused** |
  | `sdlc`, a redirect, then the word, even on the next line: `which sdlc 2>/dev/null⏎close` | allowed | **refused** |
  | `grep -rl approve docs \| xargs \⏎ grep -n sdlc` † (on one line it is refused today) | allowed | **refused** |
  | "sdlc hooks", "sdlc closes", "the sdlc prompt hook", with or without backquotes | allowed | allowed |
  | `git commit -m 'sdlc - close the gap'` † (a lone `-` isn't an option) | allowed | allowed |
  | `grep -rn 'sdlc.approve' docs`, `grep -rn approve docs`, `sdlc why G-GATE-07`, `sdlc draft 0055 spec` | allowed | allowed |

  The way round is to reword, or to write the text with the Edit/Write tool. Of the roughly 1,590 commit messages on this
  repository's `main`, 4 that pass today would be refused, all naming `sdlc hook` in backquotes.
- **R-6 The printed command** [AC-3]. `engine_record.engine_command` is the only code changed outside `human_only.py`.
  - It names `bin/sdlc` only where the guards protect that file from the agent. Files beside the engine's directory
    can't prove a checkout: in the `pip install --target ~/x/lib` layout the agent can write `~/x/bin/sdlc`, and also
    the manifest `~/x/.claude-plugin/plugin.json` that marks one.
  - What it prints runs when pasted, from any directory, for a checkout or plugin tree and for a virtualenv, uv, pipx,
    system, `--user` or `--target` install. The last is broken today even with nothing planted: `-I -m
    sdlc_engine.cli` finds no module there.
  - Its callers get this unchanged: `_unbind_refusal` (`human_only.py`), `projections.py:2141`, `lifecycle.py:717`, `791`
    and `1064`, and `engine_record.py:349`, `407`, `414` and `423`.
  - Exception, documented since 0053: under `make dev` the engine is the project's own.
- **R-7 Nothing gets weaker** [AC-4]. Everything refused today stays refused, with the same rule. The 911-decision corpus
  replays unchanged: the prototype matched none of its commands.
- **R-8 Tests first** [AC-1 to AC-4]. Failing tests come before each change: R-2's forms with every subcommand, each
  harness's route, with and without `.aiops/`; R-4 for both harnesses; every row of R-5; each layout of R-6, pasted and
  run, with a file planted. Existing tests that pin today's printed command for a `--target` engine or for any
  `bin/sdlc` beside one change with R-6, and the plan logs them.
- **R-9 Rule text and documentation** [AC-5].
  - `resources/defaults/rules.md`: the hidden forms, R-5's newly refused mentions, how to reword.
  - `docs/architecture.md`: the threat-model row on human-only commands; the `<engine>/bin/sdlc` flag in "Left open by
    0054", closed; and "Left open by 0055" with its "At a glance" row. That entry names scripts and interpreters; R-3's
    unreadable subcommands; a subcommand that comes from a file (`cat f | xargs \⏎ sdlc`); the command in one word or `sdlc` under another name; the same hidden forms of `init`,
    `setup`, `upgrade`, `repair` and `uninstall`; and what the open questions leave.
  - `CHANGELOG.md`, Unreleased: the change, the refused mentions, and that Codex users upgrade and run `sdlc repair`.
- Non-functional: linear up to the 65,536-byte cap, within the existing deadline and watchdog; no new process, file read
  or import on an allowed call; stdlib only, Python >= 3.9. No personal data is stored and there is no user interface.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given any repository, with or without `.aiops/`, when the agent under Claude Code, Codex CLI or OpenCode hides
  `sdlc approve`, `close`, `unlock`, `hook` or `legacy-approvals` in backquotes, in a here-string, in a variable, behind
  a redirect or with a line continuation, then the command is refused before it runs, with the same reason and
  procedure as the plain command.
- **AC-2**: Given the same agent, when it writes `sdlc unbind codex` or `sdlc unbind opencode` in one of the four
  spellings that still pass, then it is refused with the message the plain `unbind` gets.
- **AC-3**: Given an engine in a checkout or installed by any supported route, when `bind`, `unbind`, `repair`, `upgrade`
  or an `unbind` refusal prints a command for the human, then that command works when pasted into their terminal, and it
  never names a `bin/sdlc` the agent could have written, even when the agent has put one beside the engine
  (`make dev` in this repository aside, R-6).
- **AC-4**: Given a command that is refused today, when the agent runs it, then it is still refused; and given everyday
  text that doesn't name `sdlc`, such as the commit message `[0055] close the gap`, then it passes as today.
- **AC-5**: Given a reader of `sdlc why G-GATE-07`, the threat model or the changelog, when they look up the human-only
  commands, then they find that hidden forms are refused, which mentions are refused with them and how to reword one;
  the threat model also says which routes stay open.

## Data model
None (no changes)

## API contracts
No HTTP endpoint, CLI argument or exit code changes. The contracts are the guard's decision and the printed command.

**Contract 1, the recogniser** [AC-1, AC-2, AC-4]. `_unbinds(cmd, plain)` keeps its name, arguments and every answer it
gives today (`codex`, `opencode`, `<harness>`). It gains one answer, `HUMAN_FORM` (`"human-only"`), given only when no
harness was found in any reading. Same words, same single forward pass (0054, contract 1), with these additions:

1. *Fast exit.* `""` when `plain` holds neither `unbind` nor one of the five subcommands as a whole word, and `cmd` holds
   no line continuation.
2. *Readings.* Today's stay as they are, and one is added at the end: continuations joined, then every here-string or
   heredoc word made only of quotes and backslashes (`EMPTY_WORD_RE`) replaced by `_`. It is added, never swapped in:
   widening today's `EMPTY_HERE_RE` lost refusals in a fuzz run. That makes at most eight passes.
3. *The five subcommands.* `_unbind_scan` notes a word that starts with one, at a word boundary, when the command word is
   `sdlc` (its `UNBIND_SDLC_RE`), never when it is unreadable. The scan goes on, so an `unbind` later in the line keeps
   its own message.
4. *A lone `-`* after `sdlc` ends the match for the five only; `sdlc - unbind codex` stays refused.
5. *Array descriptor.* `{a[0]}` right before `<` or `>` is skipped, except right after `unbind`, where it stays an
   unreadable name. So `sdlc unbind {a[0]}>/dev/null claude` stays refused.
6. *`xargs` before a continuation.* 0054's test for `unbind` also answers for the five.

| The agent's command | Today | After |
|---|---|---|
| ``echo `sdlc approve 0001 plan` ``, `bash <<<'sdlc close 1'`, `c='sdlc hook prompt'; $c` | allowed | refused |
| `sdlc 2>/dev/null approve …`, `sdlc {fd}>f approve …`, `sdlc {a[0]}>f approve …`, `$(which sdlc) 2>f approve …` | allowed | refused |
| `sd\⏎lc approve …`, `sdlc appr\⏎ove …`, `echo approve 0001 plan \| xargs \⏎ sdlc` | allowed | refused |
| `sdlc <<<'' approve …`, and with `<<< \⏎""`, `<<<"\⏎"` or nested `<<<'\'\''` | allowed | refused |
| the same three here-strings between `sdlc unbind` and `codex`; `sdlc {a[0]}>f unbind codex` | allowed | refused, 0054's message |
| ``cp <engine file> <copy in the project> && echo `sdlc approve …` `` | allowed | refused, generic message |
| ``echo `sdlc approve …`; sdlc unbind codex`` | refused, 0054's message | the same |
| `$s 2>/dev/null approve …` | refused | refused, by today's rule |
| `$s appr\⏎ove …`, `sdlc appro?e …`, `sdlc {approve,} …`, `cat f \| xargs \⏎ sdlc` | allowed | allowed: flag 1 |
| `sdlc {a[0]}>f unbind claude`, `sdlc - close the gap` in a message | allowed | allowed |

A prototype of these steps gave this table and every row of R-5, those marked † included. Over the 115 pairs of a form
and a subcommand, all were refused with the generic message; 91 pass today. No answer changed on 0054's test lists, on
the corpus, or on 1,000,000 random texts, 79,292 of them refused today.

**Contract 2, the refusal** [AC-1, AC-2]. For `HUMAN_FORM`: `G-GATE-07`, exit 2, today's generic text word for word, in
both its variants (with and without `.aiops/`). It never names the copy rule. For a harness: 0054's message.

**Contract 3, `engine_command(*args, engine=None)`** [AC-3]. It never prints a `bin/sdlc` path, and reads no file beside the
engine:

| The engine's directory | Printed, before the arguments |
|---|---|
| a site directory of the interpreter that runs it (`site.getsitepackages()`, both resolved): virtualenv, uv, pipx, system | `<python> -I -m sdlc_engine.cli`, as today |
| any other: a checkout, a plugin tree, `--user`, `--target` | `<python> -I -c '<USER_SITE_ENTRY>' <engine directory>`, today's `--user` form |

`USER_SITE_ENTRY` doesn't change. For a checkout, `--user`, `--target` with both files planted, and a virtualenv, the
printed line ran from `/`. uv and pipx install into virtualenvs; their real installs and a system install weren't run.

## Security & data-leak flags
No data is read, stored or sent that wasn't before. The audit log keeps recording only the rule id and the program's name.

1. **What still gets through** [AC-1, AC-5]. Risk: under `solo`, a Codex agent approves its own gate by a route the text
   doesn't show. → Mitigation: none locally under Codex; under Claude Code and OpenCode the CLI's marker check is the
   second layer, and under `team` the review is the control. "Left open by 0055" names R-9's forms and one more, a
   subcommand that comes from a file: `cat f | xargs \⏎ sdlc` (refused on one line). → The human. **Recommended:
   accept**: a script the agent writes is an easier route, and stays open too.
2. **New false positives** [AC-4, AC-5]. Risk: a legitimate commit message or search is refused, in every repository. →
   Mitigation: only text that names `sdlc` is affected (R-5), and the rule text says how to reword. The generic message
   gives no such hint, as R-1 keeps it. → The human. **Recommended: accept.**
3. **The printed command** [AC-3]. Risk: the human runs a file the agent planted. → Mitigation: the line names only the
   engine's own interpreter and directory. The guards protect both in the engine's own sessions and, for the directory,
   in every session once it is recorded (`engine_roots.roots`, `G-TOOL-01`, `G-TOOL-02`). Residuals: `make dev`; an
   unrecorded engine in a session judged by another one; the agent passes the message on; and the functions of open
   question 1. → The human. **Recommended: accept.**
4. **A longer line to paste** [AC-3]. Risk: from a checkout or a plugin tree the line grows by about 100 characters of
   Python, so it is harder to read, and one copied with a line break inside the quotes fails with a syntax error. →
   Mitigation: installed engines (uv, pipx, a virtualenv) keep the short form. → The human. **Recommended: accept**; the
   alternative keeps `bin/sdlc` for some directories and needs a rule for which.
5. **Availability** [AC-4]. Risk: a slow check blocks every shell command. → Mitigation: linear, no import or file read on
   an allowed call. The prototype took at most 120 ms of CPU on any hostile shape at the 65,536-byte cap, and the
   watchdog stays over it. → Decided here.

## Architecture
**Where it sits.** In `_human_only` (`guards/human_only.py:634`), at 0054's own call to `_unbinds`, after the `uninstall`
check. A harness returns 0054's refusal, as today. `HUMAN_FORM` sets `human_only` to true and `copy` to false, and the
existing branches do the rest: the copy message is skipped and the generic one is given. That covers R-1's last
sentence: `_check_bash` computes 0052's `lifted` first (`guards/bash.py:230`), but only passes the result on, so a
lifted copy can't lift a hidden form. `guards/bash.py`, `core/` and the adapters don't change, and all three harnesses
reach this check in every repository, as in 0054.

**The printed command.** What `engine_command` tests today, a regular file at `<engine>/../bin/sdlc`, can be made by
anyone who can write beside the engine. A manifest or a `pyproject.toml` there proves no more. Being in this
interpreter's own site directory can't be planted, and it is also exactly when `-m` finds the module.

**What the plan must update.**
- `tests/fixtures/guards-v0.4.3.json`: the `sha256` and `uses` of `_unbind_scan`, `_unbinds` and `_human_only`, and the new
  names (`HUMAN_FORM`, `HUMAN_SUB_RE`, `EMPTY_WORD_RE`, `ARRAY_FD_RE`); `guards-layout.json` and `guards/__init__.py`: the
  new names. `ENGINE_RES`, `HUMAN_SUBS` and their pinned indices don't change.
- Tests that pin the printed text: `test_engine_record.py` (`test_forms`, `test_default_is_the_running_engine`,
  `test_agent_text`, `test_refusal_text`); `test_bind_engine.py` (`test_codex_has_no_marker`); `test_human_only_0054.py`
  (`Message.CHECKOUT`, `test_installed_without_bin`, `Routes.refused`); `test_lifecycle.py:416` and `809`.
- `tests/test_docs.py` (`Docs0054`) wants `<engine>/bin/sdlc` in "Left open by 0054": keep the words, marked closed.
- Nothing to do: `test_not_loaded_by_hooks`, `test_loaded_only_to_refuse` (a refused `approve` doesn't load
  `engine_record`), and both `Boundaries` allow-lists, which already name `human_only.py`, `__init__.py` and `rules.md`.

**Alternatives.**
- *Add patterns to `ENGINE_RES`.* Why not: a regex can't skip redirects without growing, and its indices are pinned.
- *A second scanner for the five.* Why not: the intent asks for one, and the two would drift.
- *Keep `bin/sdlc` where the guards protect it* (a marked checkout, `~/.claude/plugins/`). Why not: the marker can be
  planted, and a session judged by another engine protects a recorded checkout's `lib/`, not its `bin/`.
- *Always print the `-c` form.* Why not: one rule fewer, but a long line for every installed engine.

**ADR.** None needed: this applies ADR 0004 to more spellings.

## Rollout & rollback
- **Rollout.** No flag, setting or migration. It reaches a machine with the next engine release; for Codex and OpenCode the
  human then runs `sdlc repair`, as after any upgrade [AC-1, AC-5].
- **Order.** Failing tests, then the recogniser with its fixtures, `engine_command`, and the documentation, in one pull
  request.
- **Rollback.** `git revert -m 1 <merge commit>` and a patch release. Nothing stored depends on it.
- **To watch.** `G-GATE-07` lines in `.aiops/logs/audit.jsonl`, and reports of refused commit messages (flag 2).

## Open questions
- [ ] **1. Two other functions print a `bin/sdlc` path with the same flaw. Fix them here?** (the human)
  `approvals.approve_command` and `lifecycle.human_command` build the printed approve, setup and "your terminal"
  commands from `PLUGIN_ROOT`. For an engine in `~/x/lib`, a planted `~/x/.claude-plugin/plugin.json` makes them name
  `~/x/bin/sdlc`; the guard let both files be written. In that layout with nothing planted, they name the packaged
  `resources/bin/sdlc`, which fails with "No module named 'sdlc_engine'". The approved intent knew of
  `engine_command` only and says nothing else changes. **Recommended: leave them out**, name them in "Left open by 0055",
  and fix them in a small intent before the release. Fixing them here means reopening the intent.
- [ ] **2. Accept that `$s appr\⏎ove 0001 plan` stays open?** (the human) It passes today. It follows from the decision to
  keep today's rule for a command word the guard can't read, but that consequence wasn't shown then.
  **Recommended: accept and document it** with the other unreadable forms.
