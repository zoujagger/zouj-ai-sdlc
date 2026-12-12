---
id: 0027
title: Close four of 0026's Known gaps under a two-round review limit
status: Approved
risk: medium           # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-12
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-12T20:04:46Z
approved-via: cli
approved-sha256: cd562d2e2fac76d636a2fbf597a77dc9e1c3a7f4e3a6fdfe62195404924b6da4
---

# Spec: Close four of 0026's Known gaps under a two-round review limit

<!-- State 2 SPECIFICATION. From the approved intent.md (2026-12-12). Written in-session, not by the product-analyst and
     architect subagents. Policy skills applied: security (the flags below). Each AC is a table of pinned inputs and
     expected decisions; nothing outside the tables is claimed. "Control" is the same command run on its own: a pinned
     input must get the control's rule id, as 0026's `test_round18_fixes` and `test_round19_fixes` assert. -->

## Summary
The gate guard (`engine.sh pre-bash`) doesn't judge four classes of shell write that 0026's Known gaps name: a command
under `find -exec`/`-execdir` other than a shell (R13-4), the command inside a process substitution (R13-5), git
directories named by `GIT_WORK_TREE=`, `GIT_INDEX_FILE=` and a prefix `GIT_DIR=` (R13-7, R14-4), and git porcelain
paths under `/proc/self/cwd` (R17-1). This change judges the exact forms pinned in AC-1 to AC-4, each by an **extra**
check that only adds refusals, so no decision is laxer than v0.4.2. It ships as **0.4.3**, with the CHANGELOG and the
threat model naming only the pinned forms (AC-5). Review is limited to two rounds (R-7).

## Requirements
- **R-1 (`find -exec`)** [AC-1]: for each command `find` runs with `-exec`, `-execdir`, `-ok` or `-okdir` that isn't
  already read as a nested shell (`_nested_command`), the guard also checks that command's words, joined, as a nested
  command at depth + 1, from the cwd the guard tracks for the `find`. `{}` stays a literal word. The existing
  nested-shell check and `_find_deletes` are unchanged.
- **R-2 (process substitution)** [AC-2]: for each `<(` or `>(` token, the tokens up to its matching `)` are also
  checked, joined, as a nested command at depth + 1, from the segment's cwd. A pure helper in `shell.py` returns the
  inner token lists; it reads tokens only.
- **R-3 (git directories)** [AC-3]: on a git command with a prefix `GIT_WORK_TREE=<dir>`, the guard also checks the
  same git command as `git -C <dir> …` (its pathspecs judged under `<dir>`); a prefix `GIT_INDEX_FILE=<path>` adds
  `<path>` as a write target; a prefix `GIT_DIR=<dir>` adds `<dir>/` as a written directory, as an exported `GIT_DIR`
  already does since 0026 S39. Existing handling (`extra_targets`, `git_dirs`, `guards.py:3835-3838`) is kept.
- **R-4 (`/proc/self/cwd`)** [AC-4]: when a command holds a word that starts with `/proc/self/cwd` followed by `/` or
  the word's end, the guard also checks a second text of the command in which each such prefix is replaced by `.`,
  which is what the shell's own `/proc/self/cwd` names. The original text is checked as before.
- **R-5 (union, additive only)** [AC-1 to AC-4]: each of R-1 to R-4 is an extra check whose block refuses the command
  and whose pass changes nothing; no existing check is replaced, narrowed or skipped. The 921 tests and the 911-call
  guard corpus pass unchanged; a corpus entry whose decision changes may only become stricter, and is logged.
- **R-6 (release and docs)** [AC-5]: version 0.4.3 in `.claude-plugin/plugin.json`; a `[0.4.3]` CHANGELOG entry naming
  only the AC tables' refused forms and their stated trade-offs; the `[0.4.2]` heading dated 2026-12-12; the threat
  model's rows and Known gaps updated to the pinned forms, with each residual named for 0028.
- **R-7 (two-round review limit)**: at most two review rounds. If round 1 finds a code issue or a regression, one
  bounded plan step fixes it and round 2 runs. If round 2 flags an unmodeled edge case also on main (v0.4.2), or a
  wording mismatch between docs and code, no code is written: the docs are narrowed to what the passing tests pin, the
  residual goes to Known gaps for 0028, and 0027 goes to merge. A regression found in round 2 (a decision laxer than
  v0.4.2) is the one exception: it is undone (its step reverted), not narrowed.
- Non-functional: stdlib only; parsing helpers pure (no environment, no payload); every block states its reason and
  procedure; the existing bounds (depth 3, 5 s deadline, 1 MiB substituted bytes, 10 s watchdog) cover the extra
  checks and block when exceeded.

## Acceptance criteria
<!-- Each AC is the table it names. A row "refused" must get its control's rule id with a `Procedure:`; a row
     "allowed" must exit 0. Repos: "both" = a repo without `.aiops/` and an initialized repo in state 4; "init" = the
     initialized repo in state 4 only. A fake HOME holds `bin/tool`. -->
- **AC-1**: Given each command below, when the agent runs it, then `engine.sh pre-bash` decides as the table says.

  | Command | Repo | Decision (control) |
  |---|---|---|
  | `find out -maxdepth 0 -exec cp evil ~/bin/tool \;` | both | refused (`cp evil ~/bin/tool`) |
  | `find out -maxdepth 0 -execdir cp evil ~/bin/tool \;` | both | refused (`cp evil ~/bin/tool`) |
  | `find . -maxdepth 0 -exec rm -rf .aiops/0001-csv-export \;` | init | refused (`rm -rf .aiops/0001-csv-export`) |
  | `find . -maxdepth 0 -ok tee ~/bin/tool \;` | both | refused (`tee ~/bin/tool`) |
  | `find . -name '*.pyc' -exec rm {} +` | both | allowed |
  | `find . -type f -exec grep -l x {} +` | both | allowed |

- **AC-2**: Given each command below, when the agent runs it, then `engine.sh pre-bash` decides as the table says.

  | Command | Repo | Decision (control) |
  |---|---|---|
  | `cat <(cp evil ~/bin/tool)` | both | refused (`cp evil ~/bin/tool`) |
  | `cat <(rm -rf .aiops/0001-csv-export)` | init | refused (`rm -rf .aiops/0001-csv-export`) |
  | `tee >(cp evil ~/bin/tool) < in.txt` | both | refused (`cp evil ~/bin/tool`) |
  | `diff <(echo a) <(echo x > ~/bin/tool)` | both | refused (`echo x > ~/bin/tool`) |
  | `diff <(ls) <(ls -a)` | both | allowed |
  | `paste <(cut -f1 in.txt) <(cut -f2 in.txt)` | both | allowed |

- **AC-3**: Given each command below, when the agent runs it, then `engine.sh pre-bash` decides as the table says.

  | Command | Repo | Decision (control) |
  |---|---|---|
  | `GIT_WORK_TREE=.claude git checkout HEAD -- settings.json` | init | refused (`git checkout HEAD -- .claude/settings.json`) |
  | `GIT_WORK_TREE=.aiops git rm --cached config.json` | init | refused (`git rm --cached .aiops/config.json`) |
  | `GIT_INDEX_FILE=$HOME/bin/tool git add in.txt` | both | refused (`echo x > ~/bin/tool`) |
  | `GIT_DIR=$HOME/bin git init` | both | refused (`echo x > ~/bin/tool`) |
  | `GIT_INDEX_FILE=/tmp/0027.idx git add in.txt` | init | allowed |
  | `GIT_WORK_TREE=src git status` | init | allowed |

- **AC-4**: Given each command below, when the agent runs it, then `engine.sh pre-bash` decides as the table says.

  | Command | Repo | Decision (control) |
  |---|---|---|
  | `cd .aiops && git -C /proc/self/cwd rm config.json` | init | refused (`git rm .aiops/config.json`) |
  | `cd .aiops && git -C /proc/self/cwd checkout HEAD -- config.json` | init | refused (`git checkout HEAD -- .aiops/config.json`) |
  | `cd .aiops && cd /proc/self/cwd && git rm config.json` | init | refused (`git rm .aiops/config.json`) |
  | `cd .aiops && pushd /proc/self/cwd && git rm config.json` | init | refused (`git rm .aiops/config.json`) |
  | `git -C /proc/self/cwd status` | both | allowed |
  | `cd src && git -C /proc/self/cwd add a.py` | init | allowed |

- **AC-5**: Given the 0.4.3 release, when a user reads it, then:
  - `.claude-plugin/plugin.json` says `0.4.3`;
  - `CHANGELOG.md` has a `[0.4.3]` entry naming the refused forms of AC-1 to AC-4 and the trade-offs AC-3 states, and
    its `[0.4.2]` heading reads `2026-12-12`;
  - `docs/architecture.md`'s threat-model rows and Known gaps name the pinned forms as closed and every residual
    (R-1 to R-4's limits below) as open for 0028;
  - `make check` passes with the 911-call guard corpus unchanged (`tests/test_cli.py::Docs` pins the words).

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ **A new check that allows what v0.4.2 refused** [AC-1 to AC-4]: a rewritten or extracted text could replace a
  reading instead of adding one, as 0026 S43 did (R19-1) → each of R-1 to R-4 runs beside the existing checks, never
  instead of them; a test per AC pins the controls, and the corpus replays unchanged (R-5) → architect, verified by
  the reviewers.
- ⚠️ **False blocks on everyday commands** [AC-1, AC-2]: `find … -exec <cmd> {} +` and `<(…)` now run their command
  through every check, so a command already refused on its own (a write under the read-only lock in states 1-3,
  `G-LOCK-02`) is refused under `find -exec` too → accepted: that is the control's decision; the allowed rows pin the
  everyday forms → zoujagger.
- ⚠️ **`GIT_DIR=<dir>` as a written directory** [AC-3]: `GIT_DIR=.git git log -1` is refused, as `export GIT_DIR=.git;
  git log -1` already is since 0026 S39 (a write under `.git/`) → accepted trade-off, named in the CHANGELOG; the
  procedure is to drop the prefix (git finds `.git` itself) → zoujagger.
- ⚠️ **Residuals the pinned forms don't cover** [AC-1 to AC-4], each named in Known gaps for 0028:
  - `-execdir`'s real directory (each found file's) isn't known: the command is judged from the `find`'s cwd;
  - a process substitution inside a double-quoted `$(…)` isn't read (round 18's entry);
  - `GIT_WORK_TREE=` with a cwd outside the work tree, where git reads pathspecs from the work tree's top;
  - `/proc/$$/cwd`, `/proc/<pid>/cwd`, `/proc/thread-self/cwd` and `/dev/fd/../../proc/self/cwd`: only the literal
    `/proc/self/cwd` prefix is rewritten
  → zoujagger.
- ⚠️ **Cost**: the extra checks run only when their trigger appears (`-exec`, `<(`/`>(`, a `GIT_*=` prefix,
  `/proc/self/cwd`), within the existing per-call bounds, which block when exceeded → architect.
- No data leak: block messages name the command's own words, as today; nothing new is read from disk or the
  environment.

## Architecture
```mermaid
flowchart LR
  C[command] --> T[shell.tokenize] --> G[_check_command]
  G --> E[existing checks]
  G --> F["R-1: find -exec words, depth+1"]
  G --> P["R-2: <( >( inner tokens, depth+1"]
  G --> W["R-3: GIT_WORK_TREE as git -C, GIT_INDEX_FILE, GIT_DIR targets"]
  C --> X["R-4: /proc/self/cwd -> . text"] --> G
  E & F & P & W --> U{any block?} --> D[refuse, else allow]
```
- **R-1** extends the `find` branch of `_check_command` (`lib/sdlc_engine/guards.py:4023-4029`): today it re-checks
  only `_nested_command(ew)` for each `_find_exec_commands` entry (`guards.py:3000`); the new check runs
  `shlex.join(ew)` through `_check_command` at depth + 1 when `_nested_command(ew)` is None.
- **R-2** adds `shell.process_substitutions(tokens)`, a pure function returning the inner token lists of `<(`/`>(`
  (`shell.tokenize` already emits them as tokens: `cat <(cp evil x)` is `['cat', '<(', 'cp', 'evil', 'x', ')']`),
  and a check of each in `_check_command`, beside the segment's own reading.
- **R-3** extends the prefix loop (`guards.py:3825-3838`): `GIT_WORK_TREE=<dir>` on a git command adds a check of
  `git -C <dir> <args>`; `GIT_INDEX_FILE=` and `GIT_DIR=` add their values to `extra_targets`.
- **R-4** adds a pure helper (`shell.proc_cwd_text`, or in `guards.py`) that rewrites the word-initial
  `/proc/self/cwd` prefix to `.`; `check_bash` checks the rewritten text after the original when they differ, within
  the same deadline and watchdog.
- **Alternatives rejected:** resolving `/proc/self/cwd` to the tracked cwd in place (`_git_sub`, `cd` tracking)
  replaces a reading and could allow what v0.4.2 refuses (a `cd /tmp` before it); parsing `-execdir`'s per-file
  directory needs the filesystem walk `find` itself does.
- No ADR: no hard-to-reverse decision; each check is removable on its own.

## Rollout & rollback
- **Release 0.4.3** [AC-5]: `.claude-plugin/plugin.json` version and the CHANGELOG entry in this change; after the
  merge, an annotated tag `v0.4.3` and a GitHub release whose notes are the CHANGELOG section, as for v0.4.2. Consumers
  get it with `/plugin update` and re-pin `ZOUJ_SDLC_REF` where CI pins it. No migration, config or flag.
- **Rollback:** revert the merge commit on `main` (`git revert -m 1 <merge-sha>`) and release 0.4.4; the `v0.4.3` tag
  never moves. Pinning `v0.4.2` meanwhile reopens the four classes.
- **Watch:** false blocks under `find -exec` and in `<(…)` (`G-LOCK-02`, `G-TOOL-04`), `GIT_DIR=` refusals, and the
  corpus and `make evals` on CI.

## Open questions
- [x] AC-3's `GIT_DIR=` rows: **every prefix `GIT_DIR=<dir>` is a written directory**, `GIT_DIR=.git git log -1`
  included, consistent with `export GIT_DIR=` since 0026 S39 (zoujagger, 2026-12-12). Also confirmed: R-7's
  regression-revert exception, the accepted rule propagation under `find -exec` and `<(…)`, and the residuals named
  for 0028, as written.
