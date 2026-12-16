from sqlalchemy import Boolean, Column, DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.db.session import Base
from app.models.mixins import TimestampMixin, generate_uuid


class Role(Base, TimestampMixin):
    __tablename__ = "roles"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(50), unique=True, nullable=False, index=True)
    # super_admin, company_admin, supervisor, agent
    description = Column(String(255), nullable=True)
    permissions = relationship("RolePermission", back_populates="role", cascade="all, delete-orphan")


class Permission(Base, TimestampMixin):
    __tablename__ = "permissions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(100), unique=True, nullable=False, index=True)
    description = Column(String(255), nullable=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),)

    id = Column(String(36), primary_key=True, default=generate_uuid)
    role_id = Column(String(36), ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True)
    permission_id = Column(String(36), ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False, index=True)

    role = relationship("Role", back_populates="permissions")
    permission = relationship("Permission")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    tenant_id = Column(String(36), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=True, index=True)
    # tenant_id is NULL only for platform super_admin
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(160), nullable=False)
    phone = Column(String(50), nullable=True)
    role_id = Column(String(36), ForeignKey("roles.id"), nullable=False, index=True)
    role_name = Column(String(50), nullable=False, index=True)

    is_active = Column(Boolean, default=True, nullable=False)
    is_email_verified = Column(Boolean, default=False, nullable=False)
    email_verification_token = Column(String(128), nullable=True, index=True)
    last_login_at = Column(DateTime(timezone=True), nullable=True)

    # Personal UI, Theme, Locale & Notification Preferences
    theme_preference = Column(String(20), nullable=True)  # null (inherit company), light, dark, night, system
    language = Column(String(16), default="en", nullable=False)
    timezone = Column(String(64), default="UTC", nullable=False)
    date_format = Column(String(32), default="YYYY-MM-DD", nullable=False)
    time_format = Column(String(10), default="24h", nullable=False)  # 12h, 24h
    sidebar_collapsed = Column(Boolean, default=False, nullable=False)
    notification_preferences = Column(
        JSON,
        default=lambda: {
            "call_alerts": True,
            "campaign_alerts": True,
            "subscription_alerts": True,
            "maintenance_alerts": True,
            "sound_enabled": True,
        },
        nullable=False,
    )

    tenant = relationship("Tenant", back_populates="users")
    role = relationship("Role")
    agent_profile = relationship("Agent", back_populates="user", uselist=False, cascade="all, delete-orphan")
    supervisor_profile = relationship("Supervisor", back_populates="user", uselist=False, cascade="all, delete-orphan")
