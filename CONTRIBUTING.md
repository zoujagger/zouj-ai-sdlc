# Contributing to zouj-ai-sdlc

This repo dogfoods the plugin. Load it with `make dev` (`claude --plugin-dir .`) and follow the five states:

1. **Intent.** `/zouj-ai-sdlc:intent "<need>"` → `.aiops/NNNN-slug/intent.md`. A maintainer types `Intent Approved NNNN`.
2. **Spec.** `/zouj-ai-sdlc:spec`: requirements, ACs, contracts (CLI flags, hook JSON, schemas) and security flags → `Spec Approved NNNN`.
3. **Plan.** `/zouj-ai-sdlc:plan`, read-only → `Plan Approved NNNN`.
4. **Execute.** `/zouj-ai-sdlc:implement`. Guard and engine changes are test-first in `tests/`. `make check` must be green.
5. **Review.** `/zouj-ai-sdlc:review` → `review.md` + `pr.md`, then `/zouj-ai-sdlc:pr`. A CODEOWNER merges.

Exempt from the flow: typos and docs-only changes (`*.md`, `docs/`).

## Skills and agents
`lib/sdlc_engine/resources/` is the one source of the engine's assets; the root plugin tree (`.claude-plugin/`,
`hooks/`, `bin/`, `skills/`, `agents/`, `templates/`) is generated from it by `make plugin` (intent 0051;
`make canonical` is an alias). Every skill and agent edit goes through `resources/canonical/`
([ADR 0009](docs/adr/0009-canonical-sources-and-harness-mappings.md)):

- `lib/sdlc_engine/resources/canonical/skills/<id>/SKILL.md` and `canonical/agents/<id>.md` are the source, with no
  harness syntax. Where a harness differs, use a `{{sdlc:…}}` placeholder (`{{sdlc:args}}`, `{{sdlc:command:<id>}}`,
  …).
- `canonical/harnesses/claude-code.json` renders them; it is the only place Claude Code's syntax lives.
- `skills/setup`, `skills/using-zouj-ai-sdlc` and `skills/configure` are Claude-only: their source is
  `resources/skills/<id>/`, copied as is.
- `canonical/harnesses/claude-project.json` and `agents.json` (0037) render the same sources as the files `sdlc bind`
  projects into a consumer repo (`.claude/skills/sdlc-<id>/`, `.agents/skills/sdlc-<id>/`).
- Never edit the root tree by hand (`marketplace.json` and `icon.png` excepted): `make check` fails on any drift and
  names the file. `python3 scripts/plugin-tree.py --check` lists it; `python3 scripts/canonical.py --validate`
  checks the canonical sources alone.

## Checks
- `make check`: bash syntax, shellcheck and ruff (if installed), JSON validity, byte-compile, and the unit and hook tests.
- `make validate`: `claude plugin validate .`.
- `make evals`: behavioural evals (`claude plugin eval`). Run them when you change skills, agents, hooks or schemas.
- `python3 scripts/scaffold-history.py [--check]`: regenerates (or checks)
  `lib/sdlc_engine/resources/defaults/scaffold-history.json`, the hash of every scaffold file in every release, which
  `sdlc upgrade`/`repair` use to adopt older repos. Run it when you change `resources/templates/scaffold/` or
  `resources/templates/stacks/`, and at each release.

## Building a release
Releases are published from GitHub Actions by `.github/workflows/release.yml` (intent 0044), through PyPI Trusted
Publishing (OIDC): no PyPI token exists, neither as a repository secret nor on your machine.

1. Prepare the release on a `release/vX.Y.Z` branch (the version bump and the CHANGELOG section) and merge it into
   `main`. The version is bumped in `pyproject.toml` only; `make plugin` then writes it into both `plugin.json`
   copies (`make check` fails until it has). Before tagging, `python3 scripts/release.py check-version vX.Y.Z` checks the tag against `pyproject.toml`
   and both `plugin.json` copies, and `python3 scripts/release.py notes X.Y.Z --out notes.md` shows the release
   notes.
2. Tag the merged commit on `main` and push the tag: `git tag vX.Y.Z && git push origin vX.Y.Z`. Only a plain
   `vX.Y.Z` tag can publish; any other `v*` tag fails the version check.
3. The `verify` job checks the tag (plain `vX.Y.Z`, equal to the three versions, on `main`), extracts the release
   notes from CHANGELOG.md, runs `make check` and builds the sdist and wheel from the tag checkout. An unreadable
   CHANGELOG.md fails `verify`, before anything is published; a missing section only warns. Then `publish` waits for
   the `pypi` environment's required reviewer: approve the deployment in the run's page. It uploads those exact
   archives with `pypa/gh-action-pypi-publish` (pinned to a commit sha) and is the only job with `id-token: write`.
4. `github-release` creates the GitHub Release with both archives attached and the CHANGELOG section as its notes
   (GitHub's generated notes, with a warning in `verify`'s log, when the section is missing). It is the only job with
   `contents: write` and runs no repository code: it downloads what `verify` made and calls `gh`.
5. Check `https://pypi.org/pypi/zouj-ai-sdlc/X.Y.Z/json` (the project page can lag behind) and the Release page.

One-time setup (done for this repository): the trusted publisher on PyPI for `zouj-ai-sdlc` (owner `zoujagger`,
repository `zouj-ai-sdlc`, workflow `release.yml`, environment `pypi`), and a `pypi` environment on GitHub with a
required reviewer. Renaming the workflow file or the environment breaks publishing until the publisher is updated.

The actions that run beside a token (`pypa/gh-action-pypi-publish`, `actions/download-artifact`) are pinned to a full
commit sha. To bump one, update the sha and its version comment together, in every place it is used.

Before approving a deployment, confirm that the run's commit is on `main` and that `verify` passed, its "Tagged
commit is on main" step included. The approval is the one control a tag's own copy of `release.yml` can't remove: a
tag pushed on a side-branch commit runs that commit's workflow. The "Protect release tags" tag ruleset, active on
`refs/tags/v*`, narrows who can start a run: only repository admins can create, update or delete those tags. It is a
repository setting. `.github/` is listed in CODEOWNERS, but branch protection doesn't require code-owner reviews, so a
workflow change reaches `main` through the `aiops-gates` audit only.

When a run fails: Nothing is published unless the `publish` job succeeded, so a failure in `verify` or a rejected
deployment leaves PyPI untouched. Fix the cause, reject the pending `pypi` deployment (or cancel the run) if it is
still waiting, then delete the tag and tag again: a new run for the same tag queues behind the old one, and approving
the old one would publish the old commit. A version PyPI accepted can be yanked but never replaced. Re-running the
`github-release` job is safe: on an existing Release it only uploads the missing archives.

Fallback, if Actions is unavailable: build locally as below from a clean checkout of the tag and upload with `twine`
from a throwaway venv, then create the Release with `gh release create`. That route needs a PyPI API token of your
own.

To build locally, run `make check`, then build both archives with
`python3 scripts/build-package.py --sdist --wheel --outdir dist .` (it needs the `build` frontend; CI pins
`build==1.6.1`). There is no cache cleaning before the build: `make check` and the tests leave `__pycache__`
folders and `.pyc` files under `lib/sdlc_engine/resources/`, and the packaging rules leave them out of both
archives (`exclude-package-data` in `pyproject.toml`, `global-exclude` in `MANIFEST.in`; `tests/test_packaging.py`
builds a tree with planted bytecode to prove it). A local build also leaves `lib/zouj_ai_sdlc.egg-info`; don't
commit it.

To check that a build installs, run `python3 scripts/smoke-install.py dist/zouj_ai_sdlc-X.Y.Z-py3-none-any.whl` (it
needs `uv`, and a Python with `venv` and `ensurepip`). It installs the wheel offline, in temporary directories, with
pip in a virtualenv, `uv tool install` and `uvx`, and runs `sdlc --help`, `--version` and `setup --dry-run` from
each. CI's `install-smoke` job runs the same script; when an install method in the docs changes, change the script
with it.

## Using AI responsibly
You're accountable for every line you merge. Never bypass a hook: it says why it blocked you and what to do.

## Commit style
[Conventional Commits](https://www.conventionalcommits.org/), with footer `Refs: .aiops/NNNN-slug`.

## Licensing of contributions
- **Your contribution is licensed under AGPL-3.0-or-later.** By submitting a contribution (a pull request, patch or
  other material intended for inclusion), you license it under the GNU Affero General Public License v3.0 or later,
  the project's license (see [LICENSE](LICENSE)). Only submit work you have the right to license that way: if your
  employer may own it, get their permission first. Mark any third-party material and name its source and license.
- **You keep your copyright.** Contributing doesn't transfer ownership of your work to the maintainer or anyone
  else. A transfer would only happen through a separate written assignment that you sign.
- **A commercial edition needs your separate agreement.** The project may later also be offered under commercial
  (proprietary) terms. The AGPL alone doesn't allow the maintainer to include your contribution in a differently
  licensed edition: before doing so, the maintainer must obtain additional rights from you, in writing (for
  example a contributor license agreement). Without them, your contribution stays in the AGPL edition only.
- **Contributor License Agreement: planned, not in force.** A draft Individual CLA (a license, not an assignment;
  you keep your copyright) is in [`docs/legal/CLA.md`](docs/legal/CLA.md), with the reasoning in
  [`docs/legal/contribution-licensing.md`](docs/legal/contribution-licensing.md). It is under legal review and
  **must not be signed yet**. If it is adopted, it will be announced here and in the CHANGELOG, and it will apply
  only to contributions made after you accept it: you'd accept it once, by a comment on your first pull request,
  before that contribution is merged. It will never apply to earlier contributions without your explicit written
  consent.
