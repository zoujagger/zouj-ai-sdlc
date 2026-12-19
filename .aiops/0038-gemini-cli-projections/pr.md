<!-- PR description for intent 0038, generated in state 5. `gh pr create --body-file` it. -->
## Gemini CLI projections and residual 0037 LOW follow-ups

**Intent:** `.aiops/0038-gemini-cli-projections/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** round 1 (fresh-context) **PASS, 91/100**. The round ran at `07bf6a8`; `review.md`'s `commit:` names
`1f71281`, which adds only docs lines and two Deviation-log fixes (see the review's "Post-review changes").
No BLOCKER, HIGH or MEDIUM finding. Two LOWs are deferred and recorded under "Left open by 0038".

### What and why
0037 projected the SDLC's skills for `claude`, `codex` and `opencode`, and left `gemini` guidance-only. 0038 adds
`gemini` and closes the three LOWs 0037's round-2 review left open.

- **Gemini CLI gets the skills.**
  - `gemini` joins `codex` and `opencode` in `canonical/harnesses/agents.json`'s `bind` list. `bind gemini` writes or
    co-owns the same 28 files: 25 under `.agents/skills/sdlc-<id>/SKILL.md` and 3 under `.agents/sdlc-assets/`.
    It's one rendering with three owners. Gemini CLI reads `.agents/skills/` natively, with precedence over
    `.gemini/skills/`.
  - No agent files are written. Gemini sub-agents (`.gemini/agents/*.md`) would need `policy.toml` rules to keep a
    read-only contract read-only.
- **The `GEMINI.md` pointer.** The shared skills name `AGENTS.md` as the guidance file. The `GEMINI.md` guidance
  region gains one line saying that for Gemini CLI that file is `GEMINI.md`. A region bound earlier is `stale` until
  `upgrade`, which refreshes only the engine's region.
- **Earlier binds catch up.** `upgrade` and `repair` add the files where `gemini` was bound with guidance only.
- **N-1.** For non-implementer contracts, these command patterns are refused:
  - a wildcard in the command word (`sh*`, `python3*`, `sudo*`);
  - a `find` with any wildcard;
  - a word that can match `-exec` or `-ok` as a glob;
  - `py`, `pythonw`, `ipython`, `awk`, `gawk`, `mawk`, `nawk`, `Rscript` and `julia`.
- **N-2.** `upgrade` and `repair` read harness names only from ledger entries that pass `validate_entry`.
- **N-3.** Tests pin the refusal of a shared-file replace, for both of its branches.
- **Unchanged.**
  - The `claude`, `codex` and `opencode` projections, byte for byte. The review checked this with `main`'s own engine.
  - The plugin's `skills/`, `agents/` and `claude-code.json`.
  - `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and `defaults/protected-paths`.
  - The CLI: still 23 commands.
  - Under `resources/`, only the two files the amended intent allows change: `canonical/harnesses/agents.json` and
    `templates/bindings/gemini.md`.

### Acceptance criteria
- [x] AC-1: `gemini` wants codex's 28 files and bytes, nothing under `.gemini/`, no agent; the pointer is in its region only; the other harnesses render as on `main` (`tests/test_projections.py::GeminiProjections`, `tests/test_projection_integration.py::GeminiBind`, `tests/test_bindings.py::GeminiPointer`, S8's byte check against `git archive main`)
- [x] AC-2: 24 paired bind/unbind orders of four harnesses plus the 6 × 6 co-owner product restore the tree byte for byte; upgrade, repair, list-installed, the guidance-only start and rollback (`::BindUnbindOrders`, `::GeminiLifecycle`, `::GeminiPointerUpgrade`)
- [x] AC-3: N-1 closed (`tests/test_canonical.py::Residual0037`)
- [x] AC-4: N-2 and N-3 closed (`tests/test_projection_integration.py::LedgerHarnessNames`, `tests/test_projections.py::SharedReplaceRefused` and its `if False` mutant)
- [x] AC-5: `make check` passes (1,252 tests at `07bf6a8`); `bin/sdlc validate --all --ci --base main` reports 37 intents, 0 errors; boundaries held (`tests/test_canonical.py::Boundaries`)

### Deviations from plan
- **Intent amended while drafting the spec.** `resources/templates/bindings/gemini.md` became the second allowed
  change under `resources/`, at the maintainer's decision. The intent was re-approved.
- **S1.** The `-exec` glob check skips a word made only of `*`. Otherwise `ls *` and `sdlc *` in the shipped
  contracts were refused, and `find *` is caught by the find rule.
- **S4.** Two 0037 tests that pinned "gemini is guidance-only" were updated.
- **S5.** The pointer sits on its own line.
- **S6.** The gemini lifecycle cases are in one class, `GeminiLifecycle`. The module runs in 16.5 s (main: 10.7 s),
  so the paired runs weren't reduced.
- **S8.** Two `Boundaries` tests from 0036 and 0037 were narrowed to the amended intent's allowance:
  - a modified file in `resources/canonical/` and the modified `gemini.md` now pass;
  - deletions and every other file still fail.

  A probe confirmed it. The maintainer accepted this.
- Test-first and mutant evidence is in the Deviation log. The review reproduced it independently.

### Left open (deferred by the maintainer, recorded in `docs/architecture.md` "Left open by 0038")
- **R1-1 (LOW, also on `main`):** the contract check is a deny list. `npx *`, `uv run *`, `nodejs *`, `pypy3 *`,
  `ssh *`, `fd -x *` and `gfind *` still pass for a non-implementer.
- **R1-2 (LOW, from 0035):** `validate_entry` accepts a hand-written `file` or `symlink` entry with empty owner
  records, so a forged `install-state.json` entry still names a harness. The agent can't write that file.
- **R1-3, R1-4 (INFO):**
  - without `.aiops/`, the pointer mentions skills that weren't projected;
  - some integration assertions are looser than R-9's wording.

### Risks and rollback
- **Risk.** Every `GEMINI.md` bound earlier shows `stale` until `upgrade`. This is expected: only the engine's region
  changes, and user text outside the markers is kept byte for byte (tested, LF and CRLF).
- **Rollback.** Run `sdlc unbind gemini`. It releases the shared files to the other owners, or removes them if
  `gemini` is the last owner, and it removes the region. Then revert the merge (`git revert -m 1 <merge-sha>`). The
  ledger format is unchanged: `main`'s engine reads a 0038 ledger, and its `unbind gemini` works (the review ran
  this).

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
