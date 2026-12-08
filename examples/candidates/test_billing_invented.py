"""Candidate: the production failure mode, reproduced.

These tests read plausibly — and call an API that does not exist:
``create_invoice`` is not a function in billing.py, and
``BillingAccount`` has no ``process_payment`` method (the real method
is ``apply_payment_event``). Static validation must reject this
candidate and name both invented symbols, without executing it.
"""

from billing import BillingAccount, create_invoice


def test_invoice_flow():
    invoice = create_invoice("acct-9", 2500)
    assert invoice["total_cents"] == 2500


def test_process_payment():
    acct = BillingAccount("acct-9", 2500)
    assert acct.process_payment(2500) == "paid"
