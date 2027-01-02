---
id: 0059
title: Refuse a hook whose launcher and engine versions don't match
status: Approved
owner: zoujagger
initiator: zoujagger
source: "ADR 0010 follow-up F3 (Contract 2, gap 4, security flag 5); the human's request of 2027-01-02; 'Left open by 0053' in docs/known-gaps.md"
created: 2027-01-02
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2027-01-02T13:30:46Z
approved-via: prompt
approved-sha256: c93c65fb1be036c4636fb9a299accab4a52876cccf03bcf183ecbc787aa05e93
---

# Intent: Refuse a hook whose launcher and engine versions don't match

<!-- State 1 BRAINSTORMING. No interview was held: the source is the human's request and ADR 0010, and where they
     disagree it is an open question. approved-* fields are stamped by the human approval; agents never write them.
     Scope: 3 to 5 outcomes. -->

> ⚠️ **Scope:** the repository-state outcome (the third) can be split off as a second intent, if the spec needs more
> than 5 acceptance criteria.

## Problem
The launcher files that `sdlc bind` writes and the engine they run are upgraded separately. Nothing compares their
versions, so a mismatch goes unnoticed. An old launcher with a new engine, or the reverse, could skip a rule or misread
a call.

Evidence, read from the code on `main` (d3c14ae) on 2027-01-02. Nothing was run to reproduce it.

1. **The launcher's version is passed on and ignored.** The Codex and OpenCode launchers pass `--launcher-version`. The
   adapter stores it (`_launcher_args`, `adapters/codex.py:734`), and no decision compares it with the engine's. A test pins
   that version `9.9.9` changes nothing.
2. **An upgrade in place isn't noticed.** After `uv tool upgrade`, the launcher runs the new code under the old version
   label until someone runs `sdlc repair` ("Left open by 0053").
3. **Launchers from 0.7.x pass no version.** Their two launcher templates are the same, byte for byte, from v0.7.0 to
   v0.7.4, and hold no machine paths. One hash per launcher therefore recognises every unedited one.
4. **The repository records versions that no hook compares.** `.aiops/install-state.json` holds `plugin_version`, and a
   version for each projected skill, agent and guidance region. `.aiops/config.json` holds no version at all.
5. **`sdlc upgrade` can go backwards.** It checks only whether the recorded version equals its own (`lifecycle.py:1424`).
   Run from an older engine, it would put older files back. So "run `sdlc upgrade`" is the wrong advice when the engine is
   the older side.

## Desired outcome
- Under Codex and OpenCode, when the launcher and the engine differ in their major or minor version, or the launcher's
  version can't be trusted, every guarded call is blocked with `G-VER-01`. An approval phrase typed in Codex then opens no
  gate and makes no commit.
- A mismatch that is safe to work with warns and blocks nothing: a patch difference, and, through 0.x, an unedited launcher
  from 0.7.x.
- A repository whose recorded files come from another minor version than the engine doesn't pass silently, under any of the
  three harnesses, Claude Code included.
- Every block and warning names both versions, says which side is older, and gives the command that fixes that case. The
  human can always run that command: their own terminal is never blocked.
- `sdlc doctor` lists each engine it finds with its version and every mismatch. `sdlc doctor` and `sdlc approve` warn when
  the engine you run isn't a recorded one.

### What blocks and what warns (proposed)
"Guard calls" are the checks before a tool runs. "ADR" means ADR 0010 already decides it; "Q" points to an open question.

| # | Case | Guard calls | Typed approval | Basis |
|---|---|---|---|---|
| 1 | Launcher and engine have the same version | as today | as today | ADR |
| 2 | They differ in the patch version only | warn | warn | ADR |
| 3 | They differ in the minor or major version, either way round | **block** | **refused** | ADR |
| 4 | The launcher passes an unreadable version | **block** | **refused** | ADR |
| 5 | The launcher passes no version, and its bytes are a released 0.7.x launcher's | warn until 1.0, then block | warn until 1.0, then refused | ADR, Q1 |
| 6 | The launcher passes no version, and its bytes match no released launcher (edited by hand, say) | **block** | **refused** | ADR |
| 7 | The engine can't read its own version | **block** | **refused** | proposed, Q6 |
| 8 | Skills, agents or guidance recorded by a version before this check | warn until 1.0 | warn until 1.0 | ADR |
| 9 | The same, recorded by a later version, with another minor version than the engine | warn | **refused** | proposed, Q2 |
| 10 | `plugin_version` in install-state has another minor version than the engine | warn | warn | proposed, Q2 |
| 11 | There is no install-state; or `.aiops/config.json`, which has no version | as today | as today | proposed |

- The stop and idle hooks only warn, in every case, as today. Commands in the human's terminal report a mismatch and never
  block (decided on 2026-12-26).
- OpenCode has no typed approval, and Claude Code has no launcher, so rows 1 to 7 cover Codex and OpenCode only (Q3).
- Rows 8 to 10 are checked where install-state is already read, such as the session card, not on each guarded call. For
  them, "warn" under "Guard calls" means that the warning shows there and the calls go on.

### How a block behaves and what it says (proposed)
- A guarded call ends with exit 2, whatever the call is, reads included. If the comparison itself fails, the call is blocked
  too. The agent can't clear the block: the fix is the human's command in their own terminal.
- The fix depends on which side is older:

| Case | Fix to print |
|---|---|
| The launcher is older | `sdlc repair`, run from the engine the message names. Under Codex, then review the hooks in `/hooks` |
| The engine is older than the launcher | Upgrade the engine to the launcher's version, or run `sdlc repair` to bind the one you have |
| The repository's files are older | `sdlc upgrade` |
| The engine is older than the repository's files | Upgrade the engine first. Not `sdlc upgrade`, which would put older files back |
| The launcher was edited by hand | `sdlc list-installed` shows it as `modified`: restore or remove the edit, then `sdlc repair` |

- Draft texts, for a launcher older than its engine; the spec settles the wording:

```text
BLOCKED [G-VER-01] by sdlc-hook: the Codex launcher is 0.8.0 and the engine is 0.9.0, so the call is blocked.
Procedure: tell the human; in their own terminal they run sdlc repair from the 0.9.0 engine, then review the hooks in
/hooks. (details: `sdlc why G-VER-01`)
```
```text
zouj-ai-sdlc: warning: the Codex launcher is 0.8.0 and the engine is 0.8.1. Run sdlc repair in your own terminal.
```

- ADR 0010's draft messages name `sdlc upgrade` for every version difference. This intent proposes `sdlc repair` for
  launchers, as the messages of 0053 do: it is the narrower command, and the launcher is one machine's file.

## Users & systems affected
- Users: developers who run Codex or OpenCode in a bound repository, above all right after upgrading the engine; teams
  whose members run different engine versions in one repository.
- Systems: the Codex and OpenCode adapters, the session card, the typed approval, `sdlc doctor`, `approve`, `upgrade` and
  `repair`, the rule registry (`G-VER-01` isn't registered yet), the package (the list of released launcher hashes), their
  tests, `docs/` and `CHANGELOG.md`.

## Constraints
- **The cost is accepted, and must be easy to get out of.** After a minor engine upgrade, every guarded call in every bound
  repository is blocked until the human runs the fix, once per clone. ADR 0010 accepts this (flag 5).
- Hooks stay fast: no network call, no extra process, and no added file read except a versionless launcher's own bytes.
  The engine reads its version through a module that hooks don't import today, because it slows their start.
- A version check never weakens another rule: a call that another rule blocks stays blocked when this check only warns.
  The 911-decision guard corpus replays unchanged when the versions match.
- Test-first, and the engine stays stdlib-only. Every block states the reason and the procedure.
- `docs/architecture.md` (92,949 bytes today) stays well under 150,000 bytes. A new gap gets a row in its "At a glance"
  table and an entry in `docs/known-gaps.md`. The 0053 entry about upgrades in place is updated.
- `lib/zouj_ai_sdlc.egg-info/` stays out of every commit.
- Risk, proposed for the spec: `high`. The check runs on every guarded call, and a mistake blocks all work or lets a
  mismatch through.

## Out of scope
- The CI audit's pinned package (F4), `sdlc bind claude` (F5), and removing the old launchers and the plugin at 1.0 (F6).
- Telling apart two builds with the same version, such as a checkout of `main` and the released 0.7.4. Versions can't show it.
- Upgrading or repairing anything automatically, or letting the agent do it.
- The release itself.

## Open questions
To decide before the spec (the human); a recommendation is given for each:
- [ ] 1. Should an unedited 0.7.x launcher warn or block? The request asks for strict checks; ADR 0010 and
  `docs/install.md` promise a warning until 1.0.
  - **Recommendation:** warn. The promise is published, and those launchers still fail closed when the engine doesn't run.
  - **Cost:** until 1.0, they still choose their engine through `ZOUJ_SDLC_LIB` or the system Python, not a recorded one.
    Blocking would need ADR 0010 and `docs/install.md` changed, and would stop every 0.7.x user at their first upgrade.
- [ ] 2. Where does a mismatch in the repository's recorded files stop something? ADR 0010 leaves this to F3.
  - **Recommendation:** as in rows 9 and 10: the session card and `sdlc doctor` warn, and a typed approval is refused when
    a skill, agent or guidance version differs. Guard calls go on.
  - **Why not block guard calls:** install-state is committed, so one teammate's upgrade would stop everyone who pulls it,
    and every guarded call would have to read it.
- [ ] 3. What is compared under Claude Code until F5? The plugin's hooks and engine come in one tree, and `plugin.json` is
  generated from the same source.
  - **Recommendation:** only the repository's recorded files (rows 8 to 10). Comparing the plugin with itself on each call
    adds cost and finds only a damaged install.
- [ ] 4. Does F3 ship in the same release as 0053 to 0057, which are merged and unreleased?
  - **Recommendation:** yes. Then no released launcher carries a version that predates the check.
  - **Why it matters:** `main` still calls itself 0.7.4, so a launcher bound from `main` today says 0.7.4. The check also
    needs to know the first version that has it, before the release intent sets that number.

To settle in the spec:
- [ ] 5. How does the engine find a versionless launcher's bytes? That launcher passes no path, so the engine would read the
  repository's `.codex/sdlc-hook.sh` or `.opencode/sdlc-hook.sh`, which may not be the file that ran. What if it is missing,
  a link or unreadable? (the spec)
- [ ] 6. How does a hook learn the engine's version cheaply, and what happens when it can't? `importlib.metadata` is slow, and
  a constant written at build time could drift from `pyproject.toml`. (the spec, with measurements)
- [ ] 7. How do pre-releases compare? Proposed: `0.9.0rc1` and `0.9.0` have the same minor version, so they warn. (the spec)
- [ ] 8. What can be done when the engine is replaced by one older than this check? It compares nothing: the 0.7.4 adapters
  ignore the extra arguments. Either the launcher checks the engine too, or this is a known gap. (the spec)
- [ ] 9. How often does a warning show? Every call is noise, and once per session needs a marker, as 0053's fallback warning
  does. Do Codex and OpenCode show a hook's stderr when it exits 0? (the spec, with a live check)
- [ ] 10. When a call is blocked for another reason as well, which rule is reported? Proposed: `G-VER-01`, as the older side
  may have misread the call. Arguments the adapter doesn't know are `G-FAIL-05` today; does a corrupt version move to
  `G-VER-01`? (the spec)
- [ ] 11. Should `sdlc upgrade` and `sdlc repair` refuse, or ask, before they replace newer files with older ones? Or is that
  a follow-up? (the spec)
- [ ] 12. Which engines can `sdlc doctor` find and read the version of, without running them: the recorded ones, the
  launchers' and its own? (the spec)
