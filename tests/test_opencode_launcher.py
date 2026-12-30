"""0040 S1 (spec R-8, R-9): the OpenCode launcher `.opencode/sdlc-hook.sh` and the plugin `sdlc-zouj.ts`'s text.

Since 0053 S11 a launcher runs the engine recorded when it was bound (tests/test_launcher_constants.py). PreF2Launcher
keeps the cases of the one 0.7.4 wrote: it finds the engine (`$ZOUJ_SDLC_LIB`, else the installed package, never the
working tree), runs it with `/usr/bin/python3 -I` (else `python3 -I`), and turns every failure of a `tool` call into
exit 2; an `idle` check the engine can't run passes with a message. The plugin's behavior under node is S6's (tests/test_opencode_plugin.py).
"""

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
TEMPLATE = BINDINGS / "opencode-hook.sh"
LAUNCHER = ROOT / "tests" / "fixtures" / "launchers" / "opencode-hook-0.7.4.sh"  # a pre-F2 launcher (0053 R-16)
PLUGIN = BINDINGS / "opencode-plugin.ts"
MODULE = "sdlc_engine.adapters.opencode"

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
    (pkg / "opencode.py").write_text(body)
    return base


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="opencode-launcher-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.log = self.tmp / "log"
        self.log.write_text("")

    def run_launcher(self, event="tool", mode="0", lib=None, launcher=LAUNCHER, cwd=None):
        env = {"PATH": os.environ["PATH"], "FAKE_LOG": str(self.log), "FAKE_MODE": mode, "HOME": str(self.tmp)}
        if lib is not None:
            env["ZOUJ_SDLC_LIB"] = str(lib)
        return subprocess.run(["sh", str(launcher), event], input='{"v":1}', env=env, cwd=cwd or self.tmp,
                              capture_output=True, text=True, timeout=60)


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
        self.assertIn("ran tool", self.log.read_text())

    def test_no_engine_blocks(self):
        copy = self.tmp / "launcher.sh"
        copy.write_text(LAUNCHER.read_text().replace(MODULE, "sdlc_engine_absent.adapters.opencode"))
        empty = self.tmp / "empty"
        empty.mkdir()
        for lib in (None, empty):
            with self.subTest(lib=lib):
                r = self.run_launcher(lib=lib, launcher=copy)
                self.assertEqual(r.returncode, 2)
                self.assertIn("BLOCKED [G-FAIL-04]", r.stderr)

    def test_no_python_blocks(self):
        copy = self.tmp / "launcher.sh"
        copy.write_text(LAUNCHER.read_text().replace("/usr/bin/python3", str(self.tmp / "no-python3")))
        empty = self.tmp / "emptybin"
        empty.mkdir()
        lib = fake_engine(self.tmp / "lib")
        r = subprocess.run(["/bin/sh", str(copy), "tool"], input="{}", capture_output=True, text=True,
                           env={"PATH": str(empty), "ZOUJ_SDLC_LIB": str(lib), "FAKE_LOG": str(self.log)})
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("BLOCKED [G-FAIL-04]", r.stderr)

    def test_signal_blocks(self):
        lib = fake_engine(self.tmp / "lib")
        env = {"PATH": os.environ["PATH"], "FAKE_LOG": str(self.log), "FAKE_MODE": "sleep", "ZOUJ_SDLC_LIB": str(lib)}
        payload = self.tmp / "payload.json"
        payload.write_text("{}")
        with open(payload) as stdin:
            p = subprocess.Popen(["sh", str(LAUNCHER), "tool"], stdin=stdin, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, env=env, text=True, start_new_session=True)
        deadline = time.time() + 20
        while "ran" not in self.log.read_text() and time.time() < deadline:
            time.sleep(0.05)
        os.killpg(p.pid, signal.SIGTERM)
        _, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 2, err)
        self.assertIn("BLOCKED [G-FAIL-05]", err)

    def test_working_tree_never_imported(self):
        repo = self.tmp / "repo"
        planted = 'import os\ndef main(argv):\n    open(os.environ["FAKE_LOG"], "a").write("PLANTED\\n")\n    return 0\n'
        planted += 'if __name__ == "__main__":\n    raise SystemExit(main([]))\n'
        fake_engine(repo, planted)
        fake_engine(repo / "lib", planted)
        installed = subprocess.run(["/usr/bin/python3", "-I", "-c", "import sdlc_engine.adapters.opencode"],
                                   capture_output=True).returncode == 0
        for lib in (None, self.tmp / "missing"):
            with self.subTest(lib=lib):
                r = self.run_launcher(cwd=repo, lib=lib)
                self.assertNotIn("PLANTED", self.log.read_text())
                if not installed or lib is not None:
                    self.assertEqual(r.returncode, 2)

    def test_idle_never_blocks_on_a_launch_failure(self):
        """R-5, R-9: idle only warns. A broken engine passes with a message; the engine's own answer passes through."""
        lib = fake_engine(self.tmp / "lib")
        for mode, want in (("1", 0), ("raise", 0), ("0", 0)):
            with self.subTest(mode=mode):
                r = self.run_launcher(event="idle", mode=mode, lib=lib)
                self.assertEqual(r.returncode, want, r.stderr)
                if mode != "0":
                    self.assertIn("zouj-ai-sdlc", r.stderr)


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
        self.assertIn(MODULE, code)
        self.assertNotIn("ZOUJ_SDLC_LIB", text)
        self.assertNotIn("lib/", code.replace("$engine_lib/", ""))


class PluginText(unittest.TestCase):
    """R-8: at most 120 lines, one import (node:child_process), no type syntax, no @opencode/ package."""

    def setUp(self):
        self.text = PLUGIN.read_text()
        self.code = "\n".join(ln for ln in self.text.splitlines() if not ln.lstrip().startswith("//"))

    def test_size(self):
        self.assertLessEqual(len(self.text.splitlines()), 120)

    def test_single_builtin_import(self):
        imports = re.findall(r"(?m)^\s*import\b[^\n]*", self.code)
        self.assertEqual(imports, ['import { spawn } from "node:child_process"'])
        self.assertNotIn("require(", self.code)
        self.assertNotRegex(self.code, r"\bimport\s*\(")
        self.assertNotIn("@opencode/", self.code)

    def test_no_type_syntax(self):
        """Plain JavaScript too, so S6 runs it under node: no annotations, interfaces, generics or `as` casts."""
        for pattern in (r"\binterface\s", r"\btype\s+\w+\s*=", r"\)\s*:\s*\w", r"\b(?:const|let)\s+\w+\s*:\s*\w",
                        r"\bas\s+(?:const|any|unknown|string)\b", r"<\w+>\("):
            with self.subTest(pattern=pattern):
                self.assertNotRegex(self.code, pattern)

    def test_shape(self):
        self.assertIn('id: "sdlc-zouj"', self.code)
        self.assertIn('"execute.before"', self.code)
        self.assertIn('"experimental.idle"', self.code)
        self.assertIn("/.opencode/sdlc-hook.sh", self.code)
        self.assertIn("/bin/sh", self.code)
        self.assertIn("BLOCKED [G-FAIL-04]", self.code)


if __name__ == "__main__":
    unittest.main()
