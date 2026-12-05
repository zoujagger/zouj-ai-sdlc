"""Helpers the rules share (the shell guards' rel_path, secret_template, aiops_enabled, test_lock, is_test_path)."""

import os
import subprocess

TEMPLATES = (".env.example", ".env.sample", ".env.template")


def rel_path(p, root):
    """The path relative to the project root: `<root>/` and then `./` removed once each, as text."""
    if p.startswith(root + "/"):
        p = p[len(root) + 1 :]
    if p.startswith("./"):
        p = p[2:]
    return p


def secret_template(rel):
    """.env.example / .sample / .template are documentation, and public keys aren't secret."""
    name = rel.rsplit("/", 1)[-1]
    return name in TEMPLATES or rel.endswith(".pub")


def aiops_enabled(root):
    """The SDLC rules act only in initialized repos: .aiops/ on disk, or tracked in git (deleting the folder can't
    switch them off)."""
    if os.path.isdir(os.path.join(root, ".aiops")):
        return True
    try:
        r = subprocess.run(
            ["git", "-C", root, "ls-files", "--", ".aiops"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return True  # git couldn't answer: assume initialized, so protected-paths still applies (0022 S13)
    return bool(r.stdout.strip())


ENV_PROCEDURE = "tell the human; the coding agent sets HOME and the project directory for its hooks, so the environment is broken."


def environment_problem(call):
    """A G-FAIL-05 block when HOME isn't an absolute path or the project root isn't an existing absolute directory
    (main's guards failed on both: `set -u` and `cd "$root"`), else None (0022 S13)."""
    from ..model import Decision

    if not call.home or not call.home.startswith("/"):
        reason = f"HOME is not set to an absolute path ({call.home!r}), so it fails closed."
    elif not call.project_root.startswith("/") or not os.path.isdir(call.project_root):
        reason = f"the project root {call.project_root!r} isn't an existing absolute directory, so it fails closed."
    else:
        return None
    return Decision.block("G-FAIL-05", call.hook, reason, ENV_PROCEDURE)


def strip_one_slash(p):
    """bash `${p%/}`: one trailing slash removed."""
    return p[:-1] if p.endswith("/") else p


def test_lock(root):
    """The /fix test lock's path (the shell guards' test_lock): while it exists, test files are read-only."""
    return f"{root}/.aiops/state/test-lock"


def test_path_hit(lists, rel):
    """(glob, reason) of the first test-paths line matching `rel` (the plugin's list required, the project's
    optional), else None; an unusable list raises ListUnusable (the shell guards' is_test_path)."""
    return lists.match("test-paths", rel)
