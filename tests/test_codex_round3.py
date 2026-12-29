"""0039 round-3 review fixes: a regression test for every probe of R3-1 to R3-4
(`.aiops/0039-codex-native/review.md`, round 3)."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT

from test_codex_patch import INTENT_FILE, Case, add, delete, patch, update
from test_codex_round1 import Deadline

HOOKS = ROOT / "lib" / "sdlc_engine" / "resources" / "templates" / "bindings" / "codex-hooks.json"
ENGINE = " --engine '{{sdlc:engine-python}}' '{{sdlc:engine-dir}}' '{{sdlc:engine-version}}'"  # 0053 S14


class LineContinuation(Case):
    """R3-1: bash joins a backslash-newline before it reads words, so the checks read the command joined."""

    def test_apply_patch_split(self):
        self.to_execution()
        body = patch(delete(INTENT_FILE))
        for command in (f"apply_\\\npatch <<'EOF'\n{body}EOF\n", f"apply\\\n_patch <<'EOF'\n{body}EOF\n",
                        f"x=1; app\\\nly_patch <<'EOF'\n{body}EOF\n"):
            with self.subTest(command=command[:30]):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])

    def test_worktree_split(self):
        for command in ("git config core.work\\\ntree /tmp/d", "git config core\\\n.worktree /tmp/d",
                        "git -c core.wor\\\nktree=/tmp/d status"):
            with self.subTest(command=command):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])

    def test_ordinary_continuation_passes(self):
        self.assertEqual(self.shell("ls \\\n  src"), (0, ""))


class HookWorktreeCheck(unittest.TestCase):
    """R3-2: the PreToolUse and UserPromptSubmit hook commands block (exit 2) while `git config --get core.worktree`
    returns a value, however it was set, before they run any launcher; Stop is unchanged (exit 2 there would make
    Codex continue a turn the agent can't fix)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = self.tmp / "repo"
        self.repo.mkdir()
        self.git("init", "-q")
        (self.repo / ".codex").mkdir()
        (self.repo / ".codex" / "sdlc-hook.sh").write_text("exit 0\n")  # a launcher that allows everything
        self.hooks = json.loads(HOOKS.read_text())["hooks"]

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True,
                       env={**self.env(), "GIT_CONFIG_NOSYSTEM": "1"})

    def env(self):
        return {"PATH": os.environ["PATH"], "HOME": str(self.tmp), "GIT_CEILING_DIRECTORIES": str(self.tmp)}

    def run_hook(self, event):
        command = self.hooks[event][0]["hooks"][0]["command"]
        return subprocess.run(["sh", "-c", command], cwd=self.repo, input="{}", capture_output=True, text=True,
                              env=self.env())

    def test_clean_repo_runs_the_launcher(self):
        for event in ("PreToolUse", "UserPromptSubmit", "Stop"):
            with self.subTest(event=event):
                self.assertEqual(self.run_hook(event).returncode, 0)

    def assert_blocked(self):
        for event in ("PreToolUse", "UserPromptSubmit"):
            with self.subTest(event=event):
                r = self.run_hook(event)
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [G-FAIL-05]", r.stderr)
                self.assertIn("core.worktree", r.stderr)
                self.assertIn("git config --unset core.worktree", r.stderr)
        self.assertEqual(self.run_hook("Stop").returncode, 0)

    def test_set_directly(self):
        self.git("config", "core.worktree", str(self.repo))
        self.assert_blocked()

    def test_route_a_separate_git_dir(self):
        gitdir = self.tmp / "gitdir"
        self.git("init", "-q", f"--separate-git-dir={gitdir}", ".")
        with open(gitdir / "config", "a") as f:
            f.write(f"[core]\n\tworktree = {self.repo}\n")
        self.assert_blocked()

    def test_route_b_worktree_config(self):
        self.git("config", "extensions.worktreeConfig", "true")
        (self.repo / ".git" / "config.worktree").write_text(f"[core]\n\tworktree = {self.repo}\n")
        self.assert_blocked()

    def test_template(self):
        for event in ("PreToolUse", "UserPromptSubmit"):
            command = self.hooks[event][0]["hooks"][0]["command"]
            self.assertTrue(command.startswith("if git config --get core.worktree"), command)
            self.assertTrue(command.endswith('/.codex/sdlc-hook.sh" ' + {"PreToolUse": "pre-tool-use",
                                             "UserPromptSubmit": "user-prompt-submit"}[event] + ENGINE + " || exit 2"))
        self.assertEqual(self.hooks["Stop"][0]["hooks"][0]["command"],
                         'sh "$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh" stop' + ENGINE + " || exit 2")


class AbbreviatedOptions(Case):
    """R3-3: git grep accepts any unambiguous prefix of a long option, so a prefix of an option that runs a program
    counts as that option."""

    def test_refused(self):
        for command in ("git grep --open=apply_patch x", "git grep --open-files=apply_patch x",
                        "git grep --open-files-in-pa=apply_patch x", "git grep --op apply_patch x",
                        "git log --ext -p -Sapply_patch", "git grep --textc apply_patch", "rg --hostname=apply_patch x"):
            with self.subTest(command=command):
                self.assertEqual(self.rule(self.shell(command)), "G-FAIL-05")

    def test_ordinary_options_pass(self):
        for command in ("git grep --or -e apply_patch -e x", "git grep --text apply_patch", "rg --pre-glob '*.gz' -n x",
                        "git grep -n apply_patch", "git log --oneline -Sapply_patch", "rg --only-matching apply_patch"):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (0, ""))


class SurvivingMutants(Case):
    """R3-4: the two mutants round 3 left alive."""

    def test_move_destination_counted(self):
        """A Move destination is named for the duplicate check: a later Add of the same file through a link is the
        same file, not merely one that exists."""
        self.to_execution()
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src" / "a.txt").write_text("a\n")
        os.symlink("src", self.root / "l")
        result = self.apply_patch(patch(update("src/a.txt", "-a", "+b", move="src/b.txt"), add("l/b.txt", "c")))
        self.assertEqual(self.rule(result), "G-FAIL-02", result[1])
        self.assertIn("same file", result[1])

    def test_removed_file_isnt_empty(self):
        """With the duplicate check off, a file an earlier operation deleted can't be updated: it isn't empty text."""
        from sdlc_engine.adapters import codex

        self.to_execution()
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src" / "a.txt").write_text("a\n")
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.root), "tool_name": "apply_patch",
                "tool_input": {"command": patch(delete("src/a.txt"), update("l/a.txt", "@@", "+x"))}}
        os.symlink("src", self.root / "l")
        rc, err = Deadline.in_process(self, data, mock.patch.object(
            codex, "_identity", lambda path, name, seen: os.path.realpath(path)))
        self.assertEqual(rc, 2, err)
        self.assertIn("removed earlier in the patch", err)


class Docs(unittest.TestCase):
    def test_named(self):
        text = " ".join((ROOT / "docs" / "architecture.md").read_text().split())
        for phrase in ("git config --get core.worktree", "--template", "line continuation"):
            self.assertIn(phrase, text)
        self.assertNotIn("a command naming it is refused", text)


if __name__ == "__main__":
    unittest.main()
