---
id: 0053
title: Run every launcher on the engine the human bound (ADR 0010 F2b)
status: Approved
owner: zoujagger
initiator: zoujagger
source: "ADR 0010 follow-up F2 (Contract 1, engine resolution; Contract 2's integration version; gap 1; security flags 1, 2 and 9), its second half F2b after the split of 2026-12-28; one follow-up recorded by 0052 (RepoCase HOME)"
created: 2026-12-29
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-29T14:04:18Z
approved-via: prompt
approved-sha256: 3e95d3cc58f90e928eea46bd135aa701b14be2bd02d6c6621a9acda15fc9b8bd
---

# Intent: Run every launcher on the engine the human bound (ADR 0010 F2b)

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
A launcher decides which engine judges the agent's calls, and today it finds that engine by a lookup at run time,
not from what the human installed and bound. ADR 0010 (`Proposed`) decides one resolution rule for every launcher
(Contract 1, *engine resolution*, step 1: the absolute interpreter and engine directory recorded by `sdlc bind` or
`sdlc repair`, with the launcher's version) and names the difference as gap 1. F2 was split by the human on
2026-12-28: F2a (0052) shipped the per-call protection and the record's reader; this intent, F2b, is the launcher
half and the record's writer (`docs/roadmap.md`, F2b bullet). Evidence from the repository at `main` (909a739, after
0052):

- **The Codex and OpenCode launchers record no engine.** `codex-hook.sh` and `opencode-hook.sh` run
  `/usr/bin/python3`, else the first `python3` on `PATH`, with `$ZOUJ_SDLC_LIB` if set, else the package installed for
  that interpreter (`lib/sdlc_engine/resources/templates/bindings/codex-hook.sh:7-14`, `opencode-hook.sh:7-11`). So an
  engine installed with `uv tool install` or into a virtualenv isn't what they run, and they carry no version for F3
  to check (ADR 0010, Contract 2, *Integration version*: "F2 already writes it, before F3 checks it").
- **Nothing refuses a bad engine location.** Contract 1 step 1 requires that bind never records an engine inside a
  project root or a world-writable directory (`/tmp`, `/var/tmp`, a directory writable by others), and *Run* refuses a
  resolved engine directory inside the project root (`G-FAIL-05`, `make dev` in this repository excepted). Neither
  check exists; 0052 left the in-repo virtualenv as project code and named F2b as the place that refuses to bind it
  (`docs/architecture.md`, "Left open by 0052", first entry).
- **The engines record has a reader and no writer.** Since 0052 every guarded call reads
  `~/.config/zouj-ai-sdlc/engines` ([ADR 0011](../../docs/adr/0011-user-level-engines-record.md)) and blocks with
  `G-FAIL-05` when it can't be read, but nothing adds an engine to it, prunes it, or repairs an unreadable one
  ("Left open by 0052", last entry). So the cross-harness protection protects no other engine yet.
- **An inline `ZOUJ_SDLC_LIB=` is the agent's.** Contract 1's *Input* says the guards refuse it on a command; today no
  guard reads that variable (no match under `lib/sdlc_engine/guards/` or `core/rules/`).
- **The `python3`-on-`PATH` fallback runs silently.** Every Claude Code plugin hook (`hooks/engine.sh:29`, the five
  `guard-*.sh:12`, `post-edit-format.sh:17`, `stop-verify.sh:17`) and both launchers fall back to the first `python3`
  on `PATH` when `/usr/bin/python3` is missing, with no warning. Security flag 2 and the deprecation table ("The
  `python3`-on-`PATH` fallback": a warning naming the step, from the hooks and `sdlc doctor`, ships with F2) require one.
- **Re-pointing under Codex reads as the human's.** Codex sets no agent marker, so a Codex agent's `sdlc repair`, run
  from an engine copy it wrote under `~`, would re-point that repo's launcher; Codex's `/hooks` trust pins
  `hooks.json`, not the launcher's body, so the change is silent (Contract 1 step 1, *Residual*, and its open question
  for F2).
- **Tests read the developer's real record.** The test suite's `RepoCase` keeps the real `HOME`
  (`tests/helpers.py:159-185`), so the gate-guard tests read a developer's own engines record, and once F2b writes
  records they could write it ("Left open by 0052").

## Desired outcome
- A repository bound or repaired for Codex or OpenCode runs its guards on the engine and interpreter the human bound
  it with (a uv tool, a virtualenv, pipx or the system package alike), whatever is on `PATH` or in the working tree,
  and the launcher states that engine's version.
- Binding or repairing with an engine inside a project root or a world-writable directory is refused with the reason
  and the step to fix it, and a launcher whose engine resolves inside the project root blocks its calls, except
  `make dev` in this repository.
- The machine's engines record lists the engines the human bound and drops the ones no longer used, and a human
  whose record can't be read has an `sdlc repair` that fixes it.
- An agent can't change which engine judges its calls: an inline `ZOUJ_SDLC_LIB=` on its commands is refused, and
  re-pointing a launcher's recorded engine stays the human's act under Claude Code, OpenCode and Codex.
- Every launcher still reaching the first `python3` on `PATH`, the Claude Code plugin's hooks included, says so with
  a warning naming the step that records an interpreter, and keeps working.

## Users & systems affected
- Users: developers who bind Codex CLI or OpenCode with the engine from a uv tool, pipx, a virtualenv or the system
  package; Claude Code plugin users on a machine without `/usr/bin/python3`; humans who approve in their own terminal
  with a bound engine; maintainers running `make dev` and the test suite in this repository.
- Systems: the launcher templates (`resources/templates/bindings/codex-hook.sh`, `opencode-hook.sh`,
  `opencode-plugin.ts`, `codex-hooks.json`); `sdlc bind`, `unbind`, `repair` and `upgrade` (`projections.py`,
  `lifecycle.py`, `cli.py`); the engines record's writer (`engine_roots.py`, ADR 0011); the Claude Code plugin's hooks
  (`resources/hooks/engine.sh`, `guard-*.sh`, `post-edit-format.sh`, `stop-verify.sh`, and the generated root
  `hooks/`); the guards that refuse environment variables (G-ENV-02's family, `guards/human_only.py`, guard-bash);
  `defaults/rules` and `rules.md` if a rule id is added; `sdlc doctor`; `tests/helpers.py` (`RepoCase`); docs
  (`docs/architecture.md`, ADR 0010's lifecycle and deprecation rows, `docs/install.md`, CHANGELOG).

## Constraints
- Follows ADR 0010 Contract 1 as decided: the order (recorded location, then `$ZOUJ_SDLC_LIB` only for a launcher that
  records none, then the package for `/usr/bin/python3`), the *Never* list, `-I`, and the *Failure* rule (a guard call
  whose engine can't be resolved or started blocks with `G-FAIL-04`; the prompt and stop hooks warn).
- The engines record follows ADR 0011 exactly (path, version-1 format, "unreadable"); writers are the engine's own
  commands, run by the human where the agent markers exist.
- The version is written into every launcher F2b writes, but nothing checks it yet (F3).
- Every existing install keeps working through 0.x: a pre-F2 launcher keeps running, the `python3`-on-`PATH` fallback
  keeps working with its warning, and the Claude Code plugin keeps `$CLAUDE_PLUGIN_ROOT/lib` until 1.0 (ADR 0010,
  compatibility table).
- `sdlc bind`/`repair`/`unbind` never overwrite human edits outside what the projection ledger records (ADR 0008), and
  `sdlc init` still never overwrites an existing file.
- No weakening of any guarantee: fail closed at every layer, the always-on safety guards, the human-only text checks
  (ADR 0004), Codex's `core.worktree` check in `hooks.json`, and 0052's per-call protection.
- Cost: no extra process and no network call per guarded call; the Claude hook cold-start budget (< 25 ms, 0032) holds.
- The 911-decision guard corpus replays unchanged, or each stricter decision is logged in the plan.
- Engine and guards are test-first; every block message states the reason and the procedure; engine code stays
  stdlib-only on Python >= 3.9. No test reads or writes the developer's real engines record: `RepoCase` isolates
  `HOME` before any test writes one (0052 follow-up).
- Risk: `risk: high` for the spec (the human, 2026-12-29). It changes which engine runs the guards on two harnesses, writes a
  user-level file outside the repository, and adds a refusal to the guards; ADR 0010 asks for `medium` or higher.

## Out of scope
- F3, Contract 2's check: `G-VER-01`, the shipped list of released pre-F2 launcher hashes, `sdlc doctor` listing every
  engine and `sdlc approve` warning on an unrecorded engine. F2b only writes the version.
- F4 (the CI audit's pinned package), F5 (`sdlc bind claude`, user-level hooks, `--user`, renaming the typed setup
  command, how `make dev` names its engine once the plugin tree goes), F6 (removing the fallback, old launchers and
  the plugin).
- Recording an interpreter for the Claude Code plugin's hooks: they keep `$CLAUDE_PLUGIN_ROOT/lib` and get only the
  fallback's warning.
- The other 0052 follow-ups: the heredoc copy-out lifted by G-GATE-07's narrowing (review round 1, F-4), pinning the
  `$(… cp)` shape, deduplicating `_no_project`; and every other "Left open by 0052" entry not named in the Problem.
- `$XDG_CONFIG_HOME` for the record (ADR 0011 decided against it).
- A release: a separate intent, as for 0051 and 0052.
- Interpreter writes (`python -c`) and the other forms static parsing doesn't see: the existing residual.

## Open questions
The human's directions of 2026-12-29 answer each question below; the spec turns them into requirements and names
where one needs a detail settled (the notes after "Spec:").
- [x] How does re-pointing stay human-only under Codex? **Both:** `bind`/`repair` record only an engine under a
  static toolchain path or one already in the human's engines record, **and** `.codex/hooks.json`'s command text names
  the recorded engine, so Codex asks for a `/hooks` review whenever it changes.
- [x] What does `sdlc repair` do with a pre-F2 launcher the human edited? **Refuse**, showing the diff and the exact
  command; overwriting the edit needs the human's explicit `--force` (ADR 0008 keeps modified content otherwise).
- [x] May `sdlc bind` or `repair` run by the agent (Claude Code's or OpenCode's markers) add to the engines record?
  **No:** it writes nothing to the record and prints the exact command for the human's own terminal.
- [x] Which rule id and message cover a refused location, and how is `make dev` recognised? **A dedicated `G-FAIL-*`
  rule** naming the exact reason (inside a project root, or world-writable) and the fix. `make dev` is recognised
  **strictly**: an actual zouj-ai-sdlc checkout plus a dedicated variable the `Makefile` target sets. Spec: that
  variable set inline by the agent must be refused like `ZOUJ_SDLC_LIB=`, or it would be a bypass.
- [x] When is an engine pruned? **Only when its directory is gone**, on `repair` or `unbind`: an engine that still
  exists is never dropped because one repo unbinds (there is no registry of the machine's repos).
- [x] What does `sdlc repair` do with an unreadable record? **Run by the human** outside the agent's hooks (e.g.
  `/usr/bin/python3 -I <plugin>/bin/sdlc repair` in their terminal), it **backs the unreadable file up** (e.g. a
  `.bak` beside it) and writes a clean record.
- [x] Which forms of an inline `ZOUJ_SDLC_LIB=` are refused? **Everywhere** (every repo, bound or not, and under the
  plugin): a prefix assignment (`ZOUJ_SDLC_LIB=… cmd`), `export ZOUJ_SDLC_LIB=…` and `env ZOUJ_SDLC_LIB=…` in the
  agent's shell commands. Spec: whether a plain read (`echo $ZOUJ_SDLC_LIB`) passes.
- [x] Where and how often does the fallback warn? **On stderr, once per session or invocation**, not on every tool
  call, naming the exact fix (`sdlc repair` or `sdlc bind`). Spec: how a stateless hook knows it already warned
  this session, within the cold-start budget.
- [x] How does the OpenCode plugin carry the engine and version? **As fixed constants** at the top of the generated
  plugin or launcher file (the Codex shape: absolute interpreter, absolute engine directory, version), with no extra
  lookup at run time, keeping start-up under 25 ms.
- [x] Risk level? **`high`** (the human).
