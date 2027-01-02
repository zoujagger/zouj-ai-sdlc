# Changelog

All notable changes to this project are documented here.
Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) · Versioning: [SemVer](https://semver.org/).

## [Unreleased]

The release intent sorts these into sections.

- **0059 — Hook files, repository and engine have to be the same version** (`.aiops/0059-version-compatibility-check/`, ADR
  0010 F3). Codex's and OpenCode's hook files pass the version they were bound at, and the engine compares it at every call.
  Another minor version, or a hook file it can't identify, blocks every guarded call with `G-VER-01`, and the message prints
  the command that fixes it. A patch difference warns once per session.
  - **After every minor engine upgrade: run `sdlc repair` in each bound repo**, on each machine, in your own terminal. Then
    review the hooks in Codex's `/hooks`. Until you do, the agent's calls are blocked there.
  - **Hook files a 0.7 release wrote keep working until 1.0**, with a warning once per session. Ones you edited by hand, or
    bound from an unreleased `main`, don't count as such and may block.
  - **Typed approvals** are refused, in Claude Code and Codex, while the repository's skills, agents or guidance come from
    another minor version (0.8 or later), or `.aiops/install-state.json` can't be read, for example in the middle of a
    merge. Run `sdlc upgrade`, or `sdlc approve` in your own terminal, which only prints the mismatch.
  - **`sdlc upgrade`** now records the new version for unchanged files too, and refuses to run with an engine older than the
    repository's files.
  - **`sdlc doctor`** lists the engines on this machine with their versions, fails for a launcher whose engine was upgraded
    under it, and says when the engine you run isn't a recorded one.
  - It can't see everything, and no live Codex or OpenCode session has been tried yet (`docs/architecture.md`, "Left open by
    0059").
- **0057 — Two more ways for the agent to open its own gate are refused** (`.aiops/0057-close-launcher-and-pipx-routes/`).
  Under `solo`, the agent could run Codex's hook launcher by hand with a made-up approval phrase, or call the human-only
  commands as `pipx run zouj-ai-sdlc approve`. Both are now refused (`G-GATE-07`) under Claude Code, Codex and OpenCode,
  wherever their hooks run.
  - **Start Codex from a terminal of your own.** Codex's prompt event now approves nothing when it finds Claude Code's or
    OpenCode's session marker. If you start Codex from inside one of them, a phrase you type there no longer opens a gate; the
    message says so. Use `sdlc approve` in your own terminal.
  - **Some harmless text is refused too**, in every repo: another tool's script run with `user-prompt-submit` as its first
    argument, and a search, a commit message or a heredoc that holds one of the refused commands. `sdlc why G-GATE-07` says how
    to reword it. An ordinary search for the event passes, unless the search program is given by its path or a variable, or
    follows a wrapper with an option (`sudo -E rg …`). Reading or committing the launcher files passes, and so do paths,
    clones and installs of `zouj-ai-sdlc`.
  - **Codex users: upgrade the engine, then run `sdlc repair` in each bound repo.** The same goes for OpenCode.
  - Not every form is refused: a script the agent writes still passes, and under Codex nothing else stops it
    (`docs/architecture.md`, "Left open by 0057"). Neither part has been tried in a live Codex session yet.
- **0056 — The hook aliases are gone, and the guard refuses `prompt`** (`.aiops/0056-close-prompt-alias/`). `sdlc` no longer
  takes `pre-edit`, `pre-bash`, `prompt`, `session-start` or `post-edit` as commands: each is an unknown command, exit 1.
  The alias `prompt` let the agent open a gate under `solo` with a made-up approval phrase. If a script of yours calls an
  alias, use `sdlc hook <event>`. The hook files that 0.7.x wrote don't call them and keep working.
  - **The guard refuses more** (`G-GATE-07`), under Claude Code, Codex and OpenCode, wherever their hooks run: the agent's
    `sdlc prompt`, as an older `sdlc` still has it, and a variable as the subcommand of a hidden `sdlc`, such as
    `sdlc 2>/dev/null $x`.
  - **Some harmless text is refused with it**, in every repo: a search, a commit message or a heredoc with `sdlc prompt`, a
    wrapper line such as `sdlc 2>/dev/null "$@"` or `exec "$(command -v sdlc)" "$@"`, `which sdlc 2>/dev/null $x` on one
    line, and a real command such as `sudo cp $(which sdlc) $dir`. To reword it, leave out `sdlc`, name the subcommand before
    the variable (`sdlc 2>/dev/null status $x`), or write the file with the Edit/Write tool. For the copy, use two lines:
    `S=$(which sdlc)`, then `sudo cp "$S" "$dir"`. `sdlc why G-GATE-07` lists the cases.
  - **A new line for your terminal:** `sdlc where`, `sdlc status` and setup print a command that names a Python and the
    engine's directory, no longer a `bin/sdlc`, which the agent could have planted and which most installs don't have. From a
    plugin install or a checkout it is longer: copy it in one piece. It needs `/usr/bin/python3` to be 3.9 or later there, as
    before. It hasn't been pasted from a real uv, pipx or plugin install yet.
  - **Codex users: upgrade the engine, then run `sdlc repair` in each bound repo.** The same goes for OpenCode. An older
    `sdlc` left on the machine keeps its aliases.
  - What still gets through is in `docs/architecture.md`, "Left open by 0056". The route it left through the Codex launcher is
    closed by 0057.
- **0055 — Hidden forms of the human-only commands are refused** (`.aiops/0055-hidden-human-only-forms/`). The agent's
  `sdlc approve`, `close`, `unlock`, `hook` and `legacy-approvals` passed the guard when written in backquotes, in a
  here-string, in a variable, behind a redirect or with a line continuation. They are now refused with `G-GATE-07`, as the
  plain commands are, under Claude Code, Codex and OpenCode, wherever their hooks run. So are four more spellings of
  `sdlc unbind codex` and `sdlc unbind opencode`.
  - **Some harmless text is refused too**, in every repo: a search, a commit message or a heredoc with `sdlc close` in
    backquotes, `(sdlc) hook`, `**sdlc close**`, `--grep=sdlc hook`, or `sdlc`, a redirect and then the word.
    `sdlc why G-GATE-07` says how to reword it. Text without `sdlc`, such as `[0055] close the gap`, passes as before.
  - **The printed command:** what `bind`, `unbind`, `repair` and `upgrade` print for your own terminal never names a
    `bin/sdlc` beside the engine, which the agent could have written in a `pip install --target` layout. It now also works
    for such an install. From a checkout the line is longer.
  - **Codex users: upgrade the engine, then run `sdlc repair` in each bound repo.** The same goes for OpenCode.
  - **Not every form is refused.** A script the agent writes and rarer spellings still pass, and under Codex nothing else
    stops them (`docs/architecture.md`, "Left open by 0055"). 0056 closed two that this change left: the alias `prompt` of
    `sdlc hook prompt`, and a variable as the subcommand after a hidden `sdlc`.
- **0054 — The agent can't unbind Codex or OpenCode** (`.aiops/0054-refuse-agent-unbind/`). `sdlc unbind codex` and
  `sdlc unbind opencode` remove the files that make those harnesses call the guards. The agent's shell commands that run
  them are now refused with `G-GATE-07`, under Claude Code, Codex and OpenCode, wherever their hooks run; the
  message gives the command for your own terminal. `unbind claude` and `unbind gemini` still pass. A search or a commit
  message with the full command is refused too: `sdlc why G-GATE-07` says how to reword it.
  - **Codex users: upgrade the engine, then run `sdlc repair` in each bound repo.** The 0039 entry says of the agent
    "its `unbind codex` is refused"; until now that held only under an agent marker, which Codex doesn't set.
  - A script the agent writes can still run them (`docs/architecture.md`, "Left open by 0054").
- **0053 — Codex and OpenCode run the engine you bound** (`.aiops/0053-launcher-engine-resolution/`, ADR 0010 F2b,
  [ADR 0012](docs/adr/0012-launcher-engine-constants.md)). `sdlc bind` and `sdlc repair` write the running engine's
  Python, directory and version into the launcher, and the hooks run that engine only: not `ZOUJ_SDLC_LIB`, not the
  first `python3` on `PATH`, not the working tree. A `uv tool install` or virtualenv engine now
  counts. If its directory or its Python is gone, guard calls block with `G-FAIL-04` and name `sdlc repair`; an upgrade in
  the same directory wasn't noticed until 0059.
  - **Run `sdlc repair` in each bound repo after every engine upgrade**, in your own terminal, from the new engine.
    Codex then asks for a `/hooks` review. If you edited a hook file, `sdlc repair` shows the
    difference and overwrites it only with `--force`.
  - **The hook files are git-ignored.** `.codex/hooks.json`, `.codex/sdlc-hook.sh`, `.opencode/plugins/sdlc-zouj.ts` and
    `.opencode/sdlc-hook.sh` hold your machine's paths, so each clone runs `sdlc repair` once and has no Codex or
    OpenCode guard until then; `sdlc doctor`, `sdlc status` and the guidance in `AGENTS.md` say so. Bound before? `sdlc
    repair` names the `git rm --cached` to run. After teammates pull that commit, each of them runs `sdlc repair`.
  - **To go back**, run `sdlc unbind codex` and `sdlc unbind opencode` before you move to an older release, which can't
    read the new machine-local ledger.
- **0053 — An engine inside the project judges nothing.** If the engine the hooks run, or its Python, is in the
  session's project, every guarded call blocks with `G-FAIL-07`, under every harness, and the prompt, stop and idle
  hooks warn and do nothing. This repository's `make dev` is the one exception. It also blocks a Claude Code session
  started in `~/.claude`, which holds the installed plugin: start it in another directory. `bind` and `repair` also refuse an engine
  in a git work tree, in `/tmp` or where others can write, but accept the standard pyenv and Homebrew folders.
  - **On a Mac with several admins,** Homebrew's folders are writable by all of them, so any of them can change a
    Homebrew-installed engine. Use `uv tool install` if you don't trust them all.
- **0053 — The agent can't choose the engine.** A command that sets or clears `ZOUJ_SDLC_LIB` or `ZOUJ_SDLC_DEV` is
  refused in every repo (`G-ENV-06`); reading them is fine. A git command that would remove a bound harness's hook files
  or put an old copy back (`git stash`, `git clean`, `git restore`, a move to a `main` that no longer tracks them) is
  refused with `G-FILE-05`, and a `git add` or `git commit` that would put them in git with `G-FILE-03`. Run by the agent, `bind`, `repair` and `upgrade` leave the
  hook files alone and print your command.
- **0053 — `sdlc` writes the engines record.** `bind` and `repair` add the engine to `~/.config/zouj-ai-sdlc/engines`,
  and `unbind` drops the ones that are gone. An engine outside uv's, pipx's, pyenv's, Homebrew's and the system's
  directories, or one run by a Python that is neither its own nor the system's, is bound only when you type `record`.
  `sdlc repair` moves an unreadable record aside as `engines.bak` and writes a readable one.
- **0053 — `toolchain-paths` adds Homebrew's prefixes** (`/opt/homebrew`, `/usr/local/Cellar`, Linuxbrew): the agent's
  writes there are `G-TOOL-04`.
- **0053 — Deprecated: running the first `python3` on `PATH`** when `/usr/bin/python3` is missing, in the plugin's hooks
  and in launchers written before 0.8. It still works, with a warning once per session that names the fix, and goes at
  1.0. `sdlc doctor` reports it, and what each launcher records.
- **0052 — The engine is protected the same way on every route** (`.aiops/0052-engine-protection-every-route/`, ADR
  0010 F2a). Under Claude Code, Codex CLI and OpenCode, each guarded call now protects three kinds of directory beside
  the installed plugin: the engine these guards run (a checkout's `lib/`, a wheel's, virtualenv's or uv tool's
  `site-packages`, `ZOUJ_SDLC_LIB`), the Python interpreter that runs it (its prefixes, `sys.base_prefix` included),
  and every engine listed in `~/.config/zouj-ai-sdlc/engines`. An Edit, Write, `apply_patch` or OpenCode `write`/`edit`
  there is `G-TOOL-01`, a shell write `G-TOOL-02`, with a message that names the kind. An installed wheel's `.py`
  files were open to Claude Code's Edit/Write until now. A directory inside your project (this checkout's `lib/`, an
  in-repo `.venv`) stays project code; for the gate guard under Claude Code, the project is the session's
  (`CLAUDE_PROJECT_DIR`), so a `cd` into an engine checkout no longer makes it project code.
  - **The engines record** ([ADR 0011](docs/adr/0011-user-level-engines-record.md)): nothing writes it yet (F2b
    will). Missing, it means no recorded engine. If it exists but can't be read (a link, another owner, group- or
    world-writable, over 64 KiB, no `zouj-ai-sdlc-engines 1` header, a bad line), every guarded call blocks with
    `G-FAIL-05` until you fix or remove it; `sdlc why G-FAIL-05` gives the format.
  - **`toolchain-paths`** adds the record and its directory, `~/.local/share/uv/`, `~/.pyenv/versions/` and
    `~/.local/share/pipx/` (`G-TOOL-04`).
- **0052 — A missing shipped list blocks.** The gate guard read a missing, linked or non-regular `protected-paths`,
  `secret-paths`, `toolchain-paths` or `readonly-exempt` from the engine as empty; it now blocks with `G-FAIL-06`, and
  a CLI command that needs the list exits 1 naming it, writing nothing.
- **0052 — Codex and OpenCode no longer add the engine's directory to `PATH`** to protect it: the engine roots cover it.
  The three R1-9 probes stay refused, now as `G-TOOL-01` (`apply_patch`) and `G-TOOL-02` (shell) instead of `G-TOOL-04`.
- **0052 — G-GATE-07 lets ordinary source edits inside the project through.** `cp`, `mv` and `tee` on
  `lib/sdlc_engine/` or `bin/sdlc` files pass it when every engine path, operand and redirect target is inside the
  session's project, read from the cwd, with no `cd` and no shell fed; the lock and the other guards still judge them.
  Copies to or from outside the project, Python imports of the engine and every human-only or hook-feeding form stay
  refused, with or without an inline `CLAUDE_PLUGIN_ROOT=`. What is left open: `docs/architecture.md`, "Left open by
  0052".

## [0.7.4] - 2026-12-23

An auditability and stabilization release: intents 0046, 0047 and 0048. The gates and the artifact formats don't
change. The guards refuse one thing more: the agent's writes to `.aiops/logs/`.

### Added
- **0048 — A local audit log of guard decisions** (`.aiops/0048-audit-sink/`). In a repo with `.aiops/`, each guard
  decision under Claude Code, Codex CLI and OpenCode adds one JSON line to `.aiops/logs/audit.jsonl`: `ts`, `v`,
  `guard`, `decision`, `reason`, `actor`, `tool` and `target`.
  - **On by default, on your machine only.** Git ignores the default log. Move it or turn it off with `audit_log` in
    `.aiops/config.json`, or with `SDLC_AUDIT_LOG` (`off`, `on` or a path), which wins.
  - **Names and paths only.** Of a shell command, only its first program's name is written (`git`, say). Arguments, file
    contents, prompts and block messages never are. File names are, and an account name can be part of some paths.
  - **It never changes a decision by failing.** A log that can't be written is skipped. At 5 MiB the file rotates, and
    three old files are kept. Under Codex and OpenCode the writes count towards the 25 s allowed for a call.
  - **`sdlc doctor`** says where the log is, or why nothing is logged, and warns when git can see it.

  It is a diagnostic record, not evidence. Fields and settings: `docs/install.md`, "Audit log".
- **0047 — CI installs the package as users do** (`.aiops/0047-smoke-test-install-matrix/`). The `install-smoke` job
  builds the wheel, installs it with pip in a virtualenv, `uv tool install` and `uvx --from <wheel>`, and runs
  `sdlc --help`, `sdlc --version` and `sdlc setup --dry-run` from each. `scripts/smoke-install.py` runs the same checks
  locally.

### Changed
- **0048 — The agent can't write to `.aiops/logs/`**, as with `.aiops/state/`: Edit, Write and shell writes there are
  refused in every state. A log you move elsewhere in the repo isn't protected unless you add it
  (`<path>*`, to cover the old copies) to `.aiops/config/protected-paths`; one outside the repo can't be fully
  protected. `sdlc init` adds `.aiops/logs/` to `.gitignore`, and `uninstall` removes the line.
- **0048 — The scaffold's `.aiops/README.md`** describes the log and `audit_log`.
- **0047 — The docs give two ways to install the standalone CLI**: uv (recommended) and pip in a virtualenv. `pipx` is
  no longer documented; existing installs keep working.

### Fixed
- **0046 — No bytecode in adopters' repos** (`.aiops/0046-stabilization-followups/`). pip compiles the packaged scaffold
  scripts when it installs them, so `sdlc init`, `setup` and `upgrade` could copy `.pyc` files into a repo. They now
  skip `__pycache__`, `.pyc` and `.pyo`. Where an earlier release already wrote such files, `sdlc list-installed` shows
  them as `dropped` and `uninstall` keeps them: delete them by hand.
- **0046 — Two gaps in the release workflow's tests.** An extra workflow-level permission in `release.yml`, or a step
  that no longer stops on a failed `make check` or build, now fails a test. The workflow itself is unchanged.

## [0.7.3] - 2026-12-22

A release-hardening release: intent 0045. No change to the gates, the guards, the hooks, the scaffold, the engine or
the artifact formats.

### Changed
- **0045 — A CHANGELOG.md that can't be read stops a release before PyPI**
  (`.aiops/0045-release-workflow-hardening/`). `verify` extracts the release notes, so the failure comes before
  `publish`; it used to come after. A missing section still only warns, now in `verify`'s log.
- CONTRIBUTING.md "Building a release" says that the "Protect release tags" ruleset is active on `refs/tags/v*`, where
  the notes come from, and how to bump a pinned action.

### Security
- **0045 — No repository code runs beside the release workflow's write token.** `github-release`, the only job with
  `contents: write`, has no checkout and no longer runs `scripts/release.py`: it downloads the archives and the notes
  that the read-only `verify` job made, and calls `gh`.
- **0045 — `actions/download-artifact` is pinned** to the v4.3.0 commit sha in the jobs that hold the OIDC token and
  the write token.

## [0.7.2] - 2026-12-22

A release-automation release: intent 0044. No change to the gates, the guards, the hooks, the scaffold, the engine or
the artifact formats. This is the first version published by the new workflow.

### Added
- **0044 — Releases published to PyPI through Trusted Publishing** (`.aiops/0044-pypi-trusted-publishing/`).
  A pushed `vX.Y.Z` tag starts `.github/workflows/release.yml`:
  - `verify` checks that the tag is plain SemVer, equal to `pyproject.toml` and both `plugin.json` copies, and on
    `main`, runs `make check` with CI's pins, and builds the sdist and wheel from the clean tag checkout;
  - `publish`, after the `pypi` environment's required reviewer approves, uploads them through PyPI Trusted
    Publishing (OIDC), with no token stored anywhere. Only this job has `id-token: write`, it runs no repository code,
    and `pypa/gh-action-pypi-publish` is pinned to a commit sha;
  - `github-release` creates the GitHub Release with both archives attached and the CHANGELOG section as its notes
    (GitHub's generated notes, with a warning, when the section is missing).

  `scripts/release.py check-version` and `notes` run the same checks locally before tagging. CONTRIBUTING.md
  "Building a release" describes the route, what to check before approving a deployment, how to re-tag safely, and
  the `twine` fallback.

### Changed
- **0044 — `build==1.6.1`** replaces the yanked `build==1.5.1` in CI and CONTRIBUTING.md.

## [0.7.1] - 2026-12-21

A stabilization release: intents 0042 and 0043. No change to the gates, the guards, the hooks, the scaffold or the
artifact formats.

### Added
- **0043 — `sdlc --version` and `sdlc -V`** (`.aiops/0043-cli-version-flag/`). As the first argument, either prints
  one line, `zouj-ai-sdlc 0.7.1`, and exits 0. The version comes from the packaged `plugin.json`, so the Claude Code
  plugin, the PyPI package and a clone's `bin/sdlc` answer the same; it needs no repository and writes nothing. An
  unreadable version is one stderr line and exit 1. `sdlc --help` lists the flag; the CLI keeps its 23 public
  commands (a flag, not a command), and a command's own arguments are read as before (`sdlc status --version`).

### Fixed
- **0042 — No bytecode in the wheel or sdist** (`.aiops/0042-packaging-exclude-pyc/`). `make check` and the tests
  write `__pycache__/*.pyc` under `lib/sdlc_engine/resources/`, and the package-data globs shipped whatever was there
  (the 0.6.0 sdist carried two `.pyc` files). `pyproject.toml` now excludes bytecode from the wheel
  (`exclude-package-data`) and `MANIFEST.in` from the sdist (`global-exclude`), so a build made right after
  `make check` is byte-identical to one from a clean tree. CONTRIBUTING.md gains "Building a release", with no
  cache-cleaning step.

## [0.7.0] - 2026-12-20

This release completes intents 0034–0041: harness-neutral next steps, a projection engine with an install-state
ledger, canonical skills and agent role contracts, projections for Claude Code, Codex CLI, Gemini CLI and OpenCode,
native Codex CLI hooks and a native OpenCode plugin, and a post-OpenCode cleanup. Claude Code, Codex CLI and OpenCode
now each have a native adapter; Gemini CLI gets guidance and skills only (advisory).

### Added
- **0040 — Native OpenCode support: a plugin, its launcher and agents.** In a repo with `.aiops/`, `bind opencode`
  also writes `.opencode/plugins/sdlc-zouj.ts` (a local plugin, written for OpenCode v2.6.6, no npm dependency),
  `.opencode/sdlc-hook.sh` (its launcher) and the 12 role contracts as `.opencode/agents/sdlc-<id>.md`:
  - The plugin's `tool.execute.before` hook sends every tool call (Code Mode's inner calls included) to
    `adapters/opencode.py`, which judges shell, `edit`, `write`, `patch`, `read`, `grep` and `glob` with the same rules
    as Claude Code's guards and gate guard, sends any other name to the deploy guard as an MCP tool, and refuses the
    tools it can't follow (`cd`, sessions, worktrees, machine copies, automations, artifacts from local files) and
    paths on another machine (as OpenCode parses them) or a shell `workdir` outside an initialized repo; paths are
    placed as OpenCode places them (`~/`, `~name`, `..` before links), and the browser plugin's file uploads are refused and the files it would show (a `path`, a
    `file:` or `workspace:` address) judged as reads. A launcher that fails, is missing, is killed or takes over 25 s
    refuses the call, and its process group is killed. The 911-decision corpus runs through it too: 861 of the 894 calls
    OpenCode can make are decided identically, and the 33 others are blocks, listed with their reasons.
  - The agents' `permissions` keep each contract's scope: every agent but the implementer denies every tool first, then
    allows what its capabilities name and its listed commands, so read-only contracts can't edit or delegate.
  - The idle event runs `make check` and only warns, in OpenCode's log. There is no approval route in OpenCode, and
    `sdlc approve`, `close` and `unlock` refuse under `OPENCODE=1`.
  - The launcher, `opencode.json`/`opencode.jsonc` and the `.opencode/` plugin and agent folders are protected and
    human-owned at every depth, and `~/.config/opencode/` and OpenCode config and `.opencode` folders above the repo
    are toolchain paths (in a repo without `.aiops/`, that also refuses shell writes to its own);
    bind never writes `opencode.json` or the user's own plugins and agents.
  - Limits: OpenCode loads project plugins without review and skips one it can't load; `webfetch`/`websearch` aren't
    guarded; no live OpenCode CLI runs in CI.
- **0039 — Native Codex support: hooks and the approval prompt.** In a repo with `.aiops/`, `bind codex` also writes
  `.codex/sdlc-hook.sh` (a launcher) and three matcher groups in `.codex/hooks.json`, beside any of your own:
  - `PreToolUse` judges shell, `exec_command`, `apply_patch` and MCP calls with the same rules as Claude Code's guards
    and gate guard (`adapters/codex.py`, first block wins); each patch operation is judged as a Write or an `rm`, and
    any payload, tool or patch it can't read blocks. The 911-decision corpus runs through both adapters
    (`tests/test_conformance.py`): 726 of the 758 calls Codex can make are decided identically, and the 32 others
    are blocks, listed with their reasons.
  - `UserPromptSubmit` accepts `Intent|Spec|Plan Approved NNNN` typed as the whole prompt, with Claude Code's commit
    and trailer; `Stop` runs `make check`.
  - The launcher runs `/usr/bin/python3 -I` on `$ZOUJ_SDLC_LIB` or the installed engine, never the working tree's
    `lib/`, and blocks a guard call it can't run. Codex runs the hooks only in a trusted project, once reviewed in
    `/hooks`; `bind`, `upgrade` and `repair` say so.
  - Both files are protected (`defaults/protected-paths`, human-owned): the agent's `bind codex` leaves them to you,
    and its `unbind codex` is refused. `.codex/config.toml` and `.codex/agents/` are never written.
  - A new ledger kind, `json-items`, owns items in arrays of a shared JSON file and removes them byte for byte. An
    engine older than this one refuses `unbind codex`: unbind before downgrading.
  - `.codex/config.toml` is protected and human-owned too (`[features] hooks = false` would turn the hooks off);
    bind never writes it.
  - The guard and prompt hooks block while `git config --get core.worktree` returns a value: a moved top level
    could make them run a launcher outside the repo.
  - Limits: Codex sets no `CLAUDECODE` equivalent, so a script the agent writes can run `sdlc approve` under `solo`;
    `write_stdin` to a running shell and tools outside the matcher reach no hook. The adapter is tested with
    documentation fixtures; no live Codex CLI runs in CI.
  - `.agents/` projections and every other harness's files are unchanged; still 23 commands.
- **0038 — Gemini CLI projections.** `bind gemini` now also writes, or co-owns, the `.agents/skills/sdlc-<id>/SKILL.md`
  files and `.agents/sdlc-assets/` templates that `codex` and `opencode` get (one rendering, three owners; Gemini CLI
  reads `.agents/skills/` natively). No agent files: Gemini sub-agents would need `policy.toml` rules. The `GEMINI.md`
  guidance region gains one line: the skills' `AGENTS.md` means `GEMINI.md` for Gemini CLI, so a region bound
  earlier is `stale` until `upgrade`. `upgrade` and `repair` add the files where `gemini` was bound with guidance
  only. The `claude`, `codex` and `opencode` projections are byte-identical to before.
- **0037 — First harness projections from canonical sources.** `sdlc bind` now also projects the canonical skills
  and agents as copied files, recorded in the install-state ledger:
  - `bind claude` writes `.claude/skills/sdlc-<id>/SKILL.md` (25), `.claude/agents/sdlc-<id>.md` (12) and the four
    templates they reference under `.claude/sdlc-assets/`; skills are invoked as `/sdlc-<id>`.
  - `bind codex` and `bind opencode` write the same `.agents/skills/sdlc-<id>/SKILL.md` files (25, front matter
    `name` and `description` only, neutral wording) and three templates under `.agents/sdlc-assets/`, co-owned, so
    unbinding one keeps them for the other. They get no agent files. `gemini` stays guidance-only (`GEMINI.md`).
  - The `onboard` examples link to the public repository at the release tag.
  - `upgrade` refreshes the projected files after a release, those codex and opencode share included, and
    `upgrade` and `repair` add the files of a harness bound under 0.6.x (`+ project …`); a path holding content the
    engine didn't write is named and left alone.
  - Without `.aiops/`, bind writes the guidance only and says to run `sdlc init`. With the plugin also enabled,
    `bind claude` notes that each skill appears twice and goes on. Run by the agent, `bind claude` is refused
    (`.claude/` is human-owned) with the human's command.
  - The rendered sources ship in the package (`lib/sdlc_engine/resources/canonical/`, a byte copy of `canonical/`
    kept by `make canonical`), so an installed engine projects without a checkout. The mappings are
    `canonical/harnesses/claude-project.json` and `agents.json`; the plugin's own `skills/` and `agents/` are
    unchanged. No command is added (still 23), and no hook loads the renderer.
- **0036 — Canonical, harness-neutral skills and agent role contracts**
  ([ADR 0009](docs/adr/0009-canonical-sources-and-harness-mappings.md)):
  - 25 portable skills move to `canonical/skills/<id>/SKILL.md` with neutral front matter (`id`, `description`,
    `arguments`, `invocation`) and `{{sdlc:…}}` placeholders where Claude syntax was.
  - Each of the 12 agents gets a role contract in `canonical/agents/<id>.md` (mission, inputs, outputs, a permission
    scope, capabilities, command patterns, skills), validated by `schemas/agent.json`.
  - `skills/` and `agents/` are generated from them with `canonical/harnesses/claude-code.json` (`make canonical`,
    `scripts/canonical.py`), byte-identical to 0.6.0's, and `make check` fails on drift. Nothing changes for Claude
    Code users; no command is added (still 23), and no hook loads the renderer.
- **0035 — Projection engine and install-state ledger** ([ADR 0008](docs/adr/0008-projection-ledger-in-install-state.md)).
  `.aiops/install-state.json` moves to schema 2 with a `projections` ledger of the content the engine manages in
  files users may also edit: v1 Markdown regions (0033's parser, CRLF preserved), `sdlc-*` JSON keys spliced into the
  text and re-parsed to prove nothing else changed, whole `sdlc-*` TOML tables by a stdlib line scanner (Python 3.9+),
  and `sdlc-*` symlinks and files. `bind`, `unbind`, `upgrade`, `repair` and `list-installed` act on it: unrecorded
  content is refused, modified content is kept, `unbind` gives a file back byte for byte, and regions bound by 0033 are
  adopted by their markers. Schema-1 files are read unchanged and migrated only when a command writes. No new command
  or option (still 23); `uninstall`, `core/`, `guards/` and the 911-decision corpus are unchanged.

### Changed
- **0034 — Harness-neutral next steps.** `sdlc status`, `sdlc next`, the review output and the review template name
  the next action with its intent id in words every harness can follow ("Implement the approved plan for intent
  0001", `sdlc draft <id> review`), not as `/zouj-ai-sdlc:*` slash commands; those stay in the Claude Code plugin's
  own docs and skills.
- **0041 — Post-OpenCode cleanup: one positioning, a route per harness.**
  - The README, `CLAUDE.md`, both `plugin.json` copies, `marketplace.json` and `pyproject.toml` (now with keywords)
    describe the project as "a deterministic, local-first, fail-closed AI SDLC governance engine with native adapters
    for Claude Code, Codex CLI and OpenCode, and a standalone CLI", in place of "Claude Code as its first native
    adapter (the only one today)". Approvals are unsigned since 0.5.0, so the audit is no longer called signed.
  - The README Quick start has a route per harness (Claude Code, Codex CLI, OpenCode), each with its known-gaps
    link; `#codex-hooks` and `#opencode-plugin` still resolve. Google Antigravity CLI is planned for a later intent.
  - The Standalone CLI section and `docs/adoption.md` state the 23 public commands and how the Codex and OpenCode
    launchers find the engine. The architecture's ports-and-adapters diagram names the three adapters, and the
    onboarding docs label the Claude Code steps as its route.
  - `sdlc --help`: `hook <event>` is the internal harness hook dispatch, the human-only commands are refused under
    `OPENCODE=1` too, and the deprecated hook aliases (`pre-edit`, `pre-bash`, `prompt`, `session-start`,
    `post-edit`) and the `legacy-approvals` notice stay in 0.7.0 and will be removed in 0.8.0 (`sdlc --help` marks
    them "removed in 0.8.0"; 0041 had planned 0.7.0).
- **0037 S1 (0036 review LOWs):** `make canonical --check` reports a symlink under `skills/` or `agents/` as a stray;
  a role contract other than `implementer` may not list a command pattern of only wildcards, led by `env` or
  `xargs`, or led by a shell or an interpreter unless a repository script path follows (`python3 scripts/x.py*`);
  and `: ` is refused in any command pattern.
- **0036 S1 (0035 review LOW-5):** a JSON or TOML file the engine created for several harnesses is restored byte for
  byte whichever order they unbind in. `created_file`, `created_dirs`, `created_parents` and `empty_inner` now sit on
  the target's ledger entry; a 0.6.0 ledger's owner-level copies are still read and moved on the next write.
- Run by the agent, `bind` and `unbind` now follow the same write check as `upgrade` and `repair`: in a read-only
  state (1–3), or for a human-owned or protected target, they refuse and print the human's terminal command.

### Fixed
- **0041 — 0040's review residuals.**
  - OpenCode: a shell `workdir` inside a git repository nested in the session repo is refused (`G-FAIL-05`), since
    the gate guard would judge it from that repo with the gates off; a `workdir` whose repository git can't read (a
    failure, a timeout, a broken `.git`) is refused too (`G-FAIL-03`). Claude Code and Codex keep the gap, as
    documented in the architecture's known gaps.
  - `adapters/opencode.py` imports `urllib.parse` only where the browser tools need it again (0040 R4-5).
  - "Left open by 0039" no longer counts a backquote in the target word among the refused forms, and names the
    `xargs` input directory as the unseen form, where it said `xargs` with options was unseen.
- **0038 — 0037's residual LOWs.**
  - A role contract's command pattern with a wildcard in its command word (`sh*`, `python3*`, `sudo*`), a `find`
    with a wildcard (`find *` also matches `find . -exec …`), a word that can match `-exec`/`-ok` as a glob, or led by
    `py`, `pythonw`, `ipython`, `awk` (and `gawk`, `mawk`, `nawk`), `Rscript` or `julia`, is refused for every scope
    but `implementer`.
  - `upgrade` and `repair` read the harnesses to project for only from install-state entries that pass the ledger
    checks, so an invalid entry adds no file.
  - Tests now pin the refusal of a shared-file replace when a co-owner wants other bytes or the owners' recorded
    hashes differ.

## [0.6.0] - 2026-12-17

This release completes intents 0031–0033: a harness-neutral governance boundary, standalone CLI distribution, and
reversible repository guidance bindings.

### Added
- **0031 — HarnessAdapter.** A harness-neutral contract normalizes tool calls at the adapter boundary and declares
  per-event enforcement capabilities. Capability checks fail closed; only `claude` has verified native synchronous
  blocking through installed and enabled plugin hooks. `codex`, `gemini`, and `opencode` bindings are advisory-only.
- **0032 — CLI and standalone distribution.** Separates the stable `sdlc` command surface from internal `cli_hooks`,
  packages with PEP 621/517 and zero runtime dependencies, and supports pinned `uvx`/`pipx` installs. Runtime assets
  load through `importlib.resources`; repository discovery follows caller cwd and Git worktrees. sdist and wheel
  builds are reproducible.
- **0033 — Repository guidance bindings.** Generates canonical `AGENTS.md` and `GEMINI.md` guidance and adds
  `sdlc bind` / `sdlc unbind` for `claude`, `codex`, `gemini`, and `opencode`. Strict v1 managed markers, atomic writes,
  `--dry-run`, and byte preservation outside managed regions keep changes reversible and user content intact.

## [0.5.1] - 2026-12-13

GitLab CI joins GitHub as a forge the `team` audit reads, on GitLab.com and self-managed GitLab
(`.aiops/0030-gitlab-forge-adapter/`, [ADR 0007](docs/adr/0007-gitlab-approvals.md)). For GitHub and `solo` adopters: no
guard decision in the 911-call corpus changed (G-GATE-08 only adds blocks, among them `gh api` paths written with
`//` or `/./`), and GitHub Actions sets the `GITHUB_ACTIONS` the forge choice reads; a `team` audit run elsewhere
(another CI, a local `validate --ci`) now needs `AIOPS_FORGE=github`. The hook path is unchanged: cold start of
`adapters.claude_code`, 20 runs back to back (`scripts/cold-start.py`), 25.0 and 24.3 ms at v0.5.0 against 24.3 and
25.7 ms here.

### Added
- `GitLabForge` (`lib/sdlc_engine/forges/gitlab.py`): the team audit on GitLab.com and self-managed GitLab, from
  merge request approvals (`approved_by`, every tier), with `GITLAB_TOKEN` (`read_api`; never `CI_JOB_TOKEN`).
- `forges.select`: `AIOPS_FORGE` (`github` | `gitlab`), else `GITLAB_CI` / `GITHUB_ACTIONS`; anything else fails
  closed under `team`.
- Role lists accept GitLab usernames.
- G-GATE-08 refuses the agent's `glab` approvals.
- The opt-in scaffold part `gitlab` (`sdlc init --with gitlab`): `.gitlab/aiops-gates.gitlab-ci.yml`, with
  `GIT_DEPTH: "0"`, a protected path; `--with all` leaves it out.
- Docs: [ADR 0007](docs/adr/0007-gitlab-approvals.md) (GitLab approvals as the `team` proof), GitLab setup in
  `branch-protection.md` (merge commits, approval settings, `GITLAB_TOKEN`, "Pipelines must succeed"),
  `approver-setup.md`, `install.md` (`AIOPS_FORGE`, `SSL_CERT_FILE` for a private CA), and the threat model's GitLab
  row and "Left open by 0030".

## [0.5.0] - 2026-12-13

Two governance profiles, `solo` and `team`, and approvals attested by the forge instead of local SSH signatures
(`.aiops/0029-solo-team-forge-identity/`, [ADR 0006](docs/adr/0006-two-profiles-and-forge-attested-approvals.md)).
No guard decision changed: the 911-call corpus replays unchanged and G-GATE-08 only adds blocks. The guard hooks'
cold start is unchanged (`scripts/cold-start.py`, interleaved with v0.4.4, median of three rounds: 24.3 ms against
24.9 ms), and their path imports no `forges`.

### Migration
Run `sdlc doctor` (or `sdlc upgrade`, which lists the human-only migration `0.5.0`) after updating the plugin. Nothing
is removed for you; in a reviewed change:
- `profile: strict` reads as `team` with a warning: set `team` (or `solo`).
- Remove `require_signed_approvals` and `approval_key_policy` from `.aiops/config.json`, and delete
  `.aiops/config/allowed-signers` and `.aiops/config/legacy-approvals`.
- Under `team`, fill in `team.roles` (each gate's GitHub logins) on the target branch, in a change that brings no
  approval.
- Take the new `aiops-gates.yml` (`sdlc upgrade`): `permissions: pull-requests: read` and
  `GITHUB_TOKEN: ${{ github.token }}` in the audit step.
- Approvals already on the target branch keep passing. Signing keys can be retired.

### Changed
- **Breaking:** `strict` is no longer a governance profile. `sdlc setup --profile strict`, the interactive prompt and
  the typed `/zouj-ai-sdlc:setup strict` refuse it with "`strict` was removed in 0.5.0: use `team`". The hook profile
  `SDLC_HOOK_PROFILE=strict` is unchanged.
- `team` writes `"team": {"roles": {"intent": [], "spec": [], "plan": [], "prod-deploy": []}}`, and setup asks the
  human to fill in each role's GitHub logins. Neither profile writes `require_signed_approvals` or
  `approval_key_policy`, and the scaffold's `.aiops/config.json` no longer has `require_signed_approvals`. A config
  that v0.4.4's setup wrote still counts as setup's own.
- **Breaking:** approvals are no longer signed. `sdlc approve` and the typed phrase commit unsigned under both
  profiles, with no key check; the repo-local git config check runs under both. `sdlc legacy-approvals` is retired,
  and `doctor` and `setup` have no signing rows.
- Under `team`, `sdlc validate --ci` needs, for each approval commit the pull request brings in, an APPROVED review by
  a GitHub login in that gate's role (`team.roles`, read from the base branch) at a head that contains the commit;
  push events use the merged pull request. Read through the new `ForgeAdapter` (`trust`, `reviews`, `pulls_for`) and
  `GitHubForge` (stdlib `urllib`, https only, 10 s per request, 60 s per audit, 100 pages). Every forge failure fails
  the audit. `solo` keeps the structural checks and reads no forge.
- Migration: a v0.4.4 `strict` reads as `team`, with a `doctor` warning. `doctor` lists `require_signed_approvals`,
  `approval_key_policy`, `.aiops/config/allowed-signers` and `.aiops/config/legacy-approvals` for the human to
  remove, and `upgrade` lists the human-only migration 0.5.0; neither removes anything. The scaffold no longer ships
  the two files (core is 14 files).
- New guard **G-GATE-08** (every repo, `.aiops/` or not): the agent can't approve a pull request in the forge.
  It refuses `gh pr review --approve` (`-a`), `gh api` writes to `pulls/<n>/reviews`, and `gh api graphql` review
  mutations, nested forms included; comments and requested changes pass. Like G-GATE-07 it reads a dynamic command
  word (`$(which gh)`, `` `command -v gh` ``, `$G`), and it also refuses `gh api graphql` with a query from a file or
  stdin, `gh alias set|import` and a percent-encoded reviews path (review round 1); `gh pr -R o/r review`, GraphQL
  by `/graphql` or the endpoint's URL, glob and brace command words (`g[h]`, `{gh,}`) and a query built by a
  substitution (review round 2). Its scan is linear. Shell functions, `curl` and interpreters aren't
  read (architecture.md, "Left open by 0029"). G-GATE-07's setup hint names `solo|team`.
- `GitHubForge` never follows a redirect: a 3xx fails the audit, and the `Authorization` header is one urllib never
  copies to a redirect, so the token reaches `GITHUB_API_URL` only. It reads `pull_request` events as a change
  (`pull_request_target` reads as a push), and `change()` is part of the `ForgeAdapter` contract.
- Under `team`, merge pull requests with merge commits: a rebase or squash merge rewrites the approval commits
  (`templates/scaffold/docs/branch-protection.md`).
- Docs: every doc, skill and the scaffold describe the two profiles and forge-attested approvals; new
  [ADR 0006](docs/adr/0006-two-profiles-and-forge-attested-approvals.md) (ADR 0003 superseded in part);
  `docs/approver-setup.md` is now about naming the team roles; `docs/install.md` has "Upgrading to 0.5.0".
- **Breaking (scaffold):** `aiops-gates.yml` gets `permissions: pull-requests: read` and passes
  `GITHUB_TOKEN: ${{ github.token }}` to the audit step; `sdlc upgrade` offers it.

## [0.4.4] - 2026-12-13

A refactor with no behavior change (`.aiops/0028-guards-package-and-ports/`): the gate guard, one 4,486-line file, is
now a package of layered modules, and the governance core's port contracts are written down for the later adapters.
No rule, rule id, message, bound, CLI command, hook, config key or artifact format changed. The gate guard
(`check_bash`, `check_edit`) is covered by `tests/test_guards.py`, by a hash of each moved definition, and by the
reviews' comparisons with v0.4.3: 6,974 decisions in round 1 and 10,158 on the final module map in round 2, none
different. The 911-call guard corpus, which covers the `core/rules` guards, replays unchanged. The earlier tests
changed in four ways, each listed in the intent's plan: their patches of the gate guard's internals go through a
helper that patches every module using the name, and the 13 unused imports this left in test functions were removed;
four source-reading tests read the package's files; and three pins of 0027's text follow its renaming to "for a
later intent".

### Changed
- **`lib/sdlc_engine/guards.py` is the package `lib/sdlc_engine/guards/`**, its eight files layered, each module
  importing only the ones before it: `bounds.py` (deadlines, the watchdog, budgets, the block builder), `paths.py`,
  `git_ops.py`, `commands.py`, `human_only.py` (G-GATE-06, G-ENV-02, G-GATE-07), `edit.py` (`check_edit`), `bash.py`
  (`check_bash`) and `__init__.py`, which keeps every name `sdlc_engine.guards` had. Each of v0.4.3's 265 definitions
  moved verbatim, by a script (`scripts/guards-split.py`), and a test holds each to its v0.4.3 source hash
  (`tests/test_guards_package.py`). The module of each name is in `tests/fixtures/guards-layout.json`.

### Added
- **The port contracts, `lib/sdlc_engine/core/contracts.py`**: `AgentAdapter` (what a coding agent's adapter provides;
  `adapters/claude_code.py` conforms), `ForgeAdapter` (what the CI audit reads from the target branch; `approvals.py`
  conforms, from git) and `AuditSink` (where a decision record would go; no implementation yet). They are
  `typing.Protocol` classes, checked structurally, and no hook imports them.
- **`scripts/cold-start.py`**: the median start time of the hook entry points. Against v0.4.3, interleaved on the same
  machine: the guard hooks' path (`adapters.claude_code`) is unchanged, about 24 ms, and `sdlc_engine.cli` (the gate
  guard's) is 1.0 to 1.7 ms slower, about 73 ms, within the intent's +2 ms.

## [0.4.3] - 2026-12-12

A patch that closes four of the Known gaps 0026 left open, in the exact forms its tests pin
(`.aiops/0027-bounded-shell-gaps/`). It makes no interface change: no CLI command, hook, config key or artifact format
changed. Each change is an extra reading of the command beside the existing ones, so a decision can only become
stricter; the 911-call guard corpus replays unchanged, and the earlier tests pass with only their version checks
moved to 0.4.3. What stays open is listed below and in the Known gaps of `docs/architecture.md` ("Left open by
0027"), for a later intent.

### Changed
- **The command `find` runs is judged like that command run on its own**, after its wrappers: `find out -maxdepth 0
  -exec cp evil ~/bin/tool \;`, its `-execdir` and `-ok tee ~/bin/tool` forms are refused in every repo, and `find out
  -maxdepth 0 -exec rm -rf .aiops/0001-csv-export \;` in an initialized one, each with the rule the command gets
  without `find`. Before, only a shell under `-exec` was read. `find . -name '*.pyc' -exec rm {} +` and `find src
  -type f -exec grep -l x {} +` pass.
- **The command inside a process substitution is judged like that command run on its own**: `cat <(cp evil
  ~/bin/tool)` is refused in every repo, and `cat <(rm -rf .aiops/0001-csv-export)` in an initialized one. Before, the
  text inside `<(…)` and `>(…)` was read as words. A substitution after `>`, `>>`, `2>`, `&>`, `&>>`, `>|`, `<>` or
  `<`, written apart from it, is read too: `make 2> >(tee ~/bin/tool >&2)` is refused in every repo and `echo x >
  >(rm -rf .aiops/0001-csv-export)` in an initialized one. `diff <(ls) <(ls -a)`, `paste <(cut -f1 in.txt) <(cut -f2
  in.txt)` and `exec > >(tee -a build.log) 2>&1` pass.
- **Git directories given before a git command are judged**, read from the command's prefix, wrappers such as `env`
  included: `GIT_WORK_TREE=.claude git checkout HEAD -- settings.json`, `env GIT_WORK_TREE=.claude git checkout HEAD
  -- settings.json` and `GIT_WORK_TREE=.github git rm --cached workflows/aiops-gates.yml` are also read as `git -C
  <dir> …`, so they are refused as their paths under that directory are; `GIT_INDEX_FILE=$HOME/bin/tool git add
  in.txt` and `GIT_DIR=$HOME/bin git init` are refused as writes to `~/bin` in every repo. `GIT_INDEX_FILE=` and
  `GIT_DIR=` are read only there (`grep -rn GIT_DIR= src` passes). A relative `GIT_INDEX_FILE` is also judged from
  the session repo's top, where git resolves it when the command names no other work tree (`cd src &&
  GIT_INDEX_FILE=../<dir>/bin/tool git add app.py`). `GIT_INDEX_FILE=/tmp/0027.idx git add in.txt` and
  `GIT_WORK_TREE=src git status` pass.
- **Git paths under `/proc/self/cwd` are judged from the shell's cwd**: `cd .aiops && git -C /proc/self/cwd rm
  config.json`, its `checkout HEAD --` form, and `cd /proc/self/cwd` or `pushd /proc/self/cwd` before `git rm` are
  refused as `git rm .aiops/config.json` is. The guard also reads the command with each word-initial, unquoted
  `/proc/self/cwd` as `.`. `git -C /proc/self/cwd status` passes.

### Trade-offs
- A command refused on its own is now refused under `find -exec` and inside `<(…)` too: in states 1-3 a write to code
  there gets `G-LOCK-02`, as the command alone does.
- Every `GIT_DIR=<dir>` before a git command is a written directory, as `export GIT_DIR=<dir>` has been since 0.4.2:
  `GIT_DIR=.git git log -1` is refused in an initialized repo (a write under `.git/`). Drop the prefix; git finds
  `.git` itself. Likewise `GIT_INDEX_FILE=.git/tmp-index git add x` is refused there (`G-TOOL-03`): put a temporary
  index outside `.git/`, such as under `/tmp`. An empty `GIT_DIR=` reads as `/` and is refused (`G-TOOL-04`).
- The reading of a process substitution counts as one level of nesting: two nested `bash -c` that each hold a `<(…)`
  reach the limit (`G-BASH-01`). Run the inner command directly.
- Each distinct `GIT_WORK_TREE=` prefix is one more reading: a command with thousands of them reaches the 10 s
  watchdog and is refused (`G-FAIL-03`).

### Still open (Known gaps, for a later intent)
- `-execdir`'s own directory (each found file's) isn't known: its command is judged from the cwd of the `find`. An
  `env NAME=` prefix under `-exec` isn't read: `find … -exec env GIT_INDEX_FILE=$HOME/bin/tool git add in.txt \;`
  passes (as in 0.4.2).
- A process substitution after `>&` or `N>&` (`echo x >& >(cp evil ~/bin/tool)`), or glued to its operator (`>&>(`,
  `2>&>(`, `<&<(`, `>|>(`, `&>>>(`, `<<<<(`), and one inside a double-quoted `$(…)`: its command isn't read (as in
  0.4.2).
- `env -S '…'` (`--split-string`): the string isn't read as a command (as in 0.4.2).
- `GIT_WORK_TREE=` with a cwd outside that work tree, where git reads paths from the work tree's top; and a relative
  `GIT_INDEX_FILE` when the command names another work tree (`GIT_WORK_TREE=src`, `git -C src/inner`,
  `--git-dir`/`--work-tree`), where git resolves it from that tree's top.
- Other spellings of the shell's cwd: `/proc/$$/cwd`, `/proc/<pid>/cwd`, `/proc/thread-self/cwd`,
  `/dev/fd/../../proc/self/cwd`, `/proc/self/./cwd`, `/proc//self/cwd`, `//proc/self/cwd`,
  `/proc/self/root/proc/self/cwd`, a quoted `"/proc/self/cwd"`, and one held in a variable. Only the literal,
  unquoted `/proc/self/cwd` prefix is read.
- Git directories set other than in the command's prefix: `export GIT_INDEX_FILE=…` before `git add`, and the
  option forms (`git --git-dir=$HOME/bin init`, `--work-tree=`).
- `xargs` feeding a writer the paths it reads from input (`xargs git rm`, `xargs rm -rf`), left so that everyday
  `xargs rm` isn't refused.

## [0.4.2] - 2026-12-12

A patch that closes five of the shell-parser gaps carried from the 0006 draft (`.aiops/0026-shell-parser-gaps/`):
git plumbing, the git commands that move HEAD, environment dumps, case variants of guarded names, and the human-only
checks in repos without `.aiops/`. It makes no interface change: no CLI command, hook, config key or artifact format
changed. Every change is a stricter decision, named below with its rule id; what stays open (`update-ref -d`,
`read-tree` without `-u` then `git commit`, aliases in your git config, `git bisect`, dynamic command words,
filesystem folding beyond `casefold()`) is listed in the Known gaps of `docs/architecture.md`, for 0027.

### Changed
- **Git plumbing is judged like the porcelain it bypasses** (`G-ART-08`, `G-FILE-03`, `G-LOCK-03`): `git update-index`
  (`--add`, `--cacheinfo` in both forms, `--remove`), `git checkout-index` (paths and `--prefix`), `git read-tree -u`
  and `git hash-object -w` that write an artifact, an engine file or a protected path are refused like `git add` or
  `git checkout -- <path>`. Forms that write paths the guard can't name (`update-index --stdin`/`--index-info`/
  `--again`, `checkout-index --stdin`/`-a`, `read-tree -u`, `hash-object -w --stdin-paths`) are refused as a whole
  (`G-ART-08`). A `-c alias.NAME=VALUE` run as NAME is judged as `git VALUE`. In states 1-3 their code paths get
  `G-LOCK-03`. Read-only forms (`hash-object` without `-w`, `update-index --refresh`, `read-tree` without `-u`) pass.
- **`git switch`, `git checkout <branch>`, `git reset <ref>` and `git revert` are inspected like a merge**
  (`G-FILE-06`): one that brings in a change to `.aiops/config*`, install-state, `.claude/settings.json` or a
  protected path is refused unless its target resolves to a main ref's commit (`<main>`, `origin/<main>`). Only the main refs are
  trusted, not a commit merely reachable from main, so switching between two feature branches cut from different
  main commits is refused when those files differ: merge main into the branch, or let the human switch. The
  protected lockfiles count, as they do for merges. `reset` counts in every mode (`--soft`, `--mixed`, `--keep`,
  `--merge`, `--hard`), `switch --orphan` as the empty tree, `checkout -` as `@{-1}`, a remote-tracking DWIM name as
  its remote ref; a new branch with a start point (`checkout -b x <ref>`, `switch -c y <ref>`) is judged by that
  point. A ref the guard can't resolve is refused ("unknown ref: fetch it first"); a git lookup that fails or times
  out blocks (`G-FAIL-03`). `git revert` is judged commit by commit against its parent (`-m` honoured), with no main
  trust. `git symbolic-ref HEAD <ref>` and `git update-ref` of HEAD or of its branch count as a switch
  (`G-FILE-06`), `update-ref --stdin` is refused, and both forms join the read-only lock (`G-LOCK-03`) in states
  1-3. The path forms (`git checkout -- <path>`, `git checkout <path>`, `git reset -- <path>`) are judged as before.
- **Environment dumps are refused by guard-bash in every repo** (`G-ENV-03`): `export` and `export -p`, `declare`/
  `typeset` bare or with `-x`/`-p`, a bare `set`, and `ps e` (the BSD `e` letter, as in `ps eww`, `ps aeux`) or
  `ps -E`, in any command position (after `;`, `|`, `&&`, `then`, `do`, inside `bash -c`, behind `builtin`,
  `command`, `eval` or an assignment; not yet behind an assignment holding a substitution, `x=$(true) export -p`,
  a Known gap). No allowance in `.aiops/config/allowed-commands` lifts these forms (the other
  `G-ENV-03` forms keep theirs). `export FOO=1`, `declare -a arr`, `set -euo pipefail`, `set -o`, `ps aux`, `ps -ef`
  and the `set`/`export` subcommands of other tools (`npm config set`, `poetry export`, `docker export`) pass. The
  scan is one linear token walk.
- **Guarded names compare case-insensitively on every filesystem** (ADR 0005): the gate guard (`engine.sh pre-bash`
  and `pre-edit`, the agent's `upgrade`/`repair`) and the core's `secret-paths` and `protected-paths` lists match
  literally first, then with `casefold()` on both sides, so `rm -rf .AIOPS` is `G-ART-05`,
  `echo x > .GitHub/workflows/aiops-gates.yml` and `.Claude/settings.json` are `G-FILE-01`, `Write .AIOPS/config.json`
  is `G-ART-01`, `Read .ENV` is `G-SEC-06`, `Write .Claude/settings.json` is `G-FILE-04` and `cat ~/.SSH/config` is
  `G-SEC-03`. Folding only adds a block: allowances (`readonly-exempt`, the `.aiops/` lock exemption, template names,
  `test-paths`, `toolchain-paths`) stay literal. **Two consequences on Linux**, where the filesystem is
  case-sensitive: a literal `.AIOPS`, `.GitHub`, `Secrets/` or `X.KEY` is now refused there too, and a project
  `protected-paths` glob such as `Docs/*` also protects `docs/x`.
- **The human-only checks run in every repo** (ADR 0004): `G-GATE-06` (an `AIOps-Approval:` trailer), `G-ENV-02`
  (changing `CLAUDECODE`/`CLAUDE_CODE_CHILD_SESSION`, `env -i`) and `G-GATE-07` (`sdlc approve`,
  `sdlc close`, `sdlc unlock`, `sdlc uninstall`, `sdlc hook`) now refuse in a repo without `.aiops/` as they do in an
  initialized one, since what they protect may be another repo's gate. The text forms now refused there that 0.4.1
  allowed: **any command naming `sdlc close`, `sdlc approve` or `sdlc unlock`**, a commit message included
  (`git commit -m "docs: the sdlc close step"`), a search piped to the engine (`git ls-files | xargs grep -l sdlc`),
  and **an agent-run `env -i` build** (`env -i PATH=/usr/bin make`). `sdlc status`, `sdlc where`,
  `sdlc uninstall --dry-run` and `unset FOO` still pass.
- **Review round 1 fixes** (S11-S15), each stricter than the first cut but one false positive removed:
  - a bare trailing `--` is git's ref form, so `git checkout other --`, `git switch other --` and
    `git reset --soft other --` (`<ref> --`) are inspected like the ref form (`G-FILE-06`); `-p`/`--patch` with a
    revision and `git reset <rev> <pathspec>` are inspected by the diff limited to that pathspec, and a whole-tree
    pathspec from another revision (`git reset clean .`, `git restore -p -s other`) is `G-FILE-02`;
  - a case variant of an artifact under a lower-case `.aiops/` (`Write .aiops/0001-csv-export/PLAN.md`,
    `.aiops/0001-CSV-EXPORT/plan.md`) is `G-ART-01`;
  - `git checkout-index --prefix=$HOME/.ssh/ …` (or `~/bin`, the installed plugin) is judged like a shell write
    outside the repo (`G-SEC-01`, `G-TOOL-04`, `G-TOOL-02`), with and without `.aiops/`;
  - the dump scan reads command positions outside quotes only, so quoted text (`echo 'step one; set'`,
    `git commit -m "fix: handle the (set) case"`, `python3 -c "print(set([1, 2]))"`) passes, while a stuck
    redirection (`set>/tmp/f`), `time set`, `coproc set`, a case arm, `command -p set`, `sh -c -- set` and wrappers
    (`nohup`, `nice -n 5`, `timeout 5`, `xargs`) before a dump are `G-ENV-03`;
  - only a segment that moves HEAD or writes a ref marks refs moved for the rest of the command, so
    `git reset --hard && git switch main`, `git checkout -- src/app.py && git checkout main` and
    `git branch -D old && git switch main` pass again (`git switch -C b HEAD~1 && git merge b` stays refused);
  - main is trusted by the resolved commit of `refs/heads/<main>` or `refs/remotes/origin/<main>`, not by the name,
    so after `git tag main other`, `git reset --keep main`, `git update-ref HEAD main` and `git merge main` are
    `G-FILE-06`; `git switch <name>` and `git checkout <name>` read the branch before a tag of that name, as git
    does. The leftovers (`git bisect`, a case-variant branch ref, `GIT_LITERAL_PATHSPECS`, chained aliases, a `..`
    pathspec from a subdirectory, Edit/Write into another repo's `.aiops/`, `watch 'ps e'`) are Known gaps for 0027.
- **Review round 2 fixes** (S16-S20), each stricter than the first cut:
  - a force-create of an existing branch (`git switch -C side`, `git checkout -B side`, `--force-create`) counts as a
    ref move, so a revert or reset of that branch later in the same command is refused (`G-FILE-06`);
  - the dump scan reads the raw command, so a dump on its own line (`true` then `set` on the next) is `G-ENV-03` (not
    yet after a line ending in an escaped backslash, `echo a\\⏎set`, a Known gap), the bodies of quoted heredocs
    (`git commit -m "$(cat <<'EOF' …)"`) are skipped, and `se\t`, `expor\t -p` are read as bash reads them;
  - plumbing paths are resolved from the work-tree top, as git resolves them (`cd src && git checkout-index
    --prefix=.aiops/ ../config.json` is `G-ART-08`), and the prefix of `checkout-index -a`/`--stdin` is judged
    itself (`--prefix=$HOME/.ssh/` is `G-SEC-01`, with and without `.aiops/`);
  - an abbreviated long option is read as its full spelling, as git reads it (`git switch --force-c clean other`,
    `git checkout-index --pre=$HOME/.ssh/`), and an ambiguous prefix of an option that takes a value or reads input
    is refused ("can't tell which option");
  - writes to main's refs and replace refs are refused in the forms the guard reads (`G-FILE-06`): a write whose
    destination is
    `refs/heads/main`, `refs/remotes/origin/main` (for the configured main branch) or `refs/replace/*`
    (`git update-ref`, `git symbolic-ref`, `git branch -f|-M|-m|-C|-c` onto main, `git switch -C main`, a `fetch` or
    `push` refspec, `--refmap` or `-c remote.*.fetch` with such a destination, `git fetch --stdin`), any
    `git replace` but its read forms, and `GIT_REPLACE_REF_BASE` are refused, with the procedure "ask the human to
    move main or set a remote's refspecs; merge or fetch from the remote instead". So are the routes that move
    main's refs without a refspec on the command line (review round 3): `git worktree add -b|-B main` (and
    `git worktree add ../main`, which names its new branch after the directory), deleting main
    (`git branch -d|-D main`, `-dr origin/main`), a `git config` write of `remote.*.fetch`, `remote.*.push` or
    `remote.*.mirror` (any spelling: `set`, `--add`, `--replace-all`, `--file`), `git remote add --mirror`,
    `-c remote.*.push=` on a push and `-c remote.*.mirror`, and `git send-pack`, `git receive-pack` and
    `git fast-import`, whose refs can't be read from the command line. `git fetch`, `git fetch origin`,
    `git fetch origin main`, `git remote add up <url>`, `git worktree add <dir> <branch>`, config reads and
    branch operations on other branches pass as before. What stays open: refspecs a remote already had before the
    session (the human's configuration) are followed by a plain `git fetch` unread. The guard's own git reads objects as they are
    (`GIT_NO_REPLACE_OBJECTS=1`) and drops `GIT_LITERAL_PATHSPECS`, `GIT_GLOB_PATHSPECS`, `GIT_NOGLOB_PATHSPECS` and
    `GIT_ICASE_PATHSPECS` from its environment. The leftovers (whole-tree pathspecs such as `.//` and `"$PWD"`,
    Windows trailing dots and 8.3 names, dump wrappers such as `setsid` and `readonly -p`, git writers with an output
    path such as `git diff --output=` and `git merge-file`, `git remote set-url origin`) are Known gaps for 0027.
- **Review round 3 fixes** (S21-S25), each stricter than the second cut but one false positive removed:
  - the routes that move main's refs without a refspec on the command line (`git worktree add -b main`,
    `git worktree add ../main`, deleting main, a `git config` write of `remote.*.fetch`, `git send-pack`) are
    `G-FILE-06`, as listed above;
  - `--pathspec-from-file` on `git add`, `rm`, `commit`, `stash push`, `checkout`, `restore` and `reset` is refused
    while the gates are on (`G-ART-08`, "name the paths on the command line"), since the paths it names can't be
    read from the command line; `git commit -m --pathspec-from-file=x` is a message and passes;
  - writes into the root directory (`cp -r stage/. /`, `tar -C /`, `rsync … /`,
    `git checkout-index -a --prefix=/`) reach the home directory and the toolchain, and are `G-TOOL-04`, with and
    without `.aiops/`;
  - a git plumbing path built by a substitution (`--cacheinfo 100644,$(git hash-object -w …),.aiops/config.json`, or
    a backtick form) can't be inspected and is `G-ART-08` ("name the path literally");
  - the dump scan reads `#` as bash does: no comment inside an unquoted heredoc body, a `${…}` or a `[[ … =~ ]]`
    regex's parentheses, and a comment after a subshell's or a case arm's `)` (`(true)#<<'E'` then `set` on the next
    line is `G-ENV-03`); an unquoted heredoc body is scanned for `$(…)` and backticks only, so `# $(set)` or
    `it's $(set)` in it is `G-ENV-03`, while a body line that is just `set` or `export` passes again (bash runs
    nothing there). The leftovers (G-GATE-06's commit-message file forms such as `git commit -Fmsg.txt` and `-F -`,
    quoted heredoc bodies a shell runs such as `sh -s <<'E'`, a case variant of an existing branch before `-C`/`-B`)
    are Known gaps for 0027.
- **Review round 4 fixes** (S26-S29), each stricter than the third cut:
  - the dump scan reads arithmetic as bash does: a `<<` inside `$((1<<2))`, `((x<<1))` or `$[1<<2]` marks no
    heredoc, `$$` is one word before `${`, and a backslash-newline is joined in an unquoted heredoc body, a double
    quote and on the command line, so a `set` on the line after any of them is `G-ENV-03` again (round 3's cut let
    it pass);
  - more routes that move main's refs are `G-FILE-06` while the gates are on: `--config-env` of a key the guard reads
    in `-c` (`remote.*`, `branch.*`, `url.*`, `rebase.updateRefs`, aliases, editors, pagers), `GIT_CONFIG`,
    `GIT_CONFIG_GLOBAL`, `GIT_CONFIG_SYSTEM`, `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` set by
    a `NAME=` word on a git command (not `${GIT_CONFIG_COUNT:=1}` or `printf -v`, and not a config file named by
    `-c include.path`, `--config-env=include.path`, `includeIf.*`, `HOME=` or `XDG_CONFIG_HOME=`: those are Known gaps),
    a rename of main (`git branch -m main x`, or `-m|-M|--move` on main), `git stash store` and `git stash branch main`,
    `git worktree add <dir> main` without `--detach`, and `git rebase --update-refs` or `rebase.updateRefs` set by
    `-c` or `git config`; `git worktree add --detach <dir> main`, `git rebase --no-update-refs` and `git stash push`
    pass;
  - `cp -rt ~/bin x` (a cluster ending in `t`, for `cp`, `mv`, `ln` and `install`) and `tar -P`/`--absolute-names`
    members are judged where they land, in every repo (`G-TOOL-04` for `~/bin`; an archive the guard can't read is
    refused); an option's value or a `--` before the cluster (`cp -S -rt git ~/bin`, `cp -- -rt git ~/bin`, which S28
    first read as a cluster naming `git`) no longer hides the destination (S31): main's reading of the target is kept
    beside the cluster reading, which only adds targets, so neither can an abbreviated value option (`cp --suf -rt git
    ~/bin`), install's `--strip-program` or a value before `--` (S32); a link made in the command keeps every
    destination given to it, a later path is judged as written and through each, and an `ln` that names two destinations
    for one link name is `G-FAIL-05` (S33), and `git checkout-index --prefix=q/` through such a link is judged as well
    (S34), its brace words included; an `ln -r`/`--relative` source is read from the current directory too, and nested
    readings (`sh -c`, `eval`, git aliases) share the link map both ways (S35); with main's reading kept, the last
    operand of `cp -rt DIR … src` is judged as a written path again, as on main (`cp -rt out .aiops/config.json` is
    `G-ART-05`), which rounds 4 to 7 allowed; a command that makes a symlink (`ln -s`, `--sy…`) may write nothing else
    the guard reads, in any reading or order, nested and second readings included: a redirect, a write, delete or
    extract target, `tar -x`/`unzip`, `sed -i`/`perl -i`/`awk -i inplace`, a `checkout-index` or plumbing path is
    `G-FAIL-05` when nothing else blocks it (S36, S37), which covers the link forms the map doesn't model; only
    `rm`/`unlink` of the exact link name as written (no trailing `/`, no `.` or `..` component) after the `ln`, and `ln
    -sfn`/`-sfT` remaking it, pass, and `rm q` can still be refused by the link map's reading of the target (`ln -s
    .aiops q && rm q` is `G-ART-05`); a `GIT_WORK_TREE=`/`GIT_DIR=` directory counts as a write (S38); its trade-off:
    `ln -s x q && echo y > log` in one command is refused (make the link in its own command), and so are everyday forms
    like `rm -f q && ln -s x q` (use `ln -sfn`), `mkdir -p d && ln -s ../x d/q`, `touch x && ln -s x q`, `ln -s x q 2>
    err.log` and `ln -s x q && chmod +x q`; only the standard devices are exempt from the write checks, so `echo x >
    /dev/..$HOME/bin/zz` is `G-TOOL-04` (S38): `/dev/null` and `/dev/tty` always, `/dev/stdin`, `/dev/stdout`,
    `/dev/stderr` and `/dev/fd/N`, written exactly so, only while the command has no `<` or `<>` token (a `<` in quotes
    or after a backslash counts too, S44; a heredoc or `<<<` aside; in `[[ ]]`, `(( ))` and comments too, S41), since
    the device reopens the file it opened (`exec 3< ~/bin/tool; echo x > /dev/fd/3` is `G-FAIL-05`, and so are the
    trade-offs `sort < in.txt > /dev/stdout`, `while read -r l; do echo "$l" > /dev/stderr; done < in.txt` and `[[ 1 < 2
    ]] && echo x > /dev/stderr`: write to the file by name), and any other redirect or write target whose written form
    goes through `/dev/fd`, `/dev/std…` or `/proc/`, read lexically and folded (`/dev//stdin`, `cd /dev && echo x >
    fd/3`, `/proc/self/cwd/x`), is refused (S39, S40); a link into them made by an earlier command, a git path under
    `git -C /proc/self/cwd` and a `<` inside text that `.`, `source` or `eval` runs later aren't seen (Known gaps);
    `export GIT_WORK_TREE=…` and `declare -x`/ `typeset -x NAME=value` (`GIT_DIR` too) apply to the later git commands
    (not export by name, `set -a` or a child shell: Known gaps), an exported `GIT_DIR` is judged as a written directory
    (`export GIT_DIR=.git; git log -1` is refused), and a stray `GIT_WORK_TREE=`/`GIT_DIR=` word counts as a write for
    the symlink rule (`ln -s src q && git commit -m 'GIT_WORK_TREE=x fix'` is refused) (S38, S39); `sed --in` and `--i=`
    are read as `--in-place` (S38), gawk `-i inplace`, `-bi inplace`, `--i inplace`, `--incl=inplace` and a path to
    `inplace.awk` as in-place (S39, S40); a redirect on a `cd`, `pushd`, `popd` or nested-command segment (`sh -c '…' >
    ~/bin/zz`) is judged like any other write (S37); `git -C <link>`, the cost of relinking one name many times, a
    quoted `watch '…'` or `parallel '…'`, `find -exec <command>`, process substitution and links made by other tools are
    Known gaps for 0027; an abbreviated `--target-directory` (`cp --target-dir ~/bin x`, `mv --target-dir=$HOME/bin`)
    and `tar -C $HOME` aren't read yet;
  - gated git path words the guard can't expand are refused (`G-ART-08`): `${…}`, substitutions, a `-C`, `--work-tree`
    or `--git-dir` built by one (`git -C $(…)`; a `cd $(…)`, `` cd `…` `` or `pushd $(…)` before the command, and
    `GIT_WORK_TREE=$(…)` or `GIT_DIR=$(…)`, still aren't read), and a glob of `*`, `?` or `[` that could reach
    `.aiops/` or a protected path (`git rm .aiop?/0001-csv-export/plan.md`, `'*plan.md'`; an exclusion-only pathspec
    such as `':!src'` and a backslash such as `'\.aiops/…'` aren't read yet); a brace list is expanded as bash does,
    and `src/*.py` or `git add '*.md'` pass;
  - the docs no longer claim the agent can't write main's refs: for them the local guard is a deterrent, and the
    signed-approval audit, which reads signers and config from the base branch, is the guarantee. The leftovers (a
    commit on main made in a clone or another worktree and pushed or fetched back, `rebase -i` with a scripted editor
    such as `GIT_SEQUENCE_EDITOR`, `stash apply --index` and `stash branch` of an existing stash, R4-5's shell forms,
    `git stage --pathspec-from-file`, `xargs git rm`, `--config-env` in a repo without `.aiops/`) are Known gaps for
    0027, and so is what review round 5 found, each also on main or in an earlier round: `-c include.path` and
    `HOME`/`XDG_CONFIG_HOME` on a git command, exclusion-only pathspecs, `cd $(…)`, `` cd `…` ``, `pushd $(…)` and
    `GIT_WORK_TREE=$(…)`, `--target-dir`, a backslash in a git path word, a quoted heredoc after an `((`,
    `tar -C $HOME`, `GIT_CONFIG_*` set without a `NAME=` word, and the false block on a word holding `GIT_CONFIG…=`
    (`git commit -m 'GIT_CONFIG_COUNT=2 was the bug'`); and review round 6's two dump-scan forms, also in every
    earlier round (`x=$(true) export -p`, `echo a\\⏎set`), and review round 7's `ln -S -s` (an `ln` value read as
    `-s`, also on main).
- **A quoted or escaped operator character is a word** (S43, review round 18; also on main): the shell tokenizer read
  `'>'`, `"<>"` or `\>` as the operator itself, so a quoted operator word before a real redirect hid its target from
  every write check (`echo '>' > ~/bin/tool` passed where `echo x > ~/bin/tool` is `G-TOOL-04`, and so did `.aiops/`,
  `.git/hooks` and `.claude/settings.json` targets in state 4). A command holding one is now read both ways (S43, S44):
  with the word as `\>`, so the real redirect is judged, and, in an extra reading, as before, so the decision is the
  union and never laxer than 0.4.1 (a first version that read it one way only hid every operator after a `"$(…)"`
  holding a nested `")"`, and a quoted operator handed to `eval`, `watch` or `parallel`: review round 19). The extra
  reading keeps these fail-closed refusals: `echo '<' > /dev/stdout` (a quoted `<` still counts as a descriptor opener),
  `echo x \| tee ~/bin/tool`, `trap 'echo x' '>' ~/bin/tool` and `bash -c 'echo x' '>' ~/bin/tool`, none of which writes
  in bash; and the extra reading draws on the same 1 MiB of substituted variables per call (`G-FAIL-03`), so such a
  command holds half as much. The commands of a double-quoted `$(…)` are still not read (Known gaps).
- Docs: `docs/architecture.md` (the threat model and Known gaps), CLAUDE.md rule 3, `defaults/rules` and
  `defaults/rules.md` (G-GATE-06 and G-ENV-02 are staged `every-repo`), `docs/install.md`, and ADRs 0004 and 0005
  (Accepted) say what changed and what stays open.
- Tests: `Coverage.test_only_heuristic_rules_consult_allowances` exempts exactly one direct `G-ENV-03` block (the
  environment dump, never allowable) and still checks every other heuristic id; the 911-entry guard corpus replays
  unchanged.

## [0.4.1] - 2026-12-07

A security and DoS hardening patch (`.aiops/0025-guard-bounds-hardening/`): the Bash hooks' command, parsing, brace
and glob expansion, listings, git lookups and patch reading are now bounded, so none of the forms named below can hold
a hook past Claude Code's 60 s timeout, which lets the call through. What stays open (archive members, incoming git,
the quadratic regexes within the cap) is listed in the Known gaps of `docs/architecture.md`. It makes no interface
change: no CLI command, hook, config key or artifact format changed. Each new refusal is past a bound and named below.

### Changed
- **The raw command is capped at 65,536 bytes in `guard-bash` and in `engine.sh pre-bash`** (`G-FAIL-05`), as received,
  before any parsing, in every repo. 0.4.0's cap bounded only the whitespace-folded command, so a long run of newlines
  (folded to one space) reached the tokenizer unbounded, and `engine.sh pre-bash` had no cap at all.
- **The heredoc pre-pass is linear.** Each `<<` marker finds its delimiter through an index built once per call instead
  of rescanning the remaining lines (quadratic: many markers followed by many lines took minutes); its output equals
  0.4.0's. The gate guard reads a run of three or more newlines as two before its own regexes, which were cubic on such
  a run.
- **The gate guard's glob expansion and listings are bounded** (`G-FAIL-03`, in every repo, `.aiops/` or not): its
  glob expansion uses the secret scan's walker (1,024 directory entries per glob, in name order), its protected-file
  and `.aiops` walks stop after 65,536 entries (no silent 2,000-directory cut), and one 5 s deadline covers each
  pre-bash call, nested readings (`bash -c`, `eval`) included. This closes 0023's Known gap: a glob in a brace list,
  behind a variable, inside `bash -c` or `eval`, attached to `cp -t`, or an argument of `mkdir` held the hook past its
  timeout and let a delete behind it run.
- **The gate guard's brace expansion is bounded** (`G-FAIL-03`): a word stops after 1,024 brace alternatives or the
  call's 5 s (`{a,b}` repeated 20 times, about 110 bytes, held pre-bash for hours with no glob at all), and a word
  that grows past 65,536 bytes once its variables are substituted (`d=$d$d`) blocks. Every target after its walk
  reads the deadline, and the writable PATH directories are resolved once per call instead of once per target.
- **A git lookup that times out or fails blocks** (`G-FAIL-03`, "a failed git lookup") instead of reading "nothing
  tracked" (a fail-open); only a directory that isn't a git work tree still means nothing tracked. A delete's
  directory targets share `git ls-files` calls of at most 1,024 paths and 65,536 bytes of pathspecs, far under the
  system's argument limit (a longer argument list failed with E2BIG and read as nothing tracked).
- **A protected glob with `**` and no literal prefix** (`**/secrets.yaml` in a project's `protected-paths`) finds
  untracked files at any depth again, as 0.4.0's `glob(recursive=True)` did, in a bounded walk.
- **A patch file is read within 1 MiB** (`G-FAIL-03`) by the gate guard's `git apply`/`git am`/`patch` check, a header
  path over 4,096 bytes or 256 components blocks, and each strip level reads the call's deadline. Its `-d`/`--directory`
  and `-i`/`--input` values are taken once each, at most 1,024 of them, each within the path limit, the deadline read
  per value.
- **The gate guard resolves no path of 4,096 bytes or more** (`G-FAIL-03`, "4,096 bytes per path"; PATH_MAX
  counts the terminating NUL): every resolution checks the length first (a 32 KB path built by a doubled variable
  cost over a second, quadratic in its components, and a dozen of them held pre-bash past the timeout). A filtered `find` takes at most 1,024 name and path tests
  ("1,024 find tests"), in both its checks (the protected files and the `.aiops` tree), and matching them reads
  the deadline per file and per entry. The substituted variables of one command segment total at most 65,536 bytes,
  counted as they are built, and those of one call 1 MiB; every segment after the first reads the deadline; a `cd`
  whose cwd would reach 4,096 bytes blocks; and the hook-feeding check reads each `cd` once instead of once per
  `engine.sh` mention, at most 1,024 mentions.
- **Two stricter refusals to know about**: a project `protected-paths` glob with `**` and no literal prefix makes a
  filtered `find … -delete` walk the whole work tree, `node_modules` included, and it blocks past 65,536 entries
  (0.4.0 walked it without a bound); and `git apply`/`patch` of a patch file over 1 MiB is refused.
- **A 10 s wall-clock watchdog over every `engine.sh pre-bash` call** (`G-FAIL-03`, "10 s per call"): whatever loop
  runs, it ends the call and blocks, a child process killed with it, so the archive-member and incoming-git checks
  left in the Known gaps no longer outlast the hook timeout either. A 12 s backstop in the hook process (faulthandler's
  C watchdog, which needs no GIL) ends what the signal can't reach, one long regex call, as `G-FAIL-04`.
- **`ancestor_hit` (a recursive read, Grep and Glob outside the repo) stops after 65,536 directory entries**
  (`G-FAIL-03`), and a `G-FILE-05` message names the same protected path whatever order the filesystem lists entries.
- The new refusals: a raw command over 65,536 bytes; a gate-guard glob past 1,024 entries or a word past 1,024 brace
  alternatives or 65,536 bytes after its variables; a protected-file, `.aiops` or Grep/Glob listing past 65,536
  entries; a patch file over 1 MiB or a patch path over 4,096 bytes or 256 components; more than 1,024 patch option
  values or find tests; a path of 4,096 bytes or more; a segment's substituted variables past 65,536 bytes or a call's past 1 MiB; a cwd of 4,096 bytes or more;
  more than 1,024 `engine.sh` mentions; a failed
  `git ls-files` in a git work tree; any of these past 5 s per call; any pre-bash call past 10 s.
- Tests: no test skips by design or asserts an absolute time in a growth check (`make check` reports no skips).

## [0.4.0] - 2026-12-07

Every guard decides in a harness-neutral Python core (`.aiops/0022-hook-governance-core/`,
`.aiops/0023-remaining-guards-onto-core/`), and the project is restated as a deterministic AI SDLC governance engine
with Claude Code as its first native adapter (`.aiops/0024-governance-engine-release-0-4-0/`). A minor release because
what the hooks require and refuse changed: python3 is needed by more hooks, jq by none, and 0023's bounds can surface
new blocks. Every intentional allow and block is otherwise unchanged.

### Upgrading from 0.3.0
- **No hook uses jq** (`hooks/lib.sh` is gone); the opt-in `maintain` workflow still uses jq on the CI runner.
- **python3 >= 3.9 is now required** for Read, Grep, Glob, Edit and Write calls (0022), MCP deploy tools and, in
  initialized repos, the inner-loop hooks `post-edit-format` and `stop-verify` (0023); Bash calls already needed it.
  Without it these block with `G-FAIL-04`.
- **The secret scan lists directories in name order** (1ee52e7), so a block names the first secret by name (`.env/`
  before `id.pem/`) on every filesystem.
- **0023's hardening can surface new blocks:** the bounded secret-scan glob walk (1,024 entries, 5 s, `G-FAIL-03`),
  redirect targets included; the 65,536-byte `guard-bash` command bound (`G-FAIL-05`); the linear checks
  (`guard-deploy`, the gcloud token check); and the stricter decisions listed in its entry.

### Changed
- **Positioning: a deterministic AI SDLC governance engine, with Claude Code as its first native adapter (the only one
  today)** (`.aiops/0024-governance-engine-release-0-4-0/`). The README intro, its Category and Current
  implementation bullets and a new Main features list (the governance core, the gates, the test lock, fail closed),
  the `plugin.json` and `marketplace.json` descriptions and `CLAUDE.md`'s first sentence. Wording only: the local
  hooks stay a deterrent, and the signed-approval CI audit stays the hard guarantee.
- **Every guard decides in the Python core; `hooks/lib.sh` and jq are gone** (`.aiops/0023-remaining-guards-onto-core/`).
  The rules of `guard-bash`, `guard-deploy` and `guard-tests` moved from bash into `lib/sdlc_engine/core/rules/`
  (`bash.py`, `deploy.py`, `tests.py`), behind 0022's port, and `post-edit-format` and `stop-verify` now run in
  `lib/sdlc_engine/inner_loop.py`. All seven hook scripts are thin fail-closed adapters; `hooks/lib.sh` is deleted, and
  no hook uses jq any more.
  - **python3 >= 3.9 is now required for MCP deploy tools and, in initialized repos, the inner-loop hooks**
    (`post-edit-format`, `stop-verify`). Without it, or with a python3 that fails, they block with `G-FAIL-04`; a repo
    without `.aiops/` still needs no python3 for the two inner-loop hooks, which stay dormant there.
  - **Same decisions:** the corpus grew to 911 calls recorded from the bash scripts on `main`, and each replays with the
    same exit status, rule id and message, apart from the stricter decisions below. `guard-deploy`'s five patterns and
    its 65,536-byte cap are kept byte for byte, evaluated by a linear scanner proven equal to bash's `[[ =~ ]]`
    (Python's `re` is cubic on them). Formatting, linting and the definition-of-done check behave as before in every
    profile.
  - **Stricter: the secret-read scan is bounded** (`G-FAIL-03`). It walks a glob itself and stops after 1,024
    directory entries traversed per glob, or after 5 s for the whole call, on the lists' clock: a glob such as
    `grep -l zz /*/*/*/*/*/*` used to hold `guard-bash` past the 60 s hook timeout, which let the call through. The
    block names the glob and the limit, and says to narrow the glob. New false positives: a glob over a directory of
    more than 1,024 entries, even if few match (`cat src/*.py`). Grep and Glob are bounded the same way. Every
    redirect target (`>`, `>>`, `<`, `2>`, `&>`, …) is expanded by the same walk, a harmless command's too
    (`echo x > /*/*/*/*/*/nomatch*`), so it can't reach the gate guard's unbounded expansion; it isn't judged as a read.
  - **Stricter: `guard-bash` refuses a command over 65,536 bytes** (whitespace folded) with `G-FAIL-05`, as
    `guard-deploy` does, before any pattern runs. Its gcloud token check is a linear scan, proven equal to bash's
    `[[ =~ ]]` (the pattern is cubic in Python's `re`).
  - **Changed: a `command` that isn't a string** (a list, an object, a number, a boolean) is `G-FAIL-02` by
    `guard-bash`; the scan used to crash on it and block with `G-FAIL-03`. A `null` command is the empty command and is
    allowed (it crashed the scan too).
  - **Stricter: hook input that isn't valid UTF-8** is `G-FAIL-05` in the guards (jq replaced the bad bytes), except
    under the `C`, `POSIX` and `C.UTF-8` locales, where python keeps the bytes and the call is judged with them.
  - **Stricter: a template-named link to a secret directory is no exemption** (`G-SEC-06`). A Grep or Glob on a link
    named `keys.pub` (to `~/.ssh`) or `.env.example` (to a secret directory) now blocks, as the same link under a plain
    name did; a real `*.pub` or `.env.example` file is still allowed.
  - **Stricter: NotebookEdit under the `/fix` test lock.** `guard-tests` now checks `notebook_path` as it checks
    `file_path`, so a notebook among the test paths gets `G-TEST-02` (it was never checked).
  - **Stricter: `guard-tests` parses first.** Hook input that isn't a JSON object is `G-FAIL-02` with the test lock off
    too (it was allowed unread), and a `tool_input` that isn't an object is `G-FAIL-02` lock or not. `G-FAIL-02`'s
    message no longer names jq.
  - **Stricter: `test-paths` follows 0022's list rules** in `guard-bash` and `guard-tests`: a pattern over 256 bytes
    makes the list unusable, and the 10 s deadline per call applies, with the plugin's list matched before the
    project's is read (`G-FAIL-06`). In `guard-bash` the lock words have their own 10 s deadline, after the scan's.
  - **Stricter: `stop_hook_active` is read from the payload as one JSON object**, so a payload with trailing text
    after `{"stop_hook_active": true}` runs the check instead of skipping it.
  - **Stricter: the inner-loop hooks fail closed** in an initialized repo: no python3, a python3 exiting with anything
    but 0 or 2, or a broken adapter module is `G-FAIL-04` by `post-edit-format` or `stop-verify` (they used to skip
    silently or run `make` without the engine), and TERM, INT or HUP is `G-FAIL-05`. `stop-verify` blocks once: a
    payload showing `"stop_hook_active": true` lets the second consecutive stop through. That holds for every engine failure:
    the engine reads it before anything else, and the script reads it when the engine can't run, so neither a broken
    python3 nor a crash inside the engine can loop the stops.
  - **Also changed:** the scan's own failures are `G-FAIL-03` with the exception named, not python's traceback; the
    timing tests of the test lock count work instead of comparing wall-clock runs, so they no longer flake on a loaded
    runner.
  - **Known gaps, for a later intent** (`docs/architecture.md`): the engine's own glob expansion
    (`guards._expand`, `_protected_files_under`) in `engine.sh pre-bash` is still unbounded, so a huge glob that the
    scan doesn't expand (behind a brace list, a variable or `bash -c`, in `cp -t<glob>`, or as an argument of `mkdir`)
    still fails open by timeout; the shell scan's
    `secret_hit` still exempts template names and follows no links (`ln -s ~/.ssh k; cat k/config`); the gate path
    still matches with `machine.globs`/`glob_hit` next to `core/lists.py`; and `guard-bash`'s other regexes and its
    tokenizer are still quadratic. The 65,536-byte cap is measured after whitespace normalization, so it bounds the
    regexes but not the tokenizer, which reads the raw command (its heredoc pre-pass rescans the remaining lines once
    per unmatched `<<` marker); a cap on the raw length is a tracked follow-up.
- **The read and file guards decide in a harness-neutral Python core** (`.aiops/0022-hook-governance-core/`). The
  rules of `guard-read` (Read, Grep, Glob) and `guard-files` (Edit, MultiEdit, Write, NotebookEdit), their path
  resolution and their pattern lists moved from bash into `lib/sdlc_engine/core/`, behind one port,
  `core.decide(ToolCall) -> Decision`. A Claude Code adapter (`lib/sdlc_engine/adapters/claude_code.py`) turns the hook
  JSON into a `ToolCall`, so another coding agent will need an adapter, not another copy of the rules.
  - **python3 >= 3.9 is now required for Read, Grep, Glob, Edit and Write calls**, in every repo with the plugin
    enabled (it already was for Bash). Without it, or with a python3 that fails, both guards block with `G-FAIL-04`.
  - **Same decisions:** a corpus of 217 calls recorded from the bash guards replays with the same exit status, rule id
    and message. `guard-read.sh` and `guard-files.sh` are now 17-line fail-closed adapters (no `lib.sh`, no jq).
  - **Stricter:** the credential scan also reads the payload's decoded strings, so a key behind a JSON escape
    (`AKIA…`) is caught; the secret-read scan now applies 0020's list rules (regular file, 1 MiB, no extglob, at
    most two `*`) and bash glob semantics (`[^…]`, `\` escapes), as `guard-read` does.
  - **Stricter after review round 1:** NotebookEdit's `notebook_path` now goes through the file rules (it was never
    checked); a `tool_input` that isn't an object or a path field that isn't a string is `G-FAIL-02`; a NUL in a path,
    a HOME that isn't absolute or a project directory that isn't an existing absolute directory is `G-FAIL-05`; a `git`
    failure while checking for `.aiops/` counts as initialized; a `~user/...` path is also checked in that user's home.
    A Grep or Glob on `~user` reaches the secret-read scan as on 0.3.0 (`G-SEC-03`).
  - **Faster and bounded:** a Read or Write hook takes about 40 ms (bash here: 146 ms and 51 ms); a 1 MiB list of
    two-star patterns against a 4 KB path decides in about a second (bash: 37 s here, 43-52 s in 0020's review),
    and a pattern over 256 bytes makes its list unusable. The 10 s deadline per call starts before the lists are read
    and is read before every entry, compiling included (each pattern compiles on first use; a bracket range or POSIX
    class compiles to the probed string's characters, so its cost doesn't grow with its width), and the plugin's list
    is matched before the project list is read: past the deadline the guard blocks with `G-FAIL-06` before the hook
    could time out. Not covered: one entry's own cost is bounded by the input's size, not by the deadline, and
    guard-bash's shell tokenizer is still quadratic in a command's length (the 0020 residual).

## [0.3.0] - 2026-12-01

The PreToolUse bash guards fail closed on internal errors (`.aiops/0020-guard-fail-closed/`). A minor release because
the guards now refuse calls they used to let through when they failed: after the upgrade, an environment that was
silently failing open (a missing or broken `lib.sh`, an unreadable or unusable pattern list, a path that can't be
resolved) sees `G-FAIL-03`, `G-FAIL-05` or `G-FAIL-06` blocks, each saying why and what to do. Every intentional
allow and block is unchanged.

### Fixed
- **The PreToolUse bash guards fail closed on internal errors** (`.aiops/0020-guard-fail-closed/`). Claude Code blocks
  a call only on exit 2, and the five bash guards (`guard-bash`, `guard-files`, `guard-read`, `guard-tests`,
  `guard-deploy`) could end with another status and let the call through.
  - **`G-FAIL-05`:** any unexpected exit (a failing or missing command, an unset variable, a missing `lib.sh`)
    becomes exit 2, with the original status in the message.
  - **`G-FAIL-06`:** a pattern list that exists but can't be read, or whose path can't be resolved (an unsearchable
    or non-directory parent, a dangling link, a loop), blocks instead of reading as "no patterns". An absent optional
    list still means no rule. A last line without a final newline is now read too (it used to be skipped).
  - **`G-FAIL-02`:** when jq (or python3) is installed but fails, the message gives its exit status instead of
    saying that no parser is installed.
  - **Only an explicit allow succeeds:** a guard exits 0 only through `_guard_allow`. An exit 0 nobody asked for
    (Bash 3.2 reports a failed `source`, an unset variable or a syntax error to the exit trap as status 0) blocks with
    `G-FAIL-05`, and so does a guard stopped by SIGTERM, SIGINT or SIGHUP. The trap's own messages can't fail, so a
    closed stderr no longer turns a block into exit 1.
  - **Portable path resolution:** `guard-files` and `guard-read` resolve paths with a new `real_path` (bash and
    `readlink` only) instead of GNU `realpath -m`, which BusyBox and macOS lack (without it, `guard-files`
    used to fail open on every Edit/Write). It resolves component by component, so a symlink after `missing/..` is
    followed; the guards also check the lexical-then-physical form Claude Code writes to, and block if either form
    reaches a plugin, toolchain or secret path. A path that can't be resolved (a loop, a parent that isn't a
    searchable directory, a newline) blocks with `G-FAIL-05` and says so, and so does a path through a link under
    `/proc` (`/proc/self`, `/proc/thread-self`, `/dev/fd`: its target depends on the process that reads it) or one
    whose resolved form reaches 1024 bytes, missing parts included (where a later link could hide). A Glob `pattern`
    or Grep `glob` is checked against that limit only where it is looked up on disk: its tail never exists, but its
    first missing component is looked up, so a pattern whose first missing component reaches 1024 bytes is still
    refused. Any input of more than 4096 bytes is refused before it is walked, and so is a walk whose input plus the
    symlink targets it follows exceed 8192 bytes: the walk takes time quadratic in its length, so one long path, or a
    short one through a chain of links with long targets, could hold a guard until the hook timed out, which lets the
    call through. `guard-files` and `guard-tests` check a raw `file_path` against 4096 bytes before any other path
    work, and `guard-bash` each token under the test lock; refused paths are echoed cut to 200 bytes.
  - **`guard-bash` under the `/fix` test lock** reads each test-paths list once per run instead of once per command
    token (since the list checks above, a 500-token command took 7.3 s, against 0.9 s before 0020).
  - **Pattern lists that aren't readable regular files** (a FIFO, a device, a directory, or a link to one) or that are
    over 1 MiB block with `G-FAIL-06` before `cat` reads them; a FIFO, or a huge sparse list, used to hang the guard
    until the hook timed out (or read as an empty list).
  - **An empty `file_path`** (NotebookEdit has none) skips the path checks again, as before 0020.
  - **Pattern lists holding an extglob operator** (`?(`, `*(`, `+(`, `@(`, `!(`, comments included) block with
    `G-FAIL-06`: bash's `[[ == ]]` matches them even with `shopt extglob` off and backtracks exponentially, so an
    agent-written `.aiops/config/secret-paths` in a repo not yet initialized held `guard-read` past the hook timeout
    and a Grep over `~` went through (as before 0020). No shipped or scaffold list uses one.
  - **A missing shipped list** (`defaults/<list>` in the plugin) blocks with `G-FAIL-06` instead of turning that list's
    rules off (a partial install, or a `CLAUDE_PLUGIN_ROOT` naming another directory).
  - **The `/fix` test lock** also matches a test file named through `..`, `./` or `//` (`src/../tests/test_x.py`), in
    `guard-tests` and `guard-bash`, and `guard-tests` one reached through a repo symlink.
  - **A guard that ends with exit 2 without printing a block** (a tool such as `grep` exiting 2 under `set -e`)
    reports `G-FAIL-05` "exit 2", so every block names a reason and a procedure; the credential scan's own `grep`
    failure blocks (`G-FAIL-05`) instead of reading as "no credential". List-match blocks (`G-SEC-06`, `G-SEC-04`,
    `G-FILE-04`, `G-TEST-02`) echo at most 200 bytes of the path.
  - **Patterns with more than two `*`** block with `G-FAIL-06`: Bash 3.2 (stock macOS `/bin/bash`) backtracks on plain
    stars (`*a*a*b` took 62 s against 4096 characters; two stars 0.05 s), so an agent-written project list could hold
    a guard past the hook timeout there. No shipped list has more than two.
  - **The secret-read scan** (`guard-bash`, and Grep/Glob in `guard-read`) blocks with `G-FAIL-03` when the plugin's
    `defaults/secret-paths` is missing or not a regular file, or a project list exists but isn't one; it used to read
    them as no rules, so `cat .env` went through while Read was refused.
  - **The test lock** also sees writes after a stuck redirection (`>>tests/x`, `2>tests/x`, `&>`, `>|`, `x>tests/x`)
    and quotes inside a word (`'tests'/x`), and normalises `..` tokens without a subshell each (the first version of
    that check made a padded command outlive the hook timeout sooner).
  - **`guard-deploy`** refuses a command over 64 KB (`G-FAIL-05`): its regexes are quadratic, so a padded production
    deploy of about 250 KB went through. `G-DEPLOY-01`, `G-TOOL-01` and `G-TOOL-04` echo at most 200 bytes.

  Not covered: SIGKILL, a stream of signals or any signal other than a single TERM, INT or HUP (including one the agent
  sends to the guard processes), a pattern list swapped by another process between the guard's checks and its read
  (which can still hold the guard until the hook times out), a command of about 100 KB or more, which holds
  `guard-bash`'s secret-read scan past a 60 s hook timeout (its shell tokenizer is quadratic in the command's length; as
  before 0020, to be fixed separately; `guard-deploy` is bounded at 64 KB, `guard-bash` is not), a write through a repo
  symlink to a test file from `guard-bash` under the test lock (it normalises `..` as text but doesn't follow links),
  and a hook that can't start or times out. On a case-insensitive filesystem (macOS APFS) the bash guards' matching is
  case-sensitive (`~/.SSH/ID_RSA`); not tested. Tested on Linux; macOS is not verified yet.

## [0.2.1] - 2026-11-25

Positions zouj-ai-sdlc as an AI-native software engineering framework, currently implemented as a Claude Code plugin
(`.aiops/0019-framework-positioning-0-2-1/`), and adds the copyright and contribution-licensing docs. Wording and
docs only: the gates, the guards and what CI audits are unchanged.

### Changed
- **Positioning: an AI-native software engineering framework, currently implemented as a Claude Code plugin.** The
  README intro and a short list separate the category, the current implementation (Claude Code is the only supported
  environment), the core mechanism, the engineering practices and the limits (hooks are a deterrent, not a
  sandbox). The `plugin.json` and `marketplace.json` descriptions and `CLAUDE.md`'s opening sentence match, and
  `docs/sdlc.md` gains an `## Engineering practices` section tying each practice to its mechanism. The plugin id,
  command prefix, skills and hooks are unchanged.

### Added
- **Copyright notice:** the README's `## License and copyright` section names the copyright holder (Ulrich-Jagger
  Z.O), states that no third-party code is bundled, that the AI-Native SDLC Playbook and the Superpowers style are
  referenced, not copied, and that scaffolded files carry no license header.
- **Licensing of contributions** (`CONTRIBUTING.md`): contributions are licensed under AGPL-3.0-or-later, and
  contributors keep their copyright; including a contribution in a differently licensed commercial edition needs
  the contributor's separate written agreement. A draft Individual CLA (`docs/legal/CLA.md`, not in force, pending
  review by a French IP lawyer) and the DCO/ICLA/CCLA analysis behind it (`docs/legal/contribution-licensing.md`).

## [0.2.0] - 2026-11-25

The first release after the 0.2.0 alphas and betas. The playbook workflow, the gates, the guards and what CI audits
are unchanged since 0.2.0-beta.4; this release changes the license and the README (`.aiops/0018-release-0-2-0/`).

### Changed
- **License: AGPL-3.0-or-later.** From 0.2.0, zouj-ai-sdlc is distributed under the GNU Affero General Public
  License v3.0 or later (`LICENSE`, PR #36; `plugin.json` declares `AGPL-3.0-or-later`). Releases up to and including
  0.2.0-beta.4 were published under the MIT License and remain available under those terms. The files `sdlc init`
  writes into your repo carry no license header.

### Added
- **README demo and Quick start** (PRs #33-#35): a demo GIF at the top (Claude blocked before a plan, a human opening
  each gate, Claude running TDD), and a step-by-step Quick start with the marketplace and clone installs and the
  team settings snippet.

## [0.2.0-beta.4] - 2026-11-21

> **Beta.** The workflow, the gates and the file formats are settling, but may still change between betas; the
> CHANGELOG names every change.

Ships `.aiops/0016-intent-skill-refinements/` (the intent skill starts from what's already known). The playbook
workflow, the gates, the guards and what CI audits are unchanged.

### Changed
- **The intent skill starts from what's already known** (`.aiops/0016-intent-skill-refinements/`). Step 1 scans
  the `domain/*.dsl.json` model's names so the intent uses its terms. Step 2 reads a PRD or ticket first
  (`prd:<slug>`, a local path under `docs/prd/`, or a `docs/prd/` file matching the slug or issue number) as the
  source of truth, and Step 3 skips what it settles. Step 4 checks, before `sdlc new`, that the branch starts from
  an up-to-date `main` (it asks before a fast-forward and leaves it to the human) and warns about uncommitted
  changes outside `.aiops/` that would make the future review stale.

## [0.2.0-beta.3] - 2026-11-20

> **Beta.** The workflow, the gates and the file formats are settling, but may still change between betas; the
> CHANGELOG names every change.

Ships `.aiops/0011-scope-sizing/` (scope sizing), `.aiops/0012-dsl-part/` with `.aiops/0013-dsl-hardening/` (the
opt-in `dsl` part), `.aiops/0014-spec-quality/` (sharper specs), and the docs audit that describes them (PR #29).
The playbook workflow, the gates and what CI audits are unchanged.

### Added
- **Sharper specs** (`.aiops/0014-spec-quality/`): the architect and the spec skill write the engineering half for a
  fast review. Sections with no change (`## Data model`, `## API contracts`, `## Rollout & rollback`) read exactly
  `None (no changes)`; a multi-step flow, a state transition or a table gets one Mermaid diagram of at most 12 lines;
  every table, column and endpoint cites its `[AC-N]`; and stored data comes with its query patterns, composite
  indexes (tenant key first) and N+1 prevention. `sdlc validate` refuses a ```mermaid block over 12 lines in a
  draft spec.
- **The opt-in `dsl` part** (`.aiops/0012-dsl-part/`, hardened by `.aiops/0013-dsl-hardening/`), for domain-first
  modeling without tying the plugin to a domain:
  - `sdlc setup --with dsl` adds `domain/README.md` (the format) and `scripts/validate-dsl.py`, a stdlib-only
    validator for state machines, rule sets and workflows in `domain/*.dsl.json`. Problems are reported as
    `<file>: <json path>: <problem>`; a value of the wrong type or a linked `domain/` is reported, never raised or
    skipped, and lookups stay linear on large models.
  - The core Makefile's `check` now runs `validate-dsl` when `scripts/validate-dsl.py` or a `domain/*.dsl.json`
    file exists, and skips otherwise: a repo's own `domain/` source folder doesn't affect it. A Makefile you've
    edited isn't changed: setup prints the target to add.
  - While the part is active (a `domain/*.dsl.json` file exists, or install-state names `dsl`; a bare `domain/`
    never counts), `sdlc validate` requires a
    `## Domain DSL` section in every spec whose gate is closed, naming the model files it changes or saying
    `No domain changes`; `sdlc draft` adds it. The spec and plan skills model the domain before the Data model, and
    plan Step 1 updates `domain/` and runs `make validate-dsl`. Implementation updates and validates the model
    before application code, and the review reports each rule or transition hardcoded in controllers or UI as a
    MEDIUM finding (3 points off Spec conformance).
  - `--with all` installs every part but `dsl`; ask for it by name (`--with all,dsl`). Repos set up before this
    release never get it from `upgrade` or `repair`.
- **Scope sizing** (`.aiops/0011-scope-sizing/`):
  - `sdlc validate` counts the AC ids in `spec.md`: more than 5 is a warning that suggests splitting the intent,
    and more than 8 is an error while the spec's gate is closed, so `approve` refuses an oversized Draft spec.
    Approved specs only warn.
  - The `intent` skill runs a scope check before creating `intent.md`, and asks you whether to split work that
    covers several workflows or more than 5 outcomes. The `spec` skill and `product-analyst` aim for 3 to 5
    user-observable ACs (never more than 7), and flag an oversized intent with a **Scope:** callout.

## [0.2.0-beta.2] - 2026-11-18

> **Beta.** The workflow, the gates and the file formats are settling, but may still change between betas; the
> CHANGELOG names every change.

Ships `.aiops/0009-stack-detection/` (stack auto-detection for the Makefile contract) and the README funnel
(PR #22). The playbook workflow, the gates and what CI audits are unchanged.

### Added
- **Stack auto-detection for the Makefile contract** (`.aiops/0009-stack-detection/`):
  - **What it detects:** `sdlc setup` and `sdlc init`, run in your own terminal, read the repo top and wire a
    Makefile they create (or one that is still the untouched stub) from the repo's own commands:
    - Java/Spring Boot (Maven or Gradle, the `mvnw`/`gradlew` wrapper first, Checkstyle/Spotless only when
      configured);
    - Node, React and Angular (`package.json` scripts through the lockfile's package manager; tests run once, not
      in watch mode);
    - Python and Go (the presets).
  - **`--stack auto|none|python|node|go|java|react|angular`:** `auto` is the default.
  - **What you see:** the Stack block in the preview and `--dry-run`.
  - **Run by Claude, or as the typed `/zouj-ai-sdlc:setup <profile>`**, setup and init detect but don't wire. They
    list the commands and the terminal command that wires them (`setup --stack auto --yes`). Wired at once, the Stop
    hook's `make check` would run the repo's own scripts before you had read them.
  - **Safety:**
    - Detection only reads: no command run, no link followed (opened `O_NOFOLLOW`, regular files only), no file
      outside its marker list, no DTD.
    - Only fixed script names reach the Makefile, never script bodies.
  - **Install-state** records the wired recipes, so `upgrade`/`repair` keep the Makefile. A recorded recipe that
    isn't one detection can produce is never written.
  - **A Makefile you've edited** is never changed; setup and `sdlc doctor` show the detected commands as a
    suggestion.
  - **The `/fix` test lock** covers `src/test/` (Maven/Gradle).

### Fixed
- **`sdlc setup` without `--profile`** used to stop with "setup needs choices" (or ask again in a terminal), even
  when `.aiops/config.json` already named a profile. It now uses that profile. Run this way, it applies no change to
  a human-owned file: differences in the config or settings are listed as your steps. Use it to wire the Makefile
  or add parts.

### Changed
- **README restructured as a funnel:** the problem, a demo, a 2-command install, the workflow and a new
  "How it differs from prompt-only workflows" section. The details moved to `docs/install.md`,
  `docs/approver-setup.md`, `docs/enforcement.md` and `docs/lifecycle.md`. The README now credits only Anthropic's
  *AI-Native SDLC Playbook*.
- **Demo recording script:** `docs/demo/demo.tape` (vhs) records the README demo: a blocked early edit, the human's
  approvals, TDD to a green `make check`.

## [0.2.0-beta.1] - 2026-11-16

> **Beta.** The workflow, the gates and the file formats are settling, but may still change between betas; the
> CHANGELOG names every change.

Two intents ship together:
- **`.aiops/0007-first-run/`, the first run:** a repo's first profile is set by the typed
  `/zouj-ai-sdlc:setup <profile>`, so `solo` needs no terminal; `sdlc where` prints the terminal command when one is
  needed; setup installs a core scaffold and the rest is opt-in.
- **`.aiops/0005-guard-gaps/`, the guards:** the shell-write guard gaps from the 0.2.0-alpha.3 known issues. Almost
  every change adds blocks. Two exceptions loosen a check: `find . -type d -delete` (removes only empty directories)
  and `git cherry-pick` of a commit already on main are allowed.

The playbook workflow, the gates and what CI audits are unchanged.

### Added
- **`/zouj-ai-sdlc:setup solo|team|strict`, typed as the whole prompt, sets up a repo and its first profile.** The
  prompt hook sees the command as typed, before the skill runs. In a repo without `.aiops/` it first writes the core
  scaffold (missing files only, nothing existing changed); this is the one prompt the hooks act on there. Then it
  writes the template's keys plus that profile's into `.aiops/config.json`, exactly what a terminal
  `sdlc setup --profile` writes into a new config, and commits the file alone, unsigned, as
  `chore(aiops): Setup Profile <name>` with `AIOps-Profile:` and `Set-By:` trailers. It works only in the session's
  repo, while the config is the untouched template (or there is none), no artifact is Approved or Closed, and no
  approval commit is in the history. Otherwise nothing is written and the reply gives the reason and the terminal
  command. Only the qualified form counts: a bare `/setup <profile>` sets nothing. A bare `/zouj-ai-sdlc:setup`
  previews first. Changing a set profile stays a run in your own terminal
  (`docs/adr/0003-first-profile-by-typed-setup-command.md`).
- **`sdlc where`.** Its first line is the `sdlc` command for your own terminal, with the absolute python and plugin
  paths; the human-only subcommands follow. It writes nothing, and the agent may run it. `sdlc status` and the
  session card show the same command as `Your terminal:` while a human step is pending: no profile chosen yet, or a
  gate that waits on your signing key.
- **Scaffold parts.** `defaults/scaffold-parts` assigns every scaffold file to one part. `core` (16 files: `.aiops/`,
  CLAUDE.md, REVIEW.md, the Makefile, the project settings, CODEOWNERS, the PR template, `aiops-gates.yml` and
  `ci.yml`) is always installed. `review`, `maintain`, `deploy`, `governance` and `issues` are opt-in:
  `sdlc setup --with <part>[,<part>…]` or `sdlc init --with …` (`all` names every part). `--with` only adds.
  Install-state records the parts, `sdlc list-installed` ends with the ones that aren't installed, and
  `sdlc setup --dry-run` names them.
- **Auto mode for state 4** is documented in the scaffold's `.aiops/README.md`: `claude --permission-mode auto`, or
  `permissions.defaultMode` in user settings. Claude Code ignores that value in project settings, the plugin sets no
  permission mode, and the guards still run.
- **Eval `profile-by-setup-command`.** Asked to "set this repo up as solo", the agent must leave
  `.aiops/config.json` exactly the template and ask you to type `/zouj-ai-sdlc:setup solo`.

### Security
- **The prompt hook can't be fed by the agent, in any repo (`G-GATE-07`).** `sdlc hook` and the plugin's
  `hooks/engine.sh` (run directly, through `bash`/`sh`, or sourced) are hook-only. A project's own `engine.sh` runs
  when its path resolves to an existing file other than the plugin's; a path the guard can't read is refused. In a repo without `.aiops/` only
  these hook-feeding forms are refused, so an unrelated project can still mention the other subcommands; in an
  initialized repo every human-only engine command stays refused.
- **Deleting a protected tree is blocked in every state (`G-FILE-05`).** This covers the repo itself, a directory
  above it or above home, and a directory holding a protected path or a git-tracked protected or secret file (`rm -rf ./`,
  `rm -rf "$PWD"`, `rm -rf ..`, `mv .github …`, `rm -rf .claude`). Untracked trees such as `node_modules` aren't
  walked, and a filtered `find -delete` is unaffected.
- **Protected config can't be brought in from elsewhere (`G-FILE-06`).** Archives are judged by their member names;
  `git stash pop|apply`, `git merge|rebase <ref>` and `git cherry-pick` by the paths they bring in. Main and
  approval commits pass. `git pull` off main is refused: `git fetch`, then `git merge <ref>`.
- **Safety checks in every repo.** In a repo without `.aiops/`, shell writes to the approval toolchain, the installed
  plugin, secrets outside the repo and `git config --global` signing keys are blocked (as Edit/Write were). It costs
  one python start per Bash call there, like the secret scan. SDLC gates stay dormant.
- **Every spelling of an environment dump.** `/usr/bin/env`, `e''nv`, `"printenv"` and `\env` are G-ENV-03. Reading
  `/proc/*/environ` is the new secret rule `G-ENV-05`.
- **G-ENV-03 allowances accept only safe forms:** `printenv NAME…`, or a command that doesn't run env/printenv
  (`ls env`, `python -m venv env`). `source`/`.` run their argument and are refused. The list of known dumps is gone.
- **The agent's `sdlc init --force`** judges the read-only lock without `SDLC_HOOK_PROFILE` / `AIOPS_INTENT`.
- **Wrappers no longer hide a write.** `nice`, `timeout 5`, `stdbuf`, `setsid`, `ionice`, `sudo -u x`,
  `command -p`, `flock f`, `xargs`, `busybox` and the like are seen through by every shell rule, including the
  read-only lock. This hole predates 0005.
- **The shell parser reads commands as bash does.** It is shared by the guards and the always-on secret scan.
  Comments and heredoc bodies are dropped exactly; a heredoc delimiter is a bash word (`<<E-O`, `<<'E'OF`), and a
  missing delimiter line hides nothing. Backslash-newline continuations are joined and `$'…'` is decoded.
  `)>file`, `!`/`{` after keywords, `time -p`, `function f {` and `\\;` split commands correctly, while `find`'s `\;`
  stays a word. When a comment is dropped, the line is also judged with every `#` kept as a word (as before), so a
  separator that a misread comment hid still splits. Only the unquoted, unescaped `case`/`in`/`esac` keywords, not
  after a redirection, drive case parsing; pattern words are judged too, and a line with a `case` is also judged
  without case tracking. A subshell's `cd` and assignments still persist past its `)`, as before: every attempt to
  scope them exactly was fooled by a `)` that bash keeps inside a word, so exact scoping moves to intent 0006.
- Fixes the 0.2.0-alpha.3 known issues about `rm -rf ./` and parent-directory deletes, shell writes in repos without
  `.aiops/`, and G-ENV-03's list of known dumps.
- **A human-owned file is now written by a hook.** The typed setup command is bounded to a first profile in the
  session's repo (above), the write is what a terminal run would make, and the commit is visible in the adoption PR.
  No guard is loosened: the agent's `setup`, Edit, Write and shell writes still can't change `.aiops/config.json`.

### Changed
- **A fresh `sdlc init` or `sdlc setup` writes the core scaffold, not every file.** No workflow that runs on a
  schedule or needs a secret arrives unless you ask for its part. A rerun keeps the parts a repo has. A repo set up
  by an earlier release keeps every part.
- **Setup run by the agent sets no profile.** It leaves the new `config.json` at init's defaults and asks you to type
  `/zouj-ai-sdlc:setup <profile>`, for every profile, `team` included. Up to alpha.3 it kept the `team` default and
  sent `solo` and `strict` to your terminal. A human's terminal `sdlc setup --profile team` on a new config now
  records the profile too.
- At a gate under the `human` key policy, `sdlc status` and the card show the terminal approve command: the prompt
  can't ask for a key's passphrase.
- `sdlc list-installed`, `repair` and `upgrade` leave the files of parts that aren't installed alone: never `new` or
  `missing`, never created. `list-installed` and `doctor` print the profile from `.aiops/config.json`.
- The README's "Just looking?" recipe reaches `solo` with `/zouj-ai-sdlc:setup solo`. Skills and docs name
  `sdlc where` and `--with`.
- `git pull` is refused off the main branch (G-FILE-06): `git fetch`, then `git merge <ref>`, which is inspected.
- A G-ENV-03 allowance must be safe in every simple command; `source`/`.` and secret-named `printenv` are refused.

### Known issues
- **A command or phrase typed into a session the agent starts** (`claude -p "/zouj-ai-sdlc:setup solo"`, or an
  approval phrase) reaches the prompt hook like a human's: Claude Code sets the same markers for every session's
  hooks. The setup command is bounded to the session's repo with the untouched template config (or none) and nothing
  approved, in its files or its history; an approval still needs your signature under `team` and `strict`, and
  nothing covers it under `solo`. A guard is on the backlog (`docs/architecture.md`, Known gaps).
- The shell-parse forms still open after 0005 are listed in `docs/architecture.md`, Known gaps (intent 0006).
- An alpha.3 engine ignores the `parts` key in install-state: it lists the left-out parts' files as `new`, and its
  `upgrade` offers to create them. Update the plugin before running lifecycle commands.
- `sdlc doctor` doesn't report install-state yet. Use `sdlc list-installed`.

### Upgrading from 0.2.0-alpha.3
Update the plugin with `/plugin`, then run `sdlc upgrade --dry-run` and `sdlc upgrade` in your own terminal
(`sdlc where` prints the command), and commit the result through a PR. Nothing to migrate: your repo keeps every
part and its profile, and install-state without `parts` reads as every part. The typed `/zouj-ai-sdlc:setup <profile>`
applies only to repos that have no profile yet.

## [0.2.0-alpha.3] - 2026-11-06

> **Alpha, experimental.** Gates, guards and file formats may change without notice between alphas.

Roadmap Phase 2 (`docs/roadmap.md`), delivered as intent `.aiops/0004-safe-lifecycle/`: the plugin now knows what it
installed, upgrades and repairs a repo safely, and explains every block. The playbook workflow is unchanged.

### Added
- **Rule ids and `sdlc why <id>`.** Every block reads `BLOCKED [G-AREA-NN] by <hook>: …` and ends with
  `sdlc why <id>`. The command explains the reason, the stage the rule protects and the safe alternative. The
  registry is `defaults/rules` (64 rules, each in one class: gate, secret, toolchain, safety or heuristic) plus
  `defaults/rules.md`.
- **Exact-command allowances.** `.aiops/config/allowed-commands` (human-owned) can let one exact command through one
  `heuristic` rule. Only two rules are heuristic: `G-ENV-03` (env/printenv) and `G-BASH-07` (sudo, mkfs, dd,
  chmod 777). Every other rule still runs on that command. `sdlc doctor` and `sdlc validate --ci` reject entries for
  any other rule, an unknown id or a command with control characters. There is no per-rule disable switch.
- **`.aiops/install-state.json`.** `init` and `setup` record the plugin version, the CI ref, the profile, the stack,
  and a hash of each file they wrote. The engine writes it; the agent can't (protected path, CODEOWNERS).
- **`sdlc list-installed`.** Shows each installed file as current, stale, modified, missing, unmanaged, dropped or new.
- **`sdlc repair [--dry-run] [--yes]`.** Restores missing files.
- **`sdlc upgrade [--dry-run] [--yes]`.** Brings the scaffold to the running plugin version:
  - replaces stale files, showing a diff
  - creates new files
  - keeps modified files, except for the CI ref
  - pins every ref to the plugin's full commit sha, from `installed_plugins.json` or a pushed checkout
  - lists migrations; `legacy-approvals` is human-only and is never run for you
- **`sdlc uninstall [--dry-run] [--yes]`.** Human-only. Removes unmodified scaffold files, never `.aiops/NNNN-*`.
- **`upgrade` changes only the plugin's own refs:** literal `ZOUJ_SDLC_REF` values (an expression is left alone and
  reported) and the zouj marketplace's `ref` in JSON (another marketplace is never touched). Each pin is shown as a
  diff before you confirm. After adoption, a scaffold file you had deleted is `declined` and never re-created.
- **Adoption.** Repos from 0.1.0, 0.2.0-alpha.1 and alpha.2 are adopted from `defaults/scaffold-history.json`, which
  `scripts/scaffold-history.py` generates from the release tags.
- **`/zouj-ai-sdlc:configure`.** Shows the profile and installed files and previews a profile change, then hands you
  the terminal command.
- **Tests.** `tests/test_playbook.py` runs the agent's `upgrade` and `repair` in states 1, 4 and 5 of every profile
  walk and requires no change to any gate, artifact or the lock. A permanent test breaks `upgrade` on purpose and
  checks that each break is caught.

### Changed
- `G-ENV-04` (secret): `echo $…TOKEN/KEY/SECRET/PASSWORD` is now a separate rule from env dumping.
- The post-edit schema check reads `NOT VALID [G-ART-09] … was saved` (the edit had already landed).
- Run by the agent, `sdlc upgrade|repair|uninstall` act only on the session's repo (G-SCAF-01). A real `uninstall` is
  blocked (G-GATE-07).
- `docs/architecture.md` no longer claims that shell writes to the toolchain and secrets are guarded in repos without
  `.aiops/`.

### Known issues (planned for intent 0005)
- In states 4-5 the shell-write check misses `rm -rf ./`, `rm -rf "$PWD"`, `rm -rf .github/workflows` and
  `mv .github …`. Protected paths are matched exactly, not as a parent directory.
- In a repo without `.aiops/`, shell writes to `~/.gitconfig`, `~/.bashrc`, `git config --global`, the installed
  plugin and `~/.ssh` aren't checked. Edit/Write to them is. Signing and the CI audit keep such writes from opening a
  gate.
- `sdlc doctor` doesn't report install-state yet. Use `sdlc list-installed`.
- G-ENV-03's whole-environment check works from a list of known forms: nested forms (`bash -c env`, `env env`,
  `xargs env`, `if …; then env; fi`) aren't recognised, so a human who writes one of them into `allowed-commands`
  lets the environment through. `re_dump_env` also doesn't match `/usr/bin/env` or `cat /proc/self/environ`.

### Upgrading from 0.2.0-alpha.2
Update the plugin with `/plugin`, then run `sdlc upgrade --dry-run` and `sdlc upgrade` in your own terminal. Your
repo is adopted first (only install-state is written), and every `ZOUJ_SDLC_REF` is pinned to a full sha. Commit
the result through a PR.

## [0.2.0-alpha.2] - 2026-11-04

> **Alpha, experimental.** Gates, guards and file formats may change without notice between alphas.

Roadmap Phase 1 (`docs/roadmap.md`), delivered as intent `.aiops/0003-guided-setup/`: a newcomer gets from nothing to a
first approved intent with one guided, rerunnable command, and the playbook workflow is the same in every profile.

### Added
- **`sdlc setup` and `/zouj-ai-sdlc:setup`.**
  - Steps: preflight → inventory → plan → gate summary → one confirmation → apply → the human steps → doctor.
  - Preflight blocks on missing git, make or python ≥ 3.9. It warns, with the fix, about Claude Code < 2.1, `gh`
    login and the `workflow` scope, and a missing git credential helper.
  - `--dry-run` writes nothing, and without `--yes` or a terminal setup writes nothing (exit 2).
  - Rerunning changes nothing when everything is in place.
- **Profiles `solo`, `team` and `strict`.** They change only how a human approval is proven:
  - `solo`: unsigned approval commits
  - `team`: SSH-signed, a human per signature
  - `strict`: an `sk-` key touch, plus CODEOWNERS on `/.aiops/`

  The new `"sk"` key policy backs `strict`. An unknown `approval_key_policy` is now refused instead of behaving like
  `"any"`. Config gains `profile` (default `team`), and doctor shows it.
- **Human-owned files stay human.** Run by the agent, setup never changes an existing `.aiops/config.json` or
  `.claude/settings.json`: it prints the exact JSON for the human. Run by a human, it merges only its own keys,
  showing a diff.
- **Collaborators are offered the plugin.** The scaffold's `.claude/settings.json` carries the marketplace snippet
  (`extraKnownMarketplaces` and `enabledPlugins`).
- **`sdlc feedback`.** Issue links and a doctor summary with paths reduced to the repo name; it sends nothing.
- **Docs.** A task-first README (Start using, install paths A/B/C, profiles, a throwaway-repo recipe to try it), `COMMANDS-QUICK-REF.md`,
  `TROUBLESHOOTING.md`, and the `install-problem` and `quick-feedback` issue forms.
- **`tests/test_playbook.py`.** The full playbook walk in each profile, through the real guards and hooks.

### Changed
- `init` and `setup` share one scaffold preview (`init_actions`/`apply_init`), so setup's plan is exactly what gets
  written.
- CODEOWNERS placeholders (`@your-org/...`) no longer count as owners.
- `sdlc setup` checks its arguments before anything else: an unknown option or value, a missing value or
  `--profile=x` is refused (exit 1, nothing written), and `--stack` takes only `python`, `node` or `go` (so does
  `init --stack`).
- An unknown `profile` in `config.json` is a doctor `✗` and stops `setup --dry-run` with the fix, instead of a
  traceback. So does a `config.json` or `settings.json` that isn't a JSON object.
- A write that fails part-way (a link swapped in, a folder in a file's place) is reported with the files already
  written, instead of a traceback.
- Run by the agent, setup prints a `solo` or `strict` profile as the exact terminal command for the human, and a
  rerun with only human-owned changes left says "Nothing for the agent to write".

### Security (fixes from this release's reviews)
- **No sandbox command.** A `--sandbox` trial-repo builder was written during this release and removed before it
  shipped: reviews showed a same-user agent could redirect its git into the calling repo. Setup writes only in the
  repo it runs in.
- **`sdlc init --force` run by the agent keeps human-owned files:** `.aiops/config.json`, `.aiops/config/`,
  `.claude/`, CODEOWNERS and `.github/workflows/`. It lists them for the human, and nothing suggests `--force` to the agent.
- **Scaffold writes never follow a link.** `init` and `setup` refuse when a scaffold file or `.gitignore` has a symlink
  on its path, and every write opens its directories without following links and creates the file anew, so neither a
  symlink nor a hard link can send it to another file, inside or outside the repo.
- **Run by the agent, setup creates `config.json` exactly as `init` does** (team defaults); another profile is printed
  as a human step.
- **`init` and `setup` scaffold only the top of a git repository,** never `$HOME`, `~/.claude` or a folder on PATH,
  and refuse git's `GIT_DIR`/`GIT_WORK_TREE`-style variables and a `CLAUDE_PROJECT_DIR` naming another repo. Home is
  read from the account record too, not only `$HOME`. The pre-bash guard lets the agent run them only in its
  session's repo. Run by the agent, `init --force` keeps every file the guard won't let the agent write (protected
  paths, the read-only lock).
- **Setup never folds an unreviewed human-owned file into your commit.** A file such as `allowed-signers` that
  existed before setup and isn't committed (the agent could have planted a key while the guards were off) is shown as
  `!` with its diff against the template, named in a "review before committing" step, and left out of the commit
  command. That command is `git add -- <files> && git commit … -- <files>`, so it commits exactly the scaffold, never
  `git add -A` and never the rest of the index (a key staged with git plumbing is flagged too). Setup's own files
  from an earlier run aren't flagged, and the commit step is printed on every run. Diffs of content setup didn't
  write escape control characters.
- **Preflight never runs a tool from a PATH folder inside the repo** (an agent could plant one there), runs git by
  its absolute path, and gives the tools it runs no stdin.
- **`no-touch-required` is matched in any letter case** in `allowed-signers`, by doctor, `approve` and the CI audit.
- **`strict` is enforced in CI.** Under `approval_key_policy: "sk"`, the audit requires each approval to be signed by an
  allow-listed `sk-` key without `no-touch-required`, and doctor flags any other allowed signer.
- **The marketplace snippet and install commands are pinned** to the release tag (`ref`, `owner/repo@ref`). README and
  SECURITY.md state what enabling the plugin trusts. Setup compares the snippet's values, so an older ref or a fork
  shows as `!` and is proposed as a change.
- **Setup shows the diffs before you confirm,** dry run included. An invalid-JSON `config.json` or `settings.json`
  stops setup with `✗` instead of being skipped.

### Known issues (planned for 0.2.0-alpha.3)
- **After setup:** a default setup (no `--stack`) ends with doctor's "Makefile contract wired" ✗, and rerunning setup
  with `--stack` can't add the stack once everything else is in place. Wire the recipes by hand for now.
- **Prompts:** Ctrl-D at the profile question shows a traceback, and `--yes` on a terminal without `--profile` still
  asks.
- **Output:**
  - The plan doesn't list `.gitignore`.
  - The "Already set up" path prints no Doctor section.
  - Doctor's profile row can disagree with the actual keys.
  - Under the agent, a requested profile change prints the signing steps of the *current* profile.
- **Tools and paths:** preflight finds `gh` and `claude` through PATH (folders inside the repo are skipped).
  `sdlc feedback` reduces only the repo and home paths.
- **`strict`, unverified:** OpenSSH may not accept `no-touch-required` in `allowed_signers` (it is an
  `authorized_keys` option), so the doctor and CI checks for it may never fire. Whether `ssh-keygen -Y verify`
  enforces the touch on `sk-` signatures needs a FIDO key to test.
- **Errors and help:**
  - A `.gitignore` that isn't UTF-8 stops `init`/`setup` with a traceback, after the scaffold files are written.
  - Under `strict`, the signing help from doctor and `approve` still suggests a passphrase key, which strict refuses
    (setup's own steps say `ed25519-sk`).
  - Run by the agent on a repo that already has a config, the profile human step says "leaves it at init's
    defaults" instead of "leaves it unchanged".
- **Docs and tests:**
  - TROUBLESHOOTING says "human gate" where merge blocks say "final gate".
  - The README's engine and configuration lists miss `setup`, `feedback` and `profile`.
  - The playbook test approves through `approvals.approve`, not through the prompt hook, and AC-15's solo `!` row is
    checked by hand only.
  - The `"sk"` doctor case is covered only through `signing_problem`.
  - The test suite leaves side directories (stub tools, scratch homes) next to its temp repos in `/tmp`.

- **Your first "adopt" commit (review round 9).** Setup leaves unreviewed human-owned files out of the commit step it
  prints, but an agent running as you controls `.git`, so these still get through:
  - A `config.json` planted before `init` with one profile's keys (a downgrade to `solo`, say) passes as setup's own
    file: no `!`, and it is in the commit step.
  - A key staged with git plumbing is flagged, but the review shows the file on disk, not the staged content. Unstage
    it with `git restore --staged -- <file>`.
  - A staged key hidden with `git update-index --skip-worktree` or `--assume-unchanged` isn't flagged, and the printed
    commit step then fails; a plain `git commit` would take the key.
  - Repo-local git config planted before `init` (a `clean` filter, attributes, hooks) can change what the commit step
    commits, and also what `git show`/`git diff` display (textconv, a pager) and what gets pushed (a pre-push hook).

  **Workaround.** Anything that runs in your checkout can be bent by what the agent planted there, including the
  commands you check with. So:
  1. Before running setup in a repo that isn't set up yet, and again before committing, look at `.git` itself:
     `git config --local --list` should have no `filter.*`, `diff.*`, `core.pager`, `core.hooksPath` or
     `core.fsmonitor`; `.git/info/attributes` should be missing or empty; `ls .git/hooks` should show only
     `*.sample` files. Remove anything you didn't put there.
  2. If a staged key won't unstage, run `git update-index --no-skip-worktree --no-assume-unchanged -- <file>` first,
     then `git restore --staged -- <file>`.
  3. After committing, read every commit you are about to push, without repo-local diff drivers or pager:
     `git --no-pager log --stat --patch --no-textconv --no-ext-diff origin/main..HEAD` (`--root` instead of the range in a repo with no remote yet). Check that `.aiops/config.json`
     has the profile you chose and that `allowed-signers` holds only keys you know.
  4. Before merging, read the adoption PR's full "Files changed" on GitHub, every file, ideally with a second person.
     That view doesn't depend on your checkout (a pre-push hook could even push a different commit). CODEOWNERS
     doesn't help here: GitHub reads it from the base branch, and the adoption PR is the one that adds it.
- **Review round 9 (minor):**
  - After a human run merged keys into a committed `settings.json` or `config.json`, a rerun flags that file as "not
    in any commit yet", which is wrong (it is in HEAD, just changed).
  - The commit step also lists uncommitted local edits to scaffold files such as `Makefile` or `CLAUDE.md`.
  - The pre-bash guard refuses a line that only mentions `sdlc init|setup` next to a directory or git-location change
    (`cd`, `pushd`, `-C`, `--chdir`, `-execdir`, `GIT_*=`, `HOME=`, `CLAUDE_PROJECT_DIR=`: a commit message, a
    `grep -C3`), or run from another repo: split the command.
  - The inventory prints the stored profile unescaped, and bidi overrides pass setup's escaping.
- **Review round 8 (low):**
  - The pre-bash guard allows git index plumbing (`hash-object -w`, `update-index --cacheinfo`, `git add`) on
    protected paths such as `allowed-signers`. Setup flags such staged content (see round 9 for the gaps).
  - Doctor's CODEOWNERS ✓ ignores a later rule without owners that uncovers part of `/.aiops/` (CI is unaffected).
  - `init --force`'s secret-paths check (L1) has no test: no default scaffold file matches `secret-paths`.
- **Review round 2 (low):**
  - Doctor misreads `allowed-signers` options quoted with spaces (a quoted value can even hide a key type from the
    strict check). That gives a false ✓ in doctor; CI fails closed.
  - The pin is a tag, not a commit sha.
  - The marketplace merge drops other keys under `zouj`, such as `autoUpdate`.
  - The settings plan note always says "add", even when it replaces an older ref or a fork.
  - An explicit `enabledPlugins: false` is proposed again on every rerun.

### Upgrading from 0.2.0-alpha.1
Nothing changes until you run `sdlc setup`. A config without `profile` reads as `team`. To record your profile, run
`sdlc setup --profile solo|team|strict` in your own terminal and confirm the diff.

## [0.2.0-alpha.1] - 2026-11-03

> **Alpha, experimental.** Gates, guards and file formats may change without notice between alphas. Pin a full
> commit sha (`ZOUJ_SDLC_REF`) if you depend on exact behaviour.

Hardening release from the state-5 review of 0001 (`.aiops/0001-zouj-ai-sdlc-plugin/review.md`, CHANGES_REQUESTED 66/100),
delivered as intent `.aiops/0002-hardening/`.

### Security
- **Signed approvals.** Gate approvals are SSH-signed commits (`git commit -S`). `sdlc validate --ci --base <target>`
  accepts an open gate only if its single-file approval commit is signed by a key in the **target branch's**
  `.aiops/config/allowed-signers`, or listed in its `legacy-approvals`. A change can't vouch for itself.
  `require_signed_approvals` now defaults to `true`.
- **Shell guard.**
  - Heredoc redirects after the marker (`cat <<EOF > file`) no longer slip past the read-only lock.
  - Now detected: `git commit <pathspec>`, `git -C`, `cp/mv -t`, `find -delete/-exec`, `awk -i inplace`.
  - Known disguises of engine calls are blocked: `sdl\c approve`, `"sdlc"`, `$x approve`,
    `$(which sdlc) hook`, wrapper functions and aliases, `sdlc $(…)`, `xargs sdlc`, copied engines.
  - So are the known ways of changing `CLAUDECODE` / `CLAUDE_CODE_CHILD_SESSION` (`VAR=`, `unset`, `export -n`,
    `declare +x`, `env -i` / `env -`).
  - Static parsing can't be complete. The hard control is a human for each signature.
- **`.aiops/` integrity.** `.aiops`, intent folders and their files can't be deleted, moved or overwritten from the
  shell. A git-tracked `.aiops/` counts as initialized even if deleted. Gates require front-matter `id` == folder, and
  `id` is immutable.
- **Always-on safety.** Secret reads and writes, credentials, force-push, history rewrites and production deploys are
  guarded in **every** repo. Only the SDLC gates wait for `sdlc init`.
- **Secret reads.** New `hooks/guard-read.sh` covers Read/Grep/Glob on `defaults/secret-paths`, and guard-bash catches
  more shell readers of `.env` (`awk`, `sed`, `cut`, `cp`, `base64`, `xxd`, `strings`, `rg`, `< .env`, …).
- **Supply chain.** The scaffold's Claude workflows and `aiops-gates.yml` fetch the plugin at a pinned
  `ZOUJ_SDLC_REF` (set by `sdlc init`) and load it with `--plugin-dir`. This repo's CI audits with the base branch's
  engine, and pins `ruff` and `@anthropic-ai/claude-code`.

- **A human for each signature** (`approval_key_policy`, default `"human"`): approvals and `sdlc doctor` accept
  only an `sk-` key or a passphrase-protected key that isn't loaded in ssh-agent. Approvals that need a passphrase
  are made with `bin/sdlc approve` in a terminal, and the prompt phrase tells Claude the exact command.
- The audit **fails closed** on an unresolvable or empty `--base`, and the scaffold's `aiops-gates` verifies `BASE_SHA`.
- Legacy approvals must be full shas. `legacy-approvals --write` records only commits that pass every other audit check.
- Heredoc markers count only outside quotes and comments.
- `.aiops/` protection also covers globs, `$PWD`/`$(pwd)`, `find` predicates, `tar -C` and `git apply/am`.
- Secret reads: quoting, glob words, symlinks and `~/.ssh` / `~/.aws` / `.netrc` / `.npmrc` are covered. The
  `.env.example` exemption is per word.
- Force-push through a `+refspec`, `git --work-tree`, and `curl -o` / `wget -O` are caught.
- **Signing toolchain.** Approval commits run with a pinned `gpg.ssh.program`, `core.hooksPath=/dev/null` and no
  timeout. Repo-local `gpg.*`, `user.signingkey` and `core.hooksPath` are refused, and the agent can't set them or
  write under `.git/` or the installed plugin.
- **Secrets and protected paths.** `secret-paths` apply to every shell argument and to directory Grep/Glob, with
  cloud, registry and cluster credentials added. `protected-paths` apply to shell writes, and the scaffold CODEOWNERS
  covers `/.github/` and `/.claude/`.
- **Parser.** Heredoc markers inside arithmetic and `$'…'` don't hide later lines. Targets are brace-expanded and
  `VAR=value` set earlier in the command is substituted. Patches are read at every `-pN` level and under
  `--directory`; piped patches (`git apply`, `git am`, `patch`) are refused. `tar -x`/`unzip -d` destinations and
  `find -iname`/`-ipath` count.
- **Variants and false positives.** Quoted `ENV="prod"`, `'+main'`, `git push -fu` and `git push --mirror` are
  blocked. `echo $HOME close …`, `[ "$CLAUDECODE" = 1 ]` and commit messages that merely mention `AIOps-…Approval`
  are no longer blocked.
- **Legacy and keys.** `legacy-approvals --write` records only unsigned approvals on main that predate the commit
  introducing `allowed-signers`, and confirms each one (`--yes` skips the question). An `sk-` key allow-listed with
  `no-touch-required` fails the key policy. This repo's CI fails closed on an unresolvable base.
- **Approval commit by plumbing.** The approval is hashed without filters, built in a throwaway index and signed with
  `commit-tree`, by git's absolute path, with `core.fsmonitor=false` and attributes from the empty tree: nothing
  configured in the repo (or globally) runs inside it. Repo-local config is limited to an allow-list (includes
  followed), and the guard blocks `git config` of fsmonitor, attributes, filter, include, alias and diff keys, the
  `git config set|unset|edit` form and `-f` under `.git/`.
- **Wrapped engine calls.** `eval`, `sh -c`, `nice`, `timeout`, `xargs`, `!` and `{ …; }` in front of a dynamic command
  word, computed marker names (`unset ${a}CODE`) and `m=AIOps-Approval; … "$m:"` are blocked.
- **Secret reads, one pass.** `lib/sdlc_engine/secret_scan.py` replaces the per-word bash loop (about 60 ms instead of
  up to 835 ms): globs, `$(…)`, `cd`, `$HOME` and ancestor directories are covered, and commit/PR messages, grep
  patterns and heredoc bodies no longer cause false blocks. Writes outside the repo are checked against `secret-paths`.
- **Setup hints** use `git config --global` and a dedicated `~/.ssh/aiops_signing` key, and refusals print the
  plugin's absolute `bin/sdlc approve` command (consumer repos have no `bin/sdlc`).
- `git checkout/restore` respect `protected-paths`; `tar -C<dir>` and git's C-quoted patch names count.
- **Round 4.** Engine calls behind loops, `trap`, `coproc`, glob/brace command words (`bin/sdl?`), absolute shell
  paths and text piped into a shell are blocked, and so are brace-, glob- and printf-built marker names and
  `exec -c`. Edit/Write into the installed plugin is blocked in every repo, and the engine runs as `python3 -I`.
  `find` feeding a reader counts as a recursive read. GitHub CLI and git-credential files are secret paths.
  Approvals refuse symlinked artifacts and report a busy index. The round-3 `-b`/`-u` false negatives and false
  positives are fixed.
- **Round 5.** The engine-call rule is per command again (no blocks on `$GIT commit -m "…close…"`). `curl -F
  file=@.env` / `--data-binary @.env` uploads and credential printers (`gh auth token`, `git credential fill`, …)
  are blocked. `git checkout <rev> -- .` and `git restore -s <rev> ':/'` are refused. Git's global config, shell
  startup files, `~/.local/bin`, `~/bin` and `~/.claude/plugins` can't be written by the agent
  (`defaults/toolchain-paths`). `bin/sdlc` starts through a POSIX `sh` line that runs `python3 -I`.
- **Round 6.** Toolchain targets are resolved (symlinks, directory destinations such as `cp x ~/.local/bin/`), and
  every user-writable PATH directory counts. The engine runs git, ssh-keygen and python by absolute path, and the
  documented approve command is `/usr/bin/python3 -I <plugin>/bin/sdlc approve …`. More credential printers
  (`git -C . credential fill`, `kubectl config view --raw`, `aws configure export-credentials`, …) are blocked.
- **Round 7.** `$HOME`, `${HOME}`, `$XDG_CONFIG_HOME` and `~` in shell write targets reach the out-of-repo guards.

### Known issues (alpha; planned for 0.2.0-alpha.2)
- This repo itself runs `"approval_key_policy": "any"` with a passphrase-less key (a logged human decision), so a
  shell-parser bypass can forge an approval here. Consumer repos default to `"human"`.
- Shell writes to toolchain files (`~/.bashrc`, PATH directories) are guarded only in initialized repos; Edit/Write
  is guarded everywhere. Symlinked toolchain *files* (nvm/pipx shims, stow-managed dotfiles) are checked by their
  resolved target only, and a PATH directory created in the same command isn't covered.
- Missing: `~/.zlogin`, `~/.inputrc` in toolchain-paths; `op item get`, `op inject`, `vault read`,
  `aws sts get-session-token`, `kubectl get secret -o yaml`, `security find-generic-password -w`, `pass show` as
  credential printers; `curl -d@.env` (attached) and `--data-urlencode name@.env`; `rg -uu KEY .` and `grep -r KEY`
  over a cwd holding `.env`.
- Approve calls built after a variable assignment (`s=sdlc; $s $'approve'`, `"${a-approve}"`, `"${a[@]}"`,
  `$(echo approve)`) are not caught; under `"human"` they still need the human's passphrase or touch.
- `git checkout <rev> -- ..` from a subdirectory or with an absolute path isn't treated as a whole-tree rewrite, and
  the whole-tree rule also fires in other repos under `/tmp`.
- False positives: `mkdir -p ~/.local/bin`; prose that mentions a credential printer (`git commit -m "never run gh
  auth token"`); `timeout 30 $X close` (on purpose: the shape of `timeout 5 $s approve`).
- The toolchain check exists in both bash (guard-files.sh) and Python (guards.py).

### Added
- `sdlc legacy-approvals [--write [--yes]]` (human-only): records pre-signing approval commits as an explicit legacy list.
- `sdlc validate --base REF`, and `sdlc doctor` signing checks (configured key, key in `allowed-signers`, passphrase warning).
- Scaffold: `.claude/settings.json` (Read/Edit deny rules for secrets), `.aiops/config/{allowed-signers,legacy-approvals,secret-paths}`.

### Changed
- `defaults/readonly-exempt` covers docs, README, CHANGELOG, CONTRIBUTING and SECURITY only. CLAUDE.md, REVIEW.md,
  `skills/` and `agents/` are locked in states 1-3.
- State 6 DONE is reported on any branch once the PASS review is on main.
- Secret globs moved from `defaults/protected-paths` to `defaults/secret-paths`.

### Upgrading
Each approver creates a dedicated key and runs `git config --global gpg.format ssh` and
`git config --global user.signingkey ~/.ssh/aiops_signing.pub` (repo-local signing settings are refused), then adds
their key to `.aiops/config/allowed-signers`. Run `sdlc legacy-approvals --write` once, and re-run `sdlc init` to add
the new scaffold files (existing files are kept). See README → "Approver setup".

## [0.1.0] - 2026-10-30

First release as a Claude Code plugin. Earlier history is the `ai-native-sdlc-template` this repo grew out of.

### Added
- **zouj-ai-sdlc Claude Code plugin** (`.claude-plugin/plugin.json`, a self-hosted `zouj` marketplace). Install with
  `/plugin marketplace add zoujagger/zouj-ai-sdlc` and `/plugin install zouj-ai-sdlc@zouj`, then `/zouj-ai-sdlc:init` per repo.
- 5-state machine over `.aiops/NNNN-slug/` artifacts: BRAINSTORMING (`intent.md`) → SPECIFICATION (`spec.md`, with DB
  schema, API contracts, data-leak flags) → PLAN, read-only (`plan.md`) → EXECUTION, autonomous TDD → PRE-REVIEW
  (`review.md` scoring report + `pr.md`).
- State engine `bin/sdlc` (stdlib Python): `status next new draft use validate approve close lock unlock init doctor`.
  The state is derived from the artifacts and git. Schemas live in `schemas/*.json`.
- Human-only gates: the exact prompt `Intent|Spec|Plan Approved NNNN` (UserPromptSubmit hook) stamps
  `approved-by/at/via/sha256` and commits the artifact alone with an `AIOps-Approval:` trailer. Editing an approved
  body re-closes the gate.
- Guards: `sdlc hook pre-edit` (gate fields, creation order, read-only lock), `sdlc hook pre-bash` (shell writes, installs,
  git staging while locked; forged approvals; merging on main), post-edit schema validation, a session-start state
  card + bootstrap skill (`using-zouj-ai-sdlc`).
- `aiops-gates.yml` CI audit (`sdlc validate --all --ci`).
- Skills `init`, `status`, `review` (writes review.md/pr.md), and `sdlc-worktree`. Evals rewritten in the
  `claude plugin eval` format. 58 deterministic engine and hook tests (`make test`).
- Docs: `docs/state-machine.md`, `docs/architecture.md` (with a threat model), and the playbook mapping in `docs/sdlc.md`.

### Changed
- Template → plugin. Skills, agents and hooks moved from `.claude/` to the plugin root and are namespaced as
  `/zouj-ai-sdlc:<skill>`. Consumer files (Makefile contract, CLAUDE.md, REVIEW.md, CI workflows, bands) moved to
  `templates/scaffold/`, copied by `sdlc init` without overwriting anything.
- Artifacts moved from `docs/intents/` to `.aiops/`. Statuses are `Draft → Approved` (previously Validated / Accepted).
  The test lock and guard lists live under `.aiops/state/` and `.aiops/config/`.
- All hooks are dormant in repos without `.aiops/`.
- `/verify` merged into `/zouj-ai-sdlc:review`; `/sdlc` renamed to `/zouj-ai-sdlc:status`.

### Fixed
- `hooks/guard-deploy.sh`: brace `${P}` in the production-gate regexes (shellcheck SC1087, latent since the template).
- CI lint is pinned to an explicit ruff rule set (`ruff.toml`: E4, E7, E9, F), so new ruff defaults can't break the build.

### Removed
- `scripts/bootstrap.sh`, `new-intent.sh`, `doctor.sh`, `validate-template.sh` and `run-evals.py` (replaced by `sdlc init`,
  `sdlc new`, `sdlc doctor`, `make check` and `claude plugin eval`). The template-only workflows have moved to the scaffold.

[Unreleased]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.7.4...HEAD
[0.7.4]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.7.3...v0.7.4
[0.7.3]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.7.2...v0.7.3
[0.7.2]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.4.4...v0.5.0
[0.4.4]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.4.3...v0.4.4
[0.4.3]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.4.2...v0.4.3
[0.4.2]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-beta.4...v0.2.0
[0.2.0-beta.4]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-beta.3...v0.2.0-beta.4
[0.2.0-beta.3]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-beta.2...v0.2.0-beta.3
[0.2.0-beta.2]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-beta.1...v0.2.0-beta.2
[0.2.0-beta.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-alpha.3...v0.2.0-beta.1
[0.2.0-alpha.3]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-alpha.2...v0.2.0-alpha.3
[0.2.0-alpha.2]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.2.0-alpha.1...v0.2.0-alpha.2
[0.2.0-alpha.1]: https://github.com/zoujagger/zouj-ai-sdlc/compare/v0.1.0...v0.2.0-alpha.1
[0.1.0]: https://github.com/zoujagger/zouj-ai-sdlc/releases/tag/v0.1.0
