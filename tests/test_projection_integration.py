"""Bind and unbind of the canonical skill and agent projections, end to end (intent 0037, S5: R-6 to R-11)."""

import contextlib
import io
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

from helpers import RepoCase

HARNESSES = ("claude", "codex", "opencode")
USER_FILES = {
    "AGENTS.md": b"# Our agents\n\nHand-written guidance.\n",
    ".claude/skills/mine/SKILL.md": b"---\nname: mine\ndescription: ours\n---\nbody\n",
    ".agents/skills/theirs/SKILL.md": b"---\nname: theirs\ndescription: theirs\n---\nbody\n",
    ".claude/settings.json": b'{"permissions": {"allow": []}}\n',
}


def tree(root):
    """Every file and directory outside .git/ and .aiops/: files as bytes, directories as None."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root)
        if rel_dir.parts[:1] in ((".git",), (".aiops",)):
            continue
        for name in dirnames:
            rel = (rel_dir / name).as_posix()
            if rel not in (".git", ".aiops"):
                out[rel] = None
        for name in filenames:
            out[(rel_dir / name).as_posix()] = (Path(dirpath) / name).read_bytes()
    return out


class Case(RepoCase):
    def setUp(self):
        super().setUp()
        self._cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self._cwd)
        super().tearDown()

    def sdlc(self, *args):
        """`cli.main` in process, as the human (the markers are unset by RepoCase): (code, stdout, stderr)."""
        from sdlc_engine import cli

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args):
        code, out, err = self.sdlc(*args)
        self.assertEqual(code, 0, f"sdlc {' '.join(args)}: {out}{err}")
        return out

    def write_user_files(self, crlf=False):
        for rel, data in USER_FILES.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data.replace(b"\n", b"\r\n") if crlf and rel == "AGENTS.md" else data)

    def ledger(self):
        return json.loads((self.root / ".aiops" / "install-state.json").read_text())["projections"]

    def projected(self, harness):
        from sdlc_engine import projections

        return [s.path for s in projections.desired(harness) if s.kind == "file"]


class BindUnbindOrders(Case):
    """R-8, R-11: every bind order then every unbind order leaves exactly the user's files (36 runs, LF and CRLF)."""

    def test_every_order(self):
        from sdlc_engine import projections

        desired = {h: {s.path: s.content for s in projections.desired(h) if s.kind == "file"} for h in HARNESSES}
        self.write_user_files()
        snapshot = {}
        runs = 0
        for n, (binds, unbinds) in enumerate(itertools.product(itertools.permutations(HARNESSES), repeat=2)):
            crlf = n % 2 == 1
            with self.subTest(binds=binds, unbinds=unbinds, crlf=crlf):
                self.write_user_files(crlf=crlf)
                snapshot = tree(self.root)
                for h in binds:
                    self.ok("bind", h)
                for h in HARNESSES:
                    for path, data in desired[h].items():
                        self.assertEqual((self.root / path).read_bytes(), data, path)
                shared = self.ledger()[".agents/skills/sdlc-intent/SKILL.md"]["owners"]
                self.assertEqual(sorted(shared), ["codex", "opencode"])
                for rel, data in USER_FILES.items():
                    if rel != "AGENTS.md":
                        self.assertEqual((self.root / rel).read_bytes(), data, rel)
                for i, h in enumerate(unbinds):
                    self.ok("unbind", h)
                    left = set(unbinds[i + 1:])
                    for path in desired[h]:
                        owners = [o for o in left if path in desired[o]]
                        self.assertEqual((self.root / path).is_file(), bool(owners), (h, path))
                self.assertEqual(tree(self.root), snapshot)
                self.assertFalse({p for p in self.ledger() if p != "AGENTS.md"} & set().union(*desired.values()))
                runs += 1
        self.assertEqual(runs, 36)

    def test_through_bin_sdlc(self):
        """Twice through the real `bin/sdlc` subprocess (claude, then codex and opencode)."""
        self.write_user_files()
        snapshot = tree(self.root)
        for order in (("claude", "codex", "opencode"), ("opencode", "codex", "claude")):
            for h in order:
                r = self.run_sdlc("bind", h)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((self.root / ".claude/agents/sdlc-implementer.md").is_file())
            self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
            for h in reversed(order):
                r = self.run_sdlc("unbind", h)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertEqual(tree(self.root), snapshot)


class UserEdits(Case):
    """R-7: an edited projection is kept, a deleted one comes back, unrecorded content at a target is refused."""

    SKILL = ".agents/skills/sdlc-intent/SKILL.md"

    def test_edited_is_kept(self):
        self.ok("bind", "codex")
        p = self.root / self.SKILL
        p.write_bytes(p.read_bytes() + b"my note\n")
        edited = p.read_bytes()
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(p.read_bytes(), edited)
        self.assertIn(self.SKILL, out + err)
        out = self.ok("unbind", "codex")
        self.assertIn(f"kept {self.SKILL}", out)
        self.assertEqual(p.read_bytes(), edited)
        self.assertFalse((self.root / ".agents/skills/sdlc-plan").exists())

    def test_deleted_comes_back(self):
        self.ok("bind", "codex")
        p = self.root / self.SKILL
        data = p.read_bytes()
        p.unlink()
        self.ok("bind", "codex")
        self.assertEqual(p.read_bytes(), data)

    def test_unrecorded_content_refused(self):
        p = self.root / self.SKILL
        p.parent.mkdir(parents=True)
        p.write_bytes(b"someone else's skill\n")
        before = tree(self.root)
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(code, 1, out + err)
        self.assertIn(self.SKILL, err)
        self.assertIn("Procedure:", err)
        self.assertEqual(tree(self.root), before)
        self.assertFalse((self.root / ".aiops" / "install-state.json").exists()
                         and self.SKILL in self.ledger())


class AgentRun(Case):
    """R-9: run by the agent in state 4, `bind codex` writes .agents/; `bind claude` is refused (.claude/ is
    human-owned) with the human's command, and writes nothing."""

    def setUp(self):
        super().setUp()
        self.to_execution()
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True, env=self.env)
        subprocess.run(["git", "commit", "-qm", "artifacts"], cwd=self.root, check=True, env=self.env)

    def test_agent_binds_codex_not_claude(self):
        env = {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root)}
        before = tree(self.root)
        r = self.run_sdlc("bind", "claude", env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(".claude/", r.stderr)
        self.assertIn("in their own terminal", r.stderr)
        self.assertIn("sdlc bind claude", r.stderr)
        self.assertEqual(tree(self.root), before)
        r = self.run_sdlc("bind", "codex", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
        self.assertIn("25 in .agents/skills", r.stdout)


if __name__ == "__main__":
    import unittest

    sys.exit(unittest.main())
