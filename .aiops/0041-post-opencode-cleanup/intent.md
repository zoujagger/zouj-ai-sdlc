---
id: 0041
title: Post-OpenCode cleanup and multi-harness docs alignment
status: Approved
owner: zoujagger
initiator: zoujagger
source: User request after 0040 merged (PR #63, c6526e8); 0040 review round 5 (R5-1, R5-2, R5-3); 0039 review round 6 (R6-1); the 0024 positioning test
created: 2026-12-20
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-20T13:25:20Z
approved-via: cli
approved-sha256: 6e227c413bbce3637cc09f7e17ff940b14f52c19631827ed35a3765cb12f3ab3
---

# Intent: Post-OpenCode cleanup and multi-harness docs alignment

> ⚠️ **Scope:** the request lists nine items. They are grouped below into four outcomes: the deferred code and test
> follow-ups, and three for documentation and positioning. The maintainer chose to keep them in one intent (Decisions).

## Problem
0039 (Codex) and 0040 (OpenCode) added two native harnesses, but the project still presents itself as a Claude Code
plugin. Four review findings were deferred to keep those intents' PASS records intact.

- **Deferred follow-ups.**
  - **R5-1 (0040, LOW).** `_inside` in `adapters/opencode.py` compares paths only. A shell `workdir` that is a
    separate git repo nested inside the session repo (`git init nested`, then `rm -rf ../.aiops` with
    `workdir: "nested"`) is judged with the gates off. The gate guard finds the repo from the command's directory, and
    it finds the nested one. Claude Code (its Bash cwd in `nested`) and Codex (`workdir`, unchecked) do the same on
    main. It isn't documented anywhere.
  - **R5-2 (0040, NIT).** The comment on the module-top `import urllib.parse` (`opencode.py:19`) and the R4-5
    Deviation row say `pathlib` already loads it. That holds on Python 3.9–3.12, but not on 3.14, which is
    `/usr/bin/python3` here and the launcher's first choice. There it adds about 4–7 ms to every OpenCode tool call.
  - **R5-3 (0040, NIT).** The `Round5` test docstring says every local path reaches the guards absolute. The narrowed
    R4-1 rule rewrites a path only after a `~` expansion, for a `~` component, or for a `..` after a link.
  - **R6-1 (0039, NIT).** The "Left open by 0039" nested-repository entry in `docs/architecture.md` says "a backquote
    in the target word" is refused. `_COMMAND_SPLIT_RE` splits at backquotes first, so that clause never applies. The
    same entry calls `xargs` with options "not seen", but `xargs -n 1` and `xargs -I{}` are refused.
- **Positioning that's now wrong.**
  - README, `CLAUDE.md`, `.claude-plugin/plugin.json`, `marketplace.json` and the packaged copy of `plugin.json` say
    "Claude Code is its first native adapter, the only one today". `test_cli.Docs.test_governance_engine_positioning`
    (0024) pins that phrase.
  - README's Main features say `adapters/claude_code.py` "is the only adapter today".
  - `pyproject.toml` says "governance engine with a native Claude Code integration".
  - README and `plugin.json` still name a "signed-approval" audit, though approvals have been unsigned since 0.5.0.
  - README and `docs/install.md` say Google Antigravity CLI "is planned for intent 0041", which is this intent.
- **Docs that lag the code.**
  - README's Standalone CLI section says the `sdlc` command "keeps the 21 public commands"; there are 23 today.
  - The Quick start lists only Claude Code's requirements and install routes. Codex and OpenCode are documented only
    as sub-sections of "Bind repository guidance".
  - `docs/architecture.md` has the session diagrams for all three harnesses. Its ports-and-adapters Mermaid diagram,
    though, names only `adapters/claude_code.py`, and its "Design choices" and "Limits and decisions" are written for
    Claude Code alone.
  - No one has audited the commands, flags and examples in `README.md`, `docs/`, `COMMANDS-QUICK-REF.md`,
    `TROUBLESHOOTING.md` and the CLI help since the CLI grew to 23 commands. The help still lists five "deprecated
    hook aliases" (`pre-edit`, `pre-bash`, `prompt`, `session-start`, `post-edit`), and `legacy-approvals` (retired in
    0.5.0) still answers with a message.

## Desired outcome
- **The deferred follow-ups are closed.**
  - R5-1: OpenCode refuses a shell `workdir` whose own repo top isn't the session repo's, fail-closed and tested. The
    docs name it as a gap Claude Code and Codex keep, and their adapters don't change.
  - R5-2: `urllib.parse` is imported lazily again inside the browser path helper, and 0041's plan corrects the R4-5
    note.
  - R5-3's docstring states the narrowed rule.
  - R6-1's two claims in `docs/architecture.md` match `adapters/codex.py`. The correction is logged in 0041's plan;
    0039's closed plan stays as it is.
  - Each code change is test-first, and none touches `core/` or `guards/`.
- **The project describes itself as it is.**
  - Everywhere it introduces itself, the project reads as "a deterministic, local-first, fail-closed AI SDLC governance
    engine with native adapters for Claude Code, Codex CLI and OpenCode, and a standalone CLI". That means the README
    hero and intro, `CLAUDE.md`, both `plugin.json` copies, `marketplace.json`, `pyproject.toml` and the package
    metadata.
  - Gemini CLI is described as guidance-only.
  - The positioning test is rewritten to pin the new wording and still forbids overclaiming ("guarantee" only for the
    CI audit, no "sandbox", no "zero-dependency").
  - The Claude Code plugin docs stay accurate, as one of the three harnesses.
- **The docs match the code.**
  - README's Quick start and harness sections present Claude Code, Codex CLI and OpenCode symmetrically: what each
    enforces, how to install it, and its known gaps.
  - The Standalone CLI section matches the CLI's real commands, flags and install routes.
  - Every architecture diagram and description in `docs/architecture.md`, `docs/install.md`, the onboarding docs and
    `CHANGELOG.md` names the three adapters, the plugin and launcher flows, and the hooks as they are.
  - Stale "Claude-only" wording in `docs/` is gone. Google Antigravity CLI is named as planned for "a later intent",
    with no intent number.
  - A test pins the command count and the README's command claims to the CLI.
- **The CLI's surface is audited.**
  - Every command, flag and documented example in `README.md`, `docs/`, `COMMANDS-QUICK-REF.md`, `TROUBLESHOOTING.md`
    and the help text is checked against the CLI.
  - Obsolete or outdated invocations are corrected or flagged.
  - The deprecated forms (the five hook aliases and the `legacy-approvals` notice) stay. The help text and docs mark
    them deprecated and name the release that removes them; a later intent removes them.

## Users & systems affected
- Users:
  - developers who choose a harness from the README or the package page;
  - Codex and OpenCode users, who today find their setup under a Claude-first Quick start;
  - maintainers, who get docs and tests that agree with the code.
- Systems:
  - `adapters/opencode.py` (R5-1, R5-2);
  - `tests/` (R5-3, the positioning and command-count tests);
  - `README.md`, `CLAUDE.md`, `docs/` (architecture, install, adoption, enforcement, lifecycle, roadmap),
    `COMMANDS-QUICK-REF.md`, `TROUBLESHOOTING.md`, `CHANGELOG.md`;
  - `.claude-plugin/{plugin,marketplace}.json`, `lib/sdlc_engine/resources/.claude-plugin/plugin.json`,
    `pyproject.toml`;
  - the CLI help text in `lib/sdlc_engine/cli.py`.

## Constraints
- Python ≥ 3.9, stdlib only. Run the local `make check` with `python3.12` to match CI.
- No speculative refactor:
  - nothing changes in `core/` or `guards/`;
  - nothing changes in `adapters/claude_code.py`, `codex.py` or `codex_patch.py` unless a decision below asks for it;
  - the guard corpus stays the same.
- No regression in the claude, codex, opencode or gemini projections and bindings, nor in the conformance counts
  (861/33/17 for OpenCode).
- The public CLI contract (23 commands, their flags and exit codes) changes only by an announced decision.
- Docs never overclaim. The local guards are a deterrent; the CI audit, with the role member's review under `team`,
  is the hard guarantee.

## Out of scope
- New harness support, including Google Antigravity CLI and Gemini CLI enforcement.
- Changes to guard rules, the gate machine or the projection engine.
- A release, a version bump or a PyPI publication: the changes stay under `Unreleased` in `CHANGELOG.md`.
- Removing the deprecated CLI forms.
- Changing the GitHub repository's own description and topics. That is the maintainer's account; the intent can only
  propose the text.

## Open questions
None left: the maintainer answered all eight on 2026-12-20 (Decisions).

## Decisions
- [x] **R5-1.** OpenCode refuses a `workdir` whose own repo top isn't the session repo's: a small fail-closed check in
  `_inside`, with a test. It is documented as a known gap that Claude Code and Codex keep, and their adapters aren't
  changed in 0041.
- [x] **R5-2.** `urllib.parse` becomes a lazy import inside the browser path helper again, which saves about 4–7 ms
  per call on Python 3.14. 0041's plan corrects 0040's R4-5 Deviation note.
- [x] **R6-1.** Fixed in `docs/architecture.md` and logged in 0041's plan. 0039's closed plan stays untouched.
- [x] **Deprecated CLI forms.** Kept for now. The docs and help text name the removal release explicitly, and a later
  intent removes them.
- [x] **Google Antigravity CLI.** The docs say "a later intent", with no number.
- [x] **Positioning phrase.** Accepted as written: "a deterministic, local-first, fail-closed AI SDLC governance
  engine with native adapters for Claude Code, Codex CLI and OpenCode, and a standalone CLI".
- [x] **Release.** The changes stay under `Unreleased`; 0.6.1 or 0.7.0 is cut after 0041 merges.
- [x] **Split.** One intent.
