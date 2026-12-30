"""The Bash safety, secret and SDLC rules (0023 R-2; was hooks/guard-bash.sh).

The command is normalised as the script did: bash's `$(…)` drops NULs and trailing newlines (`cmd`), then ASCII
whitespace runs become one space (`c`, `tr -s '[:space:]' ' '`), and `u` is `c` without quotes and backslashes. The
patterns are the values bash set from the script's definitions (tests/test_core.py::BashRule proves both the values
and their matching equal to bash's `[[ =~ ]]`), tried in the script's order so the first match reports. The safety and
secret rules run in every repo; G-MERGE-03, G-MERGE-04, the allowance and the test-lock words only in an initialized
one. Like bash's regexec, a few patterns are quadratic in the length of one `;&|`-free run (`git push` repeated); the
one cubic in `re` (re_cred_print's gcloud alternative) is scanned in linear time, and a folded command over 65,536
bytes is G-FAIL-05 before any pattern (0023 S16; the script had no bound).
"""

import bisect
import os
import re

from ... import shell
from .. import errors, paths
from ..lists import SHIPPED, ListSet
from ..model import ALLOW, Decision, short
from .common import aiops_enabled, rel_path, test_lock, test_path_hit

HOOK = "guard-bash"
_S = "(^|[ ;&|(])"  # start of a command word
_E = "([ ;&|)]|$)"  # end of a token

REGEXES = {  # name -> the value bash set (guard-bash.sh:61-84), in the script's order
    "re_rm_root": _S + r"rm -[a-zA-Z]*r[a-zA-Z]* (/|~|\$HOME|\.|\*)" + _E,
    "re_force_push": "git push[^;&|]*( --force| -[a-zA-Z]*f[a-zA-Z]*" + _E + "| --mirror" + _E + "| [+][^ ;&|])",
    "re_push_main": "git push[^;&|]*( |:)(main|master)" + _E,
    "re_history": "git (reset --hard|clean -[a-z]*f|filter-branch|filter-repo)",
    "re_bypass": r"(--no-verify|core\.hooksPath|SKIP_STOP_VERIFY=1|--dangerously-skip-permissions)",
    "re_pipe_sh": r"(curl|wget)[^|]*\| ?(sudo )?(ba|z)?sh" + _E,
    "re_cred_print": (
        "(gh auth token|gh auth status[^;&|]*(-t|--show-token)|git( -[cC] [^ ;&|]+)* credential(-[a-z]+)? (fill|get)"
        "|aws configure (get [^;&|]*(secret|token)|export-credentials)|gcloud auth [^;&|]*print-[a-z-]*token"
        "|az account get-access-token|kubectl config view[^;&|]*--raw|docker-credential-[a-z0-9-]+ get|" + _S + "op read)"
    ),
    "re_dump_env": "(" + _S + "printenv|" + _S + "env" + _E + ")",
    "re_dump_env_cmd": "(^|[;&|(`]) ?([^ ;&|]*/)?(printenv|env)" + _E,
    "re_environ": "/proc/[^ ;&|]*/(env|e[^ ;&|/]*[*?[]|[*?[])",
    "re_environ_word": "(^|[ /])environ" + _E,
    "re_environ_path": "/environ" + _E,
    "re_proc_ctx": "(/proc(/|$|[ ;&|])|(^|[ ])proc/|/p[^ /]*[*?[{][^ /]*/|/dev/fd(/|$|[ ;&|]))",
    "re_env_glob": "(^|[ /])[^ ;&|/]*[*?[{]",
    "re_ansi": "[$]'",
    "re_proc_dump": "(grep +-[a-zA-Z]*[rR]|tar +[^;&|]*c|xargs|rsync|cp +-[a-zA-Z]*[rRa])",
    "re_echo_secret": r"echo .*\$[A-Z_]*(KEY|TOKEN|SECRET|PASSWORD)",
    "re_system": _S + "(sudo|mkfs|dd if=|chmod -R 777)" + _E,
    "re_gate": "gh (pr merge|pr review [^;&|]*--approve|release delete|repo delete)",
    "re_lock": r"\.aiops/state/test-lock",
    "re_write_op": "(>|" + _S + "(sed -i|tee|mv|cp|rm|truncate|perl -pi)" + _E + ")",
}
# `c` and `u` hold no newline (tr folded it), so Python's `$` and `.` act as POSIX's here
COMPILED = {name: re.compile(regex) for name, regex in REGEXES.items()}

# re_cred_print's gcloud alternative (`lead[^;&|]*mid[a-z-]*tail`) is cubic in `re` (`[^;&|]*` and `[a-z-]*` overlap
# on a run of `print-`; 0023 S16, review HIGH 1), so decide scans it in one pass and the rest of the constant stays in
# `re`. tests/test_core.py::BashRule proves the scanner equal to bash's `[[ =~ ]]`.
_GCLOUD_ALT = re.compile(r"\|(([A-Za-z0-9 -]+)\[\^;&\|\]\*([a-z-]+)\[a-z-\]\*([a-z-]+))(?=[|)])")
_RUN = re.compile("[^;&|]+")
_STRETCH = re.compile("[a-z-]+")


def _depths(regex):
    """{position: group depth before it} for each position outside escapes and bracket classes, and the end."""
    out, depth, i = {}, 0, 0
    while i < len(regex):
        out[i] = depth
        ch = regex[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[":
            i = regex.index("]", i + 2 if regex.startswith("[^", i) else i + 1) + 1
            continue
        depth += {"(": 1, ")": -1}.get(ch, 0)
        i += 1
    out[len(regex)] = depth
    return out


def gcloud_parts(regex):
    """(the alternative's text, `regex` without it, (lead, mid, tail)) for the one alternative of the shape
    `lead[^;&|]*mid[a-z-]*tail` in `regex`'s one outer group. Any other shape raises: the scanner only knows this."""
    depth = _depths(regex)
    outer = regex.startswith("(") and depth[len(regex)] == 0 and min(v for k, v in depth.items() if 0 < k < len(regex)) == 1
    found = [m for m in _GCLOUD_ALT.finditer(regex) if depth.get(m.start()) == 1]
    if not outer or len(found) != 1:
        raise ValueError(f"the scanner can't read {regex!r}")
    m = found[0]
    return m.group(1), regex[: m.start()] + regex[m.end() :], (m.group(2), m.group(3), m.group(4))


GCLOUD_REGEX, _CRED_REST, GCLOUD_LITERALS = gcloud_parts(REGEXES["re_cred_print"])
_CRED_REST_RE = re.compile(_CRED_REST)


def gcloud_scan(s):
    """Whether bash's `[[ s =~ GCLOUD_REGEX ]]` matches, in O(len(s)). In each `;&|`-free run only its first `lead`
    counts (any later one allows less); after it, `mid[a-z-]*tail` lies inside one `[a-z-]` stretch (mid and tail are
    `[a-z-]` text), so it matches iff the stretch's first `mid` is followed by a `tail` in that stretch."""
    lead, mid, tail = GCLOUD_LITERALS
    for run in _RUN.finditer(s):
        i = s.find(lead, run.start(), run.end())
        if i < 0:
            continue
        for st in _STRETCH.finditer(s, i + len(lead), run.end()):
            p = s.find(mid, st.start(), st.end())
            if p >= 0 and s.find(tail, p + len(mid), st.end()) >= 0:
                return True
    return False


# Environment dumps (0026 R-3, S14): `export`, `declare`, `typeset`, `set` and `ps e` that print the whole environment.
# A scanner of its own, not a REGEXES entry (those are bash's proven values). It reads the raw command (0026 S17: not
# the folded one, so a newline separates commands; S14 read that): a lexer cuts it into words (quotes removed and escapes read, so a quoted run is one word whatever it holds),
# redirections and operators, and a walk finds the command positions. Quoted text is a command only as the argument of
# a shell's -c or of eval: that text is walked again as a command of its own, and all such text together may be at most
# NEST_FACTOR times the command (plus NEST_SLACK), or the scan stops (NESTED). Linear: the lexer reads each character
# once, the walk each token once (a dump word's operands are skipped after it reads them), and the nested text is
# bounded by the budget.
_DUMP_HINT = re.compile(r"\b(export|declare|typeset|set|ps)\b")
_ARITH = re.compile(r"\(\(|\$\[")  # arithmetic, where `<<` is a shift (0026 S17)
_PLAIN = re.compile(r"[^ \t\n;|&()<>`'\"\\$]+")
_DQ_PLAIN = re.compile(r'[^"\\$`]+')
_ANSI_PLAIN = re.compile(r"[^'\\]+")
_BODY_PLAIN = re.compile(r"[^\\$`]+")  # an unquoted heredoc body's text (0026 S25)
_REDIR = re.compile(r"\d*(&>>|&>|>>|>&|>\||<>|<<<|<<-|<<|<&|>|<)")
_CASE_END = re.compile(r";;&|;;|;&")


def _join(s, j, lim):
    """The index past the backslash-newlines at `j` (bash removes them before reading `$(`, `${`, `$$`; 0026 S26)."""
    while s.startswith("\\\n", j, lim):
        j += 2
    return j
_ASSIGN = re.compile(r"[A-Za-z_]\w*(\[[^]]*\])?\+?=")
_SHELL_C = re.compile(r"-\w*c")  # a shell's -c (`bash -c`, `sh -lc`): the next word is a command
_SHELLS = frozenset(("sh", "bash", "zsh", "dash", "ksh", "mksh", "ash", "yash", "fish", "busybox", "su", "runuser", "flock"))
_COND_AFTER = frozenset((w, False) for w in ("if", "elif", "while", "until", "then", "do", "else", "!", "time", "{"))
_PREFIXES = frozenset(("then", "do", "else", "if", "elif", "while", "until", "!", "builtin", "eval", "exec"))
# words whose command follows their options: (options taking the next word, operands before the command, the only
# options allowed or None for any); `command -v set` looks a name up, so `command` allows `-p` only
_WRAPPERS = {
    "time": (frozenset(("-f", "-o", "--format", "--output")), 0, None),
    "coproc": (frozenset(), 0, None),
    "nohup": (frozenset(), 0, None),
    "nice": (frozenset(("-n", "--adjustment")), 0, None),
    "stdbuf": (frozenset(("-i", "-o", "-e", "--input", "--output", "--error")), 0, None),
    "xargs": (frozenset((
        "-a", "-d", "-E", "-I", "-L", "-n", "-P", "-s", "--arg-file", "--delimiter", "--max-args", "--max-procs",
        "--max-chars", "--max-lines", "--process-slot-var",
    )), 0, None),  # fmt: skip
    "watch": (frozenset(("-n", "--interval")), 0, None),
    "timeout": (frozenset(("-s", "-k", "--signal", "--kill-after")), 1, None),
    "command": (frozenset(), 0, frozenset(("-p",))),
}
NEST_FACTOR, NEST_SLACK = 4, 4096
NESTED = "nested"  # _env_dump's answer when the -c and eval text passes the budget
PS_VALUE = frozenset((
    "-o", "-O", "-p", "-q", "-u", "-U", "-g", "-G", "-t", "-C", "-s", "--format", "--sort", "--pid", "--ppid", "--user",
    "--group", "--tty", "--sid", "--cols", "--rows", "--quick-pid",
))  # fmt: skip
PS_BSD_VALUE = frozenset("oOpqtU")  # BSD letters taking the next word (`ps o user`); BSD `u` takes none


def _lex(s, ends=None):
    """[(kind, text, quoted)]: "w" a word (quotes removed, escapes read), "r" a redirection operator, "o" an operator
    (`;`, `|`, `&`, `(`, `)`, a backtick, `;;`, `;&`, `;;&`; a newline is `;`). A `$(…)` or backtick inside double
    quotes is lexed as a command between its operators, the quoted text around it as words of its own. An unterminated
    quote runs to the end as one word: bash runs nothing after it. 0026 S17: a backslash-newline joins; the body of a
    heredoc with a quoted delimiter is dropped, through its delimiter line (`_Docs`). 0026 S25 (review R3-5, R3-6), as
    bash reads `#`: an unquoted `#` at the start of a word is a comment to the end of the line after a blank, a newline,
    `;&|(`, or a `)` that closes a subshell, `((…))`, a function's `()` or a case arm (after `$(…)`, `$((…))`, `<(…)`,
    `>(…)` or `a=(…)` it continues the word); never inside `${…}` or inside the parentheses of a `[[ … =~ ]]` regex.
    The body of an unquoted heredoc is text but for its `$(…)` and backticks, which are lexed as commands, up to its
    delimiter line (a substitution still open there ends with it), so a quote or a `#` in it hides nothing. 0026 S26
    (review R4-2): no heredoc inside `$((…))`, `((…))` or `$[…]`, where `<<` is a shift (`ar`, `sq`); `$$` is one
    token, read before `${`, `$[` and `$'`; and a backslash-newline joins before `$(`, `${`, `$$`, `$[` and `$'` are
    looked for, in every mode, as bash removes it first. 0053: `ends`, a dict, gets the index of each word -> where it
    ends in `s`; with it, a `((` in a dropped heredoc body is text (`_Docs`), which the dump scan doesn't assume."""
    out, word = [], []
    quoted = inword = False
    mode = "c"  # "c" commands, "d" inside a double quote, "b" inside an unquoted heredoc body
    frames = []  # each `$(` (with its open-paren depth) or backtick entered from a double quote or a body, and that mode
    parens = []  # each open `(` outside those frames: "$" `$(`, "<" `<(`/`>(`, "=" `a=(`, else "(" (a subshell)
    bodies = []  # the unquoted bodies being read, innermost last: their end, the state to restore after them
    brace = rx = 0  # open `${`; open parentheses of a `[[ … =~ ]]` regex
    cond = False  # inside `[[ … ]]`
    after = -1  # a `#` here starts a comment: right after the `)` of a subshell or a case arm
    depth = 0  # every open `(` in command mode, the `$(` of a frame included (0026 S26)
    ar = []  # the depths at which an arithmetic `((` or `$((` opened: a `<<` inside is a shift, never a heredoc
    sq = 0  # open brackets inside `$[…]` (its own included): arithmetic too
    opened = -2  # the index of the last `(` that a second `(` would make arithmetic: a `$(`'s or a subshell's
    cont = (-1, -1)  # the last run of backslash-newlines read in command mode: (start, end)
    i, n = 0, len(s)
    lim, lim_line = n, None  # where the text being read ends: the innermost body's delimiter line (index, line)
    docs = _Docs(s, ends is not None)  # the heredocs whose bodies start after the next unquoted newline

    def flush():
        nonlocal word, quoted, inword, cond
        if inword:
            t = "".join(word)
            if not quoted and t == "[[" and (not out or out[-1][0] == "o" or out[-1][1:] in _COND_AFTER):
                cond = True
            elif not quoted and t == "]]" and not rx:
                cond = False
            if ends is not None:
                ends[len(out)] = i
            out.append(("w", t, quoted))
        word, quoted, inword = [], False, False

    def enter(nxt):
        """The index to lex on from: `nxt` itself, or the start of the unquoted body it names (`_Docs.resume`)."""
        nonlocal lim, lim_line, mode, brace, rx, cond, ar, sq
        if isinstance(nxt, int):
            return nxt
        start, end, line, resume, rest = nxt
        bodies.append((end, line, resume, rest, len(frames), len(parens), brace, rx, cond, depth, ar, sq))
        lim, lim_line, mode = end, line, "b"
        brace = rx = sq = 0
        cond, ar = False, []
        return start

    def frame(ch, j, back):
        """Enter the `$(` whose `(` is at `j`, or the backtick at `j`, from a double quote or a body (`back`)."""
        nonlocal mode, depth, opened
        out.append(("o", "(" if ch == "$" else "`", False))
        frames.append([ch, 0, back])
        mode = "c"
        if ch == "$":
            depth += 1
            opened = j
        return j + 1

    while True:
        if i >= lim:
            if not bodies:
                break
            flush()  # the body ends at its delimiter line, and what opened in it ends with it
            _end, _line, resume, rest, nf, npar, brace, rx, cond, depth, ar, sq = bodies.pop()
            out.extend(("o", ")" if f[0] == "$" else "`", False) for f in reversed(frames[nf:]))
            del frames[nf:], parens[npar:]
            out.append(("o", ";", False))
            mode, docs.pending = "c", []
            lim, lim_line = (bodies[-1][0], bodies[-1][1]) if bodies else (n, None)
            i = enter(docs.resume(resume, rest, lim_line))
            continue
        ch = s[i]
        if mode == "b":
            if ch == "\\":
                i += 2  # `\$`, `` \` ``, `\\` and a backslash-newline are text, as is any other escaped character
            elif ch == "`":
                i = frame(ch, i, "b")
            elif ch == "$" and s.startswith("(", _join(s, i + 1, lim), lim):  # `$\⏎(` too, as bash joins it
                i = frame(ch, _join(s, i + 1, lim), "b")
            else:
                m = _BODY_PLAIN.match(s, i, lim)
                i = m.end() if m else i + 1
        elif mode == "d":
            if ch == '"':
                mode = "c"
                i += 1
            elif ch == "\\":
                nxt = s[i + 1 : i + 2]
                word.append("" if nxt == "\n" else nxt if nxt and nxt in '"\\$`' else "\\" + nxt)
                i += 2
            elif ch == "`":
                flush()
                i = frame(ch, i, "d")
            elif ch == "$" and s.startswith("(", _join(s, i + 1, lim), lim):
                flush()
                i = frame(ch, _join(s, i + 1, lim), "d")
            else:
                m = _DQ_PLAIN.match(s, i, lim)
                word.append(m.group() if m else ch)
                i = m.end() if m else i + 1
        elif ch in " \t":
            flush()
            i += 1
        elif ch == "\n":
            flush()
            out.append(("o", ";", False))
            i = enter(docs.skip(i, lim_line))
        elif ch == "#" and not inword and not brace and not rx and (i == 0 or i == after or s[i - 1] in " \t\n;&|("):
            j = s.find("\n", i, lim)  # a comment: bash reads nothing up to the newline, an apostrophe included
            i = lim if j < 0 else j
        elif ch == "'":
            j = s.find("'", i + 1, lim)
            j = lim if j < 0 else j
            word.append(s[i + 1 : j])
            quoted = inword = True
            i = j + 1
        elif ch == '"':
            mode = "d"
            quoted = inword = True
            i += 1
        elif ch == "\\":
            if s.startswith("\\\n", i):  # a line continuation: nothing, the word goes on
                cont = (cont[0] if cont[1] == i else i, i + 2)
                i += 2
                continue
            word.append(s[i + 1 : i + 2])
            quoted = inword = True
            i += 2
        elif ch == "$" and s.startswith("'", _join(s, i + 1, lim), lim):
            i = _join(s, i + 1, lim) + 1
            while i < lim and s[i] != "'":
                if s[i] == "\\":
                    nxt = s[i + 1 : i + 2]
                    word.append({"n": "\n", "t": "\t"}.get(nxt, nxt))
                    i += 2
                else:
                    m = _ANSI_PLAIN.match(s, i, lim)
                    word.append(m.group())
                    i = m.end()
            quoted = inword = True
            i += 1
        elif ch in "()`":
            kind = None
            back = cont[0] - 1 if cont[1] == i else i - 1  # the character before, backslash-newlines removed
            prev = s[back] if back >= 0 else " "
            if ch == "(":
                depth += 1
                if back == opened:
                    ar.append(depth)  # `((` or `$((`: arithmetic up to the `)` that closes this `(`
                opened = i if prev == "$" else -2
            elif ch == ")":
                if ar and ar[-1] == depth:
                    ar.pop()
                depth -= 1 if depth else 0
            if ch == "(" and cond:
                if rx or inword or out and out[-1] == ("w", "=~", False):
                    rx += 1  # a regex's parenthesis: `#`, blanks and `]]` up to its `)` are the regex's
            elif ch == "(" and not brace:
                regular = "=" if inword and _ASSIGN.fullmatch("".join(word)) else "("
                kind = "$" if prev == "$" else "<" if prev in "<>" else regular
                if kind == "(":
                    opened = i  # a subshell's, or the first of an arithmetic command's `((`
            flush()
            out.append(("o", ch, False))
            i += 1
            top = frames[-1] if frames else None
            if top is not None and top[0] == "$" and ch in "()":
                if ch == "(":
                    top[1] += 1
                elif top[1]:
                    top[1] -= 1
                else:
                    frames.pop()
                    mode = top[2]  # back in the double quote or the body the `$(` was in
                    quoted = inword = mode == "d"
                    continue
            elif top is not None and ch == "`" and top[0] == "`":
                frames.pop()
                mode = top[2]
                quoted = inword = mode == "d"
                continue
            if kind is not None:
                parens.append(kind)
            elif ch == ")" and cond:
                rx -= 1 if rx else 0
            elif ch == ")" and not brace and (parens.pop() if parens else "(") == "(":
                after = i  # a subshell's, `((…))`'s, a function's or a case arm's: `#` next is a comment
        elif ch in "<>" or ch == "&" and s.startswith("&>", i) or not inword and ch in "0123456789" and _REDIR.match(s, i, lim):
            flush()
            m = _REDIR.match(s, i, lim)
            out.append(("r", m.group(), False))
            if m.group(1) in ("<<", "<<-") and not ar and not sq:  # in arithmetic a shift (0026 S26)
                docs.mark(m.start(1), lim)
            i = m.end()
        elif ch in ";|&":
            flush()
            m = _CASE_END.match(s, i, lim) if ch == ";" else None
            tok = m.group() if m else ch
            out.append(("o", tok, False))
            i += len(tok)
        elif ch == "$":
            j = _join(s, i + 1, lim)
            nxt = s[j] if j < lim else ""
            if nxt == "$":  # `$$` is one token, so `$${` opens no `${` (0026 S26)
                word.append("$$")
                i = j + 1
            elif nxt == "{":
                word.append("${")
                brace += 1
                i = j + 1
            elif nxt == "[":
                word.append("$[")
                sq += 1
                i = j + 1
            else:
                word.append(ch)
                i += 1
            inword = True
        else:
            m = _PLAIN.match(s, i, lim)
            if brace:  # each `}` closes one `${` (bash counts no bare `{`)
                brace = max(0, brace - m.group().count("}"))
            if sq:  # `$[a[1]<<2]`: brackets nest inside `$[…]`
                sq = max(0, sq + m.group().count("[") - m.group().count("]"))
            word.append(m.group())
            inword = True
            i = m.end()
    flush()
    return out


class _Docs:
    """The heredocs of one text (0026 S17, review N-3). `mark` records each `<<WORD` the lexer meets; at the next
    unquoted newline `skip` drops the bodies of the quoted ones and names the unquoted one the lexer reads next as a
    body (0026 S25); `resume` goes on after that body. Linear: each body's end is found in O(log n) through
    `shell._Bodies` (0025's index of the lines, built once per text, on first use), never by rescanning the lines, and
    a body inside another must end before the outer one's delimiter line. Fail closed, so a quoted body is dropped only
    when it is surely text: its delimiter quoted, with no `$` or backtick in it; its end found (none: the rest is read
    as commands); and no `((` or `$[` (where `<<` is a shift) before its marker, nor an unquoted heredoc before it in
    the text. An unquoted body with no delimiter line runs to the end, as bash reads it. `_Bodies` compares stripped
    lines, so a body never ends after bash's end."""

    def __init__(self, s, bodies_are_text=False):
        self.s, self.pending, self.bodies, self.nls = s, [], None, None
        self.bodies_are_text = bodies_are_text
        m = _ARITH.search(s)
        self.keep_from = m.start() if m else len(s)  # quoted bodies after this point are read as commands

    def mark(self, at, lim):
        m = shell.HEREDOC_MARK_RE.match(self.s, at, lim)
        if m is None:
            return
        raw = m.group(2)
        delim, quoted = shell._delimiter(raw)
        drop = quoted and at < self.keep_from and "$" not in raw and "`" not in raw
        if not quoted:
            self.keep_from = min(self.keep_from, at)
        self.pending.append((delim, quoted, drop))

    def _start(self, line):
        return 0 if line == 0 else self.nls[line - 1] + 1 if line <= len(self.nls) else len(self.s)

    def skip(self, i, lim_line):
        """Where to lex on from after the unquoted newline at `i` (`resume`); lim_line None is the text's end."""
        pending, self.pending = self.pending, []
        if not pending:
            return i + 1
        if self.nls is None:
            self.nls = [m.start() for m in re.finditer("\n", self.s)]
            self.bodies = shell._Bodies(self.s.split("\n"))
        return self.resume(bisect.bisect_right(self.nls, i), pending, lim_line)

    def resume(self, line, pending, lim_line):
        """From the start of `line`, past the quoted bodies in `pending`: the index to lex on from, or, for an unquoted
        body, (its start, its end, its delimiter's line, the line after that, the bodies after it)."""
        if not pending:
            return self._start(line)
        top = len(self.nls) + 1 if lim_line is None else lim_line
        for k, (delim, quoted, drop) in enumerate(pending):
            if quoted and not drop:
                break  # read on as commands
            end = self.bodies.end(line, delim, quoted)
            if end is not None and end > top:
                end = None  # its delimiter is past the body it sits in
            if quoted:
                if end is None:
                    break  # no delimiter line: read on (fail closed)
                if self.bodies_are_text and self._start(line) <= self.keep_from < self._start(end):  # its `((` too
                    m = _ARITH.search(self.s, self._start(end))
                    self.keep_from = m.start() if m else len(self.s)
                line = end
                continue
            if end is None:  # no delimiter line: the body runs to the end
                return self._start(line), self._start(top), top, top, []
            dline = max(line, self.bodies.first[end - 1])
            return self._start(line), self._start(dline), dline, end, pending[k + 1 :]
        return self._start(line)


def _operands(toks):
    """The words after the command word, without redirections and their targets (`> f`, `2>&1`)."""
    out, skip = [], False
    for kind, t, _q in toks:
        if kind == "r":
            skip = True
        elif skip:
            skip = False
        else:
            out.append(t)
    return out


def _ps_dumps(ops):
    """`ps` with the BSD `e` letter (`ps e`, `ps aeux`) or `-E`; option values (`-o user`, `ps o user`) are skipped."""
    skip = False
    for a in ops:
        if skip:
            skip = False
        elif a.startswith("--"):
            skip = a in PS_VALUE
        elif a.startswith("-"):
            for k, ch in enumerate(a[1:], 1):
                if ch == "E":
                    return True
                if "-" + ch in PS_VALUE:  # the rest of the word is its value, or else the next word is
                    skip = k == len(a) - 1
                    break
        elif a.isascii() and a.isalpha():
            for k, ch in enumerate(a):
                if ch == "e":
                    return True
                if ch in PS_BSD_VALUE:
                    skip = k == len(a) - 1
                    break
    return False


def _dumps(word, ops):
    if word == "set":
        return not ops
    if word == "export":
        return all(a.startswith("-") for a in ops)  # no name: `export`, `export -p`
    if word in ("declare", "typeset"):
        if any(not a.startswith(("-", "+")) for a in ops):
            return False  # a name: `declare -p FOO`, `declare -a arr`
        opts = [a for a in ops if a != "--"]
        return not opts or any("p" in a[1:] or "x" in a[1:] for a in opts)
    return _ps_dumps(ops)


def _walk(toks, nested):
    """True for a dump in a command word's position: the start; after `;&|(`, an opening backtick, a `{`, a case arm's
    `)`, a keyword, `!`, `builtin`, `eval`, `exec` or an assignment; after a wrapper (`_WRAPPERS`) and its options; or
    an unquoted word after a shell's -c (and an optional `--`). Appends to `nested` the quoted text a shell's -c or eval
    runs. A word directly followed by `(` defines a function: never a dump."""
    n, i = len(toks), 0
    pos, backtick = True, False
    wrap = None  # [options taking a value, operands left, the only options, skip the next word, options ended]
    shell = pending = False  # a shell in this simple command; its -c seen
    ev = None  # eval's argument words, and whether one was quoted
    cases, head, arm = 0, False, False  # open `case`s; between `case` and `in`; reading an arm's patterns
    while i < n:
        kind, t, q = toks[i]
        i += 1
        if kind == "r":  # a redirection and its target word
            if i < n and toks[i][0] == "w":
                i += 1
            continue
        if kind == "o":
            if ev is not None and ev[1]:
                nested.append(" ".join(ev[0]))
            ev, wrap, shell, pending = None, None, False, False
            if arm:
                if t == ")":
                    arm, pos = False, True
            elif t in (";;", ";&", ";;&"):
                arm, pos = cases > 0, cases == 0
            elif t == ")":
                pos = False  # the words after `$(…)` belong to the outer command
            elif t == "`":
                backtick = not backtick
                pos = backtick  # an opening backtick starts a command, a closing one doesn't
            else:
                pos = True
            continue
        if arm:
            if t == "esac" and not q:
                cases, arm, pos = cases - 1, False, False
            continue
        if head:
            if t == "in" and not q:
                head, arm = False, True
            continue
        if ev is not None:
            ev[0].append(t)
            ev[1] = ev[1] or q
        if pending:
            if t == "--" and not q:
                continue
            pending = False
            if q:
                nested.append(t)
                continue
            pos = True
        if t.rsplit("/", 1)[-1] in _SHELLS:
            shell = True
        if not pos:
            if shell and not q and _SHELL_C.fullmatch(t):
                pending = True
            continue
        if wrap is not None:
            if wrap[3]:
                wrap[3] = False
                continue
            if not wrap[4] and t.startswith("-") and t != "-":
                if t == "--":
                    wrap[4] = True
                elif wrap[2] is not None and t not in wrap[2]:
                    wrap, pos = None, False
                elif t in wrap[0]:
                    wrap[3] = True
                continue
            if wrap[1]:
                wrap[1] -= 1
                continue
            wrap = None
        if t == "{" and not q:
            continue
        if t in _PREFIXES or _ASSIGN.match(t):
            if t == "eval":
                ev = [[], False]
            continue
        if t in _WRAPPERS:
            vals, operands, only = _WRAPPERS[t]
            wrap = [vals, operands, only, False, False]
            continue
        if t == "case" and not q:
            cases, head, pos = cases + 1, True, False
            continue
        pos = False
        base = t.rsplit("/", 1)[-1]
        if t in ("export", "declare", "typeset", "set") or base == "ps":
            j = i
            while j < n and toks[j][0] != "o" and toks[j][1:] != ("{", False):
                j += 1
            if not (i < n and toks[i] == ("o", "(", False)) and _dumps("ps" if base == "ps" else t, _operands(toks[i:j])):
                return True
            if ev is not None:
                ev[0].extend(w for k, w, _q in toks[i:j] if k == "w")
                ev[1] = ev[1] or any(k == "w" and wq for k, _w, wq in toks[i:j])
            i = j
    if ev is not None and ev[1]:
        nested.append(" ".join(ev[0]))
    return False


def _env_dump(c):
    """True for a command that prints the whole environment: `export`/`export -p` (options only), `declare`/`typeset`
    bare or with only options holding p or x, a bare `set`, `ps` with the BSD `e` letter or `-E`, each in a command
    word's position (`_walk`), in `c` or in the text a shell's -c or eval runs; NESTED when that text passes the budget;
    else False. Linear: one lexer and walk pass per text, the texts bounded by the budget."""
    h = c.replace("\\\n", "")  # the hint only: a line continuation joins (the lexer reads it itself, 0026 S17)
    if not (
        _DUMP_HINT.search(h.translate(_UNQUOTE))  # `se\t`, `\typeset`, as bash reads them (0026 S17, review M-6)
        or _DUMP_HINT.search(h.replace("\\n", " ").replace("\\t", " ").translate(_UNQUOTE))  # `$'a\nset'`
    ):
        return False
    budget = NEST_FACTOR * len(c) + NEST_SLACK
    work = [c]
    while work:
        nested = []
        if _walk(_lex(work.pop()), nested):
            return True
        budget -= sum(len(s) + 1 for s in nested)
        if budget < 0:
            return NESTED
        work.extend(nested)
    return False

DEFAULT_PROCEDURE = "explain why this is needed and ask the human to run it themselves."
ENV_PROCEDURE = (
    "read the one variable you need by a name that isn't secret, or check that it's set ([ -n \"$VAR\" ])."
)
SCAN_PROCEDURE = "use .env.example / documentation for names; never read real secrets into the session."
SCAN_FAIL_PROCEDURE = (
    "install python3 >= 3.9, or tell the human; the error above names the cause (also a secret-paths list that can't "
    "be used: the plugin's missing, or one that isn't a regular file)."
)
MAX_WORD = 4096
MAX_BYTES = 65536  # the raw command before any parsing (0025 R-2; folding only shrinks it), as guard-deploy's
_SPACE = re.compile("[ \t\n\v\f\r]+")  # tr's [:space:], byte-based: ASCII only
_UNQUOTE = str.maketrans("", "", "\"'\\")
_WORD_BREAKS = str.maketrans("<>|&;()", "       ")


def forms(content):
    """(cmd, c, u): the command as bash's `$(…)` gave it (NULs dropped, then trailing newlines), whitespace folded, and
    that without quotes and backslashes."""
    cmd = content.replace("\x00", "").rstrip("\n")
    c = _SPACE.sub(" ", cmd)
    return cmd, c, c.translate(_UNQUOTE)


def _m(name, text):
    if name == "re_cred_print":  # its gcloud alternative by the scanner, the rest in `re` (0023 S16)
        return _CRED_REST_RE.search(text) is not None or gcloud_scan(text)
    return COMPILED[name].search(text) is not None


def _block(rule, reason, procedure=DEFAULT_PROCEDURE):
    return Decision.block(rule, HOOK, reason, procedure)


def _dump_block(c):
    """G-ENV-03 for an environment dump (0026 R-3), never `heuristic`: no allowance lifts it (ADR 0002). G-FAIL-05 when
    a shell's -c or eval text nests past the scan's budget (0026 S14). `c` is the raw command, after the 65,536-byte cap
    (0026 S17)."""
    found = _env_dump(c)
    if found == NESTED:
        return _block(
            "G-FAIL-05",
            f"the command nests shell -c or eval text over {NEST_FACTOR} times its length, too deep to check for an "
            "environment dump, so it fails closed.",
            "run the inner command directly, or write it to a script with the Write tool first.",
        )  # fmt: skip
    if found:
        return _block("G-ENV-03", "dumping the environment can print secrets", ENV_PROCEDURE)
    return None


def _allowed(root, rule, cmd):
    """The human listed this exact command for this heuristic rule (imported here: only a block path pays for it).
    Any failure means no allowance (as the shell guard's allowance did)."""
    try:
        from ... import rules

        return bool(rules.allowed(root, rule, cmd))
    except Exception:  # noqa: BLE001 - a broken allowance never lifts a rule
        return False


def _scan(call, lists):
    """The secret-read scan in-process with the call's lists, home and clock: a block, or None."""
    from ... import secret_scan

    try:
        lists.entries("secret-paths")  # read first, as the scan always did: an unusable list fails it
        why = secret_scan.check_shell(
            call.content, call.cwd, call.scan_root, lists, home=call.home,
            deadline=lists.started + secret_scan.SCAN_SECONDS,
        )  # fmt: skip
    except errors.ScanBounded as e:  # 0023 R-8: name the word and the limit
        return Decision.block("G-FAIL-03", "zouj-ai-sdlc", secret_scan.bounded_reason(e), secret_scan.BOUNDED_PROCEDURE)
    except errors.ListUnusable as e:  # G-FAIL-03 has always named the plugin, not the guard (0020 S43)
        note = f"zouj-ai-sdlc: the secret-read scan can't use its pattern list: {e.detail or e}"
        return _scan_failed(3, note)
    except Exception as e:  # noqa: BLE001 - the scan's own failure: the shell guard saw python exit 1
        return _scan_failed(1, f"zouj-ai-sdlc: the secret-read scan failed: {type(e).__name__}: {e}")
    if why:
        return _block("G-SEC-03", why, SCAN_PROCEDURE)
    return None


def _scan_failed(status, note):
    return Decision.block(
        "G-FAIL-03", "zouj-ai-sdlc", f"the secret-read scan failed to run (exit {status}), so it fails closed.",
        SCAN_FAIL_PROCEDURE, notes=(note,),
    )  # fmt: skip


def _blen(text):
    return len(text.encode("utf-8", "surrogatepass"))


def _lock_words(root, lists, u):
    """G-TEST-02 for the first word that is a test path, as written or with `..`/`.`/`//` removed from the root."""
    lists.entries("test-paths")  # both lists read before any word, once per call (0020 S29): unusable is G-FAIL-06
    for tok in u.translate(_WORD_BREAKS).split(" "):
        if not tok:
            continue
        if _blen(tok) > MAX_WORD:  # before the prefix strip and the list match (0020 S28, S36)
            return _block(
                "G-FAIL-05",
                f"a word of the command is too long to check (over {MAX_WORD} bytes): '{short(tok)}', so it fails closed.",
                "split the command, or write long content to a file with the Write tool first.",
            )
        hit = test_path_hit(lists, rel_path(tok, root))
        if not hit and (".." in tok or "/./" in tok or "//" in tok):  # also from the root, as text (0020 S35)
            lex = tok if tok.startswith("/") else f"{root}/{tok}"
            try:
                lex = paths.lexical_path(lex, root)
            except errors.PathUnresolvable as e:
                raise errors.PathUnresolvable(e.path, e.reason, shown=tok) from None
            hit = test_path_hit(lists, lex[len(root) + 1 :] if lex.startswith(root + "/") else lex)
        if hit:
            return _block(
                "G-TEST-02",
                f"test files are locked during /zouj-ai-sdlc:fix ({short(tok)})",
                "change production code only; the approved failing test defines done.",
            )
    return None


def decide(call):
    if call.action != "shell":
        raise ValueError(f"guard-bash has no rule for the action '{call.action}'")
    root = call.project_root
    if _blen(call.content) > MAX_BYTES:  # the raw command, before `forms` folds it (0025 R-2): no parse is unbounded
        return _block(
            "G-FAIL-05", f"the command is too long to check (over {MAX_BYTES} bytes), so it fails closed.",
            "split the command, or write long content to a file with the Write tool first.",
        )  # fmt: skip
    cmd, c, u = forms(call.content)  # folding only shrinks the command: the raw cap above bounds `c` too (0025 S12)
    enabled = aiops_enabled(root)

    def heuristic(rule, reason, procedure=DEFAULT_PROCEDURE):
        if enabled and _allowed(root, rule, cmd):
            return None  # only this rule is lifted; the checks below still run
        return _block(rule, reason, procedure)

    if _m("re_rm_root", c):
        return _block("G-BASH-02", "recursive delete of root/home/cwd", "name the paths to remove.")
    if _m("re_force_push", u):
        return _block("G-BASH-03", "force push", "create a new commit (or git revert) and push normally.")
    if enabled and _m("re_push_main", u):
        return _block("G-MERGE-03", "direct push to main/master", "push a feature branch and open a PR (/zouj-ai-sdlc:pr).")
    if _m("re_history", c):
        return _block("G-BASH-04", "history/worktree destruction", "use git revert or git stash; ask the human if history must change.")
    if _m("re_bypass", c):
        return _block("G-BASH-05", "attempt to bypass hooks or permissions", "fix what the hook reports; ask the human if a hook is wrong.")
    if _m("re_pipe_sh", c):
        return _block("G-BASH-06", "piping remote script to shell", "download the script, show it for review, then run it.")
    lists = ListSet(SHIPPED, call.scan_root)
    d = _scan(call, lists)
    if d is not None:
        return d
    if _m("re_cred_print", u):
        return _block(
            "G-ENV-01", "printing credentials into the session",
            "use the tool's own auth (gh, git, aws) without printing the token; never read real secrets.",
        )  # fmt: skip
    if _m("re_echo_secret", c):  # the secret rule first: a command matching both reports the id never allowed
        return _block(
            "G-ENV-04", "echoing a secret-named variable prints a credential",
            "check that it's set without printing it ([ -n \"$VAR\" ]).",
        )  # fmt: skip
    if (
        _m("re_environ", u)
        or _m("re_environ_path", u)
        or (_m("re_proc_ctx", u) and (_m("re_environ_word", u) or _m("re_env_glob", u) or _m("re_proc_dump", u) or _m("re_ansi", c)))
    ):  # fmt: skip
        return _block("G-ENV-05", "reading a process environment prints every secret in it", ENV_PROCEDURE)
    if _m("re_dump_env", c) or _m("re_dump_env_cmd", u):
        d = heuristic("G-ENV-03", "dumping the environment can print secrets", ENV_PROCEDURE)
        if d is not None:
            return d
    if _m("re_system", c):
        d = heuristic("G-BASH-07", "privileged or dangerous system command")
        if d is not None:
            return d
    if enabled and _m("re_gate", c):
        return _block(
            "G-MERGE-04", "merging/approving/deleting is a human gate",
            "a CODEOWNER approves and merges the PR (state 5 is the human's decision); the agent never approves its own work.",
        )  # fmt: skip
    if not enabled:
        return _dump_block(cmd) or ALLOW
    # the test lock: released only by the Stop hook (make check green) or a human
    if _m("re_lock", c) and _m("re_write_op", c):
        return _block("G-TEST-01", "modifying the test lock", "fix the code until make check passes; the Stop hook releases the lock.")
    if os.path.isfile(test_lock(root)) and _m("re_write_op", c):
        # a ListSet of their own, made after the scan: the lock words get a fresh 10 s, as main ran them in their own
        # process; sharing the scan's gave G-FAIL-06 on a slow host (0023 S18, review MEDIUM 2)
        d = _lock_words(root, ListSet(SHIPPED, root), u)
        if d is not None:
            return d
    return _dump_block(cmd) or ALLOW
