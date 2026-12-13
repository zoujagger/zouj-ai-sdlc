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


def _split_script():
    spec = importlib.util.spec_from_file_location("guards_split", ROOT / "scripts" / "guards-split.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def layer_problems(name, tree):
    """The imports of package module `name` that aren't `from .<lower layer> import …` or from outside the package
    (0028 R1-5): an upward, sideways or self import, through any spelling, would make the layers cyclic."""
    out = []
    for s in ast.walk(tree):
        if isinstance(s, ast.Import):
            out += [a.name for a in s.names if a.name == "sdlc_engine.guards" or a.name.startswith("sdlc_engine.guards.")]
        elif isinstance(s, ast.ImportFrom):
            mod, names = s.module or "", {a.name for a in s.names}
            if s.level == 0:
                if mod == "sdlc_engine.guards" or mod.startswith("sdlc_engine.guards.") or (
                    mod == "sdlc_engine" and "guards" in names
                ):
                    out.append(f"from {mod} import …")
            elif s.level == 1:
                if not mod and names & set(LAYERS + ("__init__",)):
                    out.append("from . import <module>")
                elif mod and (mod.split(".")[0] not in LAYERS or LAYERS.index(mod.split(".")[0]) >= LAYERS.index(name)):
                    out.append(f"from .{mod} import …")
            elif s.level == 2 and (mod == "guards" or mod.startswith("guards.") or (not mod and "guards" in names)):
                out.append(f"from ..{mod} import …")
    return out


def _comment_anchors(src):
    """{top-level comment line: {(direction, the code line it belongs to)}}: `above` for a run that follows a statement
    with no blank line and is followed by a blank line or the end, else `below` (the next code line)."""
    lines = src.splitlines()
    inside = set()
    for s in ast.parse(src).body:
        inside.update(range(s.lineno, s.end_lineno + 1))
    out = {}
    i = 0
    while i < len(lines):
        if i + 1 in inside or not lines[i].startswith("#"):
            i += 1
            continue
        j = i
        while j + 1 < len(lines) and j + 2 not in inside and lines[j + 1].startswith("#"):
            j += 1
        after = lines[j + 1] if j + 1 < len(lines) else ""
        if i > 0 and lines[i - 1].strip() and not after.strip():
            anchor = ("above", lines[i - 1])
        else:
            k = j + 1
            while k < len(lines) and (not lines[k].strip() or (k + 1 not in inside and lines[k].startswith("#"))):
                k += 1
            anchor = ("below", lines[k] if k < len(lines) else "")
        for n in range(i, j + 1):
            out.setdefault(lines[n], set()).add(anchor)
        i = j + 1
    return out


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
        """AC-1: exactly the eight files, no guards.py beside them, and each definition in the module
        tests/fixtures/guards-layout.json names (0028 R1-1)."""
        self.assertFalse((ROOT / "lib" / "sdlc_engine" / "guards.py").exists())
        self.assertEqual({f.name for f in PKG.glob("*.py")}, FILES)
        layout = json.loads((ROOT / "tests" / "fixtures" / "guards-layout.json").read_text())
        live = {n: name for name, (_, tree) in self.mods.items() for s in tree.body for n in _names_script().bound(s)}
        self.assertEqual(live, layout)

    def test_generator_seeds_by_name_part(self):
        """0028 R1-3: a concern word must start a name part (R2-3), so `procedure` isn't `proc` and `prefix` isn't `ref`;
        and v0.4.3's comment lines between definitions all moved with the code."""
        seed = _split_script().seed
        self.assertNotEqual(seed("lock_procedure"), "paths")
        for name in ("_strip_prefix", "PREFIXES"):
            self.assertNotEqual(seed(name), "git_ops", name)
        text = "".join(src for src, _ in self.mods.values())
        for comment in ("# stops at a letter that takes a value (`-CPath` is a directory)",
                        "# ---------------------------------------------------------------- Edit / Write / MultiEdit",
                        "# ---------------------------------------------------------------- Bash"):  # fmt: skip
            self.assertIn(comment, text)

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
        only imports, its docstring and comments. The fixture is v0.4.3's: a later intent that edits a definition
        updates that definition's `sha256` in tests/fixtures/guards-v0.4.3.json (scripts/guards-names.py on the edited
        text) and logs it in its plan, so each change to the gate guard's code is a visible fixture change (R1-6)."""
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

    def test_comments_in_place(self):
        """0028 R2-1: each top-level comment line of v0.4.3 sits next to the same code in the package. A comment run
        right after a definition and followed by a blank line continues that definition (the same line above it); any
        other heads the statement after it (the same next code line)."""
        import subprocess

        old = subprocess.run(["git", "show", "c1df8b6:lib/sdlc_engine/guards.py"], cwd=ROOT, capture_output=True,
                             text=True)  # fmt: skip
        if old.returncode:
            self.skipTest("not a git checkout with main")
        want = _comment_anchors(old.stdout)
        got = {}
        for src, _ in self.mods.values():
            for line, anchor in _comment_anchors(src).items():
                got.setdefault(line, set()).update(anchor)
        wrong = {line: (want[line], got.get(line)) for line in want if not want[line] <= got.get(line, set())}
        self.assertEqual(wrong, {})

    def test_layers(self):
        """AC-1: a module imports only modules on lower layers (spec R-1), so the imports are acyclic; every other
        spelling of an import of the package is refused too (0028 R1-5)."""
        for name in LAYERS:
            self.assertEqual(layer_problems(name, self.mods[name][1]), [], name)
        planted = ("from .bash import check_bash", "from . import bash", "from .bounds import _block",
                   "from ..guards.bash import check_bash", "from ..guards import bash", "from .. import guards",
                   "import sdlc_engine.guards.bash", "from sdlc_engine.guards import bash",
                   "from sdlc_engine import guards")  # fmt: skip
        for line in planted:
            self.assertTrue(layer_problems("bounds", ast.parse(line)), line)
        self.assertEqual(layer_problems("paths", ast.parse("from .bounds import _block\nimport re")), [])

    def test_patch_targets(self):
        """0028 R1-2: `patch_guards` patches a name in exactly the modules whose code loads it as a global, read from
        the live package's bytecode (`dis`), so a negative patch (`side_effect=AssertionError`) can't miss a caller."""
        import dis

        sys.path.insert(0, str(ROOT / "tests"))
        from test_guards import guard_lookups

        def code_objects(co):
            yield co
            for c in co.co_consts:
                if hasattr(c, "co_code"):
                    yield from code_objects(c)

        loads = {}
        for name in LAYERS:
            src = self.mods[name][0]
            for co in code_objects(compile(src, name, "exec")):
                for ins in dis.get_instructions(co):
                    if ins.opname in ("LOAD_GLOBAL", "LOAD_NAME"):
                        loads.setdefault(ins.argval, set()).add(name)
        patched = ("_protected_files_under", "_find_hits_aiops", "_fnmatch", "_git_bounded", "tokenize",
                   "FORMAT_TRAILER_RE", "_fold_newline_run", "_rel", "_find_hits_protected", "_strip_prefix",
                   "_dir_rel", "_expand")  # fmt: skip
        for n in patched:
            self.assertEqual(set(guard_lookups(n)), loads[n], n)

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
