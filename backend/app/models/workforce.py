from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TenantScopedMixin, generate_uuid


class Supervisor(Base, TenantScopedMixin):
    __tablename__ = "supervisors"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    department = Column(String(120), nullable=True)
    team_name = Column(String(120), nullable=True)
    can_listen_recordings = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="supervisor_profile")
    agents = relationship("Agent", back_populates="supervisor")


class SipProvider(Base, TenantScopedMixin):
    __tablename__ = "sip_providers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(120), nullable=False)
    host = Column(String(255), nullable=False)
    port = Column(Integer, default=5060, nullable=False)
    transport = Column(String(16), default="udp", nullable=False)  # udp, tcp, tls
    username = Column(String(128), nullable=False)
    password_encrypted = Column(String(512), nullable=False)
    verified_caller_id = Column(String(40), nullable=False)
    outbound_proxy = Column(String(255), nullable=True)
    codecs = Column(String(120), default="ulaw,alaw,opus", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    registration_status = Column(String(40), default="unconfigured", nullable=False)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)


class SipExtension(Base, TenantScopedMixin):
    __tablename__ = "sip_extensions"
    __table_args__ = (UniqueConstraint("tenant_id", "extension_number", name="uq_tenant_extension"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    extension_number = Column(String(32), nullable=False, index=True)
    sip_username = Column(String(120), unique=True, nullable=False, index=True)
    sip_secret_encrypted = Column(String(512), nullable=False)
    webrtc_enabled = Column(Boolean, default=True, nullable=False)
    transport = Column(String(16), default="wss", nullable=False)
    caller_id_name = Column(String(120), nullable=True)
    status = Column(String(30), default="offline", nullable=False)  # online, offline, busy, ringing
    is_active = Column(Boolean, default=True, nullable=False)


class Agent(Base, TenantScopedMixin):
    __tablename__ = "agents"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    supervisor_id = Column(String(36), ForeignKey("supervisors.id", ondelete="SET NULL"), nullable=True, index=True)
    sip_extension_id = Column(String(36), ForeignKey("sip_extensions.id", ondelete="SET NULL"), nullable=True, index=True)
    agent_code = Column(String(40), nullable=True)
    status = Column(String(30), default="offline", nullable=False, index=True)
    # ready, pause, break, on_call, wrap_up, offline
    pause_reason = Column(String(120), nullable=True)
    skills = Column(JSON, default=list, nullable=False)
    last_status_change_at = Column(DateTime(timezone=True), nullable=True)
    last_call_ended_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", back_populates="agent_profile")
    supervisor = relationship("Supervisor", back_populates="agents")
    sip_extension = relationship("SipExtension")
