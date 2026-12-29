<!-- PR description for intent 0052. S13 recorded the verification below; the rest of the body is written in state 5. -->
## feat(engine): protect the engine on every route (ADR 0010 F2a)

**Intent:** `.aiops/0052-engine-protection-every-route/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 94/100 at `f503bdb` (round 2; round 1 was CHANGES_REQUESTED, 74, at `1f7640b`)

### What and why
F2a, the first half of ADR 0010's F2 (gap 6). Before, the engine was protected a different way on each route: the
plugin path under Claude Code, a `PATH` join under Codex and OpenCode, only `resources/` for an installed wheel, and
never the interpreter or an engine another harness is bound to. Now every call carries `ToolCall.engine_roots`: the
engine's import directory, its interpreter's prefixes (`sys.base_prefix` included) and every engine in the
user-level record `~/.config/zouj-ai-sdlc/engines` (ADR 0011; read only, F2b writes it). G-TOOL-01 refuses Edit/Write
and G-TOOL-02 shell writes into them under every harness. The record and the uv, pyenv and pipx directories are
toolchain paths; an unreadable record blocks (G-FAIL-05); a missing shipped guard list blocks (G-FAIL-06) instead of
reading as empty. G-GATE-07 no longer refuses ordinary copies and heredoc edits of engine source inside the project,
while human-only commands, hook feeding, imports and copies out stay refused.

### Acceptance criteria
- [x] AC-1: the same G-TOOL-01/02 refusal for the engine's code and interpreter on every harness and install form (`tests/test_engine_protection.py` `Routes`, `GateGuard`, `SessionRoot`, `AdapterSessionRoot`, `NoPathJoin`)
- [x] AC-2: recorded engines, the record and uv/pyenv/pipx refused; no record decides as before (`Routes::test_recorded_engine_other_harness`, `test_no_record_as_before`, `Toolchain`)
- [x] AC-3: an unreadable record or a missing shipped list blocks with the file and the fix (`tests/test_engine_roots.py`, `ShippedLists`)
- [x] AC-4: ordinary shell and heredoc edits under `lib/sdlc_engine/` pass G-GATE-07 (`tests/test_human_only_0052.py` `Narrowed`)
- [x] AC-5: human-only commands, hook feeding and the recorded S12 line still refused; the corpus decides as before (`MakeDevS12`, `StillRefused`, `test_core_parity`, `test_conformance`)

### Deviations from plan
Logged per step in plan.md's Deviation log (S1–S13 and review round 1 F-1–F-5). The notable ones: `_absent` copied
into `engine_roots.py` to keep the light imports; the R1-9 probe expectations moved at S4/S5 instead of S7; two
`/usr/share` test targets moved to `/srv` (`/usr` is now an interpreter root); `_copy_in_project` stricter than
contract 9 in three places; the cold-start baseline taken late from a worktree of `main`; F-4 documented instead of
fixed (it would have re-refused AC-4); the human made the F-2 import edit and fixture refresh after auto mode refused
the agent's.

### Risks and rollback
Risks: more refusals by design (the system Python's `/usr` prefix is now protected; an unreadable record blocks every
guarded call, Reads included, until fixed); residuals named in architecture.md "Left open by 0052" (an in-repo venv is
project code; `python -c` can still change the record; the narrowing reads paths lexically; an interpreter heredoc
copying the engine out (F-4); copy options that write elsewhere; the two-step copy-out; `ENGINE_RES[3]` reading across
`;`). Rollback: `git revert -m 1 <merge>`; nothing is written outside the repo, so nothing is left behind.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides. To accept explicitly before the merge: F-4 (an interpreter
given a heredoc can copy the engine out of the project, where `main` refused it; documented, not fixed). Confirm CI's
`check` job (the real wheel and smoke install) passes on the push.

### Verification on every route (S13, 2026-12-28, at `2c76bec`)
| # | Check | Result |
|---|---|---|
| 1 | `make check` | locally 1691 tests, 18 failures, equal line for line to the baseline taken before S1 (`PackageBuild` ×13: no `build` module; `SmokeScript` ×5: no ensurepip for `/usr/bin/python3` 3.14); lint and compile pass; `ruff check --select F lib tests scripts` (stand-in for CI's ruff): all checks passed. CI's `check` job (with `PackageBuild` and `SmokeScript`, the real wheel route): **pending**, runs on the push |
| 2 | `sha256sum -c` on the fixture hashes taken before S1 | `guard-corpus.json`, `codex-differences.json`, `opencode-differences.json`: OK |
| 3 | `scripts/cold-start.py --runs 20`, a temporary `git worktree` of `main` (`d474709`) and this checkout, alternated three times | (a) `adapters.claude_code`: branch 22.0 / 21.8 / 21.7 ms vs `main` 21.6 / 21.4 / 21.8 ms: under 25 ms, within 0.4 ms. Outside the criterion: (b) `cli` 79.5 / 80.0 / 80.1 vs 79.5 / 78.4 / 79.4 ms; (c) `guards` 75.5 / 76.6 / 76.7 vs 75.6 / 76.0 / 75.1 ms; bare 12.9-13.3 ms |
| 4 | Per call: 20 runs of `hooks/guard-files.sh` on a Write payload into a temp project, temp `HOME` without and with a valid engines record, branch and `main` alternated per round, twice | medians, run 1 / run 2: branch no record 43.8 / 43.1 ms, with record 42.9 / 43.0 ms; `main` no record 43.1 / 43.7 ms, with record 42.5 / 42.9 ms. Every difference within 1 ms (largest 0.7 ms); every call exit 0 |
| 5 | `bin/sdlc why G-TOOL-01`, `G-FAIL-05`, `G-GATE-07` | each exits 0 and reads as S11 set them: the four kinds and the record (G-TOOL-01), the unreadable record's reasons and fix (G-FAIL-05), the in-project copy narrowing and what stays refused (G-GATE-07) |
| 6 | The routes by hand: Codex- and OpenCode-bound temp projects with `ZOUJ_SDLC_LIB` on a copy of `lib/` outside them (`apply_patch`/`patch`/`write` into the copy: G-TOOL-01; `echo x >> <copy>/sdlc_engine/a.py`: G-TOOL-02; `cp src/a src/b`: allowed), and Claude Code's `guard-files.sh` with `CLAUDE_PLUGIN_ROOT` on a copy (a Write into it: G-TOOL-01) | **Passed, run by the human outside Claude Code (2026-12-28), 8/8 `OK`:** both temp projects `init` and `bind` exit 0; Codex `apply_patch` into the copy G-TOOL-01, `echo x >>` the copy G-TOOL-02 ("writes into the engine these guards run"), `cp src/a src/b` exit 0; OpenCode `patch` and `write` into the copy G-TOOL-01, `echo x >>` the copy G-TOOL-02, `cp src/a src/b` exit 0; Claude Code `guard-files.sh` with `CLAUDE_PLUGIN_ROOT` on a copy, a Write into it G-TOOL-01. Script: `s13-human.sh` (the agent's guards refuse `init`/`bind` in a temp repo). Also pinned in-process by `test_engine_protection.Routes` |
| 7 | The pinned lists | `test_plugin_tree.Ownership` (2 tests, `test_protection_lists_unchanged` included) and `test_opencode_protection.Toolchain.test_package_list`: OK |
| 8 | `bin/sdlc validate 0052`, `make validate` | `1 intent(s), 0 artifact(s) with errors`; `claude plugin validate .` passes with its existing warning (CLAUDE.md at the plugin root) |
