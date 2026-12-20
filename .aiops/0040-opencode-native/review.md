---
id: 0040
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 698250da842751eb993183deec921b1e03a9d13f
score: 78/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 4)
created: 2026-12-20
---

# Review: Full native support for OpenCode (plugin bridge, agents, docs) (round 4)

## Summary
Round 4 reviews `698250d` against `main` (`05f3ab7`), and `c2c79b8..698250d` in detail: `438a274` (red tests) and
`698250d` (fixes), 11 files, +228/−55. I checked each fix against OpenCode v2.6.6's source (`bd15a6c2`, re-fetched:
`file-access.ts:120-129`, `tool/plugin/shell.ts:440-492`, `plugin-browser/src/{tools.ts,files.ts,rpc.ts,preview-path.ts}`)
and tried to bypass it through the real adapter (`tests/guard_corpus.Fixture`, `run_opencode`, `run_claude`,
`run_codex`). The probes are in `/tmp/claude-1000/s/165273592053/scratchpad/r4/` (round 3's were gone).

What round 4 confirms closed: R3-2, R3-4 (table), R3-5 and R3-6's parity claim; R3-1 for the spellings its tests
name (`~//bin/tool`, `~root/..`, `workdir` folded before links); R3-3 for every spelling but backslashes. Boundaries
are clean, the red-then-green sequence is reproduced (26 red, 216 green in the five OpenCode-related modules).

What stays open:
- **R4-1 [HIGH].** R3-1's `~user` route still works when the path doesn't *start* with `~`: `_home` tests the raw
  text, but `pathlib` drops a leading `./`, so `./~root/../.aiops/config/protected-paths` and `./~root/../src/app.py`
  reach the guards as `~root/…`, which they expand to `/root/…`. Both writes exit 0 in an initialized repo. Round 3's
  record named this exact spelling.
- **R4-2 [MEDIUM].** A shell `workdir` outside the session repo turns the gates off for that call: the gate guard finds
  the project from the payload's cwd. `rm -rf <root>/.aiops` with `workdir: "~"` exits 0. Same in the Codex adapter on
  `main`; not documented.
- R4-3 [LOW] backslash spellings of a browser path; R4-4 [LOW] doc/plan wording (R3-6 inverted, R3-1 overclaimed);
  R4-5 [NIT].

**Verdict: CHANGES_REQUESTED, 78/100.** No BLOCKER, but R4-1 is HIGH (a one-call write of a human-owned file and of
locked code) and leaves AC-1 unmet.

## Round 3 findings
| Finding | Status | Evidence |
|---|---|---|
| R3-1 [HIGH] paths not placed as OpenCode places them | ⚠️ partly closed (R4-1) | `opencode.py:97-108` (`_home`), `:311-314` (`workdir`). `~//bin/tool`, `~///.zshrc`, `~/./bin/tool`, `~root/../../home/bin/tool` → G-TOOL-04 in `plain` and `init`; `~root/../src/app.py` (write, edit, patch Add and Move to) → G-LOCK-01 in `init`; `~/../repo/src/app.py` → G-LOCK-01; `~\x` is a relative name (G-LOCK-01 at the root, as OpenCode places it). `workdir` `~root/..`, `homebin/..`, `~root/../src/..`, `./~root/..`, `src/../~root/..`, `<root>/homebin/..` with `rm -rf .aiops` → G-ART-05; `workdir` `~//bin` and `homebin` with `echo x > tool` → G-TOOL-04. `normpath` then `realpath` matches node's `path.resolve` then the kernel's chdir (checked `//etc`, `/a/b/../../../x`, `/r/~x/..`). Reads are safe in every spelling (`read`/`grep` of `./~root/../.env`, `…/secrets/x`, `…/id.pem` → G-SEC-06). **Not closed:** `write ./~root/../src/app.py` and `write ./~root/../.aiops/config/protected-paths` exit 0 in `init` (`.//~nobody/…`, `././~x/…` the same); see R4-1 |
| R3-2 [MEDIUM] whole `.opencode` folder above the repo | ✅ closed | `defaults/toolchain-paths:22-23` = packaged copy (`test_both_copies`), two `*` at most. G-TOOL-04 (or G-SEC-03 / G-FILE-05 first) in `plain` and `init`: `mv ../outside/.opencode ~/`, `mv … ..`, `mv -t ~ …`, `cp -r … ~`, `cp -rT d ~/.opencode`, `rsync -a … ~/`, `rsync -a d/ ~/.opencode/`, `tar -xf a.tar -C ..` / `-C ~` (member `.opencode/plugins/p.ts`), `install -D x ../.opencode/plugins/p.ts`, `ln -s … ~`, `ln -s … ..`, `cd .. && mv outside/d .opencode`, `mkdir ~/.opencode`; `write ../.opencode`, `write ~/.opencode/plugins/p.ts`, patch Add `../.opencode/plugins/p.ts`. Side effects match the docs (`README.md:256-261`, `architecture.md:718-724`): in `plain`, shell writes into the repo's own `.opencode/` and to `sub/opencode.json` are G-TOOL-04 (Claude Code's guard-bash too), an Edit/Write there passes; in `init` the repo's own `.opencode/` is judged by the gates only (`commands.py:884-886`), not the toolchain list. Also refused: `rm -rf ../outside/.opencode` (a delete is a shell write: covered by "a shell write … into a `.opencode/` folder"). `git clone`, `cp -r` and writes elsewhere outside the repo pass |
| R3-3 [LOW] browser `url` and encoded forms | ⚠️ closed but for backslashes (R4-3) | `opencode.py:138-181`. G-SEC-06 (or G-FAIL-05) for `file://<root>/.env`, `file:.env`, `FILE:.env`, ` file:.env `, `file:///./<root>/.env`, `file://localhost<root>/.env`, `file:<root>/.env?q=1`, `#x`, `.e%6ev`, `.env%3A12`, `%2eenv`, `.env:12`, `.env#L3`, `workspace://ses_1/.env`, `?x`, `#frag`, `WORKSPACE://SES_1/.env`, `file:~/.ssh/…`, `file://<home>/.ssh/…`; `workspace://` and `workspace:ses_1/.env` refused. Web URLs pass (`https://example.com`, `example.com/.env`, `https://…/file:.env`). `%252eenv` passes, correctly (node decodes once: the literal `%2eenv`). **Not closed:** `.\.env`, `src\..\.env`, `file://<root>/src%5C..%5C.env` (R4-3) |
| R3-4 [LOW] `fill_form`, docs | ✅ closed for the table; docs see R4-4 | `rpc.ts:292-666` `Operations` has 44 `operation(…)` names; the table's 44 `browser_*` keys equal them exactly, and `TOOL_CLASSES` equals the fixture's 100 keys (74 allowed, 16 refused, 10 judged). `architecture.md:131` says 100 / 44. The `opencode.json` side effect is now worded fully (R3-2 row). The `~user` sentence (`architecture.md:730-732`, `README.md:238-239`, `CHANGELOG.md:16`) is true for `~name/…` but not for `./~name/…` (R4-1) |
| R3-5 [NIT] | ✅ closed | `_MACHINE_PREFIX_RE` (`opencode.py:87`) accepts `wrk_` + any length (`test_workspace_ids_of_any_length`, 80 chars). `test_idle_stays_in_opencode_group` runs the plugin under node with a stub that prints its and its parent's process group: equal for `idle`, different for `tool`; it passes. The three left-as-is items (header-like context lines, heredoc/indented patches, the render deny list) are logged in the R3-5 row, all fail closed |
| R3-6 [LOW] directory link + `..` | ✅ closed (documented), wording see R4-4 | `architecture.md:733-735`. Parity is true: Claude Code's chain (`run_claude`, working-tree hooks, unchanged from `main`) allows `Write <root>/homebin/../src/app.py` in `init` (exit 0) and blocks `<root>/src/app.py` (exit 2) |

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ❌ not met | `test_opencode_adapter` (incl. `Round2`–`Round4`) passes. R-4/R-6 require each route judged where OpenCode acts or refused; R4-1 shows a write judged at `/root/…` that OpenCode makes at `<cwd>/…`, and R4-2 a shell call judged with the gates off that OpenCode runs against the repo. R4-3 is a smaller case of the same class |
| AC-2 | ✅ met | `test_opencode_plugin` passes (node), now with a real idle process-group run. Idle only warns; `OPENCODE=1` refusals unchanged |
| AC-3 | ✅ met | `test_canonical`, `test_projections` OpenCode cases pass; no change this round |
| AC-4 | ✅ met | 911 = 861 identical + 33 listed differences + 17 unexpressible; corpus and replay untouched (`git diff 05f3ab7..698250d -- tests/fixtures/guard-corpus.json` empty) |
| AC-5 | ✅ met (docs: R4-4) | `git diff 05f3ab7..698250d` is empty for `lib/sdlc_engine/core/`, `guards/`, `adapters/claude_code.py`, `codex.py`, `codex_patch.py`, the Codex templates, `.claude-plugin/`, `hooks/`, `skills/`, `agents/` and `guard-corpus.json`. 23 CLI commands (`cli.py` untouched this round). Every changed `.py` parses with `ast.parse(feature_version=(3, 9))`; `lib/` imports only the stdlib and the package (`urllib.parse` new, stdlib). Importing `adapters.opencode` under `python3.12 -I` doesn't load `typing` |

## Security
- **R4-1 [HIGH] `lib/sdlc_engine/adapters/opencode.py:97-108` (`_home`), with `guards/paths.py:48` (`_rel`,
  unchanged) and the core's lexical path: a relative path that `pathlib` reduces to a leading `~name` is still
  expanded by the guards.**
  - `_home` rewrites only text that starts with `~`. `./~root/../x`, `.//~nobody/../x` and `././~x/../x` are passed
    raw; `Path("./~root/../src/app.py")` is `~root/../src/app.py`, and `.expanduser()` makes it `/root/../src/app.py`
    = `/src/app.py`. OpenCode's `resolvePath` (`file-access.ts:120-129`) expands only `~` and `~/`, so it writes
    `<cwd>/src/app.py`.
  - Probes (`r4/p1.py`, `init`, no active intent), each exit 0 while the plain spelling is refused:
    `write ./~root/../src/app.py` (G-LOCK-01 missed), `write ./~root/../.aiops/config/protected-paths` (G-FILE-04
    missed). `~root`, `~nobody`, `~daemon` exist on every Linux system; an unknown name fails closed (G-FAIL-01).
    Toolchain and secret checks still hold (they also judge the lexical form; `./~root/../../home/bin/tool` →
    G-TOOL-04), so this is the gates' route. A patch's paths and `edit` are safe in practice (the patch reader
    normalises; `edit` reads the file at `<cwd>/~root/…`, which fails closed unless a `~root` directory exists).
  - Exploit: in any initialized repo, an OpenCode session empties the human-owned
    `.aiops/config/protected-paths` or writes locked code with one `write` call. Round 3's R3-1 text named this
    spelling ("`./~root/../src/app.py` too, because `Path` drops the `./`"); the Round4 tests cover only `~root/..`.
  - → Fix: hand the guards an absolute, lexically folded path for every local path, as OpenCode does:
    `os.path.normpath(os.path.join(cwd, expanded))` where `expanded` is `home` for `~`, `home + "/" + rest` for `~/…`,
    else the path itself. Nothing then starts with `~`, and R3-6's `homebin/..` is judged where OpenCode writes,
    too. Add red tests for `./~root/../…`, `.//~nobody/../…` (write, edit, patch, read, grep, glob).
- **R4-2 [MEDIUM] `opencode.py:311-315` (shell `workdir`), with `guards/bash.py:196` (`project_root(cwd)`): a
  `workdir` outside the session repo turns the SDLC gates off for that call.**
  - The gate guard finds the project from the payload's cwd; the adapter sets that to the resolved `workdir`. Outside
    the repo there is no `.aiops/`, so only the safety checks run.
  - Probes (`r4/p2.py`, `r4/p3.py`, `init`): `{"command": "rm -rf <root>/.aiops", "workdir": "~"}`,
    `{"command": "rm -rf ../repo/.aiops", "workdir": "~/x/.."}`, `"workdir": "<root>/.."` with `rm -rf repo/.aiops`,
    and `echo x > <root>/.aiops/config/protected-paths` or `> <root>/src/app.py` with `workdir: "<home>"` all exit 0.
    The same command with `cd <home> && …` is G-ART-05 (the guard tracks `cd`).
  - Parity: the Codex adapter on `main` does the same with its `workdir` (`codex.py:313-316`; `r4/p7.py` exit 0),
    and Claude Code's chain allows it when its payload `cwd` is outside the repo. OpenCode makes it a single
    parameter on any call. It is not listed under "Left open by 0040" (or 0039).
  - → Fix: when the session repo (the payload's `cwd`) is initialized, refuse a `workdir` that resolves outside it
    (G-FAIL-05: "run the command from the repo; use absolute paths"), or judge the gate with the session root. At
    least, document it under "Left open by 0040" with its Codex/Claude parity.
- **R4-3 [LOW] `opencode.py:173-181` (`_browser_names`): backslashes in a browser path.** The plugin's `localPath`
  (`plugin-browser/src/files.ts:100`) turns every `\` into `/` on every platform, then resolves. `tabs_open` with
  `{"path": ".\\.env"}`, `{"path": "src\\..\\.env"}`, `{"url": "file://<root>/src%5C..%5C.env"}` or
  `{"path": "file://<root>/src\\..\\.env"}` exits 0 (`r4/p4.py`); OpenCode shows `<root>/.env` (`node` check:
  `file:///r/src%5C..%5C.env` → `/r/.env`). Shown to the person, after OpenCode's own read permission, as R3-3. → Fix:
  also judge each spelling with `\` replaced by `/` (after decoding); add the four cases to `test_browser_addresses`.
- **R4-4 [LOW] docs and plan wording.**
  - `docs/architecture.md:733-735` and the plan's R3-6 row say a `homebin/../src/app.py` write "is judged where the
    text folds to, not where the file system lands". It is the reverse: the guards resolve physically
    (`homebin` → `~/bin`, then `..` → `~/src/app.py`), while OpenCode and Claude Code write the lexically folded
    `<root>/src/app.py`. The parity claim itself is right.
  - "any other `~name` is a relative name" (`README.md:238-239`, `architecture.md:730-732`, `CHANGELOG.md:16`, the
    R3-1 row) overclaims until R4-1 is fixed.
  - → Fix: invert the R3-6 sentence ("judged where the file system lands, `~/src/app.py`, not where the text folds,
    where the harness writes"); re-word R3-1 after R4-1's fix.
- **R4-5 [NIT]**
  - `_browser_names` expands `~/…` though the plugin's `entry` doesn't (`files.ts:87`, `resolve(directory, plain)`):
    stricter, so a block, never a miss.
  - `urllib.parse` is imported lazily "so other calls don't pay for it", but `pathlib` already loads it on 3.12
    (`'urllib.parse' in sys.modules` after importing the adapter). Harmless.
  - `test_installed_hook_import_does_not_load_typing` covers only `claude_code`; `opencode` doesn't load `typing`
    (checked by hand), but no test pins it.
  - The plan's last red-test-fix row says the tests were fixed "when the fix went green", but `438a274..698250d`
    changes only the fixture's `fill_form` entry: the fixes were in the red commit already. Wording only.
- **Checked and fine:**
  - `normpath` agrees with node's `path.resolve` on the forms tried (`//etc`, excess `..`, `~x/..`); the `workdir`'s
    `realpath(normpath(…))` equals OpenCode's lexical `target.absolute` followed by the kernel's chdir.
  - `*/.opencode` and `*/.opencode/*` keep the list usable (no G-FAIL-06) and only add blocks.
  - Browser names: table = `rpc.ts` `Operations` exactly; MCP names unchanged.
  - Writes into `.opencode/` inside an initialized repo are judged by the gates, not by the toolchain list.

## Plan conformance
- `bin/sdlc status 0040`: gates open, 12/12 Steps, 34 Deviation-log rows (12 for S4–S12, 7 round 1, 8 round 2,
  7 round 3).
- The round-3 rows match the diff for R3-2, R3-3, R3-4 and R3-5. To correct: R3-1's row claims "any other `~name…`"
  is placed under the cwd, which `./~name` isn't (R4-1); R3-6's row has the inverted wording (R4-4); the last row's
  "found when the fix went green" (R4-5).
- Nothing out of scope: `adapters/opencode.py`, the two toolchain lists, the fixture, three test files, README,
  CHANGELOG, architecture and the plan's Deviation log.

## Test-first evidence
- Red commit `438a274` (3 test files) precedes `698250d`. Reproduced on its tree (`git archive`):
  `test_opencode_adapter.Round4 test_opencode_protection test_opencode_plugin` → 26 tests, `FAILED (failures=25,
  errors=1)`, matching the reported 26. `438a274..698250d` changes no test, only the fixture's new row.
- At `698250d` on python3.12: `test_opencode_adapter test_opencode_protection test_opencode_plugin test_canonical
  test_projections` → 216 tests, OK.
- Not repeated: the full suite (implementer: 1,480 tests, only the 8 accepted `PackageBuild` failures) and
  `bin/sdlc validate --all --ci --base main` (implementer: 39 intents, 0 errors). `bin/sdlc validate 0040` is run on
  this record.
- `Toolchain.GLOBS` moving from six folder lines to `*/.opencode` + `*/.opencode/*` is a superset (every old path
  still matches), so the test isn't weaker. The idle group check went from a text match to a run: stronger.
- Missing tests: `./~name/…` paths (R4-1), a `workdir` outside the repo (R4-2), backslash browser paths (R4-3).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 32 | AC-2 to AC-5 met. AC-1 not met: `./~name` paths (R4-1), `workdir` outside the repo (R4-2), browser backslashes (R4-3) |
| Security | 25 | 16 | R3-2, R3-5, R3-6 closed; R3-1 and R3-3 mostly closed. One HIGH (R4-1, R3-1's own named spelling), one MEDIUM (R4-2, parity with Codex on main but undocumented), one LOW |
| Test quality & test-first | 20 | 17 | Red (26) then green, reproduced; idle group now a real run. The new tests cover the reported spellings only |
| Plan conformance | 10 | 8 | 34 rows; R3-1 and R3-6 rows inaccurate (R4-4) |
| Maintainability | 5 | 5 | Small, commented fixes; `_browser_files` mirrors `files.ts` closely |
| **Total** | 100 | 78 | CHANGES_REQUESTED: below 80, AC-1 not met, one HIGH |
