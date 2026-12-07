"""0025 R-6: the oracle for `shell._prescan`. This is 0.4.0's `_prescan` (lib/sdlc_engine/shell.py), copied verbatim
as `old_prescan`; the linear pass must give exactly its output. It must not change."""

from sdlc_engine.shell import _heredoc_marks


def old_prescan(cmd, comments=True):
    r"""cmd as bash reads it, in one left-to-right pass: comments dropped (an unquoted `#` at the start of a word),
    unquoted backslash-newline continuations joined, and heredoc bodies removed up to their delimiter line (in an
    unquoted heredoc body a continuation is joined before the delimiter is compared; a quoted one is never joined).
    Quotes ('…', "…", $'…') are tracked across lines, so an apostrophe in a comment or a heredoc body changes
    nothing (0005 review: R1, R2 and the comment-quote residual). `#` right after `)` is no comment: in `$(…)#`,
    `$((…))#`, `<(…)#` and `a=(…)#` it continues the word (review round 6). comments=False keeps every `#` as an
    ordinary word character, as main read it: the second reading tokenize() judges whenever this one dropped a
    comment, so a real separator that a misread comment hid still splits (review round 7)."""
    lines, out, logical, quote, i = cmd.split("\n"), [], "", None, 0
    while i < len(lines):
        line, buf, j, cont = lines[i], [], 0, False
        i += 1
        while j < len(line):
            c = line[j]
            if quote == "'":
                buf.append(c)
                quote = None if c == "'" else quote
                j += 1
                continue
            if quote == "$'":
                if c == "\\" and j + 1 < len(line):
                    buf.append(line[j : j + 2])
                    j += 2
                    continue
                buf.append(c)
                quote = None if c == "'" else quote
                j += 1
                continue
            if c == "\\":
                if j + 1 < len(line):
                    buf.append(line[j : j + 2])
                    j += 2
                    continue
                cont = True  # backslash-newline (unquoted or in "…"): join
                break
            if quote == '"':
                buf.append(c)
                quote = None if c == '"' else quote
                j += 1
                continue
            prev = buf[-1][-1] if buf else logical[-1:]  # not a join per character: quadratic (0023 S16)
            if comments and c == "#" and prev in ("", " ", "\t", ";", "&", "|", "("):
                if comments:
                    break  # a comment, to the end of the line
            if line.startswith("$'", j):
                quote = "$'"
                buf.append("$'")
                j += 2
                continue
            if c in "'\"":
                quote = c
            buf.append(c)
            j += 1
        logical += "".join(buf)
        if cont:
            continue
        if quote is not None:  # a quoted word spans the newline
            logical += "\n"
            continue
        marks = _heredoc_marks(logical, comments)
        for start, end, _delim, _quoted in reversed(marks):
            logical = logical[:start] + " " + logical[end:]
        out.append(logical)
        logical = ""
        for _start, _end, delim, quoted in marks:  # skip each body, through its delimiter line
            j, found = i, False
            while j < len(lines):
                body = lines[j]
                j += 1
                while not quoted and body.endswith("\\") and not body.endswith("\\\\") and j < len(lines):
                    body = body[:-1] + lines[j]
                    j += 1
                if body.strip() == delim:
                    found = True
                    break
            i = j if found else i  # no delimiter line: read the rest (fail closed)
    if logical:
        out.append(logical)
    return "\n".join(out)
