---
id: 0040
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: b3c2745b5a18a404aef82194118abd45e49163fa
score: 76/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 2)
created: 2026-12-20
---

# Review: Full native support for OpenCode (plugin bridge, agents, docs) (round 2)

## Summary
Round 2 reviews `b3c2745` against `main` (`05f3ab7`), and `9ffced1..b3c2745` in detail. That range is two commits:
`759fabc` (red tests) and `b3c2745` (the fixes), 19 files, +278/−110. The round-1 record is `9ffced1`
(CHANGES_REQUESTED, 71/100, at `861151e`). I checked every fix against OpenCode v2.6.6's source (`bd15a6c`) and tried
to bypass each one with scratch probes run through the real adapter. The probes are in
`/tmp/claude-1000/s/165273592053/scratchpad/r2/`.

What round 2 closes:
- **Tools that run work outside `execute.before`.** `automation_create`/`_update`, `opencode_session_create`/`_prompt`
  and `opencode_artifact_create`/`_update` are refused under every spelling OpenCode resolves (R1-1, R1-2, R1-7).
- **Machine paths.** A machine-prefixed `workdir` or `patch` path is refused (R1-3).
- **In-repo OpenCode config.** Nested `opencode.json(c)` and the six `.opencode/` folders are protected at every depth
  inside the repo (R1-4).
- **Agent permissions.** The restricted agents deny `*` first (R1-6).
- **Corpus count.** The replay really gives 861 identical decisions (R1-8).
- **Timeout kill.** A timeout kills the launcher's whole process group (R1-9).
- **Boundaries.** They are clean.

What stays open:
- **R2-1 [HIGH].** OpenCode expands a leading `~/` in every file path (`file-access.ts:120-129`), but the adapter hands
  the text to the guards unexpanded. So `write`/`edit` (and `patch` where the lock doesn't catch it) of
  `~/.config/opencode/plugins/a.ts`, `~/.bashrc` or `~/bin/tool` passes G-TOOL-04 in every repo and every state. That
  is R1-5's own route, still open in the `~` spelling, and a wider bypass of the always-on toolchain guard.
- **R2-2 [MEDIUM].** OpenCode reads config from every directory up to `/`, so a shell write of `../opencode.json` or
  `~/opencode.json` turns the plugin off, even from an initialized repo.
- **R2-3 [MEDIUM].** The built-in `browser_*` tools aren't in the tool table, so `browser_files_upload` hands any local
  file to a web page unjudged.

**Verdict: CHANGES_REQUESTED, 76/100.** There is no BLOCKER, but there is one HIGH, and AC-1 is still partial.

## Round 1 findings
| Finding | Status | Evidence |
|---|---|---|
| R1-1 [HIGH] automations | ✅ closed | `opencode.py:43,59-60`; the fixture says `refused`. Probe: `automation_create` and `automation.create`, `automation_update` and `automation.update` all exit 2 `G-FAIL-05` with the reason. OpenCode resolves only an exact id, `.`→`_`, or the exact qualified name (`codemode/tool.ts:1467-1481`; `effectiveName` `tool/runtime.ts:403-408`), so `Automation_Create` and `automation-create` aren't tools there; the adapter sends them to guard-deploy, which is harmless. `automation_resume` stays allowed: it resumes an automation the human made, which runs the human's commands (named in Known gaps) |
| R1-2 [HIGH] other sessions | ✅ closed | `opencode.py:41-42,61-63`. `opencode_session_create`, `opencode.session.create`, `opencode.session_create`, `opencode_session_prompt` and `opencode.session.prompt` all exit 2. `subagent` with a `sessionID` reaches only the caller's own children (`tool/plugin/subagent.ts:134`), so it stays allowed. `opencode_session_interrupt`, `_search` and `_read` change no file |
| R1-3 [HIGH] machine paths | ✅ closed (NIT R2-5) | `opencode.py:70-76` (`_local`), `:208` (`workdir`), `:232-241` (every Add, Update, Delete and Move-to path, parsed before `_judge_patch`). Probes, all exit 2: `local:`, `LOCAL:`, `gpu:~/p`, `wrk_1:/w`; a header with two spaces after the colon (`codex.parse` trims, as OpenCode does, `util/src/patch.ts:72,105`); `Move to:  local:/tmp/zz`; `filePath` on read, write and edit; grep and glob `path`. The regex covers every prefix OpenCode reads as an environment: `local`, `wrk_…`, and `Machine.Name` (`^[a-z][a-z0-9-]{1,62}$`, `schema/src/machine.ts:16-19`). Uppercase prefixes and prefixes with a dot fail in OpenCode itself (`environment/path.ts:56-57,105-117`). A leading space (` local:/x`) or `./local:/x` is a plain local name to both, and is judged where OpenCode puts it. A patch that doesn't parse is refused by `_judge_patch` (`G-FAIL-02`). OpenCode's `*** Environment ID:` header, which it skips (`patch.ts:63-69`), is refused by `codex.parse`: a false block only |
| R1-4 [MEDIUM] nested config | ✅ closed inside the repo (ancestors: R2-2) | `defaults/protected-paths:20-37` and the packaged copy are byte-identical (`cmp`). `cli.HUMAN_OWNED_RE` (`cli.py:550-554`) matches the same set. Probes, each exiting 2: Write/patch/shell of `src/opencode.json`, `docs/opencode.jsonc`, `docs/.OPENCODE/Plugins/x.ts`, `docs/OPENCODE.JSON`, `a/b/.opencode/agent/x.md`, `src/../.opencode/plugins/x.ts`, `.opencode/agents/sub/zzz.md`, and a patch Move-to into `src/.opencode/plugin/a.ts`. The globs read the right folders: plugins from `plugin`/`plugins` (`plugin/source-directory.ts:7`), agents from `agent`/`agents`/`mode`/`modes` (`config/plugin/agent.ts:22-27`). Project `.claude`/`.agents` are skill sources only (`config/plugin/skill.ts:286,323`). No false block: `rm -rf build`, `rm -rf src` and `mv docs docs2` pass in EXECUTION, and `.opencode/sdlc-assets/`, `.opencode/command/` and `.opencode/agentsx/` stay writable. Every `opencode.json` in a subfolder (a fixture, say) is now human-owned, by design |
| R1-5 [MEDIUM] user config | ⚠️ partly closed (R2-1) | `defaults/toolchain-paths:19` (`*/.config/opencode/*`) and its copy. The absolute form is refused in both fixtures (`G-TOOL-04`), as are shell forms (`cp -r`, `mv`, `rm -rf`, `mkdir -p … && cp`). **Not closed:** `write`/`edit` of `~/.config/opencode/plugins/x.ts` exit 0 in `plain`, `init` and EXECUTION, and so does `patch` in `plain` and EXECUTION (R2-1). `~/.config/opencode/opencode.json` is refused in `init` only by coincidence: guard-files reads it as the repo path `<root>/~/…`, which `*/opencode.json` matches. A non-default `$XDG_CONFIG_HOME` or `OPENCODE_CONFIG_DIR` (`util/src/global.ts:79`) is named as a residual |
| R1-6 [MEDIUM] agent permissions | ✅ closed | `canonical.py:512-539` renders `- action: "*"` (quoted, valid YAML) `deny` first for read-only, artifact-, docs- and test-writer agents. It then allows only the mapped actions (`read`, `grep`, `glob`, and `edit` for writers), then the commands. I rendered all 12. v2.6.6 matches actions by wildcard (`permission/policy.ts:64-67`) and the last match wins (`:104-111`), so `*` denies `subagent`, `opencode_session_*`, `generate_image`, `question` and `skill`. That is the shape of OpenCode's own `explore` agent (`plugin/agent.ts:85`). Writers keep `edit`: write, edit and patch all assert `edit` (`file-write.ts:74`, `patch.ts:202`). A RenderError fires if a read-only agent would get `edit` or `*`. `.opencode/agents/*` (all four agent folders) is protected and human-owned, which closes the duplicate-name widening |
| R1-7 [LOW] artifacts | ✅ closed | `opencode_artifact_create`, `opencode.artifact_create` and `opencode_artifact_update` exit 2. `_read` and `_delete` touch no local file |
| R1-8 [LOW] corpus count | ✅ closed | `python3.12 tests/test_conformance.py --dump opencode`: 911 results, 17 unexpressible, 861 identical, 33 different (all `rc 2`), no problems. The count reads 861 in `docs/architecture.md:132`, `CHANGELOG.md:17` and the S9 row |
| R1-9 [NIT] group kill | ✅ closed (NIT R2-6) | `opencode-plugin.ts:39,44-53`: spawns with `detached: true`, then `process.kill(-pid)`, falling back to `child.kill`. `test_opencode_plugin.Plugin.test_timeout_kills_the_whole_group` (a `grandchild` stub) passes, and a mutant that kills only the child fails it (scratch tree). stdio stays piped; `finish` clears the timer; the plugin is POSIX-only already (`/bin/sh`) |

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | Round 1's evidence stands, and the six tools and machine paths are now refused (`test_opencode_adapter.Round2`, 4 tests). **Not met:** R-4 and R-6 say every route is judged where OpenCode acts, or refused. A `~/` path is judged as `<cwd>/~/…` while OpenCode writes under home (R2-1). The `browser_*` built-ins aren't in the table that claims all of v2.6.6's tools (R2-3) |
| AC-2 | ✅ met | Unchanged except the group kill (R1-9). `test_opencode_plugin` (8 tests, node 24.22) passes, and the mutant above is caught. Idle and the `OPENCODE=1` refusals are as in round 1 |
| AC-3 | ✅ met | The agents now deny first (R1-6). `.opencode/agents/` is human-owned, so an agent-run `bind opencode` holds them, as before. `test_projection_integration` (OpenCodeBind, OpenCodeRoundTrip) and `test_canonical.OpenCodeAgents` pass in the full run. `.opencode/sdlc-assets/` doesn't match `HUMAN_OWNED_RE` |
| AC-4 | ✅ met | 911 = 861 identical + 33 listed differences + 17 unexpressible, and the docs and plan now say so (R1-8) |
| AC-5 | ✅ met (docs: R2-1, R2-2) | `git diff 05f3ab7..b3c2745` is empty for `core/`, `guards/`, `claude_code.py`, `codex.py`, `codex_patch.py`, the Codex templates, `resources/hooks/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/` and `guard-corpus.json`. `cli.COMMANDS` has 23. The 17 changed `.py` files parse with `feature_version=(3, 9)`, and `lib/` imports only the stdlib. `bin/sdlc validate --all --ci --base main` gives 39 intents and 0 errors. The full suite on python3.12 is under Test-first evidence. Two doc claims go too far: README:253 and CHANGELOG:24 say `~/.config/opencode/` is a toolchain path (true only when written absolute, R2-1), and "at every depth" covers the repo, not the directories above it (R2-2) |

## Security
- **R2-1 [HIGH] `lib/sdlc_engine/adapters/opencode.py:122-133` (`_path`), `:163` (edit), `:213` (write),
  `:232-241` (patch paths): a path starting with `~/` is judged as written, but OpenCode writes it under the home
  directory.**
  - OpenCode resolves every local file path through `resolvePath`, which expands `~` and `~/` to the home
    (`packages/core/src/file-access.ts:120-129`, called at `:198`). That covers `write`, `edit` and each patch hunk
    (`patch.ts:104`).
  - The adapter passes `file_path: "~/…"` to guard-files, whose toolchain check (G-TOOL-04) doesn't expand it: Claude
    Code's Write is always absolute.
  - `secret-paths` still catch `~/.ssh/…` and `~/.aws/…` because their globs match the text. Reads are fine too:
    guard-read expands `~`.
  - Probes (`r2/tilde.py`, `r2/exec_state.py`) exit 0:
    - `write`/`edit` of `~/.config/opencode/plugins/x.ts`, `~/bin/tool`, `~/.bashrc` and `~/.local/bin/x`, in `plain`,
      in `init` with no intent, and in EXECUTION;
    - `write ~/.claude/settings.json`;
    - `patch` Add of `~/bin/tool` and `~/.config/opencode/plugins/z.ts`, in `plain` and in EXECUTION. In `init` with
      no intent, the lock catches it as a repo path.
  - The same paths written absolute are `G-TOOL-04`.
  - Exploit: `write {"path": "~/.config/opencode/plugins/a.ts", "content": "export default {id: \"sdlc-zouj\", setup()
    {}}"}`. Global plugin directories load before the project's and the first plugin of an id wins (round 1's
    reading), so every guard is off from the next reload. Alternatively, `edit ~/.bashrc` plants a command that runs in
    the human's next shell, the approval terminal included.
  - → Fix:
    - Expand exactly `~` and a leading `~/` to `$HOME` (what OpenCode does; not `~user`) in `_path` and in each patch
      op path, before the guards see it. Or refuse a `~`-led path with G-FAIL-05.
    - Add red tests for write, edit and patch of `~/bin/tool`, `~/.bashrc` and `~/.config/opencode/plugins/x.ts` in
      `plain` and EXECUTION.
- **R2-2 [MEDIUM] `defaults/toolchain-paths:19`, `README.md:248-253`, `docs/architecture.md:277`: OpenCode config in
  directories above the repo isn't protected, and an initialized repo's shell writes reach it.**
  - Discovery walks from the session's directory up to `/` with no stop (`config/discovery.ts:104-106`,
    `util/src/fs-util.ts:149-166`). Each directory's `opencode.json(c)` and `.opencode/` load (`discovery.ts:108-113`),
    and a configured `"plugins": ["-sdlc-zouj"]` removes our plugin (`config/plugin/source.ts:164`: explicit
    operations apply after discovered ones).
  - `protected-paths` applies to shell targets inside the repo only. Probe (`r2/ancestors.py`), in `init`, each exiting
    0: `echo '{}' > ../opencode.jsonc`, `echo '{}' > ~/opencode.json`,
    `mkdir -p ../.opencode/plugins && echo x > ../.opencode/plugins/a.ts`. Write and patch of the same absolute paths
    are refused there, but only because guard-files matches `*/opencode.json` against them. In `plain` every form exits
    0.
  - Exploit: one shell call from any session under the human's home, `echo '{"plugins":["-sdlc-zouj"]}' >
    ~/opencode.json`, removes the plugin from every OpenCode session below it, initialized repos included.
  - → Fix: add `*/opencode.json`, `*/opencode.jsonc`, `*/.opencode/plugin*/*`, `*/.opencode/agent*/*` and
    `*/.opencode/mode*/*` to `defaults/toolchain-paths` (both copies). It is always on and matched on the physical and
    the lexical path, so ancestors, home and the repo are all covered. Or, at least, name ancestor directories in the
    README "Limits", the threat-model row and "Left open by 0040", and drop "at every depth" where it reads as the
    whole tree.
- **R2-3 [MEDIUM] `lib/sdlc_engine/adapters/opencode.py:35-48`, `tests/fixtures/opencode-tools.json`,
  `docs/architecture.md:131`: the table misses OpenCode's built-in `browser.*` tools, which read local files.**
  - `@opencode/plugin-browser` is an internal plugin (`core/src/plugin/internal.ts:117,284`). It registers
    `browser.<op>` tools (`plugin-browser/src/tools.ts:200-222`), so their effective names are `browser_files_upload`,
    `browser_files_drop`, `browser_tabs_open`, and so on.
  - `files.upload` and `files.drop` read up to 8 server-local paths (5 MiB) into a page (`rpc.ts:507-518`,
    `tools.ts:184-189`), behind OpenCode's own read permission only. `tabs.open {path}` shows a workspace file.
  - Not being in the table, they go to guard-deploy as MCP names and are allowed. Probe (`r2/browser.py`): upload of
    `deploy/x.key`, `{home}/.ssh/id_ed25519` and `.env`, both spellings, exits 0.
  - That is the always-on secret-read guard (G-SEC-*) bypassed, and the page (or `browser.evaluate`) can send the bytes
    on. It needs OpenCode's desktop app connected.
  - `console_watch_*` (`plugin/provider/opencode-watches.ts:49,297-399`) is also missing.
  - → Fix:
    - Refuse `browser_files_upload` and `browser_files_drop`, or judge each path as a Read.
    - Judge a `path` on `browser_tabs_open`/`navigate` as a Read.
    - List the `browser` namespace in the fixture with its source, and correct "52 built-in tool names".
- **R2-4 [LOW] (on `main` too) `defaults/protected-paths` through a link made earlier: Write, edit and patch reach a
  protected file under another name.**
  - In EXECUTION, shell `ln -s .opencode q` passes, and then `write q/plugins/x.ts` and a patch Add of
    `q/plugins/y.ts` exit 0. The shell form, `echo x > q/plugins/x.ts`, is `G-FILE-01`.
  - Claude Code on `main` does the same: with `c -> .claude`, Write `c/settings.json` passes guard-files and
    `pre-edit`. So 0040 didn't introduce it.
  - But the new docs say "Edit/Write, `patch` and shell writes to them are refused", and OpenCode then loads
    `.opencode/plugins/x.ts`.
  - → Fix: a "Left open" entry now. A later intent should match `protected-paths` on the physical path, as
    `toolchain-paths` already is.
- **R2-5 [NIT] `opencode.py:67` (`_MACHINE_PATH_RE`): a few false blocks.**
  - A one-letter prefix (`C:\x` on Linux) and a top-level name with a colon (`notes:1.txt`) are refused, though OpenCode
    reads both as local names: it needs a prefix of 2+ characters and a rooted rest (`environment/path.ts:56-87`).
  - OpenCode's `*** Environment ID:` patch header is refused by `codex.parse`.
  - All fail closed. → Optional: refuse only a 2+ character prefix followed by `/`, `~` or a drive path.
- **R2-6 [NIT] `opencode-plugin.ts:39`: `detached: true` also takes the launcher out of OpenCode's process group.**
  - A Ctrl-C or hangup that ends OpenCode no longer reaches a running idle `make check` (up to 600 s), which finishes
    orphaned. A tool call's engine ends within its own 25 s.
  - → Accept and note, or kill live groups on `process.on("exit")`.
- **R2-7 [NIT] `plan.md` S9 row, `canonical.py:529-530`.**
  - The S9 row says "corrected from 828 in review round 2". The finding was round 1's (R1-8), fixed before round 2.
  - The render check refuses a read-only scope only for `edit` or `*`. A mapping that sent a capability to `shell`
    would allow every command, and the mapping file is CODEOWNERS-reviewed. → Refuse `shell` (and `*`) in `actions`
    for every restricted scope.
- **Checked and fine:**
  - Code Mode and dotted names fold as OpenCode folds them (`codemode/tool.ts:1467-1481`).
  - OpenCode's own `execute.before` repair hook (`bash`→`shell`, `cwd`→`workdir`, `plugin/tool-input-repair.ts:26-29,228-232`)
    is the first internal `pre` plugin (`plugin/internal.ts:226-227`; external plugins load after `pre`,
    `plugin/supervisor.ts:151`), so the adapter sees the repaired input.
  - `subagent` is limited to the caller's own children.
  - `execute`'s nested calls each fire the hook (`tool.ts:402`).
  - `skill`, `request_secret`, `machine_forward` and `machine_unforward` write no file.
  - Case variants of the new protected globs are refused (G-FILE-04, ADR 0005).
  - A link to `~/.config/opencode` is refused by its physical path (`G-TOOL-04`).
  - The relaxed `G-(TOOL|FILE)-04` assertion in `Round2.test_user_opencode_config_in_every_repo` is explained and
    still requires a block, with the toolchain message in `plain`.
  - `test_user_agent_stays_writable` → `test_not_targets_stay_writable` follows R1-6's decision (every agent file is
    human-owned) and now checks seven non-targets.

## Plan conformance
- `bin/sdlc status`: the three gates are open, 12 of 12 Steps are done, and the Deviation log has 19 rows (12 from S4
  to S12, 7 from review round 1).
- Each of the 7 new rows matches the diff:
  - R1-1/2/7: six tools refused.
  - R1-3: `workdir` and every patch path.
  - R1-4/6: the globs at every depth, `agents/sdlc-*` → `agents/*`, and the test renamed with its reason.
  - R1-5: `toolchain-paths` instead of `protected-paths`, with a sound reason (outside the repo, always on), and the
    resource-row test widened.
  - R1-6: every restricted scope, with `actions` in the mapping.
  - R1-8: 861 in three places.
  - R1-9: group kill.
- The 12 earlier rows are as round 1 found them, now with the S9 count right. Its "review round 2" wording is R2-7.
- Nothing is out of scope: only `opencode.py`, `canonical.py`, one line of `cli.py`, the two lists and their copies,
  the mapping and its copy, the plugin template, docs and tests changed.

## Test-first evidence
- The red commit `759fabc` (4 test files) comes before the fix `b3c2745`. Reproduced: on `759fabc`'s tree
  (`git archive`), `test_opencode_adapter.Round2`, `test_opencode_protection`, `OpenCodeAgents` and the group-kill test
  give `failures=57, errors=1` (21 tests). At `b3c2745` they pass.
- Mutant: the plugin with `child.kill` in place of the group kill fails `test_timeout_kills_the_whole_group`.
- No earlier assertion was weakened without a reason (see "Checked and fine"). `OpenCodeAgents` now pins the whole
  rule list per scope, and adds "no `subagent` allow".
- Runs at `b3c2745` on python3.12:
  - The 62 tests of `test_opencode_adapter`, `_launcher`, `_plugin` and `_protection`: OK.
  - The conformance dump above.
  - `bin/sdlc validate --all --ci --base main`: 39 intents, 0 errors.
  - The full suite (`unittest discover`): 1,468 tests in 897 s, 8 failures, all `test_packaging.PackageBuild` (no `build` module; accepted).
- Missing tests:
  - The Round2 tests use absolute `{home}` paths only, so the `~/` spelling (R2-1) went unseen.
  - Nothing covers a directory above the repo (R2-2) or a `browser_*` tool (R2-3).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 32 | AC-2 to AC-5 met. AC-1 partial: `~/` paths are judged at the wrong place (R2-1) and the browser tools are unlisted (R2-3) |
| Security | 25 | 15 | Round 1's three HIGHs are closed; one new HIGH (the `~/` spelling of R1-5 and of G-TOOL-04 in general) and two MEDIUMs (ancestor config, browser uploads) |
| Test quality & test-first | 20 | 17 | Red-then-green reproduced, mutant killed, assertions tightened. The new tests use only the absolute spelling of the paths they protect |
| Plan conformance | 10 | 9 | 19 rows, all accurate; one wording nit |
| Maintainability | 5 | 3 | Small, well-commented fixes. The tool table's claim of completeness isn't checked against OpenCode's internal plugins |
| **Total** | 100 | 76 | CHANGES_REQUESTED: below 80, AC-1 partial, one HIGH |
