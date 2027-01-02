"""0059 S7 (AC-3, AC-4; R-7, R-11, contracts 2, 3): a repository whose recorded files come from another version. The
engines are copies of this checkout that say 0.8.0, 0.9.0 and so on, each run in its own process as its harness runs it."""

import hashlib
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

from helpers import INTENT, PLAN, ROOT, SPEC, RepoCase, git, render_launcher

from sdlc_engine import _version, cli, compat, lifecycle

STATE = ".aiops/install-state.json"
SKILL = ".claude/skills/sdlc-intent/SKILL.md"


class Engines(RepoCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory(prefix="compat-engines-")
        cls.addClassCleanup(tmp.cleanup)
        cls.engines = Path(tmp.name)

    @classmethod
    def engine(cls, version):
        """A checkout of this engine at `version`, as `make plugin` would leave it."""
        top = cls.engines / version
        if not top.exists():
            for sub in ("lib", "bin", "hooks", "skills", ".claude-plugin", "templates"):
                shutil.copytree(ROOT / sub, top / sub, ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
            for rel in ("pyproject.toml", "lib/sdlc_engine/_version.py"):
                text = (ROOT / rel).read_text()
                new = re.sub(rf'^(version|VERSION) = "{re.escape(_version.VERSION)}"$', rf'\1 = "{version}"', text, flags=re.M)
                assert new != text, rel
                (top / rel).write_text(new)
        return top

    def sdlc(self, version, *args, **env):
        return subprocess.run([sys.executable, "-I", str(self.engine(version) / "bin" / "sdlc"), *args], cwd=self.root,
                              env={**self.env, **env}, capture_output=True, text=True, timeout=60)  # fmt: skip

    def ok(self, version, *args):
        r = self.sdlc(version, *args)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def setUp(self):
        super().setUp()
        self.env["SDLC_AUDIT_LOG"] = "off"
        self.write("intent", INTENT)
        self.approve("intent")
        self.write("spec", SPEC)
        self.approve("spec")
        self.write("plan", PLAN)
        self.state = self.root / STATE

    def files_from(self, version, plugin_version=None):
        """The repository as `version`'s `bind` left it: skills, agents and guidance for two harnesses."""
        self.ok(version, "bind", "claude")
        self.ok(version, "bind", "gemini")
        self.record(plugin_version=plugin_version or version)
        self.commit()

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "files")

    def record(self, **changes):
        st = json.loads(self.state.read_text())
        st.update(changes)
        self.state.write_text(json.dumps(st))

    def label(self, version, *paths):
        """Record `version` for these projections (all without any)."""
        st = json.loads(self.state.read_text())
        for path, entry in st["projections"].items():
            for owner in entry["owners"].values() if not paths or path in paths else ():
                owner["version"] = version
        self.state.write_text(json.dumps(st))

    # the two routes a phrase is typed through
    def claude(self, version, prompt="Plan Approved 0001"):
        top = self.engine(version)
        return self.answer([str(top / "hooks" / "engine.sh"), "prompt"], prompt, CLAUDE_PLUGIN_ROOT=str(top),
                           CLAUDE_PROJECT_DIR=str(self.root))  # fmt: skip

    def codex(self, version, prompt="Plan Approved 0001"):
        lib = str(self.engine(version) / "lib")
        launcher = render_launcher("codex", self.temp_home / f"{version}.sh", sys.executable, lib, version)
        return self.answer(["sh", str(launcher), "user-prompt-submit", "--engine", sys.executable, lib, version], prompt)

    def answer(self, argv, prompt, **env):
        payload = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, "cwd": str(self.root), "session_id": "no marker"}
        r = subprocess.run(argv, input=json.dumps(payload), cwd=self.root, env={**self.env, **env}, capture_output=True,
                           text=True, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else {}

    def routes(self):
        return ("claude", self.claude), ("codex", self.codex)

    def assertOpens(self, route, version):
        """The gate opens; then the plan is a Draft again."""
        said = route(version)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("gate OPENED", said)
        self.assertIn("AIOps-Approval: plan 0001", git(self.root, "log", "-1", "--format=%B"))
        (self.d / "plan.md").write_text(PLAN.format(id="0001"))
        self.commit()

    def assertRefused(self, route, version, *parts):
        before = git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain")
        answer = route(version)
        said = answer["systemMessage"]
        self.assertEqual(answer["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit", "additionalContext": said})
        self.assertTrue(said.startswith("zouj-ai-sdlc gate NOT opened [G-VER-01]. "), said)
        for part in (*parts, "so nothing was approved", "`sdlc approve 0001 plan`"):
            self.assertIn(part, said)
        self.assertEqual((git(self.root, "rev-parse", "HEAD"), git(self.root, "status", "--porcelain")), before)
        self.assertIn("status: Draft", (self.d / "plan.md").read_text())
        return said


class Approval(Engines):
    def test_older_files_then_upgrade(self):
        """AC-3: refused under both harnesses, until the printed command has run."""
        self.files_from("0.8.0")
        for name, route in self.routes():
            with self.subTest(name):
                said = self.assertRefused(route, "0.9.0", "This repository's files are 0.8.0 and the engine is 0.9.0")
        command = re.search(r"run this:\n  (.+)\n", said).group(1)
        self.assertTrue(command.endswith(" upgrade"), command)
        r = subprocess.run(["sh", "-c", f"{command} --yes"], cwd=self.root, env=self.env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.commit()
        for name, route in self.routes():
            with self.subTest(name, after="upgrade"):
                self.assertOpens(route, "0.9.0")

    def test_newer_files(self):
        """The engine is the older side: the fix is the engine, and `upgrade` isn't offered."""
        self.files_from("0.10.0")
        for name, route in self.routes():
            with self.subTest(name):
                said = self.assertRefused(route, "0.9.0", "This repository's files are 0.10.0 and the engine is 0.9.0",
                                          "Upgrade the zouj-ai-sdlc engine to 0.10.0")  # fmt: skip
                self.assertNotIn("sdlc upgrade", said)
                self.assertNotIn(" upgrade\n", said)
                self.assertOpens(route, "0.10.0")

    def test_install_state_that_cannot_be_read(self):
        self.files_from("0.9.0")
        good = self.state.read_bytes()
        broken = {"conflict": b"<<<<<<< HEAD\n" + good, "not an object": b"[]", "no files": b"{}", "not UTF-8": b"\xff",
                  "projections": good.replace(b'"projections": {', b'"projections": [], "x": {')}  # fmt: skip
        for name, data in broken.items():
            with self.subTest(name):
                self.state.write_bytes(data)
                self.assertRefused(self.claude, "0.9.0", f"{STATE} can't be read", "the engine is 0.9.0", "git")
        self.state.unlink()
        self.state.symlink_to(self.temp_home / "elsewhere")
        self.assertRefused(self.codex, "0.9.0", f"{STATE} can't be read")
        self.state.unlink()
        self.state.write_bytes(good)
        self.commit()
        self.assertOpens(self.claude, "0.9.0")

    def test_never_refused(self):
        """What only warns, or says nothing: refusing would leave no way out, or is the launcher's own check."""
        with self.subTest("no install-state"):
            self.assertOpens(self.claude, "0.9.0")
        self.files_from("0.9.0")
        good = self.state.read_bytes()
        with self.subTest("a patch difference"):
            self.label("0.9.4")
            self.assertOpens(self.claude, "0.9.0")
        with self.subTest("only plugin_version"):
            self.state.write_bytes(good)
            self.record(plugin_version="0.8.0")
            self.assertOpens(self.claude, "0.9.0")
        with self.subTest("recorded before 0.8"):
            self.label("0.7.4")
            self.assertOpens(self.claude, "0.9.0")
        with self.subTest("edited by hand"):
            self.state.write_bytes(good)
            self.label("0.8.0", SKILL)
            with (self.root / SKILL).open("a") as f:
                f.write("ours\n")
            self.assertOpens(self.claude, "0.9.0")
            self.assertOpens(self.codex, "0.9.0")
        with self.subTest("an invalid entry"):
            self.state.write_bytes(good)
            st = json.loads(good)
            st["projections"]["../outside"] = {"kind": "file", "owners": {"claude": {"version": "0.8.0", "sha256": "0"}}}
            self.state.write_text(json.dumps(st))
            self.assertOpens(self.claude, "0.9.0")
        with self.subTest("a launcher's row"):
            st = json.loads(good)
            st["projections"][".codex/sdlc-hook.sh"] = {"kind": "file", "owners": {"codex": {"version": "0.8.0"}}}
            self.state.write_text(json.dumps(st))
            self.assertOpens(self.claude, "0.9.0")
        with self.subTest("a skill this engine no longer ships"):
            st = json.loads(good)
            gone = ".claude/skills/sdlc-gone/SKILL.md"
            (self.root / gone).parent.mkdir()
            (self.root / gone).write_bytes((self.root / SKILL).read_bytes())
            st["projections"][gone] = json.loads(json.dumps(st["projections"][SKILL]))
            text = json.dumps(st["projections"][gone]).replace("sdlc-intent", "sdlc-gone")  # its folders are recorded too
            st["projections"][gone] = json.loads(text)
            st["projections"][gone]["owners"]["claude"].update(
                version="0.8.0", sha256=hashlib.sha256((self.root / SKILL).read_bytes()).hexdigest())
            self.state.write_text(json.dumps(st))
            self.assertOpens(self.claude, "0.9.0")
            row = self.sdlc("0.9.0", "doctor").stdout
            self.assertIn(f"  ! 1 file this engine no longer has is from 0.8.0 and the engine is 0.9.0: {gone}\n", row)

    def test_terminal_approves_and_says_so(self):
        """R-11: the human's terminal is never refused for a version."""
        self.files_from("0.8.0")
        r = self.sdlc("0.9.0", "approve", "0001", "plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("status: Approved", (self.d / "plan.md").read_text())
        self.assertIn("zouj-ai-sdlc: warning: this repository's files are 0.8.0 and the engine is 0.9.0.", r.stderr)


class Card(Engines):
    def lines(self, version):
        """The version lines of `sdlc status` and of Claude Code's session start."""
        r = self.sdlc(version, "status")
        self.assertEqual(r.returncode, 0, r.stderr)
        top = self.engine(version)
        start = subprocess.run([str(top / "hooks" / "engine.sh"), "session-start"], cwd=self.root, text=True,
                               input=json.dumps({"cwd": str(self.root), "source": "startup"}), capture_output=True,
                               env={**self.env, "CLAUDE_PLUGIN_ROOT": str(top)}, timeout=60)  # fmt: skip
        found = [[ln for ln in out.splitlines() if "Versions:" in ln] for out in (r.stdout, start.stdout)]
        self.assertEqual(found[0], found[1])
        return found[0]

    def test_status_and_session_start(self):
        self.assertEqual(self.lines("0.9.0"), [], "no install-state")
        self.files_from("0.8.0")
        self.assertEqual(self.lines("0.8.0"), [])
        self.assertEqual(self.lines("0.8.3"), [], "a patch difference")
        line, = self.lines("0.9.0")
        self.assertTrue(line.startswith("- ⚠️ Versions: this repository's files are 0.8.0 and the engine is 0.9.0. The human "
                                        "runs this in their own terminal: "), line)  # fmt: skip
        self.assertTrue(line.endswith(" upgrade"), line)
        self.ok("0.9.0", "upgrade", "--yes")
        self.assertEqual(self.lines("0.9.0"), [])
        line, = self.lines("0.8.0")
        self.assertTrue(line.endswith("is 0.8.0. The human upgrades the zouj-ai-sdlc engine to 0.9.0."), line)

    def test_warn_only_cases_are_shown(self):
        self.files_from("0.9.0", plugin_version="0.8.0")
        self.assertIn("files are 0.8.0", self.lines("0.9.0")[0])
        self.record(plugin_version="0.9.0")
        self.label("0.7.4")
        self.assertIn("files are 0.7.4", self.lines("0.9.0")[0])

    def test_an_edited_file_says_what_helps(self):
        """`sdlc upgrade` leaves it, so the line must not send the human there again and again."""
        self.files_from("0.8.0")
        with (self.root / SKILL).open("a") as f:
            f.write("ours\n")
        self.ok("0.9.0", "upgrade", "--yes")
        line, = self.lines("0.9.0")
        self.assertIn(f"1 file you edited is from 0.8.0 and the engine is 0.9.0: {SKILL}.", line)
        self.assertIn("moves the edited copy away", line)
        self.assertTrue(line.endswith(" repair"), line)
        command = line.rpartition(": ")[2]
        (self.root / SKILL).unlink()
        r = subprocess.run(["sh", "-c", f"{command} --yes"], cwd=self.root, env=self.env, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=60)  # fmt: skip
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.lines("0.9.0"), [])

    def test_no_active_intent(self):
        self.files_from("0.8.0")
        git(self.root, "switch", "-qc", "plain")
        (self.root / ".aiops" / "state" / "active").unlink(missing_ok=True)
        self.assertEqual(len(self.lines("0.9.0")), 1)

    def test_json_is_unchanged(self):
        self.files_from("0.8.0")
        self.assertEqual(json.loads(self.ok("0.9.0", "status", "--json")), json.loads(self.ok("0.8.0", "status", "--json")))


class Doctor(Engines):
    def test_row(self):
        self.files_from("0.8.0")
        self.assertIn("  ✓ this repository's recorded files match the engine (0.8.0)", self.sdlc("0.8.0", "doctor").stdout)
        r = self.sdlc("0.9.0", "doctor")
        self.assertRegex(r.stdout, r"(?m)^  ! this repository's files are 0\.8\.0 and the engine is 0\.9\.0\n      fix: .* upgrade$")
        self.state.write_text("{")
        self.assertIn(f"  ! {STATE} can't be read", self.sdlc("0.9.0", "doctor").stdout)

    def test_none_without_install_state(self):
        self.assertNotIn("recorded files", self.sdlc("0.9.0", "doctor").stdout)


class Calls(Engines):
    def test_guarded_calls_go_on(self):
        """R-7: no guarded call compares install-state, however old the files are or whatever it holds."""
        self.files_from("0.8.0")
        self.approve("plan")
        for state in (None, "{"):
            if state:
                self.state.write_text(state)
            lib = str(self.engine("0.9.0") / "lib")
            launcher = render_launcher("codex", self.temp_home / "calls.sh", sys.executable, lib, "0.9.0")
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                       "cwd": str(self.root), "session_id": "no marker"}  # fmt: skip
            for argv in (["sh", str(launcher), "pre-tool-use", "--engine", sys.executable, lib, "0.9.0"],
                         [str(self.engine("0.9.0") / "hooks" / "engine.sh"), "pre-bash"]):  # fmt: skip
                r = subprocess.run(argv, input=json.dumps(payload), cwd=self.root, env=self.env, capture_output=True,
                                   text=True, timeout=60)  # fmt: skip
                self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


class Errors(RepoCase):
    def test_an_error_refuses_and_never_raises(self):
        (self.root / STATE).write_text('{"files": {}}')
        with mock.patch.object(lifecycle, "load", side_effect=RuntimeError("boom")):
            verdict = compat.repository(self.root)
            self.assertEqual(verdict.level, "block")
            self.assertIn("RuntimeError: boom", verdict.reason)
            self.assertTrue(any("Versions:" in ln for ln in cli.terminal_lines(self.root)))

    def test_lifecycle_tells_unreadable_from_missing(self):
        self.assertEqual(lifecycle.state_problem(self.root), "")
        (self.root / STATE).write_text("{")
        self.assertEqual(lifecycle.state_problem(self.root), "it isn't JSON")
        if os.geteuid():
            (self.root / STATE).chmod(0)
            self.assertIn("Permission denied", lifecycle.state_problem(self.root))


if __name__ == "__main__":
    unittest.main()
