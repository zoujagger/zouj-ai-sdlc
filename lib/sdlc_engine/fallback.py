"""The warning of a hook that ran the first `python3` on PATH because /usr/bin/python3 can't be run (0053 contract 13):
the plugin's hooks, and a Codex or OpenCode launcher written before 0.8. Deprecated, gone at 1.0. Imported only on that
branch (engine_roots.fallback_warning), and for its marker by a version warning (compat.once, 0059). It never
changes a decision or an exit status.
"""

import hashlib
import os
import re
import stat
import sys

from .core.port import _tilde
from .engine_roots import SYSTEM_PYTHON

MARKER_DIR = "/tmp"  # cleared by the system; the engine never removes a marker
SESSION = r"[A-Za-z0-9._:-]{1,128}"
FIX_LAUNCHER = (
    "Fix: run sdlc repair in your own terminal from the engine this repository should run; it records the interpreter in "
    "the launcher."
)
FIX_PLUGIN = (
    f"Fix: install Python 3.9 or later as {SYSTEM_PYTHON} (your system's package manager); sdlc bind claude will replace "
    "the plugin's hooks later (ADR 0010, F5)."
)


def marker(route, root, session_id):
    key = f"{route}\0{root}\0{session_id}".encode("utf-8", "surrogateescape")
    return os.path.join(MARKER_DIR, f"zouj-ai-sdlc-warned.{os.geteuid()}.{hashlib.sha256(key).hexdigest()[:32]}")


def warn_once(route, root, session_id):
    """Whether the caller shows the warning: once per route, project and session, kept as an empty directory in /tmp.
    `mkdir` follows no link and truncates nothing, and its name holds no id or path. A name that is taken by anything
    but this user's own directory is left as it is, and the warning shows; so it does without a usable session id."""
    if not isinstance(session_id, str) or not re.fullmatch(SESSION, session_id):
        return True
    path = marker(route, root, session_id)
    try:
        os.mkdir(path, 0o700)
        return True
    except FileExistsError:
        try:
            st = os.lstat(path)
        except OSError:
            return True
        return not (stat.S_ISDIR(st.st_mode) and st.st_uid == os.geteuid())
    except OSError:
        return True


def text(route):
    """The warning and its fix, on one line."""
    exe = "".join(c if c.isprintable() else "?" for c in _tilde(sys.executable or "python3", os.environ.get("HOME", "")))
    return (
        f"zouj-ai-sdlc: warning: {SYSTEM_PYTHON} is missing, so this hook ran the first python3 on PATH ({exe}), a "
        f"fallback that is deprecated and goes at 1.0. {FIX_PLUGIN if route == 'claude-plugin' else FIX_LAUNCHER}"
    )
