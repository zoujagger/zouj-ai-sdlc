"""The engine roots every guarded call protects (0052, ADR 0010 Contract 1) and the user-level engines record they
include (ADR 0011).

Outside core/: the only module that reads the interpreter's paths, the engine's own location and the record. The
adapters and the gate guard compute the roots once per call and hand them on; core/ only judges them. Stdlib only;
`sysconfig` is imported only when a too-wide prefix must be narrowed.
"""

import os
import stat
import sys

from .core import errors

SYSTEM_PYTHON = "/usr/bin/python3"  # what every hook runs when it can; the shell files test the same path
HEADER = "zouj-ai-sdlc-engines 1"
MAX_BYTES, MAX_ENTRIES, MAX_PATH = 65536, 256, 4095
# an engine version a launcher may hold and pass (0053 contracts 1, 3): here because the adapters read it, and a hook
# imports engine_record only for the human's command. The pattern's text, for re.fullmatch: no hook imports `re` for it
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+[0-9A-Za-z.+-]{0,32}"
_SCHEME_KEYS = ("stdlib", "platstdlib", "purelib", "platlib", "scripts", "include")
_memo = {}  # record path -> ((st_dev, st_ino, st_size, st_mtime_ns), entries): one read per process while unchanged


def _absent(path):
    """core.lists._absent, copied (0052 S4): every guard call reads the roots, and the deploy and tests guards never
    load core.lists (0023 S7). Genuinely absent: not a link (a dangling one included), and its nearest existing
    ancestor is a searchable directory. tests/test_engine_roots.py keeps the two equal."""
    if os.path.lexists(path):
        return False
    d = path
    while d != "/":
        d = os.path.dirname(d) or "/"
        if os.path.exists(d) or os.path.islink(d):
            return os.path.isdir(d) and os.access(d, os.X_OK)
    return False


def record_path(home):
    return os.path.join(home, ".config", "zouj-ai-sdlc", "engines")


def _too_wide(path, home):
    """`/`, the home directory or a directory above it (lexically and as resolved)."""
    if path == "/":
        return True
    for h in {os.path.normpath(home), os.path.realpath(home)} if os.path.isabs(home) else ():
        if path == h or h.startswith(path.rstrip("/") + "/"):
            return True
    return False


def _entry_problem(line, home):
    if not line.startswith("/"):
        return "not an absolute path"
    if any(ord(c) < 32 or ord(c) == 127 for c in line):
        return "a control character"
    if len(line.encode("utf-8")) > MAX_PATH:
        return "over 4,095 bytes"
    if os.path.normpath(line) != line or line.startswith("//"):
        return "not a normal path"
    if _too_wide(line, home):
        return "/ or the home directory or above it"
    return ""


def read_record(home):
    """ADR 0011. () when absent; EngineRecordUnusable(path, reason) when unreadable. A HOME that isn't absolute
    reads no record: core.rules.common.environment_problem() decides that call (G-FAIL-05), as today."""
    if not home or not os.path.isabs(home):
        return ()
    path = record_path(home)

    def bad(reason):
        return errors.EngineRecordUnusable(path, reason)

    try:
        st = os.lstat(path)
    except FileNotFoundError as e:
        if _absent(path):
            return ()
        raise bad(e.strerror) from None
    except OSError as e:
        raise bad(e.strerror) from None
    if stat.S_ISLNK(st.st_mode):
        raise bad("a symbolic link")
    if not stat.S_ISREG(st.st_mode):
        raise bad("not a regular file")
    if st.st_uid not in (os.geteuid(), 0):
        raise bad("owned by another user")
    if st.st_mode & 0o022:
        raise bad("group- or world-writable")
    if st.st_size > MAX_BYTES:
        raise bad("over 64 KiB")
    key = (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
    hit = _memo.get(path)
    if hit is not None and hit[0] == key:
        return hit[1]
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
        try:
            fst = os.fstat(fd)
            if not stat.S_ISREG(fst.st_mode) or (fst.st_dev, fst.st_ino) != (st.st_dev, st.st_ino):
                raise bad("not a regular file")  # swapped since the lstat
            chunks, size = [], 0
            while size <= MAX_BYTES:
                b = os.read(fd, MAX_BYTES + 1 - size)
                if not b:
                    break
                chunks.append(b)
                size += len(b)
        finally:
            os.close(fd)
    except OSError as e:
        raise bad(e.strerror) from None
    try:
        out = parse_record(b"".join(chunks), home)
    except ValueError as e:
        raise bad(str(e)) from None
    _memo[path] = (key, out)
    return out


def parse_record(data, home):
    """The entries of a record's bytes, or ValueError(reason): the format alone (ADR 0011), not the file's kind, owner
    or mode. The writer checks what it is about to write with it (engine_record.py, 0053)."""
    if len(data) > MAX_BYTES:
        raise ValueError("over 64 KiB")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("not UTF-8") from None
    lines = text.split("\n")
    if lines[0] != HEADER:
        raise ValueError(f"no '{HEADER}' header")
    entries = []
    for n, line in enumerate(lines[1:], start=2):
        if is_note(line):
            continue
        problem = _entry_problem(line, home)
        if problem:
            raise ValueError(f"line {n}: {problem}")
        entries.append(line)
        if len(entries) > MAX_ENTRIES:
            raise ValueError("over 256 entries")
    return tuple(entries)


def is_note(line):
    """A blank or comment line of the record."""
    return not line.strip(" \t") or line.startswith("#")


def _narrow(what, path):
    """The roots that stand for a too-wide one: an engine directory -> its `sdlc_engine` package; an interpreter
    prefix -> its sysconfig install paths; the executable's directory -> the executable itself."""
    if what == "engine":
        return (os.path.join(path, "sdlc_engine"),)
    if what == "executable":
        return (os.path.realpath(sys.executable),)
    import sysconfig  # only here: a prefix at `/`, home or above it is rare, and the import costs at start-up

    scheme = sysconfig.get_paths(vars={"base": path, "platbase": path, "installed_base": path,
                                       "installed_platbase": path})
    return tuple(os.path.normpath(scheme[k]) for k in _SCHEME_KEYS if scheme.get(k))


def fallback_warning(route, root, data):
    """The line a hook adds when it ran the first python3 on PATH, as SYSTEM_PYTHON can't be run (0053 contract 13),
    else "". `root` is the project (default: the cwd), `data` the hook's payload, if it was read. Here because every
    hook route loads this module; it never raises."""
    if os.access(SYSTEM_PYTHON, os.X_OK):
        return ""
    try:
        from . import fallback

        session = data.get("session_id", data.get("sessionID")) if isinstance(data, dict) else None
        return fallback.text(route) if fallback.warn_once(route, root or os.getcwd(), session) else ""
    except Exception:  # noqa: BLE001 - a warning can't turn into a failed guard
        return ""


def engine_dir():
    """The directory holding this package, resolved: a checkout's `lib/`, a `site-packages`."""
    return os.path.dirname(os.path.dirname(os.path.realpath(__file__)))


def _inside(target, root):
    return (target + "/").startswith(root + "/")


def _no_project(root_real, home_real):
    """core.rules.files._no_project, copied for _absent's reason (it loads core.lists): a project root of `/`, the
    home directory or above it is no project. tests/test_engine_location.py keeps the two equal."""
    return root_real == "/" or _inside(home_real, root_real)


def location_problem(engine, session_root, home, env, executable=None):
    """None, or (what, path, root): the "engine" directory or the "interpreter" is inside the session's project, where
    the agent can change it (0053 contract 7). 0052's project-code rule: a call is refused exactly when `core/` would
    drop its engine root as project code. No file is read, but for an in-project engine's `make dev` test."""
    if not session_root or not os.path.isabs(session_root):
        return None
    root = os.path.realpath(session_root)
    if _no_project(root, os.path.realpath(home) if home and os.path.isabs(home) else ""):
        return None
    engine = os.path.realpath(engine)
    if _inside(engine, root) and not _make_dev(engine, root, env):
        return ("engine", engine, root)
    # As resolved and as written, and its environment: a virtualenv's python is a link out of the project, but the
    # .pth files it runs, under -I too, are the virtualenv's (0053 review C-4).
    executable = executable or sys.executable
    for path in (executable, sys.prefix, sys.base_prefix):
        for python in (os.path.realpath(path), _as_written(path)) if path else ():
            if _inside(python, root):
                return ("interpreter", python, root)
    return None


def _as_written(path):
    """`path` with its directory resolved, its last component not followed."""
    head, name = os.path.split(os.path.abspath(path))
    return os.path.join(os.path.realpath(head), name)


def location_error(session_root, home, env):
    """The errors.EngineInProject for the running engine and interpreter, or None (contract 7): what the guards raise
    and the other hooks warn with."""
    found = location_problem(engine_dir(), session_root, home, env)
    if found is None:
        return None
    return errors.EngineInProject(*found, home=os.path.realpath(home) if home and os.path.isabs(home) else "")


def _make_dev(engine, root, env):
    """This repository's own development (`make dev`), all four of contract 7's conditions: the harness was started
    with ZOUJ_SDLC_DEV naming this project, the engine is its `lib/`, and it is a zouj-ai-sdlc checkout."""
    return (
        env.get("ZOUJ_SDLC_DEV") == root
        and engine == os.path.join(root, "lib")
        and os.path.isdir(os.path.join(root, "lib", "sdlc_engine"))
        and _project_name(os.path.join(root, "pyproject.toml")) == "zouj-ai-sdlc"
    )


def _project_name(path):
    """`name` under `[project]` in a regular pyproject.toml of at most 64 KiB, else "". A line reader: Python 3.9 has
    no tomllib."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_BYTES:
                return ""
            text = os.read(fd, MAX_BYTES).decode("utf-8")
        finally:
            os.close(fd)
    except (OSError, ValueError):
        return ""
    table = ""
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("["):
            table = line
        elif table == "[project]":
            key, eq, value = line.partition("=")
            if eq and key.strip() == "name":
                return value.strip().strip("\"'")
    return ""


def roots(home):
    """(kind, path) pairs, the first kind kept on a duplicate: 'engine' (the directory holding this package),
    'interpreter' (sys.prefix, exec_prefix, base_prefix, base_exec_prefix and the executable's directory, each
    resolved), 'recorded' (read_record(home), as written). A too-wide engine or interpreter root is narrowed
    (`_narrow`), never dropped. Raises EngineRecordUnusable when the record can't be read."""
    found = [("engine", "engine", engine_dir())]
    for p in (sys.prefix, sys.exec_prefix, sys.base_prefix, sys.base_exec_prefix):
        if p:
            found.append(("interpreter", "prefix", os.path.realpath(p)))
    if sys.executable:
        found.append(("interpreter", "executable", os.path.dirname(os.path.realpath(sys.executable))))
    out, seen = [], set()

    def add(kind, p):
        if p not in seen:
            seen.add(p)
            out.append((kind, p))

    for kind, what, p in found:
        for q in (_narrow(what, p) if _too_wide(p, home) else (p,)):
            if not _too_wide(q, home):
                add(kind, q)
    for p in read_record(home):
        add("recorded", p)
        env = environment(p)  # a launcher runs its Python, whose files run before the engine (0053 rounds 7 and 8)
        if env and not _too_wide(env, home):
            if any(os.path.lexists(os.path.join(env, name)) for name in ("pyvenv.cfg", "conda-meta")):
                add("recorded", env)
    return tuple(out)


def environment(lib):
    """The prefix of the environment `lib` is a site directory of (`<prefix>/lib/python3.12/site-packages`), or None."""
    head, name = os.path.split(lib)
    head, python = os.path.split(head)
    prefix, base = os.path.split(head)
    shaped = name in ("site-packages", "dist-packages") and python.startswith("python") and base in ("lib", "lib64")
    return prefix if shaped else None
