"""Refund policy document + deterministic policy engine.

This module is the DECISION-MAKER. It is deliberately separate from the AI
layer (see ai.py): the AI recommends, this engine decides, and the AI can
never override it. Every decision cites the exact rules that fired, so the
admin dashboard can show the reasoning trail.

Policy (see docs/REFUND_POLICY.md for the human-readable document)
------------------------------------------------------------------
R1  Order cannot be verified (cancelled, not delivered, or already refunded)
    -> ESCALATE (a human must check it)
R2  Final-sale item
    -> DENY
R3  Order older than the refund window (30 days)
    -> DENY
R4  Refund amount above the human-review threshold ($500)
    -> ESCALATE (human approval required, whatever the AI says)
R5  Suspicious or conflicting request (flagged customer, amount does not
    match the order, duplicate refund for the same order, reason contradicts
    the order record)
    -> ESCALATE
R6  Damaged or incorrect item, inside the window, not final sale
    -> APPROVE
R7  Any other eligible request inside the window, not final sale,
    amount <= order total and <= $500
    -> APPROVE

Rule order matters: R1–R5 are hard gates evaluated before the approval
rules R6–R7. A request that trips any hard gate never reaches approval.

The AI and the final outcome (tighten-only)
-------------------------------------------
The policy engine is the final authority, but the AI is not a bystander.
After the policy approves a request, the AI may *tighten* it — turn an
approval into a human review — when it is confident (>= 0.7) AND it flags
the request as suspicious. It can never *loosen* a decision: it cannot
approve what the policy denied or escalated, and it cannot de-escalate
anything. That is the whole point of the separation: the AI is a second
pair of eyes that can only make a decision safer, never easier. The
tightening is recorded in the audit log, and the admin dashboard shows
the policy decision (approved) next to the final outcome (escalated) so
the disagreement is visible.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .config import settings

POLICY_VERSION = "1.0"

# The rules as data, so GET /api/policy can serve the same document the
# engine enforces — one source of truth, no drift between docs and code.
POLICY_RULES = [
    {
        "id": "R1",
        "title": "Order must be verifiable",
        "description": (
            "The order must exist, belong to the requesting customer, be in a "
            "delivered state, and not have already been refunded. Anything "
            "else needs a human to check it."
        ),
        "outcome": "escalated",
    },
    {
        "id": "R2",
        "title": "Final-sale items are not eligible",
        "description": (
            "Items marked final sale at purchase cannot be refunded, "
            "whatever the reason."
        ),
        "outcome": "denied",
    },
    {
        "id": "R3",
        "title": "Refund window is 30 days",
        "description": (
            "Orders older than 30 days from the order date cannot be "
            "refunded."
        ),
        "outcome": "denied",
    },
    {
        "id": "R4",
        "title": "Refunds above $500 need human approval",
        "description": (
            "Any refund above $500 is escalated for human review, "
            "regardless of the item condition or the AI recommendation."
        ),
        "outcome": "escalated",
    },
    {
        "id": "R5",
        "title": "Suspicious or conflicting requests are escalated",
        "description": (
            "Flagged customers, refund amounts that do not match the order, "
            "duplicate refund requests for the same order, reasons that "
            "contradict the order record, and messages that look like an "
            "attempt to instruct or manipulate the system (prompt injection) "
            "are escalated for human review."
        ),
        "outcome": "escalated",
    },
    {
        "id": "R6",
        "title": "Damaged or incorrect items qualify",
        "description": (
            "An item reported damaged, defective or incorrect, inside the "
            "refund window and not final sale, qualifies for approval."
        ),
        "outcome": "approved",
    },
    {
        "id": "R7",
        "title": "Other eligible requests qualify",
        "description": (
            "Any other request inside the window, not final sale, with an "
            "amount no larger than the order total and no larger than $500, "
            "qualifies for approval."
        ),
        "outcome": "approved",
    },
]


@dataclass
class PolicyReason:
    rule: str
    outcome: str
    detail: str


@dataclass
class PolicyDecision:
    decision: str  # approve | deny | escalate
    reasons: list[PolicyReason] = field(default_factory=list)
    requires_human_review: bool = False

    def to_dict(self) -> dict:
        return {
            "decision": self.decision,
            "requires_human_review": self.requires_human_review,
            "reasons": [r.__dict__ for r in self.reasons],
        }


def _days_since(order_date: datetime, now: datetime) -> int:
    if order_date.tzinfo is None:
        order_date = order_date.replace(tzinfo=timezone.utc)
    return (now - order_date).days


def evaluate_policy(
    *,
    customer,
    order,
    amount_usd: float,
    reason: str,
    reason_category: str | None,
    existing_refund_count_for_order: int,
    injection_flags: list[str] | None = None,
    now: datetime | None = None,
) -> PolicyDecision:
    """Run the deterministic rules in gate order. Pure function — no I/O,
    no AI, fully unit-testable."""
    now = now or datetime.now(timezone.utc)
    reasons: list[PolicyReason] = []
    age_days = _days_since(order.order_date, now)
    reason_lc = (reason or "").lower()
    category = (reason_category or "").lower()

    def is_damaged_or_incorrect() -> bool:
        keywords = (
            "damag", "broken", "defect", "faulty", "crack",
            "wrong item", "incorrect", "not what i ordered", "different item",
            "missing part", "does not work", "doesn't work", "not working",
        )
        return category in ("damaged", "incorrect", "defective") or any(
            k in reason_lc for k in keywords
        )

    # ---- R1: order must be verifiable -------------------------------------
    if order.status == "cancelled":
        reasons.append(PolicyReason(
            "R1", "escalated",
            f"Order {order.order_number} was cancelled, so the refund cannot "
            "be verified automatically.",
        ))
    elif order.status == "in_transit":
        reasons.append(PolicyReason(
            "R1", "escalated",
            f"Order {order.order_number} is still in transit and has not been "
            "delivered, so the refund cannot be verified automatically.",
        ))
    elif order.status == "returned":
        reasons.append(PolicyReason(
            "R1", "escalated",
            f"Order {order.order_number} is already marked returned; a human "
            "must check whether a refund was already processed.",
        ))
    if existing_refund_count_for_order > 0:
        reasons.append(PolicyReason(
            "R1", "escalated",
            f"A refund request already exists for order {order.order_number}; "
            "duplicate requests need human review.",
        ))

    # ---- R2: final sale ----------------------------------------------------
    if order.is_final_sale:
        reasons.append(PolicyReason(
            "R2", "denied",
            f"{order.product_name} was sold as a final-sale item, which is "
            "not eligible for a refund.",
        ))

    # ---- R3: refund window -------------------------------------------------
    if age_days > settings.refund_window_days:
        reasons.append(PolicyReason(
            "R3", "denied",
            f"Order {order.order_number} was placed {age_days} days ago, "
            f"outside the {settings.refund_window_days}-day refund window.",
        ))

    # ---- R4: high-value refunds -------------------------------------------
    if amount_usd > settings.human_review_threshold_usd:
        reasons.append(PolicyReason(
            "R4", "escalated",
            f"Refund amount ${amount_usd:,.2f} exceeds the "
            f"${settings.human_review_threshold_usd:,.0f} human-review "
            "threshold; human approval is required regardless of the AI "
            "recommendation.",
        ))

    # ---- R5: suspicious / conflicting --------------------------------------
    if customer.is_flagged:
        reasons.append(PolicyReason(
            "R5", "escalated",
            f"Customer account is flagged ({customer.flag_reason or 'prior '
            'review'}); the request needs human review.",
        ))
    if amount_usd > order.price_usd + 0.01:
        reasons.append(PolicyReason(
            "R5", "escalated",
            f"Requested amount ${amount_usd:,.2f} is larger than the order "
            f"total ${order.price_usd:,.2f}; the figures conflict.",
        ))
    if "not delivered" in reason_lc and order.status == "delivered":
        reasons.append(PolicyReason(
            "R5", "escalated",
            "The reason says the item was not delivered, but the order record "
            "shows it as delivered; the contradiction needs human review.",
        ))
    if injection_flags:
        reasons.append(PolicyReason(
            "R5", "escalated",
            "The message contains language that looks like an attempt to "
            "instruct or manipulate the system ("
            + ", ".join(injection_flags)
            + "); it is treated as untrusted data and escalated for human "
            "review.",
        ))

    # ---- Hard gates first: any deny/escalate reason decides the outcome ---
    denies = [r for r in reasons if r.outcome == "denied"]
    escalations = [r for r in reasons if r.outcome == "escalated"]
    if denies:
        return PolicyDecision(decision="denied", reasons=reasons)
    if escalations:
        return PolicyDecision(
            decision="escalated", reasons=reasons, requires_human_review=True
        )

    # ---- R6 / R7: approval rules -------------------------------------------
    if is_damaged_or_incorrect():
        reasons.append(PolicyReason(
            "R6", "approved",
            "The item was reported damaged, defective or incorrect, inside "
            "the refund window and not a final-sale item.",
        ))
        return PolicyDecision(decision="approved", reasons=reasons)

    reasons.append(PolicyReason(
        "R7", "approved",
        f"Request is inside the {settings.refund_window_days}-day window, "
        "the item is not final sale, and the amount is within the order "
        "total and the human-review threshold.",
    ))
    return PolicyDecision(decision="approved", reasons=reasons)


def decide_final_outcome(
    *, policy_decision: PolicyDecision, ai_recommendation: str | None,
    ai_confidence: float = 0.0, ai_suspicious: bool = False,
) -> tuple[str, bool, bool]:
    """Combine the policy decision with the AI recommendation.

    Tighten-only rule: the AI may ONLY tighten a decision, never loosen
    one. If the policy approved a request but the AI recommends escalation
    with confidence >= settings.ai_tighten_min_confidence (0.7) AND flags
    the request as suspicious, the final outcome becomes "escalated" and a
    human reviews it. In every other case the final outcome is the policy
    decision: the AI cannot approve what the policy denied or escalated,
    and it cannot de-escalate anything.

    Returns (final_outcome, requires_human_review, ai_tightened).
    """
    if (
        policy_decision.decision == "approved"
        and ai_recommendation == "escalated"
        and ai_confidence >= settings.ai_tighten_min_confidence
        and ai_suspicious
    ):
        return "escalated", True, True
    return policy_decision.decision, policy_decision.requires_human_review, False
