"""0053 S16 (AC-1 to AC-4; contracts 5, 6, 9, 10, 15): `bind` and `unbind` with the engine they run from: where it may
be, who confirms it, the engines record, the machine-local files, and what an agent's run leaves to the human."""

import contextlib
import os
import subprocess
import unittest
from unittest import mock

from helpers import ROOT, PlacedEngine, RepoCase, engine_placed

from sdlc_engine import engine_record, engine_roots, lifecycle

LOCAL = {"codex": lifecycle.LOCAL_FILES["codex"], "opencode": lifecycle.LOCAL_FILES["opencode"]}
MARKERS = ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "OPENCODE")
SHOWN = "Engines record (~/.config/zouj-ai-sdlc/engines):"


class Case(PlacedEngine, RepoCase):
    def setUp(self):
        super().setUp()
        self.record = self.temp_home / ".config" / "zouj-ai-sdlc" / "engines"
        self.local = self.root / lifecycle.LOCAL_LEDGER
        self.to_execution()
        self.git("add", "-A")
        self.git("commit", "-qm", "artifacts")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, env=self.env, check=True, capture_output=True, text=True).stdout

    def engine(self, name):
        lib = self.temp_home / "opt" / name / "lib"
        lib.mkdir(parents=True, exist_ok=True)
        return engine_record.Engine("/usr/bin/python3", str(lib), "1.2.3")

    @contextlib.contextmanager
    def running(self, engine, placement=None, tty=None, answer=None):
        """Commands run from `engine`, at an accepted location; `placement` None leaves the real rule."""
        from sdlc_engine import setup

        with contextlib.ExitStack() as s:
            s.enter_context(mock.patch.object(engine_record, "running", lambda: engine))
            real = engine_record.placement
            if tty is not None:
                s.enter_context(mock.patch.object(setup, "_is_tty", lambda: tty))
            ask = mock.Mock(side_effect=[answer] if answer is not None else AssertionError("prompted"))
            s.enter_context(mock.patch("builtins.input", ask))

            @contextlib.contextmanager
            def placed():
                with engine_placed(), mock.patch.object(
                        engine_record, "placement", (lambda *a: placement) if placement else real):  # fmt: skip
                    yield

            self.placed = placed
            try:
                yield ask
            finally:
                del self.placed

    def ok(self, *args, **kw):
        r = self.run_sdlc(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def refused(self, *args, parts=(), **kw):
        """Exit 1, `parts` on stderr, and nothing written anywhere."""
        before = self.snapshot()
        r = self.run_sdlc(*args, **kw)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        for part in parts:
            self.assertIn(part, r.stderr)
        self.assertEqual(self.snapshot(), before)
        return r

    def snapshot(self):
        out = {}
        for base in (self.root, self.temp_home):
            for d, dirs, files in os.walk(base):
                if ".git" in dirs:
                    dirs.remove(".git")
                for name in files:
                    p = os.path.join(d, name)
                    with open(p, "rb") as f:
                        out[p] = f.read()
        return out


class Bind(Case):
    def test_records_and_ignores(self):
        e = self.engine("one")
        for harness in ("codex", "opencode"):
            with self.subTest(harness), self.running(e, "static"):
                out = self.ok("bind", harness)
                self.assertEqual(f"{SHOWN} added ~/opt/one/lib." in out, harness == "codex", out)
                for path in LOCAL[harness]:
                    self.assertIn(e.lib, (self.root / path).read_text(), path)
                    self.assertIn(path, lifecycle.load(self.root)["projections"])
                    self.assertIn(f'"{path}"', self.local.read_text())
                    self.assertNotIn(f'"{path}"', (self.root / lifecycle.STATE).read_text())
                    self.assertIn("/" + path, (self.root / ".gitignore").read_text().splitlines())
                self.assertEqual(engine_roots.read_record(str(self.temp_home)), (e.lib,))
        changed = self.git("status", "--porcelain", "-uall")
        self.assertIn(".gitignore", changed)
        self.assertIn("AGENTS.md", changed)
        for path in lifecycle.LOCAL_PATHS:
            self.assertNotIn(path, changed)
        with self.running(e, "static"):
            before = self.snapshot()
            self.assertNotIn("Engines record", self.ok("bind", "codex"))
            self.assertEqual(self.snapshot(), before)

    def test_dry_run_writes_nothing(self):
        with self.running(self.engine("one"), "static"):
            before = self.snapshot()
            out = self.ok("bind", "codex", "--dry-run")
            self.assertEqual(self.snapshot(), before)
            self.assertIn("+/.codex/hooks.json", out)
            self.ok("bind", "codex")
            self.assertEqual(self.ok("bind", "codex", "--dry-run"), "No changes.\n")

    def test_two_engines_one_record(self):
        one, two = self.engine("one"), self.engine("two")
        other = self.root.parent / f"{self.root.name}-b"
        self.addCleanup(__import__("shutil").rmtree, other, True)
        subprocess.run(["git", "clone", "-q", str(self.root), str(other)], check=True, env=self.env, capture_output=True)
        with self.running(one, "static"):
            self.ok("bind", "codex")
        root, self.root = self.root, other
        try:
            with self.running(two, "static"):
                self.ok("bind", "opencode")
        finally:
            self.root = root
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (one.lib, two.lib))

    def test_unbind_keeps_existing(self):
        one, two = self.engine("one"), self.engine("two")
        for e, harness in ((one, "codex"), (two, "opencode")):
            with self.running(e, "static"):
                self.ok("bind", harness)
        os.rmdir(two.lib)
        with self.running(one, "static"):
            out = self.ok("unbind", "codex")
        self.assertIn(f"{SHOWN} dropped ~/opt/two/lib (its directory is gone).", out)
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (one.lib,))
        lines = (self.root / ".gitignore").read_text().splitlines()
        for path in LOCAL["codex"]:
            self.assertFalse((self.root / path).exists())
            self.assertNotIn("/" + path, lines)
        for path in LOCAL["opencode"]:
            self.assertIn("/" + path, lines)
        os.rmdir(one.lib)
        with self.running(one, "static"):
            self.ok("unbind", "opencode")
        self.assertEqual(self.record.read_text(), engine_roots.HEADER + "\n")  # never deleted
        self.assertFalse((self.root / ".gitignore").exists())

    def test_unbind_keeps_ignoring_an_edited_file(self):
        with self.running(self.engine("one"), "static"):
            self.ok("bind", "codex")
            launcher = self.root / LOCAL["codex"][0]
            launcher.write_bytes(launcher.read_bytes() + b"# ours\n")
            self.assertIn("kept " + LOCAL["codex"][0], self.ok("unbind", "codex"))
        self.assertIn("/" + LOCAL["codex"][0], (self.root / ".gitignore").read_text().splitlines())

    def test_location_refused_writes_nothing(self):
        e = self.engine("one")
        inside = self.root / "vendor" / "lib"
        inside.mkdir(parents=True)
        for harness in ("codex", "opencode"):
            for engine, why in ((e._replace(lib=str(inside)), "inside the project root"), (e, "others can write")):
                with self.subTest(harness=harness, why=why), \
                        mock.patch.object(engine_record, "running", lambda engine=engine: engine):  # fmt: skip
                    self.placed = contextlib.nullcontext  # the real checks: this HOME is under /tmp
                    parts = (f"sdlc bind {harness} refused [G-FAIL-07]", why, "Procedure: install the engine outside")
                    self.refused("bind", harness, parts=parts)
                    self.refused("bind", harness, "--dry-run", parts=parts)
                    self.refused("bind", harness, parts=parts, env={"CLAUDECODE": "1"})
        before = self.snapshot()
        r = RepoCase.run_sdlc(self, "bind", "codex")  # this checkout, through bin/sdlc
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("refused [G-FAIL-07]: the engine directory", r.stderr)
        self.assertEqual(self.snapshot(), before)
        self.assertTrue((ROOT / ".git").exists())

    def test_unplaced_confirmation(self):
        e = self.engine("mine")
        parts = ("sdlc bind codex refused [G-FAIL-07]", "'~/opt/mine/lib'", "not recorded on this machine",
                 "bind codex, and type record when asked")  # fmt: skip
        with self.running(e, tty=False):
            self.refused("bind", "codex", parts=parts)
        with self.running(e, tty=True) as ask:
            self.refused("bind", "codex", "--dry-run", parts=parts)
            ask.assert_not_called()
        for answer in ("", "yes", "Record"):
            with self.subTest(answer=answer), self.running(e, tty=True, answer=answer):
                self.refused("bind", "codex", parts=parts)
        with self.running(e, tty=True, answer="record") as ask:
            self.assertIn("added ~/opt/mine/lib", self.ok("bind", "codex"))
            ask.assert_called_once()
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (e.lib,))
        with self.running(e, tty=True) as ask:  # recorded: asked once
            self.ok("bind", "codex")
            self.ok("bind", "opencode")
            ask.assert_not_called()

    def test_codex_has_no_marker(self):
        """A session Codex runs looks like this: no marker, no terminal."""
        e = self.engine("mine")
        with self.running(e, tty=False):
            r = self.refused("bind", "codex")
            self.assertIn("/usr/bin/python3 -I -m sdlc_engine.cli bind codex, and type record", r.stderr)
        with self.running(e, "static", tty=False):
            self.ok("bind", "codex")
        with self.running(e, tty=False):  # recorded now
            self.ok("bind", "opencode")

    def test_unreadable_record_refused_first(self):
        self.record.parent.mkdir(parents=True, mode=0o700)
        self.record.write_text("engines\n")
        self.record.chmod(0o600)
        with self.running(self.engine("one"), "static"):
            self.refused("bind", "codex", parts=("sdlc bind codex refused [G-FAIL-05]: the engines record can't be read",
                                                 "Procedure: run sdlc repair in your own terminal"))  # fmt: skip
            self.ok("bind", "gemini")

    def test_record_failure_after_the_files(self):
        """The files are written and named; exit 1 says how to finish."""
        with self.running(self.engine("one"), "static"):
            for error in (engine_record.RecordRefused("another sdlc command is writing the engines record.", "x"),
                          OSError(28, "No space left on device")):  # fmt: skip
                with self.subTest(error=error), mock.patch.object(engine_record, "update", side_effect=error):
                    r = self.run_sdlc("bind", "codex")
                    self.assertEqual(r.returncode, 1, r.stdout)
                    self.assertTrue((self.root / LOCAL["codex"][0]).is_file())
                    self.assertIn(str(error).split("\n")[0].rstrip("."), r.stderr)
                    self.assertIn("sdlc repair", r.stderr)
                    self.assertNotIn("Nothing was written", r.stderr)

    def test_committed_binding_moves(self):
        with self.running(self.engine("one"), "static"):
            self.ok("bind", "codex")
            self.git("add", "-f", *LOCAL["codex"], ".aiops/install-state.json", "AGENTS.md")
            out = self.ok("bind", "codex")
        self.assertIn("run git rm --cached -- .codex/hooks.json .codex/sdlc-hook.sh, then commit", out)
        self.assertIn("~/.codex/hooks.json", out)

    def test_gitignore_link_refused(self):
        target = self.temp_home / "ignore"
        target.write_text("*.pyc\n")
        (self.root / ".gitignore").symlink_to(target)
        with self.running(self.engine("one"), "static"):
            self.refused("bind", "codex", parts=(".gitignore",))

    def test_claude_and_gemini_skip(self):
        with mock.patch.object(engine_record, "location_problems", side_effect=AssertionError("checked")), \
                mock.patch.object(engine_record, "placement", side_effect=AssertionError("placed")):  # fmt: skip
            self.placed = contextlib.nullcontext
            for harness in ("claude", "gemini"):
                self.ok("bind", harness)
                self.ok("unbind", harness)
        self.assertFalse(self.record.exists())


class Agent(Case):
    def test_markers_write_nothing(self):
        e = self.engine("one")
        for marker in MARKERS:
            for harness in ("codex", "opencode"):
                with self.subTest(marker=marker, harness=harness), self.running(e, "static"):
                    out = self.ok("bind", harness, env={marker: "1"})
                    for path in (*lifecycle.LOCAL_PATHS, ".gitignore", lifecycle.LOCAL_LEDGER):
                        self.assertFalse((self.root / path).exists(), path)
                    self.assertFalse(self.record.exists())
                    self.assertIn(LOCAL[harness][0], out)
                    self.assertIn(engine_record.held_message(e, str(self.temp_home), "bind", harness), out)
                    self.assertIn("~/opt/one/lib, version 1.2.3", out)
                    self.assertNotIn("Engines record (", out)

    def test_unplaced_refused(self):
        with self.running(self.engine("mine"), tty=True):
            for marker in MARKERS:
                with self.subTest(marker=marker):
                    self.refused("bind", "codex", parts=("refused [G-FAIL-07]", "the human's step"), env={marker: "1"})

    def test_current_binding_is_quiet(self):
        """Everything already written and recorded: an agent's bind has nothing to hand over."""
        with self.running(self.engine("one"), "static"):
            self.ok("bind", "codex")
            before = self.snapshot()
            self.assertNotIn("Not written", self.ok("bind", "codex", env={"CLAUDECODE": "1"}))
            self.assertEqual(self.snapshot(), before)

    def test_unbind_refused(self):
        e = self.engine("one")
        with self.running(e, "static"):
            self.ok("bind", "codex")
            command = engine_record.engine_command("unbind", "codex")
            for marker in MARKERS:
                with self.subTest(marker=marker):
                    self.refused("unbind", "codex", parts=(command,), env={marker: "1"})
            for path in (*LOCAL["codex"], lifecycle.LOCAL_LEDGER):  # a fresh clone: still the human's
                (self.root / path).unlink()
            self.refused("unbind", "codex", parts=(command,), env={"CLAUDECODE": "1"})

    def test_other_projections_unchanged(self):
        with self.running(self.engine("one"), "static"):
            self.ok("bind", "codex", env={"CLAUDECODE": "1"})
        self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
        self.assertIn("### Harness: codex", (self.root / "AGENTS.md").read_text())


if __name__ == "__main__":
    unittest.main()
