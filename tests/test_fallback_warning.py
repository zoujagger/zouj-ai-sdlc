"""0053 S19 (AC-5; contract 13): a hook that ran the first `python3` on PATH, as /usr/bin/python3 is missing, says so
once per session and decides the same; `sdlc doctor` reports it with what each bound launcher records.

Each hook call is a process of its own, as in a session. A driver makes `os.access` say that /usr/bin/python3 can't be
run, for the engine only, and keeps the markers in a directory of the test."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import unittest
import uuid
from unittest import mock

from helpers import INTENT, ROOT, VERSION_ARGS, PlacedEngine, RepoCase, put_old_launcher, render_launcher

from sdlc_engine import compat, fallback

HOOKS = ROOT / "lib" / "sdlc_engine" / "resources" / "hooks"
FIXTURES = ROOT / "tests" / "fixtures" / "launchers"
WARNING = "zouj-ai-sdlc: warning: /usr/bin/python3 is missing, so this hook ran the first python3 on PATH ("
PLUGIN_FIX = "Fix: install Python 3.9 or later as /usr/bin/python3"
LAUNCHER_FIX = "Fix: run sdlc repair in your own terminal from the engine this repository should run"

ACCESS = """import os, sys
real = os.access
os.access = lambda path, mode, **kw: False if path == "/usr/bin/python3" else real(path, mode, **kw)
"""
# argv: lib, marker directory ("" for the real one), "missing" or "present", route, then the entry point's arguments
DRIVER = """import os, sys
lib, markers, state, route, *args = sys.argv[1:]
if state == "missing":
    real = os.access
    os.access = lambda path, mode, **kw: False if path == "/usr/bin/python3" else real(path, mode, **kw)
sys.path.insert(0, lib)
if markers:
    from sdlc_engine import fallback
    fallback.MARKER_DIR = markers
if route == "gate":
    from sdlc_engine.cli_hooks import dispatch
    rc = dispatch(args[0])
elif route == "codex":
    from sdlc_engine.adapters.codex import main
    rc = main(args)
elif route == "opencode":
    from sdlc_engine.adapters.opencode import main
    rc = main(args)
else:
    from sdlc_engine.adapters.claude_code import main
    rc = main(args)
sys.stdout.flush()
if os.environ.get("SHOW_MODULES"):
    print("MODULES", sorted(m for m in ("sdlc_engine.fallback", "hashlib") if m in sys.modules))
sys.exit(rc)
"""


class Case(RepoCase):
    def setUp(self):
        super().setUp()
        self.markers = self.temp_home / "markers"
        self.markers.mkdir()
        self.env["CLAUDE_PROJECT_DIR"] = str(self.root)
        self.env["SDLC_AUDIT_LOG"] = "off"

    def call(self, route, *args, session="s1", command="ls", missing=True, markers=None, cwd=None, env=None, **more):
        cwd = str(cwd or self.root)
        if route in ("codex", "opencode"):
            put_old_launcher(self.root, route)  # a call with no version comes from one (0059)
        payload = {
            "opencode": {"v": 1, "event": args[0] if args else "tool", "tool": "shell", "input": {"command": command},
                         "codemode": False, "sessionID": session, "agent": "build", "cwd": cwd},
        }.get(route, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                      "cwd": cwd, "session_id": session, **more})  # fmt: skip
        if session is None:
            payload.pop("session_id", payload.pop("sessionID", None))
        argv = [str(ROOT / "lib"), str(self.markers) if markers is None else markers, "missing" if missing else "present"]
        return subprocess.run([sys.executable, "-I", "-c", DRIVER, *argv, route, *args], input=json.dumps(payload),
                              cwd=cwd, env={**self.env, **(env or {})}, capture_output=True, text=True, timeout=60)  # fmt: skip

    def warned(self, r, fix=PLUGIN_FIX, status=0):
        self.assertEqual(r.returncode, status, r.stderr)
        self.assertEqual(r.stderr.count(WARNING), 1, r.stderr)
        self.assertIn(fix, r.stderr)
        self.assertIn("deprecated and goes at 1.0", r.stderr)

    def silent(self, r, status=0):
        self.assertEqual(r.returncode, status, r.stderr)
        self.assertNotIn("/usr/bin/python3 is missing", r.stderr + r.stdout)


class Once(Case):
    def test_first_call_warns_second_silent(self):
        plain = self.call("claude", "bash", missing=False)
        first, second = self.call("claude", "bash"), self.call("claude", "bash")
        self.warned(first)
        self.assertEqual(json.loads(first.stdout), {"systemMessage": first.stderr.strip()})
        self.silent(second)
        self.assertEqual((second.returncode, second.stdout, second.stderr), (plain.returncode, plain.stdout, plain.stderr))

    def test_other_session_warns(self):
        self.warned(self.call("claude", "bash"))
        self.warned(self.call("claude", "bash", session="s2"))
        self.warned(self.call("claude", "bash", env={"CLAUDE_PROJECT_DIR": str(self.temp_home)}))
        self.warned(self.call("codex", "pre-tool-use"), LAUNCHER_FIX)
        push = "git push --force origin x"  # OpenCode shows blocks only (V-2)
        self.warned(self.call("opencode", "tool", command=push), LAUNCHER_FIX, status=2)
        self.silent(self.call("opencode", "tool", command=push), status=2)
        for r in (self.call("claude", "bash"), self.call("claude", "bash", session="s2"),
                  self.call("codex", "pre-tool-use")):  # fmt: skip
            self.silent(r)

    def test_no_usable_id(self):
        for session in (None, "", "x" * 129, "a/b", 7):
            with self.subTest(session=session):
                for _ in range(2):
                    self.warned(self.call("claude", "bash", session=session))
        self.assertEqual(os.listdir(self.markers), [])
        self.warned(self.call("claude", "bash", session="x" * 128))
        self.silent(self.call("claude", "bash", session="x" * 128))


class Marker(Case):
    def name(self, session="s1", route="claude-plugin", root=None):
        key = f"{route}\0{root or self.root}\0{session}".encode()
        return f"zouj-ai-sdlc-warned.{os.geteuid()}.{hashlib.sha256(key).hexdigest()[:32]}"

    def test_name_holds_no_id(self):
        self.call("claude", "bash", session="session-7f3a")
        (name,) = os.listdir(self.markers)
        self.assertRegex(name, rf"^zouj-ai-sdlc-warned\.{os.geteuid()}\.[0-9a-f]{{32}}$")
        self.assertEqual(name, self.name("session-7f3a"))
        self.assertNotIn("7f3a", name.replace(self.name("session-7f3a"), ""))
        self.assertEqual(stat.S_IMODE((self.markers / name).stat().st_mode), 0o700)

    def test_planted_entries(self):
        path, mine = self.markers / self.name(), self.temp_home / "mine"
        mine.mkdir()
        for kind in ("file", "link", "dangling"):
            with self.subTest(kind):
                if kind == "file":
                    path.write_text("x")
                else:
                    path.symlink_to(mine if kind == "link" else self.temp_home / "nowhere")
                before = os.lstat(path)
                for _ in range(2):
                    self.warned(self.call("claude", "bash"))
                after = os.lstat(path)
                self.assertEqual((after.st_ino, after.st_mtime_ns, after.st_mode), (before.st_ino, before.st_mtime_ns, before.st_mode))
                self.assertEqual(os.listdir(mine), [])
                self.assertFalse((self.temp_home / "nowhere").exists())
                path.unlink()

    def test_another_owner(self):
        from sdlc_engine import fallback

        real = os.lstat

        def other(path, **kw):
            st = real(path, **kw)
            return os.stat_result([*st[:4], os.geteuid() + 1, *st[5:10]])

        with mock.patch.object(fallback, "MARKER_DIR", str(self.markers)):
            self.assertTrue(fallback.warn_once("codex", "/r", "s"))
            self.assertFalse(fallback.warn_once("codex", "/r", "s"))
            with mock.patch.object(os, "lstat", other):
                self.assertTrue(fallback.warn_once("codex", "/r", "s"))
        with mock.patch.object(fallback, "MARKER_DIR", str(self.markers / "absent")):  # can't be made: warns
            self.assertTrue(fallback.warn_once("codex", "/r", "s"))

    def test_real_tmp(self):
        session = uuid.uuid4().hex
        path = os.path.join("/tmp", self.name(session))
        self.assertFalse(os.path.lexists(path))
        try:
            self.warned(self.call("claude", "bash", session=session, markers=""))
            self.assertEqual(stat.S_IMODE(os.lstat(path).st_mode), 0o700)
            self.silent(self.call("claude", "bash", session=session, markers=""))
        finally:
            if os.path.isdir(path):
                os.rmdir(path)


class Routes(Case):
    def test_block_keeps_its_text(self):
        plain = self.call("claude", "bash", command="git push --force origin x", missing=False)
        r = self.call("claude", "bash", command="git push --force origin x")
        self.warned(r, status=2)
        self.assertIn("BLOCKED [G-BASH-03]", plain.stderr)
        self.assertTrue(r.stderr.startswith(plain.stderr), r.stderr)
        self.assertEqual(r.stdout, "")

    def test_gate_guard_and_prompt(self):
        r = self.call("gate", "pre-bash")
        self.warned(r)
        self.assertEqual(json.loads(r.stdout), {"systemMessage": r.stderr.strip()})
        self.silent(self.call("gate", "pre-bash"))
        self.silent(self.call("claude", "bash"))  # one route, so one warning for both hooks of a call
        r = self.call("gate", "prompt", session="s2", prompt="hello")
        self.warned(r)
        self.assertEqual(json.loads(r.stdout), {"systemMessage": r.stderr.strip()})
        blocked = self.call("gate", "pre-bash", session="s3", command="echo x > .aiops/config.json")
        self.warned(blocked, status=2)
        self.assertLess(blocked.stderr.index("BLOCKED ["), blocked.stderr.index(WARNING))
        self.assertEqual(blocked.stdout, "")

    def test_output_that_is_there_is_kept(self):
        plain = self.call("gate", "session-start", missing=False)
        r = self.call("gate", "session-start")
        self.silent(r)
        self.assertEqual(r.stdout, plain.stdout)  # text for the agent: no JSON is mixed into it
        self.assertTrue(plain.stdout)
        r = self.call("gate", "pre-bash")  # so the session's one warning is kept for a hook the human sees (C-3)
        self.warned(r)
        self.assertEqual(json.loads(r.stdout), {"systemMessage": r.stderr.strip()})
        self.write("intent", INTENT)
        r = self.call("gate", "prompt", session="s2", prompt="Intent Approved 0001")
        self.warned(r)
        out = json.loads(r.stdout)  # one JSON object, with both
        self.assertIn("additionalContext", out["hookSpecificOutput"])
        self.assertIn("/usr/bin/python3 is missing", out["systemMessage"])

    def test_launcher_routes(self):
        for route, event in (("codex", "pre-tool-use"), ("opencode", "tool")):
            with self.subTest(route):
                r = self.call(route, event)
                if route == "opencode":  # a plugin before 0.8 drops what an allowed call prints: the warning is kept
                    self.silent(r)
                    r = self.call(route, event, command="git push --force origin x")
                self.warned(r, LAUNCHER_FIX, status=2 if route == "opencode" else 0)
                self.assertEqual(r.stdout, "")
                self.assertNotIn(PLUGIN_FIX, r.stderr)
                r = self.call(route, event, session="s2", command="git push --force origin x")
                self.warned(r, LAUNCHER_FIX, status=2)
                self.assertTrue(r.stderr.startswith("BLOCKED [G-BASH-03]"), r.stderr)
        self.warned(self.call("codex", "user-prompt-submit", session="s3", prompt="hello"), LAUNCHER_FIX)

    def test_opencode_idle(self):
        """V-2: the plugin logs the idle check's stdout, and its stderr only when that is empty."""
        r = self.call("opencode", "idle")
        self.assertEqual((r.returncode, r.stdout.count(WARNING)), (0, 1), r.stderr)
        self.assertTrue(r.stdout.startswith("sdlc idle check: "), r.stdout)
        self.assertIn(LAUNCHER_FIX, r.stdout)
        self.silent(self.call("opencode", "idle"))
        self.silent(self.call("opencode", "tool", command="git push --force origin x"), status=2)

    def test_recorded_launcher_never_warns(self):
        for route, event in (("codex", "pre-tool-use"), ("opencode", "tool")):
            with self.subTest(route):
                r = self.call(route, event, *VERSION_ARGS, markers="", env={"SHOW_MODULES": "1"})
                self.silent(r)
                self.assertNotIn("sdlc_engine.fallback", r.stdout)

    def test_pre_f2_launchers(self):
        """The 0.7.4 launchers themselves: their /usr/bin/python3 is renamed, and `python3` on PATH is a stand-in that
        hides it from the engine too."""
        bindir = self.temp_home / "path"
        bindir.mkdir()
        fake = bindir / "python3"
        fake.write_text(f"#!{sys.executable} -I\n{ACCESS}i = sys.argv.index('-c')\ncode = sys.argv[i + 1]\n"
                        "sys.argv = ['-c'] + sys.argv[i + 2:]\nexec(compile(code, '-c', 'exec'))\n")  # fmt: skip
        fake.chmod(0o755)
        env = {**self.env, "PATH": f"{bindir}:/usr/bin:/bin", "ZOUJ_SDLC_LIB": str(ROOT / "lib")}
        put_old_launcher(self.root)
        for harness, event in (("codex", "pre-tool-use"), ("opencode", "tool")):
            session, command = uuid.uuid4().hex, "ls" if harness == "codex" else "git push --force origin x"
            status = 0 if harness == "codex" else 2
            marker = os.path.join("/tmp", Marker.name(self, session, harness))
            old = self.temp_home / f"{harness}-old.sh"
            old.write_text((FIXTURES / f"{harness}-hook-0.7.4.sh").read_text().replace("/usr/bin/python3", "/usr/bin/no-python3"))
            new = render_launcher(harness, self.temp_home / f"{harness}-new.sh", fake, ROOT / "lib", VERSION_ARGS[1])
            payload = {"codex": {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                                 "cwd": str(self.root), "session_id": session},
                       "opencode": {"v": 1, "event": "tool", "tool": "shell", "input": {"command": command},
                                    "codemode": False, "sessionID": session, "agent": "build", "cwd": str(self.root)}}[harness]  # fmt: skip

            def run(path, *args, event=event, payload=payload):
                return subprocess.run(["sh", str(path), event, *args], input=json.dumps(payload), cwd=self.root, env=env,
                                      capture_output=True, text=True, timeout=60)  # fmt: skip

            with self.subTest(harness):
                try:
                    self.silent(run(new, "--engine", str(fake), str(ROOT / "lib"), VERSION_ARGS[1]), status=status)
                    self.warned(run(old), LAUNCHER_FIX, status=status)
                    self.silent(run(old), status=status)
                finally:
                    for path in (marker, fallback.marker(compat.route(harness, "call"), "", session)):  # and 0059's
                        if os.path.isdir(path):
                            os.rmdir(path)


class Cost(Case):
    def test_not_imported_normally(self):
        for route, args in (("claude", ("bash",)), ("gate", ("pre-edit",))):
            with self.subTest(route):
                r = self.call(route, *args, missing=False, markers="", env={"SHOW_MODULES": "1"})
                self.assertNotIn("sdlc_engine.fallback", r.stdout)
                if route == "claude":
                    self.assertEqual(r.stdout, "MODULES []\n", r.stderr)


class Doctor(PlacedEngine, Case):
    def test_rows(self):
        from sdlc_engine import engine_record

        real = os.access
        out = self.run_sdlc("doctor").stdout
        self.assertIn("✓ /usr/bin/python3", out)
        self.assertNotIn("launcher", out)  # nothing bound
        with mock.patch.object(os, "access", lambda p, m, **kw: p != "/usr/bin/python3" and real(p, m, **kw)):
            out = self.run_sdlc("doctor").stdout
        self.assertIn("! " + WARNING.partition("warning: ")[2], out)
        self.assertIn(PLUGIN_FIX[len("Fix: "):], out)
        lib = self.temp_home / "opt" / "lib"
        (lib / "sdlc_engine").mkdir(parents=True)
        version = lib / "sdlc_engine" / "_version.py"
        version.write_text('VERSION = "1.2.3"\n')
        engine = engine_record.Engine("/usr/bin/python3", str(lib), "1.2.3")
        second = {"codex": ".codex/hooks.json", "opencode": ".opencode/plugins/sdlc-zouj.ts"}
        local = self.root / ".aiops/state/local-projections.json"
        with mock.patch.object(engine_record, "running", lambda: engine):
            for harness in ("codex", "opencode"):
                self.assertEqual(self.run_sdlc("bind", harness).returncode, 0)
                path = self.root / f".{harness}" / "sdlc-hook.sh"
                row = f"{harness} launcher .{harness}/sdlc-hook.sh: "
                good = f"✓ {row}records ~/opt/lib 1.2.3, run by /usr/bin/python3"
                self.assertIn(good, self.run_sdlc("doctor").stdout)

                def bad(text, status=True):  # 0053 review C-6, L-2: never a tick when no guard can run
                    r = self.run_sdlc("doctor")
                    self.assertIn(f"✗ {harness} {text}", r.stdout)
                    self.assertNotIn(f"✓ {harness} launcher", r.stdout)
                    self.assertEqual(r.returncode, 1)
                    self.assertIn(f"! {harness} {text}", self.run_sdlc("status").stdout)

                other = self.root / second[harness]
                data = other.read_bytes()
                other.unlink()
                bad(f"hooks {second[harness]}: missing on this machine: run sdlc repair")
                other.write_bytes(data.replace(b"/opt/lib", b"/opt/evil"))
                bad(f"hooks {second[harness]}: changed since the engine wrote it: run sdlc repair to see the difference")
                other.write_bytes(data)
                text = path.read_bytes()
                path.write_bytes(text + b"exit 0\n")
                bad(f"launcher .{harness}/sdlc-hook.sh: changed since the engine wrote it")
                path.write_bytes(text)
                ledger = local.read_text()
                doc = json.loads(ledger)
                entry = doc["projections"].pop(f".{harness}/sdlc-hook.sh")
                local.write_text(json.dumps(doc))
                bad(f"launcher .{harness}/sdlc-hook.sh: not written by sdlc on this machine: look at it, delete it")
                shutil.rmtree(lib / "sdlc_engine")
                local.write_text(ledger)
                bad(f"launcher .{harness}/sdlc-hook.sh: the engine it records is gone (~/opt/lib 1.2.3, run by "
                    "/usr/bin/python3): run sdlc repair from the engine this repository should run")  # fmt: skip
                (lib / "sdlc_engine").mkdir()
                version.write_text('VERSION = "1.2.3"\n')
                moved = text.replace(b"1.2.3", b"1.2.4")  # recorded as written, but the two files differ
                path.write_bytes(moved)
                entry["owners"][harness]["sha256"] = hashlib.sha256(moved).hexdigest()
                doc["projections"][f".{harness}/sdlc-hook.sh"] = entry
                local.write_text(json.dumps(doc))
                bad(f"hooks {second[harness]}: names another engine than the launcher: run sdlc repair")
                old = (FIXTURES / f"{harness}-hook-0.7.4.sh").read_bytes()
                path.write_bytes(old)
                entry["owners"][harness]["sha256"] = hashlib.sha256(old).hexdigest()
                local.write_text(json.dumps(doc))
                self.assertIn(f"! {row}written by a 0.7 release, which works until 1.0, and the engine is {VERSION_ARGS[1]}: run sdlc repair", self.run_sdlc("doctor").stdout)
                path.unlink()
                r = self.run_sdlc("doctor")
                self.assertIn(f"✗ {row}missing on this machine: run sdlc repair", r.stdout)
                self.assertEqual(r.returncode, 1)
            shutil.rmtree(self.root / ".aiops/state")  # a fresh clone holds neither the files nor their ledger
            missing = "missing on this machine: run sdlc repair"
            for command in ("doctor", "status"):
                out = self.run_sdlc(command).stdout
                for harness in ("codex", "opencode"):
                    self.assertIn(f"{harness} launcher .{harness}/sdlc-hook.sh: {missing}", out)
            self.write("intent", INTENT)
            self.assertEqual(self.run_sdlc("status", "0001").stdout.count(missing), 2)
            self.assertNotIn(missing, self.run_sdlc("status", "--json").stdout)
            (self.root / ".aiops/state").mkdir(exist_ok=True)
            (self.root / ".aiops/state/local-projections.json").write_text("{")
            self.assertIn("✗ .aiops/state/local-projections.json: it can't be read as JSON", self.run_sdlc("doctor").stdout)


class Hooks(unittest.TestCase):
    OLD = {  # sha256 of each hook at 0.7.4 without the comment on its `py=` line
        "engine": "f511eb21fddcb4fa51a58c5c2df40401202dc5e8516336d0498c46891953b4c4",
        "guard-bash": "2cd97749b6c6d13cb5b4382bd57919874cdf047a60c47d26552adc2da3495b0a",
        "guard-deploy": "84b78a3999cb911423e8977b2fc0f05adb46a2062dc8709660d43b9562d9ce66",
        "guard-files": "be79301699f0045887b0c8f05c27756a7a6b8c8f471173db78c1f0790810d40a",
        "guard-read": "740cf12b3af25eefdb60ed5593f1bd2aa975faf51f948b51a8c93880d481f3bc",
        "guard-tests": "454aad384f5983301b995ade4f0efd2a252eee68e870847134dcf83b00a18adf",
        "post-edit-format": "1833a01a1662e095543d6eee35a607806ad1e04a60640a600f52de7b1a4bdd36",
        "stop-verify": "9c2f7e6adec73d1a0c92d0aec2f7f5e518ddca20903afd6b9e1e356d0f10c16b",
    }
    COMMENT = "   # else the first python3 on PATH: deprecated, the engine warns once per session (0053); removed at 1.0"

    def test_comment_only(self):
        for name, sha in self.OLD.items():
            for base in (HOOKS, ROOT / "hooks"):
                with self.subTest(hook=name, base=base.name):
                    text = (base / f"{name}.sh").read_text()
                    self.assertEqual(text.count(self.COMMENT + "\n"), 1)
                    self.assertEqual(len(re.findall(r"^py=", text, re.M)), 1)
                    self.assertEqual(hashlib.sha256(text.replace(self.COMMENT, "").encode()).hexdigest(), sha)


if __name__ == "__main__":
    unittest.main()
