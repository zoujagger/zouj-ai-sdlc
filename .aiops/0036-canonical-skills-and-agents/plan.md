---
id: 0036
title: Canonical, harness-neutral skills and agent role contracts
status: Approved
spec: ./spec.md
created: 2026-12-18
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-18T09:51:00Z
approved-via: cli
approved-sha256: 89b98559e92d247b7b35575eca7b14e9ca4870c7b364052288a9ac908e0f1b1a
---

# Plan: Canonical, harness-neutral skills and agent role contracts

## Approach
Build bottom-up, test-first. Every step adds its failing test before the code.

1. **S1, the engine fix (0035 LOW-5).** It comes first because it changes the projection ledger that every later
   projection relies on.
2. **S2 to S4, `lib/sdlc_engine/canonical.py`, built against small synthetic sources in temporary directories:**
   - S2: the skill loader, the R-5 forbidden-token scan and the R-7 placeholder parser;
   - S3: the role contract and `schemas/agent.json`;
   - S4: the renderer driven by a mapping.
3. **S5, the real content:** the 25 skills, the 12 contracts and `claude-code.json`. Its proof is the byte-identity
   test against today's `skills/` and `agents/`, red while `canonical/` is empty.
4. **S6, the development entry point:** `scripts/canonical.py` and `make canonical`.
5. **S7, docs and the compatibility checks.**

**S1 design (spec R-1, decided: the entry level).**
- `_record` (`lib/sdlc_engine/projections.py:331`) writes `created_file` and `created_dirs` on the entry, beside
  `kind` and `owners`.
  - They are merged: `created_file` is true if any record says so, and the directories are the union.
  - Owner-level copies are dropped from the owner when the entry is written. A 0.6.0 ledger is read as before, its
    owner-level facts lifted to the entry in memory.
- Each kind's `plan()` reads the facts from the entry first, then from an owner:
  - `FileKind` and `SymlinkKind`, `:214`;
  - `JsonKind`, `:731`, reading `created_file` at about `:758`;
  - `TomlKind`, `:1110`, at about `:1147`.
- `remove()` (`:489`):
  - passes `created_file` to `delete()` only when the owner being removed is the last one; with other owners left,
    the file always stays;
  - collects the entry's `created_dirs` for `_rmdirs` (`:481`) only then.
- `validate_entry` (`:359`) and `_validate_owner` (`:404`) apply the same checks to the entry-level keys: a list of
  proper ancestors of the path, and a strict bool.
- `status()` (`:452`) passes the entry's facts to `state()`, as it does with the owner's today.

**Reuse.**
- Front-matter blocks are found with `artifacts.FM_RE` (`lib/sdlc_engine/artifacts.py:10`). The values are read
  verbatim by `canonical.py`, not by `artifacts.parse`; see the Deviation log.
- Each refusal follows 0035's style: path, line or key, reason, then `Procedure:`.
- The agent schema follows `schemas/*.json`'s shape. Only `canonical.py` reads it, so `machine.SCHEMAS`
  (`lib/sdlc_engine/machine.py:30`) and `resources/` are unchanged.

**Converting the content (S5).** A one-off script in the session scratchpad, not committed, writes the first draft of
the 25 skills and 12 contracts from today's files:
- it replaces each harness token with its R-7 placeholder;
- it maps the front matter: `argument-hint` → `arguments`; `disable-model-invocation` → `invocation: user`;
  `user-invocable: false` → `invocation: model`; the agents' `tools` → `capabilities` and `commands`, in their order.

The contract fields with no Claude equivalent (`mission`, `inputs`, `outputs`, `scope`, `skills`) are then written by
hand, from each agent's description and body, with the scopes of spec R-6. The byte-identity test is the proof.

## Steps
- [x] **S1**: Keep `created_file`/`created_dirs` on the target's ledger entry, so a shared JSON or TOML target is
  restored whichever order its owners unbind in (0035 LOW-5)
  - Files: `lib/sdlc_engine/projections.py` (modify); `tests/test_projections.py` (modify)
  - Test first: `tests/test_projections.py::SharedTargets` fails on `main`:
    - both orders of removing `codex` and `gemini` from one `json-keys` file and one `toml-tables` file, each created
      by the engine under new directories, LF and CRLF;
    - the same with files that existed before;
    - `file` and `symlink` controls;
    - a 0.6.0 ledger with owner-level facts;
    - entry-level tampering (a non-ancestor `created_dirs`, a non-bool `created_file`) refused with zero writes and
      reported `modified`.
  - Covers: AC-1, AC-5
- [x] **S2**: Add the canonical skill loader and validator: front matter (R-4), forbidden tokens (R-5) and
  placeholders (R-7)
  - Files: `lib/sdlc_engine/canonical.py` (create); `tests/test_canonical.py` (create)
  - Test first: `tests/test_canonical.py::SkillValidation` fails, because the module doesn't exist. It covers:
    - a valid synthetic skill loads;
    - each forbidden token is refused with its line (`$ARGUMENTS`, `/zouj-ai-sdlc:`, `${CLAUDE_PLUGIN_ROOT}`,
      `CLAUDE_*`, `CLAUDE.md`, `.claude/`, `AskUserQuestion`, `TodoWrite`, `WebFetch`, `WebSearch`, `NotebookEdit`,
      `Claude Code`, `subagent`, `Edit and Write`);
    - `Claude Design` and `${{ github.event.* }}` are allowed;
    - an unknown key, an id that differs from its folder, an `sdlc-` id, an unknown placeholder, a missing or extra
      argument, and a command naming a missing skill are each refused with the file, the line or key, the reason
      and `Procedure:`;
    - values such as `<… | #issue | …>` are kept verbatim.
  - Covers: AC-2
- [x] **S3**: Add the agent role contract, `schemas/agent.json` and the consistency rules (R-6)
  - Files: `schemas/agent.json` (create); `lib/sdlc_engine/canonical.py` (modify); `tests/test_canonical.py` (modify)
  - Test first: `tests/test_canonical.py::AgentValidation` fails. It covers:
    - a valid synthetic contract loads, its lists parsed as JSON;
    - refused: a missing or unknown key; an unknown scope or capability; `read-only` with `write` or `edit`; a
      non-implementer with `commands: any`; empty `inputs` or `outputs`; a list that isn't JSON; a skill that doesn't
      exist; a forbidden token in the body.
  - Covers: AC-3
- [x] **S4**: Add the mapping-driven renderer for skills and agents (R-7, R-8)
  - Files: `lib/sdlc_engine/canonical.py` (modify); `tests/test_canonical.py` (modify)
  - Test first: `tests/test_canonical.py::Rendering` fails. With a synthetic mapping and sources, each rendering is
    exact:
    - every placeholder;
    - a skill's key order, with and without `arguments` and each `invocation`;
    - an agent's `tools` in the contract's order, `Bash(<pattern>)` and `Bash` for `any`, then `model: inherit`;
    - CRLF bodies kept;
    - a second render identical to the first;
    - a mapping missing a placeholder refused.
  - Covers: AC-4
- [x] **S5**: Write the canonical sources and the Claude mapping, generating today's `skills/` and `agents/` byte
  for byte (R-3, R-6, R-8, R-9)
  - Files (create):
    - `canonical/skills/<id>/SKILL.md` for the 25 portable skills;
    - `canonical/agents/<id>.md` for the 12 agents;
    - `canonical/harnesses/claude-code.json`;
    - `tests/test_canonical.py` (modify).
  - Test first: `tests/test_canonical.py::ClaudeTree` fails while `canonical/` is empty. It checks:
    - every generated file equals the committed `skills/<id>/SKILL.md` and `agents/<id>.md` byte for byte;
    - `skills/` holds exactly those 25 plus `setup`, `using-zouj-ai-sdlc` and `configure`, and `agents/` exactly the
      12;
    - the whole tree validates (`validate(root) == []`);
    - the scopes match spec R-6's table.
  - Covers: AC-2, AC-3, AC-4
- [x] **S6**: Add `scripts/canonical.py` (`--check`, `--write`, `--validate`) and `make canonical`; make drift fail
  `make check` (R-10)
  - Files: `scripts/canonical.py` (create); `Makefile` (modify: a `canonical` target and its help line);
    `tests/test_canonical.py` (modify)
  - Test first: `tests/test_canonical.py::Script` fails. In a temporary copy of the tree:
    - `--check` exits 0 when in sync;
    - it exits 1 naming the file and the procedure ("edit `canonical/`, then run `make canonical`") after a hand edit
      to a generated file, a missing file, or a stray file in `skills/` or `agents/`;
    - `--write` restores the tree and writes nothing outside the generated paths, and a second `--write` writes
      nothing;
    - `--validate` exits 1 on an invalid source.
  - Covers: AC-4, AC-5
- [x] **S7**: Document the canonical layout and pin the compatibility boundaries (R-11)
  - Files (modify):
    - `CONTRIBUTING.md`: every skill and agent edit goes through `canonical/`, then `make canonical`;
    - `CHANGELOG.md`: the Unreleased entries;
    - `docs/architecture.md`: the layout block (`canonical/`, `canonical.py`), Design choices, and the 0035 LOW-5
      Known-gaps line, now closed;
    - `tests/test_canonical.py`.
  - Test first: `tests/test_canonical.py::Boundaries` fails until the docs land. It checks:
    - `CONTRIBUTING.md` names `canonical/` and `make canonical`;
    - no hook or adapter imports `canonical`;
    - `git diff --name-only main` is empty for `core/`, `guards/`, `adapters/`, `hooks/`,
      `tests/fixtures/guard-corpus.json`, `defaults/protected-paths` and `lib/sdlc_engine/resources/`;
    - the `sdlc` command registry is unchanged at 23.
  - Covers: AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Byte identity fails on a detail: quoting, a trailing newline, CRLF, key order, or a value holding `#` or `:` | high | medium | Values read verbatim (not `artifacts.parse`). The S5 test compares bytes and prints the first differing line. The mapping records each order rather than normalizing it. |
| A placeholder replacement changes prose it shouldn't (e.g. `subagent` inside another word, or GitHub's `${{ … }}`) | medium | medium | The conversion replaces whole tokens only; `{{sdlc:` is namespaced; byte identity proves the round trip. |
| S1 reopens 0035's rounds 1–2 (deletion through moved metadata) | low | high | Entry-level facts get the same validation as owner-level ones. The 0035 tamper tests (`LedgerTamper`, `LedgerMetadataTamper`, `LedgerMalformedCli`) keep passing, and S1 adds entry-level tamper cases. |
| A 0.6.0 ledger with owner-level facts is misread | low | medium | S1 tests a 0.6.0-shaped ledger, read as before and moved to the entry on the next write. |
| A rendering bug widens an agent's tools | low | high | Byte identity, plus the R-6 rules (only `implementer` gets `commands: any`; `read-only` never writes) and the S5 scope check. |
| Hand edits to `skills/` or `agents/` during the branch, or from `main`, conflict with the generated tree | medium | low | The drift test names the file. Rebase onto `main` and re-run `make canonical` before review. |
| `make validate` (`claude plugin validate .`) needs the `claude` CLI | low | low | It is installed here. The files it reads are unchanged, so the result can't differ from `main`'s. |
| Mermaid, scope and size checks flag the new docs | low | low | `bin/sdlc validate --all --ci --base main` runs before the commit. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_projections.py::SharedTargets::test_json_and_toml_restore_in_both_orders` | integration | A JSON and a TOML target created for two harnesses, under new directories, LF and CRLF, are restored byte for byte whichever harness unbinds first |
| AC-1 | `tests/test_projections.py::SharedTargets::test_existing_files_keep_their_bytes` | integration | A file that existed before both binds keeps its original bytes after both unbind, in either order |
| AC-1 | `tests/test_projections.py::SharedTargets::test_legacy_owner_level_facts` | unit | A 0.6.0 ledger with owner-level `created_file`/`created_dirs` is read, removed correctly, and moved to the entry on write |
| AC-1 | `tests/test_projections.py::SharedTargets::test_entry_level_tamper_refused` | unit | A non-ancestor `created_dirs` or a non-bool `created_file` at the entry is refused with zero writes and reported `modified` |
| AC-2 | `tests/test_canonical.py::SkillValidation::test_forbidden_tokens_named_with_line` | unit | Each forbidden token is refused with the file, the line, the reason and the procedure, and the allowed look-alikes pass |
| AC-2 | `tests/test_canonical.py::SkillValidation::test_front_matter_and_placeholders` | unit | An unknown key, an id mismatch, an `sdlc-` id, and unknown or malformed placeholders are refused; values are kept verbatim |
| AC-2 | `tests/test_canonical.py::ClaudeTree::test_tree_validates` | integration | All 25 canonical skills (and 12 contracts) pass validation |
| AC-3 | `tests/test_canonical.py::AgentValidation::test_contract_rules` | unit | The schema and consistency rules refuse each invalid contract with the reason and the procedure |
| AC-3 | `tests/test_canonical.py::ClaudeTree::test_scopes_match_spec` | integration | The 12 contracts carry the scopes of spec R-6's table |
| AC-4 | `tests/test_canonical.py::Rendering::test_render_exact` | unit | Placeholders, key order, tools order, CRLF and determinism render exactly |
| AC-4 | `tests/test_canonical.py::ClaudeTree::test_generated_equals_committed` | integration | Every generated skill and agent equals the committed file byte for byte; the directories hold no stray file |
| AC-4 | `tests/test_canonical.py::Script::test_check_write_validate` | integration | `--check` passes in sync, and fails naming the file and the procedure on a hand edit, a missing file or a stray file; `--write` is idempotent |
| AC-5 | `tests/test_canonical.py::Boundaries::test_untouched_and_documented` | integration | Protected paths and `resources/` unchanged; no hook or adapter imports `canonical`; 23 commands; `CONTRIBUTING.md` documents the flow |
| AC-5 | `make check`, `make validate`, `bin/sdlc validate --all --ci --base main` | suite | The whole suite (the 911-decision corpus included), the plugin layout and the approval audit pass |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-18 | S2 (plan time) | Spec Data model says canonical front matter is parsed "the way the engine parses artifacts (`artifacts.parse`)". `canonical.py` reuses `artifacts.FM_RE` to find the block, but reads each value verbatim. | `artifacts.parse` drops a ` #…` suffix as a comment and strips quotes, which would cut `arguments` such as `<need in plain words \| #issue \| alert:<metric>>` and break byte identity (R-9). | plan |
| 2026-12-18 | S1 | Besides `created_file`/`created_dirs`, JSON's `created_parents` and `empty_inner` also move to the entry (`FACTS`), and a TOML table's recorded separator is removed with the table wherever it sits, not only when it is last. | The red run showed both orders still failing on an existing file: the creator's `"mcp": {}` parent stayed when it unbound first, and a blank line stayed before the other table. Both describe the target, as R-1 says of the other two. Left as is: the directories a projection creates are recorded on the target written first, so two harnesses that each own a different file in one new directory leave it behind (not reachable in 0036; S7 names it in the Known gaps). | S1 commit |
| 2026-12-18 | S7 | No 0035 LOW-5 line existed in `docs/architecture.md`'s Known gaps (LOW-5 was recorded only in 0035's review.md), so none was closed there; the CHANGELOG's Changed entry records the fix, and a new "Left open by 0036" entry names S1's remaining directory case and the engine-mechanics wording left in the canonical sources. `Boundaries::test_no_runtime_importer` matches imports, not the word `canonical`, which `shell.py` and `adapters/claude_code.py` use in prose. | The plan assumed a Known-gaps line; the first run of the importer test flagged two comments. | S7 commit |
| 2026-12-18 | S1 (review round 1, INFO) | Approach overstated S1 in two places: `status()` doesn't pass the entry's facts to `state()` (`state()` reads none of them), and each kind's `plan()` reads the facts from its owner, not from the entry first (`_record` merges them onto the entry, so the entry's are kept). Corrected here, not in the Approach text, whose edit would void the plan's approval. | The fresh-context review found the text and the code disagreed; both behaviors are harmless. | — |
| 2026-12-18 | S1 (review round 1, R3-1, R3-2) | `remove()` prunes the entry's `created_parents` and `empty_inner` to what is still above a remaining owner's key (`_prune`); `TomlKind.delete` removes a recorded separator whole only when what precedes it still ends a line, or when it is the last table of a file with no final newline (`_cut`), else leaves one line ending. 0035's `LedgerMetadataTamper::test_toml_delete_postcondition` expected the old loss of the user's newline (`"k = 1"`) and now expects `"k = 1\n"`. | R3-1: a stale parent locked the remaining owner under a different parent (HIGH). R3-2: S1's separator change stripped a user's line ending. Red first: `SharedTargetsRound2` (2373edf). | 8d53fd5 |
| 2026-12-18 | S2–S4 (review round 1, R3-3, R3-7) | Command patterns refuse `(`, `)`, `,`, `"` and control characters, every front-matter value and list item control characters, `arguments` a `"`; rendering re-reads its front matter (keys and tools) and raises `RenderError` on any mismatch. The mapping's `skill.front` and `agent.front` lists now hold the key names, order and value templates (R-8), replacing `agent.model`; `canonical.py` names no Claude key. Still beyond R-8's "nothing else": the mapping's `adapter_skills`, which names the hand-maintained skills a canonical skill may reference. | R3-3: a contract could inject unrestricted `Bash` or front-matter lines. R3-7: the keys were hardcoded. Red first: `Round2` (2373edf). | befee4a |
| 2026-12-18 | S1 (review round 2, N-1, N-6, R3-4) | `TomlKind.delete` hands a leaving owner's separator to the next owner's table when that table follows right after its own recorded separator (`_next_owned`), so the last owner removes exactly what the first bind inserted. `plan()` and `apply()` run `validate_entry` on every recorded entry they will merge into (`_validate_targets`) before planning or writing. A test patches `_cut` to cut a user byte and expects the postcondition to refuse. | N-1: R3-2's `_cut` left a newline in a no-final-newline file with two owners. R3-4: a tampered fact was merged at bind time and crashed after the write. N-6: nothing pinned the postcondition on its own. Red first: `SharedTargetsRound3` (a936130). | this commit |
| 2026-12-18 | S2–S4 (review round 2, N-2 to N-5, R3-8) | Values refuse C1 controls and U+2028/U+2029 as well as C0 controls; a command pattern must match an allow-list (`[A-Za-z0-9 *._/:=@+-]+`, replacing round 2's deny-list); `arguments` refuses `\\` as well as `"`. The render recheck splits the tools entry on every comma, requires each tool to be a mapped capability, the `any` tool or a command of an allow-listed pattern, takes the expected keys from the mapping (not from the rendered lines) and refuses a control character or line break anywhere in the front matter. `_front` fills each template in one `re.sub` pass. A CRLF source is named as such, and a key given twice is refused. | N-2: YAML 1.1 reads U+0085/U+2028/U+2029 as line breaks. N-3: the recheck split only on `, `. N-4: a trailing `\\` left the quoted hint open. N-5: a value holding `{tools}` was filled again, and one holding `{arguments}` could drop its own line unnoticed. R3-8: the wrong reason for CRLF, and duplicate keys kept the last value. Red first: `Round3` (a936130). | this commit |
| 2026-12-18 | S2, S5 (review round 1, R3-5) | The forbidden-token scan matches in any case and across line breaks over the whole text (`\s+` between words, `sub-?agent` without a closing word boundary, `${ARGUMENTS}`, `~/.claude`), reporting the line where a token starts. It also refuses the CLI run with a prompt or an option (`claude "…"`, `claude -p`), and the spec's fixed placeholder vocabulary (R-7) gains `{{sdlc:cli}}` (Claude: `claude`), which `parallel` now uses; its generated file is unchanged. `claude plugin eval` (a maintainer tool, in `learn`) stays allowed and listed under "Left open by 0036". | R3-5: `Subagent`, `claude.md`, `Claude⏎Code` and `${ARGUMENTS}` passed; `parallel` named the Claude CLI. The spec's table can't be edited without voiding its approval, so the new placeholder is recorded here. Red first: `Round3`, `Round3Script` (a936130). | this commit |
| 2026-12-18 | S6 (review round 1, R3-6) | `scripts/canonical.py --check` and `ClaudeTree::test_generated_equals_committed` report every file under `skills/` that is neither generated nor inside an adapter-side skill folder (`setup`, `using-zouj-ai-sdlc`, `configure`), not only a stray `SKILL.md`. | R3-6: `skills/intent/notes.md` and `skills/stray.txt` left `--check` at 0, where R-9 says a stray file is reported. Red first: `Round3Script` (a936130). | this commit |
