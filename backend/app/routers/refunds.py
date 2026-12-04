"""Refund request pipeline.

Order of operations — and why it is this order:
1. Load customer + order, verify the order belongs to the customer.
2. Sanitise the free-text reason and screen it for prompt injection.
   A hit is recorded and forces escalation; it never reaches the LLM
   unflagged and it can never change the outcome.
3. Run the deterministic policy engine (policy.py) — this DECIDES.
4. Run the AI layer (ai.py) — this RECOMMENDS and drafts a reply.
5. Final outcome: the policy decision, unless the AI tightens an approval
   into a human review (tighten-only rule — the AI can never loosen a
   decision). Any AI/policy disagreement is stored visibly for the admin
   dashboard.
6. The AI-drafted customer message is verified against the FINAL outcome
   (a jailbreak or model slip must never tell a customer "approved" when
   the outcome is denied or escalated); a bad message is replaced by the
   deterministic template.
7. Persist the request with the full three-way decision trail + audit log.
   The customer-facing response is a slim model (outcome, reference,
   message only) — the AI reasoning, policy rules and injection flags are
   admin data and never leave the admin endpoints.
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..ai import analyse_refund, verify_customer_message
from ..database import get_db
from ..deps import require_admin
from ..policy import decide_final_outcome, evaluate_policy
from ..security import detect_injection, sanitise_text

router = APIRouter(prefix="/api/refunds", tags=["refunds"])


def _enrich(refund: models.RefundRequest) -> schemas.RefundOut:
    out = schemas.RefundOut.model_validate(refund)
    out.customer_name = refund.customer.name if refund.customer else None
    out.order_number = refund.order.order_number if refund.order else None
    out.product_name = refund.order.product_name if refund.order else None
    return out


def _to_customer_out(refund: models.RefundRequest) -> schemas.RefundCustomerOut:
    """Slim customer view: outcome, reference and message only. The AI
    reasoning, policy rules, injection flags and the AI-vs-policy
    comparison never reach a customer."""
    out = schemas.RefundCustomerOut.model_validate(refund)
    out.customer_name = refund.customer.name if refund.customer else None
    out.order_number = refund.order.order_number if refund.order else None
    out.product_name = refund.order.product_name if refund.order else None
    return out


def _audit(db: Session, refund_id: int, actor: str, action: str, detail: str | None):
    db.add(models.AuditLog(refund_id=refund_id, actor=actor, action=action, detail=detail))


@router.post("", response_model=schemas.RefundCustomerOut, status_code=201)
def create_refund(payload: schemas.RefundCreate, db: Session = Depends(get_db)):
    customer = db.query(models.Customer).filter(models.Customer.id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    order = db.query(models.Order).filter(models.Order.id == payload.order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.customer_id != customer.id:
        raise HTTPException(status_code=400, detail="Order does not belong to this customer")

    reason = sanitise_text(payload.reason)
    injection_flags = detect_injection(reason)

    existing_count = (
        db.query(models.RefundRequest)
        .filter(models.RefundRequest.order_id == order.id)
        .count()
    )

    now = datetime.now(timezone.utc)
    order_date = order.order_date
    if order_date is not None and order_date.tzinfo is None:
        # SQLite does not store timezone info; treat stored times as UTC.
        order_date = order_date.replace(tzinfo=timezone.utc)
    age_days = (now - order_date).days if order_date else 0

    # 1) Policy decides.
    policy = evaluate_policy(
        customer=customer,
        order=order,
        amount_usd=payload.amount_usd,
        reason=reason,
        reason_category=payload.reason_category,
        existing_refund_count_for_order=existing_count,
        injection_flags=injection_flags,
        now=now,
    )
    # 2) AI recommends (and drafts a customer reply for the final outcome).
    ai = analyse_refund(
        reason=reason,
        reason_category=payload.reason_category,
        amount_usd=payload.amount_usd,
        order_price=order.price_usd,
        product_name=order.product_name,
        is_final_sale=order.is_final_sale,
        age_days=age_days,
        is_flagged=customer.is_flagged,
        policy_decision=policy.decision,
        policy_reasons=[r.__dict__ for r in policy.reasons],
        injection_flags=injection_flags,
    )
    # 3) Final outcome: the policy decision, unless the AI tightens an
    #    approval into a human review (tighten-only — never the reverse).
    final_outcome, needs_human, ai_tightened = decide_final_outcome(
        policy_decision=policy,
        ai_recommendation=ai.recommendation,
        ai_confidence=ai.confidence,
        ai_suspicious=ai.suspicious,
    )

    # 4) The customer message must match the FINAL outcome, not just the
    #    policy decision the AI was drafting for. A contradictory message
    #    is replaced by the deterministic template.
    customer_message, message_replaced = verify_customer_message(
        ai.customer_message, outcome=final_outcome,
        policy_reasons=[r.__dict__ for r in policy.reasons],
        amount_usd=payload.amount_usd,
    )

    # The reference is derived from the row id, never from a row count:
    # a count can collide under concurrency or after deletions, an id
    # cannot. The placeholder is unique per request and is replaced
    # before anything is committed. (It must fit the 16-char reference
    # column — "RF-" plus 12 hex chars is 15.)
    refund = models.RefundRequest(
        reference=f"RF-{uuid.uuid4().hex[:12]}",
        customer_id=customer.id,
        order_id=order.id,
        amount_usd=payload.amount_usd,
        reason=reason,
        reason_category=payload.reason_category,
        ai_recommendation=ai.recommendation,
        ai_reasoning=ai.reasoning,
        ai_confidence=ai.confidence,
        ai_mode=ai.mode,
        ai_flags=list(set(ai.flags) | set(injection_flags)),
        policy_decision=policy.decision,
        policy_reasons=[r.__dict__ for r in policy.reasons],
        final_outcome=final_outcome,
        requires_human_review=needs_human,
        customer_message=customer_message,
        # The column predates the Gemini provider; it means "the
        # configured AI provider was unavailable and the fallback ran".
        openai_unavailable=ai.openai_failed or ai.gemini_failed,
        status="pending" if needs_human else "decided",
        decided_at=now,
    )
    db.add(refund)
    db.flush()  # assigns refund.id
    reference = f"RF-{refund.id:04d}"
    refund.reference = reference

    _audit(db, refund.id, "system", "request_received",
           f"Refund request {reference} received for order {order.order_number} (${payload.amount_usd:,.2f}).")
    if ai.openai_failed or ai.gemini_failed:
        provider = "OpenAI" if ai.openai_failed else "Gemini"
        provider_error = ai.openai_error or ai.gemini_error
        _audit(db, refund.id, "ai", f"{provider.lower()}_unavailable",
               f"{provider} call failed (" + (provider_error or "unknown error")
               + "); the deterministic fallback was used and the request is "
               "labelled as such instead of failing silently.")
    if injection_flags:
        _audit(db, refund.id, "ai", "prompt_injection_flagged",
               "Injection patterns detected in the customer message: " + ", ".join(injection_flags)
               + ". The request was escalated for human review; the flagged text was treated as untrusted data.")
    _audit(db, refund.id, "ai", "ai_recommendation",
           f"AI ({ai.mode}) recommended '{ai.recommendation}' (confidence {ai.confidence:.2f}): {ai.reasoning}")
    for r in policy.reasons:
        _audit(db, refund.id, "policy", f"policy_rule_{r.rule}",
               f"{r.rule} -> {r.outcome}: {r.detail}")
    if ai_tightened:
        _audit(db, refund.id, "ai", "ai_tightened_decision",
               f"AI recommended 'escalated' (confidence {ai.confidence:.2f}, "
               "flagged as suspicious) on a request the policy approved. "
               "Tighten-only rule: the approval became an escalation for "
               "human review. The AI cannot loosen a decision.")
    if message_replaced:
        _audit(db, refund.id, "ai", "customer_message_corrected",
               "The AI-drafted customer message contradicted the final "
               f"outcome ('{final_outcome}'); it was replaced by the "
               "deterministic outcome-matched template.")
    _audit(db, refund.id, "policy", "final_outcome",
           f"Final outcome '{final_outcome}' from the policy engine. "
           + ("AI agreed with the policy." if ai.recommendation == policy.decision
              else f"AI recommended '{ai.recommendation}' — policy decision stands."))

    db.commit()
    db.refresh(refund)
    return _to_customer_out(refund)


@router.get("", response_model=list[schemas.RefundOut],
             dependencies=[Depends(require_admin)])
def list_refunds(
    outcome: str | None = None,
    customer_id: int | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """Admin read: the full decision trail. Requires the admin token —
    the three-way split (AI recommendation / policy decision / final
    outcome) is admin data, not customer data."""
    q = db.query(models.RefundRequest).order_by(models.RefundRequest.created_at.desc())
    if outcome:
        q = q.filter(models.RefundRequest.final_outcome == outcome)
    if customer_id:
        q = q.filter(models.RefundRequest.customer_id == customer_id)
    return [_enrich(r) for r in q.limit(limit).all()]


@router.get("/{refund_id}", response_model=schemas.RefundOut,
            dependencies=[Depends(require_admin)])
def get_refund(refund_id: int, db: Session = Depends(get_db)):
    refund = db.query(models.RefundRequest).filter(models.RefundRequest.id == refund_id).first()
    if not refund:
        raise HTTPException(status_code=404, detail="Refund request not found")
    return _enrich(refund)


@router.get("/{refund_id}/audit", response_model=list[schemas.AuditLogOut],
            dependencies=[Depends(require_admin)])
def get_refund_audit(refund_id: int, db: Session = Depends(get_db)):
    refund = db.query(models.RefundRequest).filter(models.RefundRequest.id == refund_id).first()
    if not refund:
        raise HTTPException(status_code=404, detail="Refund request not found")
    logs = (
        db.query(models.AuditLog)
        .filter(models.AuditLog.refund_id == refund_id)
        .order_by(models.AuditLog.created_at.asc())
        .all()
    )
    return logs
