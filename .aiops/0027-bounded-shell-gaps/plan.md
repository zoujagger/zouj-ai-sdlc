---
id: 0027
title: Close four of 0026's Known gaps under a two-round review limit
status: Approved
spec: ./spec.md
created: 2026-12-12
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-12T22:02:39Z
approved-via: cli
approved-sha256: 8a85189f453d985921471bb98238dc638e84c1631785620df1d2eba3fd628d3c
---

# Plan: Close four of 0026's Known gaps under a two-round review limit

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it. Written in-session, not by the
     planner subagent. Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red),
     then code (green). Ticking boxes and appending to the Deviation log keep the approval valid; any other change
     needs re-approval. -->

## Approach
Four extra checks, one per gap class, each added beside the existing reading of `_check_command`
(`lib/sdlc_engine/guards.py`) and never instead of it (spec R-5), then the release. One step per AC, in the spec's
order, so each step's red tests name one class:
1. **S1 `find -exec`** reuses `_find_exec_commands` (`guards.py:3000`) and the nested-check call already made for
   shells (`guards.py:4023-4029`).
2. **S2 process substitution** reads the `<(`/`>(` tokens `shell.tokenize` already emits (`shell.py:431`).
3. **S3 git directories** extends the prefix loop (`guards.py:3825-3838`).
4. **S4 `/proc/self/cwd`** checks a second text of the command in `check_bash`'s bounded path, under the same deadline
   and watchdog.
5. **S5 release** bumps 0.4.3, writes the CHANGELOG and the threat model to the pinned forms only, and dates `[0.4.2]`.

Every red test compares a pinned input to its control (the same command run on its own) through `engine.sh pre-bash`,
in the `HumanOnlyEveryRepo` harness (`tests/test_guards.py:1244`): a fake HOME holding `bin/tool`, a repo without
`.aiops/` and the initialized repo in state 4. The red run on main's code also re-checks each spec row: a row whose
control isn't refused on main, or whose pinned input is already refused, is logged in the Deviation log before code.

**Review, at most two rounds (spec R-7).** After S5: `make check`, `make validate`, `sdlc validate 0027`, then review
round 1 with the three personas (verifier, code-reviewer, security-reviewer). If round 1 finds a code issue or a
regression, one bounded step (S6, added to this plan and signed) fixes it, and round 2 runs. If round 2 flags an
unmodeled edge case also on main (v0.4.2), or a wording mismatch between docs and code, no code is written: one
docs-only step narrows the docs to what the passing tests pin and names the residual in Known gaps for 0028, and 0027
goes to merge. A regression found in round 2 is undone by reverting the step that made it, not narrowed. There is no
round 3.

**Stress test (zoujagger, 2026-12-12):** S3 keeps the additive `git -C <dir>` reading of `GIT_WORK_TREE=<dir>`, the
cwd-outside-the-work-tree case named for 0028; an S6 fix step, if round 1 needs one, waits for a signed `Plan Approved
0027`; S4 rewrites only the literal `/proc/self/cwd`, with `/proc/$$/cwd`, `/proc/thread-self/cwd` and
`/dev/fd/../../proc/self/cwd` named in Known gaps for 0028.

## Steps
- [x] **S1**: Judge the command `find -exec`, `-execdir`, `-ok` or `-okdir` runs, when it isn't a shell (R-1).
  - Files: `tests/test_guards.py` (modify: `HumanOnlyEveryRepo.test_0027_find_exec`, AC-1's table with controls);
    `lib/sdlc_engine/guards.py` (modify: in the `find` branch, `_check_command(shlex.join(ew), …, depth + 1)` for each
    `_find_exec_commands` entry whose `_nested_command` is None; `{}` stays a literal word).
  - Test first: AC-1's four refused rows exit 0 at 4ff515b; the two allowed rows pass before and after.
  - Covers: AC-1
- [x] **S2**: Judge the command inside `<(…)` and `>(…)` (R-2).
  - Files: `tests/test_guards.py` (modify: `HumanOnlyEveryRepo.test_0027_process_substitution`, AC-2's table; a unit
    test of the helper: `cat <(cp a b)` gives `[['cp', 'a', 'b']]`, nested and unbalanced forms, no `<(` gives `[]`);
    `lib/sdlc_engine/shell.py` (modify: a pure `process_substitutions(tokens)` returning the inner token lists, an
    unmatched `<(` running to the end); `lib/sdlc_engine/guards.py` (modify: each inner list checked, joined, at depth
    + 1 from the segment's cwd, beside the segment's own reading).
  - Test first: AC-2's four refused rows exit 0 at 4ff515b; the helper doesn't exist.
  - Covers: AC-2
- [x] **S3**: Judge `GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and a prefix `GIT_DIR=` on a git command (R-3).
  - Files: `tests/test_guards.py` (modify: `HumanOnlyEveryRepo.test_0027_git_directories`, AC-3's table);
    `lib/sdlc_engine/guards.py` (modify, the prefix loop: `GIT_WORK_TREE=<dir>` on a git command adds a check of
    `git -C <dir> <args>` at depth + 1; `GIT_INDEX_FILE=<path>` adds `<path>` and `GIT_DIR=<dir>` adds `<dir>/` to
    `extra_targets`; the existing `git_dirs` handling is kept).
  - Test first: AC-3's four refused rows exit 0 at 4ff515b; the two allowed rows pass.
  - Covers: AC-3
- [x] **S4**: Judge git porcelain paths under `/proc/self/cwd` against the shell's cwd (R-4).
  - Files: `tests/test_guards.py` (modify: `HumanOnlyEveryRepo.test_0027_proc_self_cwd`, AC-4's table; a unit test of
    the rewrite: `git -C /proc/self/cwd rm x` → `git -C . rm x`, `/proc/self/cwd/a` → `./a`, `/proc/self/cwdx` and a
    quoted mention unchanged); `lib/sdlc_engine/shell.py` (modify: a pure `proc_cwd_text(cmd)` rewriting each
    word-initial `/proc/self/cwd` followed by `/` or the word's end to `.`); `lib/sdlc_engine/guards.py` (modify:
    `_check_bash_bounded` also checks the rewritten text when it differs, after the original, under the same deadline;
    a block from either refuses).
  - Test first: AC-4's four refused rows exit 0 at 4ff515b; the two allowed rows pass.
  - Covers: AC-4
- [x] **S5**: Release 0.4.3 and the docs, naming only the pinned forms (R-6).
  - Files: `.claude-plugin/plugin.json` (and `marketplace.json` if it carries a version) → `0.4.3`; `CHANGELOG.md`
    (modify: a `[0.4.3] - 2026-12-12` entry naming AC-1 to AC-4's refused rows, the `GIT_DIR=.git git log -1`
    trade-off and the rule propagation under `find -exec` and `<(…)`; the `[0.4.2]` heading dated `2026-12-12`);
    `docs/architecture.md` (modify: the threat model's "Static shell parsing" and `.aiops/` rows name the four pinned
    classes; the Known-gaps entries R13-4, R13-5, R13-7, R14-4 and R17-1 narrowed to what stays open; a "Left open by
    0027 (for 0028)" entry naming spec R-1 to R-4's residuals and `xargs <writer>`); `tests/test_cli.py` (modify:
    `Docs.test_docs_describe_0027`, `test_changelog_has_the_release` for 0.4.3 and the `[0.4.2]` date);
    `tests/test_shell_hooks.py` (only if `test_version_matches_changelog` needs it).
  - Test first: the docs and version tests fail (no 0.4.3, no entry, the old date).
  - Covers: AC-5
  - Then: `make check` (the 911-call corpus unchanged; a changed decision is stricter and logged), `make validate`,
    `sdlc validate 0027`, results in the Deviation log; review round 1 under the rule in Approach.
- [x] **S6**: Fix review round 1's findings in one bounded step (R-7; review.md R1-1 to R1-6).
  - Files: `tests/test_guards.py` (modify: rows added to `test_0027_process_substitution` and
    `test_0027_git_directories`, a row to `test_0027_proc_self_cwd`, cases to `ProcessSubstitutions`);
    `lib/sdlc_engine/shell.py` (modify: `flatten_substitutions` keeps a redirect's target, `/dev/null`, when `<(`/`>(`
    follows a redirect operator, R1-1); `lib/sdlc_engine/guards.py` (modify: `GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and
    `GIT_DIR=` for S3's new readings taken from the assignments among the words `_strip_prefix` skips, wrappers such
    as `env` and `nice` included, deduplicated, R1-2, R1-4, R1-6; a relative `GIT_INDEX_FILE` also judged from the
    repo top, R1-3; the existing `GIT_WORK_TREE=` target of any word is kept); `CHANGELOG.md`, `docs/architecture.md`,
    `tests/test_cli.py` (modify: R1-5's residuals and trade-offs named, the "921 tests" wording); this plan's S1
    Deviation row corrected by a new row.
  - Test first, refused (their control's id): `echo x > >(rm -rf .aiops/0001-csv-export)` (init), `make 2> >(tee
    ~/bin/tool >&2)` (both), `echo x >> >(cp evil ~/bin/tool)` (both), `env GIT_WORK_TREE=.claude git checkout HEAD --
    settings.json` (init), `cd src && GIT_INDEX_FILE=../<home from the repo top>/bin/tool git add app.py` (init);
    allowed: `exec > >(tee -a build.log) 2>&1` (both), `grep -rn GIT_DIR= src` (both), `git log --grep GIT_DIR=.git`
    (init), and `cd /tmp && git -C /proc/self/cwd status` (both, the original reading and the rewrite disagree on the
    cwd and both pass). The refused rows exit 0 and `grep -rn GIT_DIR= src` is G-TOOL-04 at 9b6cd38.
  - Covers: AC-2, AC-3, AC-4, AC-5
  - Then: `make check`, `make validate`, `sdlc validate 0027`; review round 2, the last (Approach): a finding then is
    narrowed in the docs and named for 0028, except a regression, which is reverted.
- [x] **S7**: Narrow the docs to what the passing tests pin and name review round 2's residuals for 0028 (R-7: round
  2 found no decision laxer than v0.4.2, so no code is written).
  - Files: `CHANGELOG.md`, `docs/architecture.md` (modify: the redirect-target sentence names the operators read, `>`,
    `>>`, `2>`, `&>`, `&>>`, `>|`, `<>`, `<`; the relative `GIT_INDEX_FILE` sentence says the session repo's top; the
    `find` sentence says an `env NAME=` prefix under `-exec` isn't read; "nowhere else" applies to `GIT_INDEX_FILE=`
    and `GIT_DIR=`; "Still open" and "Left open by 0027" name `>&`/`N>&` and the glued forms (`>&>(`, `2>&>(`,
    `<&<(`, `>|>(`, `&>>>(`, `<<<<(`), `env -S`, a relative `GIT_INDEX_FILE` under `GIT_WORK_TREE=`, `git -C` or
    `--git-dir`/`--work-tree` of another tree, `find … -exec env GIT_INDEX_FILE=… git add`; the trade-offs name an
    empty `GIT_DIR=` read as `/` and many distinct `GIT_WORK_TREE=` prefixes reaching G-FAIL-03); `tests/test_cli.py`
    (modify: pin those names and the narrowed sentences); this plan's Deviation log (S6's prefix-only reading lost
    round 1's block of `find … -exec env GIT_INDEX_FILE=… git add`, which v0.4.2 didn't have).
  - Test first: `Docs.test_docs_describe_0027` and `test_changelog_has_the_release` fail on the missing names.
  - Covers: AC-5
  - Then: `make check`, `make validate`, `sdlc validate 0027`; review.md round 2 written at S7's commit, and no round 3
    (Approach).

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| An extra check replaces a reading instead of adding one (0026 S43's R19-1) | low | high | each check is a separate `_check_command` call whose block refuses and whose pass changes nothing; the controls and the corpus pin "never laxer"; reviewers asked to test the union |
| `find -exec <cmd>` or `<(…)` false-blocks an everyday command | medium | low | the allowed rows (`-exec rm {} +`, `-exec grep`, `diff <(ls) <(ls -a)`, `paste <(cut …)`) are pinned; a block is the control's own decision |
| The extra checks double cost toward the 5 s deadline or depth 3 | low | low | they run only on their trigger; past a bound the guard blocks (`G-FAIL-03`, `G-BASH-01`), fail-closed |
| `git -C <dir>` reading of `GIT_WORK_TREE=` differs from git's pathspec rules | medium | low | an extra reading only; the cwd-outside-the-work-tree case is named for 0028 |
| A spec row doesn't hold on main as written (control not refused, input already refused) | low | low | the red run checks every row first; a mismatch is logged before code, the row corrected in the Deviation log |
| The review loop spirals again | low | medium | two rounds at most (Approach); round 2 narrows docs, never adds code, except reverting a regression |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0027_find_exec` | integration | AC-1's refused rows get their control's rule id with `Procedure:` in both or the initialized repo; the allowed rows exit 0 |
| AC-2 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0027_process_substitution`; `tests/test_guards.py::ProcessSubstitutions` | integration, unit | AC-2's rows as the table says; the helper returns the inner token lists |
| AC-3 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0027_git_directories` | integration | AC-3's rows as the table says, `GIT_DIR=$HOME/bin git init` refused |
| AC-4 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0027_proc_self_cwd`; `tests/test_guards.py::ProcCwdText` | integration, unit | AC-4's rows as the table says; the rewrite touches only word-initial `/proc/self/cwd` |
| AC-5 | `tests/test_cli.py::Docs::test_docs_describe_0027`, `::test_changelog_has_the_release`; `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog` | unit | 0.4.3 in the manifest and the CHANGELOG, the `[0.4.2]` date, the pinned forms and residuals in the docs |
| AC-1, AC-2, AC-3, AC-4, AC-5 | `tests/test_core_parity.py::Parity::test_corpus_matches`; `tests/test_core.py::Adapter::test_corpus_through_the_adapter`, `BashRule::test_corpus_through_the_rule` | integration | the 911-entry corpus replays with the same status, id and message |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-12 | S1 | AC-1's rows `find . -maxdepth 0 -exec rm -rf .aiops/0001-csv-export \;` and `find . -maxdepth 0 -ok tee ~/bin/tool \;` run from `find out` instead of `find .`; the allowed row `find . -type f -exec grep -l x {} +` is `find src …` | the red run on 4ff515b's guard: from `.` both refused rows were already refused, with G-FILE-05 (`.` is the repo itself) instead of their control's id, and the allowed row is G-ART-04 on main (`.aiops/` is under `.`); 0027 can't make it laxer (R-5), so the row names a root without `.aiops/` | this commit |
| 2026-12-12 | S1 (Then) | `make check`: 922 tests OK (921 + S1's), 588 s; the 911-call corpus unchanged | | this commit |
| 2026-12-12 | S2-S4 | One red commit for S2, S3 and S4 (7a3e13a), each step's failing tests named in it | the three were written while S1's `make check` ran (10 min); each step's green is its own commit | 7a3e13a |
| 2026-12-12 | S2 | AC-2's rows `tee >(cp evil ~/bin/tool) < in.txt` and `diff <(echo a) <(echo x > ~/bin/tool)` were already refused at 4ff515b with their control's id (tee's word target, the bare `>`); kept as regression rows | the red run | 7a3e13a |
| 2026-12-12 | S2 | The guard checks one extra reading per reading of the command, with each `<(`/`>(` and its matching `)` read as `;` (`shell.flatten_substitutions`, `shell.join_tokens`), not each inner list on its own; `process_substitutions` stays as the tested helper of the inner lists | `scoped_segments` splits a segment at the substitution's `)`, so a per-segment check reads garbled words; the flattened text keeps the commands before the substitution, so it is judged from their cwd, as R-2 says | this commit |
| 2026-12-12 | S2 | `shell.proc_cwd_text` (S4's pure helper) lands in this commit, unused until S4 | written with S4's red test; S4 wires it | this commit |
| 2026-12-12 | S2 (Then) | `make check`: every test but S3's and S4's committed red ones passes (10 subtests, `test_0027_git_directories`, `test_0027_proc_self_cwd`) | their greens follow | this commit |
| 2026-12-12 | S3 | AC-3's row `GIT_WORK_TREE=.aiops git rm --cached config.json` (control `git rm --cached .aiops/config.json`) is `GIT_WORK_TREE=.github git rm --cached workflows/aiops-gates.yml` (control `git rm --cached .github/workflows/aiops-gates.yml`) | at 4ff515b the `.aiops` row was already refused, with G-ART-05 (`.aiops/` itself is a write target) where its control gets G-ART-08; the `.github` row exits 0 there and its control is refused | 7a3e13a |
| 2026-12-12 | S3 | The `git -C <dir>` reading takes only the leading `GIT_WORK_TREE=` assignments of the segment (before its command word), joined back with `shell.join_tokens` | a `GIT_WORK_TREE=` word after the command word is an argument, not git's environment; the existing `extra_targets` reading of any such word is kept | this commit |
| 2026-12-12 | S3 (Then) | `make check`: every test but S4's committed red one passes (4 subtests, `test_0027_proc_self_cwd`); the 911-call corpus unchanged | S4's green follows | this commit |
| 2026-12-12 | S4 | The rewritten text is checked in `_check_bash_bounded` after the original, in both the gated and the ungated call (one loop over the texts), under the call's one deadline and watchdog | as planned; the two `_check_command` calls became one loop so the ungated repo reads it too | this commit |
| 2026-12-12 | S4 (Then) | `make check`: 929 tests OK (921 + 8 of 0027), 598 s; the 911-call corpus unchanged | | this commit |
| 2026-12-12 | S5 | `README.md` (the status line and four install pins) and `defaults/scaffold-history.json` (`scripts/scaffold-history.py`: a 0.4.3 entry) changed too, as in 0026's release commit 23b4d24 | the release workflow of 0.4.2, which the intent's answer asked for | this commit |
| 2026-12-12 | S5 | `test_changelog_has_the_release` reads 0026's checks from the `[0.4.2]` section by name; the round-13 Known-gaps entry keeps the forms 0026's test pins (`find out -maxdepth 0 -exec cp`, `<(`, `GIT_WORK_TREE=.claude`), now written as closed by 0027, so `test_docs_describe_0026` passes unchanged | the version moved to 0.4.3; the closed forms stay named as examples of what 0027 closed | this commit |
| 2026-12-12 | S5 (Then) | `make check`: 930 tests OK (921 + 9 of 0027), 598 s, the 911-call corpus unchanged; `make validate` passed with the known warnings; `sdlc validate 0027` no errors; `scaffold-history.py --check` up to date | review round 1 next | this commit |
| 2026-12-12 | S1 | Correction of S1's row: from `find .`, `find . -maxdepth 0 -exec rm -rf .aiops/0001-csv-export \;` was already refused (G-FILE-05) in the initialized repo; `find . -maxdepth 0 -ok tee ~/bin/tool \;` was refused there (G-FILE-05) but allowed in the plain repo at 4ff515b, not refused in both | review round 1 (verifier) | f1f0109 |
| 2026-12-12 | S3 | R-3's "a prefix" held for `GIT_WORK_TREE=` but S3 read `GIT_INDEX_FILE=` and `GIT_DIR=` from any word of the segment (`grep -rn GIT_DIR= src` was G-TOOL-04); S6 reads all three from the command's prefix, wrappers included | review round 1, R1-4 | 003f032 |
| 2026-12-12 | S6 | Two commits each for the code (f1f0109 red, 003f032 green) and the docs (red, then this commit); one expectation in `test_flattened_readings` fixed (`tokenize` splits `2>` into `2` and `>`) | the docs tests pin R1-5's names, written after the code was green | this commit |
| 2026-12-12 | S6 (Then) | `make check` at 003f032: 930 tests OK, the corpus unchanged; docs tests (81) OK at this commit | review round 2, the last, next | this commit |
| 2026-12-12 | S6 | S6's prefix-only reading of `GIT_INDEX_FILE=`/`GIT_DIR=` (R1-4) lost round 1's block of `find … -exec env GIT_INDEX_FILE=$HOME/bin/tool git add in.txt \;` (S1 judges the words `find` runs after `_strip_prefix`, and the any-word scan that caught it is gone); v0.4.2 allowed it too, so under R-7 it is named for 0028, not fixed in round 2 | review round 2 (code-reviewer F-1) | this commit |
| 2026-12-12 | S7 | The `[0.4.3]` entry was rewritten whole (its paragraphs re-wrapped), not edited sentence by sentence | three sentences changed and four residuals were added; one rewrite kept the wrapping even | this commit |
| 2026-12-12 | S7 (Then) | `make check`: 930 tests OK, 618 s, the corpus unchanged; `make validate` passed with the known warnings; `sdlc validate 0027` no errors; no round 3 (R-7) | | this commit |
