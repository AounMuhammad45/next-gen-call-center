from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, generate_uuid


class Campaign(Base, TenantScopedMixin):
    __tablename__ = "campaigns"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    direction = Column(String(20), default="outbound", nullable=False)  # outbound, inbound, blended
    dialing_mode = Column(String(20), default="preview", nullable=False)
    # manual, preview, progressive, predictive
    status = Column(String(30), default="draft", nullable=False, index=True)
    # draft, active, paused, stopped, emergency_stopped

    sip_provider_id = Column(String(36), ForeignKey("sip_providers.id", ondelete="SET NULL"), nullable=True)
    caller_id = Column(String(40), nullable=True)
    script = Column(Text, nullable=True)

    # Dialer controls & compliance rules
    schedule_timezone = Column(String(64), default="UTC", nullable=False)
    calling_hours_start = Column(String(5), default="09:00", nullable=False)  # HH:MM
    calling_hours_end = Column(String(5), default="20:00", nullable=False)    # HH:MM
    calling_days = Column(JSON, default=lambda: [0, 1, 2, 3, 4], nullable=False)  # 0=Mon..6=Sun
    max_attempts_per_lead = Column(Integer, default=3, nullable=False)
    retry_delay_minutes = Column(Integer, default=60, nullable=False)
    max_concurrent_calls = Column(Integer, default=10, nullable=False)
    predictive_ratio = Column(Float, default=1.2, nullable=False)  # Conservative default (1.0 - 2.0)
    max_abandon_rate = Column(Float, default=0.03, nullable=False)  # 3% compliance cap
    require_consent = Column(Boolean, default=True, nullable=False)
    enforce_dnc = Column(Boolean, default=True, nullable=False)
    record_calls = Column(Boolean, default=True, nullable=False)

    agents = relationship("CampaignAgent", back_populates="campaign", cascade="all, delete-orphan")
    supervisors = relationship("CampaignSupervisor", back_populates="campaign", cascade="all, delete-orphan")


class CampaignAgent(Base, TenantScopedMixin):
    __tablename__ = "campaign_agents"
    __table_args__ = (UniqueConstraint("campaign_id", "agent_id", name="uq_campaign_agent"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)

    campaign = relationship("Campaign", back_populates="agents")
    agent = relationship("Agent")


class CampaignSupervisor(Base, TenantScopedMixin):
    __tablename__ = "campaign_supervisors"
    __table_args__ = (UniqueConstraint("campaign_id", "supervisor_id", name="uq_campaign_supervisor"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    supervisor_id = Column(String(36), ForeignKey("supervisors.id", ondelete="CASCADE"), nullable=False, index=True)

    campaign = relationship("Campaign", back_populates="supervisors")
    supervisor = relationship("Supervisor")


class CallQueue(Base, TenantScopedMixin):
    __tablename__ = "call_queues"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), nullable=False)
    extension = Column(String(32), nullable=True)
    routing_strategy = Column(String(30), default="round_robin", nullable=False)
    # round_robin, least_recent, skill_based, ring_all
    required_skill = Column(String(60), nullable=True)
    max_wait_seconds = Column(Integer, default=300, nullable=False)
    music_on_hold = Column(String(80), default="default", nullable=False)
    business_hours_start = Column(String(5), default="09:00", nullable=False)
    business_hours_end = Column(String(5), default="18:00", nullable=False)
    after_hours_action = Column(String(60), default="voicemail", nullable=False)
    after_hours_target = Column(String(120), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)


class IvrConfiguration(Base, TenantScopedMixin):
    __tablename__ = "ivr_configurations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), nullable=False)
    did_number = Column(String(40), nullable=True, index=True)
    welcome_message = Column(Text, nullable=False)
    menu_options = Column(JSON, default=list, nullable=False)
    # e.g. [{"digit": "1", "label": "Sales", "target_type": "queue", "target_id": "..."}]
    timeout_seconds = Column(Integer, default=10, nullable=False)
    timeout_action = Column(String(60), default="repeat", nullable=False)
    business_hours_only = Column(Boolean, default=True, nullable=False)
    after_hours_message = Column(Text, nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
