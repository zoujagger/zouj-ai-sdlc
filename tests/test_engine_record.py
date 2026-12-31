"""0053 S7 to S10 (AC-2 to AC-4; contracts 5, 6, 9 to 11): the engines record's writer (ADR 0011), and which engine a
`bind`, `repair` or `upgrade` may record. Every test has its own HOME (helpers.HomeIsolation)."""

import os
import shlex
import shutil
import stat
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT, HomeIsolation

from sdlc_engine import approvals, engine_record, engine_roots, lifecycle

HEADER = engine_roots.HEADER
RUN = f"-I -c '{engine_record.USER_SITE_ENTRY}'"  # the printed command, between the interpreter and the engine (0055)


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

    def test_report_gives_the_records_own_way_out(self):
        """0053 review round 5: `sdlc repair` can't free a full record whose engines all exist."""
        self.put(*(f"/opt/e{i}/lib" for i in range(256)))
        said = []
        self.assertEqual(engine_record.report_update(self.home, said.append, said.append, "done", add=self.engine()), 1)
        self.assertIn("remove unused lines from", said[-1])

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

    def test_the_directorys_fsync_may_fail(self):
        """Review round 7: the record is written by then (some network homes refuse it), so nothing is undone."""
        e, real = self.engine("e"), os.fsync

        def fsync(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode):
                raise OSError(22, "Invalid argument")
            real(fd)

        with mock.patch.object(os, "fsync", fsync):
            self.assertEqual(engine_record.update(self.home, add=e).added, (e,))
        self.assertEqual(engine_roots.read_record(self.home), (e,))
        self.record.chmod(0o666)
        with mock.patch.object(os, "fsync", fsync):
            self.assertEqual(engine_record.repair(self.home).engines, (e,))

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


class Prune(RecordCase):
    """S8: entries whose directory is gone; anything else is kept."""

    def test_gone_dropped(self):
        kept, gone = self.engine("kept"), str(self.temp_home / "gone" / "lib")
        blocker = self.temp_home / "file"
        blocker.write_text("")
        under = str(blocker / "lib")  # its parent is a file: NotADirectoryError
        self.put("# mine", gone, kept, under)
        change = engine_record.update(self.home, prune=True)
        self.assertEqual(change, ((), (gone, under)))
        self.assertEqual(self.record.read_text(), f"{HEADER}\n# mine\n{kept}\n")

    def test_add_and_prune(self):
        gone, e = str(self.temp_home / "gone"), self.engine()
        self.put(gone)
        self.assertEqual(engine_record.update(self.home, add=e, prune=True), ((e,), (gone,)))
        self.assertEqual(engine_roots.read_record(self.home), (e,))

    def test_not_pruned_unless_asked(self):
        gone, e = str(self.temp_home / "gone"), self.engine()
        self.put(gone)
        engine_record.update(self.home, add=e)
        self.assertEqual(engine_roots.read_record(self.home), (gone, e))

    def test_errors_keep(self):
        a = self.engine("a")
        self.put(a)
        lstat = os.lstat

        def denied(path, *args, **kw):
            if str(path) == a:
                raise PermissionError(13, "Permission denied")
            return lstat(path, *args, **kw)

        with mock.patch.object(os, "lstat", denied):
            self.assertEqual(engine_record.update(self.home, prune=True), ((), ()))
        self.assertEqual(engine_roots.read_record(self.home), (a,))

    def test_never_deletes_the_file(self):
        self.put(str(self.temp_home / "gone"))
        engine_record.update(self.home, prune=True)
        self.assertEqual(self.record.read_text(), HEADER + "\n")
        self.assertEqual(engine_roots.read_record(self.home), ())

    def test_report(self):
        e, gone = self.engine(), str(self.temp_home / "gone")
        lines = engine_record.change_lines(engine_record.Change((e,), (gone,)), self.home)
        self.assertEqual(lines, [
            "Engines record (~/.config/zouj-ai-sdlc/engines): added ~/opt/one/lib.",
            "Engines record (~/.config/zouj-ai-sdlc/engines): dropped ~/gone (its directory is gone).",
        ])  # fmt: skip
        self.assertEqual(engine_record.change_lines(engine_record.Change((), ()), self.home), [])


class Repair(RecordCase):
    """S8: an unreadable record is moved aside unchanged, and what can be saved of it is written anew."""

    def backup(self, suffix=""):
        return self.dir / f"engines.bak{suffix}"

    def test_backup_and_salvage(self):
        kept, gone = self.engine("kept"), str(self.temp_home / "gone")
        self.put("# mine", "not/absolute", kept, gone, mode=0o666)
        old = self.record.read_bytes()
        report = engine_record.repair(self.home)
        self.assertEqual(self.backup().read_bytes(), old)
        self.assertEqual(stat.S_IMODE(self.backup().stat().st_mode), 0o600)
        self.assertEqual(self.record.read_text(), f"{HEADER}\n{kept}\n")
        self.assertEqual(stat.S_IMODE(self.record.stat().st_mode), 0o600)
        self.assertEqual(engine_roots.read_record(self.home), (kept,))
        self.assertEqual(
            report.text(self.home),
            "Backed up the unreadable engines record (group- or world-writable) to ~/.config/zouj-ai-sdlc/engines.bak; "
            "wrote a new record with 1 engine. Dropped lines: 3 (not an absolute path), 5 (directory gone).",
        )

    def test_link_moved_not_followed(self):
        target = self.temp_home / "elsewhere"
        target.write_text(f"{HEADER}\n{self.engine()}\n")
        target.chmod(0o644)
        self.dir.mkdir(parents=True, mode=0o700)
        self.record.symlink_to(target)
        before = target.read_bytes(), target.stat().st_mode
        report = engine_record.repair(self.home)
        self.assertTrue(self.backup().is_symlink())
        self.assertEqual((target.read_bytes(), target.stat().st_mode), before)
        self.assertFalse(self.record.is_symlink())
        self.assertEqual(self.record.read_text(), HEADER + "\n")  # nothing salvaged through it
        self.assertIn("with 0 engines.", report.text(self.home))
        self.assertNotIn("Dropped", report.text(self.home))

    def test_numbered_backups(self):
        self.put("bad")
        self.backup().write_text("first\n")
        report = engine_record.repair(self.home)
        self.assertEqual(report.backup, str(self.backup(".1")))
        self.assertEqual(self.backup().read_text(), "first\n")
        for n in range(2, 10):
            self.backup(f".{n}").symlink_to("/nonexistent")  # lexists: a dangling link is taken too
        self.put("bad")
        before = self.record.read_bytes()
        with self.assertRaises(engine_record.RecordRefused) as e:
            engine_record.repair(self.home)
        for part in ("engines.bak", "engines.bak.9", "remove"):
            self.assertIn(part, str(e.exception))
        self.assertEqual(self.record.read_bytes(), before)

    def test_adds_the_running_engine(self):
        kept, e = self.engine("kept"), self.engine("e")
        self.put(kept, mode=0o666)
        self.assertEqual(engine_record.repair(self.home, add=e).engines, (kept, e))
        self.assertEqual(engine_roots.read_record(self.home), (kept, e))
        self.record.chmod(0o666)
        self.assertEqual(engine_record.repair(self.home, add=e).engines, (kept, e))  # already there

    def test_readable_is_untouched(self):
        self.assertIsNone(engine_record.repair(self.home))  # absent
        self.assertFalse((self.temp_home / ".config").exists())
        self.put(self.engine())
        before = self.record.stat()
        self.assertIsNone(engine_record.repair(self.home, add=self.engine("two")))
        after = self.record.stat()
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))
        self.assertFalse(self.backup().exists())

    def test_non_utf8_and_oversize(self):
        a, b = self.engine("a"), self.engine("b")
        self.put()
        self.record.write_bytes(f"{HEADER}\n{a}\n".encode() + b"/opt/\xff\n" + f"{b}\n".encode())
        report = engine_record.repair(self.home)
        self.assertEqual(report.engines, (a, b))
        self.assertIn("Dropped lines: 3 (not UTF-8).", report.text(self.home))
        filler = "#" * 1000 + "\n"
        self.put()
        self.record.write_text(f"{HEADER}\n{a}\n" + filler * 70 + f"{b}\n")  # b is past the first 64 KiB
        report = engine_record.repair(self.home)
        self.assertEqual(report.engines, (a,))
        self.assertIn("(over 64 KiB)", report.text(self.home))

    def test_another_header(self):
        a = self.engine("a")
        self.put(a, header="zouj-ai-sdlc-engines 2")
        report = engine_record.repair(self.home)
        self.assertEqual(report.engines, (a,))
        self.assertIn("Dropped lines: 1 (not an absolute path).", report.text(self.home))

    def test_failure_puts_the_record_back(self):
        self.put("bad")
        before = self.record.read_bytes()
        with mock.patch.object(os, "replace", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(OSError):
                engine_record.repair(self.home)
        self.assertEqual(self.record.read_bytes(), before)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["engines", "engines.lock"])


class Location(RecordCase):
    """S9: contract 5's checks before anything is written. The fixture trees sit under a temp directory, which the real
    checks refuse, so `_scratch_roots` and `_ancestors` are patched in-process: the test's base counts as outside every
    temp directory and the walk up stops there. test_unpatched_* runs the real ones."""

    def setUp(self):
        super().setUp()
        self.base = self.temp_home
        self.user = self.dir_at("home/me")  # HOME for these checks
        self.repo = self.dir_at("home/me/repo")
        self.good = self.make("srv/eng")
        self.patch("_scratch_roots", lambda: ())
        self.patch("_ancestors", self.walk)
        self.patch("_account_home", lambda: self.user)
        self.patch("_prefixes", lambda: ("/usr", "/usr"))  # not the test runner's own

    def patch(self, name, value):
        p = mock.patch.object(engine_record, name, value)
        p.start()
        self.addCleanup(p.stop)

    def walk(self, path):
        out = [path]
        while out[-1] not in (str(self.base), "/"):
            out.append(os.path.dirname(out[-1]))
        return out

    def dir_at(self, rel):
        d = self.base / rel
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    def make(self, rel, version="1.2.3"):
        """An engine installed as a virtualenv: <rel>/lib and <rel>/bin/python."""
        lib, py = self.dir_at(rel + "/lib"), self.dir_at(rel + "/bin") + "/python"
        with open(py, "w") as f:
            f.write("#!/bin/sh\n")
        return engine_record.Engine(py, lib, version)

    def problems(self, engine=None, root=None):
        return engine_record.location_problems(engine or self.good, root or self.repo, self.user)

    def reasons(self, engine=None, **kw):
        return [(what, reason) for what, _path, reason in self.problems(engine, **kw)]

    def assertProblem(self, engine, what, *parts):
        got = self.reasons(engine)
        self.assertTrue(got, "accepted")
        self.assertEqual(got[0][0], what, got)
        for part in parts:
            self.assertIn(part, got[0][1])

    def test_good_engine(self):
        self.assertEqual(self.problems(), [])

    def test_inside_the_bound_repo(self):
        inside = self.make("home/me/repo/.venv")
        self.assertProblem(inside, "engine", "inside the project root '~/repo', which the agent can change")
        self.assertProblem(self.good._replace(py=inside.py), "interpreter", "inside the project root '~/repo'")
        into = self.dir_at("srv/links") + "/python"  # outside as written, inside as resolved
        os.symlink(inside.py, into)
        self.assertProblem(self.good._replace(py=into), "interpreter", "inside the project root")
        out = self.repo + "/python"  # inside as written, outside as resolved
        os.symlink(self.good.py, out)
        self.assertProblem(self.good._replace(py=out), "interpreter", "inside the project root")
        link = str(self.base / "repo-link")
        os.symlink(self.repo, link)
        self.assertTrue(self.problems(inside, root=link))

    def test_below_a_git_ancestor(self):
        other = self.make("srv/work/tree/.venv")
        self.assertEqual(self.reasons(other), [])
        os.mkdir(self.base / "srv/work/.git")
        self.assertProblem(other, "engine", "inside the project root")
        os.rmdir(self.base / "srv/work/.git")
        (self.base / "srv/work/tree/.git").write_text("gitdir: /x\n")  # a worktree or a submodule
        self.assertProblem(other, "engine", "inside the project root")
        # home, and anything above it, is no project
        for rel in ("home/me/.git", "home/.git", ".git"):
            os.mkdir(self.base / rel)
        self.assertEqual(self.reasons(self.make("home/me/tools/eng")), [])

    def test_world_or_group_writable(self):
        e, parent = self.good, self.base / "srv"
        for mode in (0o777, 0o1777, 0o757):
            parent.chmod(mode)
            with self.subTest(oct(mode)):
                self.assertProblem(e, "engine", "in a directory others can write ('", "srv')")
        parent.chmod(0o775)
        with mock.patch.object(engine_record, "_private_group", lambda gid: False):
            self.assertProblem(e, "engine", "in a directory others can write")
        with mock.patch.object(engine_record, "_private_group", lambda gid: True):
            self.assertEqual(self.reasons(e), [])
        parent.chmod(0o755)
        real = os.stat

        def foreign(path, *a, **kw):
            st = real(path, *a, **kw)
            if str(path) != str(parent):
                return st
            return os.stat_result([st.st_mode, st.st_ino, st.st_dev, st.st_nlink, os.geteuid() + 1, *st[5:]])

        with mock.patch.object(os, "stat", foreign):
            self.assertProblem(e, "engine", "in a directory others can write")

    def brew(self):
        """A Homebrew-like prefix: a git checkout its installer owns, its directories writable by a group. The formula's
        engine is in Cellar, its python also at opt/, a link."""
        prefix = self.base / "opt/homebrew"
        e = self.make("opt/homebrew/Cellar/zouj/1.0/libexec")
        (prefix / ".git").mkdir()
        (prefix / "opt").mkdir()
        (prefix / "opt/zouj").symlink_to(prefix / "Cellar/zouj/1.0")
        for d in (prefix, prefix / "Cellar", prefix / "Cellar/zouj", prefix / "opt"):
            d.chmod(0o775)
        self.patch("HOMEBREW", (str(prefix),))
        self.patch("_private_group", lambda gid: False)
        return prefix, e._replace(py=str(prefix / "opt/zouj/libexec/bin/python"))

    def test_homebrew_exception(self):
        """0053 review C-1, the human's decision: Homebrew's own checkout and, on a Mac, its `admin` group."""
        prefix, e = self.brew()
        self.patch("_mac_admin_group", lambda gid: False)
        self.assertProblem(e, "engine", "in a directory others can write", "homebrew")  # another group: as before
        self.patch("_mac_admin_group", lambda gid: True)
        self.assertEqual(self.reasons(e), [])
        self.patch("_prefixes", lambda: (os.path.dirname(e.lib), "/x"))
        self.assertEqual(engine_record.placement(e, self.user, ()), "static")
        for what, change, undo in (
            ("world-writable", lambda: (prefix / "Cellar").chmod(0o777), lambda: (prefix / "Cellar").chmod(0o775)),
            ("admin above the prefix", lambda: prefix.parent.chmod(0o775), lambda: prefix.parent.chmod(0o755)),
        ):
            with self.subTest(what):
                change()
                self.assertProblem(e, "engine", "in a directory others can write")
                undo()
        for where in ("Cellar/zouj", "Cellar/zouj/1.0/libexec/lib"):  # a checkout below the tool's own is a project
            with self.subTest(where):
                (prefix / where / ".git").mkdir()
                self.assertProblem(e, "engine", "inside the project root")
                (prefix / where / ".git").rmdir()
        (prefix.parent / ".git").mkdir()  # and so is one above it
        self.assertProblem(e, "engine", "inside the project root")
        (prefix.parent / ".git").rmdir()
        self.assertTrue(self.problems(e, root=str(prefix)))  # the bound repository itself, never excepted
        out = self.make("srv/admin")  # the group and the checkout count for nothing elsewhere
        (self.base / "srv/admin").chmod(0o775)
        self.assertProblem(out, "engine", "in a directory others can write")
        real = os.stat

        def foreign(path, *a, **kw):
            st = real(path, *a, **kw)
            if str(path) != str(prefix):
                return st
            return os.stat_result([st.st_mode, st.st_ino, st.st_dev, st.st_nlink, os.geteuid() + 1, *st[5:]])

        with mock.patch.object(os, "stat", foreign):  # another account's Homebrew
            self.assertProblem(e, "engine", "in a directory others can write")

    def test_pyenv_exception(self):
        self.patch("_account_home", lambda: self.user)
        self.patch("_private_group", lambda gid: False)
        self.patch("_mac_admin_group", lambda gid: True)
        e = self.make("home/me/.pyenv/versions/3.12.1")
        pyenv = self.base / "home/me/.pyenv"
        (pyenv / ".git").mkdir()
        self.assertEqual(self.reasons(e), [])
        self.assertEqual(self.reasons(self.good._replace(py=e.py)), [])  # a virtualenv on a pyenv python
        self.patch("_prefixes", lambda: (os.path.dirname(e.lib), "/x"))
        self.assertEqual(engine_record.placement(e, self.user, ()), "static")
        self.assertProblem(self.make("home/me/.pyenv/plugins/x"), "engine", "inside the project root")
        (pyenv / "versions").chmod(0o775)  # the group exception is Homebrew's only
        self.assertProblem(e, "engine", "in a directory others can write")
        (pyenv / "versions").chmod(0o755)
        (pyenv / "versions/3.12.1/.git").mkdir()
        self.assertProblem(e, "engine", "inside the project root")
        (pyenv / "versions/3.12.1/.git").rmdir()
        self.patch("_account_home", lambda: "/home/someone-else")  # $HOME alone doesn't make it standard
        self.assertProblem(e, "engine", "inside the project root")

    def test_mac_admin_group(self):
        import types

        for platform, name, want in (("darwin", "admin", True), ("darwin", "staff", False), ("linux", "admin", False)):
            with self.subTest(platform=platform, name=name), mock.patch.object(sys, "platform", platform), \
                    mock.patch("grp.getgrgid", lambda g, name=name: types.SimpleNamespace(gr_name=name, gr_mem=[])):  # fmt: skip
                self.assertIs(engine_record._mac_admin_group(80), want)
        with mock.patch.object(sys, "platform", "darwin"), mock.patch("grp.getgrgid", side_effect=KeyError):
            self.assertIs(engine_record._mac_admin_group(80), False)

    def test_another_home_exempts_nothing(self):
        """0053 review round 2, S-1: `$HOME` is the caller's to choose, so only the account's own home is no project."""
        inside = self.make("home/me/work/tree/.venv")
        (self.base / "home/me/work/.git").mkdir()
        below = self.dir_at("home/me/work/h")
        self.assertProblem(inside, "engine", "inside the project root")
        for root in (self.repo, str(self.base / "home/me/work")):
            got = engine_record.location_problems(inside, root, below)
            self.assertTrue(got and "inside the project root" in got[0][2], got)

    def test_its_environment(self):
        """0053 review round 3: what a guard call refuses (`engine_roots.location_problem`), bind refuses too."""
        inside = self.dir_at("home/me/repo/py")
        for prefixes in ((inside, "/usr"), ("/usr", inside)):
            with self.subTest(prefixes), mock.patch.object(engine_record, "_prefixes", lambda p=prefixes: p):
                self.assertProblem(self.good, "interpreter", "inside the project root")

    def test_a_base_installation_others_can_write(self):
        """0053 review round 4: a copied virtualenv python runs its base installation's modules."""
        base = self.dir_at("shared/py312")
        self.patch("_prefixes", lambda: (os.path.dirname(self.good.lib), base))
        self.assertEqual(self.reasons(), [])
        os.chmod(base, 0o777)
        self.assertProblem(self.good, "interpreter", "in a directory others can write", "py312")

    def test_a_worktree_in_place_of_homebrew(self):
        """0053 review round 4: Homebrew's own `.git` is a directory; a worktree's or a submodule's is a file."""
        prefix, e = self.brew()
        self.patch("_mac_admin_group", lambda gid: True)
        self.assertEqual(self.reasons(e), [])
        (prefix / ".git").rmdir()
        (prefix / ".git").write_text("gitdir: /x\n")
        self.assertProblem(e, "engine", "inside the project root")

    def test_private_group(self):
        import types

        me = types.SimpleNamespace(pw_name="me", pw_gid=1234)
        for name, members, gid, want in (("me", [], 1234, True), ("me", ["me"], 1234, True), ("me", ["x"], 1234, False),
                                         ("staff", [], 1234, False), ("me", [], 50, False)):  # fmt: skip
            with self.subTest(name=name, members=members, gid=gid), \
                    mock.patch("pwd.getpwuid", lambda uid: me), \
                    mock.patch("grp.getgrgid", lambda g: types.SimpleNamespace(gr_name=name, gr_mem=members)):  # fmt: skip
                self.assertIs(engine_record._private_group(gid), want)
        with mock.patch("grp.getgrgid", side_effect=KeyError):
            self.assertIs(engine_record._private_group(1234), False)

    def test_interpreter_directory_writable(self):
        e = self.make("srv/other")
        (self.base / "srv/other/bin").chmod(0o777)
        self.assertProblem(self.good._replace(py=e.py), "interpreter", "in a directory others can write", "/bin')")

    def test_unquotable(self):
        for ch, shown in (("'", "'"), ('"', '"'), ("\\", "\\"), ("`", "`"), ("$", "$"), ("\n", "a control character"),
                          ("\x7f", "a control character"), ("\udcff", "bytes that aren't UTF-8")):  # fmt: skip
            with self.subTest(ch=ch):
                got = engine_record._unquotable(f"/opt/a{ch}b/lib")
                self.assertIn("a path the launcher can't quote (it holds " + shown, got)
        self.assertIn("4,095 bytes", engine_record._unquotable("/" + "x" * 4095))
        self.assertIn("not a normal", engine_record._unquotable("/opt/../x"))
        self.assertIn("not a normal", engine_record._unquotable("opt/x"))
        for ok in ("/opt/my engines/lib", "/opt/é/lib", "/" + "x" * 4094):
            self.assertEqual(engine_record._unquotable(ok), "")
        self.assertProblem(self.make("srv/it's"), "engine", "can't quote")
        self.assertEqual(self.reasons(self.make("srv/a é")), [])

    def test_version(self):
        for bad in ("1.0", "", "1.0.0;x", "1.0.0 ", "1.0.0\n", "v1.0.0", "1.0.0" + "a" * 33):
            with self.subTest(bad=bad):
                self.assertProblem(self.good._replace(version=bad), "version", "can't quote")
        for ok in ("0.7.4", "0.8.0rc1", "1.0.0+local.2"):
            self.assertEqual(self.reasons(self.good._replace(version=ok)), [])

    def test_too_wide(self):
        for lib in ("/", self.user, os.path.dirname(self.user)):
            with self.subTest(lib=lib):
                self.assertProblem(self.good._replace(lib=lib), "engine", "home directory")

    def test_message(self):
        inside = self.make("home/me/repo/.venv")
        want = (
            "sdlc bind codex refused [G-FAIL-07]: the engine directory '~/repo/.venv/lib' is inside the project root "
            "'~/repo', which the agent can change.\n"
            "Procedure: install the engine outside every project and temporary directory (uv tool install zouj-ai-sdlc, "
            "pipx install zouj-ai-sdlc, Homebrew, or a virtualenv in a directory only you can write), then run sdlc "
            "bind codex from it in your own terminal. (details: sdlc why G-FAIL-07)"
        )
        problem = self.problems(inside)[0]
        self.assertEqual(engine_record.location_refusal("bind codex", problem, self.user), want)
        problem = self.problems(self.good._replace(py=inside.py))[0]
        text = engine_record.location_refusal("repair", problem, self.user)
        self.assertTrue(text.startswith("sdlc repair refused [G-FAIL-07]: the engine's interpreter '~/repo/.venv/bin"), text)
        self.assertIn("then run sdlc repair from it", text)

    def test_scratch_lexical(self):
        mock.patch.stopall()
        for d in ("/tmp", "/var/tmp", "/dev/shm", __import__("tempfile").gettempdir()):
            with self.subTest(d), mock.patch.object(engine_record, "_others_can_write", lambda *a: False):  # by name
                e = engine_record.Engine("/usr/bin/python3", d + "/x/lib", "1.2.3")
                got = engine_record.location_problems(e, "/nonexistent-repo", "/home/nobody-here")
                self.assertEqual(got[0][0], "engine")
                self.assertIn("in a directory others can write", got[0][2])

    def test_linked_scratch_root(self):
        """0053 review: macOS's TMPDIR is behind a link (/var to /private/var)."""
        mock.patch.stopall()
        real = self.dir_at("private/tmp")
        link = self.temp_home / "var"
        link.symlink_to(self.temp_home / "private")
        with mock.patch("tempfile.gettempdir", lambda: str(link / "tmp")):
            self.assertIn(str(real), engine_record._scratch_roots())
            self.assertIn(str(link / "tmp"), engine_record._scratch_roots())

    def test_unpatched_refuses_temp_and_checkout(self):
        mock.patch.stopall()
        home = str(self.dir_at("home/other"))
        checkout = engine_record.Engine("/usr/bin/python3", str(ROOT / "lib"), "1.2.3")
        got = engine_record.location_problems(checkout, "/nonexistent-repo", home)
        self.assertIn("inside the project root", got[0][2])
        copy = engine_record.Engine("/usr/bin/python3", self.good.lib, "1.2.3")
        self.assertTrue(engine_record.location_problems(copy, "/nonexistent-repo", home))


class Placement(RecordCase):
    """S10: which engines are recorded without asking (contract 6)."""

    def setUp(self):
        super().setUp()
        self.prefixes = ("/usr", "/usr")
        for name, value in (("_account_home", lambda: self.home), ("_prefixes", lambda: self.prefixes)):
            p = mock.patch.object(engine_record, name, value)
            p.start()
            self.addCleanup(p.stop)

    def place(self, lib, recorded=(), py="/usr/bin/python3"):
        return engine_record.placement(engine_record.Engine(py, str(lib), "1.2.3"), self.home, recorded)

    def test_the_interpreter_counts_too(self):
        """0053 review M-1: a genuine engine run by an interpreter the agent made is no toolchain's."""
        site, uv = "lib/python3.12/site-packages", f"{self.home}/.local/share/uv"
        tool, evil, venv = f"{uv}/tools/zouj-ai-sdlc", f"{self.home}/evil", f"{self.home}/venv"
        base = f"{uv}/python/cpython-3.12"
        one = f"{venv}/{site}"
        for name, py, prefixes, lib, recorded, want in (
            ("uv's own", f"{tool}/bin/python", (tool, base), f"{tool}/{site}", (), "static"),
            ("the system's", "/usr/bin/python3", ("/usr", "/usr"), f"{tool}/{site}", (), "static"),
            ("a foreign virtualenv", f"{evil}/bin/python", (evil, base), f"{tool}/{site}", (), "interpreter"),
            ("one on the system's python", f"{evil}/bin/python", (evil, "/usr"), f"{tool}/{site}", (), "interpreter"),
            ("a link to the system's python", f"{evil}/python", ("/usr", "/usr"), f"{tool}/{site}", (), "interpreter"),
            ("its prefix alone", f"{evil}/bin/python", (tool, base), f"{tool}/{site}", (), "interpreter"),
            ("recorded, its own", f"{venv}/bin/python", (venv, "/usr"), one, (one,), "recorded"),
            ("recorded, the system's", "/usr/bin/python3", ("/usr", "/usr"), one, (one,), "recorded"),
            ("recorded, a foreign one", f"{evil}/bin/python", (evil, "/usr"), one, (one,), "interpreter"),
            ("not recorded", f"{venv}/bin/python", (venv, "/usr"), one, (), "unplaced"),
            # review round 7: a virtualenv made around the recorded one holds it, but isn't its own
            ("recorded, one around it", f"{self.home}/v/bin/python", (f"{self.home}/v", "/usr"),
             f"{self.home}/v/sdlc/{site}", (f"{self.home}/v/sdlc/{site}",), "interpreter"),
        ):  # fmt: skip
            with self.subTest(name):
                self.prefixes = prefixes
                self.assertEqual(self.place(lib, recorded, py), want)

    def test_static(self):
        site = "lib/python3.12/site-packages"
        for lib in (f"{self.home}/.local/share/uv/tools/zouj-ai-sdlc/{site}", f"{self.home}/.pyenv/versions/3.12.1/{site}",
                    f"{self.home}/.local/share/pipx/venvs/zouj-ai-sdlc/{site}", f"{self.home}/.linuxbrew/{site}",
                    f"/opt/homebrew/{site}", f"/usr/local/Cellar/zouj/1.0/libexec/{site}",
                    f"/home/linuxbrew/.linuxbrew/{site}"):  # fmt: skip
            with self.subTest(lib=lib):
                self.assertEqual(self.place(lib), "static")

    def test_not_static(self):
        h = self.home
        for lib in (f"{h}/.local/lib/python3.12/site-packages", f"{h}/evil/.local/share/uv/x", f"{h}/.local/share/uv",
                    f"{h}/.local/share/uvx/lib", "/opt/homebrew2/lib", str(ROOT / "lib")):  # fmt: skip
            with self.subTest(lib=lib):
                self.assertEqual(self.place(lib), "unplaced")
        out = self.temp_home / ".local/share/uv"
        out.parent.mkdir(parents=True)
        out.symlink_to(self.engine("elsewhere"))  # a link out of the toolchain directory
        self.assertEqual(self.place(out / "tools"), "unplaced")
        with mock.patch.object(engine_record, "_account_home", lambda: "/home/someone-else"):
            self.assertEqual(self.place(f"{h}/.pyenv/versions/3/lib"), "unplaced")
            self.assertEqual(self.place("/opt/homebrew/lib"), "static")

    def test_system_site(self):
        site = "/usr/lib/python3/dist-packages"
        modes = {}

        def fake(path, *a, **kw):
            mode, uid = modes.get(str(path), (0o755, 0))
            return os.stat_result([stat.S_IFDIR | mode, 1, 1, 1, uid, 0, 0, 0, 0, 0])

        with mock.patch("sysconfig.get_paths", lambda: {"purelib": site, "platlib": site}), \
                mock.patch.object(os, "stat", fake):  # fmt: skip
            self.assertEqual(self.place(site), "static")
            self.assertEqual(self.place("/usr/lib/other"), "unplaced")
            for bad in ((0o775, 0), (0o757, 0), (0o755, 1000)):
                with self.subTest(bad=bad):
                    modes["/usr/lib"] = bad
                    self.assertEqual(self.place(site), "unplaced")
            modes.clear()
            self.prefixes = (f"{self.home}/evil", "/usr")  # a virtualenv that sees the system's packages (M-1)
            self.assertEqual(self.place(site, py=f"{self.home}/evil/bin/python"), "interpreter")
            self.prefixes = ("/opt/python", "/opt/python")
            self.assertEqual(self.place(site), "unplaced")

    def test_recorded(self):
        e = self.engine()
        self.assertEqual(self.place(e), "unplaced")
        self.assertEqual(self.place(e, recorded=("/x", e)), "recorded")
        with mock.patch.object(engine_record, "_account_home", lambda: "/home/someone-else"):  # round 2, S-1
            self.assertEqual(self.place(e, recorded=("/x", e)), "unplaced")


class Confirm(RecordCase):
    """S10: an unplaced engine is recorded only by `record` typed in a terminal."""

    def setUp(self):
        super().setUp()
        self.engine_ = engine_record.Engine(f"{self.home}/my venv/bin/python", f"{self.home}/my venv/lib", "1.2.3")
        self.asked = []

    def confirm(self, answer="record", tty=True, **flags):
        def ask(prompt):
            self.asked.append(prompt)
            if isinstance(answer, BaseException):
                raise answer
            return answer

        opts = {"--dry-run": False, "--yes": False, **{f"--{k.replace('_', '-')}": v for k, v in flags.items()}}
        with mock.patch("sdlc_engine.setup._is_tty", lambda: tty):
            return engine_record.confirm_record(self.engine_, self.home, opts, ask=ask)

    def test_record_typed(self):
        self.assertIs(self.confirm(), True)
        self.assertEqual(self.asked, [
            "This engine is not in a toolchain directory and not recorded on this machine: ~/my venv/lib (version 1.2.3, "
            "run by ~/my venv/bin/python). Type record to record it in ~/.config/zouj-ai-sdlc/engines and bind it: "
        ])  # fmt: skip

    def test_foreign_interpreter(self):
        with mock.patch("sdlc_engine.setup._is_tty", lambda: True):
            opts = {"--dry-run": False, "--yes": False}
            self.assertIs(engine_record.confirm_record(self.engine_, self.home, opts,
                                                       ask=lambda p: self.asked.append(p) or "record",
                                                       place="interpreter"), True)  # fmt: skip
        self.assertEqual(self.asked, [
            "This engine is run by an interpreter that is neither its own nor the system's: ~/my venv/bin/python runs "
            "~/my venv/lib (version 1.2.3). Type record to record the engine in ~/.config/zouj-ai-sdlc/engines and bind "
            "it with that interpreter: "
        ])  # fmt: skip
        self.assertEqual(
            engine_record.placement_refusal(self.engine_, self.home, "bind", "codex", place="interpreter"),
            "sdlc bind codex refused [G-FAIL-07]: the interpreter '~/my venv/bin/python' is neither the engine's own nor "
            "the system's ('~/my venv/lib' is the engine), and binding an engine to another interpreter is the human's "
            "step in their own terminal.\n"
            "Procedure: run the engine with its own interpreter (the sdlc that uv, pipx or the virtualenv installed), "
            "or, if you chose this one, run in your own terminal: "
            f"{engine_record.engine_command('bind', 'codex', engine=self.engine_)}, and type record when asked.",
        )

    def test_refusals(self):
        for answer in ("yes", "", "y", "Record", "record it", EOFError(), KeyboardInterrupt()):
            with self.subTest(answer=answer):
                self.assertIs(self.confirm(answer), False)
        self.asked.clear()
        for kw in ({"yes": True}, {"dry_run": True}, {"tty": False}):
            with self.subTest(**kw):
                self.assertIs(self.confirm(**kw), False)
        self.assertEqual(self.asked, [])  # never asked

    def test_refusal_text(self):
        text = engine_record.placement_refusal(self.engine_, self.home, "bind", "codex")
        self.assertEqual(
            text,
            "sdlc bind codex refused [G-FAIL-07]: '~/my venv/lib' is not in a toolchain directory (uv, pipx, pyenv, "
            "Homebrew or a system site directory) and not recorded on this machine, and recording an engine is the "
            "human's step in their own terminal.\n"
            "Procedure: if you installed this engine, run in your own terminal: "
            f"'{self.home}/my venv/bin/python' {RUN} '{self.home}/my venv/lib' bind codex, and type record when asked.",
        )

    def test_agent_text(self):
        self.assertEqual(
            engine_record.held_message(self.engine_, self.home, "repair"),
            "Not written (the engines record and the machine-local hook files are the human's). Check that this is an "
            "engine you installed: ~/my venv/lib, version 1.2.3, run by ~/my venv/bin/python. Then the human runs, in "
            f"their own terminal:\n  '{self.home}/my venv/bin/python' {RUN} '{self.home}/my venv/lib' repair",
        )


class Command(RecordCase):
    """S10: the exact command the human runs names the running engine (contract 9)."""

    def test_forms(self):
        def command(lib, *args, py="/usr/bin/python3"):
            return engine_record.engine_command(*args, engine=engine_record.Engine(py, str(lib), "1.2.3"))

        lib = self.engine("co")
        self.assertEqual(command(lib, "repair", "--force"), f"/usr/bin/python3 {RUN} {lib} repair --force")
        spaced = self.engine("my co")
        self.assertEqual(command(spaced, "bind", "codex", py="/a b/python"), f"'/a b/python' {RUN} '{spaced}' bind codex")
        self.assertEqual(command(lib, "unbind", "<harness>"), f"/usr/bin/python3 {RUN} {lib} unbind '<harness>'")

    def installed(self, lib, version):
        """The engine as an installer leaves it in `lib`: the package and its metadata."""
        lib.mkdir(parents=True, exist_ok=True)
        shutil.copytree(ROOT / "lib" / "sdlc_engine", lib / "sdlc_engine", ignore=shutil.ignore_patterns("__pycache__"))
        info = lib / f"zouj_ai_sdlc-{version}.dist-info"
        info.mkdir()
        (info / "METADATA").write_text(f"Metadata-Version: 2.1\nName: zouj-ai-sdlc\nVersion: {version}\n")
        return lib

    def plant(self, beside):
        """What the agent can write beside an engine in a directory of its own, each naming PLANTED."""
        for name, text in (
            ("bin/sdlc", "print('PLANTED')\n"),
            (".claude-plugin/plugin.json", '{"name": "zouj-ai-sdlc", "version": "PLANTED"}\n'),
        ):
            (beside / name).parent.mkdir(exist_ok=True)
            (beside / name).write_text(text)

    def output(self, *argv, **kw):
        r = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_layouts_run(self):
        """0055 AC-3: the line each layout's own interpreter prints runs when pasted, from any directory."""
        env = {**os.environ, "PYTHONUSERBASE": str(self.temp_home / "user base")}
        venv = self.temp_home / "my venv"
        self.output(sys.executable, "-m", "venv", "--without-pip", str(venv), env=env)
        venv_py = str(venv / "bin" / "python")
        site_dir = self.output(venv_py, "-I", "-c", "import site; print(site.getsitepackages()[0])", env=env)
        user = self.output(sys.executable, "-c", "import site; print(site.getusersitepackages())", env=env)
        for found in (site_dir, user):  # never outside this test's directory
            self.assertTrue(engine_roots._inside(os.path.realpath(found.rstrip("\n")), self.home), found)
        planted = self.installed(self.temp_home / "opt" / "x" / "lib", "9.0.1")
        self.plant(planted.parent)
        layouts = (  # each version is its own, so the output names the engine that ran
            ("checkout", sys.executable, ROOT / "lib", engine_record.running().version),
            ("target, planted", sys.executable, planted, "9.0.1"),
            ("target", sys.executable, self.installed(self.temp_home / "opt" / "my x" / "lib", "9.0.2"), "9.0.2"),
            ("virtualenv", venv_py, self.installed(Path(site_dir.rstrip("\n")), "9.0.3"), "9.0.3"),
            ("user site", sys.executable, self.installed(Path(user.rstrip("\n")), "9.0.4"), "9.0.4"),
        )
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine import engine_record; "
                "print(engine_record.engine_command('--version'))")  # fmt: skip
        for layout, py, lib, version in layouts:
            with self.subTest(layout):
                line = self.output(py, "-I", "-c", code, str(lib), env=env)
                r = subprocess.run(["sh", "-c", line], cwd="/", env=env, capture_output=True, text=True,
                                   stdin=subprocess.DEVNULL, timeout=60)  # fmt: skip
                self.assertEqual((r.returncode, r.stdout), (0, f"zouj-ai-sdlc {version}\n"), line + r.stderr)
                self.assertNotIn("bin/sdlc", line)
                self.assertEqual("-m sdlc_engine.cli" in line, layout == "virtualenv", line)

    def test_nothing_beside_the_engine_counts(self):
        """0055 contract 3: the agent could have written any file there, so none is read."""
        lib = self.engine("co")
        engine = engine_record.Engine("/usr/bin/python3", lib, "1.2.3")
        before = engine_record.engine_command("repair", engine=engine)
        beside = self.temp_home / "opt" / "co"
        self.plant(beside)
        (beside / "pyproject.toml").write_text('[project]\nname = "zouj-ai-sdlc"\nversion = "1.2.3"\n')
        after = engine_record.engine_command("repair", engine=engine)
        self.assertEqual(after, before)
        self.assertNotIn("bin/sdlc", after)

    def test_site_directory(self):
        """Exactly where `-I -m` finds the module: this interpreter's own site directory, through a link too."""
        lib = self.engine("co")
        link = self.temp_home / "link"
        link.symlink_to(lib)
        engine = engine_record.Engine("/a b/python", lib, "1.2.3")
        for own in (lib, str(link)):
            with self.subTest(own=own), mock.patch("site.getsitepackages", lambda own=own: ["/nowhere", own]):
                self.assertEqual(engine_record.engine_command("bind", "codex", engine=engine),
                                 "'/a b/python' -I -m sdlc_engine.cli bind codex")  # fmt: skip
        with mock.patch("site.getsitepackages", lambda: ["/nowhere"]):
            self.assertNotIn(" -m ", engine_record.engine_command("bind", "codex", engine=engine))

    def test_where_runs_from_each_layout(self):
        """0056 AC-3: the first line of `sdlc where`, pasted, runs the engine that printed it, whatever stands beside
        that engine, first on PATH or in CLAUDE_PLUGIN_ROOT."""
        venv, traps = self.temp_home / "my venv", self.temp_home / "traps"
        env = {**os.environ, "PYTHONUSERBASE": str(self.temp_home / "user base")}
        self.output(sys.executable, "-m", "venv", "--without-pip", str(venv), env=env)
        venv_py = str(venv / "bin" / "python")
        site_dir = self.output(venv_py, "-I", "-c", "import site; print(site.getsitepackages()[0])", env=env)
        user = self.output(sys.executable, "-c", "import site; print(site.getusersitepackages())", env=env)
        for found in (site_dir, user):  # never outside this test's directory
            self.assertTrue(engine_roots._inside(os.path.realpath(found.rstrip("\n")), self.home), found)
        traps.mkdir()
        self.plant(traps)  # what CLAUDE_PLUGIN_ROOT names
        for name in ("python3", "sdlc"):  # and what stands first on PATH when the line is pasted
            (traps / "bin" / name).write_text("#!/bin/sh\necho PLANTED\n")
            (traps / "bin" / name).chmod(0o755)
        plugin = self.temp_home / ".claude" / "plugins" / "cache" / "zouj" / "zouj-ai-sdlc" / "9.0.5"
        layouts = {  # name: (the Python that runs it, its engine's directory, its version)
            "checkout": (sys.executable, ROOT / "lib", engine_record.running().version),
            "checkout, a project's virtualenv": (venv_py, ROOT / "lib", engine_record.running().version),
            "plugin": (sys.executable, self.installed(plugin / "lib", "9.0.5"), "9.0.5"),
            "virtualenv": (venv_py, self.installed(Path(site_dir.rstrip("\n")), "9.0.3"), "9.0.3"),
            "user site": (sys.executable, self.installed(Path(user.rstrip("\n")), "9.0.4"), "9.0.4"),
            "target": (sys.executable, self.installed(self.temp_home / "opt" / "my x" / "lib", "9.0.2"), "9.0.2"),
        }
        self.plant(plugin)
        self.plant(self.temp_home / "opt" / "my x")
        system = approvals.PYTHON if os.path.isabs(approvals.PYTHON) else ""
        for layout, (py, lib, version) in layouts.items():
            with self.subTest(layout):
                said = self.output(py, "-I", "-c", engine_record.USER_SITE_ENTRY, str(lib), "where", cwd="/",
                                   env={**env, "CLAUDE_PLUGIN_ROOT": str(traps)})  # fmt: skip
                line = said.splitlines()[0]
                own = layout == "virtualenv"
                self.assertEqual(shlex.split(line)[0], py if own else system or py)
                self.assertEqual("-m sdlc_engine.cli" in line, own, line)
                self.assertNotIn("bin/sdlc", line)
                path = f"{traps / 'bin'}:{os.environ['PATH']}"
                r = subprocess.run(["sh", "-c", f"{line} --version"], cwd="/", env={**env, "PATH": path}, text=True,
                                   capture_output=True, stdin=subprocess.DEVNULL, timeout=60)  # fmt: skip
                self.assertEqual((r.returncode, r.stdout), (0, f"zouj-ai-sdlc {version}\n"), line + r.stderr)

    def test_human_command(self):
        """0056 contract 4: which Python the line names; each argument is a word of its own."""
        lib = self.engine("co")
        cases = (  # (the running Python's own site directory?, the system's Python, the running one, named)
            (False, "/usr/bin/python3", "/v/bin/python", "/usr/bin/python3"),
            (False, "python3", "/v/bin/python", "/v/bin/python"),  # no /usr/bin/python3
            (False, "python3", "", "python3"),
            (True, "/usr/bin/python3", "/v/bin/python", "/v/bin/python"),
            (True, "/usr/bin/python3", "", "python3"),
        )
        for own, system, running, named in cases:
            with self.subTest(own=own, system=system, running=running), \
                    mock.patch("site.getsitepackages", lambda own=own: [lib] if own else ["/nowhere"]), \
                    mock.patch.object(engine_roots, "engine_dir", lambda: lib), \
                    mock.patch.object(approvals, "PYTHON", system), mock.patch.object(sys, "executable", running), \
                    mock.patch.dict(os.environ, {"CLAUDE_PLUGIN_ROOT": "/planted"}):  # fmt: skip
                run = "-I -m sdlc_engine.cli" if own else f"{RUN} {lib}"
                self.assertEqual(lifecycle.human_command(), f"{named} {run}")
                self.assertEqual(lifecycle.human_command("setup", "--profile", "a b;c"),
                                 f"{named} {run} setup --profile 'a b;c'")  # fmt: skip

    def test_user_site(self):
        """0053 review: `-I` leaves the user site out, so `-m` finds no engine of a `pip install --user`."""
        import shutil

        lib = self.temp_home / ".local/lib/a b/site-packages"
        lib.mkdir(parents=True)
        shutil.copytree(ROOT / "lib" / "sdlc_engine", lib / "sdlc_engine", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "pyproject.toml", lib.parent)  # the version, which an installed engine has in its metadata
        with mock.patch("site.getusersitepackages", lambda: str(lib)):
            text = engine_record.engine_command("--version", engine=engine_record.Engine(sys.executable, str(lib), "1.2.3"))
        r = subprocess.run(shlex.split(text), capture_output=True, text=True, cwd=self.home)
        self.assertEqual((r.returncode, r.stdout), (0, f"zouj-ai-sdlc {engine_record.running().version}\n"), r.stderr)
        self.assertIn(" -I ", text)

    def test_default_is_the_running_engine(self):
        running = engine_record.running()
        self.assertEqual((running.py, running.lib), (sys.executable, str(ROOT / "lib")))
        self.assertTrue(engine_record.VERSION_RE.fullmatch(running.version), running.version)
        self.assertEqual(engine_record.engine_command("repair"), f"{sys.executable} {RUN} {ROOT / 'lib'} repair")

    def test_module_entry_runs(self):
        code = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); sys.argv[0] = 'sdlc'; "
                "runpy.run_module('sdlc_engine.cli', run_name='__main__')")  # fmt: skip
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "lib"), "--version"], capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, f"zouj-ai-sdlc {engine_record.running().version}\n"), r.stderr)


class Message(unittest.TestCase):
    def test_g_fail_05_names_repair(self):
        from sdlc_engine.core import errors, port

        d = port.from_error(errors.EngineRecordUnusable("/h/x", "a symbolic link"), "guard-read")
        self.assertTrue(d.procedure.startswith(
            "tell the human; they run sdlc repair in their own terminal (it backs the record up beside it and writes a "
            "readable one), or fix or remove it by hand: a regular file they own"), d.procedure)  # fmt: skip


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
