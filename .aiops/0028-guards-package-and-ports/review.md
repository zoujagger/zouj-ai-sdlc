---
id: 0028
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 3ec92c4824d464cee3835d03a4314d6e32beb477
score: 90/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-13
---

# Review: Split guards.py into a package and define the port contracts (0.4.4) (round 1 of 2)

<!-- State 5 PRE-REVIEW, round 1 of 2 (spec R-8). The three personas reviewed 3ec92c4 (S1-S4) in fresh contexts
     against v0.4.3 (c1df8b6). Each gave PASS on its own (verifier 93, code-reviewer 90, security-reviewer 95), but
     their findings include test and generator issues, not only docs, so under R-8 one bounded step (S5) answers them
     and round 2 follows. -->

## Summary
**No decision drift and no fail-open path.** The security reviewer compared `check_bash` and `check_edit` of v0.4.3
and HEAD on 3,276 commands and 211 edits (every string of `tests/test_guards.py` and the corpus) in a gated and a plain
scratch repo: 6,974 decisions, zero differences in status, rule id or message. All 834 global lookups of the package's
functions resolve to the same objects as in v0.4.3, and the shared state (`_DEADLINE`, `_SUBSTITUTED`, `_PATH_DIRS`,
`WatchdogExpired`) is one object each. The code-reviewer reran both scripts on v0.4.3's file and got the package and
both fixtures byte for byte; the verifier's independent substring check found each of the 265 statements once.
`make check`: 938 tests OK. What round 1 asks for is in the tests' robustness, the generator's comments and seeding,
and docs that say more than the evidence: CHANGES_REQUESTED, answered by S5.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met (gap in `test_layout`, R1-1) | `tests/test_guards_package.py:47` `test_layout`, `:52` `test_facade`, `:88` `test_layers`; `__init__.py` keeps v0.4.3's `__all__` |
| AC-2 | ✅ met | `test_verbatim`, `test_names_resolve`; 265 statements (the `GLOB_STAR, GLOB_ANY` tuple, logged at S1); fixtures regenerated identically by two reviewers |
| AC-3 | ⚠️ met, docs over-claim (R1-4) | `make check` 938 OK; the three corpus tests pass, but the 911-call corpus holds only the `core/rules` guards, so it says nothing about `guards.check_bash`/`check_edit`; the gate guard is covered by `test_guards.py`, AC-2's hashes and the reviewers' 6,974-decision comparison |
| AC-4 | ✅ met ((b) near the margin) | `tests/test_core.py` `Contracts.test_conformance`, `test_hook_path_imports`; the verifier's interleaved (b) `cli` medians: +1.0 and +2.1 ms, within noise of +2 ms |
| AC-5 | ✅ met | `tests/test_cli.py` `Docs.test_docs_describe_0028`, `test_changelog_has_the_release`; `tests/test_shell_hooks.py` `test_version_matches_changelog` |

## Security
No HIGH or MEDIUM from the security reviewer. Spec flags: a move that changes a decision, mitigated (hashes, lookups,
6,974 decisions); a patch that no longer reaches its target, mitigated today, fragile later (R1-2); the watchdog and
module state, mitigated (one object each, `WATCHDOG_SECONDS` read only in `bounds`); no data leak. `core/contracts.py`
is imported only by tests; `scripts/*.py` run from no hook or Makefile target.

## Findings
- **[MEDIUM] R1-1** `tests/test_guards_package.py:47`: plan S2 says `test_layout` checks the package against
  `tests/fixtures/guards-layout.json`; it checks only the file names, and the omission isn't logged
  (code-reviewer, verifier).
- **[MEDIUM] R1-2** `tests/test_guards.py:13-35` `patch_guards` takes its modules from the frozen v0.4.3 `uses` and the
  layout fixture. If a later change looks up `_find_hits_aiops`, `tokenize` or `_protected_files_under` in another
  module, the negative patches (`side_effect=AssertionError`, `return_value=None`, `Stub()`: 6 of 14 sites) pass
  without exercising anything (all three).
- **[LOW] R1-3** `scripts/guards-split.py:102-104` carries only the comments above a definition, so three v0.4.3
  comment lines were dropped: TAR_ABSOLUTE_RE's continuation comment and the `# ---- Edit / Write / MultiEdit` and
  `# ---- Bash` headers. The seeding regexes match by substring: `lock_procedure` ("proc") went to `paths.py`,
  `_strip_prefix`, `_prefix_dir` and `PREFIXES` ("ref" in "prefix") to `git_ops.py`; not among the 39 logged
  (code-reviewer).
- **[LOW] R1-4** Docs: CHANGELOG `[0.4.4]` cites the 911-call corpus as proof for the gate guard, which it never
  reaches, and says the tests changed "only their patch targets" (four source-reading tests, 13 imports and the 0027
  pins changed too, all logged); `lib/sdlc_engine/shell.py:1` and `defaults/toolchain-paths:3` still name
  `guards.py` (all three).
- **[LOW] R1-5** `tests/test_guards_package.py:90-92` `test_layers` reads only `from .<layer> import`: `from ..guards.bash
  import x`, `from .. import guards` or `import sdlc_engine.guards.bash` in a lower module would pass (code-reviewer).
- **[LOW] R1-6** `test_verbatim` pins every definition to v0.4.3's hash with no stated way forward for the next intent
  that edits a guard (code-reviewer).
- **[LOW] R1-7** The facade holds a copy of the scalar `WATCHDOG_SECONDS`: `guards.WATCHDOG_SECONDS = x`, which set the
  timer on v0.4.3, now changes only `cli.py`'s backstop reading. Nothing rebinds it in production (code-reviewer).
- Not a finding: `tests/protected_oracle.py`'s DeprecationWarning on Python 3.14 (also on main, Known gaps).

## Plan conformance
S1 to S4 match the diff; the 11 Deviation-log rows cover the test changes beyond R-4. Unlogged: R1-1.

## Test-first evidence
Red before green for each step: S1's package tests (0ded1c3) turned green by S2 (f9b41ae); S3 9735c53 → 94137a4; S4
8248218 → 3ec92c4, each green body with `Red:` and `Green:` lines.

## Score
90/100 (verifier 93, code-reviewer 90, security-reviewer 95; the lowest stands).

## Fixes requested (one bounded step, S5, then round 2)
1. R1-1, R1-2, R1-5: `patch_guards` derives its modules from the live package's sources; `test_layout` checks the
   map against `guards-layout.json`; `test_layers` refuses every import of the package from inside it but the
   lower-layer `from .<layer>` form.
2. R1-3: the generator carries the comment lines after a definition and the section headers; the seeding regexes
   match whole name parts; the package and the layout are regenerated and the moves re-logged.
3. R1-4, R1-6, R1-7: the CHANGELOG says what covers the gate guard and which tests changed; `shell.py`'s docstring and
   `defaults/toolchain-paths`' comment name `guards/`; `test_verbatim`'s docstring says how a later intent updates a
   hash; the facade's docstring says a module-level value is set on its defining module.
