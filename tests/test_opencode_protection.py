"""0040 S2 (spec R-7, R-13): the files that decide what OpenCode enforces are the human's, and `OPENCODE=1` is an agent
marker for the CLI's human-only commands.

OpenCode loads every `.ts`/`.js` in `.opencode/plugin/` and `.opencode/plugins/` (v2.6.6,
`packages/core/src/plugin/source-directory.ts:7`) and keeps the first plugin of an id (`supervisor.ts:100-104`), and
a project config can disable a plugin. So those paths, the launcher and the `sdlc-` agents are in
`defaults/protected-paths` (both copies) and `cli.HUMAN_OWNED_RE`."""

import json
import unittest

from helpers import ROOT, RepoCase

import guard_corpus

REASON = "guardrails are human-owned; propose the change in chat"
# Review round 1 (R1-4, R1-6): OpenCode reads config and `.opencode/` directories from every directory between a
# session's location and the root (v2.6.6, packages/core/src/config/discovery.ts:99-108), and agents from `agent/`,
# `agents/`, `mode/` and `modes/` (config/plugin/agent.ts:22-27), where a later file of the same name appends
# permissions after ours: so every depth and every agent file is listed.
DIRS = ("plugins", "plugin", "agents", "agent", "modes", "mode")
LISTED = (".opencode/sdlc-hook.sh", *(f"{top}.opencode/{d}/*" for d in DIRS for top in ("", "*/")),
          "opencode.json", "opencode.jsonc", ".opencode/opencode.json", ".opencode/opencode.jsonc", "*/opencode.json",
          "*/opencode.jsonc")
TARGETS = (".opencode/sdlc-hook.sh", ".opencode/plugins/sdlc-zouj.ts", ".opencode/plugins/a/b.ts",
           ".opencode/plugin/x.ts", ".opencode/plugin/deep/y.js", ".opencode/agents/sdlc-architect.md",
           "opencode.json", "opencode.jsonc", ".opencode/opencode.json", ".opencode/opencode.jsonc",
           "docs/opencode.json", "src/opencode.jsonc", "src/.opencode/plugins/a.ts", "a/b/.opencode/plugin/x.js",
           ".opencode/agents/mine.md", ".opencode/agents/zzz.md", ".opencode/agent/x.md", ".opencode/mode/x.md",
           ".opencode/modes/x.md", "src/.opencode/agents/x.md", "docs/.opencode/opencode.json")
NOT_TARGETS = (".opencode/opencode.json.bak", "docs/opencode.json.md", "x/opencode.jsonc.txt",
               ".opencode/sdlc-hook.sh.bak", ".opencode/agentsx/y.md", ".opencode/sdlc-assets/templates/x.md",
               "src/.opencode-notes/plugins/x.ts")


class Lists(unittest.TestCase):
    def test_both_copies_list_the_targets(self):
        source = (ROOT / "defaults" / "protected-paths").read_bytes()
        packaged = (ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "protected-paths").read_bytes()
        self.assertEqual(packaged, source)
        lines = source.decode().splitlines()
        for glob in LISTED:
            self.assertIn(f"{glob} {REASON}", lines)
        self.assertLess(lines.index(f".codex/config.toml {REASON}"), lines.index(f".opencode/sdlc-hook.sh {REASON}"))

    def test_human_owned(self):
        from sdlc_engine import cli

        for target in TARGETS:
            self.assertTrue(cli.HUMAN_OWNED_RE.match(target), target)
        for other in NOT_TARGETS:
            self.assertFalse(cli.HUMAN_OWNED_RE.match(other), other)


class Toolchain(unittest.TestCase):
    """Review round 2, R2-2: OpenCode reads config and `.opencode/` from every directory up to `/`
    (config/discovery.ts:104-113), so outside the repo they are toolchain paths, in both copies."""

    # at most two `*` per pattern (G-FAIL-06); the whole `.opencode` folder, so moving or linking one in is refused too
    # (review round 3, R3-2: it replaced round 2's six folder lines, which it covers)
    GLOBS = ("*/.config/opencode/*", "*/opencode.json", "*/opencode.jsonc", "*/.opencode", "*/.opencode/*")

    def test_both_copies(self):
        source = (ROOT / "defaults" / "toolchain-paths").read_bytes()
        packaged = (ROOT / "lib" / "sdlc_engine" / "resources" / "defaults" / "toolchain-paths").read_bytes()
        self.assertEqual(packaged, source)
        globs = [ln.split(" ", 1)[0] for ln in source.decode().splitlines() if ln and not ln.startswith("#")]
        for glob in self.GLOBS:
            self.assertIn(glob, globs)


class Guards(unittest.TestCase):
    """Edit/Write through the Claude Code adapter's guard-files, in an initialized repository."""

    def run_files(self, path):
        return guard_corpus.run_case({"setup": "init", "hook": "guard-files",
                                      "payload": {"tool_name": "Write",
                                                  "tool_input": {"file_path": "{root}/" + path, "content": "x"}}})

    def test_edit_write_refused(self):
        for target in TARGETS:
            with self.subTest(target=target):
                rc, rule, err = self.run_files(target)
                self.assertEqual((rc, rule), (2, "G-FILE-04"), err)
                self.assertIn("guardrails are human-owned", err)

    def test_not_targets_stay_writable(self):
        for other in NOT_TARGETS:
            with self.subTest(other=other):
                rc, rule, err = self.run_files(other)
                self.assertEqual((rc, rule), (0, None), err)


class Shell(RepoCase):
    """The gate guard (`sdlc hook pre-bash`) refuses shell writes to them, nested plugin paths included."""

    def test_shell_writes_refused(self):
        self.to_execution()
        self.assertFalse(self.hook("pre-bash", self.hook_input("Bash", command="echo x > src/app.py")).returncode)
        for target in TARGETS:
            (self.root / target).parent.mkdir(parents=True, exist_ok=True)
            (self.root / target).write_text("x\n")
        for cmd in ("echo x > .opencode/sdlc-hook.sh", "sed -i s/a/b/ opencode.json", "rm .opencode/plugins/sdlc-zouj.ts",
                    "cp /dev/null .opencode/plugin/x.ts", "echo x > .opencode/plugins/a/b.ts",
                    "rm .opencode/agents/sdlc-architect.md", "echo '{}' > .opencode/opencode.jsonc",
                    "echo '{}' > docs/opencode.json", "echo x > src/.opencode/plugins/a.ts",
                    "echo x > .opencode/agents/zzz.md", "cp /dev/null .opencode/modes/x.md"):
            with self.subTest(cmd=cmd):
                r = self.hook("pre-bash", self.hook_input("Bash", command=cmd))
                self.assertEqual(r.returncode, 2, r.stderr)
                self.assertIn("BLOCKED [G-FILE-0", r.stderr)

    def test_lifecycle_refuses_the_agent(self):
        from sdlc_engine import lifecycle

        self.to_execution()
        self.assertTrue(lifecycle.agent_may_write(self.root, "src/app.py"))
        for target in TARGETS:
            self.assertFalse(lifecycle.agent_may_write(self.root, target), target)


class Marker(RepoCase):
    """R-7: under `OPENCODE=1`, `approve`, `close` and `unlock` refuse and change nothing; without it they work."""

    def setUp(self):
        super().setUp()
        from helpers import INTENT

        self.write("intent", INTENT)

    def test_human_only_commands_refuse(self):
        head = self.run_git("rev-parse", "HEAD")
        lock = self.root / ".aiops" / "state" / "test-lock"
        lock.write_text("x\n")
        for args in (("approve", "0001", "intent"), ("close", "0001"), ("unlock",)):
            with self.subTest(args=args):
                r = self.run_sdlc(*args, env={"OPENCODE": "1"})
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                self.assertIn("OpenCode", r.stderr)
                self.assertIn("own terminal", r.stderr)
                self.assertNotIn("Claude prompt", r.stderr)  # typed approvals aren't accepted in OpenCode (R-7)
        self.assertEqual(self.run_git("rev-parse", "HEAD"), head)
        self.assertTrue(lock.exists())
        self.assertIn("status: Draft", (self.d / "intent.md").read_text())

    def test_other_values_and_no_marker(self):
        r = self.run_sdlc("approve", "0001", "intent", env={"OPENCODE": "0"})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("status: Approved", (self.d / "intent.md").read_text())

    def test_claude_message_unchanged(self):
        r = self.run_sdlc("approve", "0001", "intent", env={"CLAUDECODE": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertIn("inside Claude Code", r.stderr)

    def test_running_under_agent(self):
        import os
        from unittest import mock

        from sdlc_engine import approvals

        with mock.patch.dict(os.environ, {"OPENCODE": "1"}):
            self.assertTrue(approvals.running_under_agent())
        with mock.patch.dict(os.environ, {"OPENCODE": ""}):
            self.assertFalse(approvals.running_under_agent())

    def run_git(self, *args):
        import subprocess

        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True,
                              env=self.env).stdout.strip()


class Corpus(unittest.TestCase):
    def test_corpus_has_no_opencode_path(self):
        """The 911-entry corpus is unchanged by R-13: none of its entries names `.opencode` or `opencode.json`."""
        self.assertNotIn("opencode", json.dumps(json.loads(guard_corpus.FIXTURE.read_text())).lower())


if __name__ == "__main__":
    unittest.main()
