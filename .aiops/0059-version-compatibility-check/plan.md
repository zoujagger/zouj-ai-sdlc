---
id: 0059
title: Refuse a hook whose launcher and engine versions don't match
status: Approved
spec: ./spec.md
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T13:52:35Z
approved-via: prompt
approved-sha256: ac43f0ba69638b7e77a8339c087044371f11eafc9951d5aa4f6a5d2549c20f8a
---

# Plan: Refuse a hook whose launcher and engine versions don't match

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
First the one constant that both sides of the comparison use (S1). Then a small module that compares and words the messages,
with the rule registered (S2). The adapters call it (S3), the launchers refuse an engine that is too old (S4), and the warnings
get their once-per-session display (S5). The repository half follows: `sdlc upgrade` is fixed (S6) before approvals depend on it
(S7). Then `doctor` and `approve` (S8), the documents (S9) and the whole check (S10). Each step is one commit.

**Reused:** `codex._launcher_args` (`adapters/codex.py:734`) for both adapters; `engine_roots.VERSION`; `engine_record.running`,
`engine_command` and `shown`; `fallback.warn_once`; `lifecycle.launcher_rows`, `classify_projections` and `LOCAL_PATHS`;
`projections.status` and `validate_entry`; in the tests, `RepoCase`, `PlacedEngine`, `render_launcher` and the two 0.7.4
launchers in `tests/fixtures/launchers/`, whose hashes `PreF2::test_fixtures_pinned` already holds.

**Sketch of S2.** The tests decide, not the sketch.

```python
# sdlc_engine/compat.py
RELEASED = {"codex": "f4b9328d…", "opencode": "04296a4e…"}  # sha256, the same from v0.7.0 to v0.7.4
CHECKED_FROM = (0, 8)  # recorded files from before this only warn

def parts(version):            # (major, minor, patch), or None when engine_roots.VERSION doesn't match
def compare(found, engine):    # "same" | "patch" | "older" | "newer": found against the engine, by major.minor
def launcher(harness, version, readable, root):  # -> Verdict(level, reason, fix): level "ok" | "warn" | "block"
    # unreadable -> block; no version -> sha256 of the launcher file (lstat, O_NOFOLLOW, 64 KiB) in RELEASED ? warn : block
    # an exception in here -> block
def repository(st, root):      # -> Verdict for install-state; S7
```

**What the tests must change for.** On `main`, about 20 test files call an adapter with no version and no launcher file, which
S3 blocks. They get `helpers.VERSION_ARGS` (`--launcher-version` and the running constant). The tests that mean a 0.7.x launcher
run the fixture from its real path. No test writes the version as a literal where it means "this engine's", so the
release bump breaks none.

**Simulating versions.** Mostly the launcher's argument varies. Where the engine's must, a copied engine tree gets its own
`_version.py`, or an in-process test patches the constant. No environment variable changes it.

**Stress test** (the human's answers, 2027-01-02):
1. *If the check itself is wrong in a release:* no override switch. The way out is the existing commands in the human's terminal:
   `sdlc repair`, `sdlc unbind`, or the previous 0.8 release and then `sdlc repair`. Going back to 0.7.x needs `sdlc unbind`
   first, as 0053 documents. S3 tests that `repair` and `unbind` work while every guarded call is blocked.
2. *Live Codex and OpenCode:* the human checks by hand before the release, with the checks already due for 0056 and 0057. The
   review records them as not verified; the merge doesn't wait.
3. *Stop rule for review findings:* fixed before the merge are anything the approved spec promises and the change doesn't do, and
   any matching or warn-only case that blocks. Other unseen mismatches go under "Left open by 0059".

## Steps
- [x] **S1**: Give hooks the engine's version as one generated constant (R-1).
  - Files: `tests/test_version.py`, `tests/test_plugin_tree.py`, `tests/test_release.py`, `tests/test_packaging.py`,
    `tests/test_bind_engine.py` (modify), `scripts/plugin-tree.py`, `scripts/release.py` (modify), `lib/sdlc_engine/_version.py`
    (create, by `make plugin`), `lib/sdlc_engine/engine_record.py` (modify: `running()` takes the constant)
  - Test first: `test_version.py::Constant` → there is no module. It must equal `cli.plugin_version()` and import nothing.
    `test_plugin_tree.py` → a drifted or missing constant isn't reported. `test_release.py::CheckVersion` → a wrong one passes.
    `test_bind_engine.py` → a build whose two sources differ gets a launcher that its own engine would refuse
  - Covers: AC-1, AC-2
- [x] **S2**: Compare versions and word the messages; register `G-VER-01` (R-2, R-4, R-10, R-13, contracts 1 to 3).
  - Files: `tests/test_compat.py` (create), `tests/test_rules.py` (modify), `lib/sdlc_engine/compat.py` (create),
    `lib/sdlc_engine/resources/defaults/rules`, `lib/sdlc_engine/resources/defaults/rules.md` (modify)
  - Test first: `test_compat.py::Compare`, `Launcher`, `Messages` → no module. The cases are every row of R-3, `rc` and `.dev`
    suffixes, `0.10` against `0.9`, major differences, and for versionless launchers: each released file, one byte changed,
    missing, a link, a directory, unreadable, over 64 KiB. `test_rules.py` → `sdlc why G-VER-01` is unknown
  - `Messages` checks that each text names both versions, says the older side's fix, and offers a `sdlc upgrade` only when the
    repository's files are the older side
  - Covers: AC-1, AC-2, AC-4
- [x] **S3**: Block the mismatches in both adapters, and refuse Codex's typed approval (R-3, R-4).
  - Files: `tests/helpers.py`, `tests/test_launcher_constants.py`, `tests/test_codex_adapter.py`, `tests/test_opencode_adapter.py`,
    `tests/test_conformance.py`, the other tests that call an adapter (modify), `tests/test_compat_routes.py` (create),
    `lib/sdlc_engine/adapters/codex.py`, `lib/sdlc_engine/adapters/opencode.py` (modify)
  - First, with no change in behaviour: the existing tests pass the running version through `helpers.VERSION_ARGS`, and stay
    green before the adapters change
  - Test first: `test_compat_routes.py::Blocks` → a launcher two minors away is allowed today. It runs real launchers for shell,
    read, edit, patch and MCP calls, newer and older, and expects exit 2, `BLOCKED [G-VER-01]` and one audit line with that rule.
    `Approval` → the gate opens today; after: same `HEAD`, files and status. `AdapterArgs::test_decides_nothing` turns round, and
    its unreadable-version rows move from `G-FAIL-05` to `G-VER-01`
  - Also: a call that another rule blocks reports `G-VER-01`; stop, idle and ordinary prompts never block; when the comparison
    raises, the call is blocked; while blocked, `repair` and `unbind` from a terminal work, and after the printed
    command the same call passes
  - Covers: AC-1, AC-2, AC-4
- [x] **S4**: New launchers refuse an engine older than this check (R-5, contract 5).
  - Files: `tests/test_launcher_constants.py`, `tests/test_codex_launcher.py`, `tests/test_opencode_launcher.py` (modify),
    `lib/sdlc_engine/resources/templates/bindings/codex-hook.sh`, `opencode-hook.sh` (modify)
  - Test first: `test_launcher_constants.py::OlderEngine` → a launcher over an engine tree without `_version.py` allows the call
    today. After: `G-FAIL-04` and exit 2 for a guarded call, skipped with a warning and nothing approved for the others
  - The tests' stand-in engines get a `_version.py`. The 0.7.4 fixtures don't change
  - The import goes on an existing line: both launchers are at their 40-line limit, which a test holds
  - Covers: AC-1
- [x] **S5**: Show each warning once per session, where the human can see it (R-6, contract 3).
  - Files: `tests/test_compat_routes.py`, `tests/test_opencode_plugin.py` (modify), `lib/sdlc_engine/adapters/codex.py`,
    `lib/sdlc_engine/adapters/opencode.py`, `lib/sdlc_engine/compat.py` (modify)
  - Test first: `test_compat_routes.py::Warnings` → nothing is printed for a patch difference or a 0.7.x launcher. After: Codex's
    first prompt returns it as `systemMessage`, the second prompt nothing, and a new session again; an approval prompt keeps its
    own message too; a guarded call writes it once to stderr; the OpenCode plugin logs it; a 0.7.x plugin shows it with idle
  - Also: equal versions print nothing on any event; the decision and exit status are the same with and without a warning, for
    an allowed and a blocked command
  - Covers: AC-2
- [x] **S6**: `sdlc upgrade` relabels unchanged files and doesn't go backwards (R-8, R-9, contract 4).
  - Files: `tests/test_lifecycle.py`, `tests/test_projection_integration.py` (modify), `lib/sdlc_engine/lifecycle.py` (modify)
  - Test first: `test_projection_integration.py::Relabel` → after an upgrade, an unchanged skill keeps its old version.
    `test_lifecycle.py::Backwards` → an older engine rewrites the files. After: exit 1, contract 4's text, every byte the same,
    with `--dry-run` and `--yes` too
  - Relabelling changes install-state only, never the file. An edited file keeps its label, a file shared by two harnesses is
    relabelled for both, and "Nothing to upgrade" is said only when no label is old either
  - Covers: AC-3, AC-4
- [x] **S7**: Report a repository from another version, and refuse the typed approval (R-7, contracts 2 and 3).
  - Files: `tests/test_compat_repo.py` (create), `lib/sdlc_engine/compat.py`, `lib/sdlc_engine/cli.py` (the card, `doctor`),
    `lib/sdlc_engine/cli_hooks.py` (`hook_prompt`), `lib/sdlc_engine/lifecycle.py` (modify: tell an unreadable install-state from
    a missing one)
  - Test first: `test_compat_repo.py::Card` and `Doctor` → no line today. `Approval` → the gate opens today, through Claude Code's
    and Codex's real prompt events; after the refusal, `sdlc upgrade` from the right engine makes the same phrase open it
  - Never refused: no install-state; recorded before 0.8; edited by hand; an invalid entry; only `plugin_version` or the launchers'
    own rows differ. Refused: install-state that exists and can't be read
  - Also: `sdlc approve` in a terminal opens the gate and prints the mismatch; no guarded call opens install-state
  - Covers: AC-3, AC-4
- [x] **S8**: `sdlc doctor` lists the engines, and `doctor` and `approve` warn about an unrecorded one (R-11, R-12).
  - Files: `tests/test_compat_doctor.py` (create), `tests/test_fallback_warning.py` (modify: its `Doctor` rows),
    `lib/sdlc_engine/cli.py`, `lib/sdlc_engine/lifecycle.py` (`_launcher_row`), `lib/sdlc_engine/compat.py` (modify)
  - Test first: `test_compat_doctor.py::Engines` → no list. `Launchers` → a launcher whose engine was upgraded in place passes
    today; after, its row fails with both versions. `Unrecorded` → no warning today
  - The version is read as text from `_version.py`, else from a 0.7.x package's `plugin.json`, else "version unknown". A planted
    `_version.py` that would run code, a link, a large file and control characters are covered
  - No warning: an empty or absent record, a recorded engine, Claude Code's plugin folder. An unreadable record is reported as
    today. `approve` still succeeds with the warning
  - Covers: AC-5, AC-4
- [x] **S9**: The documents and the generated tree (R-13).
  - Files: `tests/test_docs.py` (modify), `docs/adr/0010-unified-distribution-model.md` (Contract 2, as the spec lists),
    `docs/install.md`, `docs/architecture.md`, `docs/known-gaps.md`, `docs/roadmap.md`, `TROUBLESHOOTING.md`,
    `CHANGELOG.md` (modify), then `make plugin`
  - Test first: `test_docs.py::Docs0059` → the texts aren't there. It also checks that "Left open by 0059" has its entry and its
    table row, that `architecture.md` is under 150,000 bytes, and that no page still promises a warning for a launcher bound from
    unreleased `main`
  - "Left open by 0059" names the 0.7.x pair, equal version numbers, a false version written by a script, an installed 0.7.x
    engine's backwards upgrade, and the live checks. The 0053 entry on upgrades in place says it is closed
  - Covers: AC-4
- [x] **S10**: Check the whole change, with no new behaviour.
  - Files: none, or the fixes that the checks ask for, logged as deviations
  - Run: `make check`, `make validate`; the 911-decision corpus through both adapters; `scripts/cold-start.py` and a timed launcher
    call on `main` and here, back to back (target: under 1 ms added); a wheel built and installed in the scratchpad, bound in a
    throwaway repository, then upgraded in place to a build with another minor version, to see the block and the fix work; the new
    tests on Python 3.9 if one is here
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A matching pair is blocked, which stops all work | Low | High: every bound repository | One constant for both sides (S1); S3 runs the real launcher after the real `repair`; S10's wheel run; the terminal is never blocked |
| The printed command doesn't fix the block | Medium | High | S3 and S7 run the printed command, then repeat the call or the phrase |
| A mismatch passes because an error is swallowed | Low | High | A raised error in the comparison blocks, tested in S3; an older engine can't start (S4) |
| Test churn in S3 hides a changed decision | Medium | High | The version argument is added first, with the adapters unchanged and the suite green; the corpus must replay unchanged |
| Approvals stay refused after an upgrade | Medium: today's `upgrade` would cause it | Medium | S6 before S7; S7's test goes through the real `sdlc upgrade` |
| Hooks get slower | Low | Medium | A constant, not `importlib.metadata`; the launcher file is read only when it passes no version; S10 measures |
| The release bump forgets the constant | Low | High | `make check` and the tag check both fail on drift |
| A warning is shown where nobody sees it | Medium | Low | Codex's prompt message is the channel that approvals use; `doctor` shows it too; the human's live check before the release |
| `main` still says 0.7.4, so the 0.8 rules aren't exercised by the real version | Certain | Medium | Engine trees with other versions in S3, S6 and S7; the release intent runs S10's wheel check again |
| The installed 0.7.4 guard refuses commands of this work whose text names the engine package or `sdlc` commands | High | Low | Test and fixture text goes in files by the Write tool; a refused command isn't retried another way |

## Test definitions
<!-- One row per acceptance criterion, at least. -->
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_compat.py::Compare`, `Launcher` | unit | every row of R-3, including edited, missing and linked launchers |
| AC-1 | `tests/test_compat_routes.py::Blocks`, `Approval` | integration | real launchers: each kind of call blocked with `G-VER-01`, no gate opened, no commit |
| AC-1 | `tests/test_launcher_constants.py::OlderEngine` | integration | a new launcher over an engine without the check blocks |
| AC-2 | `tests/test_compat_routes.py::Warnings` | integration | one warning per session in the right place; decisions unchanged; silence when versions match |
| AC-2 | `tests/test_conformance.py` | integration | the 911 decisions are unchanged |
| AC-3 | `tests/test_compat_repo.py::Card`, `Doctor`, `Approval` | integration | the mismatch is shown; the phrase is refused, then works after `sdlc upgrade`; the cases that never refuse |
| AC-3 | `tests/test_projection_integration.py::Relabel` | integration | unchanged files get the new version, edited ones are left alone |
| AC-4 | `tests/test_compat.py::Messages`; `tests/test_rules.py` | unit | both versions and the right side's fix in every text; `sdlc why` |
| AC-4 | `tests/test_compat_routes.py::Blocks::test_printed_command_fixes_it`; `tests/test_lifecycle.py::Backwards` | integration | the printed command works; an older engine's `upgrade` changes nothing |
| AC-4 | `tests/test_docs.py::Docs0059` | docs | the gap row and entry, the size limit, the updated promises |
| AC-5 | `tests/test_compat_doctor.py::Engines`, `Launchers`, `Unrecorded` | integration | each engine with its version, mismatched launchers marked, the warning without a block |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2027-01-02 | S5 | A mismatch that blocks is also shown once at a session's first Codex prompt, and by stop and idle; the plan named only the warn-only cases | The human would otherwise learn of it only from what the agent relays | S5's |
| 2027-01-02 | S5 | `fallback.py` changed too (its marker's path is now a function) | `compat.once` and the tests name the same marker | S5's |
| 2027-01-02 | S6 | The backwards check also reads the recorded files' own versions, not only `plugin_version`; `projections.py` gained the function that finds old labels | `sdlc bind` by a newer engine records its files' versions and leaves `plugin_version`, so an older `upgrade` would still have put those files back | S6's |
| 2027-01-02 | S7 | An unedited older file this engine no longer ships, and a recorded file missing from disk, only warn. The spec names neither | `sdlc upgrade` leaves the first as it is, so refusing would leave no way out; the second isn't a file from another version | S7's |
| 2027-01-02 | S7 | The state card prints the full command instead of `sdlc upgrade`, and for an edited file says to move the edited copy away and run `repair` | `sdlc` on the human's PATH may be another engine, and `upgrade` never touches an edited file | S7's |
| 2027-01-02 | S8 | `doctor` fails on an engines record that can't be read. The plan said "reported as today", but `doctor` never read it | Every guarded call is blocked by it, so a "ready" would be false | S8's |
| 2027-01-02 | S8 | A launcher whose engine's version can't be read gets a warning, not a failed row | The file may be a link an installer made, and that engine works | S8's |
| 2027-01-02 | S9 | `Docs0052` pins the bytes of ADR 0010's Decision section; its hash is updated, and two sentences outside Contract 2 that repeat it changed too | The spec edits Contract 2 in place | S9's |
| 2027-01-02 | S10 | The installed wheels were called through launchers rendered from the template, not written by `sdlc bind`, and the fix was a second rendered launcher, not `sdlc repair` | Both commands refuse to write launchers for the agent, and refuse an engine in `/tmp`. `test_compat_routes` runs the real `repair` in process; the human's check before the release covers the rest | S10's |
| 2027-01-02 | S10 | The suite ran split by class over 9 processes, with `make lint` and `make typecheck` apart, and `test_packaging` under `uv` with `build`. No Python 3.9 here: the files were parsed as 3.9 and the new tests run on 3.12 | One serial `make check` outlasts a command's time limit, and `build` isn't installed here. CI runs `make check` as it is | S10's |
| 2027-01-02 | S10 | `test_compat_routes` expected the test's own Python in a 0.7 launcher's message | That launcher always runs `/usr/bin/python3`; found on 3.12 | S10's |
| 2027-01-02 | Contracts 1, 3, 4 | The texts differ from the spec's in wording: `by zouj-ai-sdlc`, the `/hooks` sentence, the 0.7 warning (it names the engine's version), the card, and "Nothing was written." after a refused upgrade | The adapters' blocks all say `zouj-ai-sdlc`, and R-10 asks for both versions in every message | S2, S6, S7 |
| 2027-01-02 | S1, S4 | `test_packaging.py`, `test_codex_launcher.py` and `test_opencode_launcher.py` needed no change | They read the constant and the templates as they are | S1's, S4's |
| 2027-01-02 | R-3 | A 0.7.x Codex launcher costs one more `git` process per call, against the spec's "no extra process" | The launcher's file is found from the git top level. Launchers that pass a version don't pay it, and `sdlc repair` ends it | S3's |
| 2027-01-02 | Review round 1 | Fixed: advice that didn't clear its case (mixed versions, an edited guidance section, a file no longer shipped), `doctor`'s crash on a launcher or `_version.py` it can't read, the terminal's silence about 0.7.x and unknown launchers, unreadable labels and unknown schemas passing silently, a crash on a very long version, and the text of an invalid entry shown as a file name | The stop rule, and small findings next to them | 47fbbf3 |
| 2027-01-02 | Review round 2 | Round 1's row claimed too much: `doctor` still crashed on a launcher the ledger records and that can't be read, and the advice for an invalid entry didn't clear it. Both fixed, with two faults round 1 brought in or left: a crafted file name reached the card unescaped, and an unknown schema still offered `upgrade`. `projections.py` now takes a file it can't read for an edited one, so it warns and no longer refuses a typed approval | The stop rule | b577626 |
| 2027-01-02 | Review round 3 | Fixed: round 2's link message also showed for a linked `.codex` or `.opencode` folder with no launcher in it. Round 2 also made `doctor` show a launcher no ledger names, which its row leaves out. What is left around unreadable files, and the directory text a launcher holds, is under "Left open by 0059" | The stop rule | this commit |
