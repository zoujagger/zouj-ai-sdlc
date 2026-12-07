---
id: 0025
title: Bounded guard expansion and parsing, canonical order, test hygiene
status: Approved
owner: zoujagger
initiator: zoujagger
source: request to draft 0025 with four hardening items, 2026-12-07; .aiops/0023-remaining-guards-onto-core/review.md (Follow-ups 1, 2, 4 and 5); .aiops/0024-governance-engine-release-0-4-0/review.md (Follow-up 4); docs/architecture.md (Known gaps, "The engine's own glob expansion" and "guard-bash's quadratic parsing")
created: 2026-12-07
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-07T09:13:47Z
approved-via: cli
approved-sha256: 6b0ab48aac3a3e09015409a990543bf37e63b8edd04b7456aa153201bdd4d44e
---

# Intent: Bounded guard expansion and parsing, canonical order, test hygiene

<!-- State 1 BRAINSTORMING. Written from the 0023 and 0024 review follow-ups and the Known gaps they added. The four
     items were named by zoujagger on 2026-12-07. The 0006 draft (branch feat/0006-parser-gaps, 3a3f590) was checked
     against main: none of its five gaps is closed, and none is a bound or an ordering problem, so they stay out. -->

## Problem
0.4.0 moved every guard onto the governance core and bounded the secret scan (1,024 entries, 5 s per glob), but the
0023 reviews left four gaps. The first two are **fail-open routes**: a hook that runs past Claude Code's hook timeout
lets the call through, with every rule of that hook.
1. **The engine's own glob expansion is unbounded.** `guards._expand` (`lib/sdlc_engine/guards.py:1071`) calls
   `glob.glob` with no entry or time limit, and `_protected_files_under` (`:1927`) runs `glob(…, recursive=True)`
   unbounded, then an `os.walk` that stops silently after 2,000 directories. They run in `engine.sh pre-bash` in every
   repo, `.aiops/` or not. Measured past 12 s in the 0023 review: a glob in a brace list (`rm /{*,x}/*/…`), behind a
   variable (`d=/; rm $d*/*/…`), inside `bash -c`/`eval`, attached to a short option (`cp -t/*/*/…`), or as an argument
   of `mkdir`. A command such as `…; rm -rf .aiops` behind such a glob runs. Their results also come in the
   filesystem's listing order, so G-FILE-05's messages differ between WSL and CI (the PR #45 failure class).
2. **guard-bash's parsing is quadratic in the raw command.** The 65,536-byte cap (`core/rules/bash.py:122`) is
   measured after whitespace folding, so a long run of newlines folds to one space and passes it. The tokenizer reads
   the raw command, and its heredoc pre-pass (`shell._prescan`, run twice by `tokenize`) rescans the remaining lines
   once per unmatched `<<`. `engine.sh pre-bash` has no cap at all. Estimated from the code in the 0023 review
   (round 2), not measured; `docs/architecture.md` and the CHANGELOG describe the cap as bounding more than it does.
3. **`ancestor_hit` lists a directory without an entry cap.** Since PR #45 it reads the whole listing, then sorts it
   (`secret_scan.py:100`): the deadline is read per entry, but a huge directory costs its full listing before the
   sort, and no test covers listing order for Grep and Glob (only for the shell scan). Its docstring says "bytes" where
   the order is by code point.
4. **Two tests no longer test anything reliable.** `BashRule.test_constants_are_the_scripts_values` always skips:
   no bash `guard-bash.sh` is left to compare with. `test_regex_growth_is_bounded` still has an absolute 0.5 s ceiling,
   the class S18 of 0023 removed elsewhere because a slow host fails it (0023's Bash 3.2 finding).

**Backstop today:** the key policy and the CI signer audit; a missed or timed-out local check can't open a gate.

## Desired outcome
- **No glob the engine expands can hold a hook past its timeout.** Every expansion in the gate guard (delete and
  write targets, protected-file lookups) is bounded by entries and time like the secret scan, and blocks with a
  `G-FAIL-*` rule that names the glob when it runs out, in every form listed in Known gaps. Results come in name order,
  so a message is the same on every filesystem.
- **No command can make guard-bash or `engine.sh pre-bash` parse for longer than the hook timeout.** The raw command
  is capped at 65,536 bytes before any tokenizing, in both, and the heredoc pre-pass is linear, with a growth test.
- **`ancestor_hit` is bounded by entries as well as time**, with a listing-order test for Grep and Glob.
- **Every test in the suite runs and checks something on every host:** `test_constants_are_the_scripts_values` is
  deleted (its script is gone), and `test_regex_growth_is_bounded` loses its absolute 0.5 s ceiling.
- `docs/architecture.md` (Known gaps, the cap's description) and the CHANGELOG say what the bounds now cover, and
  the entries this intent closes leave Known gaps.

## Users & systems affected
- **Users:** every repo with the plugin installed (the expansion and the pre-bash parse run without `.aiops/` too);
  maintainers running `make check` on WSL, macOS and CI.
- **Systems:** `lib/sdlc_engine/guards.py`, `secret_scan.py`, `shell.py`, `core/rules/bash.py`, `cli.py` (the
  pre-bash entry), `defaults/rules` and `rules.md` if a rule id is added, `tests/test_core.py` and the guard tests,
  `tests/fixtures/guard-corpus.json` only if a message changes, `docs/architecture.md`, CHANGELOG.

## Constraints
- Test-first for `lib/` and `hooks/` (CLAUDE.md rule 2); every block message states the reason and the procedure.
- Stdlib only, Python ≥ 3.9 and Bash 3.2 behaviour unchanged; regexes in variables.
- **Same decisions** on the guard corpus, or stricter ones logged in the plan; no new false positive on everyday
  commands (`rm -rf build/*`, `ls src/**/*.py`, a normal heredoc).
- The bounds stay inside Claude Code's hook timeout with margin, on top of the existing 10 s list deadline.
- Growth tests compare sizes (a ratio per doubling), never an absolute time.
- Released as **0.4.1**: no runtime requirement and no CLI, hook or config interface changes. Only commands past the
  new bounds are refused, and each refusal names the bound.

## Out of scope
- **The 0006 parser gaps** (branch `feat/0006-parser-gaps`, all still open on main after 0023): git plumbing
  writes (`update-index`, `checkout-index`, `read-tree -u`, `hash-object -w`); `git switch|checkout <branch>`,
  `reset <ref>`, `revert` bringing in another branch's config; environment dumps by `export`, `declare`, `typeset`,
  `set`, `ps e`; case-insensitive filesystems (`.AIOPS`); G-ENV-02 and G-GATE-06/07's `close`/`unlock` forms in
  repos without `.aiops/`. They're coverage gaps, not bounds: **next parser intent**, starting from that draft.
- The shell scan's template and link handling, and the two pattern matchers (Known gaps, 0023): later intents.
- The wording pass of 0024's follow-up 3.
- The `null` `command` allowance (0023 follow-up 3): kept, by the human's decision.
- Interpreter forms (`python -c`) and anything static parsing can't see.

## Open questions
- [x] 0023 follow-up 3, the `null` `command`: **kept as is**, an empty no-op that's allowed (zoujagger, 2026-12-07,
  confirming the 0023 decision). Out of scope here.
- [x] `test_constants_are_the_scripts_values`: **deleted**, since its target, the bash `guard-bash.sh`, is gone. The
  recorded guard corpus and `test_regexes_equal_bash` already cover what it checked, so nothing moves to the corpus
  (zoujagger, 2026-12-07).
- [x] Release: **0.4.1**, a security and DoS hardening patch with no runtime or API breaking change (zoujagger,
  2026-12-07).
