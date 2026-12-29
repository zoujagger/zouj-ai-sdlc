"""0053 S7 to S10 (AC-2 to AC-4; contracts 5, 6, 9 to 11): the engines record's writer (ADR 0011), and which engine a
`bind`, `repair` or `upgrade` may record. Every test has its own HOME (helpers.HomeIsolation)."""

import os
import stat
import subprocess
import sys
import unittest
from unittest import mock

from helpers import ROOT, HomeIsolation

from sdlc_engine import engine_record, engine_roots

HEADER = engine_roots.HEADER


class RecordCase(HomeIsolation, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.home = str(self.temp_home)
        self.dir = self.temp_home / ".config" / "zouj-ai-sdlc"
        self.record = self.dir / "engines"

    def engine(self, name="one"):
        """An engine directory that exists."""
        path = self.temp_home / "opt" / name / "lib"
        path.mkdir(parents=True, exist_ok=True)
        return str(path)

    def put(self, *lines, mode=0o600, header=HEADER):
        self.dir.mkdir(parents=True, exist_ok=True)
        self.dir.chmod(0o700)
        self.record.write_text("\n".join((header,) + lines) + "\n")
        self.record.chmod(mode)

    def refused(self, rule, *parts, **kw):
        with self.assertRaises(engine_record.RecordRefused) as e:
            engine_record.update(self.home, **kw)
        self.assertEqual(e.exception.rule, rule, str(e.exception))
        for part in parts:
            self.assertIn(part, str(e.exception))
        self.assertNotIn(self.home, str(e.exception))
        return e.exception

    def leftovers(self):
        return [p.name for p in self.dir.glob(".engines-*")]


class Writer(RecordCase):
    """S7: add, keep, bounds, the lock and the atomic rename."""

    def test_creates_with_header(self):
        e = self.engine()
        change = engine_record.update(self.home, add=e)
        self.assertEqual((change.added, change.dropped), ((e,), ()))
        self.assertEqual(self.record.read_text(), f"{HEADER}\n{e}\n")
        self.assertEqual(stat.S_IMODE(self.dir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.record.stat().st_mode), 0o600)
        self.assertEqual(engine_roots.read_record(self.home), (e,))
        self.assertEqual(self.leftovers(), [])

    def test_nothing_to_do_creates_nothing(self):
        self.assertEqual(engine_record.update(self.home, prune=True), ((), ()))
        self.assertFalse((self.temp_home / ".config").exists())

    def test_keeps_lines_and_order(self):
        a, b, e = self.engine("a"), self.engine("b"), self.engine("e")
        self.put("# my engines", a, "", "  ", "# the other", b)
        before = self.record.read_text()
        self.assertEqual(engine_record.update(self.home, add=e).added, (e,))
        self.assertEqual(self.record.read_text(), before + e + "\n")

    def test_no_final_newline(self):
        a, e = self.engine("a"), self.engine("e")
        self.put(a)
        self.record.write_text(f"{HEADER}\n{a}")
        engine_record.update(self.home, add=e)
        self.assertEqual(self.record.read_text(), f"{HEADER}\n{a}\n{e}\n")

    def test_no_duplicate(self):
        e = self.engine()
        self.put(e)
        before = self.record.stat()
        self.assertEqual(engine_record.update(self.home, add=e), ((), ()))
        after = self.record.stat()
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))

    def test_bounds(self):
        fix = ("remove unused lines from","`sdlc repair`")
        self.put(*(f"/opt/e{i}/lib" for i in range(256)))
        before = self.record.read_bytes()
        self.refused("G-FAIL-05", "256 entries", *fix, add=self.engine())
        self.assertEqual(self.record.read_bytes(), before)
        self.put("#" * (engine_roots.MAX_BYTES - len(HEADER) - 12))
        before = self.record.read_bytes()
        self.refused("G-FAIL-05", "64 KiB", *fix, add=self.engine())
        self.assertEqual(self.record.read_bytes(), before)

    def test_unreadable_refused(self):
        e = self.engine()
        target = self.temp_home / "elsewhere"
        target.write_text(HEADER + "\n")

        def link():
            self.record.unlink()
            self.record.symlink_to(target)

        for name, make in (
            ("a symbolic link", link),
            ("group- or world-writable", lambda: self.record.chmod(0o664)),
            ("header", lambda: self.record.write_text("engines\n")),
            ("line 2: not an absolute path", lambda: self.record.write_text(HEADER + "\nrelative/path\n")),
        ):
            with self.subTest(name):
                self.record.unlink(missing_ok=True)
                self.put(e)
                make()
                before = self.record.read_bytes(), os.lstat(self.record).st_mode
                self.refused("G-FAIL-05", "the engines record can't be read", name, "run sdlc repair in your own terminal",
                             add=self.engine("two"))  # fmt: skip
                self.assertEqual((self.record.read_bytes(), os.lstat(self.record).st_mode), before)

    def test_directory_checks(self):
        e = self.engine()
        real = self.temp_home / "real"
        real.mkdir()
        self.dir.parent.mkdir()
        self.dir.symlink_to(real)
        self.refused("G-FAIL-05", "'~/.config/zouj-ai-sdlc'", "a symbolic link", add=e)
        self.assertEqual(list(real.iterdir()), [])
        self.dir.unlink()
        self.dir.write_text("")
        self.refused("G-FAIL-05", "not a directory", add=e)
        self.dir.unlink()
        self.dir.mkdir()
        self.dir.chmod(0o770)
        self.refused("G-FAIL-05", "group- or world-writable", add=e)
        self.dir.chmod(0o700)
        lstat = os.lstat

        def foreign(path, *a, **kw):
            st = lstat(path, *a, **kw)
            if str(path) != str(self.dir):
                return st
            return os.stat_result([st.st_mode, st.st_ino, st.st_dev, st.st_nlink, os.geteuid() + 1, *st[5:]])

        with mock.patch.object(os, "lstat", foreign):
            self.refused("G-FAIL-05", "owned by another user", add=e)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_atomic(self):
        a, e = self.engine("a"), self.engine("e")
        self.put(a)
        before = self.record.read_bytes()
        for name in ("replace", "fsync"):
            with self.subTest(name), mock.patch.object(os, name, side_effect=OSError(28, "No space left on device")):
                with self.assertRaises(OSError):
                    engine_record.update(self.home, add=e)
                self.assertEqual(self.record.read_bytes(), before)
                self.assertEqual(self.leftovers(), [])

    def test_lock(self):
        e = self.engine()
        self.put()
        child = subprocess.Popen(
            [sys.executable, "-I", "-c", "import fcntl, os, sys\n"
             "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT, 0o600)\n"
             "fcntl.flock(fd, fcntl.LOCK_EX)\nprint('held', flush=True)\nsys.stdin.read()", str(self.dir / "engines.lock")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)  # fmt: skip
        try:
            self.assertEqual(child.stdout.readline(), "held\n")
            with mock.patch.object(engine_record, "LOCK_SECONDS", 0.2):
                self.refused("G-FAIL-05", "another sdlc command is writing the engines record", "run the command again",
                             add=e)  # fmt: skip
        finally:
            child.communicate("")
        self.assertEqual(engine_record.update(self.home, add=e).added, (e,))  # released
        self.assertEqual(stat.S_IMODE((self.dir / "engines.lock").stat().st_mode), 0o600)
        with mock.patch.object(engine_record, "fcntl", None):
            self.refused("G-FAIL-05", "can't lock", add=self.engine("two"))

    def test_lock_is_not_followed(self):
        self.put()
        victim = self.temp_home / "victim"
        victim.write_text("keep\n")
        (self.dir / "engines.lock").symlink_to(victim)
        self.refused("G-FAIL-05", "engines.lock", add=self.engine())
        self.assertEqual(victim.read_text(), "keep\n")

    def test_entry_rule(self):
        for bad in ("relative", "/opt/../x", "/opt/a\nb", self.home, "/", "/" + "x" * 4096):
            with self.subTest(bad=bad[:20]):
                self.refused("G-FAIL-05", "can't be recorded", add=bad)
                self.assertFalse(self.record.exists())


class Imports(unittest.TestCase):
    def test_not_loaded_by_hooks(self):
        code = (
            "import sys; sys.path.insert(0, sys.argv[1])\n"
            "from sdlc_engine.adapters import claude_code\n"
            "from sdlc_engine import cli, cli_hooks, guards\n"
            "print([m for m in sys.modules if m.endswith('engine_record')])"
        )
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib")], capture_output=True, text=True)
        self.assertEqual(r.stdout, "[]\n", r.stderr)


if __name__ == "__main__":
    unittest.main()
