---
id: 0029
verdict: CHANGES_REQUESTED   # PASS | CHANGES_REQUESTED (the human still decides the merge)
commit: ba0d29770507b5daadad2f8d9b18f44280cc02e8
score: 87/100
reviewers: verifier, code-reviewer, security-reviewer
created: 2026-12-13
---

# Review: Two governance profiles, solo and team, with forge-attested approvals in place of SSH signing (0.5.0) (round 1)

<!-- State 5 PRE-REVIEW. Written by fresh-context reviewer personas that did not write the code. Round 1 of at most
     two (plan, Approach): code issues are answered by one bounded step, S9, with the plan re-signed. -->

## Summary
**CHANGES_REQUESTED, 87/100.** S1 to S8 are done and every AC has passing tests (verifier: `make check` 972 tests
OK at ba0d297; the 911-call corpus replays unchanged). No BLOCKER and no CRITICAL/HIGH finding. Two MEDIUM security
findings in new code, raised by both the code-reviewer and the security-reviewer, ask for one bounded fix step:
G-GATE-08 doesn't read a dynamic `gh` command word (R1-1), and the forge client forwards the token on a redirect
(R1-2). The rest are MINOR (R1-3 to R1-9).

## Spec conformance
| AC | Verdict | Evidence (test, path:line) |
|---|---|---|
| AC-1 Two profiles | ✅ met | `tests/test_setup.py` `Profiles0029` (9 tests: strict refused with R-1's text, typed and interactive; the keys written; `team` by default; v0.4.4 configs count as setup's own) |
| AC-2 No signing | ✅ met | `tests/test_engine.py` `NoSigning0029` (unsigned under both profiles, local-config check under both, R-2's names gone, structural audit); `tests/test_cli.py` `NoSigningCli0029` (no doctor or setup signing rows, `legacy-approvals` exits 1) |
| AC-3 Team audit | ✅ met | `tests/test_engine.py:745` `TeamAudit` (member at the head passes; no review, non-member, bot, later CHANGES_REQUESTED, DISMISSED, older or unknown head, empty/missing/non-list roles fail; push uses the merged PR; base approvals not re-read; forge failures fail closed); `tests/test_forges.py` `Forge` (403/404/500, non-200, timeout, bad JSON, 101 pages, 60 s budget, no token, http URL; the token never in a message) |
| AC-4 Solo audit | ✅ met | `TeamAudit.test_solo_validate_imports_no_forge` (subprocess: no `sdlc_engine.forges` module, exit 0), `TeamAudit.test_profile_comes_from_the_base` (a PR downgrading to solo is still audited as team) |
| AC-5 G-GATE-08 | ✅ met (listed forms) | `tests/test_guards.py:1359` `test_0029_forge_approval`: every AC-5 form blocked and allowed, with and without `.aiops/`, rule id, reason, procedure and `sdlc why`; `test_rules` registry sync. Forms outside AC-5's list get through (R1-1, R1-3) |
| AC-6 Migration | ⚠️ partial | `test_cli.py` `Migration0029` (doctor warns and removes nothing, strict reads as team, this repo's DONE intents pass `validate --all --ci --base HEAD`); `test_lifecycle.py:646` (0.5.0 migration listed, never run). The `docs/examples` half has no test (R1-6) |
| AC-7 Invariants | ✅ met | `test_core_parity` (911 entries, unchanged from main); `test_core.Contracts` (conformance, hook path imports no `typing`, `guards`, `contracts` or `forges`); cold start (a) 24.3 ms against v0.4.4's 24.9 ms (plan Deviation log, S8; not re-measured by the verifier) |
| AC-8 Docs and release | ✅ met | `test_cli.Docs.test_docs_describe_0029` (R-9 docs, ADR 0006, workflow permission and token, grep test); `test_changelog_has_the_release`; `test_shell_hooks.test_version_matches_changelog` |

## Security
- **[MEDIUM] R1-1 `lib/sdlc_engine/guards/human_only.py:292`: G-GATE-08 misses dynamic command words.**
  `$(which gh) pr review 1 --approve`, `` `command -v gh` pr review 1 -a `` and `G=gh; $G pr review 1 --approve` pass
  (`check_bash` returns None; exit 0 through the pre-bash hook in a repo without `.aiops/`), where G-GATE-07 refuses
  the same shapes for `sdlc`. Exploit path: a role member who isn't the PR's author runs the agent under their own
  `gh` login; the agent approves and the team audit counts it. → read a `$…`/backtick command word followed by
  `pr review … --approve` or `api …/reviews` as G-GATE-08, with tests.
- **[MEDIUM] R1-2 `lib/sdlc_engine/forges/github.py:132`: the token follows a redirect.** The token is a `Request`
  header, which `HTTPRedirectHandler.redirect_request` copies to the redirect target, another host or `http://`
  included, against the spec's Token-handling flag ("only to `GITHUB_API_URL`'s host", https only). → refuse every
  3xx with a ForgeError (fail closed), with a test of a 302 to another host.
- **[MINOR] R1-3 `human_only.py:302`: GraphQL and alias forms.** `gh api graphql -F query=@q.graphql`, `query=@-` and
  `--input` carry the mutation in a file or stdin; `gh alias import -` defines an approving alias whose name is then
  run. → refuse `gh api graphql` whose query isn't inline, and `gh alias set|import`; optionally percent-decode `api`
  path words (`pulls/1/%72eviews`).
- **[MINOR] R1-4 false blocks.** The command text is matched, so `gh pr review 1 --request-changes -b 'drop the -a'`
  and a commit message naming `gh pr review --approve` are refused. Fails closed, as G-GATE-07 does; → say so in
  `defaults/rules.md`.
- Spec flags: the agent's forge approval, partially (R1-1, R1-3; `curl` and interpreters are the stated residual);
  solo loses signing's evidence, mitigated (the profile comes from the base); token handling, mostly (R1-2); reviews
  at an old head, mitigated (`merge-base --is-ancestor`); role config in the PR, mitigated (`trust` reads the base).

## Plan conformance
S1 to S8 done; about 27 Deviation-log rows. Not logged (R1-5 to R1-9):
- **R1-5** `forges/github.py:101`: `change()` also accepts `pull_request_target` (R-3(a) names `pull_request`); and
  `approvals.py:316` reads `change()` by `hasattr`, outside the `ForgeAdapter` contract → add `change()` to the
  contract and log `pull_request_target`, or drop it.
- **R1-6** AC-6's `docs/examples` test (plan S5) wasn't written → add it: the example copied into a scratch repo
  passes `validate --all --ci`.
- **R1-7** the plan's test table names differ from the code (`Profiles0029`, `NoSigning0029`, `NoSigningCli0029`,
  `Migration0029`, `test_forges.Forge`, `TeamAudit`) → log the mapping.
- **R1-8** the architecture threat model's "Safety off in unrelated repos" row doesn't name G-GATE-08 (CLAUDE.md rule
  3 does) → add it.
- **R1-9** under `team`, a rebase merge rewrites the approval commit's sha, which no review's head contains →
  `branch-protection.md` recommends merge commits under `team`.

This PR's own approval commits (b30a054, 56844c5, 8def00a) are SSH-signed and verify against main's
`allowed-signers`, so main's v0.4.4 engine audits them, as the plan requires.

## Test-first evidence
Every step has a tests-only red commit, then a green commit whose body names it: S1 e1c30de → 11b791e, S2 5bdfa0d →
1f2579b, S3 cfb25f6 → d4d1e17, S4 b9e445b → f6a8c2f, S5 7a7e0ac → fce94f6, S6 929ff1e → 5f58d42, S7 35afdec →
533f644, S8 e9c287d → ba0d297. The two red expectations corrected in green (S6's hint text, S8's README pin) are
logged.

## Score
| Dimension | Weight | Score | Notes |
|---|---|---|---|
| Spec conformance | 40 | 36 | AC-6 partial (`docs/examples`); `pull_request_target` outside R-3(a) |
| Security | 25 | 19 | R1-1 dynamic-word bypass; R1-2 token on redirect; R1-3 undocumented forms. The audit itself fails closed |
| Test quality & test-first | 20 | 19 | strict red/green; the bypass forms untested |
| Plan conformance | 10 | 9 | thorough log; R1-5 to R1-7 unlogged |
| Maintainability | 5 | 4 | clean `forges/` split; `hasattr` outside the contract |
| **Total** | 100 | **87** | ≥ 80 and no BLOCKER, but two MEDIUM security findings in new code: one bounded step (S9) answers R1-1 to R1-9 |

## Fixes requested (S9)
R1-1, R1-2 and R1-3 test-first in `guards/human_only.py` and `forges/github.py` (with the guards fixture updated);
R1-5 `change()` in the contract and `pull_request_target` dropped; R1-6 the `docs/examples` test; R1-4, R1-8, R1-9
in the docs; R1-7 in the Deviation log. Then round 2.
