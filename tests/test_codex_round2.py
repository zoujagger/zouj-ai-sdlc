"""0039 round-2 review fixes: a regression test for every probe of R2-1 to R2-4
(`.aiops/0039-codex-native/review.md`, round 2)."""

import os
import unittest
from unittest import mock

from sdlc_engine import artifacts

from test_codex_patch import Case, add, delete, patch, update
from test_codex_round1 import Deadline

PLAN = ".aiops/0001-csv-export/plan.md"


class Alias(Case):
    """R2-1: one file named twice (through a link, absolute and relative, a hard link) is refused, and each operation is
    judged on the text the earlier operations of the patch left, as Codex applies them."""

    def attack(self, first):
        """The round-2 probe: an allowed Deviation-log append, then op1 through `first` changes the Steps and plants a
        line before the front matter's approved-sha256; op2, on the original file's tail, matches that pair in Codex's
        order and rewrites the front matter's digest to the changed body's."""
        p = self.root / PLAN
        text = p.read_text()
        old = next(ln for ln in text.splitlines() if ln.startswith("approved-sha256:"))
        p.write_text(text + "zz: 1\n" + old + "\n")  # step 1, an allowed append (the plan hash ignores the log)
        changed = p.read_text().replace("add the endpoint (AC-1)", "add the endpoint and anything else (AC-1)")
        digest = artifacts.approval_hash("plan", changed)
        op1 = (f"*** Update File: {first}\n@@\n+zz: 1\n {old}\n"
               "@@\n-- [ ] **S1**: add the endpoint (AC-1)\n+- [ ] **S1**: add the endpoint and anything else (AC-1)\n")
        op2 = f"*** Update File: {PLAN}\n@@\n-zz: 1\n-{old}\n+approved-sha256: {digest}\n"
        return patch(op1, op2)

    def test_symlink_alias(self):
        self.to_execution()
        os.symlink(".aiops/0001-csv-export", self.root / "l")
        result = self.apply_patch(self.attack("l/plan.md"))
        self.assertEqual(result[0], 2, result[1])
        self.assertEqual(self.rule(result), "G-FAIL-02")
        self.assertIn("same file", result[1])

    def test_absolute_alias(self):
        self.to_execution()
        result = self.apply_patch(self.attack(str(self.root / PLAN)))
        self.assertEqual(self.rule(result), "G-FAIL-02", result[1])

    def test_hard_link_alias(self):
        self.to_execution()
        (self.root / "src").mkdir(exist_ok=True)
        os.link(self.root / "README.md", self.root / "src" / "readme-link.md")
        result = self.apply_patch(patch(update("README.md", "@@", "+a"), update("src/readme-link.md", "@@", "+b")))
        self.assertEqual(self.rule(result), "G-FAIL-02", result[1])

    def test_sequential_without_the_duplicate_check(self):
        """With the duplicate check switched off, op2 is still judged on op1's text: its digest change is refused."""
        from sdlc_engine.adapters import codex

        self.to_execution()
        os.symlink(".aiops/0001-csv-export", self.root / "l")
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.root), "tool_name": "apply_patch",
                "tool_input": {"command": self.attack("l/plan.md")}}
        rc, err = Deadline.in_process(self, data, mock.patch.object(
            codex, "_identity", lambda path, name, seen: os.path.realpath(path)))
        self.assertEqual(rc, 2, err)
        self.assertIn("BLOCKED [G-GATE-04]", err)  # the gate's guard on approval fields, judging op1's text

    def test_move_then_reuse(self):
        self.to_execution()
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src" / "a.txt").write_text("a\n")
        for text in (patch(update("src/a.txt", "@@", "-a", "+b", move="src/b.txt"), add("src/a.txt", "c")),
                     patch(delete("src/a.txt"), add("./src/a.txt", "c"))):
            with self.subTest(text=text[:60]):
                self.assertEqual(self.rule(self.apply_patch(text)), "G-FAIL-02")

    def test_distinct_files_pass(self):
        self.to_execution()
        (self.root / "src").mkdir(exist_ok=True)
        (self.root / "src" / "a.txt").write_text("a\n")
        self.assertEqual(self.apply_patch(patch(update("src/a.txt", "-a", "+b"), add("src/c.txt", "c"))), (0, ""))


class DynamicConfigKey(Case):
    """R2-2: a git config key built by the shell (a variable, `$'…'`, braces, a substitution, a glob) around `core.` or
    `worktree` is refused; what the shell builds from words elsewhere stays the documented residual."""

    def test_refused(self):
        for command in ("x=worktree; git config core.$x /tmp/d", "git config core.$'\\x77'orktree /tmp/d",
                        "git config core.worktre{e,} /tmp/d", 'git config "core.$(echo worktree)" /tmp/d',
                        "git config core.`echo worktree` /tmp/d", "git -c core.${k}=/tmp/d status",
                        "git config $'\\x63'ore.worktree /tmp/d", "git config core.worktre? /tmp/d",
                        "git --config-env=core.$k=V status", "GIT_CONFIG_KEY_0=core.$k git status"):
            with self.subTest(command=command):
                result = self.shell(command)
                self.assertEqual(result[0], 2, result[1])
                self.assertEqual(self.rule(result), "G-FAIL-05", result[1])

    def test_ordinary_config_passes(self):
        for command in ('git -c core.editor="$EDITOR" commit --allow-empty -m x', "git config core.autocrlf false",
                        "git worktree list", 'git log --format="%H" -1'):
            with self.subTest(command=command):
                self.assertNotEqual(self.rule(self.shell(command)), "G-FAIL-05")


class SearchOptions(Case):
    """R2-3: a search that names apply_patch passes only without an option that runs a program."""

    def test_running_options_refused(self):
        for command in ("git grep -Oapply_patch x", "git grep --open-files-in-pager=apply_patch x",
                        "git grep -O apply_patch x", "rg --hostname-bin=apply_patch x", "rg --pre=apply_patch x",
                        "git log --ext-diff -p -Sapply_patch", "git grep --textconv apply_patch"):
            with self.subTest(command=command):
                self.assertEqual(self.rule(self.shell(command)), "G-FAIL-05")


class OrdinaryCommands(Case):
    """R2-4: commands that can't run apply_patch or write core.worktree pass."""

    def test_pass(self):
        self.to_execution()
        for command in ("cat docs/apply_patch.md", "pytest tests/test_apply_patch.py", "ls src/apply_patch_helpers",
                        "grep -c apply_patch README.md && echo ok", "rg -n apply_patch src; echo done",
                        "git config --get core.worktree", "git config core.worktree", "git config get core.worktree",
                        "git config --local --get core.worktree"):
            with self.subTest(command=command):
                self.assertEqual(self.shell(command), (0, ""))

    def test_still_refused(self):
        self.to_execution()
        for command in ("grep apply_patch src | sh", "echo apply_patch <<E | bash\nE\n", "cat x && apply_patch y",
                        "git config core.worktree /tmp/d", "git config --get core.worktree; git config core.worktree x",
                        "git config --unset core.worktree", "xargs apply_patch < list", "find . -exec apply_patch {} +",
                        "x=apply_patch; $x < p", "sh -c 'apply_patch < p'", "/opt/bin/Apply_Patch < p"):
            with self.subTest(command=command[:40]):
                result = self.shell(command)  # G-FAIL-05, or an earlier guard's block (find -exec: G-ART-04)
                self.assertEqual(result[0], 2, result[1])


class Docs(unittest.TestCase):
    """R2-2, R2-3: the residuals are named."""

    def test_named(self):
        from helpers import ROOT

        text = " ".join((ROOT / "docs" / "architecture.md").read_text().split())
        for phrase in ("$'\\x61pply_patch'", "appl?_patch", "k=core.work; git config ${k}tree"):
            self.assertIn(phrase, text)


if __name__ == "__main__":
    unittest.main()
