"""0059 S2 (AC-1, AC-2, AC-4; R-2 to R-4, R-10): what a launcher's version means to the engine it runs, and the words
the human reads. No process is started here: tests/test_compat_routes.py runs the real launchers."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, HomeIsolation

from sdlc_engine import _version, compat, engine_record

FIXTURES = ROOT / "tests" / "fixtures" / "launchers"
FILES = {"codex": ".codex/sdlc-hook.sh", "opencode": ".opencode/sdlc-hook.sh"}
WHO = {"codex": "Codex launcher", "opencode": "OpenCode launcher"}


def engine(version):
    return mock.patch.object(_version, "VERSION", version)


class Compare(unittest.TestCase):
    def test_order(self):
        rows = {
            ("0.8.0", "0.8.0"): "same",
            ("0.8.0", "0.8.1"): "patch",
            ("0.8.2", "0.8.1"): "patch",
            ("0.9.0rc1", "0.9.0"): "patch",
            ("0.9.0.dev3", "0.9.0rc1"): "patch",
            ("0.8.9", "0.9.0"): "older",
            ("0.9.0", "0.10.0"): "older",
            ("0.10.0", "0.9.0"): "newer",
            ("0.9.9", "1.0.0"): "older",
            ("2.0.0", "1.9.9"): "newer",
            ("1.8.0", "2.8.0"): "older",
        }
        for (found, ours), want in rows.items():
            with self.subTest(found=found, engine=ours):
                self.assertEqual(compat.compare(found, ours), want)

    def test_not_a_version(self):
        for text in ("", "0.8", "v0.8.0", "0.8.0\n", "x", None, 8, "0.8.0 x", "٠.٨.٠"):
            with self.subTest(text=text):
                self.assertIsNone(compat.parts(text))
                self.assertIsNone(compat.compare(text, "0.8.0"))
                self.assertIsNone(compat.compare("0.8.0", text))


class Case(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.repo = Path(tempfile.mkdtemp(prefix="compat-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)

    def check(self, harness, version=None, readable=True, ours="0.9.1", start=None):
        with engine(ours):
            return compat.launcher(harness, version, readable, str(start or self.repo))

    def put(self, harness, data=None):
        path = self.repo / FILES[harness]
        path.parent.mkdir(exist_ok=True)
        path.write_bytes((FIXTURES / f"{harness}-hook-0.7.4.sh").read_bytes() if data is None else data)
        return path


class Launcher(Case):
    """R-3's table, row by row."""

    def test_named_versions(self):
        rows = {"0.9.1": "ok", "0.9.0": "warn", "0.9.2": "warn", "0.9.1rc1": "warn", "0.8.9": "block", "0.10.0": "block",
                "1.9.1": "block", "0.7.4": "block"}  # fmt: skip
        for harness in FILES:
            for version, level in rows.items():
                with self.subTest(harness=harness, version=version):
                    self.assertEqual(self.check(harness, version).level, level)

    def test_unreadable_version(self):
        for harness in FILES:
            self.put(harness)  # a released file doesn't excuse a version that can't be read
            self.assertEqual(self.check(harness, None, readable=False).level, "block")
            self.assertEqual(self.check(harness, "0.9").level, "block")

    def test_released_files(self):
        sub = self.repo / "a" / "b"
        sub.mkdir(parents=True)
        for harness in FILES:
            self.put(harness)
            self.assertEqual(self.check(harness).level, "warn")
        self.assertEqual(self.check("codex", start=sub).level, "warn")  # its hook command finds the top level itself
        self.assertEqual(self.check("opencode", start=sub).level, "block")  # its plugin starts it in the project

    def test_released_hashes_are_the_files(self):
        for harness in FILES:
            data = (FIXTURES / f"{harness}-hook-0.7.4.sh").read_bytes()
            self.assertEqual(compat.RELEASED[harness], hashlib.sha256(data).hexdigest())

    def test_the_other_harness_file(self):
        self.put("codex", (FIXTURES / "opencode-hook-0.7.4.sh").read_bytes())
        self.assertEqual(self.check("codex").level, "block")

    def test_anything_else_blocks(self):
        good = (FIXTURES / "codex-hook-0.7.4.sh").read_bytes()
        self.assertEqual(self.check("codex").level, "block", "missing")
        for name, data in {"edited": good + b"\n", "empty": b"", "long": good + b"#" * 70000}.items():
            with self.subTest(name):
                self.put("codex", data)
                self.assertEqual(self.check("codex").level, "block")
        path = self.repo / FILES["codex"]
        for name in ("link", "directory", "fifo", "unreadable"):
            with self.subTest(name):
                path.unlink()
                if name == "link":
                    path.symlink_to(FIXTURES / "codex-hook-0.7.4.sh")
                elif name == "directory":
                    path.mkdir()
                elif name == "fifo":
                    os.mkfifo(path)
                else:
                    self.put("codex").chmod(0)
                    if os.geteuid() == 0:
                        continue
                self.assertEqual(self.check("codex").level, "block")
                if name == "directory":
                    path.rmdir()
                    path.write_text("")

    def test_engine_without_a_version(self):
        for ours in ("", "x", None):
            with self.subTest(ours=ours):
                v = self.check("codex", "0.9.1", ours=ours)
                self.assertEqual(v.level, "block")
                self.assertIn("the engine can't read its own version", v.reason)
                self.assertIn("reinstall", v.they)

    def test_an_error_blocks(self):
        with mock.patch.object(compat, "compare", side_effect=RuntimeError("boom")):
            v = self.check("codex", "0.9.0")
        self.assertEqual(v.level, "block")
        self.assertIn("RuntimeError: boom", v.reason)

    def test_an_error_in_the_wording_blocks(self):
        with mock.patch.object(engine_record, "engine_command", side_effect=OSError("no")):
            self.assertEqual(self.check("codex", "0.8.0").level, "block")
            self.assertEqual(self.check("codex", "0.9.0").level, "warn")


class Messages(Case):
    """R-10: both versions, which side is older, and the command that fixes that case."""

    def setUp(self):
        super().setUp()
        self.repair = engine_record.engine_command("repair")

    def test_launcher_older(self):
        for harness, review in (("codex", ", then review the hooks in /hooks"), ("opencode", "")):
            text = compat.blocked(self.check(harness, "0.8.0"), "zouj-ai-sdlc").message()
            self.assertEqual(text, (
                f"BLOCKED [G-VER-01] by zouj-ai-sdlc: the {WHO[harness]} is 0.8.0 and the engine is 0.9.1, so the call is "
                f"blocked.\nProcedure: tell the human; they run this in their own terminal{review}:\n  {self.repair}\n"
                "The agent can't do it. (details: `sdlc why G-VER-01`)\n"))  # fmt: skip

    def test_engine_older(self):
        text = compat.blocked(self.check("codex", "0.10.0"), "h").message()
        self.assertIn("the Codex launcher is 0.10.0 and the engine is 0.9.1", text)
        self.assertIn("they upgrade the zouj-ai-sdlc engine to 0.10.0, or bind the engine they have: they run this", text)
        self.assertIn(self.repair, text)

    def test_no_usable_version(self):
        text = compat.blocked(self.check("opencode", readable=False), "h").message()
        self.assertIn("the OpenCode launcher has no version this engine can read and the engine is 0.9.1", text)
        self.assertIn("they look at .opencode/sdlc-hook.sh with `sdlc list-installed`, undo an edit of it, and run this in "
                      "their own terminal:", text)
        text = compat.blocked(self.check("opencode"), "h").message()
        self.assertIn("the OpenCode launcher names no version and isn't one a 0.7 release wrote, and the engine is 0.9.1", text)
        for part in ("sdlc list-installed", ".opencode/sdlc-hook.sh", self.repair):
            self.assertIn(part, text)

    def test_warnings_are_one_line(self):
        self.put("codex")
        rows = {
            "0.9.0": "the Codex launcher is 0.9.0 and the engine is 0.9.1. In your own terminal, run this, then review the "
            "hooks in /hooks: ",
            "0.9.3": "the Codex launcher is 0.9.3 and the engine is 0.9.1. Upgrade the zouj-ai-sdlc engine to 0.9.3, or bind "
            "the engine you have: in your own terminal, run this, then review the hooks in /hooks: ",
            None: "the Codex launcher was written by a 0.7 release, which works until 1.0, and the engine is 0.9.1. In your "
            "own terminal, run this, then review the hooks in /hooks: ",
        }
        for version, text in rows.items():
            with self.subTest(version=version):
                self.assertEqual(compat.warning(self.check("codex", version)),
                                 f"zouj-ai-sdlc: warning: {text}{self.repair}\n")  # fmt: skip

    def test_refused_approval(self):
        text = compat.refused(self.check("codex", "0.8.0"), "plan", "0001")
        self.assertEqual(text, (
            "zouj-ai-sdlc gate NOT opened [G-VER-01]. The Codex launcher is 0.8.0 and the engine is 0.9.1, so nothing was "
            f"approved. In your own terminal, run this, then review the hooks in /hooks:\n  {self.repair}\n"
            "Or run `sdlc approve 0001 plan` in a terminal of your own."))  # fmt: skip
        self.assertIn("`sdlc approve NNNN spec`", compat.refused(self.check("codex", "0.8.0"), "spec", None))

    def test_never_offers_upgrade_for_a_launcher(self):
        for version in ("0.8.0", "0.10.0", "0.9.0", None):
            v = self.check("codex", version)
            self.assertNotIn("sdlc upgrade", v.reason + v.they + v.you + v.command)


if __name__ == "__main__":
    unittest.main()
