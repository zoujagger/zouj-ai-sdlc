"""0052 (F2a): G-GATE-07 and the engine's own files.

S1 (spec open question 7b, decision 9): reproduce the exact command that 0051 S12 recorded as refused, and name the
check that refused it (`guards.human_only._engine_hits`). The plan keeps both decisions as they are today.
"""

import os
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, RepoCase

from sdlc_engine import guards
from sdlc_engine.guards import human_only

# 0051 S12's recorded line, one line; `{root}` stands for the checkout it ran in
S12_LINE = (
    'cd {root}; echo "== 3"; git diff --stat main -- hooks bin skills agents templates .claude-plugin; '
    'git diff --stat main -- tests/fixtures/guard-corpus.json; echo "(empty above = ok)"; echo "== 5"; '
    'bin/sdlc --version; CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version; echo "== validate"; '
    "make validate 2>&1 | tail -1"
)
S12_SEGMENT = "CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version; "


def plain_of(cmd):
    """The text G-GATE-07's patterns read, built as `guards/bash.py` `_check_bash` builds it."""
    return guards.SPACE_RUN_RE.sub(guards._fold_newline_run, re.sub(r"[\\'\"]", "", cmd))


class GateCase(RepoCase):
    """An initialized repo in state 4 (self.root) and a directory with no repo (self.none); HOME is a temp
    directory, so the developer's real home decides nothing."""

    def setUp(self):
        super().setUp()
        self.to_execution()
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home, True)
        self.none = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.none, True)
        os.environ["HOME"] = str(self.home)

    def decide(self, cmd, cwd):
        return guards.check_bash({"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": str(cwd),
                                  "hook_event_name": "PreToolUse"})  # fmt: skip

    def where(self):
        return (("initialized repo", self.root), ("no repo", self.none))


class MakeDevS12(GateCase):
    """S1 (AC-5): the recorded S12 line is refused by ENGINE_RES[3] alone, in every repo (ADR 0004)."""

    def test_recorded_line_refused_by_engine_res_3(self):
        cmd = S12_LINE.format(root=self.root)
        plain = plain_of(cmd)
        for label, cwd in self.where():
            with self.subTest(label):
                out = self.decide(cmd, cwd) or ""
                self.assertIn("G-GATE-07", out)
                self.assertIn("are human-only", out)  # today's generic message (human_only.py, `if human_only:`)
                self.assertEqual(human_only._engine_hits(plain), (3,))
                self.assertFalse(human_only._plugin_engine_sh(plain, str(cwd)))
                self.assertFalse(human_only._dynamic_engine_call(cmd, plain))

    def test_without_the_segment_passes(self):
        cmd = S12_LINE.format(root=self.root).replace(S12_SEGMENT, "")
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", cmd)
        self.assertEqual(human_only._engine_hits(plain_of(cmd)), ())
        for label, cwd in self.where():
            with self.subTest(label):
                self.assertNotIn("G-GATE-07", self.decide(cmd, cwd) or "")

    def test_bare_make_dev_form_as_today(self):
        """Decision (9): the plan keeps this decision (allowed today); changing it is a later intent."""
        for cmd in ("CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc --version", f"CLAUDE_PLUGIN_ROOT={ROOT} bin/sdlc --version"):
            self.assertEqual(human_only._engine_hits(plain_of(cmd)), (), cmd)
            for label, cwd in self.where():
                with self.subTest(label, cmd=cmd):
                    self.assertIsNone(self.decide(cmd, cwd))

    def test_prefix_never_lifts_human_only(self):
        for cmd in ("CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc hook pre-bash", "CLAUDE_PLUGIN_ROOT=$PWD bin/sdlc approve 0001 plan",
                    "CLAUDE_PLUGIN_ROOT=$PWD bash hooks/engine.sh prompt"):  # fmt: skip
            for label, cwd in self.where():
                with self.subTest(label, cmd=cmd):
                    self.assertIn("G-GATE-07", self.decide(cmd, cwd) or "")

    # one text per ENGINE_RES index that matches exactly that index
    HITS = (
        "sdlc approve 0001 plan",
        "$s approve 0001 plan",
        "$(which sdlc) hook pre-bash",
        "sdlc $x",
        "f() { sdlc status; }",
        "alias s=sdlc",
        "ls | xargs sdlc status",
        "cp bin/sdlc out/x",
        "cat bin/sdlc > out/x",
        "python3 -m sdlc_engine.cli status",
    )

    def test_hits_cover_every_pattern(self):
        self.assertEqual(len(self.HITS), len(human_only.ENGINE_RES))
        for i, text in enumerate(self.HITS):
            self.assertEqual(human_only._engine_hits(plain_of(text)), (i,), text)
        self.assertEqual(human_only._engine_hits(plain_of("ls src")), ())
        self.assertIs(guards._engine_hits, human_only._engine_hits)


if __name__ == "__main__":
    unittest.main()
