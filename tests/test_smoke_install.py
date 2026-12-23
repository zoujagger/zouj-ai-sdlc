"""0047: the install smoke test (scripts/smoke-install.py). Here it runs on a tiny wheel, with stub uv and uvx, so
`make check` needs neither uv nor a network; CI runs it on the real wheel with the real uv."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "smoke-install.py"
VERSION = "9.8.7"
WHEEL = f"zouj_ai_sdlc-{VERSION}-py3-none-any.whl"

GOOD = {
    "--help": "print('usage: sdlc')",
    "--version": f"print('zouj-ai-sdlc {VERSION}')",
    "setup": "print('dry run: nothing was written.')",
}


def tiny_wheel(directory, **replies):
    """A valid wheel whose `sdlc` runs one line of Python per command; `replies` replaces some of GOOD's."""
    lines = {**GOOD, **{k.replace("help", "--help").replace("version", "--version"): v for k, v in replies.items()}}
    body = "import json, os, pathlib, sys\n\n\ndef main():\n"
    for command, line in lines.items():
        body += f"    if sys.argv[1] == {command!r}:\n        {line}\n"
    info = f"zouj_ai_sdlc-{VERSION}.dist-info"
    path = directory / WHEEL
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("tiny_sdlc.py", body)
        z.writestr(f"{info}/METADATA", f"Metadata-Version: 2.1\nName: zouj-ai-sdlc\nVersion: {VERSION}\n")
        z.writestr(f"{info}/WHEEL", "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr(f"{info}/entry_points.txt", "[console_scripts]\nsdlc = tiny_sdlc:main\n")
        z.writestr(f"{info}/RECORD", "")
    return path


RUN_WHEEL = "import sys; sys.path.insert(0, sys.argv.pop(1)); from tiny_sdlc import main; sys.exit(main())"


class SmokeScript(unittest.TestCase):
    """0047 S1 (AC-1, AC-2)."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        # uv tool install --offline --python P WHEEL; uvx --offline --python P --from WHEEL sdlc ARGS
        self.stub("uv", f'[ "$1 $2 $3" = "tool install --offline" ] || exit 9\n/bin/mkdir -p "$UV_TOOL_BIN_DIR"\n'
                        f"printf '#!/bin/sh\\nexec \"{sys.executable}\" -c \"{RUN_WHEEL}\" \"%s\" \"$@\"\\n' \"$6\""
                        ' > "$UV_TOOL_BIN_DIR/sdlc"\n/bin/chmod +x "$UV_TOOL_BIN_DIR/sdlc"\n')
        self.stub("uvx", '[ "$1 $4 $6" = "--offline --from sdlc" ] || exit 9\nwheel="$5"\nshift 6\n'
                         f'exec "{sys.executable}" -c "{RUN_WHEEL}" "$wheel" "$@"\n')

    def stub(self, name, body):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + body)
        path.chmod(0o755)

    def smoke(self, *args, **env):
        base = {k: v for k, v in os.environ.items() if k != "GITHUB_ACTIONS"}
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                              timeout=120, cwd=self.root, env={**base, "PATH": f"{self.bin}:/usr/bin:/bin", **env})

    def results(self, done):
        return [line for line in done.stdout.splitlines() if line.startswith(("ok ", "FAIL "))]

    def test_all_methods_pass(self):
        done = self.smoke(tiny_wheel(self.root))
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.results(done), ["ok pip", "ok uv tool install", "ok uvx"])
        self.assertNotIn("::error::", done.stdout)

    def test_a_failing_method_is_named_and_the_others_run(self):
        wheel = tiny_wheel(self.root)
        uv = (self.bin / "uv").read_text()
        for tool, method, env in (("uv", "uv tool install", {}), ("uvx", "uvx", {"GITHUB_ACTIONS": "true"})):
            with self.subTest(method=method):
                (self.bin / "uv").write_text(uv)
                self.stub(tool, "echo broken >&2\nexit 3\n")
                done = self.smoke(wheel, **env)
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                results = self.results(done)
                self.assertEqual(len(results), 3, results)
                failed = [line for line in results if line.startswith("FAIL ")]
                self.assertEqual(len(failed), 1, results)
                self.assertTrue(failed[0].startswith(f"FAIL {method}: "), failed)
                self.assertIn("broken", done.stdout)
                errors = [line for line in done.stdout.splitlines() if line.startswith("::error::")]
                self.assertEqual(len(errors), 1 if env else 0, errors)
                self.assertTrue(all(method in line for line in errors), errors)

    def test_another_sdlc_on_path_is_never_used(self):
        """Verifier round 2: uvx runs the `sdlc` on PATH when the wheel provides none, so none may be reachable."""
        used = self.root / "used"
        self.stub("sdlc", f'echo "$*" >> "{used}"\necho "zouj-ai-sdlc {VERSION}"\n'
                          "echo 'dry run: nothing was written.'\n")
        self.stub("uvx", 'shift 6\nexec sdlc "$@"\n')  # what uvx does with a wheel that has no executable
        done = self.smoke(tiny_wheel(self.root))
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertEqual(self.results(done), ["ok pip", "ok uv tool install", "FAIL uvx: sdlc --help"])
        self.assertFalse(used.exists())

    def test_wrong_output_shows_stderr(self):
        """Review round 2: a command that exits 0 with the wrong output still shows what it wrote on stderr."""
        module = self.module()
        for replies in ({"version": "print('the cause', file=sys.stderr)"},
                        {"setup": "print('the cause', file=sys.stderr)"}):
            with self.subTest(replies=replies):
                work = Path(tempfile.mkdtemp(dir=self.root))
                command = [sys.executable, "-c", RUN_WHEEL, str(tiny_wheel(work, **replies))]
                with self.assertRaises(module.Failure) as caught:
                    module.check(command, VERSION, work, module.environment(work))
                self.assertIn("the cause", caught.exception.output)

    def test_each_check_can_fail(self):
        cases = (("sdlc --help", {"help": "sys.exit(1)"}),
                 ("sdlc --version", {"version": "print('zouj-ai-sdlc 0.0.1')"}),
                 ("sdlc --version", {"version": f"print('noise'); print('zouj-ai-sdlc {VERSION}')"}),
                 ("sdlc setup --dry-run", {"setup": "sys.exit(1)"}),
                 ("sdlc setup --dry-run", {"setup": "print('done')"}),
                 ("sdlc setup --dry-run", {"setup": "print('dry run: nothing was written.'); open('x', 'w').close()"}))
        module = self.module()
        planted = self.root / "planted.git"  # review R-1: a caller's GIT_DIR is never written to
        with mock.patch.dict(os.environ, {"GIT_DIR": str(planted)}):
            for command, replies in cases:
                with self.subTest(replies=replies):
                    work = Path(tempfile.mkdtemp(dir=self.root))
                    wheel = tiny_wheel(work, **replies)
                    with self.assertRaises(module.Failure) as caught:
                        module.check([sys.executable, "-c", RUN_WHEEL, str(wheel)], VERSION, work,
                                     module.environment(work))
                    self.assertEqual(caught.exception.command, command)
        self.assertFalse(planted.exists())

    def test_installs_are_offline_contained_and_timed(self):
        """Review R-4: every install refuses an index, stays under its own directory and has a timeout."""
        module, work = self.module(), self.root / "work"
        work.mkdir()
        env = module.environment(work)
        for name in ("HOME", "UV_TOOL_DIR", "UV_TOOL_BIN_DIR", "UV_CACHE_DIR"):
            self.assertTrue(env[name].startswith(f"{work}/"), name)
        done = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with mock.patch.object(module.subprocess, "run", return_value=done) as ran:
            prefixes = {name: install(Path("x.whl"), work, env) for name, install in module.METHODS.items()}
        installs = [call for call in ran.call_args_list if "install" in call.args[0]]
        self.assertEqual(len(installs), 2)
        self.assertIn("--no-index", installs[0].args[0])
        self.assertIn("--offline", installs[1].args[0])
        self.assertIn("--offline", prefixes["uvx"])
        for call in ran.call_args_list:
            self.assertEqual(call.kwargs["timeout"], module.TIMEOUT)
            self.assertIs(call.kwargs["env"], env)

    @staticmethod
    def module():
        import importlib.util

        spec = importlib.util.spec_from_file_location("smoke_install", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_missing_wheel_or_uv_fails(self):
        wheel = tiny_wheel(self.root)
        for tool in ("uv", "uvx"):
            (self.bin / tool).rename(self.bin / f"no-{tool}")
        odd = self.root / "odd.whl"  # no version in its name
        odd.write_bytes(b"")
        for args, word in (((), "usage"), ((self.root / "absent.whl",), "absent.whl"), ((odd,), "odd.whl is not"),
                           ((wheel,), "uv")):
            with self.subTest(args=args):
                done = self.smoke(*args, PATH=str(self.bin))
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertEqual(len(done.stderr.splitlines()), 1, done.stderr)
                self.assertIn(word, done.stderr)

    def test_environment_is_isolated(self):
        seen = self.root / "seen.jsonl"
        wheel = tiny_wheel(self.root, help=f"open({str(seen)!r}, 'a').write(json.dumps(dict(os.environ)) + '\\n')")
        planted = {"CLAUDE_PLUGIN_ROOT": str(ROOT), "CLAUDE_PROJECT_DIR": str(ROOT), "ZOUJ_SDLC_LIB": str(ROOT / "lib"),
                   "PYTHONPATH": str(ROOT / "lib"), "PIP_INDEX_URL": "https://example.invalid", "UV_INDEX": "x=y",
                   "GIT_DIR": str(ROOT / ".git"), "VIRTUAL_ENV": "/nowhere", "HOME": str(self.root / "my-home")}
        done = self.smoke(wheel, **planted)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        runs = [json.loads(line) for line in seen.read_text().splitlines()]
        self.assertEqual(len(runs), 3)
        for env in runs:
            for name in planted:
                if name != "HOME":
                    self.assertNotIn(name, env)
            self.assertNotEqual(env["HOME"], planted["HOME"])
        self.assertEqual(len({env["HOME"] for env in runs}), 3)  # one directory per method
        for env in runs:
            self.assertFalse(Path(env["HOME"]).exists(), "temporary directories are removed")

    def test_smoke_script_is_linted(self):
        lint = next(line for line in (ROOT / "Makefile").read_text().splitlines() if "ruff check" in line)
        self.assertIn("scripts/smoke-install.py", lint)


class SmokeJob(unittest.TestCase):
    """0047 S2 (AC-1): ci.yml's install-smoke job, read as text."""

    def test_job_shape(self):
        import re

        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
        self.assertRegex(ci, r"(?m)^on:\n  pull_request:\n  push:\n    branches: \[main\]\n")
        self.assertRegex(ci, r"(?m)^permissions:\n  contents: read\n\n")
        found = re.search(r"(?ms)^  install-smoke:\n(.*?)(?=^  \S|\Z)", ci)
        self.assertIsNotNone(found, "no install-smoke job")
        job = found.group(1)
        order = ["persist-credentials: false", 'python-version: "3.12"', "pip install -q build==",
                 "scripts/build-package.py --wheel --outdir dist .", "scripts/smoke-install.py dist/*.whl"]
        positions = [job.find(piece) for piece in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions)))
        self.assertEqual(positions, sorted(positions))
        self.assertRegex(job, r"pip install -q build==\d+\.\d+\.\d+ uv==\d+\.\d+\.\d+\n")
        for word in ("permissions:", "secrets.", "github.token", "if:", "continue-on-error", "||"):
            self.assertNotIn(word, job, word)
        actions = re.findall(r"uses: (\S+)@", job)
        self.assertEqual(actions, ["actions/checkout", "actions/setup-python"])


if __name__ == "__main__":
    unittest.main()
