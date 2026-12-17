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

    def test_cli_uses_cwd_git_toplevel(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            source = temp / "source"
            worktree = temp / "worktree"
            decoy = temp / "decoy"
            source.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main", str(source)], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.email", "test@example.com"], check=True)
            (source / "README.md").write_text("x\n")
            subprocess.run(["git", "-C", str(source), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(source), "commit", "-qm", "init"], check=True)
            subprocess.run(
                ["git", "-C", str(source), "worktree", "add", "-q", "-b", "worktree-test", str(worktree)],
                check=True,
            )
            nested = worktree / "nested" / "working"
            nested.mkdir(parents=True)
            decoy.mkdir()
            subprocess.run(["git", "init", "-q", str(decoy)], check=True)
            code = (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from sdlc_engine.machine import project_root; print(project_root())"
            )
            env = dict(__import__("os").environ, CLAUDE_PROJECT_DIR=str(decoy))
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, str(ROOT / "lib")],
                cwd=nested,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), worktree)

            non_git = temp / "not-a-repository"
            non_git.mkdir()
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, str(ROOT / "lib")],
                cwd=non_git,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), non_git)

    def test_claude_hook_keeps_session_project(self):
        from unittest.mock import patch

        from sdlc_engine import cli, cli_hooks

        event_root = Path("/event-repository")
        with patch.dict("os.environ", {"CLAUDE_PROJECT_DIR": "/session-repository"}), patch.object(
            cli, "project_root", return_value=event_root
        ) as project_root, patch.object(cli, "initialized", return_value=False), patch.object(cli, "out") as output:
            self.assertEqual(cli_hooks.hook_session_start({"cwd": "/event-repository/nested"}), 0)
        project_root.assert_called_once_with("/event-repository/nested")
        self.assertIn("not initialized", output.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
