---
id: 0047
title: Smoke-test the package's install methods in CI and document only uv and pip
status: Approved
spec: ./spec.md
created: 2026-12-23
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-23T12:35:51Z
approved-via: prompt
approved-sha256: 2422a92123b1416ec3d2304194197ad1b1250bc23047654df191427dc07896ea
---

# Plan: Smoke-test the package's install methods in CI and document only uv and pip

## Approach
Three TDD cycles, one commit each: the script, the CI job, then the docs. S3 starts only after the script has passed
on a real build here (end of S1), with the uv version CI will pin.

Decided with the maintainer (2026-12-23): `release.yml` doesn't run the smoke test; uv is pinned to 0.13.9, the
version on this machine; a failed PyPI download fails the job, which is rerun by hand.

Sketch of `scripts/smoke-install.py` (standard library only):
```python
DROPPED = ("PYTHON", "PIP_", "UV_", "GIT_", "VIRTUAL_ENV", "CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "ZOUJ_SDLC_LIB")

def environment(home):      # the caller's, minus what could point an install at the checkout or the user's own tools
    env = {k: v for k, v in os.environ.items() if not k.startswith(DROPPED)}
    return {**env, "HOME": str(home), "UV_TOOL_DIR": ..., "UV_TOOL_BIN_DIR": ..., "UV_CACHE_DIR": ...,
            "UV_PYTHON_DOWNLOADS": "never", "UV_NO_CONFIG": "1", "PIP_CONFIG_FILE": os.devnull}

def pip(wheel, work, env):      # returns the command prefix that runs the installed sdlc
    run([sys.executable, "-m", "venv", work / "venv"]); run([venv_python, "-m", "pip", "install", "--no-index", wheel])
    return [work / "venv/bin/sdlc"]
def uv_tool(wheel, work, env):
    run(["uv", "tool", "install", "--offline", "--python", sys.executable, wheel]); return [work / "bin/sdlc"]
def uvx(wheel, work, env):
    return ["uvx", "--offline", "--python", sys.executable, "--from", wheel, "sdlc"]

METHODS = {"pip": pip, "uv tool install": uv_tool, "uvx": uvx}
```
`check(command, version, work, env)` makes the scratch git repository and runs R-2's three commands. `main()` runs
every method, prints one line each, and exits 1 if any failed. The agent markers (`CLAUDECODE` and the like) are left
in the environment on purpose: the script only previews a setup, so it has no reason to remove them.

Sketch of the job in `ci.yml`, between `check` and `aiops-gates`:
```yaml
  install-smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          persist-credentials: false
      - uses: actions/setup-python@v7
        with:
          python-version: "3.12"
      - name: Install the build frontend and uv (pinned)
        run: pip install -q build==1.6.1 uv==0.13.9
      - name: Build the wheel
        run: python3 scripts/build-package.py --wheel --outdir dist .
      - name: Install it with pip, uv tool install and uvx
        run: python3 scripts/smoke-install.py dist/*.whl
```

## Steps
- [x] **S1**: Add the smoke test script
  - Files: `scripts/smoke-install.py` (create); `tests/test_smoke_install.py` (create); `Makefile` (modify: `lint` runs
    ruff on the script)
  - Test first (red: the script doesn't exist). The tests make a tiny wheel with `zipfile`, whose `sdlc` answers the
    three commands, and put stub `uv` and `uvx` on PATH, so `make check` needs neither uv nor a network:
    - `test_all_methods_pass`: three `ok` lines, exit 0, and pip really installs the tiny wheel;
    - `test_a_failing_method_is_named_and_the_others_run`: with a `uv` that fails, then a `uvx` that fails: exit 1, one
      `FAIL` line naming the method, two `ok` lines, and an `::error::` line only under `GITHUB_ACTIONS=true`;
    - `test_each_check_can_fail`: an `sdlc` with a failing `--help`, another version, a failing preview, or a preview
      that writes a file: each fails, naming its command;
    - `test_missing_wheel_or_uv_fails`: exit 1 with a one-line reason;
    - `test_environment_is_isolated`: the variables above don't reach the installed `sdlc`, and `HOME` is a temporary
      directory;
    - `test_smoke_script_is_linted`.
  - Then, as evidence for S3: build the real wheel into a temporary directory and run the script on it with uv 0.13.9.
    All three methods must pass.
  - Covers: AC-1, AC-2
- [x] **S2**: Add the `install-smoke` job to CI
  - Files: `.github/workflows/ci.yml` (modify); `tests/test_smoke_install.py` (modify: class `SmokeJob`);
    `tests/test_release.py` (modify: `test_tool_pins_match_ci` accepts several uses of one same `build==` version in
    `ci.yml`, and still requires `release.yml` to match it)
  - Test first (red: no such job): `test_job_shape` reads `ci.yml` as text and requires the triggers, Python 3.12, exact
    `build` and `uv` pins, `persist-credentials: false`, the build before the script, and no `permissions:`, `secrets.`,
    `if:` or `continue-on-error` in the job.
  - Covers: AC-1
- [x] **S3**: Document only uv and pip for the standalone CLI
  - Files: `tests/test_docs.py` (modify: `test_pinned_uvx_pipx_and_plugin_install_paths` becomes
    `test_standalone_install_methods`); `README.md` ("Standalone CLI", and one sentence in "Codex hooks");
    `docs/install.md`; `docs/adoption.md`; `docs/sdlc.md`; `CONTRIBUTING.md` (how to run the smoke test)
  - Test first (red: the docs name `pipx` and lack `uv tool install`):
    - README, `docs/install.md` and `docs/adoption.md` each give `uv tool install`, `uvx --from` and `pip install`
      with an exact pin; README and `docs/install.md` also show the virtualenv, with uv first;
    - none of the four pages contains `pipx`;
    - every pinned version in README's section equals the version in `pyproject.toml`;
    - README still has its Claude Code, Codex CLI and OpenCode sections and the marketplace commands;
    - CONTRIBUTING.md names `scripts/smoke-install.py`.
  - Then: the full `make check PY=$HOME/.cache/sdlc-pkgtest/venv/bin/python` with the default `TMPDIR`, and ruff 0.6.9.
  - The CHANGELOG entry waits for the release commit, per the project's rule for `[Unreleased]`.
  - Covers: AC-3, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The smoke test passes on another `sdlc` (PyPI's, the checkout's, one on PATH) | medium | a broken package goes unnoticed | isolated directories, offline installs, `CLAUDE_PLUGIN_ROOT` and `PYTHON*` dropped, exact version checked |
| Stubs hide a real uv difference | medium | `make check` is green, CI is red | the real run at the end of S1, then the job on this PR |
| The new job fails when PyPI can't be reached | low | a false alarm | accepted: rerun the job |
| A release bump misses the README's new pins | low | the README names an old version | S3's test compares them with `pyproject.toml` |
| Someone relied on the documented `pipx` command | low | they look for it in vain | the package still works with it; only the docs change |

Rollback: `git revert` the S1 to S3 commits. If `install-smoke` is a required check by then, remove it from the
setting first.

After the PR's first run, the maintainer decides whether to make `install-smoke` a required check on `main`.

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_smoke_install.py::SmokeScript::test_all_methods_pass`, `test_environment_is_isolated`, `SmokeJob::test_job_shape`; the real run in S1; the `install-smoke` job on this PR | integration, shape, end to end | the built wheel installs and answers the three commands, each way |
| AC-2 | `tests/test_smoke_install.py::SmokeScript::test_a_failing_method_is_named_and_the_others_run`, `test_each_check_can_fail`, `test_missing_wheel_or_uv_fails` | behaviour | a broken method fails the run, is named, and doesn't hide the others |
| AC-3 | `tests/test_docs.py::test_standalone_install_methods` | docs | only uv and pip, pinned, uv first |
| AC-4 | `tests/test_docs.py::test_standalone_install_methods` | docs | no `pipx` in the four pages; the harness routes are still there |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
| 2026-12-23 | S1, S3 | Pre-review round 1 fixes: `--version` compared exactly on stdout (uvx's progress goes to stderr); a wheel name without a version gives a one-line error; tests cover offline installs, contained directories and timeouts, and no longer inherit `GIT_DIR`; the docs name the `venv` prerequisite | the code-reviewer's 7 MINOR findings; for the missing-templates one, the script's docstring now says `tests/test_packaging.py` covers it | c835aa2 |
| 2026-12-23 | S1 | Pre-review round 2 fixes: each method's PATH holds only links to `git`, `make`, `uv`, `uvx`, `realpath` and `dirname`; a wrong output also shows stderr | the verifier reproduced that `uvx` runs any `sdlc` on PATH when the wheel provides none, so a broken wheel passed there (AC-2, R-1); the code-reviewer's stderr finding | the commit adding this row |
