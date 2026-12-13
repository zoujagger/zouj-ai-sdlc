---
id: 0029
verdict: PASS   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: 37ac6afb034537c5f2e70cbbb28df259837e9d24
score: 93/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-13
---

# Review: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0) (final)

<!-- State 5 PRE-REVIEW. Round 1 (ba0d297): CHANGES_REQUESTED 87, answered by S9. Round 2 (eeb1959): CHANGES_REQUESTED
     89, R2-1 to R2-5; zoujagger chose a bounded S10, re-checked by the verifier only, no round 3 (as 0028's S6).
     Round 2's report follows this section unchanged. -->

## Final: PASS, 93/100 at 37ac6af
- **S10** (red c77b4d6, green 80f3e38) answers R2-1 to R2-5 in `guards/human_only.py`: `gh pr`'s options before
  `review` are skipped (R2-1, S9's regression, now logged), GraphQL is read by `/graphql` or the endpoint's URL
  (R2-2), the scan is linear (R2-3: 60 KB from about 25 s to milliseconds), glob and brace command words are
  dynamic (R2-4), and a query built by a substitution is refused (R2-5); `test_forges` sends a real 302 through
  `_open` (the MINOR).
- **The verifier's re-check** at 80f3e38: VERIFIED, `make check` 979 tests OK, `guard-corpus.json` byte-identical to
  main (911 entries), each R2 finding covered by S10's tests. Its probes found the same class as R2-2 still open with
  a fragment (`gh api /graphql#x …`) or an upper-case path; closed inside S10 (red adddd1c, green 37ac6af: `#…`
  dropped as `?…` is, the last segment compared case-insensitively), logged in the Deviation log; `make check` 979 OK,
  corpus unchanged. `defaults/rules.md` now names `gh${IFS}…` with the forms left open.
- **Left open, documented** ("Left open by 0029", `defaults/rules.md`): `curl`, interpreters and scripts with a
  token; `gh` run by another program or renamed, a shell function or `hash -p` naming it, `gh${IFS}…`; a variable or
  substitution in a REST path or argument. What bounds them: GitHub refuses a review by the PR's author, CI reads only
  logins in the base branch's roles, and a token that can review belongs outside the agent's session.
- **Approvals.** This PR's approval commits (b30a054, 56844c5, 8def00a, fe956e7, cc77242) are SSH-signed by
  zoujagger and verify against main's `allowed-signers`, as main's v0.4.4 audit needs.

| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 39 | every AC met; R-5's argument order restored |
| Security | 25 | 22 | R1-1 to R1-3 and R2-1 to R2-5 closed; G-GATE-08 stays a text check (documented residuals) |
| Test quality & test-first | 20 | 19 | red before green in every step; two coverage tests passed at red, logged |
| Plan conformance | 10 | 8 | S9's decision change went unlogged until round 2; the verifier's fragment fix kept in S10 by a logged deviation |
| Maintainability | 5 | 5 | small helpers, linear scan |
| **Total** | 100 | **93** | PASS: no BLOCKER, no open finding above LOW; the merge is zoujagger's decision |

# Round 2 report (eeb1959)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. Round 2 of two
     (plan, Approach). Round 1 (ba0d297): CHANGES_REQUESTED 87/100, R1-1 to R1-9, answered by S9 (d695fc5 red,
     eeb1959 green). What follows round 2 is zoujagger's decision (as in 0028). -->

## Summary
**CHANGES_REQUESTED, 89/100.** S9 answers all nine round-1 findings (verifier and code-reviewer: each ✅), every AC
is met with passing tests, and `make check` passes at eeb1959 (976 tests; the 911-call corpus is unchanged from main,
and the new matcher flags none of its 606 shell commands). No BLOCKER and no CRITICAL/HIGH finding. But both the
code-reviewer and the security-reviewer found two MEDIUM ways past G-GATE-08: one **introduced by S9** (R2-1, a form
S6 blocked), one present since S6 that round 1 missed (R2-2). Both are a few lines with tests.

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 Two profiles | ✅ met | `tests/test_setup.py:1965` `Profiles0029` |
| AC-2 No signing | ✅ met | `tests/test_engine.py:639` `NoSigning0029`; `tests/test_cli.py:1904` `NoSigningCli0029` |
| AC-3 Team audit | ✅ met | `tests/test_engine.py:745` `TeamAudit`; `tests/test_forges.py` `Forge`, with `test_redirect_refused` (:120) and `test_pull_request_target_is_not_a_change` (:116) |
| AC-4 Solo audit | ✅ met | `test_engine.py:859` `test_solo_validate_imports_no_forge`, `:847` `test_profile_comes_from_the_base` |
| AC-5 G-GATE-08 | ✅ met (listed forms) | `tests/test_guards.py:1359` `test_0029_forge_approval`, `:1398` `test_0029_forge_approval_round1`. R-5's "in any argument order" is weakened by R2-1 |
| AC-6 Migration | ✅ met | `tests/test_cli.py:1930` `Migration0029`, with `test_docs_example_passes_the_audit` (:1993, R1-6) and `test_this_repos_done_intents_still_pass` (:2018); `test_lifecycle.py:646` |
| AC-7 Invariants | ✅ met | corpus unchanged (911); `test_core.Contracts`; cold start measured at S8 (S9 touches only `guards/` and `forges/`, outside the hook path) |
| AC-8 Docs and release | ✅ met | `test_cli.py:943` `test_docs_describe_0029`, `:1672` `test_changelog_has_the_release`; `test_shell_hooks.py:609` |

## Round 1, as answered by S9
| Finding | Status |
|---|---|
| R1-1 dynamic `gh` command word | ✅ `$(which gh)`, backticks, `$G`, `${G}`, `(gh …)` blocked |
| R1-2 token on a redirect | ✅ `_NoRedirect` and `add_unredirected_header`; a real local 302 raised ForgeError, the target never requested (code-reviewer) |
| R1-3 GraphQL from file or stdin, alias, percent-encoding | ✅ |
| R1-4 text-matched false blocks | ✅ `defaults/rules.md` |
| R1-5 `change()` in the contract, `pull_request_target` | ✅ |
| R1-6 `docs/examples` | ✅ test added; passed at red, logged |
| R1-7 test-name mapping | ✅ logged |
| R1-8 G-GATE-08 in the threat model | ✅ |
| R1-9 merge commits under `team` | ✅ |

## Security
- **[MEDIUM] R2-1 `lib/sdlc_engine/guards/human_only.py:305`, new in S9: `gh pr -R o/r review 1 --approve` passes.**
  S9's `args[:1] == ["review"]` needs `review` right after `pr`; `gh pr -R o/r review …`, `--repo o/r` and
  `--repo=o/r` were blocked at 3497ac7 and return None at HEAD (confirmed in-process). gh's CLI parser accepts the
  flag before the subcommand. → skip `pr`'s option words and the value of `-R`/`--repo` before `review`; test the
  spellings, with and without `.aiops/`.
- **[MEDIUM] R2-2 `human_only.py:324`, since S6: `gh api /graphql …` and `gh api https://api.github.com/graphql …`
  skip both GraphQL checks.** The check is the exact word `graphql`; gh sends any other path as REST, a POST of
  `{"query": …}` with `-f`, which the GraphQL endpoint runs (per GitHub's API; not sent). Not in "Left open by
  0029". → read as GraphQL an api path whose last segment is `graphql` (leading `/`, or a URL), with tests.
- **[LOW] R2-3 `human_only.py:302`, new in S9: a quadratic scan.** `any(_gh_word(v) for v in raw[:j])` per
  `pr`/`api`/`alias` word, run on any command holding `$`: 60 KB of `echo pr pr … $x` reaches the 10 s watchdog
  (G-FAIL-03, a false block, no bypass). → a running per-segment flag.
- **[LOW] R2-4, since S6: other spellings of the command word**, which G-GATE-07 refuses for `sdlc`: a glob
  (`/usr/bin/g[h]`, `g?`), braces (`{gh,}`), a shell function (`g() { gh "$@"; }; g pr review …`), `hash -p`,
  `gh${IFS}pr…`. `defaults/rules.md`'s "as with G-GATE-07" overstates. → treat glob and brace words as dynamic and
  refuse a function body naming `gh`, or list them in "Left open by 0029" and narrow the sentence.
- **[LOW] R2-5, documented residual with a cheap fix:** `gh api graphql -f query="$(cat q.graphql)"`. → refuse
  `graphql` with a `$` or backtick argument.
- Token handling: R1-2 closed, no new path (each of 301/302/303/307/308 to `http://evil/` raises before any new
  request; errors carry the status only). `test_redirect_refused` calls the handler directly; a 302 served through
  `_open` would pin it end to end (MINOR).
- Spec flags: the agent's forge approval, partially (R2-1, R2-2, R2-4; `curl` and interpreters are the stated
  residual; GitHub refuses a review by the PR's author, and CI reads only the base's roles); solo, mitigated; token
  handling, mitigated; old heads, mitigated; roles in the PR, mitigated.

## Plan conformance
S1 to S9 done, 30 Deviation-log rows. Not logged: S9's narrowed `pr review` match (R2-1, a decision change). This
PR's approval commits b30a054, 56844c5, 8def00a and fe956e7 are SSH-signed and verify against main's
`allowed-signers` (fe956e7: the plan re-approval, signed by zoujagger's amend after the 0.5.0 engine committed it
unsigned), so main's v0.4.4 audit holds.

## Test-first evidence
S1 to S8 as in round 1. S9: d695fc5 (tests only: the round-1 guard forms, the forge's redirect and `serve` through
`_open`, `Contracts`' `change`, the docs example) → eeb1959, whose body names it. The docs-example test passed at
red, logged. No test pinned `pr` flags before `review`, which is how R2-1 went unnoticed.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 38 | every AC met; R-5's "any argument order" weakened by R2-1 |
| Security | 25 | 20 | R1-1 to R1-3 closed, the redirect verified; two MEDIUM bypasses (R2-1 new, R2-2 older) |
| Test quality & test-first | 20 | 19 | strict red/green, good form tables; no `pr`-flag case |
| Plan conformance | 10 | 8 | S9 as planned and logged, but R2-1's decision change unlogged |
| Maintainability | 5 | 4 | clean `_gh_word`/`_api_approves` split; the quadratic scan |
| **Total** | 100 | **89** | ≥ 80, no BLOCKER, no CRITICAL/HIGH; two MEDIUM bypasses in G-GATE-08, one introduced by S9 |

## Decision for zoujagger
Round 2 is the plan's last. Either:
- **one bounded step, S10** (as 0028's S6): R2-1, R2-2 and R2-3 test-first in `guards/human_only.py` (with the guards
  fixture), R2-5's one-line check, R2-4's glob and brace words as dynamic with the function and `hash -p` forms in
  "Left open by 0029", a 302 through `_open` in `test_forges`; re-checked by the verifier (`make check`, corpus) only,
  no round 3; or
- **accept** R2-1 to R2-5 as residuals in "Left open by 0029", log R2-1's decision change, and PASS at 89.
