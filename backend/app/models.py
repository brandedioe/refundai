"""Database models.

Tables
------
customers      mock CRM profiles
orders         order history belonging to a customer
refund_requests one row per refund request, carrying the full decision trail:
               the AI recommendation, the deterministic policy decision and
               the final outcome — kept as three separate columns on purpose,
               so the admin dashboard can show where they agree and where
               they diverge.
audit_logs     append-only trail of everything that happened to a request
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class Customer(Base):
    __tablename__ = "customers"

    id = Column(Integer, primary_key=True, index=True)
    public_id = Column(String(16), unique=True, index=True, default=lambda: uuid.uuid4().hex[:12])
    name = Column(String(120), nullable=False)
    email = Column(String(160), nullable=False, unique=True)
    country = Column(String(80), nullable=False, default="Nigeria")
    is_flagged = Column(Boolean, nullable=False, default=False)
    flag_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    orders = relationship("Order", back_populates="customer", cascade="all, delete-orphan")
    refund_requests = relationship("RefundRequest", back_populates="customer")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(16), unique=True, index=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    product_name = Column(String(160), nullable=False)
    category = Column(String(80), nullable=False)
    price_usd = Column(Float, nullable=False)
    status = Column(String(32), nullable=False, default="delivered")
    # delivered | in_transit | cancelled | returned
    is_final_sale = Column(Boolean, nullable=False, default=False)
    order_date = Column(DateTime(timezone=True), nullable=False)
    delivered_date = Column(DateTime(timezone=True), nullable=True)

    customer = relationship("Customer", back_populates="orders")
    refund_requests = relationship("RefundRequest", back_populates="order")


class RefundRequest(Base):
    __tablename__ = "refund_requests"

    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String(16), unique=True, index=True, nullable=False)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    amount_usd = Column(Float, nullable=False)
    reason = Column(Text, nullable=False)
    reason_category = Column(String(64), nullable=True)

    # --- the three-way decision trail (kept separate by design) ---
    ai_recommendation = Column(String(16), nullable=True)  # approve | deny | escalate
    ai_reasoning = Column(Text, nullable=True)
    ai_confidence = Column(Float, nullable=True)
    ai_mode = Column(String(16), nullable=True)  # openai | fallback
    ai_flags = Column(JSON, nullable=True)  # e.g. ["prompt_injection_suspected"]

    policy_decision = Column(String(16), nullable=True)  # approve | deny | escalate
    policy_reasons = Column(JSON, nullable=True)  # [{rule, outcome, detail}]

    final_outcome = Column(String(16), nullable=False, default="escalated")
    requires_human_review = Column(Boolean, nullable=False, default=False)
    customer_message = Column(Text, nullable=True)  # AI-drafted reply to the customer
    # True when an OpenAI key was configured but the API call failed, so the
    # request ran on the deterministic fallback. Shown to the customer and
    # recorded in the audit log instead of failing silently.
    openai_unavailable = Column(Boolean, nullable=False, default=False)
    human_decision = Column(String(16), nullable=True)  # approve | deny (admin override)
    human_note = Column(Text, nullable=True)

    status = Column(String(16), nullable=False, default="pending")
    # pending | decided | human_reviewed
    created_at = Column(DateTime(timezone=True), default=_utcnow)
    decided_at = Column(DateTime(timezone=True), nullable=True)

    customer = relationship("Customer", back_populates="refund_requests")
    order = relationship("Order", back_populates="refund_requests")
    audit_logs = relationship("AuditLog", back_populates="refund", cascade="all, delete-orphan")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    refund_id = Column(Integer, ForeignKey("refund_requests.id"), nullable=False)
    actor = Column(String(32), nullable=False)  # system | policy | ai | admin
    action = Column(String(80), nullable=False)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow)

    refund = relationship("RefundRequest", back_populates="audit_logs")
