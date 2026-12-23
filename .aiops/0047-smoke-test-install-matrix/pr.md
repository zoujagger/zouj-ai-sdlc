<!-- PR description for intent 0047, generated in state 5. `gh pr create --body-file` it. -->
## ci(0047): smoke-test the package's install methods and document only uv and pip

**Intent:** `.aiops/0047-smoke-test-install-matrix/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 97/100 at `07d6e66` (round 3)

### What and why
CI never installed the package with uv, though the docs recommended `uvx`, and nothing tested `pipx`.
- **New CI job, `install-smoke`.** It builds the wheel and runs `scripts/smoke-install.py`, which installs it with pip
  in a virtualenv, `uv tool install` and `uvx --from <wheel>`. From each install it runs `sdlc --help`,
  `sdlc --version` and `sdlc setup --dry-run`. The installs are offline and isolated, so only the wheel just built can
  pass. The same script runs locally.
- **Simpler docs.** The standalone CLI section of the README, `docs/install.md`, `docs/adoption.md` and `docs/sdlc.md`
  give uv (recommended) and pip in a virtualenv. `pipx` is no longer documented; existing installs keep working. The
  Claude Code plugin, Codex CLI and OpenCode routes are unchanged.

### Acceptance criteria
- [ ] AC-1: every pull request and push to `main` installs the built wheel the three ways
  (`tests/test_smoke_install.py` `SmokeJob::test_job_shape`, `SmokeScript::test_all_methods_pass`; passed locally on the
  real wheel). **Proven when `install-smoke` is green on this pull request.**
- [x] AC-2: a broken method fails the run and is named, and the others still report
  (`SmokeScript::test_a_failing_method_is_named_and_the_others_run`, `test_each_check_can_fail`,
  `test_another_sdlc_on_path_is_never_used`)
- [x] AC-3: the README offers only uv and pip in a virtualenv, pinned (`tests/test_docs.py`
  `test_standalone_install_methods`)
- [x] AC-4: no `pipx` in the four pages, and the harness routes are still there (the same test)

All 1552 tests and lint are green locally, without shellcheck, which isn't installed there.

### Deviations from plan
Two fix commits from the pre-review, both in the Deviation log. The main one: `uvx` runs any `sdlc` on PATH when the
wheel provides none, so a broken wheel could pass that method. Each method now sees only the tools it needs.

### Risks and rollback
- **A red `install-smoke` doesn't block a merge yet.** For the maintainer: add it to `main`'s required checks once it
  has run here.
- **The job needs PyPI** to install `build` and `uv`. If that download fails, rerun it.
- **Rollback:** revert the implementation commits. If the job is a required check by then, remove it from the setting
  first.

Open, not blocking: the script fails visibly if `uv` or `git` is a version manager's shell wrapper, and CONTRIBUTING.md
doesn't list `make` among its prerequisites.

The CHANGELOG entry goes in the next release commit.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
