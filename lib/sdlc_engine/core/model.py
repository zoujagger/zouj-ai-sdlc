"""The port's types: ToolCall in, Decision out (0022 R-1).

Plain immutable classes rather than dataclasses: `dataclasses` imports `inspect`, about 10 ms on every hook start
(0022 S10).
"""


class _Frozen:
    __slots__ = ()

    def __setattr__(self, name, value):
        raise AttributeError(f"{type(self).__name__} is immutable")

    def _set(self, **fields):
        for k, v in fields.items():
            object.__setattr__(self, k, v)

    def __eq__(self, other):
        return type(other) is type(self) and all(getattr(self, k) == getattr(other, k) for k in self.__slots__)

    def __hash__(self):
        return hash(tuple(getattr(self, k) for k in self.__slots__))

    def __repr__(self):
        return f"{type(self).__name__}({', '.join(f'{k}={getattr(self, k)!r}' for k in self.__slots__)})"


class PathArg(_Frozen):
    """A path-like argument and its role: `target` (a file read or written), `search-root` (a directory searched) or
    `glob` (a pattern whose tail need not exist). `raw` is the value as the harness sent it (`~someone` before the
    adapter's `~` → home rewrite; 0022 S12); it defaults to `value`."""

    __slots__ = ("value", "role", "raw")

    def __init__(self, value, role, raw=None):
        self._set(value=value, role=role, raw=value if raw is None else raw)


class ToolCall(_Frozen):
    """A tool call, normalized by an adapter. `action`: read | search | write | shell (a shell command in `content`)
    | mcp (an MCP tool, its arguments in `content`) | other (any other tool). `tool` names the tool, for a message
    only (0023 R-5). `scan_root` is the secret-read scan's root for a shell command, where it differs from
    `project_root` (0023 S19); it defaults to it. `engine_roots` is a tuple of `(kind, path)` pairs, `kind` one of
    engine | interpreter | recorded: the directories G-TOOL-01 protects beside `plugin_root`, computed by the adapter
    (`engine_roots.roots`, never under core/) and resolved again by the rule (0052 S3, spec contract 1)."""

    __slots__ = ("action", "paths", "content", "cwd", "project_root", "plugin_root", "home", "path_dirs", "hook", "tool",
                 "scan_root", "engine_roots")  # fmt: skip

    def __init__(self, action, paths, content, cwd, project_root, plugin_root, home, path_dirs, hook, tool="",
                 scan_root=None, engine_roots=()):  # fmt: skip
        self._set(
            action=action, paths=tuple(paths), content=content, cwd=cwd, project_root=project_root,
            plugin_root=plugin_root, home=home, path_dirs=tuple(path_dirs), hook=hook, tool=tool,
            scan_root=project_root if scan_root is None else scan_root,
            engine_roots=tuple(tuple(r) for r in engine_roots),
        )  # fmt: skip


class Decision(_Frozen):
    __slots__ = ("allowed", "rule_id", "hook", "reason", "procedure", "notes")

    def __init__(self, allowed, rule_id=None, hook="", reason="", procedure="", notes=()):
        # notes: lines shown before the block (a path's "can't resolve" reason)
        self._set(allowed=allowed, rule_id=rule_id, hook=hook, reason=reason, procedure=procedure, notes=tuple(notes))

    @classmethod
    def block(cls, rule_id, hook, reason, procedure, notes=()):
        return cls(False, rule_id, hook, reason, procedure, notes)

    def message(self):
        """The block as the bash guards printed it: notes, `BLOCKED [id] by hook: reason`, `Procedure: …`."""
        if self.allowed:
            return ""
        lines = list(self.notes)
        lines.append(f"BLOCKED [{self.rule_id}] by {self.hook}: {self.reason}")
        lines.append(f"Procedure: {self.procedure} (details: `sdlc why {self.rule_id}`)")
        return "\n".join(lines) + "\n"


ALLOW = Decision(True)


def short(text):
    """At most the first 200 bytes of `text` and then "…", cut at the start of a UTF-8 character (the shell
    guards' short_path, 0020 S30)."""
    raw = text.encode("utf-8", "surrogateescape")
    if len(raw) <= 200:
        return text
    n = 200
    while n > 197 and 128 <= raw[n] < 192:  # a continuation byte: back off to the character's start
        n -= 1
    return raw[:n].decode("utf-8", "surrogateescape") + "…"
