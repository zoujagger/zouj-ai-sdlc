---
id: 0033
title: Canonical AGENTS.md & bind/unbind
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-17
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-17T11:06:34Z
approved-via: cli
approved-sha256: 1cd49235ef2e8201aae0c4a480a66cb653f07c776f0a78ae1e29b18373688dfc
---

# Spec: Canonical AGENTS.md & bind/unbind

<!-- State 2 SPECIFICATION. Business goals from the approved intent.md, translated into engineering
     requirements, DB schema and API contracts. Policy skills applied (security, compliance, UX, brand). -->

## Summary
Implement the approved 0033 intent by adding explicit `sdlc bind` and `sdlc unbind` commands that manage deterministic,
capability-aware repository guidance. Bindings use one marker-managed region per native guidance file, load canonical
guidance templates from packaged resources, and preserve all text outside managed regions. Malformed marker state
fails closed before any write. The commands work from both 0032 standalone installs and the native Claude plugin;
they do not add external-harness runtime hooks or alter governance decisions.

## Requirements
- **R-1 — CLI and harness targets.** Add `sdlc bind <harness> [--dry-run]` and `sdlc unbind <harness>` to the public
  CLI. Accept only the exact lowercase identifiers `claude`, `codex`, `gemini`, and `opencode`; an unknown identifier
  or unsupported option exits 1 and performs no write. Use the repository root selected from caller cwd and
  `git rev-parse --show-toplevel`. Target root `AGENTS.md` for `claude`, `codex`, and `opencode`; target root
  `GEMINI.md` for `gemini`, matching their documented project guidance conventions ([Claude Code](https://code.claude.com/docs/en/how-claude-code-works),
  [Codex](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex),
  [Gemini CLI](https://google-gemini.github.io/gemini-cli/docs/cli/gemini-md.html),
  [OpenCode](https://opencode.ai/docs/instructions)). Only Claude's existing 0031 adapter/plugin events declare
  verified synchronous blocking. Generated text must say that Claude blocking is provided by installed/enabled
  native hooks, not by the guidance file; `codex`, `gemini`, and `opencode` are passive guidance and must explicitly
  say enforcement is advisory and does not synchronously block tool execution.
- **R-2 — Canonical guidance and managed markers.** Render canonical instructions from packaged `sdlc_engine`
  templates/rules. A managed region uses exactly one pair of markers:
  `<!-- zouj-ai-sdlc:begin v1 -->` and `<!-- zouj-ai-sdlc:end v1 -->`. Within that region, store a deterministic,
  sorted list of active harness ids and a generated section for each active harness; this lets bindings that share
  `AGENTS.md` coexist without a sidecar or duplicate outer markers. With no markers, `bind` appends the region after
  all existing user text. With one valid region, it regenerates only the managed region, adding/updating the requested
  harness section and preserving other active harness sections. `--dry-run` prints a deterministic unified diff (or
  the complete proposed new file when absent) and performs no filesystem write or directory creation. Before any
  write, validate the entire target: there must be exactly one begin marker followed by exactly one end marker;
  any marker-like token in the reserved `zouj-ai-sdlc` namespace that is not one of those exact v1 markers,
  unmatched/reversed/duplicated markers, or a nested marker is malformed. The first line after the begin marker is
  exactly `<!-- harnesses: claude,codex -->` (example); identifiers are unique, supported, and sorted
  lexicographically with no spaces. The remaining managed body has exactly one generated `### Harness: <id>` section
  per listed identifier. Missing/duplicate/unsupported metadata or section mismatch is malformed managed state. A
  malformed target exits non-zero, emits a diagnostic, and has zero writes. Writes must target a regular file
  beneath the selected repository root, not follow a symlink, and replace content atomically so a failed update
  cannot truncate user data.
- **R-3 — Reversible unbind and state.** Do not create a sidecar or other binding database. The harness-id list
  inside the valid managed region is the binding state. `unbind <harness>` removes only that harness's generated
  section and id; if other active sections remain, regenerate the region with those sections. If no managed block or
  no matching harness id is present, exit 0 without changes. When the final managed section is removed, remove the
  outer region and delete the target file only if no user content remains. Malformed marker state exits non-zero and
  performs no write. Preserve every byte outside the removed/replaced managed region, `.aiops/`, and Git history.
- **R-4 — Packaged resources and repository discovery.** Load canonical templates and defaults using Python 3.9+
  stdlib `importlib.resources.files("sdlc_engine")` with Traversable-compatible reads; do not rely on sibling
  `lib/`, a checkout-relative path, or third-party runtime packages. Resolve ordinary command targets using the
  caller's cwd and `git rev-parse --show-toplevel`, with the established non-Git cwd fallback. Preserve 0032
  `CLAUDE_PLUGIN_ROOT` behavior and support both installed `uvx`/`pipx` commands and the native Claude plugin.
- **R-5 — Governance and runtime invariants.** `core/` and `guards/` remain harness-neutral; `HarnessAdapter` still
  feeds canonical `ToolCall` values to `core.port.decide(ToolCall) -> Decision`. Binding guidance does not add
  execution hooks for external CLIs, claim enforcement for passive harnesses, bypass human `bin/sdlc approve` gates,
  or change any rule/decision. Preserve the 911-decision corpus, fail-closed capability checks, no runtime `typing`
  imports on the Claude hook hot path, and a Claude adapter cold-start median below 25 ms.
- **Non-functional.** Keep zero third-party runtime dependencies. File edits are deterministic and idempotent for
  identical inputs; `--dry-run` is read-only. Errors must not leave a partial target write.

## Acceptance criteria
<!-- Testable, with ids. Every AC must appear in plan.md Test definitions and in review.md.
     3 to 5 user-observable ACs (never more than 7): `sdlc validate` warns above 5 and refuses a Draft spec above 8.
     Technical detail (codes, validation, logging, schemas) goes in Requirements, Data model, API contracts. -->
- **AC-1 — CLI and truthful harness guidance:** Given any of the four supported harness identifiers, when a user runs
  `sdlc bind <harness>`, then the command targets the documented native guidance file and generates content that
  identifies the selected harness honestly: only `claude` may describe native blocking through installed/enabled
  plugin hooks, while the other three explicitly describe advisory-only enforcement. Unknown harnesses do not write.
- **AC-2 — Managed region safety and bind behavior:** Given an absent target, an unmanaged target, or a valid existing
  managed region, when bind runs, then it creates/appends/updates only the managed region, preserves user-owned text,
  supports `--dry-run` without writes, and is idempotent. Given malformed, unmatched, duplicate, reversed, or nested
  reserved markers, then it exits non-zero and the target bytes remain unchanged.
- **AC-3 — Unbind reversibility:** Given a valid managed block with one or more harness sections, when
  `sdlc unbind <harness>` runs, then it removes only the requested section, preserves other harness sections and all
  user text, removes the outer block/file only when no managed sections/content remain, and never modifies `.aiops/`
  or Git history. With no matching binding it exits 0 without changes; malformed markers fail closed without writes.
- **AC-4 — Packaging and repository targeting:** Given either a standalone install or the native plugin and a caller
  inside a nested Git worktree, when bind/unbind runs, then it loads guidance through packaged Traversable resources
  and writes only at the Git worktree root; non-Git cwd fallback and existing `CLAUDE_PLUGIN_ROOT` behavior remain
  compatible, with no sibling `lib/` dependency.
- **AC-5 — Governance parity and hook budget:** Given the complete 911-entry corpus and existing capability/hook
  checks, when bind/unbind and the regression suite run, then all recorded decisions and fail-closed capability
  behavior remain unchanged, approval gates remain human-only, the Claude hook hot path imports no runtime `typing`,
  and `scripts/cold-start.py --runs 20` reports a median below 25 ms.

## Data model
No application database or sidecar changes. Binding state is the deterministic sorted harness-id list encoded inside
the managed region, alongside its generated sections [AC-2, AC-3].

## API contracts
| Command | Input and target | Success behavior | Failure / no-op behavior |
|---|---|---|---|
| `sdlc bind <harness> [--dry-run]` | Harness is exactly `claude`, `codex`, `gemini`, or `opencode`; target mapping is defined in R-1. `--dry-run` is optional and takes no value. | Exit 0; append/create or deterministically update that harness section. Dry-run prints a unified diff (or proposed full content for a new file) and writes nothing [AC-1, AC-2, AC-4]. | Exit 1 for invalid args, inaccessible/unsafe target, unreadable required resource, or malformed markers; no write on validation errors [AC-2]. |
| `sdlc unbind <harness>` | One exact supported harness id; use that harness's target file. | Exit 0; remove that harness section, leaving co-bound sections and user text. Remove the managed wrapper when no sections remain; delete the file only if then empty [AC-3]. | Exit 1 for invalid args, inaccessible/unsafe target, or malformed markers; exit 0 with no write if no matching managed section exists [AC-3]. |

Both commands resolve the repository via the existing ordinary CLI root-discovery contract, preserve human approval
semantics, and do not call `core.port.decide` or mutate governance state [AC-4, AC-5]. The internal managed-block
format is versioned by the exact v1 outer markers; other marker versions are not silently interpreted as v1 [AC-2].

## Security & data-leak flags
<!-- Flag every place data could leak or be abused. Each flag: risk → mitigation → who decides. -->
- ⚠️ A malformed or adversarial target file could cause data loss during bind/unbind → parse and validate the whole
  target before writing, refuse malformed marker state, require a regular in-root file, and atomically replace only
  validated content (owner: implementation reviewer) [AC-2, AC-3].
- ⚠️ Following a symlink or trusting a path outside the selected worktree could overwrite unrelated files → resolve
  repository root through cwd/Git discovery, constrain targets to the root, reject symlink targets, and test nested
  worktrees and non-Git fallback (owner: implementation reviewer) [AC-4].
- ⚠️ Generated instructions could falsely tell an agent that actions are blocked → render capability text from the
  declared harness profile; the Claude guidance must attribute blocking to installed/enabled native hooks, and
  Codex/Gemini/OpenCode must state advisory-only behavior (owner: harness integration maintainer) [AC-1].
- ⚠️ Existing user instructions may contain sensitive or security-critical policy → append without rewriting
  unowned content, update only marker-managed bytes, provide a read-only dry-run diff, and never edit `.aiops/` or
  approval history (owner: repository maintainer) [AC-2, AC-3].

## Architecture
<!-- Never `None (no changes)`. A multi-step flow, a state transition or a DB table: open with one mermaid diagram
     (sequenceDiagram, flowchart or erDiagram), at most 12 lines; `sdlc validate` refuses a longer one. -->
```mermaid
flowchart LR
  U[bind or unbind] --> C[CLI command]
  C --> R[cwd and Git root]
  C --> L[packaged resource loader]
  L --> T[canonical guidance template]
  C --> M[validate managed markers]
  M --> W[atomic target-file update]
  W --> F[AGENTS.md or GEMINI.md]
  H[Claude hooks] --> G[HarnessAdapter to core decision]
```

The command surface is added to `lib/sdlc_engine/cli.py`; capability descriptions are derived from the existing
`adapters.claude_code.CAPABILITIES` and explicit passive profiles for `codex`, `gemini`, and `opencode`. Canonical
templates and any generated defaults live under packaged `sdlc_engine` resources and are read via
`asset_resources.py`, not repository-relative `templates/` paths. Root selection uses `machine.project_root()`'s
caller-cwd/Git worktree behavior. The binding state stays in one begin/end block per target file; its deterministic
harness-id list and sections permit independent binds where targets are shared (`AGENTS.md`) without a sidecar. The
Gemini profile is written to its native `GEMINI.md` target; the canonical policy wording is generated from the same
packaged source. Existing Claude execution hooks remain the only synchronous blocking integration. The guidance
files are instructions, not a sandbox and not a substitute for the harness adapter or human approval gates.

Alternatives rejected: a sidecar duplicates marker state and can drift from the file users see; replacing an entire
existing guidance file risks losing user policy; multiple outer marker pairs violate the single-region contract and
complicate fail-closed parsing; adding external CLI hooks is out of scope and would imply capabilities not established
by 0031.

## Rollout & rollback
Add the command tests and marker parser tests first; implement packaged templates and file mutation only after the
tests demonstrate failures. Verify dry-run and malformed-marker zero-write behavior, all four harness profiles,
shared `AGENTS.md` bindings, Gemini `GEMINI.md`, standalone and plugin resource lookup, and the full 911-decision
regression suite. Roll back by reverting the implementation commit; existing user guidance and `.aiops/` must remain
untouched by bind/unbind rollback. No migration or PyPI publication is required.

## Open questions
None. The approved intent resolves markers, supported harness ids/capability modes, unmanaged-file append and dry-run
behavior, marker-driven state, and unbind semantics. This spec fixes native targets (`AGENTS.md` for Claude/Codex/
OpenCode, `GEMINI.md` for Gemini) and allows multiple harness sections inside one managed `AGENTS.md` region.
