"""Standalone package resource and installation contracts for intent 0032."""

import json
import unittest
import shutil
import subprocess
import sys
import tempfile
import hashlib
import os
import venv
from pathlib import Path

from helpers import ROOT  # noqa: F401; adds the source package to sys.path for repository-level tests


class PackageResources(unittest.TestCase):
    def test_binding_templates_are_packaged(self):
        from sdlc_engine import asset_resources

        agents = asset_resources.read_text("templates/bindings/agents.md")
        gemini = asset_resources.read_text("templates/bindings/gemini.md")
        self.assertIn("{{HARNESS_GUIDANCE}}", agents)
        self.assertIn("{{HARNESS_GUIDANCE}}", gemini)

    def test_binding_profiles_declare_truthful_capabilities(self):
        import json

        from sdlc_engine import asset_resources
        from sdlc_engine.adapters import claude_code

        profiles = json.loads(asset_resources.read_text("defaults/harness-profiles.json"))
        self.assertEqual(set(profiles), {"claude", "codex", "gemini", "opencode"})
        self.assertEqual(set(claude_code.CAPABILITIES.values()), {"blocking"})
        self.assertIn("installed", profiles["claude"]["guidance"].lower())
        self.assertIn("enabled", profiles["claude"]["guidance"].lower())
        for harness in ("codex", "gemini", "opencode"):
            with self.subTest(harness=harness):
                self.assertEqual(profiles[harness]["capability"], "passive")
                self.assertIn("advisory", profiles[harness]["guidance"].lower())
                self.assertIn("does not synchronously block", profiles[harness]["guidance"].lower())

    def test_docs_name_native_harnesses(self):
        """0040 S11 (R-14, AC-5): README.md and docs/install.md name claude, codex and opencode as native, Google
        Antigravity CLI as planned for a later intent (0041 R-6: 0041 became the cleanup intent), the OpenCode version
        the plugin is written for, and its limits."""
        for name in ("README.md", "docs/install.md"):
            text = " ".join((ROOT / name).read_text().split())
            with self.subTest(doc=name):
                self.assertIn("native support for `claude`, `codex` and `opencode`", text)
                self.assertIn("Google Antigravity CLI", text)
                self.assertIn("Google Antigravity CLI is planned for a later intent", text)
                self.assertIn("v2.6.6", text)
                self.assertIn("OpenCode plugin", text)
                for limit in ("skips", "OPENCODE=1", "no live OpenCode", "only warn"):
                    self.assertIn(limit, text)
        readme = " ".join((ROOT / "README.md").read_text().split())
        self.assertIn("| `opencode` | none (the shared `.agents/` skills) | `.opencode/agents/sdlc-<id>.md`", readme)
        self.assertIn("### OpenCode (plugin)", (ROOT / "README.md").read_text())  # 0041 R-8: a route of its own

    def test_runtime_assets_use_package_traversables(self):
        from sdlc_engine import asset_resources

        names = (
            "schemas/spec.json",
            "templates/artifacts/spec.md",
            "defaults/secret-paths",
            "defaults/rules",
            "templates/scaffold/CLAUDE.md",
            "skills/using-zouj-ai-sdlc/SKILL.md",
            "hooks/engine.sh",
            ".claude-plugin/plugin.json",
            "bin/sdlc",
        )
        for name in names:
            with self.subTest(asset=name):
                self.assertEqual(asset_resources.read_bytes(name), (ROOT / name).read_bytes())
        self.assertIn('"kind": "spec"', asset_resources.read_text("schemas/spec.json"))
        self.assertIn("# Spec:", asset_resources.read_text("templates/artifacts/spec.md"))
        self.assertIn("*.pem", asset_resources.read_text("defaults/secret-paths"))
        self.assertIn("##", asset_resources.read_text("skills/using-zouj-ai-sdlc/SKILL.md"))

    def test_required_package_asset_missing_fails_closed(self):
        from sdlc_engine import asset_resources

        with self.assertRaises(FileNotFoundError):
            asset_resources.read_text("defaults/required-list-that-does-not-exist")

    def test_cli_and_machine_resources_do_not_require_source_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "sdlc_engine"
            shutil.copytree(ROOT / "lib" / "sdlc_engine", package)
            code = (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from sdlc_engine import machine, cli, rules; "
                "assert machine.SCHEMAS['spec']['kind'] == 'spec'; "
                "assert '# Spec:' in cli._render('spec', '0001', 'Test'); "
                "assert 'G-FAIL-05' in rules.load()"
            )
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, tmp],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_cli_uses_cwd_git_toplevel(self):
        with tempfile.TemporaryDirectory() as tmp:
            temp = Path(tmp)
            source = temp / "source"
            worktree = temp / "worktree"
            decoy = temp / "decoy"
            source.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main", str(source)], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(source), "config", "user.email", "test@example.com"], check=True)
            (source / "README.md").write_text("x\n")
            subprocess.run(["git", "-C", str(source), "add", "README.md"], check=True)
            subprocess.run(["git", "-C", str(source), "commit", "-qm", "init"], check=True)
            subprocess.run(
                ["git", "-C", str(source), "worktree", "add", "-q", "-b", "worktree-test", str(worktree)],
                check=True,
            )
            nested = worktree / "nested" / "working"
            nested.mkdir(parents=True)
            decoy.mkdir()
            subprocess.run(["git", "init", "-q", str(decoy)], check=True)
            code = (
                "import sys; sys.path.insert(0, sys.argv[1]); "
                "from sdlc_engine.machine import project_root; print(project_root())"
            )
            env = dict(__import__("os").environ, CLAUDE_PROJECT_DIR=str(decoy))
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, str(ROOT / "lib")],
                cwd=nested,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), worktree)

            non_git = temp / "not-a-repository"
            non_git.mkdir()
            result = subprocess.run(
                [sys.executable, "-I", "-c", code, str(ROOT / "lib")],
                cwd=non_git,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(Path(result.stdout.strip()), non_git)

    def test_claude_hook_keeps_session_project(self):
        from unittest.mock import patch

        from sdlc_engine import cli, cli_hooks

        event_root = Path("/event-repository")
        with patch.dict("os.environ", {"CLAUDE_PROJECT_DIR": "/session-repository"}), patch.object(
            cli, "project_root", return_value=event_root
        ) as project_root, patch.object(cli, "initialized", return_value=False), patch.object(cli, "out") as output:
            self.assertEqual(cli_hooks.hook_session_start({"cwd": "/event-repository/nested"}), 0)
        project_root.assert_called_once_with("/event-repository/nested")
        self.assertIn("not initialized", output.call_args.args[0])


class CanonicalPackaged(unittest.TestCase):
    """0037 S2 (R-1): lib/sdlc_engine/resources/canonical/ is a byte copy of canonical/, nothing more."""

    def test_canonical_packaged_parity(self):
        src, pkg = ROOT / "canonical", ROOT / "lib" / "sdlc_engine" / "resources" / "canonical"
        def files(base):
            return {p.relative_to(base).as_posix(): p.read_bytes() for p in base.rglob("*") if p.is_file()}

        self.assertTrue(pkg.is_dir(), "run `make canonical`")
        self.assertEqual(files(pkg), files(src))
        self.assertEqual([p for p in pkg.rglob("*") if p.is_symlink()], [])


class PackageBuild(unittest.TestCase):
    def test_neutral_guidance(self):
        artifacts, _ = self._build_twice()
        for number, artifact in enumerate([None, *artifacts]):
            root = self._work / f"guidance-{number}"
            repo = root / "consumer"
            repo.mkdir(parents=True)
            env = dict(os.environ)
            for key in ("PYTHONPATH", "AIOPS_INTENT", "CLAUDECODE", "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT"):
                env.pop(key, None)
            resources = ROOT / "lib/sdlc_engine/resources"
            executable = ROOT / "bin/sdlc"
            if artifact:
                venv.EnvBuilder(with_pip=True).create(root / "venv")
                executable = root / "venv" / ("Scripts/sdlc.exe" if os.name == "nt" else "bin/sdlc")
                python = executable.with_name("python.exe" if os.name == "nt" else "python")
                subprocess.run([python, "-m", "pip", "install", "--no-deps", artifact], cwd=repo, env=env, check=True)
                resources = next((root / "venv").glob("**/site-packages/sdlc_engine/resources"))

            def run(*args):
                result = subprocess.run([executable, *args], cwd=repo, env=env, text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("/zouj-ai-sdlc:", result.stdout + result.stderr)
                self.assertNotRegex(result.stdout + result.stderr, r"\bsdlc (implement|review|pr)\b")
                return result.stdout

            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
            run("init", "--with", "all")
            guidance = {
                "docs/adr/0001-record-architecture-decisions.md": ("Write an architecture decision record", "NNNN-title.md"),
                "docs/postmortems/README.md": ("Write a blameless postmortem", "YYYY-MM-DD-short-title.md"),
                "docs/retros/README.md": ("Write a sprint retrospective", "YYYY-MM-DD.md"),
                "REVIEW.md": ("Run `sdlc draft <id> review`", "Record recurring findings in the project lessons."),
                ".aiops/README.md": ("sdlc setup --profile solo", "sdlc setup --profile team"),
            }
            for rel, phrases in guidance.items():
                source = Path("templates/scaffold") / rel
                self.assertEqual((resources / source).read_bytes(), (ROOT / source).read_bytes())
                for path in (ROOT / source, repo / rel):
                    with self.subTest(artifact=artifact, path=path):
                        content = path.read_text()
                        self.assertNotIn("/zouj-ai-sdlc:", content)
                        for phrase in phrases:
                            self.assertIn(phrase, content)
            review = "templates/artifacts/review.md"
            self.assertEqual((resources / review).read_bytes(), (ROOT / review).read_bytes())
            self.assertEqual((resources / "defaults/rules.md").read_bytes(), (ROOT / "defaults/rules.md").read_bytes())
            for rule in ("G-MERGE-02", "G-MERGE-03", "G-DEPLOY-01", "G-DEPLOY-02"):
                with self.subTest(artifact=artifact, rule=rule):
                    explanation = run("why", rule)
                    self.assertIn("human", explanation)
                    if "DEPLOY" in rule:
                        self.assertIn("Prepare the deployment handoff note", explanation)
                        self.assertIn("named approver", explanation)
            self.assertIn("setup --profile solo", run("status"))
            self.assertEqual(json.loads(run("status", "--json")), [])
            env["CLAUDECODE"] = "1"
            for profile in ("solo", "team"):
                recipe = run("setup", "--profile", profile, "--yes")
                self.assertIn(f"setup --profile {profile}", recipe)
                self.assertIn("sdlc new <slug>", recipe)
            del env["CLAUDECODE"]
            run("new", "sample")
            folder = repo / ".aiops/0001-sample"
            for kind, body in (("intent", "Intent"), ("spec", "Spec"), ("plan", "## Steps\n- [x] Done")):
                digest = hashlib.sha256(body.replace("[x]", "[ ]").encode()).hexdigest()
                (folder / f"{kind}.md").write_text(
                    f"---\nid: 0001\nstatus: Approved\napproved-sha256: {digest}\n---\n{body}\n"
                )
            for profile in ("solo", "team"):
                (repo / ".aiops/config.json").write_text(json.dumps({"profile": profile}))
                hint = json.loads(run("status", "--json"))["next"]
                self.assertIn("sdlc draft 0001 review", hint)
                self.assertEqual(run("next").strip(), hint)
                self.assertIn(hint, run("status"))
            self.assertIn("record the verdict", run("draft", "0001", "review"))
            self.assertNotIn("/zouj-ai-sdlc:", (folder / "review.md").read_text())
            self.assertIn("sdlc status 0001", run("draft", "0001", "review"))

    _tmp = None
    _artifacts = None

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._work = Path(cls._tmp.name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def _copy_source(cls, destination):
        if destination.exists():
            shutil.rmtree(destination)
        destination.mkdir()
        for name in ("pyproject.toml", "MANIFEST.in", "README.md", "LICENSE"):
            source = ROOT / name
            if source.is_file():
                shutil.copy2(source, destination / name)
        # 0042 S1: the working tree's bytecode (make check, test runs) never reaches the clean builds
        shutil.copytree(ROOT / "lib", destination / "lib", ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"))
        (destination / "scripts").mkdir()
        shutil.copy2(ROOT / "scripts" / "build-package.py", destination / "scripts" / "build-package.py")

    @classmethod
    def _build_twice(cls):
        if cls._artifacts is not None:
            return cls._artifacts
        outputs = []
        hashes = []
        for number in (1, 2):
            source = cls._work / f"source-{number}"
            output = cls._work / f"dist-{number}"
            cls._copy_source(source)
            for path in sorted(source.rglob("*"), reverse=True) + [source]:
                os.utime(path, (1700000000, 1700000000))
            if output.exists():
                shutil.rmtree(output)
            output.mkdir()
            env = dict(os.environ, SOURCE_DATE_EPOCH="1700000000", PYTHONHASHSEED="0", TZ="UTC")
            result = subprocess.run(
                [sys.executable, str(source / "scripts" / "build-package.py"), "--sdist", "--wheel", "--outdir", str(output), str(source)],
                env=env,
                capture_output=True,
                text=True,
            )
            if result.returncode:
                raise AssertionError(f"isolated package build failed:\n{result.stdout}\n{result.stderr}")
            artifacts = sorted(output.iterdir())
            outputs.append(artifacts)
            hashes.append({p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in artifacts})
        cls._artifacts = (outputs[0], hashes)
        return cls._artifacts

    def test_pep621_metadata_and_console_entry_point(self):
        text = (ROOT / "pyproject.toml").read_text()
        self.assertRegex(text, r'(?m)^requires-python\s*=\s*">=3\.9"\s*$')
        self.assertRegex(text, r"(?m)^dependencies\s*=\s*\[\]\s*$")
        self.assertRegex(text, r'(?m)^sdlc\s*=\s*"sdlc_engine\.cli:main"\s*$')
        self.assertIn("[build-system]", text)
        self.assertIn("[tool.setuptools.package-data]", text)

    def test_sdist_and_wheel_repeat_build_hashes(self):
        artifacts, hashes = self._build_twice()
        self.assertEqual(hashes[0], hashes[1])
        self.assertEqual({".whl", ".tar.gz"}, {".tar.gz" if path.name.endswith(".tar.gz") else path.suffix for path in artifacts})
        required = {
            "sdlc_engine/resources/schemas/spec.json",
            "sdlc_engine/resources/templates/artifacts/spec.md",
            "sdlc_engine/resources/defaults/secret-paths",
            "sdlc_engine/resources/.claude-plugin/plugin.json",
            "sdlc_engine/resources/templates/bindings/agents.md",
            "sdlc_engine/resources/templates/bindings/gemini.md",
            "sdlc_engine/resources/defaults/harness-profiles.json",
            # 0051 S5 (open question 1): a source for every root plugin file, and the agent schema
            "sdlc_engine/resources/bin/sdlc-worktree",
            "sdlc_engine/resources/schemas/agent.json",
            "sdlc_engine/resources/skills/configure/SKILL.md",
            "sdlc_engine/resources/skills/setup/SKILL.md",
        }
        import tarfile
        import zipfile

        for artifact in artifacts:
            if artifact.name.endswith(".whl"):
                with zipfile.ZipFile(artifact) as archive:
                    names = set(archive.namelist())
                expected = required
            else:
                with tarfile.open(artifact, "r:gz") as archive:
                    names = {"/".join(Path(member.name).parts[1:]) for member in archive.getmembers()}
                expected = {"lib/" + name for name in required}
            self.assertTrue(expected.issubset(names), f"{artifact.name} misses {expected - names}")

    _planted = None
    PLANTED = (
        "lib/sdlc_engine/resources/templates/scaffold/scripts/__pycache__/x.cpython-312.pyc",
        "lib/sdlc_engine/resources/defaults/stray.pyc",
    )

    @classmethod
    def _build_planted(cls):
        """0042 S2: one build of a source copy with bytecode planted under resources/, as `make check` leaves it."""
        if cls._planted is not None:
            return cls._planted
        source, output = cls._work / "source-planted", cls._work / "dist-planted"
        cls._copy_source(source)
        for rel in cls.PLANTED:
            (source / rel).parent.mkdir(parents=True, exist_ok=True)
            (source / rel).write_bytes(b"\xcb\r\r\n\x00\x00\x00\x00bytecode")
        for path in sorted(source.rglob("*"), reverse=True) + [source]:
            os.utime(path, (1700000000, 1700000000))
        if output.exists():
            shutil.rmtree(output)
        output.mkdir()
        env = dict(os.environ, SOURCE_DATE_EPOCH="1700000000", PYTHONHASHSEED="0", TZ="UTC")
        result = subprocess.run(
            [sys.executable, str(source / "scripts" / "build-package.py"), "--sdist", "--wheel", "--outdir", str(output), str(source)],
            env=env,
            capture_output=True,
            text=True,
        )
        if result.returncode:
            raise AssertionError(f"isolated package build failed:\n{result.stdout}\n{result.stderr}")
        cls._planted = sorted(output.iterdir())
        return cls._planted

    @staticmethod
    def _bytecode(names):
        return sorted(n for n in names if n.endswith((".pyc", ".pyo", ".pyd")) or "__pycache__" in n.split("/"))

    def test_wheel_has_no_bytecode(self):
        """0042 S2 (AC-1): the wheel built from a tree with planted bytecode carries none of it."""
        wheel = next(a for a in self._build_planted() if a.name.endswith(".whl"))
        self.assertEqual(self._bytecode(self._members(wheel)), [])

    def test_sdist_has_no_bytecode(self):
        """0042 S3 (AC-1): the sdist built from a tree with planted bytecode carries none of it, in its members or in
        the egg-info SOURCES.txt that lists them."""
        import tarfile

        sdist = next(a for a in self._build_planted() if a.name.endswith(".tar.gz"))
        members = self._members(sdist)
        self.assertEqual(self._bytecode(members), [])
        sources = next(m for m in members if m.endswith(".egg-info/SOURCES.txt"))
        with tarfile.open(sdist, "r:gz") as archive:
            top = archive.getmembers()[0].name.split("/")[0]
            listed = archive.extractfile(f"{top}/{sources}").read().decode().splitlines()
        self.assertEqual(self._bytecode(listed), [])

    def test_planted_build_equals_clean_build(self):
        """0042 S3 (AC-2): planted bytecode changes neither archive: each is byte-identical to the clean build's."""
        _artifacts, hashes = self._build_twice()
        planted = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in self._build_planted()}
        self.assertEqual(planted, hashes[0])

    @staticmethod
    def _members(artifact):
        """The archive's file paths: the wheel's as written, the sdist's without its top `name-version/` folder."""
        import tarfile
        import zipfile

        if artifact.name.endswith(".whl"):
            with zipfile.ZipFile(artifact) as archive:
                return {name for name in archive.namelist() if not name.endswith("/")}
        with tarfile.open(artifact, "r:gz") as archive:
            return {"/".join(Path(m.name).parts[1:]) for m in archive.getmembers() if not m.isdir()}

    def test_archives_ship_every_tracked_file(self):
        """0042 S1 (AC-3): every tracked file under lib/sdlc_engine/ ships in both archives, so no exclusion pattern
        drops a real file."""
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "lib/sdlc_engine"], capture_output=True)
        self.assertEqual(listed.returncode, 0, listed.stderr)  # the suite runs in a checkout (no host skip: test_core)
        tracked = {p for p in listed.stdout.decode().split("\0") if p}
        self.assertGreater(len(tracked), 100)
        artifacts, _hashes = self._build_twice()
        for artifact in artifacts:
            members = self._members(artifact)
            wheel = artifact.name.endswith(".whl")
            expected = {p[len("lib/"):] if wheel else p for p in tracked}
            with self.subTest(artifact.name):
                self.assertEqual(sorted(expected - members), [])

    def test_clean_installs_run_without_checkout(self):
        artifacts, _hashes = self._build_twice()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "consumer"
            repo.mkdir()
            (repo / ".aiops").mkdir()
            for number, artifact in enumerate(artifacts):
                environment = root / f"venv-{number}"
                venv.EnvBuilder(with_pip=True).create(environment)
                executable = environment / ("Scripts/sdlc.exe" if os.name == "nt" else "bin/sdlc")
                pip = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
                command = [str(pip), "-m", "pip", "install", "--no-deps"]
                command.append(str(artifact))
                installed = subprocess.run(command, cwd=repo, capture_output=True, text=True)
                self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
                for args, expected in ((["--help"], "usage: sdlc"), (["status"], "No intents yet")):
                    result = subprocess.run([str(executable), *args], cwd=repo, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(expected, result.stdout)

    def test_installed_console_script_prints_the_version(self):
        """0043 S1 (AC-3): the wheel's `sdlc` console script, installed into a clean environment, prints the same
        version line as the clone's bin/sdlc."""
        clone = subprocess.run([sys.executable, str(ROOT / "bin" / "sdlc"), "--version"], capture_output=True, text=True)
        self.assertEqual(clone.returncode, 0, clone.stdout + clone.stderr)
        self.assertRegex(clone.stdout, r"\Azouj-ai-sdlc \d+\.\d+\.\d+\S*\n\Z")
        with tempfile.TemporaryDirectory() as tmp:
            python = self._installed_wheel(Path(tmp))  # the venv's python; the console script sits beside it
            executable = python.parent / ("sdlc.exe" if os.name == "nt" else "sdlc")
            for flag in ("--version", "-V"):
                with self.subTest(flag=flag):
                    result = subprocess.run([str(executable), flag], cwd=tmp, capture_output=True, text=True)
                    self.assertEqual((result.returncode, result.stdout, result.stderr), (0, clone.stdout, ""))

    def _installed_wheel(self, root):
        artifacts, _hashes = self._build_twice()
        wheel = next(path for path in artifacts if path.suffix == ".whl")
        environment = root / "hook-venv"
        venv.EnvBuilder(with_pip=True).create(environment)
        python = environment / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        installed = subprocess.run(
            [str(python), "-m", "pip", "install", "--no-deps", str(wheel)],
            cwd=root,
            capture_output=True,
            text=True,
        )
        self.assertEqual(installed.returncode, 0, installed.stdout + installed.stderr)
        return python

    def test_installed_reads_canonical(self):
        """0037 R-2: an installed wheel, with no checkout, loads the 25 skills and 12 agents from its package."""
        with tempfile.TemporaryDirectory() as tmp:
            python = self._installed_wheel(Path(tmp))
            code = ("from sdlc_engine import canonical; b=canonical.packaged(); "
                    "assert 'resources' in str(b), b; "
                    "assert len(canonical.load_skills(base=b))==25; a=canonical.load_agents(base=b); "
                    "assert len(a)==12; assert all(isinstance(x.contract['capabilities'], list) for x in a); "
                    "assert canonical.load_mapping(base=b)['harness']=='claude-code'")
            result = subprocess.run([str(python), "-I", "-c", code], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_installed_hook_import_does_not_load_typing(self):
        with tempfile.TemporaryDirectory() as tmp:
            python = self._installed_wheel(Path(tmp))
            result = subprocess.run(
                [str(python), "-I", "-c", "import sys; from sdlc_engine.adapters import claude_code, opencode; assert 'typing' not in sys.modules"],
                cwd=tmp,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_installed_adapter_retains_capability_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            python = self._installed_wheel(Path(tmp))
            code = (
                "from sdlc_engine.adapters import blocking_capable; "
                "assert blocking_capable({'read': 'blocking'}, 'read'); "
                "assert not blocking_capable({}, 'read'); "
                "assert not blocking_capable({'read': 'unknown'}, 'read'); "
                "assert not blocking_capable({'read': 'passive'}, 'read'); "
                "assert not blocking_capable({'bash': 'blocking'}, 'read')"
            )
            result = subprocess.run([str(python), "-I", "-c", code], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_installed_binding_resources_and_profiles_without_checkout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = self._installed_wheel(root)
            repo = root / "consumer"
            repo.mkdir()
            code = (
                "import json; from sdlc_engine import asset_resources; "
                "profiles=json.loads(asset_resources.read_text('defaults/harness-profiles.json')); "
                "assert profiles['codex']['capability']=='passive'; "
                "assert 'advisory' in profiles['codex']['guidance']; "
                "from sdlc_engine import cli; assert cli.main(['bind','codex'])==0"
            )
            result = subprocess.run([str(python), "-I", "-c", code], cwd=repo, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("### Harness: codex", (repo / "AGENTS.md").read_text())
            self.assertFalse((repo.parent / "lib").exists())

    def test_installed_binding_ignores_claude_plugin_root(self):
        """0051 S2 (AC-4): the installed engine reads its own package's assets, whatever CLAUDE_PLUGIN_ROOT names."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            python = self._installed_wheel(root)
            plugin = root / "plugin-root"
            (plugin / "schemas").mkdir(parents=True)
            (plugin / "defaults").mkdir()
            (plugin / "templates" / "bindings").mkdir(parents=True)
            for schema in (ROOT / "lib" / "sdlc_engine" / "resources" / "schemas").glob("*.json"):
                shutil.copy2(schema, plugin / "schemas" / schema.name)
            (plugin / "defaults" / "harness-profiles.json").write_text(
                '{"codex":{"capability":"passive","target":"AGENTS.md",'
                '"template":"templates/bindings/agents.md","guidance":"Plugin override: advisory only."}}\n'
            )
            (plugin / "templates" / "bindings" / "agents.md").write_text("{{HARNESS_GUIDANCE}}\n")
            repo = root / "consumer"
            repo.mkdir()
            code = "from sdlc_engine import cli; assert cli.main(['bind','codex'])==0"
            env = dict(os.environ, CLAUDE_PLUGIN_ROOT=str(plugin))
            result = subprocess.run([str(python), "-I", "-c", code], cwd=repo, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            guidance = (repo / "AGENTS.md").read_text()
            self.assertNotIn("Plugin override: advisory only.", guidance)
            packaged = json.loads((ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "harness-profiles.json")
                                  .read_text())["codex"]["guidance"]
            self.assertIn(packaged, guidance)


if __name__ == "__main__":
    unittest.main()
