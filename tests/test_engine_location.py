"""0053 S2 to S5 (AC-2; R-5, R-6, contracts 5, 7, 14): an engine or interpreter inside the session's project judges
nothing. Guard calls block with G-FAIL-07; the other hooks warn and do no work."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, SDLC, HomeIsolation

from sdlc_engine import engine_roots
from sdlc_engine.core import errors, model, port

HOME = "/home/someone"
ENGINE_TEXT = (
    "BLOCKED [G-FAIL-07] by guard-files: the engine these guards run ('~/p/lib') is inside this project ('~/p'), "
    "where the agent can change it, so the call is blocked.\n"
    "Procedure: tell the human; they install the engine outside the project (uv tool install, pipx, Homebrew or a "
    "virtualenv elsewhere) and run sdlc repair from it in their own terminal (this repository's own development uses "
    "make dev). (details: `sdlc why G-FAIL-07`)\n"
)


class Port(HomeIsolation, unittest.TestCase):
    """S2: the registry entry, and core.port's block for errors.EngineInProject."""

    def test_engine_block_text(self):
        d = port.from_error(errors.EngineInProject("engine", HOME + "/p/lib", HOME + "/p", HOME), "guard-files")
        self.assertFalse(d.allowed)
        self.assertEqual(d.message(), ENGINE_TEXT)
        self.assertNotIn(HOME, d.message())

    def test_interpreter_block_text(self):
        d = port.from_error(
            errors.EngineInProject("interpreter", HOME + "/p/.venv/bin/python3", HOME + "/p", HOME), "guard-files"
        )
        want = ENGINE_TEXT.replace("the engine these guards run ('~/p/lib')",
                                   "the interpreter these guards run ('~/p/.venv/bin/python3')")
        self.assertEqual(d.message(), want)

    def test_home_is_a_whole_component(self):
        d = port.from_error(errors.EngineInProject("engine", "/home/someone2/p/lib", "/home/someone2/p", HOME), "h")
        self.assertIn("('/home/someone2/p/lib')", d.message())
        d = port.from_error(errors.EngineInProject("engine", "/srv/p/lib", "/srv/p", ""), "h")
        self.assertIn("('/srv/p/lib')", d.message())

    def test_decide_maps_it(self):
        def rule(call):
            raise errors.EngineInProject("engine", HOME + "/p/lib", HOME + "/p", HOME)

        call = model.ToolCall("write", (), "", "/", "/", "", HOME, (), "guard-files")
        d = port.decide(call, rules={("guard-files", "write"): rule})
        self.assertEqual(d.message(), ENGINE_TEXT)

    def test_why(self):
        env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
        r = subprocess.run([sys.executable, "-I", SDLC, "why", "G-FAIL-07"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        text = " ".join(r.stdout.split())
        for part in ("inside a project, world-writable, unquotable, or unplaced", "outside every project and temporary",
                     "`sdlc repair` from it","type `record`", "`make dev`"):  # fmt: skip
            self.assertIn(part, text)


class Trees(HomeIsolation, unittest.TestCase):
    """A temp home (resolved) with a project `<home>/p` and an engine directory outside it."""

    def setUp(self):
        super().setUp()
        self.home = str(self.temp_home)
        self.proj = self.mkdir("p")
        self.outside = self.mkdir("opt/engine/lib")

    def mkdir(self, rel):
        path = self.temp_home / rel
        path.mkdir(parents=True, exist_ok=True)
        return str(path)

    def problem(self, engine, root=None, env=None, executable="/usr/bin/python3"):
        root = self.proj if root is None else root
        return engine_roots.location_problem(engine, root, self.home, env or {}, executable=executable)


class Location(Trees):
    """S3: the test itself, 0052's project-code rule on the engine directory and the interpreter."""

    def test_engine_dir_is_the_running_engine(self):
        self.assertEqual(engine_roots.engine_dir(), str(ROOT / "lib"))
        self.assertIn(("engine", engine_roots.engine_dir()), engine_roots.roots(self.home))

    def test_engine_inside_project(self):
        for rel in ("p/lib", "p/.venv/lib/python3.12/site-packages", "p/vendor/x"):
            with self.subTest(rel=rel):
                engine = self.mkdir(rel)
                self.assertEqual(self.problem(engine), ("engine", engine, self.proj))
        self.assertEqual(self.problem(self.proj), ("engine", self.proj, self.proj))
        self.assertIsNone(self.problem(self.outside))
        self.assertIsNone(self.problem(self.mkdir("p2/lib")))  # a sibling sharing the name's start

    def test_interpreter_inside_project(self):
        python = Path(self.mkdir("p/.venv/bin")) / "python3"
        python.symlink_to("/usr/bin/python3")
        self.assertIsNone(self.problem(self.outside, executable=str(python)))  # its real path is outside
        python.unlink()
        python.write_text("#!/bin/sh\n")
        self.assertEqual(self.problem(self.outside, executable=str(python)), ("interpreter", str(python), self.proj))
        with mock.patch.object(sys, "executable", str(python)):  # the default
            self.assertEqual(engine_roots.location_problem(self.outside, self.proj, self.home, {})[0], "interpreter")
        with mock.patch.object(sys, "executable", ""):
            self.assertIsNone(engine_roots.location_problem(self.outside, self.proj, self.home, {}))

    def test_no_project(self):
        engine = self.mkdir("p/lib")
        for root in ("/", self.home, os.path.dirname(self.home), "", ".", None):
            with self.subTest(root=root):
                self.assertIsNone(engine_roots.location_problem(engine, root, self.home, {}, "/usr/bin/python3"))

    def test_links(self):
        engine = self.mkdir("p/lib")
        link = self.temp_home / "link"
        link.symlink_to(self.proj)
        self.assertEqual(self.problem(engine, root=str(link)), ("engine", engine, self.proj))
        into = self.temp_home / "into"
        into.symlink_to(engine)
        self.assertEqual(self.problem(str(into)), ("engine", engine, self.proj))

    def test_no_project_copy_equal(self):
        from sdlc_engine.core.rules import files

        h = "/home/u"
        pairs = (("/", h), (h, h), ("/home", h), ("/home/u/p", h), ("/home/u2", h), ("/home/", h), ("/srv", h),
                 ("/", "/"), ("/root", "/"), ("/h", "/home"), ("/home/u", ""), ("/", ""))  # fmt: skip
        for root, home in pairs:
            with self.subTest(root=root, home=home):
                self.assertEqual(engine_roots._no_project(root, home), files._no_project(root, home))


class MakeDev(Trees):
    """S3: this repository's own development, `make dev`: all four conditions, each one needed."""

    def setUp(self):
        super().setUp()
        self.mkdir("p/lib/sdlc_engine")
        self.engine = self.proj + "/lib"
        self.toml = Path(self.proj) / "pyproject.toml"
        self.toml.write_text('[build-system]\nrequires = ["x"]\n\n[project]\nname = "zouj-ai-sdlc"  # it\nversion = "1"\n')
        self.env = {"ZOUJ_SDLC_DEV": self.proj}

    def refused(self, what="engine", **kw):
        got = self.problem(kw.pop("engine", self.engine), env=kw.pop("env", self.env), **kw)
        self.assertIsNotNone(got)
        self.assertEqual(got[0], what)

    def test_all_four_pass(self):
        self.assertIsNone(self.problem(self.engine, env=self.env))

    def test_each_condition_alone_refused(self):
        link = self.temp_home / "link"
        link.symlink_to(self.proj)
        with self.subTest("no variable"):
            self.refused(env={})
        with self.subTest("another directory"):
            self.refused(env={"ZOUJ_SDLC_DEV": self.outside})
        with self.subTest("the root unresolved"):
            self.refused(env={"ZOUJ_SDLC_DEV": str(link)}, root=str(link))
        with self.subTest("another engine directory"):
            self.refused(engine=self.mkdir("p/lib/sub"))
        good = self.toml.read_text()
        for name, text in (
            ("another project", good.replace("zouj-ai-sdlc", "other")),
            ("outside [project]", '[tool.x]\nname = "zouj-ai-sdlc"\n[project]\nversion = "1"\n'),
            ("before any table", 'name = "zouj-ai-sdlc"\n[project]\nversion = "1"\n'),
            ("over 64 KiB", good + "#" * 65536),
            ("not UTF-8", None),
        ):
            with self.subTest(name):
                self.toml.write_bytes(b"\xff" + good.encode() if text is None else text.encode())
                self.refused()
        with self.subTest("a link"):
            self.toml.unlink()
            real = Path(self.proj) / "real.toml"
            real.write_text(good)
            self.toml.symlink_to(real)
            self.refused()
        with self.subTest("a FIFO"):
            self.toml.unlink()
            os.mkfifo(self.toml)
            self.refused()
        with self.subTest("missing"):
            self.toml.unlink()
            self.refused()
        self.toml.write_text(good)
        self.assertIsNone(self.problem(self.engine, env=self.env))
        with self.subTest("no lib/sdlc_engine"):
            os.rmdir(self.proj + "/lib/sdlc_engine")
            self.refused()

    def test_not_for_the_interpreter(self):
        python = Path(self.mkdir("p/bin")) / "python3"
        python.write_text("#!/bin/sh\n")
        self.refused("interpreter", executable=str(python))

    def test_reads_only_on_that_branch(self):
        with mock.patch("builtins.open", side_effect=AssertionError), \
                mock.patch.object(os, "open", side_effect=AssertionError):  # fmt: skip
            self.assertIsNone(self.problem(self.outside, env=self.env))
            self.refused(env={})


if __name__ == "__main__":
    unittest.main()
