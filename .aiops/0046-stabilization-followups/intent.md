---
id: 0046
title: Close the release-workflow test gaps and keep bytecode out of the scaffold
status: Approved
owner: zoujagger
initiator: zoujagger
source: maintainer request (2026-12-22); the follow-ups deferred after 0045 and v0.7.3
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T18:33:47Z
approved-via: cli
approved-sha256: d01205ed6d9149f50f1e38b1f408399dc783d341a353cdd5fec31d96ce895168
---

# Intent: Close the release-workflow test gaps and keep bytecode out of the scaffold

## Problem
Three small items were deferred after 0045 and v0.7.3:
- **An inherited write permission would pass the tests.** `test_permissions_are_least_privilege` checks that the
  top-level `permissions:` block of `.github/workflows/release.yml` starts with `contents: read`, not that it holds
  nothing else. An added `packages: write` would be inherited by `verify`, the job that runs repository code.
- **A dropped `exit 1` would pass the tests.** `test_verify_job_checks_before_building` looks for the `::error::`
  text after `make check ||` and after the build command, not for the `exit 1` that follows. Without it, the
  `echo` succeeds and a failed `make check` no longer stops the release.
- **Bytecode counts as scaffold.** `sdlc list-installed` showed `scripts/__pycache__/*.cpython-314.pyc` as `new`.
  The cause is `lifecycle.scaffold_paths()`, which takes every file under `templates/scaffold/`. Once Python has
  compiled the two scripts there, as pip does when it installs the package, their `.pyc` files are listed too.
  Reproduced on 2026-12-22 in a scratch copy: `check-bands` and `validate-dsl` both appear as `new`. The effect goes
  beyond the listing: `init`, `setup` and `upgrade` use the same function to choose what they write, and no part
  claims these paths, so they count as `core` and would be copied into an adopter's repo (read from the code, not run).

## Desired outcome
- `make check` fails if the top-level permissions of `release.yml` hold anything but `contents: read`.
- `make check` fails if a failed `make check` or build step in `release.yml` would no longer stop the job.
- `sdlc list-installed` never lists Python bytecode, however the package was installed, and `init`, `setup` and
  `upgrade` never write it into a repo.

## Users & systems affected
- Users: the maintainer cutting a release; adopters who installed the CLI with pip, pipx or uv.
- Systems: `tests/test_release.py`, `lib/sdlc_engine/lifecycle.py` and its tests.

## Constraints
- Minimal and test-first. `release.yml` itself is already correct and doesn't change.
- The scaffold's real files, their parts and `defaults/scaffold-history.json` stay the same.

## Out of scope
- Removing bytecode an earlier release already copied into an adopter's repo.
- Stopping pip from compiling the scaffold scripts at install time.
- A release: the fix ships with the next version.

## Open questions
None.
