"""Example module under test: subscription billing primitives.

A small, real module in the shape of the production billing
integrations (subscription and payment events over REST). It exists so
the generation -> validation -> triage pipeline has genuine code to
work against.
"""

from __future__ import annotations


def create_subscription(account_id: str, plan: str) -> dict:
    """Create an active subscription record for an account."""
    return {"account_id": account_id, "plan": plan, "status": "active"}


def cancel_subscription(subscription: dict) -> dict:
    """Return a copy of the subscription with status 'cancelled'."""
    cancelled = dict(subscription)
    cancelled["status"] = "cancelled"
    return cancelled


def prorate(amount_cents: int, days_used: int, cycle_days: int) -> int:
    """Prorated charge for a partial cycle, in cents (floor)."""
    if cycle_days <= 0:
        raise ValueError("cycle_days must be positive")
    return amount_cents * days_used // cycle_days


class BillingAccount:
    """An account's outstanding balance and payment-event handling."""

    def __init__(self, account_id: str, balance_cents: int = 0) -> None:
        self.account_id = account_id
        self.balance_cents = balance_cents

    def charge(self, amount_cents: int) -> int:
        """Add a charge; returns the new balance."""
        self.balance_cents += amount_cents
        return self.balance_cents

    def refund(self, amount_cents: int) -> int:
        """Refund against the balance; returns the new balance."""
        self.balance_cents -= amount_cents
        return self.balance_cents

    def apply_payment_event(self, event: dict) -> str:
        """Apply a payment event (e.g. from a billing webhook).

        'payment_succeeded' reduces the balance by the event amount and
        returns 'applied'; anything else returns 'ignored'.
        """
        if event.get("type") == "payment_succeeded":
            self.balance_cents -= int(event.get("amount_cents", 0))
            return "applied"
        return "ignored"
