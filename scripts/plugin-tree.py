#!/usr/bin/env python3
"""Generate the root plugin tree from lib/sdlc_engine/resources/ (intent 0051, ADR 0010 F1). Development time only.

  --check     write nothing; exit 0 when every generated file equals its source, 1 naming each missing, differing
              or stray file and each source problem
  --write     write each missing or differing file (a temporary file in its directory, then a rename; never
              through a symlink, never outside the root) and set its mode; never deletes; `make plugin`
  --root DIR  the repository root (default: this checkout)

Rows (spec contract 1): .claude-plugin/plugin.json <- resources/.claude-plugin/plugin.json, its one top-level
"version" value set to pyproject.toml's [project] version (the only part of the resources copy that is written);
hooks/**, bin/**, templates/{artifacts,docs,scaffold,stacks}/** and skills/<adapter skill>/** <- the same paths under
resources/ (bytes, mode 755 when the source has an execute bit, else 644); skills/<portable>/ and agents/ <-
resources/canonical/, rendered by `canonical.generated`. marketplace.json and icon.png are hand-edited and never
written; marketplace.json's zouj-ai-sdlc entry and metadata `version`, when present, must equal pyproject.toml's.
lib/sdlc_engine/_version.py is pyproject.toml's version again, as the constant that hooks compare (0059).
__pycache__/ and *.py[cod] are neither copied nor reported. Edit lib/sdlc_engine/resources/, then run `make plugin`.
"""

import argparse
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "lib"))

from sdlc_engine import canonical, version  # noqa: E402

RES = "lib/sdlc_engine/resources"
OWNED = (".claude-plugin", "hooks", "bin", "skills", "agents", "templates")
HAND_EDITED = {".claude-plugin/marketplace.json", ".claude-plugin/icon.png"}  # until 1.0 (spec open question 2)
COPY_DIRS = ("hooks", "bin", "templates/artifacts", "templates/docs", "templates/scaffold", "templates/stacks")
MANIFEST = ".claude-plugin/plugin.json"
RES_MANIFEST = f"{RES}/{MANIFEST}"
MARKETPLACE = ".claude-plugin/marketplace.json"
VERSION_PROCEDURE = f"edit {RES_MANIFEST} (the version: pyproject.toml), then run `make plugin`"
CONSTANT = "lib/sdlc_engine/_version.py"
CONSTANT_TEXT = '''"""The engine's version, which a hook compares with its launcher's (0059). Generated from pyproject.toml by
`make plugin`: never edit it. New launchers import this module, so it can't be renamed or moved."""

VERSION = "{}"
'''
CONSTANT_PROCEDURE = "set the version in pyproject.toml, then run `make plugin`"
MARKETPLACE_PROCEDURE = "remove the field, or set it to {} by hand (marketplace.json is hand-edited until 1.0)"
SYMLINK = "stray (a symlink; generated files are regular files)"
NO_SOURCE = f"stray (no source in {RES}/)"
STRAY_PROCEDURE = f"move it into {RES}/ or remove it by hand"
SOURCE_PROCEDURE = "replace it with a regular file, then run `make plugin`"


def bytecode(name):
    return name.endswith((".pyc", ".pyo", ".pyd"))


def mode_of(st):
    """The two modes git knows: 755 when any execute bit is set, else 644."""
    return 0o755 if st.st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) else 0o644


def walk(top):
    """[(relative POSIX path, kind)] under top in sorted order, kind "file", "link" or "other". Links are never
    followed; __pycache__/ and bytecode are skipped. The order doesn't depend on the listing's (the WSL/CI lesson)."""
    out = []

    def rec(d, prefix):
        with os.scandir(d) as it:
            entries = sorted(it, key=lambda e: e.name)
        for e in entries:
            rel = prefix + e.name
            if e.is_symlink():
                out.append((rel, "link"))
            elif e.is_dir():
                if e.name != "__pycache__":
                    rec(e.path, rel + "/")
            elif not bytecode(e.name):
                out.append((rel, "file" if e.is_file() else "other"))

    rec(top, "")
    return out


class ManifestError(ValueError):
    """A plugin.json without exactly one top-level string "version" value."""


def version_span(data):
    """(start, end, value) of the one top-level "version" value in plugin.json's bytes (offsets into the decoded
    text). ManifestError when the file isn't UTF-8 JSON holding an object, has no top-level "version" key or more
    than one, or its value isn't a string."""
    try:
        text = data.decode("utf-8")
        json.loads(text)
    except (UnicodeDecodeError, ValueError) as exc:
        raise ManifestError(f"not JSON ({exc})") from None
    decoder, found = json.JSONDecoder(), []

    def skip(i):
        while i < len(text) and text[i] in " \t\n\r":
            i += 1
        return i

    i = skip(0)
    if text[i:i + 1] != "{":
        raise ManifestError("not a JSON object")
    i = skip(i + 1)
    while text[i] != "}":  # the text parsed above, so every key, ':' and ',' is where JSON puts it
        key, i = json.decoder.scanstring(text, i + 1)
        start = skip(skip(i) + 1)
        value, i = decoder.raw_decode(text, start)
        if key == "version":
            found.append((start, i, value))
        i = skip(i)
        if text[i] == ",":
            i = skip(i + 1)
    if len(found) != 1:
        raise ManifestError(f"{len(found)} top-level \"version\" keys, not one")
    if not isinstance(found[0][2], str):
        raise ManifestError("its top-level \"version\" value is not a string")
    return found[0]


def with_version(data, wanted):
    """plugin.json's bytes with its one top-level "version" value set to wanted; every other byte kept."""
    start, end, _had = version_span(data)
    text = data.decode("utf-8")
    return (text[:start] + json.dumps(wanted) + text[end:]).encode("utf-8")


def version_drift(path, expected):
    """`version says X, pyproject.toml says Y` when the file differs from expected by its version value only."""
    try:
        current = path.read_bytes()
        had, want = version_span(current)[2], version_span(expected)[2]
        if had != want and with_version(current, want) == expected:
            return f"version says {had}, pyproject.toml says {want}"
    except (OSError, ManifestError):
        pass
    return None


def constant_drift(path, wanted):
    """What is wrong with _version.py, whose text isn't the one `wanted` generates."""
    text = path.read_bytes().decode("utf-8", "replace")
    had = re.search(r'^VERSION = "([^"\n]*)"$', text, re.M)
    if had and text == CONSTANT_TEXT.format(had.group(1)):
        return f"version says {had.group(1)}, pyproject.toml says {wanted}"
    return "differs from what pyproject.toml's version generates"


def marketplace_findings(root, wanted):
    """[(path, what, "hand")] for each `version` in marketplace.json's metadata or zouj-ai-sdlc entry that differs
    from pyproject.toml's. No field passes (spec open question 2); the file is read, never written."""
    p = root / MARKETPLACE
    if not os.path.lexists(p):
        return []
    try:
        if not stat.S_ISREG(os.lstat(p).st_mode):
            raise OSError("not a regular file")
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return [(MARKETPLACE, f"cannot read it ({exc.__class__.__name__}: {exc})", "hand")]
    if not isinstance(data, dict):
        return [(MARKETPLACE, "not a JSON object", "hand")]
    places = [("metadata says", data.get("metadata"))]
    plugins = data.get("plugins") if isinstance(data.get("plugins"), list) else []
    places += [("the zouj-ai-sdlc entry says", e) for e in plugins
               if isinstance(e, dict) and e.get("name") == version.NAME]
    return [(MARKETPLACE, f"{label} version {obj['version']}, pyproject.toml says {wanted}", "hand")
            for label, obj in places if isinstance(obj, dict) and "version" in obj and obj["version"] != wanted]


def rows(root, problems):
    """{generated path: (bytes, mode, source path relative to resources/)}; appends each source problem."""
    res = root / RES
    out = {}

    def source_problem(rel, what):
        problems.append(f"{RES}/{rel}: {what}. Procedure: {SOURCE_PROCEDURE}.")

    def add_copy(src_rel):
        p = res / src_rel
        try:
            st = os.lstat(p)
            if not stat.S_ISREG(st.st_mode):
                source_problem(src_rel, "a symlink in a source directory" if stat.S_ISLNK(st.st_mode)
                               else "not a regular file")
                return
            data = p.read_bytes()
        except OSError as exc:
            source_problem(src_rel, f"unreadable ({exc.strerror or exc})")
            return
        out[src_rel] = (data, mode_of(st), src_rel)

    def add_dir(d):
        base = res / d
        if os.path.islink(base) or not base.is_dir():
            source_problem(d, "a symlink in a source directory" if os.path.islink(base) else "missing")
            return
        for rel, kind in walk(base):
            if kind == "link":
                source_problem(f"{d}/{rel}", "a symlink in a source directory")
            elif kind == "other":
                source_problem(f"{d}/{rel}", "not a regular file")
            else:
                add_copy(f"{d}/{rel}")

    if os.path.islink(res) or not res.is_dir():
        problems.append(f"{RES}: missing or a symlink. Procedure: run from a checkout of the repository.")
        return out
    mapping = canonical.load_mapping(res)
    if not mapping:
        source_problem("canonical/harnesses/claude-code.json", "missing")
        return out
    try:
        wanted = version.read_pyproject(root / "pyproject.toml", name=version.NAME)
    except version.VersionError as exc:
        problems.append(f"pyproject.toml: {exc.reason}. Procedure: set pyproject.toml's [project] version to a "
                        f"version, then run `make plugin`.")
        return out
    add_copy(MANIFEST)
    if MANIFEST in out:
        data, mode, _src = out.pop(MANIFEST)
        try:
            data = with_version(data, wanted)
        except ManifestError as exc:
            problems.append(f"{RES_MANIFEST}: {exc}. Procedure: give it one top-level \"version\" string, then run "
                            f"`make plugin`.")
            return out
        out[MANIFEST] = out[RES_MANIFEST] = (data, mode, MANIFEST)
    out[CONSTANT] = (CONSTANT_TEXT.format(wanted).encode("utf-8"), 0o644, "")
    for d in COPY_DIRS + tuple(f"skills/{s}" for s in mapping.get("adapter_skills") or []):
        add_dir(d)
    if (res / "canonical").is_dir() and not os.path.islink(res / "canonical"):
        for rel, kind in walk(res / "canonical"):
            if kind != "file":
                source_problem(f"canonical/{rel}", "a symlink in a source directory" if kind == "link"
                               else "not a regular file")
    try:
        gen = canonical.generated(res, mapping)
    except canonical.RenderError as exc:
        problems.append(f"plugin-tree: {exc}")
        return out
    sources = {}
    for src in canonical.load_skills(res):
        sources[mapping["skill"]["path"].replace("{id}", src.id)] = src.path
    for src in canonical.load_agents(res):
        sources[mapping["agent"]["path"].replace("{id}", src.id)] = src.path
    for dest, data in gen.items():
        if dest in out:
            problems.append(f"{dest}: both rendered from {RES}/canonical/ and copied from {RES}/{dest}. "
                            f"Procedure: keep one of the two sources.")
            continue
        src_rel = Path(sources[dest]).relative_to(res).as_posix() if dest in sources else "canonical/"
        out[dest] = (data, 0o644, src_rel)
    return dict(sorted(out.items()))


def compare(root, gen):
    """[(path, what, kind)] in sorted path order: kind "drift" (missing, differs, mode), "version" (a plugin.json
    whose version alone differs), "stray" or "hand" (marketplace.json's version). Strays (and whatever sits under a
    stray symlink or file) and marketplace.json are never written."""
    found, blocked = [], set()
    for top in OWNED:
        p = root / top
        if os.path.islink(p):
            found.append((top, SYMLINK, "stray"))
            blocked.add(top)
            continue
        if not os.path.lexists(p):
            continue
        if not p.is_dir():
            found.append((top, NO_SOURCE, "stray"))
            blocked.add(top)
            continue
        for rel, kind in walk(p):
            full = f"{top}/{rel}"
            if full in HAND_EDITED:
                continue
            if kind == "link":
                found.append((full, SYMLINK, "stray"))
                blocked.add(full)
            elif full not in gen or kind == "other":
                found.append((full, NO_SOURCE, "stray"))
                blocked.add(full)
    for dest, (data, mode, _src) in gen.items():
        parts = dest.split("/")
        if any("/".join(parts[:i]) in blocked for i in range(1, len(parts) + 1)):
            continue
        p = root / dest
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            found.append((dest, "missing", "drift"))
            continue
        if not stat.S_ISREG(st.st_mode):
            found.append((dest, "not a regular file", "stray"))
        elif dest == CONSTANT and p.read_bytes() != data:
            found.append((dest, constant_drift(p, version_span(gen[MANIFEST][0])[2]), "version"))
        elif p.read_bytes() != data:
            drift = version_drift(p, data) if dest in (MANIFEST, RES_MANIFEST) else None
            if drift:
                found.append((dest, drift, "version"))
            else:
                found.append((dest, f"differs from {RES}/{gen[dest][2]}", "drift"))
        elif mode_of(st) != mode:
            found.append((dest, f"mode is {mode_of(st):o}, its source's is {mode:o}", "drift"))
    if MANIFEST in gen:
        found += marketplace_findings(root, version_span(gen[MANIFEST][0])[2])
    return sorted(found)


def write(root, rel, data, mode):
    """Write rel under root: every parent a real directory (made when missing, never a symlink), then a temporary
    file in the target's directory, its mode set, renamed over the target."""
    parts = rel.split("/")
    d = root
    for part in parts[:-1]:
        d = d / part
        try:
            st = os.lstat(d)
        except FileNotFoundError:
            os.mkdir(d)
            continue
        if not stat.S_ISDIR(st.st_mode):
            raise OSError(f"{d.relative_to(root).as_posix()} is not a directory")
    target = d / parts[-1]
    if os.path.lexists(target) and not stat.S_ISREG(os.lstat(target).st_mode):
        raise OSError("not a regular file")
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".plugin-tree-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            os.fchmod(fh.fileno(), mode)
        os.replace(tmp, target)
    except BaseException:
        if os.path.lexists(tmp):
            os.unlink(tmp)
        raise


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    action = ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--check", action="store_true")
    action.add_argument("--write", action="store_true")
    ap.add_argument("--root", default=str(HERE))
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        ap.error(f"--root {args.root}: not a directory")
    problems = []
    gen = rows(root, problems)
    if problems:
        for line in problems:
            print(line, file=sys.stderr)
        print(f"plugin-tree: {len(problems)} source problem(s); nothing written", file=sys.stderr)
        return 1
    found = compare(root, gen)

    def procedure(rel, kind="drift"):
        if kind == "stray":
            return STRAY_PROCEDURE
        if rel == CONSTANT:
            return CONSTANT_PROCEDURE
        if kind == "version":
            return VERSION_PROCEDURE
        if kind == "hand":
            return MARKETPLACE_PROCEDURE.format(version_span(gen[MANIFEST][0])[2])
        return f"edit {RES}/{gen[rel][2]}, then run `make plugin`"

    if args.check:
        for rel, what, kind in found:
            print(f"{rel}: {what}. Procedure: {procedure(rel, kind)}.", file=sys.stderr)
        if not found:
            print(f"plugin-tree: {len(gen)} generated files in sync")
        return 1 if found else 0
    written, failed = [], False
    for rel, what, kind in found:
        if kind == "stray":
            print(f"{rel}: {what}; not deleted. Procedure: {STRAY_PROCEDURE}.", file=sys.stderr)
            failed = True
            continue
        if kind == "hand":
            print(f"{rel}: {what}. Procedure: {procedure(rel, kind)}.", file=sys.stderr)
            failed = True
            continue
        data, mode, _src = gen[rel]
        try:
            write(root, rel, data, mode)
        except OSError as exc:
            print(f"{rel}: not written ({exc.strerror or exc}). Procedure: {procedure(rel, kind)}.", file=sys.stderr)
            failed = True
            continue
        written.append(rel)
    print("plugin-tree: wrote " + ", ".join(written) if written else "plugin-tree: nothing to write")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
