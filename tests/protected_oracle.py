"""0025 R-1 (S4): the oracles for the bounded protected-file listing. These are 0.4.0's `guards._protected_files_under`
and `guards._contains_protected`, copied verbatim as `old_protected_files_under` and `old_contains_protected`; the
bounded listing and the batched git lookup must give their results. They must not change."""

import os
import re
from pathlib import Path

from sdlc_engine.guards import _secret_template, git, glob_hit, globs


def old_protected_files_under(root, rel):
    """Existing protected files (protected-paths globs) and git-tracked protected or secret files under rel."""
    from glob import glob as _glob

    prefix = "" if rel in ("", ".") else rel.rstrip("/") + "/"
    pglobs, sglobs = globs(root, "protected-paths"), globs(root, "secret-paths")
    found = set()
    for g, why in pglobs:
        if not (g.startswith(prefix) or not prefix):
            continue
        for f in _glob(str(Path(root) / g), recursive=True):
            found.add(Path(f).relative_to(root).as_posix())
        lit = re.split(r"[*?\[]", g, 1)[0].rsplit("/", 1)[0] if re.search(r"[*?\[]", g) else ""
        base = Path(root) / lit
        if lit and base.is_dir():  # a bash-style * crosses /: walk the literal prefix
            for n, (dirpath, _dirs, fnames) in enumerate(os.walk(base)):
                if n > 2000:
                    break
                for fn in fnames:
                    rel_f = (Path(dirpath) / fn).relative_to(root).as_posix()
                    if glob_hit(rel_f, [(g, why)]):
                        found.add(rel_f)
    for f in filter(None, (git(root, "ls-files", "-z", "--", rel or ".") or "").split("\0")):
        if glob_hit(f, pglobs) or (not _secret_template(f) and glob_hit(f, sglobs)):
            found.add(f)
    return sorted(found)


def old_contains_protected(root, target, cwd):
    """Why deleting the directory `target` is refused (G-FILE-05), else None: it is the repo, a directory above it or
    above home, or a directory with a protected-paths glob or a git-tracked protected or secret file under it.
    Untracked trees (node_modules, build output) are never walked; `rm link` (no trailing slash) is fine."""
    raw = Path(os.path.expanduser(str(target)))
    raw = raw if raw.is_absolute() else Path(cwd) / raw
    if not str(target).endswith("/") and raw.is_symlink():
        return None  # `rm link` removes the link, not what it points to
    p = Path(os.path.realpath(str(raw)))
    real_root = Path(os.path.realpath(str(root)))
    if p == real_root or p in real_root.parents:
        return f"'{target}' is the repository itself or a directory above it"
    home = Path(os.path.realpath(str(Path.home())))
    if p == home or p in home.parents:  # ~/.ssh, the global git config, the installed plugin
        return f"'{target}' is your home directory or a directory above it"
    try:
        rel = p.relative_to(real_root).as_posix()
    except ValueError:
        return None
    if not p.is_dir():
        return None
    prefix = rel.rstrip("/") + "/"
    pglobs, sglobs = globs(root, "protected-paths"), globs(root, "secret-paths")
    hit = next((g for g, _ in pglobs if g.startswith(prefix)), None)
    if hit:
        return f"'{rel}' contains a protected path ({hit})"
    tracked = (git(root, "ls-files", "-z", "--", rel) or "").split("\0")
    for f in filter(None, tracked):
        if glob_hit(f, pglobs):
            return f"'{rel}' contains the protected file '{f}'"
        if not _secret_template(f) and glob_hit(f, sglobs):
            return f"'{rel}' contains the tracked secret '{f}'"
    return None




BRACE_RE = re.compile(r"(?<!\$)\{([^{}]*,[^{}]*)\}")


def old_braces(word):
    """0.4.0's `guards._braces` (0025 S10): the bounded expansion must give its list, in its order, under the cap."""
    m = BRACE_RE.search(word)
    if not m:
        return [word]
    out = []
    for alt in m.group(1).split(","):
        out += [w for w in old_braces(word[: m.start()] + alt + word[m.end() :]) if w not in out]
    return out
