from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, generate_uuid


class CampaignDialerConfig(Base, TenantScopedMixin):
    """Extended VICIdial & Next-Gen campaign configuration (1-to-1 with Campaign, zero ALTER TABLE needed)."""

    __tablename__ = "campaign_dialer_configs"
    __table_args__ = (UniqueConstraint("tenant_id", "campaign_id", name="uq_campaign_dialer_config"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)

    # AMD & Voicemail Drop
    amd_enabled = Column(Boolean, default=False, nullable=False)
    amd_action = Column(String(30), default="hangup", nullable=False)  # hangup, voicemail_drop, transfer
    voicemail_drop_id = Column(String(36), ForeignKey("voicemail_drops.id", ondelete="SET NULL"), nullable=True)

    # Wrap-up / ACW Timer
    wrapup_seconds = Column(Integer, default=20, nullable=False)
    auto_ready_after_wrapup = Column(Boolean, default=True, nullable=False)

    # Local Presence & Hopper
    local_presence_enabled = Column(Boolean, default=False, nullable=False)
    hopper_level = Column(Integer, default=50, nullable=False)

    # Dynamic Script Objection Rebuttals & Sales Target
    rebuttals = Column(JSON, default=list, nullable=False)
    # [{"title": "Too Expensive", "objection": "...", "response": "..."}]
    daily_sales_target = Column(Integer, default=25, nullable=False)

    campaign = relationship("Campaign")
    voicemail_drop = relationship("VoicemailDrop")


class VoicemailDrop(Base, TenantScopedMixin):
    __tablename__ = "voicemail_drops"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    audio_file_name = Column(String(255), nullable=False)
    audio_url = Column(String(500), nullable=True)
    duration_seconds = Column(Integer, default=15, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class LeadList(Base, TenantScopedMixin):
    __tablename__ = "lead_lists"
    __table_args__ = (UniqueConstraint("tenant_id", "list_code", name="uq_tenant_list_code"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    list_code = Column(String(40), nullable=False, index=True)
    name = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    reset_count = Column(Integer, default=0, nullable=False)
    last_reset_at = Column(DateTime(timezone=True), nullable=True)

    campaign = relationship("Campaign")


class LeadListItem(Base, TenantScopedMixin):
    __tablename__ = "lead_list_items"
    __table_args__ = (UniqueConstraint("list_id", "lead_id", name="uq_list_lead"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    list_id = Column(String(36), ForeignKey("lead_lists.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)

    lead_list = relationship("LeadList")
    lead = relationship("Lead")


class HopperEntry(Base, TenantScopedMixin):
    __tablename__ = "hopper_entries"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="CASCADE"), nullable=False, index=True)
    list_id = Column(String(36), ForeignKey("lead_lists.id", ondelete="SET NULL"), nullable=True, index=True)
    priority = Column(Integer, default=5, nullable=False)
    status = Column(String(20), default="ready", nullable=False, index=True)  # ready, dialing, completed, skipped
    locked_by_agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)

    lead = relationship("Lead")
    lead_list = relationship("LeadList")


class LeadRecycleRule(Base, TenantScopedMixin):
    __tablename__ = "lead_recycle_rules"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="CASCADE"), nullable=False, index=True)
    disposition_code = Column(String(60), nullable=False, index=True)  # e.g. NO_ANSWER, BUSY, VM
    attempt_delay_minutes = Column(Integer, default=120, nullable=False)
    max_recycle_attempts = Column(Integer, default=4, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    campaign = relationship("Campaign")


class PauseCode(Base, TenantScopedMixin):
    __tablename__ = "pause_codes"
    __table_args__ = (UniqueConstraint("tenant_id", "code", name="uq_tenant_pause_code"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(32), nullable=False, index=True)  # LUNCH, TEA, WASHROOM, TRAINING, TECH
    name = Column(String(100), nullable=False)
    billable = Column(Boolean, default=False, nullable=False)
    max_duration_minutes = Column(Integer, default=30, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class AgentPauseLog(Base, TenantScopedMixin):
    __tablename__ = "agent_pause_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="CASCADE"), nullable=False, index=True)
    pause_code_id = Column(String(36), ForeignKey("pause_codes.id", ondelete="SET NULL"), nullable=True)
    code = Column(String(32), nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=False, index=True)
    ended_at = Column(DateTime(timezone=True), nullable=True)
    duration_seconds = Column(Integer, default=0, nullable=False)
    notes = Column(String(255), nullable=True)

    agent = relationship("Agent")
    pause_code = relationship("PauseCode")


class ScheduledCallback(Base, TenantScopedMixin):
    __tablename__ = "scheduled_callbacks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True, index=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    callback_type = Column(String(20), default="agent_only", nullable=False)  # agent_only, anyone
    phone = Column(String(40), nullable=False, index=True)
    customer_name = Column(String(160), nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    snoozed_until = Column(DateTime(timezone=True), nullable=True)
    notes = Column(Text, nullable=True)
    status = Column(String(20), default="pending", nullable=False, index=True)  # pending, snoozed, completed, cancelled

    customer = relationship("Customer")
    assigned_agent = relationship("Agent")


class CallerIdPool(Base, TenantScopedMixin):
    __tablename__ = "caller_id_pools"
    __table_args__ = (UniqueConstraint("tenant_id", "phone_number", name="uq_tenant_caller_id_number"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    phone_number = Column(String(40), nullable=False, index=True)
    label = Column(String(120), nullable=True)
    area_code = Column(String(12), nullable=False, index=True)
    state_region = Column(String(60), nullable=True)
    campaign_id = Column(String(36), ForeignKey("campaigns.id", ondelete="SET NULL"), nullable=True, index=True)
    daily_cap = Column(Integer, default=100, nullable=False)
    calls_today = Column(Integer, default=0, nullable=False)
    is_spam_flagged = Column(Boolean, default=False, nullable=False, index=True)
    is_active = Column(Boolean, default=True, nullable=False, index=True)
    last_used_at = Column(DateTime(timezone=True), nullable=True)


class CallSpySession(Base, TenantScopedMixin):
    __tablename__ = "call_spy_sessions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    supervisor_user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    target_agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    mode = Column(String(20), nullable=False)  # listen, whisper, barge
    status = Column(String(20), default="active", nullable=False, index=True)  # active, ended
    asterisk_channel = Column(String(160), nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False)
    ended_at = Column(DateTime(timezone=True), nullable=True)


class CallQaAnalysis(Base, TenantScopedMixin):
    __tablename__ = "call_qa_analyses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="CASCADE"), nullable=False, index=True)
    recording_id = Column(String(36), ForeignKey("call_recordings.id", ondelete="SET NULL"), nullable=True, index=True)
    summary = Column(Text, nullable=False)
    sentiment = Column(String(20), default="neutral", nullable=False)  # positive, neutral, negative
    sentiment_score = Column(Float, default=0.5, nullable=False)
    qa_score = Column(Integer, default=80, nullable=False)  # 0 - 100
    compliance_checks = Column(JSON, default=dict, nullable=False)
    action_items = Column(JSON, default=list, nullable=False)
    key_topics = Column(JSON, default=list, nullable=False)
    transcript_excerpt = Column(Text, nullable=True)
    analyzed_by = Column(String(40), default="ai_engine", nullable=False)
    reviewer_notes = Column(Text, nullable=True)


class MessageTemplate(Base, TenantScopedMixin):
    __tablename__ = "message_templates"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), nullable=False)
    channel = Column(String(20), default="whatsapp", nullable=False)  # whatsapp, sms
    category = Column(String(40), default="follow_up", nullable=False)
    body = Column(Text, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)


class MessageLog(Base, TenantScopedMixin):
    __tablename__ = "message_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    customer_id = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    lead_id = Column(String(36), ForeignKey("leads.id", ondelete="SET NULL"), nullable=True)
    call_id = Column(String(36), ForeignKey("calls.id", ondelete="SET NULL"), nullable=True)
    agent_id = Column(String(36), ForeignKey("agents.id", ondelete="SET NULL"), nullable=True, index=True)
    template_id = Column(String(36), ForeignKey("message_templates.id", ondelete="SET NULL"), nullable=True)
    channel = Column(String(20), nullable=False)  # whatsapp, sms
    recipient_phone = Column(String(40), nullable=False)
    rendered_body = Column(Text, nullable=False)
    status = Column(String(20), default="sent", nullable=False)  # sent, queued, opened_link, failed
    provider_ref = Column(String(160), nullable=True)


class RecordingCloudObject(Base, TenantScopedMixin):
    __tablename__ = "recording_cloud_objects"
    __table_args__ = (UniqueConstraint("recording_id", name="uq_recording_cloud_object"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    recording_id = Column(String(36), ForeignKey("call_recordings.id", ondelete="CASCADE"), nullable=False, index=True)
    storage_provider = Column(String(30), default="s3", nullable=False)
    s3_bucket = Column(String(160), nullable=False)
    s3_key = Column(String(500), nullable=False)
    s3_endpoint = Column(String(255), nullable=True)
    file_size_bytes = Column(Integer, default=0, nullable=False)
    uploaded_at = Column(DateTime(timezone=True), nullable=False)
