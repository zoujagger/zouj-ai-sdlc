---
id: 0034
title: Harness-neutral next-step prompts
status: Approved
risk: low
intent: ./intent.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T18:47:29Z
approved-via: cli
approved-sha256: 94224f99ff79c3f0b95b8455550373bfa2b032290c35cb67e126fcad731a7947
---

# Spec: Harness-neutral next-step prompts

## Summary

Users of Codex, Gemini, OpenCode and Claude Code should be able to follow the same [workflow guidance](./intent.md#desired-outcome). Show an existing command when the CLI performs the action. Describe work for an agent or human in plain language. Drafting a review creates a file. A reviewer still has to evaluate the changes.

## Requirements

- **R-1**: Compute the next action once in the state machine. Preserve state precedence, gate checks, waiting actor, step counts, verdicts and main-branch detection. Use the same text in every consumer.
- **R-2**: Substitute the actual four-digit ID for `<id>` and the lowercase gate name for `<gate>`. Keep `<slug>` as a user-supplied placeholder. The following strings are the next actions, without card labels or Markdown formatting.

| State or condition | Next action |
|---|---|
| No intents, text status | `sdlc new <slug>` |
| No active intent, next | Keep the error and suggest `sdlc status`, then `sdlc use <id>` to select an intent. |
| 0 Closed | No further action. To start another intent, run `sdlc new <slug>`. |
| 1 Existing directory missing intent.md | Restore intent.md for intent `<id>` and run `sdlc validate <id>`. |
| 2 Missing spec | `sdlc draft <id> spec` |
| 3 Missing plan | `sdlc draft <id> plan` |
| 1–3 Artifact ID differs from folder | Correct the artifact ID to `<id>` and run `sdlc validate <id>`. |
| 1–3 Pending sign-off, gate = intent, spec or plan respectively | Human review required. Request changes or run `sdlc approve <id> <gate>` in your terminal. |
| 1–3 Changed since approval | Human re-approval required. Review the changes and run `sdlc approve <id> <gate>` in your terminal. |
| 4 Open steps or empty step list | Implement the approved plan for intent `<id>`. |
| 5 No review | Run `sdlc draft <id> review`, then review the changes for intent `<id>` and record the verdict in review.md. |
| 5 Non-PASS, including unset | Fix the findings for intent `<id>`, then review the changes again and update review.md. |
| 5 Stale PASS | Review the current HEAD for intent `<id>` and update review.md. |
| 5 Current PASS awaiting merge | Open or update the pull request for intent `<id>`. A human reviews it and decides whether to merge. |
| 6 PASS on main | No further action. Triage alerts as they arise. |

- **R-3**: For a missing profile, tell the human to run `sdlc setup --profile solo` or `sdlc setup --profile team` in their terminal. In setup recipes use the selected profile and preserve the resolved executable path, diff confirmation, configuration preview and downgrade warnings. After scaffolding, commit the scaffold and run `sdlc new <slug>`. Preserve the existing empty JSON array and missing-ID error behavior.
- **R-4**: A successful review draft retains its creation message and adds “Review the changes for intent `<id>` and record the verdict in review.md.” An existing file remains untouched and directs users to `sdlc status <id>`. Keep prerequisite failures unchanged. Never instruct users to recreate an existing review.
- **R-5**: Preserve all 21 commands from 0032 plus `bind` and `unbind` from 0033 (23 entries in `cli.COMMANDS` at 3adcc4c). No standalone `implement`, `review` or `pr`, aliases, new flags, harness detection, extra subprocesses or automatic actions.

### Audit and file changes

At `3adcc4c`, `git grep -n "/zouj-ai-sdlc:"` found 570 matching lines in 115 tracked files (602 literal occurrences). Classify by consumer, including installed copies. Paths below are relative to the repository root. For each changed file under `templates/` or `defaults/`, update the identical path under `lib/sdlc_engine/resources/` in lockstep.

| File | Required change |
|---|---|
| `lib/sdlc_engine/machine.py:210–310` | Apply R-2 in all branches of `_pending_gate`, `_evaluate` and `_review_state`. Remove obsolete skill-name plumbing. |
| `lib/sdlc_engine/cli.py:108–198,244–267,800` | Apply R-2 through R-4 in resolution, profile footer, empty status, review drafting and init. Card, table, JSON and next consume the shared value directly. Keep the Claude prompt matcher intact. |
| `lib/sdlc_engine/setup.py:694,731` | Apply R-3 to the printed recipe only. Preserve typed-profile hook processing and diagnostics. |
| `REVIEW.md` and `templates/scaffold/REVIEW.md` | Replace the review invocation with the missing-review instructions above. For recurring findings say “Record recurring findings in the project lessons.” Preserve local review policy. |
| `templates/artifacts/review.md` | Already clean. Verify rendered output and packaged counterpart without changing the verdict, score or sections. |
| `templates/scaffold/.aiops/README.md` | Use the human terminal profile instructions in R-3. |
| `templates/scaffold/docs/adr/0001-record-architecture-decisions.md`, `templates/scaffold/docs/postmortems/README.md`, `templates/scaffold/docs/retros/README.md` | Say “Write an architecture decision record”, “Write a blameless postmortem” and “Write a sprint retrospective” respectively. Preserve naming conventions. |
| `defaults/rules.md:186–203` | For `sdlc why`, remove plugin suffixes on G-MERGE-02/03 and use “Prepare the deployment handoff note” on G-DEPLOY-01/02. Retain all human restrictions. |
| `tests/test_cli.py`, `tests/test_setup.py`, `tests/test_rules.py`, `tests/test_packaging.py` | Cover the state matrix and review rendering, setup recipes, why output and installed resource parity respectively. Update only expectations for shared output. |

**Keep intact.** Claude-specific references include `CLAUDE.md`, scaffold CLAUDE instructions and Claude issue triage workflow, `skills/`, `agents/`, `hooks/`, `bin/sdlc-worktree` (starts Claude), `cli_hooks.py`, `inner_loop.py`, typed setup prompts and their packaged equivalents. Retain plugin examples in project documentation, quick references, demos and evals. Historical changelog, ADRs, examples, numbered `.aiops/` records, test inputs and expected Claude responses are evidence, not generated guidance. Do not rewrite these to satisfy a repository-wide grep.

**Protected boundaries.** Leave `core/`, `guards/`, the 911-decision corpus (`tests/fixtures/guard-corpus.json`), the 0031 `HarnessAdapter` contract and adapters, 0032 packaging layout and entry points, and 0033 `AGENTS.md` and `GEMINI.md` managed-region markers untouched. Guard and hook decisions are outside the shared CLI rendering path.

## Acceptance criteria

- **AC-1**: Given fixtures for every R-2 row and each gate, assert exact next text with ID 0001 across applicable status card, multi-intent table, JSON object and array, and `sdlc next`. Verify empty and error cases, unchanged actors and precedence including merged PASS before stale checks.
- **AC-2**: Given a completed plan, draft a review, repeat the draft and exercise unset, changes requested, stale, current and merged PASS. Verify R-4 messages, no overwrite, and the distinction between review work and the human merge decision.
- **AC-3**: In checkout and clean installed runs, assert zero literal `/zouj-ai-sdlc:` matches in generated guidance on stdout and stderr, parsed JSON hints, init and setup recipes, the four why responses, rendered review artifacts and every shared scaffold listed above. Exercise both profiles and no profile. Reject invented CLI commands in hints.
- **AC-4**: Assert exact registry equality with main (0032’s 21 commands plus both 0033 additions) and verify the three unsupported verbs remain unrecognized. Confirm zero diff against main for Claude commands, plugin templates and protected paths. Existing Claude prompt, hook and 911-decision regression tests pass unchanged in behavior.
- **AC-5**: `make check` and `bin/sdlc validate --all --ci --base main` both exit successfully with zero errors.

## Data model

None (no changes)

## API contracts

`sdlc status [id] --json` retains object and array shapes, field types and keys. Only the generated `next` string changes. Consumers should use state and gate fields for control flow. [AC-1]

CLI arguments, exit codes, output channels and artifact formats remain stable. Only human-readable guidance changes. [AC-2] [AC-3] [AC-4]

## Security & data-leak flags

- ⚠️ Approval instructions could imply agent authority. Label human actions explicitly and retain existing authorization checks. The human owner decides approval and merge.
- ⚠️ Global substitution could corrupt user-authored text or Claude commands. Change only engine-owned strings at their source. Reviewers verify that titles and plan steps pass through unchanged.

## Architecture

```mermaid
flowchart TD
  A[Artifacts and Git state] --> B[Existing state evaluation]
  B --> C[Status.next]
  C --> D[Card and table]
  C --> E[JSON and next]
  F[Review template] --> G[Draft review and print guidance]
  H[Shared resources] --> I[Scaffold and why]
```

Use the shared state producer in `lib/sdlc_engine/machine.py:210` and existing consumers in `lib/sdlc_engine/cli.py:171–198`. Keep review rendering at `lib/sdlc_engine/cli.py:244` and rule lookup at `lib/sdlc_engine/rules.py:89`. Per-harness branching would duplicate the same workflow decisions. No new ADR is needed.

## Rollout & rollback

Ship with the normal CLI and resources. Check installed output against the matrix. Existing project files remain unchanged until normal scaffold maintenance. Revert the implementation merge with `git revert -m 1 <merge-sha>` for a merge commit. No migration is required.

## Open questions

None.
