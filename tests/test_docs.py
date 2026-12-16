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


if __name__ == "__main__":
    unittest.main()
