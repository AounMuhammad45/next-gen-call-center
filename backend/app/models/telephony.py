from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, generate_uuid


class CallDisposition(Base, TenantScopedMixin):
    __tablename__ = "call_dispositions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(40), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    category = Column(String(40), default="neutral", nullable=False)  # positive, negative, neutral, dnc, callback
    marks_dnc = Column(Boolean, default=False, nullable=False)
    requires_callback = Column(Boolean, default=False, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class Call(Base, TenantScopedMixin):
    __tablename__ = "calls"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    direction = Column(String(20), nullable=False, index=True)  # inbound, outbound
    dial_mode = Column(String(20), default="manual", nullable=False)
    status = Column(String(30), default="initiated", nullable=False, index=True)
    # initiated, queued, ringing, answered, on_hold, completed, missed, busy, no_answer, failed

    caller_id = Column(String(40), nullable=False)
    destination = Column(String(40), nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)
    queue_id = Column(String(36), ForeignKey("call_queues.id", ondelete="SET NULL"), nullable=True, index=True)
    disposition_id = Column(String(36), ForeignKey("call_dispositions.id", ondelete="SET NULL"), nullable=True)

    asterisk_uniqueid = Column(String(120), nullable=True, index=True)
    asterisk_channel = Column(String(160), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=True, index=True)
    answered_at = Column(DateTime(timezone=True), nullable=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    wait_seconds = Column(Integer, default=0, nullable=False)
    duration_seconds = Column(Integer, default=0, nullable=False)
    notes = Column(Text, nullable=True)

    agent = relationship("Agent")
    campaign = relationship("Campaign")
    customer = relationship("Customer")
    disposition = relationship("CallDisposition")
    events = relationship("CallEvent", back_populates="call", cascade="all, delete-orphan")
    recordings = relationship("CallRecording", back_populates="call", cascade="all, delete-orphan")


class CallEvent(Base, TenantScopedMixin):
    __tablename__ = "call_events"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(60), nullable=False, index=True)
    payload = Column(JSON, default=dict, nullable=False)

    call = relationship("Call", back_populates="events")


class CallRecording(Base, TenantScopedMixin):
    __tablename__ = "call_recordings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)

    file_name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    mime_type = Column(String(60), default="audio/wav", nullable=False)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    duration_seconds = Column(Integer, default=0, nullable=False)

    recording_mode = Column(String(20), default="automatic", nullable=False)  # automatic, manual
    status = Column(String(30), default="completed", nullable=False, index=True)  # recording, stopped, completed, deleted
    consent_verified = Column(Boolean, default=True, nullable=False)
    consent_notice_played = Column(Boolean, default=True, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=True)
    stopped_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
    retention_until = Column(DateTime(timezone=True), nullable=True, index=True)
    access_level = Column(String(30), default="supervisor", nullable=False)  # company_admin, supervisor, agent

    call = relationship("Call", back_populates="recordings")
    customer = relationship("Customer")
    agent = relationship("Agent")
    campaign = relationship("Campaign")
