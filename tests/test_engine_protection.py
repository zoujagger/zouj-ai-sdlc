"""0052 (AC-1, AC-2): G-TOOL-01 protects every engine root on every route.

S3: `ToolCall.engine_roots` and the core rule (`core/rules/files.py`), driven with hand-built ToolCalls in temp trees.
S4: the adapters fill the field (`Routes`, `CorpusTargets`, `Audit`), each harness's adapter run in a `-I` subprocess
from the four install forms (plugin tree, source checkout, virtualenv, wheel). Every test passes its own home (a temp directory), so the developer's real `~/.config/zouj-ai-sdlc/engines` never
decides a result (the plan's Risks)."""

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, VERSION_ARGS, RepoCase
from test_codex_patch import add, patch, update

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

    def test_session_at_home_or_above_is_no_project(self):
        """Review round 1, F-2: a project root of `/`, the home directory or above it (a session started in `~`) is no
        project: it exempts no engine root under it (uv tool, pipx and `pip --user` engines, pyenv interpreters)."""
        for where in (str(self.home), str(self.base), "/"):
            for kind, root in self.roots:
                with self.subTest(project=where, kind=kind):
                    target = f"{root}/sdlc_engine/cli.py"
                    self.assertRule(self.write(target, cwd=where, project_root=where), "G-TOOL-01")
        # a project below the home directory keeps its exemption (the control)
        inner = self.home / "src" / "proj"
        inner.mkdir(parents=True)
        at = dict(cwd=str(inner), project_root=str(inner), engine_roots=(("engine", str(inner / "lib")),))
        self.assertRule(self.write(f"{inner}/lib/sdlc_engine/cli.py", **at), None)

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


# S4: the Claude Code adapter fills the field (Codex and OpenCode through it), run as each harness runs it.
IGNORE = shutil.ignore_patterns("__pycache__", "*.py[cod]")
RUN = ("import sys; sys.path.insert(0, sys.argv[1])\n"
       "from sdlc_engine.adapters.{mod} import main\nsys.exit(main(sys.argv[2:]))")  # fmt: skip
MODULES = {"claude": "claude_code", "codex": "codex", "opencode": "opencode"}
OPS = {"claude": ("write",), "codex": ("add", "update"), "opencode": ("write", "edit")}
BLOCK_RE = re.compile(r"BLOCKED \[(G-[A-Z]+-\d+)\] by [\w-]+: '([^']*)' (.*)\nProcedure: (.*) \(details:")
PLUGIN_TEXT = ("is inside the installed plugin, which the human runs to approve.", "change it through its own repo.")
MARKERS = ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "OPENCODE", "AIOPS_INTENT", "SDLC_HOOK_PROFILE",
           "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "ZOUJ_SDLC_LIB", "SDLC_AUDIT_LOG")  # fmt: skip


def first_unique_line(path):
    text = Path(path).read_text()
    for line in text.splitlines():
        if line.strip() and "'" not in line and text.count(line) == 1:
            return line
    raise AssertionError(f"no unique line in {path}")


def kind_of(rest):
    """The kind a G-TOOL-01 reason names, and the root it shows (None for the plugin)."""
    if rest == PLUGIN_TEXT[0]:
        return "plugin", None
    for kind, (reason, _) in REASONS.items():
        head = reason.split("{root}")[0]
        if rest.startswith(head):
            return kind, re.split(r"[,)]", rest[len(head):], maxsplit=1)[0]
    return None, None


class RouteCase(unittest.TestCase):
    """The four install forms, built once: (a) the plugin tree, (b) a source checkout's lib/ with no marker, (c) a
    virtualenv with the engine in its site-packages, (d) an installed wheel's site/ run with -I."""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        B = cls.base = Path(os.path.realpath(cls._tmp.name))
        plugin = B / "plugin"
        for sub in ("lib", "hooks", "bin"):
            shutil.copytree(ROOT / sub, plugin / sub, ignore=IGNORE)
        (plugin / ".claude-plugin").mkdir()
        shutil.copy2(ROOT / ".claude-plugin" / "plugin.json", plugin / ".claude-plugin" / "plugin.json")
        shutil.copytree(ROOT / "lib", B / "checkout" / "lib", ignore=IGNORE)
        venv = B / "venv"
        subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
        vpy = str(venv / "bin" / "python")
        probe = ("import os, sys, sysconfig; print(os.path.realpath(sysconfig.get_paths()['purelib'])); "
                 "print(os.path.realpath(os.__file__))")  # fmt: skip
        purelib, base_os = subprocess.run([vpy, "-I", "-c", probe], capture_output=True, text=True,
                                          check=True).stdout.split("\n")[:2]  # fmt: skip
        shutil.copytree(ROOT / "lib" / "sdlc_engine", Path(purelib) / "sdlc_engine", ignore=IGNORE)
        shutil.copytree(ROOT / "lib" / "sdlc_engine", B / "wheel" / "site" / "sdlc_engine", ignore=IGNORE)
        own_os = os.path.realpath(os.__file__)
        # form -> (python, import directory, extra environment, {target name: path})
        cls.forms = {}
        for form, py, lib, extra in (("a", sys.executable, plugin / "lib", {"CLAUDE_PLUGIN_ROOT": str(plugin)}),
                                     ("b", sys.executable, B / "checkout" / "lib", {}),
                                     ("c", vpy, Path(purelib), {}),
                                     ("d", sys.executable, B / "wheel" / "site", {})):  # fmt: skip
            pkg = lib / "sdlc_engine"
            targets = {"py": str(pkg / "approvals.py"), "resources": str(pkg / "resources" / "defaults" / "rules"),
                       "prefix": str(venv / "pyvenv.cfg") if form == "c" else own_os}  # fmt: skip
            if form == "c":
                targets["base-prefix"] = base_os  # from sys.base_prefix: never written, the guard refuses first
            cls.forms[form] = (py, str(lib), extra, targets)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def setUp(self):
        self._own = tempfile.TemporaryDirectory()
        self.addCleanup(self._own.cleanup)
        T = Path(os.path.realpath(self._own.name))
        self.home, self.project = T / "home", T / "project"
        (self.home / "bin").mkdir(parents=True)
        (self.project / "src").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.project)], check=True,
                       env={"PATH": "/usr/bin:/bin", "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
        (self.project / ".aiops").mkdir()
        (self.project / ".aiops" / "config.json").write_text(json.dumps({"lock_when_idle": False}) + "\n")
        (self.project / "src" / "app.py").write_text("a = 1\n")
        (self.project / "README.md").write_text("readme\n")
        gitconfig = T / "gitconfig"
        gitconfig.write_text("")
        self.env = {k: v for k, v in os.environ.items() if k not in MARKERS}
        self.env.update(HOME=str(self.home), PATH="/usr/bin:/bin", GIT_CONFIG_GLOBAL=str(gitconfig),
                        GIT_CONFIG_NOSYSTEM="1", SDLC_AUDIT_LOG="off", LANG="C.UTF-8")  # fmt: skip

    def write_record(self, *entries, mode=0o644):
        path = self.home / ".config" / "zouj-ai-sdlc" / "engines"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("zouj-ai-sdlc-engines 1\n" + "".join(f"{e}\n" for e in entries))
        os.chmod(path, mode)
        return path

    def payload(self, harness, op, target, line=None):
        cwd = str(self.project)
        if harness == "claude":
            return ["files"], {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": cwd,
                               "tool_input": {"file_path": target, "content": "x\n"}}  # fmt: skip
        if harness == "codex":
            body = patch(add(target, "x")) if op == "add" else patch(update(target, "@@", f"-{line}", f"+{line}#"))
            return ["pre-tool-use", *VERSION_ARGS], {"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": "apply_patch",
                                      "tool_input": {"command": body}}  # fmt: skip
        inp = ({"filePath": target, "content": "x\n"} if op == "write"
               else {"filePath": target, "oldString": line, "newString": line + "#"})  # fmt: skip
        return ["tool", *VERSION_ARGS], {"v": 1, "event": "tool", "tool": op, "input": inp, "codemode": False, "sessionID": "ses_1",
                          "agent": "build", "cwd": cwd}  # fmt: skip

    def run_adapter(self, form, harness, argv, data, env=None):
        py, lib, extra, _ = self.forms[form]
        env = dict(env or self.env, CLAUDE_PROJECT_DIR=str(self.project), **extra)
        r = subprocess.run([py, "-I", "-c", RUN.format(mod=MODULES[harness]), lib, *argv], input=json.dumps(data),
                           capture_output=True, text=True, env=env, cwd=self.project, timeout=60)  # fmt: skip
        return r.returncode, r.stderr

    def each_op(self, form, target):
        """(harness, op, rc, stderr) for every harness's write forms on `target`: an Add goes to a new file beside it."""
        line = first_unique_line(target) if os.path.isfile(target) else None
        for harness, ops in OPS.items():
            for op in ops:
                path = os.path.join(os.path.dirname(target), "zz_0052_probe.py") if op == "add" else target
                argv, data = self.payload(harness, op, path, line)
                yield (harness, op) + self.run_adapter(form, harness, argv, data)


class Routes(RouteCase):
    def assertKind(self, result, kind, target):
        harness, op, rc, err = result
        m = BLOCK_RE.search(err)
        self.assertEqual(rc, 2, f"{harness} {op}: {err}")
        self.assertIsNotNone(m, f"{harness} {op}: {err}")
        self.assertEqual(m.group(1), "G-TOOL-01", f"{harness} {op}: {err}")
        got, root = kind_of(m.group(3))
        self.assertEqual(got, kind, f"{harness} {op}: {err}")
        if root is not None:
            self.assertTrue(target.startswith(root.rstrip("/") + "/"), (root, target))
        procedure = PLUGIN_TEXT[1] if kind == "plugin" else REASONS[kind][1]
        self.assertEqual(m.group(4), procedure)
        return m.group(1), m.group(3), m.group(4)

    def test_every_form_every_harness(self):
        expected = {"py": "engine", "resources": "plugin", "prefix": "interpreter", "base-prefix": "interpreter"}
        for form in "abcd":
            for name, target in self.forms[form][3].items():
                kind = "plugin" if (form, name) == ("a", "py") else expected[name]
                with self.subTest(form=form, target=name):
                    seen = {self.assertKind(result, kind, target) for result in self.each_op(form, target)}
                    self.assertEqual(len(seen), 1, seen)  # each harness: the same rule id, reason and procedure

    def test_recorded_engine_other_harness(self):
        other = self.base / f"other-{os.getpid()}-{id(self)}"
        (other / "sdlc_engine").mkdir(parents=True)
        self.addCleanup(shutil.rmtree, other, True)
        target = other / "sdlc_engine" / "x.py"
        target.write_text("a = 1\n")
        self.write_record(other)
        seen = {self.assertKind(result, "recorded", str(target)) for result in self.each_op("b", str(target))}
        self.assertEqual(seen, {("G-TOOL-01", REASONS["recorded"][0].format(root=other), REASONS["recorded"][1])})

    def test_a_recorded_virtualenv_other_harness(self):
        """0053 review round 7: its pyvenv.cfg and its bin/ are protected in a session another engine judges."""
        venv = self.base / f"venv-{os.getpid()}-{id(self)}"
        site = venv / "lib" / "python3.12" / "site-packages"
        site.mkdir(parents=True)
        (venv / "bin").mkdir()
        self.addCleanup(shutil.rmtree, venv, True)
        self.write_record(site)
        for name in ("pyvenv.cfg", "bin/python"):
            (venv / name).write_text("a = 1\n")
            with self.subTest(name):
                for result in self.each_op("b", str(venv / name)):
                    self.assertKind(result, "recorded", str(venv / name))

    def decisions(self):
        out = []
        for harness, op, target in (("claude", "write", "src/app.py"), ("codex", "add", "src/new.py"),
                                    ("opencode", "write", "src/app.py"), ("opencode", "edit", "src/app.py")):
            argv, data = self.payload(harness, op, target, "a = 1")
            out.append(self.run_adapter("b", harness, argv, data))
        read = {"hook_event_name": "PreToolUse", "tool_name": "Read", "cwd": str(self.project),
                "tool_input": {"file_path": "README.md"}}  # fmt: skip
        out.append(self.run_adapter("b", "claude", ["read"], read))
        return out

    def test_no_record_as_before(self):
        before = self.decisions()
        self.assertEqual(before, [(0, "")] * 5)
        unrelated = self.base / "unrelated"
        unrelated.mkdir(exist_ok=True)
        self.write_record(unrelated)
        self.assertEqual(self.decisions(), before)

    def test_unreadable_record_blocks_every_guard(self):
        from sdlc_engine.core import errors

        self.write_record(self.base / "unrelated", mode=0o666)
        reason = port.RECORD_REASON.format(reason="group- or world-writable")
        cwd = str(self.project)
        write = {"tool_name": "Write", "tool_input": {"file_path": "src/app.py", "content": "x\n"}}
        bash = {"tool_name": "Bash", "tool_input": {"command": "ls"}}
        calls = [("claude", ["read"], {"tool_name": "Read", "tool_input": {"file_path": "README.md"}}, "guard-read"),
                 ("claude", ["files"], write, "guard-files"), ("claude", ["bash"], bash, "guard-bash"),
                 ("claude", ["deploy"], bash, "guard-deploy"), ("claude", ["tests"], write, "guard-tests"),
                 ("codex", ["pre-tool-use", *VERSION_ARGS], {"tool_name": "shell", "tool_input": {"command": ["ls"]}}, "guard-bash")]
        for harness, argv, data, hook in calls:
            with self.subTest(harness=harness, guard=argv[0]):
                rc, err = self.run_adapter("b", harness, argv, dict(data, hook_event_name="PreToolUse", cwd=cwd))
                self.assertEqual(rc, 2, err)
                expected = port.from_error(errors.EngineRecordUnusable("x", "group- or world-writable"), hook)
                self.assertIn(expected.message(), err)
                self.assertIn(reason, err)
                self.assertNotIn("failed internally", err)


class CorpusTargets(unittest.TestCase):
    def test_no_write_target_under_a_new_root(self):
        """No guard-files or guard-tests corpus target lies under a root that isn't already under the fixture's plugin
        root, on the machine running the suite (WSL's /usr, CI's tool cache): the corpus doesn't depend on where the
        interpreter lives."""
        import guard_corpus
        from sdlc_engine import engine_roots
        from sdlc_engine.core import errors, paths

        entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text())
                   if e["hook"] in ("guard-files", "guard-tests") and isinstance(e.get("payload"), dict)
                   and isinstance(e["payload"].get("tool_input"), dict)]  # fmt: skip
        groups = {}
        for e in entries:
            key = (e["setup"], json.dumps(e.get("lists"), sort_keys=True), json.dumps(e.get("files"), sort_keys=True))
            groups.setdefault(key, []).append(e)
        plugin = os.path.realpath(guard_corpus.SCRIPTS)
        checked = 0
        for (setup, lists, files), group in groups.items():
            fx = guard_corpus.Fixture(setup, json.loads(lists), json.loads(files))
            try:
                new = [(k, r) for k, r in engine_roots.roots(str(fx.home))
                       if not (os.path.realpath(r) + "/").startswith(plugin + "/")]  # fmt: skip
                self.assertTrue(new)  # the interpreter's prefixes at least
                for e in group:
                    ti = fx.fill(e["payload"]["tool_input"])
                    p = ti.get("file_path") or ti.get("notebook_path")
                    if not isinstance(p, str) or not p:
                        continue
                    forms = {os.path.realpath(os.path.join(fx.root, p))}
                    try:
                        forms.add(paths.lexical_path(p, str(fx.root)))
                    except errors.GuardError:
                        pass
                    for t in forms:
                        for kind, r in new:
                            with self.subTest(id=e["id"], root=r):
                                self.assertFalse((t + "/").startswith(os.path.realpath(r).rstrip("/") + "/"))
                    checked += 1
            finally:
                fx.close()
        self.assertGreater(checked, 100)


class Audit(RouteCase):
    def test_roots_not_logged(self):
        """A G-TOOL-01 `interpreter` block in an initialized repo writes one audit line with the keys of a G-TOOL-04
        line; neither a root nor the record's path appears in it (0048's closed forms)."""
        from sdlc_engine import engine_roots

        stdlib = os.path.dirname(os.path.realpath(os.__file__))
        (self.project / "py").symlink_to(stdlib)
        env = {k: v for k, v in self.env.items() if k != "SDLC_AUDIT_LOG"}
        for target, rule in (("py/zz_0052_probe.py", "G-TOOL-01"), (f"{self.home}/bin/tool", "G-TOOL-04")):
            argv, data = self.payload("claude", "write", target)
            rc, err = self.run_adapter("b", "claude", argv, data, env=env)
            self.assertEqual(rc, 2, err)
            self.assertIn(f"[{rule}]", err)
            if rule == "G-TOOL-01":
                self.assertIn("is inside the Python interpreter that runs the engine", err)
        log = (self.project / ".aiops" / "logs" / "audit.jsonl").read_text().splitlines()
        self.assertEqual(len(log), 2, log)
        first, second = (json.loads(x) for x in log)
        self.assertEqual(list(first), list(second))
        self.assertEqual(first["target"], "py/zz_0052_probe.py")
        for _, root in engine_roots.roots(str(self.home)):
            self.assertNotIn(root, log[0])
        self.assertNotIn("zouj-ai-sdlc/engines", log[0])
        self.assertNotIn(stdlib, log[0])


# 0052 spec contract 4: the noun G-TOOL-02 names for each kind (the plugin's text is today's)
NOUNS = {
    "engine": "the engine these guards run",
    "interpreter": "the Python interpreter that runs the engine",
    "recorded": "an engine recorded on this machine",
}


class GateGuard(RepoCase):
    """S5: the gate guard (`check_bash`, `check_edit`, in-process) judges shell writes and edits against the same
    roots as the core rule, `engine_roots.roots` patched to fixture roots outside the project, HOME a temp
    directory."""

    def setUp(self):
        super().setUp()
        self._out = tempfile.TemporaryDirectory()
        self.addCleanup(self._out.cleanup)
        B = self.out = Path(os.path.realpath(self._out.name))
        self.home = B / "home"
        self.engine, self.interp = B / "site", B / "python"
        self.recorded = self.home / ".local" / "share" / "uv" / "tools" / "zouj-ai-sdlc" / "lib"
        for d in (self.home / "bin", self.engine / "sdlc_engine", self.interp / "lib", self.recorded / "sdlc_engine"):
            d.mkdir(parents=True)
        os.environ["HOME"] = str(self.home)
        self.kinds = {"engine": self.engine, "interpreter": self.interp, "recorded": self.recorded}
        self.roots = tuple((k, str(p)) for k, p in self.kinds.items())
        from sdlc_engine import engine_roots

        self.patcher = mock.patch.object(engine_roots, "roots", side_effect=lambda home: self.roots)
        self.roots_mock = self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def bash(self, cmd, cwd=None):
        from sdlc_engine import guards

        return guards.check_bash({"tool_input": {"command": cmd}, "cwd": str(cwd or self.root)})

    def edit(self, path, cwd=None):
        from sdlc_engine import guards

        data = {"tool_name": "Write", "tool_input": {"file_path": str(path), "content": "x"}, "cwd": str(cwd or self.root)}
        return guards.check_edit(data)

    def assertBlocked(self, msg, rule, *needles):
        self.assertIsNotNone(msg)
        self.assertIn(f"BLOCKED [{rule}] by zouj-ai-sdlc:", msg)
        for n in needles:
            self.assertIn(n, msg)

    def uninitialized(self):
        bare = self.out / "bare"
        bare.mkdir()
        subprocess.run(["git", "init", "-q", str(bare)], check=True)
        return bare

    def test_shell_writes_each_kind(self):
        """Shell writes into each kind are G-TOOL-02 with the kind's noun and procedure, in an initialized repo and in
        a repo without `.aiops/` (`gates=False`). The `mv` source is outside the repo: a project source is a write
        the lock judges first (state 1 here)."""
        for where in (self.root, self.uninitialized()):
            for kind, r in self.kinds.items():
                for cmd in (f"echo x >> {r}/sdlc_engine/a.py", f"cp src/app.py {r}/", f"mv {self.out}/x {r}/y",
                            f"rm {r}/z", f"tee {r}/t < /dev/null", f"tar -xf a.tar -C {r}"):  # fmt: skip
                    with self.subTest(where=where.name, kind=kind, cmd=cmd):
                        self.assertBlocked(self.bash(cmd, where), "G-TOOL-02", f"writes into {NOUNS[kind]} (",
                                           REASONS[kind][1])  # fmt: skip

    def test_edit_each_kind(self):
        for kind, r in self.kinds.items():
            target = r / "sdlc_engine" / "approvals.py"
            with self.subTest(kind=kind):
                shown = "~" + str(r)[len(str(self.home)):] if kind == "recorded" else str(r)
                self.assertBlocked(self.edit(target), "G-TOOL-01", f"'{target}' " + REASONS[kind][0].format(root=shown),
                                   REASONS[kind][1])  # fmt: skip

    def test_plugin_unchanged(self):
        msg = self.bash(f"echo x > {ROOT}/lib/x.py", self.uninitialized())
        self.assertBlocked(msg, "G-TOOL-02", "writes into the installed plugin (",
                           "the plugin's code is what the human runs to approve; change it through its own repo.")  # fmt: skip

    def test_in_repo_venv_is_project_code(self):
        venv = self.root / ".venv" / "lib"
        venv.mkdir(parents=True)
        self.roots = (("interpreter", str(self.root / ".venv")),)
        msg = self.bash("echo x > .venv/lib/x.py")
        self.assertIsNotNone(msg)  # judged by the lock as any project file (state 1 here)
        self.assertNotIn("G-TOOL-02", msg)
        self.assertRegex(msg, r"BLOCKED \[G-LOCK-\d+\]")

    def test_unreadable_record(self):
        self.patcher.stop()
        rec = self.home / ".config" / "zouj-ai-sdlc" / "engines"
        rec.parent.mkdir(parents=True)
        rec.write_text("zouj-ai-sdlc-engines 1\n")
        os.chmod(rec, 0o666)
        want = (port.RECORD_REASON.format(reason="group- or world-writable"), port.RECORD_PROCEDURE)
        self.assertBlocked(self.bash("ls", self.uninitialized()), "G-FAIL-05", *want)
        self.assertBlocked(self.edit(self.root / "src" / "app.py"), "G-FAIL-05", *want)
        self.patcher.start()

    def test_session_at_home_or_above_is_no_project(self):
        """Review round 1, F-2: a session root of `/`, the home directory or above it exempts no engine root: shell
        writes into one are G-TOOL-02, edits G-TOOL-01, and a copy into a directory holding one is G-TOOL-04."""
        holder = self.home / "eng"
        (holder / "lib" / "sdlc_engine").mkdir(parents=True)
        opt = self.out / "opt"
        (opt / "eng" / "sdlc_engine").mkdir(parents=True)
        self.roots = self.roots + (("recorded", str(holder / "lib")), ("engine", str(opt / "eng")))
        for session in (self.home, self.out, Path("/")):
            os.environ["CLAUDE_PROJECT_DIR"] = str(session)
            for kind, r in self.kinds.items():
                with self.subTest(session=str(session), kind=kind):
                    self.assertBlocked(self.bash(f"echo x >> {r}/sdlc_engine/a.py"), "G-TOOL-02",
                                       f"writes into {NOUNS[kind]} (")  # fmt: skip
                    self.assertBlocked(self.edit(r / "sdlc_engine" / "approvals.py"), "G-TOOL-01")
            for parent in (holder, opt):
                if session == self.home and parent == opt:
                    continue  # opt is outside the home directory: never project code under a session at ~
                with self.subTest(session=str(session), holder=str(parent)):
                    self.assertBlocked(self.bash(f"cp -r src {parent}/"), "G-TOOL-04",
                                       "is part of what runs when the human approves")  # fmt: skip

    def test_roots_once_per_call(self):
        out = self.out / "o"
        targets = " ".join(str(out / f"t{i}") for i in range(10))
        self.assertIsNone(self.bash(f"tee {targets} < /dev/null", self.uninitialized()))
        self.assertEqual(self.roots_mock.call_count, 1)

    def test_in_engine_takes_no_repo_root(self):
        """Review round 1 (maintainability): the project is the session root, so `_in_engine` takes no cwd's repo
        root, which it would only ignore."""
        import inspect

        from sdlc_engine import guards

        self.assertEqual(list(inspect.signature(guards._in_engine).parameters), ["target", "cwd", "roots"])


def _repo(path, lock=False):
    """A git repo at `path` with `.aiops/` (lock_when_idle off, so the lock never decides) and `lib/`."""
    (path / "lib").mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    (path / ".aiops").mkdir(exist_ok=True)
    (path / ".aiops" / "config.json").write_text(json.dumps({"profile": "solo", "lock_when_idle": lock}) + "\n")
    return path


class SessionRoot(RepoCase):
    """S6 (flag 1): the gate guard's project-code exemption keys on the session root (`CLAUDE_PROJECT_DIR`, else the
    cwd's repo), so a `cd` into an engine checkout outside the session doesn't make that engine project code."""

    bash, edit, assertBlocked = GateGuard.bash, GateGuard.edit, GateGuard.assertBlocked

    def setUp(self):
        super().setUp()
        self._out = tempfile.TemporaryDirectory()
        self.addCleanup(self._out.cleanup)
        B = self.out = Path(os.path.realpath(self._out.name))
        self.home = B / "home"
        (self.home / "bin").mkdir(parents=True)
        os.environ["HOME"] = str(self.home)
        self.checkout = _repo(B / "checkout")
        (self.checkout / "lib" / "sdlc_engine").mkdir()
        self.plugin = _repo(B / "plugin")
        self.roots = (("engine", str(self.checkout / "lib")),)
        from sdlc_engine import engine_roots
        from sdlc_engine.guards import commands, paths

        for p in (mock.patch.object(engine_roots, "roots", side_effect=lambda home: self.roots),
                  mock.patch.object(commands, "PLUGIN_ROOT", self.plugin),
                  mock.patch.object(paths, "PLUGIN_ROOT", self.plugin)):  # fmt: skip
            p.start()
            self.addCleanup(p.stop)

    def test_cd_into_engine_checkout_is_not_project_code(self):
        os.environ["CLAUDE_PROJECT_DIR"] = str(self.root)
        for where, target, rule2, rule1 in (
            (self.checkout, "lib/sdlc_engine/a.py", f"writes into {NOUNS['engine']} (", REASONS["engine"][1]),
            (self.plugin, "lib/x.py", "writes into the installed plugin (", "is inside the installed plugin"),
        ):
            with self.subTest(where=where.name):
                self.assertBlocked(self.bash(f"echo x > {target}", where), "G-TOOL-02", rule2)
                self.assertBlocked(self.edit(where / target, where), "G-TOOL-01", rule1)

    def test_session_checkout_is_project_code(self):
        for where, target in ((self.checkout, "lib/sdlc_engine/a.py"), (self.plugin, "lib/x.py")):
            os.environ["CLAUDE_PROJECT_DIR"] = str(where)
            with self.subTest(where=where.name):
                self.assertIsNone(self.bash(f"echo x > {target}", where))
                self.assertIsNone(self.edit(where / target, where))

    def test_holds_a_root(self):
        bare = self.out / "bare"
        bare.mkdir()
        subprocess.run(["git", "init", "-q", str(bare)], check=True)
        parent = self.out / "opt" / "tools"
        (parent / "rec" / "sdlc_engine").mkdir(parents=True)
        self.roots = (("recorded", str(parent / "rec")), ("interpreter", str(bare / ".venv")))
        (bare / ".venv" / "lib").mkdir(parents=True)
        (bare / "a.tar").write_bytes(b"")
        for cmd in (f"cp -r src {parent}/", f"tar -xf a.tar -C {parent}"):
            with self.subTest(cmd=cmd):
                self.assertBlocked(self.bash(cmd, bare), "G-TOOL-04", "is part of what runs when the human approves")
        for cmd in (f"cp -r src {bare}/", f"tar -xf a.tar -C {bare}"):  # the parent of project code: not for that
            with self.subTest(cmd=cmd):
                msg = self.bash(cmd, bare)
                self.assertTrue(msg is None or "G-TOOL-04" not in msg, msg)

    def test_codex_session_root_from_payload(self):
        """The residual flag 1 names: Codex has no `CLAUDE_PROJECT_DIR`, so its session root is the payload's `cwd`'s
        repo, as today. The adapter runs from the checkout's own engine copy, so that copy is the `engine` root."""
        shutil.copytree(ROOT / "lib" / "sdlc_engine", self.checkout / "lib" / "sdlc_engine", ignore=IGNORE,
                        dirs_exist_ok=True)  # fmt: skip
        shutil.copy2(ROOT / "pyproject.toml", self.checkout)  # 0053: such a checkout judges itself only as `make dev`
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "LANG": "C.UTF-8", "SDLC_AUDIT_LOG": "off",
               "ZOUJ_SDLC_DEV": str(self.checkout), "GIT_CONFIG_GLOBAL": str(self.gitconfig), "GIT_CONFIG_NOSYSTEM": "1"}  # fmt: skip
        target = str(self.checkout / "lib" / "sdlc_engine" / "zz_0052_probe.py")
        for tool, inp in (("shell", {"command": ["bash", "-lc", "echo x > lib/sdlc_engine/zz_0052_probe.py"]}),
                          ("apply_patch", {"command": patch(add(target, "x"))})):  # fmt: skip
            data = {"hook_event_name": "PreToolUse", "cwd": str(self.checkout), "tool_name": tool, "tool_input": inp}
            with self.subTest(tool=tool):
                r = subprocess.run([sys.executable, "-I", "-c", RUN.format(mod="codex"), str(self.checkout / "lib"),
                                    "pre-tool-use", *VERSION_ARGS], input=json.dumps(data), capture_output=True, text=True, env=env,
                                   cwd=self.checkout, timeout=60)  # fmt: skip
                self.assertEqual(r.returncode, 0, r.stderr)


class AdapterSessionRoot(RepoCase):
    """Review round 1, F-1: Codex and OpenCode run the gate guard in-process with no `CLAUDE_PROJECT_DIR`; it judges
    with the adapter's project root (the payload's `cwd`'s repo), not the repo of the directory a command `cd`s to.
    The payload's cwd is the project; each command leaves it before writing into an engine root outside it."""

    def setUp(self):
        super().setUp()
        self._out = tempfile.TemporaryDirectory()
        self.addCleanup(self._out.cleanup)
        B = self.out = Path(os.path.realpath(self._out.name))
        self.home = B / "home"
        (self.home / "bin").mkdir(parents=True)
        os.environ["HOME"] = str(self.home)
        os.environ["SDLC_AUDIT_LOG"] = "off"
        self.site = B / "opt" / "eng" / "lib"  # an engine directory outside the project (ZOUJ_SDLC_LIB)
        self.user = self.home / ".local" / "lib" / "python3" / "site-packages"  # a `pip --user` engine under ~
        self.checkout = _repo(B / "checkout")  # an engine checkout, a repo of its own
        for d in (self.site, self.user, self.checkout / "lib"):
            (d / "sdlc_engine").mkdir(parents=True, exist_ok=True)
        self.roots = (("engine", str(self.site)), ("recorded", str(self.user)),
                      ("recorded", str(self.checkout / "lib")))  # fmt: skip
        from sdlc_engine import engine_roots

        p = mock.patch.object(engine_roots, "roots", side_effect=lambda home: self.roots)
        p.start()
        self.addCleanup(p.stop)

    def commands(self):
        user_rel = str(self.user)[len(str(self.home)) + 1:]
        return (
            ("cd /", f"cd / && echo x >> {str(self.site)[1:]}/sdlc_engine/approvals.py", "engine"),
            ("cd ~", f"cd ~ && echo x >> {user_rel}/sdlc_engine/approvals.py", "recorded"),
            ("cd checkout", f"cd {self.checkout} && echo x >> lib/sdlc_engine/approvals.py", "recorded"),
        )

    def each_harness(self, cmd):
        from sdlc_engine.adapters import codex, opencode

        cwd = str(self.root)
        yield "codex", lambda: codex._pre_tool_use({"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": "shell",
                                                    "tool_input": {"command": ["bash", "-lc", cmd]}})  # fmt: skip
        yield "opencode", lambda: opencode._tool({"tool": "shell", "input": {"command": cmd}, "cwd": cwd})

    def test_cd_out_of_the_project_still_refused(self):
        for name, cmd, kind in self.commands():
            for harness, call in self.each_harness(cmd):
                with self.subTest(cmd=name, harness=harness):
                    with self.assertRaises(Exception) as caught:
                        call()
                    message = getattr(caught.exception, "message", str(caught.exception))
                    self.assertIn("BLOCKED [G-TOOL-02] by zouj-ai-sdlc:", message)
                    self.assertIn(f"writes into {NOUNS[kind]} (", message)
                self.assertNotIn("CLAUDE_PROJECT_DIR", os.environ)  # nothing set for the call is left behind

    def test_session_is_the_payload_repo(self):
        """The adapter's root, not a `cd`: run from the checkout itself, its engine is project code, as before."""
        from sdlc_engine.adapters import codex

        cmd = "echo x >> lib/sdlc_engine/approvals.py"
        codex._pre_tool_use({"hook_event_name": "PreToolUse", "cwd": str(self.checkout), "tool_name": "shell",
                             "tool_input": {"command": ["bash", "-lc", cmd]}})  # fmt: skip


class NoPathJoin(unittest.TestCase):
    """S7 (contract 8): `_protect_engine` is gone. The `engine` root covers the Codex and OpenCode routes, so neither
    adapter joins the engine's directory to PATH: the PATH the guards judge with is the call's own, byte-equal."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        self.project = Path(os.path.realpath(self._tmp.name)) / "project"
        (self.project / "src").mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        os.environ["PATH"] = "/usr/bin:/bin"

    def seen(self, module, names, call):
        """The PATH each judging function of `module` named in `names` sees, the judgments themselves stubbed."""
        seen = []
        patches = [mock.patch.object(module, n, side_effect=lambda *a, **k: seen.append(os.environ.get("PATH")))
                   for n in names]  # fmt: skip
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        call()
        for p in patches:
            p.stop()
        return seen

    def test_path_unchanged(self):
        from sdlc_engine.adapters import codex, opencode

        cwd = str(self.project)
        before = os.environ["PATH"]
        calls = (
            ("codex shell", codex, ("_judge_shell", "_judge_patch"), lambda: codex._pre_tool_use(
                {"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": "shell",
                 "tool_input": {"command": ["ls"]}})),
            ("codex apply_patch", codex, ("_judge_patch",), lambda: codex._pre_tool_use(
                {"hook_event_name": "PreToolUse", "cwd": cwd, "tool_name": "apply_patch",
                 "tool_input": {"command": patch(add("src/new.py", "x"))}})),
            ("opencode write", codex, ("_judge_write",), lambda: opencode._tool(
                {"tool": "write", "input": {"filePath": "src/app.py", "content": "x\n"}, "cwd": cwd})),
        )
        for name, module, names, call in calls:
            with self.subTest(call=name):
                seen = self.seen(module, names, call)
                self.assertTrue(seen, name)  # the judgment was reached
                self.assertEqual(seen, [before] * len(seen))
                self.assertEqual(os.environ["PATH"], before)


TOOLCHAIN_LIST = ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "toolchain-paths"
# S8 (spec contract 6): the five lines, each with its reason, in this order
TOOLCHAIN_ADDED = (
    ("*/.config/zouj-ai-sdlc", "engines record directory (every call protects the engines it lists)"),
    ("*/.config/zouj-ai-sdlc/*", "engines record (every call protects the engines it lists)"),
    ("*/.local/share/uv/*", "uv tools and uv-managed Pythons (an engine and its interpreter)"),
    ("*/.pyenv/versions/*", "pyenv Pythons (an engine's interpreter)"),
    ("*/.local/share/pipx/*", "pipx virtualenvs (an engine and its interpreter)"),
    # 0053 S10: an engine under a Homebrew prefix is recorded without asking, so the agent's writes there are refused
    ("/opt/homebrew/*", "Homebrew prefix (an engine and its interpreter)"),
    ("/usr/local/Cellar/*", "Homebrew prefix (an engine and its interpreter)"),
    ("/home/linuxbrew/.linuxbrew/*", "Homebrew prefix (an engine and its interpreter)"),
    ("*/.linuxbrew/*", "Homebrew prefix (an engine and its interpreter)"),
)
# every glob the list held before S8 (0051's file); none may go
TOOLCHAIN_BEFORE = (
    "*/.gitconfig", "*/.config/git/*", "*/.bashrc", "*/.bash_aliases", "*/.bash_logout", "*/.bash_profile",
    "*/.bash_login", "*/.profile", "*/.zshrc", "*/.zshenv", "*/.zprofile", "*/.config/fish/*", "*/.local/bin/*",
    "*/.claude/plugins/*", "*/.claude/settings.json", "*/.config/opencode/*", "*/opencode.json", "*/opencode.jsonc",
    "*/.opencode", "*/.opencode/*",
)  # fmt: skip


class Toolchain(RepoCase):
    """S8 (AC-2, contract 6): the engines record, its directory and the uv, pyenv and pipx install directories are
    toolchain paths, so Edit/Write and shell writes there are G-TOOL-04 in every repo. HOME is a temp directory with
    no record."""

    def setUp(self):
        super().setUp()
        self._out = tempfile.TemporaryDirectory()
        self.addCleanup(self._out.cleanup)
        B = self.out = Path(os.path.realpath(self._out.name))
        self.home = B / "home"
        (self.home / "bin").mkdir(parents=True)
        os.environ["HOME"] = str(self.home)
        h = self.home
        # target -> the reason of the entry that matches it
        self.targets = {
            h / ".config" / "zouj-ai-sdlc" / "engines": TOOLCHAIN_ADDED[1][1],
            h / ".config" / "zouj-ai-sdlc" / "new": TOOLCHAIN_ADDED[1][1],
            h / ".config" / "zouj-ai-sdlc": TOOLCHAIN_ADDED[0][1],
            h / ".local" / "share" / "uv" / "tools" / "zouj-ai-sdlc" / "bin" / "sdlc": TOOLCHAIN_ADDED[2][1],
            h / ".pyenv" / "versions" / "3.12.1" / "bin" / "python3": TOOLCHAIN_ADDED[3][1],
            h / ".local" / "share" / "pipx" / "venvs" / "zouj-ai-sdlc" / "x": TOOLCHAIN_ADDED[4][1],
        }

    def uninitialized(self):
        bare = self.out / "bare"
        bare.mkdir(exist_ok=True)
        subprocess.run(["git", "init", "-q", str(bare)], check=True)
        return bare

    def run_files(self, target, project):
        import io

        from sdlc_engine.adapters import claude_code

        data = {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(project),
                "tool_input": {"file_path": str(target), "content": "x\n"}}  # fmt: skip
        env = {"HOME": str(self.home), "CLAUDE_PROJECT_DIR": str(project), "SDLC_AUDIT_LOG": "off"}
        err = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(data))), mock.patch.object(sys, "stderr", err), \
                mock.patch.dict(os.environ, env):  # fmt: skip
            rc = claude_code.main(["files"])
        return rc, err.getvalue()

    def test_edit_write_refused(self):
        for project in (self.root, self.uninitialized()):
            for target, reason in self.targets.items():
                with self.subTest(project=project.name, target=str(target)):
                    rc, err = self.run_files(target, project)
                    self.assertEqual(rc, 2, err)
                    self.assertIn("BLOCKED [G-TOOL-04] by guard-files:", err)
                    self.assertIn(f"is part of what runs when the human approves ({reason}).", err)

    def test_shell_writes_refused(self):
        from sdlc_engine import guards

        for project in (self.root, self.uninitialized()):
            for target in self.targets:
                with self.subTest(project=project.name, target=str(target)):
                    msg = guards.check_bash({"tool_input": {"command": f"echo x > {target}"}, "cwd": str(project)})
                    self.assertIsNotNone(msg)
                    self.assertIn("BLOCKED [G-TOOL-04] by zouj-ai-sdlc:", msg)
                    self.assertIn(f"'{target}' is part of what runs when the human approves", msg)
        for target in self.targets:  # the safety check alone, as in a repo without `.aiops/`
            with self.subTest(gates=False, target=str(target)):
                msg, _ = guards._write_safety_problem(str(target), ["echo", "x"], str(self.root), self.root, False)
                self.assertIsNotNone(msg)
                self.assertIn("BLOCKED [G-TOOL-04]", msg)

    def test_homebrew_listed(self):
        """0053 S10 (contract 6, flag 3)."""
        from sdlc_engine import guards

        for target in ("/opt/homebrew/lib/x.py", "/usr/local/Cellar/python/3/x.py", "/home/linuxbrew/.linuxbrew/lib/x.py",
                       self.home / ".linuxbrew" / "lib" / "x.py"):  # fmt: skip
            with self.subTest(target=str(target)):
                rc, err = self.run_files(target, self.root)
                self.assertEqual(rc, 2, err)
                msg = guards.check_bash({"tool_input": {"command": f"echo x > {target}"}, "cwd": str(self.root)}) or ""
                if str(target).startswith(sys.base_prefix + "/"):  # /usr/local under a system Python: refused earlier
                    self.assertRegex(err, r"BLOCKED \[G-TOOL-0[14]\] by guard-files:")
                    self.assertRegex(msg, r"BLOCKED \[G-TOOL-0[24]\] by zouj-ai-sdlc:")
                    continue
                self.assertIn("BLOCKED [G-TOOL-04] by guard-files:", err)
                self.assertIn("(Homebrew prefix (an engine and its interpreter)).", err)
                self.assertIn("BLOCKED [G-TOOL-04] by zouj-ai-sdlc:", msg)

    def test_list_lines(self):
        entries = [ln.split(" ", 1) for ln in TOOLCHAIN_LIST.read_text().splitlines() if ln and not ln.startswith("#")]
        globs = [e[0] for e in entries]
        for glob, reason in TOOLCHAIN_ADDED:
            with self.subTest(glob=glob):
                self.assertIn([glob, reason], entries)
                self.assertLessEqual(glob.count("*"), 2)
        for glob in TOOLCHAIN_BEFORE + _opencode_toolchain_globs():
            self.assertIn(glob, globs)
        self.assertEqual([g for g in globs if g not in TOOLCHAIN_BEFORE], [g for g, _ in TOOLCHAIN_ADDED])
        self.assertIn("engines record", "".join(ln for ln in TOOLCHAIN_LIST.read_text().splitlines()[:3]))


SHIPPED_LISTS = ("protected-paths", "secret-paths", "toolchain-paths", "readonly-exempt")


class ShippedLists(RepoCase):
    """S9 (AC-3, contract 7): a shipped list `machine.globs` reads that is missing, a link or not a regular file
    blocks the gate guard's call with G-FAIL-06 naming the list, and ends a CLI command with exit 1, writing nothing.
    Each fault goes into a temp copy of `lib/`, `bin/sdlc` and `pyproject.toml` (copied here), never into this checkout's lists; HOME is
    a temp directory with no record."""

    @classmethod
    def setUpClass(cls):
        cls._copy = tempfile.TemporaryDirectory()
        cls.copy = Path(os.path.realpath(cls._copy.name))
        shutil.copytree(ROOT / "lib", cls.copy / "lib", ignore=IGNORE)
        (cls.copy / "bin").mkdir()
        shutil.copy2(ROOT / "bin" / "sdlc", cls.copy / "bin" / "sdlc")
        shutil.copy2(ROOT / "pyproject.toml", cls.copy / "pyproject.toml")  # the checkout form reads its version
        cls.defaults = cls.copy / "lib" / "sdlc_engine" / "resources" / "defaults"

    @classmethod
    def tearDownClass(cls):
        cls._copy.cleanup()

    def setUp(self):
        super().setUp()
        self._out = tempfile.TemporaryDirectory()
        self.addCleanup(self._out.cleanup)
        B = self.out = Path(os.path.realpath(self._out.name))
        self.home = B / "home"
        (self.home / "bin").mkdir(parents=True)
        (B / "outside").mkdir()
        self.cenv = dict(self.env, HOME=str(self.home), CLAUDE_PROJECT_DIR=str(self.root), SDLC_AUDIT_LOG="off")

    def fault(self, name, shape):
        """Put `shape` (missing, link, directory) in place of the copy's list `name`; returns the restore."""
        path = self.defaults / name
        saved = self.out / f"saved-{name}"
        shutil.move(str(path), str(saved))

        def restore():
            if path.is_symlink() or path.is_file():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
            shutil.move(str(saved), str(path))

        if shape == "link":
            empty = self.out / f"empty-{name}"
            empty.write_text("")
            os.symlink(empty, path)
        elif shape == "directory":
            path.mkdir()
        return restore

    def run_copy(self, *args, stdin="", env=None):
        return subprocess.run([sys.executable, "-I", str(self.copy / "bin" / "sdlc"), *args], input=stdin,
                              capture_output=True, text=True, cwd=self.root, env=env or self.cenv,
                              timeout=60)  # fmt: skip

    def pre_bash(self, cmd):
        return self.run_copy("hook", "pre-bash", stdin=json.dumps({"tool_input": {"command": cmd},
                                                                    "cwd": str(self.root)}))  # fmt: skip

    def pre_edit(self, rel):
        data = {"tool_name": "Write", "tool_input": {"file_path": str(self.root / rel), "content": "x\n"},
                "cwd": str(self.root)}  # fmt: skip
        return self.run_copy("hook", "pre-edit", stdin=json.dumps(data))

    def state_3(self):
        from helpers import INTENT, PLAN, SPEC

        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)

    def assertListRefused(self, r, name):
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(f"BLOCKED [G-FAIL-06] by zouj-ai-sdlc: the pattern list '{name}' can't be used, so the guard "
                      "fails closed.", r.stderr)  # fmt: skip
        self.assertIn(port.LIST_PROCEDURE.format(name=name), r.stderr)

    def each_shape(self, name, call):
        for shape in ("missing", "link", "directory"):
            with self.subTest(list=name, shape=shape):
                restore = self.fault(name, shape)
                try:
                    self.assertListRefused(call(), name)
                finally:
                    restore()

    def test_secret_paths(self):
        self.each_shape("secret-paths", lambda: self.pre_bash(f"echo x > {self.out / 'outside' / 'f'}"))

    def test_toolchain_paths(self):
        self.each_shape("toolchain-paths", lambda: self.pre_bash(f"echo x > {self.out / 'outside' / 'f'}"))

    def test_protected_paths(self):
        self.to_execution()  # code writable, so only the protected list decides
        self.each_shape("protected-paths", lambda: self.pre_bash("echo x > .github/workflows/aiops-gates.yml"))

    def test_readonly_exempt(self):
        self.state_3()
        self.each_shape("readonly-exempt", lambda: self.pre_edit("src/app.py"))

    def test_project_list_missing_means_none(self):
        from sdlc_engine import guards, machine

        self.to_execution()
        for name in SHIPPED_LISTS:
            with self.subTest(list=name):
                self.assertFalse((self.root / ".aiops" / "config" / name).exists())
                shipped = machine.ASSETS / "defaults" / name
                want = [(g, r.strip()) for g, _, r in (ln.strip().partition(" ") for ln in
                                                       shipped.read_text().splitlines()) if g and not
                        g.startswith("#")]  # fmt: skip
                self.assertEqual(machine.globs(self.root, name), want)
        msg = guards.check_bash({"tool_input": {"command": "echo x > .github/workflows/aiops-gates.yml"},
                                 "cwd": str(self.root)})  # fmt: skip
        self.assertIn("BLOCKED [G-FILE-01]", msg or "")
        self.assertIsNone(guards.check_bash({"tool_input": {"command": "echo x > src/app.py"}, "cwd": str(self.root)}))

    def test_cli_exit_1_writes_nothing(self):
        r = self.run_copy("init")  # the human's init, the lists intact, so the scaffold files exist
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.addCleanup(self.fault("protected-paths", "missing"))

        def snapshot():
            return {str(p): (p.read_bytes() if p.is_file() else None) for p in sorted(self.root.rglob("*"))}

        before = snapshot()
        r = self.run_copy("init", "--force", env=dict(self.cenv, CLAUDECODE="1"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "sdlc: the pattern list 'protected-paths' can't be used: missing. Procedure: "
                                   "reinstall or repair the engine.\n")  # fmt: skip
        self.assertEqual(r.stdout, "")
        self.assertEqual(snapshot(), before)

    def test_package_lists_present(self):
        from sdlc_engine import machine

        for name in SHIPPED_LISTS:
            with self.subTest(list=name):
                st = os.lstat(machine.ASSETS / "defaults" / name)
                self.assertTrue(stat.S_ISREG(st.st_mode), name)


RULES_FILE = ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "rules"
KIND_NOUNS = ("the installed plugin", "the engine these guards run", "the Python interpreter that runs the engine",
              "an engine recorded on this machine")  # fmt: skip


class Registry(unittest.TestCase):
    """0052 S11 (AC-1, AC-3, AC-4): the registry titles (contracts 3 and 4) and what `sdlc why` prints for the new
    kinds, the engines record and G-GATE-07's narrowing, read through `bin/sdlc` in a subprocess."""

    def why(self, rid):
        r = subprocess.run([sys.executable, "-I", str(ROOT / "bin" / "sdlc"), "why", rid], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return " ".join(r.stdout.split())

    def titles(self):
        out = {}
        for line in RULES_FILE.read_text().splitlines():
            if line.startswith("G-"):
                rid, _cls, _stage, summary = line.split(" ", 3)
                out[rid] = summary
        return out

    def test_titles(self):
        t = self.titles()
        self.assertEqual(t["G-TOOL-01"],
                         "editing the engine, its interpreter, a recorded engine or the installed plugin")
        self.assertEqual(t["G-TOOL-02"],
                         "a shell write into the engine, its interpreter, a recorded engine or the installed plugin")

    def test_tool_rules_name_every_kind(self):
        for rid in ("G-TOOL-01", "G-TOOL-02"):
            text = self.why(rid)
            for noun in KIND_NOUNS:
                with self.subTest(rule=rid, kind=noun):
                    self.assertIn(noun, text)

    def test_fail_05_names_the_record(self):
        text = self.why("G-FAIL-05")
        self.assertIn("~/.config/zouj-ai-sdlc/engines", text)
        self.assertIn("zouj-ai-sdlc-engines 1", text)

    def test_fail_06_names_the_gate_guard_and_cli(self):
        text = self.why("G-FAIL-06")
        self.assertIn("gate guard", text)
        self.assertIn("exits 1", text)

    def test_gate_07_names_the_in_project_copy_rule(self):
        text = self.why("G-GATE-07")
        self.assertIn("inside the session's project", text)
        self.assertIn("lib/sdlc_engine/", text)
        self.assertIn("-m sdlc_engine", text)


def _opencode_toolchain_globs():
    from test_opencode_protection import Toolchain as OpenCodeToolchain

    return tuple(OpenCodeToolchain.GLOBS)


if __name__ == "__main__":
    unittest.main()
