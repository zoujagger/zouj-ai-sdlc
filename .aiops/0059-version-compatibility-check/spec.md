---
id: 0059
title: Refuse a hook whose launcher and engine versions don't match
status: Approved
risk: high             # it runs before every guarded call under Codex and OpenCode, and before every typed approval: a mistake blocks all work or lets a mismatch through
intent: ./intent.md
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T13:40:41Z
approved-via: prompt
approved-sha256: f5a52ed2c13899c140462325548dfe42449db9d09d73ae57c9e77e86dbe524c4
---

# Spec: Refuse a hook whose launcher and engine versions don't match

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. -->

## Summary
For anyone who runs Codex or OpenCode in a bound repository, a launcher and an engine from different minor versions no longer
work together silently: guarded calls are blocked with `G-VER-01` until the human runs the command that the message names. A
patch difference and an unedited 0.7.x launcher only warn. Under all three harnesses, repository files from another minor
version are reported, and a typed approval is refused when the recorded skills, agents or guidance differ. This serves the
[intent](./intent.md)'s five outcomes, with the human's answers to its questions 1 to 4 taken as recommended, by approval.

## Requirements
- **R-1 The engine's version, for hooks** [AC-1, AC-2]. A generated module, `lib/sdlc_engine/_version.py`, holds the version as
  one constant. `make plugin` writes it from `pyproject.toml`, `make check` fails when they differ, and the release's tag check
  reads it too. Hooks import nothing else for this (intent, question 6).
  - `bind`, `repair` and `upgrade` write this same constant into the launchers. Otherwise a build whose two sources differ
    would block every call, and `sdlc repair` could never fix it.
  - If the constant is missing or malformed, the check can't compare, and the call is blocked.
- **R-2 Comparing** [AC-1, AC-2]. Versions are compared by major and minor number. Anything after them (the patch number, `rc1`,
  `.dev0`) is a patch difference. So `0.9.0rc1` and `0.9.0` only warn (intent, question 7).
- **R-3 The launcher check** [AC-1, AC-2]. Both adapters run it once per event, before they judge the call:

  | What the launcher passes | Guarded call | Codex's typed approval |
  |---|---|---|
  | The engine's own version | as today | as today |
  | The same major and minor version | warning | warning |
  | Another major or minor version, newer or older | `G-VER-01` | refused, no commit |
  | `--launcher-version` with an unreadable value (`G-FAIL-05` today) | `G-VER-01` | refused, no commit |
  | No version, and the launcher file is a released 0.7.x one | warning | warning |
  | No version, and the file is anything else: edited, missing, a link, unreadable or over 64 KiB | `G-VER-01` | refused, no commit |
  | Any other unknown argument | `G-FAIL-05`, as today | as today |

  - *It comes first.* When another rule would block the call too, `G-VER-01` is reported, as the call may have been misread. A
    warning never changes what the other rules decide (intent, question 10).
  - *Stop and idle hooks* warn and then do their work as today. A prompt that isn't an approval phrase is never blocked.
  - *The switch to blocking 0.7.x launchers at 1.0* is F6's work. Nothing here does it.
- **R-4 Recognising a 0.7.x launcher** [AC-1, AC-2]. The engine reads the launcher at the path those releases' hooks run: in the
  root of the repository that the hook process started in for Codex, and in that process's own directory for OpenCode
  (intent, question 5). It compares the file's sha256 with a list shipped in the package, one value per harness, both the same
  from v0.7.0 to v0.7.4. This read happens only for a launcher that passes no version.
- **R-5 An engine older than this check** [AC-1]. New launchers import `sdlc_engine._version` before the adapter. An engine
  without that module can't start, and the launcher blocks the call with its existing `G-FAIL-04` message, which names
  `sdlc repair`. The prompt hook is skipped with a warning, so nothing is approved (intent, question 8).
- **R-6 When a warning shows** [AC-2]. Once per session and harness, with 0053's marker. Without a usable session id, each time
  (intent, question 9).
  - *Codex:* as a `systemMessage` at the session's first prompt, the channel that already shows approvals. Guarded calls also
    write it to stderr, once.
  - *OpenCode:* in OpenCode's log. A 0.7.x plugin drops what an allowed call prints, so there it shows with the idle check.
- **R-7 The repository's files** [AC-3]. Install-state is compared with the engine where it is read for another reason or where
  an approval is made, never on a guarded call (intent, question 2):
  - *Warn* in the state card (`sdlc status` and Claude Code's session start) and in `sdlc doctor` when `plugin_version`, or a
    recorded skill, agent or guidance region, has another minor version than the engine.
  - *Refuse a typed approval*, in Claude Code and Codex, when such a recorded file is from 0.8 or later, is unedited, and has
    another minor version than the engine. Also when install-state exists and can't be read.
  - *Only warn* for a recorded file from before 0.8, and for one the human edited: `sdlc upgrade` never overwrites an edited
    file, so refusing would leave no way out.
  - *Nothing to compare:* no install-state, as in this repository. The launchers' own ledger rows are left to R-3.
- **R-8 `sdlc upgrade` relabels** [AC-3]. Today it leaves the old version on a recorded file whose text didn't change between
  releases, so R-7 would keep refusing after a successful upgrade. It now records the running version for every unedited file
  that already holds what this engine would write.
- **R-9 `sdlc upgrade` doesn't go backwards** [AC-4]. When `plugin_version` is newer than the running engine, `upgrade` writes
  nothing, exits 1 and says to upgrade the engine first. To go back on purpose, revert the upgrade's commit (intent,
  question 11). `sdlc repair` still binds an older engine, as that is a documented way out.
- **R-10 The fix in every message** [AC-4]. Each block, refusal and warning names both versions and the fix for its case:

  | Case | Fix |
  |---|---|
  | Launcher older than the engine, or from 0.7.x | The exact `repair` command of the running engine; under Codex, then `/hooks` |
  | Engine older than the launcher | Upgrade the engine to the launcher's version, or the same `repair` command to bind this one |
  | Launcher edited, missing or unreadable | `sdlc list-installed` shows it: restore or remove the edit, then `sdlc repair` |
  | Repository files older | `sdlc upgrade` |
  | Engine older than the repository files | Upgrade the engine. The message doesn't offer `sdlc upgrade` |

- **R-11 The human's terminal** [AC-4, AC-5]. No command is blocked by a version, except `upgrade` going backwards (R-9).
  `sdlc approve` prints any mismatch on stderr and goes on.
- **R-12 `sdlc doctor`** [AC-5]. It lists the running engine, each recorded one and each launcher's, with directory and version,
  and runs none of them. It reads `_version.py` as text, else the `plugin.json` that 0.7.x packages hold, else prints
  "version unknown" (intent, question 12).
  - A launcher whose engine now has another minor version fails its row; today that row passes. A patch difference is a warning.
  - `doctor` and `approve` warn when the running engine isn't in the engines record. They don't when the record is empty or
    absent, or for an engine in Claude Code's plugin folder, which the guards already protect.
- **R-13 The rule and the documents** [AC-4]. `G-VER-01` is registered, so `sdlc why G-VER-01` explains it, and no allowance can
  lift it. ADR 0010, still `Proposed`, gets the decisions made here. `docs/install.md`, `docs/architecture.md`,
  `docs/known-gaps.md` ("Left open by 0059", and a row in "At a glance"), `docs/roadmap.md`, TROUBLESHOOTING.md and
  CHANGELOG.md are updated.
- **Non-functional.**
  - *Speed:* no extra process or network call. Measured on this machine with `scripts/cold-start.py`, 15 runs: the adapters'
    import takes 22.3 ms today. The plan measures again; the target is under 1 ms added.
  - *Compatibility:* with matching versions, the 911-decision corpus replays unchanged. Python 3.9 and later, stdlib only.
  - *Size:* `docs/architecture.md` stays well under 150,000 bytes.

## Acceptance criteria
- **AC-1**: Given Codex or OpenCode in a bound repository, when the agent makes any guarded call and the launcher is from another
  minor or major version than the engine, has an unreadable version, or has none and isn't an unedited 0.7.x launcher, then the
  call is blocked with `G-VER-01`; and a phrase typed in Codex opens no gate and makes no commit. An engine older than this
  check, run by a new launcher, blocks too.
- **AC-2**: Given a launcher that differs only in its patch version, or an unedited 0.7.x launcher, when the agent works, then
  every call is decided as it is today and the human gets one warning per session. Given equal versions, nothing changes and
  nothing is printed.
- **AC-3**: Given a repository whose recorded files come from another minor version than the engine, when a session starts or the
  human runs `sdlc status` or `sdlc doctor`, then it says so; and a phrase typed in Claude Code or Codex is refused, until
  `sdlc upgrade` from the right engine makes the same phrase work. Files edited by hand or recorded before 0.8 never cause a
  refusal.
- **AC-4**: Given any of these blocks, refusals or warnings, when the human reads it, then it names both versions and a command
  that fixes that case and that their own terminal accepts; and `sdlc upgrade` from an older engine changes nothing and says to
  upgrade the engine first.
- **AC-5**: Given one or more engines on the machine, when the human runs `sdlc doctor`, then it lists each one it finds with its
  version and marks each launcher that doesn't match; and `sdlc doctor` and `sdlc approve` warn, without blocking, when the
  engine they run isn't a recorded one.

## Data model
None (no changes)

## API contracts
Exit codes stay as they are: 2 blocks, 0 allows. `<launcher>` is `Codex launcher` or `OpenCode launcher`. `<repair>` is the full
command that `engine_record.engine_command` prints. Lines are wrapped here only.

**Contract 1, the block** [AC-1, AC-4], on stderr with exit 2. Launcher older:
```text
BLOCKED [G-VER-01] by sdlc-hook: the <launcher> is 0.8.0 and the engine is 0.9.0, so the call is blocked.
Procedure: tell the human; they run this in their own terminal: <repair>. Then they review the hooks in /hooks.
(details: `sdlc why G-VER-01`)
```
- The `/hooks` sentence is for Codex only. OpenCode's text starts with `BLOCKED [`, which its plugin passes on as it is.
- *Engine older:* `Procedure: tell the human; they upgrade the zouj-ai-sdlc engine to 0.9.0, or run this in their own terminal to
  bind the engine they have: <repair>.`
- *No usable version:* `the <launcher> has no version this engine can read` or `the <launcher> names no version and isn't one a
  0.7 release wrote`, and the fix from R-10's third row.

**Contract 2, the refused approval** [AC-1, AC-3, AC-4], as `additionalContext` and `systemMessage`:
```text
zouj-ai-sdlc gate NOT opened [G-VER-01]. <reason, with both versions>, so nothing was approved. <fix>
Or run `sdlc approve NNNN plan` in a terminal of your own.
```

**Contract 3, the warning** [AC-2, AC-3, AC-4], one line starting with `zouj-ai-sdlc: warning:`, which the OpenCode plugin relays:
```text
zouj-ai-sdlc: warning: the Codex launcher is 0.8.0 and the engine is 0.8.1. In your own terminal, run: <repair>
zouj-ai-sdlc: warning: the Codex launcher was written by a 0.7 release. It works until 1.0. In your own terminal, run: <repair>
```
In the state card: `- ⚠️ Versions: this repository's files are 0.8.0 and the engine is 0.9.0. The human runs sdlc upgrade in their
own terminal.`

**Contract 4, `sdlc upgrade` from an older engine** [AC-4], on stderr with exit 1, nothing written:
```text
upgrade refused: this repository's files are 0.9.0 and this engine is 0.8.0, so it would put older files back. Upgrade the
engine to 0.9.0 first.
```

**Contract 5, the package** [AC-1, AC-2]. `sdlc_engine._version.VERSION` is a string that `engine_roots.VERSION` matches. New
launchers depend on the module's name, so it can't be renamed or moved later without blocking them.

## Security & data-leak flags
No personal data, endpoint or third party is involved. Nothing new is sent or stored. The audit log records only the rule id, as
for other refusals. Messages hold local paths, as 0053's do.

1. ⚠️ **A mistake here stops all work** [AC-1, AC-4]. Risk: a wrong comparison blocks every call in every bound repository, and the
   agent can't repair it. → Mitigation: R-1's single source for both sides; the human's terminal is never blocked; tests run the
   printed command and then the same call. → Accepted by the human in ADR 0010 (flag 5).
2. ⚠️ **The check can't see everything** [AC-1]. Risk: a 0.7.x launcher with a 0.7.x engine has no check at all; two builds with the
   same version look equal; an agent's script could write a false version into a launcher. → Mitigation: the guards already refuse
   the agent's edits to launchers; "Left open by 0059" names all three. → The human. **Recommended: accept.**
3. ⚠️ **0.7.x launchers keep working until 1.0** [AC-2]. Risk: they still choose their engine from `ZOUJ_SDLC_LIB` or the system
   Python. → Mitigation: the warning once per session. → Decided by the human, intent question 1.
4. ⚠️ **The file checked may not be the one that ran** [AC-1, AC-2]. Risk: a versionless launcher passes no path, so a custom hook
   elsewhere is judged by the repository's file. → Mitigation: released hooks run only that path, and changing it is refused to
   the agent. → Decided here.
5. ⚠️ **A teammate's commit can hold up approvals** [AC-3]. Risk: install-state is committed, so a merged upgrade refuses typed
   approvals for everyone with an older engine. → Mitigation: guarded calls go on, the message says what to do, and
   `sdlc approve` in a terminal works. → Decided by the human, intent question 2.
6. ⚠️ **Files named by install-state are read at approval** [AC-3]. Risk: a crafted entry points outside the repository. →
   Mitigation: only entries that pass the existing ledger checks are read (relative path, no link, a known name); an invalid one
   counts as edited, so it warns. → Decided here.
7. ⚠️ **`doctor` reads other engines' directories** [AC-5]. Risk: running or trusting code found there. → Mitigation: it reads text,
   only regular files of bounded size, and prints a version only if it looks like one. → Decided here.

## Architecture
```mermaid
flowchart TD
    H["Codex or OpenCode hook"] --> L["Launcher"]
    L -->|"engine older than the check"| F["Blocked: G-FAIL-04"]
    L -->|"event + its version"| C{"Same major.minor?"}
    C -->|"no, or unreadable"| B["Blocked: G-VER-01"]
    C -->|"no version"| S{"Released 0.7.x bytes?"}
    S -->|no| B
    S -->|"yes: warn"| J["Judge the call as today"]
    C -->|"yes: warn if the patch differs"| J
    T["Typed approval"] --> R{"Recorded files match?"}
    R -->|no| N["Not approved, says why"]
    R -->|yes| O["approvals.approve"]
```
**Where it goes.** A new module, `sdlc_engine/compat.py`, compares versions and words the messages. It is pure but for the one
launcher read, and imports `engine_record` only to word a message, as 0054 does.
- *Launchers:* `codex._launcher_args` (`adapters/codex.py:734`) already parses the version for both adapters. The check runs in each
  adapter's `_main`, before `_guard_main`, `_tool_main` or `_prompt_main`.
- *Approvals:* `cli_hooks.hook_prompt` (`cli_hooks.py:110`) serves Claude Code and Codex, so R-7's refusal goes there once, not in
  `approvals.approve`, which the terminal uses too.
- *`core/` and the guards don't change.* The version belongs to the integration, not to a `ToolCall`.

**What the plan must cover.** About 20 test files call the adapters, many without a version or a launcher file; they move to
passing the current version, through one helper where possible. The launcher templates, their fixtures and the generated plugin
tree change. A plan step checks that the two released hashes match the files at each 0.7 tag.

**Changes to ADR 0010, Contract 2.** It stays `Proposed`, so it is edited, not superseded:
- The fix is `repair` for a launcher and `upgrade` for repository files, by which side is older.
- A later projection's mismatch refuses the typed approval. This answers its open question for F3.
- A launcher that carries a version older than this check is an ordinary mismatch (open question 2).

**Alternatives.**
- *Read the version with `importlib.metadata`.* Why not: 0051 keeps it out of hooks for its start-up cost, and a test pins that.
- *Read `plugin.json` in the package.* Why not: F6 removes it at 1.0, and 0051 decided the engine never reads it.
- *Compare in the launcher's shell code.* Why not: the launcher parses nothing by design, and each engine fix would need a repair.
- *Check install-state on each guarded call.* Why not: an extra read per call, and one merged commit would stop a whole team.
- *Compare recorded labels only, without R-8.* Why not: read in the code, an upgrade leaves unchanged files with their old label,
  so approvals would stay refused.

**ADR.** No new one. ADR 0010 is updated as above.

## Rollout & rollback
- **Release.** Together with 0053 to 0057, in the next release, which must be 0.8.0 (open question 1) [AC-1, AC-2].
- **What users see.** After the upgrade, a 0.7.x launcher warns until `sdlc repair`. From then on, each minor upgrade needs
  `sdlc repair` once per clone, and `sdlc upgrade` once per repository. The changelog and TROUBLESHOOTING.md say so first.
- **Order.** One pull request: the version module, the comparison, the launchers and adapters, install-state and `upgrade`,
  `doctor` and `approve`, then the documents. Each with its failing tests first.
- **Before the release, by hand** (the human): in live Codex and OpenCode, see one block and one warning, and run the printed
  command.
- **Rollback.** `git revert -m 1 <merge commit>` and a patch release. Launchers written by this version need `sdlc repair` after
  a downgrade: they block with `G-FAIL-04` until then. Nothing stored changes format.
- **To watch.** `G-VER-01` and `G-FAIL-04` lines in `.aiops/logs/audit.jsonl`.

## Open questions
Each has a recommendation; approving the spec accepts it.
- [ ] 1. Will the next release be 0.8.0? (the human) Recorded files from 0.7.x only warn, and those from 0.8 on can refuse an
  approval, so the check must ship in 0.8.0. `sdlc doctor` already says "written before 0.8". **Recommended: yes.** As a 0.7.5,
  files it records would count as older than the check and only warn.
- [ ] 2. May a launcher bound from today's `main` block once the engine is 0.8.0? (the human) It says 0.7.4 and passes a version,
  which no released launcher does. ADR 0010 planned a warning for these. **Recommended: block,** as for any other minor
  difference: only people who bound from `main` are affected, `sdlc repair` fixes it, and there is no special case to maintain.
- [ ] 3. Should `sdlc upgrade` refuse to go backwards in this intent (R-9)? (the human) **Recommended: yes.** It is a small check,
  and without it a wrong `sdlc upgrade` puts older files back. An installed 0.7.x engine can still do that.
