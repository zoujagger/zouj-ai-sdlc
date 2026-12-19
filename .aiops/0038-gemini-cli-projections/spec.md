---
id: 0038
title: Gemini CLI projections and residual 0037 LOW follow-ups
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T10:33:02Z
approved-via: cli
approved-sha256: d1f0232d663c862cb440f4923845ba7483d336f90eb7643aa9a08bf1f93867ec
---

# Spec: Gemini CLI projections and residual 0037 LOW follow-ups

## Summary
The intent asks for `gemini` to get the SDLC's skills, not only its `GEMINI.md` guidance, and for 0037's three
residual LOWs to be closed. This spec does three things:

- **Gemini co-owns the `.agents/` projections.** `gemini` joins `codex` and `opencode` in the `bind` list of
  `canonical/harnesses/agents.json`. `sdlc bind gemini` then writes, or co-owns, the same files the other two get:
  `.agents/skills/sdlc-<id>/SKILL.md` and the assets under `.agents/sdlc-assets/`. It's one rendering, so the bytes
  don't change for anyone. Gemini CLI reads `.agents/skills/` natively, and with precedence over `.gemini/skills/`.
  No agent contract is projected for `gemini`. The shared skills name `AGENTS.md` as the guidance file, so a one-line
  note in the `GEMINI.md` guidance region tells Gemini CLI to read that name as `GEMINI.md`.
- **Proves coexistence end to end.** The integration tests from 0037 grow to four harnesses: every bind and unbind
  order, plus `upgrade` and `repair`, in real temporary git repositories.
- **Closes N-1, N-2 and N-3**, each starting from a failing test:
  - N-1: a wildcard in a command pattern's first word is refused for non-implementers;
  - N-2: `upgrade` and `repair` read harness names only from valid ledger entries;
  - N-3: tests pin the refusal of a shared-file replace.

The intent's decisions apply here:
- skills only for `gemini`: no `.gemini/agents/`, no `policy.toml`, no `.gemini/skills/`;
- the Claude-specific prose terms are left for 0039–0040;
- under `lib/sdlc_engine/resources/`, only `canonical/` (as a byte copy) and `templates/bindings/gemini.md` change.
  The second was added to the intent on 2026-12-19, at the maintainer's decision, while this spec was drafted.

## Requirements
### Gemini projections
- **R-1 The mapping.** `canonical/harnesses/agents.json`'s `bind` list becomes `["codex", "gemini", "opencode"]`.
  Nothing else in the mapping changes: its placeholders, `adapter_skills`, `assets`, `plugin_root` and `skill` stay
  as they are, and it still has no agent section. `make canonical` refreshes
  `lib/sdlc_engine/resources/canonical/harnesses/agents.json`, and the parity test holds.
- **R-2 What `desired("gemini")` returns.**
  - The `GEMINI.md` guidance md-region, as before, with R-3's note.
  - One `file` projection per path and byte string that `desired("codex")` returns today. Today that's 28 files:
    25 under `.agents/skills/`, 3 under `.agents/sdlc-assets/`.
  - Nothing under `.gemini/`, and no agent file.

  `desired("claude")`, `desired("codex")` and `desired("opencode")` return the same specs as on `main`, byte for
  byte.
- **R-3 The `GEMINI.md` pointer.** `lib/sdlc_engine/resources/templates/bindings/gemini.md` gains one paragraph
  before `{{HARNESS_GUIDANCE}}`. It says that the SDLC skills under `.agents/skills/sdlc-*/` call this repository's
  guidance file `AGENTS.md`, and that for Gemini CLI that file is `GEMINI.md`.
  - `templates/bindings/agents.md` and `defaults/harness-profiles.json` don't change.
  - Under `resources/`, only R-1's copy and this file change.
  - A `GEMINI.md` region bound before 0038 has old content, so `list-installed` reports it `stale` and `upgrade`
    refreshes it. As since 0033, the region is the engine's, and text outside the markers is never touched.
- **R-4 Co-ownership with three owners.** The 0037 rules (R-7, R-8) hold with `gemini` as a third owner:
  - Binding `gemini` where `codex` or `opencode` already wrote a file records `gemini` as another owner. The disk
    isn't rewritten.
  - Unbinding any owner releases the file to the owners that remain. Unbinding the last one removes the file and the
    directories the engine created.
  - `upgrade` moves a shared file only when every owner still has what it recorded and every co-owner wants the new
    bytes. Then all owners are re-recorded together.
  - A modified file is kept, unrecorded content is refused, and a missing file is restored by `repair`.
  - `bind gemini` without `.aiops/` stays guidance-only and prints 0037's hint (L-5), which now applies to `gemini`
    too, since it has file projections.
- **R-5 Upgrade from a guidance-only `gemini`.** A repository whose ledger records `gemini` only through its
  `GEMINI.md` region gets the `gemini` file projections from `upgrade --yes` or `repair --yes`. This covers a bind
  under 0.6.0 or under `main` before 0038. The path is 0037's M-1: a file `codex` or `opencode` already owns gains the
  owner `gemini`; a missing one is created. `--dry-run` lists them as `+ project` lines and writes nothing. An
  unrecorded user file at a target is listed with `! not projected` and kept.

### 0037 residual LOWs
- **R-6 N-1: wildcards in the first word.** In `canonical.validate_agent`, for every scope but `implementer`:
  - A command pattern whose first word contains `*` is refused: `sh*`, `python3*`, `sudo*`, `/bin/sh*`, `s*`, `*sh *`
    and `*`-led patterns alike. No shipped contract has such a pattern.
  - A word that contains `-exec`, `-execdir`, `-ok` or `-okdir`, or that can match one of them as a glob (`*-exec`,
    `-ex*`), is refused, so `find *-exec *` is refused.
  - A pattern led by `find` that contains `*` anywhere is refused: `find *` matches `find . -exec sh …`.
  - `schemas/agent.json`'s `interpreters` list gains `py`, `pythonw`, `ipython`, `awk`, `gawk`, `mawk`, `nawk`,
    `rscript` and `julia`, which `_head` compares in lower case. The review's `Rscript` is matched that way.

  The refusal message names the pattern, its reason and the procedure, as R-13's does. The 37 generated plugin files
  and every shipped contract still validate with zero problems.
- **R-7 N-2: harnesses only from valid entries.** `lifecycle._desired_projections` takes its harness names only from
  ledger entries that pass `projections.validate_entry(root, path, entry)`. `classify_projections` and
  `plan_projections` pass the root through.
  - An invalid entry is still reported `modified` by `list-installed` and refused by `unbind`, as today, but it no
    longer adds a harness to what `upgrade` and `repair` project.
  - The review's case: `{"kind": "bogus", "owners": {"codex": {}}}` alone in the ledger makes `repair --dry-run` and
    `upgrade --dry-run` plan no `+ project` line.
  - A valid entry for the same harness still plans its missing files (a positive control).
  - `docs/architecture.md`'s install-state threat-model row says again that the ledger only narrows what the engine
    changes: an invalid entry adds nothing.
- **R-8 N-3: the shared-replace refusal is tested.** Unit tests in `tests/test_projections.py` pin both branches of
  the H-1 refusal in `FileKind.plan`:
  - a co-owner whose own projection wants other bytes (`_wants` patched);
  - owners whose recorded shas differ.

  Each expects `ProjectionRefused`, names the co-owners, and finds the file, the ledger and the save count unchanged.
  Replacing the refusal condition with `if False` makes both fail. The plan records that mutant run.

### Integration tests
- **R-9 End to end, four harnesses.** `tests/test_projection_integration.py` runs the real CLI in temporary git
  repositories that hold `.aiops/` and 0037's user-owned files, plus a user `GEMINI.md`. The tests cover:
  - **Orders.** `claude`, `codex`, `gemini` and `opencode`: each of the 24 bind orders runs once, each paired with a
    different one of the 24 unbind orders. The three `.agents/` co-owners also run their full product, 6 × 6 orders.
    After every bind the files equal their renderings, and a shared file's owners are exactly the bound co-owners.
    After every unbind a file exists only while one of its owners is bound. Once every harness is unbound, the tree
    (`install-state.json` aside) is byte-identical to before the first bind, with LF and CRLF user files alike.
  - **Upgrade.** A version bump with all three co-owners bound: `upgrade --yes` re-records all three. A shared file
    the user modified is kept by `upgrade`, `repair` and `unbind gemini`, and reported `modified`.
  - **Repair.** A deleted shared file comes back after `repair --yes` with `gemini` bound alone, and with `gemini` and
    `codex` bound.
  - **Guidance-only start.** R-5's start: a `gemini` region recorded and no files. `upgrade --yes` projects them, and
    a second run says there is nothing to upgrade.
  - **The pointer.** `GEMINI.md` keeps the user's text outside the markers, and its region holds R-3's note.

  The suite's run time stays within twice 0037's, measured in the plan.

- Non-functional:
  - **Performance.** `desired()` renders on demand, as since 0037. `desired("gemini")` costs what `desired("codex")` does
    (one rendering of `agents.json`). No hook imports `canonical` or `projections`.
  - **Reliability.** 0035's atomic per-target writes and ledger saves, unchanged.
  - **Observability.** `bind gemini` prints the same per-directory counts as `bind codex`. `unbind` names the owners
    that keep a shared file (0037 L-3). Every refusal states its reason and procedure (CLAUDE.md rule 2).

## Acceptance criteria
- **AC-1** In a repository with `.aiops/`, `sdlc bind gemini` writes or co-owns the 28 `.agents/` files `bind codex`
  writes, with the same bytes, each recorded with the owner `gemini`. It writes nothing under `.gemini/` and no agent
  file. Its `GEMINI.md` region holds the `AGENTS.md` pointer. `claude`, `codex` and `opencode` render byte-identical
  to `main`, and so do `claude-code.json`, `skills/` and `agents/`. (R-1 to R-4)
- **AC-2** The R-9 integration tests pass:
  - every bind order and every unbind order of the four harnesses, and the full order product of the three
    co-owners, restore the tree byte for byte;
  - user files are untouched;
  - `upgrade`, `repair` and `list-installed` treat `gemini`'s projections like `codex`'s;
  - a guidance-only `gemini` gets its files from `upgrade`.

  (R-4, R-5, R-9)
- **AC-3** N-1 is closed. For every non-implementer scope, `sh*`, `bash*`, `python3*`, `env*`, `sudo*`, `/bin/sh*`,
  `s*`, `*sh *`, `find *-exec *`, `find *`, `py *`, `pythonw *`, `ipython *`, `awk *`, `Rscript *` and `julia *` are
  refused, with a test written to fail first. The shipped contracts and the 37 generated plugin files still validate
  and match. (R-6)
- **AC-4** N-2 and N-3 are closed, each with a test written to fail first:
  - an invalid ledger entry plans no `+ project` file in `upgrade` or `repair`, while a valid one does, and the
    threat-model row is reworded;
  - a shared-file replace is refused, with nothing written, when a co-owner wants different bytes and when the
    owners' recorded shas differ.

  (R-7, R-8)
- **AC-5** `make check` (the 911-decision corpus included) and `bin/sdlc validate --all --ci --base main` pass with
  zero errors. The CLI keeps 23 commands. `core/`, `guards/`, `adapters/`, `hooks/`, the corpus and
  `defaults/protected-paths` are unchanged. Under `lib/sdlc_engine/resources/`, `git diff --name-only main` lists only
  `canonical/harnesses/agents.json` and `templates/bindings/gemini.md`. Every changed Python file parses as 3.9.
  (Constraints)

## Data model
- **`canonical/harnesses/agents.json`:** `bind` gains `"gemini"`, and so does its packaged copy. The mapping format
  is unchanged. [AC-1]
- **Ledger (install-state schema 2):** unchanged in format. A shared `.agents/` entry's `owners` can now hold `gemini`
  with the same `sha256` and `version` as its co-owners. No schema version change. [AC-1, AC-2]
- **`schemas/agent.json`:** `interpreters` gains nine names. Not packaged, so not read at run time. [AC-3]

## API contracts
None (no changes). The CLI keeps its 23 commands, their options and exit codes. `bind gemini` prints file counts as
`bind codex` does. `projections.desired(harness)` keeps its signature; only what it returns for `gemini` grows.
`lifecycle._desired_projections` gains a `root` argument, which is internal.

## Security & data-leak flags
- [x] **The ledger only narrows again (N-2).** Harness names come only from entries that `validate_entry` accepts, so
  an invalid or tampered entry can't make the engine create `sdlc-` files. `install-state.json` stays protected and
  under CODEOWNERS. A valid entry still names a bound harness. Forging one needs a write the guards refuse to the
  agent.
- [x] **Tool widening through a contract (N-1).** A first-word wildcard, a `find` wildcard and the named
  interpreters are refused before any agent is rendered. This is defense in depth: the contracts are reviewed, and
  `gemini` gets no agent in 0038. Left open, as before: options of an allowed command that run a program (`git
  --ext-diff`, a `make` recipe). Contracts stay under CODEOWNERS review.
- [x] **Gemini sub-agents aren't projected.** Without `policy.toml` rules a read-only contract would run with
  unrestricted tools, so none is written (intent decision).
- [x] **Overwriting user content.** 0035's rules hold: unrecorded content is refused, modified files are kept, and
  only `current` recorded files are removed. R-9 proves them with four harnesses. `GEMINI.md` text outside the
  markers is never changed.
- [x] **Path confinement.** No new target directory. Every `gemini` file path comes from `agents.json`, carries
  `sdlc-`, and goes through `_confined`.
- [ ] Data leak: none. Nothing secret, environmental or user-specific is read or rendered.

## Architecture
```mermaid
flowchart LR
  A[agents.json bind: codex, gemini, opencode] --> R[canonical.render_projection]
  R --> D[projections.desired]
  G[templates/bindings/gemini.md] --> D
  D --> E[0035 engine: plan, apply, remove]
  E --> F[.agents/skills, .agents/sdlc-assets, GEMINI.md]
  E --> L[ledger, owners per file]
  V[validate_entry] --> P[lifecycle._desired_projections]
  L --> V
```
- **No new code path for `gemini`.** `desired()` already reads every mapping whose `bind` names a harness
  (`projections.py:624`), and co-ownership already records a second owner on a `noop` (`projections.py`, `apply`).
- **N-1** changes `canonical._runs_anything` (`canonical.py:319`) and the schema's list. **N-2** changes
  `lifecycle._desired_projections` (`lifecycle.py:350`). **N-3** adds tests only.
- **Alternatives considered.**
  - A `gemini` mapping of its own writing `.gemini/skills/`: rejected by the intent, since Gemini CLI prefers
    `.agents/skills/` and a second tree would duplicate every skill.
  - A per-harness note field in the mapping, appended by `projections.py`: rejected by the maintainer in favour of
    one sentence in the template that is already `gemini`'s alone.

## Rollout & rollback
- **Rollout.** Ships in the next release with 0037 (both under `[Unreleased]`).
  - Nothing changes in a repository until a human runs `sdlc bind gemini`, or `upgrade`/`repair` where `gemini` is
    already bound.
  - Repositories that bound `gemini` before 0038 get the files and the refreshed `GEMINI.md` region from `upgrade`.
    `upgrade --dry-run` lists them first.
- **Rollback.**
  - `sdlc unbind gemini` releases or removes its files and removes its region; the other owners keep theirs.
  - The ledger format is unchanged, so an engine reverted to `main` before 0038 reads a ledger in which `gemini`
    co-owns files; the plan includes a test that its `unbind gemini` releases them and `list-installed` reports
    no error.

## Open questions
None: the intent's three questions were answered before approval, and the `GEMINI.md` pointer's placement was decided
by the maintainer on 2026-12-19 (the intent's Constraints were amended for it).
