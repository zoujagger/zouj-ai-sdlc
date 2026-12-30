"""0039 S1 (spec R-8, R-9): the Codex launcher `.codex/sdlc-hook.sh` and the `.codex/hooks.json` hook template.

Since 0053 S11 a launcher runs the engine recorded when it was bound (tests/test_launcher_constants.py). PreF2Launcher
keeps the cases of the one 0.7.4 wrote: it finds the engine (`$ZOUJ_SDLC_LIB`, else the installed package, never the
working tree), runs it with `/usr/bin/python3 -I` (else `python3 -I`), and turns every failure of a guard call into
exit 2. Neither parses anything.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BINDINGS = ROOT / "lib" / "sdlc_engine" / "resources" / "templates" / "bindings"
TEMPLATE = BINDINGS / "codex-hook.sh"
LAUNCHER = ROOT / "tests" / "fixtures" / "launchers" / "codex-hook-0.7.4.sh"  # a pre-F2 launcher (0053 R-16)
HOOKS = BINDINGS / "codex-hooks.json"

FAKE = """import os, sys, time
def main(argv):
    open(os.environ["FAKE_LOG"], "a").write("ran %s\\n" % " ".join(argv))
    sys.stdin.read()
    mode = os.environ.get("FAKE_MODE", "0")
    if mode == "raise":
        raise RuntimeError("engine failure")
    if mode == "sleep":
        time.sleep(30)
    return int(mode)
if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
"""


def fake_engine(base, body=FAKE):
    pkg = base / "sdlc_engine" / "adapters"
    pkg.mkdir(parents=True)
    (base / "sdlc_engine" / "__init__.py").write_text("")
    (pkg / "__init__.py").write_text("")
    (pkg / "codex.py").write_text(body)
    return base


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="codex-launcher-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = self.tmp / "log"
        self.log.write_text("")

    def run_launcher(self, event="pre-tool-use", mode="0", lib=None, launcher=LAUNCHER, cwd=None, path=None):
        env = {"PATH": path if path is not None else os.environ["PATH"], "FAKE_LOG": str(self.log),
               "FAKE_MODE": mode, "HOME": str(self.tmp)}
        if lib is not None:
            env["ZOUJ_SDLC_LIB"] = str(lib)
        return subprocess.run(["sh", str(launcher), event], input='{"hook_event_name":"PreToolUse"}', env=env,
                              cwd=cwd or self.tmp, capture_output=True, text=True, timeout=60)


class PreF2Launcher(Case):
    def test_status_mapping(self):
        lib = fake_engine(self.tmp / "lib")
        for mode, want in (("0", 0), ("2", 2), ("1", 2), ("3", 2), ("raise", 2)):
            with self.subTest(mode=mode):
                r = self.run_launcher(mode=mode, lib=lib)
                self.assertEqual(r.returncode, want, r.stderr)
                if want == 2 and mode != "2":
                    self.assertIn("BLOCKED [G-FAIL-04]", r.stderr)
                    self.assertIn("ZOUJ_SDLC_LIB", r.stderr)
        self.assertIn("ran pre-tool-use", self.log.read_text())

    def test_no_engine_blocks(self):
        """No engine to import: the launcher copied with a module name no python has (so the host's installed package
        can't answer), with $ZOUJ_SDLC_LIB unset and set to an empty directory."""
        copy = self.tmp / "launcher.sh"
        copy.write_text(LAUNCHER.read_text().replace("sdlc_engine.adapters.codex", "sdlc_engine_absent.adapters.codex"))
        empty = self.tmp / "empty"
        empty.mkdir()
        for lib in (None, empty):
            with self.subTest(lib=lib):
                r = self.run_launcher(lib=lib, launcher=copy)
                self.assertEqual(r.returncode, 2)
                self.assertIn("BLOCKED [G-FAIL-04]", r.stderr)

    def test_no_python_blocks(self):
        """/usr/bin/python3 absent (the launcher copied with that path made to miss) and no python3 on PATH."""
        copy = self.tmp / "launcher.sh"
        copy.write_text(LAUNCHER.read_text().replace("/usr/bin/python3", str(self.tmp / "no-python3")))
        empty = self.tmp / "emptybin"
        empty.mkdir()
        lib = fake_engine(self.tmp / "lib")
        r = subprocess.run(["/bin/sh", str(copy), "pre-tool-use"], input="{}", capture_output=True, text=True,
                           env={"PATH": str(empty), "ZOUJ_SDLC_LIB": str(lib), "FAKE_LOG": str(self.log)})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("BLOCKED [G-FAIL-04]", r.stderr)

    def test_signal_blocks(self):
        lib = fake_engine(self.tmp / "lib")
        env = {"PATH": os.environ["PATH"], "FAKE_LOG": str(self.log), "FAKE_MODE": "sleep",
               "ZOUJ_SDLC_LIB": str(lib)}
        payload = self.tmp / "payload.json"  # a file, not a pipe: communicate() on Python 3.12 flushes a closed pipe
        payload.write_text("{}")
        with open(payload) as stdin:
            p = subprocess.Popen(["sh", str(LAUNCHER), "pre-tool-use"], stdin=stdin, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, env=env, text=True, start_new_session=True)
        deadline = time.time() + 20
        while "ran" not in self.log.read_text() and time.time() < deadline:
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGTERM)
        _, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 2, err)
        self.assertIn("BLOCKED [G-FAIL-05]", err)

    def test_working_tree_never_imported(self):
        """A repository's own `sdlc_engine` (top level or lib/) is never what the launcher runs."""
        repo = self.tmp / "repo"
        planted = 'import os\ndef main(argv):\n    open(os.environ["FAKE_LOG"], "a").write("PLANTED\\n")\n    return 0\n'
        planted += 'if __name__ == "__main__":\n    raise SystemExit(main([]))\n'
        fake_engine(repo, planted)
        fake_engine(repo / "lib", planted)
        installed = subprocess.run(["/usr/bin/python3", "-I", "-c", "import sdlc_engine"],
                                   capture_output=True).returncode == 0
        for lib in (None, self.tmp / "missing"):
            with self.subTest(lib=lib):
                r = self.run_launcher(cwd=repo, lib=lib)
                self.assertNotIn("PLANTED", self.log.read_text())
                if not installed or lib is not None:
                    self.assertEqual(r.returncode, 2)

    def test_non_guard_events_never_block_on_a_launch_failure(self):
        """Deviation (plan S1): a prompt or a stop the engine can't run passes with a warning, as R-7 has the
        adapter do for an error there; exit 2 on Stop would make Codex continue on every stop."""
        lib = fake_engine(self.tmp / "lib")
        for event in ("user-prompt-submit", "stop"):
            with self.subTest(event=event):
                r = self.run_launcher(event=event, mode="1", lib=lib)
                self.assertEqual(r.returncode, 0)
                self.assertIn("zouj-ai-sdlc", r.stderr)
                r = self.run_launcher(event=event, mode="2", lib=lib)
                self.assertEqual(r.returncode, 2)


class Launcher(unittest.TestCase):
    """Today's template (0053 contract 1): small, no parsing, the recorded interpreter and engine only."""

    def test_minimal(self):
        text = TEMPLATE.read_text()
        self.assertLessEqual(len(text.splitlines()), 40)
        code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
        for word in ("jq", "sed", "awk", "grep", "read", "cat", "eval", "python3"):
            with self.subTest(word=word):
                self.assertNotRegex(code, rf"\b{word}\b")
        self.assertIn('"$engine_py" -I -c ', code)
        self.assertNotIn("ZOUJ_SDLC_LIB", text)
        self.assertNotIn("lib/", code.replace("$engine_lib/", ""))


class HookTemplate(Case):
    def load(self):
        return json.loads(HOOKS.read_text())

    def test_shape(self):
        hooks = self.load()["hooks"]
        self.assertEqual(sorted(hooks), ["PreToolUse", "Stop", "UserPromptSubmit"])
        want = {"PreToolUse": ("pre-tool-use", 60, "sdlc-guards"),
                "UserPromptSubmit": ("user-prompt-submit", 30, "sdlc-approvals"),
                "Stop": ("stop", 600, "sdlc-stop-verify")}
        for event, (arg, timeout, status) in want.items():
            with self.subTest(event=event):
                self.assertEqual(len(hooks[event]), 1)
                group = hooks[event][0]
                self.assertEqual(len(group["hooks"]), 1)
                h = group["hooks"][0]
                self.assertEqual(h["type"], "command")
                self.assertEqual(h["timeout"], timeout)
                self.assertEqual(h["statusMessage"], status)
                launch = f"sh \"$(git rev-parse --show-toplevel)/.codex/sdlc-hook.sh\" {arg} --engine '{{{{sdlc:engine-python}}}}' " \
                         "'{{sdlc:engine-dir}}' '{{sdlc:engine-version}}' || exit 2"
                if event == "Stop":
                    self.assertEqual(h["command"], launch)
                else:  # round 3, R3-2: the core.worktree check runs first (test_codex_round3.HookWorktreeCheck)
                    self.assertTrue(h["command"].startswith("if git config --get core.worktree "), h["command"])
                    self.assertTrue(h["command"].endswith("; fi; " + launch), h["command"])
        self.assertEqual(hooks["PreToolUse"][0]["matcher"],
                         "^(Bash|shell|local_shell|exec_command|apply_patch|Edit|Write|mcp__.*)$")
        matcher = re.compile(hooks["PreToolUse"][0]["matcher"])
        for tool in ("Bash", "shell", "local_shell", "exec_command", "apply_patch", "Edit", "Write", "mcp__x__y"):
            self.assertTrue(matcher.search(tool), tool)
        for tool in ("WebSearch", "Bashful", "xBash"):
            self.assertFalse(matcher.search(tool), tool)

    def test_missing_launcher_blocks(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        outside = self.tmp / "outside"
        outside.mkdir()
        bash_sh = self.tmp / "bash-sh"  # an `sh` that is bash (macOS): a missing script exits 127 there, not 2
        bash_sh.mkdir()
        (bash_sh / "sh").symlink_to(shutil.which("bash"))
        for group in self.load()["hooks"].values():
            command = group[0]["hooks"][0]["command"]
            for cwd in (repo, outside):
                for path in (os.environ["PATH"], f"{bash_sh}:{os.environ['PATH']}"):
                    with self.subTest(command=command, cwd=cwd.name, bash_sh=path.startswith(str(bash_sh))):
                        r = subprocess.run(["sh", "-c", command], cwd=cwd, input="{}", capture_output=True,
                                           text=True, env={"PATH": path, "GIT_CEILING_DIRECTORIES": str(self.tmp)})
                        self.assertEqual(r.returncode, 2)



class Guidance(unittest.TestCase):
    """R-14: the codex guidance names the trust model; its capability stays passive (the guidance never blocks)."""

    def test_codex_guidance(self):
        profiles = json.loads((ROOT / "lib/sdlc_engine/resources/defaults/harness-profiles.json").read_text())
        codex = profiles["codex"]
        self.assertEqual(codex["capability"], "passive")
        for phrase in ("sdlc bind codex", "/hooks", "hash", "advisory", "does not synchronously block"):
            self.assertIn(phrase, codex["guidance"])
        for harness in ("gemini", "opencode"):
            self.assertNotIn("/hooks", profiles[harness]["guidance"])
        for harness, says in (("codex", True), ("opencode", True), ("claude", False), ("gemini", False)):  # 0053 S18
            self.assertEqual("ask the human to run sdlc repair" in profiles[harness]["guidance"], says, harness)


if __name__ == "__main__":
    unittest.main()
