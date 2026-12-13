---
id: 0028
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: ca5035bb682b654c756a4fa852f46f89b78a20db
score: 89/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-13
---

# Review: Split guards.py into a package and define the port contracts (0.4.4) (final, after S6)

<!-- Spec R-8: two rounds, then zoujagger's decision of 2026-12-13 (round 2 below): one bounded step, S6, re-checked
     by the verifier with `make check` and the regeneration only. No round 3. -->

## Summary
**PASS.** S6 (ca5035b) answers round 2's R2-1 to R2-3 and names R2-5 in Known gaps ("Left open by 0028"); R2-4 is in
the Deviation log. The verifier's re-check at ca5035b, all three CONFIRMED:
1. `make check`: 941 tests OK (the 911-call corpus replays included).
2. `scripts/guards-split.py` on v0.4.3's `guards.py` reproduces `lib/sdlc_engine/guards/` and
   `tests/fixtures/guards-layout.json` byte for byte, and `scripts/guards-names.py` reproduces
   `tests/fixtures/guards-v0.4.3.json`.
3. S6's diff under `lib/sdlc_engine/guards/` touches comment lines and the facade's docstring only; the comments of
   `WRAPPER_WORDS` (`commands.py:127`), `GIT_CONFIG_VARS_RE` (`git_ops.py:42`) and `UNINSTALL_RE`
   (`human_only.py:224`) precede their definitions word for word, as in v0.4.3.

No reviewer found a decision drift in either round: 6,974 decisions at round 1 and 10,158 at round 2 equal to v0.4.3,
and S5's and S6's regenerations keep every definition's hash and the facade's objects.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards_package.py` `test_layout`, `test_facade`, `test_layers` |
| AC-2 | ✅ met | `test_verbatim`, `test_names_resolve`, `test_comments_in_place` (S6); byte-identical regeneration |
| AC-3 | ✅ met | `make check` 941 OK; the corpus tests; the reviews' decision comparisons |
| AC-4 | ✅ met | `tests/test_core.py` `Contracts.test_conformance`, `test_hook_path_imports`; (b) `cli` +1.0 to +1.7 ms (S4), median +1.2 ms (round 2) |
| AC-5 | ✅ met | `tests/test_cli.py` `Docs.test_docs_describe_0028`, `test_changelog_has_the_release` (S5's and S6's pins); `tests/test_shell_hooks.py` `test_version_matches_changelog` |

## Security
No finding above LOW from the security reviewer in either round. Shared state (`_DEADLINE`, `_SUBSTITUTED`,
`_PATH_DIRS`, `WatchdogExpired`, `WATCHDOG_SECONDS`) is one object each, in `bounds`; nothing on a hook path imports
`core/contracts.py`, `typing` or `scripts/`; the negative patches reach every caller (round 2's two mutations caught).
S6 changes comments only.

## Plan conformance
S1 to S6 match the diff; the 16 Deviation-log rows cover every change beyond the Steps' text, R2-4's two misstatements
in S5 included. S6 was added and signed after round 2, as zoujagger decided.

## Test-first evidence
S6: red 95345b5 (`test_comments_in_place` on the three misplaced comments, the CHANGELOG pin), green ca5035b. S5: red
98ae1ee, green 3afd33e. S1 to S4: see round 1 below.

## Score
89/100: round 2's lowest (code-reviewer), whose one finding above LOW, R2-1, S6 answered.

## Follow-ups (for a later intent, named in Known gaps)
- R2-5: `patch_guards`' cost per call, `test_patch_targets`' fixed list, a recursive function's own call.
- Spec R-4 and AC-3 say the 911-call corpus covers the gate guard; it covers the `core/rules` guards. `spec.md` stays
  as approved by zoujagger's decision; the CHANGELOG says what covers each.

---

# Round 2 (3afd33e): CHANGES_REQUESTED, 89/100, answered by S6

<!-- State 5 PRE-REVIEW, round 2 of 2 (spec R-8). The three personas reviewed 3afd33e (S1-S5) in fresh contexts against
     v0.4.3 (c1df8b6) and round 1's 3ec92c4: verifier PASS 96, security-reviewer PASS 96, code-reviewer
     CHANGES_REQUESTED 89. The one issue beyond wording was introduced by S5 itself (R2-1, comments only); zoujagger
     chose a bounded S6 for it on 2026-12-13, with the other items narrowed in the docs or named for a later intent.
     No round 3: after S6 the verifier reruns `make check` and the byte-identical regeneration only. -->

### Summary
**No decision drift and no regression in what the guard decides.** The security reviewer compared `check_bash` and
`check_edit` of v0.4.3 and 3afd33e on 3,386 inputs in three scratch repos (gated in state 1, gated in state 4, plain):
10,158 decisions, zero differences; two mutations of the package (a `tokenize` before the size cap, a new caller of
`_find_hits_aiops`) were caught by the negative patches, so R1-2 holds. The package regenerates byte for byte from
v0.4.3's file (all three reviewers), every v0.4.3 statement and comment line is in it once, and 1,498 to 1,609 global
lookups resolve to the same objects as the facade. `make check`: 940 tests OK. R1-1 to R1-7 are answered. What remains:
S5's comment rule put three v0.4.3 comments above the wrong definition (R2-1, MEDIUM, introduced by S5), and wording.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards_package.py` `test_layout` (the map against `guards-layout.json`), `test_facade`, `test_layers` (`layer_problems`, nine planted spellings) |
| AC-2 | ✅ met | `test_verbatim`, `test_names_resolve`; byte-identical regeneration; the verifier's independent check (265 statements once each) |
| AC-3 | ✅ met | `make check` 940 OK with `Parity.test_corpus_matches`, `Adapter.test_corpus_through_the_adapter`, `BashRule.test_corpus_through_the_rule`; 10,158 gate-guard decisions equal to v0.4.3 |
| AC-4 | ✅ met | `tests/test_core.py` `Contracts.test_conformance`, `test_hook_path_imports`; the verifier's five interleaved pairs: (a) about 0, (b) median +1.2 ms |
| AC-5 | ✅ met | `tests/test_cli.py` `Docs.test_docs_describe_0028`, `test_changelog_has_the_release` (with S5's R1-4 pin), `tests/test_shell_hooks.py` `test_version_matches_changelog` |

### Security
No finding above LOW from the security reviewer. Shared state is one object each in `bounds`; nothing on a hook path
imports `core/contracts.py`, `typing` or `scripts/`; `defaults/toolchain-paths` changed in a comment line only.

### Findings
- **[MEDIUM] R2-1, class (b), introduced by S5** `scripts/guards-split.py:103-112`: a comment that follows a definition
  with no blank line travels with it, but in v0.4.3's stacked constants such a comment heads the next one. Three now
  sit above the wrong definition: `WRAPPER_WORDS`'s ("Commands that run their arguments…") above `HUMAN_WORD_RE`
  (`human_only.py:21`), `GIT_CONFIG_VARS_RE`'s ("Variables that hand git settings…") above `UNINSTALL_RE`
  (`human_only.py:226`), and `UNINSTALL_RE`'s ("a real uninstall is human-only…") above `RELOCATE_RE`
  (`commands.py:534`). Only TAR_ABSOLUTE_RE's, followed by a blank line, continues the definition above it. No code,
  hash or decision changes; a maintainer could trust the wrong comment (code-reviewer; confirmed against v0.4.3).
- **[LOW] R2-2, class (d)** CHANGELOG `[0.4.4]`: "6,974 decisions" is round 1's figure, before S5 moved 16 names; and
  "changed in three ways" leaves out the 13 function-level imports S2 removed (all three).
- **[LOW] R2-3, class (d)** "whole name parts" (plan S5, the test's docstring) overstates the seeding regex, which
  anchors a concern word at the start of a part (`ref` still matches `refspec`; every such seed is sensible); the
  generator's docstring still says comments travel "just above"; the facade's docstring says a value is set "on the
  module that defines it", where a name several modules import is patched in each, and `cli.py` reads
  `guards.WATCHDOG_SECONDS` from the facade (code-reviewer).
- **[LOW] R2-4, class (d)** plan S5 says "14 patched names" (12 names at 14 call sites; the Deviation row says 12), and
  "`test_layout` fails on the moved names" as S5's red, which didn't run red at 98ae1ee (the commit's `Red:` line is
  right) (verifier, security-reviewer).
- **[LOW] R2-5, class (b), for a later intent** `tests/test_guards.py` `guard_lookups` re-reads the package on every
  call (about 0.2 s, several seconds of `make check`); `test_patch_targets` checks a fixed tuple of the 12 names, and a
  recursive function's own call isn't counted as a lookup of its name (`_git_bounded` is covered today by other
  callers in `git_ops`); `tests/` stays on `sys.path` after the test (code-reviewer, security-reviewer).

### Plan conformance
S5 matches the diff; its moves are re-logged. Not logged: R2-1's three moved comments.

### Test-first evidence
S5's red commit 98ae1ee failed `test_patch_targets` (ImportError), `test_generator_seeds_by_name_part` and the
CHANGELOG pin; green 3afd33e. `test_layers`' red run was not shown (logged; the planted lines are the proof).

### Score
89/100 (verifier 96, security-reviewer 96, code-reviewer 89; the lowest stands).

### Decision (zoujagger, 2026-12-13): one bounded step, S6, then no round 3
1. R2-1: the generator attaches comment lines to the definition above only when a blank line (or the file's end)
   follows them; the package is regenerated; a test checks that each v0.4.3 comment line has the same next statement
   (or, for a continuation, the same previous one) in the package as in v0.4.3.
2. R2-2, R2-3: the CHANGELOG names both comparisons and the fourth test change; the docstrings of the generator, the
   test and the facade say what the code does. R2-4 is recorded here and in the Deviation log (the Steps keep their
   approved text).
3. R2-5 is named for a later intent in Known gaps.
4. After S6 the verifier reruns `make check` and the byte-identical regeneration; no round 3.

---
# Round 1 (3ec92c4): CHANGES_REQUESTED, 90/100, answered by S5

<!-- State 5 PRE-REVIEW, round 1 of 2 (spec R-8). The three personas reviewed 3ec92c4 (S1-S4) in fresh contexts
     against v0.4.3 (c1df8b6). Each gave PASS on its own (verifier 93, code-reviewer 90, security-reviewer 95), but
     their findings include test and generator issues, not only docs, so under R-8 one bounded step (S5) answers them
     and round 2 follows. -->

### Summary
**No decision drift and no fail-open path.** The security reviewer compared `check_bash` and `check_edit` of v0.4.3
and HEAD on 3,276 commands and 211 edits (every string of `tests/test_guards.py` and the corpus) in a gated and a plain
scratch repo: 6,974 decisions, zero differences in status, rule id or message. All 834 global lookups of the package's
functions resolve to the same objects as in v0.4.3, and the shared state (`_DEADLINE`, `_SUBSTITUTED`, `_PATH_DIRS`,
`WatchdogExpired`) is one object each. The code-reviewer reran both scripts on v0.4.3's file and got the package and
both fixtures byte for byte; the verifier's independent substring check found each of the 265 statements once.
`make check`: 938 tests OK. What round 1 asks for is in the tests' robustness, the generator's comments and seeding,
and docs that say more than the evidence: CHANGES_REQUESTED, answered by S5.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met (gap in `test_layout`, R1-1) | `tests/test_guards_package.py:47` `test_layout`, `:52` `test_facade`, `:88` `test_layers`; `__init__.py` keeps v0.4.3's `__all__` |
| AC-2 | ✅ met | `test_verbatim`, `test_names_resolve`; 265 statements (the `GLOB_STAR, GLOB_ANY` tuple, logged at S1); fixtures regenerated identically by two reviewers |
| AC-3 | ⚠️ met, docs over-claim (R1-4) | `make check` 938 OK; the three corpus tests pass, but the 911-call corpus holds only the `core/rules` guards, so it says nothing about `guards.check_bash`/`check_edit`; the gate guard is covered by `test_guards.py`, AC-2's hashes and the reviewers' 6,974-decision comparison |
| AC-4 | ✅ met ((b) near the margin) | `tests/test_core.py` `Contracts.test_conformance`, `test_hook_path_imports`; the verifier's interleaved (b) `cli` medians: +1.0 and +2.1 ms, within noise of +2 ms |
| AC-5 | ✅ met | `tests/test_cli.py` `Docs.test_docs_describe_0028`, `test_changelog_has_the_release`; `tests/test_shell_hooks.py` `test_version_matches_changelog` |

### Security
No HIGH or MEDIUM from the security reviewer. Spec flags: a move that changes a decision, mitigated (hashes, lookups,
6,974 decisions); a patch that no longer reaches its target, mitigated today, fragile later (R1-2); the watchdog and
module state, mitigated (one object each, `WATCHDOG_SECONDS` read only in `bounds`); no data leak. `core/contracts.py`
is imported only by tests; `scripts/*.py` run from no hook or Makefile target.

### Findings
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

### Plan conformance
S1 to S4 match the diff; the 11 Deviation-log rows cover the test changes beyond R-4. Unlogged: R1-1.

### Test-first evidence
Red before green for each step: S1's package tests (0ded1c3) turned green by S2 (f9b41ae); S3 9735c53 → 94137a4; S4
8248218 → 3ec92c4, each green body with `Red:` and `Green:` lines.

### Score
90/100 (verifier 93, code-reviewer 90, security-reviewer 95; the lowest stands).

### Fixes requested (one bounded step, S5, then round 2)
1. R1-1, R1-2, R1-5: `patch_guards` derives its modules from the live package's sources; `test_layout` checks the
   map against `guards-layout.json`; `test_layers` refuses every import of the package from inside it but the
   lower-layer `from .<layer>` form.
2. R1-3: the generator carries the comment lines after a definition and the section headers; the seeding regexes
   match whole name parts; the package and the layout are regenerated and the moves re-logged.
3. R1-4, R1-6, R1-7: the CHANGELOG says what covers the gate guard and which tests changed; `shell.py`'s docstring and
   `defaults/toolchain-paths`' comment name `guards/`; `test_verbatim`'s docstring says how a later intent updates a
   hash; the facade's docstring says a module-level value is set on its defining module.
