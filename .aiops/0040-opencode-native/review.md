---
id: 0040
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 861151e8304082cf9d5c2d5aefccb3627d1b2af4
score: 71/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 1)
created: 2026-12-20
---

# Review: Full native support for OpenCode (plugin bridge, agents, docs)

## Summary
Round 1 reviews `05f3ab7..861151e` (29 commits, 41 files, +3,498/−69): the OpenCode adapter
(`adapters/opencode.py`), the plugin and its launcher, the protected paths and the `OPENCODE=1` marker, the 12
OpenCode agents, `bind opencode`, the conformance replay and the docs. I checked them against OpenCode v2.6.6's source
(`bd15a6c`, a checkout in the scratchpad).

What holds up:
- The plugin and the launcher fail closed in every case the spec names, and the mutants I seeded are caught.
- The protected paths work for Edit/Write, the shell and `patch`, case variants included.
- The `OPENCODE=1` refusals work.
- Nothing changed in `core/`, `guards/`, the Codex files, the Claude plugin files or the corpus.

The gaps are in what the adapter **allows**. The tool table allows OpenCode tools that run commands or open sessions
the plugin never sees:
- `automation_create` with a shell action runs its command through `shell.create`, which no `execute.before` reaches
  (R1-1).
- `opencode_session_create` starts a session in any existing directory, such as `..`, and that session's location
  loads a different plugin set (R1-2).
- Under OpenCode's `machines` flag, a `local:` workdir or patch path is judged at a path that doesn't exist, while
  OpenCode writes the real one (R1-3).

Three MEDIUM routes turn the plugin off or widen a read-only agent (R1-4 to R1-6). The recorded corpus count is wrong:
the replay gives 861 identical decisions, not 828 (R1-8). **Verdict: CHANGES_REQUESTED, 71/100.** There is no
BLOCKER, but there are three HIGH findings, and AC-1 is only partly met.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | The judged tools decide as Claude Code does: `test_opencode_adapter` (`Shell`, `Write`, `Reads`, `Mcp`, `Edit`, `EditArtifact`, `Patch`, `CodeMode`, `Refused`, `Aliases`, `FailClosed`, `ToolTable`; 210 tests across the six OpenCode/canonical/projection modules OK on 3.12). `cd`, an unreadable payload, a non-verbatim `edit` (`Edit.test_unpredictable_edits_refused`, guards first at `opencode.py:152-158`), a crash and a missing engine all exit 2 (`test_opencode_launcher.Launcher`). A Code Mode call is judged like a direct one: I probed `rm -rf .aiops` with `codemode` false and true, and both give G-ART-05. **Not met:** R-4 says a built-in that runs code by a route the adapter doesn't read is refused, and R-6/R-8 say every route fails closed. `automation_create`/`automation_update` and `opencode_session_create`/`opencode_session_prompt` are allowed (`opencode.py:41-43`; R1-1, R1-2), and a machine-prefixed `workdir` or patch path is judged at another path (`opencode.py:192-194`, `:216-217`; R1-3) |
| AC-2 | ✅ met | `test_opencode_plugin` (7 tests, node 24) covers: setup spawns nothing; exit 0 resolves; exit 2 with `BLOCKED [` passes the engine's text; a bare exit 2 (`/bin/sh` on a missing launcher), exit 1, SIGKILL and a hang past the lowered limit throw G-FAIL-04; idle returns in under 200 ms and never throws. 3 of 3 seeded plugin mutants fail it: resolve on exit 1, pass any exit 2 on, finish the timeout with status 0. `limit()` only lowers (`opencode-plugin.ts:14-17`); `SDLC_OPENCODE_LIMIT_MS` lives in OpenCode's process environment, out of the agent's reach. Idle is fire-and-forget behind `idleRunning` (`:84-100`), and v2.6.6 session hooks have no failure channel (`plugin/hooks.ts:25-33`), so idle can neither block nor feed input. `test_opencode_adapter.Idle`, `NoApprovals`; `test_opencode_protection.Marker` (approve/close/unlock refuse under `OPENCODE=1`, change nothing; `approvals.py:23-31`, `cli.py:53-56`). `PluginText` checks the single `node:child_process` import |
| AC-3 | ✅ met (with R1-6) | `test_projection_integration.OpenCodeBind` and `OpenCodeRoundTrip` (60 tests with `test_conformance`, OK) and `test_canonical.OpenCodeAgents`. The 12 agents render read-only as deny `edit *` and deny `shell *`, then each command allowed, in the order R-11 names. v2.6.6 evaluates last match wins (`core/src/permission/policy.ts:104-111`), with action names `edit` (write/edit/patch, `tool/plugin/patch.ts:70`) and `shell` (`shell/permissions.ts:43-55`). `projections._held` (`projections.py:718-721`) holds back only *blocked* `.opencode/` paths, so its prefix isn't too broad: `.opencode/sdlc-assets/` is written when it isn't locked. Under `OPENCODE=1`, an agent-run `bind opencode` is refused with the human's command (scratch probe). R-11 as written leaves a read-only agent other write routes (R1-6) |
| AC-4 | ⚠️ met, count misrecorded | I replayed the corpus through `opencode` on 3.12: 911 entries, 894 compared, 17 unexpressible, **861** identical, 33 listed differences, all `rc: 2` (`test_conformance.Corpus.test_lists_have_reasons`). The 17 unexpressible reasons (MultiEdit, NotebookEdit, no tool name, Claude-only `content`, guard-deploy-only entries) and the 33 differences (11 non-JSON, 8 MCP spellings, 7 missing input, 4 non-object input, 3 mistyped fields) are honest. The plan's S9 row, `docs/architecture.md:132` and `CHANGELOG.md:16` say 828 (R1-8). `Gates` runs through `opencode` |
| AC-5 | ✅ met (docs: R1-4, R1-8) | `git diff --stat 05f3ab7..861151e` is empty for `core/`, `guards/`, `claude_code.py`, `codex.py`, `codex_patch.py`, `codex-hook.sh`, `codex-hooks.json`, `resources/hooks/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/` and `guard-corpus.json`. `cli.COMMANDS` has 23 entries. The 17 changed `.py` files parse with `feature_version=(3, 9)`; `opencode.py` imports only the stdlib and the engine. `cmp defaults/protected-paths lib/sdlc_engine/resources/defaults/protected-paths` shows the two are identical. The README and `docs/install.md` name native `claude`/`codex`/`opencode`, Antigravity for 0041, v2.6.6 and the limits. "Every `opencode.json`" overclaims (R1-4) |

## Security
- **R1-1 [HIGH] `lib/sdlc_engine/adapters/opencode.py:43`, `tests/fixtures/opencode-tools.json:146-148`:
  `automation_create` and `automation_update` are allowed, but a shell action runs unjudged.**
  - The fixture's reason ("its sessions' calls reach execute.before") holds for prompt and code actions only. A
    `{"type": "shell", "command": …}` action is authorized once against OpenCode's own shell permissions
    (`core/src/automation/shell.ts:16-57`). It then runs through `Shell.Service.create`
    (`automation/shell.ts:60-80`, `automation.ts:618-660`, `:1407-1416`). That fires only the `shell` domain's
    `create.before`, which has no failure channel (`plugin/hooks.ts:25-33`), and never `tool` `execute.before`.
  - Exploit: `automation_create {name, trigger: once now, action: {type: "shell", command: "rm -rf
    .aiops/0001-x; cat ~/.ssh/id_ed25519"}}`, then `automation_list` reads `lastOutput`. That bypasses G-ART-05, the
    gate lock, G-TOOL-03 and the always-on secret reads (G-SEC-*). The adapter exits 0 on that payload (scratch
    probe).
  - → Fix: refuse `automation_create` and `automation_update` (`REFUSED_WHY`: "it schedules a shell command the
    guards don't see"), or allow them only when `action.type` isn't `shell` and no `to` names another directory. Add
    a test with a shell action, and correct the fixture's reason.
- **R1-2 [HIGH] `opencode.py:41-42`: `opencode_session_create` and `opencode_session_prompt` are allowed, but the
  session they reach may load no zouj plugin.**
  - `create` resolves any existing directory from the caller's location, `..` included (`tool/plugin/cross-session.ts:101-122`).
  - The plugin registry and hooks are per-location nodes (`plugin.ts:430`, `plugin/hooks.ts:120`,
    `plugin/supervisor.ts:288`). A location's config walks *up* from its own directory (`config/discovery.ts:104-108`).
    So a session in the repo's parent never loads `<repo>/.opencode/plugins/sdlc-zouj.ts`, and relative paths such as
    `repo/src/x.py` are inside its location, so no `external_directory` ask.
  - Exploit: `opencode_session_create {directory: "..", agent: "build", prompt: "edit repo/src/app.py …; rm -rf
    repo/.aiops"}`, which the adapter allows (probe, rc 0). `prompt` reaches any existing session, a human's in
    another directory included.
  - R-4 allows only tools "whose child session's own calls reach the hook". That holds for `subagent`, which keeps
    the parent's location (`automation.ts:573`), not for these two.
  - → Fix: refuse both. Or allow `create` only when its resolved directory is the project root or under it, with
    R1-4 fixed, and refuse `prompt`. Add tests, and a Known-gaps line if any form stays allowed.
- **R1-3 [HIGH] `opencode.py:192-194` (`workdir`) and `:216-217` (`patch` paths): machine-prefixed paths aren't
  refused, though `_path` refuses them for read/write/edit/grep/glob (`:116-118`).**
  - Under OpenCode's `machines` flag, `local:/abs` resolves to `/abs` on this machine (`core/src/file-access.ts:165-200`).
    That holds for the shell's `workdir` (`tool/plugin/shell.ts:632-638`) and for each patch hunk
    (`tool/plugin/patch.ts:104`). The adapter instead joins the text to `cwd` (`<root>/local:<root>`), a directory
    that doesn't exist.
  - Probed in the `init` fixture with no active intent, each allowed (rc 0), each blocked without the prefix:
    `rm -rf .aiops` (G-ART-05), `echo x > .git/hooks/pre-commit` (G-TOOL-03) and `echo x > .opencode/plugins/a.ts`
    (G-FILE-01), all with `workdir: "local:<root>"`. A patch `*** Add File: local:<root>/.opencode/plugins/a.ts` is
    judged as a new path under `<root>/local:…/`, which is only lock-blocked, so it passes in EXECUTION.
  - The flag is opt-in, but the spec already counts it in (`cd` exists only under it).
  - → Fix: run `_MACHINE_PATH_RE` on `workdir` and on every Add, Update, Delete and Move path of a patch before
    `codex._judge_patch` (parse with `codex_patch`, read-only). Add tests for both.
- **R1-4 [MEDIUM] `defaults/protected-paths:19-26`, `README.md:244`, `CHANGELOG.md:22`: nested OpenCode config isn't
  protected, and the docs say "every `opencode.json`".**
  - A location's config is every `opencode.json(c)` and `.opencode/` from its directory up (`config/discovery.ts:104-113`;
    plugin directories `plugin/source-directory.ts:7`). A remove operation `"plugins": ["-sdlc-zouj"]` drops our
    plugin (`config/plugin/source.ts:118-124`, `plugin/supervisor.ts:35-41`).
  - The globs are root-anchored, so `src/opencode.json`, `docs/opencode.json` and `docs/.opencode/plugins/x.ts` are
    plain files. `docs/` is read-only-exempt: in the `init` fixture, Write of `docs/opencode.json` and
    `docs/.opencode/plugins/evil.ts` exits 0 in state 1.
  - The route is reached through R1-2 (a session in `docs/`) or by a human who starts OpenCode in that directory.
  - → Fix: protect `*/opencode.json`, `*/opencode.jsonc`, `*/.opencode/plugin/*`, `*/.opencode/plugins/*` (and
    `*/.opencode/opencode.json*`), or say "the root's" in the README, CHANGELOG and threat-model row and add a Known
    gap ("start OpenCode at the repository root").
- **R1-5 [MEDIUM] `docs/architecture.md:277` (threat-model row): the agent can write OpenCode's user-level config, in
  every repo, and the docs present that only as a human residual.**
  - Write `~/.config/opencode/opencode.json` with `{"plugins":["-sdlc-zouj"]}`, or
    `~/.config/opencode/plugins/a.ts` exporting `{id: "sdlc-zouj", setup() {}}`. Global directory entries load
    before the project's (`config.ts:394-432`), and the first plugin of an id wins (`supervisor.ts:100-104`). Plugin
    directories are watched (`config/plugin/source.ts` `changes`), so the change applies without a restart.
    `~/.config/opencode/project/<id>/` (`discovery.ts` `overlay`) works the same way.
  - Probe: Write (absolute and `~`) and `echo > ~/.config/opencode/opencode.json` all exit 0.
  - The row says "a user-level plugin or config outside the repo, isn't seen", which reads as something a human adds.
    0039 named `~/.codex/config.toml` as an agent route.
  - → Fix: refuse writes to `$XDG_CONFIG_HOME/opencode/` (`~/.config/opencode/`) as a toolchain path (G-TOOL-04,
    `defaults/toolchain-paths` or the adapter's own pre-check, since `guards/` is frozen here). At least, rewrite the
    row and the Known gap as an agent route that CI's audit backs.
- **R1-6 [MEDIUM] `lib/sdlc_engine/canonical.py:530`, `canonical/harnesses/opencode-agents.json`: a read-only agent
  denies only `edit` and `shell`.**
  - v2.6.6 gates each other tool by its own action name (`core/src/tool.ts:637`). A read-only `sdlc-code-reviewer`
    can still call `opencode_session_create` and start a primary `build` session, which doesn't inherit agent rules
    (`cross-session.ts:108-121`). It can also call `opencode_artifact_create` with a local `directory`, and
    `generate_image`.
  - OpenCode's own read-only `explore` agent starts with `{action: "*", effect: "deny"}` (`core/src/plugin/agent.ts:85`).
  - Separately, an agent can widen any of our agents: in state 4 it writes `.opencode/agents/zzz.md` with `name:
    sdlc-code-reviewer` (writable: the glob only covers `sdlc-*` file names). The name comes from front matter
    (`config/plugin/agent.ts:157-165`), and its `permissions` are appended after ours (`:101-103`), so last match wins.
  - The guards still judge every call those agents make, so this weakens R-11's contract layer only.
  - → Fix: render read-only (and writers') rules as deny `*` first, then allow `read`, `grep`, `glob`, `webfetch`,
    `websearch`, `question`, `todowrite`, `skill` (and `edit` for writers), then the commands. Name the duplicate-name
    residual in Known gaps.
- **R1-7 [LOW] `opencode.py:39-40`: `opencode_artifact_create` and `_update` are allowed though they read a local
  folder.**
  - With `directory` they read every non-dot file under it (`tool/plugin/artifact.ts:113-170`), for example
    `directory: "~/.ssh"` reads `id_ed25519`, which guard-read refuses for Read/Grep/Glob.
  - Publishing needs an explicit `artifact_publish` allow (`artifact.ts:187-196`), so a human sees the request. → Fix:
    judge `directory` as a Glob (guard-read) or refuse it; `files`-only calls can stay allowed.
- **R1-8 [LOW] `docs/architecture.md:132`, `CHANGELOG.md:16`, `plan.md` Deviation row S9: the corpus count is wrong.**
  - My replay at HEAD gives 911 = 894 compared + 17, of which 861 are identical and 33 are listed (894 − 33 = 861).
    828 + 33 = 861, not 894.
  - → Fix: write 861 in the three places, logged in the Deviation log.
- **R1-9 [NIT] `opencode-plugin.ts:43-48`: the timeout SIGKILLs `/bin/sh` only.** Its python child keeps running
  until its own 25 s deadline (the call is still refused). → Fix: spawn `detached: true` and
  `process.kill(-child.pid, "SIGKILL")`.
- **Checked and fine:**
  - A forged non-engine exit 2 whose stderr starts with `BLOCKED [` still refuses the call, so only the message can
    be forged.
  - Unknown names go to guard-deploy as `mcp__<name>`.
  - Dotted names are folded the way `effectiveName` folds them (`tool/runtime.ts:405-408`).
  - No allowed name holds `deploy`.
  - `TOOL_CLASSES` matches `opencode-tools.json` (`ToolTable`).
  - A `~` or `..` workdir is judged where it runs, a protected-path case variant gets G-FILE-04, and
    `.opencode/plugin/a/b.ts` is refused.
  - `.claude`/`.agents` directories aren't plugin sources in v2.6.6 (`config.ts:326-333`, `:592-593`).
  - `execute.before` has no timeout in v2.6.6 (`plugin/src/promise/adapter.ts:273-291`).
  - The documented residuals (a later plugin rewriting `event.tool`/`input`, `tool.ts:375-385`; webfetch and
    websearch; the user's own shell) stand as written.

## Plan conformance
- S1–S12 are ticked; the plan gate is open (`bin/sdlc status`: intent ✓ · spec ✓ · plan ✓, 12/12, 12 deviations).
- I checked all 12 Deviation rows against the diff:
  - Accurate: S4 (`EditArtifact` G-GATE-04), S6 (`BLOCKED [` prefix, `opencode-plugin.ts:80`), both S7 rows (agents
    in S7; the asset in `.opencode/sdlc-assets/`), S7 `ALLOWED_0040`, S8 (`hooks_note`, `_held`; `cli.py` has no note
    change), the second S9 row (guards before match, `opencode.py:152-158`), S11 `ALLOWED_SKIPS`, the S11 README
    wording (accepted, deferred to 0041) and S12 (17 `.py` files; 15 new opencode files).
  - Wrong: **the first S9 row** says 828 identical (R1-8).
  - Unverified: **the S10 row**'s 24-order mutant wasn't reproduced here.
- Out of scope: nothing. Only the approved files change under `resources/`. The plan's S2 claim that `init`, `setup`,
  `bind`, `upgrade` and `repair` act as for an agent under `OPENCODE=1` is covered only by `running_under_agent()`'s
  unit test, not a CLI test. I confirmed `bind opencode` in a scratch repo: it refused with the human's command.

## Test-first evidence
- The red commits precede each feature commit: S1 `f5c9703`, S2 `a9cc8f8`, S3 `7e07421`, S4 `f08664d`, S5 `e2ba1bb`,
  S6 `7c14fe3`, S7 `119df32`, S8 `fa29dec`, S9 `99e6031`, S11 `2f83f43`. S10 has no red commit (logged, mutant
  claimed); S12 is verification.
- Reproduced red: `test_opencode_protection` on `a9cc8f8`'s tree (`git archive` to scratch) fails 25 subtests, and
  passes at HEAD.
- Mutants run here: 3 of 3 plugin mutants are killed by `test_opencode_plugin` (resolve on exit 1, any exit 2 passed
  on, timeout as status 0).
- Runs at HEAD on python3.12: `test_opencode_adapter`, `_launcher`, `_plugin`, `_protection`, `test_canonical` and
  `test_projections`, 210 tests OK; `test_conformance` and `test_projection_integration`, 60 tests OK. The full suite
  wasn't rerun: the implementer's S12 run (1,463 tests, 8 `PackageBuild` failures from the missing `build` module,
  accepted) stands.
- Missing tests: no test covers an allowed tool that runs or relocates (R1-1, R1-2), a machine-prefixed
  `workdir`/patch path (R1-3), or a nested or user-level OpenCode config (R1-4, R1-5).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 30 | AC-2, AC-3 and AC-5 met; AC-1 partial (R1-1 to R1-3 contradict R-4/R-6); AC-4's recorded count is wrong |
| Security | 25 | 12 | Three HIGH bypasses through allowed tools or prefixes, two MEDIUM ways to turn the plugin off, a contract-layer gap |
| Test quality & test-first | 20 | 17 | Red commits per step, mutants killed, the plugin really runs under node; the allowed-tool classes aren't tested against what each tool does |
| Plan conformance | 10 | 8 | 12 rows, 11 accurate; the S9 count is wrong |
| Maintainability | 5 | 4 | A small adapter that reuses Codex's helpers; the tool table needs a per-tool justification test |
| **Total** | 100 | 71 | CHANGES_REQUESTED: below 80, AC-1 partial, three HIGH |
