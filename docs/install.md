# Install and configure

The short version is in the [README](../README.md#quick-start). This page has the details: the setup command, the
install paths, the scaffold parts, the profiles and the per-repo configuration.

Requirements: `git`, `make`, `python3` ≥ 3.9 (stdlib only); for the Claude Code route, Claude Code ≥ 2.1 (check your
installed release with `/plugin list`); for Codex CLI and OpenCode, the engine installed outside your
project ([below](#bind-codex-or-opencode-to-an-engine)). `gh` and `jq` are optional.
The setup command, the marketplace and `.claude/settings.json` below are the Claude Code route; under Codex CLI and
OpenCode, set a repo up with `sdlc setup --profile solo|team` in your own terminal, then `sdlc bind codex` or
`sdlc bind opencode`.

## Standalone CLI installation
The standalone CLI is the engine without a harness: setup, bind and the human-only commands in your own terminal.
The Codex and OpenCode hooks run the engine that bound them
([below](#bind-codex-or-opencode-to-an-engine)), and the native Claude Code plugin carries its own. To install the CLI
after a tagged release is published to PyPI, use an exact version pin.

With [uv](https://docs.astral.sh/uv/) (recommended), install the command, or run it once without installing:
```bash
uv tool install zouj-ai-sdlc==X.Y.Z
uvx --from zouj-ai-sdlc==X.Y.Z sdlc --help
```

With pip, in a virtualenv (Debian and Ubuntu need the `python3-venv` package first):
```bash
python3 -m venv ~/.venvs/sdlc
~/.venvs/sdlc/bin/python -m pip install zouj-ai-sdlc==X.Y.Z
~/.venvs/sdlc/bin/sdlc --help
```

Each runs the `sdlc` console entry point and needs no source checkout. PyPI upload is a release-tag
action: `.github/workflows/release.yml` publishes a `vX.Y.Z` tag through Trusted Publishing (see CONTRIBUTING.md).
The public CLI commands retain their existing flags and exit codes.

### Bind repository guidance
Run `sdlc bind <harness> [--dry-run]` to create or refresh guidance, or `sdlc unbind <harness>` to remove one
binding. The supported ids are `claude`, `codex`, `gemini`, and `opencode`: Claude, Codex, and OpenCode use
`AGENTS.md`; Gemini uses `GEMINI.md`. Bind preserves user-owned text outside its managed region, and `--dry-run`
prints a preview without writing. Claude tool blocking comes from native hooks only when installed and enabled.
Codex, Gemini, and OpenCode bindings provide advisory guidance, which never synchronously blocks tool execution; in
a repo with `.aiops/`, `bind codex` also installs Codex hooks that block once the project is trusted and they are
reviewed in `/hooks` (README, "Codex hooks"), and `bind opencode` installs the OpenCode plugin
(`.opencode/plugins/sdlc-zouj.ts`, its launcher and the `sdlc-` agents; README, "OpenCode plugin"). That is native
support for `claude`, `codex` and `opencode`; Google Antigravity CLI is planned for a later intent.

The OpenCode plugin is written for OpenCode v2.6.6. Its limits: OpenCode skips a
plugin it can't load, so check its log; approvals aren't accepted there (`sdlc approve` refuses under `OPENCODE=1`);
the idle check runs `make check` and can only warn; and no live OpenCode CLI runs in CI.

### Bind Codex or OpenCode to an engine
`sdlc bind codex` and `sdlc bind opencode` write the engine you run them from (its Python, its directory and its
version) into this machine's hook files, and the hooks run that engine and no other. Run them in your own terminal.

1. **Install the engine outside your project,** with `uv tool install` or in a virtualenv in a directory only you can
   write, as above. An engine inside a project, in another git work tree, in `/tmp` or where others can write is
   refused (`G-FAIL-07`).
2. **Bind.** An engine in the directories of uv's tools, pipx, pyenv, Homebrew or your system's Python is bound without
   a question. For any other one, such as a virtualenv's, `sdlc` shows its path and version and asks you to type
   `record`. It is then listed in `~/.config/zouj-ai-sdlc/engines`, so you are asked once per machine, and the guards
   refuse the agent's edits to it. You are also asked when the Python that runs the engine is neither its own nor your
   system's: type `record` only if you chose that Python.

   > **Homebrew on a shared Mac:** Homebrew lets every admin account of the Mac write its folders, and `sdlc` accepts
   > that there. So any other admin of that Mac can change the engine that checks your agent, and nothing will tell
   > you. If you don't trust them all, install the engine with `uv tool install` instead.
3. **Commit** `.gitignore` and the rest. The files that name your engine stay out of git: `.codex/hooks.json`,
   `.codex/sdlc-hook.sh`, `.opencode/plugins/sdlc-zouj.ts` and `.opencode/sdlc-hook.sh`. Codex asks you to review the
   hooks in `/hooks`.

Run `sdlc repair` in your own terminal, from the engine you want, when:
- **you cloned the repo or made a git worktree:** until then Codex and OpenCode run no guard there. `sdlc doctor` and `sdlc status` say
  `missing on this machine`;
- **`sdlc doctor` or `sdlc status` reports a hook file** that is changed, names another engine or records one that is
  gone;
- **you moved or removed the engine:** the hooks block with `G-FAIL-04` until you do;
- **you upgraded the engine** (`uv tool upgrade`): the hook files keep the version they were bound at. From another minor
  version (0.8 to 0.9) every guarded call blocks with `G-VER-01` until you run it; after a patch release you get one
  warning per session. See [Versions that don't match](#versions-that-dont-match);
- **you edited a hook file:** `sdlc repair` shows the difference and overwrites it only with `--force`;
- **the engines record can't be read** (every guarded call then blocks with `G-FAIL-05`): `sdlc repair` moves it aside
  as `engines.bak` and writes a readable one from the lines it could keep.

**Bound before 0.8?** Those hook files were committed. `sdlc repair` rewrites them and prints what is left to do:
`git rm --cached` on the files it names, then a commit. Tell your team first: when they pull that commit, git deletes
the files from their trees, and each of them has to run `sdlc repair`.

### Versions that don't match
The hook files, the repository's skills and agents, and the engine each have a version, and the major and minor numbers
have to be the same. A message about a mismatch names both versions and prints the command for your own terminal.

| What differs | What happens | Fix |
|---|---|---|
| Codex or OpenCode hook files from another minor version, or that can't be identified | every guarded call blocks (`G-VER-01`); a typed approval is refused | `sdlc repair`, then `/hooks` in Codex |
| Hook files newer than the engine | the same | upgrade the engine, or `sdlc repair` to bind the one you have |
| Hook files a 0.7 release wrote | one warning per session, until 1.0 | `sdlc repair` |
| The repository's skills, agents or guidance from another minor version | a line in `sdlc status` and the session card; a typed approval is refused, except for files from before 0.8 and files you edited | `sdlc upgrade`, then commit |
| The engine older than some of the repository's files | the same, and `sdlc upgrade` refuses to run, for a patch difference too | upgrade the engine first, then `sdlc upgrade` |
| A file you edited, from another minor version | a line in `sdlc status` and the session card | what the line says: `sdlc upgrade` never touches it |
| Only the patch number | one warning per session for the hook files | `sdlc repair`, when it suits you |

`sdlc approve` in your own terminal is never blocked by a version: it prints the mismatch and goes on. After an engine
upgrade: `sdlc upgrade`, commit, then `sdlc repair` on each machine. `sdlc doctor` lists the engines it knows, with their
directories and versions. If a release gets this check wrong, `sdlc unbind` or the previous 0.8 release and `sdlc repair`
get you working again; going back to 0.7.x needs `sdlc unbind` first.

> **Official sources only:** the repository `github.com/zoujagger/zouj-ai-sdlc` and the marketplace/plugin id
> `zouj-ai-sdlc@zouj`. Copies elsewhere aren't reviewed.
>
> **What you trust:** enabling the plugin trusts github.com/zoujagger/zouj-ai-sdlc at that ref. Its hooks run as you on
> every tool call, and `bin/sdlc` is what you run to approve. So the commands and the snippet pin a release tag (`ref`),
> and moving to a new release should be a reviewed change: rerunning `sdlc setup` after an upgrade proposes it as a
> diff.

## The typed setup command
**You set the profile, by typing it.** Typed as your whole prompt, `/zouj-ai-sdlc:setup solo` (or `team`) writes the core scaffold into a repo that has none (missing files only: nothing you have is changed), sets
the repo's first profile, and commits `.aiops/config.json` alone. The reply lists every file it created and the steps
only you can do (the team roles, CODEOWNERS, committing the rest).

Claude can't do this for you: a tool call can't author a prompt, and setup run by Claude never changes that file. It
works once per repo, while the config is untouched and nothing is approved
([ADR 0003](adr/0003-first-profile-by-typed-setup-command.md)).

Want to look first? Type `/zouj-ai-sdlc:setup` alone: it checks the prerequisites, previews every change and the
gates, then asks you to type the command. Changing a profile later is a run in your own terminal:
`sdlc setup --profile solo|team [--dry-run] [--yes]`.

## In your own terminal
Inside Claude Code, `sdlc` is on PATH. In your own terminal it isn't, and a few commands are yours alone:
- `setup --profile` on a repo that has a profile;
- `approve`, `close`, `unlock`;
- `uninstall`.

Run `sdlc where` in Claude Code (or ask Claude to). Its first line is the whole command to paste; add what you want to
run after it, such as `setup --profile solo`. It names a Python and the engine's directory, in one of two forms:
- **an install in the Python's own site directory:** a virtualenv, which is also what `uv tool install` makes, or a
  system-wide pip or conda install: `<python> -I -m sdlc_engine.cli`;
- **a plugin install, a checkout, or a `pip install --user` or `--target` one:**
  ```bash
  /usr/bin/python3 -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from sdlc_engine.cli import main; sys.exit(main())' <engine directory>
  ```
  Copy it in one piece, as a line break inside the quotes makes it fail. `/usr/bin/python3` must be 3.9 or later. Without
  one, the line names the Python that ran `sdlc where`.

The line hasn't been tried from a real uv or plugin install yet, only from test copies of these layouts. Until you
choose a profile, `sdlc status` and the session card show it as `Your terminal:`.

These docs also write `/usr/bin/python3 -I <plugin>/bin/sdlc …`, which is shorter. `<plugin>/bin/sdlc` exists only in a
plugin install or a checkout, where `<plugin>` is its directory. With any other install, use the line from `sdlc where`.

## Core by default, the rest opt-in
Setup and `init` install the core scaffold:
- `.aiops/`, CLAUDE.md, REVIEW.md;
- the Makefile contract. A `setup` or `init` you run yourself wires it from the detected stack: `--stack auto` is
  the default, `--stack <name>` forces one, and `--stack none` keeps the stubs. Run by Claude, or as the typed
  setup command, they only list the commands and the terminal command that wires them. A Makefile you've edited
  is never changed;
- the project settings, CODEOWNERS and the PR template;
- the two workflows the gates need (`aiops-gates.yml`, `ci.yml`).

Nothing in it runs on a schedule or needs a secret. Add the rest by part, now or later, with
`sdlc setup --with <part>[,<part>…]` (or `--with all`, every part but `dsl`):

| Part | Adds | Needs |
|---|---|---|
| `review` | Claude reviews pull requests and answers `@claude` mentions | `ANTHROPIC_API_KEY` (or the Claude GitHub App) |
| `maintain` | control bands (`ops/bands.yaml`), the Maintain and weekly scan workflows, runbook, postmortem and retro folders | the secret, and real metric queries |
| `deploy` | the deploy workflow and release notes | `make deploy` wired, GitHub Environments |
| `governance` | policy examples, branch-protection notes, the ADR folder, Dependabot | nothing |
| `issues` | issue forms and automated triage | the secret, for triage |
| `dsl` | a validated domain model (`domain/*.dsl.json`, `scripts/validate-dsl.py`, run by `make check`); specs then need `## Domain DSL` ([docs/sdlc.md](sdlc.md#keeping-the-work-reviewable)) | nothing; name it explicitly (`--with all` leaves it out) |

`--with` only adds. A rerun without it keeps the parts you have, and the setup preview names the ones left out.

## Other install paths
**Just the plugin.** The two `/plugin` commands from the README, then, in each repo:
1. `/zouj-ai-sdlc:init` (or `sdlc init [--stack auto|none|python|node|go|java|react|angular] [--with <parts>]`);
2. type `/zouj-ai-sdlc:setup <profile>`.

**For a team, declaratively.** Commit the snippet from the README to the project's `.claude/settings.json`. `init`
and `setup` write it for you. Claude Code then offers the plugin to everyone who opens the repo.

## The target distribution model (ADR 0010)
> **Nothing below has shipped yet.** Don't uninstall the plugin or run `sdlc bind claude` in its place: until F5
> ships, the plugin's hooks are what run the always-on safety guards in every repo. The instructions above stay valid
> until each follow-up lands, and each change comes with a deprecation notice first.

[ADR 0010](adr/0010-unified-distribution-model.md) (`Proposed`) decides one route for every harness: install the
package, then `sdlc bind claude|codex|opencode`. Until F2 ships, a `uv` or virtualenv install still doesn't count for
the Codex and OpenCode launchers, as [Standalone CLI installation](#standalone-cli-installation) says. Each route's
target, with the follow-up that brings it ([roadmap](roadmap.md)):

| Route | Install | Pin | Upgrade | Removal | Follow-up |
|---|---|---|---|---|---|
| Claude Code, by `sdlc bind claude` | `uv tool install zouj-ai-sdlc==X.Y.Z`; once, `sdlc bind claude --user` (proposed flag; refused while the plugin is enabled) in your own terminal for the user-level hooks; per repo, `sdlc bind claude` for the skills | the exact version; the launcher records the interpreter, engine directory and version | upgrade the package, then `sdlc upgrade --user` in your terminal and `sdlc upgrade` per repo; `sdlc repair --user` if the launcher is damaged | `sdlc unbind claude --user` and `sdlc unbind claude` in your terminal (refused to the agent), then uninstall the package | F5 |
| The Claude Code marketplace plugin | `/plugin marketplace add`, then `/plugin install`, as today | the marketplace `ref` or `sha`, as today | `/plugin update`, then `sdlc upgrade` for the projected files | `/plugin uninstall` | deprecated through 0.x (F5), removed at 1.0 (F6) |
| The PyPI package | `uv tool install zouj-ai-sdlc==X.Y.Z`, or `pip install zouj-ai-sdlc==X.Y.Z` in a virtualenv | `==X.Y.Z` on every command | install the new pin | uninstall the package, or remove the virtualenv | F2 (the launchers find it) |
| Codex CLI and OpenCode | install the package, then `sdlc bind codex` or `sdlc bind opencode`; Codex: review the hooks in `/hooks`; OpenCode: check its log | the launcher records the interpreter, engine directory and version | upgrade the package, then `sdlc upgrade` (or `sdlc repair`), then the harness's own step again | `sdlc unbind <harness>` (the hook files are the human's), then uninstall the package | F2, F3 |
| The CI audit | the workflow installs the pinned wheel into a fresh virtualenv | `.aiops/config/engine-pin` on the base branch: one `zouj-ai-sdlc==X.Y.Z --hash=sha256:<hash>` line, the hash from the release's published hash list (without it the line has no hash and the audit fails until you complete it) | your `sdlc upgrade` rewrites the pin, reviewed in a pull request | delete the workflow and the pin file, in a reviewed pull request | F4 |

**If you use the marketplace plugin today.** It keeps working through 0.x. Once F5 ships, the path is, in this
order:
1. install the package (`uv tool install zouj-ai-sdlc==X.Y.Z`);
2. `/plugin disable`, then close the session;
3. in your own terminal, `sdlc bind claude --user`, which writes the user-level hooks that run the always-on safety
   guards (it is refused while the plugin is enabled, so the guards never run twice);
4. `sdlc doctor`, which must show the user-level hooks;
5. `/plugin uninstall`;
6. `sdlc bind claude` in each repo, for its skills and agents.

Skip step 3 and no guard runs anywhere once the plugin is gone; between steps 2 and 3 none runs either, which is why the
session is closed after `/plugin disable`. The skills become `/sdlc-<id>`, and the setup command becomes `/sdlc-setup
<profile>` (proposed, F5); until then the [typed setup command](#the-typed-setup-command) above is the one to type. The
deprecation notice shows in `sdlc doctor`, the session card and the release notes (F5). The plugin may go at 1.0 (F6).

**If you use the PyPI package 0.7.x today.** It keeps working through 0.x, and its commands don't change. After F4,
`sdlc upgrade` writes the CI pin file and refreshes the projections; the notice shows in `sdlc doctor` and the
release notes. The old behavior may go at 1.0 (F6).

**If a repo is bound for Codex or OpenCode today.** It keeps working through 0.x: a launcher that a 0.7 release wrote gets
a warning once per session, not a block, until 1.0. `sdlc repair` rewrites it with the recorded interpreter, engine
directory and version; then do Codex's `/hooks` review or check OpenCode's log, as today. Old launchers without a recorded
engine may go at 1.0 (F6). Two exceptions block with `G-VER-01`: a launcher you edited by hand (`sdlc list-installed` shows
it as `modified`: undo the edit, then `sdlc repair`), and one bound from an unreleased `main`, which carries a version and is
compared like any other.

## Profiles
Profiles change only how a human approval is proven. The workflow and every gate are the same:

| Profile | Approval proof | For |
|---|---|---|
| `solo` | the typed phrase + its approval commit | one developer, trying it out |
| `team` | the same, plus a pull request review by a member of the gate's role (`team.roles`), read by CI | teams, regulated or high-risk repos |

`team` needs each gate's approvers named as GitHub logins (GitLab usernames on GitLab): see
[approver setup](approver-setup.md). Not sure how far
to go? The [adoption ladder](adoption.md) goes one step at a time, from the plugin alone to `team` with the Maintain
loop.

Without `.aiops/`, the plugin's **SDLC gates are dormant** until you run setup or init. Its safety guards are on in
every repo:
- secret reads, and environment dumps (`env`, `printenv`, `export -p`, a bare `set`, `ps e`);
- the human-only engine commands (`sdlc approve|close|unlock|hook`, the former alias `prompt`, a real `sdlc uninstall`),
  however the engine is started, a hook launcher's prompt event run by hand, approval trailers and changes to
  `CLAUDECODE` (ADR 0004): they may name another repo's gate;
- the agent approving a pull request or merge request in the forge (`gh pr review --approve`, `glab mr approve` and
  their `api` forms, G-GATE-08);
- force-push and history rewrites;
- production deploys;
- writes (Edit/Write and shell) to secrets outside the repo, your shell startup files, PATH, global git config and
  the installed plugin.

## Configuration
Per repo, human-owned:
- **`.aiops/config.json`:**
  - `profile`: set once by the typed `/zouj-ai-sdlc:setup <profile>`, changed by `sdlc setup --profile` in your
    terminal;
  - `lock_when_idle` (default true);
  - `commit_approvals`;
  - `main_branch`;
  - `audit_log` (default true): the [audit log](#audit-log) of guard decisions; `false`, or a path;
  - `team.roles` under `team`: each gate's approvers as GitHub logins or GitLab usernames
    ([approver setup](approver-setup.md)).
- **`.aiops/config/{readonly-exempt,protected-paths,secret-paths,test-paths}`** extend the plugin's `defaults/`.
- **`SDLC_HOOK_PROFILE=spike`** lifts the read-only lock and `make check` for throwaway exploration. The approval and
  merge gates still hold.
- **The active intent** comes from the branch (`feat/NNNN-*`), else `sdlc use NNNN`, else `$AIOPS_INTENT`.
- **Unattended state 4:** plugins can't grant permissions. Either:
  - start the session in auto mode (`claude --permission-mode auto`; a user setting, which Claude Code ignores in
    project settings), or
  - add the allow-rules from `.aiops/README.md` to `.claude/settings.json`.

  The guards run either way.

### Audit log
In a repo with `.aiops/`, each guard decision adds one JSON line to `.aiops/logs/audit.jsonl`, on your machine only.
Git ignores it, unless the repo tracks the file or undoes the rule (`sdlc doctor` warns), and the agent's edits to it
are refused.

| Field | Value |
|---|---|
| `ts` | UTC time, to the millisecond |
| `v` | the format's version, `1` |
| `guard` | `guard-read`, `guard-files`, `guard-tests`, `guard-bash`, `guard-deploy`, `pre-bash`, `pre-edit`, or the adapter (`codex`, `opencode`) for its own refusals |
| `decision` | `allow` or `block` |
| `reason` | for a block, the rule id and its title; for an allow, `null` |
| `actor` | `claude-code`, `codex` or `opencode` |
| `tool` | the tool's name as the guards see it |
| `target` | the file's path, or the folder a search looks in (never its pattern); under your home folder it starts with `~`. For a shell command, only its first program's name, or `other` when it isn't a known one (one found only among WSL's Windows folders included). `null` for an MCP tool |

- **Never logged:** commands, file contents, tool arguments, prompts and block messages. File *names* are.
- **Size:** at 5 MiB the file becomes `audit.jsonl.1`; three old files are kept, about 20 MiB in all.
- **Move it or turn it off:** set `audit_log` in `.aiops/config.json` to `false` or to a `.jsonl` path inside the repo.
  `SDLC_AUDIT_LOG` (`off`, `on`, or a path, which may be outside the repo) wins over it. Except for the default one, the
  folder must exist, and keeping the file and its old copies (`<path>*`) out of git is up to you.
- **If it can't be written,** the guards decide the same and say nothing. `sdlc doctor` tells you.
- It is a diagnostic record, not evidence: anything running as you can change it. CI's audit is the guarantee.

## GitLab CI
The `team` audit reads GitLab.com and self-managed GitLab as well as GitHub (0.5.1,
[ADR 0007](adr/0007-gitlab-approvals.md)):
- `sdlc init --with gitlab` (or `sdlc setup --with gitlab`) writes `.gitlab/aiops-gates.gitlab-ci.yml`; include it
  from `.gitlab-ci.yml`. `--with all` leaves it out: a forge is a choice.
- Under `team`, add the CI/CD variable `GITLAB_TOKEN` (a project access token with `read_api`, masked, not
  protected); `solo` needs no token.
- The audit picks the forge from `GITLAB_CI` or `GITHUB_ACTIONS`, which the CI sets. A runner that sets neither
  needs `AIOPS_FORGE=gitlab` (or `github`) in the job's environment; with none, under `team`, the audit fails.
- **Self-managed GitLab with a private CA:** the audit verifies the certificate of `CI_API_V4_URL` against the
  system trust store. Point `SSL_CERT_FILE` at a bundle that includes your CA (for example
  `SSL_CERT_FILE: /etc/ssl/certs/ca-certificates.crt` after adding it in the job's image). There is no switch that
  turns certificate checks off.
- Project settings (merge method, approval settings, protected branch): see
  [branch protection](../templates/scaffold/docs/branch-protection.md#gitlab).

## Upgrading to 0.5.0
0.5.0 has two profiles, `solo` and `team`, and no local signing
([ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)). After you upgrade the plugin, `sdlc doctor` and
`sdlc upgrade` list what v0.4.4 left that is no longer read; nothing is removed for you. In a reviewed change:
- set `profile` to `team` if it says `strict` (until then it reads as `team`, with a warning), or to `solo`;
- remove `require_signed_approvals` and `approval_key_policy` from `.aiops/config.json`;
- delete `.aiops/config/allowed-signers` and `.aiops/config/legacy-approvals`;
- under `team`, fill in `team.roles` with each gate's GitHub logins;
- give `aiops-gates.yml` `permissions: pull-requests: read` and `GITHUB_TOKEN: ${{ github.token }}` in the audit
  step's env (`sdlc upgrade` offers the new template).

Approvals already on the target branch keep passing; `sdlc legacy-approvals` is retired.
