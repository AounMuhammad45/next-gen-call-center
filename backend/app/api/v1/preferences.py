from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, get_tenant_context, log_audit
from app.db.session import get_db
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.crm import Customer, Lead
from app.models.telephony import Call, CallRecording
from app.models.tenant import Company, Tenant

router = APIRouter(tags=["User Preferences & Global Search"])


class UserPreferencesUpdate(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    phone: Optional[str] = None
    theme_preference: Optional[str] = Field(default=None, pattern="^(light|dark|night|system|inherit)$")
    language: Optional[str] = Field(default=None, pattern="^(en|es|fr|de|ar|ur)$")
    timezone: Optional[str] = Field(default=None, min_length=2, max_length=64)
    date_format: Optional[str] = Field(default=None, pattern="^(YYYY-MM-DD|MM/DD/YYYY|DD/MM/YYYY)$")
    time_format: Optional[str] = Field(default=None, pattern="^(12h|24h)$")
    sidebar_collapsed: Optional[bool] = None
    notification_preferences: Optional[Dict[str, Any]] = None


@router.get("/preferences/me")
def get_my_preferences(
    ctx: CurrentContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    u = ctx.user
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first() if ctx.tenant_id else None
    company_default_theme = comp.default_theme if comp else "system"
    effective_theme = u.theme_preference or company_default_theme
    return {
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "theme_preference": u.theme_preference or "inherit",
        "company_default_theme": company_default_theme,
        "effective_theme": effective_theme,
        "language": u.language,
        "timezone": u.timezone,
        "date_format": u.date_format,
        "time_format": u.time_format,
        "sidebar_collapsed": u.sidebar_collapsed,
        "notification_preferences": u.notification_preferences or {},
    }


@router.patch("/preferences/me")
def update_my_preferences(
    payload: UserPreferencesUpdate,
    ctx: CurrentContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == ctx.user_id).first()
    data = payload.model_dump(exclude_unset=True)
    if "theme_preference" in data:
        u.theme_preference = None if data["theme_preference"] == "inherit" else data["theme_preference"]
        del data["theme_preference"]
    for k, v in data.items():
        setattr(u, k, v)
    log_audit(db, "user.preferences_updated", "user", u.id, u, u.tenant_id)
    db.commit()
    db.refresh(u)

    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first() if ctx.tenant_id else None
    company_default_theme = comp.default_theme if comp else "system"
    return {
        "full_name": u.full_name,
        "phone": u.phone,
        "theme_preference": u.theme_preference or "inherit",
        "company_default_theme": company_default_theme,
        "effective_theme": u.theme_preference or company_default_theme,
        "language": u.language,
        "timezone": u.timezone,
        "date_format": u.date_format,
        "time_format": u.time_format,
        "sidebar_collapsed": u.sidebar_collapsed,
        "notification_preferences": u.notification_preferences or {},
    }


@router.get("/search")
def global_search(
    q: str = Query(..., min_length=2, max_length=120),
    ctx: CurrentContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    """Strict tenant-isolated global search across entities."""
    term = f"%{q.strip()}%"
    results: Dict[str, list] = {
        "companies": [],
        "customers": [],
        "leads": [],
        "campaigns": [],
        "calls": [],
        "recordings": [],
    }

    if ctx.role == "super_admin":
        tenants = (
            db.query(Tenant)
            .filter(Tenant.is_deleted.is_(False), or_(Tenant.name.ilike(term), Tenant.slug.ilike(term)))
            .limit(8)
            .all()
        )
        results["companies"] = [{"id": t.id, "name": t.name, "slug": t.slug, "status": t.status} for t in tenants]
        return results

    tid = ctx.tenant_id
    customers = (
        db.query(Customer)
        .filter(
            Customer.tenant_id == tid,
            or_(
                Customer.first_name.ilike(term),
                Customer.last_name.ilike(term),
                Customer.phone.ilike(term),
                Customer.email.ilike(term),
            ),
        )
        .limit(6)
        .all()
    )
    results["customers"] = [
        {"id": c.id, "name": f"{c.first_name} {c.last_name or ''}".strip(), "phone": c.phone, "email": c.email}
        for c in customers
    ]

    leads = (
        db.query(Lead)
        .filter(Lead.tenant_id == tid, Lead.phone.ilike(term))
        .limit(6)
        .all()
    )
    results["leads"] = [{"id": l.id, "phone": l.phone, "status": l.status} for l in leads]

    campaigns = (
        db.query(Campaign)
        .filter(Campaign.tenant_id == tid, Campaign.name.ilike(term))
        .limit(6)
        .all()
    )
    results["campaigns"] = [
        {"id": c.id, "name": c.name, "status": c.status, "dialing_mode": c.dialing_mode}
        for c in campaigns
    ]

    calls = (
        db.query(Call)
        .filter(Call.tenant_id == tid, or_(Call.destination.ilike(term), Call.caller_id.ilike(term), Call.id.ilike(term)))
        .limit(6)
        .all()
    )
    results["calls"] = [
        {"id": c.id, "destination": c.destination, "direction": c.direction, "status": c.status}
        for c in calls
    ]

    if ctx.role in ("company_admin", "supervisor"):
        recs = (
            db.query(CallRecording)
            .filter(
                CallRecording.tenant_id == tid,
                CallRecording.status != "deleted",
                or_(CallRecording.file_name.ilike(term), CallRecording.call_id.ilike(term)),
            )
            .limit(6)
            .all()
        )
        results["recordings"] = [
            {"id": r.id, "file_name": r.file_name, "call_id": r.call_id, "duration_seconds": r.duration_seconds}
            for r in recs
        ]

    return results
