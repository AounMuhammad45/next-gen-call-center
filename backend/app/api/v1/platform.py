from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.core.middleware import rate_limiter
from app.db.session import get_db
from app.models.auth import User
from app.models.campaign import Campaign
from app.models.support import AuditLog, Notification
from app.models.telephony import Call
from app.models.tenant import GlobalConfig, Tenant
from app.models.workforce import Agent
from app.services.asterisk import asterisk_service
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/platform", tags=["Super Admin / Platform Owner"])


class DeleteCompanyRequest(BaseModel):
    confirm_slug: str


class GlobalConfigUpdate(BaseModel):
    value: Dict[str, Any]
    description: Optional[str] = None


class AnnouncementRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2)
    notification_type: str = "announcement"  # announcement | maintenance
    tenant_id: Optional[str] = None  # NULL = all tenants


@router.get("/overview")
async def platform_overview(
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    tenants = db.query(Tenant).filter(Tenant.is_deleted.is_(False)).all()
    total_companies = len(tenants)
    active_companies = sum(1 for t in tenants if t.status == "active")
    suspended_companies = sum(1 for t in tenants if t.status == "suspended")
    pending_companies = sum(1 for t in tenants if t.status == "pending")

    total_users = db.query(User).count()
    total_agents = db.query(Agent).count()
    active_campaigns = db.query(Campaign).filter(Campaign.status == "active").count()
    total_campaigns = db.query(Campaign).count()

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    calls_today = db.query(Call).filter(Call.created_at >= today_start).count()
    total_calls = db.query(Call).count()

    # Registration trend by month (real DB timestamps)
    reg_buckets: Dict[str, int] = {}
    for t in tenants:
        key = t.created_at.strftime("%Y-%m") if t.created_at else "Unknown"
        reg_buckets[key] = reg_buckets.get(key, 0) + 1
    registration_trend = [{"period": k, "companies": v} for k, v in sorted(reg_buckets.items())]

    # Top performing companies by call & agent volume
    top_companies = []
    for t in tenants[:10]:
        u_cnt = db.query(User).filter(User.tenant_id == t.id).count()
        a_cnt = db.query(Agent).filter(Agent.tenant_id == t.id).count()
        c_cnt = db.query(Call).filter(Call.tenant_id == t.id).count()
        camp_cnt = db.query(Campaign).filter(Campaign.tenant_id == t.id).count()
        top_companies.append(
            {
                "id": t.id,
                "name": t.name,
                "slug": t.slug,
                "status": t.status,
                "users": u_cnt,
                "agents": a_cnt,
                "campaigns": camp_cnt,
                "calls": c_cnt,
            }
        )
    top_companies.sort(key=lambda x: (x["calls"], x["agents"]), reverse=True)

    recent_logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(10).all()
    recent_activity = [
        {
            "id": l.id,
            "action": l.action,
            "actor_email": l.actor_email or "system",
            "resource_type": l.resource_type,
            "created_at": l.created_at.isoformat(),
        }
        for l in recent_logs
    ]

    asterisk_health = await asterisk_service.check_health()

    return {
        "companies": {
            "total": total_companies,
            "active": active_companies,
            "suspended": suspended_companies,
            "pending": pending_companies,
        },
        "users": {"total_users": total_users, "total_agents": total_agents},
        "campaigns": {"active_campaigns": active_campaigns, "total_campaigns": total_campaigns},
        "calls": {"calls_today": calls_today, "total_calls": total_calls},
        "registration_trend": registration_trend,
        "top_companies": top_companies[:6],
        "recent_activity": recent_activity,
        "system_health": {
            "database": "healthy",
            "redis": "connected" if rate_limiter.redis_connected else "fallback_in_memory",
            "websockets": ws_manager.stats(),
            "asterisk": asterisk_health,
        },
    }


@router.get("/companies")
def list_companies(
    status_filter: Optional[str] = Query(None, alias="status"),
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(Tenant).filter(Tenant.is_deleted.is_(False))
    if status_filter:
        q = q.filter(Tenant.status == status_filter)
    tenants = q.order_by(Tenant.created_at.desc()).all()

    result = []
    for t in tenants:
        comp = t.company
        agent_count = db.query(Agent).filter(Agent.tenant_id == t.id).count()
        user_count = db.query(User).filter(User.tenant_id == t.id).count()
        campaign_count = db.query(Campaign).filter(Campaign.tenant_id == t.id).count()
        result.append(
            {
                "id": t.id,
                "slug": t.slug,
                "name": t.name,
                "status": t.status,
                "business_email": comp.business_email if comp else None,
                "phone": comp.phone if comp else None,
                "country": comp.country if comp else None,
                "created_at": t.created_at.isoformat(),
                "usage": {
                    "users": user_count,
                    "agents": agent_count,
                    "campaigns": campaign_count,
                },
            }
        )
    return result


@router.post("/companies/{tenant_id}/approve")
def approve_company(
    tenant_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted.is_(False)).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company not found")
    tenant.status = "active"
    log_audit(db, "company.approved", "tenant", tenant.id, ctx.user, tenant.id, ip_address=request.client.host if request.client else None)
    db.commit()
    return {"id": tenant.id, "status": tenant.status}


@router.post("/companies/{tenant_id}/suspend")
def suspend_company(
    tenant_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted.is_(False)).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company not found")
    tenant.status = "suspended"
    db.query(Campaign).filter(Campaign.tenant_id == tenant.id, Campaign.status == "active").update({"status": "paused"})
    log_audit(db, "company.suspended", "tenant", tenant.id, ctx.user, tenant.id, ip_address=request.client.host if request.client else None)
    db.commit()
    return {"id": tenant.id, "status": tenant.status}


@router.post("/companies/{tenant_id}/activate")
def activate_company(
    tenant_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted.is_(False)).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company not found")
    tenant.status = "active"
    log_audit(db, "company.activated", "tenant", tenant.id, ctx.user, tenant.id, ip_address=request.client.host if request.client else None)
    db.commit()
    return {"id": tenant.id, "status": tenant.status}


@router.delete("/companies/{tenant_id}")
def delete_company(
    tenant_id: str,
    payload: DeleteCompanyRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id, Tenant.is_deleted.is_(False)).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Company not found")
    if payload.confirm_slug != tenant.slug:
        raise HTTPException(
            status_code=400,
            detail=f"Safeguard failed: confirm_slug must exactly match '{tenant.slug}'",
        )
    tenant.is_deleted = True
    tenant.status = "deleted"
    db.query(User).filter(User.tenant_id == tenant.id).update({"is_active": False})
    db.query(Campaign).filter(Campaign.tenant_id == tenant.id, Campaign.status == "active").update({"status": "stopped"})
    log_audit(db, "company.deleted", "tenant", tenant.id, ctx.user, tenant.id, ip_address=request.client.host if request.client else None)
    db.commit()
    return {"message": f"Company '{tenant.name}' safely deactivated and soft-deleted"}


@router.get("/audit-logs")
def get_platform_audit_logs(
    limit: int = Query(100, le=500),
    tenant_id: Optional[str] = None,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog)
    if tenant_id:
        q = q.filter(AuditLog.tenant_id == tenant_id)
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "tenant_id": l.tenant_id,
            "actor_email": l.actor_email,
            "actor_role": l.actor_role,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "ip_address": l.ip_address,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/config")
def get_global_config(
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    configs = db.query(GlobalConfig).all()
    return [{"key": c.key, "value": c.value, "description": c.description} for c in configs]


@router.put("/config/{key}")
def upsert_global_config(
    key: str,
    payload: GlobalConfigUpdate,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    cfg = db.query(GlobalConfig).filter(GlobalConfig.key == key).first()
    if cfg:
        cfg.value = payload.value
        if payload.description is not None:
            cfg.description = payload.description
    else:
        cfg = GlobalConfig(key=key, value=payload.value, description=payload.description)
        db.add(cfg)
    log_audit(db, "config.updated", "global_config", key, ctx.user)
    db.commit()
    return {"key": cfg.key, "value": cfg.value}


@router.post("/announcements", status_code=201)
async def create_announcement(
    payload: AnnouncementRequest,
    ctx: CurrentContext = Depends(require_roles("super_admin")),
    db: Session = Depends(get_db),
):
    notif = Notification(
        tenant_id=payload.tenant_id,
        notification_type=payload.notification_type,
        title=payload.title,
        message=payload.message,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    if payload.tenant_id:
        await ws_manager.broadcast_to_tenant(
            payload.tenant_id,
            "notification.new",
            {"id": notif.id, "title": notif.title, "message": notif.message, "type": notif.notification_type},
        )
    return {"id": notif.id, "title": notif.title, "tenant_id": notif.tenant_id}
