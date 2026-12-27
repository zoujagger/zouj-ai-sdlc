---
id: 0050
title: Unified Distribution Model
status: Approved
spec: ./spec.md
created: 2026-12-26
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-26T19:31:56Z
approved-via: prompt
approved-sha256: 3bbfbf9725f4d23be0c469c5bd9dd249743ede49e1dbe7d6b77c40d9b8d768fa
---

# Plan: Unified Distribution Model

<!-- State 3 PLAN, produced read-only: no source or test file was edited to write it.
     Steps are chronological and file-by-file. Each step is one TDD cycle: proof test first (red), then code (green).
     Ticking boxes and appending to the Deviation log keep the approval valid; any other change needs re-approval. -->

## Approach
Documents only (R-14, AC-5). The diff may touch `docs/adr/0010-unified-distribution-model.md` (new),
`docs/architecture.md`, `docs/install.md`, `docs/roadmap.md` and `.aiops/0050-unified-distribution-model/`, and
nothing else: no code, hook, test, CHANGELOG, README, CONTRIBUTING or other ADR. There is no ADR index to update
(`CONTRIBUTING.md:15` links ADR 0009 alone, and no test lists the ADRs), so a new ADR needs no other file.

**Order, riskiest first.** The ADR comes first (S1 to S4), because every doc step cites it and the gap numbers
the roadmap uses are fixed there. Within the ADR, the decision and the contracts (S2) come before the guarantees (S3),
since the guarantees table is read off the contracts, and the gaps (S4) come last, because they are checked against
both. Then the three docs, in the order of their test risk: `docs/architecture.md` (S5, the most test assertions
and inbound anchors), `docs/install.md` (S6, the parsed "Standalone CLI installation" section), `docs/roadmap.md`
(S7). S8 runs the whole proof once more and lists the changed files.

**What a "proof test" is here.** No test file may change, so each step's proof is a check that fails before the
step and passes after it: a `grep`/`test` line, a small cross-check script kept in the session's scratchpad (never
in the repo), the existing suite (`make check`, which runs `tests/test_docs.py`, `tests/test_cli.py`'s doc checks,
`tests/test_audit.py::…::test_audit_log_is_documented` and the rest), and a reviewer checklist against the spec's
R-1 to R-14, contracts 1 to 3, the security flags, gaps 1 to 12 and follow-ups F1 to F6.

**Evidence to cite, verified at v0.7.4 while writing this plan** (the ADR's Context cites these; some of the spec's
line numbers have drifted, see Risks):
- `hooks/engine.sh:8` (`plugin=${CLAUDE_PLUGIN_ROOT:-…}`), `:29-30` (`/usr/bin/python3`, else `python3`, `-I
  "$plugin/bin/sdlc"`); `hooks/guard-bash.sh:11-14` (the guards put `"$plugin/lib"` on `sys.path`);
  `bin/sdlc:2` (re-exec `python3 -I`), `:7` (the sibling `lib/`).
- `lib/sdlc_engine/resources/templates/bindings/codex-hook.sh:7-8` (the `python3` fallback), `:9-14`
  (`$ZOUJ_SDLC_LIB`, else `-m sdlc_engine.adapters.codex`), `:16-27` (exit 0/2 only; prompt and stop warn,
  `G-FAIL-04` otherwise); `opencode-hook.sh` is its twin.
- `lib/sdlc_engine/machine.py:26-28` (`PLUGIN_ROOT`: `CLAUDE_PLUGIN_ROOT`, else the checkout when `defaults/`
  exists, else `resources/`), `:30` (schemas read through it), `:100` (the pattern lists); `lib/sdlc_engine/asset_resources.py:4` ("legacy"),
  `:11-24` (`plugin_root` first, then `importlib.resources`); `lib/sdlc_engine/adapters/claude_code.py:34-36` (its own
  copy of the rule), `:141`, `:179` (`plugin_root=env.get("CLAUDE_PLUGIN_ROOT") or PLUGIN_ROOT`).
- `lib/sdlc_engine/adapters/codex.py:298-309` (`_protect_engine`), called at `:553`, `:580` and by
  `adapters/opencode.py:353`; `lib/sdlc_engine/core/rules/files.py:69-83` (G-TOOL-01 on `plugin_root`, both path
  forms; skipped when the plugin root is the project root, `:79`).
- `defaults/toolchain-paths:16-18` (`*/.local/bin/*`, `*/.claude/plugins/*`, `*/.claude/settings.json`).
- `lib/sdlc_engine/cli.py:531-536` (`__ZOUJ_SDLC_REF__` filled with `v<version>`), `:544-545` (`plugin_version()`
  reads the packaged `plugin.json`); `scripts/release.py:21` (the two `plugin.json` copies), `:70` (`check_version`).
- `templates/scaffold/.github/workflows/aiops-gates.yml:21` (`ZOUJ_SDLC_REF`), `:31` (the fetch); the GitLab twin
  `.gitlab/aiops-gates.gitlab-ci.yml`; this repo's own audit with the base checkout, `.github/workflows/ci.yml:59-73`.
- `tests/test_packaging.py` (the byte-equality of `resources/` and the root), `Makefile:32-33` (`make canonical`).

**Doc constraints the suite already enforces** (the edits must be additive and keep these true):
- `tests/test_cli.py` (R-9 docs): no line of the three docs may match `\bstrict\b` (outside a 0.5.0 note);
  `tests/test_audit.py::…::test_audit_log_is_documented`: none may contain `no implementation`.
- `tests/test_cli.py` (~l.1994-1999): `docs/roadmap.md` must not contain `0029` or `0030`, and must keep
  `GitLab`, `Gemini CLI`, `Codex CLI`, `OpenCode`, `audit log`, the four contract names and `0031`-`0033`;
  `tests/test_docs.py` also needs `standalone distribution`, `AGENTS.md`, `bind`, `unbind`; `tests/test_cli.py`
  (~l.1588) needs `/zouj-ai-sdlc:setup` there; `tests/test_shell_hooks.py` splits it at `### Phase 1`/`### Phase 2`.
- `tests/test_docs.py::StandaloneDistribution::test_standalone_install_methods` parses `docs/install.md` from
  `## Standalone CLI installation` to the next `### `: the uv, uvx, pip order, `virtualenv`, `python3 -m venv`,
  `recommended`, and every `uv tool install|uvx --from|pip install zouj-ai-sdlc…` there an exact pin. The new
  install text goes in a section of its own, outside that span, and every install command it shows is pinned
  (`==X.Y.Z`) anyway. `tests/test_packaging.py` and `tests/test_cli.py` need `native support for \`claude\`, \`codex\`
  and \`opencode\``, `Google Antigravity CLI is planned for a later intent`, `SSL_CERT_FILE`, `--stack` and the
  "safety guards are on in" list in `docs/install.md`.
- `docs/architecture.md`: the first mermaid block after `## The governance core (ports and adapters)` names the
  three adapters (`tests/test_cli.py::…::test_architecture_names_the_adapters`), so nothing is inserted between that
  heading and its block; inbound anchors (`#the-governance-core-ports-and-adapters`, `#known-gaps-intent-0006`,
  `#threat-model`; `install.md#upgrading-to-050`, `#audit-log`) keep their headings; the strings
  `tests/test_canonical.py`, `test_codex_round*.py`, `test_shell_hooks.py` and `test_cli.py` read stay.

## Steps
- [x] **S1**: Create ADR 0010 with its header and Context (today at v0.7.4, and the Claude Code documentation facts)
  - Files: `docs/adr/0010-unified-distribution-model.md` (create)
  - Test first: `test -f docs/adr/0010-unified-distribution-model.md` → fails (no file). After: the file exists,
    `grep -c` finds `- Status: Proposed`, `- Date: 2026-12-26`, `- Deciders: zoujagger (intent 0050 intent and spec
    gates)`, a `- Amends (proposed):` line naming ADR 0003 (the setup command's name) and ADR 0009 (the location of
    `canonical/`), and `## Context`; the Context names every evidence item listed in the Approach with its `path:line`.
  - Content: the title `# ADR 0010: One distribution model for the engine, the same for every harness`; Context as
    ADR 0009 writes it (short paragraphs and bullets): each harness's entry point, its engine resolution and its
    declared enforcement capability (0031: Claude Code's PreToolUse callbacks `blocking`, Codex `pre-tool-use`
    `blocking`, OpenCode `tool` `blocking`; Gemini CLI advisory), described side by side, none as the reference;
    the two asset lookups, the two copies, the three version files, the CI ref, the per-route protection, the skills
    shown twice. A dated paragraph, "Claude Code documentation (plugins-reference, plugins/loading.md,
    plugins/dependencies.md, read 2026-12-26)", with R-10's facts word for word. A note under the header that ADR
    0001 keeps accepted ADRs immutable, so 0003 and 0009 aren't edited: 0010 states the amendments, which take effect
    with F5 and F1. A second note under the header (stress test, decided 2026-12-26): the ADR stays `Proposed` until
    F2 and F5 show the always-on guards and G-TOOL-01 holding under the user-level hooks; F5 moves it to `Accepted`,
    a change the human approves with F5's own gates. `grep -c 'stays .Proposed. until F2 and F5'` → 1.
  - Covers: AC-1, AC-2, AC-5

- [x] **S2**: Write the ADR's Decision: one build and source, responsibilities, contracts 1 to 3, the lifecycle table,
  the plugin's role and Gemini CLI
  - Files: `docs/adr/0010-unified-distribution-model.md` (modify)
  - Test first: `grep -n '^## Decision' docs/adr/0010-unified-distribution-model.md` → no match; then the reviewer
    checklist rows R-2, R-3, R-4, R-5, R-6, R-7, R-8, R-9 and contracts 1-3 (Test definitions) all unticked.
  - Content, in this order:
    1. **One build, one source, one version** (R-6), per file group as the spec's "Target model" says: `defaults/`,
       `schemas/`, `templates/` at the root removed; `canonical/` moved to `resources/canonical/` (amends ADR 0009's
       location, not its rules); `.claude-plugin/`, `hooks/`, `bin/sdlc`, `skills/`, `agents/` generated from
       `resources/` by one build step, drift-checked through 0.x, removed at 1.0; `pyproject.toml` the only version;
       the `CLAUDE_PLUGIN_ROOT` asset lookup ends (end state: the engine reads only its package resources;
       `CLAUDE_PLUGIN_ROOT` survives only as the deprecated plugin's answer to Contract 1 step 1, until 1.0).
    2. **Responsibilities** (R-3): a two-column table, one row per item (the rules `core.decide`, the guards, the
       state machine, the CLI, the runtime assets, the hook and launcher files, the projected skills and agents, the
       version, the engine's resolution, the recorded engine location, the recorded integration version), each with
       one owner: the engine package or the harness integration.
    3. **Contract 1, engine resolution**; **Contract 2, version compatibility** (with both message texts and the
       provisional `G-VER-01`, to be registered in `defaults/rules` by F3); **Contract 3, the CI audit's pin**
       (`.aiops/config/engine-pin`, read at `$BASE_SHA`, the hash-pinned install, the adoption-PR exception). Copied
       from the spec's API contracts, each field kept (Input, Order, Never, Run, Protection, Cost, Failure; Detected
       by, Equal, Patch, Minor or major, Stop and idle; Location, Format, Read, Install, Failure, Written by,
       Versioning), with "the follow-up's spec fixes the final names".
    4. **One lifecycle** (R-2): one table, rows build, install, pin, upgrade, repair, remove; columns: Claude Code
       (`sdlc bind claude`, target, F5) · the Claude Code marketplace plugin (deprecated, until 1.0) · the PyPI package
       (`uv tool install`, `uvx`, `pip` in a virtualenv) · Codex CLI and OpenCode (`sdlc bind`) · the CI audit. Every
       cell a command, a human step, or "doesn't apply" with the reason (for example `uvx` has no remove step: nothing
       is installed; the CI audit has no repair step: a fresh virtualenv per job). Harness-only steps named: Codex's
       `/hooks` review, OpenCode's log check, the plugin's `/plugin` steps.
    5. **The Claude Code plugin's role** (R-9): the decision (c), with the human's reason (the purest unified model,
       no critical external production repo yet), the comparison table from the spec (criteria × (a), (b), (c)) as
       the record of the accepted costs, and why (a) and (b) are rejected. That (c) replaced an earlier choice of (b)
       the same day is stated, since the intent's history shows both.
    6. **Gemini CLI** (R-8): out of the target until it has an adapter; one sentence that a Gemini adapter follows
       Contracts 1 and 2 and the lifecycle table; `sdlc bind gemini` stays guidance and skills only.
    7. **Answers to the intent's seven open questions** (AC-2): one bullet each, in the intent's order: trust of a
       user-writable engine (protected per call, Contract 1; residual: interpreter writes), the plugin's PyPI
       dependency (impossible, R-10; the hook-time install is forbidden), the cold start (21.9 ms vs 22.2 ms measured,
       no extra process or network call), version skew (Contract 2; the terminal reports only), the CI audit's engine
       (the pinned package, Contract 3), Gemini CLI (out until an adapter), the two copies (the package is the source).
  - Covers: AC-1, AC-2, AC-5

- [x] **S3**: Write the guarantees per route, the security flags, the Consequences, and the rollout and deprecation
  per route
  - Files: `docs/adr/0010-unified-distribution-model.md` (modify)
  - Test first: `grep -n '^## Consequences\|^### Guarantees per route\|^### Compatibility and deprecation'` on the
    ADR → no match; checklist rows R-4 (per-route guarantees), R-11, the eleven security flags, unticked.
  - Content:
    1. **Guarantees per route** (R-4, AC-1): a table, rows the fail-closed launcher contract (exit 0 or 2),
       `python3 -I`, the always-on safety guards, G-TOOL-01, G-TOOL-04, the human-only checks, approval isolation,
       the CI audit; columns the five routes of the lifecycle table. Each cell "kept", "kept, with <residual>", or
       "doesn't apply". The residuals come from the flags: interpreter writes to a user-writable engine; the
       `python3`-on-`PATH` fallback until 1.0 (F2 deprecates it); the PR's own workflow skipping the base pin read
       until the audit is a required workflow; the nested-session residual of the typed setup command; Codex's and
       OpenCode's listed residuals unchanged (link the threat model).
    2. **Security flags**: the spec's eleven flags, each with its mitigation and owner (the human, the org admin for
       the required workflow, maintainers for the supply chain and the patch-contract release rule), as decided on
       2026-12-26. The option (c) flags in full: user-level hooks in `~/.claude/settings.json` (never a second
       project-level copy), G-TOOL-01 on the bound engine, the typed setup route renamed (proposed `/sdlc-setup
       <profile>`; ADR 0003's rules unchanged, its command name amended **when F5 is approved**), the mismatch block
       as a denial of service and its always-reachable fix (the terminal never blocks), no network or install at
       hook time.
    3. **Consequences**: easier / harder / risk / unchanged, as ADR 0009 lists them; the cold-start measurement
       (2026-12-26, `scripts/cold-start.py --runs 15`, `/usr/bin/python3` 3.14.4); the release rule for patch
       versions (hook names, payload shape and launcher arguments unchanged within a minor); the 911-decision corpus
       unchanged; stdlib only on Python 3.9 or later; `make dev` the one documented exception to "never the working
       tree" (gap 11).
    4. **Compatibility and deprecation, per route** (R-11, AC-3): the marketplace plugin, PyPI 0.7.x, repos bound for
       Codex or OpenCode, the CI audit's `ZOUJ_SDLC_REF`, the `python3` fallback: for each, "keeps working through
       0.x", the `sdlc upgrade` or `sdlc repair` step, the deprecation notice and where it shows (`sdlc doctor`, the
       session card, the job log, the release notes), the follow-up that ships the notice, and "may go at 1.0 (F6)".
  - Covers: AC-1, AC-2, AC-3, AC-5

- [x] **S4**: Write the ADR's numbered gaps, each tied to the intent's evidence and to a follow-up or "accepted"
  - Files: `docs/adr/0010-unified-distribution-model.md` (modify)
  - Test first: the scratchpad cross-check (sketch below) run on the ADR → fails: no `## Gaps` section, no items.
    After: twelve items numbered 1 to 12, each naming an intent Problem bullet and either "F<n>" or "Accepted:".
  - Content: the spec's gaps 1 to 12 with their evidence (`path:line` from S1) and their owners: 1 → F2 (and F6 for
    the old launchers); 2 → F1; 3 → F1 (F6 removes the compatibility lookup); 4 → F3; 5 → F1; 6 → F2; 7 → F4 (F6
    removes `ZOUJ_SDLC_REF`); 8 → F5, closed at F6; 9 → F5, accepted where only the harness can act (`/hooks`,
    OpenCode's log); 10 → accepted until a Gemini adapter (R-8); 11 → accepted, `make dev` (F5 says how it names
    the engine once `claude --plugin-dir .` loads no plugin tree); 12 → F5. Then the follow-ups F1 to F6 in one
    short list (title and gaps), so the ADR and the roadmap carry the same numbers.
  - Cross-check sketch (scratchpad, run with `python3 -I <script>`; reads the ADR and the roadmap, writes nothing):
    ```python
    import re, sys
    adr = open("docs/adr/0010-unified-distribution-model.md").read()
    gaps = adr.split("\n## Gaps", 1)[1].split("\n## ", 1)[0]
    items = dict(re.findall(r"(?m)^(\d+)\. (.+(?:\n   .+)*)", gaps))
    assert sorted(map(int, items)) == list(range(1, 13)), sorted(items)
    for n, text in items.items():
        assert re.search(r"\bF[1-6]\b|Accepted", text), f"gap {n} has no owner"
    if len(sys.argv) > 1:                                # S7: the roadmap side of AC-4
        road = open("docs/roadmap.md").read()
        follow = dict(re.findall(r"(?m)^\d+\. \*\*(F[1-6])[^*]*\*\*(.+(?:\n   .+)*)", road))
        assert sorted(follow) == [f"F{i}" for i in range(1, 7)], sorted(follow)
        named = {int(g) for t in follow.values() for g in re.findall(r"[Gg]aps? ([\d, and]+)", t)
                 for g in re.findall(r"\d+", g)}
        for t in follow.values():
            assert re.search(r"[Gg]aps? \d", t), t[:60]
        accepted = {int(n) for n, t in items.items() if "Accepted" in t}
        assert named | accepted == set(range(1, 13)), set(range(1, 13)) - named - accepted
    print("ok")
    ```
  - Covers: AC-4, AC-5

- [x] **S5**: Describe the target model in `docs/architecture.md`, link the ADR, and say which follow-up changes each
  of today's routes
  - Files: `docs/architecture.md` (modify)
  - Test first: `grep -c 'adr/0010-unified-distribution-model.md' docs/architecture.md` → 0; `make check` green
    before the edit (the baseline, so a failure after it is this step's).
  - Content (additive; no heading renamed, nothing inserted between the governance-core heading and its mermaid):
    1. A new section `## Distribution model (target, ADR 0010)` after "How harnesses connect" and before "Module
       map": one paragraph on the target (one package build; every harness bound by `sdlc bind claude|codex|opencode`;
       Contracts 1 to 3 in one sentence each; the plugin deprecated through 0.x and removed at 1.0), an optional
       mermaid flowchart of at most 12 non-blank lines (the spec's Architecture diagram), and a table "Today (v0.7.4)
       → target, and the follow-up that changes it": the Claude Code plugin's hooks and `bin/sdlc` (F5, then F6), the
       Codex and OpenCode launchers (F2, F3), the asset lookup and the two copies (F1), the version files (F1), the
       per-route engine protection (F2), the CI audit's `ZOUJ_SDLC_REF` (F4, then F6), the typed setup command (F5,
       ADR 0003's name amended then). It says plainly that everything else in this document describes v0.7.4 until
       those follow-ups land.
    2. The `**Contents:**` line gains the new anchor.
    3. One clause each where today's routes are described, pointing at the new section: the fail-closed contract
       callout ("*Codex:*" bullet: the `python3` fallback, F2), the "Projection mappings" or "Canonical skills" design
       choice (the `canonical/` move, F1), and "Limits and decisions" (the plugin's retirement, F5/F6). The threat
       model rows stay as they are; the new section's table carries the forward references.
  - Then: `make check`; `grep -n '\bstrict\b\|no implementation'` on the file → no new hit.
  - Covers: AC-1, AC-5

- [x] **S6**: Describe each route's target install, pin, upgrade and removal in `docs/install.md`, keeping today's
  instructions valid
  - Files: `docs/install.md` (modify)
  - Test first: `grep -c 'adr/0010-unified-distribution-model.md' docs/install.md` → 0;
    `tests/test_docs.py` green before the edit.
  - Content:
    1. A new section `## The target distribution model (ADR 0010)`, after "Other install paths" and before
       "Profiles" (outside the "Standalone CLI installation" span the tests parse), so today's instructions come
       first. It opens with a warning (stress test, decided 2026-12-26): "Nothing below has shipped yet. Don't
       uninstall the plugin or run `sdlc bind claude` in its place: until F5 ships, the plugin's hooks are what run
       the always-on safety guards in every repo. The instructions above stay valid until each follow-up lands, and
       each change comes with a deprecation notice first." `grep -c 'uninstall the plugin' docs/install.md` →
       at least 1. Then a table, one row per route (Claude Code by `sdlc bind claude`; the marketplace
       plugin; the PyPI package; Codex and OpenCode; the CI audit) and columns install · pin · upgrade · removal, each
       cell a pinned command (`uv tool install zouj-ai-sdlc==X.Y.Z`, `sdlc bind claude`, `sdlc upgrade`,
       `sdlc repair`, `sdlc unbind <harness>`, `/plugin uninstall`, the `engine-pin` line) with the follow-up that
       brings it.
    2. "If you use … today" (AC-3): three short paragraphs, the marketplace plugin, PyPI 0.7.x, a repo bound for
       Codex or OpenCode, each: it keeps working through 0.x; the `sdlc upgrade` or `sdlc repair` step; the notice
       (where it shows, which follow-up ships it); "may go at 1.0". The plugin's path in order: install the package,
       `sdlc bind claude` (refused while the plugin is enabled), then `/plugin uninstall`; skills become
       `/sdlc-<id>` and the setup command `/sdlc-setup <profile>` (proposed, F5).
    3. One sentence under "Standalone CLI installation"'s first paragraph is **not** added (that span is parsed);
       the "doesn't count for them" sentence stays true until F2, and the new section says so.
  - Then: `make check`; `grep -n '\bstrict\b\|no implementation\|zouj-ai-sdlc[^=]*$'` on the new section → no hit.
  - Covers: AC-3, AC-5

- [x] **S7**: List the follow-up intents F1 to F6 in `docs/roadmap.md`, each with a title, a scope, an order and its
  gaps
  - Files: `docs/roadmap.md` (modify)
  - Test first: the S4 cross-check with the roadmap argument → fails (no F1 to F6 in the roadmap).
  - Content:
    1. A new subsection `### Unified distribution (ADR 0010)` under "Next horizons", before "### 0.8.0 — Next
       minor": one sentence (the decision, option (c), deprecated through 0.x, removed at 1.0; none of these is a
       Draft intent yet), then a numbered list in order, each `**F<n> <title>.**` with its scope and "Gaps <n>…":
       F1 (gaps 2, 3, 5), F2 (gaps 1, 6), F3 (gap 4), F4 (gap 7), F5 (gaps 8, 9, 12; its scope also names updating
       README, CLAUDE.md and the hand-kept Claude skills that present the plugin as the Claude route, and moving ADR
       0010 from `Proposed` to `Accepted`), F6 (gaps 1, 3, 7, 8: the
       deprecated routes those follow-ups leave open, removed at 1.0). A last line: gaps 10 and 11 are accepted,
       and gap 9 where only the harness can act. F2, F4 and F5 say "specced at `medium` risk or higher".
    2. The 0.8.0 item "A shorter identity" gains one clause: under ADR 0010 the Claude Code skills are projected as
       `/sdlc-<id>`, so F5 decides whether the plugin alias is still worth doing. The "Demand-driven / 1.0" Gemini
       item gains: a native adapter follows ADR 0010's Contracts 1 and 2.
    3. The status line stays "as of v0.7.4"; no intent number 0029 or 0030 appears; `/zouj-ai-sdlc:setup` stays.
  - Then: the cross-check prints `ok`; `make check`.
  - Covers: AC-4, AC-5

- [x] **S8**: Run the whole proof and list the changed files
  - Files: none changed (`.aiops/0050-unified-distribution-model/plan.md` only to tick the boxes)
  - Test first: the reviewer checklist (Test definitions) has unticked rows until every requirement is found in the
    text; `git diff --name-only main` is compared with AC-5's list.
  - Then: `make check`; `bin/sdlc validate 0050`; the S4 cross-check with both files; `git diff --name-only main`
    shows only `docs/adr/0010-unified-distribution-model.md`, `docs/architecture.md`, `docs/install.md`,
    `docs/roadmap.md` and `.aiops/0050-unified-distribution-model/…`; a read of each new section against the
    checklist, every target sentence carrying its follow-up or "target" so nothing reads as shipped.
  - Covers: AC-1, AC-2, AC-3, AC-4, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The docs describe the target as if it shipped (a user runs `sdlc bind claude` expecting user-level hooks, or uninstalls the plugin) | medium | high: the guards stop covering other repos | every target statement sits in a section titled "target" or names its follow-up; install.md's new section comes after today's instructions and opens with "nothing below has shipped yet" and an explicit "don't uninstall the plugin" warning (stress test, 2026-12-26); today's instructions untouched; S8's read checks it |
| An edit breaks a doc test (`\bstrict\b`, `no implementation`, `0029`/`0030` in the roadmap, the parsed install span, the governance-core mermaid, the strings and anchors listed in the Approach) | medium | low: `make check` red | additive edits only, in new sections; the list in the Approach checked per step; `make check` after S5, S6, S7 |
| The spec's line numbers drifted (`adapters/codex.py:340-350, :602, :633` are `:298-309, :553, :580`; `opencode.py:378` is `:353`; `claude_code.py:145, :183` are `:141, :179`; `cli.py:546-547` is `:544-545`; `machine.py:23-29`, `:102` are `:26-28`, `:100`) | high (found) | low: wrong pointers in the ADR | the ADR cites the lines verified here (Approach), re-read at S1; a citation is a pointer, not a requirement, so this isn't a deviation |
| The amendments to ADR 0003 (the setup command's name) and ADR 0009 (where `canonical/` lives) read as done | medium | medium: users type a command that doesn't exist | stated in ADR 0010 as proposed, taking effect with F5 and F1; 0003 and 0009 aren't edited (ADR 0001: accepted ADRs are immutable); install.md keeps `/zouj-ai-sdlc:setup` as today's command |
| A file outside AC-5's list turns out to need a change (README still presents the plugin as the Claude route; CLAUDE.md says "ships as a Claude Code plugin"; CHANGELOG `[Unreleased]`) | medium | medium: the docs disagree until F5 | not edited (R-14); the inconsistency is named in architecture.md's new section ("describes v0.7.4 until …"); accepted by the human until F5 (stress test, 2026-12-26), and F5's roadmap scope names the README, CLAUDE.md and skills update |
| The ADR's tables get too wide or long to read (five routes × six steps, eight guarantees × five routes) | medium | low | cells are commands or one clause; detail goes into the notes below each table; mermaid blocks kept to 12 non-blank lines |
| `G-VER-01` read as a registered rule | low | low | marked provisional in the ADR, as in the spec; `defaults/rules` untouched (F3 registers it); `tests/test_rules.py` reads only `hooks/` and `lib/` |
| Security: the ADR weakens a guarantee by omission (for example the always-on guards under option (c)) | low | high, in the follow-ups that copy it | the guarantees table has a cell per guarantee per route, each "kept" or with its residual; the eleven flags copied with their owners; F2, F4, F5 marked medium risk or higher |

Rollback: revert the docs commits; nothing installed or run changes.

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | reviewer checklist on `docs/adr/0010-unified-distribution-model.md`: R-1 (format, every harness with entry point, resolution and capability, none the reference), R-2 (the lifecycle table: six rows, five columns, no empty cell), R-3 (the responsibilities table, one owner each), R-4 (Contract 1 and the guarantees-per-route table) | review | one lifecycle and one resolution for every harness, the responsibilities, and the guarantees per route |
| AC-1 | `make check` (`tests/test_docs.py::HarnessAdapterDocs::test_harness_adapter_boundary_and_sequence` and the architecture checks in `tests/test_cli.py`, `tests/test_canonical.py`) | suite | the architecture doc still holds what the tests pin after S5 |
| AC-2 | reviewer checklist on the ADR: the seven answers (S2 item 7) against the intent's Open questions and the spec's decisions; R-5 (Contract 2 and its messages), R-6, R-7 (Contract 3), R-8, R-9 ((c) chosen, (a) and (b) rejected with reasons), R-10 (the dated documentation facts) | review | every open question answered as decided, and the plugin role recorded |
| AC-3 | reviewer checklist on the ADR's "Compatibility and deprecation" and `docs/install.md`'s new section: each of the marketplace plugin, PyPI 0.7.x, Codex and OpenCode names "through 0.x", its `sdlc upgrade`/`sdlc repair` step, its notice and "1.0" | review | each existing user finds their path |
| AC-3 | `tests/test_docs.py::StandaloneDistribution::test_standalone_install_methods`, `tests/test_docs.py::HarnessBindingDocs::test_bind_unbind_targets_and_capability_claims_documented`, `tests/test_packaging.py` (`test_docs_name_native_harnesses`) | unit | today's install instructions are still there and still pinned |
| AC-4 | the S4 cross-check (scratchpad script) on the ADR and `docs/roadmap.md` | command | gaps 1 to 12 exist, each owned; F1 to F6 exist in order, each names a gap; every gap is named or accepted |
| AC-4 | `make check` (`tests/test_cli.py`'s roadmap checks, `tests/test_shell_hooks.py`'s Phase 1 split, `tests/test_docs.py`) | suite | the roadmap still holds what the tests pin after S7 |
| AC-5 | `make check`; `bin/sdlc validate 0050`; `git diff --name-only main` compared with the five allowed paths | suite, command | the checks pass and only the allowed files changed |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-26 | S1-S4 | `make check` isn't fully green on this machine: lint and typecheck pass and 1591 tests run, but 18 fail (`tests/test_packaging.py::PackageBuild`, 13; `tests/test_smoke_install.py::SmokeScript`, 5) | Environmental, not this change: `/usr/bin/python3` 3.14.4 here has no `build` module for `-m build` and no `ensurepip` (`python3.14-venv` not installed); the same tests fail on a clean worktree of `ae1c158`. Installing them needs sudo, outside the step. CI runs them | fceb0cd |
| 2026-12-27 | S5-S8 | After S5, S6 and S7 the doc-reading test modules ran (`test_docs`, `test_cli`, `test_shell_hooks`, `test_audit`, `test_canonical`, `test_playbook`, `test_lifecycle`, `test_codex_round2`-`4`, `test_packaging.PackageResources`: all OK) in place of the full `make check`; the full `make check` ran before S5 and at S8, each with the same 18 environmental failures and no other | A full run takes 16-19 minutes here; only those modules read the edited docs, and the S8 run covers the whole suite on the final text | 159a223 |
| 2026-12-27 | S2 (review round 1) | ADR Contract 1 diverges from the approved spec: *Input* names the hook process's environment as the human set it (step 2) and says F2 refuses an inline `ZOUJ_SDLC_LIB=`; step 1 records an engine only outside every project root and world-writable directories; step 2 says `ZOUJ_SDLC_LIB` overrides only a launcher with no recorded location; *Protection* adds `sys.exec_prefix`, `sys.base_prefix`, `sys.base_exec_prefix` and the real `sys.executable` directory, and F2's `toolchain-paths` entries for uv-managed Pythons and pyenv | review.md round 1: code-reviewer finding 4, security MEDIUMs (base interpreter; an engine copy the agent wrote). The human chose to fix the ADR and log the divergence rather than reopen the spec gate (2026-12-27) | 2a0b082 |
| 2026-12-27 | S2 (review round 1) | ADR Contract 2 diverges from the approved spec: a launcher bound before F3 that passes no version warns (naming `sdlc repair`) through 0.x instead of counting as a minor mismatch; only a missing, unreadable or corrupt version from an F3-or-later integration fails closed, and legacy launchers count as minor from 1.0 (F6). Mirrored in security flag 5, the open-question answer, `docs/install.md` and the roadmap's F3 | review.md round 1: code-reviewer MAJOR finding 2 (the spec's rule would block every repo bound for Codex or OpenCode before F3, against R-11). The human's decision, 2026-12-27 | 2a0b082 |
| 2026-12-27 | S2 (review round 1) | ADR Contract 3 diverges from the approved spec: the install line gains `-r <pin file>` (the pin read from `$BASE_SHA` into a temporary file) | review.md round 1: code-reviewer finding 6 (the spec's command names no input). The human's decision, 2026-12-27 | 2a0b082 |
| 2026-12-27 | S2 (review round 1, logged in round 3) | The ADR's file groups diverge from the approved spec's Target model and plan S2 item 1: root `templates/` moves from "removed" to "Generated, then removed (1.0)", and `.claude-plugin/marketplace.json` and `icon.png` are "hand-edited until 1.0" where the spec has `.claude-plugin/` generated | review.md round 1: code-reviewer MAJOR finding 1 and MINOR finding 3 (the plugin's skills and agents read root `templates/`; the two files have no source in `resources/`). Missed in round 1's log; review.md round 2 (MAJOR). The human's decision, 2026-12-27 | 2a0b082 |
| 2026-12-27 | S1 (review round 1, logged in round 3) | The ADR header reads `- Supersedes in part (proposed, with F5 and F1):` where plan S1's proof checks for `- Amends (proposed):` (that grep now returns 0) | review.md round 1: code-reviewer MINOR finding 9 (precedent: ADR 0006 → 0003). Missed in round 1's log; review.md round 2 (MAJOR). The human's decision, 2026-12-27 | 2a0b082 |
| 2026-12-27 | S2 (review round 3) | ADR Contract 1 diverges further from the approved spec: every call protects every engine recorded on the machine (a user-level engines record, proposed `~/.config/zouj-ai-sdlc/engines`, listed in `toolchain-paths`; an unreadable record blocks), `*/.local/share/pipx/*` joins the static entries, and *Cost* becomes one read per call plus the launcher's own bytes on the versionless path until 1.0 | review.md round 2: security MEDIUM (a second bound engine unprotected across harnesses) and code-reviewer finding 5 (the I/O budget). The human's decision, 2026-12-27 | 1f8579e |
| 2026-12-27 | S2 (review round 3) | ADR Contract 2 diverges further from the approved spec: one rule for everything bound before F3, launchers and projections alike (warn through 0.x, minor from 1.0); a versionless launcher counts as pre-F3 only if its bytes match a released pre-F3 template hash in a list shipped with the engine, otherwise it is `G-VER-01`; projections are compared where install-state is already read, never per guard call | review.md round 2: code-reviewer MAJOR finding 1 (the projections), security LOW (recognising a legacy launcher), code-reviewer finding 5. The human's decision, 2026-12-27 | 1f8579e |
| 2026-12-27 | S2 (review round 3) | ADR Contract 3 diverges further from the approved spec: the hash comes from a hash list the release workflow publishes, read by `sdlc init` and `sdlc upgrade` in the human's terminal (a stated network call) and checked against PyPI's sha256; without it they write a pin line with no hash, which fails the audit until completed; a comment line names the source; the entry point becomes `-m sdlc_engine` with a `__main__` (or the console script), and the job fails unless the audit ran | review.md round 2: code-reviewer MAJOR finding 3 and MINOR finding 4, security LOW (hash trusted on first use). The human's decision, 2026-12-27 | 1f8579e |
| 2026-12-27 | S3 (review round 3) | The ADR's security flag 9 diverges from the approved spec's flag text: the user-level files are written only with an explicit `--user` flag (proposed); the CLI refuses `--user` under the agent markers; G-GATE-07 refuses `sdlc unbind claude` and `--user` by text, while per-repo `bind claude`, `upgrade` and `repair` stay the agent's; Codex's missing marker is named as a residual. Mirrored in the lifecycle and guarantees tables, the compatibility table, `docs/install.md`, `docs/architecture.md` and the roadmap's F5 | review.md round 2: code-reviewer MAJOR finding 2, security LOW (Codex). The human's decision, 2026-12-27 | 1f8579e |
| 2026-12-27 | S2 (review round 3, logged in round 4) | Two round-3 scope additions to the follow-ups, beyond the approved spec, weren't logged: F3 includes `sdlc doctor` and `sdlc approve` warning when the running engine isn't a recorded one, and security flag 6's procedure moved to `sdlc bind claude --user` / `sdlc upgrade --user` | review.md round 3: code-reviewer MINOR (plan conformance) | 1f8579e |
| 2026-12-27 | S2 (review round 4) | ADR Contract 2 diverges further from the approved spec: F2 already writes the launcher's version argument, so the shipped hash list matches only the released pre-F2 (today's fixed) templates, and F2's launchers warn like everything whose version predates F3; a pre-F2 launcher the human edited blocks once F3 ships (an accepted exception, with its procedure); where an F3-or-later projection's minor mismatch fails closed is an open question for F3; the `G-VER-01` procedure names `sdlc upgrade --user` for the user-level hooks | review.md round 3: code-reviewer MAJOR 1 and MINORs 4, 5, 6. The human's decision, 2026-12-27: fix the MAJOR directly, pare the rest back to requirements and open questions | see the review-round-4 commit |
| 2026-12-27 | S2 (review round 4) | ADR Contract 1 is pared back: writing or re-pointing a launcher's recorded engine is a stated human-only requirement, with Codex's missing marker as a named residual (the agent's repair re-points that repo's launcher silently; also in the G-TOOL-01 guarantees row) and the mechanism an open question for F2; the engines record's write and prune rules, previously "only the human's commands write it", become an open question for F2; Contract 3's network hosts become an open question for F4 | review.md round 3: security MEDIUM 1, code-reviewer MINORs 7 and 10. The human's decision, 2026-12-27 | see the review-round-4 commit |
| 2026-12-27 | S3, S6 (review round 4) | The plugin migration diverges from the approved spec's rollout ("install the package, `sdlc bind claude`, remove the plugin"): `/plugin disable`, then `sdlc bind claude --user` in the human's terminal (refused while the plugin is enabled), then `sdlc doctor` showing the user-level hooks, then `/plugin uninstall`, then `sdlc bind claude` per repo; the window between disable and bind is a named residual; F5 makes "no user-level hooks and no plugin" an error in `sdlc doctor` and the session card. In the ADR (flag 9, lifecycle, Consequences, compatibility table, F5), `docs/install.md`, `docs/architecture.md` and the roadmap | review.md round 3: code-reviewer MAJOR 2, security MEDIUM 2, verifier gap 1. The human's decision, 2026-12-27 | see the review-round-4 commit |
