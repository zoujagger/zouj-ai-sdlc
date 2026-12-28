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

HEADER = "zouj-ai-sdlc-engines 1"
MAX_BYTES, MAX_ENTRIES, MAX_PATH = 65536, 256, 4095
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
    if size > MAX_BYTES:
        raise bad("over 64 KiB")
    try:
        text = b"".join(chunks).decode("utf-8")
    except UnicodeDecodeError:
        raise bad("not UTF-8") from None
    lines = text.split("\n")
    if lines[0] != HEADER:
        raise bad(f"no '{HEADER}' header")
    entries = []
    for n, line in enumerate(lines[1:], start=2):
        if not line.strip(" \t") or line.startswith("#"):
            continue
        problem = _entry_problem(line, home)
        if problem:
            raise bad(f"line {n}: {problem}")
        entries.append(line)
        if len(entries) > MAX_ENTRIES:
            raise bad("over 256 entries")
    out = tuple(entries)
    _memo[path] = (key, out)
    return out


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


def roots(home):
    """(kind, path) pairs, the first kind kept on a duplicate: 'engine' (the directory holding this package),
    'interpreter' (sys.prefix, exec_prefix, base_prefix, base_exec_prefix and the executable's directory, each
    resolved), 'recorded' (read_record(home), as written). A too-wide engine or interpreter root is narrowed
    (`_narrow`), never dropped. Raises EngineRecordUnusable when the record can't be read."""
    found = [("engine", "engine", os.path.dirname(os.path.dirname(os.path.realpath(__file__))))]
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
    return tuple(out)
