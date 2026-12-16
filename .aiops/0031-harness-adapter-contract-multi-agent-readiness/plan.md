---
id: 0031
title: HarnessAdapter Contract & Multi-Agent Readiness
status: Approved
spec: ./spec.md
created: 2026-12-16
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-16T18:49:52Z
approved-via: cli
approved-sha256: 60c056296dca75e9945a05fe8cb92e42101a859c8f2eb5a902d49f58f114377f
---

# Plan: HarnessAdapter Contract & Multi-Agent Readiness

<!-- State 3 PLAN, produced read-only. Steps are chronological and file-by-file; implementation is test-first. -->

## Approach
Keep the deterministic path intact and add contract metadata at its outer adapter boundary. First pin the public
Protocol and compatibility alias; then test and add Claude's declarative event capabilities and explicit tool map;
then pin decision serialization, unknown-tool behavior, import isolation, corpus parity and cold-start. Finish with
documentation checks and update the architecture and roadmap. Existing code to reuse: `core/model.py` (`ToolCall`,
`Decision`), `core/port.py` (`decide`), `core/contracts.py`, `adapters/claude_code.py`, the adapter tests in
`tests/test_core.py`, `tests/test_core_parity.py`, and `scripts/cold-start.py`.

## Steps
- [ ] **S1**: Specify and test the `HarnessAdapter` structural Protocol, temporary `AgentAdapter` alias, and zero-cost
  runtime boundary; then implement the contract types.
  - Files: `tests/test_core.py` (modify); `lib/sdlc_engine/core/contracts.py` (modify); `lib/sdlc_engine/adapters/__init__.py` (modify only if needed for the documented public export).
  - Test first: extend `Contracts` with tests that import both names and assert identity/structural conformance, and
    a fresh-process check that importing the Claude hook adapter does not load `typing`; confirm these fail before
    the contract change.
  - Covers: R-1, AC-1.
- [ ] **S2**: Pin Claude event capability metadata and explicit raw-tool-to-action mapping, then implement the
  adapter declarations without changing existing normalization.
  - Files: `tests/test_core.py` (modify); `lib/sdlc_engine/adapters/claude_code.py` (modify).
  - Test first: add table-driven checks for each current hook/event's declared mode and known tool mapping, including
    Bash, MCP, read/search/write tools, and a fresh subprocess with missing/unknown capability; verify only a
    declared pre-execution mode can be treated as blocking. Keep current tool behavior as the expected mapping.
  - Covers: R-2, R-3, AC-2, AC-3.
- [ ] **S3**: Pin decision wire output and unknown-tool fail-closed behavior, then make the smallest adapter changes
  needed to expose the mapping/serialization contract while preserving Claude's current outputs.
  - Files: `tests/test_core.py` (modify); `tests/test_core_parity.py` and `tests/fixtures/guard-corpus.json` (read-only verification; do not re-record); `lib/sdlc_engine/adapters/claude_code.py` (modify only if S2 did not fully expose the boundary).
  - Test first: add cases asserting unknown tools normalize to `other` and do not yield an implicit allow; assert
    allowed and blocked Claude responses retain exit 0/2, stderr, wire bytes, and unchanged `Decision.message()`.
    Run the existing 911-entry adapter/corpus parity checks unchanged.
  - Covers: R-2, R-4, R-5, AC-2, AC-4.
- [ ] **S4**: Pin runtime import and cold-start limits, then adjust only adapter imports/declarations if needed.
  - Files: `tests/test_core.py` (modify); `scripts/cold-start.py` (read/run only unless a deterministic assertion is missing; any edit requires a failing test first); `lib/sdlc_engine/adapters/claude_code.py` (modify only if required).
  - Test first: verify an isolated import of `sdlc_engine.adapters.claude_code` excludes `typing`; measure the hook
    adapter using `scripts/cold-start.py --runs 20` on the same machine before and after, requiring median < 25 ms.
    Also run the existing suite and corpus parity after adapter changes.
  - Covers: R-1, R-5, non-functional constraints, AC-1, AC-4.
- [ ] **S5**: Add a documentation assertion first, then document the boundary and intent sequence.
  - Files: `tests/test_docs.py` (create only if no existing docs test module is suitable); `docs/architecture.md` (modify); `docs/roadmap.md` (modify).
  - Test first: assert documentation names `HarnessAdapter`, distinguishes core / harness / persona / provider, says
    the `cli.py` prompt/session/inner-loop surface remains Claude-facing for this scope, and lists 0031 contract,
    0032 CLI cleanup and standalone distribution, then 0033 canonical `AGENTS.md` and `bind`/`unbind`. Make the
    documentation edits only after the assertion fails.
  - Covers: R-5, AC-5.

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| New annotations or imports load `typing` on every guard invocation | Medium | Medium: cold start exceeds budget | Guard contract-only references with `TYPE_CHECKING`; test `sys.modules` in a fresh `python3 -I` process and measure the adapter median. |
| Capability metadata is mistaken for actual enforcement | Medium | High: users believe a passive integration blocks actions | Make mode event-specific; missing/unknown is non-blocking; test that required blocking fails closed absent a verified native pre-execution response. |
| Tool-map or serializer refactoring changes Claude decisions or text | Low | High: behavior or corpus regression | Keep normalization logic and `Decision.message()` intact; compare exact existing corpus outputs and focused wire fixtures. |
| Documentation implies future adapters already exist | Low | Medium: incorrect user expectations | Describe other harnesses as future integrations; do not declare their capability values in this change. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_core.py::Contracts.test_harness_adapter_alias_and_conformance` and `Contracts.test_hook_path_imports` | unit / subprocess | Protocol identity, Claude structural conformance, legacy alias, and no runtime `typing` import on hook path. |
| AC-2 | `tests/test_core.py::Adapter.test_tool_mapping_and_unknown_tool` | unit | Explicit current Claude mapping; unknown tools become `other` and never default to allow. |
| AC-3 | `tests/test_core.py::Adapter.test_capability_modes_fail_closed` | unit | Blocking is advertised only for declared native pre-execution events; absent/unknown, sandboxed, and passive capability cannot masquerade as blocking. |
| AC-4 | `tests/test_core.py::Adapter.test_corpus_through_the_adapter`, `tests/test_core_parity.py` corpus parity, and `scripts/cold-start.py --runs 20` | compatibility / performance | All 911 decisions retain status, rule id, message, and Claude response behavior; adapter cold start stays below 25 ms. |
| AC-5 | `tests/test_docs.py::test_harness_adapter_boundary_and_sequence` | documentation | Architecture and roadmap state the boundaries, CLI hook note, and the agreed 0031 → 0032 → 0033 sequence. |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
