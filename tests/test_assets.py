"""0051 (AC-4): the engine reads its assets only from its own package, `lib/sdlc_engine/resources/`. A
`CLAUDE_PLUGIN_ROOT` naming another tree with different assets changes no validation, CLI output or written file."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine import artifacts as A  # noqa: E402

PACKAGE = ROOT / "lib" / "sdlc_engine" / "resources"
SDLC = str(ROOT / "bin" / "sdlc")
TIME_RE = re.compile(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ")  # install-state's `updated_at`
MARKERS = ("CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "OPENCODE", "AIOPS_INTENT", "SDLC_HOOK_PROFILE",
           "CLAUDE_PROJECT_DIR", "CLAUDE_PLUGIN_ROOT", "PYTHONPATH", "ZOUJ_SDLC_LIB", "SSH_AUTH_SOCK")

INTENT = """---
id: 0001
title: CSV export
status: Approved
owner: po
created: 2026-10-30
approved-sha256: {sha}
---
# Intent: CSV export

## Problem
Users cannot export contacts.

## Desired outcome
A CSV download exists.

## Users & systems affected
- Users: sales reps

## Constraints
- none

## Out of scope
- XLSX

## Open questions
- [x] Max rows? (po)
"""


def approved_intent():
    text = INTENT.format(sha="x")
    return INTENT.format(sha=A.approval_hash("intent", text))


def replace_once(path, old, new):
    text = path.read_text()
    if old not in text:
        raise AssertionError(f"{path}: {old!r} not found, so the override would change nothing")
    path.write_text(text.replace(old, new, 1))


def other_plugin(dest):
    """A plugin tree whose assets all differ from the package's: what `CLAUDE_PLUGIN_ROOT` might name."""
    for sub in ("schemas", "defaults", "templates", "canonical"):
        shutil.copytree(PACKAGE / sub, dest / sub, ignore=shutil.ignore_patterns("__pycache__", "*.py[cod]"))
    spec = json.loads((dest / "schemas" / "spec.json").read_text())
    spec["sections"].append("Plugin override section")
    (dest / "schemas" / "spec.json").write_text(json.dumps(spec))
    art = dest / "templates" / "artifacts" / "spec.md"
    art.write_text(art.read_text().replace("# Spec: <Title>", "# Spec: <Title> OVERRIDE", 1))
    replace_once(dest / "defaults" / "rules", "G-FAIL-05 safety every-repo ", "G-FAIL-05 safety every-repo OVERRIDE ")
    replace_once(dest / "defaults" / "rules.md", "## G-FAIL-05\n", "## G-FAIL-05\nPlugin override of the reason.\n")
    profiles = json.loads((dest / "defaults" / "harness-profiles.json").read_text())
    for profile in profiles.values():
        profile["guidance"] = "Plugin override"
    (dest / "defaults" / "harness-profiles.json").write_text(json.dumps(profiles))
    (dest / "skills" / "using-zouj-ai-sdlc").mkdir(parents=True)
    (dest / "skills" / "using-zouj-ai-sdlc" / "SKILL.md").write_text(
        "---\nname: using-zouj-ai-sdlc\ndescription: override\n---\n\nPlugin override bootstrap.\n"
    )
    replace_once(dest / "defaults" / "scaffold-parts", "review .github/workflows/claude.yml",
                 "core .github/workflows/claude.yml")
    replace_once(dest / "templates" / "stacks" / "python.recipes", "pytest -q", "pytest -q --override")
    skill = dest / "canonical" / "skills" / "status"
    replace_once(skill / "SKILL.md", "id: status\n", "id: status-override\n")
    skill.rename(skill.with_name("status-override"))


class PluginRootOverride(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plugin = self.tmp / "other-plugin"
        other_plugin(self.plugin)
        home = self.tmp / "home"
        home.mkdir()
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Human Owner\n\temail = owner@example.com\n[commit]\n\tgpgsign = false\n")
        self.env = {k: v for k, v in os.environ.items() if k not in MARKERS}
        self.env.update(HOME=str(home), GIT_CONFIG_GLOBAL=str(gitconfig), GIT_CONFIG_NOSYSTEM="1",
                        SDLC_AUDIT_LOG="off")
        self.base = self.tmp / "base"
        self.base.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.base, check=True)
        (self.base / "README.md").write_text("x\n")
        subprocess.run(["git", "add", "-A"], cwd=self.base, check=True)
        subprocess.run(["git", "commit", "-qm", "init"], cwd=self.base, check=True, env=self.env)
        self.sdlc(self.base, self.env, "init")
        folder = self.base / ".aiops" / "0001-csv-export"
        folder.mkdir()
        (folder / "intent.md").write_text(approved_intent())
        (self.base / ".aiops" / "state" / "active").write_text("0001-csv-export\n")

    def sdlc(self, cwd, env, *args, stdin=""):
        return subprocess.run([SDLC, *args], cwd=cwd, env=env, input=stdin, capture_output=True, text=True)

    def normal(self, text, repo, plugin):
        for path, name in ((repo, "<REPO>"), (plugin, "<PLUGIN>"), (ROOT, "<PLUGIN>"), (self.tmp, "<TMP>")):
            text = text.replace(str(path), name)
        return text

    def run_all(self, name, plugin_root):
        repo = self.tmp / name
        shutil.copytree(self.base, repo, symlinks=True)
        env = dict(self.env)
        if plugin_root is not None:
            env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
        session = json.dumps({"hook_event_name": "SessionStart", "cwd": str(repo), "source": "startup"})
        runs = []
        for args, stdin in (
            (("validate",), ""),
            (("draft", "0001", "spec"), ""),
            (("validate",), ""),
            (("why", "G-FAIL-05"), ""),
            (("bind", "claude"), ""),
            (("hook", "session-start"), session),
            (("init", "--dry-run"), ""),
            (("init", "--with", "review", "--dry-run"), ""),
            (("setup", "--stack", "python", "--dry-run"), ""),
            (("bind", "gemini", "--dry-run"), ""),
        ):
            r = self.sdlc(repo, env, *args, stdin=stdin)
            other = plugin_root if plugin_root is not None else ROOT
            runs.append((" ".join(args), r.returncode, self.normal(r.stdout, repo, other),
                         self.normal(r.stderr, repo, other)))
        files = {}
        for path in sorted(repo.rglob("*")):
            rel = path.relative_to(repo).as_posix()
            if rel == ".git" or rel.startswith(".git/") or not path.is_file() or path.is_symlink():
                continue
            files[rel] = hashlib.sha256(TIME_RE.sub(b"<TIME>", path.read_bytes())).hexdigest()
        return runs, files

    def test_cli_assets_ignore_plugin_root(self):
        plain_runs, plain_files = self.run_all("plain", None)
        over_runs, over_files = self.run_all("override", self.plugin)
        for plain, over in zip(plain_runs, over_runs):
            with self.subTest(command=plain[0]):
                self.assertEqual(plain, over)
        self.assertEqual(plain_files, over_files)
        # the package's own assets were used: the drafted spec is the package template's
        spec = (self.tmp / "override" / ".aiops" / "0001-csv-export" / "spec.md").read_text()
        self.assertNotIn("OVERRIDE", spec)
        self.assertNotIn("Plugin override", (self.tmp / "override" / "AGENTS.md").read_text())

    def guard_fixture(self):
        """S3: a repo under the /fix test lock with a `.env`, a home holding `.ssh/`, and a plugin whose lists differ."""
        self.home = Path(self.env["HOME"])
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh" / "id_x").write_text("k\n")
        self.repo = self.tmp / "guards"
        shutil.copytree(self.base, self.repo, symlinks=True)
        (self.repo / ".env").write_text("X=1\n")
        (self.repo / ".aiops" / "state" / "test-lock").write_text("locked\n")  # guard-tests is on
        self.lists_plugin = self.tmp / "lists-plugin"
        other_lists_plugin(self.lists_plugin)

    def run_guard(self, where, payload, plugin_root):
        """One hook call from the checkout: `claude_code.main <guard>` (the core's rules, the secret scan) or
        `hooks/engine.sh <event>` (the gate guard, `machine.globs`), with or without `CLAUDE_PLUGIN_ROOT`."""
        env = dict(self.env, CLAUDE_PROJECT_DIR=str(self.repo), PATH="/usr/bin:/bin")
        if plugin_root is not None:
            env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
        text = json.dumps(payload).replace("{repo}", str(self.repo)).replace("{home}", str(self.home))
        if where.startswith("engine:"):
            cmd = [str(ROOT / "hooks" / "engine.sh"), where.split(":", 1)[1]]
        else:
            cmd = ["/usr/bin/python3", "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1])\n"
                   "from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))",
                   str(ROOT / "lib"), where]
        r = subprocess.run(cmd, cwd=self.repo, env=env, input=text, capture_output=True, text=True)
        return r.returncode, r.stderr.replace(str(self.lists_plugin), "<PLUGIN>").replace(str(ROOT), "<PLUGIN>")

    def test_guards_ignore_plugin_root(self):
        self.guard_fixture()
        for where, payload, status in GUARD_CASES:
            with self.subTest(where=where, payload=payload["tool_input"]):
                plain = self.run_guard(where, payload, None)
                self.assertEqual(plain[0], status, plain[1])  # the package's lists decide
                self.assertEqual(self.run_guard(where, payload, self.lists_plugin), plain)


def other_lists_plugin(dest):
    """S3: a plugin tree whose shipped guard lists say the opposite of the package's (no secrets, nothing protected,
    no toolchain, no read-only exemption, other test paths), with `bin/` linked to the checkout's so engine.sh runs it."""
    other_plugin(dest)
    d = dest / "defaults"
    (d / "secret-paths").write_text("# nothing is secret here\n")
    (d / "protected-paths").write_text("")
    (d / "toolchain-paths").write_text("")
    (d / "readonly-exempt").write_text("")
    (d / "test-paths").write_text("nothing-is-a-test/* other test paths\n")
    os.symlink(ROOT / "bin", dest / "bin")


GUARD_CASES = (  # (event, payload, the status the package's lists give)
    ("read", {"tool_name": "Read", "tool_input": {"file_path": "{repo}/.env"}}, 2),
    ("read", {"tool_name": "Grep", "tool_input": {"pattern": "x", "path": "{home}"}}, 2),
    ("files", {"tool_name": "Write", "tool_input": {"file_path": "{repo}/.aiops/config.json", "content": "{}"}}, 2),
    ("files", {"tool_name": "Write", "tool_input": {"file_path": "{repo}/governance/policy.md", "content": "x"}}, 2),
    ("files", {"tool_name": "Write", "tool_input": {"file_path": "{home}/.zshrc", "content": "x"}}, 2),
    ("bash", {"tool_name": "Bash", "tool_input": {"command": "echo x > ~/bin/t"}}, 0),  # the gate guard's
    ("bash", {"tool_name": "Bash", "tool_input": {"command": "cat .env"}}, 2),
    ("bash", {"tool_name": "Bash", "tool_input": {"command": "echo x > ~/.zshrc"}}, 0),
    ("engine:pre-bash", {"tool_name": "Bash", "tool_input": {"command": "echo x > ~/bin/t"}}, 2),
    ("tests", {"tool_name": "Write", "tool_input": {"file_path": "{repo}/tests/test_x.py", "content": "x"}}, 2),
    ("engine:pre-edit", {"tool_name": "Write", "tool_input": {"file_path": "{repo}/docs/x.md", "content": "x"}}, 0),
    ("engine:pre-edit", {"tool_name": "Write", "tool_input": {"file_path": "{home}/.zshrc", "content": "x"}}, 0),
    ("engine:pre-bash", {"tool_name": "Bash", "tool_input": {"command": "echo x > ~/.zshrc"}}, 2),
    ("engine:pre-bash", {"tool_name": "Bash", "tool_input": {"command": "echo x > governance/policy.md"}}, 2),
)


IGNORE = shutil.ignore_patterns("__pycache__", "*.py[cod]")
RUN_ENGINE = ("import sys; sys.path.insert(0, sys.argv[1])\n"
              "from sdlc_engine.cli import main; sys.exit(main(sys.argv[2:]))")
RUN_ADAPTER = ("import sys; sys.path.insert(0, sys.argv[1])\n"
               "from sdlc_engine.adapters.claude_code import main; sys.exit(main(sys.argv[2:]))")


class ProtectionIdentity(unittest.TestCase):
    """S4 (AC-5): the protection identity behind G-TOOL-01 and G-GATE-07's hook-feeding check. A source checkout is
    marked by `.claude-plugin/plugin.json`, not by a root `defaults/`; the plugin route still reads the plugin root
    the harness names (flag 1), and a wheel protects its own `resources/`."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        home = self.tmp / "home"
        home.mkdir()
        gitconfig = self.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = Human Owner\n\temail = owner@example.com\n[commit]\n\tgpgsign = false\n")
        self.env = {k: v for k, v in os.environ.items() if k not in MARKERS}
        self.env.update(HOME=str(home), GIT_CONFIG_GLOBAL=str(gitconfig), GIT_CONFIG_NOSYSTEM="1",
                        SDLC_AUDIT_LOG="off", PATH="/usr/bin:/bin")

    def checkout(self, dest):
        """A source checkout without a root `defaults/`: lib/, hooks/, bin/ and the plugin manifest, as S9 leaves it."""
        for sub in ("lib", "hooks", "bin"):
            shutil.copytree(ROOT / sub, dest / sub, ignore=IGNORE)
        (dest / ".claude-plugin").mkdir()
        shutil.copy2(ROOT / ".claude-plugin" / "plugin.json", dest / ".claude-plugin" / "plugin.json")
        shutil.copy2(ROOT / "pyproject.toml", dest / "pyproject.toml")
        self.assertFalse((dest / "defaults").exists())
        return dest

    def project(self, dest, *, git=True):
        """An initialized repo whose code is writable (no read-only lock), so only the identity decides a Write."""
        dest.mkdir(parents=True, exist_ok=True)
        if git:
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=dest, check=True)
        (dest / ".aiops").mkdir()
        (dest / ".aiops" / "config.json").write_text(json.dumps({"lock_when_idle": False}) + "\n")
        return dest

    def hook(self, cmd, project, payload, plugin_root=None):
        env = dict(self.env, CLAUDE_PROJECT_DIR=str(project))
        if plugin_root is not None:
            env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
        payload = dict(payload, cwd=str(project))
        r = subprocess.run(cmd, cwd=project, env=env, input=json.dumps(payload), capture_output=True, text=True)
        return r.returncode, r.stderr

    @staticmethod
    def write(path):
        return {"tool_name": "Write", "tool_input": {"file_path": str(path), "content": "x\n"}}

    @staticmethod
    def bash(command):
        return {"tool_name": "Bash", "tool_input": {"command": command}}

    def assert_tool01(self, result):
        self.assertEqual(result[0], 2, result[1])
        self.assertIn("[G-TOOL-01]", result[1])

    def assert_gate07(self, result):
        self.assertEqual(result[0], 2, result[1])
        self.assertIn("[G-GATE-07]", result[1])

    def test_checkout_route(self):
        co = self.project(self.checkout(self.tmp / "checkout"))
        target = co / "lib" / "sdlc_engine" / "resources" / "defaults" / "rules"
        self.env["ZOUJ_SDLC_DEV"] = os.path.realpath(co)  # 0053: a checkout judges its own project only as `make dev`
        for cmd in ([str(co / "hooks" / "guard-files.sh")], [str(co / "hooks" / "engine.sh"), "pre-edit"]):
            with self.subTest(hook=cmd[-1]):
                self.assertEqual(self.hook(cmd, co, self.write(target)), (0, ""))
        # the checkout's own hooks/engine.sh is still the hook-feeding reference
        self.assert_gate07(self.hook([str(co / "hooks" / "engine.sh"), "pre-bash"], co,
                                     self.bash("bash hooks/engine.sh prompt")))
        # S9: this checkout itself, its root copies removed, is a source checkout: PLUGIN_ROOT is ROOT, so a Write
        # under its own resources/ is allowed (guard-files decides it from the paths alone, not from .aiops/ state)
        from sdlc_engine.adapters import claude_code

        self.assertEqual(Path(claude_code.PLUGIN_ROOT).resolve(), ROOT)
        own = ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "rules"
        self.env["ZOUJ_SDLC_DEV"] = str(ROOT)
        self.assertEqual(self.hook([str(ROOT / "hooks" / "guard-files.sh")], ROOT, self.write(own)), (0, ""))

    def test_plugin_route(self):
        plugin = self.checkout(self.tmp / "plugin")
        repo = self.project(self.tmp / "repo")
        copy = repo / "tools" / "engine.sh"
        copy.parent.mkdir()
        shutil.copy2(plugin / "hooks" / "engine.sh", copy)
        for target in (plugin / "lib" / "sdlc_engine" / "machine.py",
                       plugin / "lib" / "sdlc_engine" / "resources" / "defaults" / "rules"):
            for cmd in ([str(plugin / "hooks" / "guard-files.sh")], [str(plugin / "hooks" / "engine.sh"), "pre-edit"]):
                with self.subTest(hook=cmd[-1], target=target.name):
                    self.assert_tool01(self.hook(cmd, repo, self.write(target), plugin))
        for script in (plugin / "hooks" / "engine.sh", copy):
            with self.subTest(script=str(script)):
                self.assert_gate07(self.hook([str(plugin / "hooks" / "engine.sh"), "pre-bash"], repo,
                                             self.bash(f"bash {script} prompt"), plugin))

    def test_wheel_route(self):
        site = self.tmp / "wheel" / "site"
        shutil.copytree(ROOT / "lib" / "sdlc_engine", site / "sdlc_engine", ignore=IGNORE)
        resources = site / "sdlc_engine" / "resources"
        r = subprocess.run(["/usr/bin/python3", "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1])\n"
                            "from sdlc_engine import machine; from sdlc_engine.adapters import claude_code\n"
                            "print(machine.PLUGIN_ROOT); print(claude_code.PLUGIN_ROOT)", str(site)],
                           env=self.env, capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), [str(resources), str(resources)], r.stderr)
        repo = self.project(self.tmp / "repo")
        adapter = ["/usr/bin/python3", "-I", "-c", RUN_ADAPTER, str(site), "files"]
        engine = ["/usr/bin/python3", "-I", "-c", RUN_ENGINE, str(site), "hook"]
        target = resources / "defaults" / "rules"
        self.assert_tool01(self.hook(adapter, repo, self.write(target)))
        self.assert_tool01(self.hook(engine + ["pre-edit"], repo, self.write(target)))
        self.assert_gate07(self.hook(engine + ["pre-bash"], repo,
                                     self.bash(f"bash {resources / 'hooks' / 'engine.sh'} prompt")))

    def test_marker_must_be_a_regular_file(self):
        """Review round 1 (security note): a symlinked `.claude-plugin/plugin.json` doesn't mark a checkout (spec: "a
        regular file"), in machine.py and in the Claude adapter alike."""
        with tempfile.TemporaryDirectory() as d:
            tree = Path(d) / "tree"
            shutil.copytree(ROOT / "lib", tree / "lib", ignore=shutil.ignore_patterns("__pycache__"))
            (tree / ".claude-plugin").mkdir()
            real = Path(d) / "real.json"
            real.write_text("{}")
            (tree / ".claude-plugin" / "plugin.json").symlink_to(real)
            probe = ("import sys; sys.path.insert(0, sys.argv[1]); from sdlc_engine import machine; "
                     "from sdlc_engine.adapters import claude_code as c; "
                     "print(machine.PLUGIN_ROOT); print(c.PLUGIN_ROOT)")
            env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PLUGIN_ROOT"}
            out = subprocess.run([sys.executable, "-I", "-c", probe, str(tree / "lib")], capture_output=True,
                                 text=True, env=env, check=True).stdout.split()
            resources = str((tree / "lib" / "sdlc_engine" / "resources").resolve())
            self.assertEqual([str(Path(p).resolve()) for p in out], [resources, resources])

    def test_marker_is_not_an_asset_lookup(self):
        co = self.checkout(self.tmp / "checkout")
        self.assertTrue((co / "lib" / "sdlc_engine" / "resources" / "defaults" / "secret-paths").is_file())
        repo = self.project(self.tmp / "repo")
        (repo / ".env").write_text("X=1\n")
        result = self.hook([str(co / "hooks" / "guard-read.sh")], repo,
                           {"tool_name": "Read", "tool_input": {"file_path": str(repo / ".env")}})
        self.assertEqual(result[0], 2, result[1])
        self.assertIn("[G-SEC-", result[1])


class Api(unittest.TestCase):
    def test_no_plugin_root_parameter(self):
        from sdlc_engine import asset_resources

        for call in (asset_resources.read_text, asset_resources.read_bytes, asset_resources.is_file,
                     asset_resources.resource):
            with self.subTest(call=call.__name__), self.assertRaises(TypeError):
                call("schemas/spec.json", plugin_root=str(ROOT))
        # no asset read names a plugin root (lifecycle.resolve_ref's default stays: the ref pin, not an asset)
        found = subprocess.run(["grep", "-rnE", r"asset_resources\.[a-z_]+\(.*plugin_root|plugin_root=(bindings|cli)\.",
                                str(ROOT / "lib")], capture_output=True, text=True)
        self.assertEqual(found.stdout, "", found.stdout)


if __name__ == "__main__":
    unittest.main()
