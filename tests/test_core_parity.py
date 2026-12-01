"""0022 S1 (AC-2): guard-read and guard-files give the decisions recorded from their bash versions.

tests/fixtures/guard-corpus.json was recorded by `python3 tests/guard_corpus.py --record` against the bash scripts,
before any rule moved to the core. Every entry must give the same exit status and rule id, and the same stderr except
for G-FAIL-02 (the JSON parser's wording changes with the parser, spec R-2). A stricter decision is accepted only as
an updated entry logged in plan.md's Deviation log (R-8).
"""

import json
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guard_corpus  # noqa: E402

WORDING_MAY_CHANGE = {"G-FAIL-02"}
RULES = {
    "guard-read": {"G-SEC-03", "G-SEC-06", "G-FAIL-02", "G-FAIL-03", "G-FAIL-05", "G-FAIL-06"},
    "guard-files": {"G-SEC-04", "G-SEC-05", "G-FILE-04", "G-TOOL-01", "G-TOOL-04", "G-FAIL-02", "G-FAIL-05", "G-FAIL-06"},
}


class Parity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = json.loads(guard_corpus.FIXTURE.read_text())

    def test_corpus_covers_every_rule(self):
        for hook, rules in RULES.items():
            seen = {e["rule"] for e in self.entries if e["hook"] == hook}
            self.assertLessEqual(rules, seen, hook)
            self.assertIn(None, seen, f"{hook}: no allowed case")

    def test_corpus_matches(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(guard_corpus.run_case, self.entries))
        for e, (rc, rule, err) in zip(self.entries, results):
            with self.subTest(e["id"], hook=e["hook"], payload=e.get("payload") or e.get("raw")):
                self.assertEqual((rc, rule), (e["rc"], e["rule"]), err)
                if e["rule"] not in WORDING_MAY_CHANGE:
                    self.assertEqual(err, e["stderr"])


if __name__ == "__main__":
    unittest.main()
