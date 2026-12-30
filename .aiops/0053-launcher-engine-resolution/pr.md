<!-- PR description for intent 0053. -->
## feat(engine): run every launcher on the engine the human bound (ADR 0010 F2b)

**Intent:** `.aiops/0053-launcher-engine-resolution/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 88/100 at `bac5688` (round 9; round 1 was CHANGES_REQUESTED, 76, at `7eef06b`)

### What and why
Before, a Codex or OpenCode launcher ran `/usr/bin/python3`, else the first `python3` on `PATH`, with the engine from
`$ZOUJ_SDLC_LIB` or the system package. Now `sdlc bind` and `sdlc repair` write the running engine's Python, directory
and version into the launcher (ADR 0012), and the hooks run that engine only. A missing or mismatched engine blocks the
agent's calls (`G-FAIL-04`), and one inside the project is refused everywhere (`G-FAIL-07`). The commands write the
engines record F2a reads, and `repair` fixes an unreadable one. An engine from an unusual place needs `record` typed in
a terminal. The agent can't set `ZOUJ_SDLC_LIB` or `ZOUJ_SDLC_DEV` (`G-ENV-06`). The four files that hold machine paths
are git-ignored and recorded in a local ledger. The old `python3`-on-`PATH` fallback warns once per session.

### Acceptance criteria
- [x] AC-1: launchers carry and run the bound engine only; removed, it blocks (`tests/test_launcher_constants.py` `Launchers`, `OpenCodePlugin`; `tests/test_bind_engine.py`; by hand with uv and pipx)
- [x] AC-2: an engine in a project or a world-writable directory is refused at bind and at run time (`tests/test_engine_location.py`; `tests/test_engine_record.py` `Location`)
- [x] AC-3: the record lists every bound engine, prunes gone ones and is repaired with a backup (`tests/test_engine_record.py`; `tests/test_home_isolation.py`)
- [x] AC-4: the agent can't choose the engine; a re-point changes `.codex/hooks.json` and Codex asks for a review (`tests/test_human_only_0053.py`; `tests/test_bind_engine.py`; checks 4 and 5)
- [x] AC-5: pre-0.8 launchers still judge and warn once; an edited launcher needs `--force` (`tests/test_fallback_warning.py`; `tests/test_bind_engine.py`)

### After the merge, in each bound repo
Run `sdlc repair` in your own terminal from the engine you want, `git rm --cached` the files it names, and review the
hooks in Codex's `/hooks`. Until then a clone runs no Codex or OpenCode guard; `sdlc doctor` and `sdlc status` say so.

### Deviations from plan
Logged per step in plan.md's Deviation log. **To accept explicitly before the merge:**
1. The git protection of the hook files (`G-FILE-05`, `G-FILE-03`; stash, clean, restore, checkout, switch, reset,
   merge, rebase, cherry-pick, sparse-checkout, add, commit) is outside the approved spec (R-22).
2. `G-FAIL-07` blocks a Claude Code session whose project holds the installed plugin, such as `~/.claude`.
3. The location and placement checks also judge the interpreter, so `record` is asked for more often than contract 6
   says.
4. Under a pre-0.8 OpenCode plugin the fallback warning shows only on a block or at the idle check.
5. An agent's `git pull` on `main` isn't inspected and can delete the hook files.

Decided on 2026-12-29: standard pyenv and Homebrew folders are accepted. On a shared Mac, any admin account can then
change such an engine.

### Risks and rollback
Risks: a removed engine blocks every guarded call until `sdlc repair`; an upgrade in the same directory isn't noticed
until F3. Residuals are in architecture.md, "Left open by 0053", and review.md's findings; the first follow-up is
`sdlc unbind codex` run by the agent under Codex, which nothing refuses (also on `main`).
Rollback: with the newer engine, `sdlc unbind codex` and `sdlc unbind opencode` in each bound repo first, then
`git revert -m 1 <merge>`. The engines record under `~/.config/zouj-ai-sdlc/` stays; an older engine reads it or ignores it.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides. Confirm that CI's `check` job (the real wheel and smoke
install) passes on the push.

### Verification (at `bac5688`, 2026-12-30)
| # | Check | Result |
|---|---|---|
| 1 | Full suite | 18 failures, the same 18 as `main` on this machine (`PackageBuild` ×13: no `build` module; `SmokeScript` ×5: no `ensurepip`). The verifier's `make check` had one more, a timing test that passed 5/5 alone on both trees. CI: **pending**, runs on the push |
| 2 | Cold start, `adapters.claude_code`, three alternated rounds | branch 24.0 / 24.0 / 22.7 ms, `main` 25.0 / 23.7 / 25.0 ms |
| 3 | By hand, a real `uv tool install` (Python 3.14) in a throwaway home, Codex and OpenCode launchers | the constants and the record name the uv engine; hook files ignored by git; `ls` exit 0, a force-push `G-BASH-03` exit 2; the planted `python3` never ran; after `uv tool uninstall`, `G-FAIL-04` naming `sdlc repair`, exit 2 |
| 4 | By hand, the repo re-pointed to a real pipx install (Python 3.12), with live Codex | the launcher names the pipx engine and blocks a force-push; `.codex/hooks.json` changed. First start: Codex asked for the review and it was given. **Second start: the human saw nothing about hooks.** Codex's stored approvals match the first engine's hooks only |
| 5 | Codex 0.180.0, repeated by the verifier on 0.179.0, with scratch settings | hooks `untrusted`, `trusted` once approved, `modified` after a re-point; the start screen then says "Hooks need review. 3 hooks are new or changed". Why check 4 didn't show it isn't known; Codex was updating itself at the time |
| 6 | `bin/sdlc validate 0053`, `make build` | 0 artifacts with errors; the plugin validates with its existing warning |

Not run: a live OpenCode session, an engine from a system package, and real Homebrew, pyenv and macOS installs.
