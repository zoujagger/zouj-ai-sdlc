"""Static shell parsing shared by the gate guard (guards.py) and the always-on secret scan (secret_scan.py).
Stdlib only and free of engine state, so a hook can import it without loading the engine."""

import bisect
import re
import shlex

# the delimiter is a bash word: any run of non-metacharacters, quotes and escapes included (0005 review round 6)
HEREDOC_MARK_RE = re.compile(r"""(?<!<)<<(-?)(?!<)[ \t]*((?:[^\s;&|()<>'"\\]|\\.|'[^']*'|"(?:[^"\\]|\\.)*")+)""")
RESET = "\x00reset"  # tokenize(): a second reading of the command starts here, from the session's cwd
SEPARATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;", "{", "}", "!", "\n"}
RESERVED = {"if", "then", "else", "elif", "do", "while", "until", "time", "!", "{"}  # what `!`/`{` may follow


def _delimiter(raw):
    """(delimiter, quoted) of a heredoc word: quote removal as bash does it; any quoting makes the body literal."""
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == "\\" and i + 1 < len(raw):
            out.append(raw[i + 1])
            i += 2
        elif c in "'\"":
            j = raw.index(c, i + 1)
            out.append(raw[i + 1 : j])
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), any(q in raw for q in "'\"\\")


def _command_position(words):
    """True when the next word starts a command: only reserved words so far (and `time`'s own options), or right
    after `name()` / `coproc NAME` / `function f`."""
    k = 0
    while k < len(words):
        if words[k] in RESERVED or (words[k] in ("-p", "--") and k and words[k - 1] in ("time", "-p")):
            k += 1
        else:
            break
    return k == len(words) or words[-1].endswith("()") or (len(words) <= 2 and words[0] in ("coproc", "function"))


ESCAPED = {"\x01": r"\(", "\x02": r"\)", "\x03": r"\;"}  # `find \( … \) -exec … \;`: literal words


def _arith_end(line, i, pair="()"):
    """Index just past the `))` (or `]`) closing an arithmetic expression whose `((` (or `[`) starts at i."""
    depth = 0
    for j in range(i, len(line)):
        depth += {pair[0]: 1, pair[1]: -1}.get(line[j], 0)
        if depth == 0:
            return j + 1
    return len(line)


def _heredoc_marks(line, comments=True):
    """[(start, end, delimiter, quoted)] of `<<WORD` markers that are real: outside quotes ('…', "…", $'…'), comments and
    arithmetic ($((…)), ((…)), $[…], where `<<` is a shift). Substitutions nested in "…" ("$(…)", "${…}", "`…`")
    are followed, so a quote inside them doesn't end the outer one (0005 review round 6)."""
    marks, i, stack = [], 0, []  # stack: the open contexts, innermost last: ' " $' $( ${ ` (
    while i < len(line):
        c, top = line[i], (stack[-1] if stack else None)
        if top in ("'", "$'"):
            if c == "\\" and top == "$'":
                i += 2
                continue
            if c == "'":
                stack.pop()
            i += 1
            continue
        if c == "\\":
            i += 2
            continue
        if top == '"' and c == '"':
            stack.pop()
            i += 1
            continue
        if (
            line.startswith("$((", i)
            or line.startswith("$[", i)
            or (top != '"' and line.startswith("((", i) and (i == 0 or line[i - 1] in " \t;&|("))
        ):
            i = _arith_end(line, i + 1 if c == "$" else i, "[]" if line.startswith("$[", i) else "()")
            continue
        if line.startswith("$(", i) or line.startswith("${", i):
            stack.append(line[i : i + 2])
            i += 2
            continue
        if c == "`":
            if top == "`":
                stack.pop()
            else:
                stack.append("`")
            i += 1
            continue
        if top == '"':
            i += 1
            continue
        if top == "${" and c == "}" or top in ("$(", "(") and c == ")":
            stack.pop()
        elif c == "(" and top in ("$(", "("):
            stack.append("(")
        elif line.startswith("$'", i):
            stack.append("$'")
            i += 2
            continue
        elif c in "'\"":
            stack.append(c)
        elif comments and c == "#" and (i == 0 or line[i - 1] in " \t;&|(") and top in (None, "$(", "(", "`"):
            break  # the rest of the line is a comment
        elif top in (None, "$(", "(", "`") and (m := HEREDOC_MARK_RE.match(line, i)):
            delim, quoted = _delimiter(m.group(2))
            marks.append((m.start(), m.end(), delim, quoted))
            i = m.end()
            continue
        i += 1
    return marks


def strip_heredocs(cmd):
    """Drop heredoc bodies but keep the rest of each marker line, so `cat <<EOF > file` still shows its redirect.
    Only markers outside quotes and comments count: `echo '<<EOF'` must not hide the lines after it."""
    lines, out, i = cmd.split("\n"), [], 0
    while i < len(lines):
        line, marks = lines[i], _heredoc_marks(lines[i])
        for start, end, _d, _q in reversed(marks):
            line = line[:start] + " " + line[end:]
        out.append(line)
        i += 1
        for _start, _end, delim, _q in marks:
            j = i
            while j < len(lines) and lines[j].strip() != delim:
                j += 1
            i = j + 1 if j < len(lines) else i  # no delimiter line: read the rest as commands (fail closed)
    return "\n".join(out)


ESCAPE_MARK = {"(": "\x01", ")": "\x02", ";": "\x03"}
# 0026 S43 (R18-1): an operator character in quotes or after a backslash is a word to bash; shlex drops the quotes, so
# `'>'` would come back as the operator `>` and hide the real redirect after it. It is marked before shlex and
# restored after: alone (a word made only of operator characters) as `\` plus the character, so it never equals an
# operator token (`\;` as find's `-exec` end, as today); in any other word as the character, its text unchanged
QUOTED_OP = {c: chr(0xE000 + i) for i, c in enumerate("<>&|;()")}
QUOTED_OP_TEXT = {m: c for c, m in QUOTED_OP.items()}
OPERATOR_CHARS = set("<>&|;()") | set(QUOTED_OP_TEXT)
# the `case` keywords as bash sees them: unquoted, unescaped, whole words. shlex removes quotes, so `\case` or
# `"case"` (an ordinary command in bash) must not start a case (0005 review round 7)
KEYWORD_MARK = {"case": "\x04", "esac": "\x05", "in": "\x06"}
KEYWORD = {v: k for k, v in KEYWORD_MARK.items()}
KEYWORD_RE = re.compile(r"(case|esac|in)(?=[\s;&|()]|$)")


class _Bodies:
    r"""Where each heredoc body ends, found in O(log n) per marker instead of a rescan of the remaining lines (0025
    R-3). A quoted body compares each line's stripped text. An unquoted one compares continuation-joined chains: the
    old loop joined while the joined text `endswith('\\') and not endswith('\\\\')`, and that depends on the last line
    joined alone (a lone `\` follows a character that isn't one), so chains are cut once from line 0. A start inside a
    chain is checked by its offset in the chain's joined text. Built lazily, once per `_prescan` call."""

    def __init__(self, lines):
        self.lines, self._quoted, self._chains = lines, None, None

    def _index_quoted(self):
        if self._quoted is None:
            self._quoted = {}
            for k, line in enumerate(self.lines):
                self._quoted.setdefault(line.strip(), []).append(k)
        return self._quoted

    def _index_chains(self):
        if self._chains is None:
            n, lines = len(self.lines), self.lines
            last = [0] * n  # last[k]: the index of the last line of the chain holding k
            for k in range(n - 1, -1, -1):
                joins = lines[k].endswith("\\") and not lines[k].endswith("\\\\") and k + 1 < n
                last[k] = last[k + 1] if joins else k
            first, keys, c = [0] * n, {}, 0  # first[k]: the first line of the chain holding k, cut from line 0
            while c < n:
                first[c : last[c] + 1] = [c] * (last[c] + 1 - c)
                keys.setdefault(self._joined(c, last[c]).strip(), []).append(c)
                c = last[c] + 1
            self.last, self.first, self._chains, self._detail = last, first, keys, {}
        return self._chains

    def _joined(self, a, b):
        return "".join(line[:-1] for line in self.lines[a:b]) + self.lines[b]

    def _first_chain_matches(self, s, delim):
        """Whether the chain from `s` (inside a longer chain) is the delimiter, in O(len(delim) + log n): its joined
        text is a suffix of the whole chain's."""
        if delim != delim.strip():
            return False
        c = self.first[s]
        if c not in self._detail:
            pieces = [line[:-1] for line in self.lines[c : self.last[c]]] + [self.lines[self.last[c]]]
            offs, o = [], 0
            for p in pieces:
                offs.append(o)
                o += len(p)
            text = "".join(pieces)
            rstripped = text.rstrip()
            nonws = [k for k, ch in enumerate(rstripped) if not ch.isspace()]
            self._detail[c] = (offs, rstripped, nonws)
        offs, rstripped, nonws = self._detail[c]
        off = offs[s - c]
        if delim == "":
            return off >= (nonws[-1] + 1 if nonws else 0)
        cut = len(rstripped) - len(delim)
        if cut < off or not rstripped.endswith(delim):
            return False
        k = bisect.bisect_left(nonws, cut)  # the last non-space before the delimiter must come before `off`
        return k == 0 or nonws[k - 1] < off

    def end(self, start, delim, quoted):
        """The index after the delimiter line or chain at or after `start`, else None (read on: fail closed)."""
        n = len(self.lines)
        if start >= n:
            return None
        if quoted:
            hits = self._index_quoted().get(delim, ())
            k = bisect.bisect_left(hits, start)
            return hits[k] + 1 if k < len(hits) else None
        keys = self._index_chains()
        if self.first[start] != start:  # mid-chain: its own first chain, then the canonical ones
            if self._first_chain_matches(start, delim):
                return self.last[start] + 1
            start = self.last[start] + 1
        hits = keys.get(delim, ())
        k = bisect.bisect_left(hits, start)
        return self.last[hits[k]] + 1 if k < len(hits) else None


def _prescan(cmd, comments=True):
    r"""cmd as bash reads it, in one left-to-right pass: comments dropped (an unquoted `#` at the start of a word),
    unquoted backslash-newline continuations joined, and heredoc bodies removed up to their delimiter line (in an
    unquoted heredoc body a continuation is joined before the delimiter is compared; a quoted one is never joined).
    Quotes ('…', "…", $'…') are tracked across lines, so an apostrophe in a comment or a heredoc body changes
    nothing (0005 review: R1, R2 and the comment-quote residual). `#` right after `)` is no comment: in `$(…)#`,
    `$((…))#`, `<(…)#` and `a=(…)#` it continues the word (review round 6). comments=False keeps every `#` as an
    ordinary word character, as main read it: the second reading tokenize() judges whenever this one dropped a
    comment, so a real separator that a misread comment hid still splits (review round 7)."""
    lines, out, logical, quote, i = cmd.split("\n"), [], "", None, 0
    bodies = None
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
        if marks:  # each marker becomes one space, the line rebuilt once (0025 S9: not once per marker)
            pieces, prev = [], 0
            for start, end, _delim, _quoted in marks:
                pieces += (logical[prev:start], " ")
                prev = end
            logical = "".join(pieces) + logical[prev:]
        out.append(logical)
        logical = ""
        for _start, _end, delim, quoted in marks:  # skip each body, through its delimiter line (0025 R-3: indexed)
            if bodies is None:
                bodies = _Bodies(lines)
            i = bodies.end(i, delim, quoted) or i  # no delimiter line: read the rest (fail closed)
    if logical:
        out.append(logical)
    return "\n".join(out)


def _ansi_c(body):
    """The text of a $'…' body: the escapes bash decodes, the rest literal."""
    simple = {
        "n": "\n",
        "t": "\t",
        "r": "\r",
        "a": "\a",
        "b": "\b",
        "e": "\x1b",
        "E": "\x1b",
        "f": "\f",
        "v": "\v",
        "\\": "\\",
        "'": "'",
        '"': '"',
        "?": "?",
    }
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            m = re.match(r"x([0-9a-fA-F]{1,2})|([0-7]{1,3})|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})", body[i + 1 :])
            if n in simple:
                out.append(simple[n])
                i += 2
                continue
            if m:
                cp = int(next(g for g in m.groups() if g), 8 if m.group(2) else 16)
                out.append(chr(cp) if cp <= 0x10FFFF else body[i : i + 1 + m.end()])  # invalid: kept literal
                i += 1 + m.end()
                continue
            out.append(n)
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def _mark_escapes(cmd):
    r"""cmd with each unquoted, unescaped `\(`, `\)` or `\;` replaced by its mark. A backslash escapes exactly one
    character, so `\\;` is a literal backslash and a real separator (0005 review round 4); quotes are honoured."""
    out, i, quote, code = [], 0, None, []  # code: the `$(`/backtick nesting inside double quotes (its text is code)
    while i < len(cmd):
        c = cmd[i]
        if quote == "'":
            out.append(QUOTED_OP.get(c, c))
            quote = None if c == "'" else quote
            i += 1
            continue
        if quote == '"' and code:  # inside "$(…)" or "`…`": copied as it is, its operators stay operators
            if c == "\\" and i + 1 < len(cmd):
                out.append(cmd[i : i + 2])
                i += 2
                continue
            if code[-1] == "`" and c == "`" or code[-1] == ")" and c == ")":
                code.pop()
            elif cmd.startswith("$(", i):
                code.append(")")
                out.append("$")
                i += 1
                c = "("
            elif c == "(" and code[-1] == ")":
                code.append(")")
            elif c == "`" and code[-1] != "`":
                code.append("`")
            out.append(c)
            i += 1
            continue
        if quote == '"' and (cmd.startswith("$(", i) or c == "`"):
            code.append(")" if c == "$" else "`")
            out.append(cmd[i : i + 2] if c == "$" else c)
            i += 2 if c == "$" else 1
            continue
        if quote is None and cmd.startswith("$'", i):  # $'…': backslash escapes inside; re-quote it plainly for shlex
            j, body = i + 2, []
            while j < len(cmd) and cmd[j] != "'":
                body.append(cmd[j : j + 2] if cmd[j] == "\\" else cmd[j])
                j += 2 if cmd[j] == "\\" else 1
            out.append(shlex.quote("".join(QUOTED_OP.get(ch, ch) for ch in _ansi_c("".join(body)))))
            i = j + 1
            continue
        if quote is None and (i == 0 or cmd[i - 1] in " \t\n;&|()") and (m := KEYWORD_RE.match(cmd, i)):
            out.append(KEYWORD_MARK[m.group(1)])
            i = m.end()
            continue
        if c == "\\" and i + 1 < len(cmd):
            nxt = cmd[i + 1]
            if quote is None and nxt in ESCAPE_MARK:
                out.append(ESCAPE_MARK[nxt])
            elif quote is None and nxt in QUOTED_OP:  # `\>`, `\|`, `\&`, `\<`: a word (0026 S43)
                out.append(QUOTED_OP[nxt])
            else:
                out.append(c + QUOTED_OP.get(nxt, nxt) if quote == '"' else c + nxt)
            i += 2
            continue
        if c == '"':
            quote = None if quote == '"' else ('"' if quote is None else quote)
        elif c == "'" and quote is None:
            quote = "'"
        out.append(QUOTED_OP.get(c, c) if quote == '"' and c != '"' else c)
        i += 1
    return "".join(out)


def _restore_quoted_ops(tok):
    r"""A token after shlex with its quoted operator marks restored (0026 S43): `\` plus the character in a word made only
    of operator characters, the character itself in any other word."""
    if not any(m in tok for m in QUOTED_OP_TEXT):
        return tok
    if set(tok) <= OPERATOR_CHARS | set(ESCAPED):
        return "".join("\\" + QUOTED_OP_TEXT[ch] if ch in QUOTED_OP_TEXT else ch for ch in tok)
    return "".join(QUOTED_OP_TEXT.get(ch, ch) for ch in tok)


OPERATORS = (";;", "&&", "||", "|&", ";", "&", "|", "(", ")")


def _split_punct(tok):
    """`);`, `)&&`, `)|`… (shlex merges adjacent punctuation) as their separate operators. Redirections, which
    segments() reads as one token, and `;;` stay whole."""
    if tok and set(tok) <= set("();&|<>") and set(tok) & set("<>"):  # `)>file`: the `)` is an operator
        k = 0
        while k < len(tok) and tok[k] in "();|":
            k += 1
        return _split_punct(tok[:k]) + [tok[k:]] if 0 < k < len(tok) else [tok]
    if not tok or not set(tok) <= set("();&|<>") or tok in SEPARATORS or not set(tok) & set("();"):
        return [tok]
    out, i = [], 0
    while i < len(tok):
        op = next((o for o in OPERATORS if tok.startswith(o, i)), tok[i])
        out.append(op)
        i += len(op)
    return out


def tokenize(cmd):
    """The tokens of cmd as bash reads it. When a comment was dropped, the tokens of a second reading that keeps
    every `#` as a word follow a RESET token, so a separator a misjudged comment hid still splits (0005 review
    rounds 6-7). Quotes nested in "$(…)" aren't followed by the pre-pass: see docs/architecture.md residuals."""
    first, second = _prescan(cmd), _prescan(cmd, comments=False)
    return _tokens(first) + ([RESET] + _tokens(second) if second != first else [])


def _tokens(cmd):
    cmd = _mark_escapes(cmd)  # keep escaped ( ) ; as words, not separators
    lex = shlex.shlex(cmd.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        toks = list(lex)
    except ValueError:  # unbalanced quotes ($'…' confuses shlex): split crudely but keep command boundaries
        toks = re.findall(r"[;&|]+|[^\s;&|]+", cmd.replace("\n", " ; "))
    toks = [_restore_quoted_ops(t) for t in toks]
    for mark, text in ESCAPED.items():
        toks = [t.replace(mark, text) for t in toks]
    return [p for t in toks for p in _split_punct(t)]


ASSIGN_RE = re.compile(r"^[A-Za-z_]\w*=")
DECLARE = {"export", "declare", "typeset", "readonly", "local"}


def _assignment_only(words):
    """`d=x`, `export d=x`: a command that only sets variables."""
    rest = words[1:] if words and words[0] in DECLARE else words
    return bool(rest) and all(ASSIGN_RE.match(w) or w.startswith("-") for w in rest)


def scoped_segments(tokens, cases=True, flat=False):
    """segments() plus scope events: ("(", None) where a subshell, group or substitution opens, (")", None) where the
    matching `)` closes it, and (RESET, None) where tokenize()'s second reading starts. A `)` that ends a `case`
    pattern, or that pairs with no reported `(`, is no scope event (0005 review round 6). Only the real keywords
    (KEYWORD_MARK) drive the case state, and a `$(…)` in a pattern is segmented like any other (round 7).

    Invariant (rounds 8-9): every refinement over main's reading is an extra reading after a RESET, never a
    replacement, and callers judge every reading. The guard doesn't apply scope events (cd and assignments persist,
    as on main). For a line with a `)`, a second flat reading drops an assignment-only command ended by `)`, which
    main's tokenizer did for `d=x);`; the first records it, as main did for `d=x )`."""
    out, words, redirs, i, opened = [], [], [], 0, []  # opened: "(", "case-word", "pat" (in a pattern) or "case"
    saw_case = False

    redirected = False  # any redirection in this command, fd duplications included

    def flush():
        nonlocal words, redirs, redirected
        if words or redirs:
            out.append((words, redirs))
        words, redirs, redirected = [], [], False

    def word(t):
        return KEYWORD.get(t, t)

    while i < len(tokens):
        t = tokens[i]
        command_position = _command_position(words)
        top = opened[-1] if opened else None
        if t == RESET:
            flush()
            out.append((RESET, None))
            opened = []
        elif not cases and t in KEYWORD:
            words.append(word(t))
        elif top == "pat" and t == ")":  # the end of a case pattern list: its words are judged
            opened[-1] = "case"  # anyway, so a misread case hides nothing (round 8)
            flush()
        elif top == "pat" and t == "(" and not (i and tokens[i - 1].endswith(("$", "<", ">"))):
            pass  # the optional `(` before a pattern
        elif top == "pat" and t == "|":
            flush()  # between alternative patterns
        elif t == "\x04" and command_position and not redirected:  # `>&2 case` is a command (round 8)
            saw_case = True
            words.append("case")
            opened.append("case-word")
        elif t == "\x06" and top == "case-word":  # the case word may span lines and substitutions
            words, redirs = [], []
            opened[-1] = "pat"
        elif t == "\x05" and command_position and not redirected and top in ("case", "pat"):
            flush()
            opened.pop()
        elif t in (";;", ";&", ";;&") and top == "case":
            flush()
            opened[-1] = "pat"
        elif t in SEPARATORS and (t not in ("!", "{", "}") or command_position):  # `!`/`{`/`}` only in command
            if flat and t == ")" and not redirs and _assignment_only(words):  # position: `find . ! -name x`
                words = []  # main's reading: `d=x)` set nothing outside (round-9 re-check)
            flush()
            if flat:
                pass
            elif t == "(":
                opened.append("(")
                out.append(("(", None))
            elif t == ")" and opened and opened[-1] == "(":
                opened.pop()
                out.append((")", None))
        elif set(t) <= set("<>&|") and ">" in t:
            redirected = True
            if words and words[-1].isdigit():
                words.pop()  # the "2" in 2>file
            target = word(tokens[i + 1]) if i + 1 < len(tokens) else ""
            i += 1
            if not (t.endswith("&") and target.lstrip("-").isdigit()) and target not in SEPARATORS:
                redirs.append(target)
        elif not (set(t) <= set("<")):
            words.append(word(t))
        i += 1
    flush()
    if not cases:
        return out
    if saw_case:  # case tracking reads dequoted words (`'a()' case`), so a line with a case is
        out = out + [(RESET, None)] + scoped_segments(tokens, cases=False)  # also judged with every `)` a scope end
    if any(r is None and w in ("(", ")") for w, r in out):  # main both recorded (`d=x )`) and dropped (`d=x);`)
        out = out + [(RESET, None)] + scoped_segments(tokens, cases=False, flat=True)  # an assignment before `)`
    return out


def segments(tokens):
    """Split tokens into simple commands; return [(words, redirect_targets)]."""
    return [(w, r) for w, r in scoped_segments(tokens) if r is not None]
