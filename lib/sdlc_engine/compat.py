"""The version compatibility check, G-VER-01 (0059, ADR 0010 Contract 2): whether the launcher that started this engine
comes from a version that works with it, whether the repository's recorded files do, and the words the human reads when
they don't.

It decides on versions only, never on a tool call, so it isn't in core/. The adapters ask `launcher()` once per event;
`repository()` is asked where an approval is typed and by the commands that report, never by a guarded call. Everything
that can't be compared blocks, an error raised here included. Equal versions cost one string comparison.
"""

import os

from . import _version, engine_roots

RULE = "G-VER-01"
# sha256 of the launcher each harness got from `sdlc bind` in every 0.7 release (v0.7.0 to v0.7.4 wrote the same bytes).
# They pass no version, so the file itself is what identifies them. They only warn until 1.0 (ADR 0010, F6).
RELEASED = {
    "codex": "f4b9328d0addd12237e3b55773e566bd8d8e8e347f9b9b75cae907dc5ae6c94a",
    "opencode": "04296a4e76408243880ed306f4b80d649a2e913271c2f755e6eb9cd55613cdbc",
}
FILES = {"codex": ".codex/sdlc-hook.sh", "opencode": ".opencode/sdlc-hook.sh"}
NAMES = {"codex": "Codex launcher", "opencode": "OpenCode launcher"}
MAX_LAUNCHER = 65536
CHECKED_FROM = (0, 8)  # the repository's files recorded by an engine from before this check only warn
REVIEW = ", then review the hooks in /hooks"  # Codex skips a changed hook until the human has reviewed it


class Verdict:
    """level: ok | warn | block. `reason` is a clause with both versions; `they` and `you` lead to `command`, worded for
    a block the agent relays and for a line the human reads. `run` is the subcommand that fixes it, "" when none can."""

    __slots__ = ("level", "reason", "they", "you", "run", "binds")

    def __init__(self, level, reason="", they="", you="", run="repair", binds=True):
        self.level, self.reason, self.they, self.you, self.run, self.binds = level, reason, they, you, run, binds

    @property
    def command(self):
        """This engine's own command, or "" when none can help. Worded only when a message is shown. One that `binds`
        names the running Python, which the launcher will record; any other, the one for the human's terminal."""
        if not self.run or self.level == "ok":
            return ""
        try:
            from . import engine_record, lifecycle

            return (engine_record.engine_command if self.binds else lifecycle.human_command)(self.run)
        except Exception:  # noqa: BLE001 - the verdict stands even when its command can't be worded
            return f"sdlc {self.run}"


def parts(text):
    """(major, minor) of a version a launcher may hold, or None."""
    import re

    if not isinstance(text, str) or not re.fullmatch(engine_roots.VERSION, text):
        return None
    try:
        major, minor = text.split(".")[:2]
        return int(major), int(minor)
    except ValueError:  # more digits than int() takes
        return None


def compare(found, engine):
    """found against engine: same | patch | older | newer, or None when either isn't a version. Whatever follows the
    minor number (the patch number, `rc1`, `.dev0`) is a patch difference."""
    a, b = parts(found), parts(engine)
    if a is None or b is None:
        return None
    if a == b:
        return "same" if found == engine else "patch"
    return "older" if a < b else "newer"


def numbers(text):
    """(major, minor, patch) of a version, suffixes ignored, or None."""
    found = parts(text)
    return None if found is None else (*found, _patch(text))


def launcher(harness, version, readable=True, start=None):
    """The Verdict on the launcher that started this process: `version` as it passed it, None when it passed none;
    `readable` false when what it passed can't be read; `start` the directory the hook process started in."""
    try:
        return _launcher(harness, version, readable, start)
    except Exception as e:  # noqa: BLE001 - versions that can't be compared never pass
        return Verdict(
            "block", f"the {NAMES[harness]}'s version can't be compared with the engine's ({type(e).__name__}: {e})",
            *_run(harness))  # fmt: skip


def _run(harness, they="they ", you=""):
    """The (they, you) that lead to the command, after an optional first part of each."""
    review = REVIEW if harness == "codex" else ""
    you = f"{you}in your own terminal, run this{review}"
    return f"{they}run this in their own terminal{review}", you[0].upper() + you[1:]


def _launcher(harness, version, readable, start):
    ours, who = _version.VERSION, NAMES[harness]
    if parts(ours) is None:
        fix = "reinstall the zouj-ai-sdlc engine"
        return Verdict("block", "the engine can't read its own version", f"they {fix}", fix.capitalize(), run="")
    if readable and version is not None and version == ours:
        return Verdict("ok")
    if readable and version is None and _released(harness, start or os.getcwd()):
        return Verdict(
            "warn", f"the {who} was written by a 0.7 release, which works until 1.0, and the engine is {ours}",
            *_run(harness))  # fmt: skip
    order = compare(version, ours) if readable and version is not None else None
    if order is None:
        what = "names no version and isn't one a 0.7 release wrote," if readable and version is None else (
            "has no version this engine can read")  # fmt: skip
        look = f"look at {FILES[harness]} with `sdlc list-installed`, undo an edit of it, and "
        return Verdict("block", f"the {who} {what} and the engine is {ours}", *_run(harness, f"they {look}", look))
    reason = f"the {who} is {version} and the engine is {ours}"
    level = "warn" if order == "patch" else "block"
    newer = order == "newer" or (order == "patch" and _patch(version) > _patch(ours))
    if newer:
        fix = f"upgrade the zouj-ai-sdlc engine to {version}, or bind the engine"
        return Verdict(level, reason, *_run(harness, f"they {fix} they have: they ", f"{fix} you have: "))
    return Verdict(level, reason, *_run(harness))


def _patch(version):
    """The patch number, for which side is newer; suffixes aren't ordered."""
    digits = ""
    for c in version.split(".")[2]:
        if not c.isdigit():
            break
        digits += c
    return int(digits)


def _released(harness, start):
    """Whether the launcher at the path the 0.7 hooks run is the released file, byte for byte. Codex's hook command finds
    it in the git top level of its own directory; OpenCode's plugin starts it in the project."""
    from .machine import project_root

    path = os.path.join(str(project_root(start)) if harness == "codex" else start, FILES[harness])
    data = _small_file(path)
    if data is None:
        return False
    import hashlib

    return hashlib.sha256(data).hexdigest() == RELEASED[harness]


def _small_file(path):
    """The bytes of a regular file of at most 64 KiB, else None. Follows no link at its last name, and never waits."""
    import stat

    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return None
    with open(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_LAUNCHER:
            return None
        return f.read(MAX_LAUNCHER)


# ---------------------------------------------------------------- the engines on this machine (R-12)


def version_in(lib):
    """The version of the engine in the directory `lib`, or "" when it can't be told. Read as text, so nothing there
    runs: the constant, or the `plugin.json` a 0.7 package holds instead."""
    import json
    import re

    package = os.path.join(lib, "sdlc_engine")
    constant = os.path.join(package, "_version.py")
    try:
        if os.path.lexists(constant):
            found = re.findall(r'^VERSION = "([^"\n]*)"$', (_small_file(constant) or b"").decode("utf-8"), re.M)
            version = found[0] if len(found) == 1 else None
        else:
            data = _small_file(os.path.join(package, "resources", ".claude-plugin", "plugin.json"))
            version = json.loads(data).get("version") if data else None
    except (ValueError, AttributeError, RecursionError):
        return ""
    return version if parts(version) else ""


def moved(name, lib, version):
    """(ok, message) on a launcher that records `version` of the engine in `lib`, against what is there now: True, None
    for a warning, or False when it blocks every guarded call. `name` starts the message."""
    from .engine_record import shown

    now, where = version_in(lib), shown(lib, os.environ.get("HOME", ""))
    if not now:
        return None, f"{name}is from {shown(version, '')} and the version of the engine in {where} can't be read: run sdlc repair"
    order = compare(version, now)
    if order == "same":
        return True, ""
    blocks = "" if order == "patch" else ", so every guarded call is blocked"
    return (None if order == "patch" else False), (
        f"{name}is from {shown(version, '')} and the engine in {where} is now {now}{blocks}: run sdlc repair")


def engines(root, home):
    """`sdlc doctor`'s [(ok, message, fix)]: the running engine, each recorded one and each launcher's, then an engines
    record that can't be read, or a running engine it doesn't name."""
    from . import engine_record, lifecycle
    from .core import errors

    here, found, rows = engine_roots.engine_dir(), {}, []
    found[here] = ["running"]
    try:
        for lib in engine_roots.read_record(home):
            found.setdefault(lib, []).append("recorded")
    except errors.EngineRecordUnusable as e:
        rows.append((False, f"{engine_record.RECORD} can't be read ({e.reason}), so every guarded call is blocked",
                     "run sdlc repair in your own terminal, in a repository bound to Codex or OpenCode"))  # fmt: skip
    for harness, lib, _version_bound in lifecycle.bound_engines(root):
        found.setdefault(lib, []).append(f"{harness} launcher")
    listed = []
    for lib, roles in found.items():
        version = _version.VERSION if lib == here else version_in(lib)
        there = os.path.isdir(os.path.join(lib, "sdlc_engine"))
        said = version or ("version unknown" if there else "not there")
        listed.append((True if version else None, f"engine {engine_record.shown(lib, home)}: {said} ({', '.join(roles)})", ""))
    missing = unrecorded(home)
    return listed + rows + ([(None, *missing)] if missing else [])


def unrecorded(home):
    """(message, fix) when an engines record names other engines and not the one that runs, else None. The guards already
    protect Claude Code's plugin folder, whose engine no command records."""
    from . import engine_record
    from .core import errors

    here = os.path.realpath(engine_roots.engine_dir())
    try:
        recorded = engine_roots.read_record(home)
    except errors.EngineRecordUnusable:
        return None  # reported on its own, and every guarded call says so
    plugins = os.path.realpath(os.path.join(home, ".claude", "plugins"))
    if not recorded or here in map(os.path.realpath, recorded) or engine_roots._inside(here, plugins):
        return None
    return (f"the engine that ran this ({engine_record.shown(engine_roots.engine_dir(), home)} {_version.VERSION}) isn't in "
            f"{engine_record.RECORD}, so sessions that run another engine don't protect it from the agent",
            f"use a recorded one ({engine_record.shown(recorded[0], home)}), or bind this one: run sdlc repair with it in a "
            "repository bound to Codex or OpenCode")  # fmt: skip


def repository(root):
    """The Verdict on the files the repository's install-state records (R-7): `block` refuses a typed approval. Here
    `they` continues "The human"."""
    try:
        return _repository(root)
    except Exception as e:  # noqa: BLE001 - files that can't be compared never pass
        return _unreadable(f"this repository's files can't be compared with the engine ({type(e).__name__}: {e})")


def _unreadable(reason):
    from .lifecycle import STATE

    fix = f"restore {STATE} with git, or finish its merge"
    return Verdict("block", reason, fix.replace("restore", "restores", 1).replace("finish", "finishes", 1),
                   fix[0].upper() + fix[1:], run="")  # fmt: skip


def _old_or_new(level, found):
    """The Verdict on the repository's files at version `found`: R-10's last two rows."""
    ours = _version.VERSION
    reason = f"this repository's files are {found} and the engine is {ours}"
    if _numbers(found) > _numbers(ours):
        fix = f"the zouj-ai-sdlc engine to {found}"
        return Verdict(level, reason, f"upgrades {fix}", f"Upgrade {fix}", run="")
    return Verdict(level, reason, "runs this in their own terminal", "In your own terminal, run this", "upgrade", binds=False)


def _numbers(version):
    """(major, minor) of a recorded version, the `0.2.0-alpha.3` form of old releases included, or None."""
    import re

    old = re.fullmatch(r"(\d{1,9})\.(\d{1,9})\.\d{1,9}-[A-Za-z0-9.]{1,32}", version) if isinstance(version, str) else None
    return (int(old.group(1)), int(old.group(2))) if old else parts(version)


def _repository(root):
    from . import lifecycle, projections

    ours = _version.VERSION
    problem = lifecycle.state_problem(root)
    if problem:
        return _unreadable(f"{lifecycle.STATE} can't be read ({problem}) and the engine is {ours}")
    st = lifecycle.load(root)
    if st is None:
        return Verdict("ok")

    def differs(version):
        return _numbers(version) is not None and _numbers(version) != _numbers(ours)

    ledger, found = st.get("projections") or {}, {}
    for path, entry in ledger.items():
        owners = entry.get("owners") if isinstance(entry, dict) and path not in lifecycle.LOCAL_PATHS else None
        for harness, owner in owners.items() if isinstance(owners, dict) else ():
            if isinstance(owner, dict) and differs(owner.get("version")):
                found[path, harness] = owner["version"]
    refuse, warn, edited, dropped, shipped = [], [], [], [], {}
    for path, _kind, harness, state in projections.status(root, {p: ledger[p] for p, _h in found}):
        version = found.get((path, harness))
        if version is None:  # another owner of the same file, at this engine's version
            continue
        if state == "modified":  # edited, or an entry the engine never wrote: `upgrade` leaves both alone
            edited.append((path, version))
        elif _numbers(version) < _numbers(ours) and path not in shipped.setdefault(harness, _shipped(harness)):
            dropped.append((path, version))  # `upgrade` leaves it too
        else:
            (refuse if state == "current" and _numbers(version) >= CHECKED_FROM else warn).append(version)
    if not refuse and differs(st.get("plugin_version")):
        warn.append(st["plugin_version"])
    for level, versions in (("block", refuse), ("warn", warn)):
        if versions:  # a newer one first: the engine has to be upgraded before the older ones can be
            newest = max(versions, key=_numbers)
            return _old_or_new(level, newest if _numbers(newest) > _numbers(ours) else min(versions, key=_numbers))
    if edited:
        return _left(edited, "you edited", "move{s} the edited copy away, then ")
    if dropped:
        return _left(dropped, "this engine no longer has", "delete{s} what isn't needed, or unbind{s} the harness and "
                     "bind{s} it again, and ", run="list-installed")  # fmt: skip
    return Verdict("ok")


def _shipped(harness):
    from . import projections

    return {spec.path for spec in projections.desired(harness)}


def _left(files, which, fix, run="repair"):
    """The warning for the files `upgrade` leaves as they are, naming the first."""
    from . import setup

    ours, version = _version.VERSION, max((v for _p, v in files), key=_numbers)
    names = sorted({setup.printable(path) for path, _v in files})
    reason = (f"{len(names)} file{'s' if len(names) > 1 else ''} {which} {'are' if len(names) > 1 else 'is'} from "
              f"{version} and the engine is {ours}: {names[0]}" + (", …" if len(names) > 1 else ""))  # fmt: skip
    if _numbers(version) > _numbers(ours):
        engine = f"the zouj-ai-sdlc engine to {version}"
        return Verdict("warn", reason, f"upgrades {engine}", f"Upgrade {engine}", run="")
    they, you = fix.replace("{s}", "s"), fix.replace("{s}", "")
    return Verdict("warn", reason, f"{they}runs this in their own terminal", f"{you[0].upper()}{you[1:]}in your own "
                   "terminal, run this", run, binds=False)  # fmt: skip


def card_line(root):
    """The state card's line, or ""."""
    verdict = repository(root)
    if verdict.level == "ok":
        return ""
    tail = f": {verdict.command}" if verdict.command else "."
    return f"- ⚠️ Versions: {verdict.reason}. The human {verdict.they}{tail}"


def blocked(verdict, hook):
    """The Decision of a guarded call."""
    from .core.model import Decision

    run = f":\n  {verdict.command}\nThe agent can't do it." if verdict.command else "."
    return Decision.block(RULE, hook, f"{verdict.reason}, so the call is blocked.", f"tell the human; {verdict.they}{run}")


def warning(verdict, calls=True):
    """One line, which the OpenCode plugin relays by its first words. `calls`: whether a block stops guarded calls."""
    tail = f": {verdict.command}" if verdict.command else "."
    blocks = ", so every guarded call is blocked" if calls and verdict.level == "block" else ""
    return f"zouj-ai-sdlc: warning: {verdict.reason}{blocks}. {verdict.you}{tail}\n"


def route(harness, place):
    return f"version {harness} {place}"


def once(verdict, harness, place, session_id):
    """The warning the first time this session shows one at `place`, else "": `prompt`, where Codex shows a hook's
    message, or `call`, every other event. 0053's marker, and like it every time without a usable session id."""
    if verdict.level == "ok":
        return ""
    try:
        from . import fallback

        return warning(verdict) if fallback.warn_once(route(harness, place), "", session_id) else ""
    except Exception:  # noqa: BLE001 - a warning can't turn into a failed guard
        return ""


def refused(verdict, kind, ident):
    """What the human reads when their typed phrase opens no gate."""
    tail = f":\n  {verdict.command}" if verdict.command else "."
    return (
        f"zouj-ai-sdlc gate NOT opened [{RULE}]. {verdict.reason[0].upper()}{verdict.reason[1:]}, so nothing was "
        f"approved. {verdict.you}{tail}\nOr run `sdlc approve {ident or 'NNNN'} {kind}` in a terminal of your own."
    )
