"""0052 (AC-1, AC-2): G-TOOL-01 protects every engine root on every route.

S3: `ToolCall.engine_roots` and the core rule (`core/rules/files.py`), driven with hand-built ToolCalls in temp trees.
Every test passes its own home (a temp directory), so the developer's real `~/.config/zouj-ai-sdlc/engines` never
decides a result (the plan's Risks)."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine.core import model, port  # noqa: E402

REASONS = {
    "engine": (
        "is inside the engine these guards run ({root}), which the human runs to approve.",
        "change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal (pip, uv "
        "tool, pipx).",
    ),
    "interpreter": (
        "is inside the Python interpreter that runs the engine ({root}), which runs when the human approves.",
        "ask the human to change it in their own terminal, with the tool that installed it (uv, pyenv, pipx, pip or "
        "the system's package manager).",
    ),
    "recorded": (
        "is inside an engine recorded on this machine ({root}, listed in ~/.config/zouj-ai-sdlc/engines), which a "
        "harness runs to approve.",
        "change it through its own repo, or ask the human to reinstall or upgrade it in their own terminal; the "
        "record is the human's.",
    ),
}


class CoreCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        B = self.base = Path(os.path.realpath(self._tmp.name))
        self.repo, self.plugin, self.home = B / "repo", B / "plugin", B / "home"
        os.environ["HOME"] = str(self.home)
        self.engine, self.interp = B / "site-packages", B / "python"
        self.recorded = self.home / ".local" / "share" / "uv" / "tools" / "zouj-ai-sdlc" / "lib"
        for d in (self.repo / "src", self.plugin / "lib", self.home / "bin", self.engine / "sdlc_engine",
                  self.interp / "lib", self.recorded / "sdlc_engine"):  # fmt: skip
            d.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "src" / "app.py").write_text("x\n")
        self.roots = (("engine", str(self.engine)), ("interpreter", str(self.interp)),
                      ("recorded", str(self.recorded)))  # fmt: skip

    def tool_call(self, path, **kw):
        base = dict(
            action="write",
            paths=(model.PathArg(path, "target"),),
            content="x",
            cwd=str(self.repo),
            project_root=str(self.repo),
            plugin_root=str(self.plugin),
            home=str(self.home),
            path_dirs=("/usr/bin",),
            hook="guard-files",
        )
        base.update(kw)
        return model.ToolCall(**base)

    def write(self, path, **kw):
        kw.setdefault("engine_roots", self.roots)
        return port.decide(self.tool_call(path, **kw))

    def assertRule(self, d, rule):
        self.assertEqual(d.rule_id, rule, d.message())
        self.assertEqual(d.allowed, rule is None, d.message())


class CoreRule(CoreCase):
    def test_field_default_and_identity(self):
        bare = self.tool_call("src/app.py")
        self.assertEqual(bare.engine_roots, ())
        self.assertIn("engine_roots=()", repr(bare))
        given = self.tool_call("src/app.py", engine_roots=[["engine", "/e"]])
        self.assertEqual(given.engine_roots, (("engine", "/e"),))
        self.assertIsInstance(given.engine_roots[0], tuple)
        self.assertIn("engine_roots=(('engine', '/e'),)", repr(given))
        self.assertNotEqual(bare, given)
        self.assertEqual(given, self.tool_call("src/app.py", engine_roots=(("engine", "/e"),)))
        self.assertEqual(hash(given), hash(self.tool_call("src/app.py", engine_roots=(("engine", "/e"),))))
        self.assertNotEqual(hash(bare), hash(given))
        self.assertEqual(model.ToolCall.__slots__[-1], "engine_roots")
        # the positional constructions cli_hooks.py and tests/test_audit.py use still work
        legacy = model.ToolCall("shell", (), "true", "/r", "/r", "/p", "/h", (), "guard-bash", "Bash")
        self.assertEqual(legacy.engine_roots, ())

    def test_each_kind_refused(self):
        shown = {"engine": str(self.engine), "interpreter": str(self.interp),
                 "recorded": "~/.local/share/uv/tools/zouj-ai-sdlc/lib"}  # fmt: skip
        for kind, root in self.roots:
            with self.subTest(kind=kind):
                target = f"{root}/sdlc_engine/cli.py" if kind != "interpreter" else f"{root}/lib/os.py"
                d = self.write(target, engine_roots=((kind, root),))
                self.assertRule(d, "G-TOOL-01")
                reason, procedure = REASONS[kind]
                self.assertEqual(d.reason, f"'{target}' " + reason.format(root=shown[kind]))
                self.assertEqual(d.procedure, procedure)
        # every kind is judged when all are given, and their own files are refused
        for target in (self.engine / "x.pth", self.interp / "bin" / "python3", self.recorded / "sdlc_engine"):
            self.assertRule(self.write(str(target)), "G-TOOL-01")
        self.assertRule(self.write(f"{self.home}/notes.txt"), None)
        self.assertRule(self.write("src/app.py"), None)

    def test_both_resolved_forms(self):
        (self.repo / "lnk").symlink_to(self.engine)  # the physical form reaches the engine
        d = self.write("lnk/sdlc_engine/cli.py")
        self.assertRule(d, "G-TOOL-01")
        self.assertIn("is inside the engine these guards run", d.reason)
        (self.repo / "deep" / "a").mkdir(parents=True)
        (self.repo / "d").symlink_to(self.repo / "deep" / "a")
        # physically repo/deep/a/../../site-packages = repo/site-packages (project code); lexically the engine
        d = self.write("d/../../site-packages/sdlc_engine/cli.py")
        self.assertRule(d, "G-TOOL-01")
        self.assertIn("is inside the engine these guards run", d.reason)
        self.assertRule(self.write(f"{self.repo}/../site-packages/sdlc_engine/cli.py"), "G-TOOL-01")

    def test_plugin_first(self):
        d = self.write(f"{self.plugin}/lib/x.py", engine_roots=(("engine", str(self.plugin / "lib")),))
        self.assertRule(d, "G-TOOL-01")
        self.assertEqual(d.reason, f"'{self.plugin}/lib/x.py' is inside the installed plugin, which the human runs to approve.")
        self.assertEqual(d.procedure, "change it through its own repo.")

    def test_project_code(self):
        # a root equal to the project root, or inside it (a checkout's lib/, a vendored engine, an in-repo .venv)
        for root in (self.repo, self.repo / "lib", self.repo / ".venv"):
            with self.subTest(root=str(root)):
                for kind in ("engine", "interpreter", "recorded"):
                    target = f"{root}/sdlc_engine/cli.py"
                    self.assertRule(self.write(target, engine_roots=((kind, str(root)),)), None)
        # a root that is a strict ancestor of the project root: the project is skipped, the rest refused
        x = self.base / "x"
        app = x / "src" / "app"
        app.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(app)], check=True)
        at_app = dict(cwd=str(app), project_root=str(app), engine_roots=(("interpreter", str(x)),))
        self.assertRule(self.write(f"{app}/main.py", **at_app), None)
        self.assertRule(self.write("main.py", **at_app), None)
        d = self.write(f"{x}/other/f.py", **at_app)
        self.assertRule(d, "G-TOOL-01")
        self.assertIn(f"is inside the Python interpreter that runs the engine ({x})", d.reason)

    def test_unresolvable_root(self):
        loop = self.base / "loop"
        loop.symlink_to(loop)
        d = self.write(f"{self.home}/notes.txt", engine_roots=(("engine", str(loop)),))
        self.assertRule(d, "G-FAIL-05")

    def test_no_roots_as_before(self):
        targets = ("src/app.py", ".env", f"{self.plugin}/lib/x.py", f"{self.home}/bin/tool", f"{self.home}/notes.txt",
                   f"{self.engine}/sdlc_engine/cli.py", f"{self.interp}/lib/os.py", "x" * 4097, "a\nb")  # fmt: skip
        for target in targets:
            with self.subTest(target=target[:40]):
                without = port.decide(self.tool_call(target))
                self.assertEqual(self.write(target, engine_roots=()), without)
        self.assertRule(port.decide(self.tool_call(f"{self.engine}/sdlc_engine/cli.py")), None)


if __name__ == "__main__":
    unittest.main()
