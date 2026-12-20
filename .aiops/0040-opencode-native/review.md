---
id: 0040
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 30a1c882494ae9228b47d93bd534e0681bfdb695
score: 75/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 3)
created: 2026-12-20
---

# Review: Full native support for OpenCode (plugin bridge, agents, docs) (round 3)

## Summary
Round 3 reviews `30a1c88` against `main` (`05f3ab7`), and `ac1b16d..30a1c88` in detail: `21bab8f` (red tests) and
`30a1c88` (fixes), 14 files, +440/−33. I checked each fix against OpenCode v2.6.6's source (`bd15a6c2`) and tried to
bypass it through the real adapter, using `tests/guard_corpus.Fixture` and `run_opencode`. The probes are in
`/tmp/claude-1000/s/165273592053/scratchpad/r3/`. This record also folds in, after re-running them, the two probes of
an uncommitted round-3 draft found in the working tree (`~//bin/tool` and the browser `url`/encoded forms).

What round 3 confirms closed: R2-2 for file writes, R2-4, R2-5, R2-6 and R2-7. The boundaries are clean. The
red-then-green sequence is reproduced.

What stays open:
- **R3-1 [HIGH].** The adapter still resolves some paths differently from OpenCode. It and the guards expand `~user`,
  which OpenCode reads as a relative name; Python's `join` drops the home for `~//x`; and the `workdir` is
  `realpath`ed before `..` is folded. With no setup, `write ~root/../.aiops/config/protected-paths`,
  `write ~root/../src/app.py` with no active intent, `write ~//bin/tool`, and a shell `rm -rf .aiops` with
  `workdir: "~root/.."` are all allowed.
- **R3-2 [MEDIUM].** R2-2's globs cover files inside the six folders, not the `.opencode/` directory itself, so
  `mv <dir> ../.opencode` or `ln -s <dir> ~/.opencode` plants a plugin above the repo.
- Smaller findings: the browser's `url`/`file:` forms skip the read check (R3-3), `browser_fill_form` is missing and
  docs overclaim (R3-4), and a few NITs.

**Verdict: CHANGES_REQUESTED, 75/100.** There is no BLOCKER, but R3-1 is HIGH and leaves AC-1 unmet.

## Round 2 findings
| Finding | Status | Evidence |
|---|---|---|
| R2-1 [HIGH] `~` paths | ⚠️ partly closed (R3-1) | `opencode.py:95-102` (`_home`), `:105-111` (`_local`), `:114-129` (`_patch_text`). Each of these is refused in `plain` and `init`: `write`/`edit`/patch Add of `~/.bashrc`, `~/.config/opencode/plugins/x.ts`, `~/bin/tool` and `~/.local/bin/x`; patch Delete of `~/.bashrc`; `read ~/.ssh/id_ed25519`; and browser `tabs_open {path: "~/.ssh/…"}`. Bare `~` and `~/` expand as `file-access.ts:120-129` does (`Global.Path.home` = `os.homedir()`, which is `$HOME` as in Python). **Not closed:** `~//bin/tool` exits 0, where `~/bin/tool` is G-TOOL-04: `os.path.join(home, "/bin/tool")` is `/bin/tool`, but Node's `path.join` keeps the home. `~user` stays as given, but the guards then expand it (`guards/paths.py:48`, `Path.expanduser`), and so does the shell `workdir` (`opencode.py:262`). See R3-1 |
| R2-2 [MEDIUM] config above the repo | ⚠️ closed for files, open for whole directories (R3-2) | `defaults/toolchain-paths:20-27` and the packaged copy are byte-identical (`cmp`). Every pattern has at most two `*`. Each of these is G-TOOL-04 in `plain` and `init`, for both OpenCode and Claude Code's chain: shell, `write` and `patch` of `../opencode.json(c)`, `~/opencode.json`, `../.opencode/{plugins,agents,…}/x`, and `mv`/`cp -r <dir> ../.opencode/plugins`. **Not covered:** `mv <dir> ../.opencode`, `mv <dir> ~/.opencode`, `ln -s <dir> ~/.opencode`, and `mv <dir>/plugins ../.opencode/` all exit 0 (R3-2). Side effects, besides the documented one (a plain repo's own `opencode.json`): because `*` crosses `/`, the list refuses shell writes to an `opencode.json` in **any** directory outside the repo (`/tmp/opencode.json`, a sibling project), and shell writes to nested in-repo ones (`cp x sub/opencode.json`) in a plain repo. Claude Code sessions get the same refusal. `rm -rf sub`, `rm -rf node_modules` and `npm install` in a plain repo are not affected (R3-4) |
| R2-3 [MEDIUM] browser tools | ⚠️ partly closed (R3-3, R3-4) | `opencode.py:48-59`, `:78-79`, `:287-291`. Names fold as OpenCode's `effectiveName` folds them (`tool/runtime.ts:403-408`: namespace `browser.tabs` + `open` → `browser_tabs_open`). `browser_files_upload`/`_drop` (both spellings) are refused, and a `path` on `tabs_open`/`navigate` is judged as a Read (`.env` → G-SEC-06). **Gaps:** the `url` form (`file://<root>/.env`, `file:.env`, `workspace://…`) and a percent-encoded `path` (`file://<root>/%2eenv.report.html`) exit 0, though `tools.ts:325-335` routes a `file:`/`workspace:` url as a path (R3-3). `rpc.ts` `Operations` has **44** operations: `fill_form` (`rpc.ts:400`) is missing from the table and fixture, so the total is 100, not 99 (R3-4). `files_get`, `screenshot`, `trace_stop`, `cpu_stop` and `heap_snapshot` save to `exportRoot(session)`, which OpenCode picks (`tools.ts:192-194`). `navigate {url: "file:///…"}` is the R3-3 route; any other scheme is refused by OpenCode (`tools.ts:348`) |
| R2-4 [LOW] link to `.opencode` | ✅ closed (documented) | `docs/architecture.md:723-725`, under "Left open by 0040", with Claude Code's `.claude` parity |
| R2-5 [NIT] machine paths | ✅ closed | `opencode.py:84-92` mirrors `MACHINE_LIKE_PREFIX`/`ROOTED_REST` and `splitColon` (`environment/path.ts:57-90`). `local:/x`, `GPU:/w`, `gpu:~/p`, `win:C:\x`, `wrk_1:/w`, `gpu:\x` and `x.y:/z` are refused. `C:\x`, `notes:1.txt`, `local:rel`, `a:/x`, `ab://x`, `1gpu:/x` and `-a:/x` are not (`local:rel` is refused by OpenCode itself, `NotAbsolute`). The `*** Environment ID:` line is dropped only at `begin + 1`, with CRLF too, as `patch.ts:63-69` drops it. A workspace id longer than 63 characters isn't recognised (`wrk_` ids are unbounded, `schema/src/workspace-id.ts:5`); real ids are short, so this is a NIT under R3-5 |
| R2-6 [NIT] idle process group | ✅ closed | `opencode-plugin.ts:37-49` (118 lines): `detached: event !== "idle"`. The timeout kills the group only when detached, else `child.kill`. `test_opencode_plugin` passes (node), including `test_timeout_kills_the_whole_group`. The idle case is pinned by text only (R3-5). On an idle timeout, only `/bin/sh` is killed and `make check` finishes orphaned, which is acceptable for a warning-only hook |
| R2-7 [NIT] S9 wording, render check | ✅ closed | The S9 row reads "after review round 1, R1-8". `canonical.py:531-533` refuses `shell` and `*` for every restricted scope, and `test_canonical.OpenCodeAgents.test_restricted_never_allows_shell_or_everything` covers all four scopes × two actions. The check is a deny list (an action such as `bash` or `subagent` mapped to a capability isn't refused). The mapping is CODEOWNERS-reviewed, and deny-first still holds: NIT under R3-5 |

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ❌ not met | `test_opencode_adapter` (incl. `Round2`, `Round3`) passes. But R-4/R-6 require every route to be judged where OpenCode acts, or refused, and R3-1 shows file paths and the shell `workdir` judged at another place than OpenCode's (`~root/..`, `~//`, `link/..` in `workdir`). R3-3 is a smaller case of the same class |
| AC-2 | ✅ met | `test_opencode_plugin` (node) passes, with the idle group change. Idle only warns; `OPENCODE=1` refusals unchanged |
| AC-3 | ✅ met | `test_canonical.OpenCodeAgents` (incl. the new shell/`*` refusal), `test_projections` and `test_projection_integration` OpenCode cases pass. Deny-first agents unchanged |
| AC-4 | ✅ met | 911 = 861 identical + 33 listed differences (all blocks) + 17 unexpressible; this round doesn't touch the corpus or the replay |
| AC-5 | ✅ met (docs: R3-4) | `git diff 05f3ab7..30a1c88` is empty for `lib/sdlc_engine/core/`, `guards/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py`, the Codex templates, `.claude-plugin/`, `hooks/`, `skills/`, `agents/` and `tests/fixtures/guard-corpus.json`. There are 23 CLI commands. Every changed `.py` parses with `ast.parse(feature_version=(3, 9))`. `adapters/opencode.py` imports only the stdlib and the package. Doc accuracy: see R3-4 |

## Security
- **R3-1 [HIGH] `lib/sdlc_engine/adapters/opencode.py:95-102` (`_home`), `:262` (`workdir`), `:226` (edit read);
  with `lib/sdlc_engine/guards/paths.py:48` (`_rel`, unchanged): paths resolved differently from OpenCode, so the
  gates are judged on another file than the one OpenCode writes.**
  - OpenCode resolves a file path and the shell `workdir` with `resolvePath` (`file-access.ts:120-129`). That expands
    only `~` and `~/` (with `path.join`, which keeps the home for `~//x`), then applies `path.resolve`, which is
    lexical. The shell spawns at that lexical `target.absolute` (`tool/plugin/shell.ts:489`).
  - (a) `~user`: `_home` keeps `~root/…` as given, as the docs say, but `guards/paths.py:48` and guard-files call
    `expanduser`, which reads it as `/root/…`. OpenCode reads it as `<cwd>/~root/…`. Probes (`r3/tuser2.py`, `init`, no
    active intent), each exiting 0 while the plain spelling is refused:
    - `write ~root/../src/app.py` (G-LOCK-01 bypassed);
    - `write ~root/../.aiops/0001-x/intent.md` with a changed `id` (G-ART-03);
    - `write ~root/../.aiops/config/protected-paths` (G-FILE-04);
    - `write ~root/../legacy/a.py` (a project protected glob);
    - `./~root/../src/app.py` too, because `Path` drops the `./`.
    - `~nobody/..` works the same way, so any account name will do.
  - (b) `workdir`: `os.path.expanduser(workdir)` at `:262` re-expands `~root`. Shell
    `{"command": "rm -rf .aiops", "workdir": "~root/.."}` exits 0 in `init` and is judged at `/`, where OpenCode runs
    it at the repo root (G-ART-05 bypassed; `r3/workdir.py`). `realpath` before folding `..` gives the same result
    through any directory link: `workdir: "homebin/.."` (the fixture's link to `~/bin`) with `rm -rf .aiops` or
    `echo x > src/app.py` exits 0.
  - (c) `~//bin/tool`: `os.path.join(home, "/bin/tool")` is `/bin/tool`, so `write ~//bin/tool` exits 0 where
    `~/bin/tool` is G-TOOL-04 (`~//.bashrc` is caught only because `*/.bashrc` also matches `/.bashrc`).
  - Exploit: an OpenCode session in any initialized repo writes the human-owned
    `~root/../.aiops/config/protected-paths` (empty), or deletes `.aiops/` with `workdir: "~root/.."`. In every repo,
    it writes `~//bin/tool` (a PATH program the human's approval terminal runs). None of this needs a setup step.
    CI's audit still catches a forged gate, but the local guards are off for these forms.
  - → Fix:
    - In `_home`, join with `home + "/" + path[2:].lstrip("/")` (or `posixpath.normpath`).
    - Turn every other `~`-led path into `os.path.join(cwd, path)` before any guard sees it, so no `expanduser`
      reads it.
    - For `workdir`, use `os.path.realpath(os.path.normpath(os.path.join(cwd, _local(workdir))))`, with no
      `expanduser`.
    - In `_judge_edit`, read `os.path.join(cwd, path)` after the same rewrite.
    - Add red tests for `~root/../src/app.py` (write, edit, patch), `~//bin/tool`, and `workdir` `~root/..` and
      `<link>/..`.
- **R3-2 [MEDIUM] `defaults/toolchain-paths:22-27` (and the packaged copy): a whole `.opencode/` directory (or its
  `plugins/` folder moved into an existing one) placed above the repo isn't refused.**
  - The globs match `*/.opencode/plugins/*` and, through `_toolchain_path`'s `real + "/x"` probe
    (`guards/paths.py:212-223`), the `plugins` directory itself. They don't match `.opencode` itself.
    `_holds_toolchain` (`:62-73`) lists only home's fixed directories.
  - Probes (`r3/dirmv.py`), each exiting 0 in `plain` and `init`: `mv {outside}/evil ../.opencode`,
    `ln -s {outside}/evil ../.opencode`, `mv {outside}/evil/plugins ../.opencode/`,
    `cp -r {outside}/evil/plugins ../.opencode/`, and
    `mkdir -p /x/s/plugins && echo … > /x/s/plugins/p.ts && mv /x/s ~/.opencode`.
  - OpenCode reads `.opencode/` in every directory from the session's up to `/`, home included
    (`config/discovery.ts:104-113`), so the plugin loads on the next start and can switch the guard off. That is
    R2-2's exploit in a two-step spelling.
  - → Fix: refuse a write, move, copy or link whose target is a `.opencode` directory outside the repo. For example,
    add `*/.opencode` to `toolchain-paths` (two stars at most), or probe `real + "/plugins/x"` and the other five
    folders in `_toolchain_path`, which is outside 0040's boundary. Otherwise, name it under "Left open by 0040".
- **R3-3 [LOW] `opencode.py:287-291`: the browser's `url` and encoded forms of a local file skip the read check.**
  - `normalizeAction` (`plugin-browser/src/tools.ts:325-335`) routes a `url` starting with `file:` or `workspace:` as
    the path, and `files.ts` decodes file URLs.
  - `tabs_open`/`navigate` with `{"url": "file://<root>/.env"}`, `{"url": "file:.env"}`,
    `{"url": "workspace://ses_1/.env"}` or `{"path": "file://<root>/%2eenv.report.html"}` exit 0, where
    `{"path": ".env"}` is G-SEC-06.
  - The file is shown to the person (OpenCode limits it to the workspace and asks for its own read permission).
    For an HTML file, the agent can then read the page (`snapshot`, `evaluate`).
  - → Fix: judge `url` too when it has a `file:`/`workspace:` scheme or a local form. Refuse a `file:` URL or `path`
    holding `%`, or decode it as OpenCode does. Add tests.
- **R3-4 [LOW] docs and table accuracy (`tests/fixtures/opencode-tools.json`, `opencode.py:48-59`,
  `docs/architecture.md:131,718-728`, `README.md:256-258`, `CHANGELOG.md`, plan's R2-1/R2-2/R2-3 rows).**
  - The table misses `browser_fill_form`. It is harmless and allowed through guard-deploy, but the claim reads "99
    built-in tool names … the browser plugin's 43", where `Operations` has 44. `ToolTable` doesn't compare against
    `rpc.ts`.
  - "`~user/…` isn't expanded … it is a relative name" (`architecture.md:728`) is true of the adapter only: the
    guards expand it (R3-1).
  - "in any directory above the repo" understates the toolchain refusal. It applies to an `opencode.json` and the six
    folders in **every** directory outside the repo, in Claude Code sessions too. In a plain repo, shell writes to
    nested in-repo `opencode.json` files are refused as well. The documented side effect names only the repo's own
    file.
  - → Fix: add `fill_form` (100 names) and say so in the docs and the R2-3 row. Correct the `~user` sentence (or make
    it true by R3-1's fix). Word the toolchain side effect as "any directory outside the repo; shell writes to any
    `opencode.json` in a plain repo; Claude Code sessions too".
- **R3-5 [NIT]**
  - `_PATCH_PATH_RE` (`opencode.py:87`) also matches an Update hunk's context line that reads
    ` *** Add File: ~/x` and rewrites it (`~` expanded, or "another machine"). The judged hunk then differs from
    OpenCode's, which fails closed (no match) except in a contrived file that holds the rewritten line elsewhere.
    Rewrite only header lines at hunk boundaries (column 0, as `codex.parse` requires).
  - A heredoc-wrapped patch (OpenCode's `stripHeredoc`, `patch.ts:384`) or a header with leading whitespace is
    refused by `codex.parse`: a false block.
  - R2-6's idle group is pinned by text, not by a run.
  - The render check is a deny list (`shell`, `*`).
  - Workspace ids over 63 characters (R2-5 row).
- **R3-6 [LOW] (on `main` too) a Write through a directory link and `..`.** `write homebin/../src/app.py` exits 0 in
  `init` (G-LOCK-01 missed), and so does Claude Code's Write of `<root>/homebin/../src/app.py` on the same fixture.
  The guards resolve physically, while the harness writes the lexical path. No change in 0040 caused it. → Name it
  under "Left open by 0040" with its `main` parity. A later intent should judge the lexical form as well as the
  physical one.
- **Checked and fine:**
  - `Global.Path.home` is `os.homedir()` (`util/src/global.ts:16-17`), the same as Python's `$HOME`, and the guards
    also read the account's home.
  - Browser names fold through `effectiveName`. An MCP server named `browser` lands in the same rows.
  - `files_upload`'s `paths` are the only local paths the plugin reads (`tools.ts:180-189`).
  - `toolchain-paths` stays usable (no G-FAIL-06).
  - The `*** Environment ID:` drop matches OpenCode at index `begin + 1` only.
  - The `ToolTable` source-prefix widening is needed and keeps the class check and the set equality.
  - The relaxed `G-(TOOL|FILE)-04` and the `~/.zshrc` Add targets are logged (last Deviation row) and still require
    a block.
  - In `init`, Write of `.aiops/0001-x/intent.md` without a front-matter change isn't refused, the same as on `main`.

## Plan conformance
- `bin/sdlc status`: gates open, 12/12 Steps, 27 Deviation-log rows (12 from S4 to S12, 7 from round 1, 8 from
  round 2).
- The round-2 rows match the diff:
  - R2-2: six spelled-out folder lines instead of the requested three-star globs, with the G-FAIL-06 reason.
  - R2-4: documentation only.
  - R2-5, R2-6 and R2-7: as described.
  - The red-test fix row: as described.
- Rows to qualify after the fixes:
  - R2-1 ("`~user` stays as given"): true, but the guards expand it (R3-1).
  - R2-3 ("43 operations", "99 names"): it is 44 and 100 (R3-4).
  - R2-2's side effect is wider than the repo's own `opencode.json` (R3-4).
  - The R1-9 row's "detached" and "115 lines" are superseded for idle by R2-6 (now 118 lines). That is a history
    row, which is fine.
- Nothing out of scope: only `adapters/opencode.py`, `canonical.py`, the two toolchain lists, the plugin template,
  docs, the fixture and tests changed in this round.

## Test-first evidence
- Red commit `21bab8f` (4 test files) precedes the fix `30a1c88`. I reproduced it: on `21bab8f`'s tree
  (`git archive`), `test_opencode_adapter.Round3`, `test_opencode_protection`, the new `OpenCodeAgents` test and
  `test_opencode_plugin` give `FAILED (failures=54)` in 25 tests, as the implementer reported. At `30a1c88` they
  pass.
- At `30a1c88` on python3.12, `test_opencode_adapter`, `test_opencode_plugin`, `test_opencode_protection`,
  `test_canonical` and `test_projections` ran 210 tests, OK.
- I didn't repeat the full suite (the implementer's claim: 1,474 tests, only the 8 accepted `PackageBuild`
  failures). `bin/sdlc validate 0040` is run on this record.
- Missing tests:
  - `~user`, `~//` and `<link>/..` in file paths and `workdir` (R3-1).
  - Whole-directory `.opencode` placement (R3-2).
  - The browser `url`/encoded forms (R3-3).
  - A table check against `rpc.ts` `Operations` (R3-4).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | AC-2 to AC-5 met. AC-1 not met: paths and `workdir` judged at another place than OpenCode's (R3-1), browser `url` (R3-3) |
| Security | 25 | 14 | R2-5/6/7 closed and R2-2 closed for files. One HIGH (R3-1: `~root/..`, `~//`, `workdir`), one MEDIUM (R3-2), two LOWs |
| Test quality & test-first | 20 | 17 | Red (54 failures) then green, reproduced. The new tests cover only the canonical spellings |
| Plan conformance | 10 | 9 | 27 rows, accurate but for the counts and claims in R3-4 |
| Maintainability | 5 | 4 | Small, well-commented fixes. Path resolution is still spread over `_home`, `expanduser` and `realpath` |
| **Total** | 100 | 75 | CHANGES_REQUESTED: below 80, AC-1 not met, one HIGH |
