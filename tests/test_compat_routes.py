"""0059 S3, S5 (AC-1, AC-2, AC-4; R-3, R-6, contracts 1 to 3): a launcher from another version, run as Codex and OpenCode
run it. The engine is this checkout's; the launcher in the fixture repository is the one that says another version."""

import json
import os
import re
import subprocess
import sys
import unittest
import uuid
from unittest import mock

from helpers import (
    INTENT, PLAN, ROOT, SPEC, VERSION_ARGS, PlacedEngine, RepoCase, git, put_old_launcher, render_launcher,
)  # fmt: skip

from sdlc_engine import _version, compat, engine_record, fallback

LIB = str(ROOT / "lib")
OURS = _version.VERSION
MAJOR, MINOR = compat.parts(OURS)
NEXT_PATCH = f"{MAJOR}.{MINOR}.{compat._patch(OURS) + 1}"
NEWER, OLDER = f"{MAJOR}.{MINOR + 2}.0", f"{MAJOR}.{MINOR - 1}.9"
OTHERS = (NEWER, OLDER, f"{MAJOR + 1}.{MINOR}.0")
GUARD = {"codex": "pre-tool-use", "opencode": "tool"}
WHO = {"codex": "Codex launcher", "opencode": "OpenCode launcher"}
PATCH = "*** Begin Patch\n*** Add File: docs/new.md\n+x\n*** End Patch"
CALLS = {
    "codex": {
        "shell": {"command": "ls"},
        "apply_patch": {"command": PATCH},
        "mcp__tickets__list": {},
    },
    "opencode": {
        "shell": {"command": "ls"},
        "read": {"path": "README.md"},
        "edit": {"path": "README.md", "oldString": "x", "newString": "y"},
        "write": {"path": "docs/new.md", "content": "x\n"},
        "patch": {"patchText": PATCH},
        "tickets_list": {},
    },
}


class Case(RepoCase):
    def setUp(self):
        super().setUp()
        self.to_execution()
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "ready")
        self.env.pop("SDLC_AUDIT_LOG", None)
        self.clean_session()

    def clean_session(self):
        """A session of this test's own, whose markers in /tmp go with it."""
        self.session = uuid.uuid4().hex
        markers = [fallback.marker(compat.route(h, place), "", self.session) for h in GUARD for place in ("prompt", "call")]
        self.addCleanup(lambda: [os.rmdir(m) for m in markers if os.path.isdir(m)])

    def path(self, harness):
        return self.root / f".{harness}" / "sdlc-hook.sh"

    def bind_as(self, harness, version):
        """The launcher another version's `bind` would have written for this engine directory; None: a 0.7 one."""
        self.path(harness).parent.mkdir(exist_ok=True)
        if version is None:
            put_old_launcher(self.root, harness)
        else:
            render_launcher(harness, self.path(harness), sys.executable, LIB, version)

    def payload(self, harness, tool, inp, session=None):
        session = session or self.session
        if harness == "codex":
            return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": inp, "cwd": str(self.root),
                    "session_id": session}  # fmt: skip
        return {"v": 1, "event": "tool", "tool": tool, "input": inp, "codemode": False, "sessionID": session,
                "agent": "build", "cwd": str(self.root)}  # fmt: skip

    def launch(self, harness, event, payload, version=None, raw=None, **env):
        """The harness's own call of the launcher: the event, then the engine its hooks file names."""
        args = () if version is None else ("--engine", sys.executable, LIB, version)
        env = {**self.env, **({"ZOUJ_SDLC_LIB": LIB} if version is None else {}), **env}
        r = subprocess.run(["sh", str(self.path(harness)), event, *args], cwd=self.root, env=env, text=True,
                           input=json.dumps(payload) if raw is None else raw, capture_output=True, timeout=60)  # fmt: skip
        return r.returncode, r.stdout, r.stderr

    def guarded(self, harness, tool, version, **env):
        return self.launch(harness, GUARD[harness], self.payload(harness, tool, CALLS[harness][tool]), version, **env)

    def logged(self):
        path = self.root / ".aiops" / "logs" / "audit.jsonl"
        lines = [json.loads(ln) for ln in path.read_text().splitlines()] if path.exists() else []
        path.unlink(missing_ok=True)
        return [(ln["actor"], ln["decision"], (ln["reason"] or "-").split()[0].strip("[]:"), ln["tool"]) for ln in lines]

    def assertVersionBlock(self, got, harness):
        rc, out, err = got
        self.assertEqual((rc, out), (2, ""), err)
        self.assertTrue(err.startswith(f"BLOCKED [G-VER-01] by zouj-ai-sdlc: the {WHO[harness]} "), err)
        self.assertEqual(len(re.findall(r"BLOCKED \[", err)), 1, err)


class Blocks(Case):
    def test_every_kind_of_call(self):
        for harness, tools in CALLS.items():
            for version in OTHERS:
                self.bind_as(harness, version)
                for tool in tools if version == NEWER else ("shell",):
                    with self.subTest(harness=harness, version=version, tool=tool):
                        self.logged()
                        got = self.guarded(harness, tool, version)
                        self.assertVersionBlock(got, harness)
                        self.assertIn(f"is {version} and the engine is {OURS}", got[2])
                        self.assertEqual([x[:3] for x in self.logged()], [(harness, "block", "G-VER-01")])

    def test_comes_before_every_other_rule(self):
        for harness in CALLS:
            self.bind_as(harness, NEWER)
            push = self.payload(harness, "shell", {"command": "git push --force origin main"})
            self.assertVersionBlock(self.launch(harness, GUARD[harness], push, NEWER), harness)
            self.assertVersionBlock(self.launch(harness, GUARD[harness], None, NEWER, raw="not json"), harness)

    def test_a_launcher_without_a_version(self):
        for harness in CALLS:
            self.bind_as(harness, None)
            with self.subTest(harness, file="released"):
                self.assertEqual(self.guarded(harness, "shell", None)[0], 0)
            with self.subTest(harness, file="edited"):
                with self.path(harness).open("a") as f:
                    f.write("# ours\n")
                got = self.guarded(harness, "shell", None)
                self.assertVersionBlock(got, harness)
                self.assertIn("isn't one a 0.7 release wrote", got[2])

    def test_matching_versions_pass(self):
        for harness, tools in CALLS.items():
            self.bind_as(harness, OURS)
            for tool in tools:
                with self.subTest(harness=harness, tool=tool):
                    self.assertEqual(self.guarded(harness, tool, OURS), (0, "", ""))

    def test_only_guarded_calls_block(self):
        (self.root / "Makefile").write_text("check:\n\t@echo checked\n")
        for harness, event, extra in (("codex", "stop", {"stop_hook_active": False}), ("opencode", "idle", {}),
                                      ("codex", "user-prompt-submit", {"prompt": "hello"})):  # fmt: skip
            self.bind_as(harness, NEWER)
            payload = {"v": 1, "event": event, "sessionID": self.session, "session_id": self.session,
                       "cwd": str(self.root), **extra}
            with self.subTest(harness, event=event):
                rc, out, err = self.launch(harness, event, payload, NEWER)
                self.assertEqual(rc, 0, err)
                self.assertNotIn("BLOCKED", out + err)
                if event == "idle":
                    self.assertIn("sdlc idle check: PASS", out)

    def test_an_error_in_the_check_blocks(self):
        """R-2: nothing passes uncompared, whatever goes wrong: in the adapter, or as the launcher maps its crash."""
        code = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            "from sdlc_engine import compat\n"
            "def boom(*a, **k): raise RuntimeError('boom')\n"
            "setattr(compat, sys.argv[2], boom)\n"
            "from sdlc_engine.adapters import codex, opencode\n"
            "sys.exit(getattr(sys.modules['sdlc_engine.adapters.' + sys.argv[3]], 'main')(sys.argv[4:]))"
        )
        for harness in CALLS:
            for name, want in (("compare", 2), ("_launcher", 2), ("launcher", 1)):
                with self.subTest(harness, name=name):
                    r = subprocess.run([sys.executable, "-I", "-c", code, LIB, name, harness, GUARD[harness],
                                        "--launcher-version", NEXT_PATCH], capture_output=True, text=True, timeout=60,
                                       input=json.dumps(self.payload(harness, "shell", {"command": "ls"})),
                                       cwd=self.root, env=self.env)  # fmt: skip
                    self.assertEqual(r.returncode, want, r.stderr)  # 1: every launcher blocks on it (G-FAIL-04)
                    if want == 2:
                        self.assertIn("BLOCKED [G-VER-01]", r.stderr)


class WayOut(PlacedEngine, Case):
    """The stress test's answer 1: while every call is blocked, the human's terminal isn't."""

    def bound_by(self, harness, version):
        with mock.patch.object(_version, "VERSION", version):
            r = self.run_sdlc("bind", harness)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"engine_version='{version}'", self.path(harness).read_text())

    def test_printed_command_fixes_it(self):
        for harness in CALLS:
            for version in (OLDER, NEWER):
                with self.subTest(harness, version=version):
                    self.bound_by(harness, version)
                    got = self.guarded(harness, "shell", version)
                    self.assertVersionBlock(got, harness)
                    command = engine_record.engine_command("repair")
                    self.assertIn(f"\n  {command}\n", got[2])
                    self.assertEqual("/hooks" in got[2], harness == "codex")
                    r = self.run_sdlc("repair", "--yes")  # in this process, as a checkout can't be bound
                    self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                    self.assertEqual(self.guarded(harness, "shell", OURS)[0], 0)

    def test_unbind_works(self):
        for harness in CALLS:
            self.bound_by(harness, NEWER)
            r = self.run_sdlc("unbind", harness)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse(self.path(harness).exists())


class Approval(Case):
    """Codex's typed approval under a launcher of another version: refused, and nothing changes."""

    def setUp(self):
        RepoCase.setUp(self)
        self.clean_session()
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "draft plan")

    def typed(self, version, prompt="Plan Approved 0001", session=None, **env):
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(self.root),
                   "session_id": session or self.session}
        rc, out, err = self.launch("codex", "user-prompt-submit", payload, version, **env)
        self.assertEqual(rc, 0, err)
        return (json.loads(out) if out else {}), err

    def state(self):
        return git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain"), (self.d / "plan.md").read_bytes()

    def test_refused(self):
        for version in OTHERS:
            with self.subTest(version=version):
                self.bind_as("codex", version)
                before = self.state()
                said, _ = self.typed(version)
                self.assertEqual(self.state(), before)
                self.assertEqual(said["systemMessage"], said["hookSpecificOutput"]["additionalContext"])
                for part in ("gate NOT opened [G-VER-01]", version, OURS, engine_record.engine_command("repair"),
                             "`sdlc approve 0001 plan`"):  # fmt: skip
                    self.assertIn(part, said["systemMessage"])

    def test_refused_for_an_edited_launcher(self):
        self.bind_as("codex", None)
        with self.path("codex").open("a") as f:
            f.write("# ours\n")
        before = self.state()
        self.assertIn("gate NOT opened [G-VER-01]", self.typed(None)[0]["systemMessage"])
        self.assertEqual(self.state(), before)

    def test_opens(self):
        for version in (OURS, NEXT_PATCH, None):
            with self.subTest(version=version):
                self.bind_as("codex", version)
                git(self.root, "add", "-A")
                git(self.root, "commit", "-q", "--allow-empty", "-m", "launcher")
                start = git(self.root, "rev-parse", "HEAD")
                self.assertIn("gate OPENED", self.typed(version)[0]["systemMessage"])
                self.assertNotEqual(git(self.root, "rev-parse", "HEAD"), start)
                (self.d / "plan.md").write_text(PLAN.format(id="0001"))  # the control, each time from a Draft
                git(self.root, "commit", "-qam", "draft again")

    def test_silent_without_aiops(self):
        """As a phrase typed where no gate is (0057): nothing to open, so nothing to say."""
        bare = self.temp_home / "bare"
        bare.mkdir()
        git(bare, "init", "-q")
        self.root, saved = bare, self.root
        try:
            self.bind_as("codex", NEWER)
            self.assertNotIn("NOT opened", json.dumps(self.typed(NEWER)[0]))
        finally:
            self.root = saved


class Warnings(Approval):
    """R-6: each warning once per session, where the human sees it, and no decision changes."""

    test_refused = test_refused_for_an_edited_launcher = test_opens = test_silent_without_aiops = None
    LEVELS = (NEXT_PATCH, None)  # a patch difference, and a 0.7 launcher

    def text(self, harness, version):
        part = "was written by a 0.7 release" if version is None else f"is {version} and the engine is {OURS}"
        return f"zouj-ai-sdlc: warning: the {WHO[harness]} {part}"

    def test_codex_first_prompt(self):
        for version in self.LEVELS:
            with self.subTest(version=version):
                self.clean_session()
                self.bind_as("codex", version)
                first, err = self.typed(version, "hello")
                self.assertEqual((list(first), err), (["systemMessage"], ""))
                self.assertTrue(first["systemMessage"].startswith(self.text("codex", version)), first)
                engine = engine_record.running()
                if version is None and os.access("/usr/bin/python3", os.X_OK):  # what a 0.7 launcher runs
                    engine = engine._replace(py="/usr/bin/python3")
                self.assertIn(engine_record.engine_command("repair", engine=engine), first["systemMessage"])
                self.assertEqual(self.typed(version, "again"), ({}, ""))
                self.clean_session()
                self.assertEqual(self.typed(version, "hello")[0], first)
                for _ in range(2):  # no usable session id: each time
                    self.assertEqual(self.typed(version, "hello", session="no marker")[0], first)

    def test_codex_approval_keeps_its_message(self):
        self.bind_as("codex", NEXT_PATCH)
        said = self.typed(NEXT_PATCH)[0]
        self.assertIn("gate OPENED", said["systemMessage"])
        self.assertIn(self.text("codex", NEXT_PATCH), said["systemMessage"])
        self.assertNotIn("warning", said["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.typed(NEXT_PATCH, "again")[0], {})

    def test_codex_mismatch_is_shown_at_a_prompt(self):
        self.bind_as("codex", NEWER)
        said = self.typed(NEWER, "hello")[0]["systemMessage"]
        self.assertIn(f"is {NEWER} and the engine is {OURS}, so every guarded call is blocked.", said)
        self.assertEqual(self.typed(NEWER, "again")[0], {})
        self.clean_session()
        self.assertEqual(self.typed(NEWER)[0]["systemMessage"].count("Codex launcher"), 1)  # the refusal says it all

    def test_codex_guarded_call(self):
        for version in self.LEVELS:
            for command, status in (("ls", 0), ("git push --force origin main", 2)):
                with self.subTest(version=version, command=command):
                    self.clean_session()
                    call = self.payload("codex", "shell", {"command": command})
                    self.bind_as("codex", OURS)
                    plain = self.launch("codex", "pre-tool-use", call, OURS)
                    self.assertEqual(plain[0], status)
                    self.bind_as("codex", version)
                    rc, out, err = self.launch("codex", "pre-tool-use", call, version)
                    self.assertEqual((rc, out), plain[:2])
                    self.assertTrue(err.startswith(plain[2] + self.text("codex", version)), err)
                    self.assertEqual(self.launch("codex", "pre-tool-use", call, version), plain)
                    self.assertIn("systemMessage", self.typed(version, "hello")[0])  # the prompt's own once

    def test_opencode_tool_call(self):
        """A plugin that relays warnings comes with a launcher that names its version; a 0.7 plugin drops them."""
        ok = self.payload("opencode", "shell", {"command": "ls"})
        refused = self.payload("opencode", "shell", {"command": "git push --force origin main"})
        self.bind_as("opencode", NEXT_PATCH)
        rc, _, err = self.launch("opencode", "tool", refused, NEXT_PATCH)
        self.assertEqual((rc, "warning" in err), (2, False))  # the agent reads a refusal, not the log
        rc, out, err = self.launch("opencode", "tool", ok, NEXT_PATCH)
        self.assertEqual((rc, out), (0, ""))
        self.assertTrue(err.startswith(self.text("opencode", NEXT_PATCH)), err)
        self.assertEqual(err.count("\n"), 1)
        self.assertEqual(self.launch("opencode", "tool", ok, NEXT_PATCH), (0, "", ""))

    def test_idle_and_stop(self):
        (self.root / "Makefile").write_text("check:\n\t@echo checked\n")
        for version in (*self.LEVELS, NEWER):
            with self.subTest(version=version):
                self.clean_session()
                self.bind_as("opencode", version)
                if version is None:  # it waits for what a 0.7 plugin shows
                    ok = self.payload("opencode", "shell", {"command": "ls"})
                    self.assertEqual(self.launch("opencode", "tool", ok), (0, "", ""))
                idle = {"v": 1, "event": "idle", "sessionID": self.session, "cwd": str(self.root)}
                rc, out, err = self.launch("opencode", "idle", idle, version)
                self.assertEqual((rc, err), (0, ""))
                self.assertTrue(out.startswith("sdlc idle check: PASS\n" + self.text("opencode", version)), out)
                self.assertEqual(self.launch("opencode", "idle", idle, version), (0, "sdlc idle check: PASS\n", ""))
                self.bind_as("codex", version)
                stop = {"hook_event_name": "Stop", "session_id": self.session, "cwd": str(self.root), "stop_hook_active": False}
                rc, out, err = self.launch("codex", "stop", stop, version)
                self.assertEqual(rc, 0, err)
                self.assertIn(self.text("codex", version), err)
                self.assertNotIn("warning", self.launch("codex", "stop", stop, version)[2])

    def test_equal_versions_say_nothing(self):
        (self.root / "Makefile").write_text("check:\n\t@true\n")
        for harness in GUARD:
            self.bind_as(harness, OURS)
            self.assertEqual(self.guarded(harness, "shell", OURS), (0, "", ""))
        self.assertEqual(self.typed(OURS, "hello"), ({}, ""))
        idle = {"v": 1, "event": "idle", "sessionID": self.session, "cwd": str(self.root)}
        self.assertEqual(self.launch("opencode", "idle", idle, OURS), (0, "sdlc idle check: PASS\n", ""))

    def test_a_warning_that_fails_changes_nothing(self):
        with mock.patch.object(fallback, "warn_once", side_effect=OSError("no /tmp")):
            self.assertEqual(compat.once(compat.Verdict("warn", "x"), "codex", "call", self.session), "")


if __name__ == "__main__":
    unittest.main()
