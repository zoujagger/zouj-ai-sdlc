"""0039 S3, S5 (spec R-1 to R-3, R-5 to R-7, R-18): the Codex adapter decides as Claude Code's hooks do.

Each Codex call is compared with the Claude Code hooks that run for the same tool (`hooks/hooks.json`), in their
order: for a shell command guard-bash, guard-deploy and `engine.sh pre-bash` (the gate); for an MCP tool
guard-deploy. The Codex side runs the adapter alone, as the launcher runs it.
"""

import io
import json
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import re
import shutil
import tempfile

from helpers import INTENT, PLAN, ROOT, SPEC, VERSION_ARGS, HomeIsolation, PlacedEngine, RepoCase, git

import guard_corpus

LIB = ROOT / "lib"
PAYLOADS = ROOT / "tests" / "fixtures" / "codex-payloads"
CODEX = (
    "import sys; sys.path.insert(0, sys.argv[1])\n"
    "from sdlc_engine.adapters.codex import main\n"
    "sys.exit(main(sys.argv[2:]))"
)
# Claude Code's PreToolUse hooks per tool (hooks/hooks.json), in order: (script, argument).
CLAUDE_CHAIN = {
    "Bash": (("guard-bash.sh", None), ("guard-deploy.sh", None), ("engine.sh", "pre-bash")),
    "mcp": (("guard-deploy.sh", None),),
}


def payload(name):
    """A documentation fixture, without its `source` note (which only the fixture carries)."""
    data = json.loads((PAYLOADS / name).read_text())
    data.pop("source")
    return data


def codex_env(fx):
    return {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home), "LANG": "C.UTF-8"}


def run_codex(fx, event, data, raw=None, env=None):
    stdin = raw if raw is not None else json.dumps(fx.fill(data))
    r = subprocess.run([sys.executable, "-I", "-c", CODEX, str(LIB), event, *VERSION_ARGS],
                       input=stdin, capture_output=True,
                       text=True, env=env or codex_env(fx), cwd=fx.root, timeout=60)
    return r.returncode, fx.unfill(r.stderr), r.stdout


def run_claude(fx, chain, data):
    """The first block of Claude Code's hooks for this call, else an allow."""
    env = {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home),
           "CLAUDE_PROJECT_DIR": str(fx.root), "CLAUDE_PLUGIN_ROOT": str(ROOT), "LANG": "C.UTF-8"}
    stdin = json.dumps(fx.fill(data))
    for script, arg in CLAUDE_CHAIN[chain]:
        r = subprocess.run(["bash", str(ROOT / "hooks" / script), *([arg] if arg else [])], input=stdin,
                           capture_output=True, text=True, env=env, cwd=fx.root, timeout=60)
        if r.returncode != 0:
            return r.returncode, fx.unfill(r.stderr)
    return 0, ""


def bash_cases(n=40):
    """n guard-bash corpus entries, spread over the corpus (blocks and allows, both setups)."""
    entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text())
               if e["hook"] == "guard-bash" and isinstance((e.get("payload") or {}).get("tool_input"), dict)
               and isinstance(e["payload"]["tool_input"].get("command"), str) and "lists" not in e]
    step = max(1, len(entries) // n)
    return entries[::step][:n]


class Contract(unittest.TestCase):
    def test_contract(self):
        from sdlc_engine.adapters import blocking_capable, codex
        from sdlc_engine.core import contracts

        self.assertIsInstance(codex, contracts.HarnessAdapter)
        self.assertEqual(set(codex.HOOKS), {"pre-tool-use", "user-prompt-submit", "stop"})
        self.assertTrue(blocking_capable(codex.CAPABILITIES, "pre-tool-use"))
        for event in ("user-prompt-submit", "stop", "unknown"):
            self.assertFalse(blocking_capable(codex.CAPABILITIES, event))

    def test_to_call(self):
        from sdlc_engine.adapters import codex

        call = codex.to_call("bash", {"tool_name": "shell", "cwd": "/repo", "tool_input": {"command": ["ls"]}},
                             "", {"HOME": "/h", "PATH": "/usr/bin"})
        self.assertEqual((call.action, call.content, call.cwd, call.hook), ("shell", "ls", "/repo", "guard-bash"))

    def test_no_renderer_import(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters import codex; "
                "bad = [m for m in ('sdlc_engine.canonical', 'sdlc_engine.projections') if m in sys.modules]; "
                "assert not bad, bad")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(LIB)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Shell(unittest.TestCase):
    def compare(self, entry, tool, command):
        fx = guard_corpus.Fixture(entry["setup"], None, entry.get("files"))
        try:
            claude = run_claude(fx, "Bash", {**entry["payload"], "cwd": "{root}"})
            ti = {"command": command}
            rc, err, _ = run_codex(fx, "pre-tool-use", {"hook_event_name": "PreToolUse", "cwd": "{root}",
                                                        "tool_name": tool, "tool_input": ti})
            return claude, (rc, err)
        finally:
            fx.close()

    def test_corpus_commands(self):
        tools = ("Bash", "shell", "local_shell", "exec_command")
        cases = bash_cases()
        self.assertEqual(len(cases), 40)
        self.assertTrue(any(c["rc"] == 2 for c in cases) and any(c["rc"] == 0 for c in cases))
        for i, entry in enumerate(cases):
            command = entry["payload"]["tool_input"]["command"]
            tool = tools[i % len(tools)]
            form = command if i % 2 else ["bash", "-lc", command]
            with self.subTest(id=entry["id"], tool=tool, list_form=not i % 2):
                claude, codex = self.compare(entry, tool, form)
                self.assertEqual(codex, claude)

    def test_list_forms(self):
        from sdlc_engine.adapters import codex

        self.assertEqual(codex.shell_command(["bash", "-lc", "echo hi"]), "echo hi")
        self.assertEqual(codex.shell_command(["/bin/zsh", "-c", "echo hi"]), "echo hi")
        self.assertEqual(codex.shell_command(["rm", "-rf", "a b"]), "rm -rf 'a b'")
        self.assertEqual(codex.shell_command(["bash", "-c", "x", "arg0"]), "bash -c x arg0")
        for bad in (None, 3, ["ls", 3], {"cmd": "ls"}, []):
            with self.subTest(bad=bad):
                with self.assertRaises(codex.PayloadError):
                    codex.shell_command(bad)

    def test_workdir_is_a_cd(self):
        fx = guard_corpus.Fixture("init")
        try:
            base = {"hook_event_name": "PreToolUse", "cwd": "{root}", "tool_name": "exec_command"}
            for command in ("rm -rf ../.aiops", "rm -rf .aiops", "cat ../.env", "touch x"):
                with self.subTest(command=command):
                    a = run_codex(fx, "pre-tool-use", {**base, "tool_input": {"command": command, "workdir": "src"}})
                    b = run_codex(fx, "pre-tool-use", {**base, "tool_input": {"command": f"cd src && {command}"}})
                    self.assertEqual(a[0], b[0])
                    self.assertEqual(guard_corpus.RULE_RE.search(a[1]) and guard_corpus.RULE_RE.search(a[1])[1],
                                     guard_corpus.RULE_RE.search(b[1]) and guard_corpus.RULE_RE.search(b[1])[1])
            rc, err, _ = run_codex(fx, "pre-tool-use", {**base, "tool_input": {"command": "rm -rf ../.aiops",
                                                                               "workdir": "src"}})
            self.assertEqual(rc, 2, err)
        finally:
            fx.close()

    def test_documented_fixtures(self):
        fx = guard_corpus.Fixture("init")
        try:
            for name in ("pre-tool-use-bash.json", "pre-tool-use-exec-command-list.json",
                         "pre-tool-use-workdir.json"):
                with self.subTest(name=name):
                    data = payload(name)
                    data["cwd"] = "{root}"
                    rc, err, _ = run_codex(fx, "pre-tool-use", data)
                    self.assertEqual(rc, 2, err)  # each documented example is a call the guards refuse
                    self.assertRegex(err, r"BLOCKED \[[A-Z]+-[A-Z]+-\d+\] by [\w-]+: .*\nProcedure: ")
        finally:
            fx.close()


class FailClosed(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.fx = guard_corpus.Fixture("init")
        self.addCleanup(self.fx.close)

    def call(self, raw, event="pre-tool-use"):
        return run_codex(self.fx, event, None, raw=raw)

    def assertBlocked(self, result, rule):
        rc, err, _ = result
        self.assertEqual(rc, 2, err)
        self.assertIn(f"BLOCKED [{rule}]", err)
        self.assertIn("Procedure:", err)

    def test_unreadable_payloads(self):
        root = str(self.fx.root)
        good = {"hook_event_name": "PreToolUse", "cwd": root, "tool_name": "shell", "tool_input": {"command": "ls"}}
        self.assertEqual(self.call(json.dumps(good))[0], 0)
        for raw in ("", "not json", "[1]", "null", json.dumps({**good, "cwd": 3}), json.dumps({**good, "cwd": None}),
                    json.dumps({**good, "tool_input": {"command": 3}}), json.dumps({**good, "tool_input": []}),
                    json.dumps({**good, "tool_input": {"command": "ls", "workdir": 3}}),
                    json.dumps({**good, "tool_name": 3})):
            with self.subTest(raw=raw):
                self.assertBlocked(self.call(raw), "G-FAIL-02")
        self.assertBlocked(self.call(json.dumps(good), event="post-tool-use"), "G-FAIL-02")
        self.assertBlocked(self.call(json.dumps({**good, "tool_name": "WebSearch"})), "G-FAIL-05")
        self.assertBlocked(self.call(json.dumps(payload("pre-tool-use-malformed-command.json"))), "G-FAIL-02")
        r = subprocess.run([sys.executable, "-I", "-c", CODEX, str(LIB)], input=json.dumps(good),
                           capture_output=True, text=True, cwd=self.fx.root, env=codex_env(self.fx))
        self.assertEqual(r.returncode, 2, r.stderr)  # no event at all

    def in_process(self, data, patch):
        from sdlc_engine.adapters import codex

        err, out = io.StringIO(), io.StringIO()
        cwd = os.getcwd()
        env = dict(os.environ)
        try:
            with mock.patch("sys.stdin", io.StringIO(json.dumps(data))), redirect_stderr(err), \
                    redirect_stdout(out), patch:
                rc = codex.main(["pre-tool-use", *VERSION_ARGS])
        finally:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(env)
        return rc, err.getvalue(), out.getvalue()

    def test_crashes(self):
        from sdlc_engine import cli_hooks

        def boom(*a, **k):
            raise RuntimeError("boom")

        data = {"hook_event_name": "PreToolUse", "cwd": str(self.fx.root), "tool_name": "shell",
                "tool_input": {"command": "ls"}}
        self.assertBlocked(self.in_process(data, mock.patch("sdlc_engine.core.port.decide", boom)), "G-FAIL-05")
        self.assertBlocked(self.in_process(data, mock.patch.dict(cli_hooks.HOOKS, {"pre-bash": boom})), "G-FAIL-01")
        self.assertBlocked(self.in_process(data, mock.patch("sdlc_engine.adapters.codex._judge_shell", boom)),
                           "G-FAIL-05")

    def test_stuck_gate_guard_ends(self):
        """A gate guard that never returns is ended by `sdlc hook pre-bash`'s backstop (status 1, which the
        launcher turns into exit 2, S1); with the watchdog at 1 s, the backstop fires at 3 s, well within the 20 s timeout."""
        code = ("import sys, time; sys.path.insert(0, sys.argv[1])\n"
                "from sdlc_engine import guards\n"
                "guards.WATCHDOG_SECONDS = 1\n"
                "guards.check_bash = lambda data: time.sleep(30)\n"
                "from sdlc_engine.adapters.codex import main\n"
                f"sys.exit(main(['pre-tool-use', *{VERSION_ARGS!r}]))")
        data = {"hook_event_name": "PreToolUse", "cwd": str(self.fx.root), "tool_name": "shell",
                "tool_input": {"command": "ls"}}
        r = subprocess.run([sys.executable, "-I", "-c", code, str(LIB)], input=json.dumps(data), capture_output=True,
                           text=True, cwd=self.fx.root, env=codex_env(self.fx), timeout=20)
        self.assertEqual(r.returncode, 1, r.stderr)  # faulthandler's exit; its trace goes to the gate's own stderr



class Mcp(unittest.TestCase):
    def test_corpus_mcp_entries(self):
        entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text())
                   if str((e.get("payload") or {}).get("tool_name", "")).startswith("mcp__")]
        self.assertGreaterEqual(len(entries), 18)
        for entry in entries:
            with self.subTest(id=entry["id"]):
                fx = guard_corpus.Fixture(entry["setup"], None, entry.get("files"))
                try:
                    claude = run_claude(fx, "mcp", entry["payload"])
                    rc, err, _ = run_codex(fx, "pre-tool-use", {**entry["payload"], "cwd": "{root}",
                                                                "hook_event_name": "PreToolUse"})
                    self.assertEqual((rc, err), claude)
                    self.assertEqual(rc, entry["rc"])
                finally:
                    fx.close()

    def test_other_mcp_tools_allowed(self):
        fx = guard_corpus.Fixture("init")
        try:
            data = {"hook_event_name": "PreToolUse", "cwd": "{root}", "tool_name": "mcp__fs__read_file",
                    "tool_input": {"path": "README.md"}}
            self.assertEqual(run_codex(fx, "pre-tool-use", data)[:2], (0, ""))
        finally:
            fx.close()


class Prompt(PlacedEngine, RepoCase):
    def to_plan(self, root=None):
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "draft plan")

    def codex(self, prompt, root, run_in=None):
        data = payload("user-prompt-submit.json")
        data.update(prompt=prompt, cwd=str(root))
        r = subprocess.run([sys.executable, "-I", "-c", CODEX, str(LIB), "user-prompt-submit", *VERSION_ARGS],
                           input=json.dumps(data),
                           capture_output=True, text=True, cwd=run_in or root, env=self.env, timeout=60)
        return r.returncode, r.stdout, r.stderr

    @staticmethod
    def masked(text, root):
        return re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", "<time>", text.replace(str(root), "<root>"))

    def test_approval_as_claude_code(self):
        self.to_plan()
        twin = Path(tempfile.mkdtemp(prefix="codex-twin-"))
        self.addCleanup(shutil.rmtree, twin, True)
        shutil.copytree(self.root, twin / "repo", symlinks=True)
        twin = twin / "repo"
        claude = self.hook("prompt", {"prompt": "Plan Approved 0001", "cwd": str(self.root),
                                      "hook_event_name": "UserPromptSubmit"},
                           env={"CLAUDE_PROJECT_DIR": str(self.root)})
        rc, out, err = self.codex("Plan Approved 0001", twin)
        self.assertEqual((rc, claude.returncode), (0, 0), err)
        got = json.loads(out)
        want = json.loads(claude.stdout)
        self.assertEqual(self.masked(got["hookSpecificOutput"]["additionalContext"], twin),
                         self.masked(want["hookSpecificOutput"]["additionalContext"], self.root))
        self.assertEqual(got["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertEqual(got["systemMessage"], got["hookSpecificOutput"]["additionalContext"])
        self.assertIn("gate OPENED", got["systemMessage"])
        for repo in (self.root, twin):
            self.assertEqual(git(repo, "show", "--name-only", "--format=", "HEAD").split(),
                             [".aiops/0001-csv-export/plan.md"])
        show = "--format=%an <%ae>%n%B"
        self.assertEqual(self.masked(git(twin, "show", "-s", show, "HEAD"), twin),
                         self.masked(git(self.root, "show", "-s", show, "HEAD"), self.root))
        self.assertIn("AIOps-Approval: plan 0001 sha256=", git(twin, "show", "-s", "--format=%B", "HEAD"))
        self.assertEqual(self.masked((twin / ".aiops/0001-csv-export/plan.md").read_text(), twin),
                         self.masked((self.d / "plan.md").read_text(), self.root))
        self.assertIn("approved-via: prompt", (twin / ".aiops/0001-csv-export/plan.md").read_text())

    MARKERS = ({"CLAUDECODE": "1"}, {"CLAUDE_CODE_CHILD_SESSION": "1"}, {"OPENCODE": "1"})
    OLD_LAUNCHER = ROOT / "tests" / "fixtures" / "launchers" / "codex-hook-0.7.4.sh"

    def routes(self):
        """The prompt event's argv and environment by each route: the adapter, the launcher `bind` writes and 0.7.4's."""
        r = self.run_sdlc("bind", "codex")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "bind codex")
        hooks = json.loads((self.root / ".codex" / "hooks.json").read_text())["hooks"]
        return (("adapter", [sys.executable, "-I", "-c", CODEX, str(LIB), "user-prompt-submit", *VERSION_ARGS], {}),
                ("launcher", ["sh", "-c", hooks["UserPromptSubmit"][0]["hooks"][0]["command"]], {}),
                ("0.7.4 launcher", ["sh", str(self.OLD_LAUNCHER), "user-prompt-submit"], {"ZOUJ_SDLC_LIB": str(LIB)}))

    def typed(self, argv, prompt, **env):
        data = {**payload("user-prompt-submit.json"), "prompt": prompt, "cwd": str(self.root),
                "session_id": "no marker"}  # a 0.7 launcher warns, each time (0059)
        r = subprocess.run(argv, input=json.dumps(data), capture_output=True, text=True, cwd=self.root,
                           env={**self.env, **env}, timeout=60)
        return r.returncode, r.stdout, r.stderr

    def state(self):
        return (git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain"),
                (self.d / "plan.md").read_bytes())

    def test_agent_marker_approves_nothing(self):
        """0057 R-3: under Claude Code's or OpenCode's marker the phrase may be an agent's. Without one it approves."""
        self.to_plan()
        routes = self.routes()
        bound = (self.root / ".codex" / "sdlc-hook.sh").read_bytes()

        def place(route):  # the file the route's hook runs, git-ignored: the engine reads a 0.7 one (0059)
            (self.root / ".codex" / "sdlc-hook.sh").write_bytes(
                self.OLD_LAUNCHER.read_bytes() if route == "0.7.4 launcher" else bound)

        before = self.state()
        for route, argv, env in routes:
            place(route)
            for marker in self.MARKERS:
                with self.subTest(route, marker=marker):
                    rc, out, err = self.typed(argv, "Plan Approved 0001", **env, **marker)
                    self.assertEqual((rc, self.state()), (0, before), err)
                    got = json.loads(out)
                    self.assertEqual(got["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
                    said = got["systemMessage"]
                    context = got["hookSpecificOutput"]["additionalContext"]
                    self.assertEqual(said.partition("\nzouj-ai-sdlc: warning:")[0], context)
                    self.assertTrue(said.startswith("zouj-ai-sdlc gate NOT opened."), said)
                    self.assertIn("OpenCode" if "OPENCODE" in marker else "Claude Code", said)
                    self.assertIn("`sdlc approve 0001 plan` in a terminal of your own, or start Codex from one", said)
        for route, argv, env in routes:  # the control, each time from the same commit
            place(route)
            with self.subTest(route, marker=None):
                rc, out, err = self.typed(argv, "Plan Approved 0001", **env)
                self.assertEqual(rc, 0, err)
                self.assertIn("gate OPENED", json.loads(out)["systemMessage"])
                self.assertNotEqual(self.state(), before)
                git(self.root, "reset", "-q", "--hard", before[0])

    def test_marker_names_no_intent(self):
        """A phrase with no number, and one marker that is set to something else."""
        self.to_plan()
        _, argv, _ = self.routes()[0]
        said = json.loads(self.typed(argv, "Plan Approved", OPENCODE="1")[1])["systemMessage"]
        self.assertIn("`sdlc approve NNNN plan`", said)
        self.assertIn("gate OPENED", self.typed(argv, "Plan Approved", OPENCODE="0", CLAUDECODE="")[1])

    def test_marker_changes_no_other_prompt(self):
        self.to_plan()
        _, argv, _ = self.routes()[0]
        before = self.state()
        for marker in self.MARKERS:
            for prompt in ("hello", "Plan Approved 0001 please", "/zouj-ai-sdlc:setup solo"):
                with self.subTest(marker=marker, prompt=prompt):
                    self.assertEqual(self.typed(argv, prompt, **marker), (0, "", ""))
        self.assertEqual(self.state(), before)
        bare = Path(tempfile.mkdtemp(prefix="codex-bare-"))
        self.addCleanup(shutil.rmtree, bare, True)
        git(bare, "init", "-q", "-b", "main")
        with mock.patch.dict(self.env, {"CLAUDECODE": "1"}):
            self.assertEqual(self.codex("Plan Approved 0001", bare)[:2], (0, ""))

    def test_claude_code_keeps_its_own_event(self):
        """Claude Code sets its markers for its real hooks too, so its prompt event isn't checked."""
        self.to_plan()
        r = self.hook("prompt", {"prompt": "Plan Approved 0001", "cwd": str(self.root),
                                 "hook_event_name": "UserPromptSubmit"},
                      env={"CLAUDE_PROJECT_DIR": str(self.root), "CLAUDECODE": "1", "CLAUDE_CODE_CHILD_SESSION": "1"})
        self.assertIn("gate OPENED", r.stdout, r.stderr)

    def test_other_prompts_do_nothing(self):
        self.to_plan()
        head = git(self.root, "rev-parse", "HEAD")
        for prompt in ("hello", "Plan Approved 0001 please", "/zouj-ai-sdlc:setup solo", "/zouj-ai-sdlc:setup team"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.codex(prompt, self.root), (0, "", ""))
        self.assertEqual(git(self.root, "rev-parse", "HEAD"), head)
        self.assertEqual(git(self.root, "status", "--porcelain"), "")

    def test_no_aiops_does_nothing(self):
        bare = Path(tempfile.mkdtemp(prefix="codex-bare-"))
        self.addCleanup(shutil.rmtree, bare, True)
        git(bare, "init", "-q", "-b", "main")
        for prompt in ("/zouj-ai-sdlc:setup solo", "Plan Approved 0001"):
            with self.subTest(prompt=prompt):
                self.assertEqual(self.codex(prompt, bare)[:2], (0, ""))
        self.assertEqual(sorted(p.name for p in bare.iterdir()), [".git"])

    def test_error_approves_nothing(self):
        rc, out, err = self.codex("Plan Approved 0001", self.root / "missing", run_in=self.root)
        self.assertEqual((rc, out), (0, ""))
        self.assertIn("zouj-ai-sdlc", err)


class Stop(RepoCase):
    def stop(self, active=False, code=None):
        data = payload("stop.json")
        data.update(cwd=str(self.root / "src"), stop_hook_active=active)
        argv = [sys.executable, "-I", "-c", code or CODEX, str(LIB), "stop", *VERSION_ARGS]
        return subprocess.run(argv, input=json.dumps(data), capture_output=True, text=True, cwd=self.root / "src",
                              env=self.env, timeout=120)

    def test_failing_check_blocks(self):
        (self.root / "Makefile").write_text("check:\n\t@echo checking; false\n")
        r = self.stop()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("G-STOP-01", r.stderr)
        (self.root / "Makefile").write_text("check:\n\t@true\n")
        self.assertEqual(self.stop().returncode, 0)

    def test_broken_engine_blocks_once(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                "from sdlc_engine import inner_loop\n"
                "def boom(*a, **k):\n    raise RuntimeError('boom')\n"
                "inner_loop.stop_verify = boom\n"
                "from sdlc_engine.adapters.codex import main\n"
                "sys.exit(main(sys.argv[2:]))")
        r = self.stop(code=code)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("G-FAIL-05", r.stderr)
        r = self.stop(active=True, code=code)
        self.assertEqual((r.returncode, r.stderr), (0, ""))


if __name__ == "__main__":
    unittest.main()
