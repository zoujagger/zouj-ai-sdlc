"""Documentation assertions for the harness boundary and its approved migration sequence."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class HarnessAdapterDocs(unittest.TestCase):
    def test_harness_adapter_boundary_and_sequence(self):
        architecture = (ROOT / "docs" / "architecture.md").read_text()
        roadmap = (ROOT / "docs" / "roadmap.md").read_text()

        self.assertIn("HarnessAdapter", architecture)
        self.assertIn("AgentAdapter", architecture)
        self.assertIn("persona", architecture.lower())
        self.assertIn("provider", architecture.lower())
        self.assertIn("cli.py", architecture)
        self.assertIn("Claude-facing", architecture)

        self.assertIn("0031", roadmap)
        self.assertIn("0032", roadmap)
        self.assertIn("0033", roadmap)
        self.assertIn("standalone distribution", roadmap.lower())
        self.assertIn("AGENTS.md", roadmap)
        self.assertIn("bind", roadmap)
        self.assertIn("unbind", roadmap)

    def test_approved_plan_test_targets_are_traceable(self):
        plan = (ROOT / ".aiops" / "0031-harness-adapter-contract-multi-agent-readiness" / "plan.md").read_text()
        targets = (
            ("tests/test_core.py", "test_harness_adapter_alias_and_conformance"),
            ("tests/test_core.py", "test_hook_path_imports"),
            ("tests/test_core.py", "test_tool_mapping_and_unknown_tool"),
            ("tests/test_core.py", "test_capability_modes_fail_closed"),
            ("tests/test_core.py", "test_corpus_through_the_adapter"),
            ("tests/test_core_parity.py", "test_corpus_matches"),
            ("tests/test_docs.py", "test_harness_adapter_boundary_and_sequence"),
        )
        for path, name in targets:
            with self.subTest(path=path, test=name):
                # The approved plan names the parity file without a method; all other proof tests are named directly.
                self.assertIn(path if path.endswith("test_core_parity.py") else f"{path}::", plan)
                source = (ROOT / path).read_text()
                self.assertRegex(source, rf"(?m)^\s+def {name}\(")


if __name__ == "__main__":
    unittest.main()
