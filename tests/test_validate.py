import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from testgen.extract import extract_api_from_path
from testgen.generate import CandidateTest, FixtureGenerator
from testgen.triage import triage_all
from testgen.validate import INVENTED_API, validate_static

EXAMPLES = Path(__file__).parent.parent / "examples"
CANDIDATES = EXAMPLES / "candidates"


class TestStaticValidation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.surface = extract_api_from_path(EXAMPLES / "billing.py")
        cls.by_name = {
            c.name: c
            for c in FixtureGenerator(CANDIDATES).generate(cls.surface, "")
        }

    def test_invented_candidate_names_both_symbols(self):
        findings = validate_static(self.by_name["test_billing_invented"], self.surface)
        symbols = {f.symbol for f in findings}
        self.assertIn("create_invoice", symbols)
        self.assertIn("BillingAccount.process_payment", symbols)

    def test_valid_candidate_is_statically_clean(self):
        findings = validate_static(self.by_name["test_billing_valid"], self.surface)
        self.assertEqual(findings, [])

    def test_module_attribute_invention_is_caught(self):
        candidate = CandidateTest(
            name="adhoc",
            code="import billing\n\ndef test_x():\n    billing.wire_transfer(1)\n",
        )
        findings = validate_static(candidate, self.surface)
        self.assertEqual([f.symbol for f in findings], ["billing.wire_transfer"])


class TestEndToEndTriage(unittest.TestCase):
    def test_fixture_verdicts(self):
        surface = extract_api_from_path(EXAMPLES / "billing.py")
        candidates = FixtureGenerator(CANDIDATES).generate(surface, "")
        report = triage_all(candidates, surface, EXAMPLES / "billing.py")
        verdicts = {v.name: v.verdict for v in report.verdicts}
        self.assertEqual(verdicts["test_billing_valid"], "PASS")
        self.assertEqual(verdicts["test_billing_invented"], INVENTED_API)
        self.assertEqual(verdicts["test_billing_wrong_assertion"], "ASSERTION_FAILURE")
        self.assertEqual(report.accepted(), ["test_billing_valid"])


if __name__ == "__main__":
    unittest.main()
