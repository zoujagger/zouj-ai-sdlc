---
id: 0052
title: Protect the engine the same way on every route (ADR 0010 F2a)
status: Approved
owner: zoujagger
initiator: zoujagger
source: "ADR 0010 follow-up F2 (Contract 1, Protection; gap 6; security flag 1), split by the human on 2026-12-28 into F2a (this intent) and F2b; two F2 follow-ups recorded by 0051"
created: 2026-12-28
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-28T12:18:44Z
approved-via: prompt
approved-sha256: c4231a721024c604548db0342b9aac39ac7954aa0f1c2306cbab2f41688675bb
---

# Intent: Protect the engine the same way on every route (ADR 0010 F2a)

<!-- State 1 BRAINSTORMING. Written from a targeted clarification interview. Unknowns go in Open questions,
     never invented. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. If the need can't fit, split it into smaller intents, or put this callout under the
     title: > ⚠️ **Scope:** this intent covers <n> outcomes/workflows; consider splitting it before approval. -->

## Problem
The engine the human runs to approve is what an agent most needs to leave alone, and whether it is protected depends
on the harness and on how the engine was installed. ADR 0010 (`Proposed`) decides one rule for every route (Contract
1, *Protection*) and names the difference as gap 6 and security flag 1. F2 was too large for one intent (more than 5
outcomes), so on 2026-12-28 the human split it: this intent, F2a, is the per-call protection; F2b, next, is the
launcher resolution. Evidence from the repository at `main` (d474709, after 0051):

- **Three routes, three protections.**
  - Claude Code: G-TOOL-01 refuses an Edit/Write inside the call's `plugin_root`, on both resolved forms of the path,
    and skips the check when that root is the project root (`lib/sdlc_engine/core/rules/files.py:66-83`, the test at
    `:79`). `plugin_root` is a `ToolCall` field (`lib/sdlc_engine/core/model.py:45-53`), filled from
    `CLAUDE_PLUGIN_ROOT`, else the adapter's `PLUGIN_ROOT` (`lib/sdlc_engine/adapters/claude_code.py:143`, `:181`).
  - Codex and OpenCode: `_protect_engine` puts the engine's import directory on `PATH` for the call, so the
    user-writable `PATH` rule (G-TOOL-04) covers it (`lib/sdlc_engine/adapters/codex.py:298-309`, called at `:553`
    and `:580`, and by `adapters/opencode.py:353`). It protects only the running engine's directory, and only as a
    `PATH` entry, not as the engine.
  - An installed wheel: away from a source checkout, the Claude adapter's `PLUGIN_ROOT` is the package's `resources/`
    (`adapters/claude_code.py:32-36`), so G-TOOL-01 covers `site-packages/sdlc_engine/resources/` but not the engine's
    own `.py` files (0051 review, "Wheel route" note; 0051 pr.md "Known and accepted").
- **The interpreter isn't protected.** No route adds the interpreter's prefixes (`sys.prefix`, `sys.exec_prefix`,
  `sys.base_prefix`, `sys.base_exec_prefix`) or the directory of `realpath(sys.executable)` to what a call protects.
  ADR 0010 notes that the base interpreter is user-writable under uv-managed Pythons and pyenv (Contract 1,
  *Protection*).
- **One harness doesn't protect another's engine.** Each call knows at most its own engine, so a call under one
  harness doesn't protect the engine another harness is bound to (ADR 0010, Contract 1; security flag 8).
- **The usual install locations aren't toolchain paths.** `lib/sdlc_engine/resources/defaults/toolchain-paths`
  lists `*/.local/bin/*` and `*/.claude/plugins/*` (`:16-17`), but not uv's, pyenv's or pipx's directories
  (`*/.local/share/uv/*`, `*/.pyenv/versions/*`, `*/.local/share/pipx/*`), which ADR 0010 adds in F2.
- **A missing shipped list is skipped.** `machine.globs` reads the package's `defaults/<name>` and the project's
  `.aiops/config/<name>`, and skips a file that isn't there (`lib/sdlc_engine/machine.py:100-109`, the `is_file()`
  test at `:104`), so a missing `protected-paths` or `toolchain-paths` reads as "nothing protected". 0051 kept this
  on purpose and left the fix to F2 (0051 plan, stress-test decision 1; Risks row "A shipped list is read from
  nowhere"; pr.md "Known and accepted").
- **G-GATE-07 refuses ordinary shell writes into `lib/sdlc_engine/`.** Its "copying the engine" patterns match any
  `cp`, `install`, `rsync`, `ln`, `mv` or `scp` command, or a `cat`/`tee` with a redirect, whose text names
  `sdlc_engine` or `bin/sdlc`, and any text with `sdlc_engine.` or `import sdlc_engine`
  (`lib/sdlc_engine/guards/human_only.py:31-33`). During 0051 the agent's `cp` into `lib/sdlc_engine/resources/` was
  refused as a human-only engine command while the same `cp` elsewhere passed, so the human made the copies (0051
  plan, Deviation log S5; pr.md "Deviations from plan"; review round 1's reproduction was refused too, review.md:87).
  The 0051 session's step reports (not its Deviation log, which records only the `cp`) name more refusals, all
  G-GATE-07: S7, a `python3 - <<'EOF'` heredoc editing `scripts/plugin-tree.py` (its text named `sdlc_engine`); S8, a
  probe copying `lib/sdlc_engine/resources/` into a scratch directory and a `python3 - <<EOF` heredoc editing test
  files; S12, `CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version` (the `make dev` route); review round 2, a copy of the
  pre-fix engine files into a scratch tree. `chmod` was expected to be refused the same way but was never run. Which
  pattern matched each isn't recorded.

## Desired outcome
- Under every harness (Claude Code, Codex CLI, OpenCode), and whether the engine runs from the plugin, a source
  checkout, a virtualenv, a uv tool or an installed wheel, the agent's Edit/Write and shell writes into the running
  engine (its own code included, not only its `resources/`) and into the interpreter that runs it (its prefixes, the
  base interpreter's included) are refused with G-TOOL-01, the same decision on each route.
- Every call also protects every engine listed in the machine's user-level engines record, whichever harness it is
  bound to; with no record, no other engine is protected and calls proceed; a record that can't be read blocks the
  call (G-FAIL-05). The record itself and the uv, pyenv and pipx install directories are refused to the agent as
  toolchain paths.
- A shipped guard list that is missing blocks the call that needs it (G-FAIL-06) instead of being read as empty.
- Ordinary shell work on the engine's source in a project (copying, moving, `chmod`, a heredoc script editing a file
  under `lib/sdlc_engine/`) is no longer refused as a human-only engine command, while running the engine's
  human-only commands, feeding its hooks and copying the engine to run it elsewhere stay refused.

## Users & systems affected
- Users: developers whose agent runs under Claude Code, Codex CLI or OpenCode with the engine from the plugin, a uv
  tool, pipx, a virtualenv or a wheel; humans who approve in their own terminal with that engine; maintainers working
  on this repository's `lib/sdlc_engine/`.
- Systems: `ToolCall` (`core/model.py`) and G-TOOL-01 (`core/rules/files.py`); the Claude Code, Codex and OpenCode
  adapters (`adapters/claude_code.py`, `codex.py`'s `_protect_engine`, `opencode.py`); the gate guard's shell-write
  checks (`guards/paths.py`, `guards/commands.py`, which read `machine.PLUGIN_ROOT`); `machine.globs`;
  G-GATE-07's text checks (`guards/human_only.py`); `resources/defaults/toolchain-paths`; the user-level engines
  record (proposed `~/.config/zouj-ai-sdlc/engines`, read only here); docs (`docs/architecture.md` threat model and
  Known gaps).

## Constraints
- Follows ADR 0010's Contract 1, *Protection*, as decided: the protection is a `ToolCall` field next to `plugin_root`,
  so the core stays harness-neutral (no module under `core/` reads the environment or a harness payload).
- F2a only **reads** the engines record: a missing record means no engine is bound yet; an unreadable one blocks
  (G-FAIL-05). Writing and pruning it are F2b's.
- No weakening of any guarantee: fail closed at every layer, `-I`, the always-on safety guards (they run without
  `.aiops/`), G-TOOL-04, and G-GATE-07's hook-feeding check and the other human-only text checks (ADR 0004).
- Engine and guards are test-first; every block message states the reason and the procedure; engine code stays
  stdlib-only on Python ≥ 3.9.
- Cost: at most one small file read per call for the record, no extra process and no network call; the Claude hook
  cold-start budget (< 25 ms, 0032) holds.
- The 911-decision guard corpus replays unchanged, or each stricter decision is logged in the plan.
- This repository's own development keeps working: the checkout's engine is the project's code (G-TOOL-01 is skipped
  when the engine root is the project root today, `core/rules/files.py:79`).
- Risk: the spec is expected at `risk: high` (it changes what the guards protect on every harness).

## Out of scope
- **F2b, the next intent** (launcher resolution, ADR 0010 gap 1): `sdlc bind` and `sdlc repair` writing the absolute
  interpreter, the engine directory and the version into every launcher; the refusals (an engine in a project root or
  a world-writable directory, an inline `ZOUJ_SDLC_LIB=`); writing and pruning the engines record; the
  `python3`-on-`PATH` fallback's deprecation; and how re-pointing a launcher stays human-only under Codex.
- Decided inputs for F2b, recorded here as the human gave them (2026-12-28): the engines record is written by `bind`
  and `repair` (adding the running engine) and pruned by `unbind` of the last harness that uses an engine and by an
  `upgrade` that drops an engine directory, human-only where the agent markers exist; the Codex re-point question is
  decided in F2b's spec.
- Contract 2 (version check, F3), Contract 3 (the CI pin, F4), `sdlc bind claude` and user-level hooks (F5), and the
  removal of deprecated routes (F6).
- The checkout marker's parent-directory link note from 0051's review.
- A release: a separate intent, as for 0051.
- Interpreter writes (`python -c`) and the other forms static parsing doesn't see: the existing residual.

## Open questions
- [ ] Does the engines record's format, path and "unreadable" definition (a link, not a regular file, bad lines, a
  path that isn't absolute) get fixed in this spec, given F2b writes it? (the spec, with the human)
- [ ] Does the new field replace `_protect_engine`'s `PATH` join under Codex and OpenCode, or keep it beside the field?
  (the spec)
- [ ] The gate guard judges shell writes against `machine.PLUGIN_ROOT` (`guards/paths.py:69`, `guards/commands.py:859`),
  not the `ToolCall`: how do its shell-write checks get the same protected roots? (the spec)
- [ ] An interpreter or virtualenv inside the project root (an activated in-repo `.venv`; `guards/paths.py:69` says
  it "isn't the human's toolchain"): protected, or project code as the checkout is? (the spec, with the human)
- [ ] Which rule id and message cover the interpreter's prefixes and a recorded engine: G-TOOL-01 with a new message,
  or G-TOOL-04? (the spec)
- [ ] Which G-GATE-07 forms stay refused after the narrowing (copying the engine *out* to run it elsewhere,
  `-m sdlc_engine`, `import sdlc_engine`), and is the narrowing limited to this repository's own source? (the spec,
  with the human)
- [ ] Which `guards/human_only.py` pattern refused each of the 0051 commands listed in the Problem (none recorded it),
  and is `CLAUDE_PLUGIN_ROOT=<checkout> bin/sdlc --version` a false positive to narrow or a refusal to keep? (the
  spec, reproducing each against the patterns)
- [ ] Which shipped lists does the fail-closed `machine.globs` cover (all, or only the protection lists), and what
  does a missing project list mean (still none)? (the spec)
