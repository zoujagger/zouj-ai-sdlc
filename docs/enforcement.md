# What is enforced (and how)

The table describes the Claude Code route. Codex CLI (0039) and OpenCode (0040) run the same rules through their
adapters, with the differences in the [threat model](architecture.md#threat-model) and the
[known gaps](architecture.md#known-gaps-intent-0006): OpenCode has no approval route, and its idle check only warns.

| Rule | Mechanism |
|---|---|
| Only a human opens a gate | A `UserPromptSubmit` hook accepts the phrase only as the *whole* prompt. It stamps `approved-by/at/via/sha256` and commits the file alone (unsigned since 0.5.0), with an `AIOps-Approval:` trailer; under `team` CI also needs a role member's pull request review. These are blocked: edits to `status`/`approved-*`/`id`, disguised `sdlc approve` calls, env-marker tampering and forged trailers |
| States 1-3 are read-only | `sdlc hook pre-edit` and `pre-bash` block writes outside `.aiops/` and docs: Edit/Write, redirects, `sed -i`, `cp/mv/rm`, package installs, formatters, and `git add/commit/apply/stash` of code |
| Artifacts in order | `spec.md` needs an approved intent, `plan.md` an approved spec, `review.md` an approved plan. New artifacts start as Draft |
| Approvals can't silently drift | Editing an approved body re-closes its gate. Plans keep their approval when steps are ticked and the Deviation log grows |
| Schema-valid artifacts | `schemas/*.json` define the required front matter and sections and the AC ids, and require every AC to be covered by the plan and the review. Checked after each edit and before each approval |
| Definition of done | When Claude stops with uncommitted changes (outside `.aiops/state/`) or a `/fix` test lock active, the Stop hook runs `make check` and sends a failure back to Claude to keep working (`G-STOP-01`). It doesn't run when the working tree is clean (work already committed), on the second consecutive stop, under `SDLC_HOOK_PROFILE=spike` (unless a test lock is active), with `SKIP_STOP_VERIFY=1`, or without `make`. The CI `check` job is the backstop. A PASS review goes stale if code changes after it |
| Human-only final gate | These are blocked: merging on main, `gh pr merge`/approve, pushing to main, and production deploys |
| CI audit | `aiops-gates.yml` runs `sdlc validate --all --ci --base <target>`. Every open gate must trace to a single-file approval commit (digest, trailer, not agent-authored). Under `team`, each approval commit the PR brings in also needs an `APPROVED` review by a login in the gate's role, from the **target branch's** `team.roles` (ADR 0006); `solo` stops at the structural checks |
| `.aiops/` integrity | From the shell, these can't be deleted, moved or overwritten (`G-FILE-05`): `.aiops`, intent folders and their files; the repo; a directory above it; a directory holding a protected path or a tracked secret. Archives, `git stash pop`, and merges or rebases from branches other than main can't bring in `.aiops/config*`, settings or protected paths (`G-FILE-06`). `git pull` off main is refused (fetch, then an inspected merge). A git-tracked `.aiops/` counts as initialized |
| Always-on safety | In **every** repo: secret reads and writes (Read/Grep/Glob and shell), credentials, force-push, history rewrites, production deploys |
| SDLC-only guards | Active after `sdlc init`: protected paths, push-to-main, the merge gate, the `/fix` test lock, `make check` |

Local hooks are a strong deterrent, not a sandbox. The CI audit plus CODEOWNERS on `.aiops/` are the backstop
([threat model](architecture.md#threat-model)).

**Fail closed.** Claude Code blocks a tool call only when a PreToolUse hook exits 2; any other non-zero exit lets the
call through. So a hook that can't do its job blocks instead. The gate guard (`G-FAIL-01`) and the state engine
(`G-FAIL-04`) map a crash to exit 2. Every other hook script is a thin adapter over the Python core (0022, 0023): no
python3, a python3 that exits with anything but 0 or 2, or a missing adapter module blocks (`G-FAIL-04`), and so does a
TERM, INT or HUP signal (`G-FAIL-05`); no hook needs jq, and the core blocks input that isn't a JSON object
(`G-FAIL-02`), an internal failure, an input over its bound or a path it can't resolve (`G-FAIL-05`, with the
exception, the signal or the path), and a pattern list it can't use (`G-FAIL-06`: it can't be read; it's a FIFO, a
device or a directory; it's over 1 MiB; it holds an extglob operator, a pattern with more than two `*` or one over 256
bytes; it is the plugin's own list and is missing; or its path can't be resolved; an absent optional list still means
no rule). The secret-read scan blocks (`G-FAIL-03`) on a `secret-paths` list it can't use, and on its bound: it walks a
glob itself, every redirect target included, at most 1,024 directory entries per glob and 5 s per call, and the block
names the glob. `guard-bash` and `guard-deploy` block a command over 65,536 bytes (`G-FAIL-05`); `guard-deploy`'s
patterns and `guard-bash`'s gcloud check run on linear scanners. Since 0025 the gate guard (`engine.sh pre-bash`)
blocks a raw command over 65,536 bytes before any parsing too, the shell tokenizer is linear, and the gate guard's own
glob expansion, protected-file listings and `git ls-files` lookups are bounded (1,024 entries per glob, 65,536 per
listing, one 5 s deadline per call, a git timeout included): past a bound it blocks with `G-FAIL-03`. In an initialized repo `post-edit-format` and
`stop-verify` block too when the engine can't run; `stop-verify` blocks once and lets a second consecutive stop through
on every engine failure, so it can't loop. Not covered, so these still let the call through: SIGKILL; a stream of
signals, or any signal other than a single TERM, INT or HUP, including one the agent sends to the hook processes; a
pattern list swapped by another process between the core's checks and its read; a command under that bound on a host slow enough that the guards' regexes (quadratic in the
command's length; known before 0020) outlast a 60 s hook timeout; a `tar -x` archive's member list and the git calls
that judge incoming changes (stash, merge, rebase, cherry-pick), still outside the pre-bash deadline
([Known gaps](architecture.md#known-gaps-intent-0006)); under the `/fix` test lock, a write through a
repo symlink to a test file from a shell command (`guard-bash` normalises `..` as text but doesn't follow links), and
the shell scan's secret check, which follows no symlink either; and a hook script that can't start or times out.

## Components
| Kind | Location | Contents |
|---|---|---|
| Skills | `skills/` | `using-zouj-ai-sdlc` (bootstrap, injected at session start) · core states `intent` `spec` `plan` `implement` `review` `pr` `status` · `init` `fix` `parallel` · Maintain `deploy` `triage` `incident` `postmortem` `retro` `release` `learn` `adr` `security-check` · `help-me` `onboard` · policies (security, compliance, UX, brand) |
| Agents | `agents/` | 12 role agents, from product-analyst (state 1) to incident-responder (Maintain): [who does what](sdlc.md#who-does-what) |
| Hooks | `hooks/hooks.json` | SessionStart, UserPromptSubmit (approvals), PreToolUse (gate, lock, bash, files, tests, deploy guards), PostToolUse (validate + format/lint), Stop (`make check` on uncommitted changes or a test lock) |
| Engine | `bin/sdlc`, `lib/sdlc_engine/`, `schemas/` | the `sdlc` CLI and the hook dispatcher (all commands: [COMMANDS-QUICK-REF.md](../COMMANDS-QUICK-REF.md)) |
| Templates | `templates/artifacts/`, `templates/scaffold/` | artifact templates · what `init` copies into a repo (Makefile contract, CLAUDE.md, REVIEW.md, CI, bands) |
| Tests / evals | `tests/`, `evals/` | deterministic guard tests (`make test`) · behavioural evals (`make evals`, the `claude plugin eval` format) |
