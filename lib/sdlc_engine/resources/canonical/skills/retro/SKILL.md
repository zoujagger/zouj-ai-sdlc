---
id: retro
description: Retrospective with the playbook's leading and lagging metrics from git and GitHub, plus AI-workflow observations ({{sdlc:guidance-file}}, skills, hooks, evals). Use at the end of a sprint or period.
arguments: [since date, e.g. 2026-10-01]
---

# {{sdlc:command:retro}}

Period: since `{{sdlc:args}}` (default: 14 days ago).

1. Compute from git, `.aiops/`, and `gh` (see `docs/governance.md`):
   - **Leading:** median intent-approved→spec-approved and spec-approved→plan-approved times (the `approved-at` stamps in `.aiops/*/`), % of PRs that link an intent, the eval pass rate on config changes, AI review findings per PR.
   - **Lagging:** rework after the build started (deviation-log entries, reopened PRs, follow-up fixes), change failure rate (reverts, hotfixes, rollbacks), MTTR from postmortems, lead time from intent to production.
2. Fill in `{{sdlc:plugin-root}}/templates/docs/retro.md` → `docs/retros/YYYY-MM-DD.md`.
3. Prompt the team for what went well and what didn't, plus **AI workflow observations**: repeated mistakes (→ `{{sdlc:command:learn}}`), noisy hooks (approval fatigue), stale {{sdlc:guidance-file}}, too many parallel sessions.
4. Propose at most 3 actions, including concrete `{{sdlc:guidance-file}}`, `.aiops/config/` or `REVIEW.md` changes where they'd help.
