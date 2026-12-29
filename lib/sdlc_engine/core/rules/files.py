"""Edit, MultiEdit, Write and NotebookEdit (0022 R-7; was hooks/guard-files.sh).

In every repo: secret paths (G-SEC-04), the installed plugin and every engine root the call carries (G-TOOL-01: the
engine, its interpreter, the recorded engines; 0052), what runs when the human approves (G-TOOL-04:
toolchain-paths, ~/bin, user-writable PATH directories) and credential-looking content (G-SEC-05). In initialized repos
also protected-paths (G-FILE-04).
"""

import os
import re

from .. import errors, paths
from ..lists import SHIPPED, ListSet
from ..model import ALLOW, Decision, short
from .common import environment_problem, aiops_enabled, rel_path, secret_template

CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{36}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}"
)
# G-TOOL-01 per engine root kind (0052 spec contract 3): the reason after `'<path>' `, and the procedure
ENGINE_TEXT = {
    "engine": (
        "is inside the engine these guards run ({root}), which the human runs to approve.",
        "change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal (pip, uv "
        "tool, pipx).",
    ),
    "interpreter": (
        "is inside the Python interpreter that runs the engine ({root}), which runs when the human approves.",
        "ask the human to change it in their own terminal, with the tool that installed it (uv, pyenv, pipx, pip or "
        "the system's package manager).",
    ),
    "recorded": (
        "is inside an engine recorded on this machine ({root}, listed in ~/.config/zouj-ai-sdlc/engines), which a "
        "harness runs to approve.",
        "change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal; the "
        "record is the human's.",
    ),
}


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
    lists = ListSet(SHIPPED, root)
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


def _inside(target, root):
    return (target + "/").startswith(root + "/")


def _no_project(root_real, home_real):
    """A project root of `/`, the home directory or above it is no project (0052 review round 1, F-2): a session
    started there would make every engine under it project code (uv tool, pipx, `pip --user`, pyenv)."""
    return root_real == "/" or _inside(home_real, root_real)


def _engine_roots(call, project):
    """The call's engine roots, each resolved (G-FAIL-05 when one can't be), without the ones that are project code:
    a root equal to the project root `project` or inside it (0052 spec contract 3, R-4); none when `project` is
    None (no project, `_no_project`)."""
    out = []
    for kind, r in call.engine_roots:
        if kind not in ENGINE_TEXT:
            raise errors.GuardError(f"unknown engine root kind {kind!r}")
        real = _real(r)
        if project is None or not _inside(real, project):
            out.append((kind, real))
    return out


def _shown_root(real, home_real):
    if _inside(real, home_real):
        real = "~" + real[len(home_real):]
    return short(real)


def _paths(call, path, lists):
    """G-TOOL-01 and G-TOOL-04 on both resolved forms of the path; either one blocks (0020 S8). G-TOOL-01 covers the
    installed plugin, then every engine root the adapter passed (0052 S3)."""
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
    project = root_real
    if call.engine_roots:
        home_real = _real(call.home)  # absolute: environment_problem() checked it
        if _no_project(root_real, home_real):
            project = None
    engine_roots = _engine_roots(call, project)
    for target in (path_real, path_lex):
        if plugin_real != root_real and (target + "/").startswith(plugin_real + "/"):
            return _block(
                "G-TOOL-01", hook, f"'{short(path)}' is inside the installed plugin, which the human runs to approve.",
                "change it through its own repo.",
            )  # fmt: skip
        # the roots left are outside the project, so one that holds a project file is a strict ancestor of the
        # project root: it doesn't judge the project's own files (contract 3)
        in_project = project is not None and _inside(target, project)
        for kind, r in engine_roots:
            if not in_project and _inside(target, r):
                reason, procedure = ENGINE_TEXT[kind]
                return _block(
                    "G-TOOL-01", hook, f"'{short(path)}' " + reason.format(root=_shown_root(r, home_real)), procedure
                )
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
