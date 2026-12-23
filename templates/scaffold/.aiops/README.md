# .aiops: lifecycle artifacts (zouj-ai-sdlc)

Each change lives in `.aiops/NNNN-slug/`: `intent.md` → `spec.md` → `plan.md` → `review.md` (+ `pr.md`).
The `sdlc` engine derives each intent's state from these files and git. Run `sdlc status`.

- **Gates:** a human types `Intent Approved NNNN`, `Spec Approved NNNN` or `Plan Approved NNNN` as the whole prompt
  (or runs `sdlc approve NNNN intent|spec|plan` in a terminal). The approval is stamped (`approved-by/at/via/sha256`)
  and committed alone, with an `AIOps-Approval:` trailer. CI (`aiops-gates.yml`) traces every open gate to its
  approval commit.
- **Profile:** how an approval is proven: `solo` (the typed phrase and its approval commit) or `team` (the same, plus
  a pull request review by a member of the gate’s role). In your terminal, run
  `sdlc setup --profile solo` or `sdlc setup --profile team`.
- **Team roles:** under `team`, `config.json`'s `team.roles` names each gate's approvers as GitHub logins
  (`"intent": ["alice"], "spec": [...], "plan": [...]`; `prod-deploy` is documented, GitHub Environment reviewers
  enforce it). CI reads them from the target branch and needs an `APPROVED` review by one of them, on the PR that
  brings the approval commit, at a head that contains it. Change them in a PR that brings no approval. The agent
  can't give that review (G-GATE-08). `sdlc doctor` shows the profile.
- **Stale approvals:** editing an approved body re-closes its gate. Plans keep their approval when steps are ticked
  and the Deviation log grows.
- `config/`: human-owned guard lists that extend the plugin defaults (`protected-paths`, `test-paths`, `readonly-exempt`).
- `config.json`: `lock_when_idle` (code is read-only with no active intent), `commit_approvals`, `main_branch`,
  `audit_log`, `profile`, and under `team` the `team.roles` above.
- `state/` (git-ignored): the active intent and the `/fix` test lock.
- `logs/` (git-ignored): `audit.jsonl`, one line per guard decision, with names and paths only. Turn it off with
  `"audit_log": false` in `config.json` or `SDLC_AUDIT_LOG=off`.
- **Parts:** setup installs the core scaffold. The rest is opt-in: `sdlc setup --with review` (Claude reviews pull
  requests), `maintain` (control bands, scheduled scans), `deploy`, `governance`, `issues` or `dsl` (a validated
  domain model in `domain/`, which every later spec must address), or `--with all`, which installs every part but
  `dsl`.
  `sdlc list-installed` shows what is installed.

## Unattended execution (state 4)
Plugins can't grant permissions, so choose how the TDD loop runs without a prompt at every step. Either way the
plugin's guards still run: the read-only lock, the approval and merge gates, secrets and production deploys.

**Auto mode.** Claude Code judges each step and asks only for the risky ones. Start the session with
`claude --permission-mode auto`, or make it your default with `"permissions": {"defaultMode": "auto"}` in your
user settings (`~/.claude/settings.json`). It can't be committed for the team:
Claude Code ignores that value in project settings. The plugin never sets a permission mode.

**Allow-rules.** Add the rules for your stack to `.claude/settings.json` → `permissions.allow`. For example:
```json
["Bash(make *)", "Bash(sdlc *)", "Bash(git add *)", "Bash(git commit *)", "Bash(git switch *)",
 "Bash(npm test*)", "Bash(pytest*)", "Bash(go test*)", "Edit", "Write"]
```
