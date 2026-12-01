"""Pattern lists (defaults/<name> + .aiops/config/<name>): one reader and one matcher (0022 R-5).

The reader keeps hooks/lib.sh's rules (0020): the plugin's list is required; an absent project list is no rule; a list
that isn't a regular file, is over 1 MiB, can't be read, holds an extglob operator or a pattern with more than two `*`,
or whose path can't be resolved is unusable (G-FAIL-06), never "no patterns".

The matcher has bash `[[ x == $glob ]]` semantics: `*` and `?` cross `/`; `[...]` with `!`/`^` negation, ranges (code
point order), POSIX classes; `\\` escapes the next character; a `[` without its `]` is literal. A glob is split at its
stars into fixed-width segments matched leftmost-first, so a match never backtracks. Matching has a deadline: past it the
list counts as unusable, so a guard blocks rather than outlive its hook's timeout (which would let the call through).
"""

import os
import re
import stat
import time
import unicodedata

from . import errors

MAX_BYTES = 1048576
EXTGLOB = ("?(", "*(", "+(", "@(", "!(")
DEADLINE = 20.0  # seconds of matching per call; under the hook's 60 s timeout
PUNCT = "!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~"
POSIX = {
    "alpha": str.isalpha,
    "digit": lambda c: "0" <= c <= "9",
    "alnum": lambda c: c.isalpha() or "0" <= c <= "9",
    "upper": str.isupper,
    "lower": str.islower,
    "space": lambda c: c in " \t\n\r\f\v",
    "blank": lambda c: c in " \t",
    "punct": lambda c: c in PUNCT,
    "cntrl": lambda c: unicodedata.category(c) == "Cc",
    "print": lambda c: c.isprintable(),
    "graph": lambda c: c.isprintable() and c != " ",
    "xdigit": lambda c: c in "0123456789abcdefABCDEF",
    "word": lambda c: c.isalpha() or "0" <= c <= "9" or c == "_",
}


# ---- the matcher -------------------------------------------------------------------------------------------------


class _Class:
    """A bracket expression: chars, (lo, hi) ranges, POSIX class names; negated or not."""

    def __init__(self, negate, chars, ranges, classes):
        self.negate, self.chars, self.ranges, self.classes = negate, chars, ranges, classes

    def __call__(self, c):
        hit = (
            c in self.chars
            or any(lo <= c <= hi for lo, hi in self.ranges)
            or any(POSIX[n](c) for n in self.classes if n in POSIX)
        )
        return hit != self.negate

    def regex(self):
        """The class as a regex, or None when it needs a POSIX predicate."""
        if self.classes:
            return None
        body = "".join(re.escape(c) for c in sorted(self.chars))
        body += "".join(f"{re.escape(lo)}-{re.escape(hi)}" for lo, hi in self.ranges if lo <= hi)
        if not body:
            return "(?s:.)" if self.negate else "(?!)"
        return f"[{'^' if self.negate else ''}{body}]"


def _bracket(g, i):
    """Parse a bracket expression starting at g[i] == '['. (atom, next index), or None if it isn't one (bash then
    takes the `[` literally)."""
    j = i + 1
    negate = j < len(g) and g[j] in "!^"
    if negate:
        j += 1
    chars, ranges, classes = set(), [], []
    first = True
    while j < len(g):
        c = g[j]
        if c == "]" and not first:
            return _Class(negate, chars, ranges, classes), j + 1
        first = False
        if c == "[" and j + 1 < len(g) and g[j + 1] in ":=.":
            kind = g[j + 1]
            end = g.find(kind + "]", j + 2)
            if end != -1:
                name = g[j + 2 : end]
                if kind == ":":
                    classes.append(name)
                else:
                    chars.update(name)
                j = end + 2
                continue
        if c == "\\" and j + 1 < len(g):
            c = g[j + 1]
            j += 1
        lo = c
        j += 1
        if j + 1 < len(g) and g[j] == "-" and g[j + 1] != "]":
            hi = g[j + 1]
            j += 2
            if hi == "\\" and j < len(g):
                hi = g[j]
                j += 1
            ranges.append((lo, hi))
        else:
            chars.add(lo)
    return None


def _tokens(g):
    """The glob as atoms: ("lit", ch), ("any",), ("class", _Class), ("star",)."""
    out, i = [], 0
    while i < len(g):
        c = g[i]
        if c == "*":
            out.append(("star",))
            i += 1
        elif c == "?":
            out.append(("any",))
            i += 1
        elif c == "[":
            parsed = _bracket(g, i)
            if parsed:
                out.append(("class", parsed[0]))
                i = parsed[1]
            else:
                out.append(("lit", "["))
                i += 1
        elif c == "\\" and i + 1 < len(g):
            out.append(("lit", g[i + 1]))
            i += 2
        else:
            out.append(("lit", c))
            i += 1
    return out


class _Segment:
    """A run of fixed-width atoms between stars: a literal string, a regex, or a predicate list."""

    def __init__(self, atoms):
        self.width = len(atoms)
        self.literal = "".join(a[1] for a in atoms) if all(a[0] == "lit" for a in atoms) else None
        self.preds = None
        self.rx = None
        if self.literal is None:
            parts = []
            for a in atoms:
                if a[0] == "lit":
                    parts.append(re.escape(a[1]))
                elif a[0] == "any":
                    parts.append("(?s:.)")
                else:
                    r = a[1].regex()
                    if r is None:
                        parts = None
                        break
                    parts.append(r)
            if parts is not None:
                self.rx = re.compile("".join(parts))
            else:
                self.preds = [
                    (lambda c, ch=a[1]: c == ch) if a[0] == "lit" else (lambda c: True) if a[0] == "any" else a[1]
                    for a in atoms
                ]

    def at(self, s, pos):
        """Does the segment match s at pos?"""
        if pos + self.width > len(s):
            return False
        if self.literal is not None:
            return s.startswith(self.literal, pos)
        if self.rx is not None:
            return self.rx.match(s, pos) is not None
        return all(p(s[pos + k]) for k, p in enumerate(self.preds))

    def find(self, s, pos, end):
        """The leftmost start >= pos where the segment fits before end, or -1."""
        if self.literal is not None:
            return s.find(self.literal, pos, end)
        if self.rx is not None:
            m = self.rx.search(s, pos, end)
            return m.start() if m else -1
        for k in range(pos, end - self.width + 1):
            if self.at(s, k):
                return k
        return -1


class Glob:
    def __init__(self, g):
        self.text = g
        segs, cur, star = [], [], False
        for a in _tokens(g):
            if a[0] == "star":
                segs.append(cur)
                cur, star = [], True
            else:
                cur.append(a)
        segs.append(cur)
        self.star = star
        self.segs = [_Segment(s) for s in segs]
        # bash: a trailing `\\` is literal, except right after a star, where the glob matches nothing (`*\\`)
        lone = (len(g) - len(g.rstrip("\\"))) % 2 == 1  # an odd run of trailing backslashes ends in a lone one
        self.never = star and lone and segs[-1] == [("lit", "\\")]

    def match(self, s):
        if self.never:
            return False
        segs = self.segs
        if not self.star:
            return len(s) == segs[0].width and segs[0].at(s, 0)
        first, last, middle = segs[0], segs[-1], segs[1:-1]
        if len(s) < first.width + last.width or not first.at(s, 0):
            return False
        end = len(s) - last.width
        if not last.at(s, end):
            return False
        pos = first.width
        for seg in middle:  # leftmost-first is exact for fixed-width segments between stars
            if seg.width == 0:
                continue
            k = seg.find(s, pos, end)
            if k < 0:
                return False
            pos = k + seg.width
        return True


def compile_glob(g):
    return Glob(g)


# ---- the reader ------------------------------------------------------------------------------------------------


def _absent(path):
    """True only for a genuinely absent optional list (hooks/lib.sh list_absent): not a link (a dangling one
    included), and its nearest existing ancestor is a searchable directory."""
    if os.path.lexists(path):
        return False
    d = path
    while d != "/":
        d = os.path.dirname(d) or "/"
        if os.path.exists(d) or os.path.islink(d):
            return os.path.isdir(d) and os.access(d, os.X_OK)
    return False


def _split(line):
    """`read -r glob rest` with the default IFS: fields on spaces and tabs only."""
    line = line.strip(" \t")
    for k, c in enumerate(line):
        if c in " \t":
            return line[:k], line[k:].strip(" \t")
    return line, ""


def read_list(path, name, required=False):
    """[(glob, reason, Glob)] from one list file; None for an absent optional list; ListUnusable otherwise."""
    if not os.path.exists(path):
        if not required and _absent(path):
            return None
        raise errors.ListUnusable(name, f"'{path}' is missing, a broken link, or under a path that isn't a directory")
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):  # a FIFO, device or directory is never opened (0020 S9)
            raise errors.ListUnusable(name, f"'{path}' isn't a regular file")
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):  # swapped since the stat
                raise errors.ListUnusable(name, f"'{path}' isn't a regular file")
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
        raise errors.ListUnusable(name, f"'{path}' can't be read ({e.strerror})") from None
    if size > MAX_BYTES:
        raise errors.ListUnusable(name, f"'{path}' is over 1 MiB")
    text = b"".join(chunks).replace(b"\0", b"").decode("utf-8", "surrogateescape").rstrip("\n")
    if any(op in text for op in EXTGLOB):
        raise errors.ListUnusable(name, f"'{path}' holds an extglob operator")
    out = []
    for line in text.split("\n"):
        glob, reason = _split(line)
        if not glob or glob.startswith("#"):
            continue
        if glob.count("*") > 2:
            raise errors.ListUnusable(name, f"'{path}' has a pattern with more than two '*'")
        out.append((glob, reason, Glob(glob)))
    return out


class ListSet:
    """The lists of one call: each read at most once, matched against a shared deadline."""

    def __init__(self, plugin_root, project_root, deadline=DEADLINE):
        self.plugin_root, self.project_root = plugin_root, project_root
        self._cache = {}
        self._stop = time.monotonic() + deadline

    def entries(self, name):
        if name not in self._cache:
            shipped = read_list(os.path.join(self.plugin_root, "defaults", name), name, required=True)
            project = read_list(os.path.join(self.project_root, ".aiops", "config", name), name)
            self._cache[name] = (shipped or []) + (project or [])
        return self._cache[name]

    def match(self, name, rel):
        """(glob, reason) of the first matching line, plugin list first, else None."""
        for k, (glob, reason, g) in enumerate(self.entries(name)):
            if k & 1023 == 0 and time.monotonic() > self._stop:
                raise errors.ListUnusable(name, "matching it took too long to finish before the hook's timeout")
            if g.match(rel):
                return glob, reason
        return None
