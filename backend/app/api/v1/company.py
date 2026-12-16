from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.core.security import hash_password
from app.db.session import get_db
from app.models.auth import Role, User
from app.models.campaign import Campaign, CampaignAgent
from app.models.crm import Customer, Lead
from app.models.support import AuditLog
from app.models.telephony import Call
from app.models.tenant import Company
from app.models.workforce import Agent, SipExtension, Supervisor
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/company", tags=["Company Admin & Workforce"])


class CompanySettingsUpdate(BaseModel):
    legal_name: Optional[str] = None
    business_email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    country: Optional[str] = None
    timezone: Optional[str] = None
    website: Optional[str] = None
    brand_display_name: Optional[str] = None
    brand_logo_url: Optional[str] = None
    brand_primary_color: Optional[str] = None
    default_theme: Optional[str] = Field(default=None, pattern="^(light|dark|night|system)$")
    recording_retention_days: Optional[int] = Field(default=None, ge=7, le=3650)
    require_recording_consent: Optional[bool] = None
    auto_record_calls: Optional[bool] = None
    allow_manual_recording: Optional[bool] = None
    allow_agent_recording_download: Optional[bool] = None
    recording_consent_notice: Optional[str] = None
    default_caller_id: Optional[str] = None


class CreateUserRequest(BaseModel):
    email: Optional[EmailStr] = None
    agent_code: Optional[str] = Field(default=None, min_length=2, max_length=40)
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=160)
    phone: Optional[str] = None
    role: str = Field(pattern="^(company_admin|supervisor|agent)$")
    department: Optional[str] = None
    team_name: Optional[str] = None
    supervisor_id: Optional[str] = None
    sip_extension_id: Optional[str] = None
    skills: List[str] = Field(default_factory=list)


class UpdateAgentRequest(BaseModel):
    supervisor_id: Optional[str] = None
    sip_extension_id: Optional[str] = None
    skills: Optional[List[str]] = None
    agent_code: Optional[str] = None


class ChangePlanRequest(BaseModel):
    plan_code: str
    billing_cycle: str = "monthly"  # monthly | yearly


@router.get("/overview")
def company_overview(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    tid = ctx.tenant_id
    agents = db.query(Agent).filter(Agent.tenant_id == tid).all()
    supervisors_count = db.query(Supervisor).filter(Supervisor.tenant_id == tid).count()
    campaigns = db.query(Campaign).filter(Campaign.tenant_id == tid).all()
    total_customers = db.query(Customer).filter(Customer.tenant_id == tid).count()
    total_leads = db.query(Lead).filter(Lead.tenant_id == tid).count()

    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = today_start - timedelta(days=30)
    calls_today = db.query(Call).filter(Call.tenant_id == tid, Call.created_at >= today_start).all()
    calls_month = db.query(Call).filter(Call.tenant_id == tid, Call.created_at >= month_start).all()
    new_customers_month = db.query(Customer).filter(Customer.tenant_id == tid, Customer.created_at >= month_start).count()
    new_leads_month = db.query(Lead).filter(Lead.tenant_id == tid, Lead.created_at >= month_start).count()
    active_calls = sum(1 for c in calls_today if c.status in ("initiated", "ringing", "answered", "on_hold"))
    waiting_calls = sum(1 for c in calls_today if c.status == "queued")

    # Real per-agent wallboard stats
    wallboard = []
    for a in agents:
        a_calls = [c for c in calls_today if c.agent_id == a.id]
        a_answered = [c for c in a_calls if c.status in ("answered", "completed")]
        a_missed = [c for c in a_calls if c.status in ("missed", "no_answer")]
        a_dur = sum(c.duration_seconds or 0 for c in a_answered)
        a_avg = round(a_dur / len(a_answered), 1) if a_answered else 0.0
        ca = (
            db.query(Campaign)
            .join(CampaignAgent, CampaignAgent.campaign_id == Campaign.id)
            .filter(CampaignAgent.agent_id == a.id, Campaign.tenant_id == tid)
            .first()
        )
        wallboard.append(
            {
                "id": a.id,
                "full_name": a.user.full_name if a.user else "Agent",
                "email": a.user.email if a.user else "",
                "status": a.status,
                "pause_reason": a.pause_reason,
                "sip_extension": a.sip_extension.extension_number if a.sip_extension else None,
                "current_campaign": ca.name if ca else "Unassigned",
                "calls_handled": len(a_calls),
                "answered_calls": len(a_answered),
                "missed_calls": len(a_missed),
                "avg_handle_seconds": a_avg,
                "last_status_change_at": a.last_status_change_at.isoformat() if a.last_status_change_at else None,
            }
        )

    recent_logs = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == tid)
        .order_by(AuditLog.created_at.desc())
        .limit(8)
        .all()
    )

    total_m = len(calls_month)
    connected_m = sum(1 for c in calls_month if c.status in ("answered", "completed", "on_hold"))
    missed_m = sum(1 for c in calls_month if c.status in ("missed", "no_answer"))
    sla_percent = round((connected_m / total_m) * 100, 1) if total_m > 0 else 100.0

    return {
        "agents": {
            "total": len(agents),
            "ready": sum(1 for a in agents if a.status == "ready"),
            "on_call": sum(1 for a in agents if a.status == "on_call"),
            "paused": sum(1 for a in agents if a.status in ("pause", "break")),
            "offline": sum(1 for a in agents if a.status == "offline"),
        },
        "supervisors": supervisors_count,
        "campaigns": {
            "total": len(campaigns),
            "active": sum(1 for c in campaigns if c.status == "active"),
            "paused": sum(1 for c in campaigns if c.status == "paused"),
        },
        "crm": {
            "customers": total_customers,
            "leads": total_leads,
            "new_customers_month": new_customers_month,
            "new_leads_month": new_leads_month,
        },
        "calls_today": {
            "total": len(calls_today),
            "active": active_calls,
            "waiting": waiting_calls,
            "answered": sum(1 for c in calls_today if c.status in ("answered", "completed")),
            "missed": sum(1 for c in calls_today if c.status in ("missed", "no_answer")),
            "inbound": sum(1 for c in calls_today if c.direction == "inbound"),
            "outbound": sum(1 for c in calls_today if c.direction == "outbound"),
        },
        "calls_month": {
            "total": total_m,
            "connected": connected_m,
            "missed": missed_m,
            "sla_percent": sla_percent,
        },
        "wallboard": wallboard,
        "recent_activity": [
            {
                "id": l.id,
                "action": l.action,
                "actor_email": l.actor_email,
                "resource_type": l.resource_type,
                "created_at": l.created_at.isoformat(),
            }
            for l in recent_logs
        ],
    }


@router.get("/settings")
def get_company_settings(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company profile not found")
    return {
        "id": comp.id,
        "tenant_id": comp.tenant_id,
        "legal_name": comp.legal_name,
        "business_email": comp.business_email,
        "phone": comp.phone,
        "address": comp.address,
        "country": comp.country,
        "timezone": comp.timezone,
        "website": comp.website,
        "brand_display_name": comp.brand_display_name,
        "brand_logo_url": comp.brand_logo_url,
        "brand_primary_color": comp.brand_primary_color,
        "default_theme": comp.default_theme,
        "recording_retention_days": comp.recording_retention_days,
        "require_recording_consent": comp.require_recording_consent,
        "auto_record_calls": comp.auto_record_calls,
        "allow_manual_recording": comp.allow_manual_recording,
        "allow_agent_recording_download": comp.allow_agent_recording_download,
        "recording_consent_notice": comp.recording_consent_notice,
        "default_caller_id": comp.default_caller_id,
    }


@router.patch("/settings")
def update_company_settings(
    payload: CompanySettingsUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company profile not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(comp, field, val)
    log_audit(db, "company.settings_updated", "company", comp.id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"message": "Company settings updated", "id": comp.id}


@router.get("/users")
def list_company_users(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    users = db.query(User).filter(User.tenant_id == ctx.tenant_id).order_by(User.created_at.desc()).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "agent_code": u.agent_profile.agent_code if u.agent_profile else None,
            "full_name": u.full_name,
            "phone": u.phone,
            "role": u.role_name,
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat(),
        }
        for u in users
    ]


@router.post("/users", status_code=201)
def create_company_user(
    payload: CreateUserRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    agent_code = payload.agent_code.strip() if payload.agent_code else None
    if payload.role == "agent":
        if not agent_code and not payload.email:
            raise HTTPException(status_code=400, detail="Agent ID or Email is required")
        if agent_code:
            dup_code = (
                db.query(Agent)
                .filter(Agent.tenant_id == ctx.tenant_id, Agent.agent_code == agent_code)
                .first()
            )
            if dup_code:
                raise HTTPException(status_code=409, detail=f"Agent ID '{agent_code}' already exists in this company")
        safe_slug = ctx.tenant.slug if ctx.tenant else ctx.tenant_id[:8]
        user_email = payload.email.lower() if payload.email else f"{agent_code.lower()}@{safe_slug}.agent.local"
    else:
        if not payload.email:
            raise HTTPException(status_code=400, detail="Email is required for supervisors and admins")
        user_email = payload.email.lower()

    if db.query(User).filter(User.email == user_email).first():
        raise HTTPException(status_code=409, detail="Email or Agent ID already registered")

    role = db.query(Role).filter(Role.name == payload.role).first()
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role")

    user = User(
        tenant_id=ctx.tenant_id,
        email=user_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        phone=payload.phone,
        role_id=role.id,
        role_name=payload.role,
        is_active=True,
        is_email_verified=True,
    )
    db.add(user)
    db.flush()

    profile_id = None
    if payload.role == "agent":
        if payload.supervisor_id:
            sup = db.query(Supervisor).filter(Supervisor.id == payload.supervisor_id, Supervisor.tenant_id == ctx.tenant_id).first()
            if not sup:
                raise HTTPException(status_code=404, detail="Supervisor not found in company")
        if payload.sip_extension_id:
            ext = db.query(SipExtension).filter(SipExtension.id == payload.sip_extension_id, SipExtension.tenant_id == ctx.tenant_id).first()
            if not ext:
                raise HTTPException(status_code=404, detail="SIP extension not found in company")
        agent = Agent(
            tenant_id=ctx.tenant_id,
            user_id=user.id,
            agent_code=agent_code,
            supervisor_id=payload.supervisor_id,
            sip_extension_id=payload.sip_extension_id,
            skills=payload.skills,
            status="offline",
        )
        db.add(agent)
        db.flush()
        profile_id = agent.id
    elif payload.role == "supervisor":
        sup = Supervisor(
            tenant_id=ctx.tenant_id,
            user_id=user.id,
            department=payload.department,
            team_name=payload.team_name,
        )
        db.add(sup)
        db.flush()
        profile_id = sup.id

    log_audit(db, "user.created", "user", user.id, ctx.user, ctx.tenant_id, details={"role": payload.role, "agent_code": agent_code})
    db.commit()
    return {"id": user.id, "email": user.email, "agent_code": agent_code, "role": user.role_name, "profile_id": profile_id}


@router.delete("/users/{user_id}")
def deactivate_company_user(
    user_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    if user_id == ctx.user_id:
        raise HTTPException(status_code=400, detail="You cannot deactivate your own admin account")
    user = db.query(User).filter(User.id == user_id, User.tenant_id == ctx.tenant_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.is_active = False
    log_audit(db, "user.deactivated", "user", user.id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"message": "User deactivated"}


@router.get("/agents")
def list_agents(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(Agent).filter(Agent.tenant_id == ctx.tenant_id)
    if ctx.role == "supervisor":
        sup = db.query(Supervisor).filter(Supervisor.user_id == ctx.user_id, Supervisor.tenant_id == ctx.tenant_id).first()
        if sup:
            # Supervisors see agents assigned to them (or unassigned if none assigned yet)
            assigned = q.filter(Agent.supervisor_id == sup.id).all()
            agents = assigned if assigned else q.all()
        else:
            agents = []
    else:
        agents = q.all()

    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "full_name": a.user.full_name if a.user else "",
            "email": a.user.email if a.user else "",
            "status": a.status,
            "pause_reason": a.pause_reason,
            "skills": a.skills,
            "supervisor_id": a.supervisor_id,
            "sip_extension_id": a.sip_extension_id,
            "sip_extension": a.sip_extension.extension_number if a.sip_extension else None,
            "last_status_change_at": a.last_status_change_at.isoformat() if a.last_status_change_at else None,
        }
        for a in agents
    ]


@router.patch("/agents/{agent_id}")
def update_agent(
    agent_id: str,
    payload: UpdateAgentRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    data = payload.model_dump(exclude_unset=True)
    if "supervisor_id" in data and data["supervisor_id"]:
        sup = db.query(Supervisor).filter(Supervisor.id == data["supervisor_id"], Supervisor.tenant_id == ctx.tenant_id).first()
        if not sup:
            raise HTTPException(status_code=404, detail="Supervisor not found")
    if "sip_extension_id" in data and data["sip_extension_id"]:
        ext = db.query(SipExtension).filter(SipExtension.id == data["sip_extension_id"], SipExtension.tenant_id == ctx.tenant_id).first()
        if not ext:
            raise HTTPException(status_code=404, detail="SIP extension not found")
    for k, v in data.items():
        setattr(agent, k, v)
    db.commit()
    return {"id": agent.id, "status": agent.status, "supervisor_id": agent.supervisor_id, "sip_extension_id": agent.sip_extension_id}


class SupervisorAgentStatusUpdate(BaseModel):
    status: str = Field(pattern="^(ready|pause|break|offline)$")
    pause_reason: Optional[str] = None


@router.post("/agents/{agent_id}/status")
async def supervisor_set_agent_status(
    agent_id: str,
    payload: SupervisorAgentStatusUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent.status = payload.status
    agent.pause_reason = payload.pause_reason
    agent.last_status_change_at = datetime.now(timezone.utc)
    log_audit(db, "agent.status_managed", "agent", agent.id, ctx.user, ctx.tenant_id, details={"status": payload.status})
    db.commit()
    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "agent.status",
        {"agent_id": agent.id, "status": agent.status, "managed_by": ctx.user.email},
    )
    return {"id": agent.id, "status": agent.status}


@router.get("/supervisors")
def list_supervisors(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    sups = db.query(Supervisor).filter(Supervisor.tenant_id == ctx.tenant_id).all()
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "full_name": s.user.full_name if s.user else "",
            "email": s.user.email if s.user else "",
            "department": s.department,
            "team_name": s.team_name,
            "can_listen_recordings": s.can_listen_recordings,
            "assigned_agents_count": len(s.agents),
        }
        for s in sups
    ]


@router.get("/audit-logs")
def company_audit_logs(
    limit: int = Query(100, le=500),
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.tenant_id == ctx.tenant_id)
        .order_by(AuditLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return [
        {
            "id": l.id,
            "actor_email": l.actor_email,
            "actor_role": l.actor_role,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
