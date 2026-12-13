"""Intent 0028: `guards.py` became the package `guards/`, a verbatim move (spec R-1 to R-3, AC-1, AC-2).

`tests/fixtures/guards-v0.4.3.json` records v0.4.3's module (`scripts/guards-names.py`): its names and, per defining
statement, the sha256 of its source and the top-level names it uses. These tests hold the package to it.
"""

import ast
import importlib
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

PKG = ROOT / "lib" / "sdlc_engine" / "guards"
LAYERS = ("bounds", "paths", "git_ops", "commands", "human_only", "edit", "bash")  # lowest first (spec R-1)
FILES = {f"{m}.py" for m in LAYERS} | {"__init__.py"}
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "guards-v0.4.3.json").read_text())


def _names_script():
    spec = importlib.util.spec_from_file_location("guards_names", ROOT / "scripts" / "guards-names.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _modules():
    """{module name: (source, ast)} for every file of the package; empty while it doesn't exist."""
    out = {}
    for name in LAYERS + ("__init__",):
        f = PKG / f"{name}.py"
        if f.is_file():
            src = f.read_text()
            out[name] = (src, ast.parse(src))
    return out


class GuardsPackage(unittest.TestCase):
    def setUp(self):
        self.mods = _modules()
        self.assertTrue(self.mods, "no lib/sdlc_engine/guards/ package")

    def test_layout(self):
        """AC-1: exactly the eight files, and no guards.py beside them."""
        self.assertFalse((ROOT / "lib" / "sdlc_engine" / "guards.py").exists())
        self.assertEqual({f.name for f in PKG.glob("*.py")}, FILES)

    def test_facade(self):
        """AC-1: every v0.4.3 name is on `sdlc_engine.guards`, the same object as where it's defined."""
        guards = importlib.import_module("sdlc_engine.guards")
        self.assertEqual(guards.__file__, str(PKG / "__init__.py"))
        missing = [n for n in FIXTURE["names"] if not hasattr(guards, n)]
        self.assertEqual(missing, [])
        for name in LAYERS:
            sub = importlib.import_module(f"sdlc_engine.guards.{name}")
            for stmt in self.mods[name][1].body:
                for n in _names_script().bound(stmt):
                    self.assertIs(getattr(guards, n), getattr(sub, n), f"{name}.{n}")

    def test_verbatim(self):
        """AC-2: each v0.4.3 definition is in exactly one module of the package, with the same source; a module adds
        only imports, its docstring and comments."""
        rec = _names_script().record
        found = {}
        for name, (src, tree) in self.mods.items():
            for d in rec(src)["definitions"]:
                found.setdefault(tuple(d["names"]), []).append((name, d["sha256"]))
            extra = [
                s.lineno
                for i, s in enumerate(tree.body)
                if not (i == 0 and isinstance(s, ast.Expr))  # the module's docstring
                and not isinstance(s, (ast.Import, ast.ImportFrom))
                and not _names_script().bound(s)
            ]
            self.assertEqual(extra, [], f"{name}: statements that are neither imports nor v0.4.3 definitions")
        want = {tuple(d["names"]): d["sha256"] for d in FIXTURE["definitions"]}
        self.assertEqual(set(found), set(want), "definitions added or lost")
        for names, where in found.items():
            self.assertEqual(len(where), 1, f"{names} defined in {[m for m, _ in where]}")
            self.assertEqual(where[0][1], want[names], f"{names} in {where[0][0]}: source changed")

    def test_layers(self):
        """AC-1: a module imports only modules on lower layers (spec R-1), so the imports are acyclic."""
        for name in LAYERS:
            for s in ast.walk(self.mods[name][1]):
                if isinstance(s, ast.ImportFrom) and s.level == 1 and s.module in LAYERS:
                    self.assertLess(LAYERS.index(s.module), LAYERS.index(name), f"{name} imports {s.module}")
                if isinstance(s, ast.ImportFrom) and s.level == 1 and s.module is None:
                    self.assertFalse(set(a.name for a in s.names) & set(LAYERS), f"{name}: from . import <layer>")

    def test_names_resolve(self):
        """AC-2: every v0.4.3 top-level name a definition uses is bound in the module that holds it: a missing import
        would be a NameError, which the guard turns into a block."""
        rec, bound = _names_script().record, _names_script().bound
        uses = {tuple(d["names"]): d["uses"] for d in FIXTURE["definitions"]}
        for name, (src, tree) in self.mods.items():
            have = set()
            for s in tree.body:
                have.update(bound(s))
                if isinstance(s, (ast.Import, ast.ImportFrom)):
                    have.update((a.asname or a.name).split(".")[0] for a in s.names)
            for d in rec(src)["definitions"]:
                lost = sorted(set(uses.get(tuple(d["names"]), ())) - have)
                self.assertEqual(lost, [], f"{name}: {d['names']} uses unbound names")


if __name__ == "__main__":
    unittest.main()
