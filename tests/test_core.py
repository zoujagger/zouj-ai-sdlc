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

        d = port.decide(call(), rules={"read": broken})
        self.assertEqual(d.rule_id, "G-FAIL-05")
        self.assertIn("ZeroDivisionError: boom", d.reason)
        self.assertIn("by guard-read:", d.message())
        self.assertEqual(port.decide(call(action="unknown"), rules={}).rule_id, "G-FAIL-05")

    def test_decide_returns_the_rules_decision(self):
        allow = port.decide(call(), rules={"read": lambda c: model.ALLOW})
        self.assertTrue(allow.allowed)

        def raises_list(c):
            raise errors.ListUnusable("toolchain-paths")

        self.assertEqual(port.decide(call(), rules={"read": raises_list}).rule_id, "G-FAIL-06")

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

    def test_matching_past_the_deadline_fails_closed(self):
        self.project("*a*b x\n" * 1000)
        s = self.lists.ListSet(str(self.plugin), str(self.repo), deadline=0)
        with self.assertRaises(self.lists.errors.ListUnusable) as cm:
            s.match("secret-paths", "q" * 100)
        self.assertIn("too long", cm.exception.detail)


if __name__ == "__main__":
    unittest.main()
