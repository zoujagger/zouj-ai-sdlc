"""Path resolution, links, globs, braces, devices, and the protected, secret and toolchain paths.

Moved verbatim from v0.4.3's guards.py (intent 0028).
"""

import os
import re
from fnmatch import fnmatchcase
from pathlib import Path

from .. import secret_scan
from ..core import errors
from ..machine import PLUGIN_ROOT, glob_hit, glob_hit_ci, globs, phrase
from .bounds import _block, PATH_BYTES, PATH_LIMIT, _deadline, BRACE_LIMIT, FIND_TESTS, FIND_TESTS_LIMIT, _PATH_DIRS


GUARDED_RE = re.compile(r"^\.aiops/(config(/|\.json$)|state(/|$)|install-state\.json$)")
INTENT_TREE_RE = re.compile(r"^\.aiops(/\d{4}-[a-z0-9-]+(/.*)?)?$")
INTENT_DIR_RE = re.compile(r"^\.aiops/(\d{4}-[a-z0-9-]+)(/|$)")  # an intent folder, by name


def _aiops_protected(rel):
    """`.aiops` itself, an intent folder or anything in it, or engine state/config: never a shell target. Compared
    literally and casefolded (0026 R-4, ADR 0005): `.AIOPS` is `.aiops` on a case-insensitive filesystem."""
    return any(bool(INTENT_TREE_RE.match(r) or GUARDED_RE.match(r)) for r in (rel, rel.casefold()))


def lock_procedure(st):
    if st is None:
        return "start from an intent: run /zouj-ai-sdlc:intent (or `sdlc use NNNN` to resume one)."
    if st.state in (1, 2, 3):
        kind = ("intent", "spec", "plan")[st.state - 1]
        return (
            f"you are in a read-only state. Finish {kind}.md under {st.dir.name}/, then stop and ask the human "
            f"to type `{phrase(kind, st.id)}`. Code is unlocked only after `Plan Approved`."
        )
    return "this intent is finished. Start a new one with /zouj-ai-sdlc:intent."


def _path_capped(p, word):
    """Refuse a path over PATH_BYTES before resolving it (0025 S13): resolution walks a path component by component,
    so a 32 KB path cost seconds, and a dozen held pre-bash past the hook timeout."""
    if len(os.fsencode(str(p))) >= PATH_BYTES:  # PATH_MAX counts the terminating NUL: 4,095 bytes is the longest
        raise errors.ScanBounded(str(word if word is not None else p)[:80], PATH_LIMIT)


def _realpath(p, word=None):
    """os.path.realpath, after the path cap."""
    _path_capped(p, word)
    return os.path.realpath(p)


def _resolved(p, word=None):
    """Path(p).resolve(), after the path cap."""
    _path_capped(p, word)
    return Path(p).resolve()


def _rel(root, path, cwd):
    p = Path(path).expanduser()
    p = (Path(cwd) / p) if not p.is_absolute() else p
    try:
        return _resolved(p).relative_to(root).as_posix()
    except ValueError:
        return None  # outside the project: not this repo's application code


PLUGIN_DIR_RE = re.compile(r"CLAUDE_PLUGIN_ROOT|\.claude/plugins/")
UNREADABLE_PATH_RE = re.compile(r"CLAUDE_PLUGIN_ROOT|\.claude/plugins/|[$`*?\[{]")  # the plugin's, or unreadable


def _holds_toolchain(p, root=None):
    """True if the directory p is the home directory, or holds a toolchain, secret or plugin directory: a copy or an
    extraction into it can overwrite what runs when the human approves."""
    real = _realpath(str(p))
    home = _realpath(str(Path.home()))
    inside = [os.path.join(home, d) for d in (".ssh", ".config", ".claude", ".aws", "bin", ".local/bin", ".gnupg")]
    real_root = _realpath(str(root)) if root is not None else None
    inside += [_realpath(str(PLUGIN_ROOT))] + [  # an activated in-repo venv isn't the human's toolchain
        d for d in _writable_path_dirs() if not (real_root and (d == real_root or d.startswith(real_root + "/")))
    ]
    under = real.rstrip("/") + "/"  # the root directory holds everything (0026 S23)
    return real == home or home.startswith(under) or any(c == real or c.startswith(under) for c in inside)


TARGET_DIR_CLUSTERS = {"cp", "mv", "ln", "install"}  # whose `-t` takes a value inside a short-option cluster
TARGET_DIR_CLUSTER_RE = re.compile(r"^-([A-RT-Za-fhijklnp-su-z]*)t(.*)$")
TARGET_DIR_VALUE_SHORT = {"cp": "S", "mv": "S", "ln": "S", "install": "Sgmo"}  # short options that take a value
TARGET_DIR_VALUE_LONG = {
    "cp": {"--suffix"},
    "mv": {"--suffix"},
    "ln": {"--suffix"},
    "install": {"--suffix", "--mode", "--owner", "--group"},
}


def _target_directory(args, name=None):
    """The DIR of `-t DIR`, `-tDIR`, `--target-directory DIR` or `--target-directory=DIR`, and, for cp, mv, ln and
    install (`name`), of a short-option cluster that reaches `t` (`-rt DIR`, `-vtDIR`: the rest of the cluster, else
    the next word; 0026 S28, R4-4). A cluster stops at `S` (the suffix is what follows it) and at install's `g`, `m`,
    `o`; rsync's `-t` is `--times`, so its clusters aren't read. Options end at `--`, and an option's value (`-S
    SUFFIX`, `--suffix SUFFIX`, install's `-m`, `-o`, `-g` and their long forms, as the next word or the rest of a
    cluster) is never read as an option, so the real destination stays the target (0026 S31, R6-1)."""
    vshort = TARGET_DIR_VALUE_SHORT.get(name, "")
    vlong = TARGET_DIR_VALUE_LONG.get(name, set())
    skip = False
    for i, a in enumerate(args):
        if skip:
            skip = False
            continue
        if a == "--":
            return []
        if a in vlong:
            skip = True
            continue
        if a in ("-t", "--target-directory") and i + 1 < len(args):
            return [args[i + 1]]
        if a.startswith("--target-directory="):
            return [a.split("=", 1)[1]]
        if re.match(r"^-t.+", a):
            return [a[2:]]
        m = TARGET_DIR_CLUSTER_RE.match(a) if name in TARGET_DIR_CLUSTERS else None
        if m:
            if m[2]:
                return [m[2]]
            if i + 1 < len(args):
                return [args[i + 1]]
        if vshort and len(a) > 1 and a[0] == "-" and a[1] != "-":
            # a cluster that reaches a value letter: its value is the rest, else the next word
            j = next((k for k, ch in enumerate(a[1:], 1) if ch in vshort), None)
            skip = j == len(a) - 1
    return []


def _code_paths(root, rels):
    exempt = globs(root, "readonly-exempt")
    return [r for r in rels if r and not r.startswith(".aiops/") and not glob_hit(r, exempt)]


PWD_RE = re.compile(r"\$\{PWD\}|\$PWD\b|\$\(\s*pwd\s*\)|`\s*pwd\s*`|(?<![\w/])~\+")
GLOB_CHARS = re.compile(r"[*?\[]")
BRACE_RE = re.compile(r"(?<!\$)\{([^{}]*,[^{}]*)\}")


def _braces(word, budget=None, deadline=None, name=None):
    """Bash brace expansion of `{a,b}` lists, innermost first (a superset is fine here; `${…}` is left alone), in
    0.4.0's order. Bounded (0025 S10): past `budget` alternatives (1,024, duplicates counted) or the deadline, read
    per alternative, ScanBounded names `name` (default `word`): the alternatives multiply with the groups."""
    budget = secret_scan.SCAN_ENTRIES if budget is None else budget
    name = word if name is None else name
    out, stack, leaves = {}, [word], 0
    while stack:  # depth first, first alternative first: the recursive version's order, without its recursion
        secret_scan._check_time(deadline, name)
        w = stack.pop()
        m = BRACE_RE.search(w)
        if not m:
            leaves += 1
            if leaves > budget:
                raise errors.ScanBounded(name, BRACE_LIMIT)
            out.setdefault(w)  # the first occurrence keeps its place
            continue
        if leaves + len(stack) + m.group(1).count(",") + 1 > budget:  # each pending word yields a leaf at least:
            raise errors.ScanBounded(name, BRACE_LIMIT)  # counted before any is built (0025 S14)
        stack += [w[: m.start()] + alt + w[m.end() :] for alt in reversed(m.group(1).split(","))]
    return list(out)


HOME_VAR_RE = re.compile(r"\$\{(HOME|XDG_CONFIG_HOME)\}|\$(HOME|XDG_CONFIG_HOME)\b")


def _expand(target, cwd):
    """A write target as the shell would see it: $PWD / $(pwd) / ~+ / ~ / $HOME / $XDG_CONFIG_HOME resolved, braces and
    globs expanded."""
    out = []
    target = HOME_VAR_RE.sub(
        lambda m: (
            os.environ.get(m[1] or m[2])
            or str(Path.home() / ".config" if (m[1] or m[2]) == "XDG_CONFIG_HOME" else Path.home())
        ),
        target,
    )
    target = os.path.expanduser(target) if target.startswith("~") and not target.startswith("~+") else target
    word = target  # what a G-FAIL-03 names: the word after its variables, before its braces
    for t in _braces(PWD_RE.sub(lambda _m: str(cwd), target), deadline=_deadline(), name=word):
        if not GLOB_CHARS.search(t):
            out.append(t)
            continue
        pattern = t if Path(t).is_absolute() else str(Path(cwd) / t)
        # the bounded walker, in name order (0025 R-1): 1,024 entries per alternative, the call's deadline
        out += secret_scan._walk(pattern, secret_scan.SCAN_ENTRIES, _deadline(), word=word) or [t]
    return out


def _fnmatch(name, pattern, ci):
    """find's matching: -name/-path are case-sensitive, their -i* forms are not (the caller lowers the pattern)."""
    return fnmatchcase(name.lower(), pattern) if ci else fnmatchcase(name, pattern)


PATCH_PATH_RE = re.compile(r"^(?:diff --git a/(\S+) b/(\S+)|(?:---|\+\+\+) ([^\t\n ]+)|rename (?:from|to) (\S+))", re.M)


def _secret_template(rel):
    """`.env.example|.sample|.template` and public keys are documentation, not secrets (as the shell guards had it)."""
    name = rel.rsplit("/", 1)[-1]
    return name in (".env.example", ".env.sample", ".env.template") or name.endswith(".pub")


def _writable_path_dirs():
    cache = _PATH_DIRS.get()
    path = os.environ.get("PATH", "")
    if cache is not None and path in cache:  # an access() and a realpath per PATH entry: once per call, not per target
        return list(cache[path])
    out = []
    for d in path.split(os.pathsep):
        if d and os.path.isabs(d) and os.access(d, os.W_OK):
            out.append(_realpath(d))
    if cache is not None:
        cache[path] = tuple(out)
    return out


def _toolchain_path(p, root):
    """Shell startup files, git's global config, installed plugins (defaults/toolchain-paths), ~/bin and every
    user-writable PATH directory: an agent's write there runs inside the human's next approval. The target is
    resolved (symlinks, `..`) and also probed as a directory (`cp x ~/.local/bin/`, `cp x ~/.config/fish`)."""
    real = _realpath(str(p))
    probes = [real, real + "/x"]  # a directory target, existing or not, counts as inside
    homebin = _realpath(str(Path.home() / "bin"))
    dirs = _writable_path_dirs() + [homebin]
    return any(
        glob_hit(q, globs(root, "toolchain-paths")) or any(q == d or q.startswith(d.rstrip("/") + "/") for d in dirs)
        for q in probes
    )


def _find_roots(args):
    return args[
        : next((i for i, a in enumerate(args) if a.startswith("-") or a in ("(", "!", "\\(", "\\!")), len(args))
    ] or ["."]


def _find_negated(args):
    """True if find's tests can't be read as a plain union of name/path tests: -not, !, `,`, or an -o branch without
    a name/path test (an -exec branch after -o, say)."""
    if {"-not", "!", "\\!", ","} & set(args):
        return True
    if not {"-o", "-or"} & set(args):
        return False
    branches, cur = [], []
    for a in args:
        if a in ("-o", "-or"):
            branches.append(cur)
            cur = []
        else:
            cur.append(a)
    branches.append(cur)
    names = {"-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename"}
    return any(not names & set(b) for b in branches)


def _find_name_filters(args):
    """[(test, pattern)] for -name/-iname/-path/-ipath/-wholename tests; more than FIND_TESTS block (0025 S16: both
    find checks match every test against every entry)."""
    tests = [
        (a, args[i + 1])
        for i, a in enumerate(args[:-1])
        if a in ("-name", "-iname", "-path", "-ipath", "-wholename", "-iwholename")
    ]
    if len(tests) > FIND_TESTS:
        raise errors.ScanBounded(" ".join(args)[:80], FIND_TESTS_LIMIT)
    return tests


def _via_links_all(target, cwd, links):
    """target as written, plus its rewrite through every destination of every symlink made earlier in the same
    command that it is under (`ln -s .github q && rm -rf q/x`). `links` maps a link to the set of every destination
    given to it in the command (chains resolved when it was made), so no later link can hide an earlier one: each
    candidate is judged (0026 S33, R8-1, R8-4)."""
    if not links:
        return [target]
    out = [target]
    t = os.path.normpath(str(Path(target) if Path(target).is_absolute() else Path(cwd) / target))
    trail = "/" if target.endswith("/") else ""
    for name, dests in links.items():
        if t == name or t.startswith(name + "/"):
            out += [dest + t[len(name) :] + trail for dest in sorted(dests)]
    return list(dict.fromkeys(out))


def _dir_rel(root, target, cwd):
    """(why, rel) for deleting `target`: `why` when it is the repo, a directory above it or above home; else `rel`,
    its path in the repo when it is a directory there (the only case `_contains_protected` lists), else None."""
    raw = Path(os.path.expanduser(str(target)))
    raw = raw if raw.is_absolute() else Path(cwd) / raw
    if not str(target).endswith("/") and raw.is_symlink():
        return None, None  # `rm link` removes the link, not what it points to
    p = Path(_realpath(str(raw)))
    real_root = Path(_realpath(str(root)))
    if p == real_root or p in real_root.parents:
        return f"'{target}' is the repository itself or a directory above it", None
    home = Path(_realpath(str(Path.home())))
    if p == home or p in home.parents:  # ~/.ssh, the global git config, the installed plugin
        return f"'{target}' is your home directory or a directory above it", None
    try:
        rel = p.relative_to(real_root).as_posix()
    except ValueError:
        return None, None
    return None, (rel if p.is_dir() else None)


ICASE = ":(icase)"  # git's case-insensitive pathspec magic, before every tracked-file lookup's path (0026 R-4)


def _index_path(word, gcwd, top):
    """`word` as git reads a path argument: from git's directory `gcwd`, as a path relative to the work-tree top
    (lexical, as git's own prefixing is). A word starting with `~` or `$` is left as it is (0026 S18)."""
    if word.startswith(("~", "$")):
        return word
    full = os.path.normpath(os.path.join(str(gcwd), word))
    return os.path.relpath(full, str(top))


def _tree_write_problem(sub, rels, root, verb=None):
    """The block for a git command that writes or stages `rels` (repo-relative), else None: an artifact or engine
    file → G-ART-08, a protected path or a directory above one → G-FILE-03. The porcelain (`GIT_TREE_WRITERS`) keeps
    its messages (verb None); plumbing passes its own verb (0026 R-1)."""
    hit = next((r for r in rels if _aiops_protected(r)), None)
    if hit:
        return _block(
            "G-ART-08",
            f"`git {sub}` on '{hit}' would {verb or 'delete or rewrite'} an artifact outside the gate guard.",
            "edit artifacts with the Edit/Write tools; ask the human to remove one.",
        )
    pglobs = globs(root, "protected-paths")
    prot = next(
        (
            r
            for r in rels
            if glob_hit_ci(r, pglobs)
            or any(g.casefold().startswith(r.rstrip("/").casefold() + "/") for g, _ in pglobs)
        ),
        None,
    )  # a directory
    if prot:
        return _block(
            "G-FILE-03",
            f"`git {sub}` would {verb or 'rewrite'} '{prot}', a protected path.",
            "propose the change in chat; a human edits protected files.",
        )
    return None


# 0026 S28 (review round 4 R4-4): git path words the guard can't read as a path. The tokenizer drops quotes, so a
# word's glob may be the shell's (it expands to files that exist) or git's own pathspec glob (`*` crosses `/` and
# matches a leading dot): both are judged as git's, a superset of the shell's.
GLOB_STAR, GLOB_ANY = 0, 1  # tokens of a glob; any other token is a (casefolded) literal character
UNREAD_WORD_RE = re.compile(r"\$\{|\$\(|`|\$$")  # `${x:-…}`, a substitution, a word the tokenizer cut at `$(`
PATH_WORD_VALUE_OPTS = {"stash": {"-m", "--message"}, "restore": {"-s", "--source"}, "clean": {"-e", "--exclude"}}
ARTIFACT_PROBES = (".aiops", ".aiops/config.json", ".aiops/config/x", ".aiops/state/x", ".aiops/install-state.json") + tuple(
    f".aiops/0000-x/{a}" for a in ("intent.md", "spec.md", "plan.md", "review.md")
)


def _glob_tokens(pattern):
    """A git glob's tokens, casefolded: `*` (runs of it one), `?`, a bracket expression read as any one character (a
    superset), a backslash escaping the next character, and literal characters."""
    p, out, i = pattern.casefold(), [], 0
    while i < len(p):
        c = p[i]
        if c == "\\" and i + 1 < len(p):
            out.append(p[i + 1])
            i += 2
            continue
        if c == "*":
            if not out or out[-1] != GLOB_STAR:
                out.append(GLOB_STAR)
        elif c == "?":
            out.append(GLOB_ANY)
        elif c == "[" and p.find("]", i + 2) > 0:
            out.append(GLOB_ANY)
            i = p.find("]", i + 2)
        else:
            out.append(c)
        i += 1
    return out


def _glob_states(tokens, text):
    """The token positions alive after the glob reads `text` (casefolded); `len(tokens)` among them is a full match."""

    def close(states):
        out, stack = set(states), list(states)
        while stack:
            k = stack.pop()
            if k < len(tokens) and tokens[k] == GLOB_STAR and k + 1 not in out:
                out.add(k + 1)
                stack.append(k + 1)
        return out

    states = close({0})
    for ch in text.casefold():
        nxt = set()
        for k in states:
            if k < len(tokens):
                t = tokens[k]
                if t == GLOB_STAR:
                    nxt.add(k)
                elif t == GLOB_ANY or t == ch:
                    nxt.add(k + 1)
        states = close(nxt)
        if not states:
            break
    return states


def _pathspec_magic(word):
    """(from the top, an exclusion, the pattern) of a git pathspec: `:/x`, `:!x`, `:(top,glob)x`; magic makes git
    read the pattern as a glob (or a literal), which the guard reads as a glob either way."""
    if not word.startswith(":"):
        return False, False, word
    if word.startswith(":("):
        end = word.find(")")
        if end < 0:
            return True, False, word[2:]
        magic = {m.split(":", 1)[0].strip() for m in word[2:end].split(",")}
        return "top" in magic, "exclude" in magic, word[end + 1 :]
    i, top, excl = 1, False, False
    while i < len(word) and word[i] in "/!^":
        top, excl = top or word[i] == "/", excl or word[i] in "!^"
        i += 1
    return top, excl, word[i + 1 :] if word[i : i + 1] == ":" else word[i:]


DEVICE_RE = re.compile(r"/dev/(?:null|stdout|stderr|stdin|tty|fd/[0-9]+)")


def _device(p):
    """A standard device path, compared as written: `/dev/null`, `/dev/stdout`, `/dev/stderr`, `/dev/stdin`,
    `/dev/tty`, `/dev/fd/N`. Any other `/dev/…` word (`/dev/..$HOME/bin`, `/dev/shm/x`) is judged as a path
    (0026 S38, R13-3)."""
    return bool(DEVICE_RE.fullmatch(p))


FD_DEVICE_RE = re.compile(r"/dev/(?:stdout|stderr|stdin|fd/[0-9]+)")


def _dev_proc_target(t, cwd):
    """How a write target reaches a descriptor or /proc (0026 S40, R15-1), read as written: joined to the tracked cwd
    when relative, repeated slashes collapsed, `.` and `..` folded one component at a time, no file system call.
    None: it never passes through `/dev/fd`, `/dev/std…` or `/proc` (judged as any target). "fd": it is exactly
    `/dev/stdin`, `/dev/stdout`, `/dev/stderr` or `/dev/fd/<digits>` as written (S39's rule). "refuse": any other
    form that passes through one of them at any step (`/dev//stdin`, relative `fd/3` after `cd /dev`, `/dev/fd/$fd`,
    `/dev/fd/3/../x`, `/proc/self/cwd/x`): what it reaches depends on the shell's descriptors or process."""
    full = t if t.startswith("/") else f"{cwd}/{t}"
    stack, hit = [], False
    for part in re.sub(r"/+", "/", full).split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            stack = stack[:-1]
            continue
        stack.append(part)
        if stack[0] == "proc" or (
            stack[0] == "dev" and len(stack) > 1 and (stack[1] == "fd" or stack[1].startswith("std"))
        ):
            hit = True
    if not hit:
        return None
    return "fd" if FD_DEVICE_RE.fullmatch(t) else "refuse"
