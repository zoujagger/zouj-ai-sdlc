"""0022: the harness-neutral core (lib/sdlc_engine/core/): the port, pattern lists, path resolution, the read and
file rules, and the Claude Code adapter."""

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine.core import errors, model, port  # noqa: E402

CORE = ROOT / "lib" / "sdlc_engine" / "core"


def call(action="read", paths=(), **kw):
    base = dict(
        action=action,
        paths=tuple(model.PathArg(v, r) for v, r in paths),
        content="",
        cwd="/nonexistent-repo",
        project_root="/nonexistent-repo",
        plugin_root="/nonexistent-plugin",
        home="/nonexistent-home",
        path_dirs=(),
        hook="guard-read",
    )
    base.update(kw)
    return model.ToolCall(**base)


class Port(unittest.TestCase):
    """S2 (AC-1): ToolCall, Decision, decide(), the block message."""

    def test_block_message_format(self):
        d = model.Decision.block("G-SEC-04", "guard-files", "'.env' is secret material (.env dotenv).", "use env vars.")
        self.assertFalse(d.allowed)
        self.assertEqual(
            d.message(),
            "BLOCKED [G-SEC-04] by guard-files: '.env' is secret material (.env dotenv).\n"
            "Procedure: use env vars. (details: `sdlc why G-SEC-04`)\n",
        )
        noted = model.Decision.block("G-FAIL-05", "guard-read", "r.", "p.", notes=("zouj-ai-sdlc: can't resolve 'x': y",))
        self.assertTrue(noted.message().startswith("zouj-ai-sdlc: can't resolve 'x': y\nBLOCKED [G-FAIL-05] by guard-read: r.\n"))
        self.assertTrue(model.ALLOW.allowed)
        self.assertEqual(model.ALLOW.message(), "")

    def test_errors_render_as_todays_blocks(self):
        d = port.from_error(errors.ListUnusable("secret-paths"), "guard-files")
        self.assertEqual(d.rule_id, "G-FAIL-06")
        self.assertEqual(
            d.message().splitlines()[0],
            "BLOCKED [G-FAIL-06] by guard-files: the pattern list 'secret-paths' can't be used, so the guard fails closed.",
        )
        self.assertIn("the plugin's own list must exist. (details: `sdlc why G-FAIL-06`)", d.message())
        d = port.from_error(errors.PathUnresolvable("a\nb", "the path contains a newline"), "guard-read")
        self.assertEqual(
            d.message().splitlines()[:3],
            [
                "zouj-ai-sdlc: can't resolve 'a",
                "b': the path contains a newline",
                "BLOCKED [G-FAIL-05] by guard-read: the path 'a",
            ],
        )

    def test_decide_fails_closed_on_a_crash(self):
        def broken(c):
            raise ZeroDivisionError("boom")

        d = port.decide(call(), rules={("guard-read", "read"): broken})
        self.assertEqual(d.rule_id, "G-FAIL-05")
        self.assertIn("ZeroDivisionError: boom", d.reason)
        self.assertIn("by guard-read:", d.message())
        self.assertEqual(port.decide(call(action="unknown"), rules={}).rule_id, "G-FAIL-05")

    def test_decide_returns_the_rules_decision(self):
        allow = port.decide(call(), rules={("guard-read", "read"): lambda c: model.ALLOW})
        self.assertTrue(allow.allowed)

        def raises_list(c):
            raise errors.ListUnusable("toolchain-paths")

        self.assertEqual(port.decide(call(), rules={("guard-read", "read"): raises_list}).rule_id, "G-FAIL-06")

    def test_rules_are_keyed_by_hook_and_action(self):
        """0023 S4 (R-5): two guards decide the same Bash call, so a rule is found by (hook, action)."""
        seen = []
        rules = {
            ("guard-deploy", "shell"): lambda c: seen.append("deploy") or model.ALLOW,
            ("guard-bash", "shell"): lambda c: seen.append("bash") or model.ALLOW,
        }
        self.assertTrue(port.decide(call("shell", hook="guard-deploy"), rules=rules).allowed)
        self.assertTrue(port.decide(call("shell", hook="guard-bash"), rules=rules).allowed)
        self.assertEqual(seen, ["deploy", "bash"])
        unknown = port.decide(call("shell", hook="guard-tests"), rules=rules)
        self.assertEqual(unknown.rule_id, "G-FAIL-05")
        self.assertIn("by guard-tests:", unknown.message())
        # the default table: 0022's entries and guard-deploy's three actions
        for key in (("guard-read", "read"), ("guard-read", "search"), ("guard-files", "write"),
                    ("guard-deploy", "shell"), ("guard-deploy", "mcp"), ("guard-deploy", "other")):  # fmt: skip
            self.assertIn(key, port.RULES)
        self.assertEqual(port.decide(call("read", hook="guard-files")).rule_id, "G-FAIL-05")
        self.assertEqual(port.decide(call("write", hook="guard-read")).rule_id, "G-FAIL-05")
        self.assertTrue(port.decide(call("other", hook="guard-deploy")).allowed)
        self.assertEqual(call().tool, "")

    def test_core_reads_no_harness_shape(self):
        """No module under core/ knows Claude Code's payload or reads the environment (spec R-1)."""
        banned = ("tool_name", "tool_input", "CLAUDE_")
        files = sorted(CORE.rglob("*.py"))
        self.assertTrue(files)
        for f in files:
            tree = ast.parse(f.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for word in banned:
                        self.assertNotIn(word, node.value, f"{f.name}:{node.lineno}")
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ("environ", "getenv", "environb"), f"{f.name}:{node.lineno}")
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, ("environ", "getenv"), f"{f.name}:{node.lineno}")


class Lists(unittest.TestCase):
    """S3 (AC-3, AC-4): one pattern-list reader with 0020's rules, and a matcher with bash `[[ x == $glob ]]`
    semantics (hooks/lib.sh read_list, match_list, config_match)."""

    def setUp(self):
        import os
        import tempfile

        from sdlc_engine.core import lists

        self.lists = lists
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.d = Path(os.path.realpath(self._tmp.name))
        self.plugin = self.d / "plugin"
        self.repo = self.d / "repo"
        (self.plugin / "defaults").mkdir(parents=True)
        (self.repo / ".aiops" / "config").mkdir(parents=True)
        (self.plugin / "defaults" / "secret-paths").write_text("# comment *a*b*c\n.env dotenv file\n\n  *.pem\tkey file  \n")

    def lset(self):
        return self.lists.ListSet(str(self.plugin), str(self.repo))

    def project(self, text):
        (self.repo / ".aiops" / "config" / "secret-paths").write_text(text)

    def test_reader_and_match(self):
        s = self.lset()
        self.assertEqual(s.match("secret-paths", ".env"), (".env", "dotenv file"))
        self.assertEqual(s.match("secret-paths", "a/b.pem"), ("*.pem", "key file"))
        self.assertIsNone(s.match("secret-paths", "src/app.py"))
        self.project("src/* custom\nlast-line-without-newline")
        s = self.lset()
        self.assertEqual(s.match("secret-paths", "src/app.py"), ("src/*", "custom"))
        self.assertEqual(s.match("secret-paths", "last-line-without-newline"), ("last-line-without-newline", ""))

    def test_absent_project_list_is_no_rule(self):
        (self.plugin / "defaults" / "protected-paths").write_text("a x\n")
        self.assertIsNone(self.lset().match("protected-paths", "b"))

    def test_unusable_lists(self):
        import os

        cfg = self.repo / ".aiops" / "config" / "secret-paths"
        bad = {
            "a directory": lambda: cfg.mkdir(),
            "a FIFO (never opened)": lambda: os.mkfifo(cfg),
            "over 1 MiB": lambda: cfg.write_text("x y\n" * 300000),
            "an extglob operator": lambda: cfg.write_text("# ?(a) in a comment counts\n"),
            "three stars": lambda: cfg.write_text("*a*b*c x\n"),
            "a dangling link": lambda: os.symlink(self.d / "nowhere", cfg),
            "a parent that is a file": lambda: None,
        }
        for why, make in bad.items():
            with self.subTest(why):
                if cfg.is_dir() and not cfg.is_symlink():
                    cfg.rmdir()
                elif cfg.exists() or cfg.is_symlink():
                    cfg.unlink()
                if why == "a parent that is a file":
                    import shutil

                    shutil.rmtree(self.repo / ".aiops" / "config")
                    (self.repo / ".aiops" / "config").write_text("not a dir")
                make()
                with self.assertRaises(self.lists.errors.ListUnusable) as cm:
                    self.lset().match("secret-paths", "src/app.py")
                self.assertEqual(cm.exception.name, "secret-paths")
                if why == "a parent that is a file":
                    (self.repo / ".aiops" / "config").unlink()
                    (self.repo / ".aiops" / "config").mkdir()

    def test_missing_plugin_list_is_unusable(self):
        (self.plugin / "defaults" / "secret-paths").unlink()
        with self.assertRaises(self.lists.errors.ListUnusable):
            self.lset().match("secret-paths", "x")

    def test_each_list_is_read_once(self):
        s = self.lset()
        s.match("secret-paths", "a")
        (self.plugin / "defaults" / "secret-paths").write_text("a now-a-secret\n")
        self.assertIsNone(s.match("secret-paths", "a"))  # the first read is kept for the whole call

    def test_matcher_agrees_with_bash(self):
        """Differential: generated patterns and strings, judged by bash `[[ $s == $g ]]` (C.UTF-8) and the matcher."""
        import os
        import random
        import subprocess

        rnd = random.Random(22)
        atoms = ["a", "b", "/", ".", "-", "*", "?", "[ab]", "[!a]", "[^b]", "[a-c]", "[]a]", "[a-]", "[!]]", "\\*",
                 "\\?", "\\[", "[", "\\", "[[:alpha:]]", "[[:digit:]]", "[![:alpha:]]", "[.]", "x", "é", "[\\]]",
                 "[a\\-z]", "[[:upper:]]", "[[:punct:]]", "[[=a=]]", "[[.-.]]", "]", "[*]", "[?]"]  # fmt: skip
        chars = ["a", "b", "c", "/", ".", "-", "*", "?", "[", "]", "\\", "x", "1", "é", "^", "!", "A", "z", "="]
        pairs = [
            ("*", ""), ("*", "a/b"), ("?", "é"), ("[!a]", "/"), ("a\\", "a\\"), ("[a", "[a"), ("[z-a]", "b"),
            ("**", "x"), ("*.pem", "a/b.pem"), (".env*", ".env.local"), ("**/.env", ".env"), ("[[:alpha:]]", "1"),
        ]  # fmt: skip
        major = int(subprocess.run(["bash", "-c", "echo ${BASH_VERSINFO[0]}"], capture_output=True, text=True).stdout)
        if major < 4:  # bash 3.2 differs from bash >= 4 on these forms; the core follows bash >= 4 everywhere (0022 S10)
            atoms = [a for a in atoms if a not in ("\\", "[[=a=]]", "[[.-.]]")]
            pairs = [(g, s) for g, s in pairs if g != "a\\"]
        for _ in range(4000):
            g = "".join(rnd.choice(atoms) for _ in range(rnd.randint(1, 5)))
            if g.count("*") > 2:
                continue
            s = "".join(rnd.choice(chars) for _ in range(rnd.randint(0, 6)))
            pairs.append((g, s))
        script = 'while IFS= read -r g && IFS= read -r s; do if [[ $s == $g ]]; then echo 1; else echo 0; fi; done'
        stdin = "".join(f"{g}\n{s}\n" for g, s in pairs)
        r = subprocess.run(["bash", "-c", script], input=stdin, capture_output=True, text=True,
                           env={**os.environ, "LC_ALL": "C.UTF-8"})  # fmt: skip
        want = r.stdout.split()
        self.assertEqual(len(want), len(pairs), r.stderr)
        bad = [(g, s, w) for (g, s), w in zip(pairs, want) if self.lists.compile_glob(g).match(s) != (w == "1")]
        self.assertEqual(bad, [], f"{len(bad)} disagreements with bash")

    def test_one_mib_list_is_bounded(self):
        """0020 review round 9 MEDIUM: a 1 MiB list of legal two-star patterns against a ~4 KB path took 43-52 s."""
        import time

        for line in ("*a*b x\n", "*" + "." * 40 + "*z x\n"):
            with self.subTest(line[:8]):
                self.project(line * (1048576 // len(line)))
                path = "q/" * 2047 + "y"
                start = time.monotonic()
                s = self.lset()
                for probe in (path, path + "/x", "src/" + path, path[:-1] + "w"):
                    self.assertIsNone(s.match("secret-paths", probe))
                self.assertLess(time.monotonic() - start, 5)

    POSIX_LONG = "*[[:print:]]" + "?" * 2000 + "\x01* x\n"  # legal under 0020's rules: two stars, no extglob
    POSIX_SHORT = "*[[:print:]]" + "?" * 230 + "\x01* x\n"  # under S11's 256-byte cap

    def test_long_patterns_are_unusable(self):
        """0022 S11 (review round 1 HIGH): a pattern over 256 bytes makes the list unusable (G-FAIL-06)."""
        self.project(self.POSIX_LONG * 300)
        with self.assertRaises(self.lists.errors.ListUnusable) as cm:
            self.lset().match("secret-paths", "src/app.py")
        self.assertIn("256", cm.exception.detail)
        self.project("a" * 256 + " ok\n")  # 256 bytes is still a pattern
        self.assertIsNone(self.lset().match("secret-paths", "src/app.py"))

    def test_posix_class_lists_are_fast(self):
        """0022 S11: 300 POSIX-class patterns just under the cap against a 4000-byte path decide in seconds."""
        import time

        self.project(self.POSIX_SHORT * 300)
        start = time.monotonic()
        s = self.lset()
        for probe in ("q/" * 2000, "src/app.py"):
            self.assertIsNone(s.match("secret-paths", probe))
        self.assertLess(time.monotonic() - start, 3)

    def test_no_segment_uses_a_python_loop(self):
        """0022 S11: a bracket expression with a POSIX class runs in `re` too (no per-character predicate loop)."""
        import re

        probe = "ab/É" * 50
        for g in ("*[[:print:]]???x*", "[![:alpha:]]a*", "*[[:upper:][:digit:]_]*", "?[[:space:]]", "*[a-\uffff]?b*", "[!x-z]*"):
            with self.subTest(g):
                glob = self.lists.compile_glob(g)
                glob.match(probe)
                for seg in glob.segs:  # 0022 S16: positive, so a Python loop under any name fails it
                    if seg.literal is None:
                        self.assertIsInstance(seg._rx(probe), re.Pattern, g)

    def test_deadline_is_read_before_every_entry(self):
        """0022 S11: under 1024 entries the deadline was read only at entry 0; a fake clock that advances one second
        per reading must stop a 10-entry list once it passes the deadline."""
        from unittest import mock

        self.project("".join(f"nomatch{k} x\n" for k in range(10)))
        clock = iter(range(0, 1000))
        with mock.patch.object(self.lists.time, "monotonic", side_effect=lambda: next(clock)):
            s = self.lists.ListSet(str(self.plugin), str(self.repo), deadline=5)
            with self.assertRaises(self.lists.errors.ListUnusable):
                s.match("secret-paths", "src/app.py")

    @staticmethod
    def wide_lines(n, seed=22):
        """n legal patterns of 50 bracket ranges ending at U+FFFF (no star, under 256 bytes), each in its own order so
        `re`'s cache can't help (review round 2 HIGH)."""
        import random

        rnd = random.Random(seed)
        pool = [chr(c) for c in range(33, 127) if chr(c) not in "]\\-^![*?"]
        out = []
        for _ in range(n):
            starts = rnd.sample(pool, 50)
            out.append("[" + "".join(f"{c}-\uffff" for c in starts) + "]Q x\n")
        return "".join(out)

    def test_wide_range_lists_are_bounded(self):
        """0022 S15: 600 wide-range patterns decide or block within the deadline (compiling them took ~90 s)."""
        import time

        self.project(self.wide_lines(600))
        start = time.monotonic()
        s = self.lists.ListSet(str(self.plugin), str(self.repo), deadline=2)
        try:
            s.match("secret-paths", "src/app.py")
        except self.lists.errors.ListUnusable:
            pass
        self.assertLess(time.monotonic() - start, 4)

    def test_reading_a_list_compiles_nothing(self):
        """0022 S15: patterns compile on first use, inside the deadline loop; a match at entry k compiles k + 1."""
        from unittest import mock

        self.project("".join(f"p{k} x\n" for k in range(50)))
        built = []
        real = self.lists.Glob
        with mock.patch.object(self.lists, "Glob", side_effect=lambda g: built.append(g) or real(g)):
            s = self.lset()
            s.entries("secret-paths")
            self.assertEqual(built, [])
            self.assertEqual(s.match("secret-paths", ".env"), (".env", "dotenv file"))  # the plugin's first line
            self.assertEqual(built, [".env"])  # entry 0 of the plugin list; nothing else, the project list unread

    def test_plugin_list_matches_before_the_project_list_is_read(self):
        """0022 S15: as on main, a hit in the shipped list never waits on (or fails on) the project list."""
        import os

        cfg = self.repo / ".aiops" / "config" / "secret-paths"
        for make in (lambda: os.mkfifo(cfg), lambda: cfg.write_text("x y\n" * 300000)):
            with self.subTest():
                if cfg.exists() or cfg.is_symlink():
                    cfg.unlink()
                make()
                self.assertEqual(self.lset().match("secret-paths", ".env"), (".env", "dotenv file"))
                with self.assertRaises(self.lists.errors.ListUnusable):
                    self.lset().match("secret-paths", "src/app.py")  # no shipped hit: the project list is read

    def test_range_cost_does_not_grow_with_width(self):
        """0022 S15: a bracket range compiles to the probed string's characters, like a POSIX class."""
        import time

        texts = [line.split()[0] for line in self.wide_lines(100, seed=7).splitlines()]
        start = time.monotonic()  # compiling is timed too: that is where the per-code-point cost was
        for g in texts:
            self.lists.compile_glob(g).match("src/app.py")
        self.assertLess(time.monotonic() - start, 1)

    def test_matching_past_the_deadline_fails_closed(self):
        self.project("*a*b x\n" * 1000)
        s = self.lists.ListSet(str(self.plugin), str(self.repo), deadline=0)
        with self.assertRaises(self.lists.errors.ListUnusable) as cm:
            s.match("secret-paths", "q" * 100)
        self.assertIn("too long", cm.exception.detail)


class Paths(unittest.TestCase):
    """S4 (AC-4): core.paths gives hooks/lib.sh real_path's and lexical_path's result or refusal, case by case."""

    def setUp(self):
        import os
        import tempfile

        from sdlc_engine.core import paths

        self.paths = paths
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        B = self.B = Path(os.path.realpath(self._tmp.name))
        (B / "d" / "sub").mkdir(parents=True)
        (B / "d" / "a b*").mkdir()
        (B / "d" / "f").write_text("x")
        (B / "closed").mkdir()
        for name, target in (
            ("ld", "d"), ("lf", str(B / "d" / "f")), ("c1", "c2"), ("c2", "d"), ("dang", str(B / "nowhere")),
            ("d/rdang", "../target-missing"), ("dang2", str(B / "nope" / "deeper" / "t")), ("ldeep", str(B / "d" / "sub")),
            ("loop1", "loop2"), ("loop2", "loop1"), ("procself", "/proc/self/cwd"), ("devfd", "/dev/fd/0"),
            ("nl", "a\nb"), ("long1", "x" * 3000), ("long2", "long1/" + "y" * 3000), ("long3", "long2/" + "z" * 3000),
        ):  # fmt: skip
            os.symlink(target, B / name)
        prev = "d"
        for k in range(41):  # a chain of 41 links
            os.symlink(prev, B / f"ch{k}")
            prev = f"ch{k}"
        os.chmod(B / "closed", 0)
        self.addCleanup(os.chmod, B / "closed", 0o755)

    def bash(self, fn, path, cwd, mode=None):
        import os
        import subprocess

        args = [fn, path] + ([mode] if mode else [])
        r = subprocess.run(
            ["bash", "-c", 'set -euo pipefail\nsource "$LIB"\nrc=0; out=$("$0" "$@") || rc=$?\nprintf "%s\\n%s" "$rc" "$out"', *args],
            capture_output=True, text=True, cwd=cwd,
            env={**os.environ, "LIB": str(ROOT / "hooks" / "lib.sh"), "CLAUDE_PLUGIN_ROOT": str(ROOT), "LC_ALL": "C.UTF-8"},
        )  # fmt: skip
        rc, _, out = r.stdout.partition("\n")
        return int(rc), out if int(rc) == 0 else "", r.stderr.strip()

    def py(self, fn, path, cwd, mode=None):
        try:
            if fn == "real_path":
                out = self.paths.real_path(path, str(cwd), pattern=mode == "pattern")
            else:
                out = self.paths.lexical_path(path, str(cwd))
            return 0, out, ""
        except self.paths.errors.PathUnresolvable as e:
            return 1, "", f"zouj-ai-sdlc: can't resolve '{self.paths.short(e.path)}': {e.reason}"

    def test_agrees_with_lib_sh(self):
        import os

        B = self.B
        cases = [
            f"{B}/nope/../lf", f"{B}/nope/../ld/x", f"{B}/m1/../m2/../c1/new", f"{B}/d", f"{B}/d/f", f"{B}/d/new",
            f"{B}/d/x/y/new", f"{B}/d/../d/f", f"{B}/d/missing/../f", f"{B}/ld/f", f"{B}/lf", f"{B}/c1/new",
            f"{B}/dang", f"{B}/d/rdang", f"{B}/dang2", f"{B}/ldeep/../x", "d/f", f"{B}/d/a b*/new", "./d//f/", "..",
            "/", "/..", "../../..", f"{B}/loop1", f"{B}/loop1/x", f"{B}/d/f/x", f"{B}/closed/x", f"{B}/procself/x",
            f"{B}/devfd", "a\nb", f"{B}/nl", f"{B}/nl/x", "x" * 4097, "x/" * 2048, f"{B}/" + "q" * 1100,
            f"{B}/missing/" + "q/" * 600, f"{B}/long1", f"{B}/long3", f"{B}/ch40/f", f"{B}/ch39/f", f"/proc/{os.getpid()}/cwd",
            f"{B}/d/é/ü", f"{B}/" + "é" * 600,
        ]  # fmt: skip
        if os.geteuid() == 0:
            cases.remove(f"{B}/closed/x")  # root searches any directory
        for fn in ("real_path", "lexical_path"):
            for mode in ((None, "pattern") if fn == "real_path" else (None,)):
                for path in cases + [f"{B}/missing/" + "q" * 1100 + "/*.pem"]:
                    with self.subTest(fn=fn, mode=mode, path=path[:60]):
                        self.assertEqual(self.py(fn, path, B, mode), self.bash(fn, path, B, mode))

    def test_readlink_failure_is_a_refusal(self):
        from unittest import mock

        with mock.patch.object(self.paths.os, "readlink", side_effect=OSError(5, "EIO")):
            with self.assertRaises(self.paths.errors.PathUnresolvable) as cm:
                self.paths.real_path(f"{self.B}/ld/x", str(self.B))
        self.assertEqual(cm.exception.reason, "readlink failed")

    def test_short_cuts_at_a_character(self):
        self.assertEqual(self.paths.short("a" * 200), "a" * 200)
        self.assertEqual(self.paths.short("a" * 199 + "é" + "z"), "a" * 199 + "…")
        self.assertEqual(self.paths.short("a" * 201), "a" * 200 + "…")


class Rules(unittest.TestCase):
    """S6 (AC-1): the read and file rules behind decide(), driven with hand-built ToolCalls (no JSON) to every rule id
    of spec R-6 and R-7, and to the allows."""

    AWS = "AKIA" + "ABCDEFGHIJKLMNOP"  # assembled at runtime so secret scanners don't flag this file

    def setUp(self):
        import os
        import shutil
        import subprocess
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        B = Path(os.path.realpath(self._tmp.name))
        self.repo, self.plugin, self.home, self.pathdir = B / "repo", B / "plugin", B / "home", B / "pathdir"
        for d in (self.repo, self.home / "bin", self.pathdir, self.home / ".ssh"):
            d.mkdir(parents=True)
        shutil.copytree(ROOT / "defaults", self.plugin / "defaults")
        (self.plugin / "lib").mkdir()
        (self.plugin / "lib" / "x.py").write_text("x\n")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        for rel in (".env", "src/app.py"):
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text("x\n")
        (self.home / ".ssh" / "id_ed25519").write_text("k\n")

    def init(self, protected="legacy/* frozen module\n"):
        cfg = self.repo / ".aiops" / "config"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / "protected-paths").write_text(protected)

    def call(self, action, paths, content="", hook=None, **kw):
        base = dict(
            action=action,
            paths=tuple(model.PathArg(v, r) for v, r in paths),
            content=content,
            cwd=str(self.repo),
            project_root=str(self.repo),
            plugin_root=str(self.plugin),
            home=str(self.home),
            path_dirs=(str(self.pathdir), "/usr/bin"),
            hook=hook or ("guard-files" if action == "write" else "guard-read"),
        )
        base.update(kw)
        return port.decide(model.ToolCall(**base))

    def read(self, path, role="target", **kw):
        return self.call("read", [(path, role)], **kw)

    def write(self, path, content="x", **kw):
        return self.call("write", [(path, "target")] if path is not None else [], content=content, **kw)

    def assertRule(self, d, rule):
        self.assertEqual(d.rule_id, rule, d.message())
        self.assertEqual(d.allowed, rule is None, d.message())

    def test_read_rules(self):
        self.assertRule(self.read(".env"), "G-SEC-06")
        self.assertIn("BLOCKED [G-SEC-06] by guard-read: '.env' is secret material (secrets/env files)", self.read(".env").message())
        self.assertRule(self.read(f"{self.home}/.ssh/id_ed25519"), "G-SEC-06")
        self.assertRule(self.call("search", [("secrets", "search-root")]), "G-SEC-06")  # probed as <dir>/x
        self.assertRule(self.call("search", [(".env*", "glob")]), "G-SEC-06")
        self.assertRule(self.call("search", [(str(self.home), "search-root")]), "G-SEC-03")
        self.assertRule(self.read("a\nb"), "G-FAIL-05")
        for allowed in (".env.example", "src/app.py", f"{self.home}/.ssh/id_ed25519.pub"):
            self.assertRule(self.read(allowed), None)
        self.assertRule(self.call("search", [("src", "search-root"), ("*.py", "glob")]), None)

    def test_template_named_link_is_checked_per_form(self):
        """0023 S2 (R-9, AC-4): a link with a template name (`*.pub`, `.env.example`) to a secret directory is probed
        as a directory in its resolved forms, as the same link under a plain name is; a real template file isn't."""
        import os

        (self.repo / "secrets").mkdir()
        (self.repo / "secrets" / "token").write_text("k\n")
        for name, target in (("keys.pub", self.home / ".ssh"), ("keys", self.home / ".ssh"),
                             (".env.example", self.repo / "secrets"), ("envdir", self.repo / "secrets")):  # fmt: skip
            os.symlink(target, self.repo / name)
        (self.repo / "id.pub").write_text("ssh-ed25519 AAAA\n")
        (self.repo / "docs").mkdir()
        (self.repo / "docs" / ".env.example").write_text("X=\n")
        for path in ("keys.pub", ".env.example", "keys", "envdir"):
            for tool_paths in ([(path, "search-root")], [(path, "search-root"), ("*", "glob")]):  # Grep, Glob
                with self.subTest(path=path, paths=tool_paths):
                    self.assertRule(self.call("search", tool_paths), "G-SEC-06")
        # real template files keep their decisions: allowed, but for the scan's name-based G-SEC-03 on a glob
        # under `.env.example/` (`*/.env*`), as before
        for path, glob_rule in (("id.pub", None), ("docs/.env.example", "G-SEC-03")):
            with self.subTest(path=path):
                self.assertRule(self.read(path), None)
                self.assertRule(self.call("search", [(path, "search-root")]), None)
                self.assertRule(self.call("search", [(path, "search-root"), ("*", "glob")]), glob_rule)
        self.assertRule(self.read("keys.pub/id_ed25519"), "G-SEC-06")

    def test_read_list_failures(self):
        cfg = self.repo / ".aiops" / "config"
        cfg.mkdir(parents=True)
        (cfg / "secret-paths").mkdir()
        self.assertRule(self.read("src/app.py"), "G-FAIL-06")
        d = self.call("search", [])  # no path field: only the scan reads the list
        self.assertRule(d, "G-FAIL-03")
        self.assertIn("BLOCKED [G-FAIL-03] by zouj-ai-sdlc:", d.message())

    def test_file_rules(self):
        self.assertRule(self.write(".env"), "G-SEC-04")
        self.assertRule(self.write("src/a.ts", f'k="{self.AWS}"'), "G-SEC-05")
        self.assertRule(self.write("legacy/old.py"), None)  # not initialized: no protected-paths rule
        self.init()
        self.assertRule(self.write("legacy/old.py"), "G-FILE-04")
        self.assertRule(self.write(f"{self.plugin}/lib/x.py"), "G-TOOL-01")
        self.assertRule(self.write(f"{self.home}/bin/tool"), "G-TOOL-04")
        self.assertRule(self.write(f"{self.home}/.bashrc"), "G-TOOL-04")
        d = self.write(f"{self.pathdir}/git")
        self.assertRule(d, "G-TOOL-04")
        self.assertIn(f"(PATH: {self.pathdir})", d.message())
        self.assertRule(self.write("x" * 4097), "G-FAIL-05")
        for allowed in ("src/app.py", ".env.example", "id.pub", f"{self.home}/notes.txt"):
            self.assertRule(self.write(allowed), None)
        self.assertRule(self.write(None), None)  # NotebookEdit has no file_path: only the content is scanned
        self.assertRule(self.write(None, content=f"{self.AWS}"), "G-SEC-05")

    def test_tilde_user_roots_reach_the_scan(self):
        """0022 S12 (review round 1 MAJOR): a `~someone` search root reaches the secret scan as `expanduser` reads it
        (main passed the raw value), and a `~someone/...` path is also checked in that form (stricter)."""
        import pwd
        from unittest import mock

        other = self.home.parent / "someone-home"
        (other / ".ssh").mkdir(parents=True)
        (other / ".ssh" / "id_rsa").write_text("k\n")
        real = pwd.getpwnam

        def getpwnam(name):
            if name == "someone":
                return mock.Mock(pw_dir=str(other))
            return real(name)

        def arg(raw, role):  # the adapter's bash form: a leading ~ becomes $HOME
            return model.PathArg(str(self.home) + raw[1:], role, raw)

        with mock.patch.object(pwd, "getpwnam", side_effect=getpwnam):
            for tool_paths in ([arg("~someone", "search-root")], [arg("~someone", "search-root"), arg("*", "glob")]):
                with self.subTest([a.raw for a in tool_paths]):
                    d = port.decide(model.ToolCall("search", tool_paths, "", str(self.repo), str(self.repo),
                                                   str(self.plugin), str(self.home), (), "guard-read"))  # fmt: skip
                    self.assertRule(d, "G-SEC-03")
            d = port.decide(model.ToolCall("read", [arg("~someone/.ssh/id_rsa", "target")], "", str(self.repo),
                                           str(self.repo), str(self.plugin), str(self.home), (), "guard-read"))  # fmt: skip
            self.assertRule(d, "G-SEC-06")

    def test_scan_expands_tilde_with_the_calls_home(self):
        """0022 S16 (review round 2 MINOR): the read rule's scan expands `~` with `call.home`, not the process HOME."""
        import os
        from unittest import mock

        elsewhere = self.home.parent / "process-home"
        elsewhere.mkdir()
        root = model.PathArg(str(self.home), "search-root", "~")
        with mock.patch.dict(os.environ, {"HOME": str(elsewhere)}):
            d = port.decide(model.ToolCall("search", [root], "", str(self.repo), str(self.repo), str(self.plugin),
                                           str(self.home), (), "guard-read"))  # fmt: skip
        self.assertRule(d, "G-SEC-03")  # call.home holds .ssh; the process HOME doesn't

    def test_plugin_as_the_repo_is_not_the_installed_plugin(self):
        import shutil

        shutil.copytree(self.plugin / "defaults", self.repo / "defaults")  # this repo is the plugin (dogfooding)
        self.assertRule(self.write("src/app.py", plugin_root=str(self.repo)), None)

    def test_file_list_failures(self):
        self.init()
        cfg = self.repo / ".aiops" / "config" / "protected-paths"
        cfg.unlink()
        cfg.mkdir()
        self.assertRule(self.write("src/app.py"), "G-FAIL-06")

    def test_unset_home_fails_closed(self):
        self.assertRule(self.write("/tmp/outside-the-repo/x", home=""), "G-FAIL-05")


class _CountingScandir:
    """os.scandir that counts every entry it yields (0023 S3: the walk is bounded, not only its results)."""

    def __init__(self):
        import os

        self.real, self.count = os.scandir, 0

    def __call__(self, path="."):
        it = self.real(path)
        outer = self

        class _It:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                it.close()

            def __iter__(self):
                for entry in it:
                    outer.count += 1
                    yield entry

            def close(self):
                it.close()

        return _It()


class ScanBounds(unittest.TestCase):
    """0023 S3 (R-8, AC-3): the secret scan's glob walk stops after 1,024 directory entries per glob, and the walk and
    `ancestor_hit`'s listings read the call's shared deadline (5 s on the lists' clock) on every entry."""

    setUp = Rules.setUp
    call = Rules.call
    assertRule = Rules.assertRule

    def scan(self):
        from sdlc_engine import secret_scan

        return secret_scan

    def tree(self, base):
        """The walker-vs-glob fixture: hidden names, bracket and `?` names, links (dir, file, broken), a file, a nested
        tree and an unreadable directory."""
        import os

        for rel in ("a/x.py", "a/.hid.py", "a/y.txt", ".h/y.py", "b/x.py", "b/sub/z.txt", "b/sub/.z", "c[1]/k.py",
                    "q?/w.py", "deep/d1/d2/d3/f.py", "locked/in.py"):  # fmt: skip
            (base / rel).parent.mkdir(parents=True, exist_ok=True)
            (base / rel).write_text("x\n")
        (base / "file.txt").write_text("x\n")
        os.symlink(base / "a", base / "link")
        os.symlink(base / "a" / "x.py", base / "flink.py")
        os.symlink(base / "missing", base / "broken")
        os.symlink(base / "missing", base / "a" / "broken.py")
        (base / "locked").chmod(0)
        self.addCleanup((base / "locked").chmod, 0o755)

    def test_walker_equals_glob(self):
        import glob

        ss = self.scan()
        base = self.home / "tree"
        self.tree(base)
        for pat in ("*", "*/*", "*/*.py", ".*", ".*/*", "*/", "*/sub/", "a/*", "[ab]/*.py", "[!a]*", "?/x.py",
                    "q[?]/*", "c[[]1]/*", "**", "**/*.py", "*/sub/*", "*/sub", "b/*/z.txt", "*/nomatch*", "broken*",
                    "*/broken*", "locked/*", "*/../*", "link/*", "deep/*/*/*/*.py", "nothing", "a/x.py", "fl*",
                    "*/*/", ".*/", "a/.*", "*.txt"):  # fmt: skip
            with self.subTest(pattern=pat):
                full = f"{base}/{pat}"
                self.assertEqual(sorted(ss._walk(full, 10**6, None)), sorted(glob.glob(full)))

    def test_entry_cap(self):
        from unittest import mock

        from sdlc_engine.core import errors as errs

        ss = self.scan()
        flat = self.home / "flat"
        flat.mkdir()
        for i in range(1024):
            (flat / f"f{i}").write_text("")
        self.assertEqual(len(ss._walk(f"{flat}/*", 1024, None)), 1024)  # 1,024 entries traversed: allowed
        (flat / "one-more").write_text("")
        with self.assertRaises(errs.ScanBounded) as cm:
            ss._walk(f"{flat}/*", 1024, None)
        self.assertEqual((cm.exception.word, cm.exception.limit), (f"{flat}/*", "1,024 directory entries"))
        self.assertIsInstance(cm.exception, errs.GuardError)

        deep = self.home / "deep"  # 11 + 110 + 1,100 directories, none holding `nomatch*`
        for i in range(11):
            for j in range(10):
                for k in range(10):
                    (deep / f"d{i}" / f"e{j}" / f"g{k}").mkdir(parents=True)
        counting = _CountingScandir()
        with mock.patch.object(ss.os, "scandir", counting), self.assertRaises(errs.ScanBounded) as cm:
            ss._walk(f"{deep}/*/*/*/nomatch*", 1024, None, word="deep-word")
        self.assertLessEqual(counting.count, 1025)
        self.assertEqual((cm.exception.word, cm.exception.limit), ("deep-word", "1,024 directory entries"))

    def test_deadline_per_entry(self):
        import itertools
        from unittest import mock

        from sdlc_engine.core import errors as errs

        ss = self.scan()
        many = self.home / "many"
        many.mkdir()
        for i in range(50):
            (many / f"d{i}").mkdir()
        start = 1000.0
        pats = ss.patterns(self.repo)
        for name, run in (
            ("walk", lambda: ss._walk(f"{many}/*", 1024, start + 5, word="w")),
            ("ancestor_hit", lambda: ss.ancestor_hit(str(many), str(self.repo), pats, deadline=start + 5, word="w")),
        ):
            with self.subTest(name):
                clock = itertools.chain([start] * 5, itertools.repeat(start + 5.001))  # 5 entries in time, then late
                counting = _CountingScandir()
                with mock.patch.object(ss, "_now", side_effect=lambda: next(clock)), mock.patch.object(
                    ss.os, "scandir", counting
                ), self.assertRaises(errs.ScanBounded) as cm:
                    run()
                self.assertEqual((cm.exception.word, cm.exception.limit), ("w", "5 s"))
                self.assertLessEqual(counting.count, 6)  # on the next entry, not after the listing

    def test_scan_deadline_shares_the_lists_clock(self):
        import time
        from unittest import mock

        from sdlc_engine.core import errors as errs
        from sdlc_engine.core import lists

        ss = self.scan()
        self.assertIs(ss._now, time.monotonic)  # the clock ListSet's 10 s deadline reads
        self.assertEqual(ss.SCAN_SECONDS, 5)
        before = time.monotonic()
        ls = lists.ListSet(str(self.plugin), str(self.repo))
        self.assertTrue(before <= ls.started <= time.monotonic())
        self.assertEqual(ls._stop, ls.started + lists.DEADLINE)
        (self.repo / "src" / "b.py").write_text("x\n")
        pats = ss.patterns(self.repo)
        for offset, raises in ((4.999, False), (5.001, True)):  # the default deadline is pats.started + 5
            with self.subTest(offset=offset), mock.patch.object(ss, "_now", return_value=pats.started + offset):
                if raises:
                    with self.assertRaises(errs.ScanBounded):
                        ss.check_shell("cat src/*.py", str(self.repo), str(self.repo), pats)
                else:
                    self.assertIsNone(ss.check_shell("cat src/*.py", str(self.repo), str(self.repo), pats))

    def test_grep_and_glob_bounded(self):
        from unittest import mock

        from sdlc_engine.core import errors as errs
        from sdlc_engine.core import model as m

        ss = self.scan()
        far = self.home / ("a" * 150) / ("b" * 150)  # outside the repo: the scan lists it (ancestor_hit)
        far.mkdir(parents=True)
        (far / "f.txt").write_text("x\n")
        for tool_paths in ([(str(far), "search-root")], [(str(far), "search-root"), ("*", "glob")]):  # Grep, Glob
            with self.subTest(paths=tool_paths), mock.patch.object(ss, "_now", return_value=float("inf")):
                d = self.call("search", tool_paths)
                self.assertRule(d, "G-FAIL-03")
                self.assertEqual(d.hook, "zouj-ai-sdlc")
                self.assertIn(m.short(str(far)), d.reason)
                self.assertIn("…", d.reason)  # the word is cut to 200 bytes
                self.assertIn("5 s", d.reason)
                self.assertIn("narrow the glob", d.procedure)
        bounded = errs.ScanBounded("/*/*/*/*/*/*", "1,024 directory entries")
        with mock.patch.object(ss, "check_search", side_effect=bounded):
            d = self.call("search", [(str(far), "search-root")])
        self.assertRule(d, "G-FAIL-03")
        self.assertIn("'/*/*/*/*/*/*'", d.reason)
        self.assertIn("1,024 directory entries", d.reason)
        self.assertIn("BLOCKED [G-FAIL-03] by zouj-ai-sdlc:", d.message())
        self.assertIn("sdlc why G-FAIL-03", d.message())
        # a small search outside the repo is still allowed in time
        self.assertRule(self.call("search", [(str(far), "search-root")]), None)


class Adapter(unittest.TestCase):
    """S7 (AC-2, AC-3): the Claude Code adapter: hook JSON → ToolCall → decide() → exit status and stderr."""

    def test_corpus_through_the_adapter(self):
        import json
        from concurrent.futures import ThreadPoolExecutor

        sys.path.insert(0, str(ROOT / "tests"))
        import guard_corpus

        from sdlc_engine.adapters import claude_code

        known = set(claude_code.HOOKS.values())  # 0023 S1: the hooks the adapter decides; S7 adds the other three
        entries = [e for e in json.loads(guard_corpus.FIXTURE.read_text()) if e["hook"] in known]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda e: guard_corpus.run_case(e, via="adapter"), entries))
        for e, (rc, rule, err) in zip(entries, results):
            with self.subTest(e["id"], payload=e.get("payload") or e.get("raw")):
                self.assertEqual((rc, rule), (e["rc"], e["rule"]), err)
                if e["rule"] != "G-FAIL-02":
                    self.assertEqual(err, e["stderr"])

    def run_main(self, name, stdin, env=None):
        import io
        from unittest import mock

        from sdlc_engine.adapters import claude_code

        err = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(stdin)), mock.patch.object(sys, "stderr", err):
            with mock.patch.dict("os.environ", env or {}, clear=False):
                rc = claude_code.main([name])
        return rc, err.getvalue()

    def test_bad_json(self):
        for name in ("read", "files"):
            for stdin in ("not json", "[1, 2]", ""):
                with self.subTest(name=name, stdin=stdin):
                    rc, err = self.run_main(name, stdin)
                    self.assertEqual(rc, 2)
                    self.assertIn(f"BLOCKED [G-FAIL-02] by guard-{name}:", err)
                    self.assertIn("(details: `sdlc why G-FAIL-02`)", err)

    def test_a_crash_outside_decide_fails_closed(self):
        from unittest import mock

        from sdlc_engine.adapters import claude_code

        with mock.patch.object(claude_code, "to_call", side_effect=KeyError("boom")):
            rc, err = self.run_main("files", '{"tool_input": {"file_path": "x"}}')
        self.assertEqual(rc, 2)
        self.assertIn("BLOCKED [G-FAIL-05] by guard-files:", err)
        self.assertIn("KeyError", err)
        rc, err = self.run_main("nonsense", "{}")
        self.assertEqual((rc, "G-FAIL-05" in err), (2, True))

    def test_maps_the_payload(self):
        from sdlc_engine.adapters import claude_code

        env = {"CLAUDE_PROJECT_DIR": "/r", "CLAUDE_PLUGIN_ROOT": "/p", "HOME": "/h", "PATH": "/a::/b"}
        c = claude_code.to_call("read", {"tool_name": "Glob", "tool_input": {"pattern": "~/x*", "path": "~"}}, "", env)
        self.assertEqual(c.action, "search")
        self.assertEqual([(a.value, a.role) for a in c.paths], [("/h", "search-root"), ("/h/x*", "glob")])
        u = claude_code.to_call("read", {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": "~someone"}}, "", env)
        self.assertEqual([(a.value, a.raw, a.role) for a in u.paths], [("/hsomeone", "~someone", "search-root")])  # S12
        self.assertEqual((c.project_root, c.plugin_root, c.home, c.path_dirs), ("/r", "/p", "/h", ("/a", "", "/b")))
        g = claude_code.to_call("read", {"tool_name": "Grep", "tool_input": {"pattern": ".env", "glob": "*.py"}}, "", env)
        self.assertEqual([(a.value, a.role) for a in g.paths], [("*.py", "glob")])  # Grep's pattern is a regex
        raw = '{"tool_input": {"file_path": "~/a", "content": "\\u0041KIA"}}'
        import json

        w = claude_code.to_call("files", json.loads(raw), raw, env)
        self.assertEqual([(a.value, a.role) for a in w.paths], [("~/a", "target")])  # guard-files never expanded ~
        self.assertIn(raw, w.content)
        self.assertIn("AKIA", w.content)  # the decoded strings too: an escaped key is still seen

    def test_imports_stay_light(self):
        import subprocess

        code = (
            "import io, sys; sys.path.insert(0, sys.argv[1]); sys.stdin = io.StringIO(sys.argv[2])\n"
            "from sdlc_engine.adapters.claude_code import main\n"
            "rc = main(['read'])\n"
            "print(' '.join(sorted(m for m in sys.modules if m.startswith('sdlc_engine') or m in ('dataclasses', 'inspect', 'typing', 'pathlib'))))"
        )
        payload = '{"tool_name": "Grep", "tool_input": {"pattern": "x", "path": "src"}}'
        r = subprocess.run([sys.executable, "-I", "-c", code.replace("['read']", "['read']"), str(ROOT / "lib"), payload],
                           capture_output=True, text=True)  # fmt: skip
        loaded = r.stdout.split()
        self.assertIn("sdlc_engine.core.port", loaded, r.stderr)
        for heavy in ("sdlc_engine.cli", "sdlc_engine.approvals", "sdlc_engine.lifecycle", "sdlc_engine.setup",
                      "sdlc_engine.guards", "sdlc_engine.machine"):  # fmt: skip
            self.assertNotIn(heavy, loaded)
        # 0022 S10 (AC-5, latency): a write loads neither the read rule and its scan nor dataclasses/inspect/typing
        write = '{"tool_name": "Write", "tool_input": {"file_path": "src/x.py", "content": "x"}}'
        r = subprocess.run([sys.executable, "-I", "-c", code.replace("['read']", "['files']"), str(ROOT / "lib"), write],
                           capture_output=True, text=True)  # fmt: skip
        loaded = r.stdout.split()
        self.assertIn("sdlc_engine.core.rules.files", loaded, r.stderr)
        for heavy in ("sdlc_engine.core.rules.read", "sdlc_engine.secret_scan", "sdlc_engine.shell", "dataclasses", "inspect", "typing"):
            self.assertNotIn(heavy, loaded)


class Payloads(unittest.TestCase):
    """S13 (review round 1 MINOR, LOW): malformed payloads and a broken environment fail closed as on main, or stricter;
    NotebookEdit's notebook_path goes through the file rules."""

    setUp = Rules.setUp
    init = Rules.init

    def run_main(self, name, payload, **env):
        import io
        import json
        import os
        from unittest import mock

        from sdlc_engine.adapters import claude_code

        base = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.home),
                "CLAUDE_PROJECT_DIR": str(self.repo), "CLAUDE_PLUGIN_ROOT": str(self.plugin)}  # fmt: skip
        base.update({k: v for k, v in env.items() if v is not None})
        for k, v in env.items():
            if v is None:
                base.pop(k, None)
        raw = payload if isinstance(payload, str) else json.dumps(payload)
        err = io.StringIO()
        with mock.patch.object(sys, "stdin", io.StringIO(raw)), mock.patch.object(sys, "stderr", err), \
                mock.patch.dict(os.environ, base, clear=True):  # fmt: skip
            rc = claude_code.main([name])
        out = err.getvalue()
        rule = out.split("BLOCKED [", 1)[1].split("]", 1)[0] if "BLOCKED [" in out else None
        return rc, rule, out

    def assertBlocks(self, result, rule):
        rc, got, out = result
        self.assertEqual((rc, got), (2, rule), out)

    def test_tool_input_must_be_an_object(self):
        for name in ("read", "files"):
            for ti in ("x", [".env"], 5):
                with self.subTest(name, ti=ti):
                    self.assertBlocks(self.run_main(name, {"tool_name": "Read", "tool_input": ti}), "G-FAIL-02")

    def test_path_fields_must_be_strings(self):
        cases = [
            ("read", {"tool_name": "Read", "tool_input": {"file_path": 5}}),
            ("read", {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": [".env"]}}),
            ("read", {"tool_name": "Grep", "tool_input": {"pattern": "x", "glob": {"a": 1}}}),
            ("read", {"tool_name": "Glob", "tool_input": {"pattern": 3}}),
            ("files", {"tool_name": "Write", "tool_input": {"file_path": 5, "content": "x"}}),
            ("files", {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": [1], "new_source": "x"}}),
        ]
        for name, payload in cases:
            with self.subTest(name, payload=payload):
                self.assertBlocks(self.run_main(name, payload), "G-FAIL-02")
        ok = self.run_main("read", {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": None}})
        self.assertEqual(ok[0], 0, ok[2])  # null is a missing field, as before

    def test_nul_in_a_path(self):
        self.assertBlocks(self.run_main("read", {"tool_name": "Read", "tool_input": {"file_path": ".e\u0000nv"}}), "G-FAIL-05")
        self.assertBlocks(self.run_main("files", {"tool_name": "Write", "tool_input": {"file_path": ".e\u0000nv", "content": "x"}}), "G-FAIL-05")

    def test_home_is_required(self):
        payloads = {"read": {"tool_name": "Read", "tool_input": {"file_path": "src/app.py"}},
                    "files": {"tool_name": "Write", "tool_input": {"file_path": "src/app.py", "content": "x"}}}  # fmt: skip
        for name, payload in payloads.items():
            self.assertEqual(self.run_main(name, payload)[0], 0)  # control
            for home in (None, "", "relative/home"):
                with self.subTest(name, home=home):
                    self.assertBlocks(self.run_main(name, payload, HOME=home), "G-FAIL-05")

    def test_project_root_must_be_an_existing_absolute_directory(self):
        payloads = {"read": {"tool_name": "Read", "tool_input": {"file_path": "src/app.py"}},
                    "files": {"tool_name": "Write", "tool_input": {"file_path": "src/app.py", "content": "x"}}}  # fmt: skip
        for name, payload in payloads.items():
            for root in ("repo", str(self.repo / "nowhere"), str(self.repo / "src" / "app.py")):
                with self.subTest(name, root=root):
                    self.assertBlocks(self.run_main(name, payload, CLAUDE_PROJECT_DIR=root), "G-FAIL-05")

    def test_a_git_failure_counts_as_initialized(self):
        import subprocess
        from unittest import mock

        from sdlc_engine.core.rules import common

        write = {"tool_name": "Write", "tool_input": {"file_path": "package-lock.json", "content": "{}"}}
        self.assertEqual(self.run_main("files", write)[0], 0)  # control: not initialized, no protected-paths rule
        for failure in (subprocess.TimeoutExpired("git", 10), OSError("no git")):
            with self.subTest(type(failure).__name__):
                with mock.patch.object(common.subprocess, "run", side_effect=failure):
                    self.assertBlocks(self.run_main("files", write), "G-FILE-04")

    def test_notebook_path_is_checked(self):
        nb = lambda p: {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": p, "new_source": "x"}}  # noqa: E731
        self.assertBlocks(self.run_main("files", nb(".env")), "G-SEC-04")
        self.assertBlocks(self.run_main("files", nb(f"{self.plugin}/lib/x.ipynb")), "G-TOOL-01")
        self.assertBlocks(self.run_main("files", nb(f"{self.home}/bin/x.ipynb")), "G-TOOL-04")
        self.init()
        self.assertBlocks(self.run_main("files", nb("legacy/a.ipynb")), "G-FILE-04")
        for empty in ({"new_source": "x"}, {"notebook_path": "", "new_source": "x"}):
            rc, _, out = self.run_main("files", {"tool_name": "NotebookEdit", "tool_input": empty})
            self.assertEqual(rc, 0, out)
        self.assertEqual(self.run_main("files", nb("src/n.ipynb"))[0], 0)


DEPLOY_SH = ROOT / "hooks" / "guard-deploy.sh"
EXTRA_TOKENS = ("prod", "production", "prodx", "prd", "live", "PROD", ";", "&", "|", " ", "-", "x", "é")
DEPLOY_PROCEDURE = (
    "Reason: production is a human gate. The agent stops at staging.\n"
    "Procedure: run /zouj-ai-sdlc:deploy to produce the handoff note; a named approver then approves the 'production'\n"
    "environment in the GitHub 'deploy' workflow, or runs 'make deploy ENV=prod' themselves."
)


def _bash_says(regex, lines, locale):
    """bash's own `[[ $l =~ $R ]]` status on each line (0 match, 1 no match, 2 a bad regex), one process per call."""
    import os
    import subprocess

    script = 'while IFS= read -r l; do [[ $l =~ $R ]]; echo $?; done'
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": locale, "R": regex}
    data = "".join(line + "\n" for line in lines).encode("utf-8", "surrogateescape")
    r = subprocess.run(["bash", "-c", script], input=data, capture_output=True, env=env, check=True)
    return [int(x) for x in r.stdout.split()]


def _generated(pieces, rnd, n):
    """n commands built from a pattern's literals and EXTRA_TOKENS: most follow the pattern's order with noise between
    its pieces (near misses), the rest are random words."""
    lits = sorted({w for groups, _ in pieces for g in groups for w in g})
    pool = lits + list(EXTRA_TOKENS)
    out = []
    for _ in range(n):
        words = []
        if rnd.random() < 0.3:
            words = [rnd.choice(pool) for _ in range(rnd.randint(1, 12))]
        else:
            for groups, bound in pieces:
                words += [rnd.choice(pool) for _ in range(rnd.choice((0, 0, 1, 2)))]
                if rnd.random() < 0.9:
                    words += [rnd.choice(g) for g in groups]
                    if bound and rnd.random() < 0.8:
                        words.append(rnd.choice(EXTRA_TOKENS))
            words += [rnd.choice(pool) for _ in range(rnd.choice((0, 1, 2)))]
        out.append("".join(words))
    return out


class Deploy(unittest.TestCase):
    """0023 S4 (AC-1, R-4): guard-deploy's rule in the core; its five patterns and P are evaluated by a linear
    scanner proven equal to bash's `[[ =~ ]]`."""

    GENERATED = 20000  # per pattern

    @classmethod
    def setUpClass(cls):
        from sdlc_engine.core.rules import deploy

        cls.deploy = deploy

    def decide(self, action, content, tool=""):
        return port.decide(call(action, content=content, hook="guard-deploy", tool=tool))

    def corpus_commands(self):
        import json

        sys.path.insert(0, str(ROOT / "tests"))
        import guard_corpus

        out = set()
        for e in json.loads(guard_corpus.FIXTURE.read_text()):
            ti = (e.get("payload") or {}).get("tool_input")
            if isinstance(ti, dict) and isinstance(ti.get("command"), str):
                c = self.deploy.normalise(ti["command"])
                if len(c.encode("utf-8", "surrogateescape")) <= self.deploy.MAX_BYTES:
                    out.add(c)
        return sorted(out)

    def test_constants_are_the_scripts_patterns(self):
        d = self.deploy
        src = DEPLOY_SH.read_text()
        self.assertIn(f"\nP='{d.P}'\n", src)
        for name, text in (("re_make", d.RE_MAKE), ("re_wf", d.RE_WF), ("re_tools", d.RE_TOOLS),
                           ("re_tools2", d.RE_TOOLS2), ("re_vercel", d.RE_VERCEL)):  # fmt: skip
            self.assertIn(f'\n  {name}="{text}"\n', src)
        self.assertIn('for re in "$re_make" "$re_wf" "$re_tools" "$re_tools2" "$re_vercel"; do', src)
        expanded = tuple(t.replace("${P}", d.P) for t in (d.RE_MAKE, d.RE_WF, d.RE_TOOLS, d.RE_TOOLS2, d.RE_VERCEL))
        self.assertEqual(tuple(regex for regex, _ in d.PATTERNS), expanded)  # the script's order

    def test_scanner_equals_bash(self):
        import random
        from concurrent.futures import ThreadPoolExecutor

        d = self.deploy
        corpus = self.corpus_commands()
        self.assertGreater(len(corpus), 250)
        jobs = []
        for i, (regex, parts) in enumerate(d.PATTERNS + ((d.P, d.P_PARTS),)):
            lines = corpus + _generated(d.pieces(regex), random.Random(4023 + i), self.GENERATED)
            for locale in ("C", "C.UTF-8"):
                jobs.append((regex, parts, lines, locale))
        with ThreadPoolExecutor(max_workers=12) as pool:
            said = list(pool.map(lambda j: _bash_says(j[0], j[2], j[3]), jobs))
        scanner_only = []
        for (regex, parts, lines, locale), rcs in zip(jobs, said):
            with self.subTest(regex=regex, locale=locale):
                self.assertEqual(len(rcs), len(lines))
                self.assertNotIn(2, rcs)
                got = [d.scan(parts, line) for line in lines]
                missed = [line for line, rc, g in zip(lines, rcs, got) if rc == 0 and not g]
                self.assertEqual(missed[:5], [], f"bash matches, the scanner doesn't ({len(missed)})")
                scanner_only += [(regex, locale, line) for line, rc, g in zip(lines, rcs, got) if rc == 1 and g]
                hits = sum(got[len(corpus):])
                self.assertGreater(hits, self.GENERATED // 20)  # the generated commands reach both outcomes
                self.assertLess(hits, self.GENERATED - self.GENERATED // 20)
        for regex, locale, line in scanner_only[:20]:  # stricter than bash: listed for the Deviation log
            print(f"scanner-only match ({locale}) {regex!r}: {line!r}", file=sys.stderr)
        self.assertEqual(scanner_only, [])

    def test_p_bridges_a_delimiter(self):
        d = self.deploy
        tools2 = d.PATTERNS[3][1]
        for text, want in (("kubectl prod;apply", True), ("kubectl prod live;apply", True),
                           ("kubectl prodx;apply", False), ("kubectl prod;x;apply", False),
                           ("kubectl prod|helm up", True), ("kubectl live& install", True)):  # fmt: skip
            with self.subTest(text):
                self.assertEqual(d.scan(tools2, d.normalise(text)), want)
                self.assertEqual(_bash_says(d.PATTERNS[3][0], [d.normalise(text)], "C"), [0 if want else 1])
                self.assertEqual(self.decide("shell", text).rule_id, "G-DEPLOY-01" if want else None)

    def test_worst_case_is_linear(self):
        import time

        d = self.deploy
        for unit in ("az up ", "kubectl prod;", "kubectl prodx ", "fly ;up prod", "make "):
            raw = (unit + ("deploy " * 10000 if unit == "make " else unit * 12000))[:65535]
            if raw.endswith(" "):
                raw = raw[:-1] + "x"
            with self.subTest(unit):
                self.assertEqual(len(d.normalise(raw).encode()), 65536)
                t = time.monotonic()
                dec = self.decide("shell", raw)
                spent = time.monotonic() - t
                self.assertIn(dec.rule_id, (None, "G-DEPLOY-01"))
                self.assertLess(spent, 1.0)

    def test_bound_and_messages(self):
        d = self.deploy
        # the normalisation the corpus pins
        self.assertEqual(d.normalise("make  deploy\tENV=prod\n\n"), "make deploy ENV=prod ")
        self.assertEqual(d.normalise("make deploy ENV=\"pr\\o'd\""), "make deploy ENV=prod ")
        self.assertEqual(d.normalise("a \x00 b\x00"), "a  b ")
        self.assertEqual(d.normalise("a \" b"), "a  b ")
        self.assertEqual(d.normalise("\v\f\r x"), " x ")
        self.assertEqual(d.normalise(""), " ")
        # the bound: 65,536 normalised bytes are checked, 65,537 are refused before any pattern
        self.assertIsNone(self.decide("shell", "x" * 65535).rule_id)
        self.assertIsNone(self.decide("shell", "é" * 32767 + "x").rule_id)
        over = self.decide("shell", "x" * 65536)
        self.assertEqual(
            over.message(),
            "BLOCKED [G-FAIL-05] by guard-deploy: the command is too long to check (over 65536 bytes), so it fails "
            "closed.\nProcedure: split the command, or write long content to a file with the Write tool first. "
            "(details: `sdlc why G-FAIL-05`)\n",
        )
        self.assertEqual(self.decide("shell", "make deploy ENV=prod " + "é" * 32760).rule_id, "G-FAIL-05")
        # G-DEPLOY-01 quotes the normalised command, trailing space kept, cut to 200 bytes
        self.assertEqual(
            self.decide("shell", "make deploy ENV='prod'").message(),
            "BLOCKED [G-DEPLOY-01] by guard-deploy: 'make deploy ENV=prod ' targets production.\n"
            + DEPLOY_PROCEDURE + " (details: `sdlc why G-DEPLOY-01`)\n",
        )
        long = "make deploy ENV=prod " + "é" * 300
        first = self.decide("shell", long).message().splitlines()[0]
        self.assertEqual(first, f"BLOCKED [G-DEPLOY-01] by guard-deploy: '{model.short(d.normalise(long))}' targets production.")
        self.assertTrue(first.endswith("é…' targets production."))
        self.assertIsNone(self.decide("shell", "make deploy ENV=staging").rule_id)
        self.assertIsNone(self.decide("shell", "").rule_id)
        # MCP: the arguments lowercased, ASCII only (the Kelvin sign U+212A stays, and isn't a-z)
        mcp = self.decide("mcp", '{"env":"PROD"}', tool="mcp__x__deploy")
        self.assertEqual(
            mcp.message(),
            "BLOCKED [G-DEPLOY-02] by guard-deploy: MCP tool mcp__x__deploy targets production.\n"
            + DEPLOY_PROCEDURE + " (details: `sdlc why G-DEPLOY-02`)\n",
        )
        self.assertEqual(self.decide("mcp", '{"env":"prodK"}', tool="mcp__a__deploy").rule_id, "G-DEPLOY-02")
        self.assertEqual(self.decide("mcp", "LIVE\n", tool="mcp__a__deploy").rule_id, "G-DEPLOY-02")
        for allowed in ('{"env":"reproduce"}', '{"env":"staging"}', "", '{"env":"Prodx"}'):
            self.assertIsNone(self.decide("mcp", allowed, tool="mcp__a__deploy").rule_id, allowed)
        # any other tool is allowed as today
        self.assertTrue(self.decide("other", "make deploy ENV=prod", tool="Write").allowed)

    def test_corpus_through_the_rule(self):
        """Each recorded guard-deploy payload, mapped as the adapter will (S7), gives the recorded decision."""
        import json

        sys.path.insert(0, str(ROOT / "tests"))
        import guard_corpus

        def text(v):
            if v is None or v is False:
                return ""
            return v if isinstance(v, str) else json.dumps(v, separators=(",", ":"), ensure_ascii=False)

        n = 0
        for e in json.loads(guard_corpus.FIXTURE.read_text()):
            if e["hook"] != "guard-deploy" or "payload" not in e:
                continue
            pl = e["payload"]
            tool, ti = pl.get("tool_name") or "", pl.get("tool_input")
            if tool == "Bash":
                action, content = "shell", text((ti or {}).get("command") if isinstance(ti, dict) else None)
            elif tool.startswith("mcp__"):
                action, content = "mcp", text(ti)
            else:
                action, content = "other", ""
            with self.subTest(e["id"]):
                dec = self.decide(action, content, tool=tool)
                self.assertEqual((0 if dec.allowed else 2, dec.rule_id), (e["rc"], e["rule"]))
                self.assertEqual(dec.message(), e["stderr"])
                n += 1
        self.assertGreater(n, 80)


class TestsRule(unittest.TestCase):
    """0023 S5 (AC-1, R-3): guard-tests' rule in the core. While the /fix test lock exists, the lock file (G-TEST-01)
    and test-paths matches (G-TEST-02) are read-only in each of three forms of the path: as written, lexical and
    physical. NotebookEdit's notebook_path is checked too (stress-test decision 4, stricter than main)."""

    LOCK = ".aiops/state/test-lock"
    MSG02 = (
        "BLOCKED [G-TEST-02] by guard-tests: '{rel}' is a test file and tests are locked during this fix.\n"
        "Reason: the approved failing test defines done; changing it would hide the bug.\n"
        "Procedure: change production code only. If the test itself is wrong, stop and ask the human to re-approve it."
        " (details: `sdlc why G-TEST-02`)\n"
    )
    MSG01 = (
        "BLOCKED [G-TEST-01] by guard-tests: the test lock can only be released by the Stop hook (make check green) or"
        " a human.\nProcedure: fix the code until make check passes. (details: `sdlc why G-TEST-01`)\n"
    )

    def setUp(self):
        import os
        import shutil
        import tempfile

        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        B = Path(os.path.realpath(self._tmp.name))
        self.repo, self.plugin, self.home = B / "repo", B / "plugin", B / "home"
        for d in (self.repo / ".aiops" / "state", self.repo / "tests", self.repo / "src", self.home):
            d.mkdir(parents=True)
        shutil.copytree(ROOT / "defaults", self.plugin / "defaults")
        (self.repo / "tests" / "test_x.py").write_text("assert True\n")
        (self.repo / "src" / "app.py").write_text("x\n")
        os.symlink("../tests", self.repo / "src" / "t")  # the corpus's `src/t` link
        os.symlink("../.aiops/state", self.repo / "src" / "s")  # a link to the lock's directory
        os.symlink("loop2", self.repo / "loop1")
        os.symlink("loop1", self.repo / "loop2")

    def lock(self):
        (self.repo / self.LOCK).write_text("")

    def project_list(self, content):
        cfg = self.repo / ".aiops" / "config"
        cfg.mkdir(parents=True, exist_ok=True)
        if content == "<dir>":
            (cfg / "test-paths").mkdir()
        else:
            (cfg / "test-paths").write_text(content)

    def decide(self, path, tool="Write", root=None):
        root = str(self.repo) if root is None else root
        c = model.ToolCall(
            action="write",
            paths=(model.PathArg(path, "target"),) if path else (),
            content="",
            cwd=root,
            project_root=root,
            plugin_root=str(self.plugin),
            home=str(self.home),
            path_dirs=(),
            hook="guard-tests",
            tool=tool,
        )
        return port.decide(c)

    def assertRule(self, d, rule):
        self.assertEqual(d.rule_id, rule, d.message())

    def spies(self):
        """Patch path resolution and the lists to record any use; the list of calls is returned."""
        from unittest import mock

        from sdlc_engine.core import paths
        from sdlc_engine.core.rules import tests as rule

        used = []

        def spy(name):
            def f(*a, **k):
                used.append(name)
                raise AssertionError(f"{name} was used")

            return f

        for target, name in ((paths, "real_path"), (paths, "lexical_path"), (rule, "ListSet")):
            p = mock.patch.object(target, name, side_effect=spy(name))
            p.start()
            self.addCleanup(p.stop)
        return used

    def test_port_has_the_key(self):
        self.assertIn(("guard-tests", "write"), port.RULES)

    def test_common_helpers(self):
        from sdlc_engine.core.lists import ListSet
        from sdlc_engine.core.rules import common

        self.assertEqual(common.test_lock("/r"), "/r/" + self.LOCK)
        lists = ListSet(str(self.plugin), str(self.repo))
        self.assertEqual(common.test_path_hit(lists, "tests/a.py")[0], "tests/*")
        self.assertIsNone(common.test_path_hit(lists, "src/app.py"))
        self.project_list("e2e/* end-to-end tests\n")  # optional project list, after the plugin's
        self.assertEqual(common.test_path_hit(ListSet(str(self.plugin), str(self.repo)), "e2e/a.js")[0], "e2e/*")
        (self.plugin / "defaults" / "test-paths").unlink()  # the plugin's list is required
        with self.assertRaises(errors.ListUnusable):
            common.test_path_hit(ListSet(str(self.plugin), str(self.repo)), "src/app.py")

    def test_lock_off_allows_before_any_path_work(self):
        used = self.spies()
        for path in ("tests/test_x.py", self.LOCK, "x" * 5000, "src/a\nb.py", "loop1/x", ""):
            with self.subTest(path=path[:40]):
                self.assertTrue(self.decide(path).allowed)
        self.assertEqual(used, [])
        self.assertTrue(self.decide("tests/test_x.py", root=str(self.repo / "missing")).allowed)

    def test_raw_bound_before_any_other_work(self):
        self.lock()
        used = self.spies()
        for path in ("x" * 4097, "tests/" + "x" * 4091, "é" * 2049):  # bytes, not characters
            with self.subTest(n=len(path)):
                d = self.decide(path)
                self.assertRule(d, "G-FAIL-05")
                self.assertIn("the path is too long to check (over 4096 bytes)", d.message())
        self.assertEqual(used, [])

    def test_raw_bound_boundary(self):
        self.lock()
        d = self.decide("tests/" + "x" * 4090)  # 4096 bytes: checked, a test path as written
        self.assertRule(d, "G-TEST-02")

    def test_lock_file_in_each_form(self):
        self.lock()
        r = str(self.repo)
        for path in (self.LOCK, "./" + self.LOCK, "src/../" + self.LOCK, f"{r}/{self.LOCK}", f"{r}//{self.LOCK}",
                     ".//" + self.LOCK, "src/s/test-lock", f"{r}/src/s/test-lock"):  # fmt: skip
            for tool in ("Write", "Edit"):
                with self.subTest(path=path, tool=tool):
                    d = self.decide(path, tool)
                    self.assertRule(d, "G-TEST-01")
                    self.assertEqual(d.message(), self.MSG01)

    def test_test_path_in_each_form(self):
        self.lock()
        r = str(self.repo)
        for path, shown in (
            ("tests/test_x.py", "tests/test_x.py"),  # as written
            ("src/../tests/test_x.py", "src/../tests/test_x.py"),  # lexical
            (f"{r}//tests/test_x.py", "/tests/test_x.py"),  # lexical (`//`): the block names the raw rel
            ("src/t/test_x.py", "src/t/test_x.py"),  # physical, through the link
            (f"{r}/src/t/test_x.py", "src/t/test_x.py"),
            ("src/test/java/AppTest.java", "src/test/java/AppTest.java"),
            ("a_test.go", "a_test.go"),
        ):
            with self.subTest(path=path):
                d = self.decide(path)
                self.assertRule(d, "G-TEST-02")
                self.assertEqual(d.message(), self.MSG02.format(rel=shown))

    def test_production_code_is_allowed(self):
        self.lock()
        for path in ("src/app.py", "src/main/java/App.java", f"{self.repo}/src/new.py", "e2e/a.js", "src/./app.py"):
            with self.subTest(path=path):
                self.assertTrue(self.decide(path).allowed, self.decide(path).message())

    def test_empty_path_is_checked_as_today(self):
        self.lock()
        self.assertTrue(self.decide("").allowed)
        self.project_list("* everything\n")  # rel "" is matched against the lists, as main's is_test_path did
        self.assertEqual(self.decide("").message(), self.MSG02.format(rel=""))

    def test_unresolvable_paths_fail_closed(self):
        self.lock()
        r = str(self.repo)
        for path, note in (
            ("src/a\nb.py", "the path contains a newline"),
            ("loop1/x", "too many levels of symbolic links"),
            ("src/app.py/x", f"'{r}/src/app.py' is not a searchable directory"),
            ("/proc/self/cwd/x", "a link under /proc depends on the process that reads it"),
        ):
            with self.subTest(path=path):
                d = self.decide(path)
                self.assertRule(d, "G-FAIL-05")
                self.assertEqual(
                    d.message(),
                    f"zouj-ai-sdlc: can't resolve '{path}': {note}\n"
                    f"BLOCKED [G-FAIL-05] by guard-tests: the path '{path}' can't be resolved (see the reason above),"
                    " so it fails closed.\n"
                    f"Procedure: {port.PATH_PROCEDURE} (details: `sdlc why G-FAIL-05`)\n",
                )
        # a test path as written blocks before its form is resolved (main's order)
        self.assertRule(self.decide("tests/a\nb.py"), "G-TEST-02")

    def test_unusable_list_fails_closed(self):
        self.lock()
        self.project_list("<dir>")
        d = self.decide("src/app.py")
        self.assertRule(d, "G-FAIL-06")
        self.assertIn("the pattern list 'test-paths' can't be used", d.message())
        self.assertRule(self.decide("tests/test_x.py"), "G-TEST-02")  # the plugin's hit comes first

    def test_project_list_entry_matches(self):
        self.lock()
        self.assertTrue(self.decide("e2e/a.js").allowed)
        self.project_list("e2e/* end-to-end tests\n")
        self.assertEqual(self.decide("e2e/a.js").message(), self.MSG02.format(rel="e2e/a.js"))

    def test_notebook_path_is_checked(self):
        """Stress-test decision 4: NotebookEdit's target (the adapter maps notebook_path) is checked; main allowed it."""
        self.lock()
        d = self.decide("tests/n.ipynb", tool="NotebookEdit")
        self.assertEqual(d.message(), self.MSG02.format(rel="tests/n.ipynb"))
        self.assertTrue(self.decide("src/n.ipynb", tool="NotebookEdit").allowed)

    STRICTER = {  # corpus id -> the decision now, logged (stress-test decision 4)
        "tests-034-init": ("G-TEST-02", MSG02.format(rel="tests/n.ipynb")),
    }

    def test_corpus_through_the_rule(self):
        """Each recorded guard-tests payload, mapped as the adapter will (S7), gives the recorded decision, or the
        logged stricter one."""
        import json

        sys.path.insert(0, str(ROOT / "tests"))
        import guard_corpus

        def text(v):
            if v is None:
                return ""
            return v if isinstance(v, str) else json.dumps(v)

        n, stricter = 0, set()
        for e in json.loads(guard_corpus.FIXTURE.read_text()):
            if e["hook"] != "guard-tests" or "payload" not in e:
                continue
            fx = guard_corpus.Fixture(e["setup"], e.get("lists"), e.get("files"))
            try:
                ti = fx.fill(e["payload"]).get("tool_input") or {}
                path = text(ti.get("file_path")) or text(ti.get("notebook_path"))
                c = model.ToolCall(
                    action="write", paths=(model.PathArg(path, "target"),) if path else (), content="",
                    cwd=str(fx.root), project_root=str(fx.root), plugin_root=str(ROOT), home=str(fx.home),
                    path_dirs=(), hook="guard-tests", tool=text(e["payload"].get("tool_name")),
                )  # fmt: skip
                d = port.decide(c)
                got = (0 if d.allowed else 2, d.rule_id, fx.unfill(d.message()))
            finally:
                fx.close()
            want = (e["rc"], e["rule"], e["stderr"])
            if e["id"] in self.STRICTER:
                stricter.add(e["id"])
                want = (2, *self.STRICTER[e["id"]])
            with self.subTest(e["id"]):
                self.assertEqual(got, want)
            n += 1
        self.assertEqual(stricter, set(self.STRICTER))
        self.assertGreater(n, 40)


if __name__ == "__main__":
    unittest.main()

