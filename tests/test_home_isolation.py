"""0053 S1 (R-19): the suite never reads or writes the developer's own home, and fails when the real engines record
(`~/.config/zouj-ai-sdlc/engines`) changes during a run."""

import os
import pwd
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import helpers
from helpers import HomeIsolation, RepoCase

from sdlc_engine import engine_roots
from sdlc_engine.core import errors


class RepoCaseHome(RepoCase):
    def test_home_is_temporary(self):
        home = Path(os.environ["HOME"])
        self.assertEqual(self.env["HOME"], str(home))
        self.assertEqual(Path.home(), home)
        self.assertNotEqual(home, Path(pwd.getpwuid(os.getuid()).pw_dir))
        self.assertEqual(stat.S_IMODE(home.stat().st_mode), 0o700)

    def test_engine_reads_the_temp_home(self):
        record = Path(engine_roots.record_path(os.environ["HOME"]))
        self.assertFalse(record.is_relative_to(pwd.getpwuid(os.getuid()).pw_dir), "not isolated: nothing is written")
        self.assertEqual(engine_roots.read_record(os.environ["HOME"]), ())
        record.parent.mkdir(parents=True)
        record.write_text(engine_roots.HEADER + "\n/opt/engine/lib\n")
        record.chmod(0o600)
        self.assertEqual(engine_roots.read_record(os.environ["HOME"]), ("/opt/engine/lib",))
        record.write_text("not a record\n")
        with self.assertRaises(errors.EngineRecordUnusable):
            engine_roots.read_record(os.environ["HOME"])

    def test_restored_after(self):
        class Case(RepoCase):
            def runTest(self):
                pass

        before = os.environ["HOME"]
        case = Case()
        case.setUp()
        inside = os.environ["HOME"]
        case.tearDown()
        self.assertNotEqual(inside, before)
        self.assertEqual(os.environ["HOME"], before)
        self.assertFalse(os.path.lexists(inside))


class Snapshot(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "engines"

    def patched(self):
        """The real record's path, and its snapshot, moved to a temp file."""
        return mock.patch.multiple(
            helpers, REAL_RECORD_PATH=str(self.path), REAL_RECORD=helpers.record_snapshot(str(self.path))
        )

    def test_detects_a_change(self):
        with self.patched():
            self.assertFalse(helpers.real_record_changed())
            self.path.write_text("a\n")  # created
            self.assertTrue(helpers.real_record_changed())
        with self.patched():
            self.assertFalse(helpers.real_record_changed())
            self.path.write_text("b\n")  # written
            self.assertTrue(helpers.real_record_changed())
        with self.patched():
            self.path.unlink()  # removed
            self.assertTrue(helpers.real_record_changed())

    def test_a_link_is_not_followed(self):
        target = self.path.with_name("target")
        target.write_text("a\n")
        self.path.symlink_to(target)
        with self.patched():
            target.write_text("longer\n")
            self.assertFalse(helpers.real_record_changed())

    def test_teardown_fails_the_changing_test(self):
        path = self.path

        class Changes(HomeIsolation, unittest.TestCase):
            def runTest(self):
                path.write_text("changed\n")

        class Quiet(HomeIsolation, unittest.TestCase):
            def runTest(self):
                pass

        with self.patched():
            ok, bad = unittest.TestResult(), unittest.TestResult()
            Quiet().run(ok)
            Changes().run(bad)
        self.assertTrue(ok.wasSuccessful(), ok.failures + ok.errors)
        self.assertEqual((len(bad.failures), bad.errors), (1, []))
        self.assertIn("engines record", bad.failures[0][1])


if __name__ == "__main__":
    unittest.main()
