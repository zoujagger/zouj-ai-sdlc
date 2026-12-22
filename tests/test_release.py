"""0044: the release tooling (scripts/release.py) and the shape of .github/workflows/release.yml."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release.py"


def run(*args, root=None):
    command = [sys.executable, "-I", str(SCRIPT)]
    if root is not None:
        command += ["--root", str(root)]
    command += args
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def write_versions(self, pyproject="1.2.3", plugin="1.2.3", packaged="1.2.3"):
        (self.root / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools"]\n\n[project]\nname = "zouj-ai-sdlc"\n'
            f'version = "{pyproject}"\n\n[tool.other]\nversion = "0.0.0"\n'
        )
        for rel, version in ((".claude-plugin/plugin.json", plugin),
                             ("lib/sdlc_engine/resources/.claude-plugin/plugin.json", packaged)):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"name": "zouj-ai-sdlc", "version": version}))


class CheckVersion(Fixture):
    """0044 S1 (AC-1, AC-2): a plain vX.Y.Z tag equal to all three versions passes; anything else fails with its cause."""

    def test_matching_tag_passes(self):
        self.write_versions()
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout + done.stderr, "")

    def test_non_semver_tags_fail(self):
        self.write_versions()
        for tag in ("v1.2", "1.2.3", "v1.2.3-rc1", "v01.2.3", "v1.2.3.4", "v1.02.3", "vv1.2.3", "v1.2.3 "):
            with self.subTest(tag=tag):
                done = run("check-version", tag, root=self.root)
                self.assertEqual(done.returncode, 1)
                self.assertIn("is not vX.Y.Z", done.stdout + done.stderr)

    def test_each_mismatch_is_named(self):
        cases = {
            "pyproject.toml": {"pyproject": "1.2.4"},
            ".claude-plugin/plugin.json": {"plugin": "1.2.4"},
            "lib/sdlc_engine/resources/.claude-plugin/plugin.json": {"packaged": "1.2.4"},
        }
        for name, versions in cases.items():
            with self.subTest(name=name):
                self.write_versions(**versions)
                done = run("check-version", "v1.2.3", root=self.root)
                out = done.stdout + done.stderr
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"{name} says 1.2.4, tag says 1.2.3", out)
                self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_unreadable_file_fails_closed(self):
        self.write_versions()
        (self.root / "pyproject.toml").unlink()
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("pyproject.toml", done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)

        self.write_versions()
        (self.root / ".claude-plugin/plugin.json").write_text("{not json")
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn(".claude-plugin/plugin.json", done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_python39_fallback_reads_the_project_table(self):
        """Without tomllib (Python 3.9/3.10) the [project] table's version is read, not another table's."""
        import importlib.util
        from unittest import mock

        spec = importlib.util.spec_from_file_location("release_script", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.write_versions(pyproject="4.5.6")
        with mock.patch.dict(sys.modules, {"tomllib": None}):
            self.assertEqual(module.pyproject_version(self.root), "4.5.6")
            (self.root / "pyproject.toml").write_text('[tool.x]\nversion = "1.0.0"\n')
            with self.assertRaises(module.ReleaseError):
                module.pyproject_version(self.root)

    def test_real_repo_matches_its_own_version(self):
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        done = run("check-version", f"v{version}")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


if __name__ == "__main__":
    unittest.main()
