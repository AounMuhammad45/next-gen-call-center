from sqlalchemy import Boolean, Column, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin, generate_uuid


class Tenant(Base, TimestampMixin):
    __tablename__ = "tenants"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    slug = Column(String(80), unique=True, nullable=False, index=True)
    name = Column(String(160), nullable=False)
    status = Column(String(30), nullable=False, default="pending", index=True)
    # status: pending, trial, active, suspended, deleted
    is_deleted = Column(Boolean, default=False, nullable=False)

    company = relationship("Company", back_populates="tenant", uselist=False, cascade="all, delete-orphan")
    users = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    subscriptions = relationship("Subscription", back_populates="tenant", cascade="all, delete-orphan")


class Company(Base, TimestampMixin):
    __tablename__ = "companies"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    legal_name = Column(String(200), nullable=False)
    business_email = Column(String(200), nullable=False, index=True)
    phone = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    country = Column(String(80), nullable=True)
    timezone = Column(String(64), default="UTC", nullable=False)
    website = Column(String(255), nullable=True)

    # Branding, Theme & Recording Settings
    brand_display_name = Column(String(160), nullable=True)
    brand_logo_url = Column(String(500), nullable=True)
    brand_primary_color = Column(String(20), default="#2563eb", nullable=False)
    default_theme = Column(String(20), default="system", nullable=False)  # light, dark, night, system
    recording_retention_days = Column(Integer, default=90, nullable=False)
    require_recording_consent = Column(Boolean, default=True, nullable=False)
    auto_record_calls = Column(Boolean, default=True, nullable=False)
    allow_manual_recording = Column(Boolean, default=True, nullable=False)
    allow_agent_recording_download = Column(Boolean, default=False, nullable=False)
    recording_consent_notice = Column(
        Text,
        default="This call may be recorded for quality assurance and compliance purposes.",
        nullable=True,
    )
    default_caller_id = Column(String(40), nullable=True)
    settings_json = Column(JSON, default=dict, nullable=False)

    tenant = relationship("Tenant", back_populates="company")


class GlobalConfig(Base, TimestampMixin):
    __tablename__ = "global_configs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    key = Column(String(120), unique=True, nullable=False, index=True)
    value = Column(JSON, nullable=False, default=dict)
    description = Column(Text, nullable=True)
