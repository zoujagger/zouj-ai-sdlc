"""The human-only text checks: G-GATE-06 (trailers), G-ENV-02 (env markers), G-GATE-07 (engine commands, engine.sh).

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import bisect
import fnmatch
import os
import re
from pathlib import Path

from .. import secret_scan
from ..core import errors
from ..shell import DECLARE, segments, tokenize
from ..machine import PLUGIN_ROOT
from .bounds import _block, PATH_BYTES, PATH_LIMIT, ENGINE_MENTIONS, ENGINE_MENTIONS_LIMIT, _deadline
from .paths import _resolved, DIR_ELSEWHERE_RE, DIR_CMD_RE, PLUGIN_DIR_RE, UNREADABLE_PATH_RE
from .commands import WRAPPER_WORDS, CMD_POS, SHELL_FED_RE, SHELL_PREFIX, CD_OPTION_RE, SHELL_RUN_RE, SHELLS, SPACE_RUN_RE


HUMAN_SUBS = r"(approve|close|unlock|hook|legacy-approvals)"
HUMAN_WORD_RE = re.compile(rf"(^|[\s=;&|(]|:-){HUMAN_SUBS}(\s|$|[;&|)}}])")  # also a `${x:-approve}` default
ENGINE_RES = (  # matched against the command with quotes and backslashes removed, so `"sdl\c"` reads `sdlc`
    re.compile(rf"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*{HUMAN_SUBS}\b"),
    re.compile(rf"{CMD_POS}[^\s;&|]*[$`][^\s;&|]*\s+{HUMAN_SUBS}\b"),  # dynamic command word: $s, ${s}lc, $(…)
    re.compile(rf"{CMD_POS}(\$\([^)]*\)|`[^`]*`)\S*\s+{HUMAN_SUBS}\b"),  # $(which sdlc) hook, `which sdlc` close
    re.compile(r"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*\S*[$`]"),  # dynamic subcommand: sdlc $x, sdlc $(…)
    re.compile(r"(\bfunction\s+\w+|\b\w+\s*\(\s*\))\s*\{[^}]*\bsdlc\b"),  # a function wrapping sdlc
    re.compile(r"\balias\s+\w+=\S*\bsdlc\b"),
    re.compile(r"\bxargs\b[^;&|\n]*\bsdlc\b"),
    re.compile(r"\b(cp|install|rsync|ln|mv|scp)\b[^;&|\n]*(\bbin/sdlc\b|\bsdlc_engine\b)"),  # copying the engine
    re.compile(r"\b(cat|tee)\b[^;&|\n]*(\bbin/sdlc\b|\bsdlc_engine\b)[^;&|\n]*>"),
    re.compile(r"-m\s+sdlc_engine\b|(?<!\S)-\w*m\s*sdlc_engine\b|\bsdlc_engine\.|\b(import|from)\s+sdlc_engine\b"),
)


def _engine_hits(plain):
    """The indices of the ENGINE_RES patterns that match `plain`, in order (0052 S1): which check refused a command,
    so a later narrowing can tell the copy patterns (7, 8, 9) from the rest."""
    return tuple(i for i, r in enumerate(ENGINE_RES) if r.search(plain))
ENGINE_SH_RE = re.compile(  # 0007 r8: a run of a script named engine.sh; _plugin_engine_sh decides if it's ours
    rf"{CMD_POS}({SHELL_PREFIX})?"
    rf"(?P<path>[^\s;&|()<>]*(engine\.sh|[*?\[{{$])[^\s;&|()<>]*)"  # r11: a glob or variable in the name too
)
ENGINE_EVENTS = r"(prompt|pre-bash|pre-edit|post-edit|session-start)"
ENGINE_EVENT_RE = re.compile(  # 0007 r12: whatever its name, a script run with an engine event as its first argument
    rf"{CMD_POS}(?P<sh>{SHELL_PREFIX})?(?P<path>[^\s;&|()<>]+)\s+{ENGINE_EVENTS}(?=\s|$|[;&|)<>])"
)
TRAILER_RE = re.compile(r"AIOps-Approval\s*:")
FORMAT_TRAILER_RE = re.compile(r"AIOps-\S*[%$]\S*:|\w+=\S*AIOps-")  # printf 'AIOps-%s:', AIOps-$x:, m=AIOps-…
MARKERS = r"(CLAUDECODE|CLAUDE_CODE_CHILD_SESSION)"
ENV_RES = (
    re.compile(rf"(?<![\w$]){MARKERS}="),  # an assignment, not `[ $CLAUDECODE = 1 ]`
    re.compile(rf"\bunset\b[^;&|\n]*\b{MARKERS}\b"),
    re.compile(rf"(\s-u\s*|--unset[=\s]+){MARKERS}\b"),
    re.compile(r"\benv\s+(-\S+\s+)*(-i|--ignore-environment|-)(\s|$)"),
    re.compile(rf"\b(export|declare|typeset|readonly|local)\b[^;&|\n]*\b{MARKERS}\b"),  # export -n, declare +x, …
    # computed marker names: `unset ${a}CODE`, `unset CLAUDE{CODE,}`, `unset CLAUDE*`, printf-built `CLAUDE%s`
    re.compile(r"\bunset\b[^;&|\n]*\s(\$|[^\s$\[]*[{*?%])"),
    re.compile(r"\benv\b[^;&|\n]*\s(-u\s*|--unset[=\s]+)(\$|[^\s$]*[{*?%])"),
    re.compile(r"\b(export|declare|typeset)\b[^;&|\n]*\s(-n|\+x)\b[^;&|\n]*\s(\$|[^\s$]*[{*?%])"),
    re.compile(r"\bexec\s+-\w*c"),  # bash's own empty-environment exec
)
ENGINE_VARS = r"(ZOUJ_SDLC_LIB|ZOUJ_SDLC_DEV)"  # 0053 contract 8: which engine judges the agent's calls
ENGINE_VAR_RES = (  # read with quotes and backslashes removed, and only when the text names one of them
    # a prefix, a standalone assignment, `env NAME=`, `env -S`, and `NAME[0]=`, which sets NAME
    re.compile(rf"(?<![\w$]){ENGINE_VARS}(\[[^\]\n]{{0,64}}\])?\+?="),
    re.compile(rf"\bunset\b[^;&|\n]*\b{ENGINE_VARS}\b"),
    re.compile(rf"(\s-u\s*|--unset[=\s]+){ENGINE_VARS}\b"),
    # a name after `$` or `${` is only read, `export FOO=$NAME` (0053 review round 3)
    re.compile(rf"\b(export|declare|typeset|readonly|local)\b[^;&|\n]*(?<!\$)(?<!\$\{{)\b{ENGINE_VARS}\b"),
    re.compile(rf"\bprintf\s+(-\S+\s+)*-v\s*{ENGINE_VARS}\b"),
    re.compile(rf"\b(read|mapfile|readarray|getopts)\b[^;&|\n]*\s{ENGINE_VARS}\b"),
    re.compile(rf"\$\{{{ENGINE_VARS}:?="),  # ${NAME:=value} assigns (0053 review L-1), as a loop's variable does
    re.compile(rf"\b(for|select)\s+{ENGINE_VARS}(\s+(in|do)\b|\s*[;\n])"),
)
DECLARE_PRINTS = re.compile(r"[ \t]+-[a-zA-Z]*[fFp]")  # declare/typeset: functions, or a listing; nothing is set
DECLARE_AFTER = frozenset(  # a command may follow these words
    "then do else while until if elif coproc time command builtin eval exec env sudo nohup nice ! {".split()
)
TEXT_RUNNERS = frozenset(SHELLS) | {"busybox", "su", "runuser", "flock", "script"}  # `-c TEXT` runs TEXT


class _Simple:
    """What `_declarations` knows of the simple command it is reading: whether a shell or `env` is in it, whether it
    has a heredoc or reads a pipe, its declaration word, and the words whose text it runs."""

    def __init__(self, piped=False):
        self.shell = self.env = self.heredoc = self.declared = self.runs = False
        self.piped, self.text = piped, []

    def word(self, t, base):
        """Read a word; the text a shell's -c, `eval`, `trap` or `env -S` runs is collected in `text`."""
        if self.runs:
            self.text.append(" " + t)
            return
        m = re.match(r"-\w*?c", t) if self.shell else re.match(r"-S|--split-string=?", t) if self.env else None
        if m or t in ("eval", "trap"):
            self.runs = True
            self.text.append(t[m.end() :] if m else "")
        self.shell = self.shell or base in TEXT_RUNNERS or t in ("source", ".")
        self.env = self.env or base == "env"


def _declarations(text):
    """([(word, where its operands start in `text`)] for each declaration word that stands where a command starts, the
    texts that a shell in `text` runs). The words come from the dump scan's lexer, which knows quotes, comments and
    heredocs (0053 review round 5): an `export` in a message, a search or another language's file isn't a command."""
    from ..core.rules import bash as lexer  # here: only a command that may declare a computed name pays for it

    ends, spots, nested, stack, cur, heredoc = {}, [], [], [], _Simple(), False
    toks = lexer._lex(text, ends)
    for i, (kind, t, _quoted) in enumerate(toks):
        before = toks[i - 1] if i else ("o", ";", False)
        if kind == "r":
            cur.heredoc = cur.heredoc or t in ("<<", "<<-")
            heredoc = heredoc or cur.heredoc
        elif kind == "w":
            cur.word(t, t.rsplit("/", 1)[-1])
            starts = before[0] == "o" or before[1] in DECLARE_AFTER or re.match(r"\w+\+?=", before[1])
            if starts and t in DECLARE and not cur.declared:
                cur.declared = True
                spots.append((t, ends[i]))
        if cur.shell and (cur.heredoc or cur.piped and heredoc):  # its body is a script: the lines after the first
            nested.append(text.partition("\n")[2])
            heredoc = cur.heredoc = False
        if kind != "o":
            continue
        inner = stack[-1][0] if stack else ""
        if t == "(" or t == "`" and inner != "`":
            stack.append((t, cur))
            cur = _Simple()
        else:
            nested.append("".join(cur.text))
            if t in ")`" and inner == ("(" if t == ")" else "`"):
                cur = stack.pop()[1]
                if cur.runs:
                    cur.text.append("$")  # what the substitution gives isn't known
            else:
                cur = _Simple(piped=t == "|")
    nested += ["".join(c.text) for c in (cur, *(c for _t, c in stack))]
    return spots, [t for t in nested if t]


def _names_computed(cmd, i):
    """Whether an operand from `cmd[i]` to the end of the simple command has a computed name: `$`, a backquote, `{`,
    `*`, `?` or `%` before its `=`. Read as written, so a computed or quoted value (`A="b $c"`) isn't a name."""
    # `open_`: (what closes it, inside double quotes) for each quote, $( ), ${ } and ` ` around the character.
    # `name`: still before the word's `=`, where only a quote can be open, as the others make the name computed.
    open_, name, n = [], True, len(cmd)
    while i < n:
        c = cmd[i]
        closes, quoted = open_[-1] if open_ else ("", False)
        if closes == "'":
            if c == "'":
                open_.pop()
            elif name and c in "$`{*?%":
                return True
            elif c == "=":
                name = False
        elif c == "\\":
            i += 1  # the escaped character itself; a line continuation is a space
            c = cmd[i] if i < n else ""
            if name and c and c in "$`{*?%":
                return True
            name = name and c != "="
        elif name and c in "$`{*?%":
            return True
        elif c == closes:
            open_.pop()
        elif name and c == "=":  # also inside quotes: `export "A=$x"`
            name = False
        elif c == "`":
            open_.append(("`", False))
        elif c == "$" and cmd[i + 1 : i + 2] in ("(", "{"):
            i += 1
            open_.append((")", False) if cmd[i] == "(" else ("}", quoted))
        elif c == '"':
            open_.append(('"', True))
        elif c == "'" and not quoted:
            open_.append(("'", False))
        elif c == "(" and closes == ")":
            open_.append((")", False))
        elif open_:
            pass
        elif c in " \t":
            name = True
        elif c in ";&|()<>\n" or c == "#" and cmd[i - 1] in " \t":
            break
        i += 1
    return False


def _computed_declaration(cmd):
    """Whether `export`, `declare`, `typeset`, `readonly` or `local` is given an operand whose *name* is computed (0053
    contract 8), so it could be one of ENGINE_VARS: in `cmd`, or in the text a shell in it runs. That text is at most
    four times the command (and 4 KiB), as in the dump scan; past it the guard stops (ScanBounded)."""
    budget, work = 4 * len(cmd) + 4096, [cmd]
    while work:
        text = work.pop()
        secret_scan._check_time(_deadline(), text[:40])
        bare = re.sub(r"\\\n|[\\'\"]", "", text)
        if not any(w in bare for w in DECLARE) or not re.search(r"[$`{*?%]", bare):
            continue
        spots, nested = _declarations(text)
        for word, start in spots:
            secret_scan._check_time(_deadline(), text[start : start + 40])
            if not (word in ("declare", "typeset") and DECLARE_PRINTS.match(text, start)) and _names_computed(text, start):
                return True
        budget -= sum(len(t) + 1 for t in nested)
        if budget < 0:
            raise errors.ScanBounded(text[:40], "4 times the command's length of nested shell text")
        work += nested
    return False


def _sets_engine_var(cmd, plain):
    """G-ENV-06 (0053 contract 8): the command sets or clears a variable that chooses the engine."""
    named = "ZOUJ_SDLC_" in plain and any(r.search(plain) for r in ENGINE_VAR_RES)
    return named or _computed_declaration(cmd)


def _plugin_engine_sh(plain, cwd):
    """True when the command may run the plugin's hooks/engine.sh (0007 r8-r12). It fails closed. A script run with
    an engine event as its first argument (`prompt`, `pre-bash`, …), or named engine.sh, runs only when its path is
    literal and, from the cwd and every `cd`/`pushd` before it, resolves to an existing file that is neither the
    plugin's nor byte-equal to it. A bare name with no `/` before an event is a PATH command (`make prompt`). The
    plugin's directory, a variable, a glob, `popd`, `cd -`, a bare `cd`, `CDPATH`, `env -C` or an unknown home counts
    as the plugin's; so does any name that could expand to engine.sh (`engine.s?`)."""
    ours_path = _resolved(PLUGIN_ROOT / "hooks" / "engine.sh")
    try:
        ours = ours_path.read_bytes()
    except OSError:
        ours = None
    home = str(Path.home())
    if plain.count("engine.sh") > ENGINE_MENTIONS:  # 0025 S16: each mention resolves a path
        raise errors.ScanBounded("engine.sh", ENGINE_MENTIONS_LIMIT)
    cds, ends, bases, elsewhere = [], [], [Path(cwd)], []  # read on the first mention, once (0025 S16): one forward
    # pass over the cds, bases[k] the directory after the first k (None once one is unknown), extended on demand

    def step(base, c):
        """The directory after cd/pushd/popd `c` from `base`; None when the parser can't know it."""
        if base is None:
            return None
        args = [w for w in c.group("args").split() if w != "--" and not CD_OPTION_RE.match(w)]
        args = [w for w in args if not re.match(r"^[0-9]*[<>]", w) and w not in ("/dev/null",)]
        if c.group("cmd") == "popd" or not args or args[0].startswith(("-", "+")):
            return None  # back to a directory the parser didn't see
        d = re.sub(r"^\$(HOME\b|\{HOME\})", lambda _: home, args[0])
        if UNREADABLE_PATH_RE.search(d):
            return None
        try:
            d = Path(d).expanduser()
        except RuntimeError:  # an unknown ~user
            return None
        if len(os.fsencode(str(base))) + 1 + len(os.fsencode(str(d))) >= PATH_BYTES:
            raise errors.ScanBounded(args[0][:80], PATH_LIMIT)
        return base / d

    def base_at(start):
        """The directory a mention at `start` runs in: every cd that ends before it, as `plain[:start]` reads them."""
        if not elsewhere:
            cds.extend(DIR_CMD_RE.finditer(plain))
            ends.extend(c.end() for c in cds)
            elsewhere.append(bool(DIR_ELSEWHERE_RE.search(plain)))
        k = bisect.bisect_right(ends, start)
        while len(bases) <= k:
            bases.append(step(bases[-1], cds[len(bases) - 1]))
        base = bases[k]
        if k < len(cds) and cds[k].start() < start:  # a cd cut by the mention: read as plain[:start] reads it
            cut = DIR_CMD_RE.match(plain, cds[k].start(), start)
            if cut:
                base = step(base, cut)
        return base

    def ours_or_unreadable(path, start):
        secret_scan._check_time(_deadline(), path)  # per mention (0025 S16)
        if UNREADABLE_PATH_RE.search(path):
            return True
        try:
            base = base_at(start)
            if elsewhere[0]:  # CDPATH, env -C: a directory the parser can't follow
                return True
            if base is None:
                return True
            target = _resolved(base / Path(path).expanduser())
            return target == ours_path or not target.is_file() or same_as_ours(target)
        except (OSError, RuntimeError):  # an unknown ~user, an unreadable file: refuse as the plugin's
            return True

    def same_as_ours(target):  # sizes first, so a large file isn't read on every Bash call (r13)
        return ours is not None and target.stat().st_size == len(ours) and target.read_bytes() == ours

    for m in SHELL_RUN_RE.finditer(plain):  # r13: every word a shell or source is given, options or not
        words, script_seen, skip = m.group("rest").split(), False, False
        for word in words:
            word = re.sub(r"^[0-9]*[<>]+", "", word)
            if skip:  # an option's own argument (`-O extglob`, `--rcfile f`)
                skip = False
                continue
            if not word or word.startswith(("-", "+")) and "/" not in word:
                skip = word in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
                continue
            script = not script_seen  # r15: the first non-option word is the script (or `-c`'s command)
            script_seen = True
            name = word.rsplit("/", 1)[-1]
            if name == "engine.sh":  # resolved from the cwd and any cd before it; fails closed
                if ours_or_unreadable(word, m.start("rest")):
                    return True
                continue
            if re.search(r"[$`*?\[{]", name):  # r14: a name that could expand to engine.sh
                pattern = re.sub(r"\{[^}]*\}", "*", re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$\w*|`[^`]*`", "*", name))
                literal = re.sub(r"[*?]|\[[^\]]*\]", "", pattern)
                if fnmatch.fnmatchcase("engine.sh", pattern) and (  # any length only at the script position (r15)
                    len(literal) >= 4 or script and (PLUGIN_DIR_RE.search(word) or "$" in word[: -len(name) or None])
                ):
                    return True
                continue
            try:  # a literal path, or a bare name read from the cwd first (`bash run prompt`, run -> ours)
                target = _resolved(Path(cwd) / Path(word).expanduser())
                if target.is_file() and (target == ours_path or same_as_ours(target)):
                    return True
            except (OSError, RuntimeError):
                continue
    for m in ENGINE_EVENT_RE.finditer(plain):  # r12: the event decides, not the name
        path = m.group("path")
        if not m.group("sh") and "/" not in path and not UNREADABLE_PATH_RE.search(path) and path != "engine.sh":
            continue  # a command found on PATH; the plugin's hooks directory is never on it (not after a shell, r13)
        if ours_or_unreadable(path, m.start("path")):
            return True
    for m in ENGINE_SH_RE.finditer(plain):
        path = m.group("path")
        name = path.rsplit("/", 1)[-1]
        if name != "engine.sh":  # r11: a name with a glob or variable that could expand to engine.sh is ours
            pattern = re.sub(r"\{[^}]*\}", "*", re.sub(r"\$\{[^}]*\}|\$\([^)]*\)|\$\w*", "*", name))
            literal = re.sub(r"[*?]|\[[^\]]*\]", "", pattern)
            if fnmatch.fnmatchcase("engine.sh", pattern) and (  # r15: a bare `*` in the plugins directory isn't
                len(literal) >= 4 or (PLUGIN_DIR_RE.search(path) and literal)
            ):
                return True
            continue
        if ours_or_unreadable(path, m.start("path")):
            return True
    return False


def _dynamic_engine_call(cmd, plain):
    """Per simple command: a command word the parser can't read (`$s`, `${s}lc`, a glob/brace like `bin/sdl?`, after
    wrappers, keywords and assignments) whose first argument is a human-only subcommand, or is itself dynamic while
    a human-only word is assigned somewhere (`x=approve; $s $x`). Also text piped or sourced into a shell."""
    if not HUMAN_WORD_RE.search(plain):
        return False
    if SHELL_FED_RE.search(plain) and re.search(rf"([$`?*\[{{]\S*|sdl\S*)\s+{HUMAN_SUBS}\b", plain):
        return True
    human = re.compile(rf"^{HUMAN_SUBS}$")
    assigned = re.search(rf"\w+={HUMAN_SUBS}\b", plain)
    for words, _ in segments(tokenize(cmd)):
        i = 0
        while i < len(words) and (
            words[i] in WRAPPER_WORDS
            or re.match(r"^[A-Za-z_]\w*=", words[i])
            or re.match(r"^python[\d.]*$", Path(words[i]).name)
            or (  # options of a wrapper or of python (`python3 -I bin/sdl? hook`, 0007 r11)
                i
                and words[i].startswith("-")
                and (
                    words[i - 1] in WRAPPER_WORDS
                    or re.match(r"^python[\d.]*$", Path(words[i - 1]).name)
                    or words[i - 1].startswith("-")
                )
            )
        ):
            i += 1
        if i + 1 < len(words) and Path(words[i]).name in SHELLS and re.search(r"[$`?*\[{]", words[i + 1]):
            i += 1  # `sh "$(command -v sdlc)" approve`
        head = [] if i >= len(words) else [words[i]] if re.match(r"^(\$\(|`)", words[i]) else words[i].split()
        if not head or not re.search(r"[$`?*\[{]", head[0]):
            continue
        rest = head[1:] + words[i + 1 :]  # `eval "$s approve …"` keeps its words in one token
        first = next((w for w in rest if not w.startswith("-")), "")
        if human.match(first) or (assigned and re.search(r"[$`]", first)) or re.search(r"\$[@*]|\$\{\w+:?[-=]", first):
            return True
    return False


COPY_WORDS = {"cp", "install", "rsync", "ln", "mv", "scp", "cat", "tee"}  # ENGINE_RES[7] and [8]'s command words
ENGINE_WORD_RE = re.compile(r"\bbin/sdlc\b|\bsdlc_engine\b")
COPY_OPAQUE_RE = re.compile(r"[$`*?\[{]")
COPY_DEVICES = {"/dev/null", "/dev/tty"}  # standard devices, read as in the project for this rule only
COPY_PLAIN_WRAPPERS = {"command", "builtin", "exec", "nohup", "time", "sudo", "doas"}  # read only when bare
FED_WORDS = SHELLS | {"source", ".", "eval"}


def _copy_in_project(cmd, plain, cwd, session):
    """True when a command that only ENGINE_RES[7]/[8] match keeps every engine path inside the session project
    (0052 S10, spec contract 9): every `bin/sdlc`/`sdlc_engine` word and every operand, target-directory value and
    redirect target of each copy command read lexically from the cwd lies inside `session`; no `cd`, `pushd`,
    `popd`, `CDPATH` or `env -C`; no shell, `source`, `.` or `eval` fed by a pipe, a heredoc, a here-string or `-c`.
    Stricter than the contract where it can't read a copy's operands: a copy word that isn't its simple command's
    command word (`find -exec cp`, `xargs cp`, `<(cp …)`, `timeout 5 cp`) refuses, and so does a mention word
    holding whitespace or a shell operator: a command string another program runs (`ssh h 'cp …'`, `parallel`,
    `flock -c`, `script -c`, `watch`; review round 1, F-3), interpreter code given by `-c`, `-e` or a here-string
    included. A heredoc body is dropped before this reading, so a program given one is judged without it: an
    interpreter's (`python3 - <<'EOF'`) can still copy the engine out (review round 1, F-4, left open: AC-4 lifts a
    heredoc script that edits the project's engine files); ENGINE_RES[9] still reads it."""
    if session is None or DIR_CMD_RE.search(plain) or DIR_ELSEWHERE_RE.search(plain) or SHELL_FED_RE.search(plain):
        return False
    s = str(session)
    home = str(_resolved(Path.home()))
    if s == "/" or home == s or home.startswith(s.rstrip("/") + "/") or not (Path(s) / ".git").exists():
        return False  # no project: `/`, the home directory or above it, or no repo
    base = str(_resolved(Path(cwd)))

    def inside(w):
        if not w or COPY_OPAQUE_RE.search(w) or w.startswith("~") or ":" in w or ".." in w.split("/"):
            return False
        if w in COPY_DEVICES:
            return True
        p = os.path.normpath(w if w.startswith("/") else os.path.join(base, w))
        return p == s or p.startswith(s.rstrip("/") + "/")

    def mention_inside(w):
        if re.search(r"[\s;&|<>()]", w):  # a command string another program runs (`ssh h 'cp …'`): not a path
            return False
        if w.startswith("-"):  # an option's value: `--opt=path`; any other option form can't be read
            return "=" in w and inside(w.split("=", 1)[1])
        return inside(w)

    for words, redirs in segments(tokenize(cmd)):
        names = [Path(w).name for w in words]
        if any(n in FED_WORDS for n in names) and (
            "eval" in names or "<<" in cmd or any(re.match(r"^-\w*c", w) for w in words)
        ):
            return False  # a shell given a heredoc, a here-string or -c
        mentions = [w for w in words + redirs if ENGINE_WORD_RE.search(w)]
        if not mentions:
            continue
        if not all(mention_inside(w) for w in mentions):
            return False
        i = 0
        while i < len(words) and (words[i] in COPY_PLAIN_WRAPPERS or re.match(r"^[A-Za-z_]\w*=", words[i])):
            i += 1
        if any(n in COPY_WORDS for k, n in enumerate(names) if k != i):
            return False  # a copy run by another program, or one whose operands it can't place
        if i >= len(words) or names[i] not in COPY_WORDS:
            continue
        operands = False  # after `--`
        for w in words[i + 1 :]:
            if not operands and w == "--":
                operands = True
            elif not operands and w.startswith("--"):
                name, eq, value = w.partition("=")
                if eq and len(name) >= 3 and "--target-directory".startswith(name) and not inside(value):
                    return False
            elif not operands and w.startswith("-") and w != "-":
                t = w.find("t", 1)  # `-t DIR` (its value is the next word) or `-tDIR`, `-at/DIR`
                if t > 0 and w[t + 1 :] and not inside(w[t + 1 :]):
                    return False
            elif not inside(w):
                return False
        if not all(inside(r) for r in redirs):
            return False
    return True


GIT_CONFIG_ENV_RE = re.compile(r"^GIT_CONFIG(_GLOBAL|_SYSTEM)?=")
# a real uninstall is human-only; its --dry-run is open to anyone (group 3: the rest of that simple command)
UNINSTALL_RE = re.compile(r"(^|[\s;&|(/])sdlc\s+(-\S+\s+)*uninstall\b([^;&|\n]*)")
# 0054: unbinding one of these removes the files that make the harness call the guards. F5 adds claude.
GUARDED_HARNESSES = {"codex": "Codex", "opencode": "OpenCode"}
UNBIND_WORD_RE = re.compile(r"\n|[;&|<>]+|[^\s;&|<>]+")
UNBIND_NAMED_RE = re.compile(r"(codex|opencode)\b")
UNBIND_SDLC_RE = re.compile(r"(?<![\w.-])sdlc[)`}]*$")  # `sdlc`, a path to it, `$(which sdlc)`
# from here on, a word can expand to anything (`~`, `~-`: to a value the command can set)
UNBIND_OPAQUE_RE = re.compile(r"[$`{\[]|[@!+?*]?\(|^~[^/]*$")
UNREADABLE_WORD_RE = re.compile(r"[$`*?\[{]")
UNBIND_FD_RE = re.compile(r"\d+|\{\w+\}")  # a descriptor, when a redirect follows at once
# `<<<"" codex`: without its quotes the next word would be read as the target
EMPTY_HERE_RE = re.compile(r"""(<<[<-]?[ \t]*)(?:\\*"\\*"|'')""")
INNER_SUBST_RE = re.compile(r"\$\([^()]*\)|`[^`]*`")
# 0055: the hidden forms of the five human-only subcommands, read by 0054's recogniser
HUMAN_FORM = "human-only"  # `_unbinds`'s answer for one of them; never a harness name
HUMAN_SUB_RE = re.compile(rf"\b{HUMAN_SUBS}\b")
ARRAY_FD_RE = re.compile(r"\{\w+\[.*\]\}")  # `{a[0]}>f`: an array element as the redirect's descriptor
# a here-string or heredoc word made only of quotes and backslashes: empty once the shell reads it
EMPTY_WORD_RE = re.compile(r"""(<<[<-]?[ \t]*)[\\'"]+(?=[\s;&|<>)]|$)""")
# 0056: `prompt`, and a word that could expand to a subcommand, after a hidden `sdlc`
# not in HUMAN_SUBS: that one is also read across lines and after `$x`, where `prompt` is an everyday word
HIDDEN_SUBS = ("approve", "close", "unlock", "hook", "legacy-approvals", "prompt")
PROMPT_RE = re.compile(r"\bprompt\b")
MAYBE_SUB_RE = re.compile(r"\bprompt\b|[$`]")  # without one of these, the two readings of 0056 can't answer
LITERAL_RE = re.compile(r"[^$`{\[?*(]*")  # a word up to the first character that can expand
START_WORDS = frozenset("then do else while until if elif coproc ! {".split())  # the next word starts a command
# after one of these any later word may start one: `coproc NAME { …` too, but not a keyword (0056 review round 1)
RUNNERS = (WRAPPER_WORDS - START_WORDS) | TEXT_RUNNERS | {"chroot", "coproc"}
SETS_RE = re.compile(r"\w+(?:\[|\+?=)")  # `A=`, `A+=`, `A[0]=`: an assignment, a command may follow it
PART_RE = re.compile(r"\$\(|[][()`]|(?:[^][()`$]|\$(?!\())+")  # a bracket or a backquote, or the text between two


def _unbind_name(word):
    """The guarded harness `word` names, `<harness>` when it could expand to one, else "" (0054 contract 1, step 5)."""
    m = UNBIND_NAMED_RE.match(word)
    if m:
        return m.group(1)
    head = UNBIND_OPAQUE_RE.split(word, maxsplit=1)
    glob = re.sub(r"\*+", "*", head[0] + ("*" if len(head) > 1 else ""))
    # 17: the longest useful pattern, a star around each letter of `opencode`; it also bounds fnmatch
    if not re.search(r"[*?]", glob) or len(glob) > 17:
        return ""
    return "<harness>" if any(fnmatch.fnmatchcase(h, glob) for h in GUARDED_HARNESSES) else ""


def _could_be_sub(word):
    """Whether `word` holds a `$` or a backquote and could expand to one of HIDDEN_SUBS (0056 contract 1, step 4)."""
    if "$" not in word and "`" not in word:
        return False
    head = LITERAL_RE.match(word).group()
    return any(s.startswith(head) for s in HIDDEN_SUBS)


def _unbind_scan(text, named, split=False):
    """One forward pass over the words of `text` (0054 contract 1, steps 3 to 5, and review round 1). `named`: the
    command names `sdlc` or a guarded harness somewhere, which an unreadable command word with an unreadable harness
    needs. HUMAN_FORM for one of the five subcommands after `sdlc` itself, when no harness is found (0055), and, on the
    same line, for `prompt` or a word that could expand to one of the six (0056). `split`: a line end of `text` may be a
    continuation, so it starts no command; the joined reading shows the real ones."""
    word = ""  # the command word, `unbind` may be next: "sdlc", "dash" after its lone `-`, or "dynamic" (unreadable)
    unbind = ""  # the command word of the `unbind` just read, the harness is next
    human = ""  # `sdlc` and one of the six were read; the scan goes on, as an unbind has its own message
    target = False  # the next word is a redirect's target
    # 0056, all about the innermost open substitution, subshell or array:
    # `sdlc` was just read on this line: "any" (both readings), "name" (`prompt` only), "inner" (neither: a substitution
    # that gives an argument, but one around it can stand where a command starts) or ""
    near = ""
    seen = False  # `sdlc` stood before an operator or a line end: `$(which sdlc | head -1)`
    first, runner = True, False  # a command starts at the next word; or at any, after a wrapper or a shell
    # each open one: what closes it, whether its words are data (`A=(`, `A[`), whether it is a substitution where a
    # command starts, and `first`, `runner`, `near` and `seen` as they stand after the word it is in
    opened = []
    for m in UNBIND_WORD_RE.finditer(text):
        w = m.group()
        control = w != "\n" and w[0] in ";&|<>" and not re.match(r"&?[<>]", w)
        if control or w == "\n":
            seen = seen or near != ""
            while opened and opened[-1][1] and (";" in w or opened[-1][0] == "]"):  # an array may span lines, or hold `&`
                seen = opened.pop()[-1]
            near, runner = "", False
            first = not (opened and opened[-1][1] or split and w == "\n")
        if w == "\n":  # after `sdlc` a newline is a space, as in ENGINE_RES; after `$x` it ends the match
            word = "" if word == "dynamic" else word
            continue
        if w[0] in ";&|<>":
            target = "<" in w or ">" in w
            if control:
                word = unbind = ""
            elif word == "dynamic":
                word = ""
            continue
        if not target:
            if text[m.end() : m.end() + 1] in ("<", ">") and (
                UNBIND_FD_RE.fullmatch(w) or not unbind and ARRAY_FD_RE.fullmatch(w)
            ):  # after `unbind`, `{a[0]}` stays a name the guard can't read
                continue
            if near in ("any", "name") and PROMPT_RE.match(w) or near == "any" and _could_be_sub(w):
                human = HUMAN_FORM
        kind = "sdlc" if UNBIND_SDLC_RE.search(w) else "dynamic" if UNREADABLE_WORD_RE.search(w) else ""
        fresh, skip, before, kept = True, target, "", ""  # `kept`: `near` after this word, if the word gives no `sdlc`
        for part in PART_RE.finditer(w):
            p, starts = part.group(), False
            if fresh:  # a word of the innermost one starts here; a redirect's target changes nothing
                starts = not skip and (first or runner)
                kept = near if skip or p[0] == "-" and w != "-" else ""
                if not skip and not (first and SETS_RE.match(w, part.start())):
                    runner = runner or first and p.rsplit("/", 1)[-1] in RUNNERS
                    first = first and p in START_WORDS
                fresh = skip = False
            if opened and p == opened[-1][0]:
                _, _, begun, first, runner, kept, was = opened.pop()
                near, seen = "any" if begun and (near or seen) else kept or ("inner" if near or seen else ""), was
            elif p in ("$(", "(", "`") or p == "[" and first and before.isidentifier():
                data = p == "[" or p == "(" and before.endswith("=")
                closer = {"[": "]", "`": "`"}.get(p, ")")
                opened.append((closer, data, starts and p != "(", first, runner, kept, seen))
                near, seen, first, runner, fresh = "", False, not data, False, True
            else:
                near = kept
                if UNBIND_SDLC_RE.search(p):  # not `$sdlc`, `${sdlc}` or `--name=sdlc`
                    near = "name" if p[-1] == "}" or p.endswith("$sdlc") or p[0] == "-" else "any"
            before = p
        if kind == "sdlc" and near in ("", "inner"):
            near = "name"
        if target:  # skipped, but `<(sdlc …)`, `<($s …)` and `<<<'sdlc …'` also start a command here
            word, target = word or kind, False
            continue
        if word == "sdlc" and HUMAN_SUB_RE.match(w):
            human = HUMAN_FORM
        if unbind:
            name = _unbind_name(w)
            if name and (unbind == "sdlc" or name != "<harness>" or named):
                return name
            unbind = ""
        if w == "unbind" and word:
            word, unbind = "", word
        elif named and word and re.match(r"unbind\$[\w{(]", w):  # `unbind${IFS}codex`
            return "<harness>"
        elif w == "-" and word == "sdlc":  # `sdlc - close the gap` is prose; `sdlc - unbind codex` stays refused
            word = "dash"
        elif kind == "sdlc" or not word or not w.startswith("-"):
            word = kind
    return human


def _unbinds(cmd, plain):
    """`codex`, `opencode` or `<harness>` (it can't be read) when the command unbinds a guarded harness (0054 contract 1),
    HUMAN_FORM when it only hides one of the human-only subcommands behind `sdlc` (contract 1 of 0055 and of 0056), else
    "". `plain` is `cmd` without quotes and backslashes, so nested `bash -c '…'` text shows, and so does a mention in
    a message or a search. Linear: at most eight readings, each one pass."""

    def may(text):
        return "unbind" in text or HUMAN_SUB_RE.search(text) or "sdlc" in text and MAYBE_SUB_RE.search(text)

    joined = cmd.replace("\\\n", "")
    if joined == cmd and not may(plain):
        return ""
    texts, human, split = [plain], "", ()
    filled = EMPTY_HERE_RE.sub(r"\1_", cmd)
    if filled != cmd:
        texts.append(re.sub(r"[\\'\"]", "", filled))
    if joined != cmd:  # joined too, never instead: `echo a\\⏎sdlc …` joins nothing in the shell
        split = tuple(texts)
        texts.append(re.sub(r"\\\n|[\\'\"]", "", filled))
        if any(  # `xargs \⏎ sdlc`: ENGINE_RES[6] reads one line of `plain`
            re.search(r"\bsdlc\b", part.partition("xargs")[2]) for part in re.split(r"[;&|\n]", texts[-1])
        ):
            if "unbind" in texts[-1]:
                return "<harness>"
            human = HUMAN_FORM if HUMAN_SUB_RE.search(texts[-1]) or PROMPT_RE.search(texts[-1]) else ""
    # 0055: an empty word in any spelling, once joined; added, as widening EMPTY_HERE_RE itself lost refusals
    texts.append(re.sub(r"[\\'\"]", "", EMPTY_WORD_RE.sub(r"\1_", joined)))
    for text in dict.fromkeys(texts):
        named = re.search(r"sdlc|codex|opencode", text)  # before a substitution's own words are dropped
        for reading in dict.fromkeys((text, INNER_SUBST_RE.sub("$", text))):
            found = _unbind_scan(reading, named, text in split) if may(reading) else ""
            if found and found != HUMAN_FORM:
                return found
            human = human or found
    return human


def _unbind_refusal(harness):
    """G-GATE-07 for `_unbinds`'s answer (0054 contract 2), with the command of the engine judging this call, never one
    read from the repository, `PATH` or the agent's text."""
    known = harness in GUARDED_HARNESSES
    shown = harness if known else f"'{harness}'"  # quoted: pasted as it is, unbind refuses it as unknown
    run = f"sdlc unbind {shown}"
    try:
        import sys

        from .. import engine_record, engine_roots  # here only, to word a refusal: no allowed call pays for it

        if sys.executable:
            engine = engine_record.Engine(sys.executable, engine_roots.engine_dir(), "")
            run = engine_record.engine_command("unbind", harness, engine=engine)
    except Exception:  # noqa: BLE001 - the refusal stands without the exact command
        pass
    return _block(
        "G-GATE-07",
        f"`sdlc unbind {harness}` removes the files that make {GUARDED_HARNESSES.get(harness, 'that harness')} call "
        "these guards, so later sessions there would run unguarded; it is human-only."
        + ("" if known else " The harness name can't be read here, so it counts as codex or opencode."),
        ("" if known else "for claude or gemini, write the name out. Otherwise ")
        + "ask the human. If they want it, they run this in their own terminal, in the repository to unbind: "
        f"{run}. If the command only mentions it, leave out `sdlc` or the harness name, or write the text with the "
        "Edit/Write tool.",
    )


# 0057: a hook launcher's prompt event, run by hand
PROMPT_EVENT = "user-prompt-submit"
LAUNCHER_TOKEN_RE = re.compile(r"\n|\s|[;&|]+|\(\)|[<>$]?\(|[<>]+[&|]?|[)`$]|[^\s;&|<>()`$]+")
SCRIPT_RUNNERS = SHELLS | {"source", "."}
SETTERS = frozenset("alias declare export local readonly typeset".split())  # the next word may be an assignment
LIST_MARK_RE = re.compile(r"\*+|\*+[^*/$?\[{]+\*+|\[[^]/$]*\]")  # `*`, `**Codex**`, `[0057]`: text, not a script
QUOTED_RE = re.compile(r"""\\.|"(?:\\.|[^"\\\n])*"|'[^'\n]*'""")


def _quotes_as_words(text):
    """`text` with every quoted string or character as one word: `A='a b' ./x`, `"./my dir/x.sh"`, `A=a\\ b ./x`. Read
    besides the text without its quotes, never instead, as a string may be commands (`bash -c '…'`)."""
    return QUOTED_RE.sub(lambda m: re.sub(r"[\s;&|<>()]", "_", m.group()), text)


# `-c`, `-xc`; bash also takes these long options with one dash
SHELL_TEXT_RE = re.compile(r"-(?!(?:norc|rcfile|restricted|protected)\b)\w*c")
# after one of these, which take no name of their own, the first word that is no option, value, number or assignment is
# the command, and what follows is no script: `time grep docs/x user-prompt-submit` (but `flock f ./x …`)
PLAIN_WRAPPERS = frozenset("builtin command env exec ionice nice nohup setsid stdbuf sudo time timeout xargs".split())
WRAPPER_VALUE_RE = re.compile(r"-.*|\.?\d.*|\w+\+?=.*", re.S)


class _Words:
    """The words of one simple command, as `_launcher_scan` reads them, and those of each substitution inside it."""

    def __init__(self, opener=""):
        self.opener = opener  # what opened this level: `(`, `$(`, `<(`, `>(` or a backquote
        self.word = ""
        self.reset()

    def reset(self):
        """A command starts at the next word."""
        # or at any, after a wrapper ("plain" after one of PLAIN_WRAPPERS); "-c": at the first that is no option
        self.start, self.runner = True, False
        self.option = False  # the word before, after a wrapper, was an option whose value may be this one
        self.shell, self.command = False, ""  # in a shell's arguments; the command word, when it was the last word read
        self.maybe = False  # the command word can't be read, so it may be a shell, and only options followed it
        self.target = False  # the next word is a redirect's target
        self.python = False  # the last wrapper was python
        self.sourced = False  # the next word is the script that `.` or `source` reads

    def end(self):
        """The current word is complete: whether it is PROMPT_EVENT, given to a script or to a shell."""
        w, self.word = self.word, ""
        if not w:
            return False
        if self.target:
            self.target = False
            return False
        bare = w.rstrip(")}")
        command, self.command = self.command, ""
        option, self.option = self.option, bool(re.fullmatch(r"-[A-Za-z]+|--[\w-]+", w))
        if bare.lstrip("$") == PROMPT_EVENT and (  # `$'user-prompt-submit'` without its quotes
            self.shell or "/" in command or UNREADABLE_WORD_RE.search(command)
        ):
            return True
        if self.runner == "-c":
            if w[0] == "-":
                return False
            self.runner = False
        name = bare.rsplit("/", 1)[-1]
        if self.shell:
            if SHELL_TEXT_RE.match(w):  # the text it runs comes next
                self.start, self.runner, self.shell = True, "-c", False
        elif w == "{":  # also after `function f`
            self.reset()
        elif not (self.start or self.runner):
            if self.maybe and w[0] != "-":  # `$SHELL x.sh user-prompt-submit`
                self.maybe = False
                self.command = "./" + w if "/" in w or w.endswith(".sh") else ""
        elif self.start and SETS_RE.match(w):
            self.command = w.partition("=")[2]  # `c='./x user-prompt-submit'; $c`
            self.maybe = self.command.rsplit("/", 1)[-1] in SCRIPT_RUNNERS  # `c='sh x.sh user-prompt-submit'; $c`
        elif self.start and (name in START_WORDS or name in SETTERS or self.maybe and w[0] == "-"):
            pass
        elif self.sourced:
            if w[0] != "-":  # not the `==` of jq's `select(. == "user-prompt-submit")`
                self.start = self.sourced = False
                self.command = "./" + w if re.search(r"[\w$`]", w) else ""
        elif w in (".", "source"):
            self.sourced = self.start  # not in `time find . …`
            self.command = ""
        elif name in SCRIPT_RUNNERS:
            self.start, self.shell = False, True
        elif name in RUNNERS or re.fullmatch(r"python[\d.]*", name):
            plain = name in PLAIN_WRAPPERS or name not in RUNNERS
            self.runner = "plain" if plain and self.runner in (False, "plain") else True
            self.python = name not in RUNNERS
        elif self.python and w == "-m":  # a module and its arguments
            self.reset()
            self.start = False
        else:
            if self.runner == "plain" and not (
                option or WRAPPER_VALUE_RE.fullmatch(w) or UNREADABLE_WORD_RE.search(w)
            ):
                self.runner = False
            self.start, self.command = False, "" if w in ("[", "[[") or LIST_MARK_RE.fullmatch(w) else w
            if w[-1] in ",:":  # `open('docs/x', 'user-prompt-submit')`, `"docs/x": "user-prompt-submit"`
                self.command = ""
            if self.maybe and w.endswith(".sh"):
                self.command = "./" + w
            self.maybe = bool(UNREADABLE_WORD_RE.search(self.command))
        return False


def _launcher_scan(text):
    """Whether a script in `text` is given PROMPT_EVENT as its first argument, or a shell as any (0057 contract 1): one
    forward pass. A script: a command word with a `/`, or one the guard can't read. A substitution is read as commands
    of its own, and as `$` in the word it stands in; brackets as `_`. Quotes are gone, so a bracket may be only text:
    one that is never closed just starts a command."""
    levels, brackets = [_Words()], 0  # the open levels; how many of them a `)` closes
    for m in LAUNCHER_TOKEN_RE.finditer(text):
        t, now = m.group(), levels[-1]
        before, after = text[m.start() - 1 : m.start()], text[m.end() : m.end() + 1]
        if t == "`":
            closes = now.opener == "`" and (not after or after.isspace() or not before.isspace())
        else:
            closes = t == ")" and brackets > 0
        if t[0] in "\n;&|" or t == "()":  # an operator, a line's end, or `f()`, before a function's body
            if now.end():
                return True
            if t != "&" or after not in ("<", ">"):  # `&>f` is a redirect
                now.reset()
        elif t.isspace():
            if now.end():
                return True
        elif closes:
            while True:  # also out of a backquote that `)` leaves open
                level = levels.pop()
                if level.end():
                    return True
                if t == "`" or level.opener != "`":
                    break
            brackets -= t == ")"
            levels[-1].word += "_" if level.opener == "(" else "$"
        elif t == "`" or t[-1] == "(":
            levels.append(_Words(t))
            brackets += t != "`"
        elif t[0] in "<>":
            if UNBIND_FD_RE.fullmatch(now.word):  # `2>f`, `{fd}>f`
                now.word = ""
            elif now.end():
                return True
            now.target = True
        else:
            now.word += t
    return any(level.end() for level in levels)


def _runs_prompt_event(cmd):
    """Whether the command runs a hook launcher's prompt event by hand, under any file name (0057 R-1): the launcher
    would take its input for what the human typed. Read as written and with its continuations joined, and each with its
    inner substitutions as one word, for a backquote the scan pairs otherwise; and with each quoted string as one."""
    joined = cmd.replace("\\\n", "")
    if PROMPT_EVENT not in re.sub(r"[\\'\"]", "", joined):
        return False
    for text in dict.fromkeys((cmd, joined, _quotes_as_words(joined))):
        text = re.sub(r"[\\'\"]", "", EMPTY_WORD_RE.sub(r"\1_", text))
        if PROMPT_EVENT in text and any(_launcher_scan(t) for t in {text, INNER_SUBST_RE.sub("$", text)}):
            return True
    return False


# 0057: the engine, started by its package's name
PIPX_RE = re.compile(r"(?<![\w.-])pipx(?:\.pyz)?(?P<closed>[)`}]*)(?=[ \t])")
# what may follow the name: versions and addresses, whatever they hold, and redirects, which look like versions
PIPX_VERSION = (
    r"[ \t]*(?:\([^()]*\)|(?:===?|~=|!=|@|[<>](?![<>(])=?)[ \t]*(?:\$\([^()]*\)|`[^`]*`|[^\s;&|<>()`])+)"
)
PIPX_NAME_RE = re.compile(
    rf"\$?zouj[-_.]+ai[-_.]+sdlc(?![\w./-])(?:\[[\w,. -]*\])?(?:{PIPX_VERSION})*", re.I
)
PIPX_WORD_RE = re.compile(r"[ \t]*((?:\$\([^()]*\)|`[^`]*`|[^\s;&|<>])+)")
PIPX_REDIRECT_RE = re.compile(r"[ \t]*(?:\d+|\{\w+\})?(?:&>>?|[<>]+[&|]?)[ \t]*[^\s;&|<>]*")
PIPX_FLAGS = frozenset(  # pipx 1.8.0's options that take no value; any other may take one (plan, stress test 2)
    "-- --no-cache --path --pypackages --system-site-packages --editable -e --fetch-missing-python "
    "-q --quiet -v --verbose --global".split()
)


def _pipx_end(text, i, seen):
    """Where the engine's name ends when `text[i:]`, after a `pipx`, is `[options] run [options] <name>`, else 0.
    Redirects are passed over. `seen`: where earlier searches in `text` stood, as from there they found no name."""
    run = value = False  # `run` was read; the next word may be an option's value
    end = 0
    while (i, run, value) not in seen:
        seen.add((i, run, value))
        m = PIPX_REDIRECT_RE.match(text, i)
        if m:
            i = m.end()
            continue
        m = PIPX_WORD_RE.match(text, i)
        if not m:
            return end
        name = run and PIPX_NAME_RE.match(text, m.start(1))
        if name:
            i = end = name.end()
            if not value:
                return end
            value = False  # perhaps only `--spec`'s: the program may follow
            continue
        w, i = m.group(1), m.end()
        if not run:
            run = w == "run"
            if not run and w[0] != "-":
                return 0
        elif w[0] == "-":
            value = "=" not in w and w not in PIPX_FLAGS
        elif w == "@":  # `zouj-ai-sdlc @ git+…`, a requirement with its address
            value = True
        elif value:
            value = False
        else:
            return end  # another program
    return end


def _pipx_readings(cmd):
    """`cmd` with each `pipx run … zouj-ai-sdlc` read as `sdlc`, which it starts (0057 contract 2): as written and with
    its continuations joined, without quotes and backslashes, and with each quoted string as one word; none when it has
    no such run. Only the program that `pipx run` starts is read so: elsewhere the name is a path, a repository or a
    package. One forward pass each."""
    out = []
    joined = cmd.replace("\\\n", "")
    if "pipx" not in re.sub(r"[\\'\"]", "", joined):
        return out
    for text in dict.fromkeys((cmd, joined, _quotes_as_words(joined))):
        text = re.sub(r"[\\'\"]", "", EMPTY_WORD_RE.sub(r"\1_", text))
        parts, done, seen = [], 0, set()
        for m in PIPX_RE.finditer(text):
            end = _pipx_end(text, m.end(), seen) if m.start() >= done else 0
            if end:
                parts += (text[done : m.start()], "sdlc", m.group("closed"), " ")
                done = end
        if parts:
            out.append(SPACE_RUN_RE.sub(_fold_newline_run, "".join(parts) + text[done:]))  # as `plain` is (0025)
    return list(dict.fromkeys(out))


def _fold_newline_run(m):
    r"""A whitespace run with three or more newlines keeps what comes before its first and after its last, with two
    newlines between: a single `\s` crosses neither, `\s+` crosses both, so no pattern reads them differently."""
    run = m.group()
    first, last = run.find("\n"), run.rfind("\n")
    return run if run.count("\n") < 3 else run[:first] + "\n\n" + run[last + 1 :]


def _human_only(cmd, plain, hook_sh, human_only, initialized_, copy=False):
    """G-GATE-06, G-ENV-02, G-GATE-07 on the command text, in every repo (0026 R-5, ADR 0004): what they protect
    may be another repo's gate, so where the session started says nothing about the risk. `copy`: only the copy
    and import patterns (ENGINE_RES[7..9]) matched, so the refusal says so (0052 S10, contract 9).
    0054: also an unbind of a harness whose hooks call the guards (`_unbinds`), with a message of its own.
    0055 and 0056: and the hidden forms of the six, with the generic one.
    0057: and a hook launcher's prompt event run by hand; what is refused after `sdlc` is after `pipx run` of it too."""
    if TRAILER_RE.search(plain) or (
        "AIOps-" in plain  # both alternatives need it; the scan is quadratic on one long word (0025 S17)
        and "Approval" in plain
        and re.search(r"\bgit\b", plain)
        and FORMAT_TRAILER_RE.search(plain)
    ):  # also printf- or variable-built
        return _block(
            "G-GATE-06",
            "approval commits are created only by a human approval.",
            "ask the human to approve in their terminal (`sdlc approve NNNN intent|spec|plan`; `sdlc where` prints "
            "the exact command).",
        )
    if any(r.search(plain) for r in ENV_RES):
        return _block(
            "G-ENV-02",
            "changing CLAUDECODE / CLAUDE_CODE_CHILD_SESSION (or clearing the environment) "
            "would let human-only commands run as the agent.",
            "leave the environment alone; human-only steps are run by the human.",
        )
    if _sets_engine_var(cmd, plain):
        return _block(
            "G-ENV-06",
            "the command sets or clears ZOUJ_SDLC_LIB or ZOUJ_SDLC_DEV, which would change which engine judges the "
            "agent's calls.",
            "leave them alone; the human sets ZOUJ_SDLC_LIB in their own terminal before starting the harness, or runs "
            "sdlc bind or sdlc repair from the engine they want (ZOUJ_SDLC_DEV is set only by make dev).",
        )
    pipx = _pipx_readings(cmd)  # 0057: `sdlc` under another name, for the checks on `sdlc` below
    uninstalls = (m.group(3) for text in (plain, *pipx) for m in UNINSTALL_RE.finditer(text))
    if any("--dry-run" not in rest.split("#", 1)[0].split() for rest in uninstalls):
        return _block(
            "G-GATE-07",
            "`sdlc uninstall` removes the workflow's files; it is human-only.",
            "preview it with `sdlc uninstall --dry-run`; the human runs the real uninstall in their own terminal.",
        )
    procedure = (
        "stop and ask the human: they type `Intent|Spec|Plan Approved NNNN` in the prompt, "
        "or run the command in their own terminal."
        if initialized_
        else "stop and ask the human: they type the command or phrase in the prompt themselves "
        "(`/zouj-ai-sdlc:setup solo|team` sets up this repo), or run it in their own terminal."
    )
    if _runs_prompt_event(cmd):
        return _block(
            "G-GATE-07",
            f"running a hook launcher's `{PROMPT_EVENT}` event by hand could approve a gate with a made-up phrase; only "
            "Codex runs it, for what the human types.",
            f"{procedure} If the command only mentions it, leave out the script's path, or write the text with the "
            "Edit/Write tool.",
        )
    found = [_unbinds(cmd, plain), *(_unbinds(text, text) for text in pipx)]
    unbound = next((f for f in found if f and f != HUMAN_FORM), "")
    if unbound:
        return _unbind_refusal(unbound)
    if HUMAN_FORM in found or any(r.search(text) for text in pipx for r in ENGINE_RES[:7]):  # not the copy patterns
        human_only, copy = True, False  # the generic message below; a copy lifted by 0052 lifts nothing here
    if human_only and copy:
        return _block(
            "G-GATE-07",
            "the command copies the engine (sdlc_engine, bin/sdlc) to or from outside this project, or runs it "
            "through Python (-m sdlc_engine, import sdlc_engine, sdlc_engine.): a copy or an import can run its "
            "human-only commands under another name, so it is human-only.",
            "copy, move or edit engine files only inside this project (every path inside it, no cd), or use the "
            "Edit/Write tool; run the engine as `sdlc <command>`; the human runs anything else in their own terminal.",
        )
    if human_only:
        return _block(
            "G-GATE-07",
            "`sdlc approve|close|unlock|hook|prompt|legacy-approvals` and the plugin's `hooks/engine.sh` are "
            "human-only (or hook-only).",
            procedure,
        )
    if _forge_approval(plain):  # linear (R2-3); `$G`, `g[h]`, `{gh,}` name no `gh` (R1-1, R2-4)
        return _block(
            "G-GATE-08",
            "approving a pull request is a human decision under the team profile (a merge request on GitLab): a "
            "review is what the CI audit reads as the gate role's approval.",
            "ask a member of the gate's role to review the PR in the forge (approve the merge request on GitLab); "
            "comments and requested changes are fine (`gh pr review --comment`, `glab mr note`).",
        )
    return None


def _forge_approval(plain):
    """G-GATE-08 (0029 R-5, S9): a `gh` call in `plain` (the command, quotes and backslashes removed, so nested
    `bash -c '…'`, `eval` and wrapper forms show) that approves a pull request or sets one up to be approved:
      * `gh pr review` with `--approve` or a short-flag cluster holding `a`;
      * `gh api` of a `pulls/<n>/reviews` path (percent-decoded) whose method isn't GET (`-X`/`--method`, else POST
        when it sends fields or `--input`);
      * `gh api graphql` naming a review mutation or `APPROVE`, or whose query isn't inline (`=@file`, `=@-`,
        `--input`): its text can't be read;
      * `gh alias set|import`: an alias's name is then run with text the guard never sees.
    As G-GATE-07 does (R1-1), the command word may be dynamic: `$(which gh)`, `` `command -v gh` ``, `$G`, `${G}`.
    A `gh` call is a command segment's word `pr`, `api` or `alias` after a word that is `gh`, a path to it, or a
    substitution or variable. `curl` and interpreters aren't read (the `python -c` class).
    0030 (R-6) reads `glab` the same way: `glab mr approve` past `mr`'s options, `glab api` writing a
    `merge_requests/<iid>/approve` path, GraphQL mutations naming an approval, and `glab alias set|import`."""
    for seg in re.split(r"[;&|\n]+", plain):
        raw = seg.split()
        words = [v.strip("(){}`") for v in raw]  # `(gh pr review 1 --approve)`: the subshell's characters
        seen = None  # the gh word earlier in the segment (R2-3: one pass, not a rescan per word)
        for j, w in enumerate(words):
            if not seen or w not in ("pr", "mr", "api", "alias"):
                seen = seen or (raw[j] if _gh_word(raw[j]) else None)
                continue
            args = words[j + 1 :]
            if w == "pr" and _pr_subcommand(args) == "review":
                for a in args:
                    if a == "--approve" or a.startswith("--approve=") or re.match(r"-[A-Za-z]*a", a):
                        return True
            elif w == "mr" and _pr_subcommand(args) == "approve":  # glab (0030 R-6)
                return True
            elif w == "alias" and args[:1] and args[0] in ("set", "import"):
                return True
            elif w == "api" and _api_approves(args, seen.strip("()`{}!").rsplit("/", 1)[-1] != "gh"):
                return True
    return False


def _gh_word(word):
    """`gh` or `glab` (0030), a path ending in either, or a word whose value the guard can't know: a substitution
    or variable, a glob or a brace expansion (R2-4: `g[h]`, `g?`, `{gh,}`)."""
    bare = word.strip("()`{}!")
    return bare in ("gh", "glab") or bare.endswith(("/gh", "/glab")) or any(c in word for c in "$`*?[{")


def _pr_subcommand(args):
    """The subcommand of `gh pr`, past its options and the value of `-R`/`--repo` (R2-1: `gh pr -R o/r review`)."""
    skip = False
    for a in args:
        if skip:
            skip = False
        elif a in ("-R", "--repo"):
            skip = True
        elif not a.startswith("-"):
            return a
    return None


def _graphql_path(arg):
    """An api path whose last segment is `graphql`: `graphql`, `/graphql`, `https://<host>[/api]/graphql` (R2-2)."""
    bare = re.split(r"[?#]", arg, 1)[0]  # a query string or a fragment isn't part of the path
    if arg.startswith("-") or "=" in bare:
        return False
    path = re.sub(r"^[A-Za-z][A-Za-z0-9+.-]*://[^/]*", "", bare).rstrip("/")
    return path.rsplit("/", 1)[-1].lower() == "graphql"


def _api_approves(args, any_mutation=True):
    """Whether `gh api`/`glab api` arguments approve. `any_mutation`: a GraphQL mutation naming approval in any
    case is one (`glab` and words the guard can't know, 0030 R-6; `gh` keeps 0029's names, R1-5)."""
    text = re.sub(r"%([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), " ".join(args))
    text = re.sub(r"/(\.?/)+", "/", text)  # 0030 R1-6: `//` and `/./` reach the same path
    if any(_graphql_path(a) for a in args):
        if re.search(r"addPullRequestReview|submitPullRequestReview|APPROVE", text):
            return True
        if any_mutation and re.search(r"mutation", text, re.I) and re.search(r"approv", text, re.I):
            return True  # glab (0030 R-6): an approval mutation, whatever its name
        if "=@" in text or "--input" in args or any(a.startswith("--input=") for a in args):
            return True  # the query comes from a file or stdin
        if "$" in text or "`" in text:
            return True  # R2-5: a query a substitution or variable builds
    if not re.search(r"pulls/[^/\s]+/reviews|merge_requests/[^/\s]+/approve(?![A-Za-z0-9_])", text):
        return False
    method, sends = None, False
    for i, a in enumerate(args):
        if a in ("-X", "--method") and i + 1 < len(args):
            method = args[i + 1]
        elif a.startswith("--method="):
            method = a.split("=", 1)[1]
        elif a.startswith("-X") and len(a) > 2:
            method = a[2:]
        elif re.match(r"(-f|-F|--field|--raw-field|--input)(=|$)|-[fF]\S", a):
            sends = True
    return (method or ("POST" if sends else "GET")).upper() != "GET"
