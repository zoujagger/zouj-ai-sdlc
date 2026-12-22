---
id: 0046
title: Close the release-workflow test gaps and keep bytecode out of the scaffold
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T18:44:32Z
approved-via: cli
approved-sha256: 91da8f04516d44b987d57a98275d8a31a5de24edc1aadf5ed17dcb9a474c69ab
---

# Spec: Close the release-workflow test gaps and keep bytecode out of the scaffold

## Summary
Two regression tests get stricter, so an inherited write permission or a dropped `exit 1` in
`.github/workflows/release.yml` fails `make check`. The engine stops treating Python bytecode under
`templates/scaffold/` as scaffold files, so a pip-installed CLI neither lists it nor writes it into a repo. This
covers all three outcomes of the intent.

## Requirements
- **R-1 Exact top-level permissions.** A test reads the whole top-level `permissions:` block of `release.yml`, up to
  the next top-level key, and requires its only entry to be `contents: read`. Blank and comment lines don't end the
  block. Quoted values and extra read scopes fail too.
- **R-2 Failing steps stop the job.** Tests run the real shell of the steps "make check" and "Build the sdist and
  wheel from the tag checkout" with stub commands, as `WorkflowScripts` does for the notes and Release steps:
  - when the command fails, the step exits non-zero and prints its `::error::` line;
  - when it succeeds, the step exits 0.
  The failing build stub first writes the two expected archives. Otherwise the later `dist/` check would fail the
  step by itself and hide a missing `exit 1`.
- **R-3 No bytecode in the scaffold.** `lifecycle.scaffold_paths()` leaves out every path with a `__pycache__`
  component and every `.pyc` or `.pyo` file. Its callers need no change of their own.
- Non-functional: `release.yml`, the scaffold's files, `defaults/scaffold-parts` and `defaults/scaffold-history.json`
  don't change. Standard library only.

## Acceptance criteria
- **AC-1**: Given `release.yml` with any entry besides `contents: read` in its top-level `permissions:` block, when
  `make check` runs, then it fails.
- **AC-2**: Given `release.yml` without the `exit 1` after `make check` or after the build command, when `make check`
  runs, then it fails.
- **AC-3**: Given a package whose scaffold scripts were byte-compiled, when `sdlc list-installed` runs in a repo with
  no recorded bytecode, then it lists no `__pycache__` or `.pyc` path.
- **AC-4**: Given the same package, when `sdlc init`, `setup` or `upgrade` runs, then no bytecode is written into the
  repo and every real scaffold file is still written.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ **Compiled code copied into adopters' repos.** Reviewers can't read it, and it can carry the build machine's
  paths. → Closed by R-3. (zoujagger)
- ⚠️ **A scaffold file dropped by mistake.** The filter could hide a gate file. → It matches bytecode names only, and
  a test compares the scaffold list before and after compiling. (zoujagger)
- ⚠️ **Bytecode an earlier release already recorded.** In such a repo, `list-installed` reports it as `dropped`, and
  `uninstall` keeps it as "not a scaffold path of any release"; the user deletes it by hand. → Proposed: accept.
  Hiding it would conceal a file that is really there. (zoujagger, by approving this spec)
- No secret, personal data or new input is involved.

## Architecture
- `scaffold_paths()` (`lib/sdlc_engine/lifecycle.py:197`) is the one place that lists the scaffold: `init_actions`
  (`cli.py:676`), `classify` (`lifecycle.py:320`, used by `list-installed` and `plan_upgrade`), adoption and
  `uninstall` all call it. One filter there covers every command.
- `pyproject.toml` already keeps bytecode out of the built archives (0042). pip compiles the scripts after
  unpacking them, so packaging alone can't close this.
- The step tests reuse `step_script` and `run_step` in `tests/test_release.py`.
- Alternatives considered:
  - hiding `.pyc` in `list-installed` only: `init` and `upgrade` would still write it;
  - listing only paths named in `scaffold-history.json`: a new scaffold file would vanish until its hash is recorded;
  - a longer regex for `exit 1`: it checks the text, not that the step really stops.
- No ADR: a small, reversible change.

## Rollout & rollback
- Ships with the next release; nothing to migrate.
- Rollback: `git revert` the implementation commit(s).

## Open questions
None.
