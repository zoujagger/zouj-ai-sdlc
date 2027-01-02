"""0044: the release tooling (scripts/release.py) and the shape of .github/workflows/release.yml."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "release.py"


def run(*args, root=None):
    command = [sys.executable, "-I", str(SCRIPT)]
    if root is not None:
        command += ["--root", str(root)]
    command += args
    return subprocess.run(command, capture_output=True, text=True, timeout=60)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def write_versions(self, pyproject="1.2.3", plugin="1.2.3", packaged="1.2.3", constant="1.2.3"):
        (self.root / "pyproject.toml").write_text(
            '[build-system]\nrequires = ["setuptools"]\n\n[project]\nname = "zouj-ai-sdlc"\n'
            f'version = "{pyproject}"\n\n[tool.other]\nversion = "0.0.0"\n'
        )
        for rel, version in ((".claude-plugin/plugin.json", plugin),
                             ("lib/sdlc_engine/resources/.claude-plugin/plugin.json", packaged)):
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"name": "zouj-ai-sdlc", "version": version}))
        (self.root / "lib/sdlc_engine/_version.py").write_text(f'"""Generated."""\n\nVERSION = "{constant}"\n')


class CheckVersion(Fixture):
    """0044 S1 (AC-1, AC-2): a plain vX.Y.Z tag equal to all three versions passes; anything else fails with its cause."""

    def test_matching_tag_passes(self):
        self.write_versions()
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(done.stdout + done.stderr, "")

    def test_non_semver_tags_fail(self):
        self.write_versions()
        for tag in ("v1.2", "1.2.3", "v1.2.3-rc1", "v01.2.3", "v1.2.3.4", "v1.02.3", "vv1.2.3", "v1.2.3 "):
            with self.subTest(tag=tag):
                done = run("check-version", tag, root=self.root)
                self.assertEqual(done.returncode, 1)
                self.assertIn("is not vX.Y.Z", done.stdout + done.stderr)

    def test_each_mismatch_is_named(self):
        cases = {
            "pyproject.toml": {"pyproject": "1.2.4"},
            ".claude-plugin/plugin.json": {"plugin": "1.2.4"},
            "lib/sdlc_engine/resources/.claude-plugin/plugin.json": {"packaged": "1.2.4"},
            "lib/sdlc_engine/_version.py": {"constant": "1.2.4"},
        }
        for name, versions in cases.items():
            with self.subTest(name=name):
                self.write_versions(**versions)
                done = run("check-version", "v1.2.3", root=self.root)
                out = done.stdout + done.stderr
                self.assertEqual(done.returncode, 1)
                self.assertIn(f"{name} says 1.2.4, tag says 1.2.3", out)
                self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_unreadable_file_fails_closed(self):
        self.write_versions()
        (self.root / "pyproject.toml").unlink()
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("pyproject.toml", done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)

        self.write_versions()
        (self.root / ".claude-plugin/plugin.json").write_text("{not json")
        done = run("check-version", "v1.2.3", root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn(".claude-plugin/plugin.json", done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_unreadable_constant_fails_closed(self):
        """0059 S1 (R-1): a release whose hooks would compare no version, or another one, stops here."""
        path = self.root / "lib/sdlc_engine/_version.py"
        for text in (None, "", "VERSION = 1\n", 'VERSION = "1.2.3" + x\n'):
            with self.subTest(text=text):
                self.write_versions()
                if text is None:
                    path.unlink()
                else:
                    path.write_text(text)
                done = run("check-version", "v1.2.3", root=self.root)
                self.assertEqual(done.returncode, 1)
                self.assertIn("lib/sdlc_engine/_version.py", done.stdout + done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_python39_fallback_reads_the_project_table(self):
        """Without tomllib (Python 3.9/3.10) the [project] table's version is read, not another table's."""
        import importlib.util
        from unittest import mock

        spec = importlib.util.spec_from_file_location("release_script", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.write_versions(pyproject="4.5.6")
        with mock.patch.dict(sys.modules, {"tomllib": None}):
            self.assertEqual(module.pyproject_version(self.root), "4.5.6")
            # review 0044: a trailing comment and single quotes are valid TOML
            for line in ('version = "4.5.7"  # bumped', "version = '4.5.7'", "version='4.5.7' # x"):
                (self.root / "pyproject.toml").write_text(f'[project]\nname = "x"\n{line}\n')
                self.assertEqual(module.pyproject_version(self.root), "4.5.7", line)
            (self.root / "pyproject.toml").write_text('[tool.x]\nversion = "1.0.0"\n')
            with self.assertRaises(module.ReleaseError):
                module.pyproject_version(self.root)

    def test_real_repo_matches_its_own_version(self):
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        done = run("check-version", f"v{version}")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)


CHANGELOG = """# Changelog

Intro text.

## [Unreleased]

## [1.2.3] - 2026-12-22

The 1.2.3 summary.

### Added
- **A feature** with `code` and a [link](https://example.com/x).

## [1.2.2] - 2026-12-01

### Fixed
- An older fix.

[Unreleased]: https://github.com/o/r/compare/v1.2.3...HEAD
[1.2.3]: https://github.com/o/r/compare/v1.2.2...v1.2.3
[1.2.2]: https://github.com/o/r/releases/tag/v1.2.2
"""


class Notes(Fixture):
    """0044 S2 (AC-3): the CHANGELOG section for a version becomes the GitHub Release notes; missing → exit 3."""

    def notes(self, version):
        out = self.root / "notes.md"
        return run("notes", version, "--out", str(out), root=self.root), out

    def test_section_body_is_written(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        done, out = self.notes("1.2.3")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(
            out.read_text(),
            "The 1.2.3 summary.\n\n### Added\n- **A feature** with `code` and a [link](https://example.com/x).\n",
        )

    def test_last_section_stops_before_links(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        done, out = self.notes("1.2.2")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(out.read_text(), "### Fixed\n- An older fix.\n")

    def test_missing_or_empty_section_exits_3(self):
        (self.root / "CHANGELOG.md").write_text(CHANGELOG + "\n## [0.0.1] - 2026-01-01\n\n")
        for version in ("9.9.9", "0.0.1", "1.2"):
            with self.subTest(version=version):
                done, out = self.notes(version)
                self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
                self.assertFalse(out.exists())
        # Unreleased is a heading with an empty body too
        done, out = self.notes("Unreleased")
        self.assertEqual(done.returncode, 3)

    def test_unwritable_out_is_one_line(self):
        """review 0044: an --out that can't be written is one release: line and exit 1, no traceback."""
        (self.root / "CHANGELOG.md").write_text(CHANGELOG)
        done = run("notes", "1.2.3", "--out", str(self.root / "missing-dir" / "notes.md"), root=self.root)
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(len(done.stderr.strip().splitlines()), 1, done.stderr)
        self.assertTrue(done.stderr.startswith("release: "), done.stderr)

    def test_unreadable_changelog_exits_1(self):
        done, out = self.notes("1.2.3")
        self.assertEqual(done.returncode, 1)
        self.assertIn("CHANGELOG.md", done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertFalse(out.exists())

    def test_real_changelog_has_the_current_release(self):
        version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]
        out = self.root / "real.md"
        done = run("notes", version, "--out", str(out))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        text = out.read_text()
        self.assertTrue(text.strip())
        self.assertNotIn("\n## [", text)
        self.assertNotIn("https://github.com/zoujagger/zouj-ai-sdlc/compare/", text)


class Pins(unittest.TestCase):
    """0044 S3 (AC-4): no tracked file outside the historical records pins the yanked build 1.5.1."""

    def test_no_tracked_file_pins_the_yanked_build(self):
        listed = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], capture_output=True, check=True)
        yanked = "build==" + "1.5.1"  # split so this file doesn't match itself
        offenders = []
        for rel in filter(None, listed.stdout.decode().split("\0")):
            if rel.startswith(".aiops/") or rel == "CHANGELOG.md":
                continue
            path = ROOT / rel
            if not path.is_file() or path.is_symlink():
                continue
            try:
                if yanked in path.read_text(encoding="utf-8"):
                    offenders.append(rel)
            except (UnicodeDecodeError, OSError):
                continue
        self.assertEqual(offenders, [])


WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"


def workflow_parts():
    """(top-level text before `jobs:`, {job name: job text}); read as text, no YAML dependency."""
    import re

    text = WORKFLOW.read_text()
    top, _, jobs_text = text.partition("\njobs:\n")
    jobs, name = {}, None
    for line in jobs_text.splitlines(keepends=True):
        header = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if header:
            name = header.group(1)
            jobs[name] = ""
        elif name is not None:
            jobs[name] += line
    return top, jobs


def step_script(job, step):
    """The dedented `run: |` block of the step called `step` in `job`."""
    import textwrap

    lines = workflow_parts()[1][job].splitlines(keepends=True)
    names = [i for i, line in enumerate(lines) if line.strip() == f"- name: {step}"]
    if len(names) != 1:
        raise AssertionError(f"release.yml: job {job} has {len(names)} steps named {step!r}, expected one")
    indent = len(lines[names[0]]) - len(lines[names[0]].lstrip())
    script = None
    for line in lines[names[0] + 1:]:
        depth = len(line) - len(line.lstrip())
        if line.strip() and depth <= indent:
            break
        if script is not None:
            if line.strip() and depth <= indent + 2:
                break
            script.append(line)
        elif line.strip() == "run: |":
            script = []
    if not script:
        raise AssertionError(f"release.yml: step {step!r} has no `run: |` block")
    return textwrap.dedent("".join(script))


class Workflow(unittest.TestCase):
    """0044 S4 (AC-1, AC-2, AC-3): release.yml's trigger, privileges and job order."""

    def setUp(self):
        self.text = WORKFLOW.read_text()
        self.top, self.jobs = workflow_parts()

    def test_trigger_is_v_tags_only(self):
        import re

        self.assertRegex(self.top, r'(?m)^on:\n  push:\n    tags: \["v\*"\]\n')
        for other in ("pull_request", "workflow_dispatch", "branches", "schedule", "workflow_run", "release:"):
            self.assertNotIn(other, self.top, other)
        self.assertIsNone(re.search(r"(?m)^\s*on:", self.text.split("\njobs:\n", 1)[1]))

    def test_permissions_are_least_privilege(self):
        # 0046 S1 (AC-1): the whole block, whatever blank or comment lines sit in it, not only its first entry
        self.assertEqual(self.text.count("\npermissions:"), 1)
        lines = self.top.splitlines()
        self.assertIn("permissions:", lines)
        block = []
        for line in lines[lines.index("permissions:") + 1:]:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if not line[0].isspace():
                break
            block.append(line.strip())
        self.assertEqual(block, ["contents: read"])
        self.assertEqual(sorted(self.jobs), ["github-release", "publish", "verify"])
        for name, body in self.jobs.items():
            with self.subTest(job=name):
                self.assertEqual("id-token: write" in body, name == "publish")
                self.assertEqual("contents: write" in body, name == "github-release")
        self.assertEqual(self.text.count("id-token: write"), 1)
        self.assertEqual(self.text.count("contents: write"), 1)

    def test_no_secret_or_token(self):
        for word in ("secrets.", "password:", "PYPI_API_TOKEN", "repository-url", "user:", "api-token"):
            self.assertNotIn(word, self.text, word)

    def test_publish_job_shape(self):
        import re

        publish = self.jobs["publish"]
        self.assertRegex(publish, r"(?m)^    needs: verify\s*$")
        self.assertRegex(publish, r"(?m)^    environment:\n      name: pypi\n")
        self.assertRegex(publish, r"(?m)^\s+(- )?uses: pypa/gh-action-pypi-publish@[0-9a-f]{40}\s+# v\d+\.\d+\.\d+\s*$")
        self.assertRegex(publish, r"actions/download-artifact@")
        self.assertNotIn("actions/checkout", publish)
        self.assertIsNone(re.search(r"(?m)^\s+(- )?run:", publish), "no repository code runs beside the OIDC token")

    def test_download_artifact_is_pinned(self):
        """0045 S1 (AC-2): it runs beside the OIDC and the write token, so every use names one full commit sha."""
        pins = {}
        for name, body in self.jobs.items():
            for line in body.splitlines():
                if "actions/download-artifact@" in line:
                    with self.subTest(job=name, line=line.strip()):
                        self.assertRegex(line, r"uses: actions/download-artifact@[0-9a-f]{40}\s+# v\d+\.\d+\.\d+\s*$")
                    pins.setdefault(name, set()).add(line.split("uses: ", 1)[1].strip())
        self.assertEqual(sorted(pins), ["github-release", "publish"])
        self.assertEqual(len(set().union(*pins.values())), 1, pins)

    def test_verify_job_checks_before_building(self):
        verify = self.jobs["verify"]
        order = ["fetch-depth: 0", "scripts/release.py check-version", "merge-base --is-ancestor", "make check",
                 "scripts/build-package.py --sdist --wheel --outdir dist", "name: dist\n"]
        positions = [verify.find(piece) for piece in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("origin/main", verify)
        self.assertNotIn("needs:", verify)
        # review 0044 (R-3): a failed make check or build names its cause in an ::error:: line
        self.assertRegex(verify, r"make check \|\| \{[^}]*::error::make check failed")
        self.assertRegex(verify, r"build-package\.py[^\n]*\|\| \{[^}]*::error::the build failed")

    def test_a_failure_always_stops_the_release(self):
        """review 0045 (AC-4): nothing lets publish run after a failed step or job."""
        for word in ("continue-on-error", "always()", "failure()", "cancelled()"):
            self.assertNotIn(word, self.text, word)
        self.assertNotIn("if:", self.jobs["publish"])

    def test_checkouts_do_not_persist_credentials(self):
        """review 0044: no job keeps the job token in .git/config while repository code runs. 0045: verify is the
        only job with a checkout."""
        self.assertRegex(self.jobs["verify"], r"uses: actions/checkout@v4\n\s+with:\n(\s+[a-z-]+: [^\n]+\n)*?\s+persist-credentials: false\n")
        self.assertEqual(self.text.count("actions/checkout@"), 1)

    def test_no_repository_code_beside_a_write_or_oidc_token(self):
        """0045 S2 (AC-1): a job with a write permission checks nothing out and runs nothing from the repository."""
        import re

        # review 0045: a quoted "write" is the same permission, and verify only ever inherits contents: read
        privileged = [name for name, body in self.jobs.items() if re.search(r""":\s*["']?write""", body)]
        self.assertNotIn("permissions", self.jobs["verify"])
        self.assertEqual(sorted(privileged), ["github-release", "publish"])
        for name in privileged:
            for word in ("actions/checkout", "scripts/", "python", "make "):
                with self.subTest(job=name, word=word):
                    self.assertNotIn(word, self.jobs[name])

    def test_notes_are_extracted_in_verify(self):
        """0045 S2 (AC-1): the notes come from the read-only job, apart from the dist artifact PyPI gets."""
        verify = self.jobs["verify"]
        order = ["merge-base --is-ancestor", "scripts/release.py notes", "name: release-notes", "make check ||",
                 "name: dist"]
        positions = [verify.find(piece) for piece in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("notes: ${{ steps.notes.outputs.notes }}", verify)
        self.assertRegex(verify, r"uses: actions/upload-artifact@v4\n\s+if: steps\.notes\.outputs\.notes == 'changelog'\n"
                                 r"\s+with:\n\s+name: release-notes\n\s+path: \$\{\{ runner\.temp \}\}/notes\.md\n"
                                 r"\s+if-no-files-found: error\n")
        for word in ("GH_TOKEN", "github.token"):
            self.assertNotIn(word, verify, word)
        publish = self.jobs["publish"]
        self.assertEqual(publish.count("actions/download-artifact@"), 1)
        self.assertIn("name: dist\n", publish)
        self.assertNotIn("release-notes", publish)

    def test_concurrency_serialises_runs_of_one_tag(self):
        """R-1: runs of the same tag queue, none is cancelled mid-publish."""
        self.assertRegex(self.top, r"(?m)^concurrency:\n  group: release-\$\{\{ github\.ref \}\}\n  cancel-in-progress: false\n")

    def test_github_release_job(self):
        release = self.jobs["github-release"]
        self.assertRegex(release, r"(?m)^    needs: \[verify, publish\]\s*$")
        # 0045: gh has no checkout to read the repository from; the notes output is read through env, not interpolated
        for piece in ("GH_TOKEN: ${{ github.token }}", "GH_REPO: ${{ github.repository }}",
                      "NOTES: ${{ needs.verify.outputs.notes }}"):
            self.assertIn(piece, release, piece)
        self.assertNotIn("${{", step_script("github-release", "Create the GitHub Release (re-run safe)"))
        self.assertRegex(release, r"uses: actions/download-artifact@[^\n]+\n\s+if: needs\.verify\.outputs\.notes == 'changelog'\n"
                                  r"\s+with:\n\s+name: release-notes\n\s+path: notes/\n")
        for piece in ("actions/download-artifact@", "gh release create", "--verify-tag", "--notes-file",
                      "--generate-notes", "gh release view", "gh release upload", "--clobber"):
            self.assertIn(piece, release, piece)

    def test_tool_pins_match_ci(self):
        import re

        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
        for tool in ("ruff", "build"):
            with self.subTest(tool=tool):
                ci_pin = re.findall(rf"\b{tool}==[0-9.]+", ci)
                self.assertEqual(len(set(ci_pin)), 1, ci_pin)  # 0047: install-smoke pins build too, at the same version
                self.assertEqual(re.findall(rf"\b{tool}==[0-9.]+", self.text), ci_pin[:1])
        self.assertIn('python-version: "3.12"', self.jobs["verify"])
        # review 0044: make check runs the OpenCode plugin test under node; same Node as ci.yml
        ci_node = re.findall(r'node-version: "([0-9.]+)"', ci)
        self.assertEqual(len(ci_node), 1)
        self.assertIn("actions/setup-node@v6", self.jobs["verify"])
        self.assertEqual(re.findall(r'node-version: "([0-9.]+)"', self.jobs["verify"]), ci_node)

    def test_release_script_is_linted(self):
        """review 0044: make lint runs ruff on scripts/release.py."""
        makefile = (ROOT / "Makefile").read_text()
        lint = next(line for line in makefile.splitlines() if "ruff check" in line)
        self.assertIn("scripts/release.py", lint)


class WorkflowScripts(Fixture):
    """0045 S2 (AC-3, AC-4), 0046 S2: the steps' own shell, run with stub commands and no network."""

    def setUp(self):
        super().setUp()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.calls = self.root / "gh-calls"
        self.stub("python3", f'exec "{sys.executable}" "$@"\n')
        (self.root / "scripts").mkdir()
        shutil.copy(SCRIPT, self.root / "scripts" / "release.py")

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def run_step(self, job, step, **env):
        import os

        env = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "RUNNER_TEMP": str(self.root),
               "GITHUB_OUTPUT": str(self.root / "output"), **env}
        (self.root / "output").write_text("")
        return subprocess.run(["bash", "-e", "-c", step_script(job, step)], cwd=self.root, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_notes_step(self):
        section = "## [1.2.3] - 2026-01-01\n- Fixed it\n"
        cases = (("section", section, 0, "notes=changelog\n", None),
                 ("no section", "## [1.2.2] - 2026-01-01\n- Old\n", 0, "notes=generated\n", "::warning::"),
                 ("no changelog", None, 1, "", "::error::"))
        for name, changelog, code, output, marker in cases:
            with self.subTest(case=name):
                for stale in ("CHANGELOG.md", "notes.md"):
                    (self.root / stale).unlink(missing_ok=True)
                if changelog is not None:
                    (self.root / "CHANGELOG.md").write_text(changelog)
                done = self.run_step("verify", "Extract the release notes", VERSION="1.2.3")
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertEqual((self.root / "output").read_text(), output)
                self.assertEqual((self.root / "notes.md").exists(), name == "section")
                if marker:
                    self.assertIn(marker, done.stdout)
        # the last case left no notes; the first one's text is the section's body
        (self.root / "CHANGELOG.md").write_text(section)
        self.run_step("verify", "Extract the release notes", VERSION="1.2.3")
        self.assertEqual((self.root / "notes.md").read_text(), "- Fixed it\n")

    def test_make_check_step(self):
        """0046 S2 (AC-2): a failed make check ends the step, and with it the release."""
        for code in (0, 2):
            with self.subTest(make=code):
                self.stub("make", f'echo "make $*"\nexit {code}\n')
                done = self.run_step("verify", "make check")
                self.assertIn("make check\n", done.stdout)
                self.assertEqual(done.returncode != 0, code != 0, done.stdout + done.stderr)
                self.assertEqual("::error::make check failed" in done.stdout, code != 0)

    def test_build_step(self):
        """0046 S2 (AC-2): a failed build ends the step even when both archives are there, so that the later check of
        dist/ can't be what stops it."""
        for code in (0, 1):
            with self.subTest(build=code):
                shutil.rmtree(self.root / "dist", ignore_errors=True)
                self.stub("python3", "mkdir -p dist\n"
                                     "touch dist/zouj_ai_sdlc-1.2.3-py3-none-any.whl dist/zouj_ai_sdlc-1.2.3.tar.gz\n"
                                     f"exit {code}\n")
                done = self.run_step("verify", "Build the sdist and wheel from the tag checkout", VERSION="1.2.3")
                self.assertEqual(len(list((self.root / "dist").iterdir())), 2)
                self.assertEqual(done.returncode != 0, code != 0, done.stdout + done.stderr)
                self.assertEqual("::error::the build failed" in done.stdout, code != 0)

    def test_release_step(self):
        (self.root / "dist").mkdir()
        for name in ("a.tar.gz", "b.whl"):
            (self.root / "dist" / name).write_text("")
        create = "release create v1.2.3 dist/a.tar.gz dist/b.whl --title v1.2.3 --verify-tag "
        cases = (("changelog", False, 0, create + "--notes-file notes/notes.md"),
                 ("generated", False, 0, create + "--generate-notes"),
                 ("changelog", True, 0, "release upload v1.2.3 dist/a.tar.gz dist/b.whl --clobber"),
                 ("generated", True, 0, "release upload v1.2.3 dist/a.tar.gz dist/b.whl --clobber"),
                 ("", False, 1, None),
                 ("other", False, 1, None))
        for notes, exists, code, wanted in cases:
            with self.subTest(notes=notes, exists=exists):
                self.calls.write_text("")
                self.stub("gh", f'echo "$*" >> "{self.calls}"\n'
                                f'if [ "$2" = view ]; then exit {0 if exists else 1}; fi\n')
                done = self.run_step("github-release", "Create the GitHub Release (re-run safe)",
                                     TAG="v1.2.3", NOTES=notes)
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                calls = [c for c in self.calls.read_text().splitlines() if not c.startswith("release view ")]
                self.assertEqual(calls, [wanted] if wanted else [])
                if code:
                    self.assertIn("::error::", done.stdout)


if __name__ == "__main__":
    unittest.main()
