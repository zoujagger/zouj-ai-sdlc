---
id: 0051
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: e483353970025b7aac9e50150781b917ceedb33f
score: 86/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-28
---

# Review: One source for the engine's assets and version

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. -->

## Summary
F1 of ADR 0010: `lib/sdlc_engine/resources/` is the one asset source, `pyproject.toml` the one version, the root
plugin tree is generated (`scripts/plugin-tree.py`, `make plugin`, drift-checked in `make check`), and the root
`defaults/`, `schemas/` and `canonical/` are gone. All five ACs are met on the routes that run locally, and security
found nothing above a note (the branch closes the `CLAUDE_PLUGIN_ROOT` asset override). The verdict is
CHANGES_REQUESTED for one BLOCKER: a docs test that compares against `main` fails on `main` once this merges.
The installed-wheel routes (AC-3, AC-4, S12 checks 1, 5c, 6) are proven only by CI, which hasn't run on the branch.

### Fixes required
1. **[BLOCKER]** `tests/test_docs.py:231` `Layout0051.test_adr_0009_backlink_only` compares ADR 0009 minus the
   backlink with `main`'s copy; after the merge `main`'s copy has the backlink and the test fails on `main` and every
   later PR → compare against the ADR as it was before 0051 (a fixed commit or blob hash).
2. **[MAJOR]** `tests/test_plugin_tree.py:598-609` `Ownership.test_protection_lists_unchanged` compares with `main`:
   after the merge it proves nothing, and it fails on any later branch that edits those lists → pin to the pre-0051
   commit or blob hashes.
3. **[MAJOR]** `pr.md` with every S12 check's result (written with this review; the CI rows stay open until the
   `check` job is green).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_plugin_tree.py`: `Script::test_source_change_propagates` (:170), `Inventory::test_every_root_file_has_one_source` (:46), `NoRootCopies::test_nothing_reads_root_copies` (:538, control `test_scan_sees_each_form` :542), `::test_root_copies_removed` (:565); `plugin-tree.py --check`: 102 files in sync |
| AC-2 | ✅ met | `Script::test_hand_edit_named` (:142), `test_missing_and_mode`, `test_strays_never_deleted`, `test_deterministic`, `test_no_write_through_symlink`, `Version::test_version_drift` (:386), `Checkout::test_committed_tree_in_sync` (:484, in `make check`); verifier's manual drift on a `git archive HEAD` copy |
| AC-3 | ✅ met (wheel route: CI) | `tests/test_version.py` `Routes::test_checkout`, `test_plugin_route`, `test_installed_distribution`, `test_foreign_distribution_ignored`, `test_unreadable_is_one_line`, `Imports::test_hooks_never_import_metadata`; `bin/sdlc --version` 0.7.4; `PackageBuild::test_installed_console_script_prints_the_version` runs in CI only |
| AC-4 | ✅ met (installed route: CI) | `tests/test_assets.py` `PluginRootOverride::test_cli_assets_ignore_plugin_root` (:160, 10 commands), `::test_guards_ignore_plugin_root` (:200, 14 cases, each asserting the package's status), `Api::test_no_plugin_root_parameter` |
| AC-5 | ✅ met | corpus unchanged (`git diff main -- tests/fixtures/` empty; `test_core_parity`, `test_conformance` pass); `ProtectionIdentity` checkout, plugin and wheel routes (`tests/test_assets.py:305-364`); `Ownership`; `test_docs.Layout0051`; generated tree byte-equal to `main`'s; `claude plugin validate .` identical to `main`'s; S12 checks 4, 7, 8 run by the human (pr.md) |

## Security
None found. Notes, no exploit path (security-reviewer, 24/25):
- `machine.py:28`, `adapters/claude_code.py:34`: the checkout marker follows a symlink where the spec says "a
  regular file"; a planted marker only widens G-TOOL-01 and makes G-GATE-07 fail closed. Fix for consistency:
  `stat.S_ISREG(os.lstat(p).st_mode)`.
- Wheel route: G-TOOL-01 doesn't cover `site-packages/sdlc_engine/*.py` (as on `main`); F2 protects the engine
  directory.
- `version.py` 3.9/3.10 line parser can be fooled only by a write to the engine's own `pyproject.toml`; `VERSION_RE`
  keeps quotes, spaces and newlines out of `ZOUJ_SDLC_REF`.
All seven spec flags are mitigated (G-TOOL-01 marker, `CLAUDE_PLUGIN_ROOT` for protection only, G-GATE-07 reference
bytes, asset override closed, lists and CODEOWNERS unchanged in effect, committed tree drift-checked with the
required-status residual the human closes, version fallback bounded, the four new wheel files inert).

## Plan conformance
S1-S12 done; each departure is in the Deviation log with its reason (extra test cases, the S5 copies the human made
after G-GATE-07 refused the agent's `cp` into `lib/sdlc_engine/` — an F2 follow-up —, the narrowed CODEOWNERS test,
the extra doc edits). No out-of-scope change; boundary allowlist entries are the ones S3 and S5 name. S12 was ticked
before its `pr.md` existed (fix 3). Minor: `version.py:90` (`importlib.metadata.distributions(name=…)`) is untested
on Python 3.9/3.10 (CI runs 3.12).

## Test-first evidence
Every code step (S1-S9, S11) has `Red:` and `Green:` lines naming the failing test and how it failed (S4's checkout
route blocked by G-TOOL-01, S8's scan with 42 hits, S11 4/4). Test and code land in one commit per step, so the order
rests on the commit text. S10's test commit (34a4852) follows the human's CODEOWNERS commit (c12c270); its red is in
the commit body only. S12 is verification.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-5's recorded evidence incomplete until pr.md |
| Security | 25 | 24 | marker follows a symlink (note) |
| Test quality & test-first | 20 | 14 | two tests depend on `main` (BLOCKER, MAJOR); otherwise strong tests with control cases |
| Plan conformance | 10 | 8 | S12 ticked without pr.md |
| Maintainability | 5 | 4 | the `main`-dependent tests |
| **Total** | 100 | 86 | CHANGES_REQUESTED: one BLOCKER |
