"""0048: the audit log of guard decisions (lib/sdlc_engine/audit.py)."""

import errno
import fcntl
import json
import multiprocessing
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from helpers import VERSION_ARGS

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
        return audit.event(call, decision, "codex", 1782223509.1234, call.project_root)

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

    def test_windows_folders_on_path_are_not_searched(self):
        """Under WSL each look into /mnt/c takes most of a millisecond, on every unknown first word."""
        call = model.ToolCall("shell", (), "nosuch x", "/r", "/r", "/p", "/h",
                              ("/mnt/c/Windows", "/mnt/d", "rel", "/mnt/data"), "guard-bash", "Bash")  # fmt: skip
        with mock.patch.object(audit.os.path, "isfile", return_value=False) as isfile:
            self.assertEqual(self.event(call)["target"], "other")
        self.assertEqual([c.args[0] for c in isfile.call_args_list], ["/mnt/data/nosuch"])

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

    def test_program_after_quoted_assignments(self):
        """Review round 1: no word of an assignment's value is taken for the program."""
        for command, want in (
            ('PASSPHRASE="my cat fluffy" ls', "ls"),
            ("PASSPHRASE='battery time staple' ls", "ls"),
            ('A="1 cat" B=\'2 time\' C=$HOME/x D+=y git status', "git"),
            ('A="$HOME cat" git status', "git"),
            ("A=1; git status", "git"),
            ('A="x" "my cat" ls', "other"),
            ('A="my cat ls', "other"),
            ("A='my cat ls", "other"),
            ('A="my \\" cat ls', "other"),
            ("A=my\\ cat ls", "other"),
            ('A="$(echo " cat ")" ls', "other"),
            ("A=$(echo cat ) ls", "other"),
            ("A=`echo cat ` ls", "other"),
            ("A=$'my\\' cat ' ls", "other"),
            ('A="${B:-" cat "}" ls', "other"),
            ("A=(my cat ) ls", "other"),
            ("A=<(echo cat ) ls", "other"),
            ("A=" + "x" * 4090 + " catalogue", "other"),
            ("A=1\t\nls -l", "ls"),
            # round 2: bash splits words on space, tab and newline only
            *((f"A=my{c}cat ls", "other") for c in "\u00a0\u2003\u3000\r\v\f\x1f"),
            *((f"cat{c}horse", "other") for c in "\u00a0\u2003\r\v\f"),
        ):
            with self.subTest(command=command[:40]):
                self.assertEqual(audit._program(make_call(self.root, "shell", content=command, tool="Bash")), want)
        started = time.monotonic()
        for text in ('A="' * 2000, "A=" + "'a'" * 2000, "A=1 " * 2000, "A=" + "$" * 6000):
            audit._program(make_call(self.root, "shell", content=text, tool="Bash"))
        self.assertLess(time.monotonic() - started, 1)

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
            ({"audit_log": "docs/\ud800.jsonl"}, (None, True)),  # no file can have this name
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
        (self.root / "a" / ".aiops").mkdir()  # the engine reads the top's only (machine.project_root)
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


class HookCase(AuditCase):
    """Real hooks in a git repository with .aiops/ and no active intent: code is read-only."""

    def setUp(self):
        super().setUp()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True)
        (self.root / "docs").mkdir()
        (self.root / "docs" / "x.md").write_text("old\n")
        (self.root / ".aiops" / "state").mkdir()
        (self.root / ".aiops" / "state" / "test-lock").write_text("")
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def env(self, **extra):
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "LC_ALL": "C.UTF-8"}
        env.update(extra)
        return env

    def run_hook(self, command, payload, **env):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        done = subprocess.run(command, input=text, env=self.env(**env), cwd=self.root, capture_output=True, text=True,
                              timeout=60)  # fmt: skip
        return done.returncode, done.stdout, done.stderr

    def logged(self):
        """The lines since the last call, as (guard, decision, rule id, tool, target)."""
        path = self.root / DEFAULT
        lines = self.lines()
        if path.is_file():
            path.unlink()
        for line in lines:
            self.assertEqual(list(line), KEYS)
            self.assertEqual(line["actor"], self.ACTOR)
        return [(x["guard"], x["decision"], (x["reason"] or "").split(" ")[0], x["tool"], x["target"]) for x in lines]

    def assertSameWithoutLog(self, run, payloads):
        """`run(payload, **env)` gives the same result with the log on, off, and impossible to write."""
        logs = self.root / ".aiops" / "logs"
        on = [run(p) for p in payloads]
        self.assertTrue((logs / "audit.jsonl").is_file())
        self.assertEqual([run(p, SDLC_AUDIT_LOG="off") for p in payloads], on)
        self.assertEqual([run(p, SDLC_AUDIT_LOG="not a path") for p in payloads], on)
        shutil.rmtree(logs)
        logs.write_text("a file where the folder should be")
        self.assertEqual([run(p) for p in payloads], on)
        logs.unlink()
        self.assertEqual({0, 2}, {status for status, *_ in on})


class ClaudeCode(HookCase):
    """S2: through hooks/*.sh, as Claude Code runs them."""

    ACTOR = "claude-code"
    SCRIPTS = {"guard-read": ["guard-read.sh"], "guard-files": ["guard-files.sh"], "guard-tests": ["guard-tests.sh"],
               "guard-bash": ["guard-bash.sh"], "guard-deploy": ["guard-deploy.sh"],
               "pre-bash": ["engine.sh", "pre-bash"], "pre-edit": ["engine.sh", "pre-edit"]}  # fmt: skip

    def payload(self, tool, **ti):
        return {"tool_name": tool, "tool_input": ti, "cwd": str(self.root), "hook_event_name": "PreToolUse"}

    def cases(self):
        """(guard, payload, rule id or "" for an allow, target)."""
        p, r = self.payload, str(self.root)
        return [
            ("guard-read", p("Read", file_path=f"{r}/docs/x.md"), "", "docs/x.md"),
            ("guard-read", p("Read", file_path=f"{r}/.env"), "G-SEC-", ".env"),
            ("guard-files", p("Write", file_path=f"{r}/docs/x.md", content="x"), "", "docs/x.md"),
            ("guard-files", p("Write", file_path=f"{r}/.env", content="x"), "G-", ".env"),
            ("guard-tests", p("Write", file_path=f"{r}/docs/x.md", content="x"), "", "docs/x.md"),
            ("guard-tests", p("Write", file_path=f"{r}/tests/test_a.py", content="x"), "G-", "tests/test_a.py"),
            ("guard-bash", p("Bash", command="ls docs"), "", "ls"),
            ("guard-bash", p("Bash", command="git push --force origin main"), "G-", "git"),
            ("guard-deploy", p("Bash", command="ls docs"), "", "ls"),
            ("guard-deploy", p("mcp__x__deploy", environment="production"), "G-DEPLOY-", None),
            ("pre-bash", p("Bash", command="ls docs"), "", "ls"),
            ("pre-bash", p("Bash", command="echo x > src.py"), "G-LOCK-", "echo"),
            ("pre-edit", p("Write", file_path=f"{r}/docs/x.md", content="x"), "", "docs/x.md"),
            ("pre-edit", p("Write", file_path=f"{r}/src.py", content="x"), "G-LOCK-01", "src.py"),
        ]

    def hook(self, guard, payload, **env):
        script, *args = self.SCRIPTS[guard]
        env.setdefault("CLAUDE_PROJECT_DIR", str(self.root))
        return self.run_hook([str(ROOT / "hooks" / script), *args], payload, **env)

    def test_real_hooks_never_log_the_secret(self):
        """AC-2 through the scripts: commands, contents and patterns with a secret, allowed and blocked."""
        r, p = str(self.root), self.payload
        commands = (f'PASSPHRASE="my cat {SECRET}" ls', f"curl -H 'X: {SECRET}' https://x.example",
                    f"echo {SECRET} > src.py", f"T={SECRET} git push --force")  # fmt: skip
        calls = [(g, p("Bash", command=c)) for g in ("guard-bash", "guard-deploy", "pre-bash") for c in commands]
        calls += [(g, p("Write", file_path=f"{r}/{f}", content=SECRET))
                  for g in ("guard-files", "guard-tests", "pre-edit") for f in ("docs/x.md", "src.py", ".env")]
        calls += [
            ("guard-read", p("Grep", pattern=SECRET, path=r)),
            ("guard-read", p("Glob", pattern=f"{SECRET}*", path=r)),
            ("guard-deploy", p("mcp__x__deploy", environment="production", token=SECRET)),
        ]
        statuses = {self.hook(guard, payload)[0] for guard, payload in calls}
        self.assertEqual(statuses, {0, 2})
        text = (self.root / DEFAULT).read_text()
        self.assertEqual(len(text.splitlines()), len(calls))
        self.assertNotIn(SECRET, text)
        self.assertNotIn('"cat"', text)

    def test_claude_code_logs_each_guard(self):
        self.assertEqual({c[0] for c in self.cases()}, set(self.SCRIPTS))
        for guard, payload, rule, target in self.cases():
            with self.subTest(guard=guard, payload=payload):
                status, _, err = self.hook(guard, payload)
                self.assertEqual(status, 2 if rule else 0, err)
                lines = self.logged()
                self.assertEqual(len(lines), 1, lines)
                if rule:
                    self.assertTrue(lines[0][2].startswith(rule), lines)
                    self.assertIn(f"[{lines[0][2]}]", err)
                self.assertEqual((lines[0][0], lines[0][1], lines[0][3], lines[0][4]),
                                 (guard, "block" if rule else "allow", payload["tool_name"], target))  # fmt: skip

    def test_unreadable_payloads_and_crashes_are_logged(self):
        for guard, payload, rule in (
            ("guard-read", "not json", "G-FAIL-02"),
            ("guard-bash", self.payload("Bash", command=["ls"]), "G-FAIL-02"),
            ("guard-files", {"tool_name": "Write", "tool_input": "x"}, "G-FAIL-02"),
            ("pre-edit", {"tool_name": "Write", "tool_input": "x"}, "G-FAIL-01"),
        ):
            with self.subTest(guard=guard):
                self.assertEqual(self.hook(guard, payload)[0], 2)
                self.assertEqual([x[:3] for x in self.logged()], [(guard, "block", rule)])

    def test_session_in_a_subdirectory(self):
        docs = str(self.root / "docs")
        self.hook("guard-files", self.payload("Write", file_path="x.md", content="x"), CLAUDE_PROJECT_DIR=docs)
        self.assertEqual([x[4] for x in self.logged()], ["x.md"])  # relative to the hook's cwd, the repo's top
        self.assertFalse((self.root / "docs" / ".aiops").exists())

    def test_decisions_are_identical_without_a_log(self):
        self.assertSameWithoutLog(lambda c, **env: self.hook(c[0], c[1], **env), self.cases())

    def test_no_line_in_a_repo_without_aiops(self):
        shutil.rmtree(self.root / ".aiops")
        for guard, payload, _, _ in self.cases():
            self.hook(guard, payload)
        self.assertFalse((self.root / ".aiops").exists())

    def test_a_broken_log_module_never_blocks(self):
        """The guards don't depend on the module: if it can't even be imported, they decide as before."""
        import sdlc_engine
        from sdlc_engine.adapters import claude_code

        def decide():
            claude_code.log_decision("claude-code", str(self.root), "guard-read", None, model.ALLOW, {})

        decide()
        self.assertEqual(len(self.logged()), 1)  # it logs here while the module works
        with mock.patch.dict(sys.modules, {"sdlc_engine.audit": None}):
            kept = sdlc_engine.audit
            del sdlc_engine.audit  # `from .. import audit` would find the package's attribute first
            try:
                with self.assertRaises(ImportError):
                    from sdlc_engine import audit as _  # noqa: F401
                decide()
            finally:
                sdlc_engine.audit = kept
        self.assertEqual(self.logged(), [])


class AdapterCase(HookCase):
    """S3: through the adapter's main, as its launcher runs it. It judges a call with several guards in one process."""

    def adapter(self, module, event, payload, **env):
        code = (f"import sys; sys.path.insert(0, {str(ROOT / 'lib')!r}); "
                f"from sdlc_engine.adapters.{module} import main; sys.exit(main([{event!r}, *{VERSION_ARGS!r}]))")  # fmt: skip
        return self.run_hook([sys.executable, "-I", "-c", code], payload, **env)

    def check(self, cases, run):
        for payload, want in cases:
            with self.subTest(payload=payload):
                status, _, err = run(payload)
                lines = self.logged()
                self.assertEqual([x[:2] + (x[3], x[4]) for x in lines], [w[:2] + w[3:] for w in want], err)
                self.assertEqual(status, 2 if any(w[1] == "block" for w in want) else 0, err)
                for got, w in zip(lines, want):
                    self.assertTrue(got[2].startswith(w[2]) and bool(got[2]) == bool(w[2]), (got, w))


def allow(guard, tool, target):
    return (guard, "allow", "", tool, target)


def blocked(guard, rule, tool, target):
    return (guard, "block", rule, tool, target)


def shell(target):
    return [allow(g, "Bash", target) for g in ("guard-bash", "guard-deploy", "pre-bash")]


def write(target, tool="Write"):
    return [allow(g, tool, target) for g in ("guard-files", "guard-tests", "pre-edit")]


class Codex(AdapterCase):
    ACTOR = "codex"

    def cases(self):
        def p(tool, ti):
            return {"tool_name": tool, "tool_input": ti, "cwd": str(self.root), "hook_event_name": "PreToolUse"}

        two = ("*** Begin Patch\n*** Add File: docs/a.md\n+a\n*** Update File: docs/x.md\n@@\n-old\n+new\n"
               "*** End Patch\n")  # fmt: skip
        code = "*** Begin Patch\n*** Add File: src.py\n+a\n*** End Patch\n"
        delete = "*** Begin Patch\n*** Delete File: docs/x.md\n*** End Patch\n"
        return [
            (p("shell", {"command": "ls docs"}), shell("ls")),
            (p("shell", {"command": "git push --force origin main"}), [blocked("guard-bash", "G-", "Bash", "git")]),
            (p("shell", {"command": "echo x > src.py"}),
             shell("echo")[:2] + [blocked("pre-bash", "G-LOCK-", "Bash", "echo")]),
            (p("apply_patch", {"command": two}), write("docs/a.md") + write("docs/x.md")),
            (p("apply_patch", {"command": code}),
             write("src.py")[:2] + [blocked("pre-edit", "G-LOCK-01", "Write", "src.py")]),
            (p("apply_patch", {"command": delete}), shell("rm")),
            (p("apply_patch", {"command": "no patch"}), [blocked("codex", "G-FAIL-", "apply_patch", None)]),
            (p("mcp__x__deploy", {"environment": "production"}),
             [blocked("guard-deploy", "G-DEPLOY-", "mcp__x__deploy", None)]),
            (p("WebSearch", {"query": SECRET}), [blocked("codex", "G-FAIL-05", "WebSearch", None)]),
            ("not json", [blocked("codex", "G-FAIL-02", "other", None)]),
        ]  # fmt: skip

    def hook(self, payload, **env):
        return self.adapter("codex", "pre-tool-use", payload, **env)

    def test_codex_logs_each_guard(self):
        self.check(self.cases(), self.hook)

    def test_unknown_event(self):
        self.assertEqual(self.adapter("codex", "post-tool-use", "{}")[0], 2)
        self.assertEqual([x[:3] for x in self.logged()], [("codex", "block", "G-FAIL-02")])

    def test_decisions_are_identical_without_a_log(self):
        self.assertSameWithoutLog(lambda c, **env: self.hook(c[0], **env), self.cases())


class OpenCode(AdapterCase):
    ACTOR = "opencode"

    def cases(self):
        def p(tool, ti):
            return {"v": 1, "event": "tool", "tool": tool, "input": ti, "codemode": False, "sessionID": "ses_1",
                    "agent": "build", "cwd": str(self.root)}  # fmt: skip

        doc = str(self.root / "docs" / "x.md")
        loose = {"path": doc, "oldString": "absent", "newString": "y"}
        return [
            (p("shell", {"command": "ls docs"}), shell("ls")),
            (p("write", {"path": doc, "content": SECRET}), write("docs/x.md")),
            (p("edit", {"path": doc, "oldString": "old", "newString": "new"}), write("docs/x.md", "Edit")),
            (p("edit", loose), write("docs/x.md", "Edit") + [blocked("opencode", "G-FAIL-05", "edit", None)]),
            (p("read", {"path": doc}), [allow("guard-read", "Read", "docs/x.md")]),
            (p("read", {"path": str(self.root / ".env")}), [blocked("guard-read", "G-SEC-", "Read", ".env")]),
            (p("grep", {"pattern": SECRET, "path": "docs"}), [allow("guard-read", "Grep", "docs")]),
            (p("todowrite", {"todos": []}), []),
            (p("machine_copy", {}), [blocked("opencode", "G-FAIL-05", "machine_copy", None)]),
            (p("x_deploy", {"environment": "production"}),
             [blocked("guard-deploy", "G-DEPLOY-", "mcp__x_deploy", None)]),
            ("not json", [blocked("opencode", "G-FAIL-02", "other", None)]),
        ]  # fmt: skip

    def hook(self, payload, **env):
        return self.adapter("opencode", "tool", payload, **env)

    def test_opencode_logs_each_guard(self):
        self.check(self.cases(), self.hook)

    def test_decisions_are_identical_without_a_log(self):
        self.assertSameWithoutLog(lambda c, **env: self.hook(c[0], **env), self.cases())

    def test_the_actor_follows_the_adapter(self):
        """OpenCode calls Codex's helpers, so each main says whose decisions they log."""
        from sdlc_engine.adapters import codex, opencode

        for module, event in ((opencode, "none"), (codex, "none")):
            with mock.patch.object(sys, "stderr"), mock.patch.object(codex.cc, "log_decision"):
                module.main([event])
            self.assertEqual(codex.actor[0], module.__name__.rpartition(".")[2])


class Folder(HookCase):
    """S4: the agent can't change the log, and git never shows it."""

    ACTOR, SCRIPTS, payload, hook = "claude-code", ClaudeCode.SCRIPTS, ClaudeCode.payload, ClaudeCode.hook

    def sdlc(self, *args):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "bin" / "sdlc"), *args], env=self.env(), cwd=self.root,
                              capture_output=True, text=True, timeout=60)  # fmt: skip
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return done.stdout

    def git(self, *args):
        return subprocess.run(["git", *args], env=self.env(), cwd=self.root, capture_output=True, text=True,
                              check=True).stdout  # fmt: skip

    def test_agent_cannot_write_the_log(self):
        self.record()
        log = str(self.root / DEFAULT)
        others = [str(self.root / x) for x in (".aiops/logs/.gitignore", ".AIOPS/LOGS/audit.jsonl")]
        for path in (log, f"{log}.1", *others):
            payload = self.payload("Write", file_path=path, content="x")
            with self.subTest(path=path):
                self.assertEqual(self.hook("pre-edit", payload)[0], 2)
        self.assertEqual(self.hook("guard-files", self.payload("Write", file_path=log, content="x"))[0], 2)
        for command in (
            f"echo x > {DEFAULT}",
            f"echo x >> {DEFAULT}.1",
            f"rm {DEFAULT}",
            "rm -rf .aiops/logs",
            "mv .aiops/logs /tmp/x",
            f"sed -i d {DEFAULT}",
            "rm -rf .Aiops/logs",
            "git checkout other -- '.aiops/lo*'",
        ):
            with self.subTest(command=command):
                self.assertEqual(self.hook("pre-bash", self.payload("Bash", command=command))[0], 2)
        for command in (f"cat {DEFAULT}", f"grep block {DEFAULT} | tail -5"):
            for guard in ("guard-bash", "pre-bash"):
                self.assertEqual(self.hook(guard, self.payload("Bash", command=command))[0], 0, command)
        self.assertEqual(self.hook("guard-read", self.payload("Read", file_path=log))[0], 0)

    def test_git_never_shows_the_log(self):
        """In a repo initialized before this release, whose .gitignore has no line for it."""
        self.git("add", "-A")
        self.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init")
        self.hook("guard-read", self.payload("Read", file_path="docs/x.md"))
        self.assertTrue(self.lines())
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=all"), "")
        self.git("add", "-A")
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_init_and_uninstall_edit_gitignore(self):
        ignore = self.root / ".gitignore"
        older = "dist/\n\n# zouj-ai-sdlc engine state (active intent, test lock)\n.aiops/state/\n"  # 0.7.3's init
        for before in (None, "dist/\n", older):
            with self.subTest(before=before):
                shutil.rmtree(self.root / ".aiops")
                ignore.unlink(missing_ok=True)
                if before:
                    ignore.write_text(before)
                for _ in range(2):  # once, however often init runs
                    self.sdlc("init")
                    lines = ignore.read_text().splitlines()
                    self.assertEqual([lines.count(x) for x in (".aiops/state/", ".aiops/logs/")], [1, 1], lines)
                self.sdlc("uninstall", "--yes")
                left = ignore.read_text() if ignore.exists() else ""
                self.assertNotIn(".aiops", left)
                self.assertNotIn("zouj", left)
                self.assertEqual(left, "dist/\n" if before else "")

    def test_this_repo_ignores_its_log(self):
        self.assertIn(".aiops/logs/", (ROOT / ".gitignore").read_text().splitlines())
        # some tests run guards from this repo: `make test` keeps their decisions out of its log
        self.assertRegex((ROOT / "Makefile").read_text(), r"(?m)^\t@SDLC_AUDIT_LOG=off \$\(PY\) -m unittest")


class Doctor(HookCase):
    """S5: the one place that says logging has stopped."""

    def doctor(self, **env):
        done = subprocess.run([sys.executable, "-I", str(ROOT / "bin" / "sdlc"), "doctor"], env=self.env(**env),
                              cwd=self.root, capture_output=True, text=True, timeout=60)  # fmt: skip
        found = re.findall(r"^  (.) audit log: (.*(?:\n      .*)*)", done.stdout, re.M)
        self.assertEqual(len(found), 1, done.stdout + done.stderr)
        return found[0], done.returncode

    def test_doctor_reports_the_log(self):
        logs = self.root / ".aiops" / "logs"
        (mark, text), before = self.doctor()
        self.assertEqual((mark, text), ("✓", DEFAULT))
        self.assertFalse(logs.exists())  # it only looks
        self.assertEqual(self.doctor(SDLC_AUDIT_LOG="off")[0], ("✓", "off"))
        for problem, prepare, env in (
            (".jsonl", None, {"SDLC_AUDIT_LOG": "nonsense"}),
            ("inside the repo", lambda: self.config({"audit_log": "../x.jsonl"}), {}),
            ("doesn't exist", lambda: self.config({"audit_log": "none/x.jsonl"}), {}),
            ("not a folder", lambda: (self.config({}), logs.write_text("")), {}),
            ("symbolic link", lambda: (logs.unlink(), logs.symlink_to(self.home)), {}),
            ("not a regular file", lambda: (logs.unlink(), (logs / "audit.jsonl").mkdir(parents=True)), {}),
        ):
            with self.subTest(problem=problem):
                if prepare:
                    prepare()
                (mark, text), status = self.doctor(**env)
                self.assertEqual(mark, "!")
                self.assertIn(problem, text)
                self.assertIn("fix:", text)
                self.assertEqual(status, before)  # a warning, never a failure
        if os.getuid():
            shutil.rmtree(logs)
            self.record()
            (logs / "audit.jsonl").chmod(0o400)
            self.assertIn("not writable", self.doctor()[0][1])

    def test_doctor_reports_what_stops_the_log(self):
        """Review round 1: the .gitignore the guards write, and a rotation that can't work."""
        logs = self.root / ".aiops" / "logs"
        logs.mkdir()
        ignore = logs / ".gitignore"
        for prepare, undo in (
            (lambda: ignore.symlink_to(self.home / "x"), ignore.unlink),
            (ignore.mkdir, ignore.rmdir),
        ):
            prepare()
            (mark, text), _ = self.doctor()
            self.assertEqual(mark, "!")
            self.assertIn(".gitignore is not a regular file", text)
            undo()
        ignore.write_text("*\n")
        if os.getuid():
            ignore.chmod(0o400)
            self.assertIn("not writable", self.doctor()[0][1])
            ignore.chmod(0o600)
        (logs / "audit.jsonl.1").symlink_to(self.home)  # the rotation just moves a link
        self.assertEqual(self.doctor()[0], ("✓", DEFAULT))
        (logs / "audit.jsonl.3").mkdir()
        (mark, text), _ = self.doctor()
        self.assertEqual(mark, "!")
        self.assertIn("audit.jsonl.3 is a folder", text)
        self.assertNotIn("nothing is logged", text)  # not yet: it stops when the file is full

    def test_doctor_warns_when_git_sees_the_log(self):
        """Review round 1: a repo can commit the log, or undo the ignore rule, and the log holds private paths."""
        logs = self.root / ".aiops" / "logs"
        self.record()
        self.assertEqual(self.doctor()[0], ("✓", DEFAULT))
        (logs / ".gitignore").write_text("*\n!audit.jsonl.2\n")
        self.assertIn("git doesn't ignore", self.doctor()[0][1])
        (logs / ".gitignore").write_text("!*\n")
        text = self.doctor()[0][1]
        self.assertIn("git doesn't ignore", text)
        self.assertIn("`.aiops/logs/` to .gitignore", text)  # a rule on the file would lose to the folder's own
        (self.root / ".gitignore").write_text(".aiops/logs/\n")
        self.assertEqual(self.doctor()[0], ("✓", DEFAULT))
        (self.root / ".gitignore").unlink()
        (logs / ".gitignore").write_text("*\n")
        subprocess.run(["git", "-C", str(self.root), "add", "-f", DEFAULT], check=True)
        (mark, text), _ = self.doctor()
        self.assertEqual(mark, "!")
        self.assertIn("git doesn't ignore", text)
        self.assertNotIn("nothing is logged", text)
        self.config({"audit_log": "docs/a.jsonl"})
        self.assertIn("git doesn't ignore", self.doctor()[0][1])
        (self.root / ".gitignore").write_text("docs/a.jsonl\n")  # not the rotated files
        self.assertIn("git doesn't ignore", self.doctor()[0][1])
        (self.root / ".gitignore").write_text("docs/a.jsonl*\n")
        self.assertEqual(self.doctor()[0], ("✓", "docs/a.jsonl"))
        (self.root / ":" / "docs").mkdir(parents=True)
        self.config({"audit_log": ":/docs/a.jsonl"})  # to git a pathspec, unless it is written ./:/docs/a.jsonl
        self.assertIn("git doesn't ignore", self.doctor()[0][1])
        outside = self.home / "b.jsonl"
        self.assertEqual(self.doctor(SDLC_AUDIT_LOG=str(outside))[0], ("✓", str(outside)))

    def test_doctor_escapes_the_setting(self):
        self.config({"audit_log": "docs/\ud800.jsonl"})
        self.assertEqual(self.doctor()[0][0], "!")  # and no traceback
        for value in ("a\x1b[2Jb/x.jsonl", "a\n  ✓ fake: row/x.jsonl"):
            self.config({"audit_log": value})
            done = subprocess.run([sys.executable, "-I", str(ROOT / "bin" / "sdlc"), "doctor"], env=self.env(),
                                  cwd=self.root, capture_output=True, text=True, timeout=60)  # fmt: skip
            self.assertIn("doesn't exist", done.stdout)
            self.assertNotIn("\x1b", done.stdout)
            self.assertNotRegex(done.stdout, r"(?m)^  ✓ fake")

    def test_audit_log_is_documented(self):
        from helpers import architecture

        texts = {n: " ".join((ROOT / n).read_text().split()) for n in (
            "docs/install.md", "docs/architecture.md", "docs/roadmap.md", "templates/scaffold/.aiops/README.md",
            "lib/sdlc_engine/core/contracts.py")}  # fmt: skip
        texts["docs/architecture.md"] = " ".join(architecture().split())  # with its gap notes (0058)
        for name in ("docs/install.md", "templates/scaffold/.aiops/README.md"):
            for piece in ("`audit_log`", "`SDLC_AUDIT_LOG"):
                self.assertIn(piece, texts[name], name)
        for name in ("docs/install.md", "docs/architecture.md"):
            self.assertIn(DEFAULT, texts[name], name)
        for key in KEYS:
            self.assertIn(f"`{key}`", texts["docs/install.md"])
        self.assertIn("`audit.py`", texts["docs/architecture.md"])
        for name, text in texts.items():
            self.assertNotRegex(text, r"no implementation|aiops-audit\.jsonl", name)
        self.assertEqual((ROOT / "templates/scaffold/.aiops/README.md").read_bytes(),
                         (ROOT / "lib/sdlc_engine/resources/templates/scaffold/.aiops/README.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
