"""0051: the root plugin tree and its one source, `lib/sdlc_engine/resources/` (ADR 0010, F1)."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "lib" / "sdlc_engine" / "resources"
sys.path.insert(0, str(ROOT / "lib"))

TREE = (".claude-plugin", "hooks", "bin", "skills", "agents", "templates")
EXEMPT = {".claude-plugin/marketplace.json", ".claude-plugin/icon.png"}  # hand-edited until 1.0 (spec R-3)


def tracked(root=ROOT):
    """The tracked files of the root plugin tree, as POSIX paths relative to root."""
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", *TREE], capture_output=True, check=True)
    return sorted(p for p in out.stdout.decode().split("\0") if p)


def rendered():
    """{path: bytes} the canonical sources under resources/ render for Claude Code (skills/<portable>, agents/*)."""
    from sdlc_engine import canonical

    return canonical.generated(RESOURCES, canonical.load_mapping(RESOURCES))


def mode(path):
    return 0o755 if os.stat(path).st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) else 0o644


class Inventory(unittest.TestCase):
    """S5 (AC-1, open question 1): every root plugin file has exactly one source under resources/."""

    def test_every_root_file_has_one_source(self):
        files = tracked()  # git ls-files; outside a checkout this errors, never skips (test_core.Hygiene)
        gen = rendered()
        problems = []
        for rel in files:
            if rel in EXEMPT:
                continue
            data = (ROOT / rel).read_bytes()
            copy = RESOURCES / rel
            sources = []
            if copy.is_file() and not copy.is_symlink() and copy.read_bytes() == data:
                sources.append("resources")
                if mode(copy) != mode(ROOT / rel):
                    problems.append(f"{rel}: mode {mode(ROOT / rel):o}, its resources/ copy {mode(copy):o}")
            if gen.get(rel) == data:
                sources.append("canonical")
            if len(sources) != 1:
                problems.append(f"{rel}: {len(sources)} sources ({', '.join(sources) or 'none'})")
        self.assertEqual(problems, [])

    def test_agent_schema_packaged(self):
        from sdlc_engine import canonical

        packaged = RESOURCES / "schemas" / "agent.json"
        self.assertTrue(packaged.is_file(), f"{packaged} is missing")
        self.assertEqual(canonical.SCHEMA, packaged)
        self.assertIsInstance(json.loads(packaged.read_text()), dict)
        self.assertIsNotNone(canonical.agent_schema())


SCRIPT = ROOT / "scripts" / "plugin-tree.py"
COPIED = ("lib", "pyproject.toml", *TREE)
SYMLINK_STRAY = "stray (a symlink; generated files are regular files)"
NO_SOURCE = "stray (no source in lib/sdlc_engine/resources/)"
BYTECODE = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", "*.pyd")


def copy_checkout(dest):
    """A temp copy of what the generator reads and writes: lib/, pyproject.toml and the root plugin tree."""
    for name in COPIED:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, dest / name, symlinks=True, ignore=BYTECODE)
        else:
            shutil.copy2(src, dest / name)


def snapshot(root):
    """{relative path: (bytes or link target, mode)} of every file and link under root, in sorted order."""
    out = {}
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        for name in sorted(dirs + files):
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if p.is_symlink():
                out[rel] = ("link", os.readlink(p))
            elif p.is_file():
                out[rel] = (p.read_bytes(), mode(p))
    return out


def load_script():
    spec = importlib.util.spec_from_file_location("plugin_tree", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ScriptCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = self.tmp / "repo"
        self.root.mkdir()
        copy_checkout(self.root)
        self.res = self.root / "lib" / "sdlc_engine" / "resources"

    def run_script(self, *args, root=None):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args, "--root", str(root or self.root)],
                              capture_output=True, text=True, timeout=120)

    def assertNamed(self, r, rel, what):
        self.assertIn(f"{rel}: {what}. Procedure: ", r.stderr)


class Script(ScriptCase):
    """S6 (AC-1, AC-2): scripts/plugin-tree.py --write|--check [--root DIR] on a temp copy of the checkout."""

    def test_check_in_sync(self):
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        n = len([p for p in tracked() if p not in EXEMPT])
        self.assertEqual(r.stdout.strip(), f"plugin-tree: {n} generated files in sync")
        self.assertEqual(r.stderr, "")

    def test_hand_edit_named(self):
        edits = {
            "skills/plan/SKILL.md": "canonical/skills/plan/SKILL.md",
            "hooks/guard-read.sh": "hooks/guard-read.sh",
            "templates/scaffold/CLAUDE.md": "templates/scaffold/CLAUDE.md",
        }
        original = snapshot(self.root)
        for rel in edits:
            p = self.root / rel
            p.write_bytes(p.read_bytes() + b"\nhand edit\n")
        before = snapshot(self.root)
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for rel, src in edits.items():
            with self.subTest(rel):
                self.assertNamed(r, rel, f"differs from lib/sdlc_engine/resources/{src}")
                self.assertIn(f"{rel}: differs from lib/sdlc_engine/resources/{src}. Procedure: edit "
                              f"lib/sdlc_engine/resources/{src}, then run `make plugin`.", r.stderr)
        self.assertEqual(len(r.stderr.splitlines()), len(edits), r.stderr)
        self.assertEqual(snapshot(self.root), before, "--check writes nothing")
        w = self.run_script("--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertEqual(w.stdout.strip().splitlines()[-1], "plugin-tree: wrote " + ", ".join(sorted(edits)))
        self.assertEqual(snapshot(self.root), original)
        again = self.run_script("--write")
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertEqual(again.stdout.strip().splitlines()[-1], "plugin-tree: nothing to write")

    def test_source_change_propagates(self):
        rules = self.res / "defaults" / "rules.md"
        rules.write_bytes(rules.read_bytes() + b"\nchanged\n")
        before = snapshot(self.root)
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        w = self.run_script("--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertEqual(snapshot(self.root), before, "resources/defaults/ has no generated file")
        hook = self.res / "hooks" / "engine.sh"
        hook.write_bytes(hook.read_bytes() + b"# a source change\n")
        skill = self.res / "canonical" / "skills" / "plan" / "SKILL.md"
        skill.write_bytes(skill.read_bytes() + b"\nA source change.\n")
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNamed(r, "hooks/engine.sh", "differs from lib/sdlc_engine/resources/hooks/engine.sh")
        self.assertNamed(r, "skills/plan/SKILL.md",
                         "differs from lib/sdlc_engine/resources/canonical/skills/plan/SKILL.md")
        w = self.run_script("--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertIn("plugin-tree: wrote hooks/engine.sh, skills/plan/SKILL.md", w.stdout)
        self.assertEqual((self.root / "hooks" / "engine.sh").read_bytes(), hook.read_bytes())
        self.assertTrue((self.root / "skills" / "plan" / "SKILL.md").read_text().endswith("A source change.\n"))
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_missing_and_mode(self):
        (self.root / "agents" / "verifier.md").unlink()
        hook = self.root / "hooks" / "engine.sh"
        os.chmod(hook, 0o644)
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertNamed(r, "agents/verifier.md", "missing")
        self.assertNamed(r, "hooks/engine.sh", "mode is 644, its source's is 755")
        self.assertFalse((self.root / "agents" / "verifier.md").exists(), "--check writes nothing")
        w = self.run_script("--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertEqual(mode(hook), 0o755)
        self.assertTrue((self.root / "agents" / "verifier.md").is_file())
        self.assertEqual(self.run_script("--check").returncode, 0)

    def test_strays_never_deleted(self):
        target = self.tmp / "elsewhere.md"
        target.write_text("outside\n")
        strays = {
            "templates/bindings/codex-hook.sh": NO_SOURCE,
            "skills/rogue/SKILL.md": NO_SOURCE,
            "skills/setup/notes.md": NO_SOURCE,
            ".claude-plugin/extra.json": NO_SOURCE,
            "agents/linked.md": SYMLINK_STRAY,
        }
        for rel in strays:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if rel == "agents/linked.md":
                p.symlink_to(target)
            else:
                p.write_text("stray\n")
        hand = {rel: (self.root / rel).read_bytes() for rel in EXEMPT}
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                for rel, what in strays.items():
                    self.assertIn(f"{rel}: {what}", r.stderr)
                    self.assertTrue(os.path.lexists(self.root / rel), f"{rel} kept")
                for rel in EXEMPT:
                    self.assertNotIn(rel, r.stdout + r.stderr)
                    self.assertEqual((self.root / rel).read_bytes(), hand[rel])
                if flag == "--write":
                    self.assertIn("not deleted. Procedure: move it into lib/sdlc_engine/resources/ or remove it by "
                                  "hand.", r.stderr)
                    self.assertEqual(r.stdout.strip().splitlines()[-1], "plugin-tree: nothing to write")
        self.assertEqual(target.read_text(), "outside\n")

    def test_no_write_through_symlink(self):
        outside = self.tmp / "outside"
        outside.mkdir()
        shutil.rmtree(self.root / "hooks")
        (self.root / "hooks").symlink_to(outside, target_is_directory=True)
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn(f"hooks: {SYMLINK_STRAY}", r.stderr)
                self.assertEqual(list(outside.iterdir()), [], "nothing written outside the root")
                self.assertTrue((self.root / "hooks").is_symlink())

    def test_deterministic(self):
        mod = load_script()
        trees, outputs = [], []
        orig_scandir, orig_iterdir = os.scandir, Path.iterdir

        class Reversed:
            def __init__(self, it):
                with it as entries:
                    self.entries = list(entries)[::-1]

            def __enter__(self):
                return iter(self.entries)

            def __exit__(self, *exc):
                return False

            def __iter__(self):
                return iter(self.entries)

            def close(self):
                pass

        for reverse in (False, True):
            root = self.tmp / f"fresh-{reverse}"
            root.mkdir()
            copy_checkout(root)
            shutil.rmtree(root / "agents")
            shutil.rmtree(root / "skills" / "plan")
            shutil.rmtree(root / "templates" / "scaffold")
            out, err = io.StringIO(), io.StringIO()
            patches = []
            if reverse:
                patches = [mock.patch("os.scandir", lambda *a, **k: Reversed(orig_scandir(*a, **k))),
                           mock.patch.object(Path, "iterdir", lambda self: iter(list(orig_iterdir(self))[::-1]))]
            with contextlib.ExitStack() as stack:
                for p in patches:
                    stack.enter_context(p)
                stack.enter_context(contextlib.redirect_stdout(out))
                stack.enter_context(contextlib.redirect_stderr(err))
                code = mod.main(["--write", "--root", str(root)])
            self.assertEqual(code, 0, out.getvalue() + err.getvalue())
            trees.append(snapshot(root))
            outputs.append(out.getvalue().replace(str(root), "ROOT") + err.getvalue().replace(str(root), "ROOT"))
        self.assertEqual(trees[0], trees[1])
        self.assertEqual(outputs[0], outputs[1])
        self.assertEqual(trees[0], snapshot(self.root), "the written tree equals the committed one")

    def test_ignores_bytecode(self):
        cache = self.res / "templates" / "scaffold" / "scripts" / "__pycache__"
        cache.mkdir()
        (cache / "x.cpython-312.pyc").write_bytes(b"\0bytecode")
        (self.res / "hooks" / "stray.pyc").write_bytes(b"\0bytecode")
        root_cache = self.root / "templates" / "scaffold" / "scripts" / "__pycache__"
        root_cache.mkdir()
        (root_cache / "y.cpython-312.pyc").write_bytes(b"\0bytecode")
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("pyc", r.stdout + r.stderr)
                self.assertNotIn("__pycache__", r.stdout + r.stderr)
        self.assertFalse((root_cache / "x.cpython-312.pyc").exists())
        self.assertFalse((self.root / "hooks" / "stray.pyc").exists())
        self.assertTrue((root_cache / "y.cpython-312.pyc").exists(), "never deleted")

    def test_source_symlink_is_a_problem(self):
        link = self.res / "hooks" / "linked.sh"
        link.symlink_to(self.res / "hooks" / "guard-read.sh")
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                before = snapshot(self.root)
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("lib/sdlc_engine/resources/hooks/linked.sh: a symlink in a source directory", r.stderr)
                self.assertFalse(os.path.lexists(self.root / "hooks" / "linked.sh"))
                self.assertEqual(snapshot(self.root), before)

    def test_usage_error(self):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT)], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--check", "--write"], capture_output=True, text=True,
                           timeout=60)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)


class Checkout(unittest.TestCase):
    """S6 (AC-2, spec contract 5): the drift check `make check` runs, on this checkout."""

    def test_committed_tree_in_sync(self):
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--check"], capture_output=True, text=True,
                           timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"^plugin-tree: \d+ generated files in sync\n$")

    def test_make_target(self):
        text = (ROOT / "Makefile").read_text()
        self.assertRegex(text, r"(?m)^plugin: ## .+\n\t@\$\(PY\) scripts/plugin-tree\.py --write$")
        self.assertRegex(text, r"(?m)^canonical: plugin ## .+")
        self.assertRegex(text, r"(?m)^\.PHONY:.* plugin( |$)")


if __name__ == "__main__":
    unittest.main()
