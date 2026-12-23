---
id: 0049
title: Release 0.7.4
status: Approved
risk: low              # low | medium | high (high: involve the tech lead before approving)
intent: ./intent.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T18:44:54Z
approved-via: prompt
approved-sha256: 58edfceb839cbcace1cdd2cb3437b0ea0c08c1bd32fe532062a09184bd7c5ba2
---

# Spec: Release 0.7.4

## Summary
Prepare 0.7.4 on `release/v0.7.4`: version numbers, CHANGELOG, roadmap and scaffold history, so that 0046, 0047 and 0048
can reach users. Only text, version strings and recorded hashes change; no code does. The pattern is `dd1ba29`, the
0.7.3 release commit.

## Requirements
- **R-1 Version.** 0.7.4 in `pyproject.toml`, `.claude-plugin/plugin.json` and its package copy, the README's pins, and
  the two tests that pin the version (`tests/test_cli.py`, `tests/test_shell_hooks.py`).
- **R-2 CHANGELOG.** A section `## [0.7.4] - 2026-12-23` with the entries for 0046, 0047 and 0048, an empty
  `[Unreleased]`, and the compare links. It says plainly that the agent's writes to `.aiops/logs/` are now refused, and
  what the audit log may hold (file names, an account name in some paths).
- **R-3 Roadmap.** The status line, the Shipped table, and the entries for the smoke test and the audit log.
- **R-4 Scaffold history.** `scripts/scaffold-history.py` turns the `unreleased` entry into `0.7.4`; the package copy is
  identical.
- **R-5 No other change.** Nothing under `lib/` or `hooks/`, nor in the scaffold's templates, but the two package copies
  of R-1 and R-4.

## Acceptance criteria
- **AC-1**: Given the release branch, when the maintainer runs `scripts/release.py check-version v0.7.4` or
  `sdlc --version`, then the first passes and the second prints `zouj-ai-sdlc 0.7.4`.
- **AC-2**: Given the CHANGELOG, when `scripts/release.py notes 0.7.4` runs, then the notes name 0046, 0047 and 0048 and
  state the new block and what the audit log may hold.
- **AC-3**: Given the scaffold as shipped in 0.7.4, when `scripts/scaffold-history.py --check` runs, then it passes, and
  both copies hold a `0.7.4` entry and no `unreleased` one.
- **AC-4**: Given the release branch, when the whole test suite and a build of the wheel and sdist run, then both
  succeed, and the diff against `main` holds no change that R-5 excludes.

## Data model
None (no changes)

## API contracts
None (no changes)

## Security & data-leak flags
- ⚠️ Users who upgrade get a log that is on by default and holds file names → the CHANGELOG says so, with how to turn it
  off (AC-2). The default itself was decided in 0048.
- ⚠️ A tag on the wrong commit would publish something else → out of scope here: `release.yml` checks that the tag is on
  `main` and equals the three versions, and the maintainer approves the PyPI step (maintainer).
- No secret, permission, dependency or workflow changes.

## Architecture
No component changes. The version lives in three files that `scripts/release.py` compares, and the tests pin it, so a
missed one fails. A script that bumps every place was considered and left out: it would be new code in a release that
should hold none.

Until the PyPI step is done, the README on `main` names a version that isn't published yet, as in every earlier release.
Tagging soon after the merge keeps that short.

## Rollout & rollback
- **Rollout:** merge the pull request, tag `v0.7.4` on the merge commit, approve the `pypi` deployment. Each step is the
  maintainer's decision.
- **Rollback before the tag:** revert the release commit. **After publishing:** PyPI versions can't be replaced, so
  yank 0.7.4 there and release 0.7.5. For the audit log alone, `SDLC_AUDIT_LOG=off` is enough.

## Open questions
None.
