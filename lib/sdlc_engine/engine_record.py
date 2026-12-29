"""The only writer of the user-level engines record `~/.config/zouj-ai-sdlc/engines` (0053, ADR 0011).

The reader is engine_roots.read_record, which every guarded call runs; a hook never imports this module. Imported by
cli.py, lifecycle.py and projections.py, inside the commands that need it (`bind`, `unbind`, `repair`, `upgrade`).
"""

import collections
import contextlib
import errno
import os
import stat
import sys
import time

from . import engine_roots
from .core import errors
from .core.port import _tilde

try:
    import fcntl
except ImportError:  # no flock: the record can't be written safely, so every write is refused
    fcntl = None

LOCK_SECONDS = 5.0
RECORD = "~/.config/zouj-ai-sdlc/engines"

Engine = collections.namedtuple("Engine", "py lib version")  # sys.executable as is, engine_dir(), the version
Change = collections.namedtuple("Change", "added dropped")


class RecordRefused(ValueError):
    """The record wasn't written: `rule`, `reason` and `procedure`, worded for the human, `~` for their home."""

    def __init__(self, reason, procedure, rule="G-FAIL-05"):
        super().__init__(f"{reason}\nProcedure: {procedure}")
        self.rule, self.reason, self.procedure = rule, reason, procedure


def running():
    """The engine of this process, which is the one a launcher written now would run."""
    from . import cli

    return Engine(sys.executable, engine_roots.engine_dir(), cli.plugin_version())


def shown(path, home):
    """`path` for a message: `~` for the home directory, and no control character."""
    home = os.path.normpath(home) if os.path.isabs(home) else ""
    return "".join(c if c.isprintable() else "?" for c in _tilde(path, home))


def _directory(home, create):
    """The record's directory after contract 10's checks, or None when it is absent and `create` is false."""
    if not os.path.isabs(home):
        raise RecordRefused("HOME is not an absolute path, so there is no engines record to write.", "set HOME.")
    d = os.path.dirname(engine_roots.record_path(home))
    if create and not os.path.lexists(d):
        os.makedirs(os.path.dirname(d), mode=0o700, exist_ok=True)
        with contextlib.suppress(FileExistsError):  # another command made it: checked below
            os.mkdir(d, 0o700)
    try:
        st = os.lstat(d)
    except (FileNotFoundError, NotADirectoryError):
        return None
    problem = (
        "a symbolic link" if stat.S_ISLNK(st.st_mode)
        else "not a directory" if not stat.S_ISDIR(st.st_mode)
        else "owned by another user" if st.st_uid not in (os.geteuid(), 0)
        else "group- or world-writable" if st.st_mode & 0o022
        else ""
    )  # fmt: skip
    if problem:
        raise RecordRefused(
            f"the engines record's directory '{shown(d, home)}' is {problem}.",
            "make it a directory only you can write (mode 0700), then run the command again.",
        )
    return d


@contextlib.contextmanager
def _locked(directory, home):
    """`engines.lock` held for one read-modify-write. Readers never take it: the write is a rename."""
    path = os.path.join(directory, "engines.lock")
    again = "run the command again."
    if fcntl is None:
        raise RecordRefused("this system can't lock the engines record (no fcntl.flock).", "use a POSIX system.")
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except OSError as e:
        what = "a symbolic link" if e.errno == errno.ELOOP else e.strerror
        raise RecordRefused(f"the lock '{shown(path, home)}' can't be opened ({what}).", f"remove it, then {again}") from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise RecordRefused(f"the lock '{shown(path, home)}' is not a regular file.", f"remove it, then {again}")
        deadline = time.monotonic() + LOCK_SECONDS
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EINTR):
                    raise RecordRefused(f"the engines record can't be locked ({e.strerror}).", again) from None
                if time.monotonic() >= deadline:
                    raise RecordRefused("another sdlc command is writing the engines record.", again) from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)  # releases the lock


def _write(home, lines):
    """Replace the record with `lines` (the header first), after reading them back with the reader's parser."""
    from .projections import atomic_write

    data = ("\n".join(lines) + "\n").encode("utf-8")
    try:
        engine_roots.parse_record(data, home)
    except ValueError as e:
        raise RecordRefused(
            f"the engines record would be {e}, so nothing was written.",
            f"remove unused lines from {RECORD} in an editor, or run `sdlc repair` in your own terminal to drop the "
            "ones whose directory is gone.",
        ) from None
    atomic_write(engine_roots.record_path(home), data, mode=0o600, prefix=".engines-", fsync_dir=True)


def _read(home):
    """(the record's lines without the header, its entries), or RecordRefused when it can't be read."""
    try:
        entries = engine_roots.read_record(home)
    except errors.EngineRecordUnusable as e:
        raise RecordRefused(
            f"the engines record can't be read ({e.reason}).",
            "run sdlc repair in your own terminal: it backs the record up beside it and writes a readable one.",
        ) from None
    path = engine_roots.record_path(home)
    if not os.path.lexists(path):
        return [], ()
    with open(path, encoding="utf-8", newline="") as f:
        lines = f.read().split("\n")[1:]
    if lines and lines[-1] == "":  # the final newline, not a blank line
        lines.pop()
    return lines, entries


def _check_entry(entry, home):
    problem = engine_roots._entry_problem(entry, home)
    if problem:
        raise RecordRefused(
            f"the engine directory '{shown(entry, home)}' can't be recorded ({problem}).",
            "install the engine in a directory of its own, then run the command from it.",
        )


def update(home, add=None, prune=False):
    """Add an engine directory to the record, keeping every other line in order (contract 10). Returns
    Change(added, dropped); writes nothing when nothing changes."""
    if add is not None:
        _check_entry(add, home)
    directory = _directory(home, create=add is not None)
    if directory is None:
        return Change((), ())
    with _locked(directory, home):
        lines, entries = _read(home)
        added = (add,) if add is not None and add not in entries else ()
        if not added:
            return Change((), ())
        _write(home, [engine_roots.HEADER, *lines, *added])
        return Change(added, ())
