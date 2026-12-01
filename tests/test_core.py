"""0022: the harness-neutral core (lib/sdlc_engine/core/): the port, pattern lists, path resolution, the read and
file rules, and the Claude Code adapter."""

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))

from sdlc_engine.core import errors, model, port  # noqa: E402

CORE = ROOT / "lib" / "sdlc_engine" / "core"


def call(action="read", paths=(), **kw):
    base = dict(
        action=action,
        paths=tuple(model.PathArg(v, r) for v, r in paths),
        content="",
        cwd="/nonexistent-repo",
        project_root="/nonexistent-repo",
        plugin_root="/nonexistent-plugin",
        home="/nonexistent-home",
        path_dirs=(),
        hook="guard-read",
    )
    base.update(kw)
    return model.ToolCall(**base)


class Port(unittest.TestCase):
    """S2 (AC-1): ToolCall, Decision, decide(), the block message."""

    def test_block_message_format(self):
        d = model.Decision.block("G-SEC-04", "guard-files", "'.env' is secret material (.env dotenv).", "use env vars.")
        self.assertFalse(d.allowed)
        self.assertEqual(
            d.message(),
            "BLOCKED [G-SEC-04] by guard-files: '.env' is secret material (.env dotenv).\n"
            "Procedure: use env vars. (details: `sdlc why G-SEC-04`)\n",
        )
        noted = model.Decision.block("G-FAIL-05", "guard-read", "r.", "p.", notes=("zouj-ai-sdlc: can't resolve 'x': y",))
        self.assertTrue(noted.message().startswith("zouj-ai-sdlc: can't resolve 'x': y\nBLOCKED [G-FAIL-05] by guard-read: r.\n"))
        self.assertTrue(model.ALLOW.allowed)
        self.assertEqual(model.ALLOW.message(), "")

    def test_errors_render_as_todays_blocks(self):
        d = port.from_error(errors.ListUnusable("secret-paths"), "guard-files")
        self.assertEqual(d.rule_id, "G-FAIL-06")
        self.assertEqual(
            d.message().splitlines()[0],
            "BLOCKED [G-FAIL-06] by guard-files: the pattern list 'secret-paths' can't be used, so the guard fails closed.",
        )
        self.assertIn("the plugin's own list must exist. (details: `sdlc why G-FAIL-06`)", d.message())
        d = port.from_error(errors.PathUnresolvable("a\nb", "the path contains a newline"), "guard-read")
        self.assertEqual(
            d.message().splitlines()[:3],
            [
                "zouj-ai-sdlc: can't resolve 'a",
                "b': the path contains a newline",
                "BLOCKED [G-FAIL-05] by guard-read: the path 'a",
            ],
        )

    def test_decide_fails_closed_on_a_crash(self):
        def broken(c):
            raise ZeroDivisionError("boom")

        d = port.decide(call(), rules={"read": broken})
        self.assertEqual(d.rule_id, "G-FAIL-05")
        self.assertIn("ZeroDivisionError: boom", d.reason)
        self.assertIn("by guard-read:", d.message())
        self.assertEqual(port.decide(call(action="unknown"), rules={}).rule_id, "G-FAIL-05")

    def test_decide_returns_the_rules_decision(self):
        allow = port.decide(call(), rules={"read": lambda c: model.ALLOW})
        self.assertTrue(allow.allowed)

        def raises_list(c):
            raise errors.ListUnusable("toolchain-paths")

        self.assertEqual(port.decide(call(), rules={"read": raises_list}).rule_id, "G-FAIL-06")

    def test_core_reads_no_harness_shape(self):
        """No module under core/ knows Claude Code's payload or reads the environment (spec R-1)."""
        banned = ("tool_name", "tool_input", "CLAUDE_")
        files = sorted(CORE.rglob("*.py"))
        self.assertTrue(files)
        for f in files:
            tree = ast.parse(f.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    for word in banned:
                        self.assertNotIn(word, node.value, f"{f.name}:{node.lineno}")
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ("environ", "getenv", "environb"), f"{f.name}:{node.lineno}")
                if isinstance(node, ast.Name):
                    self.assertNotIn(node.id, ("environ", "getenv"), f"{f.name}:{node.lineno}")


if __name__ == "__main__":
    unittest.main()
