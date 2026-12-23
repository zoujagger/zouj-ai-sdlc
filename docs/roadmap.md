# Roadmap: easier adoption, same playbook

> Status as of v0.7.4 (2026-12-23). First approved by zoujagger on 2026-11-03. Each item ships as its own intent
> through the plugin's own workflow (`.aiops/NNNN-slug/`, `sdlc status`).

## Non-negotiable: the AI-Native SDLC Playbook workflow (`docs/sdlc.md`)
Every install path, profile, scope and convenience command below must keep all of these. They are tested, not just
documented:
1. **The stages run in order, each with its artifact:**
   - Intent → `intent.md`
   - Design → `spec.md`
   - Build (Plan mode, read-only) → `plan.md`
   - Build (execution) → code with TDD `Red:` evidence
   - Test
   - AI review → `review.md` and `pr.md`
   - Deploy and release
   - Maintain → a **new** `intent.md`
2. **Humans make the gate decisions:** `Intent Approved`, `Spec Approved`, `Plan Approved`, the merge, and the
   production approval. The agent can never make them.
3. **The read-only lock in states 1-3.** The Stop hook requires `make check` green. The merge and push-to-main
   guards and the deploy guard stay on.
4. **Fresh-context review before the merge.**

Profiles and setup may change only *how strongly* a human decision is proven: the typed phrase and its approval commit
(`solo`), plus a role member's pull request review (`team`, since 0.5.0), with the CI audit. They also change how much
ceremony comes with it. They never change *whether* a gate exists or *who* decides.

## Shipped (v0.2.0 → v0.7.4)
| Phase / milestone | Version | Key outcomes |
|---|---|---|
| Phase 1: first approved plan in 10 minutes | 0.2.0-alpha.2 | Guided `sdlc setup` with profiles, preview and one confirmation; the team auto-install snippet; a task-first README; TROUBLESHOOTING.md, COMMANDS-QUICK-REF.md, issue templates, `sdlc feedback` |
| Phase 2: a safe lifecycle | 0.2.0-alpha.3 | Install-state; `sdlc list-installed`, `repair`, `upgrade`, `uninstall`; rule ids, `sdlc why` and exact-command allowances; `/zouj-ai-sdlc:configure` |
| Adoption: first run | 0.2.0-beta.1 | A repo's first profile set by the typed `/zouj-ai-sdlc:setup <profile>`; `sdlc where`; a core scaffold with opt-in parts; the guard gaps of intent 0005 closed |
| Adoption, part 2 | 0.2.0-beta.2 | README funnel; stack auto-detection for the Makefile contract (Java, Node/React/Angular, Python, Go) |
| Spec quality | 0.2.0-beta.3, beta.4 | Scope sizing, the opt-in `dsl` part, sharper specs; the intent skill starts from what is already known |
| First release | 0.2.0, 0.2.1 | AGPL-3.0-or-later; framework positioning and contribution-licensing docs |
| Fail-closed guards | 0.3.0 | The PreToolUse bash guards block on internal errors (`G-FAIL-03`, `-05`, `-06`) |
| Governance core | 0.4.0 – 0.4.4 | Every guard decides in one harness-neutral Python core; bounded hooks; shell-parser gaps closed; the gate guard split into a layered package with written port contracts |
| Profiles and forge-attested approvals | 0.5.0 | `solo` and `team`; approvals proven by the approval commit and, under `team`, a role member's pull request review (`G-GATE-08`) |
| GitLab | 0.5.1 | `GitLabForge`, a second `ForgeAdapter`, reads merge request approvals; `forges.select` picks the forge ([ADR 0007](adr/0007-gitlab-approvals.md)) |
| Harness and distribution sequence | 0.6.0 | 0031: the `HarnessAdapter` contract with per-event enforcement capabilities (the `AgentAdapter` alias kept); 0032: CLI surface cleanup and standalone distribution (`uvx`/`pipx`); 0033: canonical `AGENTS.md` guidance with `sdlc bind`/`unbind` |
| Native harnesses | 0.7.0 | A projection engine with an install-state ledger; canonical skills and agent role contracts; native adapters for Codex CLI (hooks) and OpenCode (plugin) beside Claude Code; Gemini CLI guidance and skills only (advisory); published to PyPI |
| Stabilization | 0.7.1 | 0042: no bytecode in the wheel or sdist; 0043: `sdlc --version` and `-V` |
| Release automation | 0.7.2 | 0044: tag-driven releases to PyPI through Trusted Publishing (OIDC) and the GitHub Release, from `release.yml` |
| Release hardening | 0.7.3 | 0045: release notes extracted without the write token; `actions/download-artifact` pinned to a commit sha |
| Auditability & install checks | 0.7.4 | 0048: a local audit log of guard decisions; 0047: CI installs the wheel with pip and uv, and the docs name only those two; 0046: no bytecode in adopters' repos |

<details>
<summary>Phase 1 and 2 notes: what those phases left out</summary>

### Phase 1: 0.2.0-alpha.2, "first approved plan in 10 minutes" (shipped)
Built as intent `.aiops/0003-guided-setup/`: guided `sdlc setup` with profiles, preview and one confirmation; the
team auto-install snippet; a task-first README; TROUBLESHOOTING.md, COMMANDS-QUICK-REF.md, issue templates and
`sdlc feedback`. Not shipped from this phase: an install-scope choice, and a confirmation inside `init` (setup has it;
`init` stays a direct command). Details: the intent folder and CHANGELOG.md.

### Phase 2: 0.2.0-alpha.3, a safe lifecycle (shipped)
Built as intent `.aiops/0004-safe-lifecycle/` (#11 rule ids, #12 the lifecycle): install-state;
`sdlc list-installed | repair | upgrade | uninstall`; rule ids, `sdlc why` and exact-command allowances that can't touch
a gate (only `G-ENV-03` and `G-BASH-07` are allowable); `/zouj-ai-sdlc:configure`. Not shipped from this phase:
install-state rows in `doctor`. The guard gaps found on the way were closed by intent `.aiops/0005-guard-gaps/`
(0.2.0-beta.1); the rest is intent 0006.

</details>

<details>
<summary>Historical comparison: ECC patterns (2026-11)</summary>

The comparison that shaped Phases 1 to 3, written before 0.2.0. The right column describes the plugin **as it was
then**; most of those gaps are closed (see the table above).

| ECC pattern | What it looks like | zouj-ai-sdlc today |
|---|---|---|
| **One pinned, guided setup command** | `npx ecc-universal@2.2.3 setup` checks prerequisites, inventories existing installs and plugin scopes, previews every change, asks once to confirm, and is **rerunnable** to update, change scope or change the hook profile. Supports `--dry-run` and `--yes` for CI | Two `/plugin` commands, then `/zouj-ai-sdlc:init` per repo, then manual signing setup (6 commands, 3 files) |
| **Native plugin path, documented as an equal option** | `/plugin marketplace add …` + `/plugin install ecc@ecc`, plus a **declarative `settings.json` snippet** (`extraKnownMarketplaces` + `enabledPlugins`) | Native path only; no declarative snippet. Teammates must each install by hand |
| **Install profiles and explicit hook consent** | `--profile minimal\|core\|full`, `--no-hooks` / `--enable-hooks`; the installer stops before writing hooks without an explicit choice | All or nothing: init turns every gate on. Only `SDLC_HOOK_PROFILE=spike` exists |
| **Lifecycle commands** | `list-installed`, `doctor`, `repair`, `uninstall --dry-run`, backed by **install-state** that records only the files ECC owns | `sdlc doctor` only. No upgrade, repair or uninstall, and init skips existing files without saying what changed |
| **Per-rule runtime controls** | `ECC_HOOK_PROFILE`, `ECC_DISABLED_HOOKS="pre:bash:…"` with stable hook ids | Blocks have no ids and can't be disabled one at a time (the source of the false-positive frustration) |
| **"Start using" table by task** | "Building a feature → /ecc:plan …", "Fixing a bug → …" | The README explains the state machine, but there's no task-first entry point |
| **Support surfaces** | TROUBLESHOOTING.md, COMMANDS-QUICK-REF.md, issue templates (`install-problem.yml`, `quick-feedback.yml`), `ecc feedback`, "never uploads diagnostics" | A threat model and architecture docs; no troubleshooting page, quick reference or issue templates |
| **Beginner path per OS** | A Windows walkthrough: check `node --version`, `git --version`, `claude --version`, then one command | Linux-only assumptions (`/usr/bin/git`, `realpath -m`), no prerequisite check |
| **Trust signals** | "Official sources only" warning, a short plugin id `ecc@ecc`, pinned versions in every command, rich marketplace metadata (version, category, tags, homepage) | Long namespace (`/zouj-ai-sdlc:intent`), sparse marketplace entry, no icon |
| **In-plugin reconfiguration** | `/ecc:configure-ecc` runs the same safe flow from inside Claude | None |

**Don't copy:**
- ECC's breadth (7 harnesses, 300+ skills, sponsor banners, a very long README).
- An npm dependency. The engine stays stdlib-only Python (the user's standing rule: keep dependencies).
- ECC's "no-hooks / minimal" install. For us, hooks *are* the workflow. A profile without them would leave the
  playbook.

</details>

## Next horizons

### 0.7.x — Stabilization, distribution & minimal auditability
- **Packaging.** Shipped by 0042 (0.7.1): `.pyc` and `__pycache__` are excluded from the wheel and sdist, so a
  test run before a build can't leak them.
- **`sdlc --version`.** Shipped by 0043 (0.7.1): `sdlc --version` and `-V` print `zouj-ai-sdlc X.Y.Z` from the packaged
  `plugin.json`, on every install route.
- **PyPI Trusted Publishing.** Shipped by 0044 (0.7.2): a pushed `vX.Y.Z` tag publishes from
  `.github/workflows/release.yml` through an OIDC trusted publisher (no token) and creates the GitHub Release.
- **Install smoke test.** Shipped by 0047 (0.7.4): CI installs the built wheel with pip, `uv tool install` and `uvx`, and
  runs `sdlc --help`, `sdlc --version` and `sdlc setup --dry-run` from each.
- **Codex parity audit.** Re-check the Codex CLI adapter against Codex's current hook payloads and tools, and the
  corpus differences it lists.
- **Contributor docs.** How to add a rule, an adapter or a canonical skill, and how to cut a release.
- **A minimal decision audit log.** Shipped by 0048 (0.7.4): an `AuditSink` that appends each guard decision to
  `.aiops/logs/audit.jsonl`, with no change to what is decided. Still to come: a lightweight read-only way to inspect
  it (a proposed `audit` subcommand, or a `--json` flag on `status`).

### 0.8.0 — Next minor
- **Remove the deprecated hook aliases** (`pre-edit`, `pre-bash`, `prompt`, `session-start`, `post-edit`) and the
  retired `legacy-approvals` notice, as announced in 0.7.0.
- **Evals in CI.** Weekly and on changes to skills, agents, hooks and CLAUDE.md; about 20 cases; an opt-in eval
  workflow for consumers.
- **One-pass approval for small changes** (`/fix` and `risk: low`). One phrase opens every pending gate whose
  artifact validates, still as single-file approval commits. Who decides, and what CI audits, don't change.
- **A shorter identity.** A short alias plugin id or command namespace (for example `/sdlc:intent`) and a naming note
  listing the repo, plugin id and package name; fuller marketplace metadata (version, category `workflow`, tags,
  homepage) and an icon.
- **SDLC metrics and observability**, if needed: built on the audit log (gate lead times, blocks by rule id).

### Demand-driven / 1.0
- **More harnesses, only on real user demand.** Gemini CLI has guidance and skills only today; a native adapter
  needs its own `HarnessAdapter` that maps its events to the same `ToolCall` model and declares its real enforcement
  mode. Give each harness one guided path and never stack install methods.

<details>
<summary>Carried over from earlier phases, not yet scheduled</summary>

- **Cross-platform.** macOS (Apple's python3 stub, bash 3.2, BSD `realpath`) and a CI matrix of ubuntu and macos;
  Windows through a WSL walkthrough with prerequisite checks.
- **Docs and reach.** A listing in Anthropic's plugin directory; a nit cap in REVIEW.md.
- **From Phases 1 and 2.** An install-scope choice, a confirmation inside `init`, and install-state rows in `doctor`.

</details>

<details>
<summary>How each phase is verified</summary>

### Verification (per phase)
- **Playbook conformance, in every phase:** a new `tests/test_playbook.py` runs for each profile × scope (`solo`,
  `team`; two since 0.5.0) and checks that:
  - a fresh repo walks states 1 → 6 only through the human phrases
  - code is read-only in states 1-3
  - the agent can't approve, merge, push to main or deploy
  - `review.md` is required before state 6
  - an `allowed-commands` entry for a gate rule is rejected

  The `docs/sdlc.md` table is the checklist.
- **Phase 1:**
  - In a clean container, `sdlc setup --dry-run` lists every change and writes nothing.
  - `sdlc setup --profile solo --yes` reaches state 1 in a fresh repo.
  - A second user cloning the repo gets the plugin prompt from `.claude/settings.json`.
- **Phase 2:**
  - `init` → `upgrade` → `uninstall --dry-run` round-trips with only managed files touched.
  - Tests in `tests/test_cli.py` follow the `Init::test_scaffold_pins_and_protects` pattern.
- **Phase 3:** the CI matrix is green on ubuntu and macos, and `uvx zouj-ai-sdlc@<pin> setup --dry-run` works from
  a machine with no clone.

</details>
