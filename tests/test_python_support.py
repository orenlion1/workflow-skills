"""Check the support-date rule with fixed dates (no network)."""
from datetime import date
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_python_support", ROOT / "scripts/check-python-support.py")
support = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(support)


class PythonSupportTests(unittest.TestCase):
    def test_fails_from_ninety_days_before_the_end_of_life(self):
        releases = {"metadata": {"3.11": {"end-of-life": date(2027, 10, 1)}}}
        for today, expected in ((date(2027, 7, 2), True), (date(2027, 7, 3), False),
                                (date(2028, 1, 1), False)):
            with self.subTest(today=today):
                supported, message = support.check(releases, "3.11", today)
                self.assertEqual(supported, expected)
                self.assertIn("2027-10-01", message)

    def test_missing_or_malformed_dates_are_errors(self):
        for releases in ({}, {"metadata": {}}, {"metadata": {"3.11": {}}},
                         {"metadata": {"3.11": {"end-of-life": "2027-10"}}}):
            with self.subTest(releases=releases), self.assertRaises((KeyError, ValueError)):
                support.check(releases, "3.11", date(2027, 1, 1))

    def test_reads_the_minimum_from_the_validation_workflow(self):
        workflow = (ROOT / ".github/workflows/validate.yml").read_text()
        self.assertRegex(support.minimum_python(workflow), r"^3\.\d+$")


if __name__ == "__main__":
    unittest.main()
