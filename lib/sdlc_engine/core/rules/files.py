"""Edit, MultiEdit, Write and NotebookEdit (0022 R-7; was hooks/guard-files.sh).

In every repo: secret paths (G-SEC-04), the installed plugin (G-TOOL-01), what runs when the human approves (G-TOOL-04:
toolchain-paths, ~/bin, user-writable PATH directories) and credential-looking content (G-SEC-05). In initialized repos
also protected-paths (G-FILE-04).
"""

import os
import re

from .. import errors, paths
from ..lists import ListSet
from ..model import ALLOW, Decision, short
from .common import environment_problem, aiops_enabled, rel_path, secret_template

CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{36}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}"
)


def _block(rule, hook, reason, procedure):
    return Decision.block(rule, hook, reason, procedure)


def _real(p, cwd="/", shown=None):
    try:
        return paths.real_path(p, cwd)
    except errors.PathUnresolvable as e:
        raise errors.PathUnresolvable(e.path, e.reason, shown=p if shown is None else shown) from None


def decide(call):
    problem = environment_problem(call)
    if problem is not None:
        return problem
    hook, root = call.hook, call.project_root
    path = next((a.value for a in call.paths if a.role == "target"), "")
    if path and len(os.fsencode(path)) > 4096:  # before rel_path and the list matches (0020 S28)
        raise errors.PathUnresolvable(path, "the path is too long to check (over 4096 bytes)")
    lists = ListSet(call.plugin_root, root)
    rel = rel_path(path, root)
    if not secret_template(rel):
        hit = lists.match("secret-paths", rel)
        if hit:
            return _block(
                "G-SEC-04", hook, f"'{short(rel)}' is secret material ({hit[1]}).",
                "use env vars / the secret manager; document names in .env.example.",
            )  # fmt: skip
        if aiops_enabled(root):
            hit = lists.match("protected-paths", rel)
            if hit:
                return _block(
                    "G-FILE-04", hook, f"'{short(rel)}' is protected ({hit[1]}).",
                    "propose the change in chat; a human edits protected files.",
                )  # fmt: skip
    if path:  # an empty path (NotebookEdit) has nothing to resolve: it would read as the repo root (0020 S10)
        d = _paths(call, path, lists)
        if d is not None:
            return d
    if CREDENTIAL.search(call.content):
        return _block("G-SEC-05", hook, "content looks like a credential.", "use env vars / the secret manager instead.")
    return ALLOW


def _paths(call, path, lists):
    """G-TOOL-01 and G-TOOL-04 on both resolved forms of the path; either one blocks (0020 S8)."""
    hook, root = call.hook, call.project_root
    plugin_real = _real(call.plugin_root)
    root_real = _real(root)
    path_real = _real(path, root)
    try:
        lex = paths.lexical_path(path, root)
    except errors.PathUnresolvable as e:
        raise errors.PathUnresolvable(e.path, e.reason, shown=path) from None
    path_lex = _real(lex, shown=path)
    home_real = writable = None  # resolved once per call, when first needed (0020 S38)
    for target in (path_real, path_lex):
        if plugin_real != root_real and (target + "/").startswith(plugin_real + "/"):
            return _block(
                "G-TOOL-01", hook, f"'{short(path)}' is inside the installed plugin, which the human runs to approve.",
                "change it through its own repo.",
            )  # fmt: skip
        if target.startswith(root_real + "/"):
            continue
        if home_real is None:
            home_real = _real(call.home)  # absolute: environment_problem() checked it
        toolchain = ""
        hit = lists.match("toolchain-paths", target)
        if hit:
            toolchain = hit[1]
        elif target.startswith(home_real + "/bin/"):
            toolchain = f"{home_real}/bin"
        else:
            if writable is None:  # every user-writable absolute PATH directory, resolved before any comparison
                writable = [(d, _real(d)) for d in call.path_dirs if d.startswith("/") and os.access(d, os.W_OK)]
            toolchain = next((f"PATH: {d}" for d, real in writable if target.startswith(real + "/")), "")
        if toolchain:
            return _block(
                "G-TOOL-04", hook, f"'{short(path)}' is part of what runs when the human approves ({toolchain}).",
                "ask the human to change it.",
            )  # fmt: skip
    return None
