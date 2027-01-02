"""0053 S16 (AC-1 to AC-4; contracts 5, 6, 9, 10, 15): `bind` and `unbind` with the engine they run from: where it may
be, who confirms it, the engines record, the machine-local files, and what an agent's run leaves to the human."""

import contextlib
import json
import os
import re
import subprocess
import sys
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from helpers import ROOT, VERSION_ARGS, PlacedEngine, RepoCase, engine_placed, render_launcher

from sdlc_engine import engine_record, engine_roots, lifecycle, projections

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
            s.enter_context(mock.patch.object(engine_record, "_prefixes", lambda: ("/usr", "/usr")))  # engine()'s python
            s.enter_context(mock.patch.object(engine_record, "_account_home", lambda: str(self.temp_home)))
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
        for path in (*lifecycle.LOCAL_PATHS, lifecycle.LOCAL_LEDGER):  # the ledger too (review round 5)
            self.assertNotIn(path, changed)
        with self.running(e, "static"):
            before = self.snapshot()
            self.assertNotIn("Engines record", self.ok("bind", "codex"))
            self.assertEqual(self.snapshot(), before)

    def test_launcher_names_the_constant(self):
        """0059 S1 (R-1): the launcher's version is the one its engine compares it with, even in a build whose metadata
        says another. Otherwise every call would be blocked, and no repair could fix it."""
        from sdlc_engine import _version, cli

        with mock.patch.object(cli, "plugin_version", lambda: "9.9.9"):
            self.ok("bind", "codex")
        self.assertIn(f"engine_version='{_version.VERSION}'\n", (self.root / ".codex/sdlc-hook.sh").read_text())

    def test_a_full_record_writes_nothing(self):
        """Review round 5: refused before the files, with the way out."""
        self.record.parent.mkdir(parents=True)
        for i in range(256):
            (self.temp_home / f"e{i}").mkdir()
        self.record.write_text("\n".join([engine_roots.HEADER, *(f"{self.temp_home}/e{i}" for i in range(256))]) + "\n")
        with self.running(self.engine("one"), "static"):
            self.refused("bind", "codex", parts=("256 entries", "remove unused lines from"))

    def test_an_engine_no_launcher_can_name(self):
        """Review round 5: contract 5's refusal, and unbind renders nothing, so it goes on."""
        with self.running(self.engine("one"), "static"):
            self.ok("bind", "codex")
        odd = engine_record.Engine("/usr/bin/python3", str(self.temp_home / "o'dd" / "lib"), "1.2.3")
        with self.running(odd, "static"):
            self.ok("unbind", "codex")
        with mock.patch.object(engine_record, "running", lambda: odd):
            self.placed = contextlib.nullcontext  # the real location check
            self.refused("bind", "opencode", parts=("sdlc bind opencode refused [G-FAIL-07]", "sdlc why G-FAIL-07"))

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

    def test_real_checks_on_a_uv_layout(self):
        """0053 review: `location_problems` and `placement` as they are, for an engine laid out as uv installs it; only
        the temporary directory this HOME is in counts as an ordinary one."""
        home, tool = str(self.temp_home), self.temp_home / ".local/share/uv/tools/zouj-ai-sdlc"
        lib, evil = tool / "lib/python3.12/site-packages", self.temp_home / "evil"
        lib.mkdir(parents=True)
        for venv in (tool, evil):
            (venv / "bin").mkdir(parents=True)
            (venv / "bin/python").symlink_to("/usr/bin/python3")
        real = engine_record._ancestors

        def patched(venv):
            s = contextlib.ExitStack()
            engine = engine_record.Engine(str(venv / "bin/python"), str(lib), "1.2.3")
            for name, value in (("running", lambda: engine), ("_prefixes", lambda: (str(venv), "/usr")),
                                ("_account_home", lambda: home), ("_scratch_roots", lambda: ()),
                                ("_ancestors", lambda d: [p for p in real(d) if p.startswith(home) or p.startswith("/usr")])):  # fmt: skip
                s.enter_context(mock.patch.object(engine_record, name, value))
            return s

        self.placed = contextlib.nullcontext
        with patched(evil):  # M-1: the genuine engine, run by a virtualenv the agent made
            for harness in ("codex", "opencode"):
                self.refused("bind", harness, parts=("the interpreter '~/evil/bin/python' is neither the engine's own",))
        with patched(tool):
            for harness in ("codex", "opencode"):
                self.assertIn("run by ~/.local/share/uv/tools/zouj-ai-sdlc/bin/python)", self.ok("bind", harness))
        self.assertEqual(engine_roots.read_record(home), (str(lib),))

    def test_a_forged_record_under_another_home(self):
        """0053 review round 2, S-1: a record the agent wrote under a HOME it chose confirms nothing."""
        e, forged = self.engine("mine"), self.root / "h"
        record = Path(engine_roots.record_path(str(forged)))
        record.parent.mkdir(parents=True, mode=0o700)
        record.parent.chmod(0o700)
        record.write_text(f"{engine_roots.HEADER}\n{e.lib}\n")
        record.chmod(0o600)
        with self.running(e, tty=False):
            for command in (("bind", "codex"), ("bind", "opencode")):
                self.refused(*command, env={"HOME": str(forged)}, parts=("refused [G-FAIL-07]", "type record when asked"))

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
            run = f"/usr/bin/python3 -I -c '{engine_record.USER_SITE_ENTRY}' {e.lib} bind codex, and type record"
            self.assertIn(run, r.stderr)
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


class LifecycleCase(Case):
    """S17: `repair` and `upgrade` on a repo made by `sdlc init` and committed."""

    LAUNCHER, HOOKS = LOCAL["codex"]
    SKILL = ".agents/skills/sdlc-intent/SKILL.md"

    def setUp(self):
        super().setUp()
        self.one, self.two = self.engine("one"), self.engine("two")
        with self.running(self.one, "static"):
            self.ok("init")
            self.ok("upgrade", "--yes")  # pins the ref, so a later upgrade has only the projections to do

    def bound(self, *harnesses):
        with self.running(self.one, "static"):
            for harness in harnesses or ("codex",):
                self.ok("bind", harness)

    def pre_f2(self):
        """Codex bound by 0.7.4 and committed: its launcher and hooks, every entry in install-state."""
        self.bound()
        state, st = self.root / lifecycle.STATE, json.loads((self.root / lifecycle.STATE).read_text())
        mine = json.loads(self.local.read_text())["projections"]
        old = (Path(__file__).parent / "fixtures/launchers/codex-hook-0.7.4.sh").read_bytes()
        (self.root / self.LAUNCHER).write_bytes(old)
        mine[self.LAUNCHER]["owners"]["codex"].update(sha256=projections.sha256(old), version="0.7.4")
        owner = mine[self.HOOKS]["owners"]["codex"]
        doc = json.loads((self.root / self.HOOKS).read_text())
        for groups in (doc["hooks"].values(), [[i["value"]] for i in owner["items"]]):
            for group in groups:
                handler = group[0]["hooks"][0]
                handler["command"] = re.sub(r" --engine '[^']*' '[^']*' '[^']*'", "", handler["command"])
        owner.update(version="0.7.4",
                     sha256=projections._items_canon([(i["pointer"], i["value"]) for i in owner["items"]]))
        (self.root / self.HOOKS).write_text(json.dumps(doc, indent=2) + "\n")
        st["projections"].update(mine)
        state.write_text(json.dumps(st, indent=2, sort_keys=True) + "\n")
        self.local.unlink()
        lifecycle.drop_ignored(self.root, "codex")
        self.record.unlink()
        self.git("add", "-A")
        self.git("commit", "-qm", "bound by 0.7.4")

    def rows(self):
        st = lifecycle.load(self.root)
        return {p: s for p, _k, _h, s in lifecycle.classify_projections(self.root, st)}

    def names(self, engine, *paths):
        for path in paths:
            self.assertIn(engine.lib, (self.root / path).read_text(), path)


class Guidance(Case):
    """S18: a clone without this machine's hook files runs no guard, and only the guidance can say so there."""

    LINE = ("This machine's hook files (.codex/ or .opencode/ launcher, hooks and plugin) are git-ignored: if one is "
            "missing, stop and ask the human to run sdlc repair in their own terminal.")  # fmt: skip

    def test_line_in_each_region(self):
        with self.running(self.engine("one"), "static"):
            for harness, name, times in (("codex", "AGENTS.md", 1), ("opencode", "AGENTS.md", 1),
                                         ("claude", "AGENTS.md", 0), ("gemini", "GEMINI.md", 0)):  # fmt: skip
                with self.subTest(harness=harness):
                    self.ok("bind", harness)
                    text = " ".join((self.root / name).read_text().split())
                    self.assertEqual(text.count(self.LINE), times)
                    self.ok("unbind", harness)

    def test_upgrade_refreshes(self):
        """A region bound before 0053 is stale, and upgrade writes the line."""
        real = projections.desired

        def before(harness):
            return [replace(s, content=s.content.replace(" " + self.LINE, "")) if s.kind == "md-region" else s
                    for s in real(harness)]  # fmt: skip

        with self.running(self.engine("one"), "static"):
            self.ok("init")
            with mock.patch.object(projections, "desired", before):
                self.ok("bind", "codex")
            self.assertNotIn(self.LINE, (self.root / "AGENTS.md").read_text())
            self.assertRegex(self.ok("list-installed"), r"stale\s+AGENTS\.md \(")
            self.ok("upgrade", "--yes")
        self.assertIn(self.LINE, (self.root / "AGENTS.md").read_text())


class Repair(LifecycleCase):
    def unreadable(self):
        self.record.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.record.write_text(f"{engine_roots.HEADER}\n{self.one.lib}\n")
        self.record.chmod(0o666)

    def test_unreadable_record(self):
        self.unreadable()
        lib = str(ROOT / "lib")
        launcher = render_launcher("codex", self.temp_home / "sdlc-hook.sh", sys.executable, lib, VERSION_ARGS[1])
        call = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"},
                           "cwd": str(self.root), "session_id": "s"})  # fmt: skip

        def guard():
            return subprocess.run(["sh", str(launcher), "pre-tool-use", "--engine", sys.executable, lib, VERSION_ARGS[1]],
                                  input=call, cwd=self.root, env=self.env, capture_output=True, text=True)  # fmt: skip

        r = guard()
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("G-FAIL-05", r.stderr)
        self.assertIn("sdlc repair", r.stderr)
        with self.running(self.one, "static"):
            before = self.snapshot()
            self.assertIn("Dry run", self.ok("repair", "--dry-run"))
            self.assertEqual(self.snapshot(), before)
            self.refused("repair", "--yes", env={"CLAUDECODE": "1"}, 
                         parts=("G-FAIL-05", "in your own terminal",
                                engine_record.engine_command("repair", engine=self.one)))  # fmt: skip
            out = self.ok("repair", "--yes")
        self.assertIn("Backed up the unreadable engines record", out)
        self.assertTrue((self.record.parent / "engines.bak").is_file())
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (self.one.lib,))
        r = guard()
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_outside_a_repo(self):
        self.unreadable()
        root, self.root = self.root, self.temp_home
        try:
            with self.running(self.one, "static"):
                self.assertIn("Backed up", self.ok("repair"))
                r = self.run_sdlc("repair")  # readable now: the usual refusal
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn("not the top of a git repository", r.stderr)
        finally:
            self.root = root

    def test_repoints_stale(self):
        self.bound("codex", "opencode")
        with self.running(self.two, "static"):
            self.assertEqual({self.rows()[p] for p in lifecycle.LOCAL_PATHS}, {"stale"})
            out = self.ok("repair", "--yes")
            self.assertIn(f"{SHOWN} added ~/opt/two/lib.", out)
            self.assertIn("review", out)
            self.names(self.two, *lifecycle.LOCAL_PATHS)
            self.assertEqual({self.rows()[p] for p in lifecycle.LOCAL_PATHS}, {"current"})
            self.assertIn("Nothing to repair", self.ok("repair", "--yes"))
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (self.one.lib, self.two.lib))

    def test_other_stale_projections_kept(self):
        """repair restores what is missing; only the engine-bearing files are also refreshed."""
        self.bound()
        with self.running(self.one, "static"), mock.patch.object(projections, "_version", return_value="9.0.0"):
            path = ".agents/skills/sdlc-onboard/SKILL.md"  # it links to the docs at the release's tag
            self.assertEqual(self.rows()[path], "stale")
            before = (self.root / path).read_bytes()
            self.ok("repair", "--yes")
            self.assertEqual((self.root / path).read_bytes(), before)

    def test_fresh_clone(self):
        self.bound("codex", "opencode")
        for path in (*lifecycle.LOCAL_PATHS, lifecycle.LOCAL_LEDGER):
            (self.root / path).unlink()
        self.record.unlink()
        with self.running(self.two, "static"):
            self.ok("repair", "--yes")
        self.names(self.two, *lifecycle.LOCAL_PATHS)
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (self.two.lib,))
        self.assertEqual(set(json.loads(self.local.read_text())["projections"]), set(lifecycle.LOCAL_PATHS))

    def test_records_a_bound_engine_the_record_lost(self):
        self.bound()
        self.record.write_text(engine_roots.HEADER + "\n")
        with self.running(self.one, "static"):
            self.ok("repair", "--yes")
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (self.one.lib,))

    def test_migrates_committed_files(self):
        self.pre_f2()
        tracked = self.git("ls-files")
        with self.running(self.two, "static"):
            self.assertEqual((self.rows()[self.LAUNCHER], self.rows()[self.HOOKS]), ("stale", "stale"))
            out = self.ok("repair", "--yes")
            self.names(self.two, self.LAUNCHER, self.HOOKS)
            self.assertIn("run git rm --cached -- .codex/hooks.json .codex/sdlc-hook.sh, then commit", out)
            self.assertEqual(self.git("ls-files"), tracked)  # no git rm of our own
            committed = json.loads((self.root / lifecycle.STATE).read_text())["projections"]
            self.assertFalse(set(committed) & set(lifecycle.LOCAL_PATHS))
            self.assertEqual(set(json.loads(self.local.read_text())["projections"]), {self.LAUNCHER, self.HOOKS})
            ignored = (self.root / ".gitignore").read_text().splitlines()
            self.assertLessEqual({"/" + self.LAUNCHER, "/" + self.HOOKS}, set(ignored))
            self.assertIn("git rm --cached", self.ok("repair", "--yes"))  # until the human has run it
            self.git("rm", "-q", "--cached", "--", self.LAUNCHER, self.HOOKS)
            self.assertNotIn("git rm --cached", self.ok("repair", "--yes"))

    def test_agent_leaves_them(self):
        def files():  # repair always stamps install-state with the time
            return {p: re.sub(rb'"updated_at": "[^"]*"', b"", data) for p, data in self.snapshot().items()}

        self.bound()
        with self.running(self.two, "static"):
            before = files()
            out = self.ok("repair", "--yes", env={"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root)})
            self.assertIn(engine_record.held_message(self.two, str(self.temp_home), "repair"), out)
            self.assertEqual(files(), before)
        with self.running(self.two, tty=False):
            for command in ("repair", "upgrade"):
                self.refused(command, "--yes", parts=("refused [G-FAIL-07]", "type record when asked"))

    def test_location_refused(self):
        self.bound()
        with mock.patch.object(engine_record, "running", lambda: self.two):
            self.placed = contextlib.nullcontext  # the real checks: this HOME is under /tmp
            for command in ("repair", "upgrade"):
                self.refused(command, "--yes", parts=(f"sdlc {command} refused [G-FAIL-07]", "others can write"))


class HandEdited(LifecycleCase):
    def edit(self, path):
        p = self.root / path
        p.write_bytes(p.read_bytes().replace(b'"timeout": 600', b'"timeout": 900') + (b"" if path == self.HOOKS else b"# ours\n"))
        self.assertEqual(self.rows()[path], "modified")

    def test_refused_with_diff(self):
        self.pre_f2()
        for path, line in ((self.LAUNCHER, "+# sdlc-launcher: 1"), (self.HOOKS, "--engine")):
            self.edit(path)
            with self.running(self.two, "static"):
                for command in ("repair", "upgrade"):
                    with self.subTest(path=path, command=command):
                        r = self.refused(command, "--yes", parts=(
                            f"{path} was edited by hand since the engine wrote it, so {command} wrote nothing.",
                            engine_record.engine_command(command, "--force", engine=self.two)))  # fmt: skip
                        self.assertIn(f"--- a/{path}", r.stdout)
                        self.assertIn(line, r.stdout)
            self.git("checkout", "--", path)

    def test_force_overwrites_only_engine_files(self):
        self.bound()
        self.edit(self.LAUNCHER)
        self.edit(self.HOOKS)
        doc = json.loads((self.root / self.HOOKS).read_text())
        doc["hooks"]["Stop"].append({"hooks": [{"type": "command", "command": "ours"}]})
        (self.root / self.HOOKS).write_text(json.dumps(doc, indent=2) + "\n")
        skill = self.root / self.SKILL
        skill.write_bytes(skill.read_bytes() + b"ours\n")
        edited = skill.read_bytes()
        with self.running(self.two, "static"):
            self.assertIn("Dry run", self.ok("repair", "--force", "--dry-run"))
            self.assertIn("# ours", (self.root / self.LAUNCHER).read_text())
            self.ok("repair", "--force", "--yes")
            self.names(self.two, self.LAUNCHER, self.HOOKS)
            self.assertNotIn("# ours", (self.root / self.LAUNCHER).read_text())
            self.assertEqual({self.rows()[self.LAUNCHER], self.rows()[self.HOOKS]}, {"current"})
        now = json.loads((self.root / self.HOOKS).read_text())
        self.assertNotIn("900", json.dumps(now))
        self.assertEqual(now["hooks"]["Stop"][1:], doc["hooks"]["Stop"][1:])  # the human's own hook
        self.assertEqual(skill.read_bytes(), edited)

    def relabel(self, *events):
        """Our groups in .codex/hooks.json without their `sdlc-` label, which they still are: they run the launcher."""
        doc = json.loads((self.root / self.HOOKS).read_text())
        for event in events or doc["hooks"]:
            doc["hooks"][event][0]["hooks"][0]["statusMessage"] = "my guards"
        (self.root / self.HOOKS).write_text(json.dumps(doc, indent=2) + "\n")

    def test_force_replaces_a_relabelled_group(self):
        """0053 review round 3: the old group stayed beside the new one and blocked every call."""
        for events in (("PreToolUse",), ()):
            with self.subTest(events):
                self.bound()
                self.relabel(*events)
                with self.running(self.two, "static"):
                    self.refused("repair", "--yes", parts=(f"{self.HOOKS} was edited by hand",))
                    self.ok("repair", "--force", "--yes")
                text = (self.root / self.HOOKS).read_text()
                self.assertNotIn("my guards", text)
                self.assertNotIn(self.one.lib, text)
                self.assertNotIn("names another engine", str(lifecycle.launcher_rows(self.root)))
                with self.running(self.one, "static"):
                    self.ok("repair", "--yes")

    def test_a_second_group_that_runs_the_launcher(self):
        """--force can't tell which one is ours, so it refuses before it writes; doctor reports the file."""
        self.bound()
        doc = json.loads((self.root / self.HOOKS).read_text())
        group = json.loads(json.dumps(doc["hooks"]["PreToolUse"][0]).replace(self.one.lib, "/opt/old/lib"))
        group["hooks"][0]["statusMessage"] = "my guards"
        doc["hooks"]["PreToolUse"].append(group)
        (self.root / self.HOOKS).write_text(json.dumps(doc, indent=2) + "\n")
        self.assertIn("changed since the engine wrote it", str(lifecycle.launcher_rows(self.root)))
        with self.running(self.two, "static"):
            self.refused("repair", "--yes", parts=(self.HOOKS,))
            self.refused("repair", "--force", "--yes", parts=(self.HOOKS, '"PreToolUse"', "Procedure:"))

    def test_a_group_shared_with_the_humans_hook(self):
        """A relabelled group that also runs a hook of the human's isn't replaced: --force would drop theirs."""
        self.bound()
        self.relabel("Stop")
        doc = json.loads((self.root / self.HOOKS).read_text())
        doc["hooks"]["Stop"][0]["hooks"].append({"type": "command", "command": "ours"})
        (self.root / self.HOOKS).write_text(json.dumps(doc, indent=2) + "\n")
        with self.running(self.two, "static"):
            self.refused("repair", "--force", "--yes", parts=(self.HOOKS, '"Stop"', "Procedure:"))

    def test_broken_hooks_file(self):
        """Not JSON any more: --force can't keep the human's hooks, so it refuses too."""
        self.bound()
        (self.root / self.HOOKS).write_text("{ nope")
        with self.running(self.two, "static"):
            self.refused("repair", "--yes", parts=(self.HOOKS,))
            self.refused("repair", "--yes", "--force", parts=(self.HOOKS, "Procedure:"))

    def test_force_refused_to_the_agent(self):
        self.bound()
        self.edit(self.LAUNCHER)
        with self.running(self.two, "static"):
            for command in ("repair", "upgrade"):
                self.refused(command, "--force", env={"CLAUDECODE": "1"},
                             parts=(engine_record.engine_command(command, "--force", engine=self.two),))  # fmt: skip

    def test_uninstall_keeps_the_ledger_ignored(self):
        """0053 review round 3: the machine-local ledger stays, so git must not offer it."""
        self.bound()
        out = self.ok("uninstall", "--yes")
        self.assertIn(lifecycle.LOCAL_LEDGER, out)
        self.assertTrue(self.local.is_file())
        self.assertNotIn(".codex/", self.git("status", "--porcelain", "-uall"))
        self.assertNotIn(".aiops/state", self.git("status", "--porcelain", "-uall"))

    def test_uninstall_has_no_force(self):
        self.refused("uninstall", "--force", parts=("unknown option '--force'",))


class Upgrade(LifecycleCase):
    def test_upgrade_repoints_and_prunes(self):
        self.bound("codex", "opencode")
        os.rmdir(self.one.lib)
        with self.running(self.two, "static"):
            out = self.ok("upgrade", "--yes")
        self.names(self.two, *lifecycle.LOCAL_PATHS)
        self.assertIn(f"{SHOWN} added ~/opt/two/lib.", out)
        self.assertIn(f"{SHOWN} dropped ~/opt/one/lib (its directory is gone).", out)
        self.assertEqual(engine_roots.read_record(str(self.temp_home)), (self.two.lib,))

    def test_unreadable_refuses(self):
        self.bound()
        self.record.write_text("engines\n")
        with self.running(self.two, "static"):
            self.refused("upgrade", "--yes", parts=("sdlc upgrade refused [G-FAIL-05]", "run sdlc repair"))

    def test_nothing_to_do_still_prunes(self):
        with self.running(self.one, "static"):
            engine_record.update(str(self.temp_home), add=self.two.lib)
            os.rmdir(self.two.lib)
            for command, line in (("repair", "Nothing to repair"), ("upgrade", "Nothing to upgrade")):
                self.assertIn(line, self.ok(command, "--yes"))
        self.assertEqual(self.record.read_text(), engine_roots.HEADER + "\n")


if __name__ == "__main__":
    unittest.main()
