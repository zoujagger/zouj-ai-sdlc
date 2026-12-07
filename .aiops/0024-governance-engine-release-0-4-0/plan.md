---
id: 0024
title: Governance engine positioning and release 0.4.0
status: Approved
spec: ./spec.md
created: 2026-12-05
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-05T15:17:29Z
approved-via: cli
approved-sha256: 180bdbb471585e091cd1dd8ef4206a56a24947a55e7475c468e83cc6f3676da5
---

# Plan: Governance engine positioning and release 0.4.0

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Modeled on 0019's plan (positioning, then the release) and 0021's (the release pattern). Two TDD steps and one
verification step; the tag, the release and the repository description (spec R-9) follow the merge and are not plan
steps (listed after the Steps).

1. **S1, positioning (R-1 to R-5):** 0019's `Docs.test_framework_positioning` (`tests/test_cli.py:1263`) is rewritten
   as the governance-engine positioning test (red on the manifest description), then the two manifests, `CLAUDE.md`'s
   first sentence and the README (intro, `**Category:**`/`**Current implementation:**` bullets, the features block)
   turn it green. First because it is the wording the human most needs to review, and the CHANGELOG's positioning
   entry in S2 describes it.
2. **S2, release 0.4.0 (R-6, R-7):** the release tests move to `0.4.0` and the two 0022/0023 docs tests read the
   `## [0.4.0]` section (red), then the version, the CHANGELOG section, the README status line and four pins and the
   scaffold history turn them green.
3. **S3:** verification (`make check`, `make validate`, `scaffold-history.py --check`, the history comparison, the
   file list, the README links and the unchanged setup instructions).

**Stress-test decisions (zoujagger, 2026-12-05):**
1. **The moved 0023 entry gets one fix.** It says python3 is "now required for Bash calls, …", but Bash calls
   already needed it in 0.3.0 (`engine.sh pre-bash` runs in every repo). S2 drops "Bash calls" from that sentence,
   so the release doesn't contradict its own upgrade notes. This departs from spec R-6's "moved unchanged" and is
   logged in the Deviation log when S2 is done. Every other moved word stays as merged.
2. **R-9 waits for the rendered README.** The tag, release and repository description run after the merge, once
   zoujagger has read the README on GitHub. A wording rollback after the tag is a 0.4.1 release: tags are never
   moved, and the repository description is edited in place.
3. **A structural README check, beyond the phrases.** S1's test asserts that `## Main features` has exactly four
   top-level bullets, each with a link. S3 asserts that every README line from `## Start using` on equals
   `origin/main`'s once `v0.3.0` is read as `v0.4.0`.

Each TDD step is two commits, as in 0019 and 0021: a tests-only red commit (`test(...): ... (0024 Sn, red)`), then the
change, whose body carries `Red: <sha> (<the failure>)` and `Green: make check OK (<n> tests)`.

Code reused, not changed: `test_changelog_has_the_release` (`tests/test_cli.py:1400`), `test_version_matches_changelog`
(`tests/test_shell_hooks.py:605`), `test_release_banner_is_not_prerelease` (`tests/test_cli.py:1237`, unchanged and
still green: the new section has no banner), `test_docs_describe_the_governance_core` (`tests/test_cli.py:1287`),
`test_docs_describe_0023` (`tests/test_cli.py:1323`), `scripts/scaffold-history.py` (writes the plugin.json version's
entry from the working tree; `--check` exits 1 when stale). Facts checked while planning: `git log v0.3.0..HEAD --
templates/scaffold templates/stacks` is empty (so the `0.4.0` history entry equals `0.3.0`'s); outside `CHANGELOG.md`,
`.aiops/`, `evals/results/` and the history file, `0.3.0` appears only in `plugin.json:3`, `README.md:3,78,86,95,167`
and the two release tests; the README's only `guarantee`s are `the hard guarantee` (`README.md:38`, `:211`); the
anchor `docs/architecture.md#the-governance-core-ports-and-adapters` is the heading at `docs/architecture.md:44`.

## Steps
- [x] **S1**: State the governance-engine positioning.
  - **Files:**
    - `tests/test_cli.py` (modify): `Docs.test_framework_positioning` becomes `Docs.test_governance_engine_positioning`
      (docstring: 0024 AC-1/AC-2, replacing 0019's check of the old identity). Sketch:
      ```python
      phrase, first, only = "deterministic ai sdlc governance engine", "first native adapter", "the only one today"
      manifest = json.loads(self.text(".claude-plugin/plugin.json"))["description"]
      market = json.loads(self.text(".claude-plugin/marketplace.json"))["plugins"][0]["description"]
      readme, claude = self.text("README.md"), self.text("CLAUDE.md")
      for text in (manifest, market, claude, readme):
          for piece in (phrase, first, only):
              self.assertIn(piece, text.lower(), piece)
      for text in (manifest, market):
          for word in ("orchestration", "guarantee", "sandbox", "zero-dependency"):
              self.assertNotIn(word, text.lower(), word)
      low = readme.lower()
      self.assertNotIn("zero-dependency", low); self.assertNotIn("zero dependency", low)
      self.assertEqual(low.count("guarantee"), low.count("the hard guarantee"))  # only the CI audit's
      top = readme.split("\n## Start using", 1)[0]  # the features come before the setup routes (AC-2)
      features = top.split("\n## Main features\n", 1)[1].split("\n## ", 1)[0]  # stress-test decision 3
      bullets = [b for b in features.split("\n- ")[1:]]
      self.assertEqual(len(bullets), 4, "four main features")
      for b in bullets:
          self.assertRegex(b, r"\]\([^)]+\)", "each feature links its reference")
      for piece in ("core.decide", "ToolCall", "Decision", "adapters/claude_code.py", "G-TEST-02", "G-FAIL-",
                    "docs/architecture.md#the-governance-core-ports-and-adapters", "docs/state-machine.md",
                    "docs/enforcement.md", "intent → spec → plan → implement → review"):
          self.assertIn(piece, top, piece)
      ```
      plus 0019's `docs/sdlc.md` `## Engineering practices` checks and the `docs/sdlc.md#engineering-practices`
      README link, kept unchanged (AC-1, AC-2).
    - `.claude-plugin/plugin.json` (modify): `description` per R-1, word for word; nothing else in this step.
    - `.claude-plugin/marketplace.json` (modify): the plugin entry's `description` per R-2; `metadata.description` and
      `name` unchanged.
    - `CLAUDE.md` (modify): the opening sentence per R-3 ("This repo is **zouj-ai-sdlc**, a deterministic AI SDLC
      governance engine with Claude Code as its first native adapter (the only one today), shipped as a Claude Code
      plugin, and it dogfoods itself: …"), rewrapped at 120 columns; every other line unchanged.
    - `README.md` (modify), top part only (`README.md:14-38`, plus the new block):
      - the intro paragraph (`:14-16`) states the identity: "zouj-ai-sdlc is a deterministic AI SDLC governance
        engine. Claude Code is its first native adapter, and the only one today: the engine ships as a
        [Claude Code](https://code.claude.com) plugin …"; `:18-25` keep their substance, reworded only where they
        name the old category; "deterministic" is said of the core's decisions and the state machine, never of the
        agent;
      - `**Category:**` (`:27`): a deterministic AI SDLC governance engine; `**Current implementation:**`
        (`:28-29`): Claude Code, its first native adapter and the only one today, packaged as a Claude Code plugin
        (skills, agents and hooks) around the `sdlc` engine (Python, stdlib only, no third-party packages);
      - kept as they are: the demo, the "Coding agents skip steps" paragraph, `**Core mechanism:**`,
        `**Engineering practices:**` (with its link), `**Workflow model:**`, `**Objective:**` and the state diagram;
      - a new `## Main features` section between the diagram and `## Start using`, four bullets per R-5: the
        governance core (hexagonal: `core.decide(ToolCall) -> Decision`, an adapter per coding agent,
        `lib/sdlc_engine/adapters/claude_code.py` the only one today, rules never read a harness payload; link
        `docs/architecture.md#the-governance-core-ports-and-adapters`); human-in-the-loop gates (intent → spec → plan
        → implement → review, only a human opens a gate and merges, code read-only until the plan is approved; link
        `docs/state-machine.md`); the test lock (`/zouj-ai-sdlc:fix` locks the approved failing test, `guard-tests`
        refuses edits to it until green, `G-TEST-01`, `G-TEST-02`; each plan step proof test → fail → code → green);
        fail closed (a guard that can't decide blocks: a crash, unreadable hook input, an unusable list, a bound
        reached or a missing python3 is a `G-FAIL-01`…`G-FAIL-06` block that says why and what to do; link
        `docs/enforcement.md`). No `guarantee`, `sandbox` claim or `zero-dependency` in it.
  - **Test first:** the rewritten test fails on the manifest description (`deterministic ai sdlc governance engine`
    not in the 0.3.0 description).
  - Covers: AC-1, AC-2
- [x] **S2**: Release 0.4.0.
  - **Files:**
    - `tests/test_shell_hooks.py` (modify): `ShellHooks.test_version_matches_changelog` expects `0.4.0` (comment:
      every guard on the core, 0022 and 0023, 0024).
    - `tests/test_cli.py` (modify):
      - `Docs.test_changelog_has_the_release`: `version == "0.4.0"`; `0.4.0` a key of
        `defaults/scaffold-history.json`; the newest section names `.aiops/0022-hook-governance-core/`,
        `.aiops/0023-remaining-guards-onto-core/`, `jq`, `python3 >= 3.9`, `G-FAIL-04` and `name order`; 0021's
        checks (`.aiops/0020-guard-fail-closed/`, `G-FAIL-03`, `G-FAIL-05`, `G-FAIL-06`) move to an explicit
        `## [0.3.0]` slice; the `[0.2.1]` slice keeps `AI-native software engineering framework`, `Copyright`, `CLA`;
        the older slices unchanged; the README part: `**Status: 0.4.0.**`, `stable within 0.4.x`, `@v0.4.0` twice,
        `checkout v0.4.0`, `"ref": "v0.4.0"`, and `assertNotIn("v0.3.0", readme)` (replacing the `v0.2.1` check);
        `[Unreleased]` holds no `### ` heading at this release commit (it is empty, R-6).
      - `Docs.test_docs_describe_the_governance_core` and `Docs.test_docs_describe_0023`: read
        `log.split("## [0.4.0]", 1)[1].split("\n## [", 1)[0]` instead of `[Unreleased]`, checks unchanged. In
        `test_docs_describe_0023` the 0023 entry is located after `\n### Changed\n` (the section's lead line also
        names `.aiops/0023-remaining-guards-onto-core/`, so splitting the whole section on it would take the lead
        line, not the entry).
    - `.claude-plugin/plugin.json` (modify): `version` `0.4.0`; `license` unchanged.
    - `CHANGELOG.md` (modify), per R-6:
      ```markdown
      ## [Unreleased]

      ## [0.4.0] - 2026-12-05

      Every guard decides in a harness-neutral Python core (`.aiops/0022-hook-governance-core/`,
      `.aiops/0023-remaining-guards-onto-core/`), and the project is restated as a deterministic AI SDLC governance
      engine with Claude Code as its first native adapter (`.aiops/0024-governance-engine-release-0-4-0/`). A minor
      release because what the hooks require and refuse changed: python3 is needed by more hooks, jq by none, and
      0023's bounds can surface new blocks. Every intentional allow and block is otherwise unchanged.

      ### Upgrading from 0.3.0
      - **No hook uses jq** (`hooks/lib.sh` is gone); the opt-in `maintain` workflow still uses jq on the CI runner.
      - **python3 >= 3.9 is now required** for Read, Grep, Glob, Edit and Write calls (0022), MCP deploy tools and,
        in initialized repos, the inner-loop hooks `post-edit-format` and `stop-verify` (0023); Bash calls already
        needed it. Without it these block with `G-FAIL-04`.
      - **The secret scan lists directories in name order** (1ee52e7), so a block names the first secret by name
        (`.env/` before `id.pem/`) on every filesystem.
      - **0023's hardening can surface new blocks:** the bounded secret-scan glob walk (1,024 entries, 5 s,
        `G-FAIL-03`), the 65,536-byte `guard-bash` command bound (`G-FAIL-05`), the linear checks (`guard-deploy`,
        the gcloud token check) and the stricter decisions listed in its entry.

      ### Changed
      - **Positioning: a deterministic AI SDLC governance engine, with Claude Code as its first native adapter (the
        only one today)** (`.aiops/0024-…/`): README intro, `## Main features`, manifest and marketplace
        descriptions, `CLAUDE.md`. Wording only.
      - **Every guard decides in the Python core; …** (0023's entry, moved; only "Bash calls" is dropped from its
        python3 sentence, stress-test decision 1)
      - **The read and file guards decide in a harness-neutral Python core** (0022's entry, moved unchanged)
      ```
      Moved entries change only where wording names `[Unreleased]` or 0.3.0 as the current release (none found while
      planning: line 84's "as on 0.3.0" is history and stays). Links: `[Unreleased]: …/compare/v0.4.0...HEAD`,
      `[0.4.0]: …/compare/v0.3.0...v0.4.0`; older links unchanged.
    - `README.md` (modify): the status line (`> **Status: 0.4.0.** The gates, the guards and the artifact formats are
      stable within 0.4.x; …`) and the four pins (`:78`, `:86`, `:95`, `:167`) to `v0.4.0`; the Requirements line
      and every Quick start and setup step unchanged.
    - `defaults/scaffold-history.json` (regenerate with `python3 scripts/scaffold-history.py`): a `0.4.0` entry equal
      to `0.3.0`'s, released entries unchanged, no `unreleased` key.
  - **Test first:** both version tests fail (`'0.3.0' != '0.4.0'`); the two docs tests error (no `## [0.4.0]`
    section yet).
  - Covers: AC-3, AC-4, AC-5
- [x] **S3**: Prove the change.
  - **Commands:**
    - `make check`; `make validate` (the one existing warning, root `CLAUDE.md`, is expected);
    - `python3 scripts/scaffold-history.py --check`;
    - a JSON comparison: the `0.4.0` history entry equals `0.3.0`'s, every entry on `origin/main` is unchanged, no
      other new key;
    - `git diff --name-only origin/main...HEAD`: only `README.md`, `CLAUDE.md`, `CHANGELOG.md`,
      `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `defaults/scaffold-history.json`,
      `tests/test_cli.py`, `tests/test_shell_hooks.py` and `.aiops/0024-*`;
    - `git diff origin/main...HEAD -- README.md` touches only the status line, the intro, the two bullets, the new
      `## Main features` section and the four pins (the setup instructions work as written, AC-2);
    - the structural setup check (stress-test decision 3): the README from `## Start using` to the end equals
      `git show origin/main:README.md` from the same heading, with `v0.3.0` replaced by `v0.4.0`, byte for byte;
    - a README link check: every relative link and anchor resolves (including
      `docs/architecture.md#the-governance-core-ports-and-adapters`);
    - `git diff origin/main...HEAD -- CLAUDE.md`: only the opening sentence.
  - **Files:** none. The results go in the Deviation log and in review.md.
  - **Test first:** none; this step is the verification.
  - Covers: AC-2, AC-5

### After the merge (spec R-9, at zoujagger's request; not plan steps)
Only after zoujagger has read the rendered README on GitHub (stress-test decision 2). A wording rollback after the
tag is a 0.4.1 release; the tag is never moved, and the repository description is edited in place.
1. An unsigned annotated tag `v0.4.0` (`zouj-ai-sdlc 0.4.0`) on the merge commit, pushed; check that it resolves to
   the merge commit (`git rev-parse v0.4.0^{commit}`).
2. A GitHub release `0.4.0` from the tag, not a pre-release, marked latest, notes = the `## [0.4.0]` CHANGELOG section.
3. The repository description: "Deterministic AI SDLC governance engine, with Claude Code as its first native adapter:
   human approval gates, a test lock and fail-closed guards over Git-versioned Markdown artifacts."

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The new wording overclaims ("deterministic", "decides every guarded tool call" read as a sandbox or guarantee) | medium | medium: misleads adopters about the security model | R-1/R-2/R-5 wording says "fails closed", never "guarantees"; the `**Objective:**` bullet stays; S1's test bans `guarantee`, `sandbox`, `orchestration`, `zero-dependency` in the manifests and allows `guarantee` in the README only as `the hard guarantee`; "deterministic" is said of the core, never the agent; zoujagger reviews the README diff |
| `test_docs_describe_0023` finds the lead line instead of the 0023 entry once both live in `[0.4.0]` | high if not handled | low: a red test | S2 locates the entry after `### Changed` (planned above) |
| A moved CHANGELOG entry is altered while moving | low | medium: the history stops matching what 0022/0023 reviewed | moved as one block; S3 compares the moved text with `origin/main`'s `[Unreleased]` (`git diff --color-moved`) |
| The PR merges on a later day than the CHANGELOG date | medium | low | correct the heading before the merge, as a logged deviation (spec R-6) |
| The README pins and the scaffold's `ZOUJ_SDLC_REF` name `v0.4.0` before the tag exists | certain until R-9 | low: installs and the scaffolded audit fail closed, never open | tag the merge commit once zoujagger has read the rendered README (R-9 step 1, stress-test decision 2) |
| The new identity draws pushback after the tag | low | medium: a public release says it | a 0.4.1 release restores or adjusts the wording; the tag is never moved; the repository description is edited in place |
| A setup instruction changes by accident while the README top is rewritten | low | high: installs break | S3's structural check: the README from `## Start using` equals `origin/main`'s with only the pin changed |
| `claude plugin validate` rejects the longer `plugin.json` description | low | low | `make validate` in S3; shorten only with zoujagger's agreement (a spec change) |
| Editing `CLAUDE.md` changes the agent's own instructions mid-execution | low | low: one sentence | only the opening sentence changes; S3 diffs the file |
| Anaconda's `ruff` on PATH reformats the repo if the hooks load | high if the hooks load | high | `git status` after each edit; restore anything outside the step |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_cli.py::Docs::test_governance_engine_positioning` | unit | both manifest descriptions, `CLAUDE.md` and the README state the identity, `first native adapter` and `the only one today`; no `orchestration`/`guarantee`/`sandbox`/`zero-dependency` in the manifests; README `guarantee` only as `the hard guarantee`, no zero-dependency claim |
| AC-2 | `tests/test_cli.py::Docs::test_governance_engine_positioning` (README top part, `## Main features` with exactly four linked bullets); S3 README diff, structural setup check and link check | unit, repo | the four features and their links appear before `## Start using`; the README from `## Start using` on equals main's except the pin, so the setup instructions are untouched; every link resolves |
| AC-3 | `tests/test_shell_hooks.py::ShellHooks::test_version_matches_changelog`; `tests/test_cli.py::Docs::test_changelog_has_the_release` (README part); `test_release_banner_is_not_prerelease` | unit | `plugin.json` is `0.4.0`; the status line names `0.4.0` and `0.4.x`; both `@v0.4.0`, `checkout v0.4.0`, `"ref": "v0.4.0"`; no `v0.3.0` |
| AC-4 | `test_changelog_has_the_release` (newest section, `[0.3.0]` slice, `[Unreleased]` empty, compare links); `test_version_matches_changelog` (`v0.3.0...v0.4.0`); `test_docs_describe_the_governance_core` and `test_docs_describe_0023` (reading `[0.4.0]`) | unit | `[0.4.0]` compares from `v0.3.0`, holds 0022's and 0023's entries and the upgrade notes (jq, python3 >= 3.9, `G-FAIL-04`, name order, the hardening) |
| AC-5 | `test_changelog_has_the_release` (`0.4.0` in the history); S3 `scaffold-history.py --check`, JSON comparison, file list, `make check`, `make validate` | unit, repo | the `0.4.0` entry equals `0.3.0`'s, released entries unchanged, only the planned files changed, everything green |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-05 | S1 | **`## Main features` is a bold lead line, `**Main features**`, not a heading.** `ShellHooks.test_onboarding_docs` (an earlier intent's onboarding check) requires the README's first `##` heading to be `## Start using` (task-first), and the plan's heading broke it. Spec R-5 asks only that the four features come above `## Start using`, so the lead line meets it and keeps the README task-first. S1's test finds the section by that lead line, and the bullet list ends at the first blank line; S3's structural check and AC-2's test row read `## Main features` as this lead line | an existing test the plan missed; the heading name was the planner's choice, not the spec's | S1 green commit |
| 2026-12-05 | S1 | The red commit's bullet count split on `"\n- "` and dropped the first bullet (the section text starts with `- `); fixed in the green commit by prefixing a newline. The red result is unchanged: it failed earlier, on the `plugin.json` description | a bug in the new test | S1 green commit |
| 2026-12-05 | S2 | **The moved 0023 entry drops "Bash calls, "** from its python3 sentence ("python3 >= 3.9 is now required for MCP deploy tools and, in initialized repos, the inner-loop hooks"); every other moved word is as merged. Spec R-6 said the entries move unchanged | stress-test decision 1 (zoujagger): Bash calls already needed python3 in 0.3.0, so the release would contradict its own upgrade notes | S2 green commit |
| 2026-12-05 | S3 | Results at 00ff107: `make check` 797 tests OK, 4 skipped (the S2 green run on the same tree; the fourth skip, `BashRule.test_constants_are_the_scripts_values`, skips since 0023 merged: no bash `guard-bash.sh` is left on `main` to compare with, a candidate for the next hardening intent); `make validate` passed with its two warnings (root `CLAUDE.md`; claude.ai and files in `bin/`); `scaffold-history.py --check` up to date; the `0.4.0` history entry equals `0.3.0`'s, `origin/main`'s entries unchanged, no other new key; `git diff --name-only origin/main...HEAD`: exactly the planned files and `.aiops/0024-*`; the README diff touches the status line, the intro, the two bullets, the Main features list and the four pins; the structural setup check holds (the README from `## Start using` equals `origin/main`'s with `v0.3.0` read as `v0.4.0`); 33 README links, every relative one and its anchor resolves; the `CLAUDE.md` diff is its opening sentence only; the moved CHANGELOG entries equal `origin/main`'s `[Unreleased]` except the logged "Bash calls" fix | the verification itself | S3 commit |
| 2026-12-05 | after S3 | **Review follow-ups 1 and 2, at zoujagger's request before the PR.** The README's gates bullet no longer says "only a human opens a gate": a gate opens on the human's typed phrase or `sdlc approve`; under `team` and `strict` CI accepts an approval only with the human's signature, and under `solo` a session the agent starts could type a phrase too (linked to Known gaps). The Current implementation bullet drops its repeated last sentence ("Claude Code is the only execution environment supported today"; the bullet still says "the only one today"). `make check` 797 OK, 4 skipped; the S3 README checks hold (34 links resolve, the setup part byte-equal to main's but the pin) | review round 1: security LOW, code-review MINOR | review-fix commit |
| 2026-12-07 | after the PR (#46) | **The CHANGELOG release date moves from 2026-12-05 to 2026-12-07**, the day the PR opened, as the PR description announced for a later merge. S2's step text keeps 2026-12-05 (its text is under the plan's approval); only the date line changed | the merge lands after 2026-12-05; zoujagger's request | date-fix commit |
