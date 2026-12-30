"""0053 S15 (AC-1, AC-5; contract 15, ADR 0012): the four files that name this machine's engine are recorded in a ledger
of their own, `.aiops/state/local-projections.json`, and ignored by git; install-state keeps everything else."""

import contextlib
import io
import json
import os
import subprocess
import unittest
from unittest import mock

from helpers import RepoCase, engine_placed

from sdlc_engine import lifecycle, projections

LAUNCHER, HOOKS = ".codex/sdlc-hook.sh", ".codex/hooks.json"


class Case(RepoCase):
    def setUp(self):
        super().setUp()
        placed = engine_placed()
        placed.__enter__()
        self.addCleanup(placed.__exit__, None, None, None)
        self.state = self.root / lifecycle.STATE
        self.local = self.root / lifecycle.LOCAL_LEDGER

    def bind(self, harness="codex"):
        lines = []
        self.assertEqual(projections.run_bind(self.root, harness, False, lines.append, lines.append), 0, lines)
        return "\n".join(lines)

    def cli(self, *args):
        """`cli.main` in process, as the human: (code, stdout, stderr)."""
        from sdlc_engine import cli

        out, err, cwd = io.StringIO(), io.StringIO(), os.getcwd()
        os.chdir(self.root)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(list(args))
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def recorded(self, path):
        return json.loads(path.read_text())["projections"]

    def committed_binding(self):
        """The repo as a pre-F2 bind left it: every entry in install-state, no local ledger."""
        self.bind()
        st = json.loads(self.state.read_text())
        st["projections"].update(self.recorded(self.local))
        self.state.write_text(json.dumps(st, indent=2, sort_keys=True) + "\n")
        self.local.unlink()


class Ledger(Case):
    def move(self):
        """A save by a command that does the whole migration: bind codex or opencode, repair, upgrade."""
        st = lifecycle.load(self.root)
        st["projections"].moving = True
        lifecycle.save(self.root, st)

    def test_other_commands_leave_a_committed_binding(self):
        """0053 review C-2: the entries leave install-state only with the ignore lines and the note."""
        self.committed_binding()
        before = {p: e for p, e in self.recorded(self.state).items() if p in lifecycle.LOCAL_PATHS}
        self.assertEqual(sorted(before), [HOOKS, LAUNCHER])

        def kept():
            self.assertEqual({p: e for p, e in self.recorded(self.state).items() if p in lifecycle.LOCAL_PATHS}, before)
            self.assertFalse(self.local.exists())

        self.bind("claude")
        kept()
        self.bind("gemini")
        kept()
        self.assertEqual(projections.run_unbind(self.root, "gemini", print, print), 0)
        kept()
        (self.root / "Makefile").unlink(missing_ok=True)
        self.assertEqual(self.cli("init")[0], 0)
        kept()
        self.assertEqual(projections.run_unbind(self.root, "codex", print, print), 0)  # its own entries do go
        self.assertFalse(set(lifecycle.LOCAL_PATHS) & set(self.recorded(self.state)))
        self.assertFalse(self.local.exists() and self.recorded(self.local))
        self.assertFalse((self.root / LAUNCHER).exists())

    def test_bind_moves_every_committed_entry(self):
        self.committed_binding()
        self.bind("opencode")
        self.assertFalse(set(lifecycle.LOCAL_PATHS) & set(self.recorded(self.state)))
        self.assertEqual(set(self.recorded(self.local)), set(lifecycle.LOCAL_PATHS))

    def test_a_moved_binding_gets_its_ignore_lines(self):
        """0053 review round 3: also when its files were never committed."""
        self.committed_binding()
        gi = self.root / ".gitignore"
        gi.write_text("")
        self.assertEqual(lifecycle.tracked_local(self.root), [])
        self.bind("opencode")
        self.assertLessEqual({"/" + p for p in lifecycle.LOCAL_PATHS}, set(gi.read_text().splitlines()))

    def test_split_on_save(self):
        self.committed_binding()
        before = self.recorded(self.state)
        self.move()
        self.assertEqual(sorted(self.recorded(self.local)), [HOOKS, LAUNCHER])
        self.assertEqual({**self.recorded(self.state), **self.recorded(self.local)}, before)
        self.assertIn("AGENTS.md", self.recorded(self.state))
        self.assertFalse(set(lifecycle.LOCAL_PATHS) & set(self.recorded(self.state)))

    def test_written_only_when_changed(self):
        self.bind()
        before = self.local.stat()
        lifecycle.save(self.root, lifecycle.load(self.root))
        after = self.local.stat()
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))

    def test_merge_on_load(self):
        self.bind()
        st = lifecycle.load(self.root)
        self.assertLessEqual({LAUNCHER, HOOKS, "AGENTS.md"}, set(st["projections"]))
        rows = {p: s for p, _k, _h, s in lifecycle.classify_projections(self.root, st)}
        self.assertEqual((rows[LAUNCHER], rows[HOOKS]), ("current", "current"))
        self.state.unlink()  # adoption finds this machine's files too
        self.assertIn(LAUNCHER, lifecycle.adopt(self.root)["projections"])

    def test_init_without_install_state_keeps_it(self):
        self.bind()
        before = self.local.read_bytes()
        self.state.unlink()
        (self.root / "Makefile").unlink(missing_ok=True)
        self.cli("init")
        self.assertTrue(self.state.exists())
        self.assertEqual(self.local.read_bytes(), before)

    def test_both_refused(self):
        self.bind()
        st = json.loads(self.state.read_text())
        st["projections"][LAUNCHER] = self.recorded(self.local)[LAUNCHER]
        self.state.write_text(json.dumps(st))
        before = self.state.read_bytes(), self.local.read_bytes()
        with self.assertRaises(projections.ProjectionRefused) as e:
            self.bind()
        for part in (LAUNCHER, lifecycle.STATE, lifecycle.LOCAL_LEDGER, "Nothing was written"):
            self.assertIn(part, str(e.exception))
        with self.assertRaises(projections.ProjectionRefused):
            projections.run_unbind(self.root, "codex", print, print)
        with self.assertRaises(projections.ProjectionRefused):
            projections.validate_ledger(self.root, lifecycle.load(self.root)["projections"])
        for command in ("repair", "upgrade"):
            code, out, err = self.cli(command, "--yes")
            self.assertEqual(code, 1, out)
            self.assertIn(lifecycle.LOCAL_LEDGER, err)
        self.assertEqual((self.state.read_bytes(), self.local.read_bytes()), before)
        code, out, _ = self.cli("list-installed")  # reading still works, and says so
        self.assertEqual(code, 0)
        self.assertIn("recorded in both", out)
        lifecycle.save(self.root, lifecycle.load(self.root))  # init's or setup's save settles nothing
        self.assertIn(LAUNCHER, self.recorded(self.state))
        self.assertEqual(self.local.read_bytes(), before[1])

    def test_a_lost_ledgers_procedure_works(self):
        """0053 review round 8: its steps, followed, bind again; `sdlc repair` can't adopt files nothing records."""
        for harness, files in (("codex", (HOOKS, LAUNCHER)),
                               ("opencode", (".opencode/plugins/sdlc-zouj.ts", ".opencode/sdlc-hook.sh"))):  # fmt: skip
            with self.subTest(harness):
                self.bind(harness)
                self.local.write_text("{")
                with self.assertRaises(projections.ProjectionRefused) as e:
                    self.bind(harness)
                for part in ("delete it", "move the hook files", HOOKS, "sdlc bind codex", "sdlc bind opencode",
                             "copy hooks of your own back"):  # fmt: skip
                    self.assertIn(part, str(e.exception))
                self.assertNotIn("sdlc repair", str(e.exception))
                self.local.unlink()
                for f in files:
                    (self.root / f).rename(self.root / (f + ".old"))
                self.bind(harness)
                self.assertEqual(sorted(self.recorded(self.local)), sorted(files))
                self.local.unlink()

    def test_unusable_local_ledger(self):
        self.bind()
        entry = self.recorded(self.local)[LAUNCHER]
        good = self.local.read_bytes()
        cases = {"not JSON": b"{", "a list": b"[]", "no projections": b'{"schema": 1}', "a newer schema":
                 b'{"schema": 9, "projections": {}}',
                 "another path": json.dumps({"schema": 1, "projections": {"AGENTS.md": entry}}).encode()}  # fmt: skip
        for name, data in cases.items():
            with self.subTest(name):
                self.local.write_bytes(data)
                with self.assertRaises(projections.ProjectionRefused) as e:
                    self.bind()
                self.assertIn(lifecycle.LOCAL_LEDGER, str(e.exception))
                lifecycle.save(self.root, lifecycle.load(self.root))
                self.assertEqual(self.local.read_bytes(), data)
        self.local.unlink()
        elsewhere = self.temp_home / "ledger.json"
        elsewhere.write_bytes(good)
        self.local.symlink_to(elsewhere)
        with self.assertRaises(projections.ProjectionRefused):
            self.bind()
        self.assertEqual(elsewhere.read_bytes(), good)

    def test_agent_moves_nothing(self):
        self.committed_binding()
        before = self.recorded(self.state)
        for marker in ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "OPENCODE"):
            with self.subTest(marker), mock.patch.dict(os.environ, {marker: "1"}):
                self.move()
                self.assertEqual(self.recorded(self.state), before)
                self.assertFalse(self.local.exists())
        self.move()  # the human's
        local = self.local.read_bytes()
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):  # and never moved back
            lifecycle.save(self.root, lifecycle.load(self.root))
        self.assertNotIn(LAUNCHER, self.recorded(self.state))
        self.assertEqual(self.local.read_bytes(), local)

    def test_ignored_by_git(self):
        self.assertEqual(self.cli("init")[0], 0)
        r = subprocess.run(["git", "check-ignore", lifecycle.LOCAL_LEDGER], cwd=self.root, capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, lifecycle.LOCAL_LEDGER + "\n"))


class Gitignore(Case):
    def test_lines_added_once(self):
        gi = self.root / ".gitignore"
        for original in (b"*.pyc\r\n/dist\n", b"*.pyc", b"", None):
            with self.subTest(original=original):
                gi.unlink(missing_ok=True)
                if original is not None:
                    gi.write_bytes(original)
                self.assertTrue(lifecycle.ensure_ignored(self.root, "codex"))
                text = gi.read_bytes()
                self.assertFalse(lifecycle.ensure_ignored(self.root, "codex"))
                self.assertEqual(gi.read_bytes(), text)
                self.assertTrue(text.startswith(original or b""))
                added = text[len(original or b""):].decode().strip("\n").split("\n")
                self.assertEqual(len(added), 4)
                self.assertTrue(added[0].startswith("# zouj-ai-sdlc"))
                self.assertEqual(added[1:], ["/" + LAUNCHER, "/" + HOOKS, "/" + lifecycle.LOCAL_LEDGER])
                lifecycle.ensure_ignored(self.root, "opencode")
                self.assertTrue(lifecycle.drop_ignored(self.root, "opencode"))
                self.assertEqual(gi.read_bytes(), text)
                self.assertTrue(lifecycle.drop_ignored(self.root, "codex"))
                left = gi.read_bytes() if gi.exists() else b""
                self.assertEqual(left.rstrip(b"\n"), (original or b"").rstrip(b"\n"))
                self.assertFalse(lifecycle.drop_ignored(self.root, "codex"))

    def test_the_ledger_is_covered_by_inits_line(self):
        for line in (".aiops/state/", "/.aiops/state/", "/" + lifecycle.LOCAL_LEDGER):
            (self.root / ".gitignore").write_text(line + "\n")
            lifecycle.ensure_ignored(self.root, "codex")
            text = (self.root / ".gitignore").read_text()
            self.assertEqual(text.count(lifecycle.LOCAL_LEDGER), line.count(lifecycle.LOCAL_LEDGER), text)

    def test_a_missing_line_is_added(self):
        gi = self.root / ".gitignore"
        gi.write_text(f"/{HOOKS}\n*.pyc\n")
        lifecycle.ensure_ignored(self.root, "codex")
        lines = gi.read_text().splitlines()
        self.assertEqual((lines.count("/" + HOOKS), lines.count("/" + LAUNCHER)), (1, 1))
        for path in (LAUNCHER, HOOKS):
            r = subprocess.run(["git", "check-ignore", "-q", path], cwd=self.root)
            self.assertEqual(r.returncode, 0, path)

    def test_other_harnesses(self):
        for harness in ("claude", "gemini"):
            self.assertFalse(lifecycle.ensure_ignored(self.root, harness))
            self.assertFalse(lifecycle.drop_ignored(self.root, harness))

    def test_a_link_is_refused(self):
        gi, target = self.root / ".gitignore", self.temp_home / "ignore"
        gi.unlink(missing_ok=True)
        target.write_text("*.pyc\n")
        gi.symlink_to(target)
        for change in (lifecycle.ensure_ignored, lifecycle.drop_ignored):
            with self.assertRaises(OSError):
                change(self.root, "codex")
        self.assertEqual(target.read_text(), "*.pyc\n")


class LedgerNames(Case):
    def test_a_bad_entry_names_its_ledger(self):
        """Review round 6: a machine-local file's entry isn't in install-state."""
        from sdlc_engine import projections

        for path, ledger in ((HOOKS, lifecycle.LOCAL_LEDGER), ("AGENTS.md", lifecycle.STATE)):
            with self.subTest(path), self.assertRaises(projections.ProjectionRefused) as e:
                projections.validate_entry(self.root, path, {"kind": "nope"})
            self.assertIn(ledger, str(e.exception))
        self.assertNotIn("install-state records", str(e.exception) if path == HOOKS else "")


class Migration(Case):
    def test_tracked_files_found(self):
        self.bind()
        self.assertEqual(lifecycle.tracked_local(self.root), [])
        subprocess.run(["git", "add", "-f", HOOKS, "AGENTS.md"], cwd=self.root, check=True, env=self.env)
        self.assertEqual(lifecycle.tracked_local(self.root), [HOOKS])
        note = lifecycle.migration_note([HOOKS])
        self.assertIn(
            "These files are now machine-local and must leave git: run git rm --cached -- .codex/hooks.json, then commit "
            "with .gitignore and .aiops/install-state.json. After teammates pull, git deletes these files from their "
            "working trees; until each of them runs sdlc repair in their own terminal, Codex and OpenCode run no guards "
            "there.", note)  # fmt: skip
        self.assertIn("~/.codex/hooks.json", note)
        self.assertNotIn("~/.codex/hooks.json", lifecycle.migration_note([LAUNCHER]))
        self.assertEqual(lifecycle.migration_note([]), "")


if __name__ == "__main__":
    unittest.main()
