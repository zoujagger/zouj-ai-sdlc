"""Standalone package resource and installation contracts for intent 0032."""

import unittest
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from helpers import ROOT  # noqa: F401; adds the source package to sys.path for repository-level tests


class PackageResources(unittest.TestCase):
    def test_runtime_assets_use_package_traversables(self):
        from sdlc_engine import asset_resources

        names = (
            "schemas/spec.json",
            "templates/artifacts/spec.md",
            "defaults/secret-paths",
            "defaults/rules",
            "templates/scaffold/CLAUDE.md",
            "skills/using-zouj-ai-sdlc/SKILL.md",
            "hooks/engine.sh",
            ".claude-plugin/plugin.json",
            "bin/sdlc",
        )
        for name in names:
            with self.subTest(asset=name):
                self.assertEqual(asset_resources.read_bytes(name), (ROOT / name).read_bytes())
        self.assertIn('"kind": "spec"', asset_resources.read_text("schemas/spec.json"))
        self.assertIn("# Spec:", asset_resources.read_text("templates/artifacts/spec.md"))
        self.assertIn("*.pem", asset_resources.read_text("defaults/secret-paths"))
        self.assertIn("##", asset_resources.read_text("skills/using-zouj-ai-sdlc/SKILL.md"))

    def test_required_package_asset_missing_fails_closed(self):
        from sdlc_engine import asset_resources

        with self.assertRaises(FileNotFoundError):
            asset_resources.read_text("defaults/required-list-that-does-not-exist")

    def test_cli_and_machine_resources_do_not_require_source_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "sdlc_engine"
            shutil.copytree(ROOT / "lib" / "sdlc_engine", package)
            code = (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from sdlc_engine import machine, cli, rules; "
                "assert machine.SCHEMAS['spec']['kind'] == 'spec'; "
                "assert '# Spec:' in cli._render('spec', '0001', 'Test'); "
                "assert 'G-FAIL-05' in rules.load()"
            )
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
