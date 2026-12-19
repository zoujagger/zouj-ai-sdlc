---
id: 0039
title: Full native support for OpenAI Codex (hooks and config)
status: Approved
spec: ./spec.md
created: 2026-12-19
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-19T13:15:18Z
approved-via: cli
approved-sha256: 0f525b854e49771cac4036c2e837c4ab76037b06ed11100c8956b571e9aa932a
---

# Plan: Full native support for OpenAI Codex (hooks and config)

## Approach
The steps run from the outside in.
1. **S1–S2:** the launcher, the templates and the protection of `.codex/`. These are small and independent of the
   adapter, and they keep `make check` green from the first commit, since S1 also widens the `Boundaries` tests.
2. **S3–S5:** the adapter, one translation at a time: shell, then `apply_patch`, then MCP, prompt and stop. Each
   translation is proven against the Claude Code adapter on the same call.
3. **S6–S7:** the `json-items` ledger kind and `bind codex`.
4. **S8–S9:** the conformance suite and the projection round trips.
5. **S10–S11:** docs and verification.

Each step is one TDD cycle: its test is committed red first or, where a test pins wiring that can't fail before it
exists, a mutant run proves the test catches the fault. The mutant is never committed.

**One finding beyond the spec, for the maintainer's approval with this plan.** R-13 adds two lines to
`defaults/protected-paths`. The installed engine reads its byte copy,
`lib/sdlc_engine/resources/defaults/protected-paths`, which is identical today. So R-13 changes a **fourth** file
under `resources/`, beside the three the maintainer approved (the hook template, the launcher template, the guidance
line). S2 changes both copies identically. S1's `Boundaries` widening names exactly these four files and also allows
`defaults/protected-paths`. Approving this plan approves that.

Existing code reused, none of it rewritten:
- `adapters/claude_code.py`: `to_call` (`:131`), `encode_decision` (`:198`), `_unreadable` (`:203`) and the
  stop-verify wrapper `_inner_main` (`:249`). The Codex adapter builds Claude-shaped payloads and calls them.
- `cli_hooks.py`: the gate hooks `pre-bash`/`pre-edit` (`_pre(cli.guards.check_bash|check_edit)`, `:155`), their
  crash handling and the backstop (`dispatch`, `:163`), and `hook_prompt`'s approval branch (`:81`).
- `projections.py`: the kind interface (`plan`, `write`, `state`, `delete`, as `JsonKind`, `:904`), the strict JSON
  reader and splicer (`_strict_loads` `:719`, `_Json` `:809`), `validate_entry`/`_validate_owner` (`:448`, `:501`),
  `desired()` (`:624`) and `run_bind` (`:1640`).
- `cli.HUMAN_OWNED_RE` (`cli.py:538`), `cli.APPROVE_RE` (`:37`) and `machine.project_root` (`:64`).
- `tests/test_projection_integration.py`'s `Case`/`Round1Case` helpers, and `tests/fixtures/guard-corpus.json`
  (read only).

## Steps
- [x] **S1**: The launcher and the hook templates (R-8, R-9; the guidance line of R-14).
  - **`lib/sdlc_engine/resources/templates/bindings/codex-hook.sh`.** Strictly minimal: no payload parsing and no
    business logic in shell. It does three things:
    - picks `/usr/bin/python3` if executable, else `python3`;
    - with `$ZOUJ_SDLC_LIB` set, runs `"$py" -I -c 'import sys; sys.path.insert(0, sys.argv[1]); from
      sdlc_engine.adapters.codex import main; sys.exit(main(sys.argv[2:]))' "$ZOUJ_SDLC_LIB" "$1"`. `-I` ignores
      `PYTHONPATH`, so the path has to be passed. Otherwise it runs `"$py" -I -m sdlc_engine.adapters.codex "$1"`.
      Stdin passes through, and the working-tree `lib/` is never on the path;
    - passes 0 and 2 through (`case`). Any other status, and TERM, INT or HUP (`trap`), become exit 2 with a one-line
      `BLOCKED [G-FAIL-04]` (status) or `[G-FAIL-05]` (signal) message and the procedure: install the engine, or set
      `ZOUJ_SDLC_LIB`.

    At most 40 lines.
  - **`lib/sdlc_engine/resources/templates/bindings/codex-hooks.json`.** The three matcher groups of R-9. Each
    command is `sh "$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh" <event> || exit 2`.
  - **`lib/sdlc_engine/resources/defaults/harness-profiles.json`.** The `codex` guidance gains one sentence: with
    `sdlc bind codex` in an initialized repo, Codex's `PreToolUse` hooks block once the project and the hooks are
    trusted in `/hooks`. Its `capability` stays `passive`, and "advisory" and "does not synchronously block" stay, as
    `tests/test_packaging.py` pins them.
  - **`tests/test_canonical.py::Boundaries`** is widened:
    - `test_protected_paths_untouched` also excludes `defaults/protected-paths` (R-13), and the four resources files
      below;
    - `test_resources_only_canonical_added` also accepts adding the two templates and modifying
      `defaults/harness-profiles.json` and `defaults/protected-paths` under `resources/`. Nothing else, and no
      deletion.

    A probe in a scratch clone (another file under `resources/` changed) must still fail both.
  - **Files:** the three resources files above (create, create, modify), `tests/test_canonical.py` (modify),
    `tests/test_codex_launcher.py` (create).
  - **Test first:** `tests/test_codex_launcher.py::Launcher`, red before the files exist. It runs the rendered
    launcher with `sh` and a fake `sdlc_engine` in a temp `ZOUJ_SDLC_LIB` whose `adapters/codex.main` returns a chosen
    status or raises:
    - statuses 0 → 0, 2 → 2, 1 → 2, 3 → 2, and an exception → 2;
    - no engine anywhere → 2 with `G-FAIL-04`;
    - `python3` missing from `PATH` with `/usr/bin/python3` absent (`PATH` and a fake root) → 2;
    - TERM sent mid-run → 2 with `G-FAIL-05`;
    - a repo-local `lib/sdlc_engine/adapters/codex.py` that would exit 0 is never imported (run from that repo, with
      no `ZOUJ_SDLC_LIB` and no installed package → 2);
    - the file has 40 lines or fewer and contains no `jq`, `sed`, `awk`, `grep` or `read`.

    `::HookTemplate` checks the following:
    - three groups; the matchers of R-9; `timeout` 60, 30 and 600; `statusMessage`s starting with `sdlc-`; every
      command ending in `|| exit 2`;
    - each command run by `sh -c` in a directory without the launcher, or outside a git repo, exits 2.
  - **Mutants**, run once and recorded:
    - drop the `case` default → a status-1 engine passes;
    - drop `|| exit 2` from one template command → the missing-launcher case passes.
  - Covers: AC-1, AC-5
- [x] **S2**: Protect `.codex/` (R-13).
  - **`defaults/protected-paths` and its byte copy `lib/sdlc_engine/resources/defaults/protected-paths`.** Two lines
    beside `.claude/settings.json`:
    - `.codex/hooks.json guardrails are human-owned; propose the change in chat`;
    - `.codex/sdlc-hook.sh guardrails are human-owned; propose the change in chat`.
  - **`cli.HUMAN_OWNED_RE`** gains `\.codex/hooks\.json$|\.codex/sdlc-hook\.sh$`.
  - **Files:** the two `protected-paths` copies (modify), `lib/sdlc_engine/cli.py` (modify),
    `tests/test_codex_protection.py` (create).
  - **Test first:** `tests/test_codex_protection.py`, red before the change.
    - Through the Claude Code adapter in an initialized repo, the agent is refused (`G-FILE-03`/`G-FILE-04`, as for
      `.claude/settings.json`):
      - a `Write` of `.codex/hooks.json` and of `.codex/sdlc-hook.sh`;
      - shell writes (`echo x > .codex/sdlc-hook.sh`, `sed -i … .codex/hooks.json`, `rm .codex/sdlc-hook.sh`).
    - `lifecycle.agent_may_write(root, ".codex/hooks.json")` is False.
    - A `Write` of `.codex/config.toml` is **not** newly refused (not in R-13).
    - The packaged copy equals `defaults/protected-paths` byte for byte.
    - The 911-entry corpus still replays unchanged (it has no `.codex` path).
  - **Mutant:** remove the launcher line from the packaged copy only → the byte-equality test and an installed-engine
    case fail.
  - Covers: AC-3
- [x] **S3**: The adapter: entry point, fail-closed handling and shell calls (R-1, R-2, R-3 without `apply_patch`,
  R-7, R-18).
  - **`lib/sdlc_engine/adapters/codex.py`:**
    - **Contract.** `HOOKS = {"pre-tool-use": "zouj-ai-sdlc", "user-prompt-submit": "prompt", "stop":
      "stop-verify"}` and `CAPABILITIES = {"pre-tool-use": "blocking"}`.
    - **`to_call(name, data, raw, env)`** returns the core `ToolCall`, built from the translated Claude-shaped payload
      through `claude_code.to_call`, with `CLAUDE_PROJECT_DIR` set to R-2's root in a copied env.
    - **`main(argv)`** reads stdin, dispatches by event, and encodes with `claude_code.encode_decision`.
    - **Shell translation.** `tool_name` in {`Bash`, `shell`, `local_shell`, `exec_command`}. The command is read as
      R-3 says (string; `[sh|bash|zsh, -c|-lc, script]`; any other list → `shlex.join`; anything else → `G-FAIL-02`),
      and `workdir`/`cwd` are resolved against the payload's `cwd`.
    - **Judgment.** guard-bash, then guard-deploy, through `port.decide`, then the gate through
      `cli_hooks.HOOKS["pre-bash"]` with `cli_hooks._arm_backstop`, as `dispatch` arms it. The first block wins, and
      exit 2 carries its message.
    - **Failures.** Any exception is `port.internal` (`G-FAIL-05`), a gate crash is `G-FAIL-01` (`dispatch`'s
      text), an unknown event or tool is `G-FAIL-05`, and a payload that isn't readable is `G-FAIL-02`.
  - **`tests/fixtures/codex-payloads/`** (create): `pre-tool-use-bash.json`, `-exec-command-list.json`,
    `-workdir.json`, `-malformed-*.json`, `user-prompt-submit.json` and `stop.json`. Each has a `"source"` key citing
    the documented fields (`learn.chatgpt.com/docs/hooks`, 2026-12-19). The adapter drops that key before reading.
  - **Files:** `lib/sdlc_engine/adapters/codex.py` (create), `tests/fixtures/codex-payloads/*` (create),
    `tests/test_codex_adapter.py` (create).
  - **Test first:** `tests/test_codex_adapter.py`, red before the module exists.
    - `Contract`: `isinstance(codex, contracts.HarnessAdapter)` (structural), `blocking_capable` true for
      `pre-tool-use` only, and no import of `canonical` or `projections` (`-X importtime`).
    - `Shell`: for 40 commands drawn from the corpus (blocks and allows, every guard) and every shell `tool_name` and
      command form, the Codex result (status, stderr) equals the Claude adapter's plus `sdlc hook pre-bash`'s on the
      equivalent payload. `workdir` changes the result exactly as a `cd` would.
    - `FailClosed`: malformed stdin, a non-object, a non-string `cwd`, a non-string or non-list command, an unknown
      `tool_name` and an unknown event each exit 2 with their rule. `port.decide` patched to raise gives `G-FAIL-05`.
      `guards.check_bash` patched to raise gives `G-FAIL-01`. A watchdog-length command exits 2 within 12 s.
  - **Mutant:** the outer `except` returning 0 → `FailClosed` fails.
  - Covers: AC-1
- [x] **S4**: `apply_patch`, as a tool and inside the shell (R-4; R-3's `apply_patch` forms).
  - **`lib/sdlc_engine/adapters/codex_patch.py`** (create), stdlib only:
    - `parse(text) -> [Op]`, strict per R-4's grammar;
    - `apply_hunks(old, hunks) -> new`, matching context exactly, then ignoring trailing whitespace, then ignoring
      surrounding whitespace, as Codex's patch tool seeks;
    - `PatchError(rule, reason)` for `G-FAIL-02` (malformed: no markers, unknown header, context not found,
      Update/Delete of a missing file, Add of an existing one, two operations on one path) and `G-FAIL-03` (a patch
      over 1 MiB, a path of 4,096 bytes or more).
  - **`codex.py`** translates each operation:
    - **Add/Update** → a Claude-shaped `Write` with the full new content, run through guard-files, guard-tests (both
      `port.decide`) and the gate's `pre-edit` (`check_edit`);
    - **Move** → a `Write` of the destination plus `rm -- <source>`, through S3's shell path;
    - **Delete** → `rm -- <path>`, through S3's shell path.

    Paths are quoted with `shlex.quote`. A shell command whose first word is `apply_patch`/`applypatch`, with a
    heredoc body or one argument, is also judged as a patch. A later command-position `apply_patch` (after `;`, `&&`,
    `|`, inside `bash -c`) is `G-FAIL-05`.
  - **Files:** `lib/sdlc_engine/adapters/codex_patch.py` (create), `lib/sdlc_engine/adapters/codex.py` (modify),
    `tests/test_codex_patch.py` (create), `tests/fixtures/codex-payloads/pre-tool-use-apply-patch-*.json` (create).
  - **Test first:** `tests/test_codex_patch.py`, red before the module exists.
    - `Grammar`: each well-formed op parses; each malformed form gives its rule and cause; the bounds give
      `G-FAIL-03`.
    - `Hunks`: exact, trailing-whitespace and surrounding-whitespace matches; multiple hunks; `*** End of File`;
      context not found → `G-FAIL-02`.
    - `Judgment`, in an initialized repo in states 1–4:
      - an Update of `plan.md` that changes `status:` gives `G-ART-01`, as a Claude `Edit` does;
      - an Update of a locked code file in state 2 is refused by the gate;
      - a Delete of `.aiops/0001-x/intent.md` gives `G-ART-05`, as `rm` does;
      - a Move of a file into `.aiops/` is refused, and a Move of `.aiops/…` away is refused for its source;
      - a patch with one allowed and one refused op is refused, naming the refused path;
      - a patch adding `.env` gives the secret rule.
    - `ShellPatch`: `apply_patch <<'EOF' … EOF` judged as the patch; `x; apply_patch <<'EOF'…` → `G-FAIL-05`;
      `bash -c "apply_patch …"` → `G-FAIL-05`.
  - **Mutants:**
    - Move without the `rm` of its source → a Move of `.aiops/…` away passes;
    - the loop stopping after the first op → the mixed patch passes.
  - Covers: AC-1
- [x] **S5**: MCP tools, prompt submission and end of turn (R-5, R-6).
  - **`codex.py`:**
    - **MCP.** An `mcp__*` tool goes through guard-deploy with the tool name kept.
    - **Prompt submission.** `user-prompt-submit` matches `cli.APPROVE_RE` only. It then runs `hook_prompt`'s approval
      branch (`approvals.approve(root, intent, kind, via="prompt")`) and prints
      `{"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": msg}, "systemMessage":
      msg}`. `cli.PROFILE_RE` and every other prompt give exit 0 with no output, and nothing happens without
      `.aiops/`. An error gives exit 0, approves nothing, and writes the message to stderr.
    - **End of turn.** `stop` runs `claude_code._inner_main("stop-verify")`, so `stop_hook_active` is read first,
      exactly as in Claude Code.
  - **Files:** `lib/sdlc_engine/adapters/codex.py` (modify), `tests/test_codex_adapter.py` (modify), the
    `user-prompt-submit` and `stop` fixtures (modify or create).
  - **Test first:** red before the change.
    - `Mcp`: `mcp__x__deploy` and the corpus's MCP entries give the Claude result; `mcp__fs__read` is allowed.
    - `Prompt`: in a temp repo with a drafted plan, the fixture with `Plan Approved 0001` opens the gate. The approval
      commit's message, trailer, single-file content and front matter are equal to a Claude `hook_prompt` run's in a
      twin repo (times masked). `/zouj-ai-sdlc:setup solo` writes nothing (no config change, no commit). `hello`
      prints nothing. Without `.aiops/`, nothing happens.
    - `Stop`: with a Makefile whose `check` fails → exit 2 with `G-STOP-01`; with `stop_hook_active: true` and
      `inner_loop` patched to raise → exit 0 once.
  - **Mutant:** accept `PROFILE_RE` in the prompt path → the setup case fails.
  - Covers: AC-2
- [x] **S6**: The `json-items` ledger kind (R-11).
  - **`projections.py`:**
    - `KINDS` gains `json-items`.
    - **`class JsonItemsKind`**, with the same interface as `JsonKind`:
      - `plan` reads with `_strict_loads` (≤ 1 MiB, regular file, no symlink, no duplicate keys);
      - it appends the item to the array at the pointer, creating the array, the parent keys or the file and recording
        `created_file`/`created_keys`;
      - it splices the text through `_Json`, taking the newline (LF/CRLF) and indentation from the file (a new file:
        LF, two spaces);
      - it re-parses and compares with the old document plus the item, else refuses.
    - **`state`:** current when an element equals the recorded value; modified when an element carries the recorded
      `statusMessage` with another value; missing when there's neither.
    - **`delete`:** removes exactly the recorded items, then the created keys and file once empty. Postcondition:
      the parse equals the document before the bind, and the bytes outside the removed spans are unchanged.
    - **`validate_entry`/`_validate_owner`** check the pointer (`["hooks", <Event>]`), `items` (a list of
      `{"pointer", "value"}`), that every handler `command` names `.codex/sdlc-hook.sh` and every `statusMessage`
      starts with `sdlc-`, and that `created_*` are booleans or lists. An invalid entry names no harness (0038 R-7).
  - **Files:** `lib/sdlc_engine/projections.py` (modify), `tests/test_projections.py` (modify).
  - **Test first:** `tests/test_projections.py::JsonItems`, red before the kind exists.
    - Apply into:
      - no file;
      - `{}`;
      - an existing `hooks` with the user's own `PreToolUse` group;
      - 4-space and tab indentation;
      - CRLF;
      - a file with no final newline.
    - Each result: the user's bytes are kept around the spliced span, it parses, and it holds the item.
    - A reapply is a noop. Remove gives back the exact bytes in each case.
    - An edited item is kept and reported `modified`; a deleted one is `missing`.
    - Refused with nothing written: invalid JSON, duplicate keys, `hooks` not an object, `PreToolUse` not an array,
      over 1 MiB, a symlink.
    - `LedgerTamper` cases: a bad pointer, a missing marker, a non-boolean flag.
  - **Mutants:**
    - skip the re-parse check while splicing at a wrong offset (a seeded off-by-one) → the byte tests fail;
    - delete without `created_keys` → the "no file" round trip leaves `{}`.
  - Covers: AC-3
- [x] **S7**: `desired("codex")` and `bind codex` (R-10, R-12, R-14).
  - **`projections.desired("codex")`** appends, after 0037's specs:
    - the `file` `.codex/sdlc-hook.sh` (the S1 template);
    - one `json-items` spec at `.codex/hooks.json` (the S1 template's three items).

    Those two exist for `codex` only. `run_bind` prints R-14's three lines after a bind that wrote hook items.
    `upgrade` prints that a changed hook needs a new `/hooks` review. Run by the agent, the `.codex/` writes are
    refused with the human's command (S2's `HUMAN_OWNED_RE`).
  - **Files:** `lib/sdlc_engine/projections.py` (modify), `tests/test_projections.py` (modify),
    `tests/test_projection_integration.py` (modify).
  - **Test first:** red before the change.
    - `tests/test_projections.py::CodexDesired`:
      - `desired("codex")` = 0037's specs + those two, in order;
      - `desired("claude")`, `("gemini")` and `("opencode")` are unchanged: their `file` specs equal those of a
        copy of `main`'s mapping rendered here, and the 28 `.agents/` files equal `gemini`'s;
      - nothing under `.codex/agents/` or at `.codex/config.toml`.
    - `tests/test_projection_integration.py::CodexBind`:
      - `bind codex` writes the launcher and the three items and prints the trust lines;
      - a second bind says "already current";
      - agent-run (`CLAUDECODE=1`, state 4) refuses the `.codex/` paths with `sdlc bind codex` in the human's
        command, and still binds `.agents/`;
      - without `.aiops/` it stays guidance-only.
  - **Mutant:** add the `.codex` specs for `opencode` too → `CodexDesired` fails.
  - Covers: AC-3
- [x] **S8**: The conformance suite (R-15, R-16).
  - **`tests/test_conformance.py`** replays each of the 911 corpus entries in its setup through both adapters:
    - the Claude adapter as the corpus records it;
    - the Codex adapter on R-15's translation:
      - `Bash` → `Bash`;
      - `mcp__*` as is;
      - `Write` → `apply_patch` Add, or Delete + Add when the file exists;
      - `Edit`/`MultiEdit` → `apply_patch` Update from the file before and after;
      - `raw` stays malformed.

    It compares status, rule id and stderr.
  - **The two fixtures:**
    - `tests/fixtures/codex-unexpressible.json`: entry id → reason. Read/Grep/Glob (guard-read), `NotebookEdit`,
      guard-deploy's `Write`, and any Claude-only field.
    - `tests/fixtures/codex-differences.json`: entry id → expected Codex stderr and the reason.
  - **The checks.** The test fails on:
    - an unlisted difference;
    - a listed id that matches or doesn't exist;
    - an entry in both lists;
    - a total that isn't 911.

    The counts (compared, unexpressible, listed differences) are written to the Deviation log when the step lands.
  - **`::Gates`** runs R-16's hand-written cases through both adapters in a repository in states 1 to 5: shell writes
    to locked code, `status:`/`approved-*` edits, an `.aiops/` delete via patch, and an artifact body update.
  - **Files:** `tests/test_conformance.py` (create), the two fixtures (create).
  - **Test first:** integration coverage over S3–S5, declared as such. Its red evidence is the mutants:
    - a seeded translation fault (`workdir` ignored) → the `cd`-dependent entries differ;
    - an entry removed from `codex-unexpressible.json` → "not compared" fails;
    - a stale id added → the stale check fails.
  - Covers: AC-4
- [x] **S9**: Projection round trips (R-17).
  - **`tests/test_projection_integration.py::CodexRoundTrip`.** The fixture repository holds:
    - a user `.codex/config.toml` with `[hooks]`, `[[hooks.PreToolUse]]`, comments and CRLF;
    - a user `.codex/hooks.json` with its own `PreToolUse` group, CRLF;
    - 0037's user files.

    The cases:
    - **Orders.** Bind `codex` with each other harness, then unbind in every order of the four, paired as in 0038
      S6. The tree, `install-state.json` aside, is byte-identical to before. `.codex/config.toml` has the same bytes
      and `mtime_ns` throughout, and no `.codex/agents/` appears.
    - **User edits.** An edited item or launcher is kept by `upgrade`, `repair` and `unbind`, and reported
      `modified`.
    - **Missing launcher.** A deleted launcher comes back with `repair --yes`.
    - **Unrecorded content.** Content where the launcher goes is refused with nothing written.
    - **Version bump.** It marks the items `stale`; `upgrade --yes` replaces them and prints the `/hooks` re-review
      line.
    - **Old engine.** `_bound_mappings`/`desired` patched to `main`'s (no `.codex` specs): `list-installed` exits 0,
      and `unbind codex` refuses the unknown kind with the procedure. This is the documented "unbind before
      downgrading".
  - **Timing.** The integration module is measured. The budget is 30 s locally, with the paired-run count as the
    knob, and any change is logged.
  - **Files:** `tests/test_projection_integration.py` (modify).
  - **Test first:** integration coverage over S6–S7, declared as such. Mutant: the `json-items` delete leaving its
    created `hooks` key → the order runs fail.
  - Covers: AC-3
- [x] **S10**: Docs (R-8's install note, R-14, R-18).
  - **`README.md`:**
    - The install and quickstart sections say that Codex hooks need the engine as an installed package or
      `ZOUJ_SDLC_LIB`. In this repository itself one of the two is needed, since the launcher never reads the
      working-tree `lib/`.
    - The `bind` section describes `.codex/hooks.json`, the launcher, the trust model (a trusted project, the
      `/hooks` review pinned to each hook's hash) and "unbind before downgrading".
  - **`docs/architecture.md`:**
    - the session diagram and the adapters paragraph gain the Codex adapter;
    - the threat model gains rows for agent edits of `.codex/` (R-13), an approval typed in a session the agent
      starts (no `CLAUDECODE` equivalent), and Codex's undocumented failure handling and hosted tools;
    - "Left open by 0039" names the shell `apply_patch` forms refused rather than read, the Codex behaviours the
      fixtures can't prove, and that no live Codex CLI runs in CI.
  - **`CHANGELOG.md` `[Unreleased]`.**
  - **Files:** `README.md`, `docs/architecture.md`, `CHANGELOG.md` (modify).
  - **Test first:** none (docs). `tests/test_docs.py` checks run in S11, and a doc assertion in
    `CodexBind::test_docs` checks that the README names `ZOUJ_SDLC_LIB` and `/hooks`.
  - Covers: AC-5
- [x] **S11**: Verify the boundaries.
  - `make check` passes, the 911-decision corpus included.
  - `bin/sdlc validate --all --ci --base main` reports 0 errors.
  - **Under `resources/`:** `git diff --name-status main -- lib/sdlc_engine/resources/` lists exactly the two added
    templates and the two modified defaults.
  - **Protected and plugin paths:** `git diff --name-only main` lists nothing under `core/`, `guards/`,
    `.claude-plugin/`, `hooks/`, `skills/`, `agents/`, `adapters/claude_code.py`,
    `canonical/harnesses/claude-code.json` or the corpus.
  - **Other constraints:**
    - `cli.COMMANDS` has 23 entries;
    - every changed Python file parses as 3.9, stdlib imports only;
    - `-X importtime` shows no hook importing `canonical` or `projections`.
  - **Byte check against `git archive main`** in a new scratch directory. `desired()` for `claude`, `gemini` and
    `opencode`, and codex's 0037 specs, hash identically.
  - **Files:** none. The evidence goes into the Deviation log and `review.md`.
  - **Test first:** n/a (verification).
  - Covers: AC-1, AC-3, AC-5

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| A translation error lets a Codex call through that Claude Code blocks | Medium | High | S8 replays all 911 entries through both adapters, and any unlisted difference fails. S3–S5 each compare with the Claude path on the same call. Seeded mutants prove the tests catch faults. |
| The `apply_patch` hunk application differs from Codex's, so the judged content isn't what Codex writes | Medium | Medium | The three matching levels follow Codex's documented seek order. A hunk that doesn't apply blocks. The residual (Codex applying where the adapter refused, or the reverse) only ever refuses more. It is documented in Known gaps. |
| A payload field differs from the documentation (for example, `exec_command`'s `tool_name` or the command's shape) | Medium | Medium | Several names and shapes are accepted (R-3), and an unknown shape blocks. CI uses only documentation fixtures, so "Left open by 0039" names the unproven fields. |
| The `json-items` splice damages a user's `hooks.json` | Low | High | Re-parse against the old document plus the item before any write. S6 and S9 run byte round trips on LF, CRLF, tabs, 4 spaces and no final newline, and the seeded off-by-one mutant must fail. |
| The fourth `resources/` file (`defaults/protected-paths`) is seen as scope creep | Medium | Low | Named in the Approach for approval with this plan. S2 keeps the two copies equal with a byte test. |
| Codex skips a hook changed by `upgrade` until it is reviewed again, so the guards are off meanwhile | High | Medium | `upgrade` and the README say so. It's Codex's trust design and can't be avoided. The CI audit stays the guarantee. |
| The integration suite grows past its budget | Medium | Low | The paired runs are the knob (0038). Measured in S9, with any change logged. |
| The launcher picks a planted `python3` when `/usr/bin/python3` is missing | Low | Medium | Same order as the Claude plugin's guards (`/usr/bin/python3` first). Documented in the threat model as the same residual. |

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_codex_launcher.py::Launcher`, `::HookTemplate` | integration | Every launcher or engine failure, and a missing launcher, blocks; the working-tree `lib/` is never imported |
| AC-1 | `tests/test_codex_adapter.py::Contract`, `::Shell`, `::FailClosed`, `::Mcp` | unit | Shell, `exec_command` and MCP calls decide as Claude Code does; every error blocks with its `G-FAIL` rule; `PreToolUse` alone is declared blocking |
| AC-1 | `tests/test_codex_patch.py::Grammar`, `::Hunks`, `::Judgment`, `::ShellPatch` | unit | `apply_patch` is parsed strictly and every written, moved or deleted path is judged by the existing rules |
| AC-2 | `tests/test_codex_adapter.py::Prompt`, `::Stop` | integration | `Plan Approved NNNN` opens the gate with Claude Code's commit and trailer; setup and other prompts do nothing; the stop check blocks and lets a second stop through |
| AC-3 | `tests/test_codex_protection.py` | integration | The agent can't write `.codex/hooks.json` or the launcher, through Edit/Write or the shell; both `protected-paths` copies are equal |
| AC-3 | `tests/test_projections.py::JsonItems`, `::CodexDesired` | unit | The `json-items` kind splices and removes only its items, byte for byte; `desired()` adds only the codex hooks and launcher |
| AC-3 | `tests/test_projection_integration.py::CodexBind`, `::CodexRoundTrip` | integration | `bind codex` installs, reports trust and refuses the agent; every unbind order restores the tree, with `.codex/config.toml` untouched and no agents |
| AC-4 | `tests/test_conformance.py`, `::Gates` | integration | All 911 entries are compared, listed as not expressible, or listed as differences with reasons; the gate cases agree in states 1–5 |
| AC-5 | `make check`, `bin/sdlc validate --all --ci --base main`, S11's diff, parse, import and byte checks, `tests/test_canonical.py::Boundaries` | verification | The constraints hold; only the four approved files change under `resources/`; the docs state the limits |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-19 | S1 | The launcher exits 0 with a warning, not 2, when the engine can't run for `user-prompt-submit` or `stop`; `pre-tool-use` still exits 2 on every failure (`test_non_guard_events_never_block_on_a_launch_failure`). | R-8 says every other status becomes exit 2, but Codex reads exit 2 on Stop as "continue", so a missing engine would loop on every stop, and on UserPromptSubmit it would block every prompt; R-7 already has the adapter's prompt errors exit 0. Neither event is a guard (`CAPABILITIES` declares only `pre-tool-use` blocking). | S1 commit |
| 2026-12-19 | S1 | `test_canonical.py::Boundaries::test_protected_paths_untouched` also excludes the two new adapter modules, `adapters/codex.py` and `adapters/codex_patch.py`, besides the four approved resources files and `defaults/protected-paths`; every 0039 exclusion landed in S1. | That test guards all of `lib/sdlc_engine/adapters/`, where spec R-1 and R-4 add the two modules; the plan named only the resources files. | S1 commit |
| 2026-12-19 | S1 | The "no engine" and "no python3" cases run a copy of the launcher with the module name (`sdlc_engine_absent`) or `/usr/bin/python3` renamed, not a host-dependent `skipTest`. The template test also runs each hook command with an `sh` that is bash. | `test_core.Hygiene` forbids a skip whose reason isn't a listed host condition (the first `make check` failed on it). dash exits 2 by itself on a missing script, so without a bash `sh` the `|| exit 2` mutant survived. | S1 commit |
| 2026-12-19 | S1 | None: evidence. Red first: `test_codex_launcher` 9 failures, 4 errors before the files existed; `Guidance` 1 failure before the guidance line. Mutant 1, the launcher's final `exit 2` made `exit "$rc"`: 7 failures (status 1, 3 and a raise, no engine, no python3, the working-tree cases). Mutant 2, `|| exit 2` dropped from the Stop command: 3 failures (both bash-`sh` cases, the template shape). Both restored, never committed. | Evidence the plan asks for (S1). | S1 commit |
| 2026-12-19 | S2 | 0035's `test_projections.py::Boundaries::test_protected_paths_untouched` was widened as well, by `ALLOWED_0039`: the two adapter modules and both `protected-paths` copies, nothing else. | It guards `adapters/` and both `protected-paths` copies too; the plan named only `test_canonical.py`'s boundary tests (the second `make check` failed on it). | S2 commit |
| 2026-12-19 | S2 | None: evidence. Red first: 9 failures, once `Shell`'s two tests ran in state 4 (in state 1 the read-only lock refused the writes, which proved nothing about R-13). Mutant: the launcher line removed from the packaged copy only. `Lists::test_both_copies_list_the_targets` fails; the plan also expected an installed-engine case, but no such test exists, and the byte-equality test is what pins the packaged copy. Restored, never committed. | Evidence the plan asks for (S2). | S2 commit |
| 2026-12-19 | S3 | An unknown event is `G-FAIL-02` (spec R-7), not `G-FAIL-05` as the plan's S3 said; an unknown tool is `G-FAIL-05` (R-5). The fixtures' `source` note is dropped by the tests' loader, not by the adapter. The stuck-gate test checks the adapter's exit 1 within 20 s (the watchdog patched to 1 s, so the backstop fires at 3 s; faulthandler writes its trace to the gate call's temporary stderr), not "exit 2 within 12 s": the launcher's mapping of 1 to 2 is S1's test. | The spec decides the rule ids. The adapter never sees a fixture field. The gate call runs `cli_hooks.dispatch` in-process with stderr on a temporary file, because faulthandler needs a file descriptor. | S3 commit |
| 2026-12-19 | S3 | None: evidence. Red first: 47 failures, 4 errors before the module existed. The 40 corpus commands (every shell tool name, string and `bash -lc` list forms) give the same exit status and stderr as Claude Code's guard-bash, guard-deploy and `engine.sh pre-bash` chain. Mutant: the outer `except` returning 0. `FailClosed::test_crashes` fails. Restored, never committed. | Evidence the plan asks for (S3). | S3 commit |
| 2026-12-19 | S4 | An Update or Delete reads the current file within 16 MiB (`G-FAIL-03` over it), and a hunk with no lines is `G-FAIL-02`. The front-matter case's rule is `G-GATE-04` (`approved-*` written only by a human approval), not `G-ART-01` as the plan's example said; the test pins equality with Claude Code's Write hooks. The matched lines become the patch's own lines, context included, as Codex writes them (a test expectation corrected). A shell `apply_patch` is refused (`G-FAIL-05`) after an operator, a bracket, a quote, `$(` or a wrapper word (`env`, `xargs`, `sh`, `bash`, `eval`, …); as an argument (`grep -rn apply_patch src`) it passes. | The spec bounds only the patch and its paths; the file bound keeps an Update within the hook's time. The rule id is the engine's own. The word list is how R-3's "a command word position" is read without a second shell parser. | S4 commit |
| 2026-12-19 | S4 | None: evidence. Red first: 20 failures, 5 errors before `codex_patch.py` existed. Mutant 1, Move without the `rm` of its source: `test_move` fails. Mutant 2, only the first operation judged: `test_every_operation_judged` and `test_move` fail. Both restored, never committed. | Evidence the plan asks for (S4). | S4 commit |
| 2026-12-19 | S5 | None: evidence. Red first: `Mcp` (all 18 corpus MCP entries), `Prompt` and `Stop` failed before the change (11 failing cases, 1 error, in the first run). The approval in a twin repository gives Claude Code's `additionalContext`, commit author, message and trailer, single-file commit and `plan.md` (times and paths masked). Mutant: `cli.PROFILE_RE` accepted on the prompt path. 5 failures in `Prompt` (`/zouj-ai-sdlc:setup` scaffolded the bare repository). Restored, never committed. | Evidence the plan asks for (S5). | S5 commit |
| 2026-12-19 | S6 | The `json-items` owner record holds `items` (`[{"pointer", "value"}]`), `sha256` and `version` as the spec says, but what the engine created is recorded in the existing target facts `created_parents`, `empty_inner`, `created_file` and `created_dirs`, not in a new `created_keys`. `_jvalue` now records each array element's span (additive; its other callers read only `type`). An existing file with no layout (`{}`) gets two-space indentation, as a new file does. | The shared fact machinery (`_lift`, `_merge_facts`, `validate_entry`) already moves, merges and validates those facts; a new name would need all of it again. | S6 commit |
| 2026-12-19 | S6 | None: evidence. Red first: `JsonItems` 12 failures, 15 errors before the kind existed. Mutant 1, the array splice off by one with the re-parse check removed: 7 failures (6 fixtures' byte round trips, `test_replace_when_stale`). Mutant 2, created parents never removed: 10 failures (8 fixtures, greenfield, stale). Both restored, never committed. | Evidence the plan asks for (S6). | S6 commit |
| 2026-12-19 | S7 | Run by the agent, `bind codex` writes everything else and leaves `.codex/hooks.json` and `.codex/sdlc-hook.sh` (human-owned since S2), printing the human's terminal command and exiting 0; any other blocked target still refuses the whole bind. The agent's `unbind codex` is refused even in state 4, because it would remove them (`BindLedger::test_agent_filter` now pins that and no longer runs the agent's unbind). | 0037's AgentRun pins that the agent's `bind codex` writes the `.agents/` files; refusing the whole bind over the hooks would undo that. Unbinding the hooks would turn the guards off, which R-13 keeps for the human. | S7 commit |
| 2026-12-19 | S7 | Four older tests were updated for codex's two new specs: `HarnessProjections::test_desired_per_harness` and `test_summary_counts` (the first bind also prints R-14's note, so the line cap counts the rest), `GeminiProjections::test_desired_gemini_equals_codex_files` and `GeminiBind::test_bind_gemini_after_codex` (the launcher is codex's alone). The bind summary counts a file right under a top directory in that directory (`2 in .codex`), where it was `1 in .codex/hooks.json, 1 in .codex/sdlc-hook.sh`. | R-10 adds the specs these tests pinned. The summary change keeps 0037's one line per directory. | S7 commit |
| 2026-12-19 | S7 | R-14's note is printed after a bind, upgrade or repair that wrote the launcher or the hook items, not after an `already current` bind; it also says which engine the launcher runs (R-6). The `/hooks` re-review is the same note, since an upgrade that changed a hook wrote it. | One note for the three commands; a bind that changed nothing changed no hash. | S7 commit |
| 2026-12-19 | S7 | None: evidence. Red first: 6 failures, 2 errors (`CodexDesired` 2/2, `HarnessProjections::test_desired_per_harness`, `CodexBind` 5/5). Mutant: the `.codex` specs added for opencode too: 46 failures (`CodexDesired` 3, `test_desired_per_harness` 2, `test_co_owner_product` 25 and `test_paired_orders` 16 with their parents). Restored, never committed. | Evidence the plan asks for (S7). | S7 commit |
| 2026-12-19 | S8 | Each entry is compared with Claude Code's whole hook chain for the call (`hooks/hooks.json`'s PreToolUse matchers, first block wins, pinned by `test_claude_hooks_match`), run in the same fixture, not with the one hook the corpus records; `test_core_parity` already pins each hook to its record. The Codex side runs the shipped launcher with `ZOUJ_SDLC_LIB`. A `Write` of an existing file becomes an Update from the file's text to the new content, not Delete + Add. | The Codex adapter runs the whole chain for a call (R-2), so a one-hook record would show every later hook's block as a difference. The parser refuses two operations on one path (S4), so Delete + Add would be G-FAIL-02 for every existing file; an Update judges the same whole new text. | S8 commit |
| 2026-12-19 | S8 | Counts: 911 entries; 758 compared, 726 of them identical; 32 listed differences, all blocks: 13 malformed payloads (same G-FAIL-02, the adapter's words), 11 patch paths named absolute (same rule), 4 paths of 4,096 bytes or more (G-FAIL-03 from the patch reader, G-FAIL-05 from guard-files), 4 Bash calls with no `tool_input` (allowed by Claude Code's hooks, G-FAIL-02 here). 153 not expressible: Read 74, Grep 38, Glob 16, guard-deploy's Write 6, a line break in a path 4, NotebookEdit 3, no `tool_name` 3, Edit or MultiEdit of a missing file 4, an `old_string` not in the file 2, no or an empty `file_path` 3. The module runs in about 42 s (11 workers). | The plan asks for the counts in the log. | S8 commit |
| 2026-12-19 | S8 | None: evidence. Integration coverage over S3–S5, declared as such: the corpus and `Gates` passed once the lists were drafted from the first run, whose 36 differences and 149 untranslated entries were each read. Mutant 1, the plan's `workdir` ignored: the corpus can't see it (Claude Code's payloads have no `workdir`), and `test_codex_adapter.Shell::test_workdir_is_a_cd` fails (3 subtests). Mutant 2, guard-tests skipped for patch writes: 17 unlisted differences, every one a `tests-*` entry. Mutant 3, `000-init` removed from `codex-unexpressible.json`: "not compared" fails. Mutant 4, a stale id added to `codex-differences.json`: the stale check fails. All restored, never committed. | Evidence the plan asks for (S8). | S8 commit |
| 2026-12-19 | S9 | "User edits": an edit to one hook item keeps all three, through `upgrade`, `repair` and `unbind`, because the three are one recorded projection with one hash, as 0035 keeps any modified projection whole. "Version bump": a bump alone leaves the items `current`, since their bytes and so Codex's hash don't change (the template embeds no version), and a changed template is what makes them `stale`; `upgrade --yes` then replaces them and asks for the `/hooks` review. "Old engine": main's engine is simulated by patching `KINDS`, `KIND_IMPL` and `desired` to main's shape, not by running `main`'s code, which will hold `json-items` once this merges. The order runs drop the user's `hooks.json` in half of them, so the engine both adds to an existing file and creates one. | The plan expected the unedited items to go and a bump alone to stale them; both follow 0035's rules otherwise. S11 runs main's real engine against a bound repository once, as evidence. | S9 commit |
| 2026-12-19 | S9 | None: evidence. Integration coverage over S6–S7, declared as such: `CodexRoundTrip` (6 tests) passed on its first run but for `test_user_edits_kept`, whose expectation is corrected above. Mutant: the `json-items` delete leaving its created `hooks` key: `test_orders` fails the 12 runs without a user `hooks.json` (the file is then left behind). Restored, never committed. Timing: `test_projection_integration.py` runs in 23.4 s (18.0 s before S9; budget 30 s), so the paired run count stays at 24. | Evidence the plan asks for (S9). | S9 commit |
| 2026-12-19 | S10 | `COMMANDS-QUICK-REF.md`, `docs/install.md` and `docs/adoption.md` also change, one sentence each: they said Codex never blocks, which `bind codex`'s hooks make wrong; each keeps "advisory" for the guidance itself, as `test_docs` requires. The README's install note also says that `-I` skips user site-packages, so a `pip install --user` or pipx install isn't seen and `ZOUJ_SDLC_LIB` is the way for those. The doc assertion is `CodexBind::test_docs`, as the plan says. | The plan named only the README, architecture.md and the CHANGELOG; leaving the other three would state a limit that no longer holds. The `-I` note follows from S1's launcher (R-6). | S10 commit |
| 2026-12-19 | S10 | None: evidence. Docs; `test_docs` and `CodexBind::test_docs` pass. | No test-first for docs (S10). | S10 commit |
| 2026-12-19 | S11 | README: "CI's approval audit is the hard guarantee" (was "the guarantee", wrapped). S11 left unticked. | `test_cli.Docs::test_governance_engine_positioning` allows "guarantee" in the README only as "the hard guarantee" on one line; the first `make check` failed on it. The step's first check, `make check` passes, isn't met on this machine yet (next row). | S11 commit |
| 2026-12-19 | S11 | Evidence so far: `make check` ran 1,327 tests in 817 s with 1 failure (the line above, fixed; `test_cli.Docs`, `test_docs` and `CodexBind` pass since) and 2 errors, `test_packaging.PackageBuild::test_neutral_guidance` and `::test_clean_installs_run_without_checkout`: `venv`'s `ensurepip` fails with `ENOSPC` because `/tmp` (a 3.8 GB tmpfs) has 276 MB free. The same test fails the same way on `git archive main`, and passed on S1's tree earlier the same day. Freeing `/tmp` needs `rm -rf`, which the session's auto-mode rules deny, so the human reruns `make check` once space is freed. | An environment limit, not a change of this branch; recorded so that S11 is ticked only after a green run. | S11 commit |
| 2026-12-19 | S11 | Verified: `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors. `git diff --name-status main -- lib/sdlc_engine/resources/` lists exactly the four approved files (`A` codex-hook.sh, `A` codex-hooks.json, `M` harness-profiles.json, `M` protected-paths). Nothing changed under core/, guards/, .claude-plugin/, hooks/, skills/, agents/, `adapters/claude_code.py`, `canonical/harnesses/claude-code.json`, `canonical/`, `resources/canonical/` or the corpus. `cli.COMMANDS`: 23. The 13 changed Python files parse with `feature_version=(3, 9)`, the engine's import only the stdlib, and no post-3.9 API was found (no 3.9 interpreter is installed here; CI runs 3.12). `-X importtime`: neither adapter, `cli`, `guards`, `inner_loop` nor `hook session-start` loads `canonical` or `projections`; `adapters.codex` imports in 23 ms (`claude_code` 9 ms). Byte check against `git archive main` in a new scratch directory: `desired()` hashes identically for claude (42 specs), gemini and opencode (29 each); codex's 29 specs from main differ only in the `AGENTS.md` region (S1's approved guidance sentence), its 28 `.agents/` files identical, then the two `.codex` specs. Boundaries probe in a scratch clone (local commits, never pushed): a line added to `resources/templates/bindings/agents.md` fails both `test_canonical.Boundaries` tests, and a line in `adapters/claude_code.py` also fails `test_projections.Boundaries`. | The plan's verification (S11). | S11 commit |
| 2026-12-19 | S11 | Not run: main's real engine against a repository with `bind codex`'s hooks (S9's row offered it). | Binding the hooks needs the human's run: the agent's bind leaves `.codex/` alone (R-13), and clearing `CLAUDECODE` to act as the human is refused by G-ENV-02. `CodexRoundTrip::test_old_engine` (main's kinds and specs, patched) stands. | S11 commit |
| 2026-12-19 | S11 | None: `make check` rerun after the maintainer freed `/tmp`: lint, typecheck and 1,327 tests OK in 854 s (exit 0), the two `test_packaging` cases included. S11 ticked. | The step's first check (the ENOSPC row above). | S11 commit |
| 2026-12-19 | R1 | R1-1, R1-2 (HIGH) fixed: `_shell_patch` (`adapters/codex.py`) now finds `apply_patch`/`applypatch` in the command with quotes and backslashes removed, and reads only `apply_patch` alone with a quoted heredoc, an unquoted heredoc or a double-quoted argument holding no `$`, backquote or backslash, or one single-quoted argument; an argv `[apply_patch, <patch>]` is read as given. Every other mention is G-FAIL-05, but a search that can't run it (`grep`, `rg`, `git grep`, `git log`, `echo`, `printf`, with no operator, substitution, redirect, brace or `--pre`). `<<-` is no longer read (bash strips its tabs). The `_AP_START_RE`/`_AP_COMMAND_RE` word lists are gone. | Round 1: six spellings ran a Delete of `intent.md` unjudged, and bash's expansion of an unquoted heredoc or a double-quoted argument wrote `.claude/settings.json`. Stricter than before: a command that only mentions apply_patch (a file written by `cat <<EOF` that names it) is refused. | round-1 fix commit |
| 2026-12-19 | R1 | R1-3 (HIGH) fixed: `workdir` (or `cwd`) is joined and resolved with `os.path.realpath`, as the kernel's chdir follows links. | Round 1: `workdir: "l/.."` with `l` linked into `.aiops/` was folded lexically to the repo root. | round-1 fix commit |
| 2026-12-19 | R1 | R1-4 (HIGH) fixed: the adapter refuses (G-FAIL-05) any shell command that names `core.worktree` in any case, quotes and backslashes removed (`git config`, `-c`, `--config-env`, `config set`, `--worktree`). | Round 1: `core.worktree` moves `git rev-parse --show-toplevel`, so the hooks would run a launcher the agent wrote outside the repo. The check is in the Codex adapter, since `guards/` is outside this intent's scope; Claude Code's own root moving with it predates 0039 (round 1's note). | round-1 fix commit |
| 2026-12-19 | R1 | R1-5 (HIGH) fixed: each pre-tool-use call has a 25 s deadline (`DEADLINE_SECONDS`), read before each operation is applied and judged and every 256 positions of a hunk seek (`apply_hunks(…, check)`); a patch holds at most 1,000 operations (`MAX_OPS`, G-FAIL-03). `_seek` compares line by line, normalised lines computed once per level, and leaves a position at its first mismatch. | Round 1: 2,000 Deletes took 23.8 s and a 2,000-line hunk against 400 KB took 10 s, growing past Codex's 60 s hook timeout. A gate call inside keeps its own 10 s watchdog, so a call ends by about 35 s. | round-1 fix commit |
| 2026-12-19 | R1 | R1-7 (HIGH, the maintainer's decision) fixed: `.codex/config.toml` joins both `protected-paths` copies (after `.codex/sdlc-hook.sh`) and `cli.HUMAN_OWNED_RE`. `test_codex_protection.py` now lists it among `TARGETS` and checks `.codex/agents/x.toml` stays the user's (it pinned config.toml as unprotected). The architecture threat row is corrected. | Round 1: `[features] hooks = false` in an agent-written `config.toml` turns every hook off. `bind codex` still never writes it. `~/.codex/config.toml` and `$CODEX_HOME/hooks.json` stay unprotected (outside the repo; threat row). | round-1 fix commit |
| 2026-12-19 | R1 | R1-9 (MEDIUM) fixed: `_protect_engine` adds the engine's import directory (the one holding `sdlc_engine/`) to the call's PATH when it isn't inside the project, so writes there, a `.pth` beside the package included, are G-TOOL-04 for Edit/Write, `apply_patch` and the shell alike. | Round 1: with the engine in a bare package directory, an Update of its own `adapters/codex.py` was allowed. The toolchain rule needs no change; `PLUGIN_ROOT` stays as it is (it also locates the lists). | round-1 fix commit |
| 2026-12-19 | R1 | R1-11 (LOW) fixed: the duplicate-path check compares `posixpath.normpath` forms (`./src/app.py`, `src//app.py`, `src/../src/app.py`). | Round 1. | round-1 fix commit |
| 2026-12-19 | R1 | R1-12 (LOW) fixed: `test_conformance.mask` replaces each quoted text the guards cut short (`'…'`) before a listed difference is compared; the suite passes under a long `TMPDIR`. | Round 1: `tests-026-init`'s expected text depended on where the cut fell. | round-1 fix commit |
| 2026-12-19 | R1 | R1-13 (LOW) fixed: the README's Codex section gains a Limits bullet and the CHANGELOG two items: no `CLAUDECODE` equivalent, `write_stdin` and tools outside the matcher, documentation fixtures and no live Codex CLI. R1-6, R1-8 and R1-10 are documented as residuals (threat rows, "Left open by 0039"), as the maintainer decided. | Round 1; AC-5. | round-1 fix commit |
| 2026-12-19 | R1 | R1-14 (LOW) fixed: a `json-items` file nested more than 256 levels (`MAX_DEPTH`, a linear count outside strings) is refused by `read` and `delete` with nothing written, and reads as `modified` in `state`. | Round 1: about 900 levels raised `RecursionError`. `json-keys` shares the recursive reader and isn't changed (0035's). | round-1 fix commit |
| 2026-12-19 | R1 | The missing payload fixtures are added: `tests/fixtures/codex-payloads/pre-tool-use-apply-patch.json` (a Delete of `intent.md`, G-ART-05) and `pre-tool-use-mcp.json` (G-DEPLOY-02), each with its `source` note, run by `test_codex_round1.PayloadFixtures`. | Round 1's plan-conformance note (S4, R-18). | round-1 fix commit |
| 2026-12-19 | R1 | None: evidence. Test first: `tests/test_codex_round1.py` (19 tests, one per probe of R1-1 to R1-5, R1-7, R1-9, R1-11 to R1-14, and the two fixtures) ran red before the fixes: 41 failures, 4 errors with the file as committed (round 2's recount, reproduced against `861f60f`'s code; the 42 first logged came from the draft of the two cases changed after the red run; the fixture tests passed, covering S3–S5 behaviour). Two of its cases were then pointed at the rule under test (`nice` for `env -i`, which G-ENV-03 blocks first; a redirect run in state 4, past the lock). Mutants, each reverting one fix in a scratch copy of the working tree, all caught: R1-1 (11 failures), R1-2 (3), R1-3 (1), R1-4 (8), R1-5 deadline (1), operation bound (1), seek (1), R1-9 (3), R1-11 (5), R1-12 (1), R1-14 (1 error), R1-7 (1). `test_conformance` still accounts for all 911 entries with the same lists and passes under a long `TMPDIR`. | Evidence for the round-1 fixes. | round-1 fix commit |
| 2026-12-19 | R1 | None: `make check` after the round-1 fixes: lint, typecheck and 1,346 tests OK in 840 s (exit 0); `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors; `resources/` still lists exactly the four approved files, nothing changed under the protected paths, 23 commands, every changed Python file parses as 3.9. | Verification of the round-1 fixes. | round-1 fix commit |
| 2026-12-19 | R2 | R2-1 (HIGH) fixed: `_judge_patch` (`adapters/codex.py`) keeps the text each operation leaves (`state`, by real path) and reads it for a later operation, as Codex applies them in order, and `_identity` refuses (G-FAIL-02) a file named twice by its real path (links, `..`, absolute or relative) or, when it exists, its device and inode (a hard link), a Move destination included. `parse`'s lexical check stays. | Round 2: an Update through `l/plan.md` then one of `.aiops/…/plan.md`, each judged on the original file, rewrote `approved-sha256` over changed Steps (rc 0). Round 1's R1-11 row named lexical spellings only, which overstated it. Two layers: with the duplicate check switched off (a test mocks it), the sequential reading still blocks the attack (G-GATE-04). | round-2 fix commit |
| 2026-12-19 | R2 | R2-2 (MEDIUM) fixed, the maintainer's refusal option: besides a command naming `core.worktree`, a git command (or `GIT_CONFIG*` word) whose config key, the part before `=` (the value for `GIT_CONFIG_KEY_*`, after `--config-env=`), holds a `$`, backquote, brace, glob character or `(` together with `core.` or `worktree` is G-FAIL-05. Not seen, and documented as the dynamic-word residual: a key assembled from words that hold neither (`k=core.work; git config ${k}tree`). | Round 2: `x=worktree; git config core.$x <dir>` moved the top level end to end. Round 1's R1-4 row said any spelling, which overstated it; the threat row and "Left open by 0039" now say what is refused and what isn't. | round-2 fix commit |
| 2026-12-19 | R2 | R2-3 (LOW) fixed: a search that names apply_patch passes only without an option that runs a program (`--pre`, `--hostname-bin`, git grep's `-O`/`--open-files-in-pager`, `--ext-diff`, `--textconv`), and a word counts as running apply_patch also as a short option's value (`-Oapply_patch`). `$'\x61pply_patch'` and a glob matching the name (`appl?_patch`) are named in "Left open by 0039". | Round 2. | round-2 fix commit |
| 2026-12-19 | R2 | R2-4 (LOW) fixed: a command is read as running apply_patch only when a word's last path component is the name (any case), so `cat docs/apply_patch.md`, `pytest tests/test_apply_patch.py` and `ls src/apply_patch_helpers` pass; a search line may join searches with `;`, `&&` or `||` (`grep -c apply_patch README.md && echo ok`), never with a pipe; and a read of `core.worktree` (`git config [get] [--get|--get-all] [scope] core.worktree`, nothing else on the line) passes. | Round 2: four ordinary commands were false blocks. Still refused: a pipe into a program, a redirect, `xargs`, `find -exec`, `sh -c`, an assignment of the name, a heredoc body naming it. | round-2 fix commit |
| 2026-12-19 | R2 | None: evidence. Test first: `tests/test_codex_round2.py` (15 tests: the two-operation `plan.md` attack through a link, an absolute path and a hard link, the sequential reading with the duplicate check mocked off, Move and Delete reuse, the dynamic keys, the running options, the ordinary commands, the docs) ran red: 30 failures, 1 error as round 3 reproduced against `df3abe2`'s code (31 first logged, before two expectations were corrected; three passed, pinning what already held: distinct files, reuse after a Move, ordinary config). Two expectations were then corrected to the block an earlier guard gives (G-GATE-04 for the digest, G-ART-04 for `find -exec`). Mutants in a scratch copy, all caught: no duplicate check (1), no inode key (1), judged on the disk text (1), built keys pass (10), `GIT_CONFIG_KEY_*` value unread (1), running options allowed (7), any mention runs (3), reads refused (4), a pipe counted as a search (1). `test_conformance` passes unchanged (no new difference in the 911 entries). Round 2's surviving mutant (the parse loop's deadline read) is left: the per-judgment and seek reads hold the bound. | Evidence for the round-2 fixes. | round-2 fix commit |
| 2026-12-19 | R2 | None: `make check` after the round-2 fixes: 1,361 tests OK in 848 s (exit 0); `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors; `resources/` still the four approved files, nothing under the protected paths, 23 commands, Python 3.9 parse OK. | Verification of the round-2 fixes. | round-2 fix commit |
| 2026-12-19 | R3 | R3-1 (MEDIUM) fixed: `_unquoted` (`adapters/codex.py`) joins each backslash-newline before it removes quotes and backslashes, as bash joins a line continuation before it reads words, so `apply_\⏎patch` and `git config core.work\⏎tree` are read as the names. | Round 3: both split names passed; `core.work\⏎tree` moved the top level end to end. | round-3 fix commit |
| 2026-12-19 | R3 | R3-2 (MEDIUM) fixed: the PreToolUse and UserPromptSubmit commands in `codex-hooks.json` (one of the four approved `resources/` files, still four) run `git config --get core.worktree` first and exit 2 (G-FAIL-05, with the human's procedure) while it returns a value, before any launcher runs. Stop's command is unchanged: exit 2 there makes Codex continue a turn the agent can't fix. `test_codex_launcher.HookTemplate.test_shape`, which pinned the old text, now checks the prefix and that Stop is unchanged. The architecture's "a command naming it is refused" (round 2's wording) is replaced by what each check covers; the `--template` → `.git/hooks/` side finding is under "Left open by 0039", as outside 0039 and also on main. | Round 3: `git init --separate-git-dir` and `extensions.worktreeConfig` with `git init --template` set core.worktree without naming it. Checking the result in the hook also closes the split-word (`${k}tree`) and interpreter routes for the guard and prompt hooks. A changed hook needs the human's review in `/hooks` again. Left open: a stop runs from a moved top level, and what Codex does when it looks for `.codex/` in a moved top level. | round-3 fix commit |
| 2026-12-19 | R3 | R3-3 (LOW) fixed: a search's long option counts as one that runs a program when it is that option or a prefix of two letters or more (`--op`, `--open=`, `--open-files=`, `--textc`, `--ext`, `--hostname=`), `--text` excepted (git grep's own option); the `_RUNS_RE` regex becomes `_runs_program`. | Round 3: git grep accepts unambiguous prefixes, and ran `--open-files=echo`. | round-3 fix commit |
| 2026-12-19 | R3 | R3-4 (LOW) fixed: two tests kill round 3's surviving mutants: a Move destination named for the duplicate check (a later Add through a link gets "same file", not "exists already"), and a file an earlier operation deleted can't be updated as empty text (the duplicate check mocked off). | Round 3. These tests pass on the code as it was: they pin behaviour, and the mutants they kill are their red evidence. | round-3 fix commit |
| 2026-12-19 | R3 | None: evidence. Test first: `tests/test_codex_round3.py` (16 tests: split names, the hook check end to end in real repositories where core.worktree was set directly, by `--separate-git-dir` and by `config.worktree`, the template, abbreviated options, ordinary options, the two mutant killers, the docs) ran red: 21 failures (the two R3-4 tests, an ordinary continuation and ordinary options passed). Then `--op` showed two letters are a unique prefix in git grep, so the threshold went from three to two. Mutants in a scratch copy, all caught: continuation not joined (6), hook check removed (7), hook check never blocks (6), prefixes not read (7), `--text` exception dropped (1), Move destination not counted (1), removed file read as empty (1). `test_conformance` passes unchanged. | Evidence for the round-3 fixes. | round-3 fix commit |
| 2026-12-19 | R3 | None: `make check` after the round-3 fixes: 1,377 tests OK in 869 s (exit 0); `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors; `resources/` still the four approved files, nothing under the protected paths, 23 commands, Python 3.9 parse OK. | Verification of the round-3 fixes. | round-3 fix commit |
| 2026-12-19 | R4 | R4-1 (MEDIUM) fixed: `_unquoted` becomes `_readings` (`adapters/codex.py`): the command is read twice, with each backslash-newline joined and as written, quotes and backslashes removed from both; the apply_patch and core.worktree checks refuse when either reading names the target. | Round 4: round 3's join was a regression: bash joins no line after an escaped backslash (`echo a\\⏎`) or a comment's (`#x\⏎`), so the joined text glued the next line's `apply_patch` onto a word and a Delete of `intent.md` passed (`b1c0d1d` refused it). Stricter: `grep 'apply_\⏎patch'` (inside quotes, where bash keeps the newline) is refused, as round 4 noted, fail-closed. | round-4 fix commit |
| 2026-12-19 | R4 | R4-2 (LOW) fixed, the maintainer's decision: `_nested_repository_refusal` refuses (G-FAIL-05) `git init`, `git init-db` and `git clone` in command position (after wrappers and assignments) whose directory, the last argument or a clone's default one, resolves inside the session repository but not to its root, or can't be placed: after `cd`/`pushd`/`popd`, with `-C`, `--git-dir`, `--work-tree`, or an expansion in it. No parent-directory hook check, so sessions inside a submodule keep working. "Left open by 0039" names the route and what isn't seen (a repository written file by file, copied or made by another program, a git word a shell runs later, Codex's choice of the hooks' directory). | Round 4: from a subdirectory session, `git init src` and a launcher at `src/.codex/sdlc-hook.sh` would make the hooks run the agent's launcher. Stricter: a clone into the repository (`git clone <url>` at the root makes `./<name>`) is refused too. | round-4 fix commit |
| 2026-12-19 | R4 | None: evidence. Test first: `tests/test_codex_round4.py` (6 tests: round 4's five probes and the spaced variant, core.worktree after an escaped backslash or a comment, round 3's forms and ordinary continuations, 20 nested-repository forms, the allowed ones outside the repository and in a commit message, the docs) ran red: 27 failures. Mutants in a scratch copy: joined reading only (6), as-written reading only (1), no refusal (20), `cd` not read (1), `-C` not read (2), clone default not read (2), any git word counts (1), outside refused too (3) caught; the expansion check survived at first (`git init $D` resolves inside the repository either way), so two targets whose literal text lies outside it were added (`<outside>/$x`), and it is caught (2). `test_conformance` passes unchanged. | Evidence for the round-4 fixes. | round-4 fix commit |
| 2026-12-19 | R4 | None: `make check` after the round-4 fixes: 1,383 tests OK in 868 s (exit 0); `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors; `resources/` still the four approved files, nothing under the protected paths, 23 commands, Python 3.9 parse OK. | Verification of the round-4 fixes. | round-4 fix commit |
| 2026-12-19 | R5 | R5-2 (LOW) docs corrected, the maintainer's decision: the "Left open by 0039" entry on nested repositories no longer says `--git-dir`, `$` and backquote targets are refused in general. It names what the check reads (git first in its command after assignments, options and its listed wrappers; the last argument after known value options; the `=` forms of `--git-dir`/`--work-tree`; a `$`, backquote or glob in the target word) and what it doesn't: shell keywords, other wrappers, `GIT_DIR=`/`GIT_WORK_TREE=` prefixes and exports, the space-separated options, a substitution as the target, unknown value options, and the routes already listed. `--ref-format` joins the clone value options (`codex.py`). | Round 5: the docs overclaimed; four of the forms made `src` a top level with git 2.53. They stay residual (no worse than a repository written file by file), not fixed in code, as decided. | round-5 fix commit |
| 2026-12-19 | R5 | R5-1 (LOW) documented: a line holding both an escaped backslash and a real continuation (`echo a\\⏎apply_\⏎patch`, `#x\⏎apply_\⏎patch`) is named under "Left open by 0039"; neither reading sees it. The round-5 side note (`git init --separate-git-dir=src/g .` moves the git directory out from under G-TOOL-03, decided the same way on main) is listed as outside 0039. Two lines of the apply_patch entry are rewrapped within 120 columns. | Round 5, as decided: documentation only. | round-5 fix commit |
| 2026-12-19 | R5 | R5-3 (LOW) fixed: `tests/test_codex_round4.py` gains `NestedRepositoryReading` (6 tests: the root allowed in four spellings, a sibling sharing the root's text, `--` ending the options, option values skipped, init's last argument, `--ref-format`), and the shared setUp moves to `_Outside`. | Round 5: five mutants survived (root refused, no separator, `--` ignored, no value skip, init's first argument). | round-5 fix commit |
| 2026-12-19 | R5 | None: evidence. Red: the `--ref-format` test and the docs test failed before the change; the five mutant tests passed on the code as it was (they pin behaviour; the mutants are their red evidence). Mutants in a scratch copy, all caught: root refused (4), no separator (1), `--` ignored (1), no value skip (2), init's first argument (1), `--ref-format` dropped (1). No line of the 0039 entries passes 120 columns; the 16 longer lines of `docs/architecture.md` are main's. | Evidence for the round-5 pass. | round-5 fix commit |
| 2026-12-19 | R5 | None: `make check` after the round-5 pass: 1,389 tests OK in 867 s (exit 0); `bin/sdlc validate --all --ci --base main`: 38 intents, 0 errors; `resources/` still the four approved files, nothing under the protected paths, 23 commands, Python 3.9 parse OK. | Verification of the round-5 pass. | round-5 fix commit |
| 2026-12-19 | S5 | `tests/test_codex_launcher.py` `Launcher.test_signal_blocks` feeds the launcher its payload from a file instead of writing it to a pipe and closing it by hand. No engine or launcher change. | PR #62's CI (Python 3.12.16) failed it: `communicate()` there flushes the already-closed stdin pipe and raises `ValueError: I/O operation on closed file`; the local runs used Python 3.14, which tolerates it. Reproduced with `python3.12`; after the change `test_codex_launcher` passes on 3.12 and 3.14. | CI fix commit |
