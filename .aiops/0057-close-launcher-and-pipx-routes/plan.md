---
id: 0057
title: Close the launcher and pipx routes to a gate before the release
status: Approved
spec: ./spec.md
created: 2027-01-01
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-01T17:27:58Z
approved-via: prompt
approved-sha256: ed592f3b88bff29d548cf5bee3fd9da9065336b0b4598fc44001707b78372e95
---

# Plan: Close the launcher and pipx routes to a gate before the release

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Two readings are added to `_human_only` (`lib/sdlc_engine/guards/human_only.py:686`), each a small function beside `_unbinds`. One
finds a script run with `user-prompt-submit`. The other rewrites `pipx run … zouj-ai-sdlc` as `sdlc` and hands the text to the
checks that exist. Both only add refusals, and `_unbind_scan` isn't touched. Then the Codex prompt event
(`lib/sdlc_engine/adapters/codex.py:649`) gets its marker check, and the documentation follows.

The guard comes first because it also covers launchers that run an older engine. Each step is one commit, so one part can be
reverted without the others.

**Reused:** `EMPTY_HERE_RE`, `INNER_SUBST_RE`, `SETS_RE`, `START_WORDS`, `RUNNERS`, `UNREADABLE_WORD_RE`, `UNBIND_FD_RE` and
`SHELLS` in the guard; `approvals.agent_marker`; in the tests, `Placed` and `RouteCase` of `test_human_only_0054.py`.

**Sketch of S1 and S2,** from the prototype. The tests decide, not the sketch.

```python
def _launcher_scan(text):  # contract 1; one pass over the words
    start, runner, shell, command, target = True, False, False, "", False
    for m in LAUNCHER_WORD_RE.finditer(text):       # \n | [;&|]+ | [<>]+[&|]? | a word
        w = m.group()
        # an operator or a line end: reset, start = True (`&>` is a redirect, not an operator)
        # a redirect: skip its target; a descriptor right before one: skip
        # `(` or a backquote inside the word: a new command starts after the last one
        bare = w.rstrip(")}`")
        if bare == "user-prompt-submit" and (shell or "/" in command or UNREADABLE_WORD_RE.search(command)):
            return True
        # in a shell: `-…c` turns to start + runner; anything else stays "in a shell"
        # at a start, or after a runner: an assignment or keyword keeps it; a shell, `source` or `.` sets `shell`;
        #   a runner or python sets `runner`; any other word is the command
        # otherwise: command = "", so only the first argument counts
    return False

def _pipx_as_sdlc(text):  # contract 2; the rewritten text, or "" when nothing matched
    # for each `pipx` word: options, `run`, options with at most one value each (PIPX_FLAGS take none);
    # the first other word must be PIPX_NAME_RE, a value may be; stops at a line end or an operator
```

**Stress test** (the human's answers, 2027-01-01):
1. *Live Codex:* the human tries it by hand before the release, not before the merge: a typed phrase opens the gate in a
   throwaway repository, and the same in a Codex started inside Claude Code doesn't. The review records both as not verified
   until then.
2. *A pipx option the guard doesn't know* may take a value, so an unsure reading refuses. `pipx run --newopt ruff
   zouj-ai-sdlc $x` is a pinned false positive (S2), and `pipx run --newopt value zouj-ai-sdlc approve` is refused.
3. *Stop rule for review findings:* a form the approved spec says it reads, or an ordinary command that is refused, gets
   fixed. Any other spelling that passes is pinned in `GAPS` and documented.

## Steps
- [x] **S1**: Refuse the launcher's prompt event in the guard (R-1, contracts 1 and 3).
  - Files: `tests/test_human_only_0057.py` (create), `tests/test_human_only_0056.py` (modify), `lib/sdlc_engine/guards/human_only.py`,
    `lib/sdlc_engine/guards/__init__.py`, `tests/fixtures/guards-layout.json`, `tests/fixtures/guards-v0.4.3.json` (modify: the new
    names, and the hash and uses of `_human_only`)
  - Test first: `test_human_only_0057.py::Launcher`, `LauncherDecisions`, `LauncherRoutes` → every refused launcher row of R-4 is
    allowed on the whole guard before the change. The allowed rows pass before and after. A refused row that is already blocked
    before the change corrects R-4's "Today" and goes in the Deviation log
  - In `test_human_only_0056.py`, `test_codex_launcher_by_hand_stays_open` becomes `…_is_refused`, with the same real engine
    arguments from `.codex/hooks.json`, through the three hook entries
  - Covers: AC-1, AC-4
- [x] **S2**: Read `pipx run zouj-ai-sdlc` as `sdlc` (R-2, contract 2).
  - Files: `tests/test_human_only_0057.py`, `tests/test_human_only_0056.py` (its two `pipx` rows leave `GAPS`),
    `lib/sdlc_engine/guards/human_only.py`, `lib/sdlc_engine/guards/__init__.py`, the two guard fixtures (modify)
  - Test first: `test_human_only_0057.py::Pipx`, `PipxDecisions`, `PipxRoutes` → the refused rows pass the guard; each one's message
    must equal that of the same command with `sdlc`, for `close`, `uninstall` and `unbind codex`
  - In `_human_only`, `UNINSTALL_RE` and `_unbinds` run on the text and then on its pipx reading; patterns 0 to 6 of `ENGINE_RES` run
    on the pipx reading. Any refusal there clears `copy`, as 0055's does, so 0052's exemption lifts nothing
  - Covers: AC-2, AC-4
- [x] **S3**: The Codex prompt event approves nothing under another harness's marker (R-3, contract 4).
  - Files: `tests/test_codex_adapter.py` (modify), `lib/sdlc_engine/adapters/codex.py` (modify)
  - Test first: `test_codex_adapter.py::Prompt::test_agent_marker_approves_nothing` → with `CLAUDECODE=1`, `CLAUDE_CODE_CHILD_SESSION=1`
    or `OPENCODE=1`, the gate opens before the change. After it: exit 0, the message in `additionalContext` and `systemMessage`,
    the same `HEAD`, files and status
  - Also: no marker approves (the control); another prompt, `/zouj-ai-sdlc:setup` and a repository without `.aiops/` print nothing
    under a marker; the launcher bound by this version and the 0.7.4 fixture give the same answers; Claude Code's own prompt
    event still approves with its markers set
  - Covers: AC-3
- [x] **S4**: The rule text, the documentation and the generated tree (R-7).
  - Files: `tests/test_docs.py`, `tests/test_human_only_0057.py` (modify), `lib/sdlc_engine/resources/defaults/rules`,
    `lib/sdlc_engine/resources/defaults/rules.md`, `docs/architecture.md`, `README.md` (the Codex paragraph at `:201`), `CHANGELOG.md`
    (modify), then `make plugin`
  - Test first: `test_human_only_0057.py::RuleText::test_why` and `test_docs.py::Docs0057` → the texts aren't there.
    `Docs0056::test_left_open_by_0056` changes with them: it pins both routes as open, and "To be closed by the next intent"
  - `Docs0057` takes its examples of open forms from the `GAPS` list that S1 and S2 pin, so a documented gap is a tested one
  - Covers: AC-5
- [x] **S5**: Check the whole change, with no new behaviour.
  - Files: none, or the fixes that the checks ask for, logged as deviations
  - Run: `make check`, `make validate`, the 911-decision corpus; the new functions over the commit messages on `main`; 1,000,000 seeded
    random texts on `main`'s guard and this one, where no refusal may get weaker; the new test files on Python 3.9 if one is here
  - Covers: AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An ordinary command is refused, in every repository | Medium: both earlier intents' reviews found some | High | R-4's allowed rows, each also inside compound commands (0056's `WRAPS`); the corpus; `main`'s commit messages; S5 |
| A spelling of either route passes | High: text can't show everything | High under `solo`, as on `main` today | `GAPS` pins the known ones, the docs name them; S3 is a second check in Claude Code and OpenCode |
| A refusal of today gets weaker through the reordering in `_human_only` | Low | High | Readings only add; the corpus; S5's comparison with `main` |
| The marker check stops a real approval in Codex | Low | Medium | Only with a marker set; the message names the way out; the control tests |
| A test opens a real repository's gate | Low | High | Every run is in `RepoCase`'s throwaway repository; hand-run launcher commands are only judged |
| A slow check blocks every command | Low | High | One pass per reading, CPU tests at the 65,536-byte cap, the watchdog |
| The suite fails when run under Claude Code, as the markers are inherited | Medium | Low | `helpers.py:277` drops them; S3's tests set them explicitly |
| The installed 0.7.4 guard refuses commands of this work (`sdlc_engine` in a shell command) | High | Low | Test and fixture text goes in files by the Write tool; a refused command isn't retried another way |

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_human_only_0057.py::Launcher::test_refused`, `test_allowed_and_gaps` | unit | the reading, row by row: direct, copied, 0.7.x and hidden forms |
| AC-1 | `tests/test_human_only_0057.py::LauncherDecisions::test_refused` | integration | `G-GATE-07` with its reason and procedure, in an initialized repo, one without `.aiops/` and no repo |
| AC-1 | `tests/test_human_only_0057.py::LauncherRoutes::test_three_harnesses`; `tests/test_human_only_0056.py::Routes::test_codex_launcher_by_hand_is_refused` | integration | the same through each harness's real hook entry, with the real engine arguments |
| AC-2 | `tests/test_human_only_0057.py::Pipx::test_refused`; `PipxDecisions::test_same_message_as_sdlc`; `PipxRoutes::test_three_harnesses` | unit, integration | versions, extras, options and hidden forms, refused with `sdlc`'s own message |
| AC-3 | `tests/test_codex_adapter.py::Prompt::test_agent_marker_approves_nothing`, `test_marker_changes_no_other_prompt`, `test_approval_as_claude_code` | integration | a marker: nothing approved, the message shown; no marker: the gate opens, with both launchers |
| AC-4 | `tests/test_human_only_0057.py::LauncherDecisions::test_as_before`, `PipxDecisions::test_as_before`; `tests/test_conformance.py`; the 0054 to 0056 test files | integration | ordinary commands pass; today's refusals and the corpus are unchanged |
| AC-4 | `tests/test_human_only_0057.py::Launcher::test_bounded_at_the_cap`, `Pipx::test_bounded_at_the_cap` | performance | linear on hostile shapes at 65,536 bytes |
| AC-5 | `tests/test_human_only_0057.py::RuleText::test_why`; `tests/test_docs.py::Docs0057` | docs | what was closed, what stays open, how to reword, what the OpenCode launcher can and can't do |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2027-01-01 | S1, S2 | The full suite runs split by test class in parallel processes, not through `make test` | One run took nearly ten minutes; the same tests run, and two timing tests that fail under load are run again alone | f18fbd1 |
| 2027-01-01 | S2 | `test_docs.py` changes here, not only in S4: the `pipx` example leaves `Docs0056`'s list of open forms | That list must be a subset of 0056's `GAPS`, which S2 changes | f18fbd1 |
| 2027-01-01 | S3 | The message names the typed gate and number, `sdlc approve 0001 plan`, where contract 4 shows `NNNN intent\|spec\|plan` | The phrase already says both, so the human can paste the line; without a number it says `NNNN` | 71560fa |
| 2027-01-01 | S4 | `alias p='pipx run zouj-ai-sdlc'` isn't listed among the open forms, though spec flag 1 names it | The guard refuses the alias itself, so the form is closed; S2's tests pin it | 707622b |
| 2027-01-01 | S4 | `docs/install.md` doesn't name `pipx run` | `test_standalone_install_methods` keeps pipx out of that page, as it isn't an install method the project tests (0047); `sdlc why`, the changelog and the architecture page name it | 707622b |
| 2027-01-01 | S5 | The random comparison calls the human-only checks as `check_bash` does, without the file-system readings (the plugin's `engine.sh`, copies inside the project) | They need a real tree and are unchanged; the corpus and the decision tests cover them. 1,121,000 texts: no refusal weaker, no unrelated new one; 3,236 commit-message texts of `main` judged as before | 707622b |
| 2027-01-01 | S5 | Python 3.9 not run | No 3.9 on this machine | 707622b |
| 2027-01-01 | S1, S2 | Review round 1 rewrote `_launcher_scan` to track nesting (contract 1, step 2), and changed `_pipx_end`; `LAUNCHER_WORD_RE` is now `LAUNCHER_TOKEN_RE`, with a small class `_Words` | The security and code reviewers found forms the spec says are read and that passed: a space after a bracket, a nested `$(…)` in the path, `bash <(cat L) E`, a redirect to `$HOME/…` after the package's name; and ordinary messages with a word in backquotes before the event that were refused (the stop rule asks to fix both) | c3d9313 |
| 2027-01-01 | S1, S2 | Stricter than contracts 1 and 2: `$SHELL L E`, `$'…'` around the event or the name, and redirects between `pipx`, `run` and the name are read too. Looser than S1: `[ E = x ]`, and the words after the command of `bash -c` | Everyday spellings the reviewers showed; the rest is pinned in `GAPS` and documented | c3d9313 |
| 2027-01-01 | S1, S2 | Review round 2: both readings also take each quoted string as one word; the pipx reading passes over whatever version, address or redirect follows the name, and folds blank lines as `plain` does; list marks and tags at a line's start (`*`, `[0057]`) aren't scripts; `alias`, `export` and the like are read through; after an ordinary wrapper the first real word is the command, in place of round 1's list of search programs | The reviewers' forms (`==v0.7.4`, `A='a b' sh L E`, `bash -norc x.sh E`) passed, `* user-prompt-submit …` in a message and `python3 -m pytest . -k E` were refused, and 16,000 blank lines after the pipx form were slow. What else they showed is pinned in `GAPS` and documented | 10d10d2 |
| 2027-01-01 | S4 | `docs/install.md` changes too, though S4 doesn't list it | Its list of what is refused in every repository needed the two forms | 707622b |
| 2027-01-01 | S5 | `c3d9313`'s message says the full suite was green; one timing test of `test_core.BashRule` had failed in that parallel run and passed three times alone | It measures code this branch doesn't change | c3d9313 |
| 2027-01-01 | S1, S2 | Review round 3: an escaped character counts as part of its word; after `.` or `source` only the script's first argument is read; a word that ends in a comma or a colon is no script; any number may be a wrapper's value | `A=a\ b sh L E` passed though `A='a b' sh L E` was refused, `timeout 1e1 ./x E` passed, and `jq 'select(. == "E")'` and `open('docs/x', 'E')` were refused. The other forms the reviewers showed are pinned in `GAPS` and documented | 6fae2ec |
| 2027-01-01 | S1, S2, S4 | The last review's five forms (a quoted space inside a nested command, a line break in a quoted assignment, a substitution inside another before the package's name) are pinned in `GAPS` and documented, not read | Stress-test decision 3: each combines several unusual spellings, a near twin is already a documented gap, and a script does the same more easily. No engine change | after 6fae2ec |
