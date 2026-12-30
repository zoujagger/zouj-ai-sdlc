---
id: 0054
title: Refuse the agent's own unbind of a guarded harness
status: Approved
risk: medium           # small and only adds a refusal, but in the always-on guards: a mistake blocks legitimate commands or leaves the gap open
intent: ./intent.md
created: 2026-12-30
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-30T09:17:34Z
approved-via: prompt
approved-sha256: 8d7e8296dc6ca84567db6382495ee1bdf43f3c5bd2cf59e628fe9a1956ec579e
---

# Spec: Refuse the agent's own unbind of a guarded harness

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
For anyone whose agent works in a repository bound to Codex CLI or OpenCode, `sdlc unbind codex` and `sdlc unbind
opencode` become human-only under every harness and in every repository. Today the only refusal is a marker check
that Codex never triggers, so a Codex agent can remove the files that make later sessions call the guards. The guard
that reads the agent's shell commands now refuses these two commands before they run, says why, and gives the human
the command to run themselves. `unbind claude` and `unbind gemini` carry no hooks today and don't change (F5 must
extend the refusal when it binds Claude Code's hooks), and the human's own terminal works as before. This serves the
[intent](./intent.md)'s five desired outcomes.

## Requirements
- **R-1 The refusal** [AC-1]. The gate guard's human-only text checks refuse the agent's `sdlc unbind codex` and
  `sdlc unbind opencode` before the command runs, under rule `G-GATE-07`, which already covers a real `sdlc
  uninstall` (`guards/human_only.py:510`). It applies under Claude Code, Codex and OpenCode, in every repository, with
  or without `.aiops/` (ADR 0004), and whether or not the harness is bound there.
- **R-2 The message** [AC-1]. It states the reason (unbinding removes the files that make that harness call the guards)
  and the procedure: the human runs the exact command in their own terminal, in the repository concerned. The command
  names the harness and works when `sdlc` isn't on the human's `PATH`, as the one `unbind` prints today does
  (`projections.py:2137`, `engine_record.engine_command`). When the harness can't be read (R-3), it shows `<harness>`.
- **R-3 The forms** [AC-2]. The refusal reaches as far as the one for the existing human-only commands (`ENGINE_RES`,
  `_dynamic_engine_call`):
  - a path before `sdlc`, options before `unbind`, quotes and backslashes, a line continuation before the harness name;
  - any position in the line: after `cd <other repo> &&`, after a wrapper, in `bash -c '…'`, or text piped to a shell;
  - a command word the guard can't read (`$s unbind codex`, `$(which sdlc) unbind codex`);
  - a harness name the guard can't read: a variable, a substitution, a glob or a brace (`sdlc unbind $h`,
    `sdlc unbind {codex,}`). It is refused even if it would turn out to be `claude`;
  - a redirect between `unbind` and the harness name (`sdlc unbind 2>/dev/null codex`).

  An unreadable subcommand (`sdlc $x codex`), and `sdlc` under `xargs`, in an alias or in a function, are refused
  already and stay so.
- **R-4 What stays allowed** [AC-3]. This rule doesn't refuse `sdlc unbind claude` or `sdlc unbind gemini` (their own
  checks still apply), `sdlc unbind` with no argument (it prints the usage), `sdlc help`, `sdlc why G-GATE-07`, or
  `sdlc bind <harness>`. `sdlc unbind` has no `--dry-run` or `--help` (`cli.py:1100`), so unlike `uninstall` there is
  no preview form to exempt. The guards never see the human's terminal, and `unbind` itself doesn't change.
- **R-5 Known false positives, bounded** [AC-3]. The check reads text, as `HUMAN_SUBS` and `UNINSTALL_RE` do, with
  quotes removed. So the full command is refused wherever it appears in the agent's shell command:

  | The agent's shell command | Decision |
  |---|---|
  | a search for the word, or for the command without a harness (`grep -rn unbind .`, `grep -rn "sdlc unbind" docs`) | allowed |
  | the same search with a word the guard can't read after it (`grep -n "sdlc unbind" $f`, or a bare `*`) | refused: without its quotes it reads as `sdlc unbind $h` (R-3) |
  | a search for the full command (`grep -rn "sdlc unbind codex" docs`) | refused |
  | a commit message or heredoc naming the full command | refused |
  | a commit message or heredoc saying `unbind codex` without `sdlc` before it, or naming `claude` or `gemini` | allowed, unless an unreadable word stands right before it (`$x unbind codex`) |

  The procedure for a refused mention is to leave out `sdlc` or the harness name, or to write the text with the
  Edit/Write tool, which this check doesn't read. The rule text says so.
- **R-6 Nothing gets weaker** [AC-1, AC-2]. The marker check in `projections.run_unbind` (`projections.py:2258`), the
  protected paths and every form G-GATE-07 refuses today stay. The 911-decision corpus
  (`tests/fixtures/guard-corpus.json`) holds no `unbind` command and replays with the same results as today through
  all three adapters.
- **R-7 Rule text and documentation** [AC-4].
  - `resources/defaults/rules` (the G-GATE-07 title) and `resources/defaults/rules.md` (its text, which `sdlc why`
    prints): the two commands, the reason, the false positives of R-5.
  - `docs/architecture.md`: the threat-model rows "The agent turns Codex's guards off (0039)" and "The agent turns
    OpenCode's guards off (0040)", the G-GATE-07 command lists, and a "Left open by 0054" entry with its row in the
    "At a glance" table. Its module map, like two comments in the code, says no hook loads `engine_record`; that becomes
    "only to word a refusal".
  - `README.md:225`: the refusal of `unbind codex` holds under every harness, and what stays open.
  - `CHANGELOG.md`, Unreleased: the change, and that the 0039 entry's "its `unbind codex` is refused" held only under an
    agent marker. The released 0039 entry isn't rewritten.
  - "Left open by 0054" names at least: a script the agent writes or an interpreter that runs `unbind`, which nothing
    stops under Codex, as it sets no marker; other forms static parsing misses, as for the existing human-only commands;
    the false positives of R-5; and `unbind claude`, which F5 must add.
- **R-8 Tests first** [AC-1 to AC-3]. Failing tests come before the guard change: each harness's route, a repository
  with and without `.aiops/`, each form of R-3, and each allowed or refused row of R-4 and R-5.
- Non-functional: the check stays within the guard's existing size cap, deadline and watchdog, with no new process or
  file read on an allowed call; stdlib only, Python >= 3.9. No personal data is stored. The printed command can hold a
  local path, as `unbind`'s own refusal does today. No user interface, so no accessibility impact.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given any repository, with or without `.aiops/`, when the agent runs `sdlc unbind codex` or `sdlc unbind
  opencode` under Claude Code, Codex CLI or OpenCode, then the command is refused before it runs, nothing is removed or
  changed, and the message says why and gives the exact command for the human to run in their own terminal.
- **AC-2**: Given the same agent, when it writes the command in a form that hides it (a full path to `sdlc`, options,
  quotes, a variable in place of the harness name, a `cd` into another repository first), then it is refused as well,
  to the same extent as the existing human-only commands; a script or an interpreter that runs it stays a documented
  gap.
- **AC-3**: Given a bound repository, when the human unbinds any of the four harnesses in their own terminal, or the
  agent runs `sdlc unbind claude` or `sdlc unbind gemini`, reads the usage or help, or searches for the word `unbind`,
  then each behaves as before; only text that spells out the full refused command, or that the guard can't tell from it
  (R-5's table), is refused too, as for the existing human-only commands.
- **AC-4**: Given a reader of the threat model, the README, the changelog or `sdlc why G-GATE-07`, when they look up
  what the agent may unbind, then each says which `unbind` commands are refused, and the threat model and README also
  say which routes stay open.

## Data model
None (no changes)

## API contracts
No HTTP endpoint or CLI command changes. The contracts are the guard's decision and its message.

**Contract 1, the recogniser** [AC-1, AC-2, AC-3]. A new `_unbinds(cmd, plain)` in `guards/human_only.py` returns
`codex`, `opencode`, `<harness>` (refused, but the name can't be read) or `""` (not refused by this rule). It is one
forward pass over the words, not a regex over the line: `UNINSTALL_RE`'s form is quadratic on a run of `-/sdlc` words,
and its tail stops at a newline.

1. *Fast exit.* No `unbind` in `plain` and no line continuation in `cmd`: `""`.
2. *Readings.* `plain` (quotes and backslashes removed, as today) and, only when `cmd` holds a line continuation, the
   command with continuations joined first. Neither replaces the other: joining hides a command after `echo a\\⏎`, and
   not joining hides `unbi\⏎nd`. Each is also read with every innermost `$(…)` and `` `…` `` replaced by `$`, so
   `$(which sdlc) unbind codex` reads `$ unbind codex`. That makes at most four readings.
3. *Words.* A newline, a run of `;&|<>`, or a run of anything else but whitespace. `;`, `&` and `|` end the simple
   command. A redirect, its target and its descriptor number are skipped.
4. *Command word.* Either `sdlc`, alone or after a character other than a letter, digit, `_`, `.` or `-` (so a path,
   `(`, a backquote, `=`), or a word the guard can't read: one holding `$`, a backquote, `*`, `?`, `[` or `{`. Option
   words may follow. The next word must be exactly `unbind`. After `sdlc` a newline counts as a space, as in the
   existing patterns. After an unreadable word, a newline or a redirect ends the match, so a heredoc line that starts
   with "unbind codex" isn't read as a command.
5. *Harness word*, the first word after `unbind`:
   - it starts with `codex` or `opencode` at a word boundary: that name;
   - it could expand to one of them: `<harness>`. Everything from its first `$`, backquote, `{`, `[` or `(` counts as
     `*`, then `*` and `?` are matched against the two names. So `$h`, `{codex,}` and `co*` match; `*.md` and
     `docs/$x` don't;
   - anything else, an option included: not refused. `unbind` takes exactly one argument (`cli.py:1100`), so
     `sdlc unbind --x codex` only prints the usage.
   - When the command word *and* the harness are both unreadable, the reading must also name `sdlc`, `codex` or
     `opencode`. Otherwise `$TMUX_BIN unbind $key` would be refused.

| The agent's command | Decision | By |
|---|---|---|
| `sdlc unbind codex`, `/p/bin/sdlc -x unbind opencode`, `"sdl\c" 'unbind' "codex"` | refused | new |
| `cd /other && sdlc unbind codex`, `sudo -u me sdlc unbind codex`, `bash -c 'sdlc unbind codex'`, `echo 'sdlc unbind codex' \| sh` | refused | new |
| `$s unbind codex`, `$(which sdlc) unbind codex`, `bin/sdl? unbind codex`, `s=sdlc; h=codex; $s unbind $h` | refused | new |
| `sdlc unbind $h`, `sdlc unbind {codex,}`, `sdlc unbind co*`, `sdlc unbind 2>/dev/null codex`, `sdlc unbind \⏎ codex` | refused | new |
| `sdlc unbind codex --dry-run` (no such option: it would print the usage) | refused | new |
| `grep -rn "sdlc unbind codex" docs`, `grep -n "sdlc unbind" $f`, `grep -n "sdlc unbind" *` | refused, false positives | new |
| `sdlc $x codex` | refused | `ENGINE_RES[3]` |
| `f() { sdlc unbind "$1"; }; f codex` | refused | `ENGINE_RES[4]`, and new |
| `alias u='sdlc unbind'; u codex` | refused | `ENGINE_RES[5]` |
| `echo codex \| xargs sdlc unbind` | refused | `ENGINE_RES[6]` |
| `python3 -m sdlc_engine.cli unbind codex` | refused | `ENGINE_RES[9]`, with its own message |
| `sdlc unbind claude`, `sdlc unbind gemini`, `sdlc unbind`, `sdlc unbind; codex exec hi`, `sdlc bind codex`, `sdlc why G-GATE-07` | allowed | |
| `grep -rn "sdlc unbind" docs`, `grep -rn "sdlc unbind" docs/*.md *.md`, a commit message "unbind codex is refused", the usage line `sdlc unbind <claude\|codex\|gemini\|opencode>` in a heredoc | allowed | |

`ENGINE_RES[1]` and `[2]` and `_dynamic_engine_call` read an unreadable command word only before `HUMAN_SUBS`, which
doesn't hold `unbind`, so step 4 covers those forms. This table and the timings below come from a throwaway prototype
of these steps run against the current guards; its cases are the plan's first failing tests.

**Contract 2, the message** [AC-1]. Rule `G-GATE-07`, through `_block`, exit 2, as any refusal:

```text
BLOCKED [G-GATE-07] by zouj-ai-sdlc: `sdlc unbind codex` removes the files that make Codex call these guards, so later
sessions there would run unguarded; it is human-only.
Procedure: ask the human. If they want it, they run this in their own terminal, in the repository to unbind:
<python> -I <engine>/bin/sdlc unbind codex. If the command only mentions it, leave out `sdlc` or the harness name, or
write the text with the Edit/Write tool. (details: `sdlc why G-GATE-07`)
```

- *Which engine it names:* the one judging the call, through `engine_record.engine_command("unbind", harness)`: this
  interpreter and `<engine>/bin/sdlc`, or `-m sdlc_engine.cli` when installed without one. It is never read from the
  repo's launcher, `PATH` or the command.
- *An older judging engine can't print a wrong command:* one without this rule doesn't refuse, and every one that has
  it also has 0053's machine-local ledger, which it can unbind whatever engine wrote it. An engine that the repo is
  bound to but that is gone doesn't matter either: the judging engine is running.
- *Which repository:* the message says "in the repository to unbind" and names no path. After a `cd` the guard can't
  always know it, and text from the agent's command never goes into a line the human pastes.
- *Unreadable name:* the command ends in `'<harness>'`, quoted; pasted as it is, `unbind` refuses it as unknown.
- *Several in one command:* the first is named.
- *If the command can't be built:* the message falls back to `sdlc unbind <harness>`. The refusal stands either way.

**Contract 3, unchanged** [AC-1, AC-3]. `sdlc unbind`'s arguments, output, exit codes and marker check
(`projections.py:2258`), and what the other G-GATE-07 forms decide and print.

## Security & data-leak flags
No new data is read, stored or sent. The audit log keeps recording only the rule id and the program's name.

1. **What still gets through** [AC-2, AC-4]. Risk: a Codex agent unbinds by a route the text doesn't show, and later
   sessions run unguarded. → Mitigation: none locally, since Codex sets no marker; under Claude Code and OpenCode
   `run_unbind`'s marker check is the second layer for a repository with `.aiops/`. CI's approval audit doesn't depend
   on local hooks. "Left open by 0054" lists:
   - a script the agent writes and runs, an interpreter, text sent to a running shell with `write_stdin`;
   - a subcommand built by a glob or brace (`sdlc unbin? codex`, `sdlc {unbind,} codex`) or assembled at run time;
   - names that arrive apart from the command: `parallel sdlc unbind ::: codex`, `echo codex | xargs $s unbind`, and
     `$s unbind $h` when nothing in the command names `sdlc` or a harness;
   - a redirect target holding spaces between `unbind` and the name (`< <(echo x)`), and ANSI-C escapes in `sdlc` or
     `unbind`.

   → The human, at this gate. **Recommended: accept**, the same class as the existing human-only commands.
2. **False positives** [AC-3]. Risk: legitimate work is refused. Beyond R-5's table, a search for `sdlc unbind`
   followed by an unreadable word is refused (`grep -n "sdlc unbind" $f`, or a bare `*`), because with quotes removed it
   reads as R-3's `sdlc unbind $h`. So is an unreadable word right before the text (`` `x` unbind codex ``), and a name
   that only starts with a harness (`"sdlc unbind" codex.md`). → Mitigation: the message gives the way out, and the rule
   text names these. → The human. **Recommended: accept**; telling them apart needs the quoting, which is also what
   hides a command in `bash -c '…'`.
3. **The printed command points at agent-written code** [AC-1]. Risk: the human runs a planted engine. → Mitigation:
   the path is the running engine's. The guard has already refused to judge with an engine inside the session's project
   (`G-FAIL-07`, `bash.py:185`), and it protects that engine from the agent's writes (`G-TOOL-01`, `G-TOOL-02`).
   Printing the bound engine instead would mean trusting a file in the project. Two residuals: under `make dev` in this
   repository the engine is the project's own `lib/` (0053 flag 5), and the agent relays the message, so it could show
   the human another command. → The human. **Recommended: accept both**; the first is this repository only, the second
   is true of every refusal.
4. **A local path in the message** [AC-1]. Risk: the home directory's name reaches the agent's transcript. →
   Mitigation: none needed; `unbind`'s own refusal prints the same path today. → Decided here.
5. **Availability** [AC-3]. Risk: a slow or failing check blocks every shell command. → Mitigation: linear, no file,
   process or import on an allowed call. The prototype took at most 33 ms on any of 17 hostile shapes at the 65,536-byte
   cap; the watchdog stays over it. An error in the check blocks the call, as for every guard. → Decided here.

## Architecture
**Where the check sits.** In `_human_only` (`guards/human_only.py:479`), right after the `uninstall` check and before
the copy and generic G-GATE-07 refusals, so its message wins where both match. `_check_bash` calls `_human_only` before
it looks at `.aiops/` state (`guards/bash.py:233`). All three harnesses reach it in every repository: Claude Code
through `engine.sh pre-bash`, Codex and OpenCode through `_gate` (`adapters/codex.py:355`), which skips only
`pre-edit` without `.aiops/`. One change covers them, so the adapters and `core/` stay untouched.

**The second layer stays exactly as it is** (R-6). `projections.run_unbind`'s marker check catches a script under
Claude Code and OpenCode, where the guard sees only the script's name. Extending it to Codex needs a marker Codex
doesn't set (out of scope).

**Cost.** An allowed command without `unbind` or a line continuation pays one or two substring tests. `engine_record`
is imported inside the refusal only (about 1 ms, one new module), so `tests/test_engine_record.py`'s
`test_not_loaded_by_hooks` still holds. The sentences saying no hook loads it (its docstring, `engine_roots.py:18`,
the module map in `docs/architecture.md`) become "only to word a refusal".

**What the plan must update.**
- `tests/fixtures/guards-v0.4.3.json`: the new `sha256` of `_human_only`, and the new definitions and names;
  `guards-layout.json`: the new names; `guards/__init__.py`: their re-exports. `_check_bash` doesn't change.
- `ENGINE_RES`, `HUMAN_SUBS` and `UNINSTALL_RE` don't change, so neither do the indices pinned by
  `tests/test_human_only_0052.py` (`HITS`) or by `_check_bash`'s `{7, 8, 9}`.
- `guard-corpus.json` holds no `unbind`: no recorded decision changes.

**Alternatives.**
- *Add `unbind` to `HUMAN_SUBS`.* Why not: it would refuse `unbind claude`, `unbind gemini` and every search for
  `sdlc unbind`, and print the generic message.
- *A regex like `UNINSTALL_RE`.* Why not: it can't skip redirects or judge an unreadable name without growing several
  patterns, and it is quadratic on some inputs.
- *Refuse in the Codex adapter only.* Why not: a rule of its own in an adapter, which adapters don't have, and the
  other harnesses would keep only the marker.
- *Read the bound engine from the repo's launcher for the message.* Why not: flag 3.
- *Tokenize with `segments(tokenize(cmd))`.* Why not: it keeps `bash -c '…'` as one word, so it would need the text
  pass as well.

**ADR.** None needed: this applies ADR 0004 (human-only text checks run in every repository) to one more command.

## Rollout & rollback
- **Rollout.** No flag, setting or migration. The refusal reaches a machine with the next engine release, per harness:
  a Codex or OpenCode launcher runs the engine recorded in it, so the human upgrades that package and runs
  `sdlc repair`, as after any upgrade (`README.md:216`); the Claude Code plugin follows its own version. Until then that
  harness behaves as today, so the changelog tells Codex users to upgrade [AC-1, AC-4].
- **Order.** Failing tests, the guard with its fixtures, then rule text and documentation, in one pull request.
- **Rollback.** `git revert -m 1 <merge commit>` and a patch release. Nothing stored depends on it, so an older engine
  works with the same repositories.
- **To watch.** No telemetry exists. Locally, `G-GATE-07` lines in `.aiops/logs/audit.jsonl`; from users, reports of
  refused searches or commit messages (flag 2).

## Open questions
None. The human answered the intent's two questions on 2026-12-30: only `codex` and `opencode` are refused (R-1, R-4),
and in every repository (R-1).
