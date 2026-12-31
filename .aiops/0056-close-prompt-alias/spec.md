---
id: 0056
title: Close the prompt alias and what 0055 left for before the release
status: Approved
risk: high             # it changes the always-on check that keeps the agent from approving its own gate: a mistake opens a gate or blocks ordinary commands in every repo
intent: ./intent.md
created: 2026-12-31
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-31T08:36:59Z
approved-via: prompt
approved-sha256: 93e3a815c87391ea2771d36a91f9d87a7d4bb63b19902a84630190d5c4a1ca60
---

# Spec: Close the prompt alias and what 0055 left for before the release

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
For anyone whose agent runs shell commands, above all under the `solo` profile, `sdlc prompt` can open a gate today: it
does what `sdlc hook prompt` does, and the guard lets it through. The five event aliases go, and the guard refuses the
agent's `sdlc prompt`, so an older installed `sdlc` can't be used for it either. A variable or a substitution as the
subcommand of a hidden `sdlc` is refused, as after a plain one. The commands that `sdlc where`, `sdlc status` and setup
print for your own terminal work from every kind of install and name no file the agent could have planted beside the
engine. Two review records get their one wrong sentence on CI corrected. This serves the [intent](./intent.md)'s five
desired outcomes.

## Requirements
- **R-1 The aliases go** [AC-1]. `sdlc pre-edit`, `pre-bash`, `prompt`, `session-start` and `post-edit` take the path of
  any unknown command: `unknown command '<name>'` and the help on stderr, exit 1. They read no input, run no hook event
  and write nothing. `sdlc hook <event>` is unchanged, and so is the retired `legacy-approvals` notice. Hook files written
  by 0.7.x keep working: `hooks/engine.sh` runs `sdlc hook <event>`, and the other launchers run their adapters.
- **R-2 The guard refuses `sdlc prompt`** [AC-1]. `G-GATE-07`, in every repository, under all three harnesses.
  - *What counts:* `prompt` as a whole word (0055's reading, so `prompt-hook` counts and `prompts` doesn't) right after
    `sdlc`, a path to it or a substitution that shows it, past options and redirects, plain or in a form 0055 reads for
    the five subcommands.
  - *On one line only:* a line end between the two separates them, unless it is a continuation. YAML with `name: sdlc` and
    `prompt:` on the next line therefore passes, though the same text with `hook:` is refused today.
  - *Not covered:* the four other aliases, which open no gate; `[0056] prompt …` in a message, `$x prompt` in quotes and
    `mode=prompt; $cmd $arg`, as `prompt` is an everyday word. The older check on engine events stays as it is: it already
    refuses `$s prompt`, `./x.sh prompt` and a path to `sdlc` that doesn't exist, and lets `make prompt` pass.
  - *Message:* the generic G-GATE-07 one, with `prompt` added to its list of commands. No test pins that text.
- **R-3 A variable as the subcommand** [AC-2]. After an `sdlc` hidden in a form 0055 reads, a word that holds `$` or a
  backquote is refused under the same rule and message, where plain `sdlc $x` is refused today. Bounds, so that ordinary
  scripts pass:
  - the word must be able to become one of the six subcommands: `$x`, `$(…)` and `appr$x` can, `0056-$x` and
    `D=$(mktemp -d)` can't;
  - a line end that isn't a continuation separates the two, as in R-2;
  - a substitution counts as `sdlc` only where a command starts: `$(which sdlc) $x` is refused, and
    `echo "found $(which sdlc) $x"` passes;
  - a script's own variable, `$sdlc $x`, keeps today's rule, as every unreadable command word does (0055 R-3).
- **R-4 The decisions** [AC-1, AC-2, AC-4]. "Today" was run on the current guards; "After" on a throwaway prototype of R-2
  and R-3. In a repository with an engine inside it, every call blocks with `G-FAIL-07` first, as today.

  | The agent's shell command | Today | After |
  |---|---|---|
  | `sdlc prompt < f`, `echo x \| sdlc prompt`, `uvx --from zouj-ai-sdlc==0.7.4 sdlc prompt`, `v/bin/sdlc prompt` (a file that exists) | allowed | **refused** |
  | the same behind a redirect, in backquotes, a here-string, a variable or `bash -c`, or split by a continuation; `$(which sdlc) prompt`; `echo prompt \| xargs \⏎ sdlc` | allowed | **refused** |
  | `sdlc hook prompt`, `$s prompt`, `./x.sh prompt`, `echo prompt \| xargs sdlc`, `python3 -I -m sdlc_engine.cli prompt` | refused | refused |
  | `x=approve; sdlc 2>/dev/null $x 0001 plan`, and with `$(echo approve)`, `$'approve'` or `appr$x` | allowed | **refused** |
  | ``echo `sdlc $x 0001 plan` ``, `bash <<<"sdlc $x …"`, `c='sdlc $x …'; $c`, `sd\⏎lc $x …`, `$(which sdlc) $x …` | allowed | **refused** |
  | `sdlc $x`, `sdlc "$@"`, `echo "sdlc $x"`, `S=bin/sdlc⏎$S status`, ``echo `bin/sdlc status` `` | refused | refused |
  | `S=$(command -v sdlc)⏎$S status` (also with `;`), `command -v sdlc >/dev/null 2>&1⏎$S status` | allowed | allowed |
  | `sdlc 2>/dev/null status $x`, `sdlc status > $x`, `sdlc 2>&1 \| tee $x`, `sdlc 2>/dev/null new $slug` | allowed | allowed |
  | `echo "sdlc: $x"`, `` `sdlc status` $x ``, `for i in 0001; do sdlc status "$i"; done`, `echo "$(command -v sdlc) $(sdlc --version)"` | allowed | allowed |
  | `make prompt`, `npm run prompt`, `sdlc new close-prompt-alias`, `sdlc pre-bash` (R-1 makes it an unknown command) | allowed | allowed |
  | *New false positives:* a wrapper with the redirect first, `sdlc 2>/dev/null "$@"`, also in a heredoc that writes it; `which sdlc 2>/dev/null $x` and `ls sdlc 2>/dev/null $x` on one line; `time echo "$(which sdlc) $x"`; `bash -c 'echo "$(which sdlc) $x"'` | allowed | **refused** |
  | a search, message or heredoc with `sdlc prompt`, "the sdlc prompt hook", `(sdlc) prompt` or `--grep=sdlc prompt` | allowed | **refused** |
  | the same with ``the `sdlc $x` form`` or `sdlc 2>/dev/null $x` | allowed | **refused** |
  | `git commit -m 'sdlc $x is refused'`, ``'the `sdlc` prompt'`` | refused | refused |
  | "sdlc prompts", "sdlc's prompt hook", "sdlc: prompt alias", `"fix(sdlc): $x"`, ``the `sdlc` `repair` step`` | allowed | allowed |

  The prototype refused none of the 318 distinct commands in the guard corpus, nor any of the 1,603 commit messages on
  `main` that pass today.
- **R-5 The printed command** [AC-3]. `lifecycle.human_command` and setup's profile step print what 0055's
  `engine_record.engine_command` builds, each argument its own quoted word. No printed line names a `bin/sdlc`, and
  `CLAUDE_PLUGIN_ROOT` no longer chooses the path. What each caller prints, "…" being that command:

  | Where | Prints after |
  |---|---|
  | `sdlc where`, first line (`cli.py:170`); the `Your terminal:` line of `sdlc status` and the session card (`cli.py:155`) | … with no argument |
  | wiring the Makefile: `init` and `setup` (`cli.py:522`), `doctor` (`cli.py:964`), both through `human_wire_command`; the typed setup's reply (`setup.py:847`) | … `setup --stack <auto or the forced one> --yes` |
  | every "profile NOT set" reply (`setup.py:861`, `891`, `896`, `902`; `cli_hooks.py:88`, `96`) | … `setup --profile <name>` |
  | setup's profile step (`setup.py:680`), which today has no Python in front | … `setup --profile <name>` |

  - **The Python it names.** `bin/sdlc` starts under the first `python3` on `PATH`, and `engine_command` names the Python
    that runs it. Used as it is, `sdlc where` would name a project virtualenv's Python, where it names `/usr/bin/python3`
    today: weaker, as the agent can write that virtualenv. So these lines name the engine's own Python for an engine in
    its site directory, and otherwise the system's when it exists, as today (question 1).
  - **`approve_command` is removed:** nothing but one test calls it, and that test checks the line of `sdlc where` instead.
  - **G-GATE-06's text** sends the human to `<plugin>/bin/sdlc approve …`, "the exact path is in the refusal message". No
    message holds that path, and a pip, uv or pipx install has none that works. It names `sdlc approve NNNN
    intent|spec|plan` and `sdlc where` instead.
  - 0055's nine callers of `engine_command` keep their output.
- **R-6 Nothing gets weaker** [AC-4]. Everything refused today stays refused; a command that also holds a newly read form
  may now name `G-GATE-07` instead of a later rule. The 911-decision corpus replays unchanged. In `tests/test_human_only_0055.py`, eight rows of `GAPS` become refused: `sdlc prompt < payload.json`
  and the seven with a variable or substitution after a hidden `sdlc`. One row of `ALLOWED` splits: "the sdlc prompt
  hook" becomes refused, the rest of that message stays. Every other row stays, `$'sdlc' $'approve'`, `sdlc appro?e` and
  `cat f | xargs \⏎ sdlc` included.
- **R-7 Tests first** [AC-1 to AC-4]. Failing tests come before each change: each alias, with an approval phrase on its
  input and no file changed; every row of R-4, with and without `.aiops/`; `sdlc prompt` and one R-3 form through each
  harness's real hook entry; a 0.7.4 launcher of each kind still working; each caller of R-5; and the line of `sdlc where`
  pasted and run from a checkout, a plugin tree, a virtualenv, a user site and a `--target` directory, with files planted
  beside the engine and a virtualenv's `python3` first on `PATH`. The plan logs the tests that pin the old behaviour
  (`test_canonical_dispatch_and_legacy_aliases`, `terminal_command` in `test_cli.py`, the `bin/sdlc setup` checks).
- **R-8 Announcements and documentation** [AC-5].
  - *The aliases:* the two "Deprecated hook aliases" lines of `sdlc --help` go; `README.md:331` ("deprecated and will be
    removed in 0.8.0") says they are gone; `docs/roadmap.md:164` keeps only the `legacy-approvals` half.
    `COMMANDS-QUICK-REF.md:58` says they "remain available for existing plugin hook manifests": wrong, as no release's
    hooks call them. The 0.7.0 changelog entry is history and stays.
  - *The printed line:* `docs/install.md:114-117` shows the short form and says `<plugin>/bin/sdlc` stands for it. It shows
    both real forms, and says `<plugin>/bin/sdlc` exists in a plugin install or a checkout only. Texts that say
    `sdlc where` prints the plugin's path say it prints the whole command: `sdlc --help`, `README.md:100`, `160`, `381`,
    `docs/adoption.md:23`, `docs/approver-setup.md:38`, `COMMANDS-QUICK-REF.md:65`, `TROUBLESHOOTING.md:14`, `35`, `166`,
    and the skills `configure`, `setup` and `using-zouj-ai-sdlc` (sources, then `make plugin`). Commands written with
    `<plugin>/bin/sdlc` stay: they work from a plugin install.
  - *The rule:* its title in `resources/defaults/rules` lists `prompt`; `rules.md` has R-2, R-3, the newly refused mentions
    and how to reword one.
  - *`docs/architecture.md`:* the threat-model row, "Left open by 0055" and its "At a glance" row mark the alias, the
    variable after a hidden `sdlc` and the three printed paths as closed by 0056. A "Left open by 0056" entry names what
    stays: scripts and interpreters; `x=prompt; $s $x`, `sdlc pro?pt`, `$s 2>/dev/null prompt`; `$sdlc $x`;
    `env --split-string="sdlc $x …"`, `${s:=sdlc} $x …` and `y='$(' sdlc 2>'f)' $x …`; an older `sdlc` run by a route the
    text doesn't show; and what the open questions leave.
  - *`CHANGELOG.md`*, Unreleased: the removal, for scripts that call an alias; the refused mentions; the new lines; upgrade,
    then `sdlc repair` in each bound repository.
  - *Wording:* `test_documented_commands_exist` refuses an alias as inline code after `sdlc` in the README and `docs/*.md`
    unless the line says "deprecated"; those texts name "the alias `prompt`" instead. The test stays.
- **R-9 The two review records** [AC-5]. One sentence changes in each, nothing else, front matter included:

  | File | Today | After |
  |---|---|---|
  | `.aiops/0054-refuse-agent-unbind/review.md:72` | "macOS and Python 3.9 run only in CI." | "CI runs Ubuntu with Python 3.12 only: it covers neither macOS nor Python 3.9." |
  | `.aiops/0055-hidden-human-only-forms/review.md:72` | "macOS and the other Python versions run in CI." | "CI runs Ubuntu with Python 3.12 only: it covers neither macOS nor other Python versions." |

- Non-functional: linear up to the 65,536-byte cap, within the existing deadline and watchdog; no new process, file read
  or import on an allowed call; stdlib only, Python >= 3.9. `sdlc where` still reads nothing from the repository and
  starts no process. No personal data is stored and there is no user interface.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1**: Given any repository, with or without `.aiops/`, when someone runs `sdlc prompt` or one of the four other
  aliases, then they get the usual unknown-command error, no hook runs and no gate opens; when the agent under Claude
  Code, Codex CLI or OpenCode runs `sdlc prompt`, plain or in a hidden form the guard reads, then it is refused before it
  runs; and the hooks of all three harnesses, those written by 0.7.x included, work as before.
- **AC-2**: Given the same agent, when it hides `sdlc` in one of those forms and gives a variable or a substitution as the
  subcommand, then the command is refused with the same reason and procedure as plain `sdlc close`.
- **AC-3**: Given an engine in a checkout, a plugin tree, a virtualenv, a user site or a `--target` directory, when
  `sdlc where`, `sdlc status` or setup prints a command for the human's terminal, then it works when pasted (where the
  system's Python is named, it must be 3.9 or later, as today), and it names
  no file the agent could have written beside the engine, even when the agent has put one there.
- **AC-4**: Given a command that is refused today, when the agent runs it, then it is still refused; and given an ordinary
  script, such as `S=$(command -v sdlc)` with `$S status` on the next line, or `sdlc 2>/dev/null status $x`, then it
  passes as today.
- **AC-5**: Given a reader of the help, the README, `sdlc why G-GATE-07`, the threat model or the changelog, when they look
  up the aliases or the human-only commands, then they find that the aliases are gone, what is refused, how to reword a
  mention and what stays open; and a reader of the 0054 and 0055 reviews finds what CI really runs.

## Data model
None (no changes)

## API contracts
No HTTP endpoint changes. The contracts are the guard's decision, the CLI's commands and the printed line.

**Contract 1, the recogniser** [AC-1, AC-2, AC-4]. `_unbinds(cmd, plain)` keeps its name, arguments, readings and every
answer it gives today, harness answers first. `_unbind_scan` stays the only scanner, one forward pass per reading. The new
readings can only add `HUMAN_FORM`, and never end the scan, so a later `unbind` keeps its own message.

1. *Fast exit.* A text is also scanned when it holds `sdlc` together with `prompt`, `$` or a backquote.
2. *Same line.* The scan notes whether `sdlc` was read on the current line. A line end clears that note only: for the five
   and for `unbind`, a line end after `sdlc` stays a space, as today. Continuations are joined by today's readings.
3. *`prompt`.* While the note stands, a word that starts with `prompt` at a word boundary answers `HUMAN_FORM`.
4. *A word that could become one of the six.* It holds a `$` or a backquote, and what stands before its first `$`,
   backquote, `{`, `[`, `?`, `*` or `(` is empty or the start of one of the six names. Case counts, as in the CLI. So `$x`,
   `${x}ve`, `appr$x`, `?ppr$x` and `$x-0056` count; `0056-$x`, `src/$x`, `D=$(…)` and `APPR$x` don't. A glob or brace
   without `$` stays open, as in 0055.
5. *What counts as `sdlc` for step 4.* Not `$sdlc` or `${sdlc}`; not the value of an option (`--name=sdlc $image`); and
   `sdlc` at the end of a substitution only if that substitution began where a command starts. Step 3 has none of these
   limits.
6. *Where a command starts:* at the start of a line, after an operator, an opening `(` or backquote, a shell keyword or an
   assignment, and anywhere after a wrapper or a shell (`sudo`, `time`, `bash -c`) in the same command. It is tracked in the
   pass itself: `CMD_POS` would add a quadratic pattern.
7. *A substitution that ends* after `sdlc`, on an option or a redirect's target, clears the note, unless it began where a
   command starts. So `echo "$(which sdlc 2>/dev/null) $x"` passes and `$(which sdlc 2>/dev/null) $x 0001 plan` is refused.
8. *`xargs` before a continuation.* 0055's test for the five also answers for `prompt`.

`HUMAN_SUBS` and `ENGINE_RES` don't change: there, `prompt` would also match after `$x` and across lines.

**Contract 2, the refusal** [AC-1, AC-2]. `G-GATE-07`, exit 2, both variants. The reason becomes
`` `sdlc approve|close|unlock|hook|prompt|legacy-approvals` and the plugin's `hooks/engine.sh` are human-only (or hook-only). ``
The two procedures don't change.

**Contract 3, the CLI** [AC-1]. `cli.main` loses its `cli_hooks.EVENTS` branch, so an alias reaches the existing
unknown-command exit: status 1, help on stderr, standard input unread, before any lookup of the repository. The
`EVENTS` tuple has no other reader and goes too. `sdlc hook <event>`, `cli.hook` and `cli_hooks.dispatch` don't change; `engine.sh`
and the Codex and OpenCode adapters use only those.

**Contract 4, the printed line** [AC-3]. `lifecycle.human_command(*args)` takes separate arguments instead of one joined
string, and returns `engine_record.engine_command(*args, engine=…)`, which quotes each. With no argument it returns the bare
prefix. `engine_command` and its nine callers don't change; the choice of Python is made in `human_command`:

| The engine's directory | Python | Form |
|---|---|---|
| a site directory of the running Python (virtualenv, uv, pipx, system) | the running one | `<python> -I -m sdlc_engine.cli` |
| any other (checkout, plugin, user site, `--target`) | `/usr/bin/python3` if it exists, else the running one | `<python> -I -c '<USER_SITE_ENTRY>' <engine directory>` |

If neither path is known, the line falls back to `python3`, as today. The site-directory test becomes one helper in
`engine_record`, used by both functions. `CLAUDE_PLUGIN_ROOT` isn't read: the line names the directory the engine was loaded from, which for the plugin
is its own `lib/`.

## Security & data-leak flags
No data is read, stored or sent that wasn't before. The audit log keeps recording only the rule id and the program's name.

1. **What still gets through** [AC-1, AC-2, AC-5]. Risk: the agent runs an older `sdlc prompt`, or a hidden approval, by a
   route the text doesn't show. → Mitigation: "Left open by 0056" names R-8's forms and three more:
   `env --split-string="sdlc $x 0001 plan"`; `${s:=sdlc} $x 0001 plan`; and a redirect's target holding `)` after a quoted `$(`,
   `y='$(' sdlc 2>'f)' $x 0001 plan`. The first two have siblings that already pass today. Under `team` the review is the
   control; under `solo` nothing stops the prompt event of an older engine, as it checks no marker. → The human.
   **Recommended: accept**: a script the agent writes is an easier route, and stays open too.
2. **New false positives** [AC-4, AC-5]. Risk: a legitimate command is refused, in every repository. → Mitigation: only text
   that names `sdlc` is affected. Beyond R-4's rows, the prototype also refuses `ls sdlc 2>/dev/null $x`; a wrapper before
   a mention, `time echo "$(which sdlc) $x"` or `bash -c 'echo "$(which sdlc) $x"'`; and a heredoc that writes a script
   holding `sdlc 2>/dev/null "$@"`. The rule text names them and the way round, the Edit/Write tool. → The human.
   **Recommended: accept.**
3. **The printed line** [AC-3]. Risk: the human runs something the agent planted. → Mitigation: it names only a Python and
   the engine's directory, and for a plugin or checkout not the first `python3` on `PATH` while `/usr/bin/python3` exists.
   Residuals: a machine without `/usr/bin/python3`, an engine
   installed in the project (question 2), `make dev`, and an engine never recorded in a session judged by another one. → The
   human, with questions 1 and 2. **Recommended: accept.**
4. **A line that doesn't run** [AC-3]. Risk: `/usr/bin/python3` is older than 3.9, so the line fails for a checkout, a
   plugin, a user site or a `--target` install. → Mitigation: documented. The plugin's own hooks need that Python too, so a
   plugin there doesn't work at all today. → The human, with question 1. **Recommended: accept.**
5. **Availability** [AC-4]. Risk: a slow or crashing check blocks every shell command. → Mitigation: one pass, no import or
   file read on an allowed call; at most 0.27 s of CPU on any hostile shape tried at the 65,536-byte cap, and the watchdog
   stays over it. → Decided here.

## Architecture
**The guard.** All of it is in `_unbind_scan` and `_unbinds` (`guards/human_only.py:502`, `548`), plus the message text in
`_human_only` (`:616`). `HUMAN_FORM` already leads to the generic refusal there (`:656`), so `guards/bash.py`, `core/` and
the adapters don't change, and all three harnesses reach the check in every repository.

**Evidence.** A prototype with these steps inside the one scan, run on 2026-12-31, gave every row of R-4. On 0054's and
0055's lists no answer weakened, and the only new refusals are R-6's nine rows; `sdlc $x`, refused today by an older pattern,
is now read here too. It changed none of the corpus's 318 commands and none of the 1,603 commit messages. Over 7.5 million
seeded random texts, all 41,557 that the recogniser refuses today kept the same answer, and every new refusal named `sdlc`.

**The printed line.** Prototyped too: the line ran from `/` for a checkout, the same checkout under a virtualenv's Python, a
virtualenv, a user site and a `--target` directory with a planted `bin/sdlc`, all with `CLAUDE_PLUGIN_ROOT` pointing elsewhere.
Real uv, pipx and plugin installs weren't run. `session-start` prints the line only while no profile is
chosen, and only then loads `engine_record`: 1 ms, up to 9 ms on a first run. The import stays inside `human_command`, so
`test_not_loaded_by_hooks` holds; no guard call loads it.

**What the plan must update.**
- *Guard fixtures:* in `tests/fixtures/guards-v0.4.3.json` the hashes and uses of `_unbind_scan`, `_unbinds` and `_human_only`,
  and the new names; `guards-layout.json` and `guards/__init__.py`, the new names. `HITS` and `ENGINE_RES`'s indices don't change.
- *Recogniser tests:* R-6's nine rows in `test_human_only_0055.py`.
- *CLI and printed-line tests:* `test_cli.py`: the help at `:37` and `:1261`, the alias test (`:169`), `terminal_command`
  (`:1090`), `:1047`, and the alias exception at `:1658`. `test_setup.py:133`, `359`, `399`, `406` and `1521`;
  `test_shell_hooks.py:442` (`approve_command`).
- *Documentation tests:* `Docs0055` in `test_docs.py` pins the alias, the variable after a hidden `sdlc`, `approve_command`
  and `human_command` as open: keep the words, marked closed. `test_documented_commands_exist` refuses `` `sdlc prompt` ``
  as inline code in the README and `docs/*.md` unless the line says "deprecated": reword, or change that test.
- *Generated files:* `make plugin` after the rule and skill edits. The three skills of R-8 are in `resources/skills/`; no
  canonical skill changes.

**Alternatives.**
- *A second function for the two new readings,* as in the first prototype. Why not: the two scanners would drift, and the
  intent asks for one.
- *Add `prompt` to `HUMAN_SUBS`.* Why not: it would refuse `$x prompt` in quotes and YAML with `prompt:` on the next line,
  and it changes pinned patterns.
- *Choose the Python inside `engine_command`.* Why not: `bind` must name the Python that runs the engine, as it records it
  in the launcher, and 0055's callers would change.
- *Keep the aliases and check the agent's markers.* Why not: real hooks carry the same markers, and Codex sets none.

**ADR.** None needed: this applies ADR 0004 to one more command and carries out an announced removal.

## Rollout & rollback
- **Rollout.** No flag, setting or migration. It reaches a machine with the next engine release; for Codex and OpenCode the
  human then runs `sdlc repair`, as after any upgrade. An older `sdlc` left on the machine keeps its aliases; the upgraded
  guard is what refuses them [AC-1, AC-5].
- **Order.** Failing tests first, then the guard with its fixtures, the aliases, the printed line, and the documentation with
  the two review records, in one pull request. The guard comes before the aliases, so no commit has neither.
- **Rollback.** `git revert -m 1 <merge commit>` and a patch release. Nothing stored depends on it.
- **To watch.** `G-GATE-07` lines in `.aiops/logs/audit.jsonl`; reports of refused scripts or messages (flag 2) and of a
  pasted line that fails (flag 4).

## Open questions
- [ ] **1. Which Python do the printed lines name for a plugin or a checkout?** (the human) The intent says to reuse
  `engine_command`, which names the Python that runs the engine: from `bin/sdlc`, the first `python3` on `PATH`, perhaps a
  project virtualenv's. **Recommended: `/usr/bin/python3` when it exists, as today**, and the running one otherwise. The
  catch, also as today: the line fails where the system's Python is older than 3.9.
- [ ] **2. What does `sdlc where` print for an engine installed inside the project,** such as the project's own `.venv`?
  (the human) The agent can change that engine and its Python, so no line for it is safe. **Recommended: print the line and
  document it**: the guards already block every call in that session (`G-FAIL-07`), and `sdlc where` reads nothing from the
  repository. The alternative refuses with that reason, and needs an exception for this repository's own checkout.
- [ ] **3. Accept the new false positive on wrapper scripts?** (the human) `sdlc 2>/dev/null "$@"` passes today and would be
  refused, as `sdlc "$@"` already is. The guard can't know what `"$@"` holds. **Recommended: accept and document it.** A
  script file that already holds the line runs as before; writing one through a heredoc is refused, and with the Edit/Write
  tool it isn't.
