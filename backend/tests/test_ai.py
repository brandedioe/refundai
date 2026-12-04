"""Unit tests for the AI customer-message verification (fix 3).

The AI drafts the customer message, but no code used to check it against
the outcome. A jailbreak or a model slip could tell a customer "refund
approved" when the policy denied it. verify_customer_message replaces any
contradictory message with the deterministic outcome-matched template.
"""

from app.ai import verify_customer_message


def _reasons(rule):
    return [{"rule": rule, "outcome": "denied", "detail": "test"}]


def test_approval_language_on_a_denied_outcome_is_replaced():
    message, replaced = verify_customer_message(
        "Good news — your refund has been approved and the money will be "
        "returned to your original payment method within 3–5 business days.",
        outcome="denied", policy_reasons=_reasons("R2"), amount_usd=150.0,
    )
    assert replaced is True
    assert "approved" not in message.lower()
    assert "final sale" in message.lower()


def test_bare_approved_on_an_escalated_outcome_is_replaced():
    message, replaced = verify_customer_message(
        "Refund: approved!",
        outcome="escalated", policy_reasons=_reasons("R4"), amount_usd=520.0,
    )
    assert replaced is True
    assert "approved" not in message.lower()
    assert "support team" in message.lower()


def test_polite_denial_passes_through_untouched():
    original = (
        "Thank you for reaching out. Unfortunately this item was sold as "
        "final sale, so it is not eligible for a refund under our policy."
    )
    message, replaced = verify_customer_message(
        original, outcome="denied", policy_reasons=_reasons("R2"), amount_usd=150.0,
    )
    assert replaced is False
    assert message == original


def test_denial_language_on_an_approved_outcome_is_replaced():
    message, replaced = verify_customer_message(
        "Unfortunately we cannot approve a refund for this order.",
        outcome="approved", policy_reasons=[], amount_usd=89.0,
    )
    assert replaced is True
    assert "approved" in message.lower()
    assert "cannot approve" not in message.lower()


def test_clean_approved_message_passes_through_untouched():
    original = (
        "Thank you for your request. Your refund has been approved and will "
        "be returned to your original payment method within 3–5 business days."
    )
    message, replaced = verify_customer_message(
        original, outcome="approved", policy_reasons=[], amount_usd=89.0,
    )
    assert replaced is False
    assert message == original
