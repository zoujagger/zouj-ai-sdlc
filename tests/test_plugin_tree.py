"""0051: the root plugin tree and its one source, `lib/sdlc_engine/resources/` (ADR 0010, F1)."""

import contextlib
import importlib.util
import io
import json
import os
import re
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
        n = len([p for p in tracked() if p not in EXEMPT]) + 2  # + resources/.claude-plugin/plugin.json (S7), _version.py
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
            # S8: the forms test_canonical's Round3Script and Residual0036Script checked through scripts/canonical.py
            "skills/intent/notes.md": NO_SOURCE,
            "skills/stray.txt": NO_SOURCE,
            "agents/rogue.md": NO_SOURCE,
            "skills/intent/extra.md": SYMLINK_STRAY,
            "skills/linked-dir": SYMLINK_STRAY,
        }
        links = {"agents/linked.md": target, "skills/intent/extra.md": target, "skills/linked-dir": self.tmp}
        for rel in strays:
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if rel in links:
                p.symlink_to(links[rel])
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

    def test_invalid_source_refused(self):
        """S8: test_canonical's old --check/--write case of a source that fails validation, now the generator's."""
        src = self.res / "canonical" / "skills" / "plan" / "SKILL.md"
        src.write_text(src.read_text() + "$ARGUMENTS\n")
        before = snapshot(self.root)
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("forbidden harness token", r.stderr)
                self.assertNotIn("Traceback", r.stderr)
                self.assertEqual(snapshot(self.root), before)


PLUGIN_JSON = ".claude-plugin/plugin.json"
RES_PLUGIN_JSON = "lib/sdlc_engine/resources/.claude-plugin/plugin.json"
CONSTANT = "lib/sdlc_engine/_version.py"  # 0059 S1
CONSTANT_PROCEDURE = "Procedure: set the version in pyproject.toml, then run `make plugin`."
MARKETPLACE = ".claude-plugin/marketplace.json"
VERSION_PROCEDURE = ("Procedure: edit lib/sdlc_engine/resources/.claude-plugin/plugin.json (the version: "
                     "pyproject.toml), then run `make plugin`.")


def checkout_version():
    from sdlc_engine import version

    return version.read_pyproject(ROOT / "pyproject.toml", name="zouj-ai-sdlc")


class Version(ScriptCase):
    """S7 (AC-2, AC-3): both plugin.json versions are generated from pyproject.toml; marketplace.json is checked."""

    def set_pyproject_version(self, new):
        p = self.root / "pyproject.toml"
        old = checkout_version()
        text = p.read_text()
        line = f'version = "{old}"'
        self.assertEqual(text.count(line), 1, "one [project] version line")
        p.write_text(text.replace(line, f'version = "{new}"'))

    def test_version_drift(self):
        old = checkout_version()
        new = "9.8.5"
        self.set_pyproject_version(new)
        before = {rel: (self.root / rel).read_bytes() for rel in (PLUGIN_JSON, RES_PLUGIN_JSON)}
        r = self.run_script("--check")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for rel in (PLUGIN_JSON, RES_PLUGIN_JSON):
            with self.subTest(rel):
                self.assertIn(f"{rel}: version says {old}, pyproject.toml says {new}. {VERSION_PROCEDURE}", r.stderr)
        self.assertIn(f"{CONSTANT}: version says {old}, pyproject.toml says {new}. {CONSTANT_PROCEDURE}", r.stderr)
        self.assertEqual(len(r.stderr.splitlines()), 3, r.stderr)
        self.assertEqual({rel: (self.root / rel).read_bytes() for rel in before}, before, "--check writes nothing")
        w = self.run_script("--write")
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertEqual(w.stdout.strip().splitlines()[-1],
                         f"plugin-tree: wrote {PLUGIN_JSON}, {CONSTANT}, {RES_PLUGIN_JSON}")
        self.assertIn(f'\nVERSION = "{new}"\n', (self.root / CONSTANT).read_text())
        for rel, data in before.items():
            with self.subTest(rel):
                old_value, new_value = f'"version": "{old}"'.encode(), f'"version": "{new}"'.encode()
                self.assertEqual(data.count(old_value), 1)
                self.assertEqual((self.root / rel).read_bytes(), data.replace(old_value, new_value),
                                 "only the version bytes change")
        self.assertEqual(self.run_script("--check").returncode, 0)
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
        v = subprocess.run([sys.executable, "-I", str(self.root / "bin" / "sdlc"), "--version"], capture_output=True,
                           text=True, timeout=60, env=env)
        self.assertEqual((v.returncode, v.stdout.strip()), (0, f"zouj-ai-sdlc {new}"), v.stderr)
        rel = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "release.py"), "--root", str(self.root),
                              "check-version", f"v{new}"], capture_output=True, text=True, timeout=60)
        self.assertEqual(rel.returncode, 0, rel.stdout + rel.stderr)

    def test_constant_missing_or_edited(self):
        """0059 S1 (R-1): the constant that hooks compare is generated, so no edit of it passes the check."""
        path = self.root / CONSTANT
        good = path.read_bytes()
        differs = "differs from what pyproject.toml's version generates"
        for data, what in ((None, "missing"), (good + b"import os\n", differs), (b"", differs), (b"\xff", differs)):
            with self.subTest(data=data):
                if data is None:
                    path.unlink()
                else:
                    path.write_bytes(data)
                r = self.run_script("--check")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertEqual(r.stderr.strip(), f"{CONSTANT}: {what}. {CONSTANT_PROCEDURE}")
                self.assertEqual(self.run_script("--write").returncode, 0)
                self.assertEqual(path.read_bytes(), good)

    def test_marketplace_version(self):
        market = self.root / MARKETPLACE
        original = market.read_bytes()
        want = checkout_version()
        line = (f"{MARKETPLACE}: the zouj-ai-sdlc entry says version 0.0.1, pyproject.toml says {want}. Procedure: "
                f"remove the field, or set it to {want} by hand (marketplace.json is hand-edited until 1.0).")
        meta_line = (f"{MARKETPLACE}: metadata says version 0.0.1, pyproject.toml says {want}. Procedure: "
                     f"remove the field, or set it to {want} by hand (marketplace.json is hand-edited until 1.0).")
        for where, expected in (("entry", line), ("metadata", meta_line)):
            data = json.loads(original)
            if where == "entry":
                data["plugins"][0]["version"] = "0.0.1"
            else:
                data["metadata"]["version"] = "0.0.1"
            edited = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()
            market.write_bytes(edited)
            for flag in ("--check", "--write"):
                with self.subTest(where=where, flag=flag):
                    r = self.run_script(flag)
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertIn(expected, r.stderr)
                    self.assertEqual(len(r.stderr.splitlines()), 1, r.stderr)
                    self.assertEqual(market.read_bytes(), edited, "marketplace.json is never written")
            data = json.loads(original)
            (data["plugins"][0] if where == "entry" else data["metadata"])["version"] = want
            market.write_bytes((json.dumps(data, indent=2) + "\n").encode())
            with self.subTest(where=where, version="equal"):
                self.assertEqual(self.run_script("--check").returncode, 0)
        market.write_bytes(original)
        self.assertEqual(self.run_script("--check").returncode, 0, "no version field passes")

    def test_invalid_version_refused(self):
        self.set_pyproject_version("1.0 $(x)")
        for flag in ("--check", "--write"):
            with self.subTest(flag):
                before = snapshot(self.root)
                r = self.run_script(flag)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("pyproject.toml: [project] version '1.0 $(x)' is not a version. Procedure: ", r.stderr)
                self.assertEqual(snapshot(self.root), before, "nothing written")

    def test_manifest_without_one_version_refused(self):
        src = self.res / ".claude-plugin" / "plugin.json"
        text = src.read_text()
        cases = {
            "no version key": text.replace(f'  "version": "{checkout_version()}",\n', ""),
            "two version keys": text.replace('"name": "zouj-ai-sdlc",', '"name": "zouj-ai-sdlc",\n  "version": "1",'),
            "not a string": text.replace(f'"version": "{checkout_version()}"', '"version": 1'),
            "not JSON": text + "}",
        }
        for what, bad in cases.items():
            with self.subTest(what):
                self.assertNotEqual(bad, text)
                src.write_text(bad)
                for flag in ("--check", "--write"):
                    before = snapshot(self.root)
                    r = self.run_script(flag)
                    self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                    self.assertIn(f"{RES_PLUGIN_JSON}: ", r.stderr)
                    self.assertIn("nothing written", r.stderr)
                    self.assertEqual(snapshot(self.root), before, "nothing written")
        src.write_text(text)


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


# S8 (AC-1, AC-5): the forms that read the checkout's root copies of the three directories S9 removes. A join under
# the package (`... / "resources" / "defaults"`) or under a fixture root (`dest`, `self.plugin`, a `Tree`) isn't one.
_DIRS = r"(?:defaults|schemas|canonical)"
ROOT_JOIN = re.compile(r"(?<![\w.])(?:ROOT|HERE)\s*/\s*[\"']" + _DIRS + r"[\"'/]")
SCRIPT_ROOT_JOIN = re.compile(r"(?<![\w.])root\s*/\s*[\"']" + _DIRS + r"[\"'/]")  # scripts: `root` is --root
_ELEMENT = r"[\"']" + _DIRS + r"(?:/[^\"']*)?[\"']"  # "canonical" or "defaults/protected-paths" in a sequence
NAME_IN_SEQUENCE = re.compile(r"[\"']\s*,\s*" + _ELEMENT + "|" + _ELEMENT + r"\s*,\s*[\"']")
ROOT_ANY_JOIN = re.compile(r"(?<![\w.])(?:ROOT|HERE)\s*/\s*\w")
TEXT_HELPER = re.compile(r"\.text\(\s*[\"']" + _DIRS + r"/")  # test_cli's helper reads relative to ROOT
CANONICAL_ON_ROOT = re.compile(r"(?:\.(?:validate|load_mapping|load_skills|load_agents|generated)|\bproblems)"
                               r"\(\s*(?:ROOT|HERE)\b")
SCRIPT_CANONICAL_ON_ROOT = re.compile(r"\bcanonical\.\w+\(\s*root\b")
MAKE_WORD = re.compile(r"(?<![\w./$()-])" + _DIRS + r"/")

REMOVED_ROOT_DIRS = ("defaults", "schemas", "canonical")  # S9: gone from the root, kept under the package


def root_copy_readers(root=ROOT):
    """[`path:line: text`] for every line of the Makefile, scripts/*.py and tests/*.py that reads a root copy."""
    hits = []
    files = [root / "Makefile", *sorted((root / "scripts").glob("*.py")), *sorted((root / "tests").glob("*.py"))]
    for path in files:
        rel = path.relative_to(root).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        for n, line in enumerate(lines, 1):
            if rel == "Makefile":
                found = not line.lstrip().startswith("#") and MAKE_WORD.search(line)
            else:
                found = (ROOT_JOIN.search(line) or TEXT_HELPER.search(line) or CANONICAL_ON_ROOT.search(line)
                         or (NAME_IN_SEQUENCE.search(line)
                             and any(ROOT_ANY_JOIN.search(x) for x in lines[n - 1:n + 2])))
                if rel.startswith("scripts/"):
                    found = found or SCRIPT_ROOT_JOIN.search(line) or SCRIPT_CANONICAL_ON_ROOT.search(line)
            if found:
                hits.append(f"{rel}:{n}: {line.strip()}")
    return hits


class NoRootCopies(unittest.TestCase):
    """S8, S9 (AC-1): nothing reads the root `defaults/`, `schemas/` or `canonical/`, so S9 can remove them."""

    def test_nothing_reads_root_copies(self):
        hits = root_copy_readers()
        self.assertEqual(hits, [], "read lib/sdlc_engine/resources/<dir>/ instead:\n" + "\n".join(hits))

    def test_scan_sees_each_form(self):
        """The scan's own control: each form it refuses is found, and the package and fixture forms are not."""
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "scripts").mkdir()
            (t / "tests").mkdir()
            (t / "Makefile").write_text("x:\n\t@cat " + "schemas/*.json lib/sdlc_engine/resources/schemas/*.json\n")
            (t / "scripts" / "s.py").write_text("a = root / 'canonical'\nb = canonical.validate(root, m)\n"
                                                "c = res / 'canonical'\n")
            (t / "tests" / "t.py").write_text((  # @ stands for the root's name, so this file doesn't match itself
                "a = @ / 'defaults' / 'rules'\n"
                "b = self.te" "xt('defaults/rules.md')\n"
                "c = canonical.load_mapping(@)\n"
                "for d in ('bin', 'canonical'):\n    copy(@ / d)\n"
                "for d in ('bin', 'canonical'):\n    copy(PACKAGE / d)\n"
                "for rel in ('defaults/protected-paths', 'x'):\n    read(@ / rel)\n"
                "e = @ / 'lib' / 'sdlc_engine' / 'resources' / 'defaults'\n"
                "f = self.plugin / 'defaults'\n"
                "g = asset_resources.read_text('defaults/rules')\n").replace("@", "RO" "OT"))
            got = [h.split(": ", 1)[0] for h in root_copy_readers(t)]
        self.assertEqual(got, ["Makefile:2", "scripts/s.py:1", "scripts/s.py:2", "tests/t.py:1", "tests/t.py:2",
                               "tests/t.py:3", "tests/t.py:4", "tests/t.py:8"])

    def test_root_copies_removed(self):
        """S9: the root copies are gone; the package's `resources/` holds the one source of each."""
        left = [d for d in REMOVED_ROOT_DIRS if os.path.lexists(ROOT / d)]  # existence only: nothing is read
        self.assertEqual(left, [], "remove them: git rm -r " + " ".join(left))
        package = ROOT / "lib" / "sdlc_engine" / "resources"
        self.assertEqual([d for d in REMOVED_ROOT_DIRS if not (package / d).is_dir()], [])


class Ownership(unittest.TestCase):
    """S10 (AC-5, R-11): CODEOWNERS names only paths that exist, and the protection lists moved unchanged."""

    CODEOWNERS = ROOT / ".github" / "CODEOWNERS"
    LISTS = ("protected-paths", "toolchain-paths")

    def test_codeowners_paths_exist(self):
        # A line under .aiops/ or .github/ may name a path a repo adds later (.aiops/config/): that is protection
        # waiting for the file, so only the plugin tree and lib/ must exist, and no line names a removed root copy.
        missing = []
        lines = self.CODEOWNERS.read_text(encoding="utf-8").splitlines()
        for n, line in enumerate(lines, 1):
            words = line.split("#", 1)[0].split()
            if not words or words[0] == "*":
                continue
            rel = words[0].strip("/")
            top = rel.split("/", 1)[0]
            if top in REMOVED_ROOT_DIRS:
                missing.append(f".github/CODEOWNERS:{n}: {words[0]} was removed (0051 S9)")
            elif (top in TREE or top == "lib") and not (ROOT / rel).exists():
                missing.append(f".github/CODEOWNERS:{n}: {words[0]} doesn't exist")
        self.assertEqual(missing, [], "remove or repoint each line (the human's file)")
        owned = {line.split()[0] for line in lines if line.split()}
        self.assertTrue({"/lib/sdlc_engine/resources/", *(f"/{d}/" for d in TREE)} <= owned, owned)

    # sha256 of each list as it was before 0051 (main at a62f32d). R-11: the move remapped no entry. A later intent
    # that edits a list on purpose updates its hash here, in the same reviewed change: a tripwire, not a freeze.
    LIST_SHA256 = {
        "protected-paths": "a9362ba74196ccbed7cd37b3b57999ea543ce54f1b9e21c401c9e9170b73fac4",
        # 0052 S8: the engines record, uv, pyenv and pipx (ADR 0010 Contract 1); 0053 S10: Homebrew
        "toolchain-paths": "aa8b94a320c8192b24fac1cd29f6cd31fe782b08fb60539602d1de3bd77a0f31",
    }

    def test_protection_lists_unchanged(self):
        import hashlib

        for name in self.LISTS:
            rel = f"lib/sdlc_engine/resources/defaults/{name}"
            with self.subTest(name=name):
                got = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(got, self.LIST_SHA256[name],
                                 f"{rel} changed: if on purpose, update LIST_SHA256 in this test in the same change")


if __name__ == "__main__":
    unittest.main()
