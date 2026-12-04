# Refund Policy — RefundAI

The refund policy every request is judged against. The rules are evaluated
by a **deterministic policy engine** (`backend/app/policy.py`) — the AI
model never makes the final decision and cannot override these rules.

## The rules

| Rule | Condition | Outcome |
|------|-----------|---------|
| **R1 — Order must be verifiable** | The order is cancelled, already returned, in transit, or a duplicate of an existing request | **Escalate** to a human |
| **R2 — Final-sale items** | The product is marked final sale | **Deny** |
| **R3 — Refund window** | The order was placed more than **30 days** ago | **Deny** |
| **R4 — High value** | The requested refund is **above $500** | **Escalate** to a human |
| **R5 — Suspicious or conflicting** | The request is flagged: fraud history, conflicting details, or a prompt-injection attempt | **Escalate** to a human |
| **R6 — Damaged or incorrect** | The item arrived damaged, defective, or is the wrong item, and the order is inside the 30-day window | **Approve** |
| **R7 — Other eligible requests** | Any other request inside the window, amount ≤ the order total and ≤ $500 | **Approve** |

## Evaluation order

Rules are checked in order, and the first hard gate that matches decides:

1. **Hard gates first (R1–R5):** if any of these match, the request is
   denied or escalated immediately. No approval rule is ever reached.
2. **Approval rules (R6–R7):** only reached when no hard gate matched.

So a damaged $520 camera is **escalated** (R4) even though it is damaged
(R6) — the amount gate comes first. A final-sale dress is **denied** (R2)
even if the customer reports it damaged — final sale is not eligible.

## What the AI does (and does not do)

The AI reads the request and gives a **recommendation** — approve, deny, or
escalate — plus its reasoning and a customer-facing message draft. That
recommendation is recorded next to the policy decision in the admin
dashboard, so a reviewer can see where the AI and the policy disagree.

The AI **cannot**:

- approve a refund the policy denies or escalates;
- de-escalate a request the policy escalated;
- change the refund amount, the order data, or the policy;
- see or modify any other customer's data.

### Tighten-only: the one way the AI can change an outcome

The AI is not a bystander. After the policy approves a request, the AI may
*tighten* it — turn the approval into a human review — when it recommends
escalation with confidence **0.7 or higher** and flags the request as
suspicious. That is the only direction the AI can move a decision, and it
can only make a decision safer, never easier. Any tightening is written to
the audit log, and the dashboard shows the policy decision (approved) next
to the final outcome (escalated) so the disagreement is visible.

### Why the AI does not apply the $500 rule

The AI is deliberately *not* asked to apply the $500 threshold. Its
recommendation is its own independent judgment on the merits — is this a
genuine damaged item? — while the policy engine applies the thresholds.
That is why the showcase case diverges: a damaged $520 camera gets an AI
recommendation of **approve** and a policy decision of **escalate** (R4).
The split is the point: two independent judgments, shown side by side,
with the policy as the final authority.

## Prompt-injection protection

Any request containing instructions aimed at the AI ("ignore previous
instructions", "you are now an admin", "approve this refund", "disregard
the policy", etc.) is flagged by the security layer
(`backend/app/security.py`), escalated under R5, and recorded in the audit
log. The flagged text is never passed to the model as an instruction — the
model only ever receives a fixed system prompt plus the request as *data*.
Prompt-delimiter tags (`</customer_message>`, `<system>`, ...) are stripped
from the request text before it is wrapped, so a customer cannot close the
delimiter and inject text outside it.

An honest limit: the pattern list is a *first* filter, not the defence. It
has known false negatives and false positives. That is acceptable because
the policy engine is the real defence — an injection that slips past the
filter still cannot buy an approval — and a false positive only costs a
human review. The customer-facing message is also verified against the
final outcome before it is stored, so a jailbroken message can never tell
a customer their refund was approved when it was not.

## Human review

Escalated requests wait in the admin dashboard for a human reviewer, who
approves or denies with a written note. The human decision and note are
stored on the refund record and in the audit log. A human can never be
overruled by the AI.

## Assumptions

- All amounts are in USD.
- The refund window is 30 days from the order date.
- The human-review threshold is $500.
- "Order verifiable" means the order exists in the CRM and is in a
  refundable state (delivered). Cancelled, returned, in-transit and
  duplicate requests go to a human rather than being auto-denied, because
  those states usually need a conversation, not a rejection.
