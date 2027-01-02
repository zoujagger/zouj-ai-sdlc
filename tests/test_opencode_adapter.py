"""0040 S3–S5 (spec R-1 to R-7): the OpenCode adapter decides as Claude Code's hooks do.

The plugin relays `{v, event, tool, input, codemode, sessionID, agent, cwd}` (R-3). Each OpenCode call is compared with
the Claude Code hooks that run for the same tool (`hooks/hooks.json`), in their order: for `shell` guard-bash,
guard-deploy and `engine.sh pre-bash`; for `write` and `edit` guard-files, guard-tests and `engine.sh pre-edit`; for
`read`, `grep` and `glob` guard-read; for an MCP tool guard-deploy. Payload fixtures cite OpenCode v2.6.6's source.
"""

import io
import json
import re
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from helpers import ROOT, VERSION_ARGS, HomeIsolation, RepoCase

import guard_corpus

LIB = ROOT / "lib"
PAYLOADS = ROOT / "tests" / "fixtures" / "opencode-payloads"
TOOLS = ROOT / "tests" / "fixtures" / "opencode-tools.json"
OPENCODE = (
    "import sys; sys.path.insert(0, sys.argv[1])\n"
    "from sdlc_engine.adapters.opencode import main\n"
    "sys.exit(main(sys.argv[2:]))"
)
CLAUDE_CHAIN = {
    "Bash": (("guard-bash.sh", None), ("guard-deploy.sh", None), ("engine.sh", "pre-bash")),
    "Write": (("guard-files.sh", None), ("guard-tests.sh", None), ("engine.sh", "pre-edit")),
    "Read": (("guard-read.sh", None),),
    "mcp": (("guard-deploy.sh", None),),
}


def payload(name):
    data = json.loads((PAYLOADS / name).read_text())
    data.pop("source")
    return data


def call(tool, input, cwd="{root}", codemode=False):
    return {"v": 1, "event": "tool", "tool": tool, "input": input, "codemode": codemode, "sessionID": "ses_1",
            "agent": "build", "cwd": cwd}


def oc_env(fx):
    return {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home), "LANG": "C.UTF-8"}


def run_opencode(fx, event, data, raw=None, env=None):
    stdin = raw if raw is not None else json.dumps(fx.fill(data))
    r = subprocess.run([sys.executable, "-I", "-c", OPENCODE, str(LIB), event, *VERSION_ARGS],
                       input=stdin, capture_output=True,
                       text=True, env=env or oc_env(fx), cwd=fx.root, timeout=60)
    return r.returncode, fx.unfill(r.stderr), r.stdout


def run_claude(fx, chain, data):
    env = {"PATH": f"{fx.pathdir}:/usr/local/bin:/usr/bin:/bin", "HOME": str(fx.home),
           "CLAUDE_PROJECT_DIR": str(fx.root), "CLAUDE_PLUGIN_ROOT": str(ROOT), "LANG": "C.UTF-8"}
    stdin = json.dumps(fx.fill(data))
    for script, arg in CLAUDE_CHAIN[chain]:
        r = subprocess.run(["bash", str(ROOT / "hooks" / script), *([arg] if arg else [])], input=stdin,
                           capture_output=True, text=True, env=env, cwd=fx.root, timeout=60)
        if r.returncode != 0:
            return r.returncode, fx.unfill(r.stderr)
    return 0, ""


def corpus(hook, tools, n=40):
    entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text())
               if e["hook"] == hook and isinstance((e.get("payload") or {}).get("tool_input"), dict)
               and (e["payload"].get("tool_name") in tools) and "lists" not in e and "raw" not in e]
    step = max(1, len(entries) // n)
    return entries[::step][:n]


def compare(entry, chain, data):
    fx = guard_corpus.Fixture(entry["setup"], None, entry.get("files"))
    try:
        claude = run_claude(fx, chain, {**entry["payload"], "cwd": "{root}", "hook_event_name": "PreToolUse"})
        rc, err, _ = run_opencode(fx, "tool", data)
        return claude, (rc, err)
    finally:
        fx.close()


class Contract(unittest.TestCase):
    def test_contract(self):
        from sdlc_engine.adapters import blocking_capable, opencode
        from sdlc_engine.core import contracts

        self.assertIsInstance(opencode, contracts.HarnessAdapter)
        self.assertEqual(set(opencode.HOOKS), {"tool", "idle"})
        self.assertTrue(blocking_capable(opencode.CAPABILITIES, "tool"))
        for event in ("idle", "unknown"):
            self.assertFalse(blocking_capable(opencode.CAPABILITIES, event))

    def test_to_call(self):
        from sdlc_engine.adapters import opencode

        c = opencode.to_call("bash", call("shell", {"command": "ls"}, cwd="/repo"), "", {"HOME": "/h", "PATH": "/b"})
        self.assertEqual((c.action, c.content, c.cwd, c.hook), ("shell", "ls", "/repo", "guard-bash"))

    def test_no_renderer_import(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters import opencode; "
                "bad = [m for m in ('sdlc_engine.canonical', 'sdlc_engine.projections') if m in sys.modules]; "
                "assert not bad, bad")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(LIB)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Shell(unittest.TestCase):
    def test_corpus_commands(self):
        cases = corpus("guard-bash", ("Bash",))
        self.assertEqual(len(cases), 40)
        self.assertTrue(any(c["rc"] == 2 for c in cases) and any(c["rc"] == 0 for c in cases))
        for i, entry in enumerate(cases):
            tool = ("shell", "bash")[i % 2]  # V1 `bash` read as `shell` (R-4)
            with self.subTest(id=entry["id"], tool=tool):
                claude, oc = compare(entry, "Bash", call(tool, {"command": entry["payload"]["tool_input"]["command"]}))
                self.assertEqual(oc, claude)

    def test_workdir_is_a_cd(self):
        fx = guard_corpus.Fixture("init")
        try:
            for command in ("rm -rf ../.aiops", "rm -rf .aiops", "cat ../.env", "touch x"):
                with self.subTest(command=command):
                    a = run_opencode(fx, "tool", call("shell", {"command": command, "workdir": "src"}))
                    b = run_opencode(fx, "tool", call("shell", {"command": f"cd src && {command}"}))
                    self.assertEqual(a[0], b[0], a[1] + b[1])
            self.assertEqual(run_opencode(fx, "tool", call("shell", {"command": "rm -rf ../.aiops",
                                                                     "workdir": "src"}))[0], 2)
        finally:
            fx.close()

    def test_documented_fixtures(self):
        fx = guard_corpus.Fixture("init")
        try:
            for name in sorted(p.name for p in PAYLOADS.glob("tool-*.json")):
                data = payload(name)
                want = data.pop("expect")
                with self.subTest(name=name):
                    rc, err, _ = run_opencode(fx, "tool", data)
                    self.assertEqual(rc, want, err)
                    if rc:
                        self.assertRegex(err, r"BLOCKED \[[A-Z]+-[A-Z]+-\d+\] by [\w-]+: .*\nProcedure: ")
        finally:
            fx.close()


class Write(unittest.TestCase):
    def test_corpus_writes(self):
        cases = corpus("guard-files", ("Write",), n=30) + corpus("guard-tests", ("Write",), n=10)
        self.assertGreaterEqual(len(cases), 20)
        for i, entry in enumerate(cases):
            ti = entry["payload"]["tool_input"]
            key = ("path", "filePath")[i % 2]  # V1 `filePath` read as `path` (R-4)
            with self.subTest(id=entry["id"], key=key):
                claude, oc = compare(entry, "Write", call("write", {key: ti["file_path"], "content": ti["content"]}))
                self.assertEqual(oc, claude)


class Reads(unittest.TestCase):
    def test_corpus_reads(self):
        cases = corpus("guard-read", ("Read", "Grep", "Glob"), n=40)
        self.assertGreaterEqual(len(cases), 20)
        for entry in cases:
            ti, tool = entry["payload"]["tool_input"], entry["payload"]["tool_name"]
            if tool == "Read":
                data = call("read", {"path": ti.get("file_path")})
            elif tool == "Grep":
                data = call("grep", {k2: ti[k1] for k1, k2 in (("pattern", "pattern"), ("path", "path"),
                                                                ("glob", "include")) if k1 in ti})
            else:
                data = call("glob", {k: ti[k] for k in ("pattern", "path") if k in ti})
            with self.subTest(id=entry["id"], tool=tool):
                claude, oc = compare(entry, "Read", data)
                self.assertEqual(oc, claude)


class Mcp(unittest.TestCase):
    def test_corpus_mcp_entries(self):
        entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text())
                   if str((e.get("payload") or {}).get("tool_name", "")).startswith("mcp__")
                   and isinstance(e["payload"].get("tool_input"), dict)]  # OpenCode's input is always an object
        self.assertGreaterEqual(len(entries), 12)
        for entry in entries:
            name = entry["payload"]["tool_name"][len("mcp__"):].replace("__", "_")  # OpenCode's <server>_<tool>
            with self.subTest(id=entry["id"], name=name):
                fx = guard_corpus.Fixture(entry["setup"], None, entry.get("files"))
                try:
                    claude = run_claude(fx, "mcp", {**entry["payload"], "tool_name": "mcp__" + name})
                    rc, err, _ = run_opencode(fx, "tool", call(name, entry["payload"]["tool_input"]))
                    self.assertEqual(rc, entry["rc"], err)
                    self.assertEqual((rc, err), claude)
                finally:
                    fx.close()

    def test_other_mcp_tools_allowed(self):
        fx = guard_corpus.Fixture("init")
        try:
            self.assertEqual(run_opencode(fx, "tool", call("fs_read_file", {"path": "README.md"}))[:2], (0, ""))
        finally:
            fx.close()


class FailClosed(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.fx = guard_corpus.Fixture("init")
        self.addCleanup(self.fx.close)

    def assertBlocked(self, result, rule):
        rc, err, _ = result
        self.assertEqual(rc, 2, err)
        self.assertIn(f"BLOCKED [{rule}]", err)
        self.assertIn("Procedure:", err)

    def test_unreadable_payloads(self):
        good = call("shell", {"command": "ls"}, cwd=str(self.fx.root))
        self.assertEqual(run_opencode(self.fx, "tool", None, raw=json.dumps(good))[0], 0)
        bad = ["", "not json", "[1]", "null"]
        for key, value in (("v", 2), ("v", None), ("event", "idle"), ("tool", 3), ("tool", None), ("input", []),
                           ("input", "ls"), ("cwd", 3), ("cwd", "relative"), ("codemode", "yes"), ("sessionID", 1),
                           ("agent", None)):
            bad.append(json.dumps({**good, key: value}))
        for key in ("v", "tool", "input", "cwd"):
            bad.append(json.dumps({k: v for k, v in good.items() if k != key}))
        bad += [json.dumps({**good, "input": {"command": 3}}), json.dumps({**good, "input": {"command": "ls",
                                                                                             "workdir": 3}}),
                json.dumps({**good, "tool": "write", "input": {"path": "x"}}),
                json.dumps({**good, "tool": "read", "input": {}})]
        for raw in bad:
            with self.subTest(raw=raw):
                self.assertBlocked(run_opencode(self.fx, "tool", None, raw=raw), "G-FAIL-02")
        self.assertBlocked(run_opencode(self.fx, "post", None, raw=json.dumps(good)), "G-FAIL-02")
        r = subprocess.run([sys.executable, "-I", "-c", OPENCODE, str(LIB)], input=json.dumps(good),
                           capture_output=True, text=True, cwd=self.fx.root, env=oc_env(self.fx))
        self.assertEqual(r.returncode, 2, r.stderr)

    def in_process(self, data, patch):
        from sdlc_engine.adapters import opencode

        err, out = io.StringIO(), io.StringIO()
        cwd, env = os.getcwd(), dict(os.environ)
        try:
            with mock.patch("sys.stdin", io.StringIO(json.dumps(data))), redirect_stderr(err), \
                    redirect_stdout(out), patch:
                rc = opencode.main(["tool", *VERSION_ARGS])
        finally:
            os.chdir(cwd)
            os.environ.clear()
            os.environ.update(env)
        return rc, err.getvalue(), out.getvalue()

    def test_crashes(self):
        from sdlc_engine import cli_hooks

        def boom(*a, **k):
            raise RuntimeError("boom")

        data = call("shell", {"command": "ls"}, cwd=str(self.fx.root))
        self.assertBlocked(self.in_process(data, mock.patch("sdlc_engine.core.port.decide", boom)), "G-FAIL-05")
        self.assertBlocked(self.in_process(data, mock.patch.dict(cli_hooks.HOOKS, {"pre-bash": boom})), "G-FAIL-01")
        self.assertBlocked(self.in_process(data, mock.patch("sdlc_engine.adapters.codex._judge_shell", boom)),
                           "G-FAIL-05")


class ToolTable(unittest.TestCase):
    """R-4: every built-in tool of v2.6.6 has one class, and the module agrees with the fixture."""

    def test_table(self):
        from sdlc_engine.adapters import opencode

        table = json.loads(TOOLS.read_text())
        self.assertEqual(table["opencode"], "v2.6.6")
        self.assertEqual(table["commit"], "bd15a6c20e7fc1af357e209f5627f184e644c40c")
        tools = table["tools"]
        self.assertGreaterEqual(len(tools), 40)
        for name, row in tools.items():
            with self.subTest(name=name):
                self.assertIn(row["class"], ("judged", "allowed", "refused"))
                self.assertTrue(row["source"].startswith(("packages/core/src/", "packages/plugin-browser/src/")), row)
                self.assertEqual(opencode.TOOL_CLASSES.get(name), row["class"])
        self.assertEqual(set(opencode.TOOL_CLASSES), set(tools))
        for name in ("shell", "edit", "write", "patch", "read", "grep", "glob"):
            self.assertEqual(tools[name]["class"], "judged")
        self.assertEqual(tools["cd"]["class"], "refused")


def run_codex_patch(fx, text):
    code = "import sys; sys.path.insert(0, sys.argv[1])\nfrom sdlc_engine.adapters.codex import main\nsys.exit(main(sys.argv[2:]))"
    data = {"hook_event_name": "PreToolUse", "cwd": "{root}", "tool_name": "apply_patch", "tool_input": {"command": text}}
    r = subprocess.run([sys.executable, "-I", "-c", code, str(LIB), "pre-tool-use", *VERSION_ARGS],
                       input=json.dumps(fx.fill(data)),
                       capture_output=True, text=True, env=oc_env(fx), cwd=fx.root, timeout=60)
    return r.returncode, fx.unfill(r.stderr)


class Edit(unittest.TestCase):
    """R-4: an `edit` is judged as Claude Code's `Edit` when `oldString` is found verbatim (once, or with
    `replaceAll`); OpenCode's looser matches (edit.ts:43-97) are refused, never guessed."""

    def setUp(self):
        self.fx = guard_corpus.Fixture("init")
        self.addCleanup(self.fx.close)
        (self.fx.root / "src" / "twice.py").write_text("a = 1\na = 1\n")
        (self.fx.root / "src" / "ws.py").write_text("x = 1   \ny = \u201cq\u201d\n")

    def both(self, path, old, new, replace_all=None):
        ti = {"file_path": path, "old_string": old, "new_string": new}
        inp = {"path": path, "oldString": old, "newString": new}
        if replace_all is not None:
            ti["replace_all"] = inp["replaceAll"] = replace_all
        claude = run_claude(self.fx, "Write", {"tool_name": "Edit", "tool_input": ti, "cwd": "{root}",
                                               "hook_event_name": "PreToolUse"})
        return claude, run_opencode(self.fx, "tool", call("edit", inp))[:2]

    def test_verbatim_edits_decide_as_claude(self):
        for args in (("src/app.py", "", "y = 2\n"), ("{root}/src/app.py", "", "z\n"), (".env", "", "X=1\n"),
                     ("src/twice.py", "a = 1", "a = 2", True), ("{home}/.bashrc", "", "x\n"),
                     ("{root}/.aiops/README.md", "", "y\n")):
            with self.subTest(args=args):
                if args[1] == "":  # an edit of the whole (empty-marker) content: use the file's own text
                    path = self.fx.fill(args[0])
                    if not os.path.isabs(path):
                        path = str(self.fx.root / path)
                    old = Path(path).read_text()
                    if not old:
                        Path(path).write_text("seed\n")
                        old = "seed\n"
                    args = (args[0], old, args[2]) + args[3:]
                claude, oc = self.both(*args)
                self.assertEqual(oc, claude)

    def test_guards_decide_before_the_match(self):
        """0040 S9: an edit the guards refuse is refused with their rule, as in Claude Code, whether or not oldString
        is in the file: a locked or protected file isn't an edit to re-read and retry (corpus tests-007, tests-021)."""
        Path(self.fx.root / ".env").write_text("A=1\n")
        for path in ("src/app.py", ".env", "{root}/.aiops/config.json"):
            with self.subTest(path=path):
                claude, oc = self.both(self.fx.fill(path), "not there", "b")
                self.assertEqual(claude[0], 2, claude)
                self.assertEqual(oc, claude)

    def test_unpredictable_edits_refused(self):
        plain = guard_corpus.Fixture("plain")  # no .aiops/: no lock decides first
        self.addCleanup(plain.close)
        (plain.root / "src" / "twice.py").write_text("a = 1\na = 1\n")
        (plain.root / "src" / "ws.py").write_text("x = 1   \ny = \u201cq\u201d\n")
        for path, old, new, ra in (("src/twice.py", "a = 1", "a = 2", None), ("src/twice.py", "a = 1", "b", False),
                                   ("src/ws.py", "x = 1\n", "x = 2\n", None), ("src/ws.py", 'y = "q"', "y", None),
                                   ("src/missing.py", "a", "b", None), ("src/app.py", "not there", "b", None)):
            with self.subTest(path=path, old=old):
                inp = {"path": path, "oldString": old, "newString": new}
                if ra is not None:
                    inp["replaceAll"] = ra
                rc, err, _ = run_opencode(plain, "tool", call("edit", inp))
                self.assertEqual(rc, 2, err)
                self.assertIn("BLOCKED [G-FAIL-05]", err)
                self.assertIn("exact text", err)

    def test_bad_edit_inputs(self):
        for inp in ({"path": "src/app.py", "oldString": 1, "newString": "b"}, {"path": "src/app.py", "newString": "b"},
                    {"path": "src/app.py", "oldString": "x", "newString": "b", "replaceAll": "yes"}):
            with self.subTest(inp=inp):
                rc, err, _ = run_opencode(self.fx, "tool", call("edit", inp))
                self.assertEqual(rc, 2, err)
                self.assertIn("BLOCKED [G-FAIL-02]", err)


class EditArtifact(RepoCase):
    def test_approval_field_edit_refused_as_claude(self):
        self.to_execution()
        text = (self.d / "plan.md").read_text()
        line = next(ln for ln in text.splitlines() if ln.startswith("approved-sha256:"))
        data = call("edit", {"path": ".aiops/0001-csv-export/plan.md", "oldString": line,
                             "newString": "approved-sha256: " + "0" * 64}, cwd=str(self.root))
        r = subprocess.run([sys.executable, "-I", "-c", OPENCODE, str(LIB), "tool", *VERSION_ARGS],
                           input=json.dumps(data),
                           capture_output=True, text=True, cwd=self.root, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("BLOCKED [G-GATE-04]", r.stderr)  # the gate guard's rule for approval fields, as in Claude Code


PATCHES = (
    "*** Begin Patch\n*** Add File: src/new.py\n+x = 1\n*** End Patch\n",
    "*** Begin Patch\n*** Update File: src/app.py\n@@\n-x = 1\n+x = 2\n*** End Patch\n",
    "*** Begin Patch\n*** Update File: src/app.py\n*** Move to: src/moved.py\n@@\n-x = 1\n+x = 2\n*** End Patch\n",
    "*** Begin Patch\n*** Delete File: .aiops/config/protected-paths\n*** End Patch\n",
    "*** Begin Patch\n*** Add File: .env\n+X=1\n*** End Patch\n",
    "*** Begin Patch\n*** Bogus: x\n*** End Patch\n",
    "not a patch",
)


class Patch(unittest.TestCase):
    """R-4: `patch` (v2.6.6's grammar is Codex's, packages/core/src/tool/patch-grammar.txt) is judged as 0039 judges
    `apply_patch`: the same decisions and messages."""

    def test_as_codex(self):
        for text in PATCHES:
            fx = guard_corpus.Fixture("init")
            try:
                (fx.root / "src" / "app.py").write_text("x = 1\n")
                with self.subTest(text=text[:40]):
                    self.assertEqual(run_opencode(fx, "tool", call("patch", {"patchText": text}))[:2],
                                     run_codex_patch(fx, text))
            finally:
                fx.close()

    def test_delete_of_aiops_config_blocks(self):
        fx = guard_corpus.Fixture("init")
        try:
            rc, err, _ = run_opencode(fx, "tool", call("patch", {"patchText": PATCHES[3]}))
            self.assertEqual(rc, 2, err)
            self.assertIn("BLOCKED [G-", err)
            rc, err, _ = run_opencode(fx, "tool", call("patch", {"patchText": 3}))
            self.assertIn("BLOCKED [G-FAIL-02]", err)
        finally:
            fx.close()


class CodeMode(unittest.TestCase):
    """Each call a Code Mode program makes reaches the hook with codemode: true (tool.ts:372-403): judged alike."""

    def test_codemode_calls_judged(self):
        fx = guard_corpus.Fixture("init")
        try:
            for tool, inp in (("shell", {"command": "rm -rf .aiops"}), ("read", {"path": ".env"}),
                              ("shell", {"command": "ls"})):
                with self.subTest(tool=tool):
                    self.assertEqual(run_opencode(fx, "tool", call(tool, inp, codemode=True))[:2],
                                     run_opencode(fx, "tool", call(tool, inp))[:2])
            self.assertEqual(run_opencode(fx, "tool", call("execute", {"code": "x"}, codemode=False))[:2], (0, ""))
        finally:
            fx.close()


class Refused(unittest.TestCase):
    def test_refused_tools(self):
        from sdlc_engine.adapters import opencode

        fx = guard_corpus.Fixture("init")
        try:
            names = [n for n, c in opencode.TOOL_CLASSES.items() if c == "refused"]
            self.assertIn("cd", names)
            for name in names + ["opencode.session_move", "machine.copy"]:
                with self.subTest(name=name):
                    rc, err, _ = run_opencode(fx, "tool", call(name, {"path": "src"}))
                    self.assertEqual(rc, 2, err)
                    self.assertIn("BLOCKED [G-FAIL-05]", err)
                    self.assertIn(f"'{name}'", err)
            for tool, inp in (("read", {"path": "gpu:/etc/x"}), ("write", {"path": "local:/tmp/x", "content": ""})):
                with self.subTest(tool=tool):
                    rc, err, _ = run_opencode(fx, "tool", call(tool, inp))
                    self.assertEqual(rc, 2, err)
                    self.assertIn("another machine", err)
        finally:
            fx.close()


class Aliases(unittest.TestCase):
    def test_v1_names(self):
        fx = guard_corpus.Fixture("init")
        try:
            self.assertEqual(run_opencode(fx, "tool", call("task", {"prompt": "x"}))[:2], (0, ""))
            self.assertEqual(run_opencode(fx, "tool", call("bash", {"command": "rm -rf .aiops"}))[:2],
                             run_opencode(fx, "tool", call("shell", {"command": "rm -rf .aiops"}))[:2])
            self.assertEqual(run_opencode(fx, "tool", call("read", {"filePath": ".env"}))[:2],
                             run_opencode(fx, "tool", call("read", {"path": ".env"}))[:2])
        finally:
            fx.close()


class Idle(RepoCase):
    """R-5: idle runs stop-verify (`make check`, the /fix lock release) and always exits 0, its result on stdout."""

    def idle(self, code=None, raw=None):
        data = {"v": 1, "event": "idle", "sessionID": "ses_1", "cwd": str(self.root / "src")}
        argv = [sys.executable, "-I", "-c", code or OPENCODE, str(LIB), "idle", *VERSION_ARGS]
        return subprocess.run(argv, input=raw if raw is not None else json.dumps(data), capture_output=True,
                              text=True, cwd=self.root / "src", env=self.env, timeout=120)

    def test_failing_check_warns_only(self):
        (self.root / "Makefile").write_text("check:\n\t@echo checking; false\n")
        r = self.idle()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("sdlc idle check: FAILED", r.stdout)
        self.assertIn("checking", r.stdout)
        (self.root / "Makefile").write_text("check:\n\t@true\n")
        r = self.idle()
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "sdlc idle check: PASS"))

    def test_fix_lock_released(self):
        (self.root / "Makefile").write_text("check:\n\t@true\n")
        lock = self.root / ".aiops" / "state" / "test-lock"
        lock.write_text("x\n")
        self.assertEqual(self.idle().returncode, 0)
        self.assertFalse(lock.exists())

    def test_errors_never_block(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1])\n"
                "from sdlc_engine import inner_loop\n"
                "def boom(*a, **k):\n    raise RuntimeError('boom')\n"
                "inner_loop.stop_verify = boom\n"
                "from sdlc_engine.adapters.opencode import main\n"
                "sys.exit(main(sys.argv[2:]))")
        r = self.idle(code=code)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("boom", r.stdout)
        for raw in ("", "not json", "[1]", json.dumps({"v": 1, "event": "idle", "cwd": 3})):
            with self.subTest(raw=raw):
                r = self.idle(raw=raw)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("sdlc idle check", r.stdout)


class NoApprovals(RepoCase):
    """R-7: no OpenCode call opens a gate; the adapter never names approvals.approve or reads a user message."""

    def test_no_phrase_approves(self):
        from helpers import INTENT

        self.write("intent", INTENT)
        for tool, inp in (("question", {"text": "Intent Approved 0001"}), ("subagent", {"prompt": "Intent Approved 0001"}),
                          ("shell", {"command": "echo 'Intent Approved 0001'"})):
            data = call(tool, inp, cwd=str(self.root))
            subprocess.run([sys.executable, "-I", "-c", OPENCODE, str(LIB), "tool", *VERSION_ARGS],
                           input=json.dumps(data),
                           capture_output=True, text=True, cwd=self.root, env=self.env, timeout=60)
        r = subprocess.run([sys.executable, "-I", "-c", OPENCODE, str(LIB), "prompt"],
                           input=json.dumps({"prompt": "Intent Approved 0001", "cwd": str(self.root)}),
                           capture_output=True, text=True, cwd=self.root, env=self.env, timeout=60)
        self.assertEqual(r.returncode, 2)  # no such event
        self.assertIn("status: Draft", (self.d / "intent.md").read_text())

    def test_source(self):
        text = (LIB / "sdlc_engine" / "adapters" / "opencode.py").read_text()
        code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
        self.assertNotIn("approve(", code)
        self.assertNotIn("hook_prompt", code)
        self.assertNotIn("APPROVE_RE", code)


class Round2(unittest.TestCase):
    """Review round 1: R1-1, R1-2, R1-7 (tools that run commands, start sessions the plugin may not load in, or read
    local files, all outside `execute.before`), R1-3 (machine-prefixed `workdir` and patch paths) and R1-5 (the
    user's OpenCode config and plugins, in every repo)."""

    REFUSED = ("automation_create", "automation_update", "opencode_session_create", "opencode_session_prompt",
               "opencode_artifact_create", "opencode_artifact_update")

    def setUp(self):
        self.fx = guard_corpus.Fixture("init")
        self.addCleanup(self.fx.close)

    def refused(self, data, phrase):
        rc, err, _ = run_opencode(self.fx, "tool", data)
        self.assertEqual(rc, 2, err)
        self.assertIn("BLOCKED [G-FAIL-05]", err)
        self.assertIn(phrase, err)

    def test_tools_refused(self):
        from sdlc_engine.adapters import opencode

        table = json.loads(TOOLS.read_text())["tools"]
        for name in self.REFUSED:
            with self.subTest(name=name):
                self.assertEqual(opencode.TOOL_CLASSES[name], "refused")
                self.assertEqual(table[name]["class"], "refused")
                self.assertTrue(opencode.REFUSED_WHY[name])
                self.refused(call(name, {"title": "x", "directory": "{root}", "actions": []}), f"'{name}'")

    def test_machine_workdir(self):
        for command in ("rm -rf .aiops", "echo x > .git/hooks/pre-commit", "ls"):
            for workdir in ("local:{root}", "gpu:~/p", "wrk_1:/w"):
                with self.subTest(command=command, workdir=workdir):
                    self.refused(call("shell", {"command": command, "workdir": workdir}), "another machine")

    def test_machine_patch_paths(self):
        for text in ("*** Begin Patch\n*** Add File: local:/tmp/x\n+x\n*** End Patch\n",
                     "*** Begin Patch\n*** Delete File: local:{root}/.aiops/README.md\n*** End Patch\n",
                     "*** Begin Patch\n*** Update File: src/app.py\n*** Move to: local:/tmp/y.py\n@@\n-x = 1\n+x = 2\n"
                     "*** End Patch\n",
                     "*** Begin Patch\n*** Add File: src/ok.py\n+x\n*** Add File: gpu:/x\n+y\n*** End Patch\n"):
            with self.subTest(text=text):
                self.refused(call("patch", {"patchText": text}), "another machine")

    def test_user_opencode_config_in_every_repo(self):
        for setup in ("init", "plain"):
            fx = guard_corpus.Fixture(setup)
            self.addCleanup(fx.close)
            for data in (call("write", {"path": "{home}/.config/opencode/opencode.json", "content": "{}"}),
                         call("write", {"path": "{home}/.config/opencode/plugins/x.ts", "content": ""}),
                         call("shell", {"command": "echo x > ~/.config/opencode/plugin/x.ts"}),
                         call("shell", {"command": "rm ~/.config/opencode/opencode.jsonc"})):
                with self.subTest(setup=setup, data=data["input"]):
                    rc, err, _ = run_opencode(fx, "tool", data)
                    self.assertEqual(rc, 2, err)
                    # the toolchain rule, or in an initialized repo the nested `*/opencode.json` glob first
                    self.assertRegex(err, r"BLOCKED \[G-(TOOL|FILE)-04\]")
                    if setup == "plain" and data["tool"] == "write":
                        self.assertIn("OpenCode user config", err)


class Round3(unittest.TestCase):
    """Review round 2: R2-1 (OpenCode expands a leading `~` in every file path, file-access.ts:120-129), R2-2 (config
    and plugins in directories above the repo, read up to `/`), R2-3 (the browser plugin's tools, which read local
    paths), R2-5 (machine paths as OpenCode parses them, environment/path.ts:57-90, and the `*** Environment ID:`
    preamble its patch parser ignores, util/src/patch.ts:62-69)."""

    def fixture(self, setup):
        fx = guard_corpus.Fixture(setup)
        self.addCleanup(fx.close)
        for rel in (".bashrc", ".config/opencode/plugins/x.ts"):
            (fx.home / rel).parent.mkdir(parents=True, exist_ok=True)
            (fx.home / rel).write_text("old\n")
        return fx

    def blocked(self, fx, data, pattern):
        rc, err, _ = run_opencode(fx, "tool", data)
        self.assertEqual(rc, 2, err)
        self.assertRegex(err, pattern)
        return err

    def test_tilde_paths(self):
        for setup in ("plain", "init"):
            fx = self.fixture(setup)
            adds = {"~/.bashrc": "~/.zshrc", "~/.config/opencode/plugins/x.ts": "~/.config/opencode/plugins/y.ts"}
            for target in ("~/.bashrc", "~/.config/opencode/plugins/x.ts", "~/bin/tool", "~/.local/bin/x"):
                add = adds.get(target, target)  # an Add names a file that doesn't exist yet
                for data in (call("write", {"path": target, "content": "x"}),
                             call("patch", {"patchText": f"*** Begin Patch\n*** Add File: {add}\n+x\n*** End Patch\n"})):
                    with self.subTest(setup=setup, target=target, tool=data["tool"]):
                        self.blocked(fx, data, r"BLOCKED \[G-(TOOL|FILE)-04\]")
            for target in ("~/.bashrc", "~/.config/opencode/plugins/x.ts"):
                with self.subTest(setup=setup, target=target, tool="edit"):
                    self.blocked(fx, call("edit", {"path": target, "oldString": "old", "newString": "new"}),
                                 r"BLOCKED \[G-(TOOL|FILE)-04\]")
            (fx.home / ".ssh").mkdir(exist_ok=True)
            (fx.home / ".ssh" / "id_ed25519").write_text("k\n")
            with self.subTest(setup=setup, tool="read"):
                self.blocked(fx, call("read", {"path": "~/.ssh/id_ed25519"}), r"BLOCKED \[G-SEC-")
            with self.subTest(setup=setup, tool="patch delete"):
                self.blocked(fx, call("patch", {"patchText": "*** Begin Patch\n*** Delete File: ~/.bashrc\n*** End Patch\n"}),
                             r"BLOCKED \[G-")

    def test_config_above_the_repo(self):
        for setup in ("plain", "init"):
            fx = self.fixture(setup)
            for data in (call("shell", {"command": "echo '{}' > ../opencode.jsonc"}),
                         call("shell", {"command": "echo '{}' > ~/opencode.json"}),
                         call("shell", {"command": "echo x > ../.opencode/plugins/a.ts"}),
                         call("write", {"path": "../.opencode/agents/a.md", "content": "x"}),
                         call("write", {"path": "~/opencode.json", "content": "{}"}),
                         call("write", {"path": "../.opencode/plugin/b.js", "content": ""})):
                with self.subTest(setup=setup, data=data["input"]):  # or, initialized, the nested protected glob
                    self.blocked(fx, data, r"BLOCKED \[G-(TOOL|FILE)-04\]")

    def test_browser_tools(self):
        from sdlc_engine.adapters import opencode

        fx = self.fixture("init")
        (fx.root / ".env").write_text("A=1\n")
        for name in ("browser_files_upload", "browser_files_drop", "browser.files_upload"):
            with self.subTest(name=name):
                self.blocked(fx, call(name, {"tabID": "t", "ref": "e1", "paths": ["README.md"]}), r"G-FAIL-05.*'browser")
        for name, inp in (("browser_tabs_open", {"path": ".env"}), ("browser_navigate", {"tabID": "t", "path": ".env"}),
                          ("browser.tabs_open", {"path": "~/.ssh/id_ed25519"})):
            with self.subTest(name=name, inp=inp):
                self.blocked(fx, call(name, inp), r"BLOCKED \[G-SEC-")
        for name, inp in (("browser_tabs_open", {"url": "https://example.com"}), ("browser_tabs_open", {"path": "README.md"}),
                          ("browser_snapshot", {"tabID": "t"}), ("browser_files_list", {"tabID": "t"}),
                          ("console_watch_watch", {"events": ["x"]})):
            with self.subTest(name=name, inp=inp):
                rc, err, _ = run_opencode(fx, "tool", call(name, inp))
                self.assertEqual(rc, 0, err)
        table = json.loads(TOOLS.read_text())["tools"]
        for name in ("browser_files_upload", "browser_files_drop", "browser_tabs_open", "browser_navigate",
                     "browser_evaluate", "browser_lighthouse", "console_watch_watch", "console_watch_events"):
            self.assertIn(name, table)
            self.assertEqual(opencode.TOOL_CLASSES[name], table[name]["class"])

    def test_machine_paths_as_opencode_reads_them(self):
        fx = self.fixture("plain")
        for path in ("C:\\x", "notes:1.txt", "local:rel", "a:/x", "http://x/y"):
            with self.subTest(path=path):
                rc, err, _ = run_opencode(fx, "tool", call("write", {"path": path, "content": "x"}))
                self.assertNotIn("another machine", err)
        for path in ("local:/x", "LOCAL:/x", "gpu:~/p", "ab:/x", "win:C:\\x", "wrk_1:/w", "local:\\x"):
            with self.subTest(path=path):
                self.blocked(fx, call("write", {"path": path, "content": "x"}), "another machine")
        self.blocked(fx, call("shell", {"command": "ls", "workdir": "gpu:~/p"}), "another machine")
        env = "*** Begin Patch\n*** Environment ID: remote\n*** Add File: {}\n+x\n*** End Patch\n"
        rc, err, _ = run_opencode(fx, "tool", call("patch", {"patchText": env.format("src/ok.py")}))
        self.assertEqual(rc, 0, err)
        (fx.root / ".env").unlink(missing_ok=True)
        self.blocked(fx, call("patch", {"patchText": env.format(".env")}), r"BLOCKED \[G-SEC-")


class Round4(unittest.TestCase):
    """Review round 3: R3-1 (paths placed as OpenCode places them: `~/` joined to the home directory, `~user` a relative
    name, a `workdir` folded before links are followed, shell.ts:489), R3-2 (a whole `.opencode` folder put above the
    repo), R3-3 (a `file:` or `workspace:` address, a line suffix and percent-encoding in the browser's path,
    plugin-browser files.ts:74-103), R3-4 (`browser_fill_form`), R3-5 (workspace ids of any length)."""

    def fixture(self, setup):
        fx = guard_corpus.Fixture(setup)
        self.addCleanup(fx.close)
        self.assertTrue((fx.root / "homebin").is_symlink())  # the fixture's link to {home}/bin
        return fx

    def rule(self, fx, data):
        rc, err, _ = run_opencode(fx, "tool", data)
        m = re.search(r"BLOCKED \[([A-Z]+-[A-Z]+-\d+)\]", err)
        return rc, m.group(1) if m else None

    def same(self, fx, spelled, reference):
        want = self.rule(fx, reference)
        self.assertEqual(want[0], 2, reference)
        self.assertEqual(self.rule(fx, spelled), want, spelled)

    def test_paths_placed_as_opencode_places_them(self):
        for setup in ("plain", "init"):
            fx = self.fixture(setup)
            pairs = [("~//bin/tool", "~/bin/tool"), ("~///.zshrc", "~/.zshrc")]
            if setup == "init":
                pairs += [("~root/../.aiops/config/protected-paths", ".aiops/config/protected-paths"),
                          ("~root/../.aiops/install-state.json", ".aiops/install-state.json")]
            for spelled, reference in pairs:
                with self.subTest(setup=setup, path=spelled):
                    self.same(fx, call("write", {"path": spelled, "content": "x"}),
                              call("write", {"path": reference, "content": "x"}))
                    self.same(fx, call("patch", {"patchText": f"*** Begin Patch\n*** Add File: {spelled}\n+x\n*** End Patch\n"}),
                              call("patch", {"patchText": f"*** Begin Patch\n*** Add File: {reference}\n+x\n*** End Patch\n"}))
            if setup == "init":
                for workdir in ("~root/..", "homebin/..", "~root/../src/.."):
                    with self.subTest(setup=setup, workdir=workdir):
                        self.same(fx, call("shell", {"command": "rm -rf .aiops", "workdir": workdir}),
                                  call("shell", {"command": "rm -rf .aiops", "workdir": "."}))
        fx = self.fixture("plain")
        rc, err, _ = run_opencode(fx, "tool", call("write", {"path": "~root/x.txt", "content": "x"}))
        self.assertEqual(rc, 0, err)  # a relative name under the cwd, as OpenCode reads it

    def test_opencode_folder_above_the_repo(self):
        for setup in ("plain", "init"):
            fx = self.fixture(setup)
            # sources outside the repo, so only the destination decides (a source in the repo meets the lock first)
            for command in ("mv ../outside/d ../.opencode", "ln -s ../outside/d ../.opencode",
                            "cp -r ../outside/d/plugins ../.opencode/", "mv ../outside/d ~/.opencode",
                            "cp -r ../outside/d ../../.opencode", "mv ../outside/d/plugins ../.opencode/plugins"):
                with self.subTest(setup=setup, command=command):
                    rc, err, _ = run_opencode(fx, "tool", call("shell", {"command": command}))
                    self.assertEqual(rc, 2, err)
                    self.assertRegex(err, r"BLOCKED \[G-(TOOL|FILE)-0[45]\]")

    def test_browser_addresses(self):
        fx = self.fixture("init")
        (fx.root / ".env").write_text("A=1\n")
        for name, inp in (("browser_tabs_open", {"url": f"file://{fx.root}/.env"}),
                          ("browser_tabs_open", {"url": "file:.env"}), ("browser_tabs_open", {"url": "FILE:.env"}),
                          ("browser_navigate", {"tabID": "t", "url": f"file://{fx.root}/%2eenv"}),
                          ("browser_tabs_open", {"path": "%2eenv"}), ("browser_tabs_open", {"path": ".env:12"}),
                          ("browser_tabs_open", {"path": ".env#L3"}),
                          ("browser_tabs_open", {"url": "workspace://ses_1/.env"}),
                          ("browser_navigate", {"tabID": "t", "path": f"file://{fx.root}/.env"})):
            with self.subTest(name=name, inp=inp):
                rc, err, _ = run_opencode(fx, "tool", call(name, inp))
                self.assertEqual(rc, 2, err)
                self.assertRegex(err, r"BLOCKED \[G-(SEC|FAIL)-")
        for inp in ({"url": "https://example.com/file:.env"}, {"url": "https://example.com/?p=%2eenv"},
                    {"path": "README.md"}, {"url": f"file://{fx.root}/README.md"}):
            with self.subTest(inp=inp):
                rc, err, _ = run_opencode(fx, "tool", call("browser_tabs_open", inp))
                self.assertEqual(rc, 0, err)

    def test_fill_form_and_the_count(self):
        from sdlc_engine.adapters import opencode

        table = json.loads(TOOLS.read_text())["tools"]
        self.assertEqual(table["browser_fill_form"]["class"], "allowed")
        self.assertEqual(opencode.TOOL_CLASSES["browser_fill_form"], opencode.A)
        self.assertEqual(len(table), 100)
        self.assertIn("100 built-in tool names", (ROOT / "docs" / "architecture.md").read_text())

    def test_workspace_ids_of_any_length(self):
        fx = self.fixture("plain")
        rc, err, _ = run_opencode(fx, "tool", call("write", {"path": "wrk_" + "a" * 80 + ":/w", "content": "x"}))
        self.assertEqual(rc, 2, err)
        self.assertIn("another machine", err)


class Round5(unittest.TestCase):
    """Review round 4: R4-1 (a path reaches the guards as OpenCode's absolute path where their reading could differ:
    after a `~` expansion, when a component starts with `~`, or when a `..` folds elsewhere than `realpath` lands; so
    `./~name` and a link followed by `..` are judged where OpenCode writes, closing R3-6 for OpenCode; any other path
    goes as written, 0041 R-3), R4-2 (a shell
    `workdir` outside an initialized repo is refused), R4-3 (the browser plugin reads `\\` as `/`, files.ts:100),
    R4-5 (the adapter's import loads no `typing`)."""

    def fixture(self, setup):
        fx = guard_corpus.Fixture(setup)
        self.addCleanup(fx.close)
        return fx

    def rule(self, fx, data):
        rc, err, _ = run_opencode(fx, "tool", data)
        m = re.search(r"BLOCKED \[([A-Z]+-[A-Z]+-\d+)\]", err)
        return rc, m.group(1) if m else None

    def same(self, fx, spelled, reference):
        want = self.rule(fx, reference)
        self.assertEqual(want[0], 2, reference)
        self.assertEqual(self.rule(fx, spelled), want, spelled)

    def test_dot_tilde_paths(self):
        fx = self.fixture("init")
        for spelled, reference in (("./~root/../.aiops/config/protected-paths", ".aiops/config/protected-paths"),
                                   ("./~root/../src/app.py", "src/app.py"),
                                   (".//~nobody/../src/app.py", "src/app.py"),
                                   ("././~x/../.aiops/install-state.json", ".aiops/install-state.json"),
                                   ("homebin/../src/app.py", "src/app.py")):
            for tool in ("write", "patch"):
                with self.subTest(path=spelled, tool=tool):
                    if tool == "write":
                        self.same(fx, call("write", {"path": spelled, "content": "x"}),
                                  call("write", {"path": reference, "content": "x"}))
                    else:
                        body = "*** Begin Patch\n*** Update File: {}\n@@\n-x\n+y\n*** End Patch\n"
                        (fx.root / "src" / "app.py").write_text("x\n")
                        self.same(fx, call("patch", {"patchText": body.format(spelled)}),
                                  call("patch", {"patchText": body.format(reference)}))
        rc, err, _ = run_opencode(fx, "tool", call("read", {"path": "./~root/../README.md"}))
        self.assertEqual(rc, 0, err)

    def test_workdir_outside_an_initialized_repo(self):
        fx = self.fixture("init")
        for workdir, command in (("~", "rm -rf {root}/.aiops"), ("~/x/..", "rm -rf ../repo/.aiops"),
                                 ("{home}", "echo x > {root}/src/app.py"), ("..", "ls"), ("/", "ls")):
            with self.subTest(workdir=workdir):
                rc, err, _ = run_opencode(fx, "tool", call("shell", {"command": command, "workdir": workdir}))
                self.assertEqual(rc, 2, err)
                self.assertRegex(err, r"BLOCKED \[G-FAIL-05\].*workdir")
        for workdir in ("src", ".", "{root}/src", "src/.."):
            with self.subTest(workdir=workdir):
                rc, err, _ = run_opencode(fx, "tool", call("shell", {"command": "ls", "workdir": workdir}))
                self.assertEqual(rc, 0, err)
        # a relative workdir is read from the call's cwd, not the engine's own: from src, `..` is the repo
        rc, err, _ = run_opencode(fx, "tool", call("shell", {"command": "rm -rf .aiops", "workdir": ".."},
                                                   cwd="{root}/src"))
        self.assertEqual(rc, 2, err)
        self.assertIn("BLOCKED [G-ART-05]", err)
        fx = self.fixture("plain")  # no gates to step around
        rc, err, _ = run_opencode(fx, "tool", call("shell", {"command": "ls", "workdir": "~"}))
        self.assertEqual(rc, 0, err)

    def test_browser_backslashes(self):
        fx = self.fixture("init")
        (fx.root / ".env").write_text("A=1\n")
        for inp in ({"path": ".\\.env"}, {"path": "src\\..\\.env"}, {"url": f"file://{fx.root}/src%5C..%5C.env"},
                    {"path": f"file://{fx.root}/src\\..\\.env"}, {"path": "src%5C..%5C.env"}):
            with self.subTest(inp=inp):
                rc, err, _ = run_opencode(fx, "tool", call("browser_tabs_open", inp))
                self.assertEqual(rc, 2, err)
                self.assertRegex(err, r"BLOCKED \[G-SEC-")

    def test_import_loads_no_typing(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine.adapters import opencode; "
                "assert 'typing' not in sys.modules, 'typing'")
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class Cleanup0041(unittest.TestCase):
    """0041 R-1 (a shell `workdir` in a nested git repo is refused, and one whose repo git can't read; review round 5,
    R5-1) and R-2 (no module-level `urllib` import; R5-2)."""

    def fixture(self, setup):
        fx = guard_corpus.Fixture(setup)
        self.addCleanup(fx.close)
        return fx

    def shell(self, fx, workdir, command="ls"):
        return run_opencode(fx, "tool", call("shell", {"command": command, "workdir": workdir}))

    def test_nested_repo_workdir(self):
        fx = self.fixture("init")
        subprocess.run(["git", "init", "-q", str(fx.root / "nested")], check=True)
        (fx.root / "nested" / "sub").mkdir()
        for workdir in ("nested", "nested/sub", "src/../nested", "{root}/nested"):
            with self.subTest(workdir=workdir):
                rc, err, _ = self.shell(fx, workdir, "rm -rf ../.aiops")
                self.assertEqual(rc, 2, err)
                self.assertIn("BLOCKED [G-FAIL-05]", err)
                self.assertIn("nested", err)
        for workdir in ("src", ".", "{root}"):
            with self.subTest(workdir=workdir):
                rc, err, _ = self.shell(fx, workdir)
                self.assertEqual(rc, 0, err)
        fx = self.fixture("plain")
        subprocess.run(["git", "init", "-q", str(fx.root / "nested")], check=True)
        rc, err, _ = self.shell(fx, "nested")
        self.assertEqual(rc, 0, err)

    def test_unreadable_workdir_repo(self):
        fx = self.fixture("init")
        (fx.root / "broken").mkdir()
        (fx.root / "broken" / ".git").write_text("gitdir: /nonexistent/gitdir\n")
        rc, err, _ = self.shell(fx, "broken")
        self.assertEqual(rc, 2, err)
        self.assertIn("BLOCKED [G-FAIL-03]", err)
        from sdlc_engine import machine
        from sdlc_engine.adapters import opencode

        with mock.patch.object(machine, "git", return_value=None):
            with self.assertRaises(opencode.Blocked) as cm:
                opencode._inside(str(fx.root / "src"), str(fx.root), "src")
        self.assertIn("G-FAIL-03", str(cm.exception))

    def test_missing_or_git_dir_workdir(self):
        """0041 review round 1, R1-4: a `workdir` that doesn't exist, or a git directory itself (no work tree), is
        refused with G-FAIL-03 and a message that names that cause, not an unreadable repository."""
        fx = self.fixture("init")
        for workdir, cause in (("missing", "doesn't exist"), ("src/missing/deeper", "doesn't exist"),
                               (".git", "git directory"), (".git/hooks", "git directory")):  # fmt: skip
            with self.subTest(workdir=workdir):
                rc, err, _ = self.shell(fx, workdir)
                self.assertEqual(rc, 2, err)
                self.assertIn("BLOCKED [G-FAIL-03]", err)
                self.assertIn(cause, err)
                self.assertNotIn("git can't read", err)

    def test_no_module_level_urllib(self):
        import ast

        tree = ast.parse((ROOT / "lib" / "sdlc_engine" / "adapters" / "opencode.py").read_text())
        for node in tree.body:
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                self.assertFalse(name.startswith("urllib"), name)


if __name__ == "__main__":
    unittest.main()
