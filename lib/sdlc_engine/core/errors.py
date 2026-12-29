"""Failures a rule raises instead of deciding; the port turns each into today's fail-closed block (0022 R-4, R-5)."""


class GuardError(Exception):
    pass


class ListUnusable(GuardError):
    """A pattern list that can't be used (G-FAIL-06): unreadable, not a regular file, over 1 MiB, an extglob operator,
    more than two `*` in a pattern, an unresolvable path, or the plugin's own list missing."""

    def __init__(self, name, detail=""):
        super().__init__(f"the pattern list '{name}' can't be used" + (f": {detail}" if detail else ""))
        self.name = name
        self.detail = detail


class EngineRecordUnusable(GuardError):
    """The user-level engines record can't be read (G-FAIL-05, ADR 0011): `path` is the record, `reason` one of 0052
    spec contract 5's reasons (it names no absolute path)."""

    def __init__(self, path, reason):
        super().__init__(f"the engines record can't be read ({reason})")
        self.path = path
        self.reason = reason


class EngineInProject(GuardError):
    """The engine or its interpreter lies inside the session's project, where the agent can change it (G-FAIL-07, 0053
    contract 7): `what` is "engine" or "interpreter", `path` it and `root` the project, both resolved; `home` is
    shown as `~`. The message names no path."""

    def __init__(self, what, path, root, home=""):
        super().__init__(f"the {what} these guards run is inside this project")
        self.what = what
        self.path = path
        self.root = root
        self.home = home


class PathUnresolvable(GuardError):
    """A path that can't be resolved (G-FAIL-05). `path` is the input named in the reason line, `shown` the path the
    block names (they differ when the lexical form is the one that failed)."""

    def __init__(self, path, reason, shown=None):
        super().__init__(reason)
        self.path = path
        self.reason = reason
        self.shown = path if shown is None else shown


class ScanBounded(GuardError):
    """The secret-read scan stopped at a limit (G-FAIL-03, 0023 R-8): `word` is the glob or path it was expanding or
    listing, `limit` the one it reached ("1,024 directory entries" per glob, or "5 s" per call)."""

    def __init__(self, word, limit):
        super().__init__(f"the secret-read scan stopped at '{word}' after {limit}")
        self.word = word
        self.limit = limit
