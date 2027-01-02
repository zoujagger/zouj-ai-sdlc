"""Bind and unbind of the canonical skill and agent projections, end to end (intent 0037, S5: R-6 to R-11)."""

import contextlib
import io
import itertools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from helpers import PlacedEngine, RepoCase, engine_placed

HARNESSES = ("claude", "codex", "gemini", "opencode")
USER_FILES = {
    "AGENTS.md": b"# Our agents\n\nHand-written guidance.\n",
    "GEMINI.md": b"# Our Gemini notes\n\nHand-written too.\n",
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


class Case(PlacedEngine, RepoCase):
    def setUp(self):
        super().setUp()
        placed = engine_placed()  # `sdlc` and `ok` too: this checkout can't be bound for real (0053 S16)
        placed.__enter__()
        self.addCleanup(placed.__exit__, None, None, None)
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
            p.write_bytes(data.replace(b"\n", b"\r\n") if crlf and rel in ("AGENTS.md", "GEMINI.md") else data)

    def ledger(self):
        """Both ledgers, merged as the engine reads them (0053 S15)."""
        from sdlc_engine import lifecycle

        return lifecycle.load(self.root)["projections"]

    def projected(self, harness):
        from sdlc_engine import projections

        return [s.path for s in projections.desired(harness) if s.kind == "file"]


class BindUnbindOrders(Case):
    """R-8, R-11 (0037), R-9 (0038): bind orders then unbind orders leave exactly the user's files, LF and CRLF.
    Four harnesses: each of the 24 bind orders is paired once with another of the 24 unbind orders; the three
    co-owners of .agents/ (codex, gemini, opencode) run their full 6 x 6 product."""

    CO_OWNERS = ("codex", "gemini", "opencode")
    GUIDANCE = ("AGENTS.md", "GEMINI.md")

    def run_orders(self, harnesses, pairs):
        from sdlc_engine import projections

        desired = {h: {s.path: s.content for s in projections.desired(h) if s.kind == "file"} for h in harnesses}
        runs = 0
        for n, (binds, unbinds) in enumerate(pairs):
            crlf = n % 2 == 1
            with self.subTest(binds=binds, unbinds=unbinds, crlf=crlf):
                self.write_user_files(crlf=crlf)
                snapshot = tree(self.root)
                for h in binds:
                    self.ok("bind", h)
                for h in harnesses:
                    for path, data in desired[h].items():
                        self.assertEqual((self.root / path).read_bytes(), data, path)
                shared = self.ledger()[".agents/skills/sdlc-intent/SKILL.md"]["owners"]
                self.assertEqual(sorted(shared), sorted(set(harnesses) & set(self.CO_OWNERS)))
                for rel, data in USER_FILES.items():
                    if rel not in self.GUIDANCE:
                        self.assertEqual((self.root / rel).read_bytes(), data, rel)
                for i, h in enumerate(unbinds):
                    self.ok("unbind", h)
                    left = set(unbinds[i + 1:])
                    for path in desired[h]:
                        owners = [o for o in left if path in desired[o]]
                        self.assertEqual((self.root / path).is_file(), bool(owners), (h, path))
                        if owners:
                            self.assertEqual(sorted(self.ledger()[path]["owners"]), sorted(owners), (h, path))
                self.assertEqual(tree(self.root), snapshot)
                left_over = {p for p in self.ledger() if p not in self.GUIDANCE}
                self.assertFalse(left_over & set().union(*desired.values()))
                runs += 1
        return runs

    def test_paired_orders(self):
        orders = list(itertools.permutations(HARNESSES))
        pairs = [(orders[i], orders[(i + 7) % len(orders)]) for i in range(len(orders))]
        self.assertEqual(len({u for _b, u in pairs}), 24)
        self.assertEqual(self.run_orders(HARNESSES, pairs), 24)

    def test_co_owner_product(self):
        orders = list(itertools.permutations(self.CO_OWNERS))
        self.assertEqual(self.run_orders(self.CO_OWNERS, list(itertools.product(orders, repeat=2))), 36)

    def test_through_bin_sdlc(self):
        """Twice through the real `bin/sdlc` subprocess (0038 R-9). codex and opencode record the engine they run, and
        this one is a checkout: refused, with nothing written (0053 S16)."""
        self.write_user_files()
        snapshot = tree(self.root)
        for order in (("claude", "gemini"), ("gemini", "claude")):
            for h in order:
                r = RepoCase.run_sdlc(self, "bind", h)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            bound = tree(self.root)
            for h in ("codex", "opencode"):
                r = RepoCase.run_sdlc(self, "bind", h)
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("G-FAIL-07", r.stderr)
                self.assertEqual(tree(self.root), bound)
            self.assertTrue((self.root / ".claude/agents/sdlc-implementer.md").is_file())
            self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
            for h in reversed(order):
                r = RepoCase.run_sdlc(self, "unbind", h)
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
        self.assertIn("/lib bind claude", r.stderr)
        self.assertEqual(tree(self.root), before)
        r = self.run_sdlc("bind", "codex", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
        self.assertIn("25 in .agents/skills", r.stdout)


class Round1Case(Case):
    """Review round 1 (0037): upgrades, repair and list-installed on projected files."""

    ONBOARD = ".agents/skills/sdlc-onboard/SKILL.md"
    INTENT = ".agents/skills/sdlc-intent/SKILL.md"

    def bumped(self, version="0.8.0"):  # a release past the current one (0.7.0 since its release)
        from unittest import mock

        from sdlc_engine import projections

        return mock.patch.object(projections, "_version", return_value=version)

    def statuses(self):
        """{(path, harness): status} from the projection rows of `sdlc list-installed`."""
        from sdlc_engine import lifecycle

        st = lifecycle.load(self.root)
        rows = {(p, h): s for p, _k, h, s in lifecycle.classify_projections(self.root, st)}
        out = self.ok("list-installed")
        for (path, harness), status in rows.items():
            self.assertRegex(out, rf"{status}\s+{path} \(")
        return rows


class CoOwnedUpgrade(Round1Case):
    """H-1: a file codex and opencode both own is upgraded when both want the same new bytes."""

    def bind_both(self):
        self.ok("bind", "codex")
        self.ok("bind", "opencode")

    def test_version_bump(self):
        import hashlib

        self.bind_both()
        with self.bumped():
            rows = self.statuses()
            self.assertEqual(rows[(self.ONBOARD, "codex")], "stale")
            self.assertEqual(rows[(self.ONBOARD, "opencode")], "stale")
            self.assertEqual(rows[(self.INTENT, "codex")], "current")
            out = self.ok("upgrade", "--yes")
            self.assertIn(f"refresh projection {self.ONBOARD}", out)
            data = (self.root / self.ONBOARD).read_bytes()
            self.assertIn(b"/tree/v0.8.0/docs/examples/", data)
            owners = self.ledger()[self.ONBOARD]["owners"]
            digest = hashlib.sha256(data).hexdigest()
            self.assertEqual({h: o["sha256"] for h, o in owners.items()}, {"codex": digest, "opencode": digest})
            self.assertEqual({h: o["version"] for h, o in owners.items()}, {"codex": "0.8.0", "opencode": "0.8.0"})
            rows = self.statuses()
            self.assertEqual({rows[(self.ONBOARD, h)] for h in ("codex", "opencode")}, {"current"})
            self.assertIn("already current", self.ok("bind", "codex"))

    def test_bind_after_bump(self):
        """`bind codex` after a release replaces the shared file for both owners, as upgrade does."""
        self.bind_both()
        with self.bumped():
            self.ok("bind", "codex")
            self.assertIn(b"/tree/v0.8.0/", (self.root / self.ONBOARD).read_bytes())
            rows = self.statuses()
            self.assertEqual({rows[(self.ONBOARD, h)] for h in ("codex", "opencode")}, {"current"})

    def test_modified_shared_file_kept(self):
        self.bind_both()
        p = self.root / self.ONBOARD
        p.write_bytes(p.read_bytes() + b"mine\n")
        edited = p.read_bytes()
        with self.bumped():
            self.assertEqual(self.statuses()[(self.ONBOARD, "codex")], "modified")
            self.assertIn(f"kept {self.ONBOARD}", self.ok("upgrade", "--yes"))
            self.assertEqual(p.read_bytes(), edited)


class MissingProjections(Round1Case):
    """M-1: a harness bound under 0.6.0 (its guidance region only) gets the new files from upgrade and repair."""

    def as_060(self):
        """bind codex, then leave the ledger and the tree as 0.6.0's bind left them: the AGENTS.md region only."""
        import shutil

        self.ok("bind", "codex")
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"] = {p: e for p, e in st["projections"].items() if p == "AGENTS.md"}
        state.write_text(json.dumps(st))
        shutil.rmtree(self.root / ".agents")

    def test_upgrade_projects(self):
        self.as_060()
        out = self.ok("upgrade", "--dry-run")
        self.assertIn(f"+ project {self.INTENT} (file, codex)", out)
        self.assertFalse((self.root / ".agents").exists())
        self.ok("upgrade", "--yes")
        self.assertTrue((self.root / self.INTENT).is_file())
        self.assertEqual(sorted(self.ledger()[self.INTENT]["owners"]), ["codex"])
        self.assertEqual(len([p for p in self.ledger() if p.startswith(".agents/")]), 28)

    def test_repair_projects(self):
        self.as_060()
        self.assertIn(f"+ project {self.INTENT}", self.ok("repair", "--dry-run"))
        self.ok("repair", "--yes")
        self.assertTrue((self.root / self.INTENT).is_file())

    def test_unrecorded_target_left_alone(self):
        self.as_060()
        p = self.root / self.INTENT
        p.parent.mkdir(parents=True)
        p.write_bytes(b"theirs\n")
        out = self.ok("upgrade", "--yes")
        self.assertIn(f"not projected {self.INTENT}", out)
        self.assertEqual(p.read_bytes(), b"theirs\n")
        self.assertNotIn(self.INTENT, self.ledger())
        self.assertTrue((self.root / ".agents/skills/sdlc-plan/SKILL.md").is_file())


class LifecycleOnProjections(Round1Case):
    """M-2 (R-11): list-installed, upgrade and repair on projected files, one owner."""

    def test_modified_kept_and_reported(self):
        self.ok("bind", "codex")
        p = self.root / self.INTENT
        p.write_bytes(p.read_bytes() + b"note\n")
        edited = p.read_bytes()
        self.assertEqual(self.statuses()[(self.INTENT, "codex")], "modified")
        for cmd in (("repair", "--yes"), ("upgrade", "--yes")):
            with self.subTest(cmd), self.bumped():
                self.ok(*cmd)
                self.assertEqual(p.read_bytes(), edited)
        self.assertIn(f"kept {self.INTENT}", self.ok("unbind", "codex"))
        self.assertEqual(p.read_bytes(), edited)

    def test_deleted_restored_by_repair(self):
        self.ok("bind", "codex")
        p = self.root / self.INTENT
        data = p.read_bytes()
        p.unlink()
        self.assertEqual(self.statuses()[(self.INTENT, "codex")], "missing")
        self.assertIn(f"restore projection {self.INTENT}", self.ok("repair", "--yes"))
        self.assertEqual(p.read_bytes(), data)
        self.assertEqual(self.statuses()[(self.INTENT, "codex")], "current")

    def test_single_owner_upgrade(self):
        self.ok("bind", "codex")
        with self.bumped():
            self.assertEqual(self.statuses()[(self.ONBOARD, "codex")], "stale")
            self.ok("upgrade", "--yes")
            self.assertIn(b"/tree/v0.8.0/", (self.root / self.ONBOARD).read_bytes())


class Messages(Round1Case):
    """L-1, L-3, L-5: the duplicate-skill warning, the unbind summary, the no-.aiops/ hint."""

    def setUp(self):
        super().setUp()
        self.home = self.root.parent / f"{self.root.name}.home"
        self.home.mkdir()
        self.addCleanup(__import__("shutil").rmtree, self.home, True)
        os.environ["HOME"] = str(self.home)

    def enable(self, base, value=True, name="settings.json"):
        (base / ".claude").mkdir(exist_ok=True)
        (base / ".claude" / name).write_text(json.dumps({"enabledPlugins": {"zouj-ai-sdlc@zouj": value}}))

    def test_no_plugin_no_warning(self):
        self.assertNotIn("appears twice", self.ok("bind", "claude"))

    def test_plugin_enabled_cases(self):
        from sdlc_engine import projections as P

        self.assertFalse(P.plugin_enabled(self.root))
        self.enable(self.root, value=False)
        self.assertFalse(P.plugin_enabled(self.root))
        self.enable(self.root, name="settings.local.json")
        self.assertTrue(P.plugin_enabled(self.root))
        (self.root / ".claude" / "settings.local.json").unlink()
        self.enable(self.home)
        self.assertTrue(P.plugin_enabled(self.root))
        (self.home / ".claude" / "settings.json").unlink()
        target = self.root.parent / f"{self.root.name}.enabled.json"
        self.addCleanup(target.unlink)
        target.write_text(json.dumps({"enabledPlugins": {"zouj-ai-sdlc@zouj": True}}))
        (self.root / ".claude" / "settings.json").unlink()
        (self.root / ".claude" / "settings.json").symlink_to(target)
        self.assertFalse(P.plugin_enabled(self.root), "a symlinked settings file isn't read")

    def test_unbind_shared_summary(self):
        self.ok("bind", "codex")
        self.ok("bind", "opencode")
        out = self.ok("unbind", "codex")
        self.assertNotIn("Removed 28", out)
        self.assertIn("Released 28 shared files (still used by opencode)", out)
        self.assertTrue((self.root / self.INTENT).is_file())
        out = self.ok("unbind", "opencode")  # 0040: opencode's own agents and plugin files besides the shared 28
        self.assertRegex(out, r"Removed \d+ projected files: 3 in \.agents/sdlc-assets, 25 in \.agents/skills, ")

    def test_no_aiops_hint_only_after_success(self):
        import tempfile

        tmp = Path(tempfile.mkdtemp(dir=self.root.parent))
        self.addCleanup(__import__("shutil").rmtree, tmp, True)
        subprocess.run(["git", "init", "-q", str(tmp)], check=True, env=self.env)
        outside = tmp.parent / f"{tmp.name}.outside.md"
        self.addCleanup(outside.unlink)
        outside.write_text("x\n")
        (tmp / "AGENTS.md").symlink_to(outside)
        os.chdir(tmp)
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("Skills not projected", out + err)
        (tmp / "AGENTS.md").unlink()
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Skills not projected", out)
        self.assertLess(out.index("Bound codex guidance"), out.index("Skills not projected"))



class LedgerHarnessNames(Round1Case):
    """0038 S2: 0037 review round 2, N-2 (spec R-7). upgrade and repair take the harnesses to project for only from
    ledger entries that pass validate_entry, so an invalid entry adds no file."""

    def bogus_only(self):
        self.ok("bind", "codex")
        self.ok("unbind", "codex")
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"] = {"bogus.md": {"kind": "bogus", "owners": {"codex": {}}}}
        state.write_text(json.dumps(st))

    def test_invalid_entry_plans_nothing(self):
        self.bogus_only()
        for args in (("repair", "--dry-run"), ("upgrade", "--dry-run")):
            with self.subTest(args):
                _code, out, err = self.sdlc(*args)
                self.assertNotIn("+ project", out + err)
        self.assertRegex(self.ok("list-installed"), r"modified\s+bogus\.md")
        self.assertFalse((self.root / ".agents").exists())

    def test_valid_entry_plans_missing(self):
        """The positive control: a valid codex guidance entry with no files plans the 28 codex files."""
        MissingProjections.as_060(self)
        out = self.ok("repair", "--dry-run")
        self.assertEqual(out.count("+ project "), 28, out)


class GeminiBind(Round1Case):
    """0038 S4 (R-1, R-2, R-4): gemini co-owns the .agents/ projections codex and opencode get."""

    def test_bind_gemini_after_codex(self):
        self.ok("bind", "codex")
        paths = self.projected("codex")
        before = {p: ((self.root / p).read_bytes(), (self.root / p).stat().st_mtime_ns) for p in paths}
        out = self.ok("bind", "gemini")
        paths = [p for p in paths if not p.startswith(".codex/")]  # 0039: codex's launcher is codex's alone
        self.assertEqual(self.projected("gemini"), paths)
        for p in paths:
            self.assertEqual(sorted(self.ledger()[p]["owners"]), ["codex", "gemini"], p)
            self.assertEqual(((self.root / p).read_bytes(), (self.root / p).stat().st_mtime_ns), before[p], p)
        self.assertIn("GEMINI.md", out)
        self.assertFalse((self.root / ".gemini").exists())

    def test_bind_gemini_alone(self):
        from sdlc_engine import projections

        out = self.ok("bind", "gemini")
        files = {s.path: s.content for s in projections.desired("gemini") if s.kind == "file"}
        self.assertEqual(len(files), 28)
        for p, data in files.items():
            self.assertEqual((self.root / p).read_bytes(), data, p)
            self.assertEqual(sorted(self.ledger()[p]["owners"]), ["gemini"], p)
        self.assertIn("25 in .agents/skills", out)
        self.assertIn("3 in .agents/sdlc-assets", out)
        self.assertFalse((self.root / ".gemini").exists())

    def test_without_aiops_hint(self):
        import shutil
        import tempfile

        tmp = Path(tempfile.mkdtemp(dir=self.root.parent))
        self.addCleanup(shutil.rmtree, tmp, True)
        subprocess.run(["git", "init", "-q", str(tmp)], check=True, env=self.env)
        os.chdir(tmp)
        code, out, err = self.sdlc("bind", "gemini")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Bound gemini guidance", out)
        self.assertIn("Skills not projected", out)
        self.assertFalse((tmp / ".agents").exists())


class GeminiPointerUpgrade(Round1Case):
    """0038 S5 (R-3): a GEMINI.md region bound before 0038 is stale; upgrade refreshes it and keeps the user's text."""

    OLD = ("# zouj-ai-sdlc repository guidance\n\nFollow the repository's approved SDLC workflow. Treat `.aiops/` "
           "artifacts and their human approval gates as\nauthoritative. Do not claim that written guidance alone "
           "blocks tools or grants approval.\n\n{{HARNESS_GUIDANCE}}\n")

    def test_old_region_is_stale_then_refreshed(self):
        from unittest import mock

        from sdlc_engine import asset_resources, bindings

        user = b"# Ours\n\nGemini notes we wrote.\n"
        (self.root / "GEMINI.md").write_bytes(user)
        real = asset_resources.read_text

        def old_template(name, *a, **kw):
            return self.OLD if name == "templates/bindings/gemini.md" else real(name, *a, **kw)

        with mock.patch.object(bindings.asset_resources, "read_text", side_effect=old_template):
            self.ok("bind", "gemini")
        self.assertNotIn(b"that file is this one", (self.root / "GEMINI.md").read_bytes())
        self.assertEqual(self.statuses()[("GEMINI.md", "gemini")], "stale")
        self.ok("upgrade", "--yes")
        data = (self.root / "GEMINI.md").read_bytes()
        self.assertTrue(data.startswith(user), data)
        self.assertIn(b"For Gemini CLI, that file is this one, `GEMINI.md`.", data)
        self.assertEqual(self.statuses()[("GEMINI.md", "gemini")], "current")


class GeminiLifecycle(Round1Case):
    """0038 S6 (R-4, R-5, R-9, Rollout & rollback): upgrade, repair, list-installed and unbind, gemini an owner."""

    CO = ("codex", "gemini", "opencode")

    def bind(self, *harnesses):
        for h in harnesses:
            self.ok("bind", h)

    def as_guidance_only(self, keep=()):
        """gemini bound before 0038: its GEMINI.md region and no file ownership (keep: owners that stay)."""
        import shutil

        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        for path, entry in list(st["projections"].items()):
            if entry["kind"] == "file":
                entry["owners"].pop("gemini", None)
                if not entry["owners"]:
                    del st["projections"][path]
        state.write_text(json.dumps(st))
        if not keep:
            shutil.rmtree(self.root / ".agents")

    def test_version_bump_three_owners(self):
        import hashlib

        self.bind(*self.CO)
        with self.bumped():
            rows = self.statuses()
            self.assertEqual({rows[(self.ONBOARD, h)] for h in self.CO}, {"stale"})
            self.ok("upgrade", "--yes")
            digest = hashlib.sha256((self.root / self.ONBOARD).read_bytes()).hexdigest()
            owners = self.ledger()[self.ONBOARD]["owners"]
            self.assertEqual({h: (o["sha256"], o["version"]) for h, o in owners.items()},
                             {h: (digest, "0.8.0") for h in self.CO})

    def test_modified_shared_file_kept(self):
        self.bind(*self.CO)
        p = self.root / self.ONBOARD
        p.write_bytes(p.read_bytes() + b"mine\n")
        edited = p.read_bytes()
        with self.bumped():
            self.assertEqual(self.statuses()[(self.ONBOARD, "gemini")], "modified")
            for cmd in (("upgrade", "--yes"), ("repair", "--yes")):
                with self.subTest(cmd):
                    self.ok(*cmd)
                    self.assertEqual(p.read_bytes(), edited)
        self.ok("unbind", "gemini")
        self.assertEqual(p.read_bytes(), edited)
        self.assertEqual(self.statuses()[(self.ONBOARD, "codex")], "modified")

    def test_repair_restores(self):
        for harnesses in (("gemini",), ("gemini", "codex")):
            with self.subTest(harnesses):
                self.bind(*harnesses)
                p = self.root / self.INTENT
                data = p.read_bytes()
                p.unlink()
                self.assertEqual(self.statuses()[(self.INTENT, "gemini")], "missing")
                self.ok("repair", "--yes")
                self.assertEqual(p.read_bytes(), data)
                self.assertEqual(sorted(self.ledger()[self.INTENT]["owners"]), sorted(harnesses))
                for h in harnesses:
                    self.ok("unbind", h)

    def test_guidance_only_start(self):
        self.bind("gemini")
        self.as_guidance_only()
        out = self.ok("upgrade", "--dry-run")
        self.assertEqual(out.count("(file, gemini)"), 28, out)
        self.assertIn(f"+ project {self.INTENT} (file, gemini)", out)
        self.assertFalse((self.root / ".agents").exists())
        self.ok("upgrade", "--yes")
        self.assertEqual(sorted(self.ledger()[self.INTENT]["owners"]), ["gemini"])
        self.assertEqual(len([p for p in self.ledger() if p.startswith(".agents/")]), 28)
        self.assertNotIn("+ project", self.ok("upgrade", "--dry-run"))

    def test_guidance_only_with_codex_bound(self):
        self.bind("codex", "gemini")
        self.as_guidance_only(keep=("codex",))
        p = self.root / self.INTENT
        before = (p.read_bytes(), p.stat().st_mtime_ns)
        self.ok("upgrade", "--yes")
        self.assertEqual(sorted(self.ledger()[self.INTENT]["owners"]), ["codex", "gemini"])
        self.assertEqual((p.read_bytes(), p.stat().st_mtime_ns), before)

    def test_guidance_only_unrecorded_target_kept(self):
        self.bind("gemini")
        self.as_guidance_only()
        p = self.root / self.INTENT
        p.parent.mkdir(parents=True)
        p.write_bytes(b"theirs\n")
        out = self.ok("upgrade", "--yes")
        self.assertIn(f"not projected {self.INTENT} (gemini)", out)
        self.assertEqual(p.read_bytes(), b"theirs\n")
        self.assertNotIn(self.INTENT, self.ledger())

    def test_engine_without_gemini_in_bind(self):
        """Rollback: an engine whose agents.json doesn't bind gemini (before 0038) reads a ledger where gemini
        co-owns the files: list-installed works, unbind gemini releases them and removes its region."""
        from unittest import mock

        from sdlc_engine import projections

        self.bind("codex", "gemini")
        real = projections._bound_mappings

        def before_0038(harness):
            return [] if harness == "gemini" else real(harness)

        with mock.patch.object(projections, "_bound_mappings", side_effect=before_0038):
            self.ok("list-installed")
            self.ok("unbind", "gemini")
        self.assertEqual(sorted(self.ledger()[self.INTENT]["owners"]), ["codex"])
        self.assertTrue((self.root / self.INTENT).is_file())
        self.assertNotIn("GEMINI.md", self.ledger())
        self.assertFalse((self.root / "GEMINI.md").exists())


class OpenCodeBind(Round1Case):
    """0040 S8 (R-10, R-12, R-14): `bind opencode` writes the plugin, the launcher and the 12 agents beside 0037's
    files and says what OpenCode does with them; run by the agent (OPENCODE=1 or Claude Code), it leaves them to the
    human (R-13)."""

    LAUNCHER, PLUGIN = ".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts"
    NOTE = ("no review step", "OpenCode's log", "only warn", "guarantee")

    def test_bind_writes_plugin_and_agents(self):
        from sdlc_engine import projections

        out = self.ok("bind", "opencode")
        specs = {s.path: s for s in projections.desired("opencode")}
        for path in (self.LAUNCHER, self.PLUGIN, ".opencode/agents/sdlc-architect.md"):
            self.assertEqual((self.root / path).read_bytes(), specs[path].content)
            self.assertEqual(sorted(self.ledger()[path]["owners"]), ["opencode"])
        for phrase in self.NOTE:
            self.assertIn(phrase, out)
        for absent in ("opencode.json", "opencode.jsonc", ".opencode/opencode.json"):
            self.assertFalse((self.root / absent).exists())
        again = self.ok("bind", "opencode")
        self.assertIn("already current", again)
        self.assertNotIn("no review step", again)

    def test_agent_run_leaves_opencode_files_to_the_human(self):
        self.to_execution()
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True, env=self.env)
        subprocess.run(["git", "commit", "-qm", "artifacts"], cwd=self.root, check=True, env=self.env)
        for marker in ({"OPENCODE": "1"}, {"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root)}):
            with self.subTest(marker=marker):
                r = self.run_sdlc("bind", "opencode", env=marker)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
                for held in (self.LAUNCHER, self.PLUGIN, ".opencode/plugins", ".opencode/agents"):
                    self.assertFalse((self.root / held).exists(), held)  # the template asset isn't protected
                self.assertIn(".opencode/plugins/sdlc-zouj.ts", r.stdout)
                self.assertIn("in their own terminal", r.stdout)
                self.assertIn("/lib bind opencode", r.stdout)
        r = self.run_sdlc("bind", "opencode")  # the human, in a terminal
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / self.PLUGIN).is_file())
        self.assertTrue((self.root / self.LAUNCHER).is_file())


USER_OPENCODE = {  # a user's own OpenCode files: its config (LF or CRLF), a plugin and an agent of its own
    "opencode.json": b'{\n  "$schema": "https://opencode.ai/config.json",\n  "plugin": ["our-plugin"]\n}\n',
    ".opencode/plugins/mine.ts": b'export default { id: "mine", setup: async () => {} }\n',
    ".opencode/agents/mine.md": b"---\ndescription: ours\nmode: subagent\n---\nOur own agent.\n",
}


class OpenCodeRoundTrip(Round1Case):
    """0040 S10 (R-17, AC-3): opencode's plugin, launcher and agents beside a user's own OpenCode files: every unbind
    order restores the tree byte for byte, the user's files are never written (bytes and mtime), edits are kept, a
    missing launcher comes back, and unrecorded content at the plugin's path is refused."""

    LAUNCHER, PLUGIN, AGENT = ".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts", \
        ".opencode/agents/sdlc-architect.md"

    def write_opencode_files(self, crlf=False):
        for rel, data in USER_OPENCODE.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data.replace(b"\n", b"\r\n") if crlf and rel == "opencode.json" else data)

    def stamps(self):
        return {rel: ((self.root / rel).read_bytes(), (self.root / rel).stat().st_mtime_ns) for rel in USER_OPENCODE}

    def test_orders(self):
        """The 24 bind orders of the four harnesses, each paired with another unbind order, opencode.json LF and CRLF."""
        orders = list(itertools.permutations(HARNESSES))
        pairs = [(orders[i], orders[(i + 7) % len(orders)]) for i in range(len(orders))]
        self.assertEqual(len({u for _b, u in pairs}), 24)
        for n, (binds, unbinds) in enumerate(pairs):
            with self.subTest(binds=binds, unbinds=unbinds):
                self.write_user_files(crlf=n % 2 == 1)
                self.write_opencode_files(crlf=n % 2 == 0)
                snapshot = tree(self.root)
                stamps = self.stamps()
                for h in binds:
                    self.ok("bind", h)
                    self.assertEqual(self.stamps(), stamps)
                for rel in (self.LAUNCHER, self.PLUGIN, self.AGENT):
                    self.assertTrue((self.root / rel).is_file(), rel)
                for h in unbinds:
                    self.ok("unbind", h)
                    self.assertEqual(self.stamps(), stamps)
                self.assertEqual(tree(self.root), snapshot)
                self.assertFalse([p for p in self.ledger() if p.startswith(".opencode/")])

    def test_user_edits_kept(self):
        self.write_opencode_files()
        self.ok("bind", "opencode")
        plugin, agent = self.root / self.PLUGIN, self.root / self.AGENT
        plugin.write_bytes(plugin.read_bytes() + b"// our note\n")
        agent.write_bytes(agent.read_bytes() + b"\nOur addition.\n")
        edited = plugin.read_bytes(), agent.read_bytes()
        rows = self.statuses()
        self.assertEqual((rows[(self.PLUGIN, "opencode")], rows[(self.AGENT, "opencode")]), ("modified", "modified"))
        for cmd in (("repair", "--yes"), ("upgrade", "--yes")):
            with self.subTest(cmd), self.bumped():
                code, _out, err = self.sdlc(*cmd)  # refused since 0053 (contract 12); before, kept with exit 0
                self.assertEqual(code, 1, err)
                self.assertIn(f"{self.PLUGIN} was edited by hand", err)
                self.assertEqual((plugin.read_bytes(), agent.read_bytes()), edited)
        out = self.ok("unbind", "opencode")
        self.assertIn(f"kept {self.PLUGIN}", out)
        self.assertIn(f"kept {self.AGENT}", out)
        self.assertEqual((plugin.read_bytes(), agent.read_bytes()), edited)

    def test_missing_launcher_restored(self):
        self.ok("bind", "opencode")
        p = self.root / self.LAUNCHER
        data = p.read_bytes()
        p.unlink()
        self.assertEqual(self.statuses()[(self.LAUNCHER, "opencode")], "missing")
        out = self.ok("repair", "--yes")
        self.assertIn(f"restore projection {self.LAUNCHER}", out)
        self.assertIn("no review step", out)
        self.assertEqual(p.read_bytes(), data)

    def test_unrecorded_plugin_refused(self):
        p = self.root / self.PLUGIN
        p.parent.mkdir(parents=True)
        p.write_bytes(b'export default { id: "sdlc-zouj", setup: async () => {} }\n')
        before = tree(self.root)
        code, out, err = self.sdlc("bind", "opencode")
        self.assertEqual(code, 1, out + err)
        self.assertIn(self.PLUGIN, err)
        self.assertIn("Procedure:", err)
        self.assertEqual(tree(self.root), before)


class Relabel(Case):
    """0059 S6 (AC-3, R-8): after `sdlc upgrade` every unedited file that holds what this engine writes says so. Without
    that, a file no release changed would keep its old version, and a typed approval would stay refused."""

    OLD = "0.0.9"
    SKILL = ".agents/skills/sdlc-intent/SKILL.md"

    def old(self, *harnesses):
        from unittest import mock

        from sdlc_engine import cli

        with mock.patch.object(cli, "plugin_version", lambda: self.OLD):
            for h in harnesses:
                self.ok("bind", h)

    def labels(self):
        from sdlc_engine import lifecycle

        return {(path, h): o["version"] for path, e in self.ledger().items() if path not in lifecycle.LOCAL_PATHS
                for h, o in e["owners"].items()}  # fmt: skip

    def test_unchanged_files(self):
        from sdlc_engine import _version

        self.old("claude", "codex", "gemini")
        before = tree(self.root)
        self.assertEqual(set(self.labels().values()), {self.OLD})
        dry = self.ok("upgrade", "--dry-run")
        self.assertRegex(dry, rf"record \d+ unchanged projection\(s\) as {re.escape(_version.VERSION)} in ")
        refreshed = set(re.findall(r"refresh projection (\S+)", dry))  # those that name the release's tag
        self.assertNotIn(self.SKILL, refreshed)
        self.assertEqual(set(self.labels().values()), {self.OLD})
        self.ok("upgrade", "--yes")
        self.assertEqual(set(self.labels().values()), {_version.VERSION})
        self.assertIn((self.SKILL, "codex"), self.labels())
        self.assertIn((self.SKILL, "gemini"), self.labels())  # co-owned
        after = tree(self.root)
        self.assertEqual({k: after.get(k) for k in before if k not in refreshed},
                         {k: v for k, v in before.items() if k not in refreshed})  # fmt: skip
        self.assertIn("Nothing to upgrade", self.ok("upgrade", "--yes"))

    def test_only_a_label_is_old(self):
        """The repository is at this version already, so the label is the only work left."""
        from sdlc_engine import _version

        self.old("codex")
        self.ok("upgrade", "--yes")
        state = self.root / ".aiops" / "install-state.json"
        st = json.loads(state.read_text())
        st["projections"][self.SKILL]["owners"]["codex"]["version"] = self.OLD
        state.write_text(json.dumps(st))
        out = self.ok("upgrade", "--yes")
        self.assertNotIn("Nothing to upgrade", out)
        self.assertEqual(self.labels()[(self.SKILL, "codex")], _version.VERSION)

    def test_edited_file_keeps_its_label(self):
        self.old("codex")
        with (self.root / self.SKILL).open("a") as f:
            f.write("ours\n")
        self.ok("upgrade", "--yes")
        old = [k for k, v in self.labels().items() if v == self.OLD]
        self.assertEqual(old, [(self.SKILL, "codex")])

    def test_a_dropped_file_keeps_its_label(self):
        """A skill this engine no longer ships isn't what it would write."""
        from unittest import mock

        from sdlc_engine import projections

        self.old("codex")
        real = projections.desired
        with mock.patch.object(projections, "desired", lambda h: [s for s in real(h) if s.path != self.SKILL]):
            self.ok("upgrade", "--yes")
        self.assertEqual([k for k, v in self.labels().items() if v == self.OLD], [(self.SKILL, "codex")])


if __name__ == "__main__":
    import unittest

    sys.exit(unittest.main())



class CodexBind(Round1Case):
    """0039 S7 (R-10, R-12, R-14): `bind codex` writes the launcher and the three hook items beside 0037's files,
    says what Codex needs before it runs them, and leaves .codex/ to the human when the agent runs it."""

    LAUNCHER, HOOKS = ".codex/sdlc-hook.sh", ".codex/hooks.json"
    NOTE = ("/hooks", "hash", "guarantee", "ZOUJ_SDLC_LIB")

    def test_bind_writes_hooks(self):
        from sdlc_engine import projections

        out = self.ok("bind", "codex")
        specs = {s.path: s for s in projections.desired("codex")}
        self.assertEqual((self.root / self.LAUNCHER).read_bytes(), specs[self.LAUNCHER].content)
        doc = json.loads((self.root / self.HOOKS).read_text())
        self.assertEqual(sorted(doc["hooks"]), ["PreToolUse", "Stop", "UserPromptSubmit"])
        self.assertEqual(self.ledger()[self.HOOKS]["kind"], "json-items")
        self.assertEqual(sorted(self.ledger()[self.HOOKS]["owners"]), ["codex"])
        self.assertEqual(sorted(self.ledger()[self.LAUNCHER]["owners"]), ["codex"])
        for phrase in self.NOTE:
            self.assertIn(phrase, out)
        self.assertFalse((self.root / ".codex" / "config.toml").exists())
        self.assertFalse((self.root / ".codex" / "agents").exists())
        again = self.ok("bind", "codex")
        self.assertIn("already current", again)
        self.assertIn("2 in .codex", again)
        self.assertNotIn("review them in `/hooks`", again)

    def test_agent_run_leaves_codex_dir_to_the_human(self):
        self.to_execution()
        subprocess.run(["git", "add", "-A"], cwd=self.root, check=True, env=self.env)
        subprocess.run(["git", "commit", "-qm", "artifacts"], cwd=self.root, check=True, env=self.env)
        r = self.run_sdlc("bind", "codex", env={"CLAUDECODE": "1", "CLAUDE_PROJECT_DIR": str(self.root)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / ".agents/skills/sdlc-intent/SKILL.md").is_file())
        self.assertFalse((self.root / ".codex").exists())
        self.assertIn(".codex/hooks.json", r.stdout)
        self.assertIn("in their own terminal", r.stdout)
        self.assertIn("/lib bind codex", r.stdout)
        r = self.run_sdlc("bind", "codex")  # the human, in a terminal
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / self.LAUNCHER).is_file())

    def test_without_aiops_guidance_only(self):
        import shutil
        import tempfile

        tmp = Path(tempfile.mkdtemp(dir=self.root.parent))
        self.addCleanup(shutil.rmtree, tmp, True)
        subprocess.run(["git", "init", "-q", str(tmp)], check=True, env=self.env)
        os.chdir(tmp)
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(code, 0, out + err)
        self.assertIn("Bound codex guidance", out)
        self.assertFalse((tmp / ".codex").exists())

    def test_upgrade_says_review_again(self):
        self.ok("bind", "codex")
        with self.bumped():
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "current")  # the items' bytes don't change
        from unittest import mock

        from sdlc_engine import projections

        real = projections.desired

        def changed(harness):
            specs = real(harness)
            if harness != "codex":
                return specs
            hooks = specs[-1]
            groups = tuple(dict(g, hooks=[dict(h, timeout=h["timeout"] + 1) for h in g["hooks"]])
                           for g in hooks.content)
            return specs[:-1] + [projections.Projection("codex", "json-items", hooks.path, hooks.names, groups)]

        with mock.patch.object(projections, "desired", changed):
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "stale")
            out = self.ok("upgrade", "--yes")
            self.assertIn("/hooks", out)
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "current")
            self.assertEqual(json.loads((self.root / self.HOOKS).read_text())["hooks"]["Stop"][0]["hooks"][0]
                             ["timeout"], 601)

    def test_docs(self):
        """S10 (R-8, R-14): the README says where the launcher finds the engine and what Codex's trust needs."""
        from helpers import ROOT

        readme = (ROOT / "README.md").read_text()
        for phrase in ("ZOUJ_SDLC_LIB", "/hooks", ".codex/hooks.json", ".codex/sdlc-hook.sh",
                       "Unbind before downgrading", "pip install --user"):
            self.assertIn(phrase, readme)

    def test_upgrade_adds_hooks_to_a_codex_bound_before_0039(self):
        """A repository bound under 0037-0038 (the .agents/ files only) gets the hooks from `upgrade --yes`."""
        from unittest import mock

        from sdlc_engine import projections

        real = projections.desired
        with mock.patch.object(projections, "desired", lambda h: real(h)[:-2] if h == "codex" else real(h)):
            self.ok("bind", "codex")
        self.assertFalse((self.root / ".codex").exists())
        out = self.ok("upgrade", "--yes")
        self.assertTrue((self.root / self.LAUNCHER).is_file())
        self.assertIn("PreToolUse", json.loads((self.root / self.HOOKS).read_text())["hooks"])
        self.assertIn("/hooks", out)



USER_CODEX = {  # a user's own Codex files, CRLF: config.toml with its own [hooks] tables, hooks.json with a group
    ".codex/config.toml": (b'# our Codex settings\r\nmodel = "gpt-5-codex"\r\n\r\n[hooks]\r\n# a hook of our own\r\n'
                           b'[[hooks.PreToolUse]]\r\nmatcher = "^Bash$"\r\n\r\n[[hooks.PreToolUse.hooks]]\r\n'
                           b'type = "command"\r\ncommand = "./scripts/audit.sh"\r\n'),
    ".codex/hooks.json": (b'{\r\n  "hooks": {\r\n    "PreToolUse": [\r\n      {\r\n        "matcher": "^Bash$",\r\n'
                          b'        "hooks": [\r\n          {"type": "command", "command": "./scripts/audit.sh"}\r\n'
                          b'        ]\r\n      }\r\n    ]\r\n  }\r\n}\r\n'),
}


class CodexRoundTrip(Round1Case):
    """0039 S9 (R-17, AC-3): codex's launcher and hook items beside a user's own .codex/ files: every unbind order
    restores the tree byte for byte, .codex/config.toml is never written (bytes and mtime) and no .codex/agents/
    appears; edits are kept, a missing launcher comes back, unrecorded content is refused, a changed template is
    stale, and an engine without json-items refuses to unbind what it can't read."""

    LAUNCHER, HOOKS, CONFIG = ".codex/sdlc-hook.sh", ".codex/hooks.json", ".codex/config.toml"

    def write_codex_files(self, with_hooks=True):
        for rel, data in USER_CODEX.items():
            p = self.root / rel
            if rel == self.HOOKS and not with_hooks:
                p.unlink(missing_ok=True)
                continue
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)

    def config_stamp(self):
        p = self.root / self.CONFIG
        return p.read_bytes(), p.stat().st_mtime_ns

    def assert_codex_untouched(self, stamp):
        self.assertEqual(self.config_stamp(), stamp)
        self.assertFalse((self.root / ".codex" / "agents").exists())

    def test_orders(self):
        """The 24 bind orders of the four harnesses, each paired with another unbind order; the user's hooks.json is
        there in half the runs (the engine then adds only its own arrays) and absent in the other half (it creates
        the file), with LF and CRLF guidance files."""
        orders = list(itertools.permutations(HARNESSES))
        pairs = [(orders[i], orders[(i + 5) % len(orders)]) for i in range(len(orders))]
        self.assertEqual(len({u for _b, u in pairs}), 24)
        for n, (binds, unbinds) in enumerate(pairs):
            with_hooks = n % 4 < 2
            with self.subTest(binds=binds, unbinds=unbinds, with_hooks=with_hooks):
                self.write_user_files(crlf=n % 2 == 1)
                self.write_codex_files(with_hooks)
                snapshot = tree(self.root)
                stamp = self.config_stamp()
                for h in binds:
                    self.ok("bind", h)
                    self.assert_codex_untouched(stamp)
                doc = json.loads((self.root / self.HOOKS).read_text())
                self.assertEqual(len(doc["hooks"]["PreToolUse"]), 2 if with_hooks else 1)
                self.assertEqual(sorted(doc["hooks"]), ["PreToolUse", "Stop", "UserPromptSubmit"])
                self.assertEqual((self.root / self.HOOKS).read_bytes().count(b"\r\n") > 0, with_hooks)
                self.assertTrue((self.root / self.LAUNCHER).is_file())
                for h in unbinds:
                    self.ok("unbind", h)
                    self.assert_codex_untouched(stamp)
                self.assertEqual(tree(self.root), snapshot)
                self.assertFalse([p for p in self.ledger() if p.startswith(".codex/")])

    def test_user_edits_kept(self):
        self.write_codex_files()
        self.ok("bind", "codex")
        hooks, launcher = self.root / self.HOOKS, self.root / self.LAUNCHER
        hooks.write_bytes(hooks.read_bytes().replace(b'"timeout": 600', b'"timeout": 900'))
        launcher.write_bytes(launcher.read_bytes() + b"# our note\n")
        edited = hooks.read_bytes(), launcher.read_bytes()
        rows = self.statuses()
        self.assertEqual((rows[(self.HOOKS, "codex")], rows[(self.LAUNCHER, "codex")]), ("modified", "modified"))
        for cmd in (("repair", "--yes"), ("upgrade", "--yes")):
            with self.subTest(cmd), self.bumped():
                code, _out, err = self.sdlc(*cmd)  # refused since 0053 (contract 12); before, kept with exit 0
                self.assertEqual(code, 1, err)
                self.assertIn(f"{self.LAUNCHER} was edited by hand", err)
                self.assertEqual((hooks.read_bytes(), launcher.read_bytes()), edited)
        out = self.ok("unbind", "codex")
        self.assertIn(f"kept {self.LAUNCHER}", out)
        self.assertIn(f"kept {self.HOOKS}", out)
        # the three items are one recorded projection with one hash: an edit to any keeps all three (0035's rule)
        self.assertEqual((hooks.read_bytes(), launcher.read_bytes()), edited)

    def test_missing_launcher_restored(self):
        self.ok("bind", "codex")
        p = self.root / self.LAUNCHER
        data = p.read_bytes()
        p.unlink()
        self.assertEqual(self.statuses()[(self.LAUNCHER, "codex")], "missing")
        out = self.ok("repair", "--yes")
        self.assertIn(f"restore projection {self.LAUNCHER}", out)
        self.assertIn("review them in `/hooks`", out)
        self.assertEqual(p.read_bytes(), data)

    def test_unrecorded_launcher_refused(self):
        p = self.root / self.LAUNCHER
        p.parent.mkdir(parents=True)
        p.write_bytes(b"#!/bin/sh\nexit 0\n")
        before = tree(self.root)
        code, out, err = self.sdlc("bind", "codex")
        self.assertEqual(code, 1, out + err)
        self.assertIn(self.LAUNCHER, err)
        self.assertIn("Procedure:", err)
        self.assertEqual(tree(self.root), before)

    def test_version_bump(self):
        """A version bump leaves the items current (their bytes, so Codex's hash, don't change); a changed template
        makes them stale, and `upgrade --yes` replaces them and asks for the /hooks review again."""
        from unittest import mock

        from sdlc_engine import projections

        self.write_codex_files()
        self.ok("bind", "codex")
        with self.bumped():
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "current")
        real = projections.desired

        def changed(harness):
            specs = real(harness)
            if harness != "codex":
                return specs
            groups = tuple(dict(g, hooks=[dict(h, timeout=h["timeout"] * 2) for h in g["hooks"]])
                           for g in specs[-1].content)
            return specs[:-1] + [projections.Projection("codex", "json-items", self.HOOKS, specs[-1].names, groups)]

        with mock.patch.object(projections, "desired", changed), self.bumped():
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "stale")
            out = self.ok("upgrade", "--yes")
            self.assertIn("review them in `/hooks`", out)
            self.assertEqual(self.statuses()[(self.HOOKS, "codex")], "current")
        doc = json.loads((self.root / self.HOOKS).read_text())
        self.assertEqual(doc["hooks"]["Stop"][0]["hooks"][0]["timeout"], 1200)
        self.assertEqual(doc["hooks"]["PreToolUse"][0]["hooks"][0]["command"], "./scripts/audit.sh")

    def test_old_engine(self):
        """An engine from before 0039 (main's: no json-items kind, no .codex specs) reads the ledger: list-installed
        exits 0, and `unbind codex` refuses with nothing written; so unbind before downgrading."""
        from unittest import mock

        from sdlc_engine import projections

        self.write_codex_files()
        self.ok("bind", "codex")
        before = tree(self.root), (self.root / ".aiops" / "install-state.json").read_bytes()
        real = projections.desired
        old_kinds = tuple(k for k in projections.KINDS if k != "json-items")
        impl = {k: v for k, v in projections.KIND_IMPL.items() if k != "json-items"}
        with mock.patch.object(projections, "KINDS", old_kinds), \
                mock.patch.dict(projections.KIND_IMPL, impl, clear=True), \
                mock.patch.object(projections, "desired", lambda h: real(h)[:-2] if h == "codex" else real(h)):
            code, out, err = self.sdlc("list-installed")
            self.assertEqual(code, 0, out + err)
            code, out, err = self.sdlc("unbind", "codex")
            self.assertEqual(code, 1, out + err)
            self.assertIn(self.HOOKS, err)
            self.assertIn("Procedure:", err)
        self.assertEqual((tree(self.root), (self.root / ".aiops" / "install-state.json").read_bytes()), before)
