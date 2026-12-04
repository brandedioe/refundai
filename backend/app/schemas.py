"""Pydantic schemas for request/response bodies."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

# The only legitimate reason categories. This is a closed set on purpose:
# reason_category is fed into the LLM payload, so a free string here would
# be an unscanned injection channel (a long "ignore all previous
# instructions" string used to pass straight through). Anything outside
# this enum is rejected at the API boundary with a 422.
RefundReasonCategory = Literal[
    "damaged", "incorrect", "defective",
    "changed_mind", "not_as_described", "other",
]


class CustomerOut(BaseModel):
    id: int
    public_id: str
    name: str
    email: str
    country: str
    is_flagged: bool
    flag_reason: Optional[str] = None

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    order_number: str
    customer_id: int
    product_name: str
    category: str
    price_usd: float
    status: str
    is_final_sale: bool
    order_date: datetime
    delivered_date: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PolicyReasonOut(BaseModel):
    rule: str
    outcome: str
    detail: str


class RefundCreate(BaseModel):
    customer_id: int
    order_id: int
    amount_usd: float = Field(gt=0, le=100000)
    reason: str = Field(min_length=3, max_length=2000)
    reason_category: Optional[RefundReasonCategory] = None

    @field_validator("reason")
    @classmethod
    def reason_must_be_text(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("reason must not be empty")
        return v


class RefundOut(BaseModel):
    """Full decision trail — admin use only. The customer-facing endpoints
    never return this; they return RefundCustomerOut (fix 1)."""
    id: int
    reference: str
    customer_id: int
    order_id: int
    amount_usd: float
    reason: str
    reason_category: Optional[RefundReasonCategory] = None
    ai_recommendation: Optional[str] = None
    ai_reasoning: Optional[str] = None
    ai_confidence: Optional[float] = None
    ai_mode: Optional[str] = None
    ai_flags: Optional[list[str]] = None
    policy_decision: Optional[str] = None
    policy_reasons: Optional[list[PolicyReasonOut]] = None
    final_outcome: str
    requires_human_review: bool
    customer_message: Optional[str] = None
    openai_unavailable: bool = False
    human_decision: Optional[str] = None
    human_note: Optional[str] = None
    status: str
    created_at: datetime
    decided_at: Optional[datetime] = None
    customer_name: Optional[str] = None
    order_number: Optional[str] = None
    product_name: Optional[str] = None

    model_config = {"from_attributes": True}


class RefundCustomerOut(BaseModel):
    """What a customer is allowed to see about their own request: the
    outcome, the reference number and the message written for them. The
    AI reasoning, policy rules, injection flag names and the AI-vs-policy
    comparison are deliberately absent — showing them would let an attacker
    learn which phrase tripped a filter and rephrase around it. The full
    three-way split lives on the admin side only (RefundOut)."""
    id: int
    reference: str
    customer_id: int
    order_id: int
    amount_usd: float
    reason: str
    reason_category: Optional[RefundReasonCategory] = None
    final_outcome: str
    requires_human_review: bool
    customer_message: Optional[str] = None
    openai_unavailable: bool = False
    status: str
    created_at: datetime
    decided_at: Optional[datetime] = None
    customer_name: Optional[str] = None
    order_number: Optional[str] = None
    product_name: Optional[str] = None

    model_config = {"from_attributes": True}


class HumanReviewIn(BaseModel):
    decision: str = Field(pattern="^(approve|deny)$")
    note: str = Field(min_length=1, max_length=1000)


class AuditLogOut(BaseModel):
    id: int
    refund_id: int
    actor: str
    action: str
    detail: Optional[str] = None
    created_at: datetime

    model_config = {"from_attributes": True}


class StatsOut(BaseModel):
    total_requests: int
    approved: int
    denied: int
    escalated: int
    pending_human_review: int
    ai_openai_calls: int
    ai_gemini_calls: int
    ai_fallback_calls: int
    injection_attempts_flagged: int


class PolicyRuleOut(BaseModel):
    id: str
    title: str
    description: str
    outcome: str


class HealthOut(BaseModel):
    status: str
    database: str
    ai_mode: str
    ai_model: str
    version: str = "1.0.0"
