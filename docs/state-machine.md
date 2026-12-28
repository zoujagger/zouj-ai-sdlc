# State machine

The engine (`lib/sdlc_engine/machine.py`) **derives** each intent's state from `.aiops/NNNN-slug/*.md` and git on
every call. Nothing is stored, so the state can't drift from the artifacts.

```mermaid
stateDiagram-v2
    [*] --> BRAINSTORMING: /intent · sdlc new
    BRAINSTORMING --> SPECIFICATION: human types "Intent Approved NNNN"
    SPECIFICATION --> PLAN: human types "Spec Approved NNNN"
    PLAN --> EXECUTION: human types "Plan Approved NNNN"
    EXECUTION --> PRE_REVIEW: all Steps [x]
    PRE_REVIEW --> EXECUTION: verdict CHANGES_REQUESTED
    PRE_REVIEW --> DONE: human merges (review.md PASS on main)
    SPECIFICATION --> BRAINSTORMING: intent.md edited after approval
    PLAN --> SPECIFICATION: spec.md edited after approval
    EXECUTION --> PLAN: Steps changed after approval
    BRAINSTORMING --> CLOSED: sdlc close (human)
```

## Evaluation order
The first failing check decides the state:

| # | State | Condition | Waiting on | Code writable? |
|---|---|---|---|---|
| 0 | CLOSED | intent `status: Closed` | none | per `lock_when_idle` |
| 1 | BRAINSTORMING | intent gate closed (missing, Draft, or stale) | agent, then the human | **no** |
| 2 | SPECIFICATION | spec gate closed | agent, then the human | **no** |
| 3 | PLAN | plan gate closed | agent, then the human | **no** |
| 4 | EXECUTION | a `## Steps` checkbox isn't `[x]` | agent | yes |
| 5 | PRE-REVIEW | no review.md, CHANGES_REQUESTED, stale, or PASS awaiting the merge | agent / human | yes |
| 6 | DONE | review.md with PASS exists on the main branch, and you're on main | none | per `lock_when_idle` |

**Gate open** = `status: Approved` **and** `approved-sha256` equals the current body hash. For plan.md, the hash
ignores checkbox state and the `## Deviation log` section, so progress doesn't void the approval but changing the
Steps does. **Open questions** on the card counts unticked `- [ ]` items in the `## Open questions` of intent.md and spec.md
whose gate is still closed: once the human approves an artifact, its open questions were accepted with it.
**Review stale** = files outside `.aiops/` changed (committed or not) after `review.md`'s `commit:`.

## Active intent
`$AIOPS_INTENT` → the branch name (`(feat|fix|…)/NNNN-…`) → `.aiops/state/active` (set by `sdlc new` / `sdlc use`).
With no active intent and `lock_when_idle: true` (the default), code is read-only, so every change starts from an intent.

## Approval record
```yaml
status: Approved
approved-by: Jane Doe <jane@example.com>      # git config of the human's checkout
approved-at: 2026-10-30T14:02:11Z
approved-via: prompt                           # prompt (the typed phrase: Claude Code, Codex CLI) | cli (sdlc approve
                                               # in a terminal: any harness; OpenCode's only route)
approved-sha256: 3f1c…                         # body hash at approval time
```
The file is committed **alone** (unsigned since 0.5.0), as `chore(aiops): Plan Approved NNNN` with the trailer
`AIOps-Approval: plan NNNN sha256=…`. `sdlc validate --ci --base <target>` traces each open gate to that commit.
It fails if the commit is missing, touches other files, has a mismatched digest or carries a `Co-Authored-By:` trailer
naming Claude (the only agent trailer the audit recognises), under both profiles. Under `team` (the **target
branch's** profile; `solo` stops there) an approval commit the pull/merge request brings in also needs a pull/merge
request approval by a login in the gate's role (an `APPROVED` review on GitHub, a merge request approval on GitLab
through `GitLabForge`), `team.roles.<gate>` read from the target branch, at a head that contains it
([ADR 0006](adr/0006-two-profiles-and-forge-attested-approvals.md)).
A gate is open only if the front-matter `id` equals the folder id. Moving an approved artifact back to `Draft` is
allowed: an agent can always close a gate, never open one.

## Schemas
`lib/sdlc_engine/resources/schemas/{intent,spec,plan,review}.json` define the required front matter, statuses, required `##` sections,
the upstream artifact (`requires`), and the cross-checks:

| Check | Rule |
|---|---|
| `has_acceptance_criteria` | spec `## Acceptance criteria` contains ids `AC-1…` |
| `has_steps` | plan `## Steps` contains checkboxes |
| `covers_spec_acs` | plan and review reference every spec AC id |
| `valid_verdict` | review `verdict` is PASS or CHANGES_REQUESTED, and `commit` is a sha |
| `scope_size` | spec `## Acceptance criteria`: more than 5 distinct AC ids warns; more than 8 is an error while the spec's gate is closed (approved specs only warn) |
| `mermaid_size` | spec: every fenced ```mermaid block has at most 12 non-blank lines while the spec's gate is closed (approved specs are exempt) |
| `domain_dsl` | while the `dsl` part is active (a `domain/*.dsl.json` file exists, or install-state names `dsl`; a bare `domain/` never counts) and the spec's gate is closed: `## Domain DSL` names `domain/<name>.dsl.json` files or says `No domain changes` |
