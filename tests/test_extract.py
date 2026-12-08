import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from testgen.extract import extract_api, extract_api_from_path

EXAMPLES = Path(__file__).parent.parent / "examples"


class TestExtract(unittest.TestCase):
    def test_billing_surface(self):
        surface = extract_api_from_path(EXAMPLES / "billing.py")
        self.assertEqual(surface.module_name, "billing")
        self.assertIn("prorate", surface.functions)
        self.assertIn("create_subscription", surface.functions)
        account = surface.classes["BillingAccount"]
        self.assertIn("apply_payment_event", account.methods)
        self.assertIn("charge", account.methods)
        self.assertNotIn("process_payment", account.methods)

    def test_private_names_are_not_surface(self):
        surface = extract_api("def _helper():\n    pass\n\ndef public():\n    pass\n")
        self.assertNotIn("_helper", surface.functions)
        self.assertIn("public", surface.functions)


if __name__ == "__main__":
    unittest.main()
