"""The version compatibility check, G-VER-01 (0059, ADR 0010 Contract 2): whether the launcher that started this engine
comes from a version that works with it, and the words the human reads when it doesn't.

It decides on versions only, never on a tool call, so it isn't in core/. The adapters ask `launcher()` once per event.
Everything that can't be compared blocks, an error raised here included. Equal versions cost one string comparison.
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
REVIEW = ", then review the hooks in /hooks"  # Codex skips a changed hook until the human has reviewed it


class Verdict:
    """level: ok | warn | block. `reason` is a clause with both versions; `they` and `you` lead to `command`, worded for
    a block the agent relays and for a line the human reads."""

    __slots__ = ("level", "reason", "they", "you", "repair")

    def __init__(self, level, reason="", they="", you="", repair=True):
        self.level, self.reason, self.they, self.you, self.repair = level, reason, they, you, repair

    @property
    def command(self):
        """This engine's own `repair`, or "" when repairing can't help. Worded only when a message is shown."""
        if not self.repair or self.level == "ok":
            return ""
        try:
            from . import engine_record

            return engine_record.engine_command("repair")
        except Exception:  # noqa: BLE001 - the verdict stands even when its command can't be worded
            return "sdlc repair"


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
        return Verdict("block", "the engine can't read its own version", f"they {fix}", fix.capitalize(), repair=False)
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
    import stat

    from .machine import project_root

    path = os.path.join(str(project_root(start)) if harness == "codex" else start, FILES[harness])
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    except OSError:
        return False
    with open(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_LAUNCHER:
            return False
        data = f.read(MAX_LAUNCHER + 1)
    import hashlib

    return hashlib.sha256(data).hexdigest() == RELEASED[harness]


def blocked(verdict, hook):
    """The Decision of a guarded call."""
    from .core.model import Decision

    run = f":\n  {verdict.command}\nThe agent can't do it." if verdict.command else "."
    return Decision.block(RULE, hook, f"{verdict.reason}, so the call is blocked.", f"tell the human; {verdict.they}{run}")


def warning(verdict):
    """One line, which the OpenCode plugin relays by its first words."""
    tail = f": {verdict.command}" if verdict.command else "."
    blocks = ", so every guarded call is blocked" if verdict.level == "block" else ""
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
