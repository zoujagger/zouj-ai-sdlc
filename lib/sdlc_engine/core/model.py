"""The port's types: ToolCall in, Decision out (0022 R-1)."""

from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class PathArg:
    """A path-like argument and its role: `target` (a file read or written), `search-root` (a directory searched) or
    `glob` (a pattern whose tail need not exist)."""

    value: str
    role: str


@dataclass(frozen=True)
class ToolCall:
    """A tool call, normalized by an adapter. `action`: read | search | write."""

    action: str
    paths: Tuple[PathArg, ...]
    content: str
    cwd: str
    project_root: str
    plugin_root: str
    home: str
    path_dirs: Tuple[str, ...]
    hook: str


@dataclass(frozen=True)
class Decision:
    allowed: bool
    rule_id: Optional[str] = None
    hook: str = ""
    reason: str = ""
    procedure: str = ""
    notes: Tuple[str, ...] = ()  # lines shown before the block (a path's "can't resolve" reason)

    @classmethod
    def block(cls, rule_id, hook, reason, procedure, notes=()):
        return cls(False, rule_id, hook, reason, procedure, tuple(notes))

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
    """At most the first 200 bytes of `text` and then "…", cut at the start of a UTF-8 character (hooks/lib.sh
    short_path, 0020 S30)."""
    raw = text.encode("utf-8", "surrogateescape")
    if len(raw) <= 200:
        return text
    n = 200
    while n > 197 and 128 <= raw[n] < 192:  # a continuation byte: back off to the character's start
        n -= 1
    return raw[:n].decode("utf-8", "surrogateescape") + "…"
