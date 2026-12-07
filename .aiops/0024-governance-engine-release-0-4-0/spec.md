---
id: 0024
title: Governance engine positioning and release 0.4.0
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-05
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-05T15:11:42Z
approved-via: cli
approved-sha256: 8e03554032a3515aeedf067374fc750e653deaab3b25c4af06934dc1eb3e4d38
---

# Spec: Governance engine positioning and release 0.4.0

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
Main holds intents 0022 (PR #43) and 0023 (PR #45): every guard now decides in a harness-neutral Python core behind a
`ToolCall` → `Decision` port, with Claude Code as its adapter; no hook uses jq; python3 >= 3.9 is needed by more hooks;
and several decisions are stricter. Its tree still says `0.3.0`. This change restates the project's identity as a
**deterministic AI SDLC governance engine**, with Claude Code as its first native adapter and the only one today, in
the README, the plugin and marketplace manifests and `CLAUDE.md`; makes the README present the core, the gates, the
test lock and the fail-closed design as the main features; and releases it all as **0.4.0**, with a CHANGELOG section
that tells upgraders what now needs python3 and what blocks where it didn't. After the merge, at zoujagger's request,
the merge commit is tagged `v0.4.0`, published as the latest GitHub release, and the repository description is
updated. Wording, version and docs only (intent: Desired outcome, Constraints).

## Requirements
- **R-1: the manifest description.** `.claude-plugin/plugin.json` `description` becomes:
  "Deterministic AI SDLC governance engine, with Claude Code as its first native adapter (the only one today): a
  Python core decides every guarded tool call and fails closed, human approval gates (intent → spec → plan →
  implement → review) over Git-versioned Markdown artifacts, a test lock for TDD, and a signed-approval audit in CI."
  `name`, `license` and every other field except `version` (R-6) are unchanged.
- **R-2: the marketplace description.** `.claude-plugin/marketplace.json`'s plugin entry `description` becomes:
  "Deterministic AI SDLC governance engine, with Claude Code as its first native adapter (the only one today): human
  approval gates (intent → spec → plan → implement → review), a test lock and fail-closed guards." Its
  `metadata.description` ("zoujagger's Claude Code plugins") and the plugin `name` are unchanged.
- **R-3: `CLAUDE.md`.** The opening sentence becomes "This repo is **zouj-ai-sdlc**, a deterministic AI SDLC
  governance engine with Claude Code as its first native adapter (the only one today), shipped as a Claude Code
  plugin, and it dogfoods itself: …"; the rest of the file is unchanged. The file is locked to the agent until
  EXECUTION (intent: Constraints).
- **R-4: the README identity.** The intro paragraph after the demo and the `**Category:**` and `**Current
  implementation:**` bullets state the R-1 identity: a deterministic AI SDLC governance engine; Claude Code is its
  first native adapter and the only one today, packaged as a Claude Code plugin (skills, agents and hooks) around the
  `sdlc` engine. No other runtime or harness is claimed as supported. The "Coding agents skip steps" problem
  statement, the demo, the state diagram, the `**Engineering practices:**` bullet with its
  `docs/sdlc.md#engineering-practices` link and the `**Objective:**` bullet (the local hooks a deterrent, not a
  sandbox; the signed-approval CI audit the hard guarantee, linking `docs/enforcement.md`) are kept.
- **R-5: the README features.** Above `## Start using`, the README names the engine's four main features, each with
  the mechanism behind it and a link to its reference:
  - **The governance core (hexagonal):** one port, `core.decide(ToolCall) -> Decision`; an adapter per coding agent
    turns its hook payload into a `ToolCall` and the `Decision` back into the agent's allow or block
    (`lib/sdlc_engine/adapters/claude_code.py`, the only adapter today); the rules never read a harness payload. Link:
    `docs/architecture.md#the-governance-core-ports-and-adapters`.
  - **Human-in-the-loop gates:** intent → spec → plan → implement → review; only a human opens a gate (the typed
    phrase or `sdlc approve`) and merges; code is read-only until the plan is approved. Link: `docs/state-machine.md`.
  - **The test lock (TDD):** `/zouj-ai-sdlc:fix` locks the approved failing test, and `guard-tests` refuses edits to
    the locked test files until the fix is green (`G-TEST-01`, `G-TEST-02`); each plan step runs proof test, see it
    fail, code, green.
  - **Fail closed:** a guard that can't decide blocks: a crash, unreadable hook input, an unusable pattern list, a
    bound reached or a missing python3 is a `G-FAIL-01`…`G-FAIL-06` block that says why and what to do. Link:
    `docs/enforcement.md`.
- **R-6: the release.**
  - **The manifest:** `plugin.json` `version` `0.4.0`; `license` stays `AGPL-3.0-or-later`.
  - **The CHANGELOG:** `## [0.4.0] - 2026-12-05`, above `## [0.3.0]`, no banner. A lead line names
    `.aiops/0022-hook-governance-core/`, `.aiops/0023-remaining-guards-onto-core/` and
    `.aiops/0024-governance-engine-release-0-4-0/`, and says why this is a minor release. An `### Upgrading from 0.3.0`
    list, before the entries, calls out:
    - **no hook uses jq** (`hooks/lib.sh` is gone); the opt-in `maintain` workflow still uses jq on the CI runner;
    - **python3 >= 3.9 is now required** for Read, Grep, Glob, Edit and Write calls (0022), MCP deploy tools and, in
      initialized repos, the inner-loop hooks `post-edit-format` and `stop-verify` (0023); Bash calls already needed
      it; without it these block with `G-FAIL-04`;
    - **the secret scan lists directories in name order** (commit 1ee52e7), so a block names the first secret by name
      (`.env/` before `id.pem/`) on every filesystem; no new `[Unreleased]` line exists for it today;
    - **0023's hardening:** the bounded secret-scan glob walk (1,024 entries, 5 s, `G-FAIL-03`), the 65,536-byte
      `guard-bash` command bound (`G-FAIL-05`), the linear checks (`guard-deploy`, the gcloud token check) and the
      stricter decisions listed in its entry, which can surface new blocks.
  - **`### Changed`:** the positioning (README, manifest and marketplace descriptions, `CLAUDE.md`); 0023's and
    0022's entries, moved unchanged from `[Unreleased]`, apart from wording that names `[Unreleased]` or "0.3.0" as
    the current release.
  - **`[Unreleased]`** stays as an empty heading; links `[Unreleased]: …/compare/v0.4.0...HEAD` and
    `[0.4.0]: …/compare/v0.3.0...v0.4.0`; the older links are unchanged.
  - **The README:** the status line `> **Status: 0.4.0.** The gates, the guards and the artifact formats are stable
    within 0.4.x; …`, and the four pins name `v0.4.0` (both `marketplace add …@v0.4.0` commands, the clone's
    `checkout v0.4.0`, the settings snippet's `"ref"`). The Requirements line keeps `git`, `make`, `python3` ≥ 3.9
    (stdlib only) and Claude Code ≥ 2.1, and every Quick start and setup step stays as it is.
  - **The scaffold history:** `defaults/scaffold-history.json` gains `0.4.0` from `python3 scripts/scaffold-history.py`.
    No scaffold file changed since `v0.3.0` (`--check` passes on this branch), so it equals `0.3.0`'s entry; released
    entries are unchanged and there is no `unreleased` key.
  - **The date:** the day the PR opens; corrected before the merge if it lands later (a logged deviation).
- **R-7: the tests.**
  - `test_version_matches_changelog` (`tests/test_shell_hooks.py`) and `test_changelog_has_the_release`
    (`tests/test_cli.py`) expect `0.4.0`. The newest section names `.aiops/0022-hook-governance-core/`,
    `.aiops/0023-remaining-guards-onto-core/`, `jq`, `python3 >= 3.9`, `G-FAIL-04` and `name order`; 0021's checks
    (`.aiops/0020-guard-fail-closed/`, `G-FAIL-03/05/06`) move to an explicit `## [0.3.0]` slice; the `[0.2.1]` slice
    keeps `AI-native software engineering framework` (history); the earlier slices are unchanged.
  - `test_docs_describe_the_governance_core` and `test_docs_describe_0023` read the `## [0.4.0]` section instead of
    `[Unreleased]`, with their checks unchanged.
  - `test_framework_positioning` (0019) becomes the governance-engine positioning test: both manifest descriptions,
    `CLAUDE.md` and the README contain `deterministic AI SDLC governance engine` (case-insensitive), `first native
    adapter` and `the only one today`; neither manifest description contains `orchestration`, `guarantee`, `sandbox`
    or `zero-dependency`; the README contains no `zero-dependency` or `zero dependency`, and each `guarantee` in it is
    the phrase `the hard guarantee` (the signed-approval audit); the README names `core.decide`, `ToolCall`,
    `Decision`, `adapters/claude_code.py`, `G-TEST-02`, `G-FAIL-` and links
    `docs/architecture.md#the-governance-core-ports-and-adapters`; 0019's `docs/sdlc.md` practices checks and the
    `docs/sdlc.md#engineering-practices` link are kept.
- **R-8: nothing else changes:** no engine, hook, guard decision, skill, agent, template or schema behaviour; the
  plugin id, command prefix, skill names, hook ids, license and copyright notices; generated eval results keep their
  version strings. No `docs/` page changes; the README links to them as they are.
- **R-9: after the merge** (at zoujagger's request, done by the agent only when asked): an unsigned annotated tag
  `v0.4.0` (`zouj-ai-sdlc 0.4.0`) on the merge commit, pushed; a GitHub release `0.4.0`, not a pre-release, marked
  latest, notes = the CHANGELOG section; then the repository description set to "Deterministic AI SDLC governance
  engine, with Claude Code as its first native adapter: human approval gates, a test lock and fail-closed guards over
  Git-versioned Markdown artifacts."
- **Non-functional:** at the release commit `make check`, `make validate` (`claude plugin validate .`) and
  `python3 scripts/scaffold-history.py --check` pass. Accuracy: "fails closed", never "guarantees" for the hooks;
  "stdlib-only, no third-party Python packages", never "zero-dependency" (it needs python3 >= 3.9, git and make).

## Acceptance criteria
- **AC-1**: Given the README, the plugin and marketplace descriptions and `CLAUDE.md`, when a reader opens any of
  them, then each describes a deterministic AI SDLC governance engine with Claude Code as its first native adapter
  and says it is the only one today, with no overclaiming (no guarantee for the hooks, no zero-dependency claim, no
  other runtime).
- **AC-2**: Given the README, when a reader looks for what the engine is, then before the setup routes it presents
  the governance core (a `ToolCall` → `Decision` port with adapters), the human-in-the-loop gates (intent → spec →
  plan → implement → review), the test lock and the fail-closed design, each linked to its reference, and every
  setup instruction still works as written.
- **AC-3**: Given the release, when `plugin.json` and the README are read, then the version is `0.4.0`, the status
  line names `0.4.0` and `0.4.x`, every pin names `v0.4.0` and no `v0.3.0` pin remains.
- **AC-4**: Given the CHANGELOG, when an upgrader from 0.3.0 reads it, then the newest release is `[0.4.0] - <date>`
  comparing from `v0.3.0`, holding 0022's and 0023's entries and saying that no hook uses jq, where python3 >= 3.9 is
  now required, that the secret scan lists directories in name order, and which hardening can surface new blocks;
  `[Unreleased]` is empty.
- **AC-5**: Given the change, then `defaults/scaffold-history.json` has a `0.4.0` entry equal to `0.3.0`'s with the
  released entries unchanged, only R-1 to R-7's files and `.aiops/0024-*` changed, and `make check`,
  `claude plugin validate .` and `scaffold-history.py --check` pass.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
**Risk: low.** No policy-compliance high-risk trigger applies: no authentication, payment, personal data, deletion,
cross-region transfer or public API change. The change is wording, a version string, a history entry and tests
(R-8); no engine, hook, guard list, schema, approval, lock or audit path changes. No personal data, secret or third
party is added (policy-compliance: nothing to list). The only outward effects are the pins and the post-merge GitHub
steps, flagged below.

- ⚠️ **Overclaiming in the new positioning.** "Governance engine", "deterministic" and "decides every guarded tool
  call" could be read as a sandbox or a guarantee, while the local hooks are a deterrent and the hard guarantee is the
  signed-approval CI audit (`docs/architecture.md`, last paragraph of the Threat model; README.md:38 and :211 say the
  same). → Mitigation: R-1, R-2 and R-5 say "fails closed" (a guard that can't decide blocks), never "guarantees";
  R-4 keeps the `**Objective:**` bullet (deterrent, not a sandbox; the audit the hard guarantee); R-7's positioning
  test bans `guarantee`, `sandbox`, `orchestration` and `zero-dependency` from both manifest descriptions and allows
  `guarantee` in the README only as `the hard guarantee`; "the only one today" keeps any other harness from being
  claimed. "Deterministic" is accurate for the core's decisions on a given `ToolCall`, not for the agent; the README
  feature text should say the core is deterministic, never the agent. → zoujagger. [AC-1], R-1, R-2, R-4, R-7
- ⚠️ **The scaffold's CI pin points at a tag that doesn't exist until R-9.** `cli.rendered_template`
  (lib/sdlc_engine/cli.py:526-529) writes `v<plugin_version()>` (from `plugin.json`, cli.py:534-535) into every
  `ZOUJ_SDLC_REF:` of the scaffolded workflows (`aiops-gates.yml:19` and the opt-in `claude-*.yml`) and the settings
  `ref`; `sdlc upgrade` re-pins them (`lifecycle.py:661`). Between the merge and the tag, a repo scaffolded or
  upgraded from main gets `v0.4.0`, its `aiops-gates` fetch (`aiops-gates.yml:29`) fails and the audit is red: it
  fails closed, never open, and the README's `@v0.4.0` installs fail the same way. → Mitigation: R-9 tags the merge
  commit at once, as for 0.2.1 and 0.3.0; R-9's check confirms the tag resolves to the merge commit. The workflows
  already advise pinning a full sha (the comment on each `ZOUJ_SDLC_REF:` line). → zoujagger (when to run R-9).
  [AC-3], R-6, R-9
- ⚠️ **Upgrade: python3 now needed by more hooks, jq by none.** A user on 0.3.0 without python3 >= 3.9 who updates
  the plugin sees Read, Grep, Glob, Edit, Write, MCP deploy tools and (in initialized repos) the inner-loop hooks block
  with `G-FAIL-04`; 0023's bounds can surface new `G-FAIL-03`/`G-FAIL-05` blocks. Each is a fail-closed block that
  says why and what to do (docs/enforcement.md:22-24), never a silent allow; dropping jq only removes a dependency
  (the opt-in `maintain` workflow still runs jq on the CI runner, templates/scaffold/.github/workflows/
  claude-maintain.yml:43-44, 96). The risk is availability, not safety: an upgrader can be stopped until python3 is
  installed. → Mitigation: R-6's `### Upgrading from 0.3.0` list, before the entries, and the minor bump that signals
  a changed requirement; the README Requirements line already names python3 >= 3.9; plugin installs are pinned by tag,
  so nobody moves to 0.4.0 without choosing to. → zoujagger. [AC-4], R-6
- ⚠️ **Outward-facing GitHub steps (tag, release, repository description).** They are public, outside the tree, and
  not reviewed in the PR; a wrong tag target or text would mislead installers. → Mitigation: R-9 runs only after the
  human merges and only at zoujagger's request; the release notes are the reviewed CHANGELOG section; the description
  is R-9's text, which follows R-2's reviewed wording and its accuracy rules (no guarantee, sandbox or zero-dependency
  claim); the tag is unsigned as in earlier releases, because the signed approvals and the CI audit carry the
  guarantee, not the tag. → zoujagger. R-9
- ⚠️ **`CLAUDE.md` is agent instruction.** Only its opening sentence changes (R-3), so no rule, lesson or command
  moves; it stays locked to the agent until EXECUTION. → zoujagger (reviews the diff). [AC-1], R-3
- **Ownership.** Every touched file (README.md, CLAUDE.md, CHANGELOG.md, `.claude-plugin/*.json`,
  `defaults/scaffold-history.json`, `tests/`, `.aiops/0024-*`) is covered by `.github/CODEOWNERS` (`*` and `/.aiops/`
  → @zoujagger); no CODEOWNERS, workflow, `.aiops/config*` or `.claude/settings.json` change. [AC-5]
- **Scaffold history.** No scaffold file changed since `v0.3.0` (`git log v0.3.0..HEAD -- templates/scaffold` is
  empty), so the `0.4.0` entry equals `0.3.0`'s and `sdlc upgrade` from 0.3.0 changes only the pinned ref; the
  released entries are unchanged, so adoption of older installs is unaffected. [AC-5], R-6
- No data leak: no log, error, export, cache or analytics path changes; the CHANGELOG and release notes name rule ids
  and paths that are already public in the repository.

## Architecture
No diagram: no multi-step data flow, state transition or table changes.

- **Where identity is stated** (as in 0019): README.md (the intro and the `**Category:**`/`**Current
  implementation:**` bullets, README.md:14-27), `plugin.json` `description` (plugin listings, `claude plugin
  validate`), `marketplace.json` (the marketplace view), `CLAUDE.md`'s first line (agent context), and the GitHub
  repository description (a setting, R-9). Installation, runtime and identifier mentions (the plugin id, the
  `/zouj-ai-sdlc:` prefix) stay (R-8).
- **The features section (R-5)** links to existing references and adds no page: the core is described in
  `docs/architecture.md#the-governance-core-ports-and-adapters`, the gates in `docs/state-machine.md`, fail-closed in
  `docs/enforcement.md`. Names it cites exist in the code: `core.decide` and `ToolCall`/`Decision`
  (`lib/sdlc_engine/core/port.py`, `core/model.py`), `lib/sdlc_engine/adapters/claude_code.py`, `G-TEST-01/02`
  (`core/rules/tests.py`).
- **Where the version lives** (as in 0018-0021): `plugin.json` `version`. From it `cli.plugin_version()`
  (cli.py:534) gives the scaffold's rendered ref, the agent's `upgrade` pins and install-state's `plugin_version`;
  `lifecycle.history_key()` (lifecycle.py:378-380) looks the running version up in `defaults/scaffold-history.json`,
  so the `0.4.0` entry must land in the same commit as the bump, written by `scripts/scaffold-history.py` and checked
  by `--check` (AC-5). The README's four pins and status line are text, kept in step by R-7's tests.
- **The CHANGELOG** moves 0022's and 0023's `[Unreleased]` entries into `[0.4.0]` unchanged, with an
  `### Upgrading from 0.3.0` list first, so upgraders read the requirement changes before the detail. The release
  tests that read `[Unreleased]` (`test_docs_describe_the_governance_core`, `test_docs_describe_0023`) move to the
  `[0.4.0]` slice; 0021's move to an explicit `[0.3.0]` slice (R-7).
- **Why minor, not patch:** 0.3.x promised stable guards; 0022 and 0023 change what a hook requires (python3 for
  more hooks) and what it refuses (new bounds), which an upgrader can notice. Planned in the 0022 and 0023 specs and
  chosen by zoujagger (intent: Constraints).
- **Alternatives not taken:**
  - *Tag main as it is:* the tree names `0.3.0`, so `sdlc init` would pin new repos' CI to the old tag (intent:
    Problem).
  - *Release first, reposition in a later 0.4.1:* two releases, and the 0.4.0 listing would describe the old
    identity for the same code; zoujagger chose one change.
  - *Rename the project or plugin id to match the identity:* breaks every installed marketplace entry, the
    `/zouj-ai-sdlc:` prefix and the scaffolded pins (intent: Out of scope).
  - *A new docs page for the features:* duplicates `docs/architecture.md` and `docs/enforcement.md`; R-8 keeps
    `docs/` unchanged and the README links to them.
- **No ADR:** nothing is hard to reverse. The wording, the version and the history entry revert with the PR; the tag,
  release and repository description can be deleted or restored (Rollout). The positioning extends 0019's approved
  decision rather than reversing one.

## Rollout & rollback
- **Rollout:** one PR, merged (not rebased) by the human. After the merge, at zoujagger's request, R-9: the tag, the
  push, the release, then the repository description. R-9 has no AC: it can only hold after the merge. Its check:
  `git rev-parse v0.4.0^{commit}` equals the merge commit, `gh release view v0.4.0` shows a non-pre-release marked
  latest, and `gh repo view --json description` shows R-9's text.
- **Upgrades:** repos on 0.3.0 move with `sdlc upgrade`; only the pinned ref changes (no scaffold file changed).
  Plugin users move when they update the marketplace pin to `@v0.4.0`; those without python3 >= 3.9 must install it
  first (R-6's upgrade list).
- **Watch:** this repo's CI on the merge commit (`make check`, `claude plugin validate .`), the release's install
  route (`claude plugin marketplace add zoujagger/zouj-ai-sdlc@v0.4.0` resolves), and new issues that report a
  `G-FAIL-04` or a new block after upgrading.
- **Rollback:** revert the PR (`git revert -m 1 <merge>`); if R-9 ran, delete the release and the tag
  (`gh release delete v0.4.0 --cleanup-tag`) and restore the previous repository description. Repos already
  upgraded to `v0.4.0` keep working while the tag exists; after a deletion they re-pin with `sdlc upgrade` from a
  0.3.0 plugin.

## Open questions
- [ ] **The release date:** the day the PR opens (2026-12-05), corrected before the merge if it lands later (a logged
  deviation). (zoujagger)
