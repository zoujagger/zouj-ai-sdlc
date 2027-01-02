"""Install state (.aiops/install-state.json) and the lifecycle commands built on it.

install-state records what the plugin wrote into a repo: the plugin version, the ref pinned in CI, the profile, the
stack, and the sha256 of each scaffold file as written. Only the engine writes it (init, setup, and later upgrade,
repair, uninstall); the guards block the agent's own writes, and CODEOWNERS covers it. It never decides a gate: CI
ignores it.
"""

import datetime
import difflib
import hashlib
import json
import os
import re
import sys
from fnmatch import fnmatchcase

from . import approvals, cli
from .machine import ASSETS, PLUGIN_ROOT, config

STATE = ".aiops/install-state.json"
SCHEMA = 2  # 0035: 2 adds `projections`, the ledger of engine-managed content (ADR 0008); 1 is read as is


class LedgerVersionError(ValueError):
    """install-state was written by a newer plugin (a schema this one doesn't know): never rewritten."""
NOT_OWNED = {".gitignore"}  # init appends a line to it; the file stays the user's


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(path.read_bytes())


def render(rel, ref):
    """The bytes the plugin writes for scaffold file rel, with the CI ref pinned to ref."""
    data = (cli.TEMPLATES / "scaffold" / rel).read_bytes()
    return data.replace(cli.REF_PLACEHOLDER.encode(), ref.encode())


def load(root):
    """The install state, or None if the repo has none (not initialized by 0.2.0-alpha.3+, or unreadable)."""
    f = root / STATE
    if not f.is_file() or f.is_symlink():
        return None
    try:
        st = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    return merge_local(root, migrate(st)) if isinstance(st, dict) and isinstance(st.get("files"), dict) else None


def state_problem(root):
    """Why an install-state that exists can't be read, else "": load() says None for that and for a missing one."""
    import stat

    f = root / STATE
    try:
        if not stat.S_ISREG(os.lstat(f).st_mode):
            return "it isn't a regular file"
        st = json.loads(f.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return ""
    except OSError as e:
        return e.strerror or type(e).__name__
    except (ValueError, RecursionError):
        return "it isn't JSON"
    if not isinstance(st, dict) or not isinstance(st.get("files"), dict):
        return "it holds no `files` object"
    return "" if isinstance(st.get("projections", {}), dict) else "its `projections` isn't an object"


# ---------------------------------------------------------------- the machine-local ledger (0053 contract 15, ADR 0012)

LOCAL_LEDGER = ".aiops/state/local-projections.json"  # ignored by git and protected with .aiops/state/
LOCAL_SCHEMA = 1
LOCAL_FILES = {  # the files that name this machine's engine, per harness
    "codex": (".codex/sdlc-hook.sh", ".codex/hooks.json"),
    "opencode": (".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts"),
}
LOCAL_PATHS = tuple(p for paths in LOCAL_FILES.values() for p in paths)
MIGRATION_NOTE = (
    "These files are now machine-local and must leave git: run git rm --cached -- {files}, then commit with .gitignore "
    "and .aiops/install-state.json. After teammates pull, git deletes these files from their working trees; until each "
    "of them runs sdlc repair in their own terminal, Codex and OpenCode run no guards there."
)
HOOKS_NOTE = (
    ".codex/hooks.json may hold hooks of your own: ignoring it makes those machine-local too. Put the hooks you want on "
    "every machine in ~/.codex/hooks.json."
)


class Projections(dict):
    """The two ledgers merged by path. `problem` is (reason, procedure) when the local one can't be used, and every
    writer refuses on it; `committed` holds the LOCAL_PATHS entries install-state still has. `moving` is set by the
    commands that take those out of git whole, with the ignore lines and the note (bind codex or opencode, repair,
    upgrade): any other save leaves them in install-state (0053 review C-2)."""

    problem = None
    committed = None
    moving = False


def _read_local(root):
    """(entries, problem) of the local ledger; ({}, None) when there is none."""
    from pathlib import Path

    f = Path(root) / LOCAL_LEDGER
    link = cli.symlink_on_path(Path(root), LOCAL_LEDGER)
    fix = (f"look at {LOCAL_LEDGER}; if it can't be fixed, delete it, move the hook files it recorded aside "
           f"({', '.join(LOCAL_PATHS)}), run `sdlc bind codex` or `sdlc bind opencode` (the harness you use) in your own "
           "terminal, and copy hooks of your own back into .codex/hooks.json")  # fmt: skip
    if link:
        return {}, (f"{link} is a symlink", "replace the link with the real file or directory")
    if not f.exists():
        return {}, None
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}, ("it can't be read as JSON", fix)
    if not isinstance(data, dict) or not isinstance(data.get("projections"), dict):
        return {}, ("it holds no `projections` object", fix)
    if data.get("schema") != LOCAL_SCHEMA:
        return {}, (f"it is schema {data.get('schema')!r}, which this engine doesn't know", "upgrade the engine")
    if set(data["projections"]) - set(LOCAL_PATHS):
        return {}, ("it records a path that isn't machine-local", fix)
    return data["projections"], None


def merge_local(root, st):
    """`st` with this machine's entries in its `projections` (Projections). Never raises: refuse_problem() does."""
    if not isinstance(st.get("projections"), dict):
        return st
    merged = Projections(st["projections"])
    merged.committed = {p: e for p, e in merged.items() if p in LOCAL_PATHS}
    local, merged.problem = _read_local(root)
    both = sorted(set(local) & set(merged.committed))
    if both:
        merged.problem = (
            f"{', '.join(both)}: recorded in both {STATE} and {LOCAL_LEDGER}",
            f"if this branch is older than the commit that took these files out of git, merge that commit; else delete "
            f"{LOCAL_LEDGER} and run sdlc repair in your own terminal",
        )
    merged.update(local)
    st["projections"] = merged
    return st


def local_problem(ledger):
    """(reason, procedure) when the local ledger can't be used, else None."""
    return getattr(ledger, "problem", None)


def refuse_local(st, command):
    """True, with the reason and the procedure printed, when the machine-local ledger can't be used."""
    from . import projections

    try:
        projections.refuse_local(st.get("projections"))
    except projections.ProjectionRefused as exc:
        out(f"{command} refused: {exc}", sys.stderr)
        return True
    return False


def split_ledger(root, ledger):
    """(install-state's entries, the local ledger's or None to leave that file alone). Only a human's command that is
    `moving` them takes entries out of install-state: under an agent's marker, or with a problem, each stays as it is
    recorded."""
    committed = {p: e for p, e in ledger.items() if p not in LOCAL_PATHS}
    mine = {p: e for p, e in ledger.items() if p in LOCAL_PATHS}
    local, problem = _read_local(root)
    stay = getattr(ledger, "committed", None)
    if problem or local_problem(ledger) or approvals.running_under_agent():
        committed.update({p: e for p, e in mine.items() if p not in local} if stay is None else stay)
        return committed, None
    if stay and not ledger.moving:
        committed.update({p: mine.pop(p) for p in stay if p in mine})
    return committed, mine if mine != local else None


def _save_local(root, entries):
    from .projections import atomic_write

    path = root / LOCAL_LEDGER
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps({"schema": LOCAL_SCHEMA, "projections": entries}, indent=2, sort_keys=True) + "\n"
    atomic_write(path, data.encode("utf-8"))


STATE_IGNORES = {a + ".aiops/state" + b for a in ("", "/") for b in ("", "/")}  # .gitignore lines that cover the ledger


def _ignore_block(harness):
    return [f"# zouj-ai-sdlc: this machine's {harness} binding (sdlc bind {harness})", *("/" + p for p in LOCAL_FILES[harness])]


def _read_gitignore(root):
    if cli.symlink_on_path(root, ".gitignore"):
        raise OSError(".gitignore is a symlink; refusing to write through it")
    f = root / ".gitignore"
    return f.read_bytes() if f.is_file() else b""


def ignored_text(root, harnesses):
    """(the root .gitignore's bytes, the same with the harnesses' machine-local files), each line added only when
    missing. Refuses a link (OSError)."""
    old = new = _read_gitignore(root)
    for harness in harnesses:
        have = {ln.strip() for ln in new.decode("utf-8", errors="replace").splitlines()}
        comment, *lines = _ignore_block(harness)
        if not have & STATE_IGNORES:  # `sdlc init` writes .aiops/state/; an uninstall may have taken it out
            lines.append("/" + LOCAL_LEDGER)
        missing = [ln for ln in lines if ln not in have]
        if missing:
            new += b"\n" if new and not new.endswith(b"\n") else b""
            new += "".join(ln + "\n" for ln in (comment, *missing)).encode()
    return old, new


def ensure_ignored(root, *harnesses):
    """Add the harnesses' machine-local files to the root .gitignore: True if written."""
    old, new = ignored_text(root, [h for h in harnesses if h in LOCAL_FILES])
    if new != old:
        cli.write_file(root, ".gitignore", new)
    return new != old


def drop_ignored(root, harness):
    """Remove exactly the lines ensure_ignored adds, keeping every other byte: True if written."""
    if harness not in LOCAL_FILES:
        return False
    old = _read_gitignore(root)
    ours = {ln.encode() for ln in _ignore_block(harness)}
    others = {("/" + p).encode() for h, files in LOCAL_FILES.items() if h != harness for p in files}
    if not others & {ln.strip() for ln in old.splitlines()}:  # the last harness: its ledger names no file now
        ours.add(("/" + LOCAL_LEDGER).encode())
    new = b"".join(ln for ln in old.splitlines(keepends=True) if ln.rstrip(b"\r\n") not in ours)
    if new == old:
        return False
    if new:
        cli.write_file(root, ".gitignore", new)
    else:
        remove_file(root, ".gitignore")
    return True


def tracked_local(root):
    """The machine-local files git still tracks (a binding committed before 0053), sorted."""
    from .machine import git

    return sorted((git(root, "ls-files", "--", *LOCAL_PATHS) or "").splitlines())


LAUNCHER_LINE_RE = re.compile(
    r"^(# sdlc-launcher: 1|engine_py='([^'\n]*)'|engine_lib='([^'\n]*)'|engine_version='([^'\n]*)')$", re.M
)


def _names_engine(text, py, lib, version):
    """Whether .codex/hooks.json's commands or the OpenCode plugin's constants name the launcher's engine. The launcher
    refuses the call when they differ."""
    values = (py, lib, version)
    try:
        return " ".join(("--engine", *(f"'{v}'" for v in values))) in json.dumps(json.loads(text), ensure_ascii=False)
    except ValueError:
        return all(json.dumps(v) in text for v in values)


def _launcher_engine(text):
    """(interpreter, engine directory, version) a launcher's text records, each "" when it holds none."""
    found = LAUNCHER_LINE_RE.findall(text)
    values = tuple(next((m[i] for m in found if m[i]), "") for i in (1, 2, 3))
    return values if any(m[0].startswith("#") for m in found) and all(values) else ("", "", "")


def bound_engines(root):
    """[(harness, engine directory, version)] of the launchers in this repository that record an engine."""
    out = []
    for harness, (launcher, _other) in LOCAL_FILES.items():
        if not cli.symlink_on_path(root, launcher) and (root / launcher).is_file():
            _py, lib, version = _launcher_engine((root / launcher).read_text(encoding="utf-8", errors="replace"))
            if lib:
                out.append((harness, lib, version))
    return out


def version_rows(root):
    """What the human's terminal says about a launcher from another version than its engine (0059 R-11)."""
    from . import compat

    rows = [compat.moved(f"{h} launcher {LOCAL_FILES[h][0]}: ", lib, version) for h, lib, version in bound_engines(root)]
    return [msg for ok, msg in rows if not ok]


def _launcher_row(root, harness, ledger):
    """One harness's (ok, message): a tick only when both its files are as the engine wrote them, name the same engine,
    and that engine is there (0053 review C-6), as anything else runs no guard or blocks every call."""
    from . import compat, engine_record, projections

    launcher, other = LOCAL_FILES[harness]
    names = {launcher: f"{harness} launcher {launcher}: ", other: f"{harness} hooks {other}: "}
    for path, name in names.items():
        if cli.symlink_on_path(root, path) or not (root / path).is_file():
            return False, name + "missing on this machine: run sdlc repair"
        if path not in ledger:
            return False, name + "not written by sdlc on this machine: look at it, delete it, then run sdlc repair"
        states = {s for _p, _k, h, s in projections.status(root, {path: ledger[path]}) if h == harness}
        if states != {"current"}:
            return False, name + "changed since the engine wrote it: run sdlc repair to see the difference"
    text = {p: (root / p).read_text(encoding="utf-8", errors="replace") for p in names}
    py, lib, version = _launcher_engine(text[launcher])
    if not lib:
        return None, names[launcher] + "written before 0.8: run sdlc repair"
    if not _names_engine(text[other], py, lib, version):
        return False, names[other] + "names another engine than the launcher: run sdlc repair"
    home = os.environ.get("HOME", "")
    engine = f"{engine_record.shown(lib, home)} {engine_record.shown(version, '')}, run by {engine_record.shown(py, home)}"
    if not os.access(py, os.X_OK) or not os.path.isdir(os.path.join(lib, "sdlc_engine")):
        return False, (f"{names[launcher]}the engine it records is gone ({engine}): run sdlc repair from the engine "
                       "this repository should run")  # fmt: skip
    ok, msg = compat.moved(names[launcher], lib, version)  # an engine upgraded in place (0059 R-12)
    return (ok, msg) if msg else (True, f"{names[launcher]}records {engine}")


def launcher_rows(root):
    """`sdlc doctor`'s [(ok, message, fix)] for the machine-local ledger and each bound launcher: ok None is a warning.
    Reads only, and runs no launcher."""

    ledger = ((load(root) or {}).get("projections")) or {}
    problem = local_problem(ledger)
    if problem:
        return [(False, f"{LOCAL_LEDGER}: {problem[0]}", problem[1])]
    owners = set()
    for entry in ledger.values():
        if isinstance(entry, dict) and isinstance(entry.get("owners"), dict):
            owners.update(entry["owners"])
    return [(*_launcher_row(root, harness, ledger), "") for harness in LOCAL_FILES if harness in owners]


def migration_note(files):
    """What the human does about tracked machine-local files, or "" when there are none."""
    if not files:
        return ""
    note = MIGRATION_NOTE.replace("{files}", " ".join(files))
    return note + ("\n" + HOOKS_NOTE if ".codex/hooks.json" in files else "")


def migrate(st):
    """The state at SCHEMA, in memory only (0035 S1): schema 1 gains an empty `projections` and nothing else. A
    schema newer than SCHEMA is returned unchanged, so readers keep working and writers refuse (require_writable)."""
    schema = st.get("schema", 1)
    if isinstance(schema, int) and not isinstance(schema, bool) and 1 <= schema <= SCHEMA:
        st["schema"] = SCHEMA
        if not isinstance(st.get("projections"), dict):
            st["projections"] = {}
    return st


def require_writable(st):
    """Raise LedgerVersionError if a command must not rewrite st (written by a newer plugin)."""
    if st is not None and st.get("schema") != SCHEMA:
        raise LedgerVersionError(
            f"{STATE} is schema {st.get('schema')!r}, newer than this plugin's schema {SCHEMA}. Nothing was written. "
            "Procedure: upgrade the plugin to a version that writes that schema, then run the command again."
        )


def save(root, st):
    """Write install-state, and the entries of the machine-local files to their own ledger first (0053 S15): a failure
    between the two leaves an entry in both, which is refused, never lost."""
    require_writable(st)
    committed, local = split_ledger(root, st.get("projections") or {})
    if local is not None:
        _save_local(root, local)
    st = dict(st, projections=committed) if "projections" in st else st
    cli.write_file(root, STATE, (json.dumps(st, indent=2, sort_keys=True) + "\n").encode())


def record(root, written, profile=None, stack=None, ref=None, parts=None, data=None, recipes=None, makefile_unwired=False):
    """Record the scaffold files just written (their bytes on disk, or `data[rel]`: the bytes the caller wrote) in
    install-state, and the installed opt-in `parts` when given. Files that were only kept are not claimed. Nothing is
    written when nothing was, so a rerun leaves the state as it is."""
    paths = [
        rel for rel in dict.fromkeys(written) if rel not in NOT_OWNED and (cli.TEMPLATES / "scaffold" / rel).is_file()
    ]
    if not paths:
        return
    version = cli.plugin_version()
    st = load(root) or merge_local(root, {"schema": SCHEMA, "files": {}, "migrations": [], "projections": {}})
    try:
        require_writable(st)
    except LedgerVersionError as exc:  # a newer plugin's record is never overwritten (0035 S1)
        out(f"  ! not recorded: {exc}", sys.stderr)
        return
    st.update(
        {
            "schema": SCHEMA,
            "plugin_version": version,
            "ref": ref or st.get("ref") or f"v{version}",
            "profile": profile or config(root).get("profile", "team"),
            "stack": stack if stack is not None else st.get("stack"),
            "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
    )
    if parts is not None:
        st["parts"] = sorted(parts)
    if recipes is not None:  # what was wired into the Makefile it created (0009 R-14)
        st["recipes"] = dict(recipes)
    elif makefile_unwired:  # the Makefile was written with its stubs: an older record must not wire it back (round 3)
        st.pop("recipes", None)
        st["stack"] = None
    for rel in paths:
        st["files"][rel] = {
            "sha256": hashlib.sha256(data[rel]).hexdigest() if data and rel in data else sha256_file(root / rel),
            "version": version,
            "human_owned": bool(cli.HUMAN_OWNED_RE.match(rel)),
        }
    save(root, st)


# security scaffold a repo must not silently lose: offered back by upgrade even if it was missing at adoption
NEVER_DECLINED = {
    ".github/workflows/aiops-gates.yml",
    ".github/CODEOWNERS",
    ".aiops/config/secret-paths",
    ".aiops/config/protected-paths",
}

STATUSES = ("current", "stale", "modified", "missing", "unmanaged", "dropped", "new", "declined")

PARTS = ("review", "maintain", "deploy", "governance", "issues", "dsl", "gitlab")  # opt-in (`--with`); `core` always
# installed. `gitlab` (0030) is the GitLab CI audit pipeline: a forge is a choice, so like `dsl` it comes only by name.
# The parts that existed before `dsl` (0012). `all` and the "every part" fallbacks for repos older than install-state's
# `parts` key mean these: `dsl` adds a requirement to every later spec, so it is installed only when named.
LEGACY_PARTS = ("review", "maintain", "deploy", "governance", "issues")
PARTS_FILE = ASSETS / "defaults" / "scaffold-parts"


def dsl_active(root):
    """True when the dsl part is active in root (0012 R-6, 0013 R-1): install-state's `parts` list names `dsl`, or
    `domain/` holds a `*.dsl.json` file (CI ignores install-state but sees the model). A bare `domain/`, such as a
    repo's own DDD source folder, never counts, and neither do the legacy "every part" fallbacks. It can only add the
    spec's `## Domain DSL` requirement, never lift a check."""
    st = load(root)
    parts = st.get("parts") if st else None
    if isinstance(parts, list) and "dsl" in parts:
        return True
    try:
        return any(p.name.endswith(".dsl.json") for p in (root / "domain").iterdir())
    except OSError:  # no domain/, not a directory, or unreadable
        return False


def part_rules():
    """[(part, glob)] from defaults/scaffold-parts: the part each scaffold file belongs to."""
    out = []
    for line in PARTS_FILE.read_text().splitlines():
        part, _, glob = line.strip().partition(" ")
        if part and not part.startswith("#") and glob.strip():
            out.append((part, glob.strip()))
    return out


def part_of(rel, rules=None):
    """The part scaffold path rel belongs to. A path no line matches is core, so a new file is never left out."""
    rules = part_rules() if rules is None else rules
    return next((part for part, glob in rules if fnmatchcase(rel, glob)), "core")


def parse_parts(value):
    """(sorted opt-in part names, None) for a `--with` value (comma-separated names, `all` among them), or (None, why).
    `all` is every part but `dsl` (0012) and `gitlab` (0030), installed only when named: `--with all,dsl`."""
    names = value.split(",")
    bad = [n for n in names if n not in PARTS and n != "all"]
    if bad:
        return None, (
            f"unknown part {bad[0]!r}; --with takes a comma-separated list of {', '.join(PARTS)}, or all "
            "(every part but dsl and gitlab)"
        )
    return sorted({p for n in names for p in (LEGACY_PARTS if n == "all" else (n,))}), None


def parts_line(parts, command="setup"):
    """One line naming the opt-in parts that aren't installed and how to add them; "" when every part is."""
    missing = [p for p in LEGACY_PARTS if p not in parts]  # dsl is a choice of method, offered but never missing
    if not missing:
        return ""
    return (
        f"Not installed (opt-in parts): {', '.join(missing)}. Add one with `sdlc {command} --with <part>` "
        "(comma-separated, or `--with all`; `dsl`, the domain model, and `gitlab`, the GitLab CI audit, are installed "
        "only by name)."
    )


def _bytecode(rel):
    """True for what Python writes beside a compiled script: pip compiles the scaffold's own at install (0046)."""
    return "__pycache__" in rel.parts or rel.suffix in (".pyc", ".pyo")


def scaffold_paths(parts=None):
    """Every scaffold path; with `parts` (opt-in part names), only core and those parts."""
    root = cli.TEMPLATES / "scaffold"
    files = (p.relative_to(root) for p in root.rglob("*") if p.is_file())
    paths = sorted(str(rel) for rel in files if not _bytecode(rel))
    if parts is None:
        return paths
    rules, keep = part_rules(), {"core", *parts}
    return [rel for rel in paths if part_of(rel, rules) in keep]


def config_written(root):
    """What setup or init left in .aiops/config.json: "" for the untouched scaffold template (or no file yet: a run
    that stopped before writing it), a profile name for the template with exactly that profile's keys (a human's
    `setup --profile`), and None for anything else (edited by hand, a link, unreadable)."""
    from .setup import LEGACY_PROFILE_CONFIG, LEGACY_TEMPLATE_KEYS, PROFILE_CONFIG

    f = root / ".aiops" / "config.json"
    if not f.exists() and not f.is_symlink():
        return ""
    try:
        if f.is_symlink():
            return None
        cfg = json.loads(f.read_text())
        template = json.loads((cli.TEMPLATES / "scaffold" / ".aiops" / "config.json").read_text())
    except (OSError, ValueError):
        return None
    legacy = {**template, **LEGACY_TEMPLATE_KEYS}  # v0.2.0 to v0.4.4
    if cfg in (template, legacy):
        return ""
    written = [(name, {**base, **keys}) for base in (template, legacy) for name, keys in PROFILE_CONFIG.items()]
    written += [(name, {**legacy, **keys}) for name, keys in LEGACY_PROFILE_CONFIG.items()]
    return next((name for name, cfg_ in written if cfg == cfg_), None)


def config_is_template(root):
    """True if nobody has chosen a profile here: config.json is missing or still exactly the scaffold template."""
    return config_written(root) == ""


def parts_on_disk(root):
    """The opt-in parts with at least one file on disk that a release of the plugin wrote (compared after
    normalize(), against every release's scaffold and the running one). The user's own file at a scaffold path, such
    as their dependabot.yml, doesn't count."""
    rules, released = part_rules(), {}
    for files in history().values():
        for rel, digest in files.items():
            released.setdefault(rel, set()).add(digest)
    found = set()
    for rel in scaffold_paths():
        part, f = part_of(rel, rules), root / rel
        if part == "core" or part in found or not f.is_file() or cli.symlink_on_path(root, rel):
            continue
        digest = sha256_bytes(normalize(f.read_bytes()))
        if digest in released.get(rel, ()) or digest == sha256_bytes(normalize(render(rel, cli.REF_PLACEHOLDER))):
            found.add(part)
    return sorted(found)


def installed_parts(root, st, requested=()):
    """The opt-in parts installed here, sorted, plus the `requested` ones (`--with` only adds):
    - install-state names them (`parts`); state written before 0.2.0-beta.1 has no such key and means every part
    - with no install-state: a repo whose config.json is what setup writes (the template, with or without a
      profile's keys, or no file yet) has the parts found on disk, so a new repo gets core only and a rerun after a
      setup that stopped part-way installs what the first run chose; a repo with an edited config was initialized
      before install-state existed and has every part."""
    if st is not None:
        base = [p for p in st["parts"] if p in PARTS] if isinstance(st.get("parts"), list) else LEGACY_PARTS
    elif config_written(root) is not None:
        base = parts_on_disk(root)
    else:
        base = LEGACY_PARTS
    return sorted(set(base) | set(requested))


def expected(rel, ref, stack=None, recipes=None):
    """The bytes the running plugin would write for rel today (ref pinned, the recorded recipes wired in, else the
    stack's preset). Recipes that fail cli.safe_recipe raise ValueError: callers treat the Makefile as modified."""
    data = render(rel, ref)
    if rel == "Makefile" and recipes is not None:  # `{}` is a record too: detection wired nothing (review round 1)
        data = cli.wire(data.decode(), recipes)[0].encode()
    elif rel == "Makefile" and stack in cli.STACKS:
        data = cli.wire(data.decode(), cli.preset_recipes(stack))[0].encode()
    return data


def expected_for(rel, ref, st):
    """expected() with what install-state recorded (0009 R-15)."""
    return expected(rel, ref, st.get("stack"), st.get("recipes"))


def recipes_ok(st):
    """False when install-state's recorded recipes fail the recipe check (a tampered or hand-edited state): the
    Makefile is then never rewritten or restored from them (0009 AC-19). A recorded recipe must be one safe line
    (cli.safe_recipe) that detection or a preset can produce (stacks.emittable: no `$(…)`, `;`, pipe or
    redirection; review round 1)."""
    from . import stacks

    recipes = st.get("recipes")
    if recipes is None:
        return True
    if not isinstance(recipes, dict):
        return False
    try:
        for target, cmd in recipes.items():
            cli.safe_recipe(target, cmd)
    except ValueError:
        return False
    return all(stacks.emittable(target, cmd) for target, cmd in recipes.items())


def classify(root, st):
    """{rel: status} for the scaffold and every recorded path:
    current   on disk as recorded, and what the running plugin would write
    stale     on disk as recorded, but written by an older plugin whose template has changed (upgrade replaces it)
    modified  changed since the plugin wrote it (never touched)
    missing   recorded, but not on disk (repair restores it)
    unmanaged a scaffold path on disk that install-state doesn't claim (never touched)
    dropped   recorded, but no longer in the plugin's scaffold
    new       in the running plugin's scaffold, never installed here (upgrade creates it)
    declined  part of the adopted release's scaffold, but the user had removed it: never re-created
    A file of an opt-in part that isn't installed (installed_parts) is not listed at all, unless install-state
    records it or it exists on disk (unmanaged): it is never `new` or `missing`, so no command creates it."""
    version = cli.plugin_version()
    scaffold = set(scaffold_paths())
    files = (st or {}).get("files", {})
    rules, installed = part_rules(), {"core", *(installed_parts(root, st) if st else LEGACY_PARTS)}
    out = {}
    for rel, entry in files.items():
        f = root / rel
        if entry.get("declined") and not f.exists():
            out[rel] = "declined"
        elif rel not in scaffold:
            out[rel] = "dropped"
        elif not f.is_file() or f.is_symlink():
            out[rel] = "missing"
        elif rel == ".aiops/config.json" and config_written(root):
            # exactly the template plus one profile: what setup or the typed command writes (r7). "current" here
            # only reports; config.json is MERGED_JSON, so upgrade pins it and never replaces it (r8, tested)
            out[rel] = "current"
        elif sha256_file(f) != entry.get("sha256") or (rel == "Makefile" and not recipes_ok(st)):
            out[rel] = "modified"
        elif entry.get("version") == version or sha256_bytes(expected_for(rel, f"v{version}", st)) == entry.get("sha256"):
            out[rel] = "current"
        else:
            out[rel] = "stale"
    for rel in scaffold - set(files):
        if (root / rel).exists():
            out[rel] = "unmanaged"
        elif st and part_of(rel, rules) in installed:
            out[rel] = "new"
    return dict(sorted(out.items()))


def _desired_projections(root, ledger):
    """The running plugin's projections for every harness the ledger records (a harness it doesn't know is skipped).
    Harness names come only from entries validate_entry accepts (0038 R-7, 0037 review round 2, N-2): an entry the
    engine would never have written is reported by status and refused by unbind, and adds no projection."""
    from . import projections

    harnesses = set()
    for path, entry in ledger.items():
        try:
            projections.validate_entry(root, path, entry)
        except projections.ProjectionRefused:
            continue
        harnesses.update(entry["owners"])
    out = []
    for harness in sorted(harnesses):
        try:
            out.extend(projections.desired(harness))
        except ValueError:
            continue
    return out


def classify_projections(root, st):
    """[(path, kind, harness, status)] for every projection install-state records (0035): current, stale, modified
    or missing. Reads only."""
    from . import projections

    ledger = (st or {}).get("projections") or {}
    return projections.status(root, ledger, _desired_projections(root, ledger))


class EngineFiles:
    """What one `repair` or `upgrade` does about the files that name this machine's engine (0053 contracts 5, 6, 9, 12,
    15), decided before it writes anything. Raises engine_record.Refused or ProjectionRefused, with nothing written."""

    def __init__(self, root, st, command, opts, agent, specs, human):
        from . import engine_record

        self.root, self.command, self.agent = root, command, agent
        self.home = os.environ.get("HOME", "")
        self.engine = engine_record.running()
        self.args = [command] + (["--force"] if opts["--force"] else [])
        ledger = st["projections"]
        harnesses, unusable = self._harnesses(ledger)
        rows = [(p, h, s) for p, _k, h, s in classify_projections(root, st) if p in LOCAL_PATHS]
        edited = [(p, h) for p, h, s in rows if s == "modified"]
        self.held = [p for p in human if p in LOCAL_PATHS]
        self.tracked = tracked_local(root) if harnesses and not agent else []
        self.moving = not agent and bool(getattr(ledger, "committed", None))
        if self.moving:
            ledger.moving = True
        writes = any(s.path in LOCAL_PATHS for s in specs) or bool(edited)
        # The human's command always reads the record; the agent's only when it concerns a bound harness's files.
        concerned = writes or self.held or unusable
        recorded = ()
        if not agent or harnesses and concerned:
            recorded = engine_record.recorded_engines(command, self.home)
        bound = not agent and any(s == "current" for _p, _h, s in rows)
        self.add = writes or bound and self.engine.lib not in recorded
        if self.add or self.held or unusable:
            engine_record.check(command, root, self.home, opts, self.args)
        self.forced = self._overwrites(ledger, edited)
        if self.forced and not opts["--force"]:
            self._refuse_edited()
        written = {s.path for s in specs} | {a.spec.path for a in self.forced} | set(self.tracked)
        self.ignore = [h for h, files in LOCAL_FILES.items() if not agent and set(files) & written]
        ignored_text(root, self.ignore)  # a link is refused now, not after the files

    def _harnesses(self, ledger):
        """(the harnesses with machine-local files that the ledger's valid entries name, whether the running engine is
        one that no launcher can name: contract 5 then says which part)."""
        from . import projections

        harnesses, unusable = set(), False
        for path, entry in ledger.items():
            try:
                projections.validate_entry(self.root, path, entry)
            except projections.ProjectionRefused:
                continue
            harnesses.update(h for h in entry["owners"] if h in LOCAL_FILES)
        for harness in harnesses:
            try:
                projections.desired(harness)
            except projections.ProjectionRefused:
                unusable = True
        return harnesses, unusable

    def _overwrites(self, ledger, edited):
        """The overwrite of each hand-edited file; a tampered entry is refused as such."""
        from . import projections

        want = {(s.path, s.harness): s for s in _desired_projections(self.root, ledger)}
        forced = []
        for path, harness in edited:
            projections.validate_entry(self.root, path, ledger[path])
            spec = want.get((path, harness))
            if spec is not None:
                forced.append(projections.overwrite_action(self.root, spec, ledger))
        return forced

    def _refuse_edited(self):
        """Without --force: each hand-edited file's difference, and the command that replaces it."""
        from . import engine_record

        again = engine_record.engine_command(self.command, "--force", engine=self.engine)
        lines = []
        for a in self.forced:
            show_diff(a.spec.path, a.old, a.new)
            lines.append(
                f"{a.spec.path} was edited by hand since the engine wrote it, so {self.command} wrote nothing. To "
                f"replace it with the version above, run in your own terminal: {again}"
            )
        raise engine_record.Refused("\n".join(lines))

    @property
    def work(self):
        return bool(self.forced or self.moving)

    def announce(self):
        from . import engine_record

        if self.held:
            out(f"  not written: {', '.join(self.held)}")
            out(engine_record.held_message(self.engine, self.home, *self.args))
        for a in self.forced:
            out(f"  ~ overwrite {a.spec.path} ({a.spec.kind}, {a.spec.harness}): edited by hand, replaced by --force")
        if self.moving:
            out(f"  ~ move the machine-local files' records from {STATE} to {LOCAL_LEDGER}")

    def before(self):
        """Before the files, so an interrupted run never leaves them to be committed."""
        ensure_ignored(self.root, *self.ignore)

    def write(self, st):
        """The forced files. The others go through apply_projections."""
        from . import projections

        def persist(_ledger):
            stamp(st)
            save(self.root, st)

        return [projections.overwrite(self.root, a, st["projections"], persist) for a in self.forced]

    def finish(self):
        """After every other write, or when there was none: the record and the notes. The command's exit code."""
        from . import engine_record

        if self.tracked:
            out(migration_note(self.tracked))
        if self.agent:
            return 0
        return engine_record.report_update(
            self.home, out, lambda m: out(m, sys.stderr), f"{self.command} is done",
            add=self.engine.lib if self.add else None, prune=True)  # fmt: skip


def _engine_files(*args):
    """EngineFiles, or None with its refusal printed."""
    from . import engine_record, projections

    try:
        return EngineFiles(*args)
    except engine_record.Refused as exc:
        out(str(exc), sys.stderr)
    except (projections.ProjectionRefused, OSError) as exc:
        out(f"{args[2]} refused: {exc}", sys.stderr)
    return None


def repair_record(opts, home):
    """(exit code or None to go on, whether the record was repaired): contract 11, before anything else `repair` does."""
    from . import engine_record

    try:
        engine_record.recorded_engines("repair", home)
        return None, False
    except engine_record.Refused as refused:
        if approvals.running_under_agent():
            out(f"{refused}\n  {engine_record.engine_command('repair')}", sys.stderr)
            return 1, False
        try:
            if opts["--dry-run"]:
                engine_record._directory(home, create=False)  # its problems aren't repair's to fix
                out(f"The engines record ({engine_record.RECORD}) can't be read: sdlc repair backs it up beside it and "
                    "writes a readable one, then plans the rest.\nDry run: nothing was written.")
                return 0, False
            report = engine_record.repair(home)
        except engine_record.RecordRefused as exc:
            out(engine_record.record_refusal("repair", exc), sys.stderr)
            return 1, False
        except OSError as exc:
            out(f"repair refused: the engines record can't be replaced ({exc}).", sys.stderr)
            return 1, False
    if report is not None:
        out(report.text(home))
    return None, report is not None


def plan_projections(root, st, agent, statuses):
    """(specs, human, kept, unplaced) for the recorded projections whose status is in statuses: the running
    plugin's projection to apply, the paths the agent may not write, and the modified ones (never changed). With
    `missing` in statuses, also the `file` projections a recorded harness wants and the ledger has no row for (0037
    review round 1, M-1: a harness bound under 0.6.0, a skill added by a release); one whose target holds content
    the engine didn't write is never planned, only listed in unplaced as (path, harness)."""
    from . import projections

    ledger = st.setdefault("projections", {})
    wanted = _desired_projections(root, ledger)
    want = {(s.path, s.harness): s for s in wanted}
    specs, human, kept, unplaced = [], [], [], []

    def take(path, spec):
        if agent and not agent_may_write(root, path):
            human.append(path)
        else:
            specs.append(spec)

    for path, _kind, harness, status in classify_projections(root, st):
        if status == "modified":
            kept.append((path, harness))
        elif (status in statuses or path in LOCAL_PATHS and status == "stale") and (path, harness) in want:
            take(path, want[(path, harness)])
    if "missing" in statuses:
        for spec in wanted:
            entry = ledger.get(spec.path)
            # 0039: codex's hook items, like its files, are added to a harness bound before they existed
            if spec.kind not in ("file", "json-items") or (
                    isinstance(entry, dict) and spec.harness in (entry.get("owners") or {})):
                continue
            try:
                projections.plan(root, [spec], ledger)
            except projections.ProjectionRefused:
                unplaced.append((spec.path, spec.harness))
                continue
            take(spec.path, spec)
    return specs, human, kept, unplaced


def recorded_for(st, spec):
    """True if install-state records spec's harness at spec's path (a restore, not a first projection)."""
    entry = ((st or {}).get("projections") or {}).get(spec.path)
    return isinstance(entry, dict) and spec.harness in (entry.get("owners") or {})


def note_unplaced(unplaced):
    for path, harness in unplaced:
        out(f"  ! not projected {path} ({harness}): it exists and install-state doesn't record it, so it was left "
            f"alone; move it aside, then run `sdlc bind {harness}`")


def apply_projections(root, st, specs):
    """Apply specs, saving install-state after each target (0035 decision 2). Returns the paths written."""
    from . import projections

    ledger = st.setdefault("projections", {})

    def persist(_ledger):
        stamp(st)
        save(root, st)

    return projections.apply(root, projections.plan(root, specs, ledger), ledger, persist)


def cmd_list_installed(root, args):
    """Read-only: what install-state says the plugin wrote here, against the files and the running plugin."""
    st = load(root)
    if st:
        out(f"zouj-ai-sdlc install state ({STATE})")
        # the profile is read from .aiops/config.json, its one source: the typed setup command and a hand edit change it there
        out(
            f"  recorded: {st.get('plugin_version')} · ref {st.get('ref')} · profile {config(root).get('profile')} · "
            f"stack {st.get('stack') or 'none'}"
        )
    else:
        out(
            f"zouj-ai-sdlc: this repo has no install state ({STATE}); it was initialized before 0.2.0-alpha.3 or "
            "not at all. Below is a preview of what adoption would record (nothing is written): files equal to a "
            "released scaffold become managed, the others are `modified` and are never touched. `sdlc repair` (or "
            "`sdlc upgrade`) records it."
        )
        st = adopt(root)
    out(f"  running plugin: {cli.plugin_version()}")
    rows = classify(root, st)
    for rel, status in rows.items():
        out(f"  {status:<9}  {rel}")
    counts = {s: sum(1 for v in rows.values() if v == s) for s in STATUSES}
    out("Summary: " + ", ".join(f"{n} {s}" for s, n in counts.items() if n))
    from . import projections

    problem = local_problem(st.get("projections"))
    if problem:
        out(f"  ! {LOCAL_LEDGER}: {problem[0]}. Procedure: {problem[1]}")
    preview = json.loads(json.dumps(st.get("projections") or {}))
    adopted = projections.adopt_regions(root, preview)  # a preview only: nothing is written
    proj = projections.status(root, preview, _desired_projections(root, preview))
    if proj:
        out("Projections (engine-managed content in files you may also edit; ADR 0008):")
        for path, kind, harness, status in proj:
            out(f"  {status:<9}  {path} ({kind}, {harness})")
        if adopted:
            out("  (a v1 region without a record is shown as adopted; `sdlc repair` or `sdlc upgrade` records it)")
    left_out = parts_line(installed_parts(root, st))
    if left_out:
        out(left_out)
    return 0


def out(msg, stream=None):
    cli.out(msg, stream)


# ---------------------------------------------------------------- scaffold history and adoption

HISTORY = ASSETS / "defaults" / "scaffold-history.json"  # generated by scripts/scaffold-history.py
REF_LINE_RE = re.compile(rb"(ZOUJ_SDLC_REF:[ \t]*)([^\s#]+)")
REF_JSON_RE = re.compile(rb'("ref":[ \t]*")([^"]*)(")')


def normalize(data):
    """data with the CI ref value put back to the placeholder: the hash then names the template, whatever ref the
    install pinned (v0.1.0 hard-coded it; later releases use the placeholder)."""
    data = REF_LINE_RE.sub(lambda m: m.group(1) + cli.REF_PLACEHOLDER.encode(), data)
    return REF_JSON_RE.sub(lambda m: m.group(1) + cli.REF_PLACEHOLDER.encode() + m.group(3), data)


def pinned_ref(data):
    m = REF_LINE_RE.search(data) or REF_JSON_RE.search(data)
    return m.group(2).decode(errors="replace") if m and m.group(2) != cli.REF_PLACEHOLDER.encode() else None


def history():
    """{version: {path: normalized sha256}}, with `Makefile+<stack>` for the stack-wired Makefiles. `unreleased`
    holds the working tree's scaffold while its version is already tagged."""
    try:
        return json.loads(HISTORY.read_text())
    except (OSError, ValueError):
        return {}


def history_key():
    """The history entry for the running plugin's scaffold."""
    return "unreleased" if "unreleased" in history() else cli.plugin_version()


def version_key(v):
    """Sort key for versions: 0.1.0 < 0.2.0-alpha.1 < 0.2.0-alpha.2 < 0.2.0 < unreleased."""
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", v or "")
    if not m:
        return (float("inf"),) if v == "unreleased" else (-1,)
    pre = m.group(4)
    tail = (1,) if pre is None else (0,) + tuple((0, int(p)) if p.isdigit() else (1, p) for p in pre.split("."))
    return tuple(int(x) for x in m.groups()[:3]) + tail


def adopt(root):
    """The install state for a repo initialized before install-state existed, without writing anything. Each scaffold
    path (of any release) that is a regular file is hashed after normalize(): equal to a release's template (a
    stack-wired Makefile included) it becomes managed at that release, else it is recorded as `modified` (sha256
    None), which no lifecycle command ever touches. Links are never claimed."""
    hist = history()
    paths = sorted({rel for files in hist.values() for rel in files if "+" not in rel} | set(scaffold_paths()))
    running, files, stack, ref, versions = cli.plugin_version(), {}, None, None, []
    for rel in paths:
        f = root / rel
        if cli.symlink_on_path(root, rel) or not f.is_file():
            continue
        data = f.read_bytes()
        h = sha256_bytes(normalize(data))
        hits = [v for v, m in hist.items() if m.get(rel) == h]
        if rel == "Makefile" and not hits:
            for s in cli.STACKS:
                hits = [v for v, m in hist.items() if m.get(f"Makefile+{s}") == h]
                if hits:
                    stack = s
                    break
        entry = {"sha256": None, "version": None, "human_owned": bool(cli.HUMAN_OWNED_RE.match(rel))}
        if hits:
            pin = pinned_ref(data)
            v = pin[1:] if pin and pin.startswith("v") and pin[1:] in hits else max(hits, key=version_key)
            v = running if v == "unreleased" else v
            entry.update(sha256=sha256_bytes(data), version=v)
            versions.append(v)
            if rel == ".github/workflows/aiops-gates.yml":
                ref = pin
        files[rel] = entry
    newest = max(versions, key=version_key) if versions else None
    release = next((k for k in hist if (running if k == "unreleased" else k) == newest), None)
    parts, rules = installed_parts(root, None), part_rules()  # read from disk: there is no state to name them
    for rel in hist.get(release, {}):  # in the adopted release, but not on disk: the user removed it
        if (
            "+" not in rel
            and rel not in files
            and rel not in NEVER_DECLINED
            and not (root / rel).exists()
            and not (root / rel).is_symlink()
            and part_of(rel, rules) in ("core", *parts)
        ):
            files[rel] = {
                "sha256": None,
                "version": None,
                "declined": True,
                "human_owned": bool(cli.HUMAN_OWNED_RE.match(rel)),
            }
    return merge_local(root, {
        "schema": SCHEMA,
        "adopted": True,
        "files": files,
        "migrations": [],
        "projections": {},
        "stack": stack,
        "ref": ref,
        "plugin_version": newest,
        "parts": parts,
        "profile": config(root).get("profile", "team"),
        "updated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })


# ---------------------------------------------------------------- shared by repair, upgrade and uninstall


def parse(args, name):
    """({"--dry-run": bool, "--yes": bool, "--force": bool}, None) or (None, why): the lifecycle commands take only
    these flags, and --force only `repair` and `upgrade` (0053 contract 12)."""
    opts = {"--dry-run": False, "--yes": False, "--force": False}
    force = name in ("repair", "upgrade")
    for a in args:
        if a not in opts or a == "--force" and not force:
            return None, f"unknown option {a!r}; `sdlc {name}` takes --dry-run{', --yes and --force' if force else ' and --yes'}"
        opts[a] = True
    return opts, None


def _force_refused(name, opts):
    """True, with the human's command printed, for the agent's `--force` (0053 contract 9)."""
    from . import engine_record

    if not opts["--force"] or not approvals.running_under_agent():
        return False
    out(engine_record.held_message(engine_record.running(), os.environ.get("HOME", ""), name, "--force"), sys.stderr)
    return True


def _held_note(name, verb, human, tail=""):
    """The paths the agent's run leaves to the human, but for the engine-bearing ones (EngineFiles.announce)."""
    from . import engine_record

    rest = [p for p in human if p not in LOCAL_PATHS]
    if rest:
        out(
            f"Human-owned or locked, not {verb} when the agent runs {name}{tail}. The human runs, in their own terminal:\n"
            f"  {engine_record.engine_command(name)}\n  for: " + ", ".join(rest)
        )


def human_command(*args):
    """The exact command the human runs in their own terminal (0056 contract 4): engine_record.engine_command's form,
    so no file beside the engine is named. An engine in the running Python's own site directory names that Python. Any
    other names the system's when it exists: `bin/sdlc` runs under the first `python3` on PATH, perhaps a project's."""
    from . import engine_record, engine_roots

    lib = engine_roots.engine_dir()
    system = approvals.PYTHON if os.path.isabs(approvals.PYTHON) else ""
    py = (sys.executable if engine_record.in_own_site(lib) else system or sys.executable) or "python3"
    return engine_record.engine_command(*args, engine=engine_record.Engine(py, lib, ""))


def agent_may_write(root, rel):
    """Run by the agent, a lifecycle command writes only what the agent could write itself: never a human-owned
    file (config, signers, settings, CODEOWNERS, workflows), a protected path, or code under the read-only lock. The
    lock is judged without SDLC_HOOK_PROFILE / AIOPS_INTENT, which the agent's own command line could set."""
    from .machine import lock_env_stripped

    with lock_env_stripped():
        return not (cli.HUMAN_OWNED_RE.match(rel) or cli._agent_blocked(root, rel))


def confirm(opts, name):
    """None to go ahead, else the exit code: 0 for --dry-run, 2 when there's no terminal or no yes."""
    if opts["--dry-run"]:
        out("Dry run: nothing was written.")
        return 0
    if opts["--yes"]:
        return None
    from . import setup

    if not setup._is_tty():
        out(f"no terminal to confirm: nothing was written. Re-run with --yes to apply (`sdlc {name} --yes`).")
        return 2
    if not setup._confirm():
        out("not confirmed: nothing was written.")
        return 2
    return None


def refusal(root):
    """Why a lifecycle command must not touch root (the same rules as init and setup), else None."""
    problem = cli.scaffold_root_problem(root)
    if problem:
        return f"refusing: {problem}. Nothing was written."
    links = [rel for rel in set(scaffold_paths()) | {STATE} if cli.symlink_on_path(root, rel)]
    if links:
        return (
            "refusing to write through symlinks; remove these links and run again. Nothing was written:\n  "
            + "\n  ".join(sorted(links))
        )
    return None


def show_diff(rel, old, new, limit=40):
    lines = list(
        difflib.unified_diff(
            old.decode(errors="replace").splitlines(),
            new.decode(errors="replace").splitlines(),
            f"a/{rel}",
            f"b/{rel}",
            lineterm="",
        )
    )
    for ln in lines[:limit]:
        out("      " + ln)
    if len(lines) > limit:
        out(f"      … {len(lines) - limit} more lines")


def write_scaffold(root, st, rel, data, version=None):
    cli.write_file(
        root,
        rel,
        data,
        (cli.TEMPLATES / "scaffold" / rel).stat().st_mode & 0o777
        if (cli.TEMPLATES / "scaffold" / rel).is_file()
        else 0o644,
    )
    st["files"][rel] = {
        "sha256": sha256_bytes(data),
        "version": version or cli.plugin_version(),
        "human_owned": bool(cli.HUMAN_OWNED_RE.match(rel)),
    }


def stamp(st):
    st["updated_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- repair


def cmd_repair(root, args):
    """Re-create missing managed files. Never touches a modified, stale or current one (upgrade does stale), but for
    the files that name this machine's engine: a stale one is pointed at the running engine, an edited one is refused
    (`--force` overwrites it), and an unreadable engines record is replaced first (0053 S17)."""
    opts, why = parse(args, "repair")
    if why:
        out(f"{why}. Nothing was written.", sys.stderr)
        return 1
    if _force_refused("repair", opts):
        return 1
    code, repaired = repair_record(opts, os.environ.get("HOME", ""))
    if code is not None:
        return code
    why = refusal(root)
    if why and repaired:  # run outside a repo, for the record alone
        return 0
    if why:
        out(why, sys.stderr)
        return 1
    st, adopted = load(root), False
    try:
        require_writable(st)
    except LedgerVersionError as exc:
        out(str(exc), sys.stderr)
        return 1
    if st is None:
        st, adopted = adopt(root), True
    if refuse_local(st, "repair"):
        return 1
    agent = approvals.running_under_agent()
    ref = st.get("ref") or f"v{cli.plugin_version()}"
    restore, human = [], []
    for rel, status in classify(root, st).items():
        if status != "missing":
            continue
        if rel == "Makefile" and not recipes_ok(st):  # 0009 AC-19: never restored from recipes that fail the check
            out(f"  ! Makefile not restored: {STATE} records recipes that fail the recipe check; wire it by hand")
            continue
        (human if agent and not agent_may_write(root, rel) else restore).append(rel)
    from . import projections

    regions = projections.adopt_regions(root, st.setdefault("projections", {}))
    proj, proj_human, _, unplaced = plan_projections(root, st, agent, ("missing",))
    human += proj_human
    engine = _engine_files(root, st, "repair", opts, agent, proj, proj_human)
    if engine is None:
        return 1
    note_unplaced(unplaced)
    if adopted:
        out(
            f"No install state: adopting this repo ({len([1 for e in st['files'].values() if e['sha256']])} files "
            f"match a released scaffold; the others are `modified` and are never touched). Writes {STATE}."
        )
    if not restore and not human and not adopted and not proj and not regions and not engine.work:
        out("Nothing to repair: every managed file is on disk.")
        return 0 if opts["--dry-run"] else engine.finish()
    for rel in restore:
        out(f"  + restore {rel}")
    for spec in proj:
        verb = "restore projection" if recorded_for(st, spec) else "project"
        out(f"  + {verb} {spec.path} ({spec.kind}, {spec.harness})")
    if regions:
        out(f"  + record the v1 guidance regions found without a record in {STATE}")
    engine.announce()
    _held_note("repair", "restored", human)
    rc = confirm(opts, "repair")
    if rc is not None:
        return rc
    written = []
    try:
        engine.before()
        for rel in restore:
            write_scaffold(root, st, rel, expected_for(rel, ref, st))
            written.append(rel)
        stamp(st)
        save(root, st)
        written += engine.write(st)
        written += apply_projections(root, st, proj)
    except OSError as exc:
        out(cli.write_failure(exc, written), sys.stderr)
        return 1
    except projections.ProjectionRefused as exc:
        out(f"repair refused: {exc}", sys.stderr)
        return 1
    out(f"Repaired: {len(written)} file(s) restored; {STATE} updated. Commit the result.")
    note = projections.hooks_note(written)
    if note:
        out(note)
    return engine.finish()


# ---------------------------------------------------------------- the ref upgrade pins

SHA_RE = re.compile(r"^[0-9a-f]{40}$")


def resolve_ref(plugin_root=PLUGIN_ROOT, home=None):
    """(ref, warning or None): the full commit sha of the running plugin, for CI to fetch, in this order:
    1. ~/.claude/plugins/installed_plugins.json: the gitCommitSha of the install whose installPath is this plugin
       (marketplace installs have no .git; Claude Code records the sha there)
    2. this plugin's own git checkout (`claude --plugin-dir`): HEAD, if a remote-tracking branch contains it
    3. the tag v<version>, with a warning: a tag can be moved."""
    from pathlib import Path

    plugin_root = Path(plugin_root).resolve()
    home = Path(home) if home is not None else Path.home()
    try:
        data = json.loads((home / ".claude" / "plugins" / "installed_plugins.json").read_text())
        installs = data.get("plugins", data) if isinstance(data, dict) else {}
        for entries in installs.values() if isinstance(installs, dict) else []:
            for e in entries if isinstance(entries, list) else [entries]:
                if not isinstance(e, dict) or not e.get("installPath"):
                    continue
                sha = str(e.get("gitCommitSha") or "")
                if Path(e["installPath"]).resolve() == plugin_root and SHA_RE.match(sha):
                    return sha, None
    except (OSError, ValueError, TypeError):
        pass
    tag = f"v{cli.plugin_version()}"
    top = cli.git(plugin_root, "rev-parse", "--show-toplevel")
    if top and Path(top).resolve() == plugin_root:
        head = cli.git(plugin_root, "rev-parse", "HEAD") or ""
        if SHA_RE.match(head):
            if (cli.git(plugin_root, "branch", "-r", "--contains", head) or "").strip():
                return head, None
            return tag, (
                f"the plugin checkout's HEAD ({head[:10]}) is not pushed to a remote, so CI couldn't fetch "
                f"it; pinning the tag {tag} instead (a tag can be moved: pin a full sha when you can)"
            )
    return tag, (
        f"no commit sha found for this plugin install; pinning the tag {tag} (a tag can be moved: pin a "
        "full sha when you can)"
    )


# ---------------------------------------------------------------- upgrade

MERGED_JSON = (".aiops/config.json", ".claude/settings.json")  # setup merges its keys into these: never replaced


# Only literal values are pinned: a release tag, a full sha, or the placeholder. An expression (`${{ vars.X }}`) is
# the user's own and is left alone (listed for the human).
PIN_LINE_RE = re.compile(rb"(?m)(ZOUJ_SDLC_REF:[ \t]*)(v\d[\w.+-]*|[0-9a-f]{40}|__ZOUJ_SDLC_REF__)(?=[ \t]*(#|$))")
ZOUJ_REPO_RE = re.compile(rb'"repo"[ \t]*:[ \t]*"zoujagger/zouj-ai-sdlc"')


def _object_span(data, pos):
    """(start, end) of the innermost JSON object around byte offset pos (strings skipped), else None."""
    i, in_str, spans, stack = 0, False, [], []
    while i < len(data):
        c = data[i : i + 1]
        if in_str:
            if c == b"\\":
                i += 1
            elif c == b'"':
                in_str = False
        elif c == b'"':
            in_str = True
        elif c == b"{":
            stack.append(i)
        elif c == b"}" and stack:
            s = stack.pop()
            if s <= pos <= i:
                spans.append((s, i))
        i += 1
    return min(spans, key=lambda sp: sp[1] - sp[0]) if spans else None


def pin(data, ref):
    """data with the plugin's CI ref set to ref, and nothing else changed: each literal `ZOUJ_SDLC_REF:` value, and in
    JSON only the `"ref"` of the zouj-ai-sdlc marketplace source (another marketplace's ref is never touched)."""
    data = PIN_LINE_RE.sub(lambda m: m.group(1) + ref.encode(), data)
    spans = {_object_span(data, m.start()) for m in ZOUJ_REPO_RE.finditer(data)} - {None}
    for s, e in sorted(spans, reverse=True):  # right to left: earlier offsets stay valid
        for r in reversed(list(REF_JSON_RE.finditer(data, s, e + 1))):
            if _object_span(data, r.start()) == (s, e):  # the object's own ref, not a nested one
                data = data[: r.start(2)] + ref.encode() + data[r.end(2) :]
    return data


def unpinnable(data):
    """True if a ZOUJ_SDLC_REF line holds a value pin() leaves alone (an expression)."""
    return len(REF_LINE_RE.findall(data)) > len(PIN_LINE_RE.findall(data))


def plan_upgrade(root, st, ref, agent):
    """(actions, human, advice): actions are (kind, rel, bytes) with kind create (missing or new), replace (stale or
    current, from the running template) or pin (modified, unmanaged or a merged JSON file: only the ref value).
    human lists what the agent may not write; advice lists modified files that differ from the new template."""
    actions, human, advice = [], [], []
    for rel, status in classify(root, st).items():
        f = root / rel
        if status in ("dropped", "declined"):
            continue
        if rel == "Makefile" and not recipes_ok(st):  # never written from recipes that fail the check (AC-19)
            advice.append(rel)
            continue
        if status in ("missing", "new"):
            act = ("create", rel, expected_for(rel, ref, st))
        else:
            disk = f.read_bytes()
            if status in ("current", "stale") and rel not in MERGED_JSON:
                act = ("replace", rel, expected_for(rel, ref, st))
            else:
                act = ("pin", rel, pin(disk, ref))
                if status in ("modified", "unmanaged") and normalize(disk) != normalize(expected_for(rel, ref, st)):
                    advice.append(rel)
                if unpinnable(disk):
                    advice.append(rel)
            if act[2] == disk:
                continue
        if agent and not agent_may_write(root, rel):
            human.append(rel)
        else:
            actions.append(act)
    return actions, human, advice


def newer_files(st, version):
    """The newest version among this repository's recorded files when it is newer than `version`, else None (0059 R-9).
    `bind` by a newer engine records its files' versions and leaves `plugin_version`. The machine-local files don't
    count: binding an older engine is allowed."""
    from . import compat

    found = [(st or {}).get("plugin_version")]
    for path, entry in ((st or {}).get("projections") or {}).items():
        owners = entry.get("owners") if isinstance(entry, dict) and path not in LOCAL_PATHS else None
        found += [o.get("version") for o in owners.values() if isinstance(o, dict)] if isinstance(owners, dict) else []
    newest = max((v for v in found if compat.numbers(v)), key=compat.numbers, default=None)
    return newest if newest and compat.numbers(newest) > (compat.numbers(version) or ()) else None


def cmd_upgrade(root, args):
    """Bring the repo's scaffold to the running plugin: replace stale files (diff shown), create missing and new ones,
    keep modified files except for the CI ref, pin every ref to a full sha, list migrations. No network."""
    from . import migrations

    opts, why = parse(args, "upgrade")
    if why:
        out(f"{why}. Nothing was written.", sys.stderr)
        return 1
    if _force_refused("upgrade", opts):
        return 1
    why = refusal(root)
    if why:
        out(why, sys.stderr)
        return 1
    version, agent = cli.plugin_version(), approvals.running_under_agent()
    st, adopted = load(root), False
    try:
        require_writable(st)
    except LedgerVersionError as exc:
        out(str(exc), sys.stderr)
        return 1
    newer = newer_files(st, version)
    if newer:
        out(f"upgrade refused: this repository's files are {newer} and this engine is {version}, so it would put older "
            f"files back. Upgrade the engine to {newer} first. Nothing was written.", sys.stderr)  # fmt: skip
        return 1
    if st is None:
        st, adopted = adopt(root), True
    if refuse_local(st, "upgrade"):
        return 1
    from . import projections

    ref, warning = resolve_ref()
    actions, human, advice = plan_upgrade(root, st, ref, agent)
    regions = projections.adopt_regions(root, st.setdefault("projections", {}))
    proj, proj_human, proj_kept, unplaced = plan_projections(root, st, agent, ("stale", "missing"))
    human += proj_human
    engine = _engine_files(root, st, "upgrade", opts, agent, proj, proj_human)
    if engine is None:
        return 1
    relabel = [(path, harness) for path, harness in projections.old_labels(
        root, st["projections"], _desired_projections(root, st["projections"]), version) if path not in LOCAL_PATHS]  # fmt: skip
    replaced = {a.spec.path for a in engine.forced}
    proj_kept = [(path, harness) for path, harness in proj_kept if path not in replaced]
    note_unplaced(unplaced)
    done = set(st.get("migrations") or [])
    pending = [m for m in migrations.MIGRATIONS if m.id not in done and m.applies(root)]
    finished = [m.id for m in migrations.MIGRATIONS if m.id not in done and m not in pending]
    if warning:
        out(f"! {warning}")
    if (
        not (actions or human or adopted or finished or proj or regions or relabel or engine.work)
        and st.get("plugin_version") == version
        and st.get("ref") == ref
    ):
        for path, harness in proj_kept:
            out(f"  = kept {path} ({harness}): modified since the engine wrote it, never overwritten")
        out(f"Already at {version} (ref {ref}). Nothing to upgrade.")
        for m in pending:
            out(f"  ! migration {m.id} is pending: {m.why}. The human runs `{m.command}` in their own terminal.")
        return 0 if opts["--dry-run"] else engine.finish()
    out(f"Upgrade {st.get('plugin_version') or 'an adopted repo'} → {version}, ref {st.get('ref')} → {ref}")
    if adopted:
        out(f"  No install state: adopting this repo first ({STATE}).")
    for kind, rel, data in actions:
        out(f"  {'+' if kind == 'create' else '~'} {kind} {rel}")
        if kind in ("replace", "pin"):
            show_diff(rel, (root / rel).read_bytes(), data)
    for rel in dict.fromkeys(advice):
        disk = (root / rel).read_bytes()
        if unpinnable(disk):
            out(
                f"  ! {rel}: ZOUJ_SDLC_REF is not a literal (an expression?), so upgrade left it; set it to {ref} by hand"
            )
        want = expected_for(rel, ref, st) if rel != "Makefile" or recipes_ok(st) else render(rel, ref)
        if normalize(disk) != normalize(want):
            out(f"  = kept {rel} (modified): it differs from the new template; compare and merge by hand:")
            show_diff(rel, disk, want)
    for spec in proj:
        if recorded_for(st, spec):
            out(f"  ~ refresh projection {spec.path} ({spec.kind}, {spec.harness})")
        else:
            out(f"  + project {spec.path} ({spec.kind}, {spec.harness})")
    for path, harness in proj_kept:
        out(f"  = kept {path} ({harness}): modified since the engine wrote it, never overwritten")
    if regions:
        out(f"  + record the v1 guidance regions found without a record in {STATE}")
    if relabel:
        out(f"  ~ record {len(relabel)} unchanged projection(s) as {version} in {STATE}; the files stay as they are")
    for rel, status in classify(root, st).items():
        if status == "declined":
            out(f"  ! {rel} is declined (removed before adoption); upgrade never re-creates it")
    engine.announce()
    _held_note("upgrade", "written", human, " (install-state keeps them at their old version)")
    for m in pending:
        out(
            f"  ! migration {m.id}: {m.why}. "
            + (
                f"Human-only: the human runs `{m.command}` in their own terminal; upgrade never runs it."
                if m.human_only
                else f"Run `{m.command}`."
            )
        )
    rc = confirm(opts, "upgrade")
    if rc is not None:
        return rc
    written = []
    try:
        engine.before()
        for kind, rel, data in actions:
            if kind == "pin":
                entry, before = st["files"].get(rel), sha256_file(root / rel)
                cli.write_file(root, rel, data, (root / rel).stat().st_mode & 0o777)
                if entry and entry.get("sha256") == before:  # managed and as recorded (a merged JSON file)
                    entry.update(sha256=sha256_bytes(data), version=version)
            else:
                write_scaffold(root, st, rel, data)
            written.append(rel)
        st["plugin_version"] = version
        for path, harness in relabel:
            st["projections"][path]["owners"][harness]["version"] = version
        if not human:
            st["ref"] = ref
        st["migrations"] = sorted(done | set(finished))
        st.pop("adopted", None)
        stamp(st)
        save(root, st)
        written += engine.write(st)
        written += apply_projections(root, st, proj)
    except OSError as exc:
        out(cli.write_failure(exc, written), sys.stderr)
        return 1
    except projections.ProjectionRefused as exc:
        out(f"upgrade refused: {exc}", sys.stderr)
        return 1
    out(
        f"Upgraded: {len(written)} file(s) written; {STATE} updated. Review the diff and commit it."
        + ("" if not human else " The human finishes the human-owned files and the ref.")
    )
    note = projections.hooks_note(written)
    if note:
        out(note)
    return engine.finish()


# ---------------------------------------------------------------- uninstall

ARTIFACT_TREE_RE = re.compile(r"^\.aiops/(\d{4}-[^/]+|state|logs)(/|$)")
GITIGNORE_LINES = ("# zouj-ai-sdlc engine state (active intent, test lock)", ".aiops/state/", ".aiops/logs/")


def remove_file(root, rel):
    """Unlink root/rel without following a link anywhere on its path; only a regular file is removed."""
    import os
    import stat
    from pathlib import Path

    *dirs, name = Path(rel).parts
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in dirs:
            sub = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = sub
        if not stat.S_ISREG(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
            raise OSError(f"{rel} is not a regular file; refusing to remove it")
        os.unlink(name, dir_fd=fd)
    finally:
        os.close(fd)


def plan_uninstall(root, st):
    """(remove, kept): remove lists the paths uninstall may delete; kept is [(rel, why)]. A path is removed only if it
    is recorded, is a scaffold path of some release, and still has its recorded hash. Artifacts (.aiops/NNNN-*,
    .aiops/state) are never removed, whatever install-state says."""
    known = {rel for files in history().values() for rel in files if "+" not in rel} | set(scaffold_paths())
    remove, kept = [], []
    for rel, entry in sorted(st.get("files", {}).items()):
        f = root / rel
        if ARTIFACT_TREE_RE.match(rel) or rel == STATE:
            kept.append((rel, "refused: an artifact or engine state, never removed"))
        elif rel not in known:
            kept.append((rel, "refused: not a scaffold path of any release"))
        elif cli.symlink_on_path(root, rel) or not f.is_file():
            if f.exists() or f.is_symlink():
                kept.append((rel, "refused: not a regular file"))
        elif not entry.get("sha256") or sha256_file(f) != entry["sha256"]:
            kept.append((rel, "kept: modified since the plugin wrote it"))
        else:
            remove.append(rel)
    return remove, kept


def cmd_uninstall(root, args):
    """Human-only (the dry run is open to anyone): remove the plugin's unmodified scaffold files, install-state and the
    .gitignore lines init added. Intent folders and .aiops/ stay: they are the audit trail."""
    opts, why = parse(args, "uninstall")
    if why:
        out(f"{why}. Nothing was written.", sys.stderr)
        return 1
    if approvals.running_under_agent() and not opts["--dry-run"]:
        out(
            cli.human_only().replace("this is a human gate", "uninstall is human-only")
            + " Preview it with `sdlc uninstall --dry-run`.",
            sys.stderr,
        )
        return 1
    why = refusal(root)
    if why:
        out(why, sys.stderr)
        return 1
    st = load(root)
    if st is None:
        st = adopt(root)
        out("No install state: what adoption recognises as the plugin's files is planned for removal.")
    remove, kept = plan_uninstall(root, st)
    for rel in remove:
        out(f"  - remove {rel}")
    if (root / STATE).is_file():
        out(f"  - remove {STATE}")
    dropped = GITIGNORE_LINES
    if (root / LOCAL_LEDGER).exists():  # it holds this machine's paths: still not for a commit
        dropped = GITIGNORE_LINES[2:]
        out(f"  = {LOCAL_LEDGER}: kept with its .gitignore line (this machine's Codex or OpenCode binding; `sdlc "
            "unbind` first removes it)")  # fmt: skip
    out(f"  - remove the {' and '.join(ln for ln in dropped if not ln.startswith('#'))} line(s) from .gitignore")
    for rel, reason in kept:
        out(f"  = {rel}: {reason}")
    out("Kept: .aiops/ and its intent folders (the audit trail), and every file the plugin didn't write.")
    rc = confirm(opts, "uninstall")
    if rc is not None:
        return rc
    removed = []
    try:
        for rel in remove:
            remove_file(root, rel)
            removed.append(rel)
        if (root / STATE).is_file() and not (root / STATE).is_symlink():
            remove_file(root, STATE)
        gi = root / ".gitignore"
        if gi.is_file() and not gi.is_symlink():
            lines = [ln for ln in gi.read_text().splitlines() if ln not in dropped]
            if any(ln.strip() for ln in lines):
                cli.write_file(root, ".gitignore", ("\n".join(lines).rstrip("\n") + "\n").encode())
            else:
                remove_file(root, ".gitignore")
    except OSError as exc:
        out(f"✗ {exc}. Removed before the error: {', '.join(removed) or 'none'}.", sys.stderr)
        return 1
    out(
        f"Uninstalled: {len(removed)} file(s) removed. Next: review and commit the removal, then remove the plugin "
        "itself with `/plugin uninstall zouj-ai-sdlc@zouj` (and its entries in .claude/settings.json, if you kept "
        "that file)."
    )
    return 0
