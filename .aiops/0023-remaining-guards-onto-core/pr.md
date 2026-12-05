<!-- PR description for intent 0023, generated in state 5. `gh pr create --body-file` it. -->
## Remaining guards onto the governance core, lib.sh removed, 0022 security follow-ups

**Intent:** `.aiops/0023-remaining-guards-onto-core/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 95/100, review round 2 (run at `de9ebea`), plus a targeted re-review of the listing-order fix;
pinned at `1ee52e7`

### What and why
`guard-bash.sh`, `guard-deploy.sh` and `guard-tests.sh` still made their decisions in bash on top of `hooks/lib.sh`.
That file keeps a second copy of path resolution and pattern-list matching, next to the core's `paths.py` and
`lists.py`. `post-edit-format.sh` and `stop-verify.sh` sourced the same file.

This PR:
- moves the three guards' rules into the governance core (`core/rules/bash.py`, `deploy.py`, `tests.py`), behind the
  Claude Code adapter;
- makes all five scripts, plus `post-edit-format.sh` and `stop-verify.sh`, thin fail-closed shell adapters
  (`G-FAIL-04/05`), with no jq;
- deletes `lib.sh`.

Decisions, rule ids and messages stay the same. `tests/fixtures/guard-corpus.json` now holds 911 payloads recorded on
`main` before the move, and they replay with the same results. Every decision that changed is logged and stricter.

It also closes 0022's two MEDIUM security follow-ups:
- **Bounded glob walk.** The bash secret scan's glob walk stops after 1,024 directory entries per glob, or 5 s, and
  blocks with `G-FAIL-03`. Redirect targets go through the same walk. Main ran past 90 s on these globs.
- **Template-named links.** A link such as `keys.pub` → `~/.ssh` gets `G-SEC-06` on Grep and Glob.

It also replaces the flaky wall-clock tests with work counts and growth ratios.

From review round 1 (S16-S19):
- guard-bash's `re_cred_print` is decided in linear time, behind a 65,536-byte `G-FAIL-05` bound;
- stop-verify's loop guard holds for every engine failure;
- the lock words get their own 10 s deadline;
- a non-string `command` is `G-FAIL-02`.

### Acceptance criteria
- [x] AC-1: corpus parity for guard-bash, guard-deploy and guard-tests through the new adapters, stricter decisions
  logged (`tests/test_core_parity.py`, `tests/test_core.py` `Adapter`, `BashRule`, `Deploy`)
- [x] AC-2: `lib.sh` gone, five thin fail-closed adapters, inner loop unchanged, and the stop loop guard holds
  (`tests/test_shell_hooks.py` `NoLibSh`, `ShellAdapters`, `InnerLoopAdapters`, `InnerLoop`; `tests/test_core.py`
  `InnerLoopUnit`)
- [x] AC-3: a huge or deep glob blocks with `G-FAIL-03` well before the hook timeout, as a word or a redirect target
  (`tests/test_shell_hooks.py` `GlobBound`, `tests/test_core.py` `ScanBounds`)
- [x] AC-4: a template-named link to a secret directory gets `G-SEC-06` on Grep and Glob
  (`tests/test_core.py` `Rules.test_template_named_link_is_checked_per_form`)
- [x] AC-5: no wall-clock flake (work counts and growth ratios); guard-bash latency 44 ms against main's 57 ms
  (`tests/test_shell_hooks.py` `TestLockForms`, `tests/test_core.py` `BashRule`)

### Deviations from plan
61 rows in the plan's Deviation log. The notable ones:
- **Stricter decisions (R-11):**
  - the 65,536-byte guard-bash bound;
  - redirect targets expanded by the bounded walker;
  - a non-string `command` → `G-FAIL-02`;
  - strict UTF-8 on stdin → `G-FAIL-05` (locale-dependent).
- **Files beyond the steps:**
  - `shell.py`'s `_prescan` (a behaviour-neutral linear fix);
  - `core/model.py`'s `ToolCall.scan_root`, for parity with main's two roots.
- **By the human's decision:** `test_cred_print_gcloud_is_linear` asserts growth (under 4× per doubling) instead of
  S16's 1 s ceiling, which failed on Bash 3.2's musl Python.
- **Found by this PR's CI:** the secret a block names depended on the filesystem's directory listing order (ext4 vs
  WSL; `main` has the same loop). The scan now checks entries in name order (`1ee52e7`, red at `dcd0b6a`). Six
  corpus messages (bash-113/114/136) now name `.env/` instead of `id.pem/`; rc and rule are unchanged.
- **Looser than main, accepted by the human:** a `null` `command` is allowed as the empty command, a no-op. Main
  blocked it through a crash; Claude Code's schema requires a string.

### Risks and rollback
- **Rollout:** one PR, released with 0022 in 0.4.0. jq is no longer used. python3 >= 3.9 is now needed for MCP deploy
  tools and, in initialized repos, the inner-loop hooks. No scaffold, config or migration changes.
- **Rollback:** `git revert -m 1 <merge sha>`; nothing persistent changes.
- **Watch:** `G-FAIL-03` blocks naming the glob limit (false positives), `G-FAIL-04`/`G-FAIL-05` from the scripts, a
  Stop that blocks twice in a row, and Bash hook latency against R-12's medians.
- **Open, documented (not regressions):**
  - the engine's `guards._expand` is still unbounded, a fail-open route by timeout for the forms guard-bash's scan
    doesn't expand (Known gaps);
  - the 65,536-byte cap is measured after whitespace normalization, so the tokenizer's heredoc pre-pass isn't bounded
    by it (review MEDIUM; the docs now say so, 49933cb).
  - Deferred by the human to the next hardening intent: the `_expand` bound, a raw-length cap, a linear heredoc
    delimiter search, and the `test_regex_growth_is_bounded` cleanup.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
