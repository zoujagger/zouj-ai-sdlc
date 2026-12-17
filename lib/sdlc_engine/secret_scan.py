"""Secret reads, in every repo where the plugin is installed (the core's bash and read rules call it).

Shell: every word of every simple command (substitutions included, heredoc bodies and commit/PR message values
excluded) is checked against `secret-paths` after `~`/`$HOME` and glob expansion, with `cd` tracked. Recursive
readers and Grep/Glob are refused on a directory that directly contains a secret directory (`~` holds `.ssh`).
Stdlib only, no engine state: in-process, called by the rules (0023 S13: the stdin entry `main()` is gone).

Bounded (0023 R-8): a glob word is expanded by `_walk`, which stops after 1,024 directory entries traversed per glob,
and the walk and `ancestor_hit`'s listings read the call's deadline (the lists' clock, `ListSet.started` + 5 s) on
every entry; a listing stops after 65,536 entries (0025 R-4); each listing is checked in code point order; every limit
raises `errors.ScanBounded`, which the rules render as G-FAIL-03. Every redirect target is
expanded the same way, a harmless command's too, but only for the bound: it is no read by itself (0023 S19).
"""

import os
import re
import time
from fnmatch import fnmatchcase
from pathlib import Path

from .core import errors
from .core.lists import ListSet
from .core.model import short
from .shell import KEYWORD, RESET, SEPARATORS, scoped_segments, tokenize

_SOURCE_ROOT = Path(__file__).resolve().parents[2]
_PACKAGE_ROOT = Path(__file__).resolve().parent / "resources"
PLUGIN_ROOT = Path(os.environ["CLAUDE_PLUGIN_ROOT"]) if os.environ.get("CLAUDE_PLUGIN_ROOT") else (
    _SOURCE_ROOT if (_SOURCE_ROOT / "defaults").is_dir() else _PACKAGE_ROOT
)
GLOB_CHARS = re.compile(r"[*?\[]")
SUBST_RE = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
HOME_RE = re.compile(r"\$\{HOME\}|\$HOME\b")
HARMLESS = {"echo", "printf", "ls", "test", "[", "[[", "mkdir", "which", "type", "true", "false", ":"}
MESSAGE_OPTS = {"-m", "--message", "--body", "-b", "--title", "--notes", "--subject"}  # values are prose, not paths
MESSAGE_SUBS = {
    "git": {"commit", "tag", "notes", "merge"},
    "gh": {"pr", "issue", "release"},  # …for these only
    "glab": {"mr", "issue", "release"},
    "hg": {"commit"},
    "svn": {"commit", "ci"},
    "jj": {"describe", "new"},
}
PATTERN_FIRST = {"grep", "egrep", "fgrep", "rg", "ag", "ack"}  # first operand is a regex
RECURSIVE = {"rg", "ag", "ack", "tar", "zip", "rsync"}  # always read whole trees
RECURSIVE_FLAG = {"grep", "egrep", "fgrep", "cp", "scp", "chmod", "du"}  # with -r/-R
TEMPLATES = (".env.example", ".env.sample", ".env.template")
SCAN_ENTRIES = 1024  # directory entries traversed per glob word (0023 R-8)
SCAN_SECONDS = 5  # per call, from ListSet.started: ends before the lists' 10 s deadline
ENTRY_LIMIT = "1,024 directory entries"
LIST_ENTRIES = 65536  # directory entries per listing or tree walk (0025 R-1, R-4)
LIST_LIMIT = "65,536 directory entries"
TIME_LIMIT = "5 s"
_now = time.monotonic  # the clock ListSet's deadline reads
FIND_READS = {"-exec", "-execdir", "-ok", "-okdir", "-print0", "-fprint", "-fprint0", "-fprintf", "-fls"}


ListError = errors.ListUnusable  # a secret-paths list that can't be used: the scan fails closed (0020 S43)


class _Patterns(ListSet):
    """secret-paths for one scan, read and matched by the core (0022 S5): 0020's list rules and bash glob semantics."""

    def __len__(self):
        return len(self.entries("secret-paths"))


def patterns(root):
    pats = _Patterns(str(PLUGIN_ROOT), str(root))
    pats.entries("secret-paths")  # read now: an unusable list fails the scan before any word is judged
    return pats


def _template(rel):
    name = rel.rsplit("/", 1)[-1]
    return name in TEMPLATES or name.endswith(".pub")


def _rel(path, root):
    """Path relative to the repo root (as the secret-paths globs expect), else absolute."""
    p = os.path.normpath(path)
    r = os.path.normpath(str(root))
    return os.path.relpath(p, r) if p == r or p.startswith(r + os.sep) else p


def secret_hit(path, root, pats):
    """The matching glob if `path` (or anything inside it, as a directory) is secret material, else None."""
    rel = _rel(path, root)
    if _template(rel):
        return None
    for probe in (rel, rel.rstrip("/") + "/x"):
        hit = pats.match("secret-paths", probe)
        if hit:
            return hit[0]
    return None


def _deadline(pats, deadline):
    return pats.started + SCAN_SECONDS if deadline is None else deadline


def _check_time(deadline, word):
    if deadline is not None and _now() > deadline:
        raise errors.ScanBounded(word, TIME_LIMIT)


def ancestor_hit(path, root, pats, files=False, deadline=None, word=None):
    """A secret directory (or, with files=True, a secret file) directly inside directory `path`. The deadline is read
    before every entry (`word` is what a ScanBounded names, default `path`), and every entry the listing yields counts
    against LIST_ENTRIES (0025 R-4). The entries are read first and checked in name order (code point order), so the
    secret named is the first by name, not the first the filesystem lists (`os.scandir` order differs between
    filesystems: 0023, PR #45 CI)."""
    entries, left = [], LIST_ENTRIES
    try:
        with os.scandir(path) as it:
            for e in it:
                _check_time(deadline, path if word is None else word)
                left -= 1
                if left < 0:
                    raise errors.ScanBounded(path if word is None else word, _list_limit())
                try:
                    if files or e.is_dir(follow_symlinks=False):
                        entries.append(e)
                except OSError:
                    continue
    except OSError:
        return None
    for e in sorted(entries, key=lambda e: e.name):
        _check_time(deadline, path if word is None else word)
        hit = secret_hit(e.path, root, pats)
        if hit:
            return f"{e.name}/ ({hit})"
    return None


def _walk(pattern, budget=SCAN_ENTRIES, deadline=None, word=None):
    """What `glob.glob(pattern)` returns, walked with bounds: `os.scandir` per magic segment, `fnmatchcase` per name,
    glob's hidden-name rule, a literal segment joined without listing. Every entry traversed counts against `budget`
    and reads the deadline first; past either, ScanBounded names `word` (default `pattern`)."""
    word = pattern if word is None else word
    left = [budget]

    def names(dirname, pat, dironly):
        out = []
        try:
            with os.scandir(dirname or os.curdir) as it:
                for entry in it:
                    _check_time(deadline, word)
                    left[0] -= 1
                    if left[0] < 0:
                        raise errors.ScanBounded(word, f"{budget:,} directory entries")  # its own budget (0025 S12)
                    try:
                        if not dironly or entry.is_dir():
                            out.append(entry.name)
                    except OSError:
                        pass
        except OSError:
            return []
        if not pat.startswith("."):
            out = [n for n in out if not n.startswith(".")]
        return sorted(n for n in out if fnmatchcase(n, pat))  # name order, as bash's glob (0023, PR #45 CI)

    def walk(pathname, dironly):
        dirname, basename = os.path.split(pathname)
        if not GLOB_CHARS.search(pathname):
            if basename:
                return [pathname] if os.path.lexists(pathname) else []
            return [pathname] if os.path.isdir(dirname) else []
        if not dirname:
            return names(dirname, basename, dironly)
        dirs = walk(dirname, True) if dirname != pathname and GLOB_CHARS.search(dirname) else [dirname]
        out = []
        for d in dirs:
            if GLOB_CHARS.search(basename):
                found = names(d, basename, dironly)
            elif basename:
                found = [basename] if os.path.lexists(os.path.join(d, basename)) else []
            else:
                found = [basename] if os.path.isdir(d) else []
            out += [os.path.join(d, n) for n in found]
        return out

    return walk(pattern, False)


def _list_limit():
    """The listing limit's text, from the constant at raise time (a patched constant names itself)."""
    return f"{LIST_ENTRIES:,} directory entries"


def _tree(base, budget=None, deadline=None, word=None, globbing=False):
    """`(relpath, is_dir)` for everything below directory `base`, as `os.walk(base)` sees it (0025 R-1): a symlinked
    directory is listed but not entered, an unreadable directory is skipped, each directory in name order. Every entry
    counts against `budget` (default LIST_ENTRIES) after the deadline is read; past either, ScanBounded names `word`
    (default `base`). With `globbing`, it enters directories as `glob`'s `**` does (0025 S11): not a hidden one, and a
    symlinked one too, unless it leads back to a directory above it (a loop)."""
    word = base if word is None else word
    left = LIST_ENTRIES if budget is None else budget
    limit = f"{left:,} directory entries"
    stack = [("", str(base), (os.path.realpath(str(base)),) if globbing else ())]
    while stack:
        rel, path, above = stack.pop()
        entries = []
        try:
            with os.scandir(path) as it:
                for e in it:
                    _check_time(deadline, word)
                    left -= 1
                    if left < 0:
                        raise errors.ScanBounded(word, limit)
                    entries.append(e)
        except OSError:
            continue
        below = []
        for e in sorted(entries, key=lambda e: e.name):
            try:
                is_dir = e.is_dir()
                enter = is_dir and not e.is_symlink()
                real = os.path.realpath(e.path) if globbing and is_dir else None
                if real is not None:
                    enter = not e.name.startswith(".") and real not in above
            except OSError:
                is_dir = enter = False
            name = f"{rel}/{e.name}" if rel else e.name
            yield name, is_dir
            if enter:
                below.append((name, e.path, above + (real,) if globbing else ()))
        stack += reversed(below)


def _home(text, home):
    """`$HOME`/`${HOME}` and a leading `~` or `~/` expanded with `home` (the core's `call.home`; None: the process
    HOME); `~user` from the user database."""
    h = os.path.expanduser("~") if home is None else home
    text = HOME_RE.sub(lambda _m: h, text)
    if home is not None and (text == "~" or text.startswith("~/")):
        return home + text[1:]
    return os.path.expanduser(text)


def _expand(word, cwd, home=None, deadline=None):
    """The paths a word names: `~`/`$HOME` expanded, globs matched against the tree (bounded: `_walk`). A glob that
    would match a literal `.env` counts even when no such file exists yet."""
    w = word[1:] if word[:1] in "<>" else word
    if w.startswith("--") and "=" in w:
        w = w.split("=", 1)[1]
    w = re.sub(r"^[\w.-]+=(?=[@<])", "", w)  # curl -F file=@.env / f=<.env, gh api -F body=@.env
    w = w[1:] if w[:1] in "@<" else w  # curl --data-binary @.env
    w = _home(w.rstrip(")"), home)
    if not w or "$" in w:
        return []
    full = w if os.path.isabs(w) else os.path.join(cwd, w)
    if not GLOB_CHARS.search(w):
        return [full]
    found = _walk(full, SCAN_ENTRIES, deadline, word=word)
    if fnmatchcase(".env", os.path.basename(w)):
        found.append(os.path.join(os.path.dirname(full), ".env"))
    return found


REDIR_MARK = "\x00<"  # a command holds no NUL, so no word starts with it


def _mark_inputs(tokens):
    """tokens with the target of each `<` marked: scoped_segments() drops the operator and keeps the target as a word,
    so a harmless command's input file would look like one of its arguments. `<<<` takes a string, not a file."""
    out, after = [], False
    for t in tokens:
        out.append(REDIR_MARK + t if after and t not in SEPARATORS and t not in KEYWORD and t != RESET else t)
        after = set(t) <= set("<>&|") and t.endswith("<") and not t.endswith("<<")
    return out


def _split_inputs(words):
    """(words without the marks, the marked ones): the words as scoped_segments() gives them, and the `<` targets."""
    inputs = [w[len(REDIR_MARK) :] for w in words if w.startswith(REDIR_MARK)]
    return ([w[len(REDIR_MARK) :] if w.startswith(REDIR_MARK) else w for w in words] if inputs else words), inputs


def _skip_indexes(name, args):
    """Argument positions that are prose or a search pattern, not paths."""
    skip, operands = set(), 0
    sub = next((a for a in args if not a.startswith("-")), "")
    for i, a in enumerate(args):
        if (sub in MESSAGE_SUBS.get(name, ()) and a in MESSAGE_OPTS) or (
            name in PATTERN_FIRST and a in ("-e", "--regexp")
        ):
            skip.add(i + 1)
        elif name in PATTERN_FIRST and not a.startswith("-") and i not in skip:
            operands += 1
            if operands == 1 and not any(x in ("-e", "--regexp", "-f", "--file") for x in args):
                skip.add(i)
    return skip


def check_shell(cmd, cwd, root, pats=None, home=None, deadline=None, depth=0):
    """A block reason if the command reads secret material, else None. Inside `$(…)` the output feeds another
    command, so nothing counts as harmless and `find` is a recursive reader. `home` expands `~` and `$HOME` (None:
    the process HOME); `deadline` (default `pats.started + 5`) bounds the call's walks and listings (ScanBounded)."""
    pats = patterns(root) if pats is None else pats
    deadline = _deadline(pats, deadline)
    for m in SUBST_RE.finditer(cmd):  # $(…) and `…`, also inside quotes: commands of their own
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        if depth < 3 and (why := check_shell(inner, cwd, root, pats, home, deadline, depth + 1)):
            return why
    try:
        segs = scoped_segments(_mark_inputs(tokenize(cmd)))
    except Exception:  # noqa: BLE001: unparsable input: every whitespace word is judged (no harmless skip)
        segs = [(["\x00unparsed"] + cmd.split(), [])]
    start_cwd = cwd
    for words, redirs in segs:
        if redirs is None:  # the second reading (comments kept) starts afresh
            cwd = start_cwd if words == RESET else cwd
            continue
        words, inputs = _split_inputs(words)
        for target in (*redirs, *inputs):  # for the bound alone (ScanBounded), before any `cd`: the engine's own
            _expand(target, cwd, home, deadline)  # expansion of these in `engine.sh pre-bash` has none (0023 S19)
        while words and re.match(r"^[A-Za-z_]\w*=", words[0]):
            words = words[1:]
        if not words:
            continue
        name, args = os.path.basename(words[0]), words[1:]
        if name == "cd":
            dest = next((a for a in args if not a.startswith("-")), "~")
            dest = _home(dest, home)
            cwd = dest if os.path.isabs(dest) else os.path.join(cwd, dest)
            continue
        if name in HARMLESS and not depth:
            continue
        skip = _skip_indexes(name, args)
        recursive = (
            name in RECURSIVE
            or (name in RECURSIVE_FLAG and any(re.match(r"^-[a-zA-Z]*[rR]", a) or a == "--recursive" for a in args))
            or (name == "find" and (depth or any(a in FIND_READS for a in args)))
        )
        hidden = name in ("rg", "ag") and any(re.match(r"^(--hidden|--no-ignore\S*|-u+|-\w*u|-\.)$", a) for a in args)
        if hidden and not [a for j, a in enumerate(args) if not a.startswith("-") and j not in skip]:
            # no path operand: the cwd, hidden files included
            if hit := ancestor_hit(cwd, root, pats, files=True, deadline=deadline):
                return f"`{name}` with hidden files searches '{cwd}', which holds secret material ({hit})"
        for i, word in enumerate(words):
            if i and (i - 1) in skip:
                continue
            for path in _expand(word, cwd, home, deadline):
                hit = secret_hit(path, root, pats)
                if hit:
                    return f"reading secret material ('{word}' matches {hit})"
                if not (recursive and i and os.path.isdir(path)):
                    continue
                if hit := ancestor_hit(path, root, pats, False, deadline, word):
                    return f"a recursive read of '{word}' reaches secret material ({hit})"
    return None


def check_search(ti, root, pats=None, home=None, deadline=None):
    """Grep/Glob: a `glob` that reaches secret material from `path`, or a `path` outside the repo that directly holds a
    secret directory (`~`). Inside the repo, Grep (ripgrep) honours .gitignore, and secret paths themselves are
    refused by guard-read.sh, so `path: "."` and no path behave the same. With `home` (the core's `call.home`), `~` and
    `~/…` expand to it instead of the process HOME; `~user` still comes from the user database (0022 S16). The
    listing reads `deadline` (default `pats.started + 5`) per entry (0023 R-8)."""
    pats = patterns(root) if pats is None else pats
    deadline = _deadline(pats, deadline)
    path = ti.get("path")
    if not path:
        return None
    if home is not None and (path == "~" or path.startswith("~/")):
        base = home + path[1:]
    else:
        base = os.path.expanduser(path)
    base = base if os.path.isabs(base) else os.path.join(root, base)
    g = ti.get("glob") or (ti.get("pattern") if ti.get("_tool") == "Glob" else None)
    if g:
        for probe in (os.path.join(base, g), os.path.join(base, g.split("**")[0].rstrip("/*") or ".", "x")):
            if secret_hit(probe, root, pats):
                return f"'{path}' with glob '{g}' reaches secret material"
    if (
        os.path.isdir(base)
        and _rel(base, root).startswith("/")
        and (hit := ancestor_hit(base, root, pats, deadline=deadline, word=path))
    ):
        return f"'{path}' contains secret material ({hit}); search a narrower path"
    return None


BOUNDED_PROCEDURE = (
    "narrow the glob or the search path (a glob is walked for at most 1,024 directory entries and a listing for at "
    "most 65,536, within 5 s per call), or name the files."
)


def bounded_reason(e):
    """G-FAIL-03's reason for a ScanBounded: the word, cut to 200 bytes, and the limit it reached."""
    return f"the secret-read scan stopped at '{short(e.word)}' after {e.limit}, so it fails closed."

