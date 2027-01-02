"""0040 S6 (spec R-8, R-16): the plugin `.opencode/plugins/sdlc-zouj.ts` under node, with a fake OpenCode v2.6.6
context (tests/fixtures/opencode-plugin-harness.mjs) and a stub launcher.

The plugin is plain JavaScript (S1's PluginText), so it is rendered to a temporary `.mjs` and imported as is. node is
present on CI (`actions/setup-node`); without it locally the tests skip, and under CI they fail instead.
"""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from helpers import ROOT, render_binding

PLUGIN = ROOT / "lib" / "sdlc_engine" / "resources" / "templates" / "bindings" / "opencode-plugin.ts"
HARNESS = ROOT / "tests" / "fixtures" / "opencode-plugin-harness.mjs"
NODE = shutil.which("node")
STUB = """#!/bin/sh
echo "$1" >> "$STUB_LOG"
cat > "$STUB_LOG.stdin.$1"
case "$STUB_MODE" in
  0) exit 0 ;;
  2) echo "BLOCKED [G-TEST-01] by test: refused." >&2; echo "Procedure: none." >&2; exit 2 ;;
  2silent) exit 2 ;;
  warn) echo "$STUB_WARNING" >&2; exit 0 ;;
  1) exit 1 ;;
  sleep) sleep 30 ;;
  kill) kill -9 $$ ;;
  grandchild) sh -c 'echo $$ > "$STUB_LOG.child"; exec sleep 30' & wait ;;
  pgid) { ps -o pgid= -p $$; ps -o pgid= -p $PPID; } > "$STUB_LOG.pgid.$1" ;;
  idleout) echo "sdlc idle check: FAILED"; echo "make: *** [check] Error 1"; sleep 0.3; exit 0 ;;
esac
exit 0
"""


@unittest.skipUnless(NODE or os.environ.get("CI"), "node isn't installed (CI installs it)")
class Plugin(unittest.TestCase):
    def setUp(self):
        self.assertTrue(NODE, "CI must provide node for the OpenCode plugin tests")
        self.tmp = Path(tempfile.mkdtemp(prefix="opencode-plugin-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.project = self.tmp / "project"
        (self.project / "src").mkdir(parents=True)
        (self.project / ".opencode").mkdir()
        self.launcher = self.project / ".opencode" / "sdlc-hook.sh"
        self.launcher.write_text(STUB)
        self.plugin = self.tmp / "plugin.mjs"
        render_binding("opencode-plugin.ts", self.plugin, "/usr/bin/python3", "/opt/eng/lib", "1.2.3")  # 0053 S12
        self.log = self.tmp / "log"

    def run_plugin(self, scenario, mode="0", **env):
        full = {"PATH": os.environ["PATH"], "STUB_LOG": str(self.log), "STUB_MODE": mode, **env}
        r = subprocess.run([NODE, str(HARNESS), str(self.plugin), str(self.project), scenario], capture_output=True,
                           text=True, env=full, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def spawned(self):
        return self.log.read_text().split() if self.log.exists() else []

    def test_setup_registers_two_hooks_and_spawns_nothing(self):
        out = self.run_plugin("setup")
        self.assertEqual(out["id"], "sdlc-zouj")
        self.assertEqual(out["hooks"], ["session.experimental.idle", "tool.execute.before"])
        self.assertTrue(out["setupIsPromise"])
        self.assertEqual(self.spawned(), [])

    def test_allow(self):
        out = self.run_plugin("tool", "0")
        self.assertEqual(out["outcome"], "allowed")
        self.assertEqual(self.spawned(), ["tool"])
        sent = json.loads((self.tmp / "log.stdin.tool").read_text())
        self.assertEqual(sent, {"v": 1, "event": "tool", "tool": "shell", "input": {"command": "ls"},
                                "codemode": False, "sessionID": "ses_1", "agent": "build",
                                "cwd": str(self.project / "src")})

    def test_block_carries_the_engine_message(self):
        out = self.run_plugin("tool", "2")
        self.assertEqual(out["outcome"], "thrown")
        self.assertEqual(out["message"], "BLOCKED [G-TEST-01] by test: refused.\nProcedure: none.")
        out = self.run_plugin("tool", "2silent")
        self.assertEqual(out["outcome"], "thrown")
        self.assertIn("BLOCKED [G-FAIL-04]", out["message"])

    def test_logs_a_version_warning(self):
        """0059 S5: the warning an allowed call prints reaches OpenCode's log, whole and on its own."""
        from sdlc_engine import compat

        line = compat.warning(compat.launcher("opencode", "0.0.1", start=str(self.tmp))).strip()
        out = self.run_plugin("tool", "warn", STUB_WARNING=line)
        self.assertEqual((out["outcome"], out["warnings"]), ("allowed", [line]))

    def test_every_failure_throws(self):
        cases = {"1": "status 1", "kill": "SIGKILL", "sleep": "no answer within 0.5 s"}
        for mode, why in cases.items():
            with self.subTest(mode=mode):
                out = self.run_plugin("tool", mode, SDLC_OPENCODE_LIMIT_MS="500")
                self.assertEqual(out["outcome"], "thrown", out)
                self.assertIn("BLOCKED [G-FAIL-04] by sdlc-zouj", out["message"])
                self.assertIn(why, out["message"])
                self.assertIn("Procedure:", out["message"])
        self.launcher.unlink()
        out = self.run_plugin("tool")
        self.assertEqual(out["outcome"], "thrown")
        self.assertIn("BLOCKED [G-FAIL-04]", out["message"])

    def test_timeout_kills_the_whole_group(self):
        """Review round 1, R1-9: on a timeout the plugin kills the launcher's process group, so the engine it started
        doesn't run on after the call is refused."""
        import time

        out = self.run_plugin("tool", "grandchild", SDLC_OPENCODE_LIMIT_MS="800")
        self.assertEqual(out["outcome"], "thrown", out)
        self.assertIn("BLOCKED [G-FAIL-04]", out["message"])
        pid = int((self.tmp / "log.child").read_text())
        for _ in range(50):
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            os.kill(pid, 9)
            self.fail("the launcher's child outlived the timeout")

    def test_idle_stays_in_opencode_group(self):
        """Review round 2, R2-6 (run since round 3, R3-5): the idle launcher shares OpenCode's process group, so a
        Ctrl-C reaches its `make check`; a tool call's launcher leads a group of its own, for the timeout kill."""
        self.run_plugin("idle", "pgid", WAIT_MS="1500")
        own, parent = (self.tmp / "log.pgid.idle").read_text().split()
        self.assertEqual(own, parent)
        self.run_plugin("tool", "pgid")
        own, parent = (self.tmp / "log.pgid.tool").read_text().split()
        self.assertNotEqual(own, parent)

    def test_limit_only_lowers(self):
        """A larger SDLC_OPENCODE_LIMIT_MS can't lengthen the 25 s limit; an unparseable one is ignored."""
        text = PLUGIN.read_text()
        self.assertIn("const TOOL_LIMIT_MS = 25000", text)
        self.assertIn("lowered > 0 && lowered < ms ? lowered : ms", text)

    def test_idle_returns_at_once_and_logs(self):
        out = self.run_plugin("idle", "idleout", WAIT_MS="2000")
        self.assertTrue(out["returnedUndefined"])
        self.assertLess(out["returnMs"], 200)
        self.assertEqual(self.spawned(), ["idle"])
        self.assertEqual(len(out["warnings"]), 1, out)
        self.assertIn("sdlc idle check: FAILED", out["warnings"][0])

    def test_idle_failure_never_throws(self):
        self.launcher.unlink()
        out = self.run_plugin("idle", WAIT_MS="1000")
        self.assertTrue(out["returnedUndefined"])
        self.assertEqual(len(out["warnings"]), 1, out)
        self.assertIn("zouj-ai-sdlc idle check", out["warnings"][0])


if __name__ == "__main__":
    unittest.main()
