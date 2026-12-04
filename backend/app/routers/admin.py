"""Admin/support endpoints: stats, policy document, human review.

Every endpoint here requires the admin token (X-Admin-Token header, see
app/deps.py). The admin dashboard is not public data: it lists every
refund with the full AI/policy/final decision trail and lets a reviewer
override an outcome."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import models, schemas
from ..database import get_db
from ..deps import require_admin
from ..policy import POLICY_RULES, POLICY_VERSION

router = APIRouter(
    prefix="/api/admin", tags=["admin"],
    dependencies=[Depends(require_admin)],
)


@router.get("/stats", response_model=schemas.StatsOut)
def get_stats(db: Session = Depends(get_db)):
    total = db.query(func.count(models.RefundRequest.id)).scalar() or 0
    approved = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.final_outcome == "approved").scalar() or 0
    denied = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.final_outcome == "denied").scalar() or 0
    escalated = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.final_outcome == "escalated").scalar() or 0
    pending = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.requires_human_review.is_(True),
        models.RefundRequest.status == "pending").scalar() or 0
    openai_calls = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.ai_mode == "openai").scalar() or 0
    gemini_calls = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.ai_mode == "gemini").scalar() or 0
    fallback_calls = db.query(func.count(models.RefundRequest.id)).filter(
        models.RefundRequest.ai_mode == "fallback").scalar() or 0
    flagged = db.query(func.count(models.AuditLog.id)).filter(
        models.AuditLog.action == "prompt_injection_flagged").scalar() or 0
    return schemas.StatsOut(
        total_requests=total,
        approved=approved,
        denied=denied,
        escalated=escalated,
        pending_human_review=pending,
        ai_openai_calls=openai_calls,
        ai_gemini_calls=gemini_calls,
        ai_fallback_calls=fallback_calls,
        injection_attempts_flagged=flagged,
    )


@router.get("/policy", response_model=list[schemas.PolicyRuleOut])
def get_policy():
    """The refund policy as the engine enforces it — same source of truth
    as policy.py, so the document and the code cannot drift apart."""
    return [
        schemas.PolicyRuleOut(
            id=r["id"], title=r["title"],
            description=r["description"], outcome=r["outcome"],
        )
        for r in POLICY_RULES
    ]


@router.get("/policy/version")
def get_policy_version():
    return {"version": POLICY_VERSION}


@router.post("/refunds/{refund_id}/review", response_model=schemas.RefundOut)
def human_review(refund_id: int, payload: schemas.HumanReviewIn, db: Session = Depends(get_db)):
    """Human override for escalated requests. A human decision replaces the
    final outcome and is recorded in the audit log with the reviewer's note.
    The AI recommendation and policy decision stay on the record untouched,
    so the three-way trail remains visible."""
    from .refunds import _audit, _enrich

    refund = db.query(models.RefundRequest).filter(models.RefundRequest.id == refund_id).first()
    if not refund:
        raise HTTPException(status_code=404, detail="Refund request not found")
    if not refund.requires_human_review and refund.status == "decided":
        raise HTTPException(
            status_code=400,
            detail="This request was already decided by the policy engine and does not need human review.",
        )
    if refund.status == "human_reviewed" or refund.human_decision is not None:
        raise HTTPException(
            status_code=400,
            detail="This request was already reviewed by a human and cannot be reviewed again.",
        )
    refund.human_decision = "approved" if payload.decision == "approve" else "denied"
    refund.human_note = payload.note
    refund.final_outcome = refund.human_decision
    refund.status = "human_reviewed"
    refund.requires_human_review = False
    past_tense = {"approve": "approved", "deny": "denied"}[payload.decision]
    _audit(
        db, refund.id, "admin", "human_review",
        f"Human reviewer {past_tense} the request: {payload.note}",
    )
    db.commit()
    db.refresh(refund)
    return _enrich(refund)
