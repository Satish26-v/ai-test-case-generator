import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from testgen.extract import extract_api_from_path
from testgen.generate import CandidateTest
from testgen.triage import CandidateVerdict, TriageReport, triage_candidate
from testgen.validate import ASSERTION_FAILURE, ERROR, INVENTED_API, PASS

EXAMPLES = Path(__file__).parent.parent / "examples"


def verdict(name, outcome, **kwargs):
    return CandidateVerdict(name=name, verdict=outcome, **kwargs)


class TestTriageReport(unittest.TestCase):
    def setUp(self):
        self.report = TriageReport(
            [
                verdict("test_ok", PASS),
                verdict(
                    "test_hallucinated",
                    INVENTED_API,
                    details=["calls 'wire_transfer', which is not in the real API"],
                    invented_symbols=["billing.wire_transfer"],
                ),
                verdict("test_wrong_total", ASSERTION_FAILURE),
                verdict("test_also_ok", PASS),
            ]
        )

    def test_counts_tallies_each_verdict(self):
        self.assertEqual(
            self.report.counts(),
            {PASS: 2, INVENTED_API: 1, ASSERTION_FAILURE: 1},
        )

    def test_accepted_lists_only_passing_candidates_in_order(self):
        self.assertEqual(self.report.accepted(), ["test_ok", "test_also_ok"])

    def test_render_summarises_counts_and_names_invented_symbols(self):
        rendered = self.report.render()
        self.assertIn(
            "Candidates: 4 | PASS: 2 | INVENTED_API: 1 | "
            "ASSERTION_FAILURE: 1 | ERROR: 0",
            rendered,
        )
        self.assertIn("## test_hallucinated — INVENTED_API", rendered)
        self.assertIn("- Invented symbols: billing.wire_transfer", rendered)
        self.assertIn("- calls 'wire_transfer'", rendered)

    def test_empty_report_renders_zeroes_and_accepts_nothing(self):
        report = TriageReport([])
        self.assertEqual(report.counts(), {})
        self.assertEqual(report.accepted(), [])
        self.assertIn("Candidates: 0", report.render())


class TestTriageCandidate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.surface = extract_api_from_path(EXAMPLES / "billing.py")

    def test_invented_api_is_rejected_before_any_dynamic_run(self):
        # A nonexistent module path would fail the dynamic stage, so an
        # INVENTED_API verdict here proves static triage short-circuits:
        # hallucinated candidates never execute against the real code.
        candidate = CandidateTest(
            name="test_invented",
            code="import billing\n\ndef test_x():\n    billing.wire_transfer(1)\n",
        )
        result = triage_candidate(
            candidate, self.surface, EXAMPLES / "does_not_exist.py"
        )
        self.assertEqual(result.verdict, INVENTED_API)
        self.assertEqual(result.invented_symbols, ["billing.wire_transfer"])
        self.assertTrue(result.details)

    def test_broken_candidate_is_an_error_not_an_assertion_failure(self):
        # Statically clean (no invented API) but raises at runtime:
        # that is a generator defect to feed back, not a human-triage
        # assertion disagreement.
        candidate = CandidateTest(
            name="test_broken",
            code="def test_x():\n    raise RuntimeError('boom')\n",
        )
        result = triage_candidate(
            candidate, self.surface, EXAMPLES / "billing.py"
        )
        self.assertEqual(result.verdict, ERROR)
        self.assertEqual(result.invented_symbols, [])


if __name__ == "__main__":
    unittest.main()
