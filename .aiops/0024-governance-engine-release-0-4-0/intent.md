---
id: 0024
title: Governance engine positioning and release 0.4.0
status: Approved
owner: zoujagger
initiator: zoujagger
source: "request to package 0022 and 0023 as a release and reposition the project as a governance engine before the next hardening intent, 2026-12-05"
created: 2026-12-05
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-05T15:05:54Z
approved-via: cli
approved-sha256: 38dde864dbc9cce392564c977eecdbfff61740d1b7e21e76bc5512f06ef74637
---

# Intent: Governance engine positioning and release 0.4.0

<!-- State 1 BRAINSTORMING. Modeled on intents 0019 (positioning and 0.2.1) and 0021 (0.3.0). Scope check: one
     workflow (positioning) plus a version bump, 5 outcomes. zoujagger chose a minor bump, the identity reaching
     everywhere it is stated, and accurate wording (2026-12-05). Unknowns go in Open questions, never invented.
     approved-* fields are stamped by the human approval; agents never write them. -->

## Problem
Since `v0.3.0`, main has two intents that change what the plugin is and what it requires, and neither is released:

- **0022** (PR #43): the read and file guards decide in a harness-neutral Python core, behind a `ToolCall` →
  `Decision` port with a Claude Code adapter;
- **0023** (PR #45): every guard decides in that core; `hooks/lib.sh` and jq are gone; python3 >= 3.9 is now
  required for MCP deploy tools and, in initialized repos, the inner-loop hooks; the secret scan lists directories in
  name order; and several decisions are stricter (bounded globs, a 65,536-byte bound on `guard-bash` commands, linear
  checks);
- plus a Dependabot bump (PR #44, `actions/setup-node` v4 → v6 in `ci.yml`).

Both intents' entries sit under CHANGELOG.md's `[Unreleased]`, and the 0022 and 0023 specs planned 0.4.0. Tagging
main as it is would ship a tree that names `0.3.0` (`plugin.json`, the README pins, `scaffold-history.json`, the
release tests), so `sdlc init` would pin a scaffolded repo's CI to the wrong tag, and upgraders would get no single
place that says what now needs python3 or blocks where it didn't.

The project's stated identity also lags its architecture. README.md, the `plugin.json` and `marketplace.json`
descriptions, `CLAUDE.md`'s first line and the GitHub repository description call it "an AI-native software
engineering framework, currently implemented as a Claude Code plugin". After 0022 and 0023 its centre is a
deterministic governance core that decides every guarded tool call, with Claude Code as its first and, today, only
adapter. The README doesn't show that core, the human-in-the-loop gates, the test lock and the fail-closed design as
the project's main features.

## Desired outcome
- **One identity everywhere it is stated:** README.md, the `plugin.json` and `marketplace.json` descriptions and
  `CLAUDE.md`'s first line describe a **deterministic AI SDLC governance engine** with Claude Code as its first
  native adapter, and say it is the only one today.
- **The README shows what the engine is:** the hexagonal core (a `ToolCall` → `Decision` port with adapters), the
  human-in-the-loop gates (intent → spec → plan → implement → review), the test lock (TDD) and the fail-closed design,
  with every setup instruction and version pin still accurate.
- **The tree describes 0.4.0** everywhere a current version appears: `plugin.json`, the README pins (the status
  line, the marketplace commands, the clone checkout and the settings snippet), `scaffold-history.json` and the
  release tests; `make check`, `claude plugin validate .` and `scaffold-history.py --check` pass at the release commit.
- **The CHANGELOG** has a dated `[0.4.0]` section holding 0022's and 0023's entries that calls out, for upgraders:
  jq is no longer used; python3 >= 3.9 is now required for MCP deploy tools and, in initialized repos, the inner-loop
  hooks; the secret scan's name-ordered directory listing; and 0023's security hardening (bounded globs, the
  `guard-bash` command bound, linear checks, stricter decisions). `[Unreleased]` is left empty and the compare links
  are updated.
- **After the merge**, at the human's request: the merge commit is tagged `v0.4.0` and published as the latest GitHub
  release, and the GitHub repository description states the new identity.

## Users & systems affected
- **Users:** people finding the project on GitHub or in a plugin listing; installers from a tag or the marketplace;
  repos scaffolded by `sdlc init`/`setup`, whose workflows pin the plugin at `v<version>` and whose `sdlc upgrade`
  moves them from 0.3.0 (and who may now need python3 where they didn't, or see new blocks).
- **Systems:** `README.md`, `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, `CLAUDE.md`,
  `CHANGELOG.md`, `defaults/scaffold-history.json` (via `scripts/scaffold-history.py`), the release tests
  (`tests/test_cli.py`, `tests/test_shell_hooks.py`); the GitHub repository settings and releases.

## Constraints
- **Wording, version and docs only:** no change to behaviour, the plugin id, command prefixes, skill names, hook ids,
  schemas, license or copyright notices.
- **Accurate claims** (0019's approved constraints still hold): Claude Code is the only supported environment, so no
  other runtime is claimed, and "first adapter" says it is the only one today. The local hooks are a deterrent, not a
  sandbox; the hard guarantee is the signed-approval audit in CI (`docs/architecture.md`, end of the Threat model).
  So the wording is "fails closed" (a guard that can't decide blocks), never "guarantees"; and the engine is
  "stdlib-only, no third-party Python packages", never "zero-dependency": it needs python3 >= 3.9, git and make.
- **0019's release tests assert the old identity text** ("AI-native software engineering framework"), so those
  checks change with the wording.
- **`CLAUDE.md` is locked to the agent** until EXECUTION.
- **Minor version** (0.4.0), as the 0022 and 0023 specs planned.
- **Tag, GitHub release and repository description after the merge only**, at zoujagger's request.
- **Approval commits are never rebased:** merge main, don't rebase.

## Out of scope
- The deferred hardening follow-ups from 0023's review (the `guards._expand` bound, a raw-length cap before
  whitespace folding, a linear heredoc scan, the `ancestor_hit` entry cap, test cleanups): the next intent.
- Renaming the project, the plugin id or the command prefix.
- Adding another adapter.
- Adopting the CLA.

## Open questions
- [ ] **The release date:** the day the PR opens (2026-12-05), corrected before the merge if it lands later.
  (zoujagger)
