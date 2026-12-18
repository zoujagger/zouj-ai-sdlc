#!/usr/bin/env python3
"""Render canonical/ into Claude Code's skills/ and agents/ (intent 0036, ADR 0009). Development-time only.

  --check     exit 0 when skills/ and agents/ equal their rendering; 1 listing each differing, missing or stray file
  --write     write the generated files that differ, and the package copy lib/sdlc_engine/resources/canonical/
              (never deletes); `make canonical`
  --validate  check the canonical sources only
  --root DIR  the repository root (default: this checkout)

Edit canonical/, never the generated files, then run `make canonical`.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "lib"))

from sdlc_engine import canonical  # noqa: E402

PROCEDURE = "edit canonical/, then run `make canonical`"
PACKAGED = "lib/sdlc_engine/resources/canonical"  # 0037 R-1: the package's byte copy of canonical/


def packaged_copy(root):
    """{relative path: bytes} of the package copy every file under canonical/ should have."""
    src = root / "canonical"
    return {f"{PACKAGED}/{p.relative_to(src).as_posix()}": p.read_bytes()
            for p in sorted(src.rglob("*")) if p.is_file() and not p.is_symlink()}


def drift(root, mapping, gen):
    """[(path, what)] for every generated file that differs or is missing, and every stray file."""
    out = []
    for rel, data in gen.items():
        p = root / rel
        if not p.is_file():
            out.append((rel, "missing"))
        elif p.read_bytes() != data:
            out.append((rel, "differs from its canonical source"))
    adapter = set(mapping.get("adapter_skills") or [])
    for p in sorted((root / "skills").rglob("*")):  # every file, not only SKILL.md (0036 review round 1, R3-6)
        rel = p.relative_to(root)
        if p.is_symlink():  # 0037 R-12: whatever it points at, a link is never the generated file
            out.append((rel.as_posix(), "stray (a symlink; the generated files are regular files)"))
            continue
        if p.is_dir() or rel.as_posix() in gen or (len(rel.parts) > 2 and rel.parts[1] in adapter):
            continue
        out.append((rel.as_posix(), "stray (no canonical source, not adapter-side)"))
    for p in sorted((root / PACKAGED).rglob("*")) if (root / PACKAGED).is_dir() else []:
        rel = p.relative_to(root).as_posix()
        if p.is_symlink() or (p.is_file() and rel not in gen):
            out.append((rel, "stray (not in canonical/)"))
    for p in sorted((root / "agents").glob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            out.append((rel, "stray (a symlink; the generated files are regular files)"))
        elif rel not in gen:
            out.append((rel, "stray (no canonical source)"))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--validate", action="store_true")
    ap.add_argument("--root", default=str(HERE))
    args = ap.parse_args(argv)
    root = Path(args.root).resolve()
    mapping = canonical.load_mapping(root)
    if args.validate:
        problems = canonical.validate(root, mapping)
        for p in problems:
            print(p, file=sys.stderr)
        print(f"canonical: {len(problems)} problem(s)", file=sys.stderr if problems else sys.stdout)
        return 1 if problems else 0
    try:
        gen = canonical.generated(root, mapping)
    except canonical.RenderError as exc:
        print(f"canonical: {exc}", file=sys.stderr)
        return 1
    gen.update(packaged_copy(root))
    found = drift(root, mapping, gen)
    if args.check:
        for rel, what in found:
            print(f"{rel}: {what}. Procedure: {PROCEDURE}.", file=sys.stderr)
        if not found:
            print(f"canonical: {len(gen)} generated files in sync")
        return 1 if found else 0
    written = []
    for rel, what in found:
        if what.startswith("stray"):
            print(f"{rel}: {what}; not deleted. Procedure: move it into canonical/ or remove it by hand.",
                  file=sys.stderr)
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(gen[rel])
        written.append(rel)
    print("canonical: wrote " + ", ".join(written) if written else "canonical: nothing to write")
    return 0


if __name__ == "__main__":
    sys.exit(main())
