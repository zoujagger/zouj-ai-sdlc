#!/usr/bin/env python3
"""Release checks for .github/workflows/release.yml, runnable locally before tagging (intent 0044).

  release.py check-version <tag>   exit 0 when <tag> is vX.Y.Z and equals the version in pyproject.toml and both
                                   plugin.json copies; exit 1 with one line per problem otherwise.
  release.py notes <version> --out <file>
                                   write the body of CHANGELOG.md's `## [<version>]` section to <file> (exit 0);
                                   exit 3 when the section is missing or empty (nothing written), 1 when
                                   CHANGELOG.md can't be read.

Stdlib only, Python >= 3.9.
"""

import argparse
import json
import re
import sys
from pathlib import Path

TAG_RE = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
PLUGIN_FILES = (".claude-plugin/plugin.json", "lib/sdlc_engine/resources/.claude-plugin/plugin.json")


class ReleaseError(Exception):
    """A problem the release must stop on; the message is printed as one line."""


def pyproject_version(root):
    path = root / "pyproject.toml"
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ReleaseError(f"pyproject.toml: cannot read it ({exc.__class__.__name__}: {exc})") from None
    try:
        import tomllib  # Python 3.11+
    except ImportError:
        tomllib = None
    if tomllib is not None:
        try:
            version = tomllib.loads(text).get("project", {}).get("version")
        except tomllib.TOMLDecodeError as exc:
            raise ReleaseError(f"pyproject.toml: cannot parse it ({exc})") from None
    else:  # Python 3.9/3.10: the [project] table's version line
        version, table = None, None
        for line in text.splitlines():
            header = re.match(r"\s*\[([^\]]+)\]\s*$", line)
            if header:
                table = header.group(1).strip()
                continue
            match = re.match(r"""\s*version\s*=\s*(?:"([^"]*)"|'([^']*)')\s*(?:#.*)?$""", line)
            if table == "project" and match:
                version = match.group(1) if match.group(1) is not None else match.group(2)
                break
    if not isinstance(version, str) or not version:
        raise ReleaseError("pyproject.toml: no [project] version")
    return version


def plugin_version(root, rel):
    try:
        data = json.loads((root / rel).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ReleaseError(f"{rel}: cannot read it ({exc.__class__.__name__}: {exc})") from None
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        raise ReleaseError(f"{rel}: no version")
    return version


def check_version(tag, root):
    """Return the problems (an empty list when the tag may be released)."""
    if not TAG_RE.fullmatch(tag):
        return [f"tag {tag!r} is not vX.Y.Z"]
    wanted = tag[1:]
    problems = []
    readers = [("pyproject.toml", pyproject_version)] + [(rel, lambda r, rel=rel: plugin_version(r, rel))
                                                         for rel in PLUGIN_FILES]
    for name, reader in readers:
        try:
            found = reader(root)
        except ReleaseError as exc:
            problems.append(str(exc))
            continue
        if found != wanted:
            problems.append(f"{name} says {found}, tag says {wanted}")
    return problems


LINK_REF_RE = re.compile(r"^\[[^\]]+\]:\s*\S")
NO_SECTION = 3


def changelog_notes(version, root):
    """The body of `## [<version>]`, trimmed, without link references; None when missing or empty."""
    path = root / "CHANGELOG.md"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        raise ReleaseError(f"CHANGELOG.md: cannot read it ({exc.__class__.__name__}: {exc})") from None
    heading = re.compile(r"^## \[" + re.escape(version) + r"\](\s|$)")
    start = next((i + 1 for i, line in enumerate(lines) if heading.match(line)), None)
    if start is None:
        return None
    body = []
    for line in lines[start:]:
        if line.startswith("## "):
            break
        body.append(line)
    body = [line for line in body if not LINK_REF_RE.match(line)]
    text = "\n".join(body).strip("\n")
    return text + "\n" if text.strip() else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Release checks (intent 0044).")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="repository root (default: this script's repository)")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check-version", help="the tag equals the three version files")
    check.add_argument("tag")
    notes = commands.add_parser("notes", help="CHANGELOG.md's section for a version, for the GitHub Release")
    notes.add_argument("version")
    notes.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "check-version":
        problems = check_version(args.tag, args.root)
        for problem in problems:
            print(f"release: {problem}", file=sys.stderr)
        return 1 if problems else 0
    if args.command == "notes":
        try:
            text = changelog_notes(args.version, args.root)
        except ReleaseError as exc:
            print(f"release: {exc}", file=sys.stderr)
            return 1
        if text is None:
            print(f"release: CHANGELOG.md has no section for {args.version}", file=sys.stderr)
            return NO_SECTION
        try:
            args.out.write_text(text, encoding="utf-8")
        except OSError as exc:
            print(f"release: {args.out}: cannot write the notes ({exc.__class__.__name__}: {exc.strerror})",
                  file=sys.stderr)
            return 1
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
