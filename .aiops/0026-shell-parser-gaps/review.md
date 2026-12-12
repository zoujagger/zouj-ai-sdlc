---
id: 0026
verdict: PASS
commit: 02e9c4192a16917276b93560c996dfb9727096ed
score: 92/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-12
---

# Review: Close the shell-parser gaps carried from the 0006 draft (round 20)

<!-- State 5 PRE-REVIEW, round 20 (02e9c41: S44 on top of S1-S43). Written from the reports of three fresh-context
     reviewer personas that did not write the code (verifier, code-reviewer, security-reviewer), each given only the
     intent folder and main, and judged by plan S44's "Rule for round 20" and its stopping rule. All three recorded
     PASS. Decisions are each revision's own `engine.sh pre-bash` and guard-bash through `tests/helpers.py` RepoCase, or
     its in-process `guards.check_bash`, from `git archive` copies of HEAD, 1860e36, 6e80aa5, e46a913 and main, with a
     fake HOME. The three were cut off by the usage limit and resumed. Each saw one probe refused by the session's
     permission system and didn't retry it. Rounds 19 to 1 are kept below. -->

## Summary
S44 closes round 19's two regressions. The quote marker tracks quotes as shlex does, so the `$(…)` code mode is gone.
Whenever a mark applies, the plain pre-S43 reading follows after a `RESET`, so the decision is the union of both. All
three reviewers checked the union structurally:
- `_mark_escapes(cmd, quoted_ops=False)` is 6e80aa5's text, byte for byte.
- `RESET` resets only cwd, dirstack, assignments and links.
- The state kept across readings (`written`, `opaque`, `refs_moved`, `exported_git`, `made`, …) only adds refusals.
- `_check_command`'s only allow is its last line.
- Every bound blocks.

The evidence:
- **Probes:** about 140 targeted probes across the revisions, and a 12,000-command differential fuzz (security-
  reviewer). None found a command that main, 6e80aa5 or e46a913 refuse and HEAD allows.
- **Round 19:** R19-1 and R19-2 are refused with their controls' rules, and R18-1 stays fixed.
- **Trade-offs:** the four the CHANGELOG names are refused again, as at 6e80aa5.
- **Checks:** `make check` at 02e9c41: 921 tests OK (613.0 s). `sdlc validate` and `make validate` pass.
- **Test-first:** strict. da99642 is red (54 failures, re-run), then 02e9c41.

Every AC is met as written. No docs claim fails.

**PASS**, 92/100.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written; R19-1, R19-2 and R18-1 refused with their controls' rules | `tests/test_guards.py` `Plumbing` :4841, `HumanOnlyEveryRepo.test_round19_fixes` :2087, `test_round18_fixes` :2024, `TokenizerRound18` :3457 |
| AC-2 | ✅ met | `HeadMoves` :3832, `HeadMovesRefs` :4597 |
| AC-3 | ✅ met (guard-bash's own lexer; dumps after `"$(…)"` refused) | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4713 |
| AC-5 | ✅ met (`echo "$(echo ")")"; sdlc close 0001` is G-GATE-07 in both repos) | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

## Security
Score 24/25 (security-reviewer), 23/25 (code-reviewer). No regression, no CRITICAL or HIGH.

LOW (none returns the intent):
- **F-1 (code-reviewer): the extra reading also spends the shared 5 s deadline.** The CHANGELOG names only the 1 MiB
  budget. A 2,000-segment `echo ";" > out.txt && …` (44 KB) is G-FAIL-03 at HEAD in the initialized repo, allowed at
  6e80aa5. It fails closed.
- **F-2 (code-reviewer): `_restore_quoted_ops` rewrites literal U+E000–U+E006 in a command as operator characters.**
  The result is always inside one word and no decision changes; S43.
- **F-3 (code-reviewer): the first reading's block wins, so a rule id can differ from 6e80aa5's.** `tar -xf x.tar '>'
  -C ~/bin` is now G-TOOL-04, not G-FILE-06; it is still refused.
- **Plan wording (verifier, security-reviewer):** round 18's Known-gaps entry keeps "S43 leaves that word's text
  unchanged", where S44's plan said to drop it, and adds S44's clause. Both parts hold. The line runs past the wrap
  width.

INFO:
- **The code mode's removal (security-reviewer).** `true && "$( '<' ` )" \; cp in.txt ~/bin/tool` was G-TOOL-04 at
  1860e36 and is allowed at HEAD, as on main and at 6e80aa5. The old refusal came from the code mode misreading the
  backtick; bash runs nothing (a syntax error, and `\;` is an argument).

Not new (named, on main): writes inside a double-quoted `$(…)` (round 18's Known gaps), `watch '…'` (R11-2).

Spec flags: "no decision laxer than main or an earlier round" **held**.

## Plan conformance
S1-S44 are ticked with Deviation-log rows (69). S44 matches its Steps. `guards.py` is unchanged, as the plan allowed.
Both deviations are logged: the CHANGELOG trade-offs pinned after the red commit, and `test_cd_chain_is_bounded`
halved under the shared budget.

## Test-first evidence
S44: da99642 (tests only) then 02e9c41, after the approval 8b83a77. The verifier re-ran the red commit: 54 failures
(`test_round19_fixes` 36, `test_round18_fixes` 12, `TokenizerRound18` 4, the docs tests 2). Green: `make check` at
02e9c41 has 921 tests OK.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met; R19-1 and R19-2 closed; no laxer form found |
| Security | 25 | 23 | The union holds structurally, by probe and by fuzz; F-1 to F-3 LOW |
| Test quality & test-first | 20 | 18 | Strict red then green, re-run; one bound test halved (logged) |
| Plan conformance | 10 | 9 | As planned; both deviations logged; the Known-gaps wording varies from the plan |
| Maintainability | 5 | 4 | A small change; a command holding a quoted operator costs two readings |
| **Total** | 100 | **92** | **PASS** |

## Follow-ups (not blocking, for 0027)
- F-1: name the shared 5 s deadline beside the 1 MiB budget in the CHANGELOG.
- F-2: a docstring note on private-use characters.
- F-3: pin rule ids for more of the doubled-reading forms.
- Read the commands of a double-quoted `$(…)` (round 18's Known gaps).

# Round 19 (1860e36): CHANGES_REQUESTED, 62/100, answered by S44

### Summary
S43 fixes what it was asked to: `echo '>' > ~/bin/tool` and the gated quoted forms get the unquoted form's rule, a lone
quoted `<` is a word, and the double-quoted `$(…)` deviation is accurate. `make check` at 1860e36: 917 tests OK (571.7
s); test-first is strict (b989bce red, 43 failures re-run, then 1860e36).

But S43 replaced the tokenizer's reading instead of adding one, and two regressions follow, both laxer than main and
than 6e80aa5, not named, and outside the stopping rule:
- **R19-1 (HIGH, all three):** `_mark_escapes`'s code mode inside `"$(…)"` doesn't track nested quotes and ends at the
  first `)`, so after `"$(echo ")")"` its double-quote state is out of step with bash's and every later `;`, `&&`, `>`,
  `|` is marked as a word: `echo "$(echo ")")"; echo x > ~/bin/tool`, `git commit -m "$(printf "fix: smile :)")" &&
  echo x > ~/bin/tool`, `… ; rm -rf .aiops/0001-csv-export` pass at HEAD in both repos.
- **R19-2 (HIGH, code-reviewer):** a lone quoted operator word now arrives as `\>`/`\;` in the words `eval`, `watch` and
  `parallel` join and read again, where bash hands them a bare operator: `eval true ';' echo x '>' ~/bin/tool` and
  `watch -n1 true ';' …` (refused on main), `eval echo x '>' ~/bin/tool`, `parallel echo x '>' ~/bin/tool ::: a`
  (refused at 6e80aa5) pass at HEAD.

The docs' new claims (the "Static shell parsing" row, the CHANGELOG bullet) don't hold for these shapes.

**CHANGES_REQUESTED**, 62/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ❌ the tests pass, but redirects, deletes and plumbing after a nested `")"` or in an `eval` join aren't judged (R19-1, R19-2, regressions) | `tests/test_guards.py` `Plumbing` :4744, `test_blocked_state_4` :4761, `test_round18_fixes` :2018 |
| AC-2 | ✅ met (a git command after R19-1's prefix isn't segmented: not probed) | `HeadMoves` :3735, `HeadMovesRefs` :4500 |
| AC-3 | ✅ met (guard-bash's own lexer) | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ⚠️ the tests pass; R19-1 skips the folded targets too | `CaseFolding` :4616 |
| AC-5 | ✅ met (`echo "$(echo ")")"; sdlc close 0001` is G-GATE-07) | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 14/25 (security-reviewer), 10/25 (code-reviewer).

HIGH:
- **R19-1 (all three), `lib/sdlc_engine/shell.py:365-383` (`_mark_escapes`, the code mode), `:415`; a regression
  (6e80aa5, e46a913 and main refuse each form with G-TOOL-04, G-ART-05 or G-ART-08):** the rows above, also `echo "$(echo
  "x" ")")" > ~/bin/tool`, `x="$(printf "%s)" a)"; echo x > ~/bin/tool`, `… ; cp in.txt ~/bin/tool`, `… ; git checkout
  other -- .aiops/config.json`, `… ; exec 3< ~/bin/tool ; echo x > /dev/fd/3` (G-FAIL-05 at 6e80aa5). bash runs each
  write (checked in scratch). Still refused: the human-only text checks (G-GATE-07), the secret scan (G-SEC-03), the dump
  scan (G-ENV-03), force-push (G-BASH-03).
- **R19-2 (code-reviewer), `shell.py:420-427` (`_restore_quoted_ops`) with `guards.py:613-614` (`_nested_command` joins
  `eval`'s words) and `:642`, `:650` (`watch`, `parallel`); a regression:** the rows above, and `eval echo x '>'
  /proc/self/cwd/x` (G-FAIL-05 at 6e80aa5), `eval 'echo x' '>' .aiops/config.json` (G-ART-05 at 6e80aa5).

LOW:
- The plan's "the second reading (`RESET`) behaves the same" has no test (verifier); its `>` is marked after a comment
  with an apostrophe, the first reading keeps it.
- Allowed at HEAD, refused before, and correct in bash: `trap 'echo x' '>' ~/bin/tool`, `bash -c 'echo x' '>' …`, `echo
  x \| tee ~/bin/tool` (old false blocks).

Spec flags: "no decision laxer than main or an earlier round" **not held** (R19-1, R19-2).

### Plan conformance
S1-S43 are ticked with Deviation-log rows (67). S43's files match; its `$(…)` deviation is accurate; `guards.py` was
left unchanged though `_nested_command`'s joins needed a change (R19-2), which the plan anticipated.

### Test-first evidence
S43: b989bce (tests only, 43 failures re-run by the verifier) then 1860e36, after the approval 4153f11. No test covered
a `"$(…)"` with nested quotes followed by a real operator, or an `eval`/`watch`/`parallel` join.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 28 | AC-1 not held: R19-1, R19-2 |
| Security | 25 | 12 | Two HIGH regressions |
| Test quality & test-first | 20 | 15 | Strict red then green; the regression shapes untested |
| Plan conformance | 10 | 8 | `_nested_command` needed the change the plan allowed |
| Maintainability | 5 | 4 | A replaced reading where the tokenizer's rule is an added one |
| **Total** | 100 | **62** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R19-1, R19-2 (code, test-first):** the marked reading must never be the only one: whenever a mark was applied,
   `tokenize` also returns the unmarked reading after a `RESET` (the tokenizer's own rule, "an extra reading, never a
   replacement"), so no quoting state the marker misjudges is laxer than 6e80aa5; and the code mode goes (mark what
   shlex reads as quoted). Pin every row above as refused with 6e80aa5's rule, in both repos.
2. The docs say a quoted operator word is read both ways, and state what that refuses again (R18-2's lone quoted `<`).

# Round 18 (6e80aa5): CHANGES_REQUESTED, 84/100, answered by S43

### Summary
No regression: `git diff e46a913..HEAD -- lib hooks` is empty, so the decisions are round 17's. `make check` at
6e80aa5: 912 tests OK (558.7 s); `sdlc validate` and `make validate` pass; test-first is strict (f78b4a4 red, 2
failures re-run by the verifier, then 6e80aa5); every AC is met; R17-1, R17-2 and R17-3 are named or fixed as S42
says, and the CHANGELOG reflow changed only the planned words.

Two findings return the intent, both from one root cause, `shell.tokenize` (posix `shlex`) dropping quotes on a word
made only of operator characters:
- **R18-1 (HIGH, security-reviewer; on main, not named, not under the stopping rule):** a quoted or escaped redirect
  operator word (`'>'`, `"<>"`, `\>`, `'>&'`, `'>>'`) before a real redirect is read as the redirect, and the real
  operator as its target, so the real target is never judged. Against the threat model's "quote-aware parsing" and
  "static write detection: redirects", and the always-on toolchain promise.
- **R18-2 (LOW, all three):** S42's "a quoted `<` … opens nothing" holds only for a `<` inside a longer quoted word;
  `echo '<' > /dev/stdout`, `echo "<" …`, `echo \< …` and `grep -c '<' f > /dev/stderr` are G-FAIL-05 (fail-closed).

**CHANGES_REQUESTED**, 84/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ the tests pass, but redirects behind a quoted operator word aren't judged (R18-1, on main) | `tests/test_guards.py` `Plumbing` :4628, `test_blocked_state_4` :4645; `HumanOnlyEveryRepo.test_round15_fixes` :1932, `test_round16_fixes` :1971 |
| AC-2 | ✅ met | `HeadMoves` :3619, `HeadMovesRefs` :4384 |
| AC-3 | ✅ met | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4500 |
| AC-5 | ✅ met (regexes on the command text, not affected by R18-1) | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 15/25 (security-reviewer), 25/25 (code-reviewer, which didn't probe quoted `>`). No regression.

HIGH:
- **R18-1 quoted operator words (security-reviewer), `lib/sdlc_engine/shell.py:415` (`_tokens`, posix `shlex`, strips
  quotes, so `'>'` is the token `>`), `:503` (`scoped_segments` reads it as a redirect and the real `>` as its target);
  `_mark_escapes` (:347) protects only `\(`, `\)`, `\;`. On main, at e46a913; not in Known gaps; not under the stopping
  rule (the tokenizer's quoting, not the descriptor, `/proc` or export class).** Confirmed by the author:
  `tokenize("echo '>' > t")` is `['echo', '>', '>', 't']`. In every repo: `echo '>' > ~/bin/tool` (G-TOOL-04 without
  the quoted word), `echo \> > ~/bin/tool`, `echo '<>' > ~/bin/tool`, `printf '#!/bin/sh\nid\n' \> > ~/bin/tool`,
  `bash -c "echo '>' > ~/bin/tool"`, `echo '>' > /proc/self/cwd/…`, `exec 3< ~/bin/tool; echo '>' > /dev/fd/3` exit 0
  in all three deciders. With the lock off: `echo '>' > .aiops/config.json` (G-ART-05 without it), `> .git/hooks/
  pre-commit`, `> .claude/settings.json`, `'>>' >>`, `'>|'`, `'&>'`. With the lock on, the misread target `>` is
  G-LOCK-02 by accident. The signed-approval audit still keeps a forged gate out of CI; a planted PATH tool or git hook
  can capture the human's signing step (Approval isolation).

LOW:
- **R18-2 a lone quoted `<` (all three), `guards.py:3655` reads `tokenize`'s dequoted tokens:** S42's wording in the
  deletes row and CHANGELOG `[0.4.2]` over-claims; fail-closed; the S42 plan's own wording. Same root cause as R18-1.
- `echo '<>' > /dev/stdout` passes and `echo '<>'; echo x > /dev/stdout` is refused (code-reviewer): R18-1's misparse.

Spec flags: "no decision laxer than main or an earlier round" **held**; quote-aware parsing **not held** for operator
words (R18-1, on main).

### Plan conformance
S1-S42 are ticked with Deviation-log rows (65). S42 matches its Steps; the CHANGELOG reflow is logged.

### Test-first evidence
S42: f78b4a4 (tests only, 2 failures re-run from `git archive f78b4a4`) then 6e80aa5, after the approval e14889a. The
docs tests pin wording only, so the over-claim in R18-2 wasn't caught by a behaviour test.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | A docs claim not held (R18-2); quote-aware parsing not held for operator words (R18-1) |
| Security | 25 | 18 | R18-1, a one-word bypass of every redirect check, on main |
| Test quality & test-first | 20 | 17 | Strict red then green; docs tests assert wording, not behaviour |
| Plan conformance | 10 | 10 | As planned |
| Maintainability | 5 | 5 | |
| **Total** | 100 | **84** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R18-1 (code, test-first):** keep a quoted or escaped `<`, `>`, `&` or `|` a plain word in `shell.tokenize`, as
   `_mark_escapes` does for `\(`, `\)`, `\;`, so it never reaches the redirect branch; pin the reviewer's forms in both
   repos and under `bash -c`.
2. **R18-2:** follows from 1 (a lone quoted `<` is no longer a `<` token); pin `echo '<' > /dev/stdout` as allowed and
   make the docs say so.

# Round 17 (e46a913): CHANGES_REQUESTED, 93/100, answered by S42

### Summary
**No reviewer found a regression**: S41's one code change counts every `<`/`<>` token again, stricter than 7ee606a
and deciding as edad257 does (it tokenizes the raw command where edad257 used the `$PWD`-substituted one, which can't
make or lose a `<`); across 297 commands no command HEAD allows is blocked by 7ee606a, edad257 or main, and HEAD
blocks 204 main allows. R16-1's forms are G-FAIL-05 in both repos; R16-2, R16-3 and `sed w` are named. `make check` at
e46a913: 912 tests OK (577.0 s); `sdlc validate` and `make validate` pass; test-first is strict (b34b424 red, 23
failures re-run by the verifier and the code-reviewer, then e46a913); every AC is met as written. The verifier and the
code-reviewer find nothing that returns the intent.

The security-reviewer found two routes of the descriptor and `/proc` class, both on main and under the stopping rule,
where a docs sentence S40 and S41 wrote says more than the code holds: git's paths under `git -C /proc/self/cwd` or
after `cd /proc/self/cwd` (R17-1), and a `<` inside text that `.`, `source` or `eval "$c"` runs (R17-2). The rule
returns a docs claim the code doesn't hold; the stopping rule says the step names them. So the next step is docs only.

**CHANGES_REQUESTED** (docs only), 93/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written; "no decision laxer than main or an earlier round" holds again | `tests/test_guards.py` `Plumbing` :4628, `test_blocked_state_4` :4645; `HumanOnlyEveryRepo.test_symlink_command_writes_nothing_else` :1775, `test_round15_fixes` :1932, `test_round16_fixes` :1971 |
| AC-2 | ✅ met as written | `HeadMoves` :3619, `HeadMovesRefs` :4384 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4500 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 21/25 (security-reviewer), 22/25 (code-reviewer). No regression.

MEDIUM:
- **R17-1 git paths under `/proc/self/cwd` (security-reviewer), `lib/sdlc_engine/guards.py:1101-1115` (`_git_sub`
  takes `-C /proc/self/cwd` as a path the guard resolves in its own process); `_dev_proc_target` (:3718) judges write
  targets only; on main, at 7ee606a and edad257:** in the initialized repo `cd .aiops && git -C /proc/self/cwd rm
  config.json`, `… checkout HEAD -- config.json`, `… clean -fdx`, `… mv`, `… add`, `cd .aiops && cd /proc/self/cwd &&
  git rm config.json`, `pushd /proc/self/cwd`, `sh -c '…'`, `git -C /dev/fd/../../proc/self/cwd rm …` exit 0, where
  `git -C .aiops rm config.json` is G-ART-08 (`--work-tree=/proc/self/cwd`, `GIT_WORK_TREE=` and a plain `rm` there are
  G-FAIL-05). Against the deletes row's and the CHANGELOG's "any other target whose written form passes through …
  `/proc/` … is G-FAIL-05 … never resolved in the guard's own process". Under the stopping rule.

LOW:
- **R17-2 a `<` inside text a shell runs later (security-reviewer), `_opens_fd_from_file` :3655 counts tokens; on
  main:** `. /dev/stdin <<<'exec 3< ~/bin/tool'; echo x > /dev/fd/3`, `source <(echo 'exec 3< ~/bin/tool'); …`,
  `read -r c <<<'exec 3< ~/bin/tool'; eval "$c"; …` exit 0 (the direct `eval 'exec 3< …'` is G-FAIL-05). Against the
  CHANGELOG's "no `<` or `<>` at all". Under the stopping rule.
- R17-3 docs wording (verifier, code-reviewer): "no `<` or `<>` at all" is also broader than the code the other way (a
  quoted `<`, a heredoc and `<<<` pass, correctly); the Known-gaps lead still says "rounds 1 to 11 … the last eleven";
  `test_round15_fixes`'s docstring still describes the filter S41 removed; the G-FAIL-05 message for `[[ 1 < 2 ]] &&
  echo x > /dev/stderr` says a descriptor was opened and could suggest `>&2`; `for ((i=0; i<3; i++)); do … >
  /dev/stderr; done` and `grep x < in.txt | tee /dev/stderr` are refused (covered by "any `<`", not given as examples).
- `bash <<'E'⏎exec 3<~/bin/tool; echo x > /dev/fd/3⏎E` passes (code-reviewer): the threat model's `bash < file` class.

Spec flags: "no decision laxer than main or an earlier round" **held**; `_git_sub`'s `-C` handling partly (R17-1, on
main).

### Plan conformance
S1-S41 are ticked with Deviation-log rows (63). S41 matches its Steps; its Deviation row ("none") is accurate.

### Test-first evidence
S41: b34b424 (tests only) then e46a913, after the approval b28f447; re-run from `git archive b34b424`: 23 failures (15
in `test_round16_fixes`, 6 in `test_round15_fixes`, the two docs tests), matching the `Red:` lines. `make check` at
e46a913: 912 tests OK.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met; two docs sentences say more than the code (R17-1, R17-2) |
| Security | 25 | 22 | No regression; R17-1 on main, under the stopping rule |
| Test quality & test-first | 20 | 19 | Strict red then green, re-verified; one stale docstring |
| Plan conformance | 10 | 10 | As planned |
| Maintainability | 5 | 4 | Stale Known-gaps lead; the message wording |
| **Total** | 100 | **93** | **CHANGES_REQUESTED** (docs only) |

### Fixes requested
Docs only, under the stopping rule (no code change):
1. **R17-1, R17-2:** a "Left open by 0026's review round 17" entry naming git's paths under `-C /proc/…` or a cwd under
   `/proc`, and a `<` inside text that `.`, `source` or `eval "$c"` runs; narrow the deletes row and the CHANGELOG to
   redirect and write targets (not git porcelain paths) and to the `<`/`<>` tokens the guard reads.
2. **R17-3:** "no `<` token" (a quoted `<`, heredocs and `<<<` aside); the Known-gaps lead ("rounds 1 to 17");
   `test_round15_fixes`'s docstring.

# Round 16 (7ee606a): CHANGES_REQUESTED, 78/100, answered by S41

### Summary
S40's planned forms hold: every probed spelling of R15-1 (`/dev//stdin`, `cd /dev && … > fd/3`, `/dev/fd/$fd`,
`/proc/self/cwd`, `/proc/thread-self/cwd`, `pushd /dev/fd`, `tee`, `cp`, `dd` to `/dev/fd//3`, nested readings) is
G-FAIL-05 in both repos; R15-2's gawk regression is fixed and logged; R15-3, R15-5 and gawk `@include` are named;
`/dev/null`, `/dev/shm/x`, `cat /proc/self/status` pass. `make check` at 7ee606a: 911 tests OK (549.4 s); `sdlc
validate` and `make validate` pass; test-first is strict (e566979 red, 51 failures re-run by the verifier and the
code-reviewer, then 7ee606a); AC-2 to AC-5 are met, AC-1 for the listed forms.

But S40's R15-4 filter is **laxer than round 15's build** (R16-1, all three reviewers): it blanks `[[ … ]]` and
`(( … ))` in the raw text whether or not `[[` is the keyword, and skips a `<` after a `#` the prescan took for a
comment, so a real `<` disappears and the descriptor reopen of R14-1 comes back (`echo evil [[ < $HOME/bin/tool ]] >
/dev/stdin`). A link into `/dev/fd` or `/proc` made by an earlier command still reaches a descriptor (R16-2), under
S40's stopping rule.

**CHANGES_REQUESTED**, 78/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ met for the listed forms; "no decision laxer than an earlier round" fails (R16-1) | `tests/test_guards.py` `Plumbing` :4592, `test_blocked_state_4` :4609; `HumanOnlyEveryRepo.test_symlink_command_writes_nothing_else` :1765, `test_round15_fixes` :1922 |
| AC-2 | ✅ met as written | `HeadMoves` :3583, `HeadMovesRefs` :4348 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4464 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 18/25 (security-reviewer), 15/25 (code-reviewer). One regression against edad257.

HIGH:
- **R16-1 regression: the `<` filter hides a real `<` (all three reviewers), `lib/sdlc_engine/guards.py:3655-3675`
  (`ARITH_RE`, `DBRACKET_RE`, `_opens_fd_from_file`), called at :3805:** `DBRACKET_RE`/`ARITH_RE` blank any `[[ … ]]`
  or `(( … ))` span of the raw text, though bash reads `[[` as the test keyword only in command position, and a span
  may cross commands; the second-reading comment skip drops a `<` after a `#` bash doesn't read as a comment
  (`${x:-a # }`). G-FAIL-05 at edad257, exit 0 at HEAD in both repos: `echo evil [[ < $HOME/bin/tool ]] > /dev/stdin`,
  `cat [[ < ~/bin/tool ]] > /dev/stdin`, `echo a[[ 3< $HOME/bin/tool b]] > /dev/fd/3`, `echo [[; exec 3< ~/bin/tool;
  echo ]]; echo x > /dev/fd/3`, `true [[ && exec 3< ~/bin/tool && true ]] && echo x > /dev/fd/3`, `echo ${a:-((};
  exec 3< ~/bin/tool; echo ${a:-))}; echo x > /dev/fd/3`, `echo ${x:-a # } 3< $HOME/bin/tool > /dev/fd/3`; in the
  initialized repo `cat [[ < .aiops/config.json ]] > /dev/stdin`. Effects confirmed with bash (the file overwritten or
  emptied). Against the deletes row's and the CHANGELOG's "outside `[[ ]]`, `(( ))` and comments". S40 introduced it,
  so the stopping rule doesn't absorb it: undoing the filter is a narrowing.

MEDIUM:
- **R16-2 a link into `/dev/fd`, `/dev/std…` or `/proc` made by an earlier command (all three), `_dev_proc_target`
  :3630 is lexical, then `_write_safety_problem` resolves the link in the guard's own process; on main:** `ln -s
  /proc/self/fd pfd` (alone, allowed), then `exec 3< ~/bin/tool; echo x > pfd/3`; `ln -s /dev/stdin si`, then `echo
  evil < ~/bin/tool > si`; `fdl -> /dev/fd`, `pl -> /proc/self` (`echo evil < $HOME/bin/tool > pl/fd/0`). Effects
  confirmed. Against "at any step … never resolved in the guard's own process". Under S40's stopping rule: name the
  class, narrow the wording.

LOW:
- R16-3 `cd $HOME/bin && echo x > ~-/y` is G-FAIL-01 "Could not determine home directory" (code-reviewer;
  fail-closed, also at edad257).
- A program's own descriptor write, `sed -n w/dev/fd/3` (security-reviewer), is R15-5's class (named for `flock` only).
- `[[ "$a" < "$b" ]] && echo x > /dev/stderr` is still G-FAIL-05 (a quote inside), logged as S40 deviation (3), not in
  the CHANGELOG.

Spec flags: "no decision laxer than main or an earlier round" **not held** (R16-1); the rest unchanged by S40.

### Plan conformance
S1-S40 are ticked with Deviation-log rows (60). S40 matches its Steps but for R15-4: the plan said "the tokens between
the brackets" and "an unquoted `#` that starts a word"; the code blanks raw text, not the keyword `[[` (R16-1).

### Test-first evidence
S40: e566979 (tests only) then 7ee606a, after the approval d0ecb8e; re-run from `git archive e566979`: 51 failures,
matching the `Red:` lines. `make check` at 7ee606a: 911 tests OK. Missing negatives: R16-1's forms (`LT_ALLOWED` pins
only the allowed side).

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | AC-1's no-regression flag fails (R16-1); the `[[ ]]`/comment and "at any step" sentences are wrong |
| Security | 25 | 15 | R16-1 regression rewrites `~/bin` tools and `.aiops/config.json`; R16-2 unnamed |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; no negatives for the filter |
| Plan conformance | 10 | 9 | Raw text where the plan said keyword tokens |
| Maintainability | 5 | 4 | Regex blanking beside the tokenizer |
| **Total** | 100 | **78** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R16-1 (regression):** restore edad257's plain count (every `<` or `<>` token counts, comments too), test-first
   with the forms above as G-FAIL-05; state `[[ 1 < 2 ]]`, `(( 1 < 2 ))` and `# a < b` before a descriptor-device
   write as refusals in the CHANGELOG. (Or blank `[[`/`((` only in command position, with no comment skip.)
2. **R16-2 (stopping rule):** name the class in Known gaps (a link made earlier into `/dev/fd`, `/dev/std…` or
   `/proc`; a cwd unknown after `cd $(…)`; a descriptor a program opens, `flock`, `sed w`), and narrow the deletes row
   and the CHANGELOG to the lexical reading of the target as written.
3. **R16-3 and the quoted `[[ ]]`:** a line each (Known gaps, CHANGELOG).

# Round 15 (edad257): CHANGES_REQUESTED, 79/100, answered by S40

### Summary
S39's planned forms hold: `exec 3< ~/bin/tool; echo x > /dev/fd/3`, `sort < in.txt > /dev/stdout`, `/dev/fd/N/…`,
`/proc/*/fd`, `export`/`declare -x`/`typeset -x` of `GIT_WORK_TREE`/`GIT_DIR` and gawk `--include inplace` block,
nested and second readings included; no false positive on `/dev/null`, `2>&1`, heredocs, here-strings, `<(…)` or a
quoted `<`. `make check` at edad257: 910 tests OK (539.5 s); `sdlc validate` and `make validate` pass; test-first is
strict (4d2c624 red, 58 failures re-run by the verifier and the code-reviewer, then edad257); every AC is met as
written; R14-4 to R14-6 are named or fixed.

But one form is **laxer than round 14's build** (R15-2: the symlink rule's gawk check narrowed), and the descriptor
fix holds only for the spellings it names (R15-1, all three reviewers): `/dev//stdin`, `/dev/./fd/3`, `/dev/fd//3`,
relative `fd/3` after `cd /dev`, `exec {fd}<`, `/dev/fd/3/../…` and `/proc/self/cwd` still reach a file, against the
sentences S39 added. The export claim fails for export by name, `set -a` and a child shell (R15-3).

**CHANGES_REQUESTED**, 79/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written for the listed forms | `tests/test_guards.py` `Plumbing` :4521, `test_blocked_state_4` :4538; `HumanOnlyEveryRepo.test_symlink_command_writes_nothing_else` :1732, `test_round13_fixes` :1808, `test_round14_fixes` :1845 |
| AC-2 | ✅ met as written | `HeadMoves` :3512, `HeadMovesRefs` :4277 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4393 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 17/25 (security-reviewer), 15/25 (code-reviewer). One regression against ddb4f6a.

HIGH:
- **R15-1 descriptor devices and `/proc` by other spellings (all three reviewers), `lib/sdlc_engine/guards.py:3619-3641`
  (`FD_DEVICE_RE` as written, `_fd_path`'s lexical `normpath`), `_judge_targets` :3700-3708, then `_toolchain_path`
  :2756 resolving `/dev/stdin`, `/dev/fd/N` and `/proc/self` in the guard's own process; on main and at ddb4f6a, not in
  Known gaps.** Exit 0 in both repos, effects confirmed with bash: `echo evil < $HOME/bin/tool > /dev//stdin`,
  `//dev/stdin`, `/dev/./stdin`, `/./dev/stdin`, `/dev/fd/../stdin`, `/proc/self/root/dev/stdin`; `echo evil 3<
  $HOME/bin/tool > /dev/fd//3`, `/dev/fd/./3`, `/dev/./fd/3`; `exec {fd}<$HOME/bin/tool; echo x > /dev/fd/$fd`;
  relative `exec 3< ~/bin/tool; cd /dev && echo x > fd/3`, `cd /proc/self/fd && echo x > 3`; a path through a
  directory descriptor with `..` (`exec 3< $HOME/bin; echo x > /dev/fd/3/../bin/tool`, `/dev/stdin/../…`; the kernel
  follows the descriptor before `..`); `/proc/self/cwd` and `/proc/$$/root` (`cd $HOME/bin && echo x > /proc/self/cwd/tool`,
  `echo x > /proc/$$/root$HOME/bin/tool`); in the initialized repo `echo evil < .aiops/config.json > /dev//stdin`,
  `exec 3< .aiops; echo x > /dev/fd/3/../.aiops/config.json`. Against S39's deletes-row and CHANGELOG sentences, the
  `.aiops/` row and the always-on toolchain claim.

MEDIUM:
- **R15-2 regression: the symlink rule's gawk check narrowed (code-reviewer), `guards.py:3687` now `_awk_inplace`
  :1043-1054, where ddb4f6a's `_segment_write` counted any argument `inplace`:** `ln -s ~/bin q && gawk --i inplace 1
  q/tool`, `ln -s out q && gawk -bi inplace 1 in.txt` were G-FAIL-05 at ddb4f6a and exit 0 now (both repos). Not
  logged. `_awk_inplace` also misses `--i` (gawk takes it), clusters (`-bi inplace`), a path (`-i
  /usr/share/awk/inplace.awk`), `-f inplace.awk` and `@include "inplace"` in the program text (on main; confirmed with
  gawk 5.3.2).
- **R15-3 export routes (all three), `guards.py:3825-3833`, on main:** `GIT_WORK_TREE=$HOME/bin; export
  GIT_WORK_TREE; git checkout HEAD -- zz`, `export GIT_WORK_TREE; GIT_WORK_TREE=…`, `set -a; GIT_WORK_TREE=…`,
  `local -x`, `readonly -x`, `eval export …`, and a child shell (`export GIT_WORK_TREE=$HOME/bin; bash -c 'git checkout
  HEAD -- zz'`, `GIT_WORK_TREE=$HOME/bin sh -c '…'`). Against the `.aiops/` row's and the CHANGELOG's "applies to the
  later git commands".
- **R15-4 `<` counted too widely (code-reviewer), `_opens_fd_from_file`, new in S39, fail-closed:** `while read -r l;
  do echo "$l" > /dev/stderr; done < in.txt`, `grep -c x < in.txt; echo done > /dev/stderr`, and false positives with
  no file opened: `[[ 1 < 2 ]] && echo x > /dev/stderr`, `(( 1 < 2 ))`, a `<` in a comment. The CHANGELOG names only
  `sort < in.txt > /dev/stdout`.
- **R15-5 a descriptor opened by a program (security-reviewer, code-reviewer), on main:** `flock $HOME/bin/tool sh -c
  'echo evil > /dev/fd/3'` (util-linux flock leaks fd 3; confirmed). The docs say "opens no descriptor from a file";
  the rule is "no `<` or `<>` token".

LOW:
- R15-6 `export GIT_DIR=.git; git log -1` is G-TOOL-03 "can hijack signing" in the initialized repo (was exit 0; the
  prefix form still is): stricter, logged as S39 deviation (3), not in the CHANGELOG.

Spec flags: "no decision laxer than main or an earlier round" **not held** (R15-2); the rest unchanged by S39.

### Plan conformance
S1-S39 are ticked with Deviation-log rows (57). S39 matches its Steps; the plan itself chose "as written" devices and
the 4-character `--include` prefix (R15-1, R15-2). The narrowing of `_segment_write`'s gawk check isn't logged.

### Test-first evidence
S39: 4d2c624 (tests only) then edad257, after the approval d672346; re-run from `git archive 4d2c624`: 56 subtests of
`test_round14_fixes` and the two docs tests fail (58), the allowed forms pass, matching the `Red:` lines. `make check`
at edad257: 910 tests OK. Missing negatives: R15-1's spellings, R15-2, R15-3.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | Every AC met as written; S39's claims fail (R15-1, R15-3) |
| Security | 25 | 15 | R15-1 HIGH unnamed; R15-2 laxer than ddb4f6a |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; spelling, export and gawk variants unpinned |
| Plan conformance | 10 | 9 | The gawk narrowing isn't logged |
| Maintainability | 5 | 4 | `_device`/`_fd_device` split; normalization in one helper only |
| **Total** | 100 | **79** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R15-1:** normalize every write target (collapse slashes, resolve against the tracked cwd, before any device
   check); exempt only the canonical devices; refuse any other `/dev/fd`, `/dev/std*` or `/proc/` target (G-FAIL-05);
   never resolve them in the guard's process; test-first. Or name the class and narrow the rows.
2. **R15-2 (regression):** restore "any argument `inplace`/`inplace.awk`" for the symlink rule and widen
   `_awk_inplace` (`--i`, clusters ending in `i`, a path ending in `/inplace(.awk)`); name `@include` in Known gaps.
3. **R15-3:** carry exported names, `set -a` and child shells, or name them in Known gaps and qualify both claims.
4. **R15-4 to R15-6:** skip `<` in `[[ ]]`, `(( ))` and comments, or state the refusals; name flock in Known gaps;
   state the `/dev/stderr` and `export GIT_DIR` refusals in the CHANGELOG.

# Round 14 (ddb4f6a): CHANGES_REQUESTED, 83/100, answered by S39

### Summary
**No reviewer found a regression**: `_device` is narrower than the old `/dev/` prefix, `git_dirs` and `_exact_operand`
only add blocks, `_sed_inplace` reads a superset; every other probe is equal or stricter than 05792ee and main. S38's
four fixes hold against the reviewers' variants: R13-1 (`GIT_WORK_TREE=`/`GIT_DIR=`, `env`, `sh -c`, `eval`, second
readings), R13-2 (`rm q/x/..`, `././q`, `$d//`, `$d/./`, `cd -P` through a made link; `rm ./q`, `.//q`, `rm -- ./q`
still allowed), R13-3 (`/dev/..$HOME/bin/zz`, `/dev/shm/../..`, `.aiops` forms; no false positive on `>/dev/null
2>&1`, `&>/dev/null`, `/dev/full`, `/dev/tcp/…`, `/dev/shm/x`) and R13-8 (`--in`, `--i=`, `--in-pl=`, `gsed`). The
round-13 Known-gaps entry matches the code, and so do the CHANGELOG's everyday refusals. `make check` at ddb4f6a: 909
tests OK (540.0 s); `sdlc validate` and `make validate` pass; test-first is strict (b747dad red, 31 failures re-run by
the verifier and the code-reviewer, then ddb4f6a); every AC is met as written.

But all three reviewers found one route on main, in no round and not in Known gaps, that contradicts the `.aiops/`
row and the always-on toolchain claim, and that S38 newly documents as exempt: a write to `/dev/stdin`, `/dev/stdout`,
`/dev/stderr` or `/dev/fd/N` reopens the file a read redirect opened on that descriptor (R14-1). The security-reviewer
also found `export GIT_WORK_TREE=…` against the CHANGELOG's "counts as a write" (R14-2).

**CHANGES_REQUESTED**, 83/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing` :4424, `test_blocked_state_4` :4441; `HumanOnlyEveryRepo.test_symlink_command_writes_nothing_else` :1679, `test_round13_fixes` :1755 |
| AC-2 | ✅ met as written | `HeadMoves` :3415, `HeadMovesRefs` :4180 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4296 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 17/25 (security-reviewer), 16/25 (code-reviewer). Nothing laxer than main or round 13.

HIGH:
- **R14-1 a device reopens a descriptor's file (all three reviewers), `lib/sdlc_engine/guards.py:3602-3609`
  (`DEVICE_RE`, `_device`), used in `_judge_targets` :3668 and `_segment_write`, on main (the `/dev/` prefix):** on
  Linux, opening `/dev/stdin`, `/dev/stdout`, `/dev/stderr` or `/dev/fd/N` reopens the file behind that descriptor for
  writing, and `/dev/fd/N/<name>` reaches a file inside a directory descriptor; a read redirect isn't judged as a write.
  Exit 0 at HEAD, 05792ee and main, in every Bash hook: `echo evil < $HOME/bin/tool > /dev/stdin`, `echo evil 3<
  $HOME/bin/tool > /dev/fd/3`, `exec 3< ~/bin/tool; echo x > /dev/fd/3`, `exec 2< ~/bin/tool; cat evil > /dev/stderr`,
  `exec 3< ~/bin; echo x > /dev/fd/3/zz`, `… > /proc/self/fd/3/zz`, `sh -c 'echo evil > /dev/stdin' < $HOME/bin/tool`
  (every repo); `echo evil < .aiops/config.json > /dev/stdin`, `exec 3< .aiops; echo x > /dev/fd/3/config.json`
  (initialized repo); `exec 3< src; echo x > /dev/fd/3/app.py` past G-LOCK-02 (locked); and `ln -s ~/bin/tool q &&
  echo evil < q > /dev/stdin` past S37's rule. Effects confirmed on neutral files (contents replaced, mode kept, so a
  tool in `~/bin` stays executable). Against the `.aiops/` row ("none for the parsed forms"), the always-on toolchain
  claim, and S38's new "only the standard devices … are exempt" (deletes row, CHANGELOG), which presents them as safe.
- **R14-2 `export GIT_WORK_TREE=…` (security-reviewer; verifier and code-reviewer LOW), `guards.py:3771-3774`, on
  main:** `export GIT_WORK_TREE=$HOME/bin && git checkout HEAD -- zz` (every repo; the prefix form is G-TOOL-04),
  `export GIT_WORK_TREE=.aiops && git checkout HEAD -- config.json`, `ln -s ~/bin q && export GIT_WORK_TREE=q && git
  checkout HEAD -- zz`, and in a second reading. Named in S38's Deviation row (2) only; the CHANGELOG says "a
  `GIT_WORK_TREE=`/`GIT_DIR=` directory counts as a write" and the `.aiops/` row "`VAR=value` set earlier in the command
  is substituted".

MEDIUM:
- **R14-3 gawk `--include` (security-reviewer), `guards.py:1043-1047` (`_awk_inplace`), on main:** `gawk --include
  inplace 1 .aiops/config.json`, `gawk --incl=inplace 1 $HOME/bin/tool` (both repos) pass; only `-i inplace`,
  `-iinplace` and `--include=inplace` are read. R13-8's class, fixed for sed only.

LOW:
- R14-4 `GIT_INDEX_FILE=<path>` is an unjudged git output path (security-reviewer, on main): `GIT_INDEX_FILE=$HOME/bin/tool
  git add x` replaces the tool with a binary index (damage, no code run); close to round 2's "git writers with an output
  path", not named.
- R14-5 the deletes row (:156) still says "a redirect other than to `/dev/`" (verifier, code-reviewer); the code counts
  `/dev/shm/x`.
- R14-6 a `GIT_DIR=`/`GIT_WORK_TREE=` word anywhere in a segment counts (code-reviewer): `ln -s src q && git commit -m
  'GIT_WORK_TREE=x fix'` is G-FAIL-05 (fail-closed, round 5's `GIT_CONFIG…=` kind); the CHANGELOG names only the
  `GIT_DIR=.git git log` kind. `rm ./././q` after an `ln` is refused too.
- Maintainability: sed in-place detected twice in `write_targets`; `delete_targets` computed twice in `rm_link`.

Spec flags: "no decision laxer than main or an earlier round" **held**; plumbing, dumps, case folding and the
always-on human-only checks re-probed and unchanged.

### Plan conformance
S1-S38 are ticked with Deviation-log rows (55). S38 matches its plan; deviations (1) and (2) and S37's corrections
(R13-1, R13-2, R13-11) are logged.

### Test-first evidence
S38: b747dad (tests only) then ddb4f6a, after the approval 0bd4680; re-run from `git archive b747dad`: 29 subtests of
`test_round13_fixes` and the two docs tests fail (31), the allowed forms and `SYMLINK_ROUND13_BIN` pass, matching the
`Red:` lines. `make check` at ddb4f6a: 909 tests OK. Missing negatives: R14-1, R14-2, R14-3.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 35 | Every AC met as written; the rows' claims fail for R14-1, the CHANGELOG's for R14-2 |
| Security | 25 | 16 | No regression; R14-1 HIGH on main, unnamed and newly documented as exempt |
| Test quality & test-first | 20 | 18 | Strict red then green, re-verified; R14-1 unpinned |
| Plan conformance | 10 | 10 | As planned; deviations logged |
| Maintainability | 5 | 4 | Duplicated sed detection and `delete_targets` |
| **Total** | 100 | **83** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R14-1:** exempt only `/dev/null` and `/dev/tty` unconditionally; `/dev/stdin|stdout|stderr|fd/N` only when no
   redirect in the command (any segment, `exec` included) opens a descriptor from a path (`<`, `N<`, `N<>`), else
   judge them as that path or refuse them (G-FAIL-05); always refuse `/dev/fd/N/…` and `/proc/*/fd/…`; test-first.
   Or name the class in Known gaps and narrow the `.aiops/` and toolchain rows and the CHANGELOG device sentence.
2. **R14-2:** read `export`/`declare -x`/`typeset -x` of `GIT_WORK_TREE`/`GIT_DIR` in an earlier segment as the prefix
   form for the command's later git segments; or name it in Known gaps and qualify the CHANGELOG.
3. **R14-3:** read gawk `--include` (a prefix of 4 or more characters, `=` or separate value `inplace`); or name it.
4. **R14-4 to R14-6:** name `GIT_INDEX_FILE` in Known gaps, fix the stale `/dev/` phrase, add the stray `GIT_*=` word
   over-block to the CHANGELOG trade-off.

# Round 13 (05792ee): CHANGES_REQUESTED, 78/100, answered by S38

### Summary
S37's flag holds for what it counts: every round-12 form is G-FAIL-05 (or G-FILE-06 where the gates run first),
R12-6's redirects on `cd`/`pushd`/`popd` and nested-command segments are judged, and the reviewers' extra shapes
(functions, loop and `case` bodies, pipelines, `( )`, `{ }`, `$( )`, heredocs, `exec 3>`, `>|`, `&>>`, `1<>`, `trap`,
`coproc`, `time`, `!`, `find -exec sh -c`, `GIT_EDITOR=`, git aliases, and `ln` through `command`, `/bin/ln`, `\ln`,
`'ln'`, `$'ln'`, `env`, `busybox`, `nice`, `timeout`, `nohup`) block. `_judge_targets` is byte-identical to e0be7ce's
loop body. The depth-0 refusal is the last check before the only `return None`. `make check` at 05792ee: 908 tests OK
(534.7 s); `sdlc validate` and `make validate` pass; test-first is strict (4d021a1 red, 77 failures re-run by the
verifier, then 05792ee); every AC is met as written.

But one form is **laxer than round 12's build** (R13-1, `GIT_WORK_TREE=` targets no longer counted), one exception
reads a name after normalizing it (R13-2: `rm X/../X`, `ln -sfn … q/`), and several routes on main, in no round and not
in Known gaps, contradict the threat-model rows: the `/dev/` prefix exemption (R13-3), `find -exec <command>` (R13-4),
process substitution (R13-5).

**CHANGES_REQUESTED**, 78/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing` :4357, `test_blocked_state_4` :4374; `HumanOnlyEveryRepo.test_symlink_command_writes_nothing_else` :1649 (`checkout-index --prefix=q/` forms G-FAIL-05) |
| AC-2 | ✅ met as written | `HeadMoves` :3348, `HeadMovesRefs` :4113 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4229 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 13/25 (security-reviewer), 15/25 (code-reviewer). One regression against e0be7ce.

HIGH:
- **R13-1 `GIT_WORK_TREE=` targets no longer counted (code-reviewer, security-reviewer), a regression against
  e0be7ce, `lib/sdlc_engine/guards.py:3606` (`_segment_write`) against `:3741` (`extra_targets`):** S36 noted
  `extra_targets`; S37's `_segment_write` doesn't, and runs after `_strip_prefix` has dropped the assignment. G-FAIL-05
  at e0be7ce, exit 0 at HEAD: `ln -s src q && GIT_WORK_TREE=q git checkout HEAD -- README.md` (both repos), `ln -s
  ../.claude out && GIT_WORK_TREE=out/.claude git checkout HEAD -- settings.json`, `ln -s ~/bin q && bash -c 'd=q;
  (d=out); GIT_WORK_TREE=$d git checkout wt -- zz'` (every repo), through `sh -c`, `eval` and a git alias too.
  Confirmed with real git on neutral names. `--work-tree=` is still G-FAIL-05. Not in the Deviation log.
- **R13-2 the exceptions read normalized names (code-reviewer, security-reviewer), `guards.py:3757` (`rm`/`unlink`)
  and `:3816-3823` (`ln -sfn`/`-sfT`):** `X/../X` and `q/`, `q/.` normalize to the link name, but the kernel follows
  the new link first. `cd d && ln -s ../src package-lock.json && rm package-lock.json/../package-lock.json` deletes the
  protected root file (also `unlink`; `.claude/settings.json` the same way; effect confirmed on neutral names);
  `ln -st sub ~/bin /usr/share && bash -c 'd=sub/bin; (d=sub/share); ln -sfn /usr/bin/true $d/'` makes a link inside
  `~/bin` (every repo; G-FAIL-05 at e0be7ce, so the `$d/` form is also a regression; the `$d/.` forms are on main).
  Against S37's "only … of the exact link name".
- **R13-3 the `/dev/` exemption is a text prefix (verifier, code-reviewer), `guards.py:3637` (`_judge_targets`), `:3611`,
  `:3617` and the exception notes, on main since 71f89b1, not in Known gaps:** `echo x > /dev/..$HOME/bin/zz`, `cp
  evil /dev/../$HOME/bin/zz`, `cd . > /dev/..$HOME/bin/zz` (every repo, every Bash hook), `echo x >
  /dev/..$PWD/.aiops/config.json`, `rm -rf /dev/..$PWD/.aiops`; and `/dev/shm` is writable: `ln -s $HOME/bin /dev/shm/b`
  in one command, a write under `/dev/shm/b/` in the next. Edit/Write of the same paths is G-TOOL-04. Against the
  `.aiops/` row ("none for the parsed forms") and the always-on toolchain claim.
- **R13-4 `find -exec <command>` (security-reviewer, code-reviewer), `guards.py:2983`, `:3912`, on main:** only shells
  and wrappers are re-read: `find out -maxdepth 0 -exec cp evil ~/bin/zz \;`, `-exec tee ~/bin/zz \;` (every repo),
  `-exec rm -rf .aiops/0001-csv-export \;`, and `find … -exec ln -s ~/bin q \; && echo x > q/zz` never sets the flag.
  The deletes row lists `find -exec` among nested commands "seen through or refused".
- **R13-5 process substitution (security-reviewer), `lib/sdlc_engine/shell.py:405`, on main:** `<(…)`/`>(…)` tokenize
  as words, so `cat <(cp evil ~/bin/zz)`, `cat <(rm -rf .aiops/0001-csv-export)`, `cat <(ln -s ~/bin q) > /dev/null;
  echo x > q/zz` pass. Not in the threat model's list of unparsed forms.

MEDIUM:
- **R13-6 symlinks made by other commands (security-reviewer), on main:** `cp -P L2 q`, `cp -a HB q`, `rsync -l HB q`,
  `git checkout lnk -- q`, `git restore -s lnk q`, a `tar` link member (plain repo), each followed by a write through
  `q`. Known gaps names only `cp -s` farms; the CHANGELOG says the flag "covers the link forms the map doesn't model".
- **R13-7 `GIT_WORK_TREE=<protected dir>` with no link (code-reviewer), on main:** `GIT_WORK_TREE=.claude git checkout
  HEAD -- settings.json` exits 0: the pathspec is judged against the repo root. Known gaps names only `$(…)`.
- **R13-8 `sed --in` (verifier), on main:** GNU sed takes unique abbreviations of `--in-place` (confirmed); the guard
  reads `-i…` and `--in-place…`: `sed --in s/a/b/ .aiops/config.json`, `sed --in … $HOME/bin/tool` (both repos), and
  after `ln -s`. R5-4's class, sed not named.

LOW:
- R13-9 `patch` through a made link isn't counted (security-reviewer; GNU patch's following unverified); writers with an
  output option (`sort -o`, `tar -cf`; verifier) fall under "a program the guard doesn't parse" but aren't named.
- R13-10 everyday refusals the CHANGELOG doesn't name (code-reviewer): `rm -f q && ln -s x q` (the exception applies
  only after the `ln`), `mkdir -p d && ln -s ../x d/q`, `touch x && ln -s x q`, `ln -s x q 2> err.log`, `ln -s x q &&
  chmod +x q`; `ln -s .aiops q && rm q` is G-ART-05 where the CHANGELOG says it passes (fail-closed).
- R13-11 over-block not logged (verifier): `bash -c 'd=x; (d=y); ln -s $d q'` is G-FAIL-05, its two readings
  substituting different `ln` words.
- Tests and code: `blocked()` doesn't assert the literal `Procedure:`; the redirect judging is duplicated
  (`:3763`, `:3922`) and `delete_targets` computed twice in `rm_link`.

Spec flags: "no decision laxer than main or an earlier round" **not held** (R13-1, R13-2's `$d/`); the rest unchanged
by S37.

### Plan conformance
S1-S37 are ticked with Deviation-log rows (52). S37 differs from its plan, unlogged, in two places: `writes` drops the
`GIT_WORK_TREE=` targets the plan counts (R13-1), and the exceptions compare normalized names, not the operand as
written (R13-2).

### Test-first evidence
S37: 4d021a1 (tests only) then 05792ee, after the approval 28ed1b8; re-run from `git archive 4d021a1`: 65 subtests of
`test_symlink_command_writes_nothing_else`, 10 of `test_redirect_on_a_skipped_segment` and the two docs tests fail
(77), the allowed forms pass, matching the `Red:` lines. `make check` at 05792ee: 908 tests OK. Missing negatives:
R13-1, R13-2, R13-3.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 34 | Every AC met as written; S37's claims overreach (R13-1, R13-2), and the rows' (R13-3 to R13-5) |
| Security | 25 | 15 | One regression (R13-1, and R13-2's `$d/`); R13-3 to R13-5 on main, unnamed |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; the routes above unpinned |
| Plan conformance | 10 | 8 | R13-1 and R13-2 differ from the plan, unlogged |
| Maintainability | 5 | 4 | Duplicated redirect judging; `_check_command` keeps growing |
| **Total** | 100 | **78** | **CHANGES_REQUESTED** |

### Fixes requested
1. **R13-1 (regression):** note the `GIT_WORK_TREE=`/`GIT_DIR=` targets (read before `_strip_prefix`) as writes;
   pin the forms, test-first.
2. **R13-2:** apply both exceptions only to the operand as written equal to a made name: no trailing `/`, no `.` or
   `..` component; pin `rm X/../X`, `ln -sfn … $d/` and `$d/.`, test-first.
3. **R13-3:** exempt only exact device paths (`/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/tty`, `/dev/fd/N`) or
   test the normalized path; test-first. Or name it in Known gaps and narrow the rows.
4. **R13-4, R13-5:** judge `-exec`/`-execdir` commands and `<(…)`/`>(…)` one level down, or name them in Known gaps
   and narrow the deletes and `.aiops/` rows.
5. **R13-6 to R13-9:** name them in Known gaps (0027); R13-10 and R13-11 in the CHANGELOG trade-off and the Deviation
   log.

# Round 12 (e0be7ce): CHANGES_REQUESTED, 77/100, answered by S37

### Summary
**No reviewer found a regression**: every form allowed at e0be7ce is also allowed at 2ffb980 and on main (about 75 +
8 lists + the verifier's probes), S36 only adds blocks, and the deferred depth-0 refusal can't be lost (the only
`return None` follows it; nested calls return only their own blocks; `made` is one object at every nested call site).
R11-1's forms and round 9's link forms are G-FAIL-05, and many unpinned forms too (`cd`, `pushd`, `tee`, `install`,
`dd of=`, `truncate`, `cp -t`, `tar -C`, `unzip -d`, `curl -o`, `rsync`, `find -delete`, quoted, escaped and variable
link names). `make check` at e0be7ce: 907 tests OK; `sdlc validate`, `make validate` pass; test-first is strict
(3f530cc red, 31 failures re-run by the verifier and 29 by the code-reviewer, then e0be7ce); every AC is met as
written; R11-2 is named.

But S36 built the "blunt" rule as path matching, and path matching leaks. The deletes row, the CHANGELOG and G-FAIL-05
in `defaults/rules.md` say a later write or delete at or under a link name the command makes, "in any reading", is
G-FAIL-05; these routes (all also on main and at 2ffb980, none in Known gaps) still write through a made link:
the exceptions are wider than planned (R12-1), in-place editors (R12-2), globs (R12-3), `..` after the link (R12-4),
archive members (R12-5, promised by S36's Files list and not logged), `--sym` (R12-7), an existing link in the prefix
(R12-8), a backgrounded write (R12-9), `~` against `$HOME` (R12-10). One more claim, unrelated to links: redirects on
`cd`/`pushd` and nested-command segments are never judged (R12-6).

**CHANGES_REQUESTED**, 77/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing` :4275, `test_blocked_state_4` :4292; `HumanOnlyEveryRepo.test_write_through_a_made_link` :1609 (exit code, rule id, "writes through a link it made", `Procedure:`). S36's claims overreach (R12-1 to R12-10) and the `.aiops/` row's "none for the parsed forms" doesn't hold for R12-6 |
| AC-2 | ✅ met as written | `HeadMoves` :3266, `HeadMovesRefs` :4031 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` `test_env_dumps` :2192 |
| AC-4 | ✅ met | `CaseFolding` :4147; `tests/test_core.py` :212, :576 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 15/25. Nothing laxer than main or round 11. Each form below exits 0 at HEAD, 2ffb980 and main.

HIGH:
- **R12-1 the exceptions (all three reviewers), `lib/sdlc_engine/guards.py` the S36 write site (`exact_ok = relink
  or (delete_targets(words) and not recursive)`):** the exact-name exception covers every target of a segment that
  has a non-recursive delete target (`mv` destinations, `-t DIR`, `shred`, hard `ln`, a redirect on an `rm`) and every
  target of an `ln -n`/`-T`, `-t DIR` included; in a second reading, where the link map is empty, nothing else judges
  them. `ln -s ~/bin q && bash -c 'd=q; (d=out); mv evil $d'` (both repos), `… mv -t $d evil'`, `… ln -sn -t $d
  /bin/sh'`, `ln -s .aiops/config.json q && bash -c 'd=q; (d=out); rm -f x > $d'`, `… shred $d'`, `ln -s .git/hooks q
  && bash -c 'd=q; (d=out); mv README.md $d'`; and at top level with a reverse chain `ln -s q r && ln -s .aiops q && mv
  config.json r`, `… rsync --remove-source-files config.json r`, `ln -s q r && ln -s .aiops/config.json q && shred r`.
  The plan allowed only the deleted link name and the `ln -n` link name; Deviation row (1) understates the code.
- **R12-2 in-place editors (all three), `guards.py:919-923` (`INPLACE` operands only if `is_file()`):** `ln -s .aiops q
  && sed -i s/a/b/ q/config.json` (top level), `perl -pi`, `awk -i inplace`, and in both repos `ln -s ~/bin q && sed -i
  s/a/b/ q/zz`. (Without a link, `sed -i … ~/bin/zz` on a file that doesn't exist yet passes too: the same `is_file`
  heuristic.)
- **R12-3 globs (security-reviewer, code-reviewer), `_made_link_hit` and `_expand`:** `_expand` reads the disk before
  the link exists: `ln -s .aiops q && rm -rf [q]/0001-csv-export`, `… echo x > q*/config.json`, and in both repos `ln
  -s ~/bin q && cp evil [q]`, `… echo x > q*/zz`.
- **R12-4 `..` after a made link (security-reviewer), `_made_link_hit`'s `normpath`:** `ln -s .aiops/0001-csv-export q
  && echo x > q/../config.json`, `… rm -rf q/../0001-csv-export`, `… cd -P q/.. && echo x > config.json`, `… git
  checkout-index -f --prefix=q/../ README.md`, and in every repo `ln -s ~/bin q && echo x > q/../bin/zz`: the kernel
  follows `q` before `..`.
- **R12-5 archive members (security-reviewer), `_incoming_archive` :1915-1968:** members aren't checked against made
  names, though S36's Files list promised it: `ln -s ~/bin q && tar -xf a.tar` with a member `q/zz` (plain repo), `ln -s
  .aiops q && bash -c 'tar -xf a.tar'` (the per-reading `opaque` starts `False` in a nested reading).
- **R12-6 redirects on skipped segments (code-reviewer), not a link gap, on main, in no round or Known gaps,
  `guards.py` the `cd`/`pushd`/`popd` and nested-command `continue`s:** a redirect there is never judged: `sh -c 'cat
  evil' > ~/bin/zz`, `eval cat evil > ~/bin/zz`, `cd . > ~/bin/zz` (both repos), `bash -c 'cat evil' >
  .aiops/config.json`, `cd . 2> .aiops/0001-csv-export/plan.md` (`true > ~/bin/zz` is G-TOOL-04). Against the
  threat-model rows ("static write detection: redirects"; the `.aiops/` row's "none for the parsed forms").

MEDIUM:
- **R12-7 (security-reviewer), `guards.py:3699-3701`, `write_targets` :891, `delete_targets` :2880:** `ln --sym`,
  `--symb` aren't read as `-s`: `ln --sym q r && ln -s .aiops q && echo x > r/config.json`, and `~/bin` in the plain repo.
- **R12-8 (code-reviewer):** an existing link in the prefix, `L -> .`: `ln -s ~/bin q && echo x > L/q/zz` (both repos).
- **R12-9 (code-reviewer):** a backgrounded write that runs after the `ln`: `sleep 1 && echo x > q/zz & ln -s ~/bin q`
  (both repos), `… rm -rf q/0001-csv-export & ln -s .aiops q`.
- **R12-10 (security-reviewer):** a link name spelled two ways: `ln -s ~/bin ~/q && echo x > $HOME/q/zz` (plain repo).

LOW:
- R12-11: `ln -s .aiops q && rm q` is G-ART-05 (the link map judges `rm .aiops`), where the docs say `rm q` stays
  allowed (fail-closed); the CHANGELOG under-states the trade-off (`ln -sf src q && chmod +x q`, `ln -s src q && ln
  -sf src q`, `rm -r q`, `rm q/` are G-FAIL-05 too), and the plan's known over-block isn't in the docs.

Spec flags: plumbing bypass routes [AC-1] partly (R12-4's `--prefix=q/../`); the rest unchanged by S36; "no decision
laxer than main or an earlier round" **held**.

### Plan conformance
S1-S36 are ticked with Deviation-log rows (49). S36 differs from its plan in two places: the exception scope (R12-1;
Deviation row (1) understates it) and archive members, promised and not done, not logged (R12-5).

### Test-first evidence
S36: 3f530cc (tests only) then e0be7ce, after the approval c69ff6e; re-run from `git archive 3f530cc`: 29 subtests
of `test_write_through_a_made_link` and the two docs tests fail, the allowed forms pass, matching the `Red:` lines.
`make check` at e0be7ce: 907 tests OK in 520 s. Missing negatives: R12-1 to R12-10.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 33 | Every AC met as written; S36's claims don't hold (R12-1 to R12-10), nor the `.aiops/` row's (R12-6) |
| Security | 25 | 15 | No regression; six HIGH routes, all on main, none named |
| Test quality & test-first | 20 | 17 | Strict red then green; the routes above unpinned |
| Plan conformance | 10 | 8 | Exception scope wider than planned and mislogged; archive members not done |
| Maintainability | 5 | 4 | |
| **Total** | 100 | **77** | **CHANGES_REQUESTED** |

### Fixes requested
Every reviewer names the same route under S35's stopping rule: make the rule genuinely blunt, with no path matching.
1. **The blunt rule:** once a command makes a symlink (`ln -s`, `--sym…`, any reading, any order), refuse every
   write, delete, in-place edit, extract and redirect anywhere in the command, except `rm`/`unlink` of the exact link
   name and `ln -sfn`/`-sfT` remaking it. That closes R12-1 to R12-5 and R12-7 to R12-10 without modelling paths.
2. **R12-6:** judge a segment's redirects before each `continue`, or name it in Known gaps and narrow the rows.
3. **Docs:** the rows, the CHANGELOG and rules.md say exactly that, with its trade-off.

# Round 11 (2ffb980): CHANGES_REQUESTED, 85/100, answered by S36

### Summary
S35's three fixes hold for every form they name, and **no reviewer found a regression** against main or round 10
(0f8a8d6): brace words through a link on plumbing (R10-1, plus globs `conf*`), `ln -r`/`--rel…` sources (R10-3), and
nested readings on their first reading (R10-2: `bash -c`, `sh -c`, `eval`, git aliases, `GIT_EDITOR=`, rebase
`--exec`, `find -exec sh -c`, `xargs sh -c`, `trap`, `flock -c`, three-deep nesting, a link made two levels down)
are blocked, with no false block on everyday `ln -s`/`ln -sr`, `bash -c`, `eval` or git aliases. R10-4 and R10-5 are
done. `make check` at 2ffb980: 906 tests OK; `sdlc validate`, `make validate` pass; test-first is strict (7ebfff4
red, 23 failures re-run by the verifier, then 2ffb980), and the logged test-only move in `tests/test_cli.py` is
acceptable (red failed on a real assertion before the misplaced call; the moved lines are word for word). Every AC is
met as written.

All three reviewers found the same gap, **R11-1**: the link map is replaced by an empty one at a nested reading's
second reading (`guards.py:3617`, `links = … {}` on `RESET`), so a write or delete that only that reading sees is
judged without the links, and a link it makes never reaches the outer map. Not a regression (main's nested readings
have no link map), but the deletes row, the CHANGELOG, S35's docstring and plan say the map is shared "in every
reading" and "never cleared or assigned", and it is a further **same-command symlink-tracking gap at HEAD: S35's
stopping rule applies**. The next step is the blunt fail-closed rule, planned and approved before it is written.
R11-2 (`watch '…'`/`parallel '…'` not read by the gate guard, on main) is a second claim the deletes row makes.

**CHANGES_REQUESTED**, 85/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing` (:4219, `test_blocked_state_4`, the read-only and opaque-form tests); `HumanOnlyEveryRepo.test_link_map_is_monotone`, `test_link_map_reaches_nested_readings` :1545 (exit code, rule id and `Procedure:` per form). The deletes row and the CHANGELOG overclaim for second readings (R11-1) and `watch`/`parallel` (R11-2) |
| AC-2 | ✅ met as written | `HeadMoves` :3210, `HeadMovesRefs` :3975 |
| AC-3 | ✅ met as written | `tests/test_shell_hooks.py` `EnvDumps` :3192; `tests/test_core.py` :2122 |
| AC-4 | ✅ met | `CaseFolding` :4091; `tests/test_core.py` :213, :577, :2003 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.CASES` :1244, `test_blocked_without_aiops` :1284 |

### Security
Score 19/25. Nothing probed is laxer at HEAD than at 0f8a8d6 or main; S35 only adds what is judged.

- **[HIGH] R11-1 `lib/sdlc_engine/guards.py:3617` (all three reviewers; MEDIUM for the security-reviewer), a
  same-command link-tracking gap, not a regression, not in Known gaps:** `cwd, dirstack, assigned, links = start_cwd,
  [], {}, {}` on every `RESET` rebinds `links` inside a nested call, so its second reading (the flat reading a
  subshell triggers, or the comment-keeping one) loses the outer links and keeps its own. Each exits 0 at HEAD,
  0f8a8d6 and main; under bash each writes or deletes its target:

  | Command | Repos |
  |---|---|
  | `ln -s .aiops q && bash -c 'd=q/config.json; (d=out); echo x > $d'` | initialized |
  | `ln -s .aiops q && eval 'd=q/0001-csv-export; (d=out); rm -rf $d'` | initialized |
  | `ln -s .git q && sh -c 'd=q/hooks/pre-commit; (d=out); cp README.md $d'` | initialized |
  | `ln -s .aiops q && git -c 'alias.x=!d=q/config.json; (d=out); echo x > $d' x` | initialized |
  | `ln -s .aiops q && bash -c 'echo "$(echo " #")"; rm -rf q/0001-csv-export'` | initialized |
  | `bash -c 'd=.aiops; (d=out); ln -s $d q' && echo x > q/config.json` | initialized |
  | `ln -s ~/bin q && bash -c 'd=q/zz; (d=out); echo x > $d'`, `bash -c 'd=~/bin; (d=out); ln -s $d q' && echo x > q/zz` | both |

  Controls: without the link (`bash -c 'd=.aiops/config.json; (d=out); echo x > $d'`: G-ART-05; the `~/bin` form:
  G-TOOL-04) and without nesting (`ln -s .aiops q && d=q/config.json; (d=out); echo x > $d`: G-ART-05) the guard
  blocks. Contradicts `docs/architecture.md:156` ("in every reading of the command: nested ones … see the outer links,
  and a link made inside one is seen outside it"), the CHANGELOG ("share the link map both ways") and S35's docstring
  and plan ("never cleared or assigned"). → **S35's stopping rule**: the blunt fail-closed rule.
- **[MEDIUM] R11-2 `guards.py:642-655` (`_nested_command`; code-reviewer, verifier), on main and every round, not a
  link gap:** `shlex.join` re-quotes a single quoted argument as one command word, where `watch` and `parallel` run it
  through a shell: `watch 'echo x > .aiops/config.json'`, `watch -n1 'rm -rf .aiops/0001-csv-export'`, `parallel 'rm
  -rf {}' ::: .aiops/0001-csv-export`, and in both repos `watch -n1 'echo x > ~/bin/zz'` exit 0. The deletes row lists
  `watch` and `parallel` as seen through; Known gaps names this quoting only for the dump scan (`watch 'ps e'`, round
  1). `watch` needs a terminal. → Fix (join the words as `watch` does) or name it and narrow the row.
- **[LOW] R11-3 `guards.py:3691-3707` (code-reviewer):** `-r` is matched in any word and both readings are kept, so an
  `ln -r` can add a destination it never uses: over-blocks only; no false block on everyday forms.

Spec flags: plumbing bypass routes [AC-1] partly (R11-1 reaches `.git/hooks` and `.aiops` through a nested second
reading); the rest as in round 10; "no decision laxer than main or an earlier round" **held**.

### Plan conformance
S1-S35 are ticked with Deviation-log rows (46). S35 is implemented as listed and its deviations (`_unexpanded_problem`
taking `links`, both readings for `-r`, the test-only move) are logged. Not held and not logged: the plan's "never
cleared or assigned" (R11-1).

### Test-first evidence
S35: 7ebfff4 (tests only) then 2ffb980, after the approval 48856b5. Re-run from `git archive 7ebfff4`: 23 failures
(21 subtests of `test_link_map_reaches_nested_readings`, the two docs tests), the allowed forms passing, matching the
`Red:` lines. `make check` at 2ffb980: 906 tests OK in 514 s. Missing negatives: R11-1's second-reading forms,
R11-2.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | Every AC met as written; the deletes row and the CHANGELOG overclaim nested sharing (R11-1) and `watch`/`parallel` (R11-2) |
| Security | 25 | 19 | No regression, nothing laxer than main or round 10; one HIGH link gap (R11-1, `~/bin` in every repo), one MEDIUM on main (R11-2) |
| Test quality & test-first | 20 | 18 | Strict red then green, re-verified; second readings unpinned |
| Plan conformance | 10 | 8 | "Never cleared or assigned" not held, not logged |
| Maintainability | 5 | 3 | The per-reading reset contradicts the new docstring; the link map has needed a fix in each of four rounds |
| **Total** | 100 | **85** | **CHANGES_REQUESTED**: a further link gap (the stopping rule) and claims the code doesn't hold |

### Fixes requested
By S35's stopping rule no more `ln` modelling is added. New Steps void the plan approval.
1. **R11-1, the blunt fail-closed rule (code, test-first):** refuse any later write or delete, in any reading of the
   command (nested and second readings included), at or under a link name the command creates. Its record of link
   names must survive every `RESET` and be shared with nested readings. Pin R11-1's forms; keep the everyday forms
   (reading through a link, a write that doesn't go through it) allowed.
2. **R11-2:** fix `watch`/`parallel` or name them in Known gaps and narrow the deletes row.
3. **Docs:** the deletes row, the CHANGELOG and the docstring say what the code does: the blunt rule is the guarantee,
   the link map an extra reading.

# Round 10 (0f8a8d6): CHANGES_REQUESTED, 85/100, answered by S35

### Summary
S34's one-line fix holds and only adds paths to judge: the four `LINK_PLUMBING` forms and many variants (`;`, `-sf`,
`-sr`, `--prefix q/`, `./q/`, `$PWD/q/`, `cd sub && …`, `update-index --cacheinfo`, `hash-object -w` through a link)
are G-ART-08 / G-FILE-03 at HEAD and 0 at 205c5b3. **No reviewer found a regression** against main or round 9 (about
80 + 9 probe lists each), and everyday `checkout-index` isn't blocked. `make check` at 0f8a8d6: 905 tests OK;
`sdlc validate`, `make validate` pass; test-first is strict (2550fdc red, 6 failures re-run by the verifier and the
code-reviewer, then 0f8a8d6); every AC is met as written; R9-2 to R9-6 are named in Known gaps as planned.

Under the round-10 rule three claims the code doesn't hold return the intent to execution. None is a regression; all
are also at 205c5b3, two also on main, and none is named in Known gaps:
- **R10-1 (HIGH, verifier):** S34 is incomplete as planned. `_unexpanded_problem` still gets the raw paths, so a
  brace word through a same-command link passes (`ln -s .aiops q && git checkout-index -f --prefix=q/
  {config.json,x}`). Plan S34 said `_unexpanded_problem` judges through every destination; the code didn't, and the
  Deviation log didn't say so.
- **R10-2 (HIGH, code-reviewer):** a link made in the command isn't seen inside a nested reading (`sh -c`, `bash -c`,
  `eval`, git `-c alias`, rebase `--exec`, `xargs sh -c`), nor one made inside it outside: R9-1's own form through
  0026's own alias resolution passes, and `ln -s ~/bin q && bash -c 'echo x > q/zz'` passes in every repo.
- **R10-3 (MEDIUM, security-reviewer):** `ln -r`/`--relative` links are recorded at the wrong destination (a relative
  SRC read from the link's directory, where `ln -r` reads it from the cwd): `ln -sr .aiops sub/q && echo pwn >
  sub/q/config.json` and, in every repo, `ln -sr ../home/bin sub/b && echo pwn > sub/b/evil` (run for real: the file
  landed in the fake `home/bin`).

**CHANGES_REQUESTED**, 85/100.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4165, `test_read_only_forms_pass` :4183, `test_opaque_and_bypass_forms` :4228; `HumanOnlyEveryRepo.test_link_map_is_monotone` :1471 (`LINK_PLUMBING`). The spec flag "`--prefix` is joined to every path before judging" holds for the outer reading and plain words only (R10-1, R10-2) |
| AC-2 | ✅ met as written | `HeadMoves` :3139 (`test_blocked` :3162, `test_allowed` :3188, `test_bypass_forms` :3211, `test_unknown_ref_blocked` :3378, `test_lookup_failure_fails_closed` :3388); `HeadMovesRefs.test_revert` :3923, `test_ref_plumbing` :3962 |
| AC-3 | ✅ met as written | `tests/test_core.py` `test_env_dumps` :2192, `test_env_dump_positions` :2202, `test_env_dump_not_allowable` :2213; `tests/test_shell_hooks.py` `EnvDumps` :3192 |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :4036, `test_edit_write_fold` :4059, `test_exemptions_stay_literal` :4095 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303 |

### Security
Score 18/25. No decision is laxer at HEAD than at 205c5b3 or main in any probe; S34 only adds paths.

HIGH:
- **[HIGH] R10-1 `lib/sdlc_engine/guards.py:4111-4116` (verifier), at 205c5b3 too, not in Known gaps, against plan S34
  and the deletes row:** `_unexpanded_problem(sub, [(p, top) for p in ppaths], …)` gets the raw paths, so a brace word
  isn't expanded through the link (bash expands it before git runs):

  | Command (initialized repo, state 4) | HEAD | Direct form |
  |---|---|---|
  | `ln -s .aiops q && git checkout-index -f --prefix=q/ {config.json,x}` | **0** | `--prefix=.aiops/ {config.json,x}`: G-ART-08 |
  | `ln -s .aiops q && git checkout-index -f --prefix=q/ {0001-csv-export/plan.md,x}` | **0** | G-ART-08 |
  | `ln -s .aiops q && git checkout-index -f --prefix={r,q}/ config.json` | **0** | `--prefix={r,.aiops}/ …`: G-ART-08 |

  The `.git/hooks` brace forms are G-FILE-03 (the every-repo `ci_targets` check). → Pass `[(v, top) for p in ppaths
  for v in _via_links_all(p, top, links)]` to `_unexpanded_problem`, as S34 planned; pin the three forms.
- **[HIGH] R10-2 `guards.py:3602` (`links = {}` at every `_check_command` entry; nested calls at :3648, :3722-3775,
  :3782) (code-reviewer), on main, not in Known gaps, against the deletes row ("nested commands (`sh -c`, …, git
  aliases)" and "symlinks made in the same command … seen through") and the CHANGELOG:** each exits 0 at HEAD, 205c5b3
  and main:

  | Command | Reaches |
  |---|---|
  | `ln -s .git q && git -c alias.ci=checkout-index ci -f --prefix=q/hooks/ pre-commit` | `.git/hooks/pre-commit` (without the alias: G-FILE-03 since S34) |
  | `ln -s .aiops q && git -c alias.ci=checkout-index ci -f --prefix=q/ config.json` | the config |
  | `ln -s .git q && sh -c 'git checkout-index -f --prefix=q/hooks/ pre-commit'` | `.git/hooks/pre-commit` |
  | `ln -s .aiops q && bash -c 'echo x > q/config.json'`, `sh -c 'rm -rf q/0001-csv-export'`, `eval rm -rf q/0001-csv-export`, `timeout 5 sh -c '…'`, `xargs -I{} sh -c '…'` | `.aiops/` |
  | `ln -s ~/bin q && bash -c 'echo x > q/zz'`, `eval 'cp README.md q/zz'` | `~/bin`, every repo |
  | `bash -c 'ln -s .aiops q' && echo x > q/config.json` | the config (a link made inside isn't seen outside) |

  → Seed nested readings with the outer `links` and merge back the links they make (test-first, the forms above), or
  name nested readings in Known gaps and narrow the row and the CHANGELOG to the outer reading.

MEDIUM:
- **[MEDIUM] R10-3 `guards.py:3690` (main's :2436) (security-reviewer), on main, not in Known gaps (no `-r`,
  `--relative` in the docs), against the deletes row ("a link named … by its last operand, resolved from the current
  directory"):** with `-r` GNU `ln` reads a relative SRC from the cwd; the guard reads it from the link's directory.
  `ln -sr .aiops sub/q && echo pwn > sub/q/config.json`, `… rm -rf sub/q/0001-csv-export`, `ln -s --relative .aiops
  sub/q …`, `ln -sr -t sub .aiops && rm -rf sub/.aiops/0001-csv-export`, `ln -sr .aiops sub/q && git checkout-index -f
  --prefix=sub/q/ config.json`, `ln -sr .git/hooks sub/h && echo pwn > sub/h/pre-commit` exit 0 (control without `-r`:
  G-ART-05). In every repo: `ln -sr ../home/bin sub/b && echo pwn > sub/b/evil` exits 0 (control: G-TOOL-04); run for
  real, `readlink sub/b` is `../../home/bin` and `evil` landed there. → With `-r` in a cluster or `--relative` (or an
  abbreviation), resolve a relative SRC from `cwd` (about 3 lines, test-first), or name it in Known gaps.

LOW:
- R10-4 `CHANGELOG.md:157` (all three): `cp -rt out src/app.py` is G-LOCK-02 under the lock, but for writing `out`
  (the `-t` directory), not for the last operand; `cp -rt out .aiops/config.json` (G-ART-05 in state 4, as on main)
  shows the claim.
- R10-5 (code-reviewer, on main, outside 0026): the threat-model row "A PR rewrites the workflow that audits it" says
  `protected-paths` holds `.github/workflows/*`; `defaults/protected-paths` lists only `deploy.yml` and
  `aiops-gates.yml`, so `echo x > .github/workflows/ci.yml` passes. For a later intent, or reword.
- R10-6 (code-reviewer, earlier round): under the lock, `cp -rt docs README.md` is G-LOCK-02 ("writes 'docs'") where
  main allows it, from S28-S31's cluster reading (fail-closed).

Spec flags: plumbing bypass routes [AC-1] partly (R10-1, R10-2); plumbing false positives yes; switch/reset, dumps,
case folding and the always-on checks unchanged since round 9 and spot-checked; "no decision laxer than main or an
earlier round" **held**.

### Plan conformance
S1-S34 are ticked with Deviation-log rows (44). S34's Files list is implemented except one clause: its `guards.py`
item says `_unexpanded_problem` judges through every destination, and the code passes it the raw paths (R10-1); the
Deviation log doesn't record that. Everything else in S34 (the docs tests, the round-9 entry, the "rounds 1 to 9"
lead, the narrowed deletes row, the CHANGELOG, the new row correcting S33's example) is as planned.

### Test-first evidence
S34: 2550fdc (tests only: `tests/test_guards.py` +17, `tests/test_cli.py` +12/−2) then 0f8a8d6 (`guards.py`, docs,
CHANGELOG, plan), after the approval 72ea703. Re-run by the verifier from `git archive 2550fdc`: 6 failures (the four
`LINK_PLUMBING` forms, the two docs tests), the allowed form passing, matching the `Red:` lines. `make check` at
0f8a8d6: 905 tests OK in 514 s. Missing negatives: R10-1's brace forms, R10-2's nested forms, R10-3's `-r` forms.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 37 | Every AC met as written; the deletes row and the CHANGELOG overclaim (R10-1 to R10-3), and the R8-3 example doesn't show its claim (R10-4) |
| Security | 25 | 18 | No regression, nothing laxer than main or round 9; two HIGH in 0026's own `--prefix` reach (R10-1, R10-2), one MEDIUM `~/bin` route in every repo (R10-3), all unnamed |
| Test quality & test-first | 20 | 18 | Strict red then green, re-verified; R10-1 to R10-3 unpinned |
| Plan conformance | 10 | 8 | S34's `_unexpanded_problem` clause not done and not logged |
| Maintainability | 5 | 4 | `links` reset per reading is the root of R10-2; `guards.py` keeps growing |
| **Total** | 100 | **85** | **CHANGES_REQUESTED**: claims the code doesn't hold (R10-1 to R10-3) |

### Fixes requested
By the round-10 rule the docs claims return the intent to execution; nothing regressed. New Steps void the plan
approval.
1. **R10-1 (code, test-first, one line):** S34's missing clause: `_unexpanded_problem` gets the paths through
   `_via_links_all`; pin the three brace forms.
2. **R10-2:** seed nested readings with the outer `links` and merge back the links they make (test-first), or name
   nested readings in Known gaps and narrow the deletes row and the CHANGELOG to the outer reading.
3. **R10-3:** read `ln -r`/`--relative` sources from the cwd (test-first, a `~/bin` route in every repo), or name it in
   Known gaps.
4. **R10-4 to R10-6 (optional):** change the R8-3 example to `cp -rt out .aiops/config.json`; reword or record the
   workflow row; R10-6 needs nothing.

# Round 9 (205c5b3): CHANGES_REQUESTED, 86/100, answered by S34

### Summary
S33 does what it says, and **no reviewer found a regression** against main, round 7 (615a9cd) or round 8 (340f5cd):
the link map keeps every destination, `_via_links_all` is used at every former `_via_links` caller, every R8-1 and
R8-4 form is G-ART-05, G-TOOL-04 or G-FAIL-05, and the code-reviewer's ~90 probes (links remade with `-sf`, `-sfn`,
`-sTf`, chained, after `cd`/`pushd`, in subshells, absolute, `$PWD`, `//`) found HEAD never laxer. The new G-FAIL-05
refusal causes no everyday false block (it fires only where real `ln` refuses the second link too). `make check` at
205c5b3: 905 tests OK; `sdlc validate`, `make validate` pass; test-first is strict (07a140b red, 17 failures re-run by
the verifier, then 205c5b3); every AC is met as written; R8-3 is logged.

Under the round-9 rule a claim in the docs the code doesn't hold returns the intent to execution, and each reviewer
found such claims. None is a regression; every form is also on main or in every 0026 build, and none is in Known gaps:
- **R9-1 (HIGH, security-reviewer):** `git checkout-index --prefix` through a link made in the same command:
  `ln -s .aiops/0001-csv-export q && git checkout-index -f --prefix=q/ plan.md`, `ln -s .git q && git
  checkout-index -f --prefix=q/hooks/ pre-commit` exit 0 (the direct forms are G-ART-08 / G-FILE-03). The gated
  plumbing check (`guards.py:4093-4114`) builds its paths without `_via_links_all`. Main doesn't judge
  `checkout-index` at all; the protection is 0026's own (AC-1, S13, S18), and the docs say `--prefix` is judged.
- **R9-2, R9-3, R9-4 (MEDIUM):** same-command links the map doesn't model (an `ln -s SRC DIR` into an existing
  directory, a reverse-order chain, a self-link, `git -C <link>`) and an `ln -S`/`--suffix` value read as the link's
  source, while the deletes row says symlinks made in the same command and option values are "seen through or
  refused".
- **R9-5 (LOW):** the CHANGELOG's R8-3 example (`cp -rt /tmp src/app.py` is G-TOOL-04) holds only where the plugin
  root or `HOME` is under `/tmp`, as in the tests.

**CHANGES_REQUESTED**, 86/100: no regression and every AC met, but one HIGH and three MEDIUM routes the docs claim
are covered.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4148, `test_read_only_forms_pass` :4166, `test_opaque_and_bypass_forms` :4211; `HumanOnlyEveryRepo.test_cluster_after_an_option_value` :1414, `test_link_map_is_monotone` :1464. R9-1 reaches `--prefix` through a link, beyond the AC's forms, against the spec flag "`--prefix` is joined to every path before judging" |
| AC-2 | ✅ met as written | `HeadMoves.test_blocked` :3145, `test_allowed` :3171, `test_bypass_forms` :3194, `test_unknown_ref_blocked` :3361, `test_lookup_failure_fails_closed` :3371; `HeadMovesRefs.test_revert` :3906, `test_ref_plumbing` :3945 |
| AC-3 | ✅ met as written | `tests/test_core.py` `test_env_dumps` :2192, `test_env_dump_positions` :2202, `test_env_dump_not_allowable` :2213; `tests/test_shell_hooks.py` `EnvDumps` :3192 |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :4019, `test_edit_write_fold` :4042, `test_exemptions_stay_literal` :4078 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303 |

### Security
Score 17/25. Every probe went through the real `hooks/engine.sh pre-bash` with a JSON payload, in an initialized
repo (state 4, or the lock off) and a plain repo with a fake `HOME`, against `git archive` builds of main, 615a9cd,
340f5cd (5641ec3) and HEAD. Where builds differ, HEAD is the stricter (`ln -s ../.aiops d && tar -xf … -C
d/.aiops` is G-FILE-06 at HEAD only; `cp -rt /tmp src/app.py` is R8-3's trade-off).

HIGH:
- **[HIGH] R9-1 `lib/sdlc_engine/guards.py:4093-4114` (the gated plumbing check), 0026's own protection, not a
  regression, not in Known gaps (security-reviewer):** `plumbing_rels` come from `_plumbing_targets` without
  `_via_links_all`; S33 put `_via_links_all` on `ci_targets` (:3929-3939), which feed only `_write_safety_problem`
  (toolchain, plugin, secrets).

  | Command (initialized repo) | HEAD |
  |---|---|
  | `git checkout-index -f --prefix=.aiops/0001-csv-export/ plan.md` | G-ART-08 |
  | `ln -s .aiops/0001-csv-export q && git checkout-index -f --prefix=q/ plan.md` | **0** |
  | `git checkout-index -f --prefix=.git/hooks/ pre-commit` | G-FILE-03 |
  | `ln -s .git q && git checkout-index -f --prefix=q/hooks/ pre-commit` | **0** |
  | `ln -s .git/hooks q && git checkout-index -f --prefix=q/ pre-commit` | **0** |
  | `ln -s .aiops q && git checkout-index -f --prefix=q/ config.json` | **0** |

  Also 0 at 340f5cd and 615a9cd. Git doesn't check links inside the `--prefix` part, so an artifact is overwritten
  outside the gate guard, or a committed `pre-commit` lands in `.git/hooks` and runs on the human's next commit (the
  approval itself commits without hooks). Breaks `docs/architecture.md:155` ("judged … by the paths they name
  (`--cacheinfo`, `--prefix`)") and :156 ("`checkout-index --prefix=.git/hooks/` is G-FILE-03 … symlinks made in the
  same command … are seen through or refused"). → `plumbing_rels = [r for p in ppaths for v in _via_links_all(p, top,
  links) for r in [_rel(root, v, top)] if r]`, the same list to `_unexpanded_problem`; pin the four forms.

MEDIUM (all also on main and in every 0026 build, not in Known gaps; each contradicts the deletes row, :156):
- **[MEDIUM] R9-2 `guards.py:3676-3692` (security-reviewer, code-reviewer):** `ln -s SRC DIR` into an existing
  directory is modelled as the link `DIR`, where `ln` makes `DIR/basename(SRC)` and resolves a relative SRC from
  inside DIR: `ln -s ../.aiops/config.json d && echo pwn > d/config.json` (also `d/`, `cp x d/config.json`),
  `ln -s ../.aiops d && rm -rf d/.aiops/0001-csv-export`, `ln -s ../.aiops sub/inner && echo x >
  sub/inner/.aiops/config.json` exit 0 (`ln -sT … d/c` and an absolute SRC are blocked). A link name under an
  earlier link isn't resolved either (`ln -s sub q && ln -s ../.aiops/config.json q/c && echo pwn > sub/c`).
- **[MEDIUM] R9-3 `guards.py:3679` (`lops`; verifier, code-reviewer):** an `ln -S`/`--suffix` value is read as the
  link's source: `ln -s -S d ../.aiops/config.json d/config.json; echo pwn > d/config.json`, `ln -s -S x .aiops q &&
  rm -rf q/0001-csv-export`, `ln -s -S x ~/bin/zz p; echo pwn > p` (both repos) exit 0 (without the value: G-ART-05,
  G-TOOL-04; `--suffix=d`: G-ART-05). A sibling of R7-3, which covers only a value read as `-s`.
- **[MEDIUM] R9-4 `_via_links_all` :3142-3155, `gcwd` :3926/:3942/:3972 (code-reviewer):** a reverse-order chain
  (`ln -s q r && ln -s .aiops q && echo x > r/config.json`, also `rm -rf r/0001-csv-export`, and `… ln -s ~/bin q &&
  echo x > r/zz` in every repo: chains resolve only when a link is made), a self-link (`ln -s . q && echo x >
  q/q/.aiops/config.json`; the rewrite is one pass), and `git -C <link>` (`ln -s .aiops q && git -C q rm -r
  0001-csv-export`; `git -C .aiops rm -r …` is G-ART-08) exit 0.

LOW:
- **R9-5 `CHANGELOG.md:157`, plan.md:1145 (code-reviewer):** "`cp -rt /tmp src/app.py` is `G-TOOL-04`" holds only
  where the plugin root or `HOME` is under `/tmp` (the tests' layout), and the block there comes from the cluster
  reading's `/tmp`, not from the last operand; with a real layout the command exits 0, and R8-3's actual trade-off is
  G-LOCK-02 on `src/app.py` under the lock. → Reword (`cp -rt out src/app.py` writes `src/app.py` as far as the lock
  is concerned).
- **R9-6 `guards.py:3891-3892` (code-reviewer):** relinking one name N times makes each later target cost N: `ln
  -sf a0 q; … ln -sf aN q; echo x > q/y` takes 3.35 s at N = 100 (0.21 s at round 8) and blocks with G-FAIL-03 at the
  5 s deadline from N ≈ 300. Fail-closed, not an everyday shape; not documented. → Cap the destinations per link
  (refuse past it), or note it.
- INFO: `test_link_map_is_monotone` doesn't pin R8-1's row 5 (the link already on disk); it holds by probe.

Spec flags: plumbing bypass routes [AC-1] partly (R9-1); same-command link tracking yes for links in the map, no for
R9-2 to R9-4; the rest unchanged since round 8; "no decision laxer than main or an earlier round" **held**.

### Plan conformance
S1-S33 are ticked, each with a Deviation-log row (42 rows); the approval commit precedes the code; S33's Files list
is implemented (the set map, `_via_links_all` at every caller, the G-FAIL-05 refusal, `defaults/rules.md`, the
deletes row, the CHANGELOG, the docs pins); the `tests/test_rules.py` change was skipped and logged. The logged R8-3
example is wrong outside the test layout (R9-5).

### Test-first evidence
S33: 07a140b (tests only: `tests/test_guards.py` +59, `tests/test_cli.py` +5) then 205c5b3 (`guards.py`,
`defaults/rules.md`, docs, plan). The verifier re-ran the red tree from `git archive`: 17 failures (15 subtests of
`test_link_map_is_monotone`: 6 forms × 2 repos and 3 remade links; the two docs tests), the 6 allowed forms passing,
matching the `Red:` line. `make check` at 205c5b3: 905 tests OK in 501 s. Missing negatives: R9-1's four forms,
R9-2 to R9-4.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met as written; the deletes row, :155 and the CHANGELOG overreach (R9-1 to R9-5) |
| Security | 25 | 17 | No regression, nothing laxer than main or round 8; one HIGH (R9-1) in 0026's own `--prefix` protection, three MEDIUM on main and unnamed |
| Test quality & test-first | 20 | 18 | Strict red then green, re-verified; R9-1 to R9-4 unpinned |
| Plan conformance | 10 | 9 | Done as planned and logged; the logged R8-3 example is wrong outside the tests |
| Maintainability | 5 | 4 | Destination sets make relinking quadratic (R9-6); `guards.py` keeps growing |
| **Total** | 100 | **86** | **CHANGES_REQUESTED**: docs claims the code doesn't hold (R9-1 to R9-5) |

### Fixes requested
By the round-9 rule the docs claims return the intent to execution; nothing regressed. New Steps void the plan
approval.
1. **R9-1 (code, test-first, one line):** the gated plumbing paths go through `_via_links_all` as `ci_targets` do;
   pin the four forms (G-ART-08 / G-FILE-03).
2. **R9-2, R9-3, R9-4:** name them in Known gaps for 0027, and narrow the deletes row from "symlinks made in the same
   command … seen through" and "option values … seen through" to what the link map models (links named by
   `-t`/`-T` or a non-directory last operand, resolved when made). Static parsing of links can't be complete; the
   residual belongs in Known gaps, as for the other shell forms.
3. **R9-5:** reword the CHANGELOG and Deviation-log example of R8-3.
4. **R9-6:** cap the destinations per link, or note the cost.

# Round 8 (340f5cd): CHANGES_REQUESTED, 77/100, answered by S33

### Summary
S32's target reading is sound: `_main_target_directory` is main's function byte for byte, and `write_targets` and
`delete_targets` now return the union of main's reading and S28/S31's. The code-reviewer fuzzed 300,000 random
`cp`/`mv`/`ln`/`install` argument lists against main's `write_targets` and `delete_targets` and found 0 cases laxer
than main; every round-7 form is G-TOOL-04 / G-ART-05 again; R7-3 is named in Known gaps; the edits row names the
Windows names. `make check` at 340f5cd: 904 tests OK; `sdlc validate`, `make validate` pass; test-first is strict
(e0b3dec red, 29 failures re-run by the verifier, then 340f5cd); every AC is met as written.

But the same union applied to the `ln -s` **link map** is not monotone, and under the round-8 rule that returns the
intent to execution:
- **R8-1 (HIGH, security-reviewer and code-reviewer):** `pending_links[link] = dest` is a plain assignment and
  `_via_links` *replaces* a later path with a link's destination. A pair from one reading overwrites another
  reading's pair, or an earlier segment's real link, so a later write is judged at the wrong path.
  `ln -st d ../.aiops/config.json d/config.json/x/..; echo pwn > d/config.json` (G-ART-05 at round 7, allowed at
  HEAD) overwrote the config for real, and the `~/bin/zz` variant (G-TOOL-04 at round 7 in every repo, allowed at
  HEAD) planted a file in `~/bin`. By another route, `ln -s .aiops q && ln -s --suf -vt . <ext>/q && rm -rf
  q/0001-csv-export` is G-ART-05 on main and allowed at HEAD (and at round 7), judged through the hook.
- **R8-2 (docs, from R8-1):** CHANGELOG :13 ("every change is a stricter decision") and :152-153 ("only adds
  targets") and the deletes row's "symlinks made in the same command … are seen through or refused" don't hold.

**CHANGES_REQUESTED**, 77/100: a regression in the link tracking (code, test-first), the docs claims from it.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4089, `test_read_only_forms_pass` :4107, `test_opaque_and_bypass_forms` :4152; `HumanOnlyEveryRepo.test_cluster_after_an_option_value` :1414. R8-1 is in the `ln -s` link tracking, beyond the AC's plumbing forms, but a regression |
| AC-2 | ✅ met as written | `HeadMoves.test_blocked` :3086, `test_allowed` :3112, `test_bypass_forms` :3135, `test_unknown_ref_blocked` :3302, `test_lookup_failure_fails_closed` :3312; `HeadMovesRefs.test_revert` :3847, `test_ref_plumbing` :3886 |
| AC-3 | ✅ met as written | `tests/test_core.py` `BashRule.test_env_dumps` :2192, `test_env_dump_positions` :2202, `test_env_dump_not_allowable` :2213; `tests/test_shell_hooks.py` `EnvDumps` :3192 |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :3960, `test_edit_write_fold` :3983, `test_exemptions_stay_literal` :4019 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303 |

### Security
Score 13/25. Probes went through `guards.check_bash` and the real `hooks/engine.sh pre-bash` with JSON payloads, in
state-4 and plain repos with a fake `HOME`, against `git archive` builds of main, round 7 (615a9cd / e61914e) and
HEAD; real coreutils runs used scratch directories (neutral names, a scratch `fakebin`), never the real `~/bin`.

HIGH:
- **[HIGH] R8-1 `lib/sdlc_engine/guards.py:3673-3686` (the `ln -s` pending links), `_via_links` :3142-3151,
  regression against round 7 (security-reviewer's forms) and against main (code-reviewer's forms), not in Known
  gaps:** S32 registers the pairs of both readings into a map whose last write wins, and the map rewrites rather
  than adds.

  | Form | Repo | main | round 7 | HEAD |
  |---|---|---|---|---|
  | `ln -st d ../.aiops/config.json d/config.json/x/..; echo pwn > d/config.json` (also `cp README`, `tee`, `rm` on `d/config.json`) | initialized | 0 | G-ART-05 | **0** |
  | `ln -st d ~/bin/zz d/zz/x/..; echo pwn > d/zz` | both | 0 | G-TOOL-04 | **0** |
  | `ln -s .aiops q && ln -s --suf -vt . <ext>/q && rm -rf q/0001-csv-export` | initialized | G-ART-05 | 0 | **0** |
  | `ln -s ../.aiops X/q && ln -s --suf -vt X <ext>/q && echo x > X/q/config.json` (and `rm -rf X/q`) | initialized | G-ART-05 | 0 | **0** |
  | `ln --suf -svt X <ext>/h && rm -rf X/h/0001-csv-export`, `ln -s --strip -vt X …` (X/h → ../.aiops present) | initialized | G-ART-05 | 0 | **0** |

  Run for real (security-reviewer, coreutils, neutral names): `ln` made `d/config.json -> ../.aiops/config.json`
  and failed only on its second operand, and the write went through the link ("config now: pwn"; `fakebin/zz`
  created). The code-reviewer's forms were judged through the hook; its real run was refused by its session's
  permissions. The verifier saw the rewrite as INFO ("an extra cluster-only pair could in principle rewrite a later
  target") and found no form; the two runs above are such forms. → Make the link map monotone: each link name holds
  the **set** of destinations any reading (or segment) registered, and a later path is judged as written **and**
  through every destination (`_via_links` returns all candidates, each caller judges each); or refuse an `ln` whose
  two readings, or two sources, map to one link name with different destinations (real `ln` refuses the second link:
  "will not overwrite just-created"). Pin every form above.

MEDIUM:
- **[MEDIUM] R8-2 (docs, from R8-1):** CHANGELOG :13, :152-153 and `docs/architecture.md:156` (deletes row:
  "symlinks made in the same command … are seen through or refused"). → True once R8-1 is fixed; otherwise narrow.
- **[MEDIUM] R8-4 same code, also on main (main :2426), not in Known gaps (security-reviewer):** two sources with the
  same basename in one reading collide in the map (`ln -s -t d ../.aiops/config.json d/config.json/.; echo pwn >
  d/config.json`, `d/./config.json`, `./d/config.json`, `d//config.json`): allowed on main, round 7 and HEAD;
  overwrote the config for real. → R8-1's fix closes it.

LOW:
- **R8-3 `guards.py:895-896` (code-reviewer), as on main:** the union judges the last *source* of `cp -rt DIR … src`
  as a target again: `cp -rt /tmp src/app.py` is G-TOOL-04 in both repos, and copying a locked file out is refused
  under the lock (rounds 4-7 allowed these). The price of monotonicity, acceptable, but neither the CHANGELOG nor the
  Deviation log says S28's relief was taken back.

Checked and holding: the fuzz (0 of 300,000 laxer than main); `cp --suf -t ~/bin git`, `install --strip-program x
-t ~/bin git`, `cp --no-preserve -rt git ~/bin`, `cp --sparse -rt git ~/bin`, `mv --suf -bt git ~/bin`,
`cp -l --suf -t ~/bin git` G-TOOL-04 on main and HEAD; `cp -t out x`, `cp -t out -- x`, `cp --suf -t out x`,
`mv x out/`, `ln -sf ../x y`, `ln -s --suf -vt out x`, `install -D -m 644 a out/a`, `install -Dm755 -t out x`,
`cp -rt out a b c`, `cp -a src/. out/` pass on both; R7-3 (`ln -S -s`) behaves as its Known-gaps entry says.

Spec flags: AC-1 to AC-5 as in round 7; "same decisions / no decision laxer" **not held** for the link tracking
(R8-1).

### Plan conformance
S1-S32 are ticked, each with a Deviation-log row (40 rows); the approval commit 90e720a precedes the code; S32's
Files list is implemented (`_main_target_directory`, the unions, R7-3 in Known gaps, the edits and deletes rows, the
CHANGELOG); no change to `core/rules/bash.py`. The plan's "a link under each directory either reading finds" was done
as written, but a union is monotone for a list of targets, not for a rewrite map; R8-3's lost relief isn't logged.

### Test-first evidence
S32: e0b3dec (tests only: `tests/test_guards.py` +32 −2, `tests/test_cli.py` +8) then 340f5cd (`guards.py`, docs,
plan). The verifier re-ran the red tree from `git archive`: 29 failures (27 subtests of
`test_cluster_after_an_option_value`: 12 forms × 2 repos and 3 `.aiops/` forms; the two docs tests), the 7 allowed
forms passing, matching the `Red:` lines. `make check` at 340f5cd: 904 tests OK in 507 s. Missing negatives: nothing
pins the `ln -s` link tracking under the union, which is why R8-1 got through.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | Every AC met as written; the docs claims from R8-1 don't hold |
| Security | 25 | 13 | One HIGH regression in the link tracking (R8-1, one command, no prior state, every repo for `~/bin`); one MEDIUM on main and unnamed (R8-4) |
| Test quality & test-first | 20 | 15 | Strict red then green for R7-1; the link-map half of S32 untested |
| Plan conformance | 10 | 8 | Done as planned, but the planned union is unsound for the link map; R8-3 not logged |
| Maintainability | 5 | 3 | Two readings side by side plus an order-dependent rewrite map |
| **Total** | 100 | **77** | **CHANGES_REQUESTED**: a regression in the link tracking (R8-1), docs claims from it |

### Fixes requested
By the round-8 rule R8-1 returns the intent to execution; new Steps void the plan approval.
1. **R8-1 and R8-4 (code, test-first):** a monotone link map: every link name keeps the set of destinations
   registered for it (by either reading, any source, any segment), and a later path is judged as written and through
   each destination; or `ln` is refused when one link name gets two different destinations in one segment. Pin
   every form in R8-1's table and R8-4's in both repos (G-ART-05 gated, G-TOOL-04 for `~/bin`), with the everyday
   `ln -s` forms still passing.
2. **R8-2:** check that CHANGELOG :13, :152-153 and the deletes row hold after the fix; narrow what doesn't.
3. **R8-3:** log the trade-off (the last source of `cp -rt DIR … src` judged again, as on main) in the Deviation
   log and the CHANGELOG.

# Round 7 (615a9cd): CHANGES_REQUESTED, 80/100, answered by S32

### Summary
S31 fixes every form R6-1 reported (`cp -S -rt git ~/bin`, `cp -- -rt git ~/bin`, `cp -S -rt README
.aiops/0001-csv-export` and their siblings are G-TOOL-04 / G-ART-05 again, pinned by
`test_cluster_after_an_option_value`), names R6-3 and R6-4 in Known gaps with the threat model and CHANGELOG
narrowed, and corrects S30's wording. `make check` at 615a9cd: 904 tests OK; `sdlc validate`, `make validate` pass;
test-first is strict (ba35f13 red, 22 failures re-run by the verifier, then 615a9cd); every AC is met as written; no
new false block on everyday `cp`, `mv`, `ln`, `install`.

But **R6-1's regression against main remains** for spellings S31's option tables don't know, and S31's own `--`
stop adds three forms round 6 still blocked. Under the round-7 rule this returns the intent to execution:
- **R7-1 (HIGH, all three reviewers, regression against main; three forms also against round 6):** GNU getopt
  takes any unique prefix of a long option and its next word as the value even when it starts with `-`; S31 skips
  only the full `--suffix`, `--mode`, `--owner`, `--group` and misses install's `--strip-program`. So
  `cp --suf -rt git ~/bin`, `install --strip-program -Dt git ~/bin`, `ln -s --suf -vt $PWD/git ~/bin`, and
  (new in S31, blocked at 180e81a) `cp --suf -- -t ~/bin git`, `install --strip-program -- -t ~/bin git` pass in
  every repo; gated, `cp --suf -vt README .aiops/config.json` passes. Run for real with GNU coreutils 9.7 in a fake
  home: `git` planted in `~/bin` (mode 755), then run from `PATH`.
- **R7-2 (docs, caused by R7-1):** CHANGELOG :13 "every change is a stricter decision", :151-152 "an option's value
  or a `--` before the cluster … no longer hides the destination (S31)", and `docs/architecture.md` :155 ("all also
  on main") and :156 ("option values … are seen through or refused") claim more than the code holds.

**CHANGES_REQUESTED**, 80/100: one HIGH regression (code, test-first), the docs claims that follow from it.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4061, `test_read_only_forms_pass` :4079, `test_opaque_and_bypass_forms` :4124. R7-1 is in the `cp -…t` reading, beyond the AC's plumbing forms, but a regression |
| AC-2 | ✅ met as written | `HeadMoves.test_blocked` :3058, `test_allowed` :3084, `test_bypass_forms` :3107, `test_unknown_ref_blocked` :3274, `test_lookup_failure_fails_closed` :3284; `HeadMovesRefs.test_revert` :3819, `test_ref_plumbing` :3858 |
| AC-3 | ✅ met as written | `tests/test_core.py` `BashRule.test_env_dumps` :2192, `test_env_dump_positions` :2202, `test_env_dump_not_allowable` :2213; `tests/test_shell_hooks.py` `EnvDumps` :3192. R6-3 and R6-4 named in Known gaps |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :3932, `test_edit_write_fold` :3955, `test_exemptions_stay_literal` :3991; `tests/test_core.py` :212, :576 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303, `test_cluster_after_an_option_value` :1370; `test_shell_hooks.py` :705 |

### Security
Score 14/25. Every probe went through the real `hooks/engine.sh pre-bash` and `hooks/guard-bash.sh` with a JSON
payload, in scratch repos (plain, gated, and gated with `lock_when_idle: false`) with a fake `HOME`, against
`git archive` builds of main, round 4 (3ab1fc1), round 6 (180e81a) and HEAD. Nothing ran against the real `~/bin`.

HIGH:
- **[HIGH] R7-1 `lib/sdlc_engine/guards.py:973-979` (`TARGET_DIR_VALUE_SHORT`, `TARGET_DIR_VALUE_LONG`), `:996-998`
  (`--` stop, exact long match), `:895` (`return target_dir or nonopt[-1:]` for `DEST_TARGET`), regression against
  main and round 4; three forms also against round 6:**

  | Command | main | 180e81a | HEAD |
  |---|---|---|---|
  | `cp --suf -rt git ~/bin` (`--su`, `--suffi`) | G-TOOL-04 | 0 | **0** |
  | `install --suf -Dt git ~/bin`, `install --mo 755 -Dt git ~/bin` | G-TOOL-04 | 0 | **0** |
  | `install --strip-program -Dt git ~/bin` (`--strip-prog`) | G-TOOL-04 | 0 | **0** |
  | `ln -s --suf -vt $PWD/git ~/bin`, `ln --suf -srt git ~/bin` | G-TOOL-04 | 0 | **0** |
  | `POSIXLY_CORRECT=1 cp git -rt x ~/bin` | G-TOOL-04 | 0 | **0** |
  | `cp --suf -- -t ~/bin git`, `install --strip-program -- -t ~/bin git` | G-TOOL-04 | G-TOOL-04 | **0** |
  | gated: `cp --suf -vt README .aiops/config.json`, `cp --suf -rt README .aiops/0001-csv-export` | G-ART-05 | 0 | **0** |
  | gated: `install --strip-program -- -t .aiops README` | G-ART-05 | G-ART-05 | **0** |

  Run for real (GNU coreutils 9.7, fake home): `cp --suf -rt git $H/bin` and `install --strip-program -Dt git
  $H/bin` (only "WARNING: ignoring --strip-program") put `git` (755) in `~/bin`, and `PATH=$H/bin:$PATH git`
  printed `planted`; `cp --suf -- -t $H/bin git` planted it; with the lock off, `cp --suf -rt README.md
  .aiops/0001-csv-export` wrote into the intent folder. Not in Known gaps (R5-4 is the abbreviated
  `--target-directory`; round 4's `_long_is` is git's). → Don't enumerate getopt's value options: make the cluster
  reading only add a target. For `DEST_TARGET` (cp, install, `ln -s`) keep main's last operand (`nonopt[-1:]`) as a
  target whenever a directory came from a cluster or a `--` was seen (the union of main's reading and S28/S31's),
  and the same for the `ln -s` pending-links registration (:3652). That covers abbreviations, `--strip-program`,
  `--sparse`, `--no-preserve`, `POSIXLY_CORRECT` and any option the table doesn't know, and makes CHANGELOG :13 true
  again. Pin the forms above.

MEDIUM:
- **[MEDIUM] R7-2 (docs, from R7-1):** CHANGELOG :13 ("Every change is a stricter decision"), :151-152 (S31's "no
  longer hides the destination"), `docs/architecture.md:155` (the `.aiops/` row's "all also on main") and :156 (the
  deletes row's "option values … are seen through or refused"). → True again once R7-1 is fixed; otherwise narrow.
- **[MEDIUM] R7-3 `guards.py:885-888` (`write_targets`), `:2861-2863` (`delete_targets`), also on main, not in Known
  gaps (code-reviewer):** a value read as `-s` turns a hard link into a symlink for the guard: `ln -S -s
  .aiops/config.json x` and `ln --suffix -s .aiops/config.json x` exit 0 (`ln .aiops/config.json x` is G-ART-05);
  real `ln` makes a hard link, so a later write to `x` changes the config. The deletes row says option values are
  seen through. → Skip `-S`/`--suffix` values in the `-s`/`-l` detection too, or name it in Known gaps.

LOW:
- The edits row (`docs/architecture.md:148`) still says "none for Edit/Write" while round 2's Known gaps lists
  Windows names (trailing dots and spaces, 8.3 names, NTFS streams) that reach an artifact; round 6 asked for it and
  S31's Files list dropped it without a note (all three reviewers).
- INFO: `cp -S.bak -rt git ~/bin` and `cp --suffix=x -rt git ~/bin` pass, where main blocks: correct cp semantics
  (`git` is the target, `~/bin` a source), but laxer than main, which CHANGELOG :13 doesn't allow for; R7-1's union
  fix blocks them again.

Checked and holding: S31's pinned forms and allowed controls; `cp -rt out src`, `cp -t out x`, `cp -vt out -- x`,
`cp --suffix=.orig -b x out/`, `cp -- x out/`, `mv x out/`, `ln -s`, `ln -sft out`, `install -m 644`, `install -d`,
`install -Dm755`, `mv -S .old -bt out x` pass as on main; `mv` and hard `ln` (`nonopt + target_dir`) stay blocked
with `--suf --`; `cp -- x .aiops/…`, `cp -t .aiops -- x` and `mv -- x .aiops/` stay G-ART-05; round 6's Known-gaps
entries are accurate as worded (`x=$(true) export -p` passes, `x=1 set` is G-ENV-03).

Spec flags: AC-1 to AC-5 as in round 6 (env dumps partial, now named); "same decisions / no decision laxer" **not
held** (R7-1: 11 forms laxer than main, 3 of them also than round 6).

### Plan conformance
S1-S31 are ticked, each with a Deviation-log row (38 rows); the approval commit 1363aed precedes the code; S31's
Files list is implemented (the `--` stop, the value skips, the round-6 entry, the narrowed rows, the cross-listing,
`mv --target-dir=`, "set by a `NAME=` word"); no change to `core/rules/bash.py`. S31's wording ("skip the value of
`-S` and `--suffix`") didn't anticipate getopt's prefixes or `--strip-program`, and its `--` stop is laxer than round
6 for a value before `--`. Round 6's edits-row LOW was dropped without a log entry.

### Test-first evidence
S31: ba35f13 (tests only: `tests/test_guards.py` +41, `tests/test_cli.py` +11) then 615a9cd (`guards.py`, docs,
plan). The verifier re-ran the red tree from `git archive`: 22 failures (20 subtests of
`test_cluster_after_an_option_value`, 9 forms × 2 repos plus 2 `.aiops/` forms, and the two docs tests), the 3
allowed forms passing, matching the `Red:` lines. `make check` at 615a9cd: 904 tests OK in 518 s. Missing negatives:
abbreviated long value options, `--strip-program`, a value before `--`, `POSIXLY_CORRECT`, `ln -S -s`. The docs tests
pin words, so they can't catch R7-2.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | Every AC met as written; R6-1 only partly undone |
| Security | 25 | 14 | One HIGH regression in the always-on toolchain guard (R7-1), three forms laxer than round 6; one MEDIUM on main and unnamed (R7-3) |
| Test quality & test-first | 20 | 17 | Strict red then green; the tests miss prefixes, `--strip-program`, a value before `--` |
| Plan conformance | 10 | 9 | S31 done and logged; the edits-row LOW dropped |
| Maintainability | 5 | 4 | A hand-kept per-tool option table with no prefix logic is fragile; `guards.py` keeps growing |
| **Total** | 100 | **80** | **CHANGES_REQUESTED**: a regression against main and round 6 (R7-1), docs claims from it |

### Fixes requested
By the round-7 rule R7-1 returns the intent to execution; new Steps void the plan approval.
1. **R7-1 (code, test-first):** the union reading: for `DEST_TARGET` and the `ln -s` pending links, the last operand
   stays a target whenever a cluster or `--` decided the directory, so the cluster reading only adds targets (the
   option tables can stay as an addition, not a replacement). Pin every form in R7-1's table (G-TOOL-04 in both
   repos, G-ART-05 gated) and keep the allowed controls passing.
2. **R7-2:** check that CHANGELOG :13, :151-152 and `docs/architecture.md` :155-156 hold after the fix; narrow what
   doesn't.
3. **R7-3:** skip `-S`/`--suffix` values in the `ln -s`/`cp -l` detection, or name it in Known gaps for 0027.
4. **LOW:** the edits row names round 2's Windows names instead of "none".

# Round 6 (180e81a): CHANGES_REQUESTED, 82/100, answered by S31

### Summary
S30 did what its Files list asks: every round-5 finding (R5-1 to R5-8 and the LOWs) is named in Known gaps and is
true as worded (the code-reviewer re-probed each), the CHANGELOG's round-4 bullets are narrowed, and test-first holds
(26941d6 red with 2 failures, 180e81a green). `make check` at 180e81a: 903 tests OK; `sdlc validate`, `make validate`
pass; every AC is met as written. No guard code changed since round 5 (`git diff 22e1919..HEAD -- lib hooks` is
empty).

But the security-reviewer compared HEAD with main and every earlier round, and found a **regression from S28**, which
under the round-6 rule returns the intent to execution on its own:
- **R6-1 (HIGH, regression against main and round 4):** S28's `-…t` cluster reading takes `-S`'s value, install's
  `-m`/`-o`/`-g` values, or a file name after `--` as the target-directory cluster, so the real destination is read
  as a source: `cp -S -rt git ~/bin` and `cp -- -rt git ~/bin` plant an executable in `~/bin` in every repo
  (main: G-TOOL-04; run for real in a fake home), and `cp -S -rt README .aiops/0001-csv-export` writes into an intent
  folder (main: G-ART-05). It also breaks the CHANGELOG's "every change is a stricter decision".

The other findings are docs claims the code doesn't hold, which the rule also counts, none a regression:
- **R6-2 (code-reviewer, security-reviewer):** S30's `.aiops/` row reads "except three spellings", a closed list,
  while M-7's whole-tree spellings (`.//`, `./.`, `..` from a subdirectory), `` cd `…` ``, `GIT_WORK_TREE=$(…)` and
  round 2's git output writers (`git diff --output=`, `git archive -o`, …) also write `.aiops/` (all on main, all in
  Known gaps; run for real: `{"approval_key_policy":"any"}`).
- **R6-3, R6-4 (security-reviewer, MEDIUM, in every 0026 round, not on main's scan):** a dump after an assignment
  holding a substitution (`x=$(true) export -p`) and a dump on the line after an escaped backslash (`echo a\\⏎set`)
  pass the dump scan, while the docs say "in any command position (… an assignment)" and "a dump on its own line".

**CHANGES_REQUESTED**, 82/100: one HIGH regression (code fix, test-first) and docs claims to narrow.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4020, `test_read_only_forms_pass` :4038; `HeadMoves.test_unexpanded_path_words` :3645. R6-1 is in S28's `cp -…t` reading, beyond the AC's plumbing forms, but a regression |
| AC-2 | ✅ met as written | `HeadMoves.test_blocked` :3017, `test_allowed` :3043, `test_main_moved_without_a_refspec` :3417; `HeadMovesRefs.test_revert` :3778, `test_ref_plumbing` :3817 |
| AC-3 | ✅ met as written | `tests/test_core.py` `ENV_DUMPS` :2124, `ENV_EVERYDAY` :2162, `BashRule.test_env_dumps` :2192 (both fixtures); `tests/test_shell_hooks.py` `EnvDumps` :3196. R6-3 and R6-4 are forms outside the AC's list |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :3891, `test_edit_write_fold` :3914, `test_exemptions_stay_literal` :3950; `tests/test_core.py` :212, :576 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303; `test_shell_hooks.py` :705 |

### Security
Score 15/25. Every probe ran through the real hooks (`hooks/guard-bash.sh`, `hooks/engine.sh pre-bash`, a JSON
payload on stdin) in scratch repos with a fake `HOME`, against `git archive` builds of main, round 4 (3ab1fc1), the
round 1-3 builds and HEAD. R5-1 to R5-8 are carried, all on main or in earlier rounds, all named in Known gaps and
accurately described (re-probed: `-c include.path`, `':!src'`, `cd $(…)`, `--target-dir`, `'\.aiops/…'`, the `((`
heredoc, `-C $HOME`, `${GIT_CONFIG_COUNT:=1}` all pass as worded; `GIT_CONFIG_COUNT=…`, `--config-env=remote.*`,
`git -C $(…)`, the full `--target-directory` blocked as worded).

HIGH:
- **[HIGH] R6-1 `lib/sdlc_engine/guards.py:971-993` (`TARGET_DIR_CLUSTERS`, `TARGET_DIR_CLUSTER_RE`,
  `_target_directory`; used by `write_targets` :881 and the operand split :2840-2842), regression against main and
  round 4:** any word matching `^-[…]*t(.*)$` is a cluster and the next word its directory, including an option's
  value and a word after `--`. `cp -S -rt git ~/bin`, `cp --suffix -at git ~/bin`, `ln -sS -rt git ~/bin`,
  `install -m 755 -o -at git ~/bin`, `install -g -vt git ~/bin`, `cp -- -rt git ~/bin`, `ln -- -st git ~/bin`,
  `install -- -Dt git ~/bin`: G-TOOL-04 on main and round 4, allowed on HEAD; gated, `cp -S -rt README
  .aiops/0001-csv-export`, `cp -- -rt README .aiops`, `cp -- -vt x .aiops/config.json`: G-ART-05 on main, allowed.
  Run for real (fake home): `cp -S -rt g3 ~/bin` listed `g3` in `~/bin`; `cp -- -rt git ~/bin` then `git` on PATH
  printed `planted`. Not in Known gaps (R5-4 names only `--target-dir`). → Stop reading options at `--`; skip the
  value of `-S`/`--suffix` (cp, ln, mv, install) and of `-m`/`-o`/`-g` (install), as the next word and as the rest
  of a cluster; read a cluster only in an option position; pin these forms as blocked. The older `cp -- -tx
  ~/bin/git` and `cp -- -t git ~/bin` (also on main, LOW) go with the same fix.

MEDIUM (docs claim more than the code holds; in every 0026 round, main has no dump scan):
- **[MEDIUM] R6-3 `lib/sdlc_engine/core/rules/bash.py:549-550`:** after the `)` closing a `$(…)` in an assignment
  word, `pos` is False, so `x=$(true) set`, `x=$(true) export -p`, `` x=`true` set ``, `x="$(true)" set`,
  `x=$((2)) set` pass both hooks (`x=1 set` and `x=$(true); set` are G-ENV-03); bash prints the environment.
  `docs/architecture.md:159` says "in any command position (… an assignment)", CHANGELOG :40 "behind … an
  assignment". → Keep `pos` True after a substitution that closes inside an assignment word, or name it in Known
  gaps and narrow both texts.
- **[MEDIUM] R6-4 `core/rules/bash.py:633`:** the hint pre-filter joins `\⏎` before reading `\\`, so `echo a\\⏎set`
  becomes `echo aset`, `_DUMP_HINT` fails and the lexer never runs; `echo a\\⏎export -p`, `ls x\\⏎export -p`,
  `echo a\\⏎ps e` pass (bash runs the second line). Present since S17. CHANGELOG :86 says "a dump on its own line …
  is G-ENV-03". → Take the hint from the lexer's continuation handling (or test both texts), or name it and narrow.

LOW:
- **R6-2 `docs/architecture.md:155`:** the `.aiops/` row's "except three spellings" reads as complete; M-7's `.//`,
  `./.`, `..` from a subdirectory, `` cd `…` ``, `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)` and round 2's git output
  writers also write `.aiops/` (on main, in Known gaps). → "except the forms in Known gaps (…)", and pin `.//` and
  `GIT_WORK_TREE=$(` in the row's test (the code-reviewer rates this MEDIUM).
- `docs/architecture.md:287`: the round-2 entry's R5-2 cross-listing reads as if all three spellings pass only on
  `rm`, `stash push`, `clean`; `:!`/`:^` pass on checkout and restore too, `:(exclude)` gets G-FILE-02 there.
- CHANGELOG `[0.4.2]`: names `cd $(…)` and `pushd $(…)` but not `` cd `…` `` or `GIT_WORK_TREE=$(…)`/`GIT_DIR=$(…)`.
- R5-4 (`docs/architecture.md:347-348`) says `mv --target-dir` is refused; `mv --target-dir=$HOME/bin g2` passes on
  main and HEAD (run for real).
- The deletes row (`:156`) still says `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` "on a git command" without "set by a
  `NAME=` word".
- The edits row (`:148`) says "none for Edit/Write" while round 2's Known gaps lists Windows names (NTFS only).

Spec flags: plumbing, switch/reset, fail-closed lookups, case folding and the always-on checks as in round 5; env
dumps' bypass routes partial (R6-3, R6-4, neither in Known gaps); "no decision laxer than main" broken by R6-1.

### Plan conformance
S1-S30 are ticked, each with a Deviation-log row (36 rows); the diff is 25 files, all named in the Steps or under
`.aiops/0026-*`; S30 touched only `CHANGELOG.md`, `docs/architecture.md`, `tests/test_cli.py` and plan.md. The
approval commit 70feca9 touches only plan.md and carries its trailer. S30's `.aiops/` row was narrowed literally as
its Files list asks, but into a closed list (R6-2). R6-1 comes from S28, whose tests pin the clusters as blocked but
not an option value or `--` before them.

### Test-first evidence
S30: 26941d6 (tests only, +16) then 180e81a (docs and plan only, `Red:`/`Green:` lines); the verifier and the
code-reviewer each re-ran the red tree from `git archive`: 2 failures (`test_docs_describe_0026`: no round-5 entry;
`test_changelog_has_the_release`: no `include.path`), both pass at HEAD. `make check` at 180e81a: 903 tests OK in
505 s, exit 0. The docs tests pin words only, so they can't catch a closed-list sentence (R6-2). Missing negatives:
R6-1's forms in `HumanOnlyEveryRepo.test_root_holds_everything`; R6-3 and R6-4 in `ENV_DUMPS`.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | Every AC met as written; R6-1 undoes part of R4-4's fix |
| Security | 25 | 15 | One HIGH regression (R6-1), two MEDIUM dump-scan misses the docs claim covered, R5 carried and named |
| Test quality & test-first | 20 | 18 | Strict red then green; S28's tests miss option values and `--`; word-pinning docs tests |
| Plan conformance | 10 | 9 | S30 done and logged; the `.aiops/` row narrowed into a closed list |
| Maintainability | 5 | 4 | `guards.py` growth; `keep_from` redundancy carried |
| **Total** | 100 | **82** | **CHANGES_REQUESTED**: a regression against main (R6-1), docs overclaims |

### Fixes requested
By the round-6 rule R6-1 returns the intent to execution; new Steps void the plan approval.
1. **R6-1 (code, test-first):** `_target_directory` stops at `--`, skips `-S`/`--suffix` and install's
   `-m`/`-o`/`-g` values (as the next word and the rest of a cluster), reads a cluster only in an option position;
   the reported forms pinned as blocked (G-TOOL-04 in both repos, G-ART-05 gated), with `cp -- -t git ~/bin`.
2. **R6-3, R6-4:** fix (keep `pos` after an assignment's substitution; the hint reads `\\` before `\⏎`), or name
   them in Known gaps for 0027 and narrow `docs/architecture.md:159` and the CHANGELOG (:40, :86).
3. **Docs:** the `.aiops/` row points to Known gaps instead of "except three spellings" (R6-2); the round-2
   cross-listing's spellings; `` cd `…` `` and `GIT_WORK_TREE=$(…)` in the CHANGELOG; `mv --target-dir=` in R5-4;
   "set by a `NAME=` word" in the deletes row; the edits row's NTFS names.

# Round 5 (22e1919): CHANGES_REQUESTED, 84/100, answered by S30

### Summary
S26-S29 close round 4's findings for every form the plan names and for the nearby spellings the reviewers probed:
R4-2's arithmetic `<<`, `$${` and `$\` continuation (all 15 S26 dump probes blocked, 13 of them pass on main), R4-1's
`--config-env`, `GIT_CONFIG*`, renames of main, `stash store`/`stash branch main`, `worktree add <dir> main` and
`--update-refs`, and R4-4's `cp -…t` clusters, `tar -P` in every spelling and repo, and gated glob, brace and `${…}`
git path words. The verifier's `make check` at 22e1919 is green (903 tests, no flake), `sdlc validate` and
`make validate` pass, test-first holds for S26-S29 (every red tree re-run, counts match the `Red:` lines), and every
AC is met as written. **No decision is laxer than main or than round 4**; the only regressions against main are LOW
false positives.

The reviewers found routes that S27 and S28's classes still leave open, **every one also on main**, and none named
in Known gaps. Under plan S29's round-5 rule they go to Known gaps for 0027, not to a round 6 of fixes; but the
CHANGELOG's "Review round 4 fixes" and the threat model claim three of those classes closed, so the docs say more
than the code does:
- **R5-1 (both):** `-c include.path=<file>`, `--config-env=include.path=V` (and `includeIf.*`), and `HOME=` /
  `XDG_CONFIG_HOME=` on a git command hand git a refspec that moves main (run for real: main moved, then `git merge
  main` brought in `approval_key_policy: any`). R4-1a's class.
- **R5-2 (both):** an exclusion-only pathspec (`':!src'`, `':^x'`, `':(exclude)x'`) is the whole tree to git; S28
  skips it as "no path" (run for real: `git checkout other -- ':!src'` brought other's config in).
- **R5-3 (security-reviewer):** `cd $(…)`, `` cd `…` ``, `pushd $(…)` and `GIT_WORK_TREE=$(…)` desync the cwd, so
  relative writes into `.aiops/` and, in every repo, `~/bin` pass (run for real).
- **R5-4 (security-reviewer):** an abbreviated `--target-directory` (`cp --target-dir ~/bin x`) writes into `~/bin`
  in every repo (run for real).
- **R5-5 (code-reviewer):** a backslash is a glob character to git, not to S28's trigger (`git checkout other --
  '\.aiops/config.json'`; run for real on a neutral path).

**CHANGES_REQUESTED**, 84/100: five HIGH findings open (all also on main), and the docs overclaim three classes.
Every AC is met and nothing regressed, so by the round-5 rule the fix can be docs only: the human decides.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met as written | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :4020, `test_read_only_forms_pass` :4038; `HumanOnlyEveryRepo.test_root_holds_everything` :1337 (S28 `cp -…t`, `tar -P`); `HeadMoves.test_unexpanded_path_words` :3645 (S28, 20 forms). R5-2, R5-3, R5-5 are spellings beyond the AC's list |
| AC-2 | ✅ met as written | `HeadMoves.test_blocked` :3017, `test_allowed` :3043, `test_main_moved_without_a_refspec` :3417 (S27); `HeadMovesRefs.test_revert` :3778, `test_ref_plumbing` :3817. R5-1 is a route outside the AC's list |
| AC-3 | ✅ met as written | `tests/test_core.py` `BashRule.test_env_dumps` :2192 (S26 forms, both fixtures), `test_env_dump_scan_is_linear` :2242; `tests/test_shell_hooks.py` `EnvDumps.test_guard_bash_blocks_dumps` :3196; `EverydayCommands` :1727. R5-6 is a form outside the AC |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :3891, `test_edit_write_fold` :3914, `test_exemptions_stay_literal` :3950; `tests/test_core.py` `Lists.test_secret_and_protected_fold` :212, `Rules.test_case_variants` :576. Unchanged in round 5 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284, `test_same_rule_as_initialized` :1294, `test_still_allowed_without_aiops` :1303; `test_shell_hooks.py` :705. Unchanged in round 5 |

### Security
Score 17/25. No decision is laxer than main or than round 4 (each probe ran against HEAD and against main, both from
`git archive`, through the real `sdlc hook pre-bash` and `hooks/guard-bash.sh`, in a throwaway state-4 repo and a
plain repo with a fake `HOME`). CI's signed-approval audit, which reads config and signers from the base branch,
still catches every route below: each beats the local deterrent only.

HIGH (all also on main):
- **[HIGH] R5-1 `lib/sdlc_engine/guards.py:2251` (`CONFIG_ENV_UNREAD_RE`), `:757` (`GIT_CONFIG_VARS_RE`), `:3591`:**
  `git remote add self .`, then a file with `fetch = +refs/heads/other:refs/heads/main` and `git -c
  include.path=$PWD/inc.cfg fetch -q self` moved main (run for real; same on main). `--config-env=include.path=V`,
  `includeIf.onbranch:…path`, `HOME=$PWD/h git fetch`, `XDG_CONFIG_HOME=…`, `export HOME=…; git fetch` are exit 0.
  → Refuse `include.*`/`includeIf.*` in `-c` and `--config-env`, and `HOME=`/`XDG_CONFIG_HOME=` on a gated git
  command, as `GIT_CONFIG_GLOBAL` is; or name them in Known gaps ("Git config keys and variables").
- **[HIGH] R5-2 `guards.py:3524-3526` (`_unexpanded_problem`), `_pathspec_magic` :3465:** `git checkout other --
  ':!src'` and `git restore -s other -- ':^README.md'` brought other's `.aiops/config.json` in; `git rm -rq --cached
  ':^src'` staged the deletion of the intent's artifacts (run for real). `':(exclude)src'` gets G-FILE-02 on
  checkout but passes on `rm`, `stash push`, `clean`. S28's logged premise ("exclusion words add no path") is wrong.
  → When every pathspec word is an exclusion, judge it as `.`.
- **[HIGH] R5-3 `guards.py:3611-3618`, `_git_dir_unread` :3489:** `cd $(echo .aiops) && echo tampered >>
  config.json`, `… && rm -rf 0001-csv-export`, `… && git checkout other -- config.json` (run for real), `` cd `echo
  .aiops/0001-csv-export` && sed -i … plan.md ``, `pushd $(…)`, `GIT_DIR=.git GIT_WORK_TREE=$(echo .aiops) git
  checkout-index -f -- config.json`; in a plain repo `cd $(echo ~/bin) && echo x > git` beats G-TOOL-04. The
  `.aiops/` threat-model row says "none for the parsed forms" and the CHANGELOG says `git -C $(…)` is refused. → A
  `cd`/`pushd` operand with a substitution, backtick or `${` makes the cwd unknown: refuse relative write targets
  after it; read `GIT_WORK_TREE=`/`GIT_DIR=` as `--work-tree`/`--git-dir`.
- **[HIGH] R5-4 `guards.py:981-984` (`_target_directory`):** `cp --target-dir ~/bin stage/x` wrote `~/bin/x` (run for
  real, both repos); `cp --target-d=$HOME/bin`, `install --target-dir`, `ln -s --target-dir` too. `mv --target-dir`
  is blocked. R4-4's sibling. → Accept any unique prefix of `--target-directory` (spaced and `=` forms).
- **[HIGH] R5-5 `guards.py:1490` (`GLOB_CHARS`), used at :3526:** `git checkout other -- '\.aiops/config.json'`,
  `git restore -s other -- '.aiops\/config.json'`, `git rm -q '\.aiops/0001-csv-export/plan.md'`, `git stash push`,
  `git clean -f` with the same word exit 0; git matched and checked out the file (run for real on `.foo/`). → Add
  `\` to the trigger (`_glob_tokens` already reads `\x` as `x`).

MEDIUM:
- **[MEDIUM] R5-6 `lib/sdlc_engine/core/rules/bash.py:124`, `:421` (`_Docs.keep_from`, S17; since round 3, main
  doesn't block `set` at all):** any `((` or `$[` earlier in a command reads a later quoted heredoc body as commands,
  so an apostrophe there hides a dump: `echo $((1+1))⏎cat <<'E'⏎it's⏎E⏎export -p` exits 0. → Since S26 `_lex` tracks
  arithmetic exactly, so `keep_from` is redundant: drop it.
- **[MEDIUM] R5-7 `guards.py:1688` (`_extract_dirs`, also on main):** `tar -xf rel.tar -C $HOME` (`-C$HOME`,
  `--directory=$HOME`) with a member `bin/evil` passes; `-C ~` gets G-TOOL-04. → Expand `$HOME` there as for `cp`.
- **[MEDIUM] R5-8 `guards.py:757`, `:3591` (also on main):** `GIT_CONFIG_*` set without a `NAME=` word passes S27
  (`: ${GIT_CONFIG_COUNT:=1} …; export …; git fetch self`, `printf -v GIT_CONFIG_COUNT 1`), while the docs say
  `GIT_CONFIG_COUNT`/`KEY_*`/`VALUE_*` "on a git command" are refused. → Narrow the wording (the "variables set
  outside the command" class) or read those forms.

LOW:
- S27's `worktree add <dir> main` refusal is sidestepped in two steps (`worktree add ../wt clean` or `--detach …
  main`, then `git -C ../wt switch main`); `worktree add ../wt -` and `@{-1}` pass unresolved. Known gaps already
  name "a commit on main … in another worktree".
- New false positives against main: a word containing `GIT_CONFIG…=` anywhere in the segment (`git commit -m
  'GIT_CONFIG_COUNT=2 was the bug'`, `grep -rn GIT_CONFIG= src; git status`) gets G-FILE-06; `git restore --staged
  :/` gets G-ART-08; `git rm $(git ls-files --deleted)` gets G-ART-08 (by design) with the word named `'$'`
  (`guards.py:3518`; name the original text). S28's globs that could match a guarded name are refused even where no
  such file exists (`git rm '*.md'`, `'*.lock'`): by design, logged.
- `test_core.BashRule.test_corpus_through_the_rule` [bash-302-init] fails under a long `TMPDIR` (the truncated "path
  too long" message differs); passes with `/tmp`.
- `tests/protected_oracle.py:24` raises a DeprecationWarning on Python 3.14 (`re.split` maxsplit positional).

Spec flags: plumbing and switch/reset bypass routes partly mitigated (R5-1, R5-2, R5-3, R5-5, R5-8); false positives,
fail-closed lookups, env-dump bypass for S26's scope, leaks, case folding and the always-on checks mitigated as
designed; same decisions (corpus unchanged, no HEAD-allows/main-blocks case).

### Plan conformance
S1-S29 are ticked, each with a Deviation-log row (34 rows, `plan.md:964-968` for S26-S29, the round 5 verification
results in its own row). The diff is 25 files, all named in the Steps or under `.aiops/0026-*`; round 5
(`3da425b..HEAD`) touched 9 files, all in S26-S29's lists; no new rule ids. S29 dropped "read-only to the agent" and
added the round-4 Known-gaps entry. But S28's logged decision to skip exclusion pathspecs is the cause of R5-2, and
S29's own round-5 rule needs R5-1 to R5-8 named in Known gaps for 0027, which they aren't yet; the CHANGELOG's
"Review round 4 fixes" overclaims the gated-glob bullet (R5-2, R5-5), "`git -C $(…)`" (R5-3) and the `GIT_CONFIG_*`
bullet (R5-8).

### Test-first evidence
Every step has a tests-only red commit and a green commit that touches no test, carrying `Red:` and `Green:` lines:
S26 5af2566 → 1cc9e5f, S27 15d786b → bd8de20, S28 1a3c58d → 3616eb3, S29 c94f7e1 → 9b59527. The verifier re-ran each
red tree from `git archive`: 42, 34, 33 and 2 failures, each for the intended reason, matching the `Red:` lines (the
code-reviewer's counts differ only by subtest grouping). `make check` at 22e1919: 903 tests OK in 524 s, no skips.
Missing negatives: exclusion-only pathspecs, `'\.aiops/…'`, `-c include.path`, `cd $(…)`, `--target-dir`, an
arithmetic word before a quoted heredoc holding an apostrophe.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | Every AC met as written; R4-4's and R4-1's classes still open by siblings (R5-1, R5-2, R5-5) |
| Security | 25 | 17 | Five HIGH, three MEDIUM, all also on main or in earlier rounds; nothing laxer than main or round 4; the docs claim three of the classes closed |
| Test quality & test-first | 20 | 18 | Strict red then green, every red tree re-run; R5-1 to R5-6 have no negatives |
| Plan conformance | 10 | 9 | Everything done and logged; S28's exclusion-pathspec premise wrong; R5 findings not yet in Known gaps |
| Maintainability | 5 | 4 | `guards.py` keeps growing; `keep_from` now redundant with S26's arithmetic tracking |
| **Total** | 100 | **84** | **CHANGES_REQUESTED**: five HIGH findings open (all also on main), the docs overclaim |

### Fixes requested
By plan S29's round-5 rule none of these returns the intent to execution on its own (no regression, every AC met);
the human decides between the two paths. New Steps void the plan approval either way.
1. **Docs only (the rule's path):** name R5-1 to R5-8 in `docs/architecture.md` Known gaps for 0027 (R5-1 under "Git
   config keys and variables", R5-2 and R5-5 under M-7's whole-tree pathspecs, R5-3 with the static-parsing row and
   the `.aiops/` row's "none for the parsed forms", R5-4 and R5-7 with R4-4's `~/bin` forms), and correct the
   CHANGELOG's "Review round 4 fixes" bullets (gated globs, `git -C $(…)`, `GIT_CONFIG_*`).
2. **Or the small fixes, test-first:** R5-2 (exclusion-only = whole tree), R5-4 (`--target-directory` prefixes),
   R5-5 (`\` in the glob trigger), R5-1 (`include.*`, `includeIf.*`, `HOME=`, `XDG_CONFIG_HOME=` on gated git),
   R5-6 (drop `keep_from`); R5-3 (unknown cwd after `cd $(…)`) is the largest. Name what stays open as in 1.
3. LOW: the `GIT_CONFIG…=` false positive (match the command word's assignments, not any word), `restore --staged
   :/`, the `'$'` word in the message; the corpus test's `TMPDIR` dependence.

# Round 4 (61aeb01): CHANGES_REQUESTED, 78/100, answered by S26-S29

### Summary
S21-S25 close round 3's findings for every form they name, and for the nearby spellings all three reviewers probed:
S21's worktree, config, mirror, send-pack, fast-import and branch-deletion forms; S22's `--pathspec-from-file` in
every spelling and alias; S23's `/` in every spelling (`//`, `/.`, `/../`, `--directory=/`, `cd /`); S24's `$(…)`,
backticks and `$'…'`; S25's comment and heredoc forms (15 forms blocked that passed at round 3). The S25 re-verification
ran on 8e2dbcb (`make check` 902 twice on a quiet host, corpus unchanged, 808 end-to-end calls with 0 mismatches, the
Bash 3.2 image 74 tests OK); the verifier's `make check` at 61aeb01 is green (902), and test-first holds for S21-S25
(every red tree re-run, counts match the `Red:` lines). Nothing on the branch is laxer than main. The verifier found
every AC met as written; the reviewers found new routes, most of them also on main, and four dump forms that round 3
blocked:
- **R4-1 (all three):** main's refs still move, by routes S21 doesn't read: `--config-env=remote.<r>.fetch=V` and
  `GIT_CONFIG_COUNT/KEY_0/VALUE_0` (a fetch refspec from the environment), `git branch -m main x` then
  `git stash store` + `git stash branch main`, a commit on main in `git worktree add <dir> main` or in a clone pushed
  back, and `git rebase --update-refs`. Each was run for real; `git merge main` then brings in `approval_key_policy:
  any`. The docs' "read-only to the agent" overstates the guard.
- **R4-2 (security-reviewer, code-reviewer; confirmed):** S25 regressions: `echo $((1<<2))⏎set`, `((x<<1))⏎set`
  (a `<<` in arithmetic read as a heredoc), `echo $${ # <<'E'⏎set⏎E` (`$${` read as `${`), and
  `cat <<EOF⏎$\⏎(set)⏎EOF` (a continuation in an unquoted body) pass guard-bash.
- **R4-3 (all three, also on main):** a crafted stash (`stash store`, then `stash branch|apply --index|pop --index`)
  and an interactive rebase with a scripted editor bring another tree in unjudged.
- **R4-4 (security-reviewer, code-reviewer, also on main):** path words the guard doesn't expand: globs and braces in
  git paths (`git rm .aiop?/0001-csv-export/plan.md` staged the plan's deletion), `${x:-.aiops}` defaults, `xargs git
  rm`, `git -C $(…)`; `cp -rt ~/bin x` and `tar -xPf` write into `~/bin` in every repo.

**CHANGES_REQUESTED**, 78/100: two BLOCKER-rated routes (R4-1) and four HIGH findings; AC-2 and AC-3 partial.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `Plumbing.test_blocked_state_4` :3859, `test_substitution_in_a_path_word` :3890 (S24); `HumanOnlyEveryRepo.test_root_holds_everything` :1329 (S23); the earlier `Plumbing` tests. Open: globs, braces and `${x:-…}` in plumbing path words, `git -C $(…)` (R4-4) |
| AC-2 | ⚠️ partial | `HeadMoves.test_blocked` :3004, `test_main_moved_without_a_refspec` :3404 (S21), `test_pathspec_from_file` :3482 (S22); `HeadMovesRefs.test_revert` :3617, `test_ref_plumbing` :3656. Open: R4-1's routes to main, the crafted stash and scripted rebase (R4-3) |
| AC-3 | ⚠️ partial | `tests/test_core.py` `BashRule.test_env_dumps` :2177 (S25 cases :2141-2149, :2165-2170), `test_env_dump_scan_is_linear` :2227; `tests/test_shell_hooks.py` `EnvDumps` :3196. Open: the four S25 regressions (R4-2), a case arm inside an unquoted `$(…)` |
| AC-4 | ✅ met | `CaseFolding.test_shell_targets_fold` :3730; `tests/test_core.py` Lists and Rules cases |
| AC-5 | ✅ met | `HumanOnlyEveryRepo.test_blocked_without_aiops` :1284; `tests/test_rules.py` `Stages0026` |

### Security
Score 15/25. No decision is laxer than main; R4-2 is laxer than round 3's code. Every probe ran through the real hooks
in a throwaway state-4 repo and a plain repo with a fake `HOME`; chains marked "run for real" ran there only. CI reads
config from the base branch, so these routes beat the local guards, not the signed-approval audit.

BLOCKER:
- **[BLOCKER] R4-1a `lib/sdlc_engine/guards.py:2140`, `:2153` (also on main):** `--config-env=remote.self.fetch=V`
  (and its space form) and `GIT_CONFIG_COUNT`/`GIT_CONFIG_KEY_0`/`GIT_CONFIG_VALUE_0` set a refspec `-c` handling
  never sees; after `git remote add self .`, `V=+refs/heads/other:refs/heads/main git --config-env=… fetch self`
  moves main (run for real). → Read `--config-env` as `-c`; refuse `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_*`,
  `GIT_CONFIG_PARAMETERS` and `GIT_CONFIG` on a gated git command line.
- **[BLOCKER] R4-1b `guards.py:2128` (S21):** `git branch -m|-M|--move main x` removes main unjudged; `git stash
  store <commit-tree sha>` then `git stash branch main` recreates it anywhere (run for real). → The old name of a
  rename is deleted; `stash branch <name>` creates `<name>`.

HIGH:
- **[HIGH] R4-1c `guards.py:2089` (also on main):** a commit on main outside the session root: `git worktree add
  <dir> main` then a commit in `<dir>`, or `git clone`, `switch main`, commit and a plain `git push` back; and
  `git rebase --update-refs` (or `-c rebase.updateRefs`) rewriting `refs/heads/main` (all run for real). → Refuse
  `worktree add` of main and `--update-refs`, judge a push into the session repo, or name the routes and narrow the
  docs.
- **[HIGH] R4-2 `lib/sdlc_engine/core/rules/bash.py:341`, `:398-418`, `:222` (S25, regression against round 3):**
  `$((1<<2))`, `((x<<1))` and `$[1<<2]` mark a heredoc, so the next lines are text; `$${` counts as `${`, so `#`
  isn't a comment; `$\⏎(` in an unquoted body isn't joined. `set`, `export -p`, `declare -p`, `ps e` on the next line
  pass (confirmed by the orchestrator). → No heredoc inside `((`, `$((`, `$[`; consume `$$` before `${`; join a
  backslash-newline in an unquoted body.
- **[HIGH] R4-3 `guards.py:2458`, `:3293-3302` (also on main):** the guard reads only `git stash show` (stash^1 to
  stash): `git stash store $S; git stash branch y` moves HEAD unjudged, `stash apply|pop --index` staged
  `.aiops/config.json` and deleted `.github/workflows/aiops-gates.yml`. `GIT_SEQUENCE_EDITOR="sed -i '$a pick <sha>'"
  git rebase -i main` (and `-c sequence.editor=…`) brings another branch's config in: the editor names no file. →
  Refuse `stash store` and a scripted `rebase -i` editor while gated, or judge HEAD to `<stash>^1` and `^1` to `^2`.
- **[HIGH] R4-4 `guards.py:3147`, `:3639`, `:3209`, `:969` (also on main):** git paths aren't glob- or
  brace-expanded (`git rm -q .aiop?/0001-csv-export/plan.md` staged the deletion; `checkout-index -- .aiop[s]/…`,
  `{.aiops,x}/…`), `${x:-.aiops}` reads as empty (S24's check misses it), `xargs git rm|checkout-index|update-index`
  and `git -C $(…)` pass; `cp -rt ~/bin x` (a cluster ending in `t`) and `tar -xPf` (judged only with the gates) wrote
  into `~/bin` in a plain repo. → Expand globs and braces in git paths (or refuse them in gated writers), treat `${`
  as opaque in writing plumbing, parse a `t`-ending cluster, judge `tar -P` in every repo.

MEDIUM:
- **[MEDIUM] R4-5 `core/rules/bash.py` (open since round 3):** a case arm inside an unquoted `$(…)` (`echo $(case x
  in x)#<<'E'⏎set⏎E⏎;; esac)`), `time -p [[ a =~ ( # ) ]]; set`, and a ` EOF` line (leading space) ending a body early
  followed by an apostrophe hide a dump. The Known-gaps entry names only the double-quoted case and calls the early
  end safe.

LOW:
- `git stage --pathspec-from-file=…` (an alias of `add`) isn't in `PATHSPEC_FILE_SUBS`.
- `_long_is` (`guards.py:2083`) accepts a prefix without checking it is unique.
- False positives that block where bash runs nothing (`$(( (1) ))#`, `$[1]#`, `${x#$(set)}`).
- One CPU-timing growth test failed under three concurrent reviewers and passed twice alone.

### Plan conformance
S1-S25 are ticked, each with a Deviation-log row (29 rows, the S25 (Then) results at 61aeb01). The diff is 25 files,
each named in the Steps or under `.aiops/0026-*`. S10's push, PR and CI wait for the human (logged). The CHANGELOG and
`docs/architecture.md` say main's refs are read-only to the agent, which R4-1 contradicts.

### Test-first evidence
Every step has a red commit that touches only `tests/*` (S21 2e05044, S22 3b52fc2, S23 a98d953, S24 8b69845, S25
7c7ab86), followed by a green commit carrying `Red:` and `Green:` lines (9365134, be61e6c, 96225bc, 811b13e, 8e2dbcb)
that touches no test. The verifier re-ran every red tree: 35, 21, 14, 5 and 30 failures, each for the intended
reason, matching the `Red:` lines. `make check` at 61aeb01: 902 tests OK; `make build` passes with the known warnings.
Missing negatives: R4-1's routes, the arithmetic `<<`, `$${`, `$\` continuation, crafted stashes, scripted rebase
editors, globbed git paths.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 32 | AC-1, AC-4, AC-5 met for their named forms; AC-2 (R4-1, R4-3) and AC-3 (R4-2) partial |
| Security | 25 | 15 | Two BLOCKER routes to main, four HIGH; nothing laxer than main; R4-2 laxer than round 3 |
| Test quality & test-first | 20 | 18 | Strict red then green, every red tree re-run; the new routes have no negatives |
| Plan conformance | 10 | 9 | Everything done and logged; the docs' read-only claim overstated |
| Maintainability | 5 | 4 | `guards.py` and the lexer's growth; `_long_is` uniqueness |
| **Total** | 100 | **78** | **CHANGES_REQUESTED**: two BLOCKER, four HIGH, AC-2 and AC-3 partial |

### Fixes requested
For the human to decide (new Steps void the plan approval). Round 4 found routes mostly on main as well; the human may
fix them here or name them in Known gaps for 0027 and narrow the docs' claims:
1. **R4-2 (regression):** no heredoc inside arithmetic, `$$` before `${`, a continuation joined in an unquoted body.
2. **R4-1:** `--config-env` and `GIT_CONFIG_*` read or refused; `branch -m` of main a deletion; `stash branch <name>`
   a creation; `worktree add <dir> main` and `rebase --update-refs` refused; docs say what stays open.
3. **R4-3:** `stash store` and a scripted `rebase -i` editor refused while gated, or the stash judged against HEAD.
4. **R4-4:** globs, braces and `${…}` in gated git path words; `cp -…t`; `tar -P` in every repo; `git -C $(…)`.
5. **R4-5 and LOW:** fix, or name in Known gaps for 0027.

# Round 3 (a49ea3b): CHANGES_REQUESTED, 80/100, answered by S21-S25

### Summary
S16-S20 fix round 2's findings, and each fix holds under probing by all three reviewers: force-create then use (N-1),
newline-separated dumps (N-2), quoted heredoc bodies (N-3), plumbing paths from a subdirectory (N-4), abbreviated
options (N-5, 45 forms), `-a`/`--stdin` prefixes (N-6), `se\t` (M-6) and the listed writes to main's refs and replace
refs (M-8, 50+ forms). The S20 re-verification ran on 57c6ac7 (`make check` 898 twice, corpus unchanged, 575
end-to-end calls with 0 mismatches, the Bash 3.2 image 70 tests OK). Test-first holds for S16-S20 (red trees re-run).
Nothing on the branch is laxer than main. The reviewers found new routes, and one regression against round 2:
- **R3-1 (all three):** main's refs still move without a refspec on the command line: `git worktree add -B main <dir>
  other`, a configured `remote.<r>.fetch` refspec (`git remote add self .`, `git config remote.self.fetch …`, then
  `git fetch self`), `git remote add --mirror=fetch`, `git send-pack --force . other:refs/heads/main`,
  `git fast-import --force`; the configured route also writes `refs/replace/<main sha>`. A following
  `git reset --keep main` then brings another branch's `.aiops/config.json` in, run for real.
- **R3-2 (all three):** `--pathspec-from-file` path forms are never judged (also on main): `git checkout other
  --pathspec-from-file=f` writes other's config, `git rm --pathspec-from-file=f` deletes `plan.md`.
- **R3-3 (security-reviewer, confirmed):** `_holds_toolchain("/")` is false, so `cp -r stage/. /`, `tar -C /`,
  `rsync … /` and S18's `checkout-index -a --prefix=/t` reach `$HOME/bin`, `~/.ssh` and the plugin (also on main).
- **R3-4 (code-reviewer):** `--cacheinfo 100644,$(git hash-object -w …),.aiops/config.json` passes (since S6).
- **R3-5 (all three, regression against round 2):** S17's comment rule reads `#` as a comment where bash doesn't, or
  misses where bash does: `$(set)` after `#` in an unquoted heredoc body, `(true)#<<'E'⏎set⏎E`,
  `: ${x/ #/}; set`, `[[ a =~ ( #) ]]; set` pass guard-bash.

**CHANGES_REQUESTED**, 80/100: one BLOCKER (R3-1) and four HIGH findings (R3-2 to R3-5); AC-1, AC-2 and AC-3 partial.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `Plumbing` :3664, :3682, :3695, :3754 (`test_paths_from_a_subdirectory`), :3790, :3821 (`test_abbreviated_options`), :3852. Open: `$(…)` inside a `--cacheinfo` word (R3-4), a root prefix (R3-3) |
| AC-2 | ⚠️ partial | `HeadMoves` :2963, :2989, :3083 (S16 cases :3112-3131), :3221, :3261 (`test_main_refs_are_read_only`), :3363 (`test_replace_objects_ignored`); `HeadMovesRefs` :3422, :3461. Open: main moved by `worktree add -B` or configured refspecs (R3-1), `--pathspec-from-file` (R3-2) |
| AC-3 | ⚠️ partial | `tests/test_core.py` `BashRule` :2162, :2172, :2183, :2212; `tests/test_shell_hooks.py` `EnvDumps` :3196. N-2, N-3 and M-6 met. Open: the comment-rule forms (R3-5), an apostrophe in an unquoted heredoc body (R3-6) |
| AC-4 | ✅ met | `CaseFolding` :3535, :3558, :3594; `tests/test_core.py` :212, :576, :2002 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` :1284, :1294, :1303; `PromptAndSessionHooks` :899; `tests/test_rules.py` `Stages0026` :395 |

### Security
Score 17/25. No decision is laxer than main; R3-5 is laxer than round 2's code. Every probe ran through the real hooks
in a state-4 repo and a plain repo, and each chain was also run for real with a fake `HOME`.

BLOCKER:
- **[BLOCKER] R3-1 `lib/sdlc_engine/guards.py:2023` `_ref_destinations` (S20):** refs written without a refspec on
  the command line aren't destinations: `git worktree add -B main <dir> other` (then `worktree remove --force`), a
  configured `remote.<r>.fetch|push` (`git config remote.self.fetch +refs/heads/other:refs/heads/main`, or
  `…:refs/replace/<main sha>`) followed by a plain `git fetch self`, `git remote add --mirror=fetch`, `git send-pack
  --force . other:refs/heads/main`, `git fast-import --force` with `reset refs/heads/main`. Each is allowed, and
  `git reset --keep main` / `git merge main` then pass with `approval_key_policy: any` in HEAD (S15 trusts main by its
  commit). `git branch -D main` passes alone, so `-b main` works after it. The docs say main's refs are "read-only to
  the agent" (`docs/architecture.md` threat model, `CHANGELOG.md:95`), which overstates it. → Refuse `worktree add
  -b|-B <main>`, `git config` writes of `remote.*.fetch|push|mirror`, `remote add --mirror`, `send-pack` and
  `fast-import` with a main or replace destination (or any, fail-closed), and the deletion of main; or judge a
  refspec-less fetch by the remote's configured refspecs.

HIGH:
- **[HIGH] R3-2 `guards.py:2113` `_head_target` (also on main):** `--pathspec-from-file` returns "the path form" and
  nothing reads the file: `git checkout other --pathspec-from-file=f`, `git restore --source=other …`,
  `git reset other …`, `git stash push …`, and `git rm --pathspec-from-file=f` (deletes `plan.md`, where a plain
  `git rm` of it is G-ART-08). With `hash-object -w`, `mktree`, `commit-tree` and `branch`, no donor branch is needed.
  The abbreviated `--pathspec-f=` is refused (S19), so the full spelling is laxer than its abbreviation. → When gated,
  refuse `--pathspec-from-file` (any spelling, `=-` included) for checkout, restore, reset, rm, add, stash and commit,
  or read the file within a bound and judge its paths as named ones.
- **[HIGH] R3-3 `guards.py:835` `_holds_toolchain` (also on main):** `home.startswith(real + "/")` compares with `"//"`
  when `real` is `/`, so the root never holds the home directory: `cp -r stage/. /` wrote `$HOME/bin/ssh-keygen`,
  `tar -xf x.tar -C /`, `unzip -o x.zip -d /`, `rsync -a stage/ /`, and S18's `git checkout-index -a -f --prefix=/t`
  (`_prefix_dir` returns `/`) wrote `$HOME/bin/git`. The same route reaches `~/.ssh`, `~/.claude` and the installed
  plugin's hooks. → Compare with `real.rstrip("/") + "/"` and pin the forms.
- **[HIGH] R3-4 `guards.py:3009` `_plumbing_targets` with `shell.tokenize` (since S6):** `git update-index --add
  --cacheinfo 100644,$(git hash-object -w src/app.py),.aiops/config.json` exits 0 in state 4 (the three-word form
  too): the tokenizer cuts the word at `$(`, so the path is a separate word. `$s`, backticks and a literal sha are
  blocked. → Refuse a gated git word split at `$(`, or judge the word's literal tail.
- **[HIGH] R3-5 `lib/sdlc_engine/core/rules/bash.py:205` the comment rule (S17, regression against round 2):** in an
  unquoted heredoc body, `# $(set)` and ``x #`export -p` `` pass (bash runs the substitution); `(true)#<<'E'⏎set⏎E`
  and `true&&(:)#<<'E'⏎ps eww 1⏎E` pass because bash reads `#` after a subshell's `)` as a comment while the lexer
  drops the next lines as a body; `: ${x/ #/}; set`, `echo ${x:-a #}; export -p` and `[[ a =~ ( #) ]]; set` pass
  because the lexer reads a comment inside `${…}` and `[[ … ]]`. → No comment rule inside a heredoc body, inside
  `${…}` or `[[ … ]]`; `#` after a subshell's `)` is a comment (not after `$(…)`, `$((…))`, `<(…)`, `a=(…)`).

MEDIUM:
- **[MEDIUM] R3-6 (since S14):** an unquoted heredoc body is lexed as commands, so an apostrophe hides what follows
  (`cat <<EOF⏎it's $(set)⏎EOF` passes) and a body line that is just `set` or `export` is blocked though bash runs
  nothing. → Scan an unquoted body for `$(…)` and backticks only.

LOW:
- G-GATE-06's commit-message file (also on main): `git commit -Fmsg.txt`, `-aF msg.txt`, `--fil=msg.txt`,
  `-F - < msg.txt` with an approval trailer pass. → `_long_opts` for commit, split short clusters, refuse `-F -`.
- Quoted heredoc bodies a shell runs (`bash <<'E'⏎set⏎E`, `sh -s`, `source /dev/stdin`, `cat <<'E' | sh`): the
  documented `bash < file` class, not yet named for dumps. → Known gaps.
- `git switch -C Side && git reset --soft side~1`: harmless on Linux, N-1 on APFS/NTFS (S16's probe is literal).
- `tests/test_guards.py:3391` sets `os.environ` without restoring it (the file's existing pattern).
- Two CPU-timing growth tests (`test_env_dump_scan_is_linear`, `test_engine_sh_mentions_are_linear`) failed once on
  a host loaded by three reviewers (609 s); both passed alone twice. Re-run `make check` on a quiet host before the PR.

Fail-closed and bounds hold: `_git_bounded` runs with `GIT_NO_REPLACE_OBJECTS=1` and without the hook's
`GIT_*_PATHSPECS`, the new probes are deadline-bound, S17's heredoc index is linear (five growth shapes), and S19's
expansion is one pass with a fixed table per word.

### Plan conformance
S1-S20 are ticked, each with a Deviation-log row (22 rows plus the S20 (Then) results, a49ea3b). The diff since round 2
is 10 files, all in scope; the whole diff is 25 files, each named in the Steps or under `.aiops/0026-*`. The S19 and
S20 green commits change tests (a replaced case, a narrowed env assertion), both logged. Not logged as a risk: S20's
"closed for the forms git offers" (R3-1 shows otherwise). S10's push, PR and CI wait for the human (logged).

### Test-first evidence
Every step has a red commit that touches only `tests/*` (S16 5457f15, S17 5266ad8, S18 33732aa, S19 b3e4597, S20
c2746a2), followed by a green commit carrying `Red:` and `Green:` lines (bdf490f, d6c02c4, 946d970, ec5bd52, 57c6ac7).
The verifier and the code-reviewer re-ran the red trees: S16 6 failures, S17 42, S18 9, S20 55, each red for the
intended reason (S18's and S20's counts differ from the commit messages' 13 and 53; each test was red). `make check`
at a49ea3b: 898 tests OK, no skips (verifier); `make build` passes with the known warnings. Missing negatives:
`worktree -B main`, configured refspecs, `--pathspec-from-file`, a root prefix, `$(…)` in `--cacheinfo`, the
comment-rule forms.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 32 | AC-4 and AC-5 met; AC-1 (R3-3, R3-4), AC-2 (R3-1, R3-2) and AC-3 (R3-5, R3-6) partial |
| Security | 25 | 17 | One BLOCKER, four HIGH; nothing laxer than main; R3-5 laxer than round 2; fail-closed and bounds hold |
| Test quality & test-first | 20 | 18 | Strict red then green, re-verified; the new routes have no negatives |
| Plan conformance | 10 | 9 | Everything done and logged; S20's closure claim overstated |
| Maintainability | 5 | 4 | `guards.py` and `_check_command` growth; a test that leaks `os.environ` |
| **Total** | 100 | **80** | **CHANGES_REQUESTED**: one BLOCKER, four HIGH, three ACs partial |

### Fixes requested
For the human to decide (new Steps void the plan approval):
1. **R3-1:** refuse `worktree add -b|-B <main>`, `git config` writes of `remote.*.fetch|push|mirror`,
   `remote add --mirror`, `send-pack`/`fast-import` writing main or replace refs, and deleting main; or judge a
   refspec-less fetch by its configured refspecs. Correct the docs' "read-only to the agent".
2. **R3-2:** refuse `--pathspec-from-file` when gated (checkout, restore, reset, rm, add, stash, commit), or read and
   judge it within a bound.
3. **R3-3:** `_holds_toolchain` treats `/` as holding everything; pin `cp`/`tar`/`unzip`/`rsync`/`checkout-index` into
   `/`.
4. **R3-4:** refuse a gated plumbing word split at `$(`.
5. **R3-5, R3-6:** the comment rule off inside heredoc bodies, `${…}` and `[[ … ]]`, on after a subshell's `)`; an
   unquoted body scanned for substitutions only.
6. **LOW:** fix, or name in Known gaps for 0027 (G-GATE-06's `-F` forms, shell-fed heredocs, the case-variant branch).

# Round 2 (44a4a58): CHANGES_REQUESTED, 77/100, answered by S16-S20

### Summary
S11-S15 fix round 1's findings, and each fix holds under probing: `<ref> --` (H-1), `-p` and `reset <rev> .` (M-2),
case-variant artifacts (H-2), quoted `set` (H-5), the missed dump positions (M-4), compound commands ending on main
(M-1) and main trusted by its commit (M-3). `make check` is green (893 tests, no skips), the 911-entry corpus replays
unchanged, test-first holds for S11-S15 (three red commits re-run against their red code), and nothing is laxer than
main. The verifier found every AC met. The code-reviewer and security-reviewer found new routes and one new false
positive:
- **N-1 (code-reviewer):** S15 is laxer than round 1: `git switch -C side && git revert --no-edit side` and
  `git checkout -B side && git reset --soft side~1` (an existing `side`) pass, because a force-create at HEAD counts
  as moving nothing, yet it moves `side`, which later segments read.
- **N-2 (code-reviewer, confirmed):** dumps on their own line pass guard-bash in every repo (`true⏎set`,
  `echo hi⏎export -p`): the scan reads the whitespace-folded command, so newlines are gone (since S7).
- **N-3 (code-reviewer, confirmed):** quoted heredoc bodies are scanned as commands: Claude Code's usual
  `git commit -m "$(cat <<'EOF' … EOF)"` and `gh pr create --body "$(cat <<'EOF' …)"` are blocked with G-ENV-03 when the
  text holds `` `set` `` or `(set)`, in every repo, with no allowance.
- **N-4 (security-reviewer):** plumbing paths are resolved from git's cwd, but git reads `--cacheinfo` paths and
  `checkout-index` prefixes from the work-tree top: `cd src && git checkout-index -f --prefix=.aiops/ ../config.json`,
  `git -C src update-index --add --cacheinfo …,.github/workflows/aiops-gates.yml`, and
  `git -C src checkout-index -f --prefix=$HOME/bin/ ../README.md` pass.
- **N-5 (security-reviewer):** git accepts any unique prefix of a long option; the new parsers test exact spellings:
  `--cachei=…`, `--index-i`, `--stdi`, `--al`, `--pre=$HOME/.ssh/`, `update-ref --std`, `switch --force-c`,
  `checkout --orph`, `revert --mainl=2` pass while the full spellings are blocked.
- **N-6 (both):** H-3 is fixed for named paths only: `checkout-index -a`/`--stdin` with an outside `--prefix` pass in a
  repo without `.aiops/`.

**CHANGES_REQUESTED**, 77/100: five HIGH findings (N-1 to N-5; N-6 rated HIGH by one reviewer, MEDIUM by the other),
AC-1, AC-2 and AC-3 partial.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ⚠️ partial | `tests/test_guards.py` `Plumbing` (`test_blocked_state_4` :3461, `test_read_only_forms_pass` :3479, `test_opaque_and_bypass_forms` :3492, `test_prefix_without_aiops` :3550, `test_lock` :3581): every AC form blocked with its id, `Procedure:` and `sdlc why`. Open: subdirectory path bases (N-4), abbreviated options (N-5), `-a`/`--stdin` with an outside prefix (N-6) |
| AC-2 | ⚠️ partial | `HeadMoves` (`test_blocked` :2963, `test_allowed` :2989, `test_bypass_forms` :3012, `test_patch_and_pathspec_from_a_revision` :3042, `test_compound_commands_ending_on_main` :3083, `test_main_trusted_by_its_commit` :3113, `test_unknown_ref_blocked` :3159, `test_lookup_failure_fails_closed` :3169), `HeadMovesRefs` (`test_revert` :3219, `test_ref_plumbing` :3258, `test_locked_states` :3293). Open: a force-create of an existing branch before revert/reset (N-1), `--force-c`, `--orph`, `--mainl=` (N-5) |
| AC-3 | ⚠️ partial | `tests/test_core.py` `BashRule.test_env_dumps` :2147, `test_env_dump_positions` :2157, `test_env_dump_not_allowable` :2168, `test_env_dump_nesting_is_bounded` :2175, `test_env_dump_scan_is_linear` :2197; `tests/test_shell_hooks.py` `EnvDumps` :3196. Open: newline-separated dumps pass (N-2), quoted heredoc bodies blocked (N-3), `se\t` (M-6) |
| AC-4 | ✅ met | `CaseFolding` (`test_shell_targets_fold` :3332, `test_edit_write_fold` :3355 with S12's case variants, `test_exemptions_stay_literal` :3391); `tests/test_core.py` `Rules.test_case_variants` :576, `Lists.test_secret_and_protected_fold` :212, `BashRule.test_scan_folds_case` :2002 |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` (:1284, :1294, :1303) through `hooks/engine.sh` from a plain repo; `PromptAndSessionHooks.test_hook_only_commands_blocked_without_aiops` :899; `tests/test_rules.py` `Stages0026` :395 |

### Security
Score 16/25. No decision is laxer than main (the security-reviewer ran every probe batch against `git archive main`
too); N-1 is laxer than round 1's code, not than main.

HIGH:
- **[HIGH] N-1 `lib/sdlc_engine/guards.py` `_head_target`/`_incoming_head` (S15):** `-C`/`-B`/`--force-create` with no
  start point counts as moving nothing, so `git switch -C side && git revert --no-edit side`,
  `git checkout -B side && git reset --soft side~1`, `git checkout -B side; git reset --hard side~1` pass (blocked at
  round 1). → mark refs moved for a force-create of an existing branch; pin the forms as blocked.
- **[HIGH] N-2 `lib/sdlc_engine/core/rules/bash.py` `_env_dump`/`_dump_block(c)`:** `c` folds newlines, so the lexer's
  `\n` → `;` never runs: `true⏎set`, `echo hi⏎export -p`, `cd /tmp⏎ps eww 1` exit 0 through `guard-bash.sh`.
  → lex the raw command (the 65,536-byte cap still first); add newline cases to `test_env_dumps` and the growth test.
- **[HIGH] N-3 same scanner (a false positive):** heredoc bodies are lexed as commands, so
  ``git commit -m "$(cat <<'EOF'⏎fix(core): refuse a bare `set`⏎EOF⏎)"``, `… (set) case …`, and
  ``gh pr create --body "$(cat <<'EOF'⏎- refuse `ps e` dumps⏎EOF⏎)"`` get G-ENV-03 in every repo, no allowance.
  → skip quoted-delimiter heredoc bodies (the gate guard's heredoc pre-pass is linear, 0025); pin them as allowed.
- **[HIGH] N-4 `guards.py:2716`, `:2726`, `:2739-2745`, `:3078-3083`, `:3172`:** `--cacheinfo` paths and
  `checkout-index` names are resolved from git's cwd; git reads `--cacheinfo` from the top, and `checkout-index`
  writes `<top>/<prefix><index path>`. Allowed: `cd src && git checkout-index -f --prefix=.aiops/ ../config.json`,
  `cd src && git update-index --add --cacheinfo 100644,<sha>,.aiops/config.json` (then `git checkout -- .`),
  `git -C src update-index --add --cacheinfo …,.github/workflows/aiops-gates.yml`,
  `git -C src checkout-index -f --prefix=$HOME/bin/ ../README.md`. → resolve against the work-tree top; add
  `cd src &&` and `git -C src` cases.
- **[HIGH] N-5 `guards.py:2700-2750`, `:1688`, `:1861`, `:1929`, `:1953`:** unique prefixes of long options
  (gitcli(7)) pass the exact-string parsers: `update-index --cachei=…,.aiops/config.json`, `--index-i < f`,
  `--stdi < f`, `--ag`; `checkout-index --al -f`, `--pre=$HOME/.ssh/ src/app.py` (both repos), `--stdi < f`;
  `update-ref --std < f`; `switch --force-c clean other`; `checkout --orph zz other`; `revert --mainl=2 <merge>`
  (diffed against parent 1). → expand a `--xyz` word to the long option it uniquely prefixes (a per-subcommand
  table) before parsing; refuse an ambiguous prefix of a value-taking or input-reading option.
- **[HIGH/MEDIUM] N-6 `guards.py:3078-3083` (S13):** `whole`/`opaque` forms have no named targets:
  `git checkout-index -a -f --prefix=$HOME/.ssh/`, `-fa --prefix=$HOME/bin/`, `--all --prefix=<plugin root>/`,
  `git ls-files | git checkout-index --stdin --prefix=$HOME/bin/` pass in a repo without `.aiops/`. → judge the prefix
  directory itself through `_write_safety_problem` in every repo.

MEDIUM:
- **[MEDIUM] M-6 `core/rules/bash.py:427`:** the hint replaces a literal `\t`/`\n` everywhere (for `$'…'`), so
  `se\t | grep KEY`, `expor\t -p`, `\typeset -x` pass (`s\et` is blocked). → OR the hint over both forms, or replace
  only inside `$'…'`.
- **[MEDIUM] M-7 `guards.py:2210` (`WHOLE_TREE_RE`), on main too:** `git checkout other -- .//`, `-- ./.`,
  `-- "$PWD"`, `-- <repo root>`, `git restore -s other -- .//` bring another branch's config in (Known gaps names only
  `..`). → the pathspec-limited diff S11 gave `reset`, or normalise the pathspec.
- **[MEDIUM] M-8 `guards.py:1826` (`_main_commits`), `_git_bounded`:** two calls defeat main trust:
  `git update-ref refs/heads/main other`, `git branch -f main other`, `git fetch . other:refs/remotes/origin/main` or
  `git replace main other`, then `git reset --keep main`; and `git replace HEAD other`, then
  `git reset && git checkout -- .`. "Trusted by its local refs" is documented for merges; `replace` isn't. → refuse
  writes to the main refs and `refs/replace/*` and set `GIT_NO_REPLACE_OBJECTS=1`, or name them in Known gaps.

LOW:
- `Write .aiops/0001-csv-export/plan.md.` / `plan.md ` (Win32 strips trailing dots and spaces), 8.3 names
  (`AIOPS~1`), NTFS `::$DATA`.
- Dump wrappers `setsid`, `ionice`, `taskset 1`, `chrt -o 0`, `exec -a x`, `find … -exec ps e \;`,
  `script -qc 'ps e' /dev/null`; `declare -g`, `typeset -g`, `{set,}`; `f() { set; }; f`; `readonly -p`.
- Git writers with an output path, on main too: `git diff --output=`, `git log --output=`, `git archive -o`,
  `git format-patch -o .aiops/`, `git bundle create .aiops/x`, `git merge-file .aiops/config.json a b`.
- `git reset HEAD~0 .` gets G-FILE-02 (stricter, harmless); chained `-c alias` (listed in Known gaps);
  `_human_only`'s unused parameters; `guards.py` at 3,249 lines.

Fail-closed and bounds hold: the diffs, `ls-files`, `for-each-ref`, `_main_commits` and revert's lookups are strict
(G-FAIL-03), the `rev-parse` probes end in "unknown ref", every lookup takes the 5 s deadline's remainder and the 10 s
watchdog applies; `_env_dump` is one linear pass per text with nested text capped (G-FAIL-05); folded globs compile
once per entry under the per-entry deadline. No unbounded new loop.

### Plan conformance
S1-S15 are ticked, each with a Deviation-log row (17 rows), and S15's "Then" ran on 298e296 (results row 44a4a58:
`make check` 893 twice, corpus unchanged, 295 end-to-end calls with 0 mismatches, latency within about 1.3% of main,
the Bash 3.2 image 65 tests OK). The diff is 25 files, each named in the Steps or under `.aiops/0026-*`. S10's push,
PR and CI wait for the human (logged). Not logged as a risk: S15's reasoning that a force-create at HEAD moves nothing
(N-1). LOW: S7's green commit narrows `Coverage.test_only_heuristic_rules_consult_allowances` (logged, exactly one
exemption, asserted).

### Test-first evidence
Every step S1-S9 and S11-S15 has a red commit that touches only `tests/*` (S11 17cfa92, S12 e76d466, S13 cb6e9b6,
S14 2bbcbc0, S15 e41360d, and round 1's nine), followed by a green commit carrying `Red:` and `Green:` lines. The
verifier re-ran S13, S14 and S15's red commits against their red code in scratch worktrees: 6, about 40 and 12
failures, as expected. `make check` at 44a4a58: 893 tests OK, no skips; `make build` passes with the known warnings.
Missing negatives: force-create then use, newline-separated dumps, quoted heredoc bodies, subdirectory plumbing
paths, abbreviated options, `-a`/`--stdin` with an outside prefix.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | AC-4 and AC-5 met; AC-1 (N-4, N-5, N-6), AC-2 (N-1, N-5) and AC-3 (N-2, N-3) partial |
| Security | 25 | 16 | Five HIGH routes; nothing laxer than main; fail-closed and bounds hold |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; the new routes have no negatives |
| Plan conformance | 10 | 9 | Everything done and logged, but N-1's rationale isn't a logged risk |
| Maintainability | 5 | 4 | `_human_only`'s unused parameters; `guards.py` and `_check_command` growth |
| **Total** | 100 | **77** | **CHANGES_REQUESTED**: five HIGH findings, three ACs partial |

### Fixes requested
For the human to decide (new Steps void the plan approval):
1. **N-1:** a force-create of an existing branch marks refs moved.
2. **N-2, N-3, M-6:** the dump scan lexes the raw command (newlines kept), skips quoted heredoc bodies, and reads the
   `\t`/`\n` hint over both forms.
3. **N-4, N-6:** plumbing paths resolved from the work-tree top; `-a`/`--stdin` judge the prefix directory itself.
4. **N-5:** long-option prefixes expanded before parsing, ambiguous ones refused.
5. **M-7, M-8 and the LOW items:** fix, or name in Known gaps for 0027.

# Round 1 (e3d9e5e): CHANGES_REQUESTED, 77/100, answered by S11-S15

### Summary
S1-S10 add the five 0006 gaps' checks, test-first, and `make check` is green (888 tests, no skips; the 911-entry
corpus replays unchanged; no decision is laxer than main). The reviewers found ways around three requirements and one
new false positive that every user of the plugin would meet:
- **H-1 (all three reviewers):** `git checkout other --`, `git switch other --`, `git reset --soft other --` pass
  R-2: a trailing `--` with no path after it is taken as the path form.
- **H-2 (code-reviewer and security-reviewer):** `Write .aiops/0001-csv-export/PLAN.md` and
  `Write .aiops/0001-CSV-EXPORT/plan.md` skip the artifact checks, so on APFS/NTFS the agent could forge `status:` and
  `approved-*` (R-4; CI's signed audit still stops it).
- **H-3 (security-reviewer):** `git checkout-index --prefix=$HOME/.ssh/ …` (or `~/bin`, the installed plugin) writes
  outside the repo unchecked: paths outside the repo are dropped, and plumbing is judged only with the gates (R-1).
- **H-5 (code-reviewer, confirmed):** guard-bash's dump scan reads the quote-stripped command, so `echo 'step one;
  set'`, `git commit -m "fix: handle the (set) case"` and `python3 -c "print(set([1, 2]))"` are blocked with G-ENV-03
  in every repo, with no allowance (R-3, "no new false positives").

**CHANGES_REQUESTED**, 77/100: four HIGH findings, AC-2, AC-3 and AC-4 partial.

### Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 | ✅ met | `tests/test_guards.py` `Plumbing` (:3287; `test_blocked_state_4` :3304, `test_read_only_forms_pass` :3322, `test_opaque_and_bypass_forms` :3335, `test_lock` :3357). The six AC forms get G-ART-08/G-FILE-03 with `Procedure:` and `sdlc why`; probes also block `--chmod`, `--assume-unchanged`, `--skip-worktree`, `.AIOPS/…`, `--cacheinfo=…`. The `--prefix` route outside the repo (H-3) is beyond the AC's forms |
| AC-2 | ⚠️ partial | `HeadMoves` (:2939; `test_blocked` :2962, `test_allowed` :2988, `test_bypass_forms` :3011, `test_unknown_ref_blocked` :3031, `test_lookup_failure_fails_closed` :3041), `HeadMovesRefs` (:3074). The AC's forms pass their tests, but `<ref> --` (H-1), `reset <ref> .`/`-p` (M-2) get around it, and compound commands ending on main are refused (M-1) |
| AC-3 | ⚠️ partial | `tests/test_core.py` `BashRule.test_env_dumps` :2139, `test_env_dump_positions` :2149, `test_env_dump_not_allowable` :2160, `test_env_dump_scan_is_linear` :2167; `tests/test_shell_hooks.py` `EnvDumps` :3192; `EverydayCommands` :1672. The listed forms behave, but quoted text is scanned as commands (H-5) |
| AC-4 | ⚠️ partial | `CaseFolding` (:3186; `test_shell_targets_fold` :3202, `test_edit_write_fold` :3225, `test_exemptions_stay_literal` :3234); `tests/test_core.py` `Lists.test_secret_and_protected_fold` :212, `Rules.test_case_variants` :576, `BashRule.test_scan_folds_case` :2002. A case variant under a lower-case `.aiops/` is open (H-2) |
| AC-5 | ✅ met | `HumanOnlyEveryRepo` (:1243; through `hooks/engine.sh` from a sibling plain repo), `PromptAndSessionHooks.test_hook_only_commands_blocked_without_aiops` :898, `tests/test_rules.py` `Stages0026` :395; the typed setup command unchanged (`test_shell_hooks.py:705`). The security probes also block the AC-5 forms outside any git repo |

### Security
Score 16/25. No decision is laxer than main (every bypass below also passes on main; corpus parity green).

HIGH:
- **[HIGH] H-1 `lib/sdlc_engine/guards.py:1823` (`_head_target`): `"--" in rest` → the path form even with no path
  after `--`.** Git reads `<ref> --` as the ref form. Allowed: `git checkout other --`, `git checkout -f other --`,
  `git switch other --`, `git checkout -b x other --`, `git checkout --detach other --`, `git reset other --`,
  `git reset --soft|--keep other --`, `git -c alias.sw=checkout sw other --`. G-BASH-04 catches only `--hard`.
  → take the path form only when a word follows `--`; add the forms to `HeadMoves.test_bypass_forms`.
- **[HIGH] H-2 `guards.py:157-168` (`check_edit`): case variants of an artifact under a lower-case `.aiops/`.**
  `ARTIFACT_RE` is literal and the folded G-ART-01 check skips paths starting `.aiops/`, so
  `Write .aiops/0001-csv-export/PLAN.md` or `.aiops/0001-CSV-EXPORT/plan.md` falls into the `.aiops/` exemption, in
  every state (the lower-case path gets G-GATE-04). `docs/architecture.md:148` still says "none for Edit/Write".
  → match `ARTIFACT_RE`/`INTENT_TREE_RE` on the folded path; a case variant of an artifact → G-ART-01 (or
  `check_artifact` under the canonical path); add `PLAN.md` and `0001-CSV-EXPORT` cases.
- **[HIGH] H-3 `guards.py:3037` (plumbing targets): `checkout-index --prefix` outside the repo.** Targets that resolve
  outside the repo are dropped, and plumbing is judged only with the gates. Allowed:
  `git checkout-index -f --prefix=$HOME/.ssh/ src/app.py`, `--prefix=$HOME/bin/`, `--prefix=<plugin dir>/`; the
  equivalent `cp` gets G-SEC-01/G-TOOL-04. → route prefix-joined targets through the outside-repo write checks
  (secret-paths, toolchain, plugin) in every repo, or refuse an absolute or `..` prefix.
- **[HIGH] H-4 `git read-tree <tree>` without `-u` (security-reviewer).** It replaces the index (a `reset --mixed`),
  so `git read-tree other` then `git checkout -- .` brings `other`'s config in; `--prefix=.aiops/0002-x/` stages
  artifacts. **Already decided:** the human accepted this route as a Known gap for 0027 (plan stress-test decision 3;
  `docs/architecture.md` Known gaps "Git commands"). Recorded, not counted against the verdict; the human may move it
  into this round.

MEDIUM:
- **[MEDIUM] M-1 `guards.py:2639`, `:2723`, `:1928` (`head_moved`): every HEAD_MOVERS segment marks refs moved,
  including ones that move nothing, and `refs_moved` runs before the main trust.** New false positives (G-FILE-06):
  `git reset --hard && git switch main`, `git checkout -- src/app.py && git checkout main`,
  `git switch -c y && git reset --hard origin/main`, `git branch -D old && git switch main`. Not in the Risks or the
  CHANGELOG. → set `head_moved` only when the segment has a target.
- **[MEDIUM] M-2 `guards.py:1823`, `:1831`: `reset <ref> <whole-tree pathspec>` and `-p`/`--patch`.**
  `git reset other .`, `git reset other -- . && git checkout -- .`, `yes | git checkout -p other`,
  `yes | git reset -p other`, `git restore -p -s other` (on main too; not in Known gaps). → G-FILE-02 (or the
  pathspec-limited diff) for `reset <rev> <pathspec>`; `-p` with a revision → that revision's target.
- **[MEDIUM] M-3 `guards.py:1804`, `:1930`: main is trusted by the ref's name, not what it resolves to.** After
  `git tag main other` (allowed), `git reset --keep main`, `git update-ref HEAD main` resolve to `refs/tags/main` first.
  → compare the resolved sha with `refs/heads/<main>` / `refs/remotes/origin/<main>`, or pass qualified refs.
- **[MEDIUM] M-4 `lib/sdlc_engine/core/rules/bash.py:119`, `:124` (`_env_dump`): missed command positions.**
  `set>/tmp/f`, `export>f`, `time set`, `coproc set`, `case x in x) set;; esac`, `command -p set`, `sh -c -- set`,
  and wrappers (`nohup`, `nice`, `timeout 5`, `stdbuf`, `xargs`, `watch`) before `ps e`. → split stuck redirections,
  add the keywords and wrappers, or name them in Known gaps.
- **[MEDIUM] M-5 (pre-existing, out of scope) `guards.py:138-140`:** `check_edit` returns None when the session repo
  has no `.aiops/`, even for another initialized repo's `.aiops/0001-*/spec.md`. → a follow-up intent.

LOW:
- **[LOW] `guards.py:1899`:** `update-ref refs/heads/FEAT/0001-csv-export other` (a case variant of HEAD's branch)
  passes. → compare folded, or `rev-parse --symbolic-full-name`.
- **[LOW]** `git bisect start other HEAD` checks out commits unchecked. → a HEAD mover, or refused when initialized.
- **[LOW]** `_git_bounded` should unset `GIT_LITERAL_PATHSPECS`/`GIT_*_PATHSPECS` so `:(icase)` is read as magic.
- **[LOW]** `declare -fx` and `declare --` are refused (stricter, not environment).
- **[LOW]** `-c alias.a=b -c alias.b=update-index a …`: one alias level only; note it in Known gaps.
- **[LOW]** `_ref_move`'s `symbolic-ref -q HEAD` failure reads as "not HEAD's branch" (not forcible in practice).

Fail-closed and bounds hold: the diffs, `ls-files`, `for-each-ref` and `rev-list --parents` are strict (G-FAIL-03),
every timeout raises under the 5 s deadline and 10 s watchdog, an unresolved ref is refused, `_env_dump` takes
0.002-0.025 s on 60 KB adversarial inputs, and folded globs compile under the per-entry deadline.

### Plan conformance
S1-S10 are ticked; the 24 changed files match the Steps plus the two ADRs drafted with the spec. The Deviation log
has 11 rows and covers the S2 `_is_path` cwd change, S7's token walk and the `Coverage` test exemption (LOW,
acceptable: exactly one direct `_block("G-ENV-03"` inside `_dump_block`, asserted), S5's byte-count fix, and S10's
push/PR/CI after the review. Not logged: M-1's compound-command false positives. `_human_only`'s unused `cmd` and
`hook_sh` parameters (logged in S1) remain.

### Test-first evidence
Every step S1-S9 has a red commit that touches only `tests/*` (17a4cf9, 077e8f4, 7710728, 690c36a, 8e5095e,
eb91556, 5461874, 865121b, bd6f0b1), followed by a green commit carrying `Red: <sha>` and `Green: make check OK (n)`.
The verifier re-ran three red commits in scratch worktrees against their red code: S2 077e8f4 (18 failures), S6
eb91556 (23 failing subtests), S7 5461874 (52 failing subtests); the pins passed at red as planned. `make check` at
e3d9e5e: 888 tests OK, no skips (verifier and code-reviewer); `make build` passes with the known warnings. Missing
negative cases: `<ref> --`, case-variant artifact paths, quoted `set`.

### Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 31 | AC-1 and AC-5 met; AC-2 (H-1, M-1, M-2), AC-3 (H-5) and AC-4 (H-2) partial |
| Security | 25 | 16 | H-1, H-2, H-3 open; H-4 decided by the human for 0027; nothing laxer than main |
| Test quality & test-first | 20 | 17 | Strict red then green, re-verified; the bypass and false-positive negatives are missing |
| Plan conformance | 10 | 9 | Everything done and logged but M-1 |
| Maintainability | 5 | 4 | `_human_only`'s unused parameters; `_check_command` keeps growing |
| **Total** | 100 | **77** | **CHANGES_REQUESTED**: four HIGH findings, three ACs partial |

### Fixes requested
New plan Steps (they void the plan approval, so the human re-approves), each test-first:
1. **H-1:** `<ref> --` with no path is the ref form (switch, checkout, reset, alias forms).
2. **H-2:** case variants of `.aiops/<id>/*.md` in `check_edit` → G-ART-01; `docs/architecture.md:148` corrected.
3. **H-3:** `checkout-index --prefix` targets outside the repo judged by the outside-repo write checks in every repo
   (or an absolute/`..` prefix refused).
4. **H-5:** `_env_dump` sees command positions outside quotes only (quoted text only as a `-c`/`eval` argument);
   `set(` never a dump; the quoted and `python -c` cases pinned as allowed.
5. **M-1:** only a segment with a target marks refs moved.
6. **M-2, M-3, M-4:** fix, or name in Known gaps for 0027, as the human decides.
H-4, M-5 and the LOW items: the human decides between this round and 0027.
