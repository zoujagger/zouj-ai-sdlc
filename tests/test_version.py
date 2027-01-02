"""0051 S1 (AC-3): one version reader. The engine's version comes from `pyproject.toml` (a checkout, the plugin route)
or from the installed distribution that owns the running engine (spec flag 2), never from `plugin.json`."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

PYPROJECT = '[build-system]\nrequires = ["setuptools"]\n\n[project]\nname = "zouj-ai-sdlc"\nversion = "{v}"\n'
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def env(**extra):
    """The environment of a child run: no plugin root and no audit log unless the test sets them."""
    base = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PLUGIN_ROOT", "PYTHONPATH", "ZOUJ_SDLC_LIB")}
    base.update(SDLC_AUDIT_LOG="off", **extra)
    return base


class Reader(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.path = self.dir / "pyproject.toml"

    def read(self, text, name=None):
        from sdlc_engine import version

        self.path.write_text(text)
        return version.read_pyproject(self.path, name=name)

    def test_project_table_only(self):
        from sdlc_engine import version

        cases = (
            ('[project]\nname = "zouj-ai-sdlc"\nversion = "1.2.3"\n', "1.2.3"),
            ('[project]\nname = "zouj-ai-sdlc"\nversion = "1.2.4"  # bumped\n', "1.2.4"),
            ("[project]\nname = 'zouj-ai-sdlc'\nversion = '1.2.5'\n", "1.2.5"),
            ('[tool.x]\nversion = "0.0.0"\n\n[project]\nname = "zouj-ai-sdlc"\nversion = "1.2.6"\n', "1.2.6"),
            ('[project]\nname = "zouj-ai-sdlc"\nversion = "1.2.7"\n\n[tool.x]\nversion = "0.0.0"\n', "1.2.7"),
            ('# version = "9.9.9"\n[project]\n# version = "9.9.8"\nname = "zouj-ai-sdlc"\nversion = "1.2.8"\n', "1.2.8"),
        )
        for blocked in (False, True):
            patch = mock.patch.dict(sys.modules, {"tomllib": None}) if blocked else mock.patch.dict(sys.modules, {})
            with patch:
                for text, wanted in cases:
                    with self.subTest(tomllib_blocked=blocked, wanted=wanted):
                        self.assertEqual(self.read(text), wanted)
                        self.assertEqual(self.read(text, name="zouj-ai-sdlc"), wanted)
                with self.subTest(tomllib_blocked=blocked, case="name only checked when given"):
                    self.assertEqual(self.read('[project]\nname = "x"\nversion = "4.5.6"\n'), "4.5.6")
                    with self.assertRaises(version.VersionError):
                        self.read('[project]\nname = "x"\nversion = "4.5.6"\n', name="zouj-ai-sdlc")
                with self.subTest(tomllib_blocked=blocked, case="only another table's version"):
                    with self.assertRaises(version.VersionError):
                        self.read('[tool.x]\nversion = "1.0.0"\n')

    def test_refusals(self):
        from sdlc_engine import version

        with self.subTest("missing"), self.assertRaises(version.VersionError):
            version.read_pyproject(self.dir / "absent.toml")
        with self.subTest("a directory"), self.assertRaises(version.VersionError):
            version.read_pyproject(self.dir)
        real = self.dir / "real.toml"
        real.write_text(PYPROJECT.format(v="1.2.3"))
        link = self.dir / "link.toml"
        link.symlink_to(real)
        with self.subTest("a symlink"), self.assertRaises(version.VersionError):
            version.read_pyproject(link)
        big = PYPROJECT.format(v="1.2.3") + "#" * (version.MAX_PYPROJECT + 1) + "\n"
        with self.subTest("over 64 KiB"), self.assertRaises(version.VersionError):
            self.read(big)
        with self.subTest("another name"), self.assertRaises(version.VersionError):
            self.read('[project]\nname = "other"\nversion = "1.2.3"\n', name=version.NAME)
        for blocked in (False, True):
            patch = mock.patch.dict(sys.modules, {"tomllib": None}) if blocked else mock.patch.dict(sys.modules, {})
            with patch:
                for bad in ("1.0\\nX", "$(x)", "1" * 65, "", "v1.0"):
                    with self.subTest(tomllib_blocked=blocked, bad=bad), self.assertRaises(version.VersionError):
                        self.read(f'[project]\nname = "zouj-ai-sdlc"\nversion = "{bad}"\n')
        self.assertTrue(issubclass(version.VersionError, ValueError))


class Routes(unittest.TestCase):
    """The version on each route, run in a child process from a temporary copy."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def checkout(self, pyproject="9.8.6"):
        copy = self.tmp / "checkout"
        shutil.copytree(ROOT / "lib", copy / "lib", ignore=IGNORE)
        (copy / "bin").mkdir()
        shutil.copy2(ROOT / "bin" / "sdlc", copy / "bin" / "sdlc")
        if pyproject is not None:
            (copy / "pyproject.toml").write_text(PYPROJECT.format(v=pyproject))
        (copy / ".claude-plugin").mkdir()
        (copy / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "zouj-ai-sdlc", "version": "0.0.1"}))
        return copy

    def dist_info(self, site, version="9.8.7"):
        info = site / f"zouj_ai_sdlc-{version}.dist-info"
        info.mkdir(parents=True)
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: zouj-ai-sdlc\nVersion: {version}\n")
        (info / "RECORD").write_text(f"sdlc_engine/__init__.py,,\n{info.name}/METADATA,,\n{info.name}/RECORD,,\n")
        return info

    def run_version(self, argv, **extra):
        return subprocess.run(argv, capture_output=True, text=True, timeout=60, cwd=self.tmp, env=env(**extra))

    def test_checkout(self):
        copy = self.checkout()
        r = self.run_version([str(copy / "bin" / "sdlc"), "--version"])
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "zouj-ai-sdlc 9.8.6\n", ""))

    def test_plugin_route(self):
        copy = self.checkout()
        r = self.run_version([str(copy / "bin" / "sdlc"), "--version"], CLAUDE_PLUGIN_ROOT=str(copy))
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "zouj-ai-sdlc 9.8.6\n", ""))

    def test_installed_distribution(self):
        site = self.tmp / "site"
        shutil.copytree(ROOT / "lib" / "sdlc_engine", site / "sdlc_engine", ignore=IGNORE)
        self.dist_info(site)
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.cli import main; "
                "sys.exit(main(['--version']))")
        r = self.run_version([sys.executable, "-I", "-c", code, str(site)])
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "zouj-ai-sdlc 9.8.7\n", ""))

    def test_foreign_distribution_ignored(self):
        copy = self.checkout()
        site = self.tmp / "site"
        self.dist_info(site)  # claims sdlc_engine/__init__.py under site/, but the engine runs from the copy's lib/
        code = ("import sys; sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[2]); "
                "from sdlc_engine.cli import main; sys.exit(main(['--version']))")
        r = self.run_version([sys.executable, "-I", "-c", code, str(site), str(copy / "lib")])
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "zouj-ai-sdlc 9.8.6\n", ""))

    def test_unreadable_is_one_line(self):
        copy = self.checkout(pyproject=None)
        r = self.run_version([str(copy / "bin" / "sdlc"), "--version"])
        self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)
        self.assertTrue(r.stderr.startswith("sdlc: cannot read the engine version (VersionError: "), r.stderr)
        self.assertEqual(len(r.stderr.splitlines()), 1, r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class Constant(unittest.TestCase):
    """0059 S1 (R-1): `sdlc_engine._version.VERSION`, generated from pyproject.toml, is what hooks compare."""

    def test_equals_the_engine_version(self):
        from sdlc_engine import _version, cli, engine_roots

        self.assertEqual(_version.VERSION, cli.plugin_version())
        self.assertRegex(_version.VERSION, rf"\A{engine_roots.VERSION}\Z")

    def test_is_a_bare_constant(self):
        import ast

        tree = ast.parse((ROOT / "lib" / "sdlc_engine" / "_version.py").read_text())
        self.assertEqual([type(n).__name__ for n in tree.body], ["Expr", "Assign"])
        self.assertIsInstance(tree.body[1].value, ast.Constant)


class Imports(unittest.TestCase):
    def test_hooks_never_import_metadata(self):
        """The hook modules stay cold-start cheap: the version reader is imported lazily, only by `plugin_version`."""
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]); "
            "import sdlc_engine.adapters.claude_code, sdlc_engine.cli, sdlc_engine.guards; "
            "print(sorted(m for m in ('importlib.metadata', 'sdlc_engine.version') if m in sys.modules))"
        )
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib")], capture_output=True, text=True,
                           timeout=60, env=env())
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "[]\n", ""))


if __name__ == "__main__":
    unittest.main()
