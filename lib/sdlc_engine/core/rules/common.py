"""Helpers the read and file rules share (hooks/lib.sh rel_path, secret_template, aiops_enabled)."""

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
        return False
    return bool(r.stdout.strip())


def strip_one_slash(p):
    """bash `${p%/}`: one trailing slash removed."""
    return p[:-1] if p.endswith("/") else p
