---
id: 0034
title: Harness-neutral next-step prompts
status: Approved
spec: ./spec.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T18:49:56Z
approved-via: cli
approved-sha256: 5896c3cc41381bd908e74c8b445259d6d215c9c8bda6cbc187ce0231539e8e04
---

# Plan: Harness-neutral next-step prompts

## Approach

Use the [approved R-2 table](./spec.md#requirements) as the independent oracle for expected strings. Start with the shared producer at `lib/sdlc_engine/machine.py:210–310`. Reuse the card, table, JSON and next consumers at `lib/sdlc_engine/cli.py:125–198`. Then cover CLI-only messages, setup and installed resources. Change strings at their source so user content passes through unchanged.

For each step after approval, add the named test first, run it against the previous behavior and record the failing assertion. Make the smallest change that passes, rerun the affected suite and record the result. Introduce compatibility assertions alongside a failing output case. Keep checks that already pass as regression controls. Use `PYTHONPATH=lib:tests python -m unittest test_cli` for the CLI suite and substitute the corresponding module for other suites. Repeat resource edits under `lib/sdlc_engine/resources/` in the same step, preserving the relative path.

## Steps

- [x] **S1**: Cover closed intents and gates 1–3 (R-1, R-2, R-5).
  - Files: `tests/test_cli.py`, `lib/sdlc_engine/machine.py` (modify)
  - Test first: `tests/test_cli.py` → fail on the closed and missing-artifact hints. Parameterize missing, pending, approved ID mismatch and changed-after-approval cases for intent, spec and plan. Assert ID 0001, actor, first blocked gate and exact text. Pin all 23 command names from main and reject standalone implement, review and pr.
  - Green: Update `_pending_gate` and `_evaluate`, remove the skill argument and distinguish restoration from drafting. Preserve gate evaluation, typed approval handling and human authority.
  - Covers: AC-1, AC-4

- [x] **S2**: Cover execution, review and completion (R-1, R-2).
  - Files: `tests/test_cli.py`, `lib/sdlc_engine/machine.py` (modify)
  - Test first: `tests/test_cli.py` → fail on execution and review slash hints. Exercise empty and partially checked plans, missing review, unset verdict, CHANGES_REQUESTED, stale and current PASS, and PASS on main even when local code changed. Check actors, counts and verdict precedence.
  - Green: Replace only the next actions in `_evaluate` and `_review_state`. Reuse the S1 fixture matrix across card, multi-intent table, JSON object and array, and `sdlc next`. Preserve JSON keys and literal user-authored step text.
  - Covers: AC-1, AC-2, AC-3

- [x] **S3**: Fix resolution, status and init guidance (R-2, R-3).
  - Files: `tests/test_cli.py`, `lib/sdlc_engine/cli.py` (modify)
  - Test first: `tests/test_cli.py` → fail on the old empty status, no-profile footer, no-active next error and init output. Check both streams, exit codes, empty JSON array, unknown ID and absence of the footer for configured profiles.
  - Green: Update `_resolve`, `terminal_lines`, `cmd_status` and init. Guide selection through status and use, show both terminal profile choices and start with `sdlc new <slug>`. Keep the resolved executable and Claude prompt matcher.
  - Covers: AC-1, AC-3, AC-4

- [x] **S4**: Separate review drafting from review work (R-4).
  - Files: `tests/test_cli.py`, `lib/sdlc_engine/cli.py` (modify)
  - Test first: `tests/test_cli.py` → fail on missing post-creation instructions and missing status guidance on repeat. Render a review after completing the plan, save its bytes, repeat and verify no overwrite. Check blocked drafts and unchanged spec and plan messages.
  - Green: In `cmd_draft` retain the creation line, append the R-4 review instruction and direct existing reviews to `sdlc status 0001` using the resolved ID. Verify the clean `templates/artifacts/review.md` render without editing its schema or copy.
  - Covers: AC-2, AC-3

- [x] **S5**: Correct only the printed setup recipe (R-3).
  - Files: `tests/test_setup.py`, `lib/sdlc_engine/setup.py` (modify)
  - Test first: `tests/test_setup.py` → replace obsolete shared recipe expectations and fail on typed plugin guidance for first setup. Exercise solo, team, unconfigured, rerun and downgrade paths. Assert selected profile, quoted executable path, preview, diff confirmation and warning retention.
  - Green: Change the recipe at lines 694 and 731 to recommend terminal setup and scaffold commit followed by `sdlc new <slug>`. Preserve configuration writes, typed-profile diagnostics and Claude hook tests.
  - Covers: AC-3, AC-4

- [x] **S6**: Make review policy and scaffold guidance portable.
  - Files: `tests/test_cli.py`, `tests/test_packaging.py`, root `REVIEW.md`, `templates/scaffold/REVIEW.md`, `templates/scaffold/.aiops/README.md` and both scaffold resource copies (modify)
  - Test first: `tests/test_cli.py` and `tests/test_packaging.py` → fail on plugin review, learn and profile instructions in checkout and installed scaffolds. Assert source and packaged bytes match, including the already clean review artifact.
  - Green: Apply the spec’s missing-review, project lessons and terminal profile wording. Preserve root-specific policy. Compare mirrored files only with their corresponding source templates.
  - Covers: AC-2, AC-3

- [x] **S7**: Remove plugin-only actions from shared documentation templates.
  - Files: `tests/test_packaging.py`, `templates/scaffold/docs/adr/0001-record-architecture-decisions.md`, `templates/scaffold/docs/postmortems/README.md`, `templates/scaffold/docs/retros/README.md` and all three resource copies (modify)
  - Test first: `tests/test_packaging.py` → fail on each old instruction in source and installed resources. Render the relevant scaffold parts and check naming conventions and mirror parity.
  - Green: Apply the three exact writing instructions in the spec. Exclude Claude templates, workflow files and historical documents from substitutions.
  - Covers: AC-3, AC-4

- [x] **S8**: Correct rule explanations and complete cross-environment verification (R-1 through R-5).
  - Files: `tests/test_rules.py`, `tests/test_packaging.py`, `defaults/rules.md`, `lib/sdlc_engine/resources/defaults/rules.md` (modify)
  - Test first: `tests/test_rules.py` and `tests/test_packaging.py` → fail on G-MERGE-02/03 and G-DEPLOY-01/02 in checkout and installed `sdlc why`. Require human authority and deployment handoff wording. Run the full AC-3 matrix below.
  - Green: Remove the merge suffixes and replace deployment invocations in both copies. Verify the final diff and run both AC-5 commands. Record outcomes for review before marking complete.
  - Covers: AC-3, AC-4, AC-5

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A wording change alters a gate or merge decision | Low | High | Assert actors, precedence and counts alongside exact text. |
| Checkout masks an outdated installed resource | Medium | High | Build clean distributions and run outside the checkout with no inherited PYTHONPATH. |
| Broad replacement breaks Claude hooks or user text | Medium | High | Restrict edits to listed producers and compare protected files against main. |

## Test definitions

| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_cli.py::Lifecycle::test_gate_hints`, `tests/test_cli.py::Lifecycle::test_execution_and_review_hints`, `tests/test_cli.py::Card::test_status_entry_points` | integration | Every R-2 row on applicable surfaces, including empty and error paths, matches the independent expected strings and preserves state. |
| AC-2 | `tests/test_cli.py::Lifecycle::test_review_draft_guidance`, `tests/test_cli.py::Lifecycle::test_execution_and_review_hints` | integration | Creation, retry, prerequisite failure and all verdict transitions distinguish drafting, reviewing and human merge. |
| AC-3 | `tests/test_setup.py::Plan::test_neutral_recipe`, `tests/test_rules.py::Why::test_neutral_handoffs`, `tests/test_packaging.py::PackageBuild::test_neutral_guidance` | integration | In checkout and clean wheel and sdist installs, capture stdout, stderr, JSON next fields, status, next, init, setup, review drafts, listed scaffolds and four why responses. Exercise both profiles and no profile. Assert zero generated `/zouj-ai-sdlc:` matches and no invented commands. |
| AC-4 | `tests/test_cli.py::CliSurface::test_registry_0034`, `tests/test_cli.py::SetupCommand::test_whole_prompt_sets_the_profile` | regression | Exact baseline command set including bind and unbind, three unknown verbs, and unchanged Claude behavior. Run hook and 911-decision corpus suites via make check. |
| AC-5 | `Makefile::check`, `bin/sdlc::validate` | repository | Run `make check` and `bin/sdlc validate --all --ci --base main`. Require exit 0 and zero errors from both. |

For AC-4 inspect `git diff --name-only main` including unstaged tracked changes and `git status --short` for new files. Allow only 0034 artifacts and listed implementation files. Require zero changes to Claude commands, plugin docs and templates, adapters, hooks, core/, guards/, the corpus, the 0031 contract, 0032 packaging layout and 0033 managed markers. Review shared modules for untouched Claude-specific branches.

## Deviation log

| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-17 | S8 | User approved adding tests/test_engine.py, defaults/scaffold-history.json and its packaged mirror. | The full suite caught an obsolete approval hint assertion and stale hashes for five scaffold templates. Regenerated the unreleased snapshot, preserved tagged releases and updated the release test in tests/test_cli.py to check the five changed paths. | This implementation commit |
