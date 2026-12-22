<!-- PR description for intent 0046, generated in state 5. `gh pr create --body-file` it. -->
## fix(0046): close the release-workflow test gaps and keep bytecode out of the scaffold

**Intent:** `.aiops/0046-stabilization-followups/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 99/100 at `85f4fb8`

### What and why
- **Release-workflow tests.** 0045's review left two gaps: an extra workflow-level permission in `release.yml`, or a
  dropped `exit 1` after `make check` or the build, went unnoticed. Both now fail a test. `release.yml` is unchanged.
- **No bytecode in adopters' repos.** pip byte-compiles the packaged scaffold scripts at install, so `sdlc init`,
  `setup` and `upgrade` could copy `.pyc` files into a repo, and `list-installed` named them. `scaffold_paths()` now
  skips `__pycache__`, `.pyc` and `.pyo`.

### Acceptance criteria
- [x] AC-1: any top-level permission besides `contents: read` fails (`tests/test_release.py`
  `Workflow::test_permissions_are_least_privilege`)
- [x] AC-2: a failed `make check` or build must end its step (`WorkflowScripts::test_make_check_step`,
  `test_build_step`)
- [x] AC-3: `list-installed` names no bytecode (`tests/test_lifecycle.py`
  `ScaffoldBytecode::test_list_and_upgrade_ignore_bytecode`)
- [x] AC-4: `init`, `setup` and `upgrade` write no bytecode, and still write every real file
  (`ScaffoldBytecode::test_init_writes_no_bytecode`, `test_setup_writes_no_bytecode`,
  `test_list_and_upgrade_ignore_bytecode`)

`make check` is green (1542 tests), without shellcheck, which isn't installed locally.

### Deviations from plan
None.

### Risks and rollback
- **Already recorded bytecode stays.** A repo where an earlier release wrote `.pyc` files lists them as `dropped`, and
  `uninstall` keeps them (accepted in the spec).
- **Rollback:** revert `85f4fb8` for the engine change; the other two commits only touch tests.

Open, not blocking: the `ScaffoldBytecode` tests fail for a developer who exports `PYTHONPYCACHEPREFIX`. CI doesn't
set it.

The CHANGELOG entry goes in the next release commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
