"""Path resolution: the shell guards' real_path and lexical_path in Python (0022 R-4), same results and refusals.

real_path walks the path component by component from `/` (a relative path counts from `cwd`), keeping a physical
prefix: `.` is skipped; `..` takes the prefix's parent (physical while the prefix exists, text inside a missing part);
a symlink is replaced by its target and the walk goes on through it, at most 40 links; a missing name is kept as text,
only below a searchable directory. Refused (PathUnresolvable): a newline; an input over 4096 bytes; a candidate of 1024
bytes or more (in pattern mode, only outside a missing part); the input plus link targets over 8192 bytes; a link under
/proc; a readlink failure; an empty target or one with a newline. Lengths count UTF-8 bytes, as bash under LC_ALL=C.
"""

import os
from collections import deque

from . import errors
from .model import short  # noqa: F401 - re-exported: the message helper paths' callers use

NL = "\n"


def _blen(s):
    return len(os.fsencode(s))


def _fail(path, reason):
    raise errors.PathUnresolvable(path, reason)


def real_path(path, cwd, pattern=False):
    if NL in path:
        _fail(path, "the path contains a newline")
    if "\0" in path:  # bash dropped a NUL; a path can't hold one (0022 S13)
        _fail(path, "the path contains a NUL byte")
    if _blen(path) > 4096:  # before the walk (0020 S24)
        _fail(path, "the path is too long to check (over 4096 bytes)")
    budget = _blen(path)  # the input plus every link target spliced in: at most 8192 bytes (0020 S27)
    full = path if path.startswith("/") else f"{cwd}/{path}"
    rest = deque(c for c in full.split("/") if c)
    prefix, links, missing = "", 0, 0
    while rest:
        comp = rest.popleft()
        if comp == ".":
            continue
        if comp == "..":  # the prefix is physical, so its text parent is its physical parent; inside a missing part, text
            prefix = prefix.rsplit("/", 1)[0] if "/" in prefix else prefix
            if missing > 0:
                missing -= 1
            continue
        q = f"{prefix}/{comp}"
        if _blen(q) >= 1024 and (not pattern or missing == 0):  # first, missing parts too (0020 S17, S20)
            _fail(path, "the resolved path is too long to check (1024 bytes or more)")
        if missing > 0:
            prefix = q
            missing += 1
            continue
        d = prefix or "/"
        if not (os.path.isdir(d) and os.access(d, os.X_OK)):
            _fail(path, f"'{d}' is not a searchable directory")
        if os.path.islink(q):
            if q.startswith("/proc/"):
                _fail(path, "a link under /proc depends on the process that reads it")
            links += 1
            if links > 40:
                _fail(path, "too many levels of symbolic links")
            try:
                t = os.readlink(q)
            except OSError:
                _fail(path, "readlink failed")
            if t == "":
                _fail(path, "a symlink target is empty")
            if NL in t:
                _fail(path, "a symlink target contains a newline")
            budget += _blen(t)
            if budget > 8192:
                _fail(path, "the path and its link targets are too long to check (over 8192 bytes)")
            if t.startswith("/"):
                prefix = ""  # an absolute target restarts from /
            rest.extendleft(reversed([c for c in t.split("/") if c]))
            continue
        prefix = q
        if not os.path.exists(q):
            missing = 1
    return prefix or "/"


def lexical_path(path, cwd):
    """The path made absolute with `//`, `.` and `..` removed as text, touching nothing on disk: the form Claude Code's
    path normalisation gives before the kernel follows links (0020 S8)."""
    if NL in path:
        _fail(path, "the path contains a newline")
    if "\0" in path:
        _fail(path, "the path contains a NUL byte")
    if _blen(path) > 4096:
        _fail(path, "the path is too long to check (over 4096 bytes)")
    full = path if path.startswith("/") else f"{cwd}/{path}"
    out = []
    for comp in full.split("/"):
        if comp in ("", "."):
            continue
        if comp == "..":
            if out:
                out.pop()
        else:
            out.append(comp)
    return "/" + "/".join(out)
