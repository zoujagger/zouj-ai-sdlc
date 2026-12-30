"""0052 S2 (AC-2, AC-3): the user-level engines record (ADR 0011) and the engine roots every guarded call protects.

Every test passes its own home (a temp directory), so the developer's real `~/.config/zouj-ai-sdlc/engines` never
decides a result (the plan's Risks)."""

import ast
import errno
import os
import subprocess
import sys
import sysconfig
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from helpers import ROOT

sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine import engine_roots  # noqa: E402
from sdlc_engine.core import errors, port  # noqa: E402

HEADER = "zouj-ai-sdlc-engines 1\n"


class HomeCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = str(Path(self._tmp.name).resolve())
        self.addCleanup(self._tmp.cleanup)
        engine_roots._memo.clear()
        self.addCleanup(engine_roots._memo.clear)
        env = mock.patch.dict(os.environ, {"HOME": self.home})
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("CLAUDE_PROJECT_DIR", None)

    @property
    def record(self):
        return os.path.join(self.home, ".config", "zouj-ai-sdlc", "engines")

    def write(self, data, mode=0o644):
        os.makedirs(os.path.dirname(self.record), exist_ok=True)
        with open(self.record, "wb") as f:
            f.write(data.encode() if isinstance(data, str) else data)
        os.chmod(self.record, mode)

    def unreadable(self, reason):
        with self.assertRaises(errors.EngineRecordUnusable) as cm:
            engine_roots.read_record(self.home)
        self.assertEqual(cm.exception.reason, reason)
        self.assertEqual(cm.exception.path, self.record)
        return cm.exception


class Record(HomeCase):
    def test_absent(self):
        self.assertEqual(engine_roots.record_path(self.home), self.record)
        self.assertEqual(engine_roots.read_record(self.home), ())  # no .config/
        os.makedirs(os.path.dirname(self.record))
        self.assertEqual(engine_roots.read_record(self.home), ())  # .config/zouj-ai-sdlc/ but no file

    def test_valid(self):
        self.write(HEADER + "\n# the checkout\n/opt/engines/a\n\n   \n/does/not/exist\n")
        self.assertEqual(engine_roots.read_record(self.home), ("/opt/engines/a", "/does/not/exist"))

    def test_unreadable(self):
        above = os.path.dirname(self.home)
        cases = [
            ("a symbolic link", lambda: (self.write(HEADER), os.rename(self.record, self.record + ".t"),
                                         os.symlink(self.record + ".t", self.record))),
            ("a symbolic link", lambda: (os.makedirs(os.path.dirname(self.record)),
                                         os.symlink("/nonexistent/x", self.record))),
            ("not a regular file", lambda: (os.makedirs(os.path.dirname(self.record)), os.mkfifo(self.record))),
            ("not a regular file", lambda: os.makedirs(self.record)),
            ("group- or world-writable", lambda: self.write(HEADER, 0o664)),
            ("group- or world-writable", lambda: self.write(HEADER, 0o646)),
            ("over 64 KiB", lambda: self.write(HEADER + "#" * 65536)),
            ("not UTF-8", lambda: self.write(HEADER.encode() + b"/a\xff\n")),
            ("no 'zouj-ai-sdlc-engines 1' header", lambda: self.write("/a\n")),
            ("no 'zouj-ai-sdlc-engines 1' header", lambda: self.write("zouj-ai-sdlc-engines 2\n/a\n")),
            ("line 2: not an absolute path", lambda: self.write(HEADER + "rel/x\n")),
            ("line 3: not a normal path", lambda: self.write(HEADER + "/ok\n/a/../b\n")),
            ("line 2: not a normal path", lambda: self.write(HEADER + "/a//b\n")),
            ("line 2: not a normal path", lambda: self.write(HEADER + "/a/\n")),
            ("line 2: not a normal path", lambda: self.write(HEADER + "//a\n")),
            ("line 2: a control character", lambda: self.write(HEADER + "/a\x01b\n")),
            ("line 2: over 4,095 bytes", lambda: self.write(HEADER + "/" + "a" * 4095 + "\n")),
            ("line 2: / or the home directory or above it", lambda: self.write(HEADER + "/\n")),
            ("line 2: / or the home directory or above it", lambda: self.write(HEADER + self.home + "\n")),
            ("line 2: / or the home directory or above it", lambda: self.write(HEADER + above + "\n")),
            ("over 256 entries", lambda: self.write(HEADER + "".join(f"/e/{n}\n" for n in range(257)))),
            (os.strerror(errno.ENOTDIR), lambda: Path(self.home, ".config").write_text("")),
        ]
        for reason, make in cases:
            with self.subTest(reason=reason):
                self.tearDown_record()
                make()
                self.unreadable(reason)
        with self.subTest("256 entries are fine"):
            self.tearDown_record()
            self.write(HEADER + "".join(f"/e/{n}\n" for n in range(256)))
            self.assertEqual(len(engine_roots.read_record(self.home)), 256)

    def test_owner(self):
        self.write(HEADER + "/a\n")
        uid = os.lstat(self.record).st_uid
        with mock.patch("os.geteuid", return_value=uid + 1):
            self.unreadable("owned by another user")
        real = os.lstat

        def as_root(path, *a, **k):
            st = real(path, *a, **k)
            if os.fspath(path) != self.record:
                return st
            fields = {n: getattr(st, n) for n in dir(st) if n.startswith("st_")}
            return types.SimpleNamespace(**{**fields, "st_uid": 0})

        with mock.patch("os.geteuid", return_value=uid + 1), mock.patch("os.lstat", side_effect=as_root):
            self.assertEqual(engine_roots.read_record(self.home), ("/a",))

    def tearDown_record(self):
        engine_roots._memo.clear()
        cfg = Path(self.home, ".config")
        if cfg.is_symlink() or cfg.is_file():
            cfg.unlink()
        elif cfg.exists():
            subprocess.run(["rm", "-r", "--", str(cfg)], check=True)

    def test_memo(self):
        self.write(HEADER + "/a\n")
        real = os.open
        opened = []

        def counting(path, *a, **k):
            if os.fspath(path) == self.record:
                opened.append(path)
            return real(path, *a, **k)

        with mock.patch("os.open", side_effect=counting):
            self.assertEqual(engine_roots.read_record(self.home), ("/a",))
            self.assertEqual(engine_roots.read_record(self.home), ("/a",))
            self.assertEqual(len(opened), 1)
            st = os.stat(self.record)
            self.write(HEADER + "/b\n")
            os.utime(self.record, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
            self.assertEqual(engine_roots.read_record(self.home), ("/b",))
            self.assertEqual(len(opened), 2)

    def test_non_absolute_home(self):
        for home in ("", "rel"):
            with self.subTest(home=home), mock.patch("os.open") as op, mock.patch("os.lstat") as ls:
                self.assertEqual(engine_roots.read_record(home), ())
                op.assert_not_called()
                ls.assert_not_called()


def _dedup(pairs):
    seen, out = set(), []
    for kind, p in pairs:
        if p not in seen:
            seen.add(p)
            out.append((kind, p))
    return out


class Roots(HomeCase):
    def interpreter(self):
        paths = [sys.prefix, sys.exec_prefix, sys.base_prefix, sys.base_exec_prefix,
                 os.path.dirname(os.path.realpath(sys.executable))]
        return [("interpreter", os.path.realpath(p)) for p in paths]

    def test_kinds_and_order(self):
        lib = os.path.realpath(ROOT / "lib")
        self.write(HEADER + "/opt/recorded/one\n" + lib + "\n")
        got = list(engine_roots.roots(self.home))
        self.assertEqual(got[0], ("engine", lib))
        want = _dedup([("engine", lib), *self.interpreter(), ("recorded", "/opt/recorded/one"), ("recorded", lib)])
        self.assertEqual(got, want)
        self.assertEqual([k for k, _ in got].count("engine"), 1)  # the duplicate kept its first kind
        self.assertEqual(engine_roots.roots(self.home), tuple(got))

    def test_a_recorded_virtualenv(self):
        """0053 review round 7: the launcher runs the virtualenv's Python too, which reads its pyvenv.cfg first."""
        venv = os.path.join(self.home, "venvs", "sdlc")
        for lib in ("lib", "lib64"):
            site = os.path.join(venv, lib, "python3.12", "site-packages")
            self.write(HEADER + site + "\n")
            cfg = Path(venv, "pyvenv.cfg")
            with self.subTest(lib):
                cfg.unlink(missing_ok=True)
                self.assertNotIn(("recorded", venv), engine_roots.roots(self.home))  # ~/.local, say, is no virtualenv
                cfg.parent.mkdir(parents=True, exist_ok=True)
                cfg.write_text("home = /usr/bin\n")
                got = engine_roots.roots(self.home)
                self.assertIn(("recorded", site), got)
                self.assertIn(("recorded", venv), got)
        Path(self.home, "pyvenv.cfg").write_text("home = /usr/bin\n")  # the home directory itself: too wide
        self.write(HEADER + os.path.join(self.home, "lib/python3.12/site-packages") + "\n")
        self.assertNotIn(("recorded", self.home), engine_roots.roots(self.home))

    def test_a_recorded_conda_environment(self):
        """0053 review round 8: a conda environment has no pyvenv.cfg, but a conda-meta directory."""
        env = os.path.join(self.home, "miniconda3", "envs", "sdlc")
        site = os.path.join(env, "lib", "python3.12", "site-packages")
        self.write(HEADER + site + "\n")
        self.assertNotIn(("recorded", env), engine_roots.roots(self.home))
        Path(env, "conda-meta").mkdir(parents=True)
        self.assertIn(("recorded", env), engine_roots.roots(self.home))

    def test_no_record(self):
        kinds = {k for k, _ in engine_roots.roots(self.home)}
        self.assertNotIn("recorded", kinds)

    def test_base_prefix_fixture(self):
        uv = os.path.join(self.home, ".local", "share", "uv", "python", "cpython-3.12-x")
        pyenv = os.path.join(self.home, ".pyenv", "versions", "3.12.1")
        with mock.patch.object(sys, "base_prefix", uv), mock.patch.object(sys, "base_exec_prefix", pyenv):
            got = engine_roots.roots(self.home)
        self.assertIn(("interpreter", uv), got)
        self.assertIn(("interpreter", pyenv), got)

    def test_too_wide_narrowed(self):
        home = self.home
        with mock.patch.object(sys, "prefix", home):
            got = engine_roots.roots(home)
        paths = [p for _, p in got]
        self.assertNotIn(home, paths)
        scheme = sysconfig.get_paths(vars={"base": home, "platbase": home, "installed_base": home,
                                           "installed_platbase": home})
        for key in ("stdlib", "platstdlib", "purelib", "platlib", "scripts", "include"):
            with self.subTest(key=key):
                self.assertIn(("interpreter", os.path.normpath(scheme[key])), got)
        exe = os.path.join(home, "python3")
        Path(exe).write_text("")
        with mock.patch.object(sys, "executable", exe):
            got = engine_roots.roots(home)
        self.assertIn(("interpreter", exe), got)
        self.assertNotIn(home, [p for _, p in got])
        with mock.patch.object(engine_roots, "__file__", "/sdlc_engine/engine_roots.py"):
            got = engine_roots.roots(home)
        self.assertEqual(got[0], ("engine", "/sdlc_engine"))
        self.assertNotIn("/", [p for _, p in got])

    def test_unreadable_record_raises(self):
        self.write(HEADER + "rel\n")
        with self.assertRaises(errors.EngineRecordUnusable):
            engine_roots.roots(self.home)


class Message(unittest.TestCase):
    def test_g_fail_05_text(self):
        home = "/home/someone"
        err = errors.EngineRecordUnusable(home + "/.config/zouj-ai-sdlc/engines", "line 3: not a normal path")
        self.assertIsInstance(err, errors.GuardError)
        d = port.from_error(err, "guard-files")
        self.assertEqual(d.rule_id, "G-FAIL-05")
        self.assertEqual(d.message(), (
            "BLOCKED [G-FAIL-05] by guard-files: the engines record '~/.config/zouj-ai-sdlc/engines' can't be read "
            "(line 3: not a normal path), so the guard can't tell which engines to protect and fails closed.\n"
            "Procedure: tell the human; they run sdlc repair in their own terminal (it backs the record up beside it "
            "and writes a readable one), or fix or remove it by hand: a regular file they own, not group- or world-writable, at most 64 KiB, the first line 'zouj-ai-sdlc-engines 1', then one absolute "
            "engine directory per line. (details: `sdlc why G-FAIL-05`)\n"))
        self.assertNotIn(home, d.message())


class Imports(unittest.TestCase):
    def test_stdlib_only_and_lazy(self):
        src = Path(engine_roots.__file__).read_text()
        top = set()
        for node in ast.parse(src).body:
            if isinstance(node, ast.Import):
                top |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                top.add("." * node.level + (node.module or ""))
        self.assertEqual(top - {"os", "stat", "sys"}, {m for m in top if m.startswith(".core")})
        self.assertTrue(top <= {"os", "stat", "sys", ".core", ".core.lists", ".core.errors"}, top)
        with tempfile.TemporaryDirectory() as home:
            code = (
                "import importlib, sys\n"
                f"sys.path.insert(0, {str(ROOT / 'lib')!r})\n"
                "m = importlib.import_module('sdlc' + '_engine.engine_roots')\n"
                f"m.roots({home!r})\n"
                "print('sysconfig' in sys.modules)\n"
            )
            out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)

    def test_no_list_reader(self):
        """0052 S4: every adapter call reads the roots, so the module must not load `core.lists`, which the deploy
        and tests guards never need (0023 S7's light imports); its `_absent` is a copy, equal on every shape."""
        from sdlc_engine.core import lists

        with tempfile.TemporaryDirectory() as home:
            code = (
                "import importlib, sys\n"
                f"sys.path.insert(0, {str(ROOT / 'lib')!r})\n"
                "m = importlib.import_module('sdlc' + '_engine.engine_roots')\n"
                f"m.roots({home!r})\n"
                "print(any(n.endswith('core.lists') for n in sys.modules))\n"
            )
            out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True)
            self.assertEqual(out.stdout.strip(), "False", out.stderr)
            base = Path(os.path.realpath(home))
            (base / "dir").mkdir()
            (base / "file").write_text("x")
            (base / "dangling").symlink_to(base / "nowhere")
            (base / "loop").symlink_to(base / "loop")
            for p in (base / "dir" / "x", base / "dir" / "a" / "b", base / "file", base / "file" / "x",
                      base / "dangling", base / "dangling" / "x", base / "loop" / "x", base / "dir"):  # fmt: skip
                with self.subTest(path=p.name):
                    self.assertEqual(engine_roots._absent(str(p)), lists._absent(str(p)))


if __name__ == "__main__":
    unittest.main()
