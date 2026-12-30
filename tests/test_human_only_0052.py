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


E = "sdlc" + "_engine"  # the package name, never on a command line (the installed plugin's G-GATE-07)
COPY_REASON = "copies the engine (sdlc_engine, bin/sdlc) to or from outside this project"
GENERIC_REASON = "are human-only"


def git_repo(path):
    import subprocess

    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


class NarrowCase(GateCase):
    """S10 (contract 9): CLAUDE_PROJECT_DIR names the initialized repo; a second git repo without `.aiops/`."""

    def setUp(self):
        super().setUp()
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        self.bare = git_repo(Path(tempfile.mkdtemp()).resolve())
        self.addCleanup(shutil.rmtree, self.bare, True)

    def repos(self):
        """Every repo (decision 6): the initialized one, and one without `.aiops/` (its own session root)."""
        return (("initialized repo", self.root, str(self.root)), ("repo without .aiops", self.bare, str(self.bare)),
                ("no CLAUDE_PROJECT_DIR: the cwd's repo", self.bare, None))  # fmt: skip

    def in_repo(self, cmd, cwd, session):
        if session is None:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = session
        return self.decide(cmd, cwd)


class Narrowed(NarrowCase):
    """AC-4: ordinary source edits of the engine's files inside the project pass G-GATE-07, in every repo."""

    LIFTED = (
        f"cp skills/setup/SKILL.md lib/{E}/resources/skills/setup/SKILL.md",
        f"cp -p bin/sdlc-worktree lib/{E}/resources/bin/",
        f"mv lib/{E}/a.py lib/{E}/b.py",
        f"tee lib/{E}/x < y > /dev/null",
        f"python3 - <<'EOF'\nfrom pathlib import Path\n# install-state lives beside lib/{E}/lifecycle.py\n"
        f"Path('lib/{E}/a.py').write_text('x = 1')\nEOF\n",
        f"chmod 755 lib/{E}/resources/bin/sdlc-worktree",
        f"cp -t lib/{E}/resources/bin bin/sdlc-worktree",
        f"cp --target-directory=lib/{E}/resources/bin bin/sdlc-worktree && git status",
        "cp {root}/README.md {root}/lib/" + E + "/README.md",
    )

    def test_lifted(self):
        refused_today = 0
        for cmd in self.LIFTED:
            plain = plain_of(cmd)
            hits = human_only._engine_hits(plain)
            refused_today += bool(hits)
            self.assertTrue(set(hits) <= {7, 8}, (cmd, hits))  # only the copy patterns match these
            for label, cwd, session in self.repos():
                text = cmd.replace("{root}", str(cwd))
                with self.subTest(label, cmd=text):
                    self.assertIsNone(self.in_repo(text, cwd, session))
        self.assertEqual(refused_today, len(self.LIFTED) - 1)  # all but chmod were G-GATE-07 before S10

    def test_other_guards_still_judge(self):
        cp = f"cp skills/setup/SKILL.md lib/{E}/resources/skills/setup/SKILL.md"
        self.assertIsNone(self.decide(cp, self.root))  # state 4
        from helpers import PLAN

        self.write("plan", PLAN + "\nedited after approval\n")  # the plan's gate closes: state 3, code locked
        out = self.decide(cp, self.root) or ""
        self.assertIn("G-LOCK-02", out)  # the lock's shell-write rule (G-LOCK-01 is Edit/Write's)
        self.assertNotIn("G-GATE-07", out)
        out = self.decide(f"cp lib/{E}/x .aiops/config.json", self.root) or ""
        self.assertRegex(out, r"G-ART-05|G-FILE-03")
        self.assertNotIn("G-GATE-07", out)
        # a link inside the project to a recorded engine: lexically in the project (G-GATE-07 lifted), and the
        # write is judged where it lands (G-TOOL-02, S5)
        self.to_execution()
        engine = self.home / "other" / E
        engine.mkdir(parents=True)
        rec = self.home / ".config" / "zouj-ai-sdlc" / "engines"
        rec.parent.mkdir(parents=True)
        rec.write_text(f"zouj-ai-sdlc-engines 1\n{engine}\n")
        os.chmod(rec, 0o644)
        (self.root / "ext").symlink_to(engine)
        out = self.decide(f"cp lib/{E}/x.py ext/x.py", self.root) or ""
        self.assertIn("G-TOOL-02", out)
        self.assertNotIn("G-GATE-07", out)


class StillRefused(NarrowCase):
    """AC-5: every form contract 9 keeps refused stays G-GATE-07."""

    KEPT = (
        f"cp -r lib/{E}/resources /tmp/probe/",  # S8's probe copy
        f"rsync -a lib/{E}/ {{tmp}}/scratch/",  # review round 2's scratch copy
        "cp bin/sdlc /tmp/s",
        "cat bin/sdlc > /tmp/s",
        f"cp ~/lib/{E}/x lib/",
        f"cp $X/lib/{E}/x lib/",
        f"cp ../other/lib/{E}/x lib/",
        f"cp lib/../lib/{E}/x lib/y",
        f"scp lib/{E}/x host:y",
        f"rsync lib/{E}/x host:y",
        f"cd lib && cp {E}/x y",
        f"pushd lib; cp {E}/x y",
        f"CDPATH=. cp lib/{E}/x y",
        f"env -C lib cp {E}/x y",
        f"cp lib/{E}/x.sh y && cat y | sh",  # a fed shell
        f"bash <<'EOF'\ncp lib/{E}/a lib/b\nEOF\n",
        f"sh -c 'cp lib/{E}/a lib/b'",
        f"eval cp lib/{E}/a lib/b",
        f'bash <<< "cp lib/{E}/a lib/b"',
        f"cp lib/{E}/a lib/b; source <(echo x)",
        f"python3 -m {E}.cli status",
        f"python3 - <<'EOF'\nfrom {E} import approvals\nEOF\n",  # S8's form
        f'grep -rn "import {E}" tests',  # flag 8's false positive, kept
        f"cp lib/{E}/x /abs/outside/y",
        f"cp -t /tmp lib/{E}/x",
        f"cp -t/tmp lib/{E}/x",
        f"cp --target-directory=/tmp lib/{E}/x",
        f"cp --target-dir=/tmp lib/{E}/x",
        f'cp lib/{E}/x "$(echo /tmp)"',
        f"cp lib/{E}/x lib/y*",
        f"tee lib/{E}/x > /tmp/y",
        f"cat lib/{E}/x > ~/y",
        f"ln -s lib/{E} ~/bin/e",
        f"find . -exec cp lib/{E}/x y \\;",  # a copy another program runs
        f"cat <(cp lib/{E}/x /tmp/y)",
        f"echo /tmp | xargs cp lib/{E}/x",  # xargs appends operands the guard can't read
        f"timeout 5 cp lib/{E}/x /tmp/y",
        f"cp lib/{E}/x y > /tmp/log",
        f"cp lib/{E}/x -- /tmp/y",
        # review round 1, F-3: a command string another program runs, read as one word (R-9, contract 9)
        f"parallel 'cp lib/{E}/approvals.py /tmp/x' ::: 1",
        f"flock /tmp/l -c 'cp lib/{E}/approvals.py /tmp/x'",
        f"ssh localhost 'cp lib/{E}/approvals.py /tmp/x'",
        f"script -qc 'cp lib/{E}/approvals.py /tmp/x' /dev/null",
        f"watch 'cp lib/{E}/approvals.py /tmp/x'",
    )

    def test_kept(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        for cmd in self.KEPT:
            cmd = cmd.replace("{tmp}", tmp)
            self.assertTrue(human_only._engine_hits(plain_of(cmd)), cmd)  # refused today, by a copy pattern
            for label, cwd, session in self.repos():
                with self.subTest(label, cmd=cmd):
                    out = self.in_repo(cmd, cwd, session) or ""
                    self.assertIn("G-GATE-07", out)
                    self.assertIn(COPY_REASON, out)
                    self.assertIn("copy, move or edit engine files only inside this project", out)

    # review round 1, F-4: interpreter code given on the command line (`-c`, `-e`, a here-string) that copies the
    # engine out is a mention word holding whitespace or an operator (F-3), so it stays refused
    INTERPRETER_CODE = (
        f"python3 -c \"import subprocess; subprocess.run(['cp', 'lib/{E}/approvals.py', '/tmp/x'])\"",
        f"python3 -c \"subprocess.run(['cp','lib/{E}/approvals.py','/tmp/x'])\"",
        f"perl -e 'system(\"cp lib/{E}/approvals.py /tmp/x\")'",
        f"ruby -e 'system(\"cp lib/{E}/approvals.py /tmp/x\")'",
        f"node -e 'require(\"child_process\").execSync(\"cp lib/{E}/approvals.py /tmp/x\")'",
        f"php -r 'system(\"cp lib/{E}/approvals.py /tmp/x\");'",
        f"python3 <<< \"import subprocess; subprocess.run(['cp', 'lib/{E}/approvals.py', '/tmp/x'])\"",
    )
    # the heredoc form is left open (architecture.md "Left open by 0052"): its body is dropped before the narrowing
    # reads the command, and AC-4 lifts a heredoc script that edits the project's engine files (Narrowed.LIFTED)
    INTERPRETER_HEREDOC = f"python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['cp', 'lib/{E}/approvals.py', '/tmp/x'])\nEOF\n"

    def test_interpreter_code(self):
        for cmd in self.INTERPRETER_CODE:
            self.assertTrue(set(human_only._engine_hits(plain_of(cmd))) & {7, 8}, cmd)
            for label, cwd, session in self.repos():
                with self.subTest(label, cmd=cmd):
                    self.assertIn(COPY_REASON, self.in_repo(cmd, cwd, session) or "")
        cmd = self.INTERPRETER_HEREDOC
        self.assertEqual(human_only._engine_hits(plain_of(cmd)), (7,))
        for label, cwd, session in self.repos():
            with self.subTest(label, cmd=cmd):
                self.assertIsNone(self.in_repo(cmd, cwd, session))  # F-4's residual, documented

    def test_outside_any_repo(self):
        """No CLAUDE_PROJECT_DIR and a cwd outside any repo: no project, so nothing is lifted."""
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        for cmd in (f"cp skills/setup/SKILL.md lib/{E}/x", f"mv lib/{E}/a.py lib/{E}/b.py"):
            with self.subTest(cmd=cmd):
                self.assertIn(COPY_REASON, self.decide(cmd, self.none) or "")
        os.environ["CLAUDE_PROJECT_DIR"] = "/"  # a project root of / or above home is no project either
        self.assertIn(COPY_REASON, self.decide(f"cp lib/{E}/a /tmp/b", self.none) or "")

    def test_human_only_and_hook_feeding(self):
        from sdlc_engine.machine import PLUGIN_ROOT

        forms = list(MakeDevS12.HITS[:7]) + [
            f"bash {PLUGIN_ROOT}/hooks/engine.sh prompt",
            f"cp x lib/{E}/y; sdlc approve 0001 plan",  # another match outranks the narrowing
            f"cp lib/{E}/a lib/b && sdlc hook pre-bash",
            f"cp lib/{E}/a lib/b; $s approve 0001 plan",
        ]
        for cmd in forms:
            for prefix in ("", "CLAUDE_PLUGIN_ROOT=$PWD "):
                for label, cwd, session in self.repos():
                    with self.subTest(label, cmd=prefix + cmd):
                        out = self.in_repo(prefix + cmd, cwd, session) or ""
                        self.assertIn("G-GATE-07", out)
                        self.assertIn(GENERIC_REASON, out)
                        self.assertNotIn(COPY_REASON, out)
        for prefix in ("", "CLAUDE_PLUGIN_ROOT=$PWD "):
            for label, cwd, session in self.repos():
                with self.subTest(label, cmd=prefix + "sdlc uninstall"):
                    out = self.in_repo(prefix + "sdlc uninstall", cwd, session) or ""
                    self.assertIn("G-GATE-07", out)
                    self.assertIn("removes the workflow", out)

    def test_a_module_option_without_a_space(self):
        """0053 review round 8: python takes `-mNAME` too, also at the end of joined options."""
        last = len(human_only.ENGINE_RES) - 1
        for text in ("python3 -msdlc_engine.cli status", "python3 -Imsdlc_engine.cli hook prompt",
                     "python3 -I -m'sdlc_engine.cli' status", "python3 -Bm sdlc_engine.adapters.codex x",
                     "python3 -msdlc_engine"):  # fmt: skip
            self.assertIn(last, human_only._engine_hits(plain_of(text)), text)
        for text in ("ls lib/sdlc_engine", "grep -rn main lib/sdlc_engine", "ls --form sdlc_engine"):
            self.assertNotIn(last, human_only._engine_hits(plain_of(text)), text)

    def test_s12_unchanged(self):
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(MakeDevS12)
        result = unittest.TestResult()
        suite.run(result)
        self.assertTrue(result.wasSuccessful(), result.failures + result.errors)
        self.assertEqual(result.testsRun, 5)


if __name__ == "__main__":
    unittest.main()
