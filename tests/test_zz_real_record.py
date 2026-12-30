"""0053 S1 (contract 16): discovery sorts modules by name, so this one runs last and compares the developer's real
engines record with the snapshot `helpers` took before the first test."""

import unittest

import helpers


class RealRecord(unittest.TestCase):
    def test_unchanged_by_the_run(self):
        self.assertFalse(helpers.real_record_changed(), f"the suite changed {helpers.REAL_RECORD_PATH}")


if __name__ == "__main__":
    unittest.main()
