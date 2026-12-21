---
id: 0043
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: de6008aea7e269fd589775f75bb2341f27a693d4
score: 97/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-21
---

# Review: Add --version (-V) flag to the sdlc CLI

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
`sdlc --version` and `sdlc -V`, as the first argument, now print `zouj-ai-sdlc <version>` from the packaged
`plugin.json` and exit 0 (one stderr line and exit 1 if the version can't be read); `--help` lists the flag, the
public command count stays 23, and README, the adoption guide, the quick reference and the roadmap name it. The
code change is 15 lines in `lib/sdlc_engine/cli.py`, ahead of hook dispatch and the repo lookup but on an exact
first-argument match; no hook, guard, scaffold or dependency changed. Risk is low. Verdict PASS: all four ACs met,
no BLOCKER or CRITICAL/HIGH finding, 97/100.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_cli.py::CliSurface::test_version_flag` (:106: `--version`, `-V`, `--version extra`, `-V status` → `(0, "zouj-ai-sdlc <version>\n", "")`); `test_version_unreadable` (:113, R-3: exit 1, one stderr line, no traceback); code `lib/sdlc_engine/cli.py:1095` `_print_version`, `cli.py:1112-1113` |
| AC-2 | ✅ met | `tests/test_cli.py::CliSurface::test_version_outside_a_repo` (:127: `bin/sdlc` from a non-git directory and a repo without `.aiops/`, same line, directory listing unchanged); verifier's manual run in an empty scratch directory left it empty |
| AC-3 | ✅ met | `tests/test_packaging.py::PackageBuild::test_installed_console_script_prints_the_version` (:462: the wheel's console script in a clean venv prints exactly what the clone's `bin/sdlc --version` prints, for both flags) |
| AC-4 | ✅ met | `tests/test_cli.py::CliSurface::test_help_lists_the_version_flag` (:148: the help line, 23 public commands, `status --version` not read as the flag); `test_registry_0034`, `test_registry_0035`, `Docs::test_command_count_in_docs`, `Docs::test_documented_commands_exist`, the `CliHooks` tests; `tests/test_docs.py::VersionFlagDocs::test_docs_name_the_version_flag` (:116) |

## Security
None found (security-reviewer: no exploitable path; both spec flags mitigated).
- The new branch (`cli.py:1112`) matches `argv[0]` exactly; hooks always call `bin/sdlc hook <event>`
  (`hooks/engine.sh:30`) with the payload on stdin, so a payload can't become `argv[0]`. `--version` and `-V` had no
  meaning before (they reached "unknown command"), and human-only commands keep their checks (`sdlc approve
  --version` still reaches `approve`).
- No new import, no repo, environment or git read, no write; `git diff main...HEAD -- hooks defaults templates
  schemas .github` is empty.
- [INFO] `lib/sdlc_engine/cli.py:1100`: for a missing `plugin.json` the stderr reason includes the package's install
  path (`FileNotFoundError`'s message). Not a secret (`sdlc where` prints it) and within the spec's flag ("the
  exception's type and message for the packaged file"); no change needed.

## Plan conformance
S1–S3 are done as planned: the files and test names match `plan.md`. One deviation, logged in the Deviation log:
the docs say "releases after 0.7.0" with `X.Y.Z` instead of spec R-5's example `uvx --from zouj-ai-sdlc==0.7.0 sdlc
--version`, because PyPI's 0.7.0 predates the flag (commit `de6008a`). No out-of-scope change shipped. Every commit
carries `Refs: .aiops/0043-cli-version-flag`.

## Test-first evidence
- S1 (`f672f46`), S2 (`1c64f78`), S3 (`de6008a`): each commit ships its tests with the change, and its body records
  the red run ("unknown command", no help line, no docs mentions) and the green one.
- The code-reviewer confirmed red independently: the S1–S3 tests on a worktree at `b1e73f7` (before the change)
  fail, 5 test methods and 16 subtests. The packaging test wasn't run red there (it needs the wheel build); it goes
  through the same `main()` path.
- Green at `de6008a`: `make check PY=<build venv>`, 1507 tests OK before `review.md` was drafted; targeted runs by
  the verifier (49 tests OK) and `make build` (`claude plugin validate .`, exit 0). The one failure the reviewers
  saw, `test_cli.Migration0029.test_this_repos_done_intents_still_pass`, was the unfinished `review.md` draft being
  validated; it passes once this file is complete.

## Findings (non-blocking)
- [LOW] `tests/test_cli.py` `test_help_lists_the_version_flag`: `status --version` is only checked not to print the
  version line, not to match plain `sdlc status` (R-2's "exactly as on main"). → Assert its return code and stdout
  equal those of `sdlc status` in the same repo.
- [LOW] `tests/test_cli.py` `test_version_unreadable`: the `TypeError` (non-dict JSON) and non-`FileNotFoundError`
  `OSError` branches aren't exercised. → Add `TypeError` and `PermissionError` side effects to the loop.
- [NIT] `plan.md` Deviation log: the Commit cell says "(this commit)"; it is `de6008a`.

## Follow-up observations (out of scope)
- `COMMANDS-QUICK-REF.md:52` says "The stable public CLI has 21 commands" and names 21, while the CLI has 23 (`bind`
  and `unbind` are missing from that sentence). Left unchanged, as decided for 0043; for a small docs follow-up.
- CHANGELOG: like 0042, 0043's entry is written when the 0.7.x release is cut (`[Unreleased]` stays empty while no
  scaffold template changed).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | every AC and R item met with exact-output tests; −1 for the weak `status --version` check |
| Security | 25 | 24 | no exploit path, both flags mitigated; −1 for the install path in the error line (informational) |
| Test quality & test-first | 20 | 19 | exact assertions on every install route, red confirmed independently; −1 for the untested `TypeError`/`OSError` branches |
| Plan conformance | 10 | 10 | steps, files and tests match; the one deviation is logged with its reason |
| Maintainability | 5 | 5 | a small helper that reuses `plugin_version()`, one dispatch line |
| **Total** | 100 | 97 | PASS needs ≥ 80, no BLOCKER, every AC met |
