from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.db.session import get_db
from app.models.campaign import Campaign, CampaignAgent, CampaignSupervisor
from app.models.crm import Lead
from app.models.telephony import Call
from app.models.workforce import Agent, SipProvider, Supervisor
from app.services.dialer_engine import calculate_pacing_plan
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/campaigns", tags=["Campaign Management"])


class CampaignCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: Optional[str] = None
    direction: str = Field(default="outbound", pattern="^(outbound|inbound|blended)$")
    dialing_mode: str = Field(default="preview", pattern="^(manual|preview|progressive|predictive)$")
    sip_provider_id: Optional[str] = None
    caller_id: Optional[str] = None
    script: Optional[str] = None
    schedule_timezone: str = "UTC"
    calling_hours_start: str = "09:00"
    calling_hours_end: str = "20:00"
    calling_days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    max_attempts_per_lead: int = Field(default=3, ge=1, le=10)
    retry_delay_minutes: int = Field(default=60, ge=5, le=1440)
    max_concurrent_calls: int = Field(default=10, ge=1, le=200)
    predictive_ratio: float = Field(default=1.2, ge=1.0, le=2.0)
    max_abandon_rate: float = Field(default=0.03, ge=0.01, le=0.05)
    require_consent: bool = True
    enforce_dnc: bool = True
    record_calls: bool = True


class CampaignUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    dialing_mode: Optional[str] = None
    sip_provider_id: Optional[str] = None
    caller_id: Optional[str] = None
    script: Optional[str] = None
    schedule_timezone: Optional[str] = None
    calling_hours_start: Optional[str] = None
    calling_hours_end: Optional[str] = None
    calling_days: Optional[List[int]] = None
    max_attempts_per_lead: Optional[int] = None
    max_concurrent_calls: Optional[int] = None
    predictive_ratio: Optional[float] = Field(default=None, ge=1.0, le=2.0)
    max_abandon_rate: Optional[float] = Field(default=None, ge=0.01, le=0.05)
    require_consent: Optional[bool] = None
    enforce_dnc: Optional[bool] = None
    record_calls: Optional[bool] = None


class AssignIdsRequest(BaseModel):
    ids: List[str]


@router.get("")
def list_campaigns(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(Campaign).filter(Campaign.tenant_id == ctx.tenant_id)
    if ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if not agent:
            return []
        q = q.join(CampaignAgent, CampaignAgent.campaign_id == Campaign.id).filter(CampaignAgent.agent_id == agent.id)

    campaigns = q.order_by(Campaign.created_at.desc()).all()
    results = []
    for c in campaigns:
        total_leads = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id, Lead.campaign_id == c.id).count()
        total_calls = db.query(Call).filter(Call.tenant_id == ctx.tenant_id, Call.campaign_id == c.id).count()
        results.append(
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "direction": c.direction,
                "dialing_mode": c.dialing_mode,
                "status": c.status,
                "caller_id": c.caller_id,
                "sip_provider_id": c.sip_provider_id,
                "schedule_timezone": c.schedule_timezone,
                "calling_hours_start": c.calling_hours_start,
                "calling_hours_end": c.calling_hours_end,
                "calling_days": c.calling_days,
                "max_concurrent_calls": c.max_concurrent_calls,
                "predictive_ratio": c.predictive_ratio,
                "max_abandon_rate": c.max_abandon_rate,
                "require_consent": c.require_consent,
                "enforce_dnc": c.enforce_dnc,
                "record_calls": c.record_calls,
                "assigned_agent_ids": [ca.agent_id for ca in c.agents],
                "assigned_supervisor_ids": [cs.supervisor_id for cs in c.supervisors],
                "total_leads": total_leads,
                "total_calls": total_calls,
                "created_at": c.created_at.isoformat(),
            }
        )
    return results


@router.post("", status_code=201)
def create_campaign(
    payload: CampaignCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    if payload.sip_provider_id:
        prov = (
            db.query(SipProvider)
            .filter(SipProvider.id == payload.sip_provider_id, SipProvider.tenant_id == ctx.tenant_id)
            .first()
        )
        if not prov:
            raise HTTPException(status_code=404, detail="SIP provider not found")

    camp = Campaign(tenant_id=ctx.tenant_id, **payload.model_dump())
    db.add(camp)
    log_audit(db, "campaign.created", "campaign", camp.id, ctx.user, ctx.tenant_id, details={"name": camp.name})
    db.commit()
    db.refresh(camp)
    return {"id": camp.id, "name": camp.name, "status": camp.status, "dialing_mode": camp.dialing_mode}


@router.patch("/{campaign_id}")
def update_campaign(
    campaign_id: str,
    payload: CampaignUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(camp, k, v)
    log_audit(db, "campaign.updated", "campaign", camp.id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"id": camp.id, "name": camp.name, "status": camp.status}


@router.delete("/{campaign_id}")
def delete_campaign(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    if camp.status == "active":
        raise HTTPException(status_code=400, detail="Safeguard: Stop or pause an active campaign before deleting it")
    db.delete(camp)
    log_audit(db, "campaign.deleted", "campaign", campaign_id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"message": "Campaign deleted"}


@router.post("/{campaign_id}/activate")
async def activate_campaign(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    camp.status = "active"
    log_audit(db, "campaign.activated", "campaign", camp.id, ctx.user, ctx.tenant_id)
    db.commit()
    await ws_manager.broadcast_to_tenant(ctx.tenant_id, "campaign.status", {"campaign_id": camp.id, "status": "active"})
    return {"id": camp.id, "status": camp.status}


@router.post("/{campaign_id}/pause")
async def pause_campaign(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    camp.status = "paused"
    log_audit(db, "campaign.paused", "campaign", camp.id, ctx.user, ctx.tenant_id)
    db.commit()
    await ws_manager.broadcast_to_tenant(ctx.tenant_id, "campaign.status", {"campaign_id": camp.id, "status": "paused"})
    return {"id": camp.id, "status": camp.status}


@router.post("/{campaign_id}/stop")
async def stop_campaign(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    camp.status = "stopped"
    log_audit(db, "campaign.stopped", "campaign", camp.id, ctx.user, ctx.tenant_id)
    db.commit()
    await ws_manager.broadcast_to_tenant(ctx.tenant_id, "campaign.status", {"campaign_id": camp.id, "status": "stopped"})
    return {"id": camp.id, "status": camp.status}


@router.post("/{campaign_id}/emergency-stop")
async def emergency_stop_campaign(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    camp.status = "emergency_stopped"
    # Release all queued/locked leads immediately
    db.query(Lead).filter(
        Lead.tenant_id == ctx.tenant_id,
        Lead.campaign_id == camp.id,
        Lead.status == "queued",
    ).update({"status": "new", "locked_by_agent_id": None, "locked_at": None})
    log_audit(db, "campaign.emergency_stop", "campaign", camp.id, ctx.user, ctx.tenant_id)
    db.commit()
    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "campaign.emergency_stop",
        {"campaign_id": camp.id, "campaign_name": camp.name, "triggered_by": ctx.user.email},
    )
    return {"id": camp.id, "status": camp.status, "message": "Emergency stop executed"}


@router.post("/{campaign_id}/agents")
def assign_agents(
    campaign_id: str,
    payload: AssignIdsRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    added = 0
    for agent_id in payload.ids:
        agent = db.query(Agent).filter(Agent.id == agent_id, Agent.tenant_id == ctx.tenant_id).first()
        if not agent:
            continue
        exists = (
            db.query(CampaignAgent)
            .filter(CampaignAgent.campaign_id == camp.id, CampaignAgent.agent_id == agent.id)
            .first()
        )
        if not exists:
            db.add(CampaignAgent(tenant_id=ctx.tenant_id, campaign_id=camp.id, agent_id=agent.id))
            added += 1
    db.commit()
    return {"assigned": added}


@router.post("/{campaign_id}/supervisors")
def assign_supervisors(
    campaign_id: str,
    payload: AssignIdsRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    added = 0
    for sup_id in payload.ids:
        sup = db.query(Supervisor).filter(Supervisor.id == sup_id, Supervisor.tenant_id == ctx.tenant_id).first()
        if not sup:
            continue
        exists = (
            db.query(CampaignSupervisor)
            .filter(CampaignSupervisor.campaign_id == camp.id, CampaignSupervisor.supervisor_id == sup.id)
            .first()
        )
        if not exists:
            db.add(CampaignSupervisor(tenant_id=ctx.tenant_id, campaign_id=camp.id, supervisor_id=sup.id))
            added += 1
    db.commit()
    return {"assigned": added}


@router.post("/{campaign_id}/assign-leads")
def assign_leads_to_campaign(
    campaign_id: str,
    payload: AssignIdsRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    updated = (
        db.query(Lead)
        .filter(Lead.tenant_id == ctx.tenant_id, Lead.id.in_(payload.ids))
        .update({"campaign_id": camp.id}, synchronize_session=False)
    )
    db.commit()
    return {"assigned_leads": updated}


@router.get("/{campaign_id}/stats")
def campaign_stats(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")

    pacing = calculate_pacing_plan(db, ctx.tenant_id, camp)
    leads = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id, Lead.campaign_id == camp.id).all()
    calls = db.query(Call).filter(Call.tenant_id == ctx.tenant_id, Call.campaign_id == camp.id).all()
    return {
        "campaign_id": camp.id,
        "name": camp.name,
        "pacing": pacing,
        "leads": {
            "total": len(leads),
            "new": sum(1 for l in leads if l.status == "new"),
            "queued": sum(1 for l in leads if l.status == "queued"),
            "contacted": sum(1 for l in leads if l.status == "contacted"),
            "converted": sum(1 for l in leads if l.status == "converted"),
            "dnc": sum(1 for l in leads if l.status == "dnc"),
        },
        "calls": {
            "total": len(calls),
            "answered": sum(1 for c in calls if c.status in ("answered", "completed")),
            "missed": sum(1 for c in calls if c.status in ("missed", "no_answer")),
            "busy": sum(1 for c in calls if c.status == "busy"),
            "failed": sum(1 for c in calls if c.status == "failed"),
        },
    }
