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
            (("bind", "codex"), ""),
            (("hook", "session-start"), session),
            (("init", "--dry-run"), ""),
            (("init", "--with", "review", "--dry-run"), ""),
            (("setup", "--stack", "python", "--dry-run"), ""),
            (("bind", "claude", "--dry-run"), ""),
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
