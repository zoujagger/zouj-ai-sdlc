---
id: 0046
title: Close the release-workflow test gaps and keep bytecode out of the scaffold
status: Approved
spec: ./spec.md
created: 2026-12-22
approved-by: zoujagger <ulrichjagger@gmail.com>
approved-at: 2026-12-22T19:07:40Z
approved-via: cli
approved-sha256: 89564d4d08c61edd874b5647bf979c011ad6f71ac72048ff70412a2d5e160fe6
---

# Plan: Close the release-workflow test gaps and keep bytecode out of the scaffold

## Approach
Three TDD cycles, one commit each. S1 and S2 only change `tests/test_release.py`. `release.yml` is already correct, so
their red state is shown by running the new test against a broken `release.yml` in a scratch copy of the repo, never
by editing the real one. S3 is an ordinary red-to-green engine fix.

Reused: `workflow_parts()`, `step_script()` and `WorkflowScripts.run_step()` in `tests/test_release.py`; `RepoCase` in
`tests/helpers.py`.

Sketch of S3 (`lib/sdlc_engine/lifecycle.py:197`):
```python
def _bytecode(rel):
    """True for what Python writes beside a compiled script: pip compiles the scaffold's own at install (0046)."""
    return "__pycache__" in rel.parts or rel.suffix in (".pyc", ".pyo")

def scaffold_paths(parts=None):
    root = cli.TEMPLATES / "scaffold"
    files = (p.relative_to(root) for p in root.rglob("*") if p.is_file())
    paths = sorted(str(rel) for rel in files if not _bytecode(rel))
```

## Steps
- [x] **S1**: Require the top-level permissions of `release.yml` to be exactly `contents: read`
  - Files: `tests/test_release.py` (modify: `Workflow.test_permissions_are_least_privilege`)
  - Test first: collect the lines after `permissions:` up to the next top-level key, skip blank and comment lines,
    and compare them with `["contents: read"]`. Red in a scratch copy for three mutants: `packages: write` added,
    `id-token: "write"` added, and `packages: write` added after a blank line and a comment.
  - Covers: AC-1
- [ ] **S2**: Run the "make check" and build steps' shell with failing stubs
  - Files: `tests/test_release.py` (modify: class `WorkflowScripts`)
  - Test first: `test_make_check_step` (stub `make`) and `test_build_step` (stub `python3` that writes the two
    expected archives, then exits 0 or 1). Failure → non-zero exit and `::error::`; success → exit 0. Red in a
    scratch copy for two mutants: each `exit 1` removed.
  - Covers: AC-2
- [ ] **S3**: Leave bytecode out of `scaffold_paths()`
  - Files: `tests/test_lifecycle.py` (modify: new class `ScaffoldBytecode`; `test_init_records_every_file` skips
    bytecode in its own listing, so stray files in the checkout can't break it); `lib/sdlc_engine/lifecycle.py`
    (modify: `scaffold_paths`)
  - Test first (red: bytecode listed and written): copy the plugin to a temporary directory, compile its scaffold
    scripts with `py_compile`, and run that copy's `bin/sdlc` in a test repo:
    - `test_init_writes_no_bytecode`: `init --with all,dsl,gitlab` writes every real scaffold file and no bytecode;
    - `test_setup_writes_no_bytecode`: the same check for `setup --yes`;
    - `test_list_and_upgrade_ignore_bytecode`: after an `init` made before compiling, `list-installed` and
      `upgrade --dry-run` name no bytecode, and `upgrade --yes` writes none.
  - Then: the full `make check PY=$HOME/.cache/sdlc-pkgtest/venv/bin/python`.
  - The CHANGELOG entry waits for the release commit, per the project's rule for `[Unreleased]`.
  - Covers: AC-3, AC-4

## Risks
| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| The filter hides a real scaffold file | very low | a gate file isn't installed | it matches bytecode names only; `test_core_is_fourteen_files` pins the counts, and S3 compares the full list |
| The build test passes for the wrong reason, because the later `dist/` check fails instead | medium | a dropped `exit 1` goes unnoticed | the stub writes both archives before failing; the mutant run proves it |
| A test compiles files in the checkout itself | low | stray `.pyc` files in `templates/` | S3 compiles only inside its temporary copy |
| A repo that already recorded bytecode | low | `dropped` in the listing, and `uninstall` keeps the file | accepted in the spec |

Rollback: `git revert` of the S3 commit restores the old listing; S1 and S2 are tests only.

## Test definitions
| AC | Test (file::name) | Type | Proves |
|---|---|---|---|
| AC-1 | `tests/test_release.py::Workflow::test_permissions_are_least_privilege` | shape | any entry besides `contents: read` fails |
| AC-2 | `tests/test_release.py::WorkflowScripts::test_make_check_step`, `test_build_step` | behaviour | a failed command ends the step non-zero with its `::error::` |
| AC-3 | `tests/test_lifecycle.py::ScaffoldBytecode::test_list_and_upgrade_ignore_bytecode` | integration | no bytecode in `list-installed` after compiling |
| AC-4 | `tests/test_lifecycle.py::ScaffoldBytecode::test_init_writes_no_bytecode`, `test_setup_writes_no_bytecode`, `test_list_and_upgrade_ignore_bytecode` | integration | no bytecode written; every real file still is |

## Deviation log
| Date | Step | Deviation from plan | Reason | Commit |
|---|---|---|---|---|
