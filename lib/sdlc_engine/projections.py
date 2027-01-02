"""Engine-managed projections and their ledger in install-state (intent 0035, ADR 0008).

A projection is content the engine places inside a repository on a harness's behalf: a v1 Markdown region
(`md-region`), `sdlc-*` keys in a JSON file (`json-keys`), whole `sdlc-*` tables in a TOML file (`toml-tables`), an
`sdlc-*` symlink (`symlink`), a file under an `sdlc-*` name (`file`), or, since 0039, items appended to arrays of a
shared JSON file (`json-items`: Codex's `.codex/hooks.json` matcher groups, each handler marked by an `sdlc-*`
statusMessage). Each one is recorded in install-state's
`projections` object, keyed by path, then by harness, with a hash of what the engine wrote:

    {"AGENTS.md": {"kind": "md-region", "owners": {"codex": {"sha256": "…", "version": "…"}}}}

The ledger only narrows what the engine may touch: content that exists and isn't recorded is refused, recorded
content whose hash no longer matches (`modified`) is kept, and every name in a shared namespace starts with `sdlc-`.
Every target is validated before the first write; each write is atomic (a temporary file in the same directory,
fsync, os.replace), never through a symlink, and the caller saves the ledger right after each target.
Stdlib only (Python 3.9+): no TOML library is used at runtime.
"""

import hashlib
import json
import os
import posixpath
import re
import stat
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

PREFIX = "sdlc-"
KINDS = ("md-region", "json-keys", "toml-tables", "symlink", "file", "json-items")
SUPPORTED = ("claude", "codex", "gemini", "opencode")


class ProjectionRefused(ValueError):
    """A projection that must not be applied or removed: nothing was written for it."""

    def __init__(self, path, reason, procedure, name=None):
        self.path, self.name, self.reason, self.procedure = path, name, reason, procedure
        where = f"`{path}`" + (f" {name}" if name else "")
        super().__init__(f"{where}: {reason}. Nothing was written. Procedure: {procedure}")


@dataclass(frozen=True)
class Projection:
    """What one harness wants at one path. `names` and `content` depend on the kind:
    md-region   names (harness,)            content: the section text
    json-keys   names ((key, …), …)         content: (value, …), one per name
    toml-tables names ("a.sdlc-x", …)       content: ("key = value\\n…", …), each table's body
    symlink     names ()                    content: the relative link target
    file        names ()                    content: the bytes
    json-items  names ((key, …), …)         content: (item, …), one array item per pointer (0039)"""

    harness: str
    kind: str
    path: str
    names: tuple = ()
    content: object = None


@dataclass
class Action:
    spec: Projection
    op: str  # create | replace | noop | keep
    old: object = None  # the bytes (or link target) on disk, None when absent
    new: object = None  # the bytes (or link target) to write
    entry: dict = field(default_factory=dict)  # the owner entry recorded once written
    also: tuple = ()  # co-owners re-recorded with the same bytes (0037 review round 1, H-1)


# ---------------------------------------------------------------- shared helpers


def sha256(data):
    if isinstance(data, str):
        data = data.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def _version():
    from . import cli

    return cli.plugin_version()


def atomic_write(path, data, mode=None, prefix=".sdlc-tmp-", fsync_dir=False):
    """Replace path with data (bytes, or text written with newline="") atomically: a temporary file in the same
    directory (named `prefix`…), fsync, then os.replace, then with `fsync_dir` an fsync of the directory. The mode is
    kept (0o644 for a new file); a failure leaves path as it was."""
    path = Path(path)
    if mode is None:
        mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, temporary = tempfile.mkstemp(prefix=prefix, dir=str(path.parent))
    try:
        if isinstance(data, str):
            stream = os.fdopen(fd, "w", encoding="utf-8", newline="")
        else:
            stream = os.fdopen(fd, "wb")
        with stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    if fsync_dir:
        try:
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_CLOEXEC", 0))
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:  # path is replaced by now, and some network file systems refuse this (0053 review round 7)
            pass


def _refuse(path, reason, procedure, name=None):
    from .lifecycle import LOCAL_LEDGER, LOCAL_PATHS

    if procedure is LEDGER_FIX and path in LOCAL_PATHS:  # `sdlc repair` moves these entries to a ledger of their own
        reason = reason.replace("install-state records", "the ledger records")
        procedure = (f"remove that entry by hand from {LOCAL_LEDGER}, or from .aiops/install-state.json if it is still "
                     "there, then run the command again")
    raise ProjectionRefused(path, reason, procedure, name)


BUG = "this is an engine defect: report it with `sdlc feedback`"
LEDGER_FIX = ("remove that entry from .aiops/install-state.json by hand (a human edit, reviewed like any "
              "install-state change), then run the command again")
SEP_RE = re.compile(r"(\r?\n){0,2}")  # the separator TomlKind records before a table it appends


def _parts(path):
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        _refuse(path, "not a plain relative path inside the repository root (outside it, or empty)", BUG)
    parts = path.split("/")
    if any(p in ("", ".", "..") for p in parts):
        _refuse(path, "not a plain relative path inside the repository root (outside it, or with `.`/`..`)", BUG)
    return parts


def check(spec):
    """Validate a projection on its own, before any I/O: kind, harness, path and the `sdlc-` rule."""
    if spec.kind not in KINDS:
        _refuse(spec.path, f"unknown projection kind {spec.kind!r}", BUG)
    if spec.harness not in SUPPORTED:
        _refuse(spec.path, f"unknown harness {spec.harness!r}", BUG)
    parts = _parts(spec.path)
    prefix = f"every name the engine creates in a shared namespace must start with `{PREFIX}`; {BUG}"
    if spec.kind == "md-region":
        if tuple(spec.names) != (spec.harness,) or not isinstance(spec.content, str):
            _refuse(spec.path, "an md-region names only its harness and holds text", BUG)
    elif spec.kind in ("file", "symlink"):
        if not any(p.startswith(PREFIX) for p in parts):
            _refuse(spec.path, f"no component of the path starts with `{PREFIX}`", prefix)
        if spec.kind == "file" and not isinstance(spec.content, bytes):
            _refuse(spec.path, "a file projection holds bytes", BUG)
        if spec.kind == "symlink":
            target = spec.content
            if not isinstance(target, str) or not target or target.startswith("/") or "\\" in target:
                _refuse(spec.path, "a symlink target must be a relative path", BUG)
            resolved = posixpath.normpath(posixpath.join(posixpath.dirname(spec.path), target))
            if resolved == ".." or resolved.startswith("../"):
                _refuse(spec.path, f"the link target {target!r} resolves outside the repository root", BUG)
    elif spec.kind == "json-items":
        if not spec.names or len(spec.names) != len(spec.content or ()):
            _refuse(spec.path, "pointers and items must pair one to one", BUG)
        for pointer, value in zip(spec.names, spec.content):
            if not (isinstance(pointer, tuple) and pointer and all(isinstance(k, str) and k for k in pointer)):
                _refuse(spec.path, f"invalid pointer {pointer!r}", BUG)
            problem = _item_problem(value)
            if problem:
                _refuse(spec.path, problem, prefix if PREFIX in problem else BUG)
    else:
        if not spec.names or len(spec.names) != len(spec.content or ()):
            _refuse(spec.path, "names and content must pair one to one", BUG)
        for name in spec.names:
            if spec.kind == "json-keys":
                ok = isinstance(name, tuple) and name and all(isinstance(k, str) and k for k in name)
                last = name[-1] if ok else ""
            else:
                ok = isinstance(name, str) and TOML_HEADER_RE.match(name) is not None
                last = name.rsplit(".", 1)[-1] if ok else ""
            if not ok:
                _refuse(spec.path, f"invalid owned name {name!r}", BUG)
            if not last.startswith(PREFIX):
                _refuse(spec.path, f"the owned name {name!r} lacks the `{PREFIX}` prefix", prefix, name=str(name))


def _confined(root, spec):
    """root/path, refusing a symlink on any parent directory (and on the path itself unless it is a symlink
    projection), or anything that would leave the root."""
    parts = _parts(spec.path)
    p = Path(root)
    for part in parts[:-1]:
        p = p / part
        if p.is_symlink():
            _refuse(spec.path, f"`{p.relative_to(root)}` on its path is a symlink; the engine never writes through one",
                    "replace that link with a real directory, or remove it, and run the command again")
        if p.exists() and not p.is_dir():
            _refuse(spec.path, f"`{p.relative_to(root)}` on its path is not a directory",
                    "move that file away and run the command again")
    target = p / parts[-1]
    if spec.kind != "symlink" and target.is_symlink():
        _refuse(spec.path, "it is a symlink; the engine never writes through one",
                "remove the link (or record a real file there) and run the command again")
    if spec.kind not in ("symlink",) and target.exists() and not target.is_file():
        _refuse(spec.path, "it exists and is not a regular file", "move it away and run the command again")
    return target


def _missing_dirs(root, spec):
    out, p = [], Path(root)
    for part in spec.path.split("/")[:-1]:
        p = p / part
        if not p.exists():
            out.append(str(p.relative_to(root)).replace(os.sep, "/"))
    return out


def _owners(ledger, spec):
    entry = ledger.get(spec.path)
    if entry is None:
        return {}
    if not isinstance(entry, dict) or not isinstance(entry.get("owners", {}), dict):
        _refuse(spec.path, "install-state records a malformed entry", LEDGER_FIX)
    if entry.get("kind") != spec.kind:
        _refuse(spec.path, f"install-state records it as {entry.get('kind')!r}, not {spec.kind!r}",
                "unbind the harness that owns it first, then run the command again")
    return entry.get("owners") or {}


NOT_RECORDED = "remove or rename the existing one yourself (it isn't the engine's), then run the command again"


# ---------------------------------------------------------------- whole files and symlinks


class FileKind:
    name = "file"

    def plan(self, root, spec, ledger):
        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        entry = {"sha256": sha256(spec.content), "version": _version()}
        if not target.exists():
            dirs = _missing_dirs(root, spec)
            prior = (owners.get(spec.harness) or {}).get("created_dirs") or []
            entry["created_dirs"] = sorted(set(prior) | set(dirs))
            return Action(spec, "create", None, spec.content, entry)
        disk = target.read_bytes()
        if not owners:
            _refuse(spec.path, "it exists and is not recorded in install-state", NOT_RECORDED)
        entry["created_dirs"] = (owners.get(spec.harness) or next(iter(owners.values()))).get("created_dirs") or []
        if sha256(disk) not in {o.get("sha256") for o in owners.values()}:
            return Action(spec, "keep", disk, disk, owners.get(spec.harness) or {})
        if disk == spec.content:
            return Action(spec, "noop", disk, disk, entry)
        others = sorted(h for h in owners if h != spec.harness)
        if others:
            # 0037 review round 1, H-1: a shared file moves only if every owner still has what it recorded and every
            # co-owner's own projection now wants these exact bytes; then all of them are re-recorded together
            current = all(o.get("sha256") == sha256(disk) for o in owners.values())
            if not (current and all(_wants(h, spec.path) == spec.content for h in others)):
                _refuse(spec.path, f"it is shared with {', '.join(others)} and they want different content",
                        "unbind the other harness first, then run the command again")
            return Action(spec, "replace", disk, spec.content, entry, tuple(others))
        return Action(spec, "replace", disk, spec.content, entry)

    def write(self, root, action):
        target = Path(root) / action.spec.path
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, action.new)

    def state(self, root, path, owner):
        p = Path(root) / path
        if p.is_symlink() or not p.is_file():
            return "missing"
        return "current" if sha256(p.read_bytes()) == owner.get("sha256") else "modified"

    def delete(self, root, path, owner, others):
        if not others:
            (Path(root) / path).unlink()
        return True


class SymlinkKind(FileKind):
    name = "symlink"

    def plan(self, root, spec, ledger):
        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        entry = {"target": spec.content, "version": _version()}
        if not os.path.lexists(target):
            prior = (owners.get(spec.harness) or {}).get("created_dirs") or []
            entry["created_dirs"] = sorted(set(prior) | set(_missing_dirs(root, spec)))
            return Action(spec, "create", None, spec.content, entry)
        if not target.is_symlink():
            _refuse(spec.path, "it exists and is not a symlink", NOT_RECORDED)
        cur = os.readlink(target)
        if not owners:
            _refuse(spec.path, "it exists and is not recorded in install-state", NOT_RECORDED)
        entry["created_dirs"] = (owners.get(spec.harness) or next(iter(owners.values()))).get("created_dirs") or []
        if cur not in {o.get("target") for o in owners.values()}:
            return Action(spec, "keep", cur, cur, owners.get(spec.harness) or {})
        if cur == spec.content:
            return Action(spec, "noop", cur, cur, entry)
        others = [h for h in owners if h != spec.harness]
        if others:
            _refuse(spec.path, f"it is shared with {', '.join(sorted(others))} and they want another target",
                    "unbind the other harness first, then run the command again")
        return Action(spec, "replace", cur, spec.content, entry)

    def write(self, root, action):
        target = Path(root) / action.spec.path
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.parent / f".sdlc-tmp-{os.getpid()}-{target.name}"
        if os.path.lexists(temporary):
            os.unlink(temporary)
        os.symlink(action.new, temporary)
        try:
            os.replace(temporary, target)
        except BaseException:
            os.unlink(temporary)
            raise

    def state(self, root, path, owner):
        p = Path(root) / path
        if not p.is_symlink():
            return "modified" if os.path.lexists(p) else "missing"
        return "current" if os.readlink(p) == owner.get("target") else "modified"

    def delete(self, root, path, owner, others):
        if not others:
            os.unlink(Path(root) / path)
        return True


KIND_IMPL = {"file": FileKind(), "symlink": SymlinkKind()}


def _impl(kind):
    impl = KIND_IMPL.get(kind)
    if impl is None:
        raise ProjectionRefused("?", f"projection kind {kind!r} is not available", BUG)
    return impl


# ---------------------------------------------------------------- the API


def plan(root, specs, ledger):
    """[Action] for specs against the disk and ledger (the `projections` object): validates every spec first, so a
    refusal (ProjectionRefused) leaves nothing written."""
    root = Path(root)
    for spec in specs:
        check(spec)
    _validate_targets(root, ledger, [s.path for s in specs])
    return [_impl(spec.kind).plan(root, spec, ledger) for spec in specs]


def _validate_targets(root, ledger, paths):
    """validate_entry for each recorded entry a bind will merge into, before anything is planned or written
    (0036 review round 1, R3-4): a tampered fact is refused, never merged."""
    for path in sorted(set(paths)):
        if path in ledger:
            validate_entry(root, path, ledger[path])


FACTS = ("created_file", "created_dirs", "created_parents", "empty_inner")  # the target's, not an owner's (0036 S1)


def _merge_facts(into, facts):
    """Merge one record's facts into `into`: a file the engine created stays created, directories and parents are a
    union, and the first inner text recorded for a parent wins."""
    if "created_file" in facts:
        into["created_file"] = bool(into.get("created_file")) or facts["created_file"] is True
    if "created_dirs" in facts:
        into["created_dirs"] = sorted(set(into.get("created_dirs") or []) | set(facts["created_dirs"] or []))
    if "created_parents" in facts:
        seen = {tuple(p) for p in into.get("created_parents") or []} | {tuple(p) for p in facts["created_parents"] or []}
        into["created_parents"] = sorted(list(p) for p in seen)
    if "empty_inner" in facts:
        inner = dict(into.get("empty_inner") or {})
        for k, v in (facts["empty_inner"] or {}).items():
            inner.setdefault(k, v)
        into["empty_inner"] = inner
    return into


def _facts(entry):
    """The target's facts: the entry's own, plus any a 0.6.0 ledger left on its owners. Reads only."""
    out = {k: entry[k] for k in FACTS if k in entry}
    for owner in (entry.get("owners") or {}).values():
        _merge_facts(out, {k: owner[k] for k in FACTS if k in owner})
    return out


def _lift(entry):
    """Move owner-level facts (a 0.6.0 ledger) to the entry, so removing an owner never loses them."""
    facts = _facts(entry)
    for owner in (entry.get("owners") or {}).values():
        for k in FACTS:
            owner.pop(k, None)
    entry.update(facts)
    return entry


def _prune(entry):
    """Keep only the JSON parents, and their inner text, still above a key a remaining owner records (0036 R3-1): a
    parent one owner created goes with that owner's keys, so it must not stay recorded for the next one."""
    if entry.get("kind") != "json-keys":
        return entry
    names = [tuple(n) for o in (entry.get("owners") or {}).values() for n in o.get("names") or []]
    prefixes = {n[:depth] for n in names for depth in range(len(n))}
    if "created_parents" in entry:
        entry["created_parents"] = [p for p in entry["created_parents"] if tuple(p) in prefixes]
    if "empty_inner" in entry:
        keys = {_pkey(pre) for pre in prefixes}
        entry["empty_inner"] = {k: v for k, v in entry["empty_inner"].items() if k in keys}
    return entry


def _record(ledger, spec, entry):
    slot = ledger.setdefault(spec.path, {"kind": spec.kind, "owners": {}})
    owner = {k: v for k, v in entry.items() if k not in FACTS}
    _lift(slot)
    _merge_facts(slot, {k: entry[k] for k in FACTS if k in entry})
    slot["owners"][spec.harness] = owner


def _recorded(ledger, spec, entry):
    """True if recording entry would leave the ledger as it is."""
    import copy

    slot = ledger.get(spec.path)
    if slot is None:
        return False
    trial = {spec.path: copy.deepcopy(slot)}
    _record(trial, spec, entry)
    return trial[spec.path] == slot


def apply(root, actions, ledger, save):
    """Write each action's target atomically, record it, and call save(ledger) right after it, so the ledger always
    matches the disk. Each target is planned again just before its write (an earlier action may share its file).
    Returns the paths written."""
    root, written = Path(root), []
    _validate_targets(root, ledger, [a.spec.path for a in actions])
    for action in actions:
        fresh = _impl(action.spec.kind).plan(root, action.spec, ledger)
        if fresh.op == "keep":
            continue
        if fresh.op in ("create", "replace"):
            _impl(fresh.spec.kind).write(root, fresh)
            written.append(fresh.spec.path)
        elif _recorded(ledger, fresh.spec, fresh.entry):
            continue
        _record(ledger, fresh.spec, fresh.entry)
        for harness in fresh.also:  # H-1: the co-owners now have the same bytes on disk, as recorded
            prior = ledger[fresh.spec.path]["owners"].get(harness) or {}
            _record(ledger, replace(fresh.spec, harness=harness),
                    {**prior, "sha256": fresh.entry["sha256"], "version": fresh.entry["version"]})
        save(ledger)
    return written


def overwrite(root, action, ledger, save):
    """Write an overwrite_action, record it and save, as apply() does for the others."""
    _impl(action.spec.kind).write(Path(root), action)
    _record(ledger, action.spec, action.entry)
    save(ledger)
    return action.spec.path


def overwrite_action(root, spec, ledger):
    """The Action that replaces a file edited by hand (0053 contract 12): planned against a copy of the ledger that
    records what is on disk now. For codex's hook items that is the item with our `sdlc-` marker at each pointer; the
    human's own hooks aren't in it, so they stay. Refuses an entry the engine wouldn't have written, or a file it
    can't read."""
    return _impl(spec.kind).plan(Path(root), spec, _as_on_disk(Path(root), spec, ledger))


def _as_on_disk(root, spec, ledger):
    import copy

    validate_entry(root, spec.path, ledger.get(spec.path))
    out = copy.deepcopy(ledger)
    owner = out[spec.path]["owners"][spec.harness]
    target = _confined(root, spec)
    if spec.kind == "file":
        owner["sha256"] = sha256(target.read_bytes())
        return out
    kind, (_old, doc) = KIND_IMPL["json-items"], KIND_IMPL["json-items"].read(spec.path, target)
    items = []
    for item in owner["items"]:
        pointer = tuple(item["pointer"])
        marks = _markers(item["value"])
        groups = [el for el in kind.array(spec.path, doc, pointer) or [] if _markers(el) & marks or _runs_launcher(el)]
        if len(groups) > 1 or groups and not (_markers(groups[0]) & marks or _runs_launcher(groups[0], only=True)):
            _refuse(spec.path, "more than one matcher group is the engine's or runs its launcher, or one also runs a "
                    "hook of yours", "leave one group that runs only .codex/sdlc-hook.sh, then run the command again",
                    name=_pkey(pointer))  # fmt: skip
        items += [(pointer, el) for el in groups]
    owner["items"] = [{"pointer": list(p), "value": v} for p, v in items]
    owner["sha256"] = _items_canon(items)
    return out


def _owner_state(root, path, kind, owner):
    try:
        return _impl(kind).state(Path(root), path, owner)
    except OSError:  # it can't be read, so it can't be told from an edited one (0059 review round 2)
        return "modified"


def validate_entry(root, path, entry):
    """Refuse (ProjectionRefused) a recorded ledger entry the engine would never have written, before anything reads
    or deletes it (review round 1, H-1): a known kind and harnesses, a plain relative path inside the root, no
    symlink on a parent directory, and the `sdlc-` rule on its recorded names (an md-region: a guidance target).
    Since round 2, also every owner field remove() acts on (`_validate_owner`)."""
    if not isinstance(entry, dict) or entry.get("kind") not in KINDS:
        _refuse(path, "install-state records an unknown projection kind", LEDGER_FIX)
    owners = entry.get("owners")
    if not isinstance(owners, dict) or any(h not in SUPPORTED or not isinstance(o, dict) for h, o in owners.items()):
        _refuse(path, "install-state records an unknown harness or a malformed owner", LEDGER_FIX)
    try:
        parts = _parts(path)
    except ProjectionRefused:
        _refuse(path, "install-state records a path outside the repository root", LEDGER_FIX)
    p = Path(root)
    for part in parts[:-1]:
        p = p / part
        if p.is_symlink():
            _refuse(path, f"`{p.relative_to(root)}` on its recorded path is a symlink", LEDGER_FIX)
    kind = entry["kind"]
    if kind == "md-region":
        if path not in guidance_targets():
            _refuse(path, "install-state records a guidance region outside the guidance files", LEDGER_FIX)
    elif kind in ("file", "symlink"):
        if not any(part.startswith(PREFIX) for part in parts):
            _refuse(path, f"install-state records a path with no `{PREFIX}` component", LEDGER_FIX)
    elif kind == "json-items":
        pass  # its items, pointers and markers: _validate_owner
    else:
        for owner in owners.values():
            names = owner.get("names")
            if not isinstance(names, list) or not names:
                _refuse(path, "install-state records no owned names", LEDGER_FIX)
            for name in names:
                if kind == "json-keys":
                    ok = isinstance(name, list) and name and all(isinstance(k, str) and k for k in name)
                    last = name[-1] if ok else ""
                else:
                    ok = isinstance(name, str) and TOML_HEADER_RE.match(name) is not None
                    last = name.rsplit(".", 1)[-1] if ok else ""
                if not ok or not last.startswith(PREFIX):
                    _refuse(path, f"install-state records the name {name!r} without the `{PREFIX}` prefix",
                            LEDGER_FIX)
    for owner in owners.values():
        _validate_owner(path, kind, owner)
    facts = {k: entry[k] for k in FACTS if k in entry}
    if facts:  # the target's facts (0036 S1): the same checks, against every owner's recorded names
        names, items = [], []
        for owner in owners.values():
            for name in owner.get("names") or []:
                if name not in names:
                    names.append(name)
            items.extend(owner.get("items") or [])
        _validate_owner(path, kind, {**facts, "names": names, "items": items})


def _validate_owner(path, kind, owner):
    """The removal metadata of one owner (review round 2, R2-1 to R2-3): what the engine itself records, nothing else.
    `created_dirs`: plain relative paths, each a proper ancestor of path (so the parent walk above has checked it for
    links); `created_file`: a bool; `seps`: a newline-only separator per recorded table; `created_parents`: a proper
    prefix of a recorded key path; `empty_inner`: whitespace only."""
    dirs = owner.get("created_dirs", [])
    if not isinstance(dirs, list):
        _refuse(path, "install-state records `created_dirs` that isn't a list", LEDGER_FIX)
    for d in dirs:
        try:
            ok = isinstance(d, str) and "/".join(_parts(d)) == d and path.startswith(d + "/")
        except ProjectionRefused:
            ok = False
        if not ok:
            _refuse(path, f"install-state records the created directory {d!r}, not a directory above this path",
                    LEDGER_FIX)
    if not isinstance(owner.get("created_file", False), bool):
        _refuse(path, "install-state records a `created_file` that isn't true or false", LEDGER_FIX)
    if kind == "toml-tables":
        seps = owner.get("seps", {})
        if not isinstance(seps, dict) or any(
            n not in owner["names"] or not isinstance(v, str) or not SEP_RE.fullmatch(v) for n, v in seps.items()
        ):
            _refuse(path, "install-state records a table separator that isn't newlines before a recorded table",
                    LEDGER_FIX)
    if kind == "json-items":
        items = owner.get("items")
        if not isinstance(items, list) or not items:
            _refuse(path, "install-state records no owned items", LEDGER_FIX)
        for item in items:
            pointer = item.get("pointer") if isinstance(item, dict) else None
            if not (isinstance(pointer, list) and pointer and all(isinstance(k, str) and k for k in pointer)):
                _refuse(path, "install-state records an item whose pointer isn't a list of keys", LEDGER_FIX)
            problem = _item_problem(item.get("value"))
            if problem:
                _refuse(path, f"install-state records an item that isn't the engine's: {problem}", LEDGER_FIX)
        pointers = [tuple(i["pointer"]) for i in items]
        parents = owner.get("created_parents", [])
        if not isinstance(parents, list) or any(
            not isinstance(pp, list) or not pp or not all(isinstance(k, str) for k in pp)
            or not any(len(pp) <= len(n) and tuple(pp) == n[: len(pp)] for n in pointers)
            for pp in parents
        ):
            _refuse(path, "install-state records a created parent that isn't on a recorded pointer", LEDGER_FIX)
        inner = owner.get("empty_inner", {})
        if not isinstance(inner, dict) or any(not isinstance(v, str) or v.strip() for v in inner.values()):
            _refuse(path, "install-state records `empty_inner` text that isn't whitespace", LEDGER_FIX)
    if kind == "json-keys":
        names = [tuple(n) for n in owner["names"]]
        parents = owner.get("created_parents", [])
        if not isinstance(parents, list) or any(
            not isinstance(pp, list) or not pp or not all(isinstance(k, str) for k in pp)
            or not any(len(pp) < len(n) and tuple(pp) == n[: len(pp)] for n in names)
            for pp in parents
        ):
            _refuse(path, "install-state records a created parent that isn't above a recorded key", LEDGER_FIX)
        inner = owner.get("empty_inner", {})
        if not isinstance(inner, dict) or any(not isinstance(v, str) or v.strip() for v in inner.values()):
            _refuse(path, "install-state records `empty_inner` text that isn't whitespace", LEDGER_FIX)


def refuse_local(ledger):
    from . import lifecycle

    problem = lifecycle.local_problem(ledger)
    if problem:
        _refuse(lifecycle.LOCAL_LEDGER, *problem)


def validate_ledger(root, ledger, harness=None):
    """validate_entry for every recorded entry (only those harness owns, when given), after the machine-local ledger's
    own problem: unreadable, or a path recorded in both ledgers (0053 S15)."""
    refuse_local(ledger)
    for path in sorted(ledger):
        entry = ledger[path]
        owners = entry.get("owners") if isinstance(entry, dict) else None
        if harness is None or not isinstance(owners, dict) or harness in owners:  # malformed: refused, never read
            validate_entry(root, path, entry)


def status(root, ledger, desired=None):
    """[(path, kind, harness, status)] for every recorded owner, sorted: current, stale (on disk as recorded, but the
    running plugin's projection in `desired` differs), modified (changed since recorded) or missing."""
    root = Path(root)
    want = {(s.path, s.harness): s for s in (desired or [])}
    rows = []
    for path in sorted(ledger):
        entry = ledger[path]
        try:
            validate_entry(root, path, entry)
        except ProjectionRefused:  # never read: reported as modified, so upgrade and repair never touch it
            owners = (entry or {}).get("owners") if isinstance(entry, dict) else None
            kind = entry.get("kind") if isinstance(entry, dict) else None
            for harness in sorted(owners if isinstance(owners, dict) else {"?": None}):
                rows.append((path, str(kind), harness, "modified"))
            continue
        for harness in sorted(entry.get("owners") or {}):
            state = _owner_state(root, path, entry["kind"], {**entry["owners"][harness], "_harness": harness})
            spec = want.get((path, harness))
            if state == "current" and spec is not None:
                try:
                    if _impl(spec.kind).plan(root, spec, ledger).op == "replace":
                        state = "stale"
                except ProjectionRefused:
                    pass
            rows.append((path, entry["kind"], harness, state))
    return rows


def old_labels(root, ledger, desired, version):
    """[(path, harness)] recorded at another version although the file is unedited and holds what this engine writes:
    only the record is old (0059 R-8). A file the engine no longer projects, or refuses, isn't one."""
    want, found = {(s.path, s.harness): s for s in desired}, []
    for path, _kind, harness, state in status(root, ledger, desired):
        spec = want.get((path, harness))
        if state != "current" or spec is None or ledger[path]["owners"][harness].get("version") == version:
            continue
        try:
            if _impl(spec.kind).plan(Path(root), spec, ledger).op == "noop":
                found.append((path, harness))
        except ProjectionRefused:
            pass
    return found


def _rmdirs(root, dirs):
    for rel in sorted(dirs, key=lambda d: -d.count("/")):
        try:
            os.rmdir(Path(root) / rel)
        except OSError:
            pass


def remove(root, harness, ledger, save, paths=None):
    """Remove what the ledger records for harness: (removed, kept). A recorded md-region section is removed even
    if edited (the region is the engine's by contract); any other kind that was modified is kept, listed and left
    recorded. A missing one is dropped from the ledger. save(ledger) runs after each target."""
    root, removed, kept, dirs = Path(root), [], [], set()
    validate_ledger(root, {p: e for p, e in ledger.items() if paths is None or p in paths}, harness)  # H-1: first
    for path in sorted(ledger):
        if paths is not None and path not in paths:
            continue
        entry = ledger[path]
        owners = entry.get("owners") or {}
        if harness not in owners:
            continue
        impl, owner = _impl(entry["kind"]), {**owners[harness], "_harness": harness}
        state = impl.state(root, path, owner)
        if state == "modified" and entry["kind"] != "md-region":
            kept.append(path)
            continue
        others = {h: o for h, o in owners.items() if h != harness}
        facts = _facts(entry)  # the target's (0036 S1): the file goes only with its last owner
        if state != "missing":
            impl.delete(root, path, {**owner, **facts, "created_file": not others and facts.get("created_file") is True},
                        others)
            removed.append(path)
        if not others:
            dirs |= set(facts.get("created_dirs") or [])
            _rmdirs(root, dirs)
        _lift(entry)
        del owners[harness]
        if not owners:
            del ledger[path]
        else:
            _prune(entry)
        save(ledger)
    _rmdirs(root, dirs)  # again: a directory shared by several targets is empty only once all of them are gone
    return removed, kept


CODEX_LAUNCHER, CODEX_HOOKS = ".codex/sdlc-hook.sh", ".codex/hooks.json"
CODEX_EVENTS = ("PreToolUse", "UserPromptSubmit", "Stop")
CODEX_NOTE = (
    "Codex runs these hooks only in a trusted project, after you review them in `/hooks`.\n"
    "Codex pins that trust to each hook's hash: a hook changed by `sdlc upgrade` or `sdlc repair` is skipped until "
    "you review it again in `/hooks`.\n"
    "The hooks name the engine they run ({engine}): when you review them in /hooks, check that it is an engine you "
    "installed. .codex/hooks.json and .codex/sdlc-hook.sh are machine-local (git-ignored): each clone runs sdlc bind "
    "codex or sdlc repair once.\n"
    "The hooks are a guardrail; CI's approval audit is the guarantee.\n"
    "The launcher runs that engine with -I, never this working tree's, $ZOUJ_SDLC_LIB or the first python3 on PATH."
)


def _engine_note(note):
    """A harness note naming the engine that runs this command, the one just bound."""
    from . import engine_record

    engine = engine_record.running()
    lib, py = (engine_record.shown(p, os.environ.get("HOME", "")) for p in (engine.lib, engine.py))
    return note.replace("{engine}", f"{lib}, {engine.version}, run by {py}")


def render_engine(text, engine):
    """`text` with the engine placeholders filled (0053 contracts 1, 2; `…-json}}` as an ASCII JSON string), or
    ProjectionRefused when a value can't sit between single quotes as it is: nothing is escaped for the shell, so
    nothing can be escaped wrongly."""
    from . import engine_record

    reason = engine_record.unquotable(engine)
    if reason:
        raise ProjectionRefused("the engine constants", reason, engine_record.INSTALL + ", then run the command from it")
    for name, value in (("python", engine.py), ("dir", engine.lib), ("version", engine.version)):
        text = text.replace("{{sdlc:engine-" + name + "}}", value)
        text = text.replace("{{sdlc:engine-" + name + "-json}}", json.dumps(value, ensure_ascii=True))
    return text


def _rendered(name):
    """A launcher template's bytes for the engine that runs this command."""
    from . import asset_resources, engine_record

    text = asset_resources.read_text(f"templates/bindings/{name}")
    return render_engine(text, engine_record.running()).encode("utf-8")


def _codex_hooks():
    """0039 (R-10): codex's launcher (a `file`) and its three hook matcher groups (one `json-items` projection)."""
    launcher = _rendered("codex-hook.sh")
    groups = json.loads(_rendered("codex-hooks.json"))["hooks"]
    return [Projection("codex", "file", CODEX_LAUNCHER, (), launcher),
            Projection("codex", "json-items", CODEX_HOOKS, tuple(("hooks", e) for e in CODEX_EVENTS),
                       tuple(groups[e][0] for e in CODEX_EVENTS))]


OPENCODE_LAUNCHER, OPENCODE_PLUGIN = ".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts"
OPENCODE_NOTE = (
    "OpenCode loads project plugins with no review step: .opencode/plugins/sdlc-zouj.ts runs at OpenCode's next start.\n"
    "If OpenCode can't load the plugin it skips it and the guards are off: check OpenCode's log after each start and "
    "upgrade (written for OpenCode v2.6.6's plugin API).\n"
    "The idle check runs `make check` and can only warn, in OpenCode's log; approvals typed in OpenCode are not "
    "accepted (run `sdlc approve` in your own terminal).\n"
    "The plugin and its launcher name the engine they run ({engine}): check that it is an engine you installed. Both "
    "are machine-local (git-ignored): each clone runs sdlc bind opencode or sdlc repair once.\n"
    "The plugin is a guardrail; CI's approval audit is the guarantee.\n"
    "The launcher runs that engine with -I, never this working tree's, $ZOUJ_SDLC_LIB or the first python3 on PATH."
)


def _opencode_files():
    """0040 (R-10): opencode's launcher and plugin, as `file` projections (its agents come through the mapping)."""
    return [Projection("opencode", "file", path, (), _rendered(name))
            for path, name in ((OPENCODE_LAUNCHER, "opencode-hook.sh"), (OPENCODE_PLUGIN, "opencode-plugin.ts"))]


def opencode_note(written):
    """R-14's lines, when a bind, upgrade or repair wrote opencode's plugin or launcher; else None."""
    return _engine_note(OPENCODE_NOTE) if {OPENCODE_LAUNCHER, OPENCODE_PLUGIN} & set(written) else None


def hooks_note(written):
    """Every harness note the written paths call for (codex's hooks, opencode's plugin), or None."""
    notes = [n for n in (codex_hooks_note(written), opencode_note(written)) if n]
    return "\n".join(notes) or None


def _held(path):
    """The human-owned harness files an agent-run bind leaves to the human while the rest goes on (0039 R-13, 0040
    R-13): codex's hooks and launcher, and opencode's launcher, plugins and sdlc- agents."""
    return path in (CODEX_LAUNCHER, CODEX_HOOKS) or path.startswith(".opencode/")


def codex_hooks_note(written):
    """R-14's lines, when a bind, upgrade or repair wrote codex's hooks or launcher; else None."""
    return _engine_note(CODEX_NOTE) if {CODEX_LAUNCHER, CODEX_HOOKS} & set(written) else None


def desired(harness):
    """The projections the running plugin wants for harness: its guidance region (0035), then one `file` per
    rendered skill, agent and asset of every canonical mapping whose `bind` names it (0037 R-6), sorted by path,
    then for codex its launcher and hook items (0039 R-10), for opencode its launcher and plugin (0040 R-10). An unknown harness raises BindingFormatError, a
    ValueError."""
    from . import bindings

    profile, content = bindings._profile_section(harness)
    files = {}
    for mapping, base in _bound_mappings(harness):
        from . import canonical

        files.update(canonical.render_projection(mapping, base, _version()))
    return [Projection(harness, "md-region", profile["target"], (harness,), content)] + [
        Projection(harness, "file", path, (), data) for path, data in sorted(files.items())] + (
        _codex_hooks() if harness == "codex" else _opencode_files() if harness == "opencode" else [])


def _wants(harness, path):
    """The bytes harness's own `file` projection at path wants now, or None (a harness that doesn't project it)."""
    try:
        specs = desired(harness)
    except ValueError:
        return None
    return next((s.content for s in specs if s.kind == "file" and s.path == path), None)


def _bound_mappings(harness):
    """[(mapping, base)] for the canonical mappings (plugin root first, else the package) that bind harness."""
    import json as _json

    from . import canonical

    base = canonical.packaged()
    d = base.joinpath("harnesses")
    if not d.is_dir():
        return []
    out = []
    for p in sorted((p for p in d.iterdir() if p.name.endswith(".json")), key=lambda p: p.name):
        mapping = _json.loads(p.read_text())
        if harness in (mapping.get("bind") or []):
            out.append((mapping, base))
    return out


def _counts(paths):
    """`25 in .agents/skills, 3 in .agents/sdlc-assets`: files per top two directories (0037 R-10); a file right
    under a top directory counts in that directory (`2 in .codex`, 0039)."""
    tally = {}
    for path in paths:
        parts = path.split("/")
        top = "/".join(parts[:2]) if len(parts) > 2 else parts[0]
        tally[top] = tally.get(top, 0) + 1
    return ", ".join(f"{n} in {top}" for top, n in sorted(tally.items()))


def plugin_enabled(root):
    """True when the zouj-ai-sdlc plugin is also enabled for the repository (0037 R-10a): an `enabledPlugins` key
    `zouj-ai-sdlc@…` set to true in the project's .claude/settings.json or settings.local.json, or in the user's
    ~/.claude/settings.json. Decided by those settings only (review round 1, L-1: where the engine runs from says
    nothing); a symlinked file or `.claude` folder, a file over 1 MiB or one that doesn't parse is skipped."""
    import json as _json

    home = os.path.expanduser("~")
    files = [Path(root) / ".claude" / "settings.json", Path(root) / ".claude" / "settings.local.json"]
    if home and home != "~":
        files.append(Path(home) / ".claude" / "settings.json")
    for p in files:
        try:
            if p.parent.is_symlink() or p.is_symlink() or not p.is_file() or p.stat().st_size > 1 << 20:
                continue
            data = _json.loads(p.read_bytes().decode("utf-8"))
        except (OSError, ValueError):
            continue
        plugins = data.get("enabledPlugins") if isinstance(data, dict) else None
        if isinstance(plugins, dict) and any(str(k).startswith("zouj-ai-sdlc@") and v is True
                                             for k, v in plugins.items()):
            return True
    return False


TWICE = ("note: the zouj-ai-sdlc plugin is also enabled here, so each skill appears twice (`/zouj-ai-sdlc:<id>` and "
         "`/sdlc-<id>`). Keep both, or run `sdlc unbind claude` to keep only the plugin's.")


def guidance_targets():
    """Every path a harness profile binds guidance into (AGENTS.md, GEMINI.md)."""
    from . import bindings

    return sorted({p["target"] for p in bindings._profiles().values()})


# ---------------------------------------------------------------- JSON keys, spliced into the text


class _JsonError(ValueError):
    pass


def _strict_loads(text):
    def pairs(items):
        seen = set()
        for k, _ in items:
            if k in seen:
                raise _JsonError(f"duplicate key {k!r}")
            seen.add(k)
        return dict(items)

    try:
        return json.loads(text, object_pairs_hook=pairs)
    except _JsonError:
        raise
    except ValueError as exc:
        raise _JsonError(str(exc)) from None


def _ws(t, i):
    while i < len(t) and t[i] in " \t\r\n":
        i += 1
    return i


def _jvalue(t, i):
    """(node, end) for the JSON value starting at t[i]; t is already known to be strict JSON."""
    c = t[i]
    if c == "{":
        node, i = {"type": "obj", "start": i, "members": []}, _ws(t, i + 1)
        if t[i] == "}":
            node["end"] = i + 1
            return node, i + 1
        while True:
            kstart = i
            j = i + 1
            while t[j] != '"':
                j += 2 if t[j] == "\\" else 1
            key, kend = json.loads(t[kstart : j + 1]), j + 1
            i = _ws(t, _ws(t, kend) + 1)
            child, vend = _jvalue(t, i)
            node["members"].append({"key": key, "kstart": kstart, "kend": kend, "vstart": i, "vend": vend, "node": child})
            i = _ws(t, vend)
            if t[i] == ",":
                i = _ws(t, i + 1)
                continue
            node["end"] = i + 1
            return node, i + 1
    if c == "[":  # since 0039, each element's span too (json-items)
        node, i = {"type": "arr", "start": i, "items": []}, _ws(t, i + 1)
        if t[i] == "]":
            node["end"] = i + 1
            return node, i + 1
        while True:
            child, vend = _jvalue(t, i)
            node["items"].append({"vstart": i, "vend": vend, "node": child})
            i = _ws(t, vend)
            if t[i] == ",":
                i = _ws(t, i + 1)
                continue
            node["end"] = i + 1
            return node, i + 1
    if c == '"':
        j = i + 1
        while t[j] != '"':
            j += 2 if t[j] == "\\" else 1
        return {"type": "str"}, j + 1
    j = i
    while j < len(t) and t[j] not in ",]} \t\r\n":
        j += 1
    return {"type": "lit"}, j


def _jfind(root_node, path):
    """[(member, obj)] along path from the root object, as far as it exists."""
    out, obj = [], root_node
    for key in path:
        if obj["type"] != "obj":
            break
        m = next((m for m in obj["members"] if m["key"] == key), None)
        if m is None:
            break
        out.append((m, obj))
        obj = m["node"]
    return out


def _line_indent(t, i):
    s = t.rfind("\n", 0, i) + 1
    j = s
    while j < i and t[j] in " \t":
        j += 1
    return t[s:j]


class _Json:
    """One file's text and its layout: newline, indent unit, key/value separator."""

    def __init__(self, text):
        self.t = text
        self.nl = "\r\n" if "\r\n" in text else "\n"
        node = self.parse()
        self.unit, self.sep = None, ": "
        if node["members"]:
            first = node["members"][0]
            lead = text[node["start"] + 1 : first["kstart"]]
            if "\n" in lead:
                self.unit = lead.rsplit("\n", 1)[1]
            self.sep = text[first["kend"] : first["vstart"]]

    def parse(self):
        node, _ = _jvalue(self.t, _ws(self.t, 0))
        return node

    def dump(self, value, indent):
        if self.unit is None or indent is None:
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, indent=self.unit)
        return text.replace("\n", self.nl + indent)

    def member(self, key, value, indent):
        return json.dumps(key, ensure_ascii=False) + self.sep + self.dump(value, indent)

    def insert(self, obj, key, value):
        """Insert key at the end of obj; returns the replaced inner text when obj was empty, else None."""
        t, ms = self.t, obj["members"]
        if ms:
            lead = t[obj["start"] + 1 : ms[0]["kstart"]]
            if "\n" in lead:
                indent = lead.rsplit("\n", 1)[1]
                text = "," + self.nl + indent + self.member(key, value, indent)
            else:
                between = t[ms[0]["vend"] : ms[1]["kstart"]] if len(ms) > 1 else ", "
                text = between + self.member(key, value, None)
            self.t = t[: ms[-1]["vend"]] + text + t[ms[-1]["vend"] :]
            return None
        inner = t[obj["start"] + 1 : obj["end"] - 1]
        if self.unit is None:
            body = self.member(key, value, None)
        else:
            outer = _line_indent(t, obj["start"])
            body = self.nl + outer + self.unit + self.member(key, value, outer + self.unit) + self.nl + outer
        self.t = t[: obj["start"] + 1] + body + t[obj["end"] - 1 :]
        return inner

    def replace(self, member, value):
        t = self.t
        indent = None
        if self.unit is not None and "\n" in t[: member["kstart"]]:
            indent = _line_indent(t, member["kstart"])
        self.t = t[: member["vstart"]] + self.dump(value, indent) + t[member["vend"] :]

    def append(self, arr, value):
        """Append value to the array node arr (0039, json-items); returns the replaced inner text when arr was empty,
        else None."""
        t, items = self.t, arr["items"]
        if items:
            lead = t[arr["start"] + 1 : items[0]["vstart"]]
            if "\n" in lead:
                indent = lead.rsplit("\n", 1)[1]
                text = "," + self.nl + indent + self.dump(value, indent)
            else:
                between = t[items[0]["vend"] : items[1]["vstart"]] if len(items) > 1 else ", "
                text = between + self.dump(value, None)
            self.t = t[: items[-1]["vend"]] + text + t[items[-1]["vend"] :]
            return None
        inner = t[arr["start"] + 1 : arr["end"] - 1]
        if self.unit is None:
            body = self.dump(value, None)
        else:
            outer = _line_indent(t, arr["start"])
            body = self.nl + outer + self.unit + self.dump(value, outer + self.unit) + self.nl + outer
        self.t = t[: arr["start"] + 1] + body + t[arr["end"] - 1 :]
        return inner

    def replace_item(self, item, value):
        t = self.t
        indent = _line_indent(t, item["vstart"]) if self.unit is not None and "\n" in t[: item["vstart"]] else None
        self.t = t[: item["vstart"]] + self.dump(value, indent) + t[item["vend"] :]

    def delete_item(self, arr, k, inner=""):
        t, items = self.t, arr["items"]
        if len(items) == 1:
            self.t = t[: arr["start"] + 1] + inner + t[arr["end"] - 1 :]
        elif k == len(items) - 1:
            self.t = t[: items[k - 1]["vend"]] + t[items[k]["vend"] :]
        else:
            self.t = t[: items[k]["vstart"]] + t[items[k + 1]["vstart"] :]

    def delete(self, obj, member, inner=""):
        t, ms = self.t, obj["members"]
        k = ms.index(member)
        if len(ms) == 1:
            self.t = t[: obj["start"] + 1] + inner + t[obj["end"] - 1 :]
        elif k == len(ms) - 1:
            self.t = t[: ms[k - 1]["vend"]] + t[member["vend"] :]
        else:
            self.t = t[: member["kstart"]] + t[ms[k + 1]["kstart"] :]


def _jget(doc, path):
    for key in path:
        if not isinstance(doc, dict) or key not in doc:
            return False, None
        doc = doc[key]
    return True, doc


def _jdel(doc, path):
    ok, parent = _jget(doc, path[:-1])
    if ok and isinstance(parent, dict):
        parent.pop(path[-1], None)


def _empty_nested(v):
    return isinstance(v, dict) and all(_empty_nested(x) for x in v.values())


def _canon(names, values):
    return sha256(json.dumps([[list(n), v] for n, v in zip(names, values)], sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")))


def _pkey(path):
    return json.dumps(list(path), ensure_ascii=False)


class JsonKind:
    name = "json-keys"
    JSONC = ("make the file strict JSON (no comments, trailing commas or duplicate keys) by hand, then run the "
             "command again; JSON with comments isn't supported yet")

    def read(self, spec_path, target):
        try:
            text = target.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            _refuse(spec_path, "it isn't valid UTF-8", self.JSONC)
        try:
            doc = _strict_loads(text)
        except _JsonError as exc:
            _refuse(spec_path, f"it isn't strict JSON ({exc})", self.JSONC)
        if not isinstance(doc, dict):
            _refuse(spec_path, "its top level isn't a JSON object", "move the file away, then run the command again")
        return text, doc

    def plan(self, root, spec, ledger):
        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        mine = owners.get(spec.harness) or {}
        theirs = {tuple(n) for h, o in owners.items() if h != spec.harness for n in o.get("names") or []}
        for name in spec.names:
            if name in theirs:
                _refuse(spec.path, "another harness records this key", "unbind that harness first", name=_pkey(name))
        recorded = {tuple(n) for n in mine.get("names") or []}
        created_file = bool(mine.get("created_file"))
        if target.exists():
            old, doc = self.read(spec.path, target)
        else:
            old, doc, created_file = None, {}, True
        created_dirs = sorted(set(mine.get("created_dirs") or []) | set(_missing_dirs(root, spec)))
        if mine and old is not None:
            state = self.state(root, spec.path, mine)
            if state == "modified":
                return Action(spec, "keep", old.encode(), old.encode(), mine)
        for name in spec.names:
            present, _ = _jget(doc, name)
            if present and name not in recorded:
                _refuse(spec.path, "the key exists and is not recorded in install-state", NOT_RECORDED, name=_pkey(name))
        j = _Json(old if old is not None else "{}")
        if old is None:
            j.unit = "  "
        created_parents = [tuple(p) for p in mine.get("created_parents") or []]
        empty_inner = dict(mine.get("empty_inner") or {})
        for name, value in zip(spec.names, spec.content):
            node = j.parse()
            found = _jfind(node, name)
            for m, _ in found[:-1] if len(found) == len(name) else found:
                if m["node"]["type"] != "obj":
                    _refuse(spec.path, "a parent of the key isn't an object",
                            "change that parent into an object by hand, then run the command again", name=_pkey(name))
            if len(found) == len(name):
                j.replace(found[-1][0], value)
                continue
            obj = found[-1][0]["node"] if found else node
            depth = len(found)
            nested = value
            for key in reversed(name[depth + 1 :]):
                nested = {key: nested}
            if depth < len(name) - 1:
                created_parents.append(tuple(name[: depth + 1]))
            inner = j.insert(obj, name[depth], nested)
            if inner is not None:
                empty_inner.setdefault(_pkey(name[:depth]), inner)
        new = j.t if old is not None else j.t + "\n"
        self.verify(spec, doc, new, created_parents)
        entry = {
            "names": [list(n) for n in spec.names],
            "sha256": _canon(spec.names, spec.content),
            "created_parents": sorted(list(p) for p in set(created_parents)),
            "empty_inner": empty_inner,
            "created_file": created_file,
            "created_dirs": created_dirs,
            "version": _version(),
        }
        if old is not None and new == old:
            return Action(spec, "noop", old.encode(), old.encode(), entry)
        state = self.state(root, spec.path, mine) if mine else "missing"
        op = "replace" if mine and state == "current" else "create"
        return Action(spec, op, old.encode() if old is not None else None, new.encode(), entry)

    def verify(self, spec, old_doc, new_text, created_parents):
        try:
            new_doc = _strict_loads(new_text)
        except _JsonError as exc:
            _refuse(spec.path, f"the merge would not be strict JSON ({exc})", BUG)
        for name, value in zip(spec.names, spec.content):
            if _jget(new_doc, name) != (True, value):
                _refuse(spec.path, "the merge did not produce the owned value", BUG, name=_pkey(name))
        if self.strip(new_doc, spec.names, created_parents) != self.strip(old_doc, spec.names, created_parents):
            _refuse(spec.path, "the merge would change content the engine doesn't own", BUG)

    @staticmethod
    def strip(doc, names, created_parents):
        doc = json.loads(json.dumps(doc))
        for name in names:
            _jdel(doc, name)
        for parent in sorted(created_parents, key=len, reverse=True):
            ok, v = _jget(doc, parent)
            if ok and _empty_nested(v):
                _jdel(doc, parent)
        return doc

    def write(self, root, action):
        target = Path(root) / action.spec.path
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, action.new)

    def state(self, root, path, owner):
        p = Path(root) / path
        if p.is_symlink() or not p.is_file():
            return "missing"
        try:
            doc = _strict_loads(p.read_bytes().decode("utf-8"))
        except (UnicodeDecodeError, _JsonError):
            return "modified"
        names = [tuple(n) for n in owner.get("names") or []]
        got = [_jget(doc, n) for n in names]
        if not any(ok for ok, _ in got):
            return "missing"
        if not all(ok for ok, _ in got):
            return "modified"
        return "current" if _canon(names, [v for _, v in got]) == owner.get("sha256") else "modified"

    def delete(self, root, path, owner, others):
        target = Path(root) / path
        text = target.read_bytes().decode("utf-8")
        old_doc = _strict_loads(text)
        j = _Json(text)
        names = [tuple(n) for n in owner.get("names") or []]
        parents = [tuple(p) for p in owner.get("created_parents") or []]
        inner = owner.get("empty_inner") or {}
        for name in reversed(names):
            found = _jfind(j.parse(), name)
            if len(found) == len(name):
                m, obj = found[-1]
                j.delete(obj, m, inner.get(_pkey(name[:-1]), ""))
        for parent in sorted(parents, key=len, reverse=True):
            found = _jfind(j.parse(), parent)
            if len(found) == len(parent):
                m, obj = found[-1]
                if _empty_nested(_strict_loads(j.t[m["vstart"] : m["vend"]])):
                    j.delete(obj, m, inner.get(_pkey(parent[:-1]), ""))
        new_doc = _strict_loads(j.t)
        if new_doc != self.strip(old_doc, names, parents):
            _refuse(path, "removing the keys would change content the engine doesn't own", BUG)
        if owner.get("created_file") and new_doc == {}:
            target.unlink()
        else:
            atomic_write(target, j.t.encode("utf-8"))
        return True


KIND_IMPL["json-keys"] = JsonKind()


# ---------------------------------------------------------------- JSON array items (0039: Codex's hooks.json)

HOOK_LAUNCHER = ".codex/sdlc-hook.sh"
MAX_JSON = 1 << 20
JSON_FIX = "fix `{path}` by hand (strict JSON, objects down to each event's array), then run the command again"


def _item_problem(value):
    """Why value can't be an owned item, or None: a matcher group whose every handler runs the launcher and carries an
    `sdlc-` statusMessage, its marker."""
    if not isinstance(value, dict):
        return "an owned item must be a JSON object"
    handlers = value.get("hooks")
    if not isinstance(handlers, list) or not handlers:
        return "an owned item has no handlers"
    for h in handlers:
        if not isinstance(h, dict) or not isinstance(h.get("statusMessage"), str) or \
                not h["statusMessage"].startswith(PREFIX):
            return f"every handler of an owned item carries a statusMessage starting with `{PREFIX}`"
        if not isinstance(h.get("command"), str) or HOOK_LAUNCHER not in h["command"]:
            return f"every handler of an owned item runs {HOOK_LAUNCHER}"
    return None


def _markers(value):
    """The `sdlc-` statusMessages of a JSON value read as a matcher group (anything else: none)."""
    handlers = value.get("hooks") if isinstance(value, dict) else None
    if not isinstance(handlers, list):
        return set()
    return {h["statusMessage"] for h in handlers if isinstance(h, dict) and isinstance(h.get("statusMessage"), str)
            and h["statusMessage"].startswith(PREFIX)}


def _runs_launcher(value, only=False):
    """Whether a matcher group runs Codex's launcher, which makes it the engine's whatever its label says (0053 review
    round 3); with `only`, whether that is all it does."""
    handlers = value.get("hooks") if isinstance(value, dict) else None
    runs = [isinstance(h, dict) and HOOK_LAUNCHER in str(h.get("command")) for h in handlers or ()] \
        if isinstance(handlers, list) else []  # fmt: skip
    return bool(runs) and (all(runs) if only else any(runs))


def _vacant(v):
    return v == [] or (isinstance(v, dict) and all(_vacant(x) for x in v.values()))


def _items_canon(items):
    return sha256(json.dumps([[list(p), v] for p, v in items], sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")))


MAX_DEPTH = 256  # nesting levels of a json-items file the reader recurses into (round 1, R1-14)


def _depth(text):
    """The deepest nesting of `[` and `{` outside strings, in one linear pass (no recursion)."""
    depth = deepest = 0
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif ch in "]}":
            depth -= 1
    return deepest


def _too_deep(spec_path, text):
    if _depth(text) > MAX_DEPTH:
        _refuse(spec_path, f"it is nested more than {MAX_DEPTH} levels deep", JSON_FIX.format(path=spec_path))


class JsonItemsKind:
    """Owned items appended to arrays of a shared JSON file: each item at its pointer (`["hooks", "PreToolUse"]`), the
    rest of the file byte-identical, the arrays and keys the engine created removed with its last item (spec R-11)."""

    name = "json-items"

    def read(self, spec_path, target):
        if target.stat().st_size > MAX_JSON:
            _refuse(spec_path, "it is over 1 MiB", JSON_FIX.format(path=spec_path))
        try:
            _too_deep(spec_path, target.read_bytes().decode("utf-8"))
        except UnicodeDecodeError:
            pass  # JsonKind.read refuses it with its own reason
        return JsonKind().read(spec_path, target)

    @staticmethod
    def array(spec_path, doc, pointer):
        """The list at pointer in doc, None when a key on the way is missing; refused when a parent isn't an object
        or the pointer holds something other than an array."""
        cur = doc
        for depth, key in enumerate(pointer):
            if not isinstance(cur, dict):
                _refuse(spec_path, f"`{'.'.join(pointer[:depth])}` isn't an object", JSON_FIX.format(path=spec_path))
            if key not in cur:
                return None
            cur = cur[key]
        if not isinstance(cur, list):
            _refuse(spec_path, f"`{'.'.join(pointer)}` isn't an array", JSON_FIX.format(path=spec_path))
        return cur

    @staticmethod
    def node(root_node, pointer):
        found = _jfind(root_node, pointer)
        return found[-1][0]["node"]

    def plan(self, root, spec, ledger):
        import copy

        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        others = sorted(h for h in owners if h != spec.harness)
        if others:
            _refuse(spec.path, f"{', '.join(others)} records items here", "unbind that harness first")
        mine = owners.get(spec.harness) or {}
        facts = _facts(ledger[spec.path]) if spec.path in ledger else {}
        recorded = {tuple(i["pointer"]): i["value"] for i in mine.get("items") or []}
        created_file = bool(facts.get("created_file"))
        if target.exists():
            old, doc = self.read(spec.path, target)
        else:
            old, doc, created_file = None, {}, True
        created_dirs = sorted(set(facts.get("created_dirs") or []) | set(_missing_dirs(root, spec)))
        if mine and old is not None and self.state(root, spec.path, mine) == "modified":
            return Action(spec, "keep", old.encode(), old.encode(), mine)
        for pointer, value in zip(spec.names, spec.content):
            marks = _markers(value) | _markers(recorded.get(pointer))
            for el in self.array(spec.path, doc, pointer) or []:
                if (_markers(el) & marks or _runs_launcher(el)) and el != recorded.get(pointer):
                    _refuse(spec.path, "a matcher group with its `sdlc-` statusMessage or that runs its launcher "
                            "exists and is not recorded in install-state", NOT_RECORDED, name=_pkey(pointer))
        j = _Json(old if old is not None else "{}")
        if j.unit is None and not doc:
            j.unit = "  "
        expected = copy.deepcopy(doc)
        created_parents = {tuple(p) for p in facts.get("created_parents") or []}
        empty_inner = dict(facts.get("empty_inner") or {})
        for pointer, value in zip(spec.names, spec.content):
            arr = self.array(spec.path, expected, pointer)
            if arr is not None and value in arr:
                continue
            node = j.parse()
            prior = recorded.get(pointer)
            if arr is not None and prior is not None and prior in arr:  # an older item of ours: replaced in place
                k = arr.index(prior)
                j.replace_item(self.node(node, pointer)["items"][k], value)
                arr[k] = value
            elif arr is not None:
                inner = j.append(self.node(node, pointer), value)
                if inner is not None:
                    empty_inner.setdefault(_pkey(pointer), inner)
                arr.append(value)
            else:
                found = _jfind(node, pointer)
                depth = len(found)
                obj = found[-1][0]["node"] if found else node
                nested = [value]
                for key in reversed(pointer[depth + 1 :]):
                    nested = {key: nested}
                created_parents |= {tuple(pointer[:d]) for d in range(depth + 1, len(pointer) + 1)}
                inner = j.insert(obj, pointer[depth], nested)
                if inner is not None:
                    empty_inner.setdefault(_pkey(pointer[:depth]), inner)
                cur = expected
                for key in pointer[:depth]:
                    cur = cur[key]
                cur[pointer[depth]] = copy.deepcopy(nested)
        new = j.t if old is not None else j.t + "\n"
        try:
            ok = _strict_loads(new) == expected
        except _JsonError:
            ok = False
        if not ok:
            _refuse(spec.path, "the merge would change content the engine doesn't own", BUG)
        items = list(zip(spec.names, spec.content))
        entry = {
            "items": [{"pointer": list(p), "value": v} for p, v in items],
            "sha256": _items_canon(items),
            "created_parents": sorted(list(p) for p in created_parents),
            "empty_inner": empty_inner,
            "created_file": created_file,
            "created_dirs": created_dirs,
            "version": _version(),
        }
        if old is not None and new == old:
            return Action(spec, "noop", old.encode(), old.encode(), entry)
        state = self.state(root, spec.path, mine) if mine else "missing"
        op = "replace" if mine and state == "current" else "create"
        return Action(spec, op, old.encode() if old is not None else None, new.encode(), entry)

    def write(self, root, action):
        target = Path(root) / action.spec.path
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, action.new)

    def state(self, root, path, owner):
        p = Path(root) / path
        if p.is_symlink() or not p.is_file():
            return "missing"
        try:
            text = p.read_bytes().decode("utf-8")
            if _depth(text) > MAX_DEPTH:
                return "modified"
            doc = _strict_loads(text)
        except (UnicodeDecodeError, _JsonError):
            return "modified"
        states = set()
        for item in owner.get("items") or []:
            ok, arr = _jget(doc, tuple(item["pointer"]))
            if not ok or not isinstance(arr, list):
                states.add("missing")
            elif item["value"] in arr:  # beside another group that runs the launcher, a re-point would miss that one
                extra = any(el != item["value"] and _runs_launcher(el) for el in arr)
                states.add("modified" if extra else "current")
            elif any(_markers(el) & _markers(item["value"]) or _runs_launcher(el) for el in arr):
                states.add("modified")
            else:
                states.add("missing")
        return states.pop() if len(states) == 1 else "modified"

    def delete(self, root, path, owner, others):
        import copy

        target = Path(root) / path
        text = target.read_bytes().decode("utf-8")
        _too_deep(path, text)
        expected = copy.deepcopy(_strict_loads(text))
        j = _Json(text)
        inner = owner.get("empty_inner") or {}
        for item in reversed(owner.get("items") or []):
            pointer, value = tuple(item["pointer"]), item["value"]
            ok, arr = _jget(expected, pointer)
            if ok and isinstance(arr, list) and value in arr:
                k = arr.index(value)
                j.delete_item(self.node(j.parse(), pointer), k, inner.get(_pkey(pointer), ""))
                del arr[k]
        for parent in sorted((tuple(p) for p in owner.get("created_parents") or []), key=len, reverse=True):
            ok, v = _jget(expected, parent)
            if ok and _vacant(v):
                found = _jfind(j.parse(), parent)
                m, obj = found[-1]
                j.delete(obj, m, inner.get(_pkey(parent[:-1]), ""))
                _jdel(expected, parent)
        if _strict_loads(j.t) != expected:
            _refuse(path, "removing the items would change content the engine doesn't own", BUG)
        if owner.get("created_file") and expected == {}:
            target.unlink()
        else:
            atomic_write(target, j.t.encode("utf-8"))
        return True


KIND_IMPL["json-items"] = JsonItemsKind()


# ---------------------------------------------------------------- TOML tables, by line

TOML_HEADER_RE = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)*$")
_BARE = re.compile(r"[A-Za-z0-9_-]+")
_SCALAR = re.compile(r"(true|false|[+-]?(inf|nan)|[0-9A-Fa-f+\-_.:xobTZtz ]+)$")


class _TomlError(ValueError):
    pass


class _TomlScan:
    """The statements of a TOML text, each (kind, key, start, end): kind is blank, comment, header, aheader (`[[…]]`)
    or kv, whose key is (table, dotted key). Strings (basic, literal, both multi-line), arrays, inline tables and
    comments are tracked, so a `[` inside a value is never a header. A line it can't classify raises _TomlError.
    It classifies; it isn't a full TOML validator (scalars are only checked by their characters)."""

    def __init__(self, text):
        self.t, self.n, self.items = text, len(text), []
        pos, table = 0, ()
        while pos < self.n:
            item = self.statement(pos, table)
            if item[0] in ("header", "aheader"):
                table = item[1]
            self.items.append(item)
            pos = item[3]

    def err(self, pos, msg):
        raise _TomlError(f"line {self.t.count(chr(10), 0, pos) + 1}: {msg}")

    def spaces(self, pos):
        while pos < self.n and self.t[pos] in " \t":
            pos += 1
        return pos

    def eol(self, pos):
        pos = self.spaces(pos)
        if pos < self.n and self.t[pos] == "#":
            while pos < self.n and self.t[pos] not in "\r\n":
                pos += 1
        if pos >= self.n:
            return pos
        if self.t.startswith("\r\n", pos):
            return pos + 2
        if self.t[pos] == "\n":
            return pos + 1
        self.err(pos, "unexpected text after a value")

    def statement(self, start, table):
        t, pos = self.t, self.spaces(start)
        if pos >= self.n or t[pos] in "\r\n#":
            return ("comment" if pos < self.n and t[pos] == "#" else "blank", None, start, self.eol(pos))
        if t[pos] == "[":
            arr = t.startswith("[[", pos)
            key, pos = self.key(pos + (2 if arr else 1))
            close = "]]" if arr else "]"
            pos = self.spaces(pos)
            if not t.startswith(close, pos):
                self.err(pos, "an unclosed table header")
            return ("aheader" if arr else "header", key, start, self.eol(pos + len(close)))
        key, pos = self.key(pos)
        pos = self.spaces(pos)
        if pos >= self.n or t[pos] != "=":
            self.err(pos, "expected `=` after a key")
        return ("kv", (table, key), start, self.eol(self.value(self.spaces(pos + 1))))

    def key(self, pos):
        parts = []
        while True:
            pos = self.spaces(pos)
            if pos < self.n and self.t[pos] in "\"'":
                end = self.basic(pos) if self.t[pos] == '"' else self.literal(pos)
                raw = self.t[pos + 1 : end - 1]
                if self.t[pos] == '"' and "\\" in raw:
                    try:
                        raw = json.loads(self.t[pos:end])
                    except ValueError:
                        self.err(pos, "an unreadable quoted key")
                parts.append(raw)
                pos = end
            else:
                m = _BARE.match(self.t, pos)
                if not m:
                    self.err(pos, "expected a key")
                parts.append(m.group())
                pos = m.end()
            nxt = self.spaces(pos)
            if nxt < self.n and self.t[nxt] == ".":
                pos = nxt + 1
                continue
            return tuple(parts), pos

    def basic(self, pos):
        j = pos + 1
        while j < self.n:
            c = self.t[j]
            if c == "\\":
                j += 2
            elif c == '"':
                return j + 1
            elif c in "\r\n":
                break
            else:
                j += 1
        self.err(pos, "an unterminated string")

    def literal(self, pos):
        j = pos + 1
        while j < self.n and self.t[j] not in "'\r\n":
            j += 1
        if j >= self.n or self.t[j] != "'":
            self.err(pos, "an unterminated string")
        return j + 1

    def multiline(self, pos, quote):
        j, escapes = pos + 3, quote == '"""'
        while j < self.n:
            if escapes and self.t[j] == "\\":
                j += 2
                continue
            if self.t.startswith(quote, j):
                end = j + 3
                for _ in range(2):  # up to two quotes of the content may touch the delimiter
                    if end < self.n and self.t[end] == quote[0]:
                        end += 1
                return end
            j += 1
        self.err(pos, "an unterminated multi-line string")

    def gap(self, j):
        while j < self.n:
            if self.t[j] in " \t\r\n":
                j += 1
            elif self.t[j] == "#":
                while j < self.n and self.t[j] not in "\r\n":
                    j += 1
            else:
                break
        return j

    def value(self, pos):
        t = self.t
        if pos >= self.n or t[pos] in "\r\n#":
            self.err(pos, "a missing value")
        if t.startswith('"""', pos) or t.startswith("'''", pos):
            return self.multiline(pos, t[pos : pos + 3])
        if t[pos] == '"':
            return self.basic(pos)
        if t[pos] == "'":
            return self.literal(pos)
        if t[pos] == "[":
            j = pos + 1
            while True:
                j = self.gap(j)
                if j >= self.n:
                    self.err(pos, "an unterminated array")
                if t[j] == "]":
                    return j + 1
                j = self.gap(self.value(j))
                if j < self.n and t[j] == ",":
                    j += 1
                elif j >= self.n or t[j] != "]":
                    self.err(j, "an unterminated array")
        if t[pos] == "{":
            j = self.spaces(pos + 1)
            if j < self.n and t[j] == "}":
                return j + 1
            while True:
                _, j = self.key(j)
                j = self.spaces(j)
                if j >= self.n or t[j] != "=":
                    self.err(j, "expected `=` in an inline table")
                j = self.spaces(self.value(self.spaces(j + 1)))
                if j < self.n and t[j] == ",":
                    j += 1
                elif j < self.n and t[j] == "}":
                    return j + 1
                else:
                    self.err(j, "an unterminated inline table")
        j = pos
        while j < self.n and t[j] not in ",]}#\r\n":
            j += 1
        if not _SCALAR.match(t[pos:j].rstrip()):
            self.err(pos, "an unrecognised value")
        return j


def _toml_span(path, scan, table):
    """(start, end) of the owned table's span (its header through its last key/value line), or None; refuses a
    file where the name is also defined another way."""
    conflict = "rename or remove the other definition by hand, then run the command again"
    name = ".".join(table)
    for kind, key, _, _ in scan.items:
        if kind == "aheader" and (key[: len(table)] == table or table[: len(key)] == key):
            _refuse(path, "an array of tables (`[[…]]`) overlaps the engine's table", conflict, name=name)
        if kind == "header" and key != table and key[: len(table)] == table:
            _refuse(path, f"a sub-table `[{'.'.join(key)}]` sits outside the engine's table", conflict, name=name)
        if kind == "kv":
            where, dotted = key
            full = where + dotted
            if where != table and (full[: len(table)] == table or table[: len(full)] == full):
                _refuse(path, "the name is also defined by a dotted key, an inline table or a value", conflict,
                        name=name)
    heads = [i for i, it in enumerate(scan.items) if it[0] == "header" and it[1] == table]
    if len(heads) > 1:
        _refuse(path, "the table header appears more than once", conflict, name=name)
    if not heads:
        return None
    start, end = scan.items[heads[0]][2], scan.items[heads[0]][3]
    for kind, _, _, item_end in scan.items[heads[0] + 1 :]:
        if kind in ("header", "aheader"):
            break
        if kind == "kv":
            end = item_end
    return start, end


def _toml_render(name, body, nl):
    return f"[{name}]{nl}" + "".join(line + nl for line in body.splitlines())


class TomlKind:
    name = "toml-tables"
    FIX = "fix that line by hand (the engine edits only TOML it can classify), then run the command again"

    def read(self, path, target):
        try:
            text = target.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            _refuse(path, "it isn't valid UTF-8", "convert the file to UTF-8, then run the command again")
        return text, self.scan(path, text)

    def scan(self, path, text):
        try:
            return _TomlScan(text)
        except _TomlError as exc:
            _refuse(path, f"the TOML scanner can't classify it ({exc})", self.FIX)

    def spans(self, path, text, names):
        scan = self.scan(path, text)
        return [_toml_span(path, scan, tuple(n.split("."))) for n in names]

    def plan(self, root, spec, ledger):
        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        mine = owners.get(spec.harness) or {}
        theirs = {n for h, o in owners.items() if h != spec.harness for n in o.get("names") or []}
        for name in spec.names:
            if name in theirs:
                _refuse(spec.path, "another harness records this table", "unbind that harness first", name=name)
        for name, body in zip(spec.names, spec.content):
            probe = _TomlScan(_toml_render(name, body, "\n")) if isinstance(body, str) else None
            kinds = [it[0] for it in probe.items] if probe else []
            if (not probe or kinds[0] != "header" or probe.items[0][1] != tuple(name.split("."))
                    or any(k in ("header", "aheader") for k in kinds[1:])
                    or [k for k in kinds if k != "blank"][-1] != "kv"):
                _refuse(spec.path, "the table body must be key/value lines only, ending with one", BUG, name=name)
        recorded = set(mine.get("names") or [])
        created_file = bool(mine.get("created_file"))
        if target.exists():
            old, _ = self.read(spec.path, target)
        else:
            old, created_file = None, True
        text = old or ""
        nl = "\r\n" if "\r\n" in text else "\n"
        if mine and old is not None and self.state(root, spec.path, mine) == "modified":
            return Action(spec, "keep", old.encode(), old.encode(), mine)
        seps = dict(mine.get("seps") or {})
        new = text
        for name, body in zip(spec.names, spec.content):
            span = self.spans(spec.path, new, [name])[0]
            rendered = _toml_render(name, body, nl)
            if span is not None:
                if name not in recorded:
                    _refuse(spec.path, "the table exists and is not recorded in install-state", NOT_RECORDED,
                            name=name)
                new = new[: span[0]] + rendered + new[span[1] :]
            else:
                sep = "" if new == "" else ("" if new.endswith("\n") else nl) + nl
                seps[name] = sep
                new = new + sep + rendered
        got = self.spans(spec.path, new, spec.names)
        texts = [new[s:e] if (s, e) != (None, None) else None for s, e in (g or (None, None) for g in got)]
        if texts != [_toml_render(n, b, nl) for n, b in zip(spec.names, spec.content)]:
            _refuse(spec.path, "the merge did not produce the owned tables", BUG)
        entry = {
            "names": list(spec.names),
            "sha256": sha256("".join(texts)),
            "seps": seps,
            "created_file": created_file,
            "created_dirs": sorted(set(mine.get("created_dirs") or []) | set(_missing_dirs(root, spec))),
            "version": _version(),
        }
        if old is not None and new == old:
            return Action(spec, "noop", old.encode(), old.encode(), entry)
        state = self.state(root, spec.path, mine) if mine else "missing"
        op = "replace" if mine and state == "current" else "create"
        return Action(spec, op, old.encode() if old is not None else None, new.encode(), entry)

    def write(self, root, action):
        target = Path(root) / action.spec.path
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, action.new)

    def state(self, root, path, owner):
        p = Path(root) / path
        if p.is_symlink() or not p.is_file():
            return "missing"
        try:
            text = p.read_bytes().decode("utf-8")
            spans = self.spans(path, text, owner.get("names") or [])
        except (UnicodeDecodeError, ProjectionRefused):
            return "modified"
        if all(s is None for s in spans):
            return "missing"
        if any(s is None for s in spans):
            return "modified"
        return "current" if sha256("".join(text[s:e] for s, e in spans)) == owner.get("sha256") else "modified"

    def delete(self, root, path, owner, others):
        target = Path(root) / path
        text = target.read_bytes().decode("utf-8")
        seps = owner.get("seps") or {}
        names = owner.get("names") or []
        old, removed = text, []
        for name in reversed(names):
            span = self.spans(path, text, [name])[0]
            if span is None:
                continue
            start, end = span
            tail = text[end:]
            head = text[:start]
            sep = seps.get(name, "")
            if not isinstance(sep, str) or not SEP_RE.fullmatch(sep):
                _refuse(path, "install-state records a table separator that isn't newlines", LEDGER_FIX, name=name)
            nxt = self._next_owned(path, text, end, others)
            if head.endswith(sep) and nxt is not None:  # N-1: our separator now precedes the next owner's table
                osep, oseps, oname = nxt
                oseps[oname] = sep
                removed.append(osep)
                tail = tail[len(osep):]
            elif sep and head.endswith(sep):  # the newlines inserted before this table, wherever it now is
                cut = self._cut(sep, head[: len(head) - len(sep)], tail)
                if cut:
                    head = head[: len(head) - len(cut)]
                    removed.append(cut)
            removed.append(text[start:end])
            text = head + tail
        self._removed_only_owned(path, old, text, names, removed)
        if owner.get("created_file") and text.strip() == "":
            target.unlink()
        else:
            atomic_write(target, text.encode("utf-8"))
        return True

    def _next_owned(self, path, text, end, others):
        """(its separator, its owner's `seps`, its name) when another owner's table follows ours right after its
        recorded separator; else None. Removing our table then removes that separator and hands ours to it, so the
        last owner to leave removes exactly what the first bind inserted (0036 review round 2, N-1)."""
        for owner in others.values():
            seps = owner.get("seps")
            if not isinstance(seps, dict):
                continue
            for oname in owner.get("names") or []:
                osep = seps.get(oname, "")
                if not isinstance(osep, str) or not SEP_RE.fullmatch(osep) or not text.startswith(osep, end):
                    continue
                span = self.spans(path, text, [oname])[0]
                if span is not None and span[0] == end + len(osep):
                    return osep, seps, oname
        return None

    @staticmethod
    def _cut(sep, before, tail):
        """How much of a recorded separator to remove (0036 R3-2). All of it when what precedes it is empty or still
        ends a line, or when it is the last table of a file that had no final newline (a two-line separator, nothing
        after it); otherwise the user removed the blank line before our table, so one line ending stays theirs."""
        le = "\r\n" if sep.startswith("\r\n") else "\n"
        if before == "" or before.endswith("\n") or (not tail and sep != le):
            return sep
        return sep[len(le):]

    def _removed_only_owned(self, path, old, new, names, removed):
        """Postcondition (review round 2): new is old less the owned tables and newline-only separators. Each piece
        removed is an owned table's span in old (found by scanning old afresh) or newlines, the lengths add up, no
        owned table is left, and new still scans; otherwise refuse before writing."""
        owned = {old[s:e] for s, e in (sp for sp in self.spans(path, old, names) if sp is not None)}
        left = [sp for sp in self.spans(path, new, names) if sp is not None]
        if left or len(old) - len(new) != sum(map(len, removed)) or any(
            r not in owned and not SEP_RE.fullmatch(r) for r in removed
        ):
            _refuse(path, "removing the tables would change content the engine doesn't own", BUG)


KIND_IMPL["toml-tables"] = TomlKind()


# ---------------------------------------------------------------- v1 Markdown regions (0033's parser)

MARKERS = "fix the zouj-ai-sdlc markers by hand (one begin and one end v1 marker, as `sdlc bind` writes them), then run the command again"


def _read_text(path):
    with open(path, "r", encoding="utf-8", newline="") as stream:
        return stream.read()


class MdKind:
    name = "md-region"

    def region(self, path, text):
        from . import bindings

        try:
            return bindings.parse_region(text)
        except bindings.BindingFormatError as exc:
            _refuse(path, str(exc), MARKERS)

    def plan(self, root, spec, ledger):
        from . import bindings

        target = _confined(root, spec)
        owners = _owners(ledger, spec)
        mine = owners.get(spec.harness) or {}
        try:
            old = _read_text(target) if target.exists() else None
        except UnicodeDecodeError:
            _refuse(spec.path, "it isn't valid UTF-8", "convert the file to UTF-8, then run the command again")
        self.region(spec.path, old or "")
        try:
            new = bindings.bind_text(old or "", spec.harness, spec.content)
        except bindings.BindingFormatError as exc:
            _refuse(spec.path, str(exc), MARKERS)
        entry = {"sha256": sha256(spec.content), "version": _version()}
        if old is not None and new == old:
            return Action(spec, "noop", old, old, entry)
        state = self.state(root, spec.path, mine, spec.harness) if mine else "missing"
        # an edited section is regenerated by bind (the region is the engine's, 0033); upgrade and repair skip it
        op = "replace" if mine and state in ("current", "modified") else "create"
        return Action(spec, op, old, new, entry)

    def write(self, root, action):
        atomic_write(Path(root) / action.spec.path, action.new)

    def state(self, root, path, owner, harness=None):
        p = Path(root) / path
        if p.is_symlink() or not p.is_file():
            return "missing"
        try:
            region = self.region(path, _read_text(p))
        except (UnicodeDecodeError, ProjectionRefused):
            return "modified"
        harness = harness or owner.get("_harness")
        if region is None or harness not in region.sections:
            return "missing"
        return "current" if sha256(region.sections[harness]) == owner.get("sha256") else "modified"

    def delete(self, root, path, owner, others):
        from . import bindings

        p = Path(root) / path
        new = bindings.unbind_text(_read_text(p), owner["_harness"])
        if new is None:
            return False
        if new == "":
            p.unlink()
        else:
            atomic_write(p, new)
        return True


KIND_IMPL["md-region"] = MdKind()


def adopt_regions(root, ledger):
    """Record each well-formed 0033 v1 region found in a guidance target but missing from the ledger (R-8). A
    malformed region is left for the command that touches it to refuse. True if the ledger changed."""
    from . import bindings

    changed = False
    for rel in guidance_targets():
        p = Path(root) / rel
        if p.is_symlink() or not p.is_file():
            continue
        try:
            region = bindings.parse_region(_read_text(p))
        except (UnicodeDecodeError, bindings.BindingFormatError):
            continue
        entry = ledger.get(rel)
        if region is None or (entry is not None and (not isinstance(entry, dict) or entry.get("kind") != "md-region"
                                                     or not isinstance(entry.get("owners"), dict))):
            continue  # recorded otherwise, or malformed: status reports it, and validation refuses it
        owners = ledger.setdefault(rel, {"kind": "md-region", "owners": {}})["owners"]
        for harness in region.harnesses:
            if harness not in owners:
                owners[harness] = {"sha256": sha256(region.sections[harness]), "version": _version(), "adopted": True}
                changed = True
    return changed


# ---------------------------------------------------------------- bind and unbind on the ledger (R-9 to R-11)


class Ledger:
    """install-state with its `projections` object, loaded (or adopted) and saved by the engine only."""

    def __init__(self, root):
        from . import cli, lifecycle

        self.root = Path(root)
        if cli.symlink_on_path(self.root, lifecycle.STATE):
            _refuse(lifecycle.STATE, "it is a symlink, or has one on its path",
                    "replace the link with the real file, then run the command again")
        st = lifecycle.load(self.root)
        self.fresh = st is None
        self.st = lifecycle.adopt(self.root) if st is None else st
        try:
            lifecycle.require_writable(self.st)
        except lifecycle.LedgerVersionError as exc:
            _refuse(lifecycle.STATE, str(exc).split(" Nothing was written.")[0],
                    "upgrade the plugin to a version that writes that schema, then run the command again")
        self.ledger = self.st.setdefault("projections", {})
        refuse_local(self.ledger)

    def save(self, ledger=None):
        from . import lifecycle

        self.st["projections"] = self.ledger if ledger is None else ledger
        lifecycle.stamp(self.st)
        lifecycle.save(self.root, self.st)
        self.fresh = False

    def text(self, ledger=None):
        """install-state as save() would write it: the machine-local entries are in their own ledger (0053 S15)."""
        from . import lifecycle

        committed, _local = lifecycle.split_ledger(self.root, self.ledger if ledger is None else ledger)
        st = dict(self.st, projections=committed)
        return json.dumps(st, indent=2, sort_keys=True) + "\n"


def _diff(rel, old, new):
    import difflib

    def lines(data):
        if data is None:
            return []
        if isinstance(data, bytes):
            data = data.decode("utf-8", errors="replace")
        return data.splitlines(keepends=True)

    return "".join(difflib.unified_diff(lines(old), lines(new), "/dev/null" if old is None else f"a/{rel}",
                                        f"b/{rel}"))


def _blocked(root, paths):
    """The paths the agent may not write (human-owned, protected or under the read-only lock), when it runs."""
    from . import approvals, lifecycle

    if not approvals.running_under_agent():
        return []
    return [p for p in paths if not lifecycle.agent_may_write(Path(root), p)]


def _human(command, paths):
    from . import engine_record

    return (f"the agent may not write {', '.join(paths)} (human-owned, protected, or locked in a read-only state)",
            f"the human runs, in their own terminal: {engine_record.engine_command(*command.split())}")


def no_ledger_hint(harness):
    """The line a guidance-only bind prints without .aiops/ when harness has file projections, else None."""
    if not any(s.kind == "file" for s in desired(harness)):
        return None
    return (f"Skills not projected: this repo has no .aiops/ (the files are recorded in install-state). "
            f"Run `sdlc init`, then `sdlc bind {harness}` again.")


def run_bind(root, harness, dry_run, out, err):
    """`sdlc bind <harness>` with the ledger: exit code. Without .aiops/ the caller keeps 0033's behavior, unless
    a projection needs the ledger (R-10). codex and opencode carry the running engine: its location and placement are
    checked first, then the plan, then come the files with their ledgers, and the engines record last (0053 S16)."""
    from . import approvals, engine_record, lifecycle

    root, home, agent = Path(root), os.environ.get("HOME", ""), approvals.running_under_agent()
    local, ledger = harness in lifecycle.LOCAL_FILES, (root / ".aiops").is_dir()
    if local and ledger:  # before the files are rendered, which an engine no launcher can name would refuse
        engine, recorded = engine_record.check(f"bind {harness}", root, home, {"--dry-run": dry_run})
    specs = desired(harness)
    if not ledger:
        # 0039 R-12: codex's hook items wait for the ledger, as its files do (guidance only)
        other = [s.path for s in specs if s.kind not in ("md-region", "file", "json-items")]
        if other:
            _refuse(", ".join(other), "this projection is recorded in install-state, and the repo has no .aiops/",
                    "run `sdlc init` first, then bind again")
        # 0037 plan: the skill and agent files need the ledger, so without .aiops/ bind stays guidance only, as 0033;
        # the caller prints no_ledger_hint() once that guidance bind succeeded (review round 1, L-5)
        return None
    led = Ledger(root)
    before = led.text()
    adopted = adopt_regions(root, led.ledger)
    actions = plan(root, specs, led.ledger)
    tracked = lifecycle.tracked_local(root) if local and not agent else []
    # a binding committed before 0053 moves whole: save() takes every machine-local entry out of install-state
    if local and not agent and getattr(led.ledger, "committed", None):
        led.ledger.moving = True
    moved = set(tracked) | set(getattr(led.ledger, "committed", None) or ())
    ignore = [h for h, files in lifecycle.LOCAL_FILES.items() if h == harness or set(files) & moved]
    ignored = lifecycle.ignored_text(root, ignore) if local and not agent else (b"", b"")
    writes = [a for a in actions if a.op in ("create", "replace")]
    blocked = _blocked(root, sorted({a.spec.path for a in writes}))
    held = [p for p in blocked if _held(p)]  # 0039, 0040 R-13: the rest of the bind goes on
    if set(blocked) - set(held):
        _refuse(*([blocked[0]] + list(_human(f"bind {harness}", blocked))))
    if held:
        actions = [a for a in actions if a.spec.path not in held]
        writes = [a for a in writes if a.spec.path not in held]
    if dry_run:
        import copy

        ledger = copy.deepcopy(led.ledger)
        for a in actions:
            if a.op != "keep":
                _record(ledger, a.spec, a.entry)
        diffs = [_diff(a.spec.path, a.old, a.new) for a in writes]
        after = led.text(ledger)
        if after != before:
            diffs.append(_diff(lifecycle.STATE, None if led.fresh else before, after))
        if ignored[0] != ignored[1]:
            diffs.append(_diff(".gitignore", ignored[0] or None, ignored[1]))
        out("".join(diffs) or "No changes.")
        return 0
    if ignored[0] != ignored[1]:  # before the files, so an interrupted bind never leaves them to be committed
        lifecycle.ensure_ignored(root, *ignore)
    if adopted:
        led.save()
    written = apply(root, actions, led.ledger, led.save)
    for a in actions:
        if a.op == "keep":
            out(f"  kept {a.spec.path}: modified since the engine wrote it (never overwritten)")
    guidance = sorted({s.path for s in specs if s.kind == "md-region"})
    files = [s.path for s in specs if s.kind != "md-region"]
    names = ", ".join(guidance)
    out(f"Bound {harness} guidance in {names}." if set(written) & set(guidance)
        else f"{harness} guidance is already current in {names}.")
    if files:
        wrote = [p for p in written if p not in guidance]
        out(f"Projected {len(wrote)} files: {_counts(wrote)}." if wrote
            else f"Projected files already current ({_counts(files)}).")
    if held:
        out(f"  not written: {', '.join(held)}")
    if local and agent and (held or not recorded):
        out(engine_record.held_message(engine, home, "bind", harness))
    note = hooks_note(written)
    if note:
        out(note)
    if tracked:
        led.save()  # when every file was current, nothing above moved their entries
        out(lifecycle.migration_note(tracked))
    if harness == "claude" and plugin_enabled(root):
        out(TWICE)
    if local and not agent:
        return engine_record.report_update(home, out, err, f"{harness} is bound", add=engine.lib)
    return 0


def run_unbind(root, harness, out, err):
    """`sdlc unbind <harness>` with the ledger: exit code, or None without .aiops/ (0033's behavior). codex and
    opencode also give back their .gitignore lines and prune the engines record (0053 S16)."""
    from . import approvals, bindings, engine_record, lifecycle

    root = Path(root)
    bindings._profile_section(harness)  # an unknown harness is refused
    if not (root / ".aiops").is_dir():
        return None
    led = Ledger(root)
    adopted = adopt_regions(root, led.ledger)
    for rel in guidance_targets():  # a malformed region is refused, as in 0033
        p = root / rel
        if p.is_file() and not p.is_symlink():
            MdKind().region(rel, _read_text(p))
    validate_ledger(root, led.ledger, harness)  # before any write, the adoption save included (H-1)
    paths = sorted(p for p, e in led.ledger.items() if harness in (e.get("owners") or {}))
    blocked = _blocked(root, paths)
    local, agent = harness in lifecycle.LOCAL_FILES, approvals.running_under_agent()
    if local and agent and paths:  # the machine-local files are the human's, also in a clone that lacks them
        blocked = sorted({*blocked, *lifecycle.LOCAL_FILES[harness]})
    if blocked:
        _refuse(*([blocked[0]] + list(_human(f"unbind {harness}", blocked))))
    if adopted:
        led.save()
    removed, kept = remove(root, harness, led.ledger, led.save)
    for rel in kept:
        out(f"  kept {rel}: modified since the engine wrote it; remove {harness}'s entries by hand, then unbind again")
    if removed:
        md = [p for p in removed if p in guidance_targets()]
        rest = [p for p in removed if p not in md]
        if md:
            out(f"Unbound {harness} guidance from {', '.join(md)}.")
        shared = [p for p in rest if p in led.ledger]  # L-3: still owned by another harness, so still on disk
        gone = [p for p in rest if p not in shared]
        if gone:
            out(f"Removed {len(gone)} projected files: {_counts(gone)}.")
        if shared:
            users = sorted({h for p in shared for h in led.ledger[p].get("owners") or {}})
            out(f"Released {len(shared)} shared files (still used by {', '.join(users)}): {_counts(shared)}.")
    elif not kept:
        out("No matching managed binding; no changes.")
    if not local or agent:
        return 0
    if not set(kept) & set(lifecycle.LOCAL_FILES[harness]):  # an edited one stays on disk: never offered to git
        lifecycle.drop_ignored(root, harness)
    return engine_record.report_update(os.environ.get("HOME", ""), out, err, f"{harness} is unbound", prune=True)
