---
id: 0029
title: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)
status: Approved
owner: zoujagger
initiator: zoujagger
source: zoujagger's request of 2026-12-13 after the v0.4.4 release (Horizon 2, v0.5.0); lib/sdlc_engine/{setup,approvals,machine,cli,migrations}.py and core/contracts.py at v0.4.4 (6c85d7f); docs/architecture.md "Threat model" and "Approval isolation"
created: 2026-12-13
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-13T12:03:43Z
approved-via: cli
approved-sha256: 0fca4269d166ea829151be830778359b3b1053dffe6a2c285e85014864e0379a
---

# Intent: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0)

<!-- State 1 BRAINSTORMING. Written from zoujagger's request of 2026-12-13, which fixed the goal, the invariants and the
     out-of-scope items. The facts below were checked read-only on main at v0.4.4 (6c85d7f) on 2026-12-13; where the
     request and the repo differ, Open questions says so and proposes an answer. -->

## Problem
A repo picks one of three governance profiles (`setup.PROFILE_CONFIG`), which differ only in how an approval is proven:

| Profile | Config written | Proof of a human approval |
|---|---|---|
| `solo` | `require_signed_approvals: false`, `approval_key_policy: "any"` | the typed phrase and an unsigned approval commit |
| `team` | `require_signed_approvals: true`, `approval_key_policy: "human"` | an SSH-signed commit: a passphrase key not in ssh-agent |
| `strict` | `require_signed_approvals: true`, `approval_key_policy: "sk"` | an SSH-signed commit with a FIDO `sk-` key touch; CODEOWNERS required on `.aiops/` |

The signed profiles cost a lot to adopt:
- a dedicated signing key;
- `.aiops/config/allowed-signers` and `legacy-approvals` to maintain;
- `approve` and `doctor` key-policy checks;
- `ssh-keygen -Y` verification in CI (`approvals.audit`, git's `%G?`).

And they still run as the same OS user as the agent. Only level 1 of "Approval isolation" (a separate user or a clean
clone) holds against a hostile agent. Meanwhile the forge already authenticates every developer, and a pull request
review is an approval no agent can make as another person.

Facts checked at v0.4.4 that shape the work:
- **Two different "strict".** The governance profile above is one. `SDLC_HOOK_PROFILE` is the other: `standard`,
  `strict` or `spike` (`machine.profile`, `inner_loop.hook_profile`, `docs/governance.md` "Hook profiles"). It sets how
  hard the read-only lock and the format, lint and check hooks are, and nothing about approvals.
- **Where signing lives.**
  - The engine: `approvals.py` (66 references), `setup.py` (40) and `cli.py` (42). `DEFAULT_CONFIG` in `machine.py`
    defaults to `team` with signed approvals.
  - The docs: `docs/approver-setup.md`, `docs/architecture.md` ("Threat model", "Approval isolation"),
    `docs/install.md`, `README.md`, `TROUBLESHOOTING.md`, `SECURITY.md`, `docs/adr/0003-…`.
  - The skills: `skills/configure`, `setup`, `init` and others.
  - The tests: `tests/test_engine.py`, `test_setup.py`, `test_cli.py`, `test_playbook.py`.
  - About 80 files mention it in all.
- **The CI audit today** (`sdlc validate --ci --base`, `approvals.audit`) reads config, signers and the legacy list from
  the base branch. It checks that each open gate came from a single-file approval commit with the right digest, not
  co-authored by Claude, and, when signing is required, signed by an allow-listed key. It reads git only; no forge API.
- **Guards that touch signing.** The gate guard refuses `git config` of signing keys (`gpg.*`, `user.signingkey`) and
  writes to `~/.ssh` and the toolchain (`guards/git_ops.py`, `defaults/toolchain-paths`). These are guard decisions,
  which this intent keeps unchanged.
- **This repo dogfoods the signed model.** `.aiops/config.json` sets only `approval_key_policy: "any"` (so `team`
  defaults with signing required). It has `.aiops/config/allowed-signers` and `legacy-approvals`, and its own approvals
  are SSH-signed. Its CI audits a PR with the base branch's engine, so this intent's own approvals are still checked by
  v0.4.4's rules.
- **No forge reviews are read anywhere.** The production gate is a GitHub Environment (`docs/governance.md`), outside
  the engine.
- **Cold start at v0.4.4** (`scripts/cold-start.py`, median of 20): (a) `adapters.claude_code` 24.2 ms, (b) `cli`
  72.4 ms, (c) `guards` 67.4 ms, bare 15.2 ms.

## Desired outcome
- **Two governance profiles, `solo` and `team`.** `strict` is gone from setup, the CLI, `doctor`, the config and the
  docs. `solo` is one developer with local human-only gates, set up in under 5 minutes. `team` is several developers,
  each gate's approval attested by a forge-authenticated person in the role the config names for that gate.
- **No local SSH signing.** No signing key, `allowed-signers`, key policy or `ssh-keygen -Y` check remains in setup,
  approve, doctor or the CI audit. Under `team` the audit verifies approvals through the forge (GitHub in this intent),
  behind `ForgeAdapter`.
- **Existing repos keep working.** A repo on `strict`, or with signing keys and signer files, is told exactly what to
  change and keeps passing CI across the switch. Approvals already merged stay valid.
- **The profile stays human-owned.** It is set and changed only by the human (ADR 0003), and an agent can neither
  downgrade `team` to `solo` nor edit the governance config.
- **Released as 0.5.0**, every doc, skill, template and eval consistent with the two-profile model, and a new ADR
  recording the decision.

## Users & systems affected
- **Users:**
  - solo developers: less setup;
  - teams: a review in the forge instead of a signing key;
  - existing adopters on `team` or `strict`: a migration.
- **Systems:**
  - `lib/sdlc_engine/{approvals,setup,cli,machine,migrations,lifecycle}.py` and `core/contracts.py`;
  - a GitHub forge implementation;
  - `defaults/`, `schemas/`;
  - `templates/scaffold/` (config, `aiops-gates.yml` and its permissions, CODEOWNERS, branch-protection doc);
  - `skills/*`, `evals/`;
  - `README.md`, `COMMANDS-QUICK-REF.md`, `CLAUDE.md`, `REVIEW.md`, `TROUBLESHOOTING.md`, `SECURITY.md` and
    `docs/*.md`;
  - a new `docs/adr/0006-…`;
  - the tests of approvals, setup and profiles.

## Constraints
- **No guard decision drift.** Every `G-*` decision (shell, path, git, secret, human-only, deploy) stays as it is. The
  911-call corpus and the gate guard's tests replay unchanged. Only tests of profiles, approvals and signing change, and
  each change is logged.
- **Latency.** The hook path (`adapters.claude_code`) stays within +2 ms of v0.4.4's median and never imports
  `typing`, `guards` or `core/contracts.py`. Forge code is imported only by the CI audit.
- **Stdlib only, Python ≥ 3.9, POSIX and bash 3.2.** The forge is reached with `urllib` in CI, never in a hook.
- **Fail closed.** If the audit can't reach the forge or read an approval, it fails; it never passes.
- **Two review rounds at most**, under 0028's rule:
  - If round 1 finds code issues, one bounded step fixes them.
  - If round 2 finds something also on main, or a wording mismatch, the docs are narrowed.
  - A regression is reverted.
- Every AC is an explicit, checkable list.

## Out of scope
- GitLab (`ForgeAdapter` for GitLab CI), the Gemini CLI and Codex CLI adapters, and `.git/aiops-audit.jsonl`: later
  intents.
- Any change to what a `G-*` guard decides. That includes the guards that protect git signing config and `~/.ssh`:
  they stay, as protection of the git toolchain.
- The hook profiles (`SDLC_HOOK_PROFILE`), unless the first open question decides otherwise.

## Open questions
All nine answered by zoujagger on 2026-12-13: items 1 to 8 as proposed; item 9 as below. 0029's own approvals stay
SSH-signed until this PR merges, since main (v0.4.4) audits it.
- [x] **`strict` names two things.** Proposed: remove only the governance profile `strict`, and keep the hook profile
  `SDLC_HOOK_PROFILE=strict`. The hook profile is unrelated to approvals and isn't a "governance profile". The docs
  will call it "hook profile" everywhere so the two can't be confused. (zoujagger)
- [x] **How `team` approvals are proven in CI** (the core design question). An approval is still the human's typed
  phrase and a single-file approval commit, as today, unsigned. CI then needs a forge-authenticated human per gate.
  Proposed:
  - The audit (`--ci`, on a pull request) checks each approval commit the PR brings in (`base..head`).
  - For each one, an **approving PR review** must exist from a person in that gate's role (the role config below),
    made at a head commit that contains the approval commit.
  - Reviews are read through `ForgeAdapter`. For GitHub that is the REST API with the workflow's `GITHUB_TOKEN`, so
    `aiops-gates.yml` gets `pull-requests: read`.
  - GitHub doesn't let a PR's author approve their own PR, so `team` needs at least two people.

  Alternatives:
  - a PR comment command by a role member;
  - branch protection and CODEOWNERS alone, with CI checking structure only.
  (zoujagger)
- [x] **How `solo` approvals are proven.** Proposed: as `solo` today, minus signing. Locally:
  - the typed phrase and the human-only checks (G-GATE-06, G-GATE-07, G-ENV-02);
  - the artifact guard (G-ART-*).

  In CI: a structural check (single file, digest, trailer, not co-authored by Claude). The docs will say plainly that
  under `solo` the local guards are a deterrent. Nothing in CI can tell an approval commit the agent made with the
  human's credentials from the human's, as is already true of `solo` today. (zoujagger)
- [x] **The role config format and where it lives.** Proposed: a `"team"` object in `.aiops/config.json`, read from the
  base branch like the rest of the config:

  ```json
  {"profile": "team", "team": {"roles": {"intent": ["alice"], "spec": ["alice", "bob"], "plan": ["bob"], "prod-deploy": ["carol"]}}}
  ```

  - Roles hold GitHub logins only for now. Team slugs need an org-scoped token that `GITHUB_TOKEN` can't always read.
  - The roles for `prod-deploy` are not verified by the engine: production stays a GitHub Environment with required
    reviewers. `setup` and `doctor` print the matching human step, and `doctor` warns when the lists differ.

  Alternative: derive roles from `CODEOWNERS` paths. (zoujagger)
- [x] **A guard against the agent approving through the forge.** Under `team`, an agent in a role member's session, with
  their `gh` login, could post an approving review as them (`gh pr review --approve`, `gh api …/reviews`). Proposed: a
  new always-on human-only check refusing those forms, a new `G-GATE-*` id. That is a new decision, only stricter: none
  of the existing ones changes, so it is within "no drift". Without it, `team`'s guarantee holds only when the agent
  can't use a reviewer's forge credentials. (zoujagger)
- [x] **Migration of existing repos.** Proposed:
  - `strict` reads as `team`, with a `doctor` warning.
  - `require_signed_approvals`, `approval_key_policy`, `.aiops/config/allowed-signers` and `legacy-approvals` are
    ignored, and `doctor` and `sdlc upgrade` list them as human steps to remove (never removed by the agent).
  - Approval commits already on the base branch are trusted as they are. CI audits only the approvals a PR brings in,
    so DONE intents with signed or legacy approvals still pass.
  - `migrations.py` gets an entry for 0.5.0.
  - This repo moves to `team` with its roles, and drops its signer files in this intent's PR. Its own gates are still
    audited by v0.4.4's engine from the base branch, so this PR's approvals stay signed. (zoujagger)
- [x] **Profile switching (ADR 0003).** Proposed:
  - The first profile is still set by the typed `/zouj-ai-sdlc:setup <profile>` or by `sdlc setup --profile` in the
    human's terminal.
  - A later change is only `sdlc setup --profile` in the human's terminal plus a reviewed PR: the config is
    human-owned, guarded, and under CODEOWNERS.
  - CI reads the profile from the base branch, so a downgrade from `team` to `solo` in a PR doesn't apply to that PR.
  - The agent's own `setup` never changes an existing profile (as today).
  - No new command. (zoujagger)
- [x] **`ForgeAdapter`'s new shape.** Proposed:
  - Keep `trust(root, base, warnings)`, which reads the config from the base ref.
  - Replace `signature(root, sha, signers)` with `approvals(pr) -> [(login, state, commit_sha)]`.
  - Add a `GitHubForge` implementation in `lib/sdlc_engine/forges/github.py`, imported only by `validate --ci`.
  - `approvals.py` stops conforming, since the git part moves to the audit.
  - GitLab is the next intent. (zoujagger)
- [x] **Scope size.** The spec's `scope_size` check refuses more than 8 ACs, and this intent holds profiles, migration,
  the GitHub forge audit, a new guard, and docs across about 80 files. Answer: the docs sweep stays in 0029, not split
  out. The spec consolidates its ACs to 8 at most, and v0.5.0 ships with every doc in sync, `TROUBLESHOOTING.md`,
  `SECURITY.md` and the new ADR included. (zoujagger)
