"""The only writer of the user-level engines record `~/.config/zouj-ai-sdlc/engines` (0053, ADR 0011).

The reader is engine_roots.read_record, which every guarded call runs; a hook imports it only to word a refusal
(guards/human_only.py, 0054) or to print the human's command (lifecycle.human_command, 0056). Always imported inside a
function, never at the top of a module: by the commands that read or change the record, such as `bind`, `unbind`, `repair`,
`upgrade` and `doctor`, and by whatever prints the human's command, such as `where`, `status` and `setup`.
"""

import collections
import contextlib
import errno
import os
import re
import shlex
import site
import stat
import sys
import tempfile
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
    """The engine of this process, which is the one a launcher written now would run. Its version is the constant that
    the hooks compare with the launcher's (0059 R-1), so a launcher always matches the engine that wrote it."""
    from ._version import VERSION

    return Engine(sys.executable, engine_roots.engine_dir(), VERSION)


def shown(path, home):
    """`path` for a message: `~` for the home directory, and no control character."""
    home = os.path.normpath(home) if os.path.isabs(home) else ""
    return "".join(c if c.isprintable() else "?" for c in _tilde(path, home))


# ---------------------------------------------------------------- where an engine may be bound from (contract 5)

VERSION_RE = re.compile(engine_roots.VERSION)
UNQUOTABLE = "'\"\\`$"
INSTALL = (
    "install the engine outside every project and temporary directory (uv tool install zouj-ai-sdlc, pipx install "
    "zouj-ai-sdlc, Homebrew, or a virtualenv in a directory only you can write)"
)
WHAT = {"engine": "the engine directory", "interpreter": "the engine's interpreter", "version": "the engine's version"}


# The next two are read through the module so a test can stand in for them, in-process only: a fixture tree always sits
# in a temporary directory. No environment variable changes them, since the agent could set it.
def _scratch_roots():
    """Directories anyone can write, refused whatever their modes say."""
    here = os.path.abspath(tempfile.gettempdir())
    return tuple(dict.fromkeys(p for d in ("/tmp", "/var/tmp", "/dev/shm", here) for p in (d, os.path.realpath(d))))


def _ancestors(path):
    """`path` and every directory above it, up to `/`."""
    out = [path]
    while out[-1] != "/":
        out.append(os.path.dirname(out[-1]) or "/")
    return out


def _private_group(gid):
    """Whether `gid` is the user's own group: their primary one, named as they are, with no other member."""
    import grp
    import pwd

    try:
        me, group = pwd.getpwuid(os.geteuid()), grp.getgrgid(gid)
    except KeyError:
        return False
    return gid == me.pw_gid and group.gr_name == me.pw_name and set(group.gr_mem) <= {me.pw_name}


def _mac_admin_group(gid):
    """Whether `gid` is macOS's `admin` group, which Homebrew's installer lets write its prefix."""
    import grp

    try:
        return sys.platform == "darwin" and grp.getgrgid(gid).gr_name == "admin"
    except KeyError:
        return False


def _own_checkout(directory, home):
    """(the root of the Homebrew prefix or pyenv that `directory` is in, whether it is Homebrew's), or (None, False).
    The two standard installs contract 5 would refuse: pyenv, and Homebrew on Apple silicon, are git checkouts of their
    own, and Homebrew's prefix is writable by a Mac's `admin` group (0053 review C-1, the human's decision)."""
    homes = _toolchain_homes(home)
    for root in (*HOMEBREW, *(os.path.join(h, ".linuxbrew") for h in homes)):
        if engine_roots._inside(directory, root):
            return root, True
    for h in homes:
        if engine_roots._inside(directory, os.path.join(h, ".pyenv/versions")):
            return os.path.join(h, ".pyenv"), False
    return None, False


def _others_can_write(directory, brew=None):
    """Whether another account can write `directory`. In the Homebrew prefix `brew`, a Mac's `admin` group may."""
    try:
        st = os.stat(directory)
    except (FileNotFoundError, NotADirectoryError):
        return False  # nothing there to write into; the engine that runs exists
    except OSError:
        return True  # can't be told: refused
    if st.st_uid not in (os.geteuid(), 0) or st.st_mode & stat.S_IWOTH:
        return True
    if not st.st_mode & stat.S_IWGRP or _private_group(st.st_gid):
        return False
    return not (brew and engine_roots._inside(directory, brew) and _mac_admin_group(st.st_gid))


def _unquotable(path):
    """Why a launcher can't hold `path` between single quotes and in JSON as it is, or ""."""
    holds = ""
    try:
        size = len(path.encode("utf-8"))
    except UnicodeEncodeError:
        size, holds = 0, "bytes that aren't UTF-8"
    if any(ord(c) < 32 or ord(c) == 127 for c in path):
        holds = "a control character"
    holds = holds or next((c for c in path if c in UNQUOTABLE), "")
    if holds:
        return f"a path the launcher can't quote (it holds {holds})"
    if size > engine_roots.MAX_PATH:
        return "a path the launcher can't quote (it is over 4,095 bytes)"
    if not path.startswith("/") or path.startswith("//") or os.path.normpath(path) != path:
        return "a path the launcher can't quote (it is not a normal absolute path)"
    return ""


def unquotable(engine):
    """Why a launcher can't hold this engine's constants, or ""."""
    if not VERSION_RE.fullmatch(engine.version):
        return "a version the launcher can't quote (it isn't like 1.2.3)"
    return _unquotable(engine.lib) or _unquotable(engine.py)


def location_problems(engine, root, home):
    """[(what, path, reason)]: why `engine` can't be bound to the repository `root`, or [] (contract 5). `what` is
    engine, interpreter or version. The interpreter's directory is checked as written and as resolved. Runs no git."""
    account = _account_home()  # never `$HOME`, which the caller chooses: a home below a project would hide it
    home_real = os.path.realpath(account) if os.path.isabs(account) else ""
    roots = [r for r in dict.fromkeys((os.path.abspath(root), os.path.realpath(root)))
             if not engine_roots._no_project(os.path.realpath(r), home_real)]  # fmt: skip
    problems = []

    def project_of(directory):
        for r in roots:
            if engine_roots._inside(directory, r):
                return r
        own = _own_checkout(directory, home)[0]
        for d in _ancestors(directory):
            git = os.path.join(d, ".git")
            if engine_roots._no_project(d, home_real) or not os.path.lexists(git):
                continue
            if d != own or os.path.islink(git) or not os.path.isdir(git):  # a file: a worktree put in the tool's place
                return d
        return None

    if engine_roots._too_wide(engine.lib, home):
        problems.append(("engine", engine.lib, "`/`, the home directory or a directory above it"))
    written = os.path.dirname(os.path.abspath(engine.py))
    resolved = os.path.dirname(os.path.realpath(engine.py))
    checked = [("engine", engine.lib, os.path.abspath(engine.lib)), ("engine", engine.lib, os.path.realpath(engine.lib)),
               ("interpreter", engine.py, written), ("interpreter", engine.py, resolved)]  # fmt: skip
    environment = [("interpreter", p, d) for p in _prefixes() for d in (os.path.abspath(p), os.path.realpath(p))]
    for what, path, directory in checked + environment:  # all that engine_roots.location_problem refuses in a call
        project = project_of(directory)
        if project:
            problems.append((what, path, f"inside the project root '{shown(project, home)}', which the agent can change"))
    # The prefixes as resolved only: on an Intel Mac Homebrew's python is reached through a link in /usr/local/opt.
    for what, path, directory in checked + environment[1::2]:
        open_ = next((s for s in _scratch_roots() if engine_roots._inside(directory, s)), None)
        own, is_brew = _own_checkout(directory, home)
        brew = own if is_brew else None
        open_ = open_ or next((d for d in _ancestors(directory) if _others_can_write(d, brew)), None)
        if open_:
            problems.append((what, path, f"in a directory others can write ('{shown(open_, home)}')"))
    for what, path in (("engine", engine.lib), ("interpreter", engine.py)):
        reason = _unquotable(path)
        if reason:
            problems.append((what, path, reason))
    if not VERSION_RE.fullmatch(engine.version):
        problems.append(("version", engine.version, "a version the launcher can't quote (it isn't like 1.2.3)"))
    return list(dict.fromkeys(problems))


def location_refusal(command, problem, home):
    """The message of `sdlc <command>` for one of location_problems' refusals."""
    what, path, reason = problem
    return (
        f"sdlc {command} refused [G-FAIL-07]: {WHAT[what]} '{shown(path, home)}' is {reason}.\n"
        f"Procedure: {INSTALL}, then run sdlc {command} from it in your own terminal. (details: sdlc why G-FAIL-07)"
    )


# ---------------------------------------------------------------- which engine is recorded (contracts 6, 9)

HOMEBREW = ("/opt/homebrew", "/usr/local/Cellar", "/home/linuxbrew/.linuxbrew")
HOME_TOOLCHAINS = (".local/share/uv", ".pyenv/versions", ".local/share/pipx", ".linuxbrew")


def _account_home():
    """The home directory in the account record, which `$HOME` can't change. Read through the module, as above."""
    import pwd

    try:
        return pwd.getpwuid(os.geteuid()).pw_dir
    except KeyError:
        return ""


def _toolchain_homes(home):
    """`home` as given and resolved, or () when it isn't the account's own: `$HOME` alone makes nothing standard."""
    account = _account_home()
    if not os.path.isabs(account) or os.path.normpath(account) != os.path.normpath(home):
        return ()
    return tuple(dict.fromkeys((os.path.normpath(home), os.path.realpath(home))))


def _prefixes():
    """This process's environment and its base installation. Read through the module, as above."""
    return sys.prefix, sys.base_prefix


def _root_only(directory):
    """Whether only root can write `directory` and every directory above it."""
    try:
        return all(st.st_uid == 0 and not st.st_mode & 0o022 for st in map(os.stat, _ancestors(directory)))
    except OSError:
        return False


def _system_site(lib):
    """Whether `lib` is the site directory of a system Python that only root can write, up to `/`."""
    import sysconfig

    if _prefixes()[1] not in ("/usr", "/usr/local"):
        return False
    paths = sysconfig.get_paths()
    return lib in {os.path.realpath(paths[k]) for k in ("purelib", "platlib") if paths.get(k)} and _root_only(lib)


def _trusted_interpreter(engine, own):
    """Whether the engine is run by the system's Python (in no virtualenv, at a path only root can change) or by one
    whose path, as written, and environment are both inside `own`: an interpreter's environment runs code of its own
    before the engine, under -I too (0053 review M-1)."""
    written = os.path.dirname(os.path.abspath(engine.py))
    prefix, base = _prefixes()
    if prefix == base and base in ("/usr", "/usr/local") and _root_only(written):
        return True
    return all(engine_roots._inside(os.path.realpath(p), own) for p in (written, prefix))


def placement(engine, home, recorded):
    """"static" (a directory the agent's parsed writes are refused in), "recorded" (in `recorded`, the record's entries
    as read before the command), "interpreter" (either, but run by a Python that is neither its own nor the system's)
    or "unplaced", judged on the engine directory as resolved."""
    lib = os.path.realpath(engine.lib)
    roots = [*HOMEBREW, *(os.path.join(h, d) for h in _toolchain_homes(home)[-1:] for d in HOME_TOOLCHAINS)]
    own = next((r for r in roots if lib != r and engine_roots._inside(lib, r)), None)
    if own or _system_site(lib):
        return "static" if _trusted_interpreter(engine, own or lib) else "interpreter"
    if engine.lib not in recorded or not _toolchain_homes(home):  # a record under another `$HOME` is anyone's
        return "unplaced"
    # its own: the environment the engine is installed in, not one made around it (review round 7)
    prefix = os.path.realpath(_prefixes()[0])
    own = prefix if engine_roots.environment(lib) == prefix else lib
    return "recorded" if _trusted_interpreter(engine, own) else "interpreter"


class Refused(ValueError):
    """A command refused over its engine: the whole message, printed as it is. Nothing was written."""


def record_refusal(command, exc):
    """The message of `sdlc <command>` for a RecordRefused raised before anything was written."""
    return f"sdlc {command} refused [{exc.rule}]: {exc.reason}\nProcedure: {exc.procedure}"


def recorded_engines(command, home):
    """The record's entries, or Refused when it can't be read or written: before the command writes anything."""
    try:
        _directory(home, create=False)
        return _read(home)[1]
    except RecordRefused as e:
        raise Refused(record_refusal(command, e)) from None


def check(command, root, home, opts, args=None):
    """Contracts 5 and 6, before a command writes an engine-bearing file: (the running engine, whether the record has
    it). Raises Refused when the engine's location, the record or its placement doesn't allow it. The human may be
    asked, never an agent's command. `args` is the command as printed for the human (default: `command`)."""
    from . import approvals

    engine, args = running(), args or command.split()
    problems = location_problems(engine, root, home)
    if problems:
        raise Refused(location_refusal(command, problems[0], home))
    recorded = recorded_engines(command, home)
    place = placement(engine, home, recorded)
    if place in ("unplaced", "interpreter") and (
        approvals.running_under_agent() or not confirm_record(engine, home, opts, place=place)
    ):
        raise Refused(placement_refusal(engine, home, *args, place=place))
    if engine.lib not in recorded and not approvals.running_under_agent():  # room for it, before any file is written
        try:
            lines = _read(home)[0]
            if not command.startswith("bind"):  # repair and upgrade drop the engines that are gone
                lines = [line for line in lines if engine_roots.is_note(line) or not _gone(line)]
            _encoded(home, [engine_roots.HEADER, *lines, engine.lib])
        except RecordRefused as e:
            raise Refused(record_refusal(command, e)) from None
    return engine, engine.lib in recorded


def report_update(home, say, warn, written, **change):
    """update() after a command wrote its files, reported through `say`: 0, or 1 with the way to finish on `warn`."""
    try:
        for line in change_lines(update(home, **change), home):
            say(line)
    except (RecordRefused, OSError) as e:
        refused = isinstance(e, RecordRefused)
        warn(
            f"{written}, but the engines record wasn't updated [G-FAIL-05]: {e.reason if refused else f'{e}.'}\n"
            f"Procedure: {e.procedure + ' Then ' if refused else ''}run {engine_command('repair')} in your own "
            "terminal: sdlc repair updates the record."
        )
        return 1
    return 0


def confirm_record(engine, home, opts, ask=None, place="unplaced"):
    """True only when the human types `record` on the command's terminal; `--yes` and `--dry-run` never ask. `place` is
    placement()'s answer, which says what is asked."""
    from . import setup

    if opts.get("--yes") or opts.get("--dry-run") or not setup._is_tty():
        return False
    lib, py = shown(engine.lib, home), shown(engine.py, home)
    question = (
        f"This engine is not in a toolchain directory and not recorded on this machine: {lib} (version "
        f"{engine.version}, run by {py}). Type record to record it in {RECORD} and bind it: "
    )
    if place == "interpreter":
        question = (
            f"This engine is run by an interpreter that is neither its own nor the system's: {py} runs {lib} (version "
            f"{engine.version}). Type record to record the engine in {RECORD} and bind it with that interpreter: "
        )
    try:
        answer = (ask or input)(question)
    except (EOFError, KeyboardInterrupt):
        return False
    return answer.strip() == "record"


USER_SITE_ENTRY = "import sys; sys.path.insert(0, sys.argv.pop(1)); from sdlc_engine.cli import main; sys.exit(main())"


def in_own_site(lib):
    """Whether `lib` is a site directory of the running Python: where its `-I -m` looks for the module (0055, 0056)."""
    return os.path.realpath(lib) in {os.path.realpath(p) for p in site.getsitepackages()}


def engine_command(*args, engine=None):
    """The exact command the human runs in their own terminal: this engine's, not the plugin's (0053 contract 9). It
    names the interpreter and the engine's directory only, never a file beside it: in a directory of its own, the agent
    could have written `bin/sdlc` and any marker of a checkout (0055 contract 3)."""
    engine = engine or running()
    run = ["-m", "sdlc_engine.cli"] if in_own_site(engine.lib) else ["-c", USER_SITE_ENTRY, engine.lib]
    return " ".join(shlex.quote(a) for a in (engine.py, "-I", *run, *args))


def placement_refusal(engine, home, *args, place="unplaced"):
    """The message of `sdlc <args>` for an engine that needed the typed `record` and nobody confirmed."""
    if place == "interpreter":
        return (
            f"sdlc {' '.join(args)} refused [G-FAIL-07]: the interpreter '{shown(engine.py, home)}' is neither the "
            f"engine's own nor the system's ('{shown(engine.lib, home)}' is the engine), and binding an engine to "
            "another interpreter is the human's step in their own terminal.\n"
            "Procedure: run the engine with its own interpreter (the sdlc that uv, pipx or the virtualenv installed), "
            "or, if you chose this one, run in your own terminal: "
            f"{engine_command(*args, engine=engine)}, and type record when asked."
        )
    return (
        f"sdlc {' '.join(args)} refused [G-FAIL-07]: '{shown(engine.lib, home)}' is not in a toolchain directory (uv, "
        "pipx, pyenv, Homebrew or a system site directory) and not recorded on this machine, and recording an engine is "
        "the human's step in their own terminal.\n"
        "Procedure: if you installed this engine, run in your own terminal: "
        f"{engine_command(*args, engine=engine)}, and type record when asked."
    )


def held_message(engine, home, *args):
    """What `sdlc <args>` says under an agent's marker, where it writes no engine-bearing file and no record."""
    return (
        "Not written (the engines record and the machine-local hook files are the human's). Check that this is an "
        f"engine you installed: {shown(engine.lib, home)}, version {engine.version}, run by {shown(engine.py, home)}. "
        f"Then the human runs, in their own terminal:\n  {engine_command(*args, engine=engine)}"
    )


# ---------------------------------------------------------------- the record (contracts 10, 11)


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


def _encoded(home, lines):
    """The record's bytes for `lines` (the header first), read back with the reader's parser."""
    data = ("\n".join(lines) + "\n").encode("utf-8")
    try:
        engine_roots.parse_record(data, home)
    except ValueError as e:
        raise RecordRefused(
            f"the engines record would be {e}, so nothing was written.",
            f"remove unused lines from {RECORD} in an editor, or run `sdlc repair` in your own terminal to drop the "
            "ones whose directory is gone.",
        ) from None
    return data


def _write(home, lines):
    """Replace the record with `lines` (the header first)."""
    from .projections import atomic_write

    data = _encoded(home, lines)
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


def _gone(entry):
    """Whether an entry's directory is certainly gone; any other failure to look (permissions) keeps it."""
    try:
        os.lstat(entry)
    except (FileNotFoundError, NotADirectoryError):
        return True
    except OSError:
        return False
    return False


def update(home, add=None, prune=False):
    """Add an engine directory to the record, and with `prune` drop the entries whose directory is gone, keeping every
    other line in order (contract 10). Returns Change(added, dropped); writes nothing when nothing changes, and never
    deletes the file."""
    if add is not None:
        _check_entry(add, home)
    directory = _directory(home, create=add is not None)
    if directory is None:
        return Change((), ())
    with _locked(directory, home):
        lines, entries = _read(home)
        added = (add,) if add is not None and add not in entries else ()
        dropped = tuple(e for e in dict.fromkeys(entries) if _gone(e)) if prune else ()
        if not added and not dropped:
            return Change((), ())
        keep = [line for line in lines if engine_roots.is_note(line) or line not in dropped]
        _write(home, [engine_roots.HEADER, *keep, *added])
        return Change(added, dropped)


def change_lines(change, home):
    """What a command reports about a Change: a line per engine, or nothing."""
    head = f"Engines record ({RECORD}):"
    return [f"{head} added {shown(e, home)}." for e in change.added] + [
        f"{head} dropped {shown(e, home)} (its directory is gone)." for e in change.dropped
    ]


class Report(collections.namedtuple("Report", "reason backup engines dropped")):
    """What repair() did: why the record was unreadable, the backup's path, the new record's engines, and the lines
    left out as (number, reason): never their text."""

    __slots__ = ()

    def text(self, home):
        n = len(self.engines)
        out = (
            f"Backed up the unreadable engines record ({self.reason}) to {shown(self.backup, home)}; wrote a new record "
            f"with {n} engine{'' if n == 1 else 's'}."
        )
        if self.dropped:
            out += " Dropped lines: " + ", ".join(f"{i} ({why})" for i, why in self.dropped) + "."
        return out


def _salvage(path, home):
    """(engines, dropped) from the first 64 KiB of a regular file, line by line: a line is kept when it is UTF-8, passes
    ADR 0011's entry rule and names an existing directory. Nothing is read through a link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return [], []
    with os.fdopen(fd, "rb") as f:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return [], []
        data = f.read(engine_roots.MAX_BYTES + 1)
    lines = data[: engine_roots.MAX_BYTES].split(b"\n")
    if len(data) > engine_roots.MAX_BYTES:
        lines.pop()  # cut in the middle
    kept, dropped = [], []
    for n, raw in enumerate(lines, start=1):
        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError:
            dropped.append((n, "not UTF-8"))
            continue
        if engine_roots.is_note(line) or (n == 1 and line == engine_roots.HEADER) or line in kept:
            continue
        problem = engine_roots._entry_problem(line, home)
        if not problem and not os.path.isdir(line):
            problem = "directory gone"
        if problem:
            dropped.append((n, problem))
        elif len(kept) < engine_roots.MAX_ENTRIES - 1:  # room for the running engine
            kept.append(line)
        else:
            dropped.append((n, "over 256 entries"))
    return kept, dropped


def _backup_path(record, home):
    names = [f"{record}.bak"] + [f"{record}.bak.{n}" for n in range(1, 10)]
    for path in names:
        if not os.path.lexists(path):
            return path
    raise RecordRefused(
        "the engines record can't be read, and every backup name beside it is taken.",
        f"look at {shown(names[0], home)} and {shown(names[1], home)} to {shown(names[-1], home)}, remove the ones you "
        "don't need, then run sdlc repair again in your own terminal.",
    )


def repair(home, add=None):
    """Replace an unreadable record (contract 11): move it aside unchanged, a link itself and never its target, and
    write a new one with what can be saved of it and `add`. Returns a Report, or None when it is absent or readable. A
    failure puts the old record back."""
    if add is not None:
        _check_entry(add, home)
    directory = _directory(home, create=False)
    if directory is None:
        return None
    record = engine_roots.record_path(home)
    with _locked(directory, home):
        try:
            engine_roots.read_record(home)
            return None
        except errors.EngineRecordUnusable as e:
            reason = e.reason
        engines, dropped = _salvage(record, home)
        if add is not None and add not in engines:
            engines.append(add)
        backup = _backup_path(record, home)
        os.rename(record, backup)
        try:
            _write(home, [engine_roots.HEADER, *engines])
        except BaseException:
            if not os.path.lexists(record):
                os.rename(backup, record)
            raise
        if stat.S_ISREG(os.lstat(backup).st_mode):
            with contextlib.suppress(OSError):  # another user's file: left as it is
                os.chmod(backup, 0o600)
        return Report(reason, backup, tuple(engines), tuple(dropped))
