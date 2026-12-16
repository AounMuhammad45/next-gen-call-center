from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.models.auth import Permission, Role, RolePermission, User
from app.models.billing import SubscriptionPlan
from app.models.tenant import GlobalConfig

DEFAULT_ROLES = {
    "super_admin": "Platform Owner with full multi-tenant SaaS administration access",
    "company_admin": "Company Administrator with full control over their own tenant",
    "supervisor": "Call Center Supervisor managing assigned agents, campaigns, and queues",
    "agent": "Call Center Agent handling inbound/outbound calls and CRM interactions",
}

DEFAULT_PERMISSIONS = [
    ("platform:manage", "Manage platform tenants, plans, and global configuration"),
    ("company:manage", "Manage company settings, billing, and branding"),
    ("users:manage", "Create and manage company users, supervisors, and agents"),
    ("campaigns:manage", "Create, edit, activate, pause, and stop campaigns"),
    ("crm:manage", "Manage customers, leads, notes, DNC, and follow-ups"),
    ("telephony:manage", "Configure SIP providers, extensions, queues, and IVRs"),
    ("calls:monitor", "Monitor live calls, queues, and agent availability"),
    ("recordings:listen", "Listen to permitted call recordings"),
    ("reports:view", "View and export analytics and reports"),
    ("agent:operate", "Operate agent desktop, softphone, status, and dispositions"),
]

ROLE_PERMISSION_MAP = {
    "super_admin": [p[0] for p in DEFAULT_PERMISSIONS],
    "company_admin": [
        "company:manage",
        "users:manage",
        "campaigns:manage",
        "crm:manage",
        "telephony:manage",
        "calls:monitor",
        "recordings:listen",
        "reports:view",
    ],
    "supervisor": [
        "campaigns:manage",
        "crm:manage",
        "calls:monitor",
        "recordings:listen",
        "reports:view",
    ],
    "agent": [
        "crm:manage",
        "agent:operate",
    ],
}

DEFAULT_PLANS = [
    {
        "code": "STARTER",
        "name": "Starter",
        "description": "Ideal for small teams getting started with outbound and CRM calling.",
        "monthly_price": Decimal("99.00"),
        "yearly_price": Decimal("990.00"),
        "max_agents": 5,
        "max_campaigns": 5,
        "max_supervisors": 2,
        "features": {
            "basic_crm": True,
            "advanced_crm": False,
            "inbound_dialer": False,
            "outbound_dialer": True,
            "predictive_dialer": False,
            "standard_reports": True,
            "advanced_reports": False,
            "custom_branding": False,
            "priority_support": False,
        },
    },
    {
        "code": "BUSINESS",
        "name": "Business",
        "description": "Full inbound and outbound call center suite for growing operations.",
        "monthly_price": Decimal("299.00"),
        "yearly_price": Decimal("2990.00"),
        "max_agents": 20,
        "max_campaigns": 25,
        "max_supervisors": 5,
        "features": {
            "basic_crm": True,
            "advanced_crm": True,
            "inbound_dialer": True,
            "outbound_dialer": True,
            "predictive_dialer": True,
            "standard_reports": True,
            "advanced_reports": True,
            "custom_branding": False,
            "priority_support": False,
        },
    },
    {
        "code": "ENTERPRISE",
        "name": "Enterprise",
        "description": "High-capacity multi-campaign dialer with custom branding and priority support.",
        "monthly_price": Decimal("799.00"),
        "yearly_price": Decimal("7990.00"),
        "max_agents": 100,
        "max_campaigns": 200,
        "max_supervisors": 25,
        "features": {
            "basic_crm": True,
            "advanced_crm": True,
            "inbound_dialer": True,
            "outbound_dialer": True,
            "predictive_dialer": True,
            "standard_reports": True,
            "advanced_reports": True,
            "custom_branding": True,
            "priority_support": True,
        },
    },
]


def seed_database(db: Session) -> None:
    # 1. Roles
    roles_by_name = {}
    for role_name, desc in DEFAULT_ROLES.items():
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(name=role_name, description=desc)
            db.add(role)
            db.flush()
        roles_by_name[role_name] = role

    # 2. Permissions
    perms_by_code = {}
    for code, desc in DEFAULT_PERMISSIONS:
        perm = db.query(Permission).filter(Permission.code == code).first()
        if not perm:
            perm = Permission(code=code, description=desc)
            db.add(perm)
            db.flush()
        perms_by_code[code] = perm

    # 3. RolePermissions
    for role_name, perm_codes in ROLE_PERMISSION_MAP.items():
        role = roles_by_name[role_name]
        for code in perm_codes:
            perm = perms_by_code[code]
            exists = (
                db.query(RolePermission)
                .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
                .first()
            )
            if not exists:
                db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    # 4. Global Platform Config defaults
    default_configs = [
        ("require_company_approval", {"enabled": False}, "Whether newly registered companies require manual super admin approval"),
        ("max_predictive_ratio", {"ratio": 2.0}, "Hard platform safety cap for predictive dialing ratio"),
        ("maintenance_mode", {"enabled": False, "message": ""}, "Platform maintenance notice"),
    ]
    for key, value, desc in default_configs:
        cfg = db.query(GlobalConfig).filter(GlobalConfig.key == key).first()
        if not cfg:
            db.add(GlobalConfig(key=key, value=value, description=desc))

    # 6. Super Admin user
    super_admin = db.query(User).filter(User.email == settings.SUPER_ADMIN_EMAIL).first()
    if not super_admin:
        super_admin = User(
            tenant_id=None,
            email=settings.SUPER_ADMIN_EMAIL,
            password_hash=hash_password(settings.SUPER_ADMIN_PASSWORD),
            full_name="Platform Owner",
            role_id=roles_by_name["super_admin"].id,
            role_name="super_admin",
            is_active=True,
            is_email_verified=True,
        )
        db.add(super_admin)

    db.commit()
