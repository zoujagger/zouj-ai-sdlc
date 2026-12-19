"""Codex's `apply_patch` format, read strictly (0039 R-4), so the Codex adapter can judge every path a patch writes,
moves or deletes. Stdlib only, no file system access: the adapter reads the current text of a file it updates.

    *** Begin Patch
    *** Add File: <path>          then lines `+text`
    *** Delete File: <path>
    *** Update File: <path>
    *** Move to: <path>           optional, right after Update
    @@ [context line]             a hunk; the first hunk of an Update may omit it
     context / -removed / +added  (an empty line is an empty context line)
    *** End of File               optional, closes a hunk that ends the file
    *** End Patch

A hunk applies as Codex's patch tool seeks it: its old lines matched exactly from the cursor, else ignoring trailing
whitespace, else ignoring surrounding whitespace. Anything else is a PatchError: G-FAIL-02 (malformed, or a hunk that
doesn't apply) or G-FAIL-03 (over a bound).
"""

MAX_PATCH = 1 << 20  # bytes of patch text
MAX_PATH = 4096  # bytes per path: as the guards, no path of 4,096 bytes or more

BEGIN, END = "*** Begin Patch", "*** End Patch"
ADD, DELETE, UPDATE, MOVE = "*** Add File: ", "*** Delete File: ", "*** Update File: ", "*** Move to: "
EOF_MARK = "*** End of File"


class PatchError(ValueError):
    def __init__(self, rule, reason):
        super().__init__(reason)
        self.rule = rule
        self.reason = reason


class Hunk:
    def __init__(self, context):
        self.context = context  # the text after `@@ `, or None
        self.old = []
        self.new = []
        self.end_of_file = False


class Op:
    def __init__(self, kind, path):
        self.kind = kind  # add | delete | update
        self.path = path
        self.move_to = None
        self.content = ""  # add
        self.hunks = []  # update


def _malformed(reason):
    return PatchError("G-FAIL-02", reason)


def _path(line, prefix):
    path = line[len(prefix):].strip()
    if not path:
        raise _malformed(f"empty path in '{line.strip()}'")
    if len(path.encode("utf-8", "surrogateescape")) >= MAX_PATH:
        raise PatchError("G-FAIL-03", f"a patch path of 4,096 bytes or more ({path[:60]}…)")
    return path


def parse(text):
    """[Op] of a Codex patch, or a PatchError."""
    if len(text.encode("utf-8", "surrogateescape")) > MAX_PATCH:
        raise PatchError("G-FAIL-03", "a patch over 1 MiB")
    lines = text.replace("\r\n", "\n").split("\n")
    while lines and lines[-1] == "":
        lines.pop()
    while lines and lines[0].strip() == "":
        lines.pop(0)
    if not lines or lines[0].strip() != BEGIN:
        raise _malformed(f"the patch doesn't start with '{BEGIN}'")
    try:
        end = next(i for i, ln in enumerate(lines) if ln.strip() == END)
    except StopIteration:
        raise _malformed(f"the patch doesn't end with '{END}'") from None
    if end != len(lines) - 1:
        raise _malformed(f"text after {END}")
    ops, seen, i, body = [], set(), 0, lines[1:end]
    while i < len(body):
        line = body[i]
        if line.startswith(ADD):
            op = Op("add", _path(line, ADD))
            i += 1
            out = []
            while i < len(body) and body[i].startswith("+"):
                out.append(body[i][1:])
                i += 1
            op.content = "".join(ln + "\n" for ln in out)
        elif line.startswith(DELETE):
            op = Op("delete", _path(line, DELETE))
            i += 1
        elif line.startswith(UPDATE):
            op = Op("update", _path(line, UPDATE))
            i += 1
            if i < len(body) and body[i].startswith(MOVE):
                op.move_to = _path(body[i], MOVE)
                i += 1
            i = _hunks(body, i, op)
        else:
            raise _malformed(f"unknown patch line '{line[:80]}'")
        for path in (op.path, op.move_to):
            if path is None:
                continue
            if path in seen:
                raise _malformed(f"the patch names '{path}' more than once")
            seen.add(path)
        ops.append(op)
    if not ops:
        raise _malformed("the patch holds no file operation")
    return ops


def _hunks(body, i, op):
    hunk = None
    while i < len(body):
        line = body[i]
        if line.startswith("*** ") and line != EOF_MARK:
            break
        if line == EOF_MARK:
            if hunk is None:
                raise _malformed(f"'{EOF_MARK}' outside a hunk of '{op.path}'")
            hunk.end_of_file = True
            hunk = None
        elif line.startswith("@@"):
            rest = line[2:].strip()
            hunk = Hunk(rest or None)
            op.hunks.append(hunk)
        elif line[:1] in (" ", "-", "+") or line == "":
            if hunk is None:
                if op.hunks:
                    raise _malformed(f"a hunk line after '{EOF_MARK}' in '{op.path}'")
                hunk = Hunk(None)  # the first hunk may omit its @@ line
                op.hunks.append(hunk)
            mark, text = (line[:1], line[1:]) if line else (" ", "")
            if mark in (" ", "-"):
                hunk.old.append(text)
            if mark in (" ", "+"):
                hunk.new.append(text)
        else:
            raise _malformed(f"bad hunk line '{line[:80]}' in '{op.path}'")
        i += 1
    if not op.hunks:
        raise _malformed(f"no hunk in the update of '{op.path}'")
    if any(not h.old and not h.new for h in op.hunks):
        raise _malformed(f"an empty hunk in the update of '{op.path}'")
    return i


_LEVELS = (lambda s: s, lambda s: s.rstrip(), lambda s: s.strip())


def _seek(lines, pattern, start, end_of_file=False):
    """The index where `pattern` (lines) matches `lines` at or after start, at the first matching level, else None.
    A hunk marked end-of-file is tried at the end first."""
    if not pattern:
        return len(lines)
    for norm in _LEVELS:
        want = [norm(p) for p in pattern]
        if end_of_file:
            at = len(lines) - len(pattern)
            if at >= start and [norm(x) for x in lines[at:]] == want:
                return at
        for at in range(start, len(lines) - len(pattern) + 1):
            if [norm(x) for x in lines[at:at + len(pattern)]] == want:
                return at
    return None


def apply_hunks(old, hunks, path):
    """The file's new text: `old` with the hunks applied in order, each after the cursor, or a PatchError."""
    lines = old.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    cursor = 0
    for hunk in hunks:
        if hunk.context is not None:
            at = _seek(lines, [hunk.context], cursor)
            if at is None:
                raise _malformed(f"the hunk context '{hunk.context[:80]}' isn't in '{path}'")
            cursor = at + 1
        at = _seek(lines, hunk.old, cursor, hunk.end_of_file)
        if at is None:
            raise _malformed(f"a hunk of the update of '{path}' doesn't match the file")
        lines[at:at + len(hunk.old)] = hunk.new
        cursor = at + len(hunk.new)
    return "".join(ln + "\n" for ln in lines)
