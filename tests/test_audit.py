"""0048: the audit log of guard decisions (lib/sdlc_engine/audit.py)."""

import errno
import fcntl
import json
import multiprocessing
import os
import re
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine import audit  # noqa: E402
from sdlc_engine.core import contracts, model  # noqa: E402

KEYS = ["ts", "v", "guard", "decision", "reason", "actor", "tool", "target"]
DEFAULT = ".aiops/logs/audit.jsonl"
SECRET = "hunter2-S3cr3t"


def write_many(root, writer, count):
    """One process of the parallel test: `count` events, each naming its writer and number."""
    sink = audit.FileAuditSink(root, "codex", {})
    for n in range(count):
        sink.record(make_call(root, paths=[f"w{writer}-{n}"]), model.ALLOW)


def make_call(root, action="write", paths=(), content="", tool="Write", hook="guard-files", role="target"):
    root = str(root)
    return model.ToolCall(
        action=action, paths=[model.PathArg(p, role) for p in paths], content=content, cwd=root, project_root=root,
        plugin_root=str(ROOT), home=root + "/home", path_dirs=tuple(os.environ["PATH"].split(":")), hook=hook,
        tool=tool,
    )  # fmt: skip


def block(rule="G-LOCK-01", reason="why", hook="guard-files"):
    return model.Decision.block(rule, hook, reason, "do this")


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        (self.root / ".aiops").mkdir()

    def config(self, value):
        text = value if isinstance(value, str) else json.dumps(value)
        (self.root / ".aiops" / "config.json").write_text(text)

    def record(self, call=None, decision=model.ALLOW, env=None, actor="claude-code"):
        audit.FileAuditSink(self.root, actor, env or {}).record(call or make_call(self.root, paths=["a.py"]), decision)

    def lines(self, rel=DEFAULT):
        path = self.root / rel
        return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


class Events(AuditCase):
    """S1: the v1 line."""

    def event(self, call, decision=model.ALLOW):
        return audit.event(call, decision, "codex", 1782223509.1234)

    def test_event_v1_shape(self):
        self.record()
        text = (self.root / DEFAULT).read_text()
        self.assertTrue(text.endswith("\n") and text.count("\n") == 1 and text.isascii())
        line = json.loads(text)
        self.assertEqual(list(line), KEYS)
        self.assertRegex(line.pop("ts"), r"\A\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z\Z")
        self.assertEqual(line, {"v": 1, "guard": "guard-files", "decision": "allow", "reason": None,
                                "actor": "claude-code", "tool": "Write", "target": "a.py"})  # fmt: skip
        blocked = self.event(make_call(self.root), block())
        self.assertEqual(blocked["ts"], "2026-06-23T14:05:09.123Z")
        self.assertEqual((blocked["decision"], blocked["reason"]),
                         ("block", "G-LOCK-01 editing code before Plan Approved"))  # fmt: skip
        self.assertEqual(self.event(make_call(self.root), block("G-NOPE-99"))["reason"], "G-NOPE-99")
        call = make_call(self.root, paths=["é\U0001f600" * 4000], tool="x" * 128)
        longest = json.dumps(self.event(call, block("G-GATE-07")), separators=(",", ":"))
        self.assertLessEqual(len(longest) + 1, 2048)
        self.assertGreater(len(self.event(call)["target"]), 50)

    def test_targets(self):
        r = self.root
        for call, want in (
            (make_call(r, paths=[f"{r}/src/x.py"]), "src/x.py"),
            (make_call(r, paths=["src/../y.py"]), "y.py"),
            (make_call(r, paths=[str(r)]), "."),
            (make_call(r, paths=["/etc/hosts"]), "/etc/hosts"),
            (make_call(r), None),
            (make_call(r, "search", ["src"], role="search-root", tool="Grep"), "src"),
            (make_call(r, "search", ["*.py"], role="glob", tool="Glob"), None),
            (make_call(r, "shell", content="git status"), "git"),
            (make_call(r, "shell", content="  A=1 B='x' git status"), "git"),
            (make_call(r, "shell", content="cd src && make"), "cd"),
            (make_call(r, "shell", content="if true; then ls; fi"), "if"),
            (make_call(r, "shell", content="/usr/bin/git status"), "other"),
            (make_call(r, "shell", content="no-such-program-0048"), "other"),
            (make_call(r, "shell", content=""), "other"),
            (make_call(r, "mcp", content='{"a": 1}', tool="mcp__x__deploy"), None),
            (make_call(r, "other"), None),
        ):
            with self.subTest(call=call):
                self.assertEqual(self.event(call)["target"], want)
        for path in ("/h/me/n.txt", "~/n.txt"):
            target = [model.PathArg(path, "target")]
            home = model.ToolCall("write", target, "", "/r", "/r", "/p", "/h/me", (), "guard-files")
            self.assertEqual(self.event(home)["target"], "~/n.txt")

    def test_planted_secrets_never_reach_the_log(self):
        r = self.root
        calls = [
            make_call(r, "shell", content=f"curl -H 'Authorization: {SECRET}' https://x.example", tool="Bash"),
            make_call(r, "shell", content=f"TOKEN={SECRET} git push", tool="Bash"),
            make_call(r, "shell", content=f'TOKEN="a {SECRET} b" git push', tool="Bash"),
            make_call(r, "shell", content=f"{SECRET}", tool="Bash"),
            make_call(r, "shell", content=f"/x/{SECRET} --y", tool="Bash"),
            make_call(r, "write", ["a.py"], content=SECRET),
            make_call(r, "search", [f"{SECRET}*"], role="glob", tool="Grep"),
            make_call(r, "mcp", content=json.dumps({"token": SECRET}), tool="mcp__x__deploy"),
            make_call(r, "write", ["a.py"], tool=f"Write {SECRET}"),
        ]
        for call in calls:
            self.record(call)
            self.record(call, block(reason=f"quotes {SECRET}"))
        text = (r / DEFAULT).read_text()
        self.assertEqual(len(text.splitlines()), 2 * len(calls))
        self.assertNotIn(SECRET, text)

    def test_sink_conforms_to_the_contract(self):
        self.assertIsInstance(audit.FileAuditSink(self.root, "codex", {}), contracts.AuditSink)


class Settings(AuditCase):
    """S1: R-6, where the log goes."""

    def where(self, env=None):
        path, problem = audit.setting(self.root, env or {})
        return (os.path.relpath(path, self.root) if path else None), bool(problem)

    def test_settings(self):
        env = "SDLC_AUDIT_LOG"
        self.assertEqual(self.where(), (DEFAULT, False))
        for value, want in (
            ({}, (DEFAULT, False)),
            ("{broken", (DEFAULT, False)),
            ({"audit_log": True}, (DEFAULT, False)),
            ({"audit_log": False}, (None, False)),
            ({"audit_log": "logs/a.jsonl"}, ("logs/a.jsonl", False)),
            ({"audit_log": "../a.jsonl"}, (None, True)),
            ({"audit_log": "x/../../a.jsonl"}, (None, True)),
            ({"audit_log": str(self.root / "a.jsonl")}, (None, True)),
            ({"audit_log": "~/a.jsonl"}, (None, True)),
            ({"audit_log": ".git/a.jsonl"}, (None, True)),
            ({"audit_log": "x/../.GIT/a.jsonl"}, (None, True)),
            ({"audit_log": "a.log"}, (None, True)),
            ({"audit_log": "a\0.jsonl"}, (None, True)),
            ({"audit_log": ""}, (None, True)),
            ({"audit_log": 1}, (None, True)),
            ({"audit_log": None}, (None, True)),
        ):
            with self.subTest(config=value):
                self.config(value)
                self.assertEqual(self.where(), want)
        self.config({"audit_log": "logs/a.jsonl"})
        self.assertEqual(self.where({env: "off"}), (None, False))
        self.assertEqual(self.where({env: "on"}), ("logs/a.jsonl", False))
        self.assertEqual(self.where({env: ""}), ("logs/a.jsonl", False))
        self.assertEqual(self.where({env: "b.jsonl"}), ("b.jsonl", False))
        self.assertEqual(self.where({env: "../b.jsonl"}), ("../b.jsonl", False))
        self.assertEqual(self.where({env: "nonsense"}), (None, True))
        self.config({"audit_log": False})
        self.assertEqual(self.where({env: "on"}), (DEFAULT, False))

    def test_the_log_goes_where_it_is_set(self):
        (self.root / "logs").mkdir()
        self.config({"audit_log": "logs/a.jsonl"})
        self.record()
        self.assertEqual(len(self.lines("logs/a.jsonl")), 1)
        outside = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, outside)
        self.record(env={"SDLC_AUDIT_LOG": str(outside / "b.jsonl")})
        self.assertTrue((outside / "b.jsonl").is_file())
        self.record(env={"SDLC_AUDIT_LOG": "off"})
        self.assertFalse((self.root / ".aiops" / "logs").exists())

    def test_find_root(self):
        sub = self.root / "a" / "b"
        sub.mkdir(parents=True)
        self.assertEqual(audit.find_root(str(self.root)), str(self.root))
        self.assertIsNone(audit.find_root(str(sub)))  # no git repository: the engine doesn't look upward either
        (self.root / ".git").mkdir()
        self.assertEqual(audit.find_root(str(sub)), str(self.root))
        (sub / ".git").mkdir()  # a nested repository without .aiops/
        self.assertIsNone(audit.find_root(str(sub)))

    def test_no_aiops_writes_nothing(self):
        bare = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, bare)
        audit.log("codex", str(bare), make_call(bare, paths=["a"]), model.ALLOW, {})
        self.assertEqual(list(bare.iterdir()), [])
        audit.log("codex", str(self.root), make_call(self.root, paths=["a"]), model.ALLOW, {})
        self.assertEqual(len(self.lines()), 1)


class Writing(AuditCase):
    """S1: the file, its failures, its rotation."""

    def test_folder_ignores_itself(self):
        with mock.patch.object(audit.os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            self.record()  # a full disk leaves the .gitignore empty; the next event fills it
        self.record()
        self.record()
        self.assertEqual((self.root / ".aiops/logs/.gitignore").read_text(), "*\n")
        self.assertEqual((self.root / DEFAULT).stat().st_mode & 0o777, 0o600)
        self.assertEqual(sorted(p.name for p in (self.root / ".aiops/logs").iterdir()), [".gitignore", "audit.jsonl"])

    def test_links_and_special_files_are_refused(self):
        logs, victim = self.root / ".aiops" / "logs", self.root / "victim.jsonl"
        victim.write_text("")
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        logs.symlink_to(elsewhere)
        self.record()
        self.assertEqual(list(elsewhere.iterdir()), [])
        logs.unlink()
        logs.mkdir()
        (logs / "audit.jsonl").symlink_to(victim)
        self.record()
        self.record(env={"SDLC_AUDIT_LOG": str(logs / "audit.jsonl")})
        self.assertEqual(victim.read_text(), "")
        (logs / "audit.jsonl").unlink()
        started = time.monotonic()
        os.mkfifo(logs / "audit.jsonl")
        self.record()
        reader = os.open(logs / "audit.jsonl", os.O_RDONLY | os.O_NONBLOCK)  # with a reader, the open succeeds
        self.addCleanup(os.close, reader)
        self.record()
        self.assertEqual(os.read(reader, 10), b"")
        self.assertLess(time.monotonic() - started, 2)
        (logs / "audit.jsonl").unlink()
        (logs / "audit.jsonl").mkdir()
        self.record()

    def test_failures_are_silent(self):
        with mock.patch.object(audit.os, "write", side_effect=OSError(errno.ENOSPC, "full")):
            self.record()
        with mock.patch.object(audit, "event", side_effect=RecursionError):
            self.record()
        self.assertEqual(self.lines(), [])
        self.config({"audit_log": "no/such/folder/a.jsonl"})
        self.record()
        self.config({"audit_log": True})
        logs = self.root / ".aiops" / "logs"
        (logs / "audit.jsonl").unlink(missing_ok=True)
        logs.chmod(0o500)
        self.addCleanup(logs.chmod, 0o700)
        self.record()
        if os.getuid():
            self.assertEqual(self.lines(), [])

    def test_parallel_writers_and_rotation(self):
        context = multiprocessing.get_context("fork")
        with mock.patch.object(audit, "MAX_BYTES", 60_000):  # 8 x 100 lines of about 160 bytes: two rotations
            jobs = [context.Process(target=write_many, args=(self.root, w, 100)) for w in range(8)]
            for job in jobs:
                job.start()
            for job in jobs:
                job.join(60)
        self.assertEqual([job.exitcode for job in jobs], [0] * 8)
        files = sorted(p for p in (self.root / ".aiops/logs").iterdir() if p.name != ".gitignore")
        self.assertIn("audit.jsonl.1", [p.name for p in files])
        seen = [json.loads(line)["target"] for p in files for line in p.read_text().splitlines()]
        self.assertEqual(sorted(seen), sorted(f"w{w}-{n}" for w in range(8) for n in range(100)))

    def test_rotation_keeps_three_old_files(self):
        with mock.patch.object(audit, "MAX_BYTES", 1):
            for n in range(6):
                self.record(make_call(self.root, paths=[f"n{n}"]))
        names = sorted(p.name for p in (self.root / ".aiops/logs").iterdir())
        self.assertEqual(names, [".gitignore", "audit.jsonl", "audit.jsonl.1", "audit.jsonl.2", "audit.jsonl.3"])
        self.assertEqual([self.lines(f"{DEFAULT}{s}")[0]["target"] for s in ("", ".1", ".2", ".3")],
                         ["n5", "n4", "n3", "n2"])  # fmt: skip
        self.assertEqual(audit.MAX_BYTES, 5 << 20)

    def test_a_held_lock_never_delays_a_write(self):
        self.record()
        holder = os.open(self.root / ".aiops/logs", os.O_RDONLY)
        self.addCleanup(os.close, holder)
        fcntl.flock(holder, fcntl.LOCK_EX)
        started = time.monotonic()
        with mock.patch.object(audit, "MAX_BYTES", 1):
            self.record()
        self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(len(self.lines()), 2)

    def test_module_starts_fast(self):
        """The hooks import it on every call: nothing slow, and the lock module only to rotate."""
        source = (ROOT / "lib/sdlc_engine/audit.py").read_text()
        self.assertEqual(re.findall(r"^(?:import|from) (\S+)", source, re.M), ["json", "os", "re", "stat", "time"])


if __name__ == "__main__":
    unittest.main()
