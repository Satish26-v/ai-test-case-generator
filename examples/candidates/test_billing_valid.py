"""Candidate: valid generated tests — real API, correct assertions."""

from billing import (
    BillingAccount,
    cancel_subscription,
    create_subscription,
    prorate,
)


def test_prorate_half_cycle():
    assert prorate(1000, 15, 30) == 500


def test_charge_and_refund():
    acct = BillingAccount("acct-1", 0)
    assert acct.charge(2500) == 2500
    assert acct.refund(500) == 2000


def test_payment_event_applies():
    acct = BillingAccount("acct-2", 1200)
    result = acct.apply_payment_event(
        {"type": "payment_succeeded", "amount_cents": 1200}
    )
    assert result == "applied"
    assert acct.balance_cents == 0


def test_unknown_event_is_ignored():
    acct = BillingAccount("acct-3", 700)
    assert acct.apply_payment_event({"type": "invoice_created"}) == "ignored"
    assert acct.balance_cents == 700


def test_subscription_lifecycle():
    sub = create_subscription("acct-1", "pro")
    assert sub["status"] == "active"
    assert cancel_subscription(sub)["status"] == "cancelled"
