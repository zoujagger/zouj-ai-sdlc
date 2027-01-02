"""0053 S2 to S5 (AC-2; R-5, R-6, contracts 5, 7, 14): an engine or interpreter inside the session's project judges
nothing. Guard calls block with G-FAIL-07; the other hooks warn and do no work."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import INTENT, PLAN, ROOT, SDLC, SPEC, VERSION_ARGS, HomeIsolation, RepoCase, git

from sdlc_engine import engine_roots
from sdlc_engine.core import errors, model, port

HOME = "/home/someone"
ENGINE_TEXT = (
    "BLOCKED [G-FAIL-07] by guard-files: the engine these guards run ('~/p/lib') is inside this project ('~/p'), "
    "where the agent can change it, so the call is blocked.\n"
    "Procedure: tell the human; they install the engine outside the project (uv tool install, pipx, Homebrew or a "
    "virtualenv elsewhere) and run sdlc repair from it in their own terminal (this repository's own development uses "
    "make dev). The Claude Code plugin can't be moved: when it is what's inside the project (~/.claude, say), they start "
    "the session in another directory. (details: `sdlc why G-FAIL-07`)\n"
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
        python.symlink_to("/usr/bin/python3")  # a virtualenv's: its real path is outside, its .pth files run (C-4)
        self.assertEqual(self.problem(self.outside, executable=str(python)), ("interpreter", str(python), self.proj))
        python.unlink()
        python.write_text("#!/bin/sh\n")
        self.assertEqual(self.problem(self.outside, executable=str(python)), ("interpreter", str(python), self.proj))
        with mock.patch.object(sys, "executable", str(python)):  # the default
            self.assertEqual(engine_roots.location_problem(self.outside, self.proj, self.home, {})[0], "interpreter")
        with mock.patch.object(sys, "executable", ""):
            self.assertIsNone(engine_roots.location_problem(self.outside, self.proj, self.home, {}))

    def test_prefix_inside_project(self):
        """0053 review C-4: the environment decides what python runs, wherever the executable is."""
        venv = self.mkdir("p/.venv")
        for name in ("prefix", "base_prefix"):
            with self.subTest(name), mock.patch.object(sys, name, venv):
                self.assertEqual(self.problem(self.outside, executable="/usr/bin/python3"),
                                 ("interpreter", venv, self.proj))  # fmt: skip
        with mock.patch.object(sys, "prefix", self.mkdir("venv-outside")):
            self.assertIsNone(self.problem(self.outside, executable="/usr/bin/python3"))

    def test_the_plugin_inside_the_project(self):
        """Review round 6: a session in ~/.claude holds the plugin, which can't be installed elsewhere."""
        from sdlc_engine.core import port

        plugin = self.mkdir("p/plugins/cache/zouj/zouj-ai-sdlc/0.8.0/lib")
        self.assertEqual(self.problem(plugin), ("engine", plugin, self.proj))
        self.assertIn("Claude Code plugin", port.LOCATION_PROCEDURE)
        self.assertIn("start the session in another directory", port.LOCATION_PROCEDURE)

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


class InProject(RepoCase):
    """A repo `~/p` whose plan waits for approval, holding a copy of the engine at `~/p/lib`; every hook runs in a
    `python3 -I` subprocess, from that copy or from this checkout's `lib/`."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.copy = Path(tmp.name) / "engine"
        for sub in ("lib", "bin", "hooks"):
            shutil.copytree(ROOT / sub, cls.copy / sub, ignore=shutil.ignore_patterns("__pycache__"))

    def setUp(self):
        super().setUp()
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "draft plan")
        self.proj = self.temp_home / "p"
        shutil.copytree(self.root, self.proj, symlinks=True)
        shutil.copytree(self.copy, self.proj, dirs_exist_ok=True)
        stub = self.temp_home / "stub"
        stub.mkdir()
        (stub / "make").write_text(f'#!/bin/sh\necho "$@" >> "{stub}/ran"\n')
        (stub / "make").chmod(0o755)
        self.made = stub / "ran"
        (self.proj / "Makefile").write_text("check:\n\t@true\nformat:\n\t@true\nlint:\n\t@true\n")
        self.env.update(CLAUDE_PROJECT_DIR=str(self.proj), PATH=f"{stub}:/usr/local/bin:/usr/bin:/bin",
                        SDLC_AUDIT_LOG="off")  # fmt: skip
        self.head = git(self.proj, "rev-parse", "HEAD")

    def run_hook(self, module, argv, data, lib=None, env=None):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            f"from sdlc_engine.adapters.{module} import main\n"
            "sys.exit(main(sys.argv[2:]))"
        )
        r = subprocess.run([sys.executable, "-I", "-c", code, str(lib or self.proj / "lib"), *argv],
                           input=json.dumps(data), capture_output=True, text=True, cwd=self.proj, timeout=60,
                           env={**self.env, **(env or {})})  # fmt: skip
        return r.returncode, r.stdout, r.stderr

    def guard_calls(self):
        """name -> (module, argv, payload): each harness's guard calls, all harmless."""
        cwd = str(self.proj)
        patch = "*** Begin Patch\n*** Add File: src/new.py\n+x\n*** End Patch"

        def claude(tool, **ti):
            return {"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": tool, "tool_input": ti}

        def oc(tool, **inp):
            return {"v": 1, "event": "tool", "tool": tool, "input": inp, "codemode": False, "sessionID": "ses_1",
                    "agent": "build", "cwd": cwd}  # fmt: skip

        return {
            "claude files": ("claude_code", ["files"], claude("Write", file_path="src/new.py", content="x\n")),
            "claude read": ("claude_code", ["read"], claude("Read", file_path="README.md")),
            "claude bash": ("claude_code", ["bash"], claude("Bash", command="ls")),
            "codex shell": ("codex", ["pre-tool-use", *VERSION_ARGS], claude("shell", command="ls")),
            "codex apply_patch": ("codex", ["pre-tool-use", *VERSION_ARGS], claude("apply_patch", command=patch)),
            "opencode shell": ("opencode", ["tool", *VERSION_ARGS], oc("shell", command="ls")),
            "opencode write": ("opencode", ["tool", *VERSION_ARGS], oc("write", path="src/new.py", content="x\n")),
            "opencode read": ("opencode", ["tool", *VERSION_ARGS], oc("read", path="README.md")),
        }

    def assertNothingDone(self):
        self.assertEqual(git(self.proj, "rev-parse", "HEAD"), self.head)
        self.assertIn("status: Draft", (self.proj / ".aiops/0001-csv-export/plan.md").read_text())
        self.assertFalse(self.made.exists(), "make ran")


class Adapters(InProject):
    """S4: the three adapters. Guard calls block; the prompt, stop, idle and post-edit hooks warn and do nothing."""

    def test_guard_calls_blocked(self):
        reasons = set()
        for name, (module, argv, data) in self.guard_calls().items():
            with self.subTest(name):
                rc, _, err = self.run_hook(module, argv, data)
                self.assertEqual(rc, 2, err)
                self.assertRegex(err, r"^BLOCKED \[G-FAIL-07\] by [\w-]+: ")
                self.assertIn("('~/p/lib') is inside this project ('~/p')", err)
                self.assertNotIn(str(self.temp_home), err)
                reasons.add(re.sub(r"^BLOCKED \[G-FAIL-07\] by [\w-]+: ", "", err))
        self.assertEqual(len(reasons), 1, reasons)

    def other_hooks(self):
        cwd = str(self.proj)
        prompt = {"hook_event_name": "UserPromptSubmit", "prompt": "Plan Approved 0001", "cwd": cwd}
        edited = {"hook_event_name": "PostToolUse", "tool_name": "Write", "tool_input": {"file_path": "src/app.py"},
                  "cwd": cwd}  # fmt: skip
        return {
            "claude stop-verify": ("claude_code", ["stop-verify"], {"cwd": cwd}),
            "claude post-edit-format": ("claude_code", ["post-edit-format"], edited),
            "codex user-prompt-submit": ("codex", ["user-prompt-submit", *VERSION_ARGS], prompt),
            "codex stop": ("codex", ["stop", *VERSION_ARGS], {"cwd": cwd}),
            "opencode idle": ("opencode", ["idle", *VERSION_ARGS], {"v": 1, "event": "idle", "sessionID": "ses_1", "cwd": cwd}),
        }

    def test_other_hooks_warn(self):
        for name, (module, argv, data) in self.other_hooks().items():
            with self.subTest(name):
                rc, out, err = self.run_hook(module, argv, data)
                self.assertEqual(rc, 0, err)
                lines = (out + err).splitlines()
                self.assertEqual(len(lines), 1, lines)
                self.assertTrue(lines[0].startswith("zouj-ai-sdlc: warning: the engine these guards run ('~/p/lib')"), lines)
                self.assertIn("sdlc repair", lines[0])
                self.assertNothingDone()

    def test_second_stop_stays_first(self):
        for module, argv in (("claude_code", ["stop-verify"]), ("codex", ["stop", *VERSION_ARGS])):
            with self.subTest(module):
                got = self.run_hook(module, argv,{"cwd": str(self.proj), "stop_hook_active": True})
                self.assertEqual(got, (0, "", ""))

    def test_engine_outside_as_before(self):
        for name, (module, argv, data) in self.guard_calls().items():
            with self.subTest(name):
                rc, _, err = self.run_hook(module, argv, data, lib=ROOT / "lib")
                self.assertNotIn("G-FAIL-07", err)
                if any(w in name for w in ("read", "bash", "shell", "claude")):
                    self.assertEqual((rc, err), (0, ""))
                else:  # the gate: the plan isn't approved
                    self.assertIn("G-LOCK-01", err)
        for name, (module, argv, data) in self.other_hooks().items():
            with self.subTest(name):
                rc, out, err = self.run_hook(module, argv, data, lib=ROOT / "lib")
                self.assertEqual(rc, 0, err)
                self.assertNotIn("zouj-ai-sdlc: warning:", out + err)
        self.assertTrue(self.made.exists())
        self.assertIn("status: Approved", (self.proj / ".aiops/0001-csv-export/plan.md").read_text())

    def test_make_dev_exception(self):
        (self.proj / "pyproject.toml").write_text('[project]\nname = "zouj-ai-sdlc"\n')
        module, argv, data = self.guard_calls()["claude bash"]
        self.assertIn("G-FAIL-07", self.run_hook(module, argv, data)[2])
        dev = {"ZOUJ_SDLC_DEV": str(self.proj)}
        for name in ("claude bash", "codex shell", "opencode shell"):
            with self.subTest(name):
                self.assertEqual(self.run_hook(*self.guard_calls()[name], env=dev), (0, "", ""))


class GateGuard(InProject):
    """S5: the plugin's `hooks/engine.sh`, run from the in-project copy: the gate guard blocks, the rest warn."""

    WARNING = "zouj-ai-sdlc: warning: the engine these guards run ('~/p/lib') is inside this project ('~/p')"

    def engine_sh(self, event, data, plugin=None, env=None):
        plugin = plugin or self.proj
        r = subprocess.run([str(plugin / "hooks" / "engine.sh"), event], input=json.dumps(data), text=True, timeout=60,
                           capture_output=True, cwd=self.proj, env={**self.env, **(env or {})})  # fmt: skip
        return r.returncode, r.stdout, r.stderr

    def bash(self, command="ls"):
        return {"hook_event_name": "PreToolUse", "cwd": str(self.proj), "tool_name": "Bash",
                "tool_input": {"command": command}}  # fmt: skip

    def test_pre_bash_and_pre_edit_blocked(self):
        write = {"hook_event_name": "PreToolUse", "cwd": str(self.proj), "tool_name": "Write",
                 "tool_input": {"file_path": "README.md", "content": "x\n"}}  # fmt: skip
        want = ENGINE_TEXT.replace("by guard-files", "by zouj-ai-sdlc")
        for event, data in (("pre-bash", self.bash()), ("pre-edit", write)):
            with self.subTest(event):
                self.assertEqual(self.engine_sh(event, data, plugin=ROOT), (0, "", ""))  # an engine outside
                rc, out, err = self.engine_sh(event, data)
                self.assertEqual((rc, out), (2, ""), err)
                self.assertEqual(err.strip(), want.strip())
        with self.subTest("a repo without .aiops/"):
            git(self.proj, "rm", "-rq", "--cached", ".aiops")
            shutil.rmtree(self.proj / ".aiops")
            rc, _, err = self.engine_sh("pre-bash", self.bash())
            self.assertEqual(rc, 2, err)
            self.assertIn("BLOCKED [G-FAIL-07] by zouj-ai-sdlc:", err)

    def test_make_dev_exception(self):
        (self.proj / "pyproject.toml").write_text('[project]\nname = "zouj-ai-sdlc"\n')
        self.assertEqual(self.engine_sh("pre-bash", self.bash())[0], 2)
        self.assertEqual(self.engine_sh("pre-bash", self.bash(), env={"ZOUJ_SDLC_DEV": str(self.proj)}), (0, "", ""))

    def test_codex_in_process_gate(self):
        """The gate guard run in-process gets its session root from the adapter (`_SESSION_ROOT`), not the environment
        or the payload's cwd."""
        from sdlc_engine.adapters import codex

        os.environ.pop("CLAUDE_PROJECT_DIR", None)
        os.environ["HOME"] = str(self.temp_home)
        data = {**self.bash(), "cwd": str(self.root)}
        with mock.patch.object(engine_roots, "engine_dir", lambda: str(self.proj / "lib")):
            status, message = codex._gate("pre-bash", data, str(self.proj))
            self.assertEqual(status, 2, message)
            self.assertIn("BLOCKED [G-FAIL-07] by zouj-ai-sdlc:", message)
            self.assertEqual(codex._gate("pre-bash", data, str(self.root)), (0, ""))

    def test_prompt_never_approves(self):
        data = {"hook_event_name": "UserPromptSubmit", "prompt": "Plan Approved 0001", "cwd": str(self.proj)}
        rc, out, err = self.engine_sh("prompt", data)
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(json.loads(out)["systemMessage"].startswith(self.WARNING), out)
        self.assertNothingDone()
        rc, out, _ = self.engine_sh("prompt", data, plugin=ROOT)
        self.assertEqual(rc, 0)
        self.assertIn("gate OPENED", out)

    def test_session_start_and_post_edit_warn(self):
        cwd = str(self.proj)
        rc, out, err = self.engine_sh("session-start", {"hook_event_name": "SessionStart", "cwd": cwd})
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(list(json.loads(out)), ["systemMessage"])
        self.assertTrue(json.loads(out)["systemMessage"].startswith(self.WARNING), out)
        plan = self.proj / ".aiops/0001-csv-export/plan.md"
        plan.write_text("not a plan\n")  # an engine outside answers G-ART-09
        data = {"hook_event_name": "PostToolUse", "cwd": cwd, "tool_name": "Write", "tool_input": {"file_path": str(plan)}}
        self.assertIn("G-ART-09", self.engine_sh("post-edit", data, plugin=ROOT)[2])
        rc, out, err = self.engine_sh("post-edit", data)
        self.assertEqual((rc, out), (0, ""))
        self.assertTrue(err.startswith(self.WARNING), err)
        self.assertEqual(len(err.splitlines()), 1)


class MakeDevTarget(HomeIsolation, unittest.TestCase):
    """S20: `make dev` is what sets the variable of the exception above, for this checkout only."""

    def setUp(self):
        super().setUp()
        stub = self.temp_home / "stub"
        stub.mkdir()
        self.log = stub / "log.json"
        (stub / "claude").write_text(
            f"#!{sys.executable} -I\nimport json, os, sys\nseen = [sys.argv[1:], os.getenv('ZOUJ_SDLC_DEV')]\n"
            f"json.dump(seen, open({str(self.log)!r}, 'w'))\n"
        )
        (stub / "claude").chmod(0o755)
        self.env = {"PATH": f"{stub}:/usr/local/bin:/usr/bin:/bin", "HOME": str(self.temp_home), "SDLC_AUDIT_LOG": "off"}

    def make(self, *args):
        r = subprocess.run(["make", "--no-print-directory", *args, "dev"], cwd=ROOT, env=self.env, capture_output=True,
                           text=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def hook(self, script, command, dev, *args):
        data = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(ROOT), "session_id": "s"}
        env = {**self.env, "CLAUDE_PROJECT_DIR": str(ROOT), "CLAUDE_PLUGIN_ROOT": str(ROOT)}
        if dev:
            env["ZOUJ_SDLC_DEV"] = dev
        r = subprocess.run(["bash", str(ROOT / "hooks" / script), *args], input=json.dumps(data), cwd=ROOT, text=True,
                           env=env, capture_output=True, timeout=60)  # fmt: skip
        return r.returncode, r.stderr

    def test_recipe(self):
        self.assertEqual(self.make("-n"), f'ZOUJ_SDLC_DEV="{ROOT}" claude --plugin-dir .\n')
        self.assertFalse(self.log.exists())
        self.assertIn('\ndev: ## Start Claude Code with this checkout loaded as the plugin\n'
                      '\tZOUJ_SDLC_DEV="$(CURDIR)" claude --plugin-dir .\n', (ROOT / "Makefile").read_text())  # fmt: skip

    def test_session_allowed_and_agent_inline_refused(self):
        self.make()
        argv, dev = json.loads(self.log.read_text())
        self.assertEqual((argv, dev), (["--plugin-dir", "."], str(ROOT)))
        for script, args in (("guard-bash.sh", ()), ("engine.sh", ("pre-bash",))):
            with self.subTest(script):
                self.assertEqual(self.hook(script, "ls", dev, *args), (0, ""))
                status, err = self.hook(script, "ls", None, *args)  # the same session without `make dev`
                self.assertEqual(status, 2)
                self.assertIn("BLOCKED [G-FAIL-07]", err)
        status, err = self.hook("engine.sh", f"ZOUJ_SDLC_DEV={ROOT} claude --plugin-dir .", dev, "pre-bash")
        self.assertEqual(status, 2)
        self.assertIn("BLOCKED [G-ENV-06]", err)


if __name__ == "__main__":
    unittest.main()
