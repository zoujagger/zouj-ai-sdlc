<!-- PR description for intent 0025, generated in state 5. `gh pr create --body-file` it. -->
## Bounded guard expansion and parsing, canonical order, test hygiene (0.4.1)

**Intent:** `.aiops/0025-guard-bounds-hardening/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 95/100 at `db97c9c` (round 5, of S17: a verifier and a code-and-security reviewer, in fresh
contexts; round 4: PASS, 94/100 at `72f1cc5`, three reviewers). Rounds 1-3: 80, 89, 84, all CHANGES_REQUESTED, each
answered by new plan Steps. CI passes at `db97c9c`.

### What and why
In 0.4.0, the gate guard (`engine.sh pre-bash`) and guard-bash could still run past Claude Code's 60 s hook timeout,
in every repo with the plugin. Past that timeout the hook lets the call through, with every rule of that hook unchecked.
This release bounds them:
- **A 10 s wall-clock watchdog over every pre-bash call** (S15). It blocks with `G-FAIL-03` "10 s per call", whatever
  loop is running:
  - it uses `setitimer`/SIGALRM and raises a `BaseException` that no `except Exception` catches;
  - a child process is killed with it;
  - the handler and timer it found are restored.

  A 12 s `faulthandler` backstop in the hook process ends the one case the signal can't reach, a single long regex
  call (exit 1, which `engine.sh` blocks as `G-FAIL-04`).
- **Bounds inside the call, each blocking with `G-FAIL-03` and naming the word and the limit:**
  - one 5 s deadline per call;
  - globs expanded on the bounded walker (1,024 entries per glob, name order);
  - 1,024 brace alternatives per word;
  - 65,536-entry protected-file and `.aiops` listings;
  - one `git ls-files` per segment, which blocks on a timeout or a failure;
  - 1 MiB patch files;
  - no path of 4,096 bytes or more resolved, and no `cd` to one;
  - 1,024 `find` tests, in both of `find`'s checks;
  - 65,536 substituted bytes per segment and 1 MiB per call;
  - a linear `engine.sh` mention check, capped at 1,024 mentions.
- **A 65,536-byte cap on the raw command before any parsing** (`G-FAIL-05`) in guard-bash and pre-bash, and a linear
  heredoc pre-pass.
- **guard-read:** `ancestor_hit` stops after 65,536 directory entries, and Grep, Glob and `G-FILE-05` messages no
  longer depend on the order the filesystem lists entries.
- **Tests:** none skips by design, and none asserts an absolute time in a growth check.

Measured before and after, through `hooks/engine.sh pre-bash`:
- round 3's inputs: blocked in 0.1-0.7 s on the branch; `main` takes 3-60 s and allows two of them;
- round 2's inputs: blocked in 0.1 s; `main` still runs at 90 s.

### Acceptance criteria
- [x] AC-1: a huge glob, in every Known-gaps form, blocks with a `G-FAIL` message naming the glob and the limit, well
  before the hook timeout, and the message doesn't depend on listing order (`tests/test_guards.py::ExpansionBound`,
  `::ListingBound`, `::PatchBound`, `::PathCap`, `::Watchdog`, `tests/test_shell_hooks.py::EngineBounds`,
  `tests/test_core.py::BashRule::test_listing_order_is_canonical`)
- [x] AC-2: a raw command over 65,536 bytes blocks with `G-FAIL-05` before tokenizing, and the tokenizer grows
  linearly (`tests/test_core.py::test_command_bound`, `::Prescan`, `tests/test_guards.py::CommandBound`)
- [x] AC-3: Grep or Glob past the listing limit blocks, and names the same secret whatever the listing order
  (`tests/test_core.py::ScanBounds::test_listing_entry_cap`, `::test_walk_names_its_budget`)
- [x] AC-4: the 911-entry corpus is unchanged and everyday commands are allowed
  (`tests/test_core_parity.py::Parity::test_corpus_matches`, `tests/test_guards.py::EverydayCommands`)
- [x] AC-5: no skips and no absolute-time growth checks; the docs and the 0.4.1 CHANGELOG describe the bounds
  (`tests/test_core.py::Hygiene`, `tests/test_cli.py::Docs::test_docs_describe_0025`, `::test_changelog_has_the_release`)

### Deviations from plan
The [Deviation log](plan.md) has 17 rows. The ones a reviewer should know:
- **Stricter refusals on real trees:**
  - a project `**/x` protected glob walks the whole work tree, `node_modules` included, and blocks past 65,536
    entries;
  - a patch file over 1 MiB is refused.
- **The 12 s backstop is faulthandler, not a `threading.Timer`.** A Python timer thread can't fire while a regex holds
  the GIL, and it cost about 3 ms per call. The backstop exits 1, which `engine.sh` blocks as `G-FAIL-04`.
- **The per-call substitution cap is 1 MiB of added bytes, not 65,536.** Doubling a variable to 32 KB already
  substitutes about 65.5 KB.
- **The first segment doesn't read the deadline.** When S16 chose this, the regex pass before it cost about 5 s at the
  cap; since S17 it costs 0.2 s, and the watchdog bounds the call either way.
- **S17, after the first CI run:** CI's Python 3.12 took over 10 s on the 65,536-byte at-cap command, so the watchdog
  blocked it. One regex, `FORMAT_TRAILER_RE`, cost 4.9 s of the host's 5.2 s. Both of its alternatives need the
  literal `AIOps-`, so that literal is now checked first: no decision changes, and the command takes 0.2 s. This
  replaces the human's earlier acceptance of the at-cap block on musl Python 3.12; the command is now allowed on
  every host measured.
- **Accepted by the human:** pre-bash takes 2-3 ms more per hook process than on `main`; in-process, the median is
  the same.

### Risks and rollback
- **Release 0.4.1:** the manifests' version and the CHANGELOG entry. After the merge, an annotated tag `v0.4.1`.
  Consumers get it with `/plugin update`, and re-pin `ZOUJ_SDLC_REF` where CI pins it. No migration, config or flag.
- **Rollback:** revert the merge commit on `main` (`git revert -m 1 <merge-sha>`) and release 0.4.2; the `v0.4.1` tag
  never moves. Pinning `v0.4.0` meanwhile reopens the fail-open routes, so it is only a stopgap.
- **Watch:**
  - false `G-FAIL-03`/`G-FAIL-05` blocks on everyday commands;
  - the corpus and `make evals` on CI;
  - pre-bash latency;
  - a 30-64 KB command of brace runs, which can reach the 10 s watchdog on any host (review LOW, for 0026);
  - a command carrying `AIOps-`, `Approval` and `git` plus one long word still meets the trailer regex's quadratic
    cost (5 s on the host at the cap; a watchdog block on slower hosts; review round 5 LOW).
- **Follow-ups (review, not blocking):**
  - `_disarm_watchdog`'s restore order;
  - a linear pre-check before `ENGINE_EVENT_RE`;
  - the `cd` cap with an absolute destination or `..`;
  - the backstop leaving a git child running.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
