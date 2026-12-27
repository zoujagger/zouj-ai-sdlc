"""0051: the root plugin tree and its one source, `lib/sdlc_engine/resources/` (ADR 0010, F1)."""

import json
import os
import stat
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / "lib" / "sdlc_engine" / "resources"
sys.path.insert(0, str(ROOT / "lib"))

TREE = (".claude-plugin", "hooks", "bin", "skills", "agents", "templates")
EXEMPT = {".claude-plugin/marketplace.json", ".claude-plugin/icon.png"}  # hand-edited until 1.0 (spec R-3)


def tracked(root=ROOT):
    """The tracked files of the root plugin tree, as POSIX paths relative to root."""
    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", *TREE], capture_output=True, check=True)
    return sorted(p for p in out.stdout.decode().split("\0") if p)


def rendered():
    """{path: bytes} the canonical sources under resources/ render for Claude Code (skills/<portable>, agents/*)."""
    from sdlc_engine import canonical

    return canonical.generated(RESOURCES, canonical.load_mapping(RESOURCES))


def mode(path):
    return 0o755 if os.stat(path).st_mode & (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) else 0o644


class Inventory(unittest.TestCase):
    """S5 (AC-1, open question 1): every root plugin file has exactly one source under resources/."""

    def test_every_root_file_has_one_source(self):
        files = tracked()  # git ls-files; outside a checkout this errors, never skips (test_core.Hygiene)
        gen = rendered()
        problems = []
        for rel in files:
            if rel in EXEMPT:
                continue
            data = (ROOT / rel).read_bytes()
            copy = RESOURCES / rel
            sources = []
            if copy.is_file() and not copy.is_symlink() and copy.read_bytes() == data:
                sources.append("resources")
                if mode(copy) != mode(ROOT / rel):
                    problems.append(f"{rel}: mode {mode(ROOT / rel):o}, its resources/ copy {mode(copy):o}")
            if gen.get(rel) == data:
                sources.append("canonical")
            if len(sources) != 1:
                problems.append(f"{rel}: {len(sources)} sources ({', '.join(sources) or 'none'})")
        self.assertEqual(problems, [])

    def test_agent_schema_packaged(self):
        from sdlc_engine import canonical

        packaged = RESOURCES / "schemas" / "agent.json"
        self.assertTrue(packaged.is_file(), f"{packaged} is missing")
        self.assertEqual(canonical.SCHEMA, packaged)
        self.assertIsInstance(json.loads(packaged.read_text()), dict)
        self.assertIsNotNone(canonical.agent_schema())


if __name__ == "__main__":
    unittest.main()
