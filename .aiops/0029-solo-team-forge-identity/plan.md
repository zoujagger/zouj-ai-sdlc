---
id: 0029
title: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)
status: Approved
spec: ./spec.md
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T17:33:34Z
approved-via: cli
approved-sha256: 4115120b04e7c031377ed443b160e777f09925e89de883e5f718e227c4f0441c
---

# Plan: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
The work runs bottom-up, each step test-first: a red commit holding only tests, then a green commit whose body carries
`Red:` and `Green:` lines.

1. **The profile model** (S1).
2. **Signing comes out** (S2). The CI audit is left with its structural checks, which is the `solo` audit of R-4.
3. **The contracts and the GitHub forge** (S3).
4. **The `team` audit on top of them** (S4).
5. **Migration** (S5).
6. **The new guard, G-GATE-08** (S6).
7. **Docs** (S7).
8. **The release** (S8).

This order keeps every step's `make check` green.

**The forge stays out of the hook path.** `cmd_validate` imports `forges.github` only inside its `--ci` branch, and
only when the base's profile is `team`.

**The audit takes the forge as a parameter.** `approvals.audit(root, d, kind, base, warnings, forge=None)` is
written so tests pass a fake `ForgeAdapter`, and scratch repos never reach the network. `GitHubForge` itself is tested
with `urllib.request.urlopen` patched.

**Existing code to reuse:**
- `approvals.commit_problems` (`lib/sdlc_engine/approvals.py:384`) and `approval_commit` (`:370`): the structural
  checks, unchanged.
- `approvals.trust` (`:322`): reads from the base ref; it loses the signer and legacy reading.
- `_commit_alone` (`:154`): already builds an unsigned commit when `sign` is false.
- `_human_only` (`lib/sdlc_engine/guards/human_only.py:236`): where G-GATE-08 joins G-GATE-06/07, so it runs in every
  repo under the same readings.
- `scripts/scaffold-history.py` and `scripts/cold-start.py`: the release and the latency check.

**Test fixtures.** `tests/helpers.py` makes every fixture repo sign its approvals (`signing_key`,
`allowed_signer_line`, the `approval_key_policy: "any"` config, lines 144-204). S2 turns the fixture into a `solo`
repo with no key. The tests of profiles, approvals and signing are changed or removed, and each removal is listed in
the Deviation log with the AC that now covers it.

**What the agent can't do.** This repo's own `.aiops/config.json` and `.aiops/config/*` are human-owned:
`defaults/protected-paths` holds `.aiops/config*`, and the guard refuses the agent's writes. S5 therefore ends with
zoujagger's terminal step:
- `.aiops/config.json` becomes `{"profile": "solo"}`;
- `allowed-signers` and `legacy-approvals` are deleted;
- this is committed on this branch.

The plan prints it and waits.

**This PR's own audit.** Main's engine (v0.4.4) audits this PR, so its approvals are signed, as zoujagger does.

**Review.** Two rounds at most, under 0028's rule:
- If round 1 finds code issues, one bounded step fixes them, with the plan re-signed.
- If round 2 finds residuals also on main, or a wording mismatch, a docs-only narrowing follows.
- A regression is reverted.

## Steps
- [x] **S1**: Two profiles and their config.
  - Files:
    - `lib/sdlc_engine/cli.py` (modify): `PROFILES = ("solo", "team")`; the typed command's refusal of `strict`
      at `:1097`.
    - `lib/sdlc_engine/setup.py` (modify):
      - `PROFILE_CONFIG` takes R-1's keys, with `team.roles` holding four empty lists, and `PROOF` follows;
      - the interactive prompt becomes "solo (one developer) or team (forge reviews) [team]";
      - `--profile strict` is refused with "`strict` was removed in 0.5.0: use `team`";
      - the `team` human step: "fill in each role's GitHub logins in `.aiops/config.json`".
    - `lib/sdlc_engine/machine.py` (modify): `DEFAULT_CONFIG` loses `require_signed_approvals` and
      `approval_key_policy`.
    - `templates/scaffold/.aiops/config.json` (modify): drop `require_signed_approvals`.
  - Test first: `tests/test_setup.py`, `tests/test_cli.py`. Before the change, these fail:
    - `strict` is still accepted;
    - `team` writes signing keys and no `team.roles`;
    - the default config still has signing keys.
  - Covers: AC-1
- [x] **S2**: Remove local signing, leaving the audit with the structural checks.
  - Files:
    - `lib/sdlc_engine/approvals.py` (modify): `approve` commits unsigned with no key check, and R-2's names are
      removed. `audit` becomes `commit_problems` only, and `trust` returns `(config, roles)`.
    - `lib/sdlc_engine/cli.py` (modify): `doctor` loses its signing and `allowed-signers` rows;
      `cmd_legacy_approvals` prints the retirement and returns 1; the usage text follows.
    - `lib/sdlc_engine/setup.py` (modify): no key step (`:684`), and no signing preflight.
    - `lib/sdlc_engine/migrations.py` (modify): the `legacy-approvals` migration is removed.
    - `tests/helpers.py` (modify): the fixture is `solo` with no key.
    - `evals/_lib/repo.sh` (modify): no throwaway key, the fixture `solo`.
  - Test first: `tests/test_engine.py`, `tests/test_cli.py`. Before the change, these fail:
    - `approve` under `team` makes a signed commit or refuses a keyless repo;
    - `doctor` shows signing rows;
    - `legacy-approvals --write` still works;
    - a test lists R-2's names and finds them in `lib/`.
  - Covers: AC-2, AC-4 (the `solo` audit)
- [x] **S3**: Write the new `ForgeAdapter` and `GitHubForge`.
  - Files:
    - `lib/sdlc_engine/core/contracts.py` (modify): `Review(NamedTuple)` with `login`, `state` and `commit`;
      `ForgeAdapter` with `trust`, `reviews(change)` and `pulls_for(sha)`.
    - `lib/sdlc_engine/forges/__init__.py` and `forges/github.py` (create):
      - `GitHubForge(env)` reads `GITHUB_TOKEN`, `GITHUB_REPOSITORY`, `GITHUB_API_URL`, `GITHUB_EVENT_NAME` and
        `GITHUB_EVENT_PATH`;
      - `urllib.request` with a 10 s timeout per request and 60 s per audit, at most 100 pages;
      - `https` only; the token is never printed;
      - every failure raises `ForgeError(reason, procedure)`.
  - Test first: `tests/test_core.py::Contracts`, and a new `tests/test_forges.py`. Before the change, these fail:
    - `GitHubForge` doesn't exist;
    - `approvals` still conforms to `ForgeAdapter`.

    With `urlopen` patched, the new tests cover the success cases:
    - pagination;
    - `reviews()` parsing;
    - `pulls_for()` parsing.

    And each failure:
    - an HTTP 403 or 500;
    - a timeout;
    - non-JSON;
    - 101 pages;
    - a missing token or event file;
    - an `http://` API URL.

    The failure tests also check that no message contains the token.
  - Covers: AC-3 (the forge's fail-closed half), AC-7 (contracts)
- [x] **S4**: The `team` audit.
  - Files:
    - `lib/sdlc_engine/approvals.py` (modify): `audit(…, forge=None)`. Under `team`, for an approval commit not an
      ancestor of the base, R-3(b):
      - each login's latest non-`COMMENTED` review decides;
      - the review must be `APPROVED`, by a role member, not by a `[bot]`;
      - its `commit_id` must contain the approval commit (`merge-base --is-ancestor`; an unknown commit fails).

      Also:
      - an empty or missing role is R-3(c)'s error;
      - a `ForgeError` is an error.
    - `lib/sdlc_engine/cli.py` (modify): `cmd_validate` builds `GitHubForge(os.environ)` lazily, only for `--ci`
      under `team` and only when an approval commit needs it. On a push event, `pulls_for` picks the merged pull
      request.
  - Test first: `tests/test_engine.py`, new class `TeamAudit`, in scratch repos with a fake forge. Before the change,
    `team` passes with no review. The class covers:
    - the AC-3 cases;
    - approvals on the base not consulting the forge;
    - a PR that changes `team` to `solo` still audited as `team`.

    A subprocess test shows that `sdlc validate --ci` under `solo` imports no `forges` module.
  - Covers: AC-3, AC-4
- [x] **S5**: Migration.
  - Files:
    - `lib/sdlc_engine/machine.py` (modify): `config()` reads `profile: "strict"` as `team`.
    - `lib/sdlc_engine/cli.py` (modify): `doctor` warns about `strict` and lists the obsolete keys and files as human
      steps.
    - `lib/sdlc_engine/migrations.py` (modify): the `0.5.0` migration, `human_only`, pending while any obsolete key or
      file is present.
    - `lib/sdlc_engine/lifecycle.py` (modify if needed): `upgrade` prints the migration and removes nothing.
  - Test first: `tests/test_cli.py` and `tests/test_lifecycle.py`, in a fixture written as v0.4.4's `strict`
    repo, with `allowed-signers`, `legacy-approvals` and both keys. Before the change, these fail:
    - `doctor` doesn't warn;
    - `upgrade` lists no `0.5.0` migration.

    A test runs `validate --all --ci --base HEAD` on a copy of this repo's `.aiops/` and on `docs/examples`.
  - Then zoujagger's terminal step for this repo (R-7, spec answer 1): `.aiops/config.json` becomes
    `{"profile": "solo"}`, `.aiops/config/allowed-signers` and `legacy-approvals` are deleted, and this is committed
    on this branch. The agent prints the commands and waits; it never writes these files.
  - Covers: AC-6
- [x] **S6**: G-GATE-08, the forge-approval guard.
  - Files:
    - `lib/sdlc_engine/guards/human_only.py` (modify): `_forge_approval(cmd, plain)` called from `_human_only`
      after G-GATE-07, with R-5's forms read on each command segment's words.
    - `defaults/rules` and `defaults/rules.md` (modify): the G-GATE-08 entry.
    - `tests/fixtures/guards-layout.json` (modify): the new name's module.
  - Test first: `tests/test_guards.py`, class `HumanOnlyEveryRepo`, `test_0029_forge_approval`. Before the change,
    AC-5's blocked forms pass. The test checks that:
    - each blocked form is refused in a repo with `.aiops/` and in one without;
    - the allowed forms pass;
    - the message carries the reason and the procedure.

    `tests/test_rules.py`'s registry sync fails until the rule is listed. The corpus test
    (`tests/test_core_parity.py`) runs unchanged.
  - Covers: AC-5, AC-7 (no drift)
- [x] **S7**: Docs, ADR, skills, templates and evals.
  - Files (modify):
    - the top-level docs: `README.md`, `COMMANDS-QUICK-REF.md`, `CLAUDE.md`, `REVIEW.md`, `TROUBLESHOOTING.md`,
      `SECURITY.md`;
    - `docs/{approver-setup,adoption,governance,architecture,enforcement,install,lifecycle,sdlc,state-machine,
      roadmap}.md`;
    - `docs/adr/0003-…` (a "Superseded in part by 0006" line);
    - `skills/*/SKILL.md`, `templates/scaffold/`, `evals/*/`.

    In `templates/scaffold/`:
    - `aiops-gates.yml` gets `pull-requests: read` and `GITHUB_TOKEN`, and its header comment changes;
    - the branch-protection doc recommends dismissing stale approvals;
    - CODEOWNERS changes if it names signers.
  - Files (create): `docs/adr/0006-two-profiles-and-forge-attested-approvals.md`.
  - Test first: `tests/test_cli.py::Docs::test_docs_describe_0029`, which fails before the change. It checks that:
    - every R-9 file names `solo` and `team`;
    - ADR 0006 exists;
    - the scaffold workflow has the permission and the token;
    - no R-9 file outside its exceptions matches `strict` as a governance profile, `allowed-signers`, `ssh-keygen`,
      `approval_key_policy` or `require_signed_approvals`.

    The exceptions are the CHANGELOG's past releases, `docs/adr/0003` and `0006`, and the migration notes.
    `SDLC_HOOK_PROFILE` and "hook profile" lines are allowed to say `strict`.
  - Covers: AC-8
- [x] **S8**: Release 0.5.0.
  - Files (modify):
    - `.claude-plugin/plugin.json` and the README pins: 0.5.0;
    - `CHANGELOG.md`: a `[0.5.0] - 2026-12-13` entry with the breaking changes and the human migration steps, and the
      compare links;
    - `defaults/scaffold-history.json`, regenerated by `scripts/scaffold-history.py`;
    - `docs/architecture.md`: the module map's `forges/` and `contracts` lines.
  - Test first: `tests/test_cli.py::test_changelog_has_the_release` and
    `tests/test_shell_hooks.py::test_version_matches_changelog` move to 0.5.0, which fails before the bump.
  - Then:
    - `scripts/cold-start.py` interleaved with v0.4.4 (`git archive v0.4.4 lib schemas defaults` into scratch); its
      numbers go in the Deviation log;
    - `make check` passes;
    - `scripts/scaffold-history.py --check` passes.

    `make evals` isn't run (it costs money); the eval texts were updated in S7.
  - Covers: AC-7, AC-8
- [x] **S9**: Answer review round 1 (R1-1 to R1-9, `review.md`), the one bounded step the Approach allows.
  - Files (modify):
    - `lib/sdlc_engine/guards/human_only.py`: G-GATE-08 also reads a dynamic command word (`$(…)`, backticks, `$x`)
      followed by `pr review` or `api` (R1-1), `gh api graphql` whose query isn't inline (`@file`, `@-`, `--input`)
      and `gh alias set|import` (R1-3), and a percent-encoded `api` path word; `tests/fixtures/guards-v0.4.3.json`
      records the changed definition.
    - `lib/sdlc_engine/forges/github.py`: refuse every redirect with a ForgeError, so the token goes nowhere but the
      first URL (R1-2); `change()` reads `pull_request` only (R1-5).
    - `lib/sdlc_engine/core/contracts.py`: `change()` in `ForgeAdapter`; `approvals.py` calls it directly (R1-5).
    - `defaults/rules.md` (R1-4: text-matched false blocks), `docs/architecture.md` (R1-8: G-GATE-08 in the "Safety
      off" row; the residual dynamic forms in Known gaps), `templates/scaffold/docs/branch-protection.md` (R1-9:
      merge commits under `team`), `CHANGELOG.md`.
  - Test first: `tests/test_guards.py` `HumanOnlyEveryRepo.test_0029_forge_approval_round1` (R1-1, R1-3 forms
    blocked, with and without `.aiops/`); `tests/test_forges.py` `Forge.test_redirect_refused` (a 302 to another
    host and to `http://` raises ForgeError, the token never sent) and `test_pull_request_target_is_not_a_change`;
    `tests/test_core.py` `Contracts` (`change` in the contract); `tests/test_cli.py`
    `Migration0029.test_docs_example_passes_the_audit` (R1-6: `docs/examples/0001-csv-export` copied into a scratch
    repo passes `validate --all --ci --base HEAD`). Each fails before the change.
  - Then: R1-7's test-name mapping in the Deviation log; `make check`; review round 2.
  - Covers: AC-3, AC-5, AC-6
- [x] **S10**: Answer review round 2 (R2-1 to R2-5, `review.md`), zoujagger's decision of 2026-12-13: one bounded
  step, re-checked by the verifier only (`make check` and the 911-call corpus), no round 3.
  - Files (modify):
    - `lib/sdlc_engine/guards/human_only.py`:
      - R2-1: `gh pr` options and the value of `-R`/`--repo` (`--repo=`) are skipped before `review`;
      - R2-2: an `api` path whose last segment is `graphql` (`/graphql`, `https://<host>[/api]/graphql`, a query
        string dropped) is GraphQL;
      - R2-3: the gh-word scan is linear (a running per-segment flag);
      - R2-4: a command word holding a glob or brace character (`*?[{`) counts as dynamic;
      - R2-5: `gh api graphql` with an argument holding `$` or a backtick is refused (its query isn't inline);
      - `tests/fixtures/guards-v0.4.3.json` records the changed definitions.
    - `docs/architecture.md` ("Left open by 0029": a shell function or `hash -p` naming `gh`, `gh${IFS}…`),
      `defaults/rules.md` (G-GATE-08's text matches what it reads), `CHANGELOG.md`.
  - Test first: `tests/test_guards.py` `HumanOnlyEveryRepo.test_0029_forge_approval_round2` (R2-1, R2-2, R2-4,
    R2-5 forms blocked with and without `.aiops/`, and `gh pr -R o/r view 1`, `gh api /graphql -f
    query='query{viewer{login}}'` allowed), `test_0029_forge_approval_is_linear` (R2-3: a long `pr pr … $x` command
    decided in under 1 s); `tests/test_forges.py` `Forge.test_redirect_through_the_opener` (a 302 served through
    `_open` raises ForgeError, the target never requested). Each fails before the change but the forge test, which
    pins R1-2 end to end.
  - Then: `make check`; the verifier re-checks `make check` and the corpus; `review.md` final.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Removing signing breaks many fixture-based tests (`tests/test_engine.py` has 100 signing references) | high | medium | S2 changes the fixture once in `tests/helpers.py`; each removed or changed test is logged with the AC that covers it |
| A guard decision changes by accident | low | high | S6 touches only `human_only.py`'s new function; the 911-call corpus and every `tests/test_guards.py` case run unchanged; a reviewer compares decisions against v0.4.4 |
| The forge call reaches the network in tests or the hook path | low | high | the audit takes the forge as a parameter; `forges/` is imported only under `--ci` and `team`; a subprocess test checks `solo`; cold start (a) is measured |
| The typed setup command stops recognizing a v0.4.4 template config | medium | medium | `scaffold-history.json` keeps the old template hashes; a test types `/zouj-ai-sdlc:setup solo` into a repo holding v0.4.4's template |
| The token leaks in an error | low | high | `ForgeError` messages are built from the status and path only; S3's tests assert the token's absence |
| Docs left inconsistent across about 80 files | medium | medium | S7's grep test, with its explicit exceptions |
| This repo's own config switch waits on the human | certain | low | S5 prints the commands; S6 to S8 don't depend on it, and the review runs after it |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_setup.py::Profiles::test_two_profiles`, `::test_strict_refused`, `::test_profile_config`; `tests/test_cli.py::PromptSetup::test_typed_strict_refused` | unit, integration | only `solo` and `team`; R-1's keys; `strict` refused with the procedure; the default reads as `team` |
| AC-2 | `tests/test_engine.py::Approve::test_unsigned_under_both_profiles`; `tests/test_cli.py::Doctor::test_no_signing_rows`, `::test_legacy_approvals_retired`; `tests/test_engine.py::Approve::test_signing_names_gone` | integration | unsigned single-file commits, no key checks, retired command, R-2's names gone |
| AC-3 | `tests/test_engine.py::TeamAudit::*`; `tests/test_forges.py::GitHub::*` | integration, unit | every R-3 pass and fail case, fail closed, push-event lookup, base approvals not re-checked |
| AC-4 | `tests/test_engine.py::SoloAudit::test_structure_only`, `::test_no_forge_import`; `TeamAudit::test_profile_from_base` | integration | `solo` needs no token or network; the base's profile decides |
| AC-5 | `tests/test_guards.py::HumanOnlyEveryRepo::test_0029_forge_approval`; `tests/test_rules.py` registry sync | unit | AC-5's blocked and allowed forms in both kinds of repo |
| AC-6 | `tests/test_cli.py::Doctor::test_migration_from_strict`; `tests/test_lifecycle.py::Upgrade::test_0_5_0_migration`; `tests/test_engine.py::Migration::test_done_intents_still_pass` | integration | warnings, human-only migration, nothing removed, old approvals still pass |
| AC-7 | `tests/test_core_parity.py` (the corpus), `tests/test_guards.py` (unchanged cases), `tests/test_core.py::Contracts::*`; `scripts/cold-start.py` | regression, unit, measure | no drift; contracts conform; hooks import no `typing`/`guards`/`contracts`/`forges`; +2 ms |
| AC-8 | `tests/test_cli.py::Docs::test_docs_describe_0029`, `::test_changelog_has_the_release`; `tests/test_shell_hooks.py::test_version_matches_changelog` | docs | every R-9 file in sync, ADR 0006, the workflow's permission, 0.5.0 |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-13 | S0 | Baseline cold start at v0.4.4, recorded before any change: (a) 24.2 ms, (b) 72.4 ms, (c) 67.4 ms, bare 15.2 ms | the AC-7 reference | (intent) |
| 2026-12-13 | S1 | A temporary `approvals.signed_required(cfg)` keeps v0.4.4's default (signed unless `solo`) for a config without `require_signed_approvals`, now that `DEFAULT_CONFIG` and the template drop the key | keeps S1 green while signing still exists; S2 removes it with signing | (S1 green) |
| 2026-12-13 | S1 | `lifecycle.config_written` (and `setup._as_setup_writes` through it) also accepts v0.2.0 to v0.4.4's template (`require_signed_approvals: true`) and their three profile configs (`setup.LEGACY_TEMPLATE_KEYS`, `LEGACY_PROFILE_CONFIG`); test `Profiles0029.test_v044_configs_count_as_setup_written`, written with the fix | the plan's risk row: without it a repo set up by v0.4.4 lost the typed first-profile command and had its config flagged for review | (S1 green) |
| 2026-12-13 | S1 | `defaults/scaffold-history.json` regenerated now (the plan had it in S8), and a CHANGELOG `[Unreleased]` entry started; `test_changelog_has_the_release` pairs 0024's "`[Unreleased]` empty" check with the history (empty at a release commit, entries and an `unreleased` scaffold between releases) | the template changed in S1, and the two checks could both hold only at a release commit | (S1 green) |
| 2026-12-13 | S1 | Text outside the plan's files: `hooks/engine.sh`'s session-start hint and `evals/profile-by-setup-command/graders/config-unchanged.md`'s template pattern follow the two profiles and the new template | both name the profiles or the template; tests pin them | (S1 green) |
| 2026-12-13 | S1 | Tests changed (AC-1 covers each): `test_setup`: `strict` stand-ins became `team` (Owned, the downgrade test's "same profile" case), signing-key assertions became the new keys (`test_fresh_repo_each_profile`, the Owned steps and diffs), `test_team_and_strict_steps` became `test_team_steps`, `test_team_reply_has_signing_steps` became `test_team_reply_has_the_roles_step`, `test_strict_reply_has_codeowners_step` removed (`Profiles0029.test_typed_strict_refused`), `test_unknown_name` and the usage texts name two profiles, `test_interactive_profile_is_written` picks `solo`, `test_profile_from_config_says_changes_are_steps` uses `team`; `test_cli`: `test_strict_requires_codeowners` became `test_codeowners_is_a_recommendation`, the profile-list and scaffold pins; `test_engine`: `test_audit_requires_a_touch_key_under_strict` removed; `test_playbook`: the three `test_strict` walks removed; `test_guards`: the session-start hint pin (hook text, no guard decision) | `strict` is gone (AC-1) | (S1 green) |
| 2026-12-13 | S1 | The G-GATE-07 block message still names `/zouj-ai-sdlc:setup solo\|team\|strict` (`guards/human_only.py`); it changes in S6 with G-GATE-08, which edits that module and its verbatim test | keeps every guard change in one step | (S1 green) |
| 2026-12-13 | S2 | `approve` now runs the repo-local config check (`local_config_keys`) in every profile, where v0.4.4 ran it only when signing was required, and `doctor` gained a "repo-local git config holds only basics" row in place of its signing rows | R-2 keeps that check "before any git"; without signing it would otherwise have run under no profile | (S2 green) |
| 2026-12-13 | S2 | Also removed: `SIGNING_HELP`, `KEY_HELP`, `SSH_KEYGEN`, `SSH_ADD`, `KEY_POLICIES`, `KEY_TYPE_RE`, `_is_ancestor`, the `gpg.*` entries of `PINNED`, `_commit_alone`'s `sign` argument, `cli._doctor_signing` and `_is_ssh_identity`, `setup._signing_rows`, the card's terminal line for a gate (`terminal_lines`) and the `where` text "when signing needs your passphrase"; `setup.TRUST_LISTS` keeps only `allowed-commands` | each existed only for signing or the signer and legacy lists | (S2 green) |
| 2026-12-13 | S2 | `tests/test_core.py::Contracts::test_conformance` asserts `approvals` no longer conforms to `ForgeAdapter` (S3 writes the new contract) | removing `approvals.signature` broke the v0.4.4 assertion | (S2 green) |
| 2026-12-13 | S2 | Tests removed (AC-2 and AC-4 cover their subject, `NoSigning0029` and `NoSigningCli0029`): `test_engine.Approvals` `test_key_policy_requires_a_human_per_signature`, `test_refuses_without_signing_key_before_stamping`, `test_approval_commit_is_signed`, `test_ci_audit_can_require_signed_approval_commits`, `test_audit_requires_allow_listed_signer`, `test_legacy_needs_full_sha_and_clean_commit`, `test_legacy_write_only_pre_signing_on_main`, `test_sk_key_without_touch_rejected`, `test_no_touch_option_matched_in_any_case`, `test_strict_policy_requires_a_touch_key`, `test_audit_accepts_allow_listed_signer_against_base`, `test_audit_bootstraps_when_base_has_no_signer_list`; `test_cli` `test_terminal_line_when_a_passphrase_key_signs`, `test_legacy_approvals_is_human_only`; `test_lifecycle` `test_legacy_approvals_listed_never_run` | each tested signing, the signer list or the legacy list | (S2 green) |
| 2026-12-13 | S2 | Tests changed: `test_signing_toolchain_is_pinned` became `test_approval_toolchain_is_pinned` (asserts no `gpg.` or `-S`), `test_repo_local_config_is_allow_listed` reads `local_config_keys` and `approve`; `test_cli`: `test_terminal_line_when_a_gate_needs_the_terminal` became `test_no_terminal_line_at_a_gate`, `test_prompt_approval_explains_terminal_fallback` became `test_prompt_approval_refused_on_repo_local_config`, `test_doctor_checks_signing` became `test_doctor_checks_repo_local_config`, `test_approval_phrases_unchanged` and the `where` list follow; `test_lifecycle`'s migration test uses a stand-in migration; `test_shell_hooks` drops the help texts; `test_playbook` walks both profiles with the typed phrase and no key patch; `test_setup`'s three trust-list tests use `allowed-commands`, and `test_fresh_repo_each_profile` asserts no signing step; `NoSigning0029.no_key` tolerates a missing key; `tests/helpers.py`'s fixture is a `solo` repo with no key | signing is gone (AC-2) | (S2 green) |
| 2026-12-13 | S3 | `GitHubForge` also has `change()`, the pull request number from the event file (`None` for a push), outside the `ForgeAdapter` contract; `trust` delegates to `approvals.trust` through `forges.github._git_trust`; the `Review` tuple's third field is `commit` (R-6 named it `commit`, the API `commit_id`) | the change being audited comes from the CI event, which is GitHub's, not every forge's | (S3 green) |
| 2026-12-13 | S3 | `GitHubForge` refuses a pull request number that isn't a positive integer and a sha that isn't full, before any request, and sends `User-Agent: zouj-ai-sdlc-audit` (GitHub requires one) | no path built from bad input; the token goes only to the API | (S3 green) |
| 2026-12-13 | S4 | `audit(..., forge=)` takes a zero-argument callable, not a forge, so `cmd_validate` builds `GitHubForge` only when an approval commit needs a review (a missing token then fails only such a commit); the team audit applies to every profile but `solo`, so a removed or unknown profile is held to `team`; without `--base` the anchor is the config's `main_branch`; a role entry that isn't a GitHub login is an error (bots can't be listed) | fail closed, and a solo audit or one with nothing new never reads the forge | (S4 green) |
| 2026-12-13 | S4 | `test_role_problems` commits each base on a detached HEAD (the red commit force-moved a checked-out branch); fixed with the code | a test bug, not a behavior | (S4 green) |
| 2026-12-13 | S5 | The scaffold no longer ships `.aiops/config/allowed-signers` and `legacy-approvals` (planned for S7's template sweep), `lifecycle.NEVER_DECLINED` drops `allowed-signers`, and the core part is 14 files (tests' counts updated); `test_setup.Unreviewed` uses `readonly-exempt` as its planted human-owned file | otherwise every new repo would get files `doctor` asks the human to delete | (S5 green) |
| 2026-12-13 | S5 | `machine.config` reads `strict` as `team` and keeps the written value as `configured_profile`; `migrations.obsolete(root)` is the one list `doctor` and the 0.5.0 migration share | one detection for both surfaces | (S5 green) |
| 2026-12-13 | S5 | This repo's own config (`{"approval_key_policy": "any"}`, no profile) and its two signer files are left for the human's terminal step at the end of S5 | `.aiops/config*` is human-owned | (S5 green) |
| 2026-12-13 | S6 | `tests/fixtures/guards-v0.4.3.json` records the new `_forge_approval` (name, sha256, uses) and `_human_only`'s new sha256 and its use of `_forge_approval`; `guards-layout.json` places it in `human_only`; the facade re-exports it | `test_verbatim`'s rule: each change to the gate guard's code is a visible fixture change | (S6 green) |
| 2026-12-13 | S6 | G-GATE-08 also refuses a short-flag cluster holding `a` (`-ab LGTM`), `gh api --input` and `-X…`/`--method=` spellings, with a substring gate (`"gh" in plain`) before its scan; its test also has a `test_0029_setup_hint_names_two_profiles` case for G-GATE-07's hint, whose red expectation (`solo|team)`) was corrected in green to the message's actual `` setup solo|team` sets up `` | fail closed on gh's flag parsing; the hint's text has a backtick | (S6 green) |
| 2026-12-13 | S7 | `test_docs_describe_0029`'s grep scope is R-9's files plus `agents/` and `docs/` (but `docs/adr/`, `docs/legal/` and `evals/results/`, past run outputs), and its exemptions, besides the hook-profile and migration lines, cover a section whose heading names 0.5.0 and plain-English `strict` ("strict TDD", "strict read-only", "(strict)", `--strict`, "non-strict"), all set in green | migration notes span a section; the English uses aren't the profile | (S7 green) |
| 2026-12-13 | S7 | Older doc pins updated to the 0.5.0 wording: `test_setup_skill_asks_for_the_command` and `test_skills_name_where_and_with` (`setup solo|team`), `test_docs_describe_0026` ("CI audit"), `test_docs_describe_the_governance_core` and `test_shell_hooks.test_docs_state_the_residuals` (the "approval toolchain" row, which names "no signing" where it named `gpg.ssh.program`); README keeps the terminal `approve` command `test_setup_hints_are_global_and_runnable` pins | the text they pinned described signing | (S7 green) |
| 2026-12-13 | S7 | Also changed: the intent, spec, plan and using-zouj-ai-sdlc skills' passphrase hand-off, CODEOWNERS' comments, `docs/enforcement.md`'s approval row, `docs/roadmap.md`'s profile sentence, the `profile-by-setup-command` eval prompt; architecture's Approval isolation section is rewritten for the review | R-9: signing text replaced, never left dangling | (S7 green) |
| 2026-12-13 | S7 | `test_shell_hooks.test_docs_state_the_residuals` pinned v0.4.4's signing residuals (a separate OS user, `"approval_key_policy": "any"`); it now pins 0.5.0's: Approval isolation names the token, G-GATE-08, `curl` and `team.roles`, and README, SECURITY.md and architecture.md name G-GATE-08 | those residuals went with signing | (S7 green) |
| 2026-12-13 | S8 | Cold start, `scripts/cold-start.py --runs 20` interleaved with v0.4.4 (`git archive v0.4.4 lib schemas defaults`), three rounds; (a) `adapters.claude_code`: v0.4.4 27.8 / 24.9 / 24.3 ms, 0.5.0 29.1 / 24.3 / 24.3 ms (medians 24.9 and 24.3: −0.6 ms, within +2 ms); (b) `cli`: 90.8 / 74.7 / 76.6 against 86.8 / 80.0 / 74.4; (c) `guards`: 80.3 / 69.8 / 71.1 against 70.1 / 72.3 / 69.9; bare 15.1–16.6 ms | AC-7's latency invariant | (S8 green) |
| 2026-12-13 | S8 | `test_cli`'s README status pin (`stable within 0.4.x`) moved to 0.5.x in green; the red commit missed it | a version pin | (S8 green) |
| 2026-12-13 | S9 | R1-7, the plan's test table against the code: `Profiles::*` is `test_setup.Profiles0029`; `Approve::test_unsigned_under_both_profiles` and the other R-2 rows are `test_engine.NoSigning0029`; `Doctor::test_no_signing_rows` is `test_cli.NoSigningCli0029.test_doctor_has_no_signing_rows`; `Migration::test_done_intents_still_pass` is `test_cli.Migration0029.test_this_repos_done_intents_still_pass`; `GitHub::*` is `test_forges.Forge`; `SoloAudit` is `test_engine.TeamAudit.test_solo_validate_imports_no_forge` and `test_profile_comes_from_the_base`; `PromptSetup::test_typed_strict_refused` is `test_setup.Profiles0029.test_typed_strict_refused` | the classes were named per intent (the files hold older classes of the same subject) | (S9) |
| 2026-12-13 | S9 | R1-6: `docs/examples/0001-csv-export` ships placeholder stamps (`approved-sha256: <stamped by the engine>`), stale under any engine, so AC-6's clause is read as "the example, approved through the engine, passes the 0.5.0 audit": `Migration0029.test_docs_example_passes_the_audit` sets each artifact to Draft and approves it, then `validate --all --ci --base HEAD` exits 0. The test passed at its red commit (d695fc5): it adds coverage, no code change was needed | the example isn't a repo with approval commits | (S9) |
| 2026-12-13 | S9 | `test_forges.Forge.serve` patches `forges.github._open` (the no-redirect opener) instead of `urllib.request.urlopen`, so every forge test was red at d695fc5 until `_open` existed; `GitHubForge` closes an `HTTPError` before raising (the ResourceWarnings the verifier saw); `tests/fixtures/guards-v0.4.3.json` and `guards-layout.json` record `_human_only`, `_forge_approval` and the new `_gh_word` and `_api_approves`, re-exported by the facade; the pre-check before `_forge_approval` is `gh`, `$` or a backtick in the text | R1-2's opener; R1-1's `${G}` names no `gh` | (S9) |
| 2026-12-13 | S10 | R2-1 was a decision change S9 made without logging it: S9's `args[:1] == ["review"]` let `gh pr -R o/r review 1 --approve` through, blocked at 3497ac7 (S6); S10's `_pr_subcommand` skips `pr`'s options. `_forge_approval` now runs on every command (the `gh`/`$`/backtick pre-check is gone: `g[h]` and `{gh,}` name no `gh`), affordable since its scan is linear (R2-3: 60 KB in well under 1 s, from about 25 s); `tests/fixtures/guards-v0.4.3.json` and `guards-layout.json` record `_human_only`, `_forge_approval`, `_gh_word`, `_api_approves` and the new `_pr_subcommand` and `_graphql_path` | review round 2 | (S10) |
| 2026-12-13 | S10 | `Forge.test_redirect_through_the_opener` passed at its red commit (c77b4d6): it pins R1-2, fixed in S9, end to end (a 302 through `_open`, the target never requested), as the plan says | coverage, review round 2's MINOR | (S10) |
| 2026-12-13 | S10 | R2-4's shell function and `hash -p` forms and `gh${IFS}…` stay open, listed in "Left open by 0029"; `defaults/rules.md` names them instead of "as with G-GATE-07" | zoujagger's S10 scope | (S10) |
| 2026-12-13 | S10 | The verifier's re-check found R2-2 still passed with a fragment (`gh api /graphql#x -F query=@q`, `graphql#x`) or an upper-case path (`HTTPS://API.GITHUB.COM/GRAPHQL`); `_graphql_path` now drops `#…` as it drops `?…` and compares the last segment case-insensitively (red adddd1c), the fixture records it; `defaults/rules.md` names `gh${IFS}…` with the forms left open. Kept inside S10, the same class as R2-2, with no plan change | verifier re-check | (S10) |
