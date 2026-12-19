---
id: 0039
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 861f60f85415055e843840b4f53446bad4ac0ef1
score: 54/100
reviewers: code-reviewer, security-reviewer (fresh-context subagent, round 1)
created: 2026-12-19
---

# Review: Full native support for OpenAI Codex (hooks and config) (round 1)

## Summary
Round 1 reviews `861f60f` against `main` (step commits `6c5d527..861f60f`, S1–S11). The reviewer worked in a
`git archive` copy of HEAD and of `main` in the scratchpad. It ran the adapter as the launcher runs it, without the
agent markers, in the test suite's `RepoCase` fixtures (scratch test files, never committed), and compared it with
Claude Code's hooks on the same calls. It read OpenAI's hooks page (`learn.chatgpt.com/docs/hooks`) once, for
Codex's documented behaviour. No live Codex CLI was run. Commit messages and Deviation rows were checked, not
trusted.

What holds up well:
- **Translation.** The adapter adds no rule: it builds Claude-shaped payloads and runs the existing chains.
- **Conformance suite.** The counts are exact: 911 = 758 compared (726 identical, 32 listed differences, all rc 2)
  + 153 unexpressible.
- **`json-items` splice.** It survived every odd file tried (nested arrays, `\u` escapes, CRLF/LF mixes, no final
  newline, weird whitespace) and restored the bytes exactly. It refused BOM, duplicate keys, top-level arrays and
  `null`/non-array parents, with nothing written.
- **Boundaries.** All hold: 4 files under `resources/`, 23 commands, Python 3.9 parse, stdlib only, `desired()`
  byte-identical to `main` except codex's approved guidance sentence.

But the adapter's purpose, blocking under Codex what Claude Code blocks, is defeated by several routes that each
take one or two allowed calls:
- shell `apply_patch` forms that are neither refused nor read (R1-1, R1-2);
- a `workdir` read lexically where the OS resolves it physically (R1-3);
- `git config core.worktree`, which redirects the launcher itself (R1-4);
- a pre-tool-use call with no overall deadline, inside Codex's 60 s hook timeout, which Codex's documentation says
  can let a tool run in at least one setting (R1-5);
- Codex's `write_stdin` (R1-6) and Codex's own `config.toml` (`[features] hooks = false`, R1-7), which aren't in
  the threat model.

**Verdict: CHANGES_REQUESTED, 54/100.** AC-1 and AC-5 are only partly met, and there are seven HIGH findings.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | ✅ Met for the cases tested. `test_codex_adapter` (`Contract`, `Shell` 40 corpus commands, `FailClosed`, `Mcp` 18 corpus MCP entries), `test_codex_patch` (`Judgment`, `ShellPatch`) and `test_codex_launcher` pass. Reviewer probes: Move onto `plan.md` → G-ART-03; Move/Delete of the launcher → G-FILE-01; `..` and absolute patch paths → G-ART-05; CRLF patches read; unknown tool → G-FAIL-05; non-string `cwd` → G-FAIL-02. ❌ Not met: R-3 requires "any other mention of `apply_patch` in a command word position" to be refused, but `A=1 apply_patch <<'EOF'…`, `$(command -v apply_patch) <<…`, `command -p apply_patch`, `stdbuf -o0 apply_patch`, `\apply_patch` and `/usr/local/bin/apply_patch` with a Delete of `intent.md` all exit 0 (R1-1). Shell patches are read without bash's expansion (R1-2). `workdir: "l/.."` (with `l` → `.aiops/0001-csv-export`) allows `rm -f 0001-csv-export/intent.md`, which Claude Code's `cd l/.. && rm …` blocks with G-ART-05 (R1-3). R-18's apply_patch and MCP payload fixtures were never created (`tests/fixtures/codex-payloads/` has 6 files, no `pre-tool-use-apply-patch-*`). The 1 MiB patch is not decided within 10 s (R1-5). |
| AC-2 | ✅ met | `test_codex_adapter.Prompt::test_approval_as_claude_code` (twin repo, same commit and trailer), `::test_other_prompts_do_nothing` (`/zouj-ai-sdlc:setup` writes nothing), `Stop::test_failing_check_blocks`, `::test_broken_engine_blocks_once`; `codex.py:362` filters on `APPROVE_RE` before `hook_prompt` reaches `PROFILE_RE`. |
| AC-3 | ✅ met | `test_projections.JsonItems` (10 fixtures, byte round trips), `CodexDesired`, `test_projection_integration.CodexBind`, `CodexRoundTrip` pass. Reviewer's odd-JSON fuzz (22 shapes): every applied case unbinds byte-identically, and every refusal writes nothing. Byte check vs `git archive main`: claude 42, gemini/opencode 29 specs identical; codex identical except the `AGENTS.md` region, plus `.codex/sdlc-hook.sh` and `.codex/hooks.json`. The agent's `bind codex` holds back the two human-owned paths (`projections.py` `run_bind`, `held`). |
| AC-4 | ✅ met | `test_conformance` passes with `TMPDIR=/tmp` (as in CI). Fixtures counted: `codex-unexpressible.json` 153 (Read 74, Grep 38, Glob 16, deploy-Write 6, line break 4, NotebookEdit 3, no `tool_name` 3, Edit/MultiEdit of a missing file 4, `old_string` absent 2, no `file_path` 2, empty `file_path` 1); `codex-differences.json` 32, all rc 2. Each reason was read and is true of the translation, but "Codex has no Read tool" is unproven (R1-10). The suite fails under a longer `TMPDIR` (R1-12). |
| AC-5 | ⚠️ partial | ✅ Constraints hold. `git diff --name-status main -- lib/sdlc_engine/resources/` lists exactly the 4 files. Nothing changed under `core/`, `guards/`, `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `canonical/`, `claude_code.py` or the corpus. `cli.COMMANDS` has 23 entries. All 13 changed `.py` files parse with `feature_version=(3, 9)`. The 5 engine files import the stdlib only. `-X importtime` of a full apply_patch hook run loads neither `canonical` nor `projections`. `test_canonical.Boundaries` and `test_projections.Boundaries` pass in the checkout. `make check` wasn't rerun (implementer: 1,327 OK). ❌ Not met: the README and CHANGELOG don't say that Codex has no `CLAUDECODE` equivalent, or that CI uses documentation fixtures and no live Codex CLI (only `docs/architecture.md` does; R1-13). The threat row "a `[hooks]` table there adds hooks beside ours; it can't remove them" contradicts Codex's documented `[features] hooks = false` (R1-7). |

## Security
- **R1-1 [HIGH] `lib/sdlc_engine/adapters/codex.py:43-46,265-278`: shell `apply_patch` forms are neither read nor
  refused.**
  - **Problem.** `_AP_START_RE` only matches `apply_patch` as the first characters, and `_AP_COMMAND_RE` only after
    an operator, a quote or a fixed wrapper list. Each of these runs the patch unjudged (exit 0, a Delete of
    `.aiops/0001-csv-export/intent.md` in state 4, where Claude Code's `rm` gives G-ART-05):
    - `A=1 apply_patch <<'EOF'`;
    - `$(command -v apply_patch) <<'EOF'`;
    - `command -p apply_patch`;
    - `stdbuf -o0 apply_patch`;
    - `\apply_patch`;
    - `/usr/local/bin/apply_patch`.
  - **Exploit.** Codex aliases `apply_patch`/`applypatch` onto the shell's PATH (the adapter's own `applypatch`
    spelling assumes it; not verified against a live CLI). The agent deletes an artifact, or writes
    `.codex/sdlc-hook.sh`, in one shell call.
  - **Fix.** Refuse every command whose words contain `apply_patch`/`applypatch` anywhere except the two read forms
    (a basename match on every word after shlex splitting, and on `$(`/backtick contents), not a command-position
    list.
- **R1-2 [HIGH] `lib/sdlc_engine/adapters/codex.py:41,266-274`: shell patches are read literally where bash
  expands them.**
  - **Problem.** The adapter reads an unquoted heredoc (`apply_patch <<EOF`) and a double-quoted argument
    (`apply_patch "…"`) as plain text. Bash expands `$…`, `${…}`, `$(…)` and backticks in both, and in an unquoted
    heredoc it also removes backslash-newline.
  - **Exploit.** A patch with `*** Add File: ${HOME:+.claude}/settings.json` exits 0 in both forms, and Claude Code's
    Write of that path is G-FILE-04. The same works for `.codex/sdlc-hook.sh` (then `exit 0`: every Codex guard off,
    without a new `/hooks` review, since the hook definition's hash is unchanged).
  - **Fix.** Read only a quoted heredoc delimiter or a single-quoted (or list-form) argument, and refuse the rest
    with G-FAIL-05.
- **R1-3 [HIGH] `lib/sdlc_engine/adapters/codex.py:119`: `workdir` is normalised lexically, but the OS resolves it
  physically.**
  - **Problem.** `os.path.normpath(os.path.join(cwd, workdir))` folds `l/..` to the repo root. Codex starts the
    process in `l/..`, which the kernel resolves through the link.
  - **Exploit.** `ln -s .aiops/0001-csv-export l` (allowed), then `{"command": "rm -f 0001-csv-export/intent.md",
    "workdir": "l/.."}`: exit 0 while the physical cwd is `.aiops/`. Claude Code's `cd l/.. && rm -f
    0001-csv-export/intent.md` is G-ART-05.
  - **Fix.** Pass the `workdir` to the shell judgment as a leading `cd -- <workdir> &&` (the gate guard already
    tracks `cd` physically), or `os.path.realpath` it.
- **R1-4 [HIGH] `lib/sdlc_engine/resources/templates/bindings/codex-hooks.json:9,21,33`, `codex.py:94-97`: the hooks
  trust the repo's git config to find the launcher.**
  - **Problem.** Every hook runs `sh "$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh"`, and the adapter's root
    is `project_root(cwd)`, also from git.
  - **Exploit.** `git config core.worktree <dir>` is allowed by both adapters. After it, `git rev-parse
    --show-toplevel` prints `<dir>` (verified in a scratch repo), and an apply_patch Add of
    `<dir>/.codex/sdlc-hook.sh` (outside the repo) is allowed. Every later Codex hook then runs the agent's
    launcher: all guards off, with no `/hooks` re-review, since `hooks.json` is unchanged. The engine's root moving
    to `<dir>` (gates dormant: `rm -f <root>/.aiops/…/intent.md` exits 0) is also on `main` for Claude Code, so that
    part predates 0039. The launcher redirection is new.
  - **Fix.** Refuse `git config` writes of `core.worktree` (and `-c core.worktree`, `--config-env`) in the guard, in
    a later approved intent. In the launcher or adapter, refuse a top-level that isn't the hook's own directory
    (Codex documents that hooks run in the session `cwd`), or a repo that sets `core.worktree`, as `hook_profile`
    already does (`cli_hooks.py`).
- **R1-5 [HIGH] `codex.py:226-254`, `codex_patch.py:155-169`, `codex-hooks.json:10`: a pre-tool-use call has no
  overall deadline.**
  - **Problem.** Only the gate guard arms the 10 s watchdog, once per operation, and only after the whole patch is
    read and every hunk applied. Measured cost:
    - 2,000 Deletes of junk files followed by a Delete of `intent.md` take 23.8 s (about 12 ms per operation; a
      1 MiB patch holds about 38,000, so about 7 minutes);
    - `_seek` rebuilds a list per position, so a 2,000-line hunk against a 400 KB file takes 10.0 s, and the cost
      grows quadratically.
  - **Exploit.** Either case passes Codex's 60 s hook timeout before the protected operation at the end is judged.
    OpenAI's page doesn't state what a local PreToolUse timeout does, but it says that in managed cloud orchestration
    "a `PreToolUse` error, timeout, or malformed response can let the tool run". The engine's own design (0020–0025)
    assumes a timed-out hook fails open and ends every guard call before the timeout.
  - **Fix.**
    - Arm one watchdog over the whole `_guard_main` (well under 60 s, e.g. 10 s plus the backstop).
    - Bound the operation count.
    - Judge each operation's path before any hunk is applied.
    - Make `_seek` compare line by line with early exit.
- **R1-6 [HIGH] `codex-hooks.json:5`, `docs/architecture.md` (threat rows, "Left open by 0039"): `write_stdin` runs
  commands no hook sees.**
  - **Problem.** OpenAI's page: unified exec (`exec_command`) matches as `Bash`, and "a later `write_stdin` poll
    does not re-run PreToolUse".
  - **Exploit.** `exec_command` of a stdin-reading program (`bash`, `sh`, `python3`, `cat > f`) is allowed. Any
    command can then be fed through `write_stdin` unjudged, so every shell guard is off, in two calls. Neither the
    threat model nor "Left open by 0039" names it.
  - **Fix.** Refuse an `exec_command` that starts an interactive or stdin-reading shell or interpreter (or one with
    `tty: true`), or at least document the route as a known gap with the CI audit as the control.
- **R1-7 [HIGH] `defaults/protected-paths:16-17`, `defaults/toolchain-paths`, `docs/architecture.md:255`: Codex's
  own configuration is agent-writable.**
  - **Problem.** OpenAI's page: "Hooks are enabled by default"; `[features] hooks = false` in `config.toml` turns
    them off (`codex_hooks` is a deprecated alias); hooks also load from `$CODEX_HOME/hooks.json`.
  - **Exploit.** The adapter allows an apply_patch Add of `.codex/config.toml` and of `~/.codex/…` (probed). Claude
    Code's equivalents, `.claude/settings.json` and `*/.claude/settings.json`, are protected (G-FILE-04) and a
    toolchain path (G-TOOL-04). The threat row's claim that a `config.toml` `[hooks]` table "can't remove" ours is
    unproven, and `~/.codex/config.toml` is a layer Codex documents. The next session runs without hooks.
  - **Fix.** Protect `.codex/config.toml` (or at least refuse a `[features] hooks` change), add
    `*/.codex/config.toml` and `*/.codex/hooks.json` to `toolchain-paths`, and correct the threat row. This needs
    the maintainer's decision, since R-13 named two files.
- **R1-8 [MEDIUM] `docs/architecture.md:256`, `lib/sdlc_engine/approvals.py:23`: under Codex, nothing backs up the
  text check on `sdlc approve`.**
  - **Problem.** Claude Code's CLI refuses `approve`, `close` and `unlock` under the agent's markers, which backs up
    every route G-GATE-07's text check misses. Codex sets no such marker.
  - **Exploit.** In state 3 (plan drafted), an apply_patch Add of a script outside the repo containing `sdlc approve
    0001 plan` exits 0, and `sh <script>` exits 0. Run in a shell without the markers, that command committed
    `chore(aiops): Plan Approved 0001` with the trailer, under the human's git identity. With `CLAUDECODE=1` the same
    command is refused. The solo "well-formed commit by a route the guards miss" class exists in Claude Code too (a
    script importing `approvals.approve`), but under Codex it needs no engine knowledge, and only the `codex exec`
    phrase route is documented.
  - **Fix.** Document it in the threat model and Known gaps. Consider a Codex marker: Codex's
    `shell_environment_policy.set` in the human's own config, read by `running_under_agent`.
- **R1-9 [MEDIUM] `codex.py:100-106` (with the unchanged `claude_code.py:34`): the engine's own code is unguarded
  when it isn't a checkout.**
  - **Problem.** Under Codex, G-TOOL-01 guards only `PLUGIN_ROOT`, which for a package (no `defaults/` beside
    `lib/`) is `sdlc_engine/resources/`.
  - **Exploit.** With `ZOUJ_SDLC_LIB` naming a bare package directory (the README suggests "the package's
    `site-packages`"), an apply_patch Update or a shell append to `<lib>/sdlc_engine/adapters/codex.py` exits 0
    (probed). The engine that judges every later call is then the agent's. The same edit in a checkout is G-TOOL-01.
  - **Fix.** Under Codex, set the plugin root (or an extra toolchain path) to the engine's package directory
    (`_PACKAGE_DIR`) and to `$ZOUJ_SDLC_LIB`.
- **R1-10 [MEDIUM] `codex-hooks.json:5`, `tests/fixtures/codex-unexpressible.json`: local read tools reach no hook.**
  - **Problem.** The 128 Read/Grep/Glob entries are listed as "Codex has no Read tool". OpenAI's page says other
    local function tools are hookable by their function name, and Codex builds may offer `read_file`, `list_dir` or
    `grep_files` (not verified here). The matcher sends none of them, so guard-read's always-on secret rules don't
    run there.
  - **Fix.** Add such tools to the matcher, translate them to Read/Grep/Glob for guard-read, and let the adapter
    refuse unknown ones. Or document the gap.
- **R1-11 [LOW] `lib/sdlc_engine/adapters/codex_patch.py:104-109`: one path spelled two ways.**
  - **Problem.** "Two operations on one path" compares raw strings, so `src/app.py` and `./src/app.py` in one patch
    are accepted, each Update judged against the original file rather than the file Codex will have after the first.
  - **Fix.** Compare `os.path.normpath` forms.
- **R1-12 [LOW] `tests/fixtures/codex-differences.json` (`tests-026-init`): the expected text depends on `TMPDIR`'s
  length.**
  - **Problem.** The expected stderr holds a path truncated after `{root}`, so `test_conformance` fails under a
    longer `TMPDIR` (reproduced in the scratchpad), as round 5's `bash-302-init` did.
  - **Fix.** Compare a masked form.
- **R1-13 [LOW] `README.md` "Codex hooks", `CHANGELOG.md`: two statements AC-5 asks for are missing.**
  - **Problem.** Neither says that Codex has no `CLAUDECODE` equivalent, or that CI uses documentation fixtures and
    no live Codex CLI.
  - **Fix.** One sentence each.
- **R1-14 [LOW] `lib/sdlc_engine/projections.py` (`_jvalue`): deep nesting crashes instead of refusing.**
  - **Problem.** A `.codex/hooks.json` nested about 900 deep raises `RecursionError` instead of a ProjectionRefused.
  - **Fix.** Catch it as a refusal. The recursion is 0035's, shared with `json-keys`.

## Plan conformance
- Steps S1–S11 are all ticked, and the code for each is in its step commit.
- The Deviation log has 29 rows. Each was checked against the diff:
  - **S1** (launcher exits 0 for prompt and stop: `codex-hook.sh:20-24`). Judged safe: neither event is a guard; a
    broken engine approves nothing, and `make check` is a quality check. The TERM trap still exits 2 on those
    events, which Codex's `stop_hook_active` bounds.
  - **S1, S2** (`Boundaries` widened, adapter modules excluded): verified in `tests/test_canonical.py` and
    `tests/test_projections.py`.
  - **S3** (unknown event G-FAIL-02): `codex.py:428`.
  - **S4** (16 MiB file bound, G-GATE-04, the wrapper word list): `codex.py:38,45`. The row's claim that this reads
    "a command word position" is incomplete (R1-1).
  - **S6** (`created_parents`/`empty_inner` instead of `created_keys`): verified in `_validate_owner`.
  - **S7** (held paths, agent unbind refused, `2 in .codex`): `run_bind` and `_counts`.
  - **S8** (whole Claude chain, Write → Update; counts): recounted, exact.
  - **S9** (one hash for the three items, version bump): consistent with `JsonItemsKind.state` and the unversioned
    template.
  - **S10** (three extra docs): verified.
  - **S11** (resources, boundaries, 23 commands, parse, importtime, byte check): all re-verified here. The
    `make check` rerun row was not rerun by the reviewer.
- **Unlogged deviation.** S4 lists `tests/fixtures/codex-payloads/pre-tool-use-apply-patch-*.json` (create), and
  R-18 asks for one payload per tool kind. No apply_patch or MCP fixture exists (6 files); the tests build those
  payloads inline.
- No out-of-scope files: 35 files changed, all named by the plan or a logged row.

## Test-first evidence
- **What history shows.** Every step commit (`6c5d527`, `4282224`, `4c785df`, `84258d5`, `875648b`, `059b6d0`,
  `bb397f0`) holds its tests and its code together. No red commit exists, so the red runs and mutants are attested
  only by the Deviation rows (S1: 9 failures, 4 errors; S3: 47 failures, 4 errors; S4: 20, 5; S6: 12, 15; S7: 6, 2;
  mutants per step). The plan allows red-first evidence "run" as well as committed.
- **What the reviewer ran.** The targeted modules (`test_codex_launcher`, `test_codex_protection`,
  `test_codex_adapter`, `test_codex_patch`, `test_conformance`, `JsonItems`, `CodexDesired`, `CodexBind`,
  `CodexRoundTrip`): 83 tests. All pass but `test_conformance.Corpus::test_every_entry_accounted_for` under the
  scratchpad's long `TMPDIR` (R1-12). The `Boundaries` tests pass in the checkout.
- **Where the tests are thin.** They pin the forms the plan named, but no test covers:
  - the forms in R1-1 to R1-3;
  - a whole-call time bound (R1-5);
  - the engine's own files under a package install (R1-9).

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 24 | AC-2, AC-3, AC-4 met; AC-1 partial (R-3 refusal, `workdir`, R-18 fixtures, 10 s bound); AC-5 partial (docs) |
| Security | 25 | 6 | Seven HIGH routes to an unjudged write or to guards off (R1-1 to R1-7), three MEDIUM |
| Test quality & test-first | 20 | 13 | Strong equivalence tests and conformance suite; red runs attested only in the log; no adversarial shell forms |
| Plan conformance | 10 | 7 | Rows accurate; one unlogged deviation (missing apply_patch/MCP fixtures) |
| Maintainability | 5 | 4 | Small, well-commented modules; the shell-form regexes are the fragile part |
| **Total** | 100 | 54 | PASS needs ≥ 80, no BLOCKER, every AC met |
