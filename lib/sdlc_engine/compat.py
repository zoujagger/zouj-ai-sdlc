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
MAX_VERSION = 64  # characters: int() refuses a number of thousands of digits
UNKNOWN = "an unknown version"
EDITED = "you edited or that can't be read"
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

    if not isinstance(text, str) or len(text) > MAX_VERSION or not re.fullmatch(engine_roots.VERSION, text):
        return None
    major, minor = text.split(".")[:2]
    return int(major), int(minor)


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
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_LAUNCHER:
                return None
            with open(fd, "rb", closefd=False) as f:
                return f.read(MAX_LAUNCHER)
        finally:
            os.close(fd)
    except OSError:
        return None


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


def bound_lines(root, skip=()):
    """What the human's terminal says about each launcher here that isn't from its engine's version (R-11), but for the
    harnesses in `skip`."""
    from . import cli, lifecycle

    bound, lines = {h: (lib, v) for h, lib, v in lifecycle.bound_engines(root)}, []
    for harness, path in FILES.items():
        if harness in skip:
            continue
        if cli.symlink_on_path(root, path):
            ok, line = None, f"{harness} launcher {path}: it or its folder is a link, so its version isn't read"
        elif harness in bound:
            ok, line = moved(f"{harness} launcher {path}: ", *bound[harness])
        elif os.path.lexists(os.path.join(root, path)):  # a 0.7 release's, or one no engine can identify
            ok, line = False, warning(launcher(harness, None, start=str(root))).partition("warning: ")[2].strip()
        else:
            continue
        lines += [] if ok else [line]
    return lines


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


def _outdated(level, found, newer):
    """The Verdict on the repository's files at version `found`: R-10's last two rows. `newer` is the version that makes
    `sdlc upgrade` refuse, if any: the engine comes first then, even for files that are older than it."""
    ours = _version.VERSION
    reason = f"this repository's files are {'from ' if found == UNKNOWN else ''}{found} and the engine is {ours}"
    if newer:
        if _key(found) < _key(ours):
            reason = f"some of this repository's files are {found}, others {newer}, and the engine is {ours}"
        else:
            reason = f"this repository's files are {newer} and the engine is {ours}"
        fix = f"the zouj-ai-sdlc engine to {newer}"
        return Verdict(level, reason, f"upgrades {fix}", f"Upgrade {fix}", run="")
    return Verdict(level, reason, "runs this in their own terminal", "In your own terminal, run this", "upgrade",
                   binds=False)  # fmt: skip


def _key(version):
    """(major, minor) of a recorded version, the `0.2.0-alpha.3` form of old releases included. One that can't be read
    comes before every other, so it is never silent, and `upgrade` records it again."""
    import re

    old = re.fullmatch(r"(\d{1,9})\.(\d{1,9})\.\d{1,9}-[A-Za-z0-9.]{1,32}", version) if isinstance(version, str) else None
    return (int(old.group(1)), int(old.group(2))) if old else parts(version) or (-1, -1)


def _repository(root):
    from . import lifecycle, projections

    ours = _version.VERSION
    problem = lifecycle.state_problem(root)
    if problem:
        return _unreadable(f"{lifecycle.STATE} can't be read ({problem}) and the engine is {ours}")
    st = lifecycle.load(root)
    if st is None:
        return Verdict("ok")
    ledger, found, invalid = st.get("projections") or {}, {}, 0
    for path, entry in ledger.items():
        owners = entry.get("owners") if isinstance(entry, dict) and path not in lifecycle.LOCAL_PATHS else None
        labels = {h: o.get("version") for h, o in owners.items() if isinstance(o, dict)} if isinstance(owners, dict) else {}
        differ = {h: v for h, v in labels.items() if _key(v) != _key(ours)}
        if differ:
            try:
                projections.validate_entry(root, path, entry)
            except projections.ProjectionRefused:
                invalid += 1  # never read, and its path is somebody else's text
                continue
            found.update({(path, h): v if _key(v) > (-1, -1) else UNKNOWN for h, v in differ.items()})
    refuse, warn, regions, edited, dropped, shipped = [], [], [], [], [], {}
    for path, kind, harness, state in projections.status(root, {p: ledger[p] for p, _h in found}):
        version = found.get((path, harness))
        if version is None:  # another owner of the same file, at this engine's version
            continue
        if _key(version) < _key(ours) and harness not in shipped:
            shipped[harness] = {spec.path for spec in projections.desired(harness)}
        if state == "modified":  # `upgrade` leaves it alone
            (regions if kind == "md-region" else edited).append((path, version))
        elif _key(version) < _key(ours) and path not in shipped[harness]:
            if state != "missing":  # `upgrade` leaves it too; once deleted, nothing of that version is left
                dropped.append((path, version))
        else:
            (refuse if state == "current" and _key(version) >= CHECKED_FROM else warn).append(version)
    whole = st.get("plugin_version")
    if whole is not None and _key(whole) != _key(ours):
        warn.append(whole if _key(whole) > (-1, -1) else UNKNOWN)
    newer = lifecycle.newer_files(st, ours)
    if st.get("schema") != lifecycle.SCHEMA and not newer:  # no command of this engine would write this file
        schema = st.get("schema") if isinstance(st.get("schema"), int) else "unknown"
        reason = f"{lifecycle.STATE} is schema {str(schema)[:20]}, which engine {ours} doesn't know"
        fix = "the zouj-ai-sdlc engine"
        return Verdict("block" if refuse else "warn", reason, f"upgrades {fix}", f"Upgrade {fix}", run="")
    for level, versions in (("block", refuse), ("warn", warn)):
        if versions:
            return _outdated(level, min(versions, key=_key), newer)
    if regions:
        fix = "delete{s} the zouj-ai-sdlc section with its two markers, and nothing else"
        return _left(regions, EDITED, fix, "repair")
    if edited:
        return _left(edited, EDITED, "move{s} the edited copy away", "repair")
    if dropped:
        return _left(dropped, "this engine no longer has", "delete{s} it, or rename{s} it to keep it", "")
    if invalid:
        one = invalid == 1
        entries = f"{'that entry' if one else 'those entries'} from the file by hand, or, if the folder is a link,"
        reason = (f"{invalid} {'entry' if one else 'entries'} of {lifecycle.STATE} {'isn' if one else 'aren'}'t "
                  f"{'one' if one else 'ones'} the engine writes, or in a linked folder, and the engine is {ours}")
        return Verdict("warn", reason, f"removes {entries} replaces the link with a real one",
                       f"Remove {entries} replace the link with a real one", run="")  # fmt: skip
    return Verdict("ok")


def _left(files, which, fix, run):
    """The warning for the files `upgrade` leaves as they are, naming the first. Once `fix` is done, `run` finishes it."""
    import re

    ours, version = _version.VERSION, max((v for _p, v in files), key=_key)
    names = sorted({path for path, _v in files})
    plain = [name for name in names if re.fullmatch(r"[A-Za-z0-9._/-]{1,200}", name)]  # an entry can hold any text
    many = len(names) > 1
    reason = (f"{len(names)} file{'s' if many else ''} {which} {'are' if many else 'is'} from {version} and the engine is "
              f"{ours}")  # fmt: skip
    if plain:
        reason += f": {plain[0]}" + (", …" if many else "")
    else:
        reason += " (their names hold unusual characters)" if many else " (its name holds unusual characters)"
    if _key(version) > _key(ours):
        engine = f"the zouj-ai-sdlc engine to {version}"
        return Verdict("warn", reason, f"upgrades {engine}", f"Upgrade {engine}", run="")
    they, you = fix.replace("{s}", "s"), fix.replace("{s}", "")
    then = (", then runs this in their own terminal", ", then in your own terminal, run this") if run else ("", "")
    return Verdict("warn", reason, they + then[0], you[0].upper() + you[1:] + then[1], run, binds=False)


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
