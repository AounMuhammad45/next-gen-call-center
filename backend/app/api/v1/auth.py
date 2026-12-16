from datetime import datetime, timezone
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, get_tenant_context, log_audit
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_token,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.auth import Role, User
from app.models.support import AuditLog
from app.models.telephony import CallDisposition
from app.models.tenant import Company, GlobalConfig, Tenant
from app.models.workforce import Agent
from sqlalchemy import func

router = APIRouter(prefix="/auth", tags=["Authentication & Onboarding"])


class CompanyRegisterRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=160)
    business_email: EmailStr
    phone: Optional[str] = None
    country: Optional[str] = None
    timezone: str = "UTC"
    admin_full_name: str = Field(min_length=2, max_length=160)
    admin_email: EmailStr
    admin_password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: Optional[str] = None
    identifier: Optional[str] = None
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class VerifyEmailRequest(BaseModel):
    token: str


class TimeclockRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=1, max_length=128)
    action: str = Field(default="status", pattern="^(status|clock_in|clock_out)$")


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:60] or "company"


DEFAULT_DISPOSITIONS = [
    ("SALE", "Sale Made", "positive", False, False),
    ("DNC", "DNC", "dnc", True, False),
    ("NI", "Not Interested", "negative", False, False),
    ("CBK", "Callback", "callback", False, True),
    ("INT", "Interested", "positive", False, False),
    ("NA", "No Answer", "neutral", False, False),
    ("BUSY", "Busy", "neutral", False, False),
    ("WN", "Wrong Number", "negative", False, False),
]


@router.get("/company-branding/{slug}")
def get_public_company_branding(slug: str, db: Session = Depends(get_db)):
    tenant = (
        db.query(Tenant)
        .filter(Tenant.slug == slug.lower(), Tenant.is_deleted.is_(False))
        .first()
    )
    if not tenant:
        raise HTTPException(status_code=404, detail="Company portal not found")
    comp = db.query(Company).filter(Company.tenant_id == tenant.id).first()
    return {
        "slug": tenant.slug,
        "name": tenant.name,
        "display_name": (comp.brand_display_name or tenant.name) if comp else tenant.name,
        "logo_url": comp.brand_logo_url if comp else None,
        "primary_color": comp.brand_primary_color if comp else "#8B5CF6",
    }


@router.post("/register-company", status_code=201)
def register_company(payload: CompanyRegisterRequest, request: Request, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.admin_email.lower()).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")

    admin_role = db.query(Role).filter(Role.name == "company_admin").first()
    if not admin_role:
        raise HTTPException(status_code=500, detail="System roles not initialized")

    approval_cfg = db.query(GlobalConfig).filter(GlobalConfig.key == "require_company_approval").first()
    require_approval = bool(approval_cfg and approval_cfg.value.get("enabled", False))

    base_slug = _slugify(payload.company_name)
    slug = base_slug
    counter = 1
    while db.query(Tenant).filter(Tenant.slug == slug).first():
        counter += 1
        slug = f"{base_slug}-{counter}"

    initial_status = "pending" if require_approval else "active"
    tenant = Tenant(slug=slug, name=payload.company_name, status=initial_status)
    db.add(tenant)
    db.flush()

    company = Company(
        tenant_id=tenant.id,
        legal_name=payload.company_name,
        business_email=payload.business_email.lower(),
        phone=payload.phone,
        country=payload.country,
        timezone=payload.timezone,
        brand_display_name=payload.company_name,
    )
    db.add(company)

    verification_token = generate_token(24)
    admin_user = User(
        tenant_id=tenant.id,
        email=payload.admin_email.lower(),
        password_hash=hash_password(payload.admin_password),
        full_name=payload.admin_full_name,
        phone=payload.phone,
        role_id=admin_role.id,
        role_name="company_admin",
        is_active=True,
        is_email_verified=False,
        email_verification_token=verification_token,
    )
    db.add(admin_user)
    db.flush()

    # Seed default tenant call dispositions
    for code, name, cat, dnc, cbk in DEFAULT_DISPOSITIONS:
        db.add(
            CallDisposition(
                tenant_id=tenant.id,
                code=code,
                name=name,
                category=cat,
                marks_dnc=dnc,
                requires_callback=cbk,
            )
        )

    log_audit(
        db=db,
        action="company.registered",
        resource_type="tenant",
        resource_id=tenant.id,
        user=admin_user,
        tenant_id=tenant.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    return {
        "tenant_id": tenant.id,
        "slug": tenant.slug,
        "status": tenant.status,
        "admin_email": admin_user.email,
        "email_verification_token": verification_token,
    }


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email_verification_token == payload.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    user.is_email_verified = True
    user.email_verification_token = None
    db.commit()
    return {"message": "Email verified successfully", "email": user.email}


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    login_id = (payload.identifier or payload.email or "").strip()
    if not login_id:
        raise HTTPException(status_code=400, detail="Email or Agent ID is required")

    user = db.query(User).filter(User.email == login_id.lower()).first()
    if not user:
        agent = db.query(Agent).filter(func.lower(Agent.agent_code) == login_id.lower()).first()
        if agent:
            user = db.query(User).filter(User.id == agent.user_id).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Email / Agent ID or password")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="User account is disabled")

    tenant = None
    if user.role_name != "super_admin":
        tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id, Tenant.is_deleted.is_(False)).first()
        if not tenant:
            raise HTTPException(status_code=403, detail="Tenant account not found")
        if tenant.status == "suspended":
            raise HTTPException(status_code=403, detail="Company account is suspended")
        if tenant.status == "pending":
            raise HTTPException(status_code=403, detail="Company account is awaiting platform approval")

    user.last_login_at = datetime.now(timezone.utc)
    access_token = create_access_token(subject=user.id, role=user.role_name, tenant_id=user.tenant_id)
    refresh_token = create_refresh_token(subject=user.id, role=user.role_name, tenant_id=user.tenant_id)
    csrf_token = generate_token(16)

    response.set_cookie("csrf_token", csrf_token, httponly=False, samesite="lax")

    log_audit(
        db=db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        user=user,
        tenant_id=user.tenant_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "csrf_token": csrf_token,
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role_name,
            "tenant_id": user.tenant_id,
            "tenant_name": tenant.name if tenant else "Platform Owner",
            "tenant_status": tenant.status if tenant else "active",
            "is_email_verified": user.is_email_verified,
        },
    }


@router.post("/refresh")
def refresh_token_endpoint(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decoded = decode_token(payload.refresh_token)
        if decoded.get("type") != "refresh":
            raise HTTPException(status_code=401, detail="Invalid refresh token")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired refresh token")

    user = db.query(User).filter(User.id == decoded.get("sub"), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    new_access = create_access_token(subject=user.id, role=user.role_name, tenant_id=user.tenant_id)
    return {"access_token": new_access, "token_type": "bearer"}


@router.post("/timeclock")
def timeclock_punch(payload: TimeclockRequest, request: Request, db: Session = Depends(get_db)):
    """Real VICIdial Timeclock: verifies user/agent credentials and logs Clock In / Clock Out in PostgreSQL."""
    login_id = payload.identifier.strip()
    user = db.query(User).filter(User.email == login_id.lower()).first()
    if not user:
        agent_match = db.query(Agent).filter(func.lower(Agent.agent_code) == login_id.lower()).first()
        if agent_match:
            user = db.query(User).filter(User.id == agent_match.user_id).first()

    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid Agent ID / Email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="User account is disabled")

    last_punch = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_user_id == user.id,
            AuditLog.action.in_(["timeclock.clock_in", "timeclock.clock_out"]),
        )
        .order_by(AuditLog.created_at.desc())
        .first()
    )
    currently_clocked_in = bool(last_punch and last_punch.action == "timeclock.clock_in")

    now = datetime.now(timezone.utc)
    if payload.action == "clock_in":
        if currently_clocked_in:
            raise HTTPException(status_code=409, detail="You are already clocked in")
        log_audit(
            db,
            "timeclock.clock_in",
            "timeclock",
            user.id,
            user,
            user.tenant_id,
            ip_address=request.client.host if request.client else None,
            details={"timestamp": now.isoformat()},
        )
        if user.agent_profile:
            user.agent_profile.status = "pause"
            user.agent_profile.last_status_change_at = now
        db.commit()
        currently_clocked_in = True
    elif payload.action == "clock_out":
        if not currently_clocked_in:
            raise HTTPException(status_code=409, detail="You are not currently clocked in")
        log_audit(
            db,
            "timeclock.clock_out",
            "timeclock",
            user.id,
            user,
            user.tenant_id,
            ip_address=request.client.host if request.client else None,
            details={"timestamp": now.isoformat()},
        )
        if user.agent_profile:
            user.agent_profile.status = "offline"
            user.agent_profile.last_status_change_at = now
        db.commit()
        currently_clocked_in = False

    recent = (
        db.query(AuditLog)
        .filter(
            AuditLog.actor_user_id == user.id,
            AuditLog.action.in_(["timeclock.clock_in", "timeclock.clock_out"]),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(10)
        .all()
    )

    return {
        "user": {
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role_name,
            "agent_code": user.agent_profile.agent_code if user.agent_profile else None,
        },
        "clocked_in": currently_clocked_in,
        "server_time": now.isoformat(),
        "punches": [
            {
                "id": p.id,
                "action": "CLOCK IN" if p.action == "timeclock.clock_in" else "CLOCK OUT",
                "timestamp": p.created_at.isoformat(),
            }
            for p in recent
        ],
    }


@router.get("/me")
def get_me(ctx: CurrentContext = Depends(get_tenant_context), db: Session = Depends(get_db)):
    company = None
    if ctx.tenant_id:
        company = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()

    company_default_theme = company.default_theme if company else "system"
    return {
        "user": {
            "id": ctx.user.id,
            "email": ctx.user.email,
            "full_name": ctx.user.full_name,
            "phone": ctx.user.phone,
            "role": ctx.role,
            "tenant_id": ctx.tenant_id,
            "is_email_verified": ctx.user.is_email_verified,
        },
        "preferences": {
            "theme_preference": ctx.user.theme_preference or "inherit",
            "company_default_theme": company_default_theme,
            "effective_theme": ctx.user.theme_preference or company_default_theme,
            "language": ctx.user.language,
            "timezone": ctx.user.timezone,
            "date_format": ctx.user.date_format,
            "time_format": ctx.user.time_format,
            "sidebar_collapsed": ctx.user.sidebar_collapsed,
            "notification_preferences": ctx.user.notification_preferences or {},
        },
        "tenant": {
            "id": ctx.tenant.id,
            "slug": ctx.tenant.slug,
            "name": ctx.tenant.name,
            "status": ctx.tenant.status,
        }
        if ctx.tenant
        else None,
        "branding": {
            "display_name": company.brand_display_name or company.legal_name,
            "logo_url": company.brand_logo_url,
            "primary_color": company.brand_primary_color,
        }
        if company
        else None,
    }
