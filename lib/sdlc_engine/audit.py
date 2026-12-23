"""The audit log of guard decisions (0048): one JSON line per decision in `.aiops/logs/audit.jsonl`.

`FileAuditSink` implements the AuditSink contract (core/contracts.py, not imported here: `typing` is slow to load and
the hooks run on every tool call). Two rules shape the module:
  - It never affects a guard. `record` swallows every error, never waits, and opens regular files only.
  - It never writes free text. Every value of a line is a closed form: a rule id and its registered title, a tool's or
    program's name, a path. Commands, contents, arguments and block messages are not written.
"""

import json
import os
import re
import stat
import time

DEFAULT = ".aiops/logs/audit.jsonl"
ENV = "SDLC_AUDIT_LOG"
MAX_BYTES = 5 << 20  # the size past which the next event rotates the file
KEEP = 3  # rotated files kept: audit.jsonl.1 (the newest) to .3
TARGET_BYTES = 1024  # of `target` as written, so that a line stays under 2,048 bytes
_CONFIG_BYTES = 1 << 20

_PACKAGE = os.path.dirname(os.path.realpath(__file__))
_TOOL_RE = re.compile(r"[A-Za-z0-9_.-]{1,128}\Z")
# A `NAME=value` word with its quotes. It stops at anything it can't read (a substitution, a backslash, an open quote);
# each alternative starts with its own character, so the scan is linear.
_ASSIGN_RE = re.compile(
    r"""[A-Za-z_][A-Za-z0-9_]*\+?=(?:[^\s\\'"`$()<>;&|]|\$(?![({'"\[])|'[^']*'|"(?:[^"\\`$]|\$(?![({\[]))*")*"""
)
_BREAK_RE = re.compile(r"[ \t\n;&|]+")  # bash splits on these spaces only; Python's \s would cut a value short
_WORD_RE = re.compile(r"[^ \t\n]*")
_PROGRAM_RE = re.compile(r"[A-Za-z0-9_.+-]{1,64}\Z")
_WINDOWS_RE = re.compile(r"/mnt/[a-z](?:/|\Z)")  # WSL puts Windows' PATH after its own: under 1 ms a look, 20 of them
_SHELL_WORDS = frozenset(
    "alias bg bind break builtin caller case cd command compgen complete compopt continue coproc declare dirs disown "
    "do done echo elif else enable esac eval exec exit export false fc fg fi for function getopts hash help history if "
    "jobs kill let local logout mapfile popd printf pushd pwd read readarray readonly return select set shift shopt "
    "source suspend test then time times trap true type typeset ulimit umask unalias unset until wait while".split()
)


def find_root(start):
    """The repo whose log a call from directory `start` belongs to: the git repository's top, or `start` itself outside
    one, as machine.project_root has it (without its git process). None unless a real `.aiops/` is there."""
    top = here = os.path.realpath(start)
    while True:
        if os.path.lexists(os.path.join(here, ".git")):
            top = here
            break
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
    try:
        return top if stat.S_ISDIR(os.lstat(os.path.join(top, ".aiops")).st_mode) else None
    except OSError:
        return None


def _configured(root):
    """`audit_log` in .aiops/config.json; True (the default) when it is missing or the file isn't a JSON object, which
    the engine reads as its defaults too (machine.config)."""
    try:
        fd = os.open(os.path.join(root, ".aiops", "config.json"), os.O_RDONLY | os.O_NONBLOCK)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                return True
            data = json.loads(os.read(fd, _CONFIG_BYTES))
        finally:
            os.close(fd)
    except (OSError, ValueError):
        return True
    return data.get("audit_log", True) if isinstance(data, dict) else True


def setting(root, env):
    """(path, problem): the log's absolute path, or None when it is off or its setting is invalid; `problem` says why
    it is invalid. $SDLC_AUDIT_LOG (`on`, `off` or a path) wins over the config (true, false or a path). A repo's
    config comes with a clone, so its path must stay inside the repo; only the human's environment may leave it."""
    root = str(root)
    value, name = env.get(ENV) or "", f"${ENV}"
    given = bool(value) and value.lower() != "on"
    if not given:
        switched_on = bool(value)
        value, name = _configured(root), "audit_log in .aiops/config.json"
        if value is True or (value is False and switched_on):
            return os.path.join(root, DEFAULT), None
        if value is False:
            return None, None
        if not isinstance(value, str):
            return None, f"{name} must be true, false or a path"
    elif value.lower() == "off":
        return None, None
    if not value.endswith(".jsonl") or "\0" in value:
        return None, f"{name} must name a .jsonl file"
    try:
        os.fsencode(value)
    except UnicodeEncodeError:
        return None, f"{name} is not a possible file name"
    path = os.path.normpath(os.path.join(root, value))
    if not given:
        parts = os.path.relpath(path, root).split(os.sep)
        if os.path.isabs(value) or value.startswith("~") or parts[0] == os.pardir:
            return None, f"{name} must be a relative path inside the repo"
        if ".git" in (p.casefold() for p in parts):
            return None, f"{name} must not be inside .git/"
    return path, None


def shown(root, path):
    """`path` for a message: relative inside the repo."""
    return os.path.relpath(path, root) if _under(path, str(root)) else path


def problem(root, path):
    """Why the log at `path` can't be written, or None. For `sdlc doctor`: it only looks, and creates nothing."""
    root = str(root)
    folder = os.path.dirname(path)
    name = shown(root, folder)
    steps = [folder]
    if _under(folder, root):  # every folder on the way, as _open_folder walks it
        parts = os.path.relpath(folder, root).split(os.sep)
        steps = [os.path.join(root, *parts[:n + 1]) for n in range(len(parts))]
        link = next((s for s in steps if os.path.islink(s)), None)
        if link:
            return f"{os.path.relpath(link, root)} is a symbolic link"
    if not os.path.lexists(folder):
        if path != os.path.join(root, DEFAULT):
            return f"the folder {name} doesn't exist"
        folder = os.path.dirname(folder)  # the guards create the default one
    elif not os.path.isdir(folder):
        return f"{name} is not a folder"
    opened = [path]
    if path == os.path.join(root, DEFAULT):
        opened.append(os.path.join(root, os.path.dirname(DEFAULT), ".gitignore"))  # _open_folder opens it too
    for file in opened:
        if os.path.lexists(file) and (os.path.islink(file) or not os.path.isfile(file)):
            return f"{os.path.basename(file)} is not a regular file"
    if not os.access(folder, os.W_OK | os.X_OK) or any(os.path.isfile(f) and not os.access(f, os.W_OK) for f in opened):
        return f"{name} or a file in it is not writable"
    return None


def _all_names(path):
    return [path] + [f"{path}.{n}" for n in range(1, KEEP + 1)]


def blocked_rotation(path):
    """The rotated file whose place a folder takes, or None. The log then stops once it is full (its size stays
    bounded). For `sdlc doctor`."""
    return next((os.path.basename(p) for p in _all_names(path)[1:] if os.path.isdir(p) and not os.path.islink(p)), None)


def seen_by_git(root, path):
    """Whether git tracks the log or a rotated one, or would offer to add it: they hold paths, some from outside the
    repo. For `sdlc doctor` (it runs git; the hooks never do). False without a git repository; True, a warning too many,
    when git fails."""
    from .machine import git

    root = str(root)
    if not _under(path, root) or not os.path.isdir(os.path.dirname(path)):
        return False  # outside the repo, or the default folder, which the guards make with its .gitignore
    names = ["./" + os.path.relpath(p, root) for p in _all_names(path)]  # `./`, as a leading `:` is a pathspec to git
    # an unpacked archive's .git/config can name a program as fsmonitor; a quoted name stays on one line
    quiet = ("-c", "core.fsmonitor=false", "-c", "core.quotePath=true")
    if path == os.path.join(root, DEFAULT) and not os.path.lexists(os.path.join(os.path.dirname(path), ".gitignore")):
        return bool(git(root, *quiet, "ls-files", "--", *names))  # the same, before the first event
    if git(root, "rev-parse", "--git-dir") is None:
        return False
    return len((git(root, *quiet, "check-ignore", "--", *names) or "").splitlines()) < len(names)


def _reason(rule):
    """`<rule id> <its title in defaults/rules>`; the id alone when the registry can't say more."""
    source = os.path.dirname(os.path.dirname(_PACKAGE))
    base = source if os.path.isdir(os.path.join(source, "defaults")) else os.path.join(_PACKAGE, "resources")
    try:
        with open(os.path.join(base, "defaults", "rules"), encoding="utf-8") as f:
            for line in f:
                if line.startswith(rule + " "):
                    return f"{rule} {line.split(None, 3)[3].strip()}"
    except (OSError, ValueError, IndexError):
        pass
    return rule


def _under(path, base):
    return bool(base) and (path == base or path.startswith(base.rstrip("/") + "/"))


def _path(call, repo):
    """The file a tool names, or the directory it searches (never a glob or a pattern), relative to `repo` inside it."""
    given = next((p.value for role in ("target", "search-root") for p in call.paths if p.role == role), None)
    if not given:
        return None
    home = call.home.rstrip("/")
    if given == "~" or given.startswith("~/"):
        given = home + given[1:]
    path = os.path.normpath(os.path.join(call.cwd, given))
    for root in (repo, call.project_root):
        if _under(path, root):
            path = os.path.relpath(path, root)
            break
    else:
        if _under(path, home):
            path = "~" + path[len(home):]
    path = path[:TARGET_BYTES]
    while len(json.dumps(path)) > TARGET_BYTES:
        path = path[:-max(1, (len(json.dumps(path)) - TARGET_BYTES) // 12)]  # a character takes 12 bytes at most
    return path


def _program(call):
    """The first program of a shell command, after its `NAME=value` words: a shell word, or a bare name that is on PATH.
    Anything else could be text the log must not hold, so it is `other`, as is a command it can't read that far."""
    text = call.content[:4097].lstrip(" \t\n")
    at = 0
    while True:
        value = _ASSIGN_RE.match(text, at)
        if not value:
            break
        gap = _BREAK_RE.match(text, value.end())
        if not gap:
            return "other"  # the end of the command, or a value it can't read to its end
        at = gap.end()
    word = _WORD_RE.match(text, at).group()
    if len(call.content) > 4096 and at + len(word) >= len(text):
        return "other"  # cut in the middle of the word
    if word in _SHELL_WORDS:
        return word
    if _PROGRAM_RE.match(word):
        for directory in call.path_dirs:
            if directory.startswith("/") and not _WINDOWS_RE.match(directory):
                file = os.path.join(directory, word)
                if os.path.isfile(file) and os.access(file, os.X_OK):
                    return word
    return "other"


def event(call, decision, actor, now, repo):
    """The v1 line for one decision in the repo at `repo`, as a dict in the order it is written."""
    if call.action == "shell":
        target = _program(call)
    else:
        target = _path(call, repo) if call.action in ("read", "search", "write") else None
    return {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + f".{int(now * 1000) % 1000:03d}Z",
        "v": 1,
        "guard": call.hook,
        "decision": "allow" if decision.allowed else "block",
        "reason": None if decision.allowed else _reason(decision.rule_id),
        "actor": actor,
        "tool": call.tool if _TOOL_RE.match(call.tool) else "other",
        "target": target,
    }


_DIR = os.O_RDONLY | os.O_DIRECTORY
_APPEND = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK


def _open_folder(root, path):
    """The log's folder as a descriptor. Inside the repo, no part of the way may be a link; the default folder is
    created, with a .gitignore that hides everything in it."""
    folder = os.path.dirname(path)
    if not _under(folder, root):
        return os.open(folder, _DIR)
    default = path == os.path.join(root, DEFAULT)
    fd = os.open(root, _DIR)
    try:
        for part in () if folder == root else os.path.relpath(folder, root).split(os.sep):
            try:
                sub = os.open(part, _DIR | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not default or part == ".aiops":
                    raise
                try:
                    os.mkdir(part, 0o755, dir_fd=fd)
                except FileExistsError:
                    pass  # another guard made it first
                sub = os.open(part, _DIR | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = sub
        if default:
            ignore = os.open(".gitignore", _APPEND & ~os.O_APPEND, 0o644, dir_fd=fd)
            try:
                if os.fstat(ignore).st_size == 0:  # new, or left empty by a full disk; guards may write it together
                    os.write(ignore, b"*\n")
            finally:
                os.close(ignore)
    except BaseException:
        os.close(fd)
        raise
    return fd


def _open_log(name, folder):
    fd = os.open(name, _APPEND, 0o600, dir_fd=folder)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(f"{name} is not a regular file")
    return fd


def _rotate(name, folder):
    """Move the full log and the older ones up by one. False when another process is doing it. The lock is the folder's
    own, taken without waiting; the size is read again under it, as another process may just have rotated."""
    import fcntl

    try:
        fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    if os.stat(name, dir_fd=folder, follow_symlinks=False).st_size >= MAX_BYTES:
        for n in range(KEEP, 0, -1):
            try:
                os.rename(f"{name}.{n - 1}" if n > 1 else name, f"{name}.{n}", src_dir_fd=folder, dst_dir_fd=folder)
            except FileNotFoundError:
                pass
    return True


class FileAuditSink:
    """The AuditSink that appends to the log of the repo at `root`, for the harness `actor`."""

    def __init__(self, root, actor, env):
        self.root, self.actor, self.env = str(root), actor, env

    def record(self, call, decision):
        """Append one line. Any failure loses the line and nothing else."""
        try:
            path, _ = setting(self.root, self.env)
            if path is None:
                return
            line = json.dumps(event(call, decision, self.actor, time.time(), self.root), separators=(",", ":"))
            self._append(path, line.encode("ascii") + b"\n")
        except Exception:  # noqa: BLE001 - the log must never change what a guard does
            pass

    def _append(self, path, line):
        name = os.path.basename(path)
        folder = _open_folder(self.root, path)
        try:
            fd = _open_log(name, folder)
            try:
                if os.fstat(fd).st_size >= MAX_BYTES and _rotate(name, folder):
                    full, fd = fd, _open_log(name, folder)
                    os.close(full)
                os.write(fd, line)  # one write in append mode: lines of parallel guards don't mix
            finally:
                os.close(fd)
        finally:
            os.close(folder)  # and with it the lock


def log(actor, start, call, decision, env):
    """Record a decision on a call made from directory `start`; nothing in a repo without `.aiops/`."""
    try:
        root = find_root(start)
    except Exception:  # noqa: BLE001 - as in record
        return
    if root is not None:
        FileAuditSink(root, actor, env).record(call, decision)
