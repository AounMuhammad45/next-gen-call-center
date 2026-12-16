from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, TimestampMixin, generate_uuid


class SubscriptionPlan(Base, TimestampMixin):
    __tablename__ = "subscription_plans"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(50), unique=True, nullable=False, index=True)
    # STARTER, BUSINESS, ENTERPRISE, or custom codes
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    monthly_price = Column(Numeric(10, 2), nullable=False, default=0)
    yearly_price = Column(Numeric(10, 2), nullable=False, default=0)
    max_agents = Column(Integer, nullable=False, default=5)
    max_campaigns = Column(Integer, nullable=False, default=10)
    max_supervisors = Column(Integer, nullable=False, default=2)
    features = Column(JSON, nullable=False, default=dict)
    # e.g. {"inbound": true, "outbound": true, "predictive": true, "custom_branding": true, "advanced_reports": true}
    is_active = Column(Boolean, default=True, nullable=False)
    is_custom = Column(Boolean, default=False, nullable=False)


class Subscription(Base, TenantScopedMixin):
    __tablename__ = "subscriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    plan_id = Column(String(36), ForeignKey("subscription_plans.id"), nullable=False, index=True)
    billing_cycle = Column(String(20), nullable=False, default="monthly")  # monthly, yearly, trial
    status = Column(String(30), nullable=False, default="trial", index=True)
    # trial, active, past_due, suspended, cancelled, expired
    agent_limit_override = Column(Integer, nullable=True)
    trial_ends_at = Column(DateTime(timezone=True), nullable=True)
    current_period_start = Column(DateTime(timezone=True), nullable=False)
    current_period_end = Column(DateTime(timezone=True), nullable=False, index=True)
    auto_renew = Column(Boolean, default=True, nullable=False)
    external_subscription_id = Column(String(120), nullable=True)

    tenant = relationship("Tenant", back_populates="subscriptions")
    plan = relationship("SubscriptionPlan")
    invoices = relationship("Invoice", back_populates="subscription", cascade="all, delete-orphan")


class Invoice(Base, TenantScopedMixin):
    __tablename__ = "invoices"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    subscription_id = Column(String(36), ForeignKey("subscriptions.id", ondelete="SET NULL"), nullable=True, index=True)
    invoice_number = Column(String(64), unique=True, nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(10), default="USD", nullable=False)
    status = Column(String(30), default="pending", nullable=False, index=True)
    # draft, pending, paid, void, overdue
    due_date = Column(DateTime(timezone=True), nullable=False)
    paid_at = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)

    subscription = relationship("Subscription", back_populates="invoices")
    payments = relationship("Payment", back_populates="invoice", cascade="all, delete-orphan")


class Payment(Base, TenantScopedMixin):
    __tablename__ = "payments"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    invoice_id = Column(String(36), ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(10), default="USD", nullable=False)
    provider = Column(String(40), nullable=False, default="manual")  # manual, sandbox
    provider_reference = Column(String(128), nullable=True)
    status = Column(String(30), nullable=False, default="recorded")  # recorded, sandbox_settled, failed, refunded
    recorded_by_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    notes = Column(Text, nullable=True)

    invoice = relationship("Invoice", back_populates="payments")
