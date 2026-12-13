#!/usr/bin/env python3
"""Record what intent 0028 must not change in the gate guard: tests/fixtures/guards-v0.4.3.json.

Reads a `guards.py` (v0.4.3's, c1df8b6) with `ast`, without importing it, and writes:
  * `names`: every module-level name it binds, imports included, dunders but `__all__` excluded (what `dir()` gives);
  * `definitions`: one entry per top-level statement that defines a name, in source order: the names it binds, the
    sha256 of its source segment (`ast.get_source_segment`, decorators included) and the top-level names it uses.
Stdlib only. Run from the repo:

    git show c1df8b6:lib/sdlc_engine/guards.py > /tmp/guards-v0.4.3.py
    python3 scripts/guards-names.py /tmp/guards-v0.4.3.py > tests/fixtures/guards-v0.4.3.json
"""
import ast
import hashlib
import json
import sys


def bound(node):
    """The names a top-level statement binds, or () for an import, a docstring or anything else."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return (node.name,)
    if isinstance(node, ast.Assign):
        out = []
        for t in node.targets:
            out += [t.id] if isinstance(t, ast.Name) else [e.id for e in t.elts]  # `A, B = …`
        return tuple(out)
    if isinstance(node, ast.AnnAssign):
        return (node.target.id,)
    return ()


def imported(node):
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return tuple((a.asname or a.name).split(".")[0] for a in node.names)
    return ()


def record(src):
    tree = ast.parse(src)
    top = set()
    for node in tree.body:
        top.update(bound(node))
        top.update(imported(node))
    definitions = []
    for node in tree.body:
        names = bound(node)
        if not names:
            continue
        seg = ast.get_source_segment(src, node)
        if getattr(node, "decorator_list", None):
            first = min(d.lineno for d in node.decorator_list)
            seg = "\n".join(src.splitlines()[first - 1 : node.end_lineno])
        uses = sorted({n.id for n in ast.walk(node) if isinstance(n, ast.Name) and n.id in top} - set(names))
        definitions.append({"names": list(names), "sha256": hashlib.sha256(seg.encode()).hexdigest(), "uses": uses})
    return {
        "source": "lib/sdlc_engine/guards.py at v0.4.3 (c1df8b6)",
        "names": sorted(n for n in top if not (n.startswith("__") and n.endswith("__")) or n == "__all__"),
        "definitions": definitions,
    }


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as f:
        json.dump(record(f.read()), sys.stdout, indent=1)
    sys.stdout.write("\n")
