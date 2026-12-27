"""The engine's one version (0051, ADR 0010 gap 3): `pyproject.toml`'s `[project] version`.

On an installed engine it is read from the distribution's metadata, but only from the distribution that owns the
running `sdlc_engine` (spec flag 2: a foreign `zouj-ai-sdlc` elsewhere on `sys.path` is ignored); in a checkout (the
`make dev` and marketplace routes) from the checkout's `pyproject.toml`. `plugin.json` is never read.

Imported lazily by `cli.plugin_version`, never by a hook module: `importlib.metadata` costs cold start.
"""

import os
import re
import stat
from pathlib import Path

NAME = "zouj-ai-sdlc"
VERSION_RE = re.compile(r"[0-9][0-9A-Za-z.+!-]{0,63}")
MAX_PYPROJECT = 65536

_HEADER_RE = re.compile(r"\s*\[\[?\s*([^\]]+?)\s*\]\]?\s*(?:#.*)?$")
_KEY_RE = re.compile(r"""\s*(name|version)\s*=\s*(?:"([^"\\]*)"|'([^']*)')\s*(?:#.*)?$""")


class VersionError(ValueError):
    """The engine's version can't be read; `reason` is the cause without the path."""

    def __init__(self, path, reason):
        super().__init__(f"{path}: {reason}")
        self.path, self.reason = path, reason


def _parse(text, path):
    """The `[project]` table's `name` and `version` (each None when absent)."""
    try:
        import tomllib  # Python 3.11+
    except ImportError:
        tomllib = None
    if tomllib is not None:
        try:
            project = tomllib.loads(text).get("project", {})
        except tomllib.TOMLDecodeError as exc:
            raise VersionError(path, f"cannot parse it ({exc})") from None
        if not isinstance(project, dict):
            return None, None
        return project.get("name"), project.get("version")
    found, table = {}, None  # Python 3.9/3.10: the [project] table's lines
    for line in text.splitlines():
        header = _HEADER_RE.match(line)
        if header:
            table = header.group(1)
            continue
        match = _KEY_RE.match(line)
        if table == "project" and match and match.group(1) not in found:
            found[match.group(1)] = match.group(2) if match.group(2) is not None else match.group(3)
    return found.get("name"), found.get("version")


def read_pyproject(path, name=None):
    """The `[project] version` of the `pyproject.toml` at `path`: a regular file (no link) of at most 64 KiB whose
    version matches `VERSION_RE`, and whose `[project] name` equals `name` when one is given."""
    path = Path(path)
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode):
            raise VersionError(path, "cannot read it (not a regular file)")
        if st.st_size > MAX_PYPROJECT:
            raise VersionError(path, f"cannot read it (over {MAX_PYPROJECT} bytes)")
        with open(path, "rb") as handle:
            data = handle.read(MAX_PYPROJECT + 1)
        if len(data) > MAX_PYPROJECT:
            raise VersionError(path, f"cannot read it (over {MAX_PYPROJECT} bytes)")
        text = data.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise VersionError(path, f"cannot read it ({exc.__class__.__name__}: {exc})") from None
    project_name, version = _parse(text, path)
    if name is not None and project_name != name:
        raise VersionError(path, f"[project] name is {project_name!r}, not {name!r}")
    if not isinstance(version, str) or not version:
        raise VersionError(path, "no [project] version")
    if not VERSION_RE.fullmatch(version):
        raise VersionError(path, f"[project] version {version!r} is not a version")
    return version


def _owning_distribution_version():
    """The version of the installed `zouj-ai-sdlc` that holds this very `sdlc_engine`, else None."""
    import importlib.metadata as metadata

    engine = Path(__file__).resolve().parent / "__init__.py"
    try:
        candidates = list(metadata.distributions(name=NAME))
    except Exception:  # a broken metadata directory elsewhere on sys.path: fall back to the checkout
        return None
    for dist in candidates:
        try:
            owned = Path(dist.locate_file("sdlc_engine/__init__.py")).resolve()
        except (OSError, ValueError, TypeError, RuntimeError):
            continue
        if owned == engine:
            version = dist.version
            if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
                raise VersionError(f"the {NAME} distribution", f"version {version!r} is not a version")
            return version
    return None


_CACHE = []


def engine_version():
    """The running engine's version (cached per process): its owning distribution's, else its checkout's
    `pyproject.toml`'s. Raises `VersionError` when neither can be read."""
    if not _CACHE:
        version = _owning_distribution_version()
        if version is None:
            version = read_pyproject(Path(__file__).resolve().parents[2] / "pyproject.toml", name=NAME)
        _CACHE.append(version)
    return _CACHE[0]
