"""0039 round-4 review fixes: regression tests for R4-1 and R4-2 (`.aiops/0039-codex-native/review.md`, round 4)."""

import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT

from test_codex_patch import INTENT_FILE, Case, delete, patch


class BothReadings(Case):
    """R4-1: bash joins a backslash-newline only where the backslash is unescaped and outside a comment, so the checks
    read the command both joined and as written, and refuse when either reading names the target."""

    def test_round4_probes(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        heredoc = f"apply_patch <<'EOF'\n{body}EOF\n"
        for command in (f"echo a\\\\\n{heredoc}", f"true x\\\\\n{heredoc}", f"echo a\\\\\\\\\n{heredoc}",
                        f"#x\\\n{heredoc}", f"true #\\\n{heredoc}", f"echo a \\\\\n{heredoc}"):
            with self.subTest(command=command[:20]):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])

    def test_worktree_after_an_escaped_backslash(self):
        for command in ("x=worktree; echo a\\\\\ngit config core.$x /tmp/d", "echo a\\\\\ngit config core.worktree d",
                        "#x\\\ngit config core.worktree d"):
            with self.subTest(command=command):
                self.assertEqual(self.rule(self.shell(command)), "G-FAIL-05")

    def test_round3_forms_still_refused_and_ordinary_pass(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        self.assertEqual(self.rule(self.shell(f"apply_\\\npatch <<'EOF'\n{body}EOF\n")), "G-FAIL-05")
        self.assertEqual(self.rule(self.shell("git config core.work\\\ntree /tmp/d")), "G-FAIL-05")
        for command in ("ls \\\n  src", "echo a\\\\\nls src", "grep -rn x src \\\n  docs"):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (0, ""))


class _Outside(Case):
    def setUp(self):
        super().setUp()
        self.to_execution()
        self.outside = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.outside, True)


class NestedRepository(_Outside):
    """R4-2: a repository made by `git init` or `git clone` in a subdirectory of the session repository would be the
    top level of hooks run from inside it, so the adapter refuses it; the session repository's own root and
    directories outside it are allowed."""

    def test_refused(self):
        for command in ("git init src", "git init src/sub", "git init ./src/../src/x", "cd src && git init",
                        "git -C src init", "git init-db vendor", "/usr/bin/git init src", "env git init src",
                        "nice git -q init src", "git init --initial-branch main src", "git init -b main src",
                        "git init $D", "git init sr\\\nc", "git clone ../other src/vendor",
                        "git clone https://example.invalid/foo.git", "git clone --depth 1 https://example.invalid/foo",
                        "git clone -o up https://example.invalid/foo.git vendor/foo", "git --git-dir=x init",
                        "true; git init src", "(git init src)", f"git init {self.outside}/../$x/src",
                        f"git init {self.outside}/$x"):  # an expansion's literal text says nothing of its directory
            with self.subTest(command=command):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])
                self.assertIn("nested", result[1])

    def test_allowed(self):
        for command in (f"git init {self.outside}/a", f"git clone https://example.invalid/foo.git {self.outside}/b",
                        f"git init --template={self.outside} {self.outside}/c", "git status",
                        "git log --oneline -1", 'git commit --allow-empty -m "git init src"'):
            with self.subTest(command=command):
                self.assertNotEqual(self.rule(self.shell(command)), "G-FAIL-05")


class NestedRepositoryReading(_Outside):
    """Round 5, R5-3: how the target is read, one test per mutant round 5 left alive, and `--ref-format` (R5-2)."""

    def test_root_allowed(self):  # "not its root": re-initialising the session repository itself is allowed
        for command in ("git init", "git init .", f"git init {self.root}", "git init src/..", "cd src && git -C .. init"):
            with self.subTest(command=command):
                if "cd" in command:  # a target after cd can't be placed: refused, as test_refused pins
                    self.assertEqual(self.rule(self.shell(command)), "G-FAIL-05")
                else:
                    self.assertNotEqual(self.rule(self.shell(command)), "G-FAIL-05")

    def test_sibling_sharing_the_prefix_allowed(self):  # `<root>-x` is outside `<root>`, though its text starts so
        self.assertNotEqual(self.rule(self.shell(f"git init {self.root}-sibling")), "G-FAIL-05")

    def test_double_dash_ends_the_options(self):  # after `--`, `-b` is the repository, not an option
        self.assertNotEqual(self.rule(self.shell(f"git clone -- -b {self.outside}/x")), "G-FAIL-05")

    def test_option_values_skipped(self):  # `-o up`: `up` is the remote's name, not the repository
        self.assertNotEqual(self.rule(self.shell(f"git clone -o up https://example.invalid/foo.git {self.outside}/d")),
                            "G-FAIL-05")

    def test_init_reads_the_last_argument(self):  # git takes the last word as the directory
        self.assertEqual(self.rule(self.shell(f"git init {self.outside}/a src")), "G-FAIL-05")

    def test_ref_format_value(self):
        self.assertEqual(self.rule(self.shell(f"git clone --ref-format files {self.outside}/r src")), "G-FAIL-05")


class Docs(unittest.TestCase):
    def test_named(self):
        text = " ".join((ROOT / "docs" / "architecture.md").read_text().split())
        for phrase in ("both joined and as written", "git init src", "written file by file",
                       "echo a\\\\⏎apply_\\⏎patch", "GIT_DIR=src/.git git init", "--git-dir src/.git",
                       "--separate-git-dir=src/g ."):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
