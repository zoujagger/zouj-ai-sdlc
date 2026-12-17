<!-- PR description for intent 0032, generated in state 5. -->
## CLI Surface Cleanup & Standalone Distribution

**Intent:** `.aiops/0032-cli-surface-cleanup-standalone-distribution/` ([intent](intent.md) · [spec](spec.md) · [plan](plan.md) · [review](review.md))
**Review:** PASS, 92/100 at `d2dc0c9559c0c54796f1940b2e524999e86938dc` (Round 2 resolves the CI build frontend finding).

### Summary
- Separates the stable 21-command `sdlc` CLI from Claude state hook routing in `cli_hooks`; adds canonical `sdlc hook <event>` while keeping deprecated direct aliases and plugin hook invocations compatible.
- Adds a zero-runtime-dependency PEP 621/517 package with a `sdlc` console script, reproducible sdist/wheel builds, and isolated install verification. Documents pinned `uvx --from zouj-ai-sdlc==X.Y.Z sdlc` and `pipx install zouj-ai-sdlc==X.Y.Z` flows alongside the native Claude Code plugin; no PyPI upload is performed.
- Bundles schemas, templates, defaults, and hook/bootstrap assets in `sdlc_engine` and loads package data with `importlib.resources.files()` while retaining `CLAUDE_PLUGIN_ROOT` overrides.
- Resolves ordinary repository discovery from caller cwd and `git rev-parse --show-toplevel`, including nested worktrees and non-Git fallback; preserves hook session context and init/setup repository identity checks.
- Full-suite regressions fixed during execution: restored the legacy `cli._arm_backstop` helper, restored plugin-root schema overrides, and restored refusal when `CLAUDE_PROJECT_DIR` identifies a different repository.
- CI now installs pinned `build==1.5.1` before `make check`; PEP 517 builds remain isolated with `setuptools==83.0.0` from `pyproject.toml`.

### Verification
- `make check`: **1,035 tests passed**.
- `bin/sdlc validate --all --ci --base main`: **0 artifact errors** (older scope warnings remain).
- `scripts/cold-start.py --runs 20`: latest Claude adapter median **24.4 ms** (<25 ms; earlier loaded-host samples varied).
- 911-decision corpus parity passed; the fixture is unchanged. Runtime hook import remains free of `typing`.
- Repeat sdist/wheel hashes matched; both artifacts installed and ran in isolated environments without a source checkout.

### Round 2 resolution
The CI workflow now pins and installs the `build` frontend before running the package tests. Workflow order and pinned backend versions were inspected locally; `make check` passed with 1,035 tests, and validation returned 0 artifact errors. The latest cold-start median is 24.4 ms; previous host-loaded measurements show limited timing headroom.

### Human decision
The agent does not merge. A CODEOWNER reviews and decides.
