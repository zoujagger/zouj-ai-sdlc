---
id: 0041
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 97d4b25760ff83a50871e26998cedd6d0a9784ff
score: 94/100
reviewers: code-reviewer, security-reviewer, verifier
created: 2026-12-20
---

# Review: Post-OpenCode cleanup and multi-harness docs alignment

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
Round 1, fresh context, `c6526e8..ce08d7e`. 0041 adds one stricter refusal to the OpenCode adapter: a shell
`workdir` in a nested git repo is refused with `G-FAIL-05`, and one whose repository git can't read is refused with
`G-FAIL-03`. It also makes `urllib.parse` lazy, rewrites the positioning in the README, CLAUDE.md, the three manifests
and pyproject, gives the README Quick start a route per harness, and audits the help text and the docs' command forms
against `cli.COMMANDS`. Nothing under `core/`, `guards/`, `claude_code.py`, `codex.py`, `codex_patch.py`, the corpus
or the conformance fixtures changed, and the conformance tests pass. Every AC is met. The findings are
documentation accuracy: one MEDIUM, where the new known-gap entry understates Claude Code's route into the nested-repo
gap, plus LOWs and NITs. None is a blocker, so the verdict is **PASS**. R1-1 should still be fixed before the merge,
because it is one sentence in the threat model's known gaps.

**Round 2**, fresh context, the delta `e816563..97d4b25` (a red tests commit `d31ccd0`, then the fix `97d4b25`).
R1-1 to R1-6 are all closed, accurately and within scope. The only code change is two refusal messages in
`_inside`. Every new branch raises, so the change only names a cause and allows nothing new. Two small findings
remain: R2-1 (LOW, the nested-repo entry names only Bash, but the Edit/Write gate takes its root from the same `cwd`)
and R2-2 (NIT, two lines in the delta are over 120 columns). The verdict stays **PASS**, at 94/100.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `lib/sdlc_engine/adapters/opencode.py:131-158` (`_inside`): skips an uninitialized repo and the top (`:140-141`), refuses outside (`:142-145`), then `machine.git(cwd, "rev-parse", "--show-toplevel")` (`:150`): no answer → `G-FAIL-03` (`:151-154`), a realpath different from the session top → `G-FAIL-05` naming the nested top (`:155-158`). `tests/test_opencode_adapter.py::Cleanup0041::test_nested_repo_workdir`, `::test_unreadable_workdir_repo`, `::test_no_module_level_urllib` pass (and `Round5`). Reviewer probes (`_inside` directly, scratch repos): `nested`, `nested/x`, `src/../nested`, `{root}/nested`, a symlink `src/link2nested` → nested, a link at the top to it, and a submodule-style `.git` file with a valid gitdir → `G-FAIL-05`; a broken `.git` file, `.git`, `.git/hooks` and a missing directory → `G-FAIL-03`; `src`, `src/deep`, `.`, `nested/..` and `.aiops` → allowed; a plain repo's `nested` → allowed. A nested repo whose `core.worktree` names the outer top is allowed, consistently: `project_root` gives the gate guard the same outer, initialized top, so the gates stay on. An inherited `GIT_DIR` only refuses more. Under Python 3.14 (`/usr/bin/python3`), importing the adapter leaves `urllib`/`urllib.parse` unloaded; under 3.12, pathlib loads it as before. No module-level `urllib` import (`:13-19`). Round 2: `_inside` (`:150-162`) now raises `G-FAIL-03` "doesn't exist or isn't a directory" before any git call, and "inside a git directory" when `--show-toplevel` fails and `--is-inside-git-dir` says `true`. `::test_missing_or_git_dir_workdir` covers this. Re-probed: repo top, `src`, `src/deep`, `nested/..`, `src/inner/..`, `.git/..` and `.aiops` → allowed; `src/inner` and a link to it → `G-FAIL-05`; a file, a dangling link, `missing` → "doesn't exist"; `.git`, a link to `.git`, `.git/hooks`, `src/inner/.git`, a nested bare repo and its `refs/` → "git directory". |
| AC-2 | ✅ met | The phrase is in `README.md:14-15` (intro) and the "Current implementation" bullet (`README.md:30-32`, the harness adapters named), `CLAUDE.md:3-4`, `.claude-plugin/plugin.json:4`, `lib/sdlc_engine/resources/.claude-plugin/plugin.json:4` (byte-identical) and `.claude-plugin/marketplace.json:9`. `pyproject.toml:8` has it without the article, and `:9` adds keywords. A grep of the R-5 files, `docs/*.md`, COMMANDS-QUICK-REF and TROUBLESHOOTING finds no "the only one today", "only adapter today", "signed-approval", "signed approval", "signed, single" or "planned for intent 0041". `tests/test_cli.py::Docs::test_governance_engine_positioning` is rewritten, not deleted. It keeps the manifests' "orchestration/guarantee/sandbox/zero-dependency" ban, README's "the hard guarantee" only, and the four linked Main features, and it adds `codex.py`/`opencode.py`. `::test_docs_stale_phrases` passes. Against the threat model, nothing overclaims: "native adapters" and "fail-closed" describe the engine, and the README still calls the local hooks "a deterrent, not a sandbox", with the CI audit as the guarantee. |
| AC-3 | ✅ met | `README.md`'s `## Quick start` has `### Claude Code (plugin)`, `### Codex CLI (hooks)` and `### OpenCode (plugin)`. Each states its requirements and setup and ends with a Known-gaps link to `docs/architecture.md`. `<a id="codex-hooks">` and `<a id="opencode-plugin">` are kept, and every link to them resolves (README:288/299/300, `TROUBLESHOOTING.md:5`, `docs/install.md:8`). `README.md#quick-start` and `#standalone-cli` resolve too. 23 public commands: `README.md` Standalone CLI and `docs/adoption.md:11`, matching `bin/sdlc --help` (22 listed commands + `hook` listed = 23 lines outside the alias line; `cli.COMMANDS` holds 23 keys incl. the unlisted `legacy-approvals`). `docs/architecture.md:90-99` Mermaid names `claude_code.py`, `codex.py`, `opencode.py`. Tests: `::test_readme_harness_routes`, `::test_command_count_in_docs`, `::test_architecture_names_the_adapters`. Setup routes checked in scratch repos: `sdlc setup --profile solo --yes` from a terminal (no Claude markers) writes the core scaffold and `"profile": "solo"`. `sdlc bind codex --dry-run` without `.aiops/` writes guidance only, and with `.aiops/` it adds the hooks, as the README says. |
| AC-4 | ✅ met | `git diff c6526e8..HEAD -- lib/sdlc_engine/cli.py` changes only `USAGE` text (`:68`, `:84`, `:86`, `:89`) and the `legacy-approvals` notice string (`:371-372`). No command, flag, argument, parser or exit code changed (still `return 1`). `::test_help_names_the_harnesses` checks `OPENCODE=1`, "removed in 0.7.0", "harness hook dispatch", no "signers", and 23 commands. `::test_documented_commands_exist` scans 212 forms with none unknown. |
| AC-5 | ✅ met | `git diff --stat c6526e8..HEAD -- lib/sdlc_engine/core lib/sdlc_engine/guards lib/sdlc_engine/adapters/{claude_code,codex,codex_patch}.py tests/fixtures tests/test_conformance.py` is empty. `test_conformance`, `test_canonical.Boundaries`, `test_docs`, `test_packaging.PackageResources` and `test_cli.Docs` pass (62 tests, python3.12). `bin/sdlc validate --all --ci --base main` reports only this review's template placeholders before this file was filled. R5-3: the `Round5` docstring (`tests/test_opencode_adapter.py:796-801`) states the three rewrite cases. R6-1: `docs/architecture.md:685-697` drops the backquote from the refused clause, says `xargs -n 1`/`-I{}` are refused, and lists `echo src \| xargs -n 1 git init` as unseen. That is verified with `codex._nested_repository_refusal`: `xargs -n 1 git init src`, `xargs -I{} git init {}` and `xargs git init src` → refused; `echo src \| xargs -n 1 git init` and `echo src \| xargs git init` → not seen. `::test_known_gap_corrections`, `::test_changelog_unreleased_0041` pass. Round 2: the same `git diff --stat c6526e8..97d4b25` over those paths is still empty. `python3.12 -m unittest test_opencode_adapter test_cli.Docs test_docs test_packaging.PackageResources test_conformance`: 104 tests, OK. |

## Security
- **R1-1 [MEDIUM] `docs/architecture.md:754`: the known-gap entry understates Claude Code's route into the
  nested-repo gap.** The entry gives Claude Code's route as "a session started in the nested repo". Spec R-1 asks it
  to name "Claude Code with its Bash cwd in a nested repo". The gate guard takes its root from the payload's `cwd`
  (`guards/bash.py:197` `project_root(cwd)`, `guards/edit.py:41`). Claude Code's Bash tool keeps its working
  directory between calls inside the project, so one allowed `cd src/inner` puts every later call in the nested repo,
  where the gates are off, with no new session. A reader of the threat model would think the gap needs a human to
  start a session there. → Say "Claude Code, once its Bash working directory is in the nested repo (a `cd` in an
  earlier call persists), and Codex (a command run there) keep the gap". Wrap the line at 120 columns, and loosen
  `test_known_gap_corrections`' single-line split, which forces the entry onto one line.

No other finding has a plausible exploit path. R-1 only narrows: each branch added to `_inside` raises, and the
probes above found no input that the new code allows and main refused.

- **R2-1 [LOW] `docs/architecture.md:760`: the rewritten entry says one `cd src/inner` turns the gates off "for
  every later Bash call". Edit and Write are affected too.** `guards/edit.py:40-41` takes the root from the payload's
  `cwd` (`project_root(cwd)`), as `guards/bash.py:197` does. The reviewer checked this in a scratch repo with
  `lock_when_idle`: `check_edit` of a Write to `<root>/src/app.py` is `G-LOCK-01` with `cwd` at the root, and
  passes with `cwd` at `src/inner`. Claude Code's hook `cwd` is the session's current directory, which a Bash `cd`
  moves, so the same `cd` very likely lifts the Edit/Write gates as well. The fixtures can't show this, and no live
  session was run. → Write "for every later call of the session (Bash, and Edit/Write, whose gate reads the same
  `cwd`)". Optionally add `"Edit"` to `test_known_gap_corrections`' pieces.

## Plan conformance
S1 to S7 are done as planned. The 9 Deviation-log entries were audited:
- **S1 mutant:** consistent with the test. With the `None` branch gone, `realpath(None)` raises, and the test needs
  `G-FAIL-03`.
- **S3 Antigravity moved forward:** true. The `test_packaging` pin is stricter ("planned for a later intent"), not
  weaker.
- **S3 "How it differs":** matches the README diff.
- **S4 green-in-red `test_documented_commands_exist`:** reproduced. In 95e6015, 2 tests ran and only the count test
  failed.
- **S5 structure and pin:** `### OpenCode (plugin)` matches the README.
- **S6 xargs:** reproduced exactly, and the docs say no more than the code does.
- **S6 older pins:** `HarnessAdapterDocs` swaps "Claude-facing" for the per-harness sentence. R-10 authorizes
  removing that framing, and the new assertion is as specific. `StandaloneDistribution` is unchanged, and its phrase
  is present.
- **S6 green-in-red `test_docs_stale_phrases`:** reproduced. TROUBLESHOOTING's "signing" is gone, and `sdlc doctor`
  checks no signing.
- **S7 numbers:** the diff is empty, the conformance tests pass, and the validate result matches.

`tests/test_canonical.py::Boundaries` gains exactly the one resources row in both tests, as S3 planned.

- **R1-2 [LOW] `.aiops/0041-post-opencode-cleanup/plan.md` (Deviation log): two spec items are missing from the
  plan.**
  - Spec R-2 asks for "the correction of 0040's R4-5 note is logged in 0041's plan". Only `CHANGELOG.md:127` and the
    code comment carry it.
  - The non-functional "Measured on Python 3.14 if available" isn't recorded, though 3.14.4 is `/usr/bin/python3`
    here. This review measured it: `urllib.parse` isn't loaded after importing the adapter under 3.14.
  
  → Add a Deviation-log row: 0040's R4-5 note ("pathlib loads it already") holds only before 3.14. Add the 3.14
  measurement.
- **R1-3 [LOW] `docs/install.md:14-15`: the standalone CLI is called "the engine the Codex and OpenCode launchers can
  run".** That sentence sits next to the `uvx`/`pipx` commands. The launchers run `/usr/bin/python3 -I` (or
  `ZOUJ_SDLC_LIB`), so neither install is found, and the README Standalone CLI says "a `pipx` install doesn't count
  for them" (README:288). → Say that the launchers need the package installed for `/usr/bin/python3`, or
  `ZOUJ_SDLC_LIB`, and that `uvx`/`pipx` aren't found.
- **R1-4 [LOW] `lib/sdlc_engine/adapters/opencode.py:150-154`: a `workdir` that doesn't exist (or `.git` itself) is
  now refused with `G-FAIL-03`.** The message says it "is in a repository git can't read (a failure, a timeout or a
  broken .git)". On main the call went on to the guards. It is fail-closed, and OpenCode can't spawn in a missing
  directory anyway, but the message points at the wrong cause. → Check `os.path.isdir(cwd)` first and say "the
  workdir doesn't exist", or add "or a missing directory" to the message. Add a subtest.
- **R1-5 [NIT] `docs/architecture.md:689`: "dropped a quote character from this list".** The character is the
  backquote, as the spec and CHANGELOG:129 say. → Write "dropped the backquote".
- **R1-6 [NIT] `CHANGELOG.md:108-110` and `TROUBLESHOOTING.md:8`: two wording slips.**
  - The CHANGELOG says the aliases and the notice "are removed in 0.7.0", which reads as done in this release. →
    Write "will be removed in 0.7.0 (the help says so)".
  - The TROUBLESHOOTING heading says "(Claude Code, Codex CLI)", but its first bullets (`/plugin list`, "that Claude
    Code session") are Claude Code only. → Add a Codex bullet (`/hooks` review, a trusted project) or narrow the
    heading.

- **R2-2 [NIT] `README.md:286` (122 columns) and `docs/architecture.md:690` (121 columns): the delta adds two
  lines over 120 columns.** The rest of the 0040 section is wrapped, and that is the only section the new width
  check reads. → Rewrap both lines.

## Round 2: the round-1 findings
| Finding | Status | Evidence |
|---|---|---|
| R1-1 [MEDIUM] | ✅ closed (R2-1 follows from it) | `docs/architecture.md:754-762` takes the root from `project_root(cwd)` and says a `cd` persists between Claude Code's Bash calls. Codex's sentence is right: each `exec_command` has its own `workdir`, and none persists. The claims were checked with `guards.check_bash` in a locked scratch repo. A bare `cd src/inner` from the root → allowed (no write). `echo x > ../../src/app.py` with `cwd` at `src/inner` → allowed (gates off). The same write from the root → `G-LOCK-02`. `cd src/inner && echo x > ../app.py` from the root → `G-LOCK-02`, so a `cd` inside a command is followed for the rest of that command only, as the entry says. The entry is wrapped at ≤ 120 columns. The test was loosened only as far as needed: it splits the 0040 section by bullet, requires exactly one nested-workdir entry, keeps the four original pieces, adds `` `cd src/inner` `` and "later", bans the old phrase and checks the section's widths. |
| R1-2 [LOW] | ✅ closed | `plan.md` Deviation log, row "S1 (R-2)": 0040's R4-5 note is corrected (0040's plan isn't edited), and the 3.14 measurement is recorded. Re-measured: `/usr/bin/python3.14` (3.14.4) → `urllib.parse` not loaded; `python3.12` (3.12.16) → loaded, `-X importtime` shows `urllib.parse` at 2.5 ms cumulative (with `ipaddress`), which matches the logged 2.3 ms. The row's "true on 3.9–3.13" is an inference: only 3.12 and 3.14 were available to measure, and it isn't presented as measured. |
| R1-3 [LOW] | ✅ closed | `docs/install.md:14-18` now says the launchers start `/usr/bin/python3 -I` (else `python3`) on `$ZOUJ_SDLC_LIB` or the engine installed for that interpreter, and that `uvx`/`pipx` don't count. That matches `resources/templates/bindings/{codex,opencode}-hook.sh:7-14` (`-I` also drops user site-packages) and `README.md:286-288`. |
| R1-4 [LOW] | ✅ closed | `opencode.py:150-153` checks `isdir` before any git call, and `:155-159` checks `--is-inside-git-dir` only after `--show-toplevel` fails. Both raise `G-FAIL-03`, and the old message remains the fallback. Probes: AC-1 row. Every probed input still fails closed or is allowed exactly as before. The second git call only picks the message, so steering it can't allow anything. `::test_missing_or_git_dir_workdir` (4 subtests) failed at `d31ccd0` (all 4 got the old message) and passes at HEAD. |
| R1-5 [NIT] | ✅ closed | `docs/architecture.md:689-690`: "dropped the backquote from this list: the command is split at backquotes". The test requires that the backquote is not in the list (`` `$`, backquote `` / `` backquote, `*` ``) and that the reason is given. It failed at `d31ccd0` and passes at HEAD. |
| R1-6 [NIT] | ✅ closed | `CHANGELOG.md:110-111` says "will be removed in 0.7.0", and `README.md:286` says "will be removed" too. The heading at `TROUBLESHOOTING.md:8` is now "(Claude Code)", which matches its bullets. The intro (`:4-6`) still points Codex users to `#codex-hooks`. |

Scope: the delta touches only the files R1-1 to R1-6 name, plus the plan's Deviation log, which records them. The
red commit `d31ccd0` touches only `tests/`. The fix commit's single code change is in `_inside`.

## Test-first evidence
Each step has a `test(0041): Sn red` commit that touches only tests, and it comes before the step's fix commit.
Each red commit was run from a `git archive` copy with python3.12:
| Step | Red commit | Result at the red commit |
|---|---|---|
| S1 | 7d7c208 | `Cleanup0041`: 6 failures (4 nested subtests, unreadable, urllib) |
| S2 | 5654f77 | `test_help_names_the_harnesses` FAIL |
| S3 | 2215525 | `test_governance_engine_positioning` FAIL |
| S4 | 95e6015 | `test_command_count_in_docs` FAIL; `test_documented_commands_exist` green (logged) |
| S5 | 8188cb7 | `test_readme_harness_routes` FAIL |
| S6 | 40c752e | `test_architecture_names_the_adapters`, `test_known_gap_corrections` FAIL; `test_docs_stale_phrases` green (logged) |
| S7 | 802c126 | `test_changelog_unreleased_0041` FAIL |

Both tests that were green at their red commit are logged with a reason, and each stays as a regression guard.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | Every AC met; R1-1 closed with R-1's wording; the entry names Bash only (R2-1) |
| Security | 25 | 23 | The `_inside` change only renames causes, re-probed fail-closed; R2-1 leaves the Edit/Write route of the same residual unnamed |
| Test quality & test-first | 20 | 19 | Round-2 red commit reproduced (5 failures); missing and git-dir workdirs tested; the width check covers the 0040 section only (R2-2) |
| Plan conformance | 10 | 9 | Both missing notes logged, the review fixes logged in the same commit; the 3.9–3.13 range isn't measured |
| Maintainability | 5 | 4 | Two lines over 120 columns (R2-2) |
| **Total** | 100 | 94 | PASS needs ≥ 80, no BLOCKER, every AC met |
