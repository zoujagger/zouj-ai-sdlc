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


CHANGELOG = """# Changelog

Intro text.

## [Unreleased]

## [1.2.3] - 2026-12-22

The 1.2.3 summary.

### Added
- **A feature** with `code` and a [link](https://example.com/x).

## [1.2.2] - 2026-12-01

### Fixed
- An older fix.

[Unreleased]: https://github.com/o/r/compare/v1.2.3...HEAD
[1.2.3]: https://github.com/o/r/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/o/r/releases/tag/v1.2.2
"""


class Notes(Fixture):
    """0044 S2 (AC-3): the CHANGELOG section for a version becomes the GitHub Release notes; missing → exit 3."""

    def notes(self, version):
        out = self.root / "notes.md"
        return run("notes", version, "--out", str(out), root=self.root), out

    def test_section_body_is_written(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        done, out = self.notes("1.2.3")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(
            out.read_text(),
            "The 1.2.3 summary.\n\n### Added\n- **A feature** with `code` and a [link](https://example.com/x).\n",
        )

    def test_last_section_stops_before_links(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        done, out = self.notes("1.2.2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(out.read_text(), "### Fixed\n- An older fix.\n")

    def test_missing_or_empty_section_exits_3(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG + "\n## [0.0.1] - 2026-01-01\n\n")
        for version in ("9.9.9", "0.0.1", "1.2"):
            with self.subTest(version=version):
                done, out = self.notes(version)
                self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
                self.assertFalse(out.exists())
        # Unreleased is a heading with an empty body too
        done, out = self.notes("Unreleased")
        self.assertEqual(done.returncode, 3)

    def test_unreadable_changelog_exits_1(self):
        done, out = self.notes("1.2.3")
        self.assertEqual(done.returncode, 1)
        self.assertIn("CHANGELOG.md", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertFalse(out.exists())

    def test_real_changelog_has_the_current_release(self):
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        out = self.root / "real.md"
        done = run("notes", version, "--out", str(out))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = out.read_text()
        self.assertTrue(text.strip())
        self.assertNotIn("\n## [", text)
        self.assertNotIn("https://github.com/zoujagger/zouj-ai-sdlc/compare/", text)


class Pins(unittest.TestCase):
    """0044 S3 (AC-4): no tracked file outside the historical records pins the yanked build 1.5.1."""

    def test_no_tracked_file_pins_the_yanked_build(self):
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True)
        yanked = "build==" + "1.5.1"  # split so this file doesn't match itself
        offenders = []
        for rel in filter(None, listed.stdout.decode().split("\0")):
            if rel.startswith(".aiops/") or rel == "CHANGELOG.md":
                continue
            path = ROOT / rel
            if not path.is_file() or path.is_symlink():
                continue
            try:
                if yanked in path.read_text(encoding="utf-8"):
                    offenders.append(rel)
            except (UnicodeDecodeError, OSError):
                continue
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
