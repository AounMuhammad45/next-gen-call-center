from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, generate_uuid


class Customer(Base, TenantScopedMixin):
    __tablename__ = "customers"
    __table_args__ = (UniqueConstraint("tenant_id", "phone", name="uq_tenant_customer_phone"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=True)
    email = Column(String(200), nullable=True, index=True)
    phone = Column(String(40), nullable=False, index=True)
    alt_phone = Column(String(40), nullable=True)
    company_name = Column(String(160), nullable=True)
    city = Column(String(100), nullable=True)
    country = Column(String(80), nullable=True)
    timezone = Column(String(64), default="UTC", nullable=False)
    tags = Column(JSON, default=list, nullable=False)
    custom_fields = Column(JSON, default=dict, nullable=False)

    # Compliance: Consent & DNC
    consent_status = Column(String(30), default="granted", nullable=False, index=True)
    # granted, revoked, pending
    consent_source = Column(String(120), nullable=True)
    consent_recorded_at = Column(DateTime(timezone=True), nullable=True)
    dnc_flag = Column(Boolean, default=False, nullable=False, index=True)
    dnc_reason = Column(String(255), nullable=True)

    notes = relationship("CustomerNote", back_populates="customer", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="customer", cascade="all, delete-orphan")


class Lead(Base, TenantScopedMixin):
    __tablename__ = "leads"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)

    phone = Column(String(40), nullable=False, index=True)
    status = Column(String(30), default="new", nullable=False, index=True)
    # new, queued, dialing, contacted, callback, converted, not_interested, dnc, failed
    priority = Column(Integer, default=5, nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    max_attempts = Column(Integer, default=3, nullable=False)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)
    next_call_at = Column(DateTime(timezone=True), nullable=True, index=True)
    locked_by_agent_id = Column(String(36), nullable=True, index=True)
    locked_at = Column(DateTime(timezone=True), nullable=True)
    source = Column(String(100), nullable=True)
    disposition_code = Column(String(60), nullable=True)

    customer = relationship("Customer")
    campaign = relationship("Campaign")
    assigned_agent = relationship("Agent")


class CustomerNote(Base, TenantScopedMixin):
    __tablename__ = "customer_notes"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    author_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="SET NULL"), nullable=True)
    content = Column(Text, nullable=False)

    customer = relationship("Customer", back_populates="notes")


class FollowUp(Base, TenantScopedMixin):
    __tablename__ = "follow_ups"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True)
    assigned_agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    notes = Column(Text, nullable=True)
    status = Column(String(30), default="pending", nullable=False, index=True)  # pending, completed, cancelled

    customer = relationship("Customer", back_populates="follow_ups")
