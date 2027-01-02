"""0059 S3, S5 (AC-1, AC-2, AC-4; R-3, R-6, contracts 1 to 3): a launcher from another version, run as Codex and OpenCode
run it. The engine is this checkout's; the launcher in the fixture repository is the one that says another version."""

import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from helpers import (
    INTENT, PLAN, ROOT, SPEC, VERSION_ARGS, PlacedEngine, RepoCase, git, put_old_launcher, render_launcher,
)  # fmt: skip

from sdlc_engine import _version, compat, engine_record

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

    def path(self, harness):
        return self.root / f".{harness}" / "sdlc-hook.sh"

    def bind_as(self, harness, version):
        """The launcher another version's `bind` would have written for this engine directory; None: a 0.7 one."""
        self.path(harness).parent.mkdir(exist_ok=True)
        if version is None:
            put_old_launcher(self.root, harness)
        else:
            render_launcher(harness, self.path(harness), sys.executable, LIB, version)

    def payload(self, harness, tool, inp, session="s1"):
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
            payload = {"v": 1, "event": event, "sessionID": "s1", "session_id": "s1", "cwd": str(self.root), **extra}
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
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "draft plan")

    def typed(self, version, prompt="Plan Approved 0001", session="s1", **env):
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(self.root), "session_id": session}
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


if __name__ == "__main__":
    unittest.main()
