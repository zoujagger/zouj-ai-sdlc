"""0053 S2 to S5 (AC-2; R-5, R-6, contracts 5, 7, 14): an engine or interpreter inside the session's project judges
nothing. Guard calls block with G-FAIL-07; the other hooks warn and do no work."""

import os
import subprocess
import sys
import unittest

from helpers import SDLC, HomeIsolation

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


if __name__ == "__main__":
    unittest.main()
