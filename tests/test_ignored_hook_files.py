"""0053 review round 2: the machine-local hook files are git-ignored, so a git command that removes ignored files would
take a harness's guards with it (M-B); and a copy into a toolchain's parent directory plants an engine there (S-2)."""

import subprocess
from pathlib import Path

from helpers import RepoCase

from sdlc_engine import guards, lifecycle

REMOVES = (
    "git stash -a", "git stash --all", "git stash --al", "git stash push -a", "git stash push -qa -m wip",
    "git stash save -a wip", "git stash -a -- .", "git clean -d -f -X", "git clean -X -f", "git clean --force -dX",
    "git clean --force -x", "git clean -xdf", "git clean -f -x .", "cd . && git stash -a", "git clean -f -x src .",
    "git clean -f -x -- ':!src'", "git stash push -a -- ':(exclude)src'",
)  # fmt: skip
KEEPS = (
    "git stash", "git stash -u", "git stash push -m all", "git stash push --keep-index", "git stash list",
    "git clean -d -f", "git clean -n -x", "git clean --dry-run -X", "git clean -ndX", "git clean -f -x build",
    "git stash -a -- src", "git clean -d -f -e x",
)  # fmt: skip


class IgnoredFiles(RepoCase):
    def setUp(self):
        super().setUp()
        self.to_execution()
        (self.root / "build").mkdir()
        (self.root / "src").mkdir(exist_ok=True)

    def bound(self, *paths):
        (self.root / ".gitignore").write_text(".aiops/state/\n")  # as `sdlc init` writes it
        lifecycle.ensure_ignored(self.root, "codex", "opencode")
        for path in paths:
            f = self.root / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x\n")

    def decide(self, cmd, cwd=None):
        return guards.check_bash({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd or self.root),
                                  "hook_event_name": "PreToolUse"}) or ""  # fmt: skip

    def test_refused_while_a_hook_file_is_ignored(self):
        self.bound(*lifecycle.LOCAL_PATHS)
        for cmd in REMOVES:
            with self.subTest(cmd=cmd):
                got = self.decide(cmd)
                self.assertIn("[G-FILE-05]", got)
                self.assertIn(".codex/hooks.json", got)
                self.assertIn("Procedure: ", got)
        for cmd in KEEPS:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), "")

        for cmd in ("git clean -f -x -- :/", "git clean -f -x '*.json'"):  # words the guard can't expand: 0026 S28's
            with self.subTest(cmd=cmd):
                self.assertIn("[G-ART-08]", self.decide(cmd))

    def test_the_list_is_the_ledgers(self):
        self.assertEqual(guards.IGNORED_HOOK_FILES, (*lifecycle.LOCAL_PATHS, lifecycle.LOCAL_LEDGER))

    def test_each_file_alone(self):
        for path in (*lifecycle.LOCAL_PATHS, lifecycle.LOCAL_LEDGER):
            with self.subTest(path=path):
                self.bound(path)
                self.assertIn(path, self.decide("git stash -a"))
                (self.root / path).unlink()

    def test_nothing_to_lose(self):
        for cmd in REMOVES:  # no harness bound here
            with self.subTest(cmd=cmd):
                self.assertNotIn("[G-FILE-05]", self.decide(cmd))
        other = Path(self.temp_home) / "other"  # another repository's files aren't this one's
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        self.bound(*lifecycle.LOCAL_PATHS)
        self.assertNotIn("[G-FILE-05]", self.decide(f"git -C {other} stash -a"))


class ToolchainParents(RepoCase):
    def test_copies_into_a_parent(self):
        self.to_execution()
        for cmd in ("cp -r out/versions ~/.pyenv/", "cp -r out/uv ~/.local/share/", "mv out/uv ~/.local/share",
                    "cp -r out/share ~/.local/", "rsync -a out/pipx ~/.local/share/"):  # fmt: skip
            with self.subTest(cmd=cmd):
                self.assertIn("G-TOOL-0", IgnoredFiles.decide(self, cmd))
        for cmd in ("cp -r out/fonts ~/.local/share/fonts/", "cp out/x ~/notes/"):
            with self.subTest(cmd=cmd):
                self.assertEqual(IgnoredFiles.decide(self, cmd), "")
