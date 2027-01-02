"""0059 S8 (AC-5, AC-4; R-11, R-12): which engines this machine has and their versions, a launcher whose engine changed
under it, and an engine nothing recorded."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from helpers import PlacedEngine, RepoCase, put_old_launcher
from test_compat_repo import Engines as Repo

from sdlc_engine import _version, compat, engine_record, engine_roots
from test_shell_hooks import AS_ROOT, ROOT_SKIP


def version_file(lib, text):
    package = lib / "sdlc_engine"
    package.mkdir(parents=True, exist_ok=True)
    (package / "_version.py").write_text(text if "\n" in text else f'VERSION = "{text}"\n')
    return lib


def plugin_json(lib, text):
    """What a 0.7 package holds instead."""
    folder = lib / "sdlc_engine" / "resources" / ".claude-plugin"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "plugin.json").write_text(text)
    return lib


class Recorded(Repo):
    def setUp(self):
        super().setUp()
        self.opt = self.temp_home / "opt"

    def put_record(self, *dirs, text=None):
        path = self.temp_home / ".config" / "zouj-ai-sdlc" / "engines"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if text is not None else "".join(f"{d}\n" for d in (engine_roots.HEADER, *dirs)))
        path.chmod(0o644)
        return path

    def doctor(self, version="0.9.0"):
        r = self.sdlc(version, "doctor")
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout


class Engines(Recorded):
    def test_listed_with_directory_and_version(self):
        self.put_record(version_file(self.opt / "a", "0.8.2"), plugin_json(self.opt / "b", '{"version": "0.7.4"}'),
                        self.opt / "gone", self.engine("0.9.0") / "lib")  # fmt: skip
        out = self.doctor()
        for row in (f"  ✓ engine {self.engine('0.9.0') / 'lib'}: 0.9.0 (running, recorded)\n",
                    "  ✓ engine ~/opt/a: 0.8.2 (recorded)\n", "  ✓ engine ~/opt/b: 0.7.4 (recorded)\n",
                    "  ! engine ~/opt/gone: not there (recorded)\n"):  # fmt: skip
            self.assertIn(row, out)

    def test_read_as_text_never_run(self):
        """Flag 7: what is found there is data. Nothing runs, and only what looks like a version is printed."""
        ran = self.temp_home / "ran"
        code = f'open({str(ran)!r}, "w")\nVERSION = "0.8.0"\n'
        cases = {
            "runs code": (code, "0.8.0"),
            "computed": ('VERSION = "0.8" + ".0"\n', None),
            "not a version": ('VERSION = "ok: all good"\n', None),
            "control characters": ('VERSION = "0.8.0\x1b[2K"\n', None),
            "too long": ('VERSION = "0.8.0"\n' + "#" * 70000 + "\n", None),
            "empty": ("\n", None),
        }
        libs = {name: version_file(self.opt / name.replace(" ", "-"), text) for name, (text, _v) in cases.items()}
        link = version_file(self.opt / "link", "0.8.0") / "sdlc_engine" / "_version.py"
        link.unlink()
        link.symlink_to(libs["runs code"] / "sdlc_engine" / "_version.py")
        fifo = version_file(self.opt / "fifo", "0.8.0") / "sdlc_engine" / "_version.py"
        fifo.unlink()
        os.mkfifo(fifo)
        bad = plugin_json(self.opt / "json", "[")
        folder = version_file(self.opt / "folder", "0.8.0") / "sdlc_engine" / "_version.py"
        folder.unlink()
        folder.mkdir()
        self.put_record(*libs.values(), self.opt / "link", self.opt / "fifo", self.opt / "folder", bad)
        out = self.doctor()
        for name, (_text, version) in cases.items():
            mark, said = ("✓", version) if version else ("!", "version unknown")
            self.assertIn(f"  {mark} engine ~/opt/{name.replace(' ', '-')}: {said} (recorded)\n", out)
        for name in ("link", "fifo", "folder", "json"):
            self.assertIn(f"  ! engine ~/opt/{name}: version unknown (recorded)\n", out)
        self.assertFalse(ran.exists())
        self.assertNotIn("\x1b", out)

    def test_without_a_record_or_a_repository(self):
        shutil.rmtree(self.root / ".aiops")
        self.assertIn(f"  ✓ engine {self.engine('0.9.0') / 'lib'}: 0.9.0 (running)\n", self.doctor())

    def test_unreadable_record(self):
        self.put_record(text="relative/path\n")
        r = self.sdlc("0.9.0", "doctor")
        self.assertIn("  ✗ ~/.config/zouj-ai-sdlc/engines can't be read", r.stdout)
        self.assertIn("so every guarded call is blocked", r.stdout)
        self.assertEqual(r.returncode, 1)


class Unrecorded(Recorded):
    SAID = "isn't in ~/.config/zouj-ai-sdlc/engines"

    def assertWarns(self, warns, version="0.9.0"):
        self.assertEqual(self.SAID in self.doctor(version), warns)
        r = self.sdlc(version, "approve", "0001", "plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("status: Approved", (self.d / "plan.md").read_text())
        self.assertEqual(f"zouj-ai-sdlc: warning: the engine that ran this ({self.engine(version) / 'lib'} {version}) "
                         f"{self.SAID}" in r.stderr, warns, r.stderr)  # fmt: skip
        if not warns:
            self.assertEqual(r.stderr, "")

    def test_another_engine_is_recorded(self):
        self.put_record(version_file(self.opt / "a", "0.9.0"))
        self.assertWarns(True)

    def test_recorded_empty_or_absent(self):
        self.assertWarns(False)
        for dirs in ((), (self.engine("0.9.0") / "lib",)):
            with self.subTest(dirs):
                self.put_record(*dirs)
                self.assertWarns(False)
        with self.subTest("through a link"):
            (self.temp_home / "link").symlink_to(self.engine("0.9.0"))
            self.put_record(self.temp_home / "link" / "lib")
            self.assertWarns(False)

    def test_claude_code_plugin_folder(self):
        """Protected by the guards already, and never recorded: no `sdlc bind` runs from it for Claude Code."""
        self.put_record(version_file(self.opt / "a", "0.9.0"))
        top = self.temp_home / ".claude" / "plugins" / "cache" / "zouj" / "0.9.0"
        shutil.copytree(self.engine("0.9.0"), top)
        r = subprocess.run([sys.executable, "-I", str(top / "bin" / "sdlc"), "doctor"], cwd=self.root, env=self.env,
                           capture_output=True, text=True, timeout=60)  # fmt: skip
        self.assertIn(": 0.9.0 (running)", r.stdout)
        self.assertNotIn(self.SAID, r.stdout)


class Launchers(PlacedEngine, RepoCase):
    """A launcher passes the version it was bound at, and the engine in its directory may be another one since."""

    def setUp(self):
        super().setUp()
        self.lib = version_file(self.temp_home / "opt" / "lib", "1.2.3")
        engine = engine_record.Engine("/usr/bin/python3", str(self.lib), "1.2.3")
        patch = mock.patch.object(engine_record, "running", lambda: engine)
        patch.start()
        self.addCleanup(patch.stop)
        for harness in ("codex", "opencode"):
            self.assertEqual(self.run_sdlc("bind", harness).returncode, 0)

    def rows(self, command="doctor"):
        r = self.run_sdlc(command)
        return r, [ln for ln in r.stdout.splitlines() if "-hook.sh: " in ln]

    def test_upgraded_in_place(self):
        r, rows = self.rows()
        self.assertEqual([ln[:3] for ln in rows], ["  ✓"] * 2, rows)
        self.assertIn("  ✓ engine ~/opt/lib: 1.2.3 (recorded, codex launcher, opencode launcher)\n", r.stdout)
        for version in ("1.3.0", "2.0.0", "1.1.9"):
            with self.subTest(version):
                version_file(self.lib, version)
                r, rows = self.rows()
                self.assertEqual(r.returncode, 1)
                for harness, row in zip(("codex", "opencode"), rows):
                    self.assertEqual(row, f"  ✗ {harness} launcher .{harness}/sdlc-hook.sh: is from 1.2.3 and the engine "
                                          f"in ~/opt/lib is now {version}, so every guarded call is blocked: run sdlc repair")
                self.assertEqual(len([ln for ln in self.rows("status")[1] if ln.startswith("! ")]), 2)

    def test_patch_difference_warns(self):
        version_file(self.lib, "1.2.4")
        r, rows = self.rows()
        self.assertEqual(rows, [f"  ! {h} launcher .{h}/sdlc-hook.sh: is from 1.2.3 and the engine in ~/opt/lib is now "
                                "1.2.4: run sdlc repair" for h in ("codex", "opencode")])  # fmt: skip

    def test_gone_back_to_a_0_7_package(self):
        (self.lib / "sdlc_engine" / "_version.py").unlink()
        plugin_json(self.lib, json.dumps({"version": "0.7.4"}))
        self.assertIn("is now 0.7.4, so every guarded call is blocked", self.rows()[1][0])

    def test_version_that_cannot_be_read(self):
        version_file(self.lib, "\n")
        for row in self.rows()[1]:
            self.assertTrue(row.startswith("  ! "), row)
            self.assertIn("is from 1.2.3 and the version of the engine in ~/opt/lib can't be read", row)

    @unittest.skipIf(AS_ROOT, ROOT_SKIP)
    def test_bound_launcher_that_cannot_be_read(self):
        """Round 2: recorded in the ledger, which is the usual case."""
        (self.root / ".codex" / "sdlc-hook.sh").chmod(0)
        for command in ("doctor", "status"):
            self.assertIn("codex launcher .codex/sdlc-hook.sh: changed since the engine wrote it", self.rows(command)[1][0])

    def test_launcher_behind_a_link(self):
        (self.root / ".codex").rename(self.root / "real")
        (self.root / ".codex").symlink_to("real")
        line, = compat.bound_lines(self.root)
        self.assertEqual(line, "codex launcher .codex/sdlc-hook.sh: it or its folder is a link, so its version isn't read")
        (self.root / "real" / "sdlc-hook.sh").unlink()
        self.assertEqual(compat.bound_lines(self.root), [])  # no launcher, nothing to say (round 3)

    def test_terminal_says_it_and_approves(self):
        """R-11: `sdlc approve` prints the mismatch of a bound launcher too."""
        version_file(self.lib, "1.3.0")
        from helpers import INTENT

        self.write("intent", INTENT)
        r = self.run_sdlc("approve", "0001", "intent")
        self.assertEqual(r.returncode, 0, r.stderr)
        for harness in ("codex", "opencode"):
            self.assertIn(f"zouj-ai-sdlc: warning: {harness} launcher .{harness}/sdlc-hook.sh: is from 1.2.3 and the engine "
                          "in ~/opt/lib is now 1.3.0", r.stderr)  # fmt: skip


class OtherLaunchers(Recorded):
    """Review round 1 (M-2, R-11): launchers that record no engine, or can't be read."""

    def put(self, harness, text=None):
        put_old_launcher(self.root, harness)
        path = self.root / f".{harness}" / "sdlc-hook.sh"
        if text:
            path.write_text(text)
        return path

    def approve(self, kind="plan"):
        if kind != "plan":
            return super().approve(kind)
        r = self.sdlc("0.9.0", "approve", "0001", "plan")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr

    def test_terminal_names_every_mismatch(self):
        self.put("codex")
        self.put("opencode", "#!/bin/sh\nexit 0\n")
        said = self.approve()
        self.assertIn("zouj-ai-sdlc: warning: the Codex launcher was written by a 0.7 release, which works until 1.0, and the "
                      "engine is 0.9.0. In your own terminal, run this", said)  # fmt: skip
        self.assertIn("zouj-ai-sdlc: warning: the OpenCode launcher names no version and isn't one a 0.7 release wrote, and the "
                      "engine is 0.9.0, so every guarded call is blocked.", said)  # fmt: skip

    def test_launcher_that_cannot_be_read(self):
        path = self.put("codex")
        for what in ("mode 000", "a directory"):
            with self.subTest(what):
                if what == "mode 000":
                    if not os.geteuid():
                        continue
                    path.chmod(0)
                else:
                    path.unlink()
                    path.mkdir()
                r = self.sdlc("0.9.0", "doctor")
                self.assertEqual(r.stderr, "")
                self.assertIn("\ndoctor: ", r.stdout)
                self.assertIn("  ! the Codex launcher names no version", r.stdout)  # no ledger names it (round 2)
        self.assertIn("the Codex launcher names no version", self.approve())


class Text(unittest.TestCase):
    def test_this_checkout(self):
        from helpers import ROOT

        self.assertEqual(compat.version_in(str(ROOT / "lib")), _version.VERSION)
        self.assertEqual(compat.version_in("/nowhere"), "")


if __name__ == "__main__":
    unittest.main()
