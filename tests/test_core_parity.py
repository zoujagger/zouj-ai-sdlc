"""0022 S1 (AC-2): guard-read and guard-files give the decisions recorded from their bash versions; 0023 S1 (AC-1) adds
guard-bash, guard-deploy and guard-tests, recorded on `main`'s scripts before any of their rules moved.

tests/fixtures/guard-corpus.json was recorded by `python3 tests/guard_corpus.py --record` against the bash scripts,
before any rule moved to the core. Every entry must give the same exit status and rule id, and the same stderr except
for G-FAIL-02 (the JSON parser's wording changes with the parser, spec R-2; for the three 0023 guards too, 0023 R-11).
A stricter decision is accepted only as an updated entry logged in plan.md's Deviation log (R-8). 0022's 217 entries
stay as they were recorded (`test_0022_entries_unchanged`).
"""

import json
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guard_corpus  # noqa: E402
from helpers import HomeIsolation  # noqa: E402

WORDING_MAY_CHANGE = {"G-FAIL-02"}
RULES = {
    "guard-read": {"G-SEC-03", "G-SEC-06", "G-FAIL-02", "G-FAIL-03", "G-FAIL-05", "G-FAIL-06"},
    "guard-files": {"G-SEC-04", "G-SEC-05", "G-FILE-04", "G-TOOL-01", "G-TOOL-04", "G-FAIL-02", "G-FAIL-05", "G-FAIL-06"},
    "guard-bash": {
        "G-BASH-02", "G-BASH-03", "G-BASH-04", "G-BASH-05", "G-BASH-06", "G-BASH-07", "G-MERGE-03", "G-MERGE-04",
        "G-SEC-03", "G-ENV-01", "G-ENV-03", "G-ENV-04", "G-ENV-05", "G-TEST-01", "G-TEST-02",
        "G-FAIL-02", "G-FAIL-03", "G-FAIL-05", "G-FAIL-06",
    },
    "guard-deploy": {"G-DEPLOY-01", "G-DEPLOY-02", "G-FAIL-02", "G-FAIL-05"},
    "guard-tests": {"G-TEST-01", "G-TEST-02", "G-FAIL-02", "G-FAIL-05", "G-FAIL-06"},
}
CORPUS_0022 = 217  # entries recorded by 0022 S1, kept unchanged ahead of 0023's


class Parity(HomeIsolation, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entries = json.loads(guard_corpus.FIXTURE.read_text())

    def test_corpus_covers_every_rule(self):
        for hook, rules in RULES.items():
            seen = {e["rule"] for e in self.entries if e["hook"] == hook}
            self.assertLessEqual(rules, seen, hook)
            self.assertIn(None, seen, f"{hook}: no allowed case")

    def test_0022_entries_unchanged(self):
        """0023 S1: 0022's entries are kept byte for byte; the new ones are appended after them."""
        rel = guard_corpus.FIXTURE.relative_to(guard_corpus.ROOT).as_posix()
        for ref in ("main", "origin/main"):
            r = subprocess.run(["git", "-C", str(guard_corpus.ROOT), "show", f"{ref}:{rel}"], capture_output=True, text=True)
            if r.returncode == 0:
                break
        else:
            self.skipTest("not a git checkout with main")
        dump = lambda e: json.dumps(e, indent=1, ensure_ascii=False)  # noqa: E731
        theirs = json.loads(r.stdout)[:CORPUS_0022]
        self.assertEqual(len(theirs), CORPUS_0022)
        self.assertEqual([dump(e) for e in self.entries[:CORPUS_0022]], [dump(e) for e in theirs])
        self.assertTrue(all(e["id"][:3].isdigit() for e in theirs))
        self.assertFalse(any(e["id"][:3].isdigit() for e in self.entries[CORPUS_0022:]))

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
