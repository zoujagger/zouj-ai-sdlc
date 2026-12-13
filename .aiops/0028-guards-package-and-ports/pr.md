<!-- PR description for intent 0028, generated in state 5. `gh pr create --body-file` it. -->
## Split guards.py into a package and define the port contracts (0.4.4)

**Intent:** `.aiops/0028-guards-package-and-ports/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 89/100 at `ca5035b`. Three personas (a verifier, a code-reviewer and a security-reviewer) reviewed in
fresh contexts, in two rounds:
- Round 1 (3ec92c4) was CHANGES_REQUESTED, answered by S5.
- Round 2 (3afd33e) was CHANGES_REQUESTED. Its one finding above LOW was three comments S5 had moved; zoujagger chose a
  bounded S6 for it.
- The verifier then confirmed `make check` and the byte-identical regeneration. There was no round 3.

### What and why
A refactor with **no behavior change**, released as **0.4.4**:
- **`lib/sdlc_engine/guards.py` (4,486 lines) is now the package `lib/sdlc_engine/guards/`.** Seven modules are
  layered, each importing only the ones before it: `bounds`, `paths`, `git_ops`, `commands`, `human_only`, `edit`
  and `bash`. An `__init__.py` facade keeps every name `sdlc_engine.guards` had.
  - `scripts/guards-split.py` moves each of v0.4.3's 265 definitions verbatim, with its comments, from v0.4.3's file.
  - The map (`tests/fixtures/guards-layout.json`) puts 32 names below or above their concern's module, so that the
    imports stay acyclic. Each is listed in the plan.
- **The port contracts, `lib/sdlc_engine/core/contracts.py`:**
  - `AgentAdapter`: `adapters/claude_code.py` conforms.
  - `ForgeAdapter`: `approvals.py` conforms (`trust`, `signature`).
  - `AuditSink`: no implementation yet.

  These are `typing.Protocol` classes, for the later GitLab, Gemini/Codex and audit-log work (`docs/roadmap.md`,
  unnumbered). No hook imports them.

No rule, rule id, message, bound, CLI command, hook, config key or artifact format changed.

### Evidence of no drift
- **Decision comparisons.** The reviewers compared `check_bash`/`check_edit` of v0.4.3 and the branch on every string of
  `tests/test_guards.py` and the corpus, in scratch repos. They found 6,974 decisions in round 1 and 10,158 on the final
  map in round 2, with zero differences in status, rule id or message.
- **Source integrity.**
  - `tests/test_guards_package.py` holds each definition to its v0.4.3 source hash.
  - It checks each comment beside the same code, the layout, the layers and the facade's objects.
  - Regenerating from v0.4.3's file reproduces the package byte for byte.
- **Test suites.** `make check` runs 941 tests OK. The 911-call corpus, which covers the `core/rules` guards, replays
  unchanged.
- **Cold start.** `scripts/cold-start.py`, interleaved with v0.4.3:
  - the guard hooks' path is unchanged;
  - `sdlc_engine.cli` is +1.0 to +1.7 ms (round 2: median +1.2 ms), within the +2 ms bound.

### Acceptance criteria
- [x] AC-1: the eight files, no `guards.py`, every v0.4.3 name on the facade as the same object, layered imports
  (`tests/test_guards_package.py::GuardsPackage::test_layout`, `::test_facade`, `::test_layers`)
- [x] AC-2: each of the 265 definitions in one module with v0.4.3's text (`::test_verbatim`, `::test_names_resolve`,
  `::test_comments_in_place`)
- [x] AC-3: `make check` green, the corpus tests unchanged. The tests changed in four ways, each logged:
  - patches go through `patch_guards`;
  - 13 unused imports were removed;
  - four tests that read the source read the package;
  - three 0027 pins follow the "for a later intent" rename.
- [x] AC-4: the contracts' conformance and the hook path's imports (`tests/test_core.py::Contracts`); cold start within
  +2 ms
- [x] AC-5: 0.4.4, CHANGELOG, architecture, roadmap, no "for 0028" (`tests/test_cli.py::Docs::test_docs_describe_0028`,
  `::test_changelog_has_the_release`)

### Left for a later intent (Known gaps, "Left open by 0028")
None of these affects what a guard decides:
- `patch_guards` re-reads the package per call, about 0.2 s;
- `test_patch_targets` checks a fixed list of names;
- a recursive function's call to itself isn't counted as a lookup of its own name.

`spec.md`'s R-4 and AC-3 say the corpus covers the gate guard. It covers the `core/rules` guards; the spec stays as
approved, by the human's decision.

### Release (after the merge)
An annotated tag `v0.4.4` on the merge commit, then `gh release create v0.4.4` from the CHANGELOG section.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
