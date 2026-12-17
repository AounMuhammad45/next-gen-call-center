from datetime import datetime, timedelta, timezone
import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.db.session import get_db
from app.models.campaign import Campaign
from app.models.crm import Customer, Lead
from app.models.telephony import Call, CallDisposition, CallEvent, CallRecording
from app.models.vicidial_plus import (
    AgentPauseLog,
    CallerIdPool,
    CallQaAnalysis,
    CallSpySession,
    CampaignDialerConfig,
    HopperEntry,
    LeadList,
    LeadListItem,
    LeadRecycleRule,
    MessageLog,
    MessageTemplate,
    PauseCode,
    RecordingCloudObject,
    ScheduledCallback,
    VoicemailDrop,
)
from app.models.workforce import Agent
from app.services.ai_qa import analyze_call_qa, render_dynamic_script
from app.services.asterisk import asterisk_service
from app.services.s3_storage import s3_recording_storage
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/vicidial", tags=["VICIdial+ & Next-Gen Features"])


DEFAULT_PAUSE_CODES = [
    ("LUNCH", "Lunch Break", False, 45),
    ("TEA", "Tea / Coffee Break", True, 15),
    ("WASHROOM", "Washroom / Bio Break", True, 10),
    ("TRAINING", "Training / Briefing", True, 30),
    ("COACHING", "Supervisor Coaching", True, 20),
    ("TECH", "Technical / Headset Issue", True, 15),
]

DEFAULT_MESSAGE_TEMPLATES = [
    (
        "Missed Call Follow-Up",
        "whatsapp",
        "no_answer",
        "Hi {{first_name}}, we just tried reaching you regarding your inquiry. Reply here or let us know a good time to call you back!",
    ),
    (
        "Offer & Callback Confirmation",
        "whatsapp",
        "follow_up",
        "Hi {{first_name}}, thanks for speaking with us today! As discussed, here is your follow-up confirmation for {{company}}. Feel free to message us anytime.",
    ),
    (
        "Quick SMS Reminder",
        "sms",
        "callback",
        "Hi {{first_name}}, quick reminder that our specialist will call you back shortly. Reply STOP to opt out.",
    ),
]


def _ensure_default_pause_codes(db: Session, tenant_id: str) -> List[PauseCode]:
    existing = db.query(PauseCode).filter(PauseCode.tenant_id == tenant_id).order_by(PauseCode.code.asc()).all()
    if existing:
        return existing
    created = []
    for code, name, billable, max_mins in DEFAULT_PAUSE_CODES:
        pc = PauseCode(
            tenant_id=tenant_id,
            code=code,
            name=name,
            billable=billable,
            max_duration_minutes=max_mins,
            is_active=True,
        )
        db.add(pc)
        created.append(pc)
    db.commit()
    for pc in created:
        db.refresh(pc)
    return created


def _ensure_default_templates(db: Session, tenant_id: str) -> List[MessageTemplate]:
    existing = (
        db.query(MessageTemplate)
        .filter(MessageTemplate.tenant_id == tenant_id)
        .order_by(MessageTemplate.created_at.asc())
        .all()
    )
    if existing:
        return existing
    created = []
    for name, channel, category, body in DEFAULT_MESSAGE_TEMPLATES:
        tpl = MessageTemplate(
            tenant_id=tenant_id,
            name=name,
            channel=channel,
            category=category,
            body=body,
            is_active=True,
        )
        db.add(tpl)
        created.append(tpl)
    db.commit()
    for tpl in created:
        db.refresh(tpl)
    return created


def _get_or_create_campaign_config(db: Session, tenant_id: str, campaign_id: str) -> CampaignDialerConfig:
    cfg = (
        db.query(CampaignDialerConfig)
        .filter(CampaignDialerConfig.tenant_id == tenant_id, CampaignDialerConfig.campaign_id == campaign_id)
        .first()
    )
    if not cfg:
        cfg = CampaignDialerConfig(
            tenant_id=tenant_id,
            campaign_id=campaign_id,
            rebuttals=[
                {
                    "title": "Too Expensive",
                    "objection": "Customer says price is too high",
                    "response": "I completely understand. Let me show you our flexible starter option that pays for itself in the first month.",
                },
                {
                    "title": "Call Me Later",
                    "objection": "Customer is busy right now",
                    "response": "No problem at all! What exact time today or tomorrow works best for a quick 2-minute callback?",
                },
                {
                    "title": "Send Info First",
                    "objection": "Customer wants details on WhatsApp/Email",
                    "response": "I can send a short summary to your WhatsApp right now while we stay on the line for 30 seconds so I can answer any question.",
                },
            ],
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _extract_area_code(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 11 and digits.startswith("1"):
        return digits[1:4]
    if len(digits) >= 10:
        return digits[:3]
    return digits[:3] if digits else "000"


# =====================================================================
# 1. SUPERVISOR LIVE CALL SPY (LISTEN / WHISPER / BARGE-IN)
# =====================================================================
class SpyStartRequest(BaseModel):
    call_id: str
    mode: str = Field(default="listen", pattern="^(listen|whisper|barge)$")
    supervisor_endpoint: str = Field(default="PJSIP/supervisor")


@router.post("/spy/start")
async def start_call_spy(
    body: SpyStartRequest,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == body.call_id)
    if ctx.role != "super_admin":
        call = call.filter(Call.tenant_id == ctx.tenant_id)
    call_obj = call.first()
    if not call_obj:
        raise HTTPException(status_code=404, detail="Call not found")

    ari_res = await asterisk_service.start_chan_spy(
        target_channel=call_obj.asterisk_channel or call_obj.id,
        supervisor_endpoint=body.supervisor_endpoint,
        mode=body.mode,
    )

    session = CallSpySession(
        tenant_id=call_obj.tenant_id,
        call_id=call_obj.id,
        supervisor_user_id=ctx.user_id,
        target_agent_id=call_obj.agent_id,
        mode=body.mode,
        status="active",
        asterisk_channel=ari_res.get("channel_id"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(session)
    db.add(
        CallEvent(
            tenant_id=call_obj.tenant_id,
            call_id=call_obj.id,
            event_type=f"supervisor.{body.mode}",
            payload={"supervisor_user_id": ctx.user_id, "ari_connected": ari_res.get("connected", False)},
        )
    )
    db.commit()
    db.refresh(session)

    log_audit(db, ctx, f"call.spy.{body.mode}", "call", call_obj.id, {"session_id": session.id})
    await ws_manager.broadcast_to_tenant(
        call_obj.tenant_id,
        "supervisor.spy",
        {"session_id": session.id, "call_id": call_obj.id, "mode": body.mode, "status": "active"},
        roles={"company_admin", "supervisor"},
    )
    return {
        "session_id": session.id,
        "call_id": call_obj.id,
        "mode": body.mode,
        "status": session.status,
        "asterisk": ari_res,
    }


@router.post("/spy/{session_id}/stop")
async def stop_call_spy(
    session_id: str,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(CallSpySession).filter(CallSpySession.id == session_id)
    if ctx.role != "super_admin":
        q = q.filter(CallSpySession.tenant_id == ctx.tenant_id)
    session = q.first()
    if not session:
        raise HTTPException(status_code=404, detail="Spy session not found")
    session.status = "ended"
    session.ended_at = datetime.now(timezone.utc)
    db.commit()
    return {"session_id": session.id, "status": "ended"}


@router.get("/spy/active")
def list_active_spy_sessions(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(CallSpySession).filter(CallSpySession.status == "active")
    if ctx.role != "super_admin":
        q = q.filter(CallSpySession.tenant_id == ctx.tenant_id)
    rows = q.order_by(CallSpySession.started_at.desc()).limit(30).all()
    return [
        {
            "id": s.id,
            "call_id": s.call_id,
            "mode": s.mode,
            "supervisor_user_id": s.supervisor_user_id,
            "target_agent_id": s.target_agent_id,
            "started_at": s.started_at.isoformat(),
        }
        for s in rows
    ]


# =====================================================================
# 2. VOICEMAIL DROPS & AMD + CAMPAIGN EXTENDED CONFIG + DYNAMIC SCRIPTS
# =====================================================================
class VoicemailDropCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: Optional[str] = None
    audio_file_name: str = Field(..., min_length=2, max_length=255)
    audio_url: Optional[str] = None
    duration_seconds: int = Field(default=15, ge=1, le=300)


@router.get("/voicemail-drops")
def list_voicemail_drops(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(VoicemailDrop)
        .filter(VoicemailDrop.tenant_id == ctx.tenant_id, VoicemailDrop.is_active.is_(True))
        .order_by(VoicemailDrop.created_at.desc())
        .all()
    )
    return [
        {
            "id": v.id,
            "name": v.name,
            "description": v.description,
            "audio_file_name": v.audio_file_name,
            "audio_url": v.audio_url,
            "duration_seconds": v.duration_seconds,
        }
        for v in rows
    ]


@router.post("/voicemail-drops")
def create_voicemail_drop(
    body: VoicemailDropCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    vm = VoicemailDrop(tenant_id=ctx.tenant_id, **body.model_dump())
    db.add(vm)
    db.commit()
    db.refresh(vm)
    log_audit(db, ctx, "voicemail_drop.create", "voicemail_drop", vm.id)
    return {"id": vm.id, "name": vm.name, "audio_file_name": vm.audio_file_name}


@router.delete("/voicemail-drops/{drop_id}")
def delete_voicemail_drop(
    drop_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    vm = db.query(VoicemailDrop).filter(VoicemailDrop.id == drop_id, VoicemailDrop.tenant_id == ctx.tenant_id).first()
    if not vm:
        raise HTTPException(status_code=404, detail="Voicemail drop not found")
    vm.is_active = False
    db.commit()
    return {"status": "deleted"}


class DropVoicemailAction(BaseModel):
    voicemail_drop_id: Optional[str] = None
    media_uri: Optional[str] = None


@router.post("/calls/{call_id}/voicemail-drop")
async def trigger_voicemail_drop(
    call_id: str,
    body: DropVoicemailAction,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    media = body.media_uri or "sound:vm-default"
    drop_name = "Default Voicemail"
    if body.voicemail_drop_id:
        vm = (
            db.query(VoicemailDrop)
            .filter(VoicemailDrop.id == body.voicemail_drop_id, VoicemailDrop.tenant_id == ctx.tenant_id)
            .first()
        )
        if vm:
            media = vm.audio_url or f"sound:{vm.audio_file_name}"
            drop_name = vm.name

    ari_res = await asterisk_service.drop_voicemail(call.asterisk_channel or call.id, media)
    db.add(
        CallEvent(
            tenant_id=ctx.tenant_id,
            call_id=call.id,
            event_type="call.voicemail_drop",
            payload={"drop_name": drop_name, "media": media, "ari_connected": ari_res.get("connected", False)},
        )
    )
    db.commit()
    return {"call_id": call.id, "drop_name": drop_name, "asterisk": ari_res}


class CampaignConfigUpdate(BaseModel):
    amd_enabled: Optional[bool] = None
    amd_action: Optional[str] = Field(default=None, pattern="^(hangup|voicemail_drop|transfer)$")
    voicemail_drop_id: Optional[str] = None
    wrapup_seconds: Optional[int] = Field(default=None, ge=0, le=300)
    auto_ready_after_wrapup: Optional[bool] = None
    local_presence_enabled: Optional[bool] = None
    hopper_level: Optional[int] = Field(default=None, ge=5, le=1000)
    rebuttals: Optional[List[Dict[str, str]]] = None
    daily_sales_target: Optional[int] = Field(default=None, ge=1, le=10000)


@router.get("/campaigns/{campaign_id}/config")
def get_campaign_dialer_config(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    cfg = _get_or_create_campaign_config(db, ctx.tenant_id, campaign_id)
    return {
        "campaign_id": campaign_id,
        "campaign_name": camp.name,
        "script": camp.script or "",
        "amd_enabled": cfg.amd_enabled,
        "amd_action": cfg.amd_action,
        "voicemail_drop_id": cfg.voicemail_drop_id,
        "wrapup_seconds": cfg.wrapup_seconds,
        "auto_ready_after_wrapup": cfg.auto_ready_after_wrapup,
        "local_presence_enabled": cfg.local_presence_enabled,
        "hopper_level": cfg.hopper_level,
        "rebuttals": cfg.rebuttals or [],
        "daily_sales_target": cfg.daily_sales_target,
    }


@router.put("/campaigns/{campaign_id}/config")
def update_campaign_dialer_config(
    campaign_id: str,
    body: CampaignConfigUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    cfg = _get_or_create_campaign_config(db, ctx.tenant_id, campaign_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cfg, k, v)
    db.commit()
    db.refresh(cfg)
    log_audit(db, ctx, "campaign.config.update", "campaign", campaign_id)
    return {"status": "updated", "campaign_id": campaign_id, "wrapup_seconds": cfg.wrapup_seconds, "amd_enabled": cfg.amd_enabled}


class RenderScriptRequest(BaseModel):
    campaign_id: Optional[str] = None
    template: Optional[str] = None
    customer_id: Optional[str] = None
    variables: Dict[str, Any] = Field(default_factory=dict)


@router.post("/scripts/render")
def render_script_endpoint(
    body: RenderScriptRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    text = body.template or ""
    rebuttals: List[Dict[str, str]] = []
    if body.campaign_id:
        camp = db.query(Campaign).filter(Campaign.id == body.campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
        if camp:
            if not text:
                text = camp.script or "Hello {{first_name}}, this is a call from {{company}}."
            cfg = _get_or_create_campaign_config(db, ctx.tenant_id, camp.id)
            rebuttals = cfg.rebuttals or []

    merged = dict(body.variables)
    if body.customer_id:
        cust = db.query(Customer).filter(Customer.id == body.customer_id, Customer.tenant_id == ctx.tenant_id).first()
        if cust:
            merged.setdefault("first_name", cust.first_name)
            merged.setdefault("last_name", cust.last_name or "")
            merged.setdefault("full_name", f"{cust.first_name} {cust.last_name or ''}".strip())
            merged.setdefault("phone", cust.phone)
            merged.setdefault("email", cust.email or "")
            merged.setdefault("city", cust.city or "")
            merged.setdefault("company", cust.company_name or "")

    return {
        "rendered_script": render_dynamic_script(text, merged),
        "rebuttals": rebuttals,
    }


# =====================================================================
# 3. LEAD LISTS, HOPPER & AUTO LEAD RECYCLING
# =====================================================================
class LeadListCreate(BaseModel):
    list_code: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=160)
    description: Optional[str] = None
    campaign_id: Optional[str] = None


class LeadListUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    campaign_id: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("/lists")
def list_lead_lists(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    lists = db.query(LeadList).filter(LeadList.tenant_id == ctx.tenant_id).order_by(LeadList.created_at.desc()).all()
    out = []
    for ll in lists:
        lead_ids = [r[0] for r in db.query(LeadListItem.lead_id).filter(LeadListItem.list_id == ll.id).all()]
        total = len(lead_ids)
        dialed = (
            db.query(Lead).filter(Lead.id.in_(lead_ids), Lead.attempts > 0).count() if lead_ids else 0
        )
        out.append(
            {
                "id": ll.id,
                "list_code": ll.list_code,
                "name": ll.name,
                "description": ll.description,
                "campaign_id": ll.campaign_id,
                "campaign_name": ll.campaign.name if ll.campaign else None,
                "is_active": ll.is_active,
                "total_leads": total,
                "dialed_leads": dialed,
                "remaining_leads": max(0, total - dialed),
                "reset_count": ll.reset_count,
                "last_reset_at": ll.last_reset_at.isoformat() if ll.last_reset_at else None,
            }
        )
    return out


@router.post("/lists")
def create_lead_list(
    body: LeadListCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    dup = (
        db.query(LeadList)
        .filter(LeadList.tenant_id == ctx.tenant_id, LeadList.list_code == body.list_code.upper())
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="List code already exists")
    ll = LeadList(
        tenant_id=ctx.tenant_id,
        list_code=body.list_code.upper(),
        name=body.name,
        description=body.description,
        campaign_id=body.campaign_id,
        is_active=True,
    )
    db.add(ll)
    db.commit()
    db.refresh(ll)
    log_audit(db, ctx, "lead_list.create", "lead_list", ll.id)
    return {"id": ll.id, "list_code": ll.list_code, "name": ll.name}


@router.patch("/lists/{list_id}")
def update_lead_list(
    list_id: str,
    body: LeadListUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    ll = db.query(LeadList).filter(LeadList.id == list_id, LeadList.tenant_id == ctx.tenant_id).first()
    if not ll:
        raise HTTPException(status_code=404, detail="Lead list not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(ll, k, v)
    db.commit()
    return {"id": ll.id, "is_active": ll.is_active, "name": ll.name}


@router.post("/lists/{list_id}/reset")
def reset_lead_list(
    list_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    """VICIdial-style List Reset: resets non-DNC, non-converted leads in this list back to 'new' for re-dialing."""
    ll = db.query(LeadList).filter(LeadList.id == list_id, LeadList.tenant_id == ctx.tenant_id).first()
    if not ll:
        raise HTTPException(status_code=404, detail="Lead list not found")

    lead_ids = [r[0] for r in db.query(LeadListItem.lead_id).filter(LeadListItem.list_id == ll.id).all()]
    reset_leads = 0
    if lead_ids:
        leads = (
            db.query(Lead)
            .filter(Lead.id.in_(lead_ids), Lead.status.notin_(["dnc", "converted"]))
            .all()
        )
        for ld in leads:
            ld.status = "new"
            ld.attempts = 0
            ld.locked_by_agent_id = None
            ld.locked_at = None
            ld.next_call_at = None
            reset_leads += 1

    ll.reset_count += 1
    ll.last_reset_at = datetime.now(timezone.utc)
    db.commit()
    log_audit(db, ctx, "lead_list.reset", "lead_list", ll.id, {"reset_leads": reset_leads})
    return {"list_id": ll.id, "reset_leads": reset_leads, "reset_count": ll.reset_count}


class AssignLeadsToListRequest(BaseModel):
    lead_ids: List[str] = Field(default_factory=list)
    include_unassigned_campaign_leads: bool = False


@router.post("/lists/{list_id}/assign-leads")
def assign_leads_to_list(
    list_id: str,
    body: AssignLeadsToListRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    ll = db.query(LeadList).filter(LeadList.id == list_id, LeadList.tenant_id == ctx.tenant_id).first()
    if not ll:
        raise HTTPException(status_code=404, detail="Lead list not found")

    target_ids = list(body.lead_ids)
    if body.include_unassigned_campaign_leads:
        q = db.query(Lead.id).filter(Lead.tenant_id == ctx.tenant_id)
        if ll.campaign_id:
            q = q.filter(Lead.campaign_id == ll.campaign_id)
        target_ids.extend([r[0] for r in q.limit(500).all()])

    added = 0
    existing = {r[0] for r in db.query(LeadListItem.lead_id).filter(LeadListItem.list_id == ll.id).all()}
    for lid in set(target_ids):
        if lid in existing:
            continue
        lead = db.query(Lead).filter(Lead.id == lid, Lead.tenant_id == ctx.tenant_id).first()
        if not lead:
            continue
        if ll.campaign_id and not lead.campaign_id:
            lead.campaign_id = ll.campaign_id
        db.add(LeadListItem(tenant_id=ctx.tenant_id, list_id=ll.id, lead_id=lead.id))
        added += 1
    db.commit()
    return {"list_id": ll.id, "added": added}


@router.get("/hopper/{campaign_id}")
def get_campaign_hopper(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    entries = (
        db.query(HopperEntry)
        .filter(
            HopperEntry.tenant_id == ctx.tenant_id,
            HopperEntry.campaign_id == campaign_id,
            HopperEntry.status.in_(["ready", "dialing"]),
        )
        .order_by(HopperEntry.priority.desc(), HopperEntry.created_at.asc())
        .limit(100)
        .all()
    )
    return {
        "campaign_id": campaign_id,
        "count": len(entries),
        "entries": [
            {
                "id": e.id,
                "lead_id": e.lead_id,
                "phone": e.lead.phone if e.lead else None,
                "customer_name": (
                    f"{e.lead.customer.first_name} {e.lead.customer.last_name or ''}".strip()
                    if (e.lead and e.lead.customer)
                    else None
                ),
                "list_name": e.lead_list.name if e.lead_list else "Default",
                "priority": e.priority,
                "status": e.status,
                "attempts": e.lead.attempts if e.lead else 0,
            }
            for e in entries
        ],
    }


@router.post("/hopper/{campaign_id}/load")
def load_campaign_hopper(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    """Populates the campaign Hopper up to configured hopper_level from active lists or campaign leads."""
    camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")
    cfg = _get_or_create_campaign_config(db, ctx.tenant_id, campaign_id)

    current_ready = (
        db.query(HopperEntry)
        .filter(
            HopperEntry.tenant_id == ctx.tenant_id,
            HopperEntry.campaign_id == campaign_id,
            HopperEntry.status == "ready",
        )
        .count()
    )
    slots = max(0, cfg.hopper_level - current_ready)
    if slots == 0:
        return {"campaign_id": campaign_id, "loaded": 0, "hopper_ready": current_ready}

    already_in_hopper = {
        r[0]
        for r in db.query(HopperEntry.lead_id)
        .filter(
            HopperEntry.tenant_id == ctx.tenant_id,
            HopperEntry.campaign_id == campaign_id,
            HopperEntry.status.in_(["ready", "dialing"]),
        )
        .all()
    }

    now = datetime.now(timezone.utc)
    active_lists = (
        db.query(LeadList)
        .filter(
            LeadList.tenant_id == ctx.tenant_id,
            LeadList.campaign_id == campaign_id,
            LeadList.is_active.is_(True),
        )
        .all()
    )
    list_lead_map: Dict[str, str] = {}
    if active_lists:
        items = (
            db.query(LeadListItem)
            .filter(LeadListItem.list_id.in_([l.id for l in active_lists]))
            .all()
        )
        for it in items:
            list_lead_map[it.lead_id] = it.list_id

    lead_q = (
        db.query(Lead)
        .join(Customer, Customer.id == Lead.customer_id)
        .filter(
            Lead.tenant_id == ctx.tenant_id,
            Lead.campaign_id == campaign_id,
            Lead.status.in_(["new", "queued", "callback"]),
            Lead.attempts < camp.max_attempts_per_lead,
            Customer.dnc_flag.is_(False),
        )
        .order_by(Lead.priority.desc(), Lead.created_at.asc())
    )
    if list_lead_map:
        lead_q = lead_q.filter(Lead.id.in_(list(list_lead_map.keys())))

    loaded = 0
    for lead in lead_q.limit(slots * 2).all():
        if loaded >= slots:
            break
        if lead.id in already_in_hopper:
            continue
        if lead.next_call_at and lead.next_call_at > now:
            continue
        db.add(
            HopperEntry(
                tenant_id=ctx.tenant_id,
                campaign_id=campaign_id,
                lead_id=lead.id,
                list_id=list_lead_map.get(lead.id),
                priority=lead.priority,
                status="ready",
            )
        )
        loaded += 1
    db.commit()
    return {"campaign_id": campaign_id, "loaded": loaded, "hopper_ready": current_ready + loaded}


@router.delete("/hopper/{campaign_id}")
def flush_campaign_hopper(
    campaign_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    deleted = (
        db.query(HopperEntry)
        .filter(
            HopperEntry.tenant_id == ctx.tenant_id,
            HopperEntry.campaign_id == campaign_id,
            HopperEntry.status == "ready",
        )
        .delete()
    )
    db.commit()
    return {"campaign_id": campaign_id, "flushed": deleted}


class RecycleRuleCreate(BaseModel):
    campaign_id: str
    disposition_code: str = Field(..., min_length=1, max_length=60)
    attempt_delay_minutes: int = Field(default=120, ge=5, le=10080)
    max_recycle_attempts: int = Field(default=4, ge=1, le=20)


@router.get("/recycle-rules")
def list_recycle_rules(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    rules = (
        db.query(LeadRecycleRule)
        .filter(LeadRecycleRule.tenant_id == ctx.tenant_id)
        .order_by(LeadRecycleRule.created_at.desc())
        .all()
    )
    return [
        {
            "id": r.id,
            "campaign_id": r.campaign_id,
            "campaign_name": r.campaign.name if r.campaign else None,
            "disposition_code": r.disposition_code,
            "attempt_delay_minutes": r.attempt_delay_minutes,
            "max_recycle_attempts": r.max_recycle_attempts,
            "is_active": r.is_active,
        }
        for r in rules
    ]


@router.post("/recycle-rules")
def create_recycle_rule(
    body: RecycleRuleCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    rule = LeadRecycleRule(
        tenant_id=ctx.tenant_id,
        campaign_id=body.campaign_id,
        disposition_code=body.disposition_code.upper(),
        attempt_delay_minutes=body.attempt_delay_minutes,
        max_recycle_attempts=body.max_recycle_attempts,
        is_active=True,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {"id": rule.id, "disposition_code": rule.disposition_code}


@router.delete("/recycle-rules/{rule_id}")
def delete_recycle_rule(
    rule_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    rule = db.query(LeadRecycleRule).filter(LeadRecycleRule.id == rule_id, LeadRecycleRule.tenant_id == ctx.tenant_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Recycle rule not found")
    db.delete(rule)
    db.commit()
    return {"status": "deleted"}


@router.post("/recycle-rules/run")
def run_lead_recycling(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    """Recycles leads matching active disposition rules whose delay window has elapsed."""
    now = datetime.now(timezone.utc)
    rules = (
        db.query(LeadRecycleRule)
        .filter(LeadRecycleRule.tenant_id == ctx.tenant_id, LeadRecycleRule.is_active.is_(True))
        .all()
    )
    recycled_total = 0
    for rule in rules:
        cutoff = now - timedelta(minutes=rule.attempt_delay_minutes)
        leads = (
            db.query(Lead)
            .filter(
                Lead.tenant_id == ctx.tenant_id,
                Lead.campaign_id == rule.campaign_id,
                Lead.disposition_code == rule.disposition_code,
                Lead.attempts < rule.max_recycle_attempts,
                Lead.status.notin_(["new", "dnc", "converted"]),
            )
            .all()
        )
        for ld in leads:
            if ld.last_attempt_at and ld.last_attempt_at > cutoff:
                continue
            ld.status = "new"
            ld.locked_by_agent_id = None
            ld.locked_at = None
            ld.next_call_at = now
            recycled_total += 1
    db.commit()
    return {"recycled_leads": recycled_total, "rules_evaluated": len(rules)}


# =====================================================================
# 4. CUSTOM PAUSE CODES & AGENT PAUSE TRACKING
# =====================================================================
class PauseCodeCreate(BaseModel):
    code: str = Field(..., min_length=2, max_length=32)
    name: str = Field(..., min_length=2, max_length=100)
    billable: bool = False
    max_duration_minutes: int = Field(default=30, ge=1, le=240)


@router.get("/pause-codes")
def list_pause_codes(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    codes = _ensure_default_pause_codes(db, ctx.tenant_id)
    return [
        {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "billable": c.billable,
            "max_duration_minutes": c.max_duration_minutes,
            "is_active": c.is_active,
        }
        for c in codes
        if c.is_active
    ]


@router.post("/pause-codes")
def create_pause_code(
    body: PauseCodeCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    code_up = body.code.strip().upper().replace(" ", "_")
    dup = db.query(PauseCode).filter(PauseCode.tenant_id == ctx.tenant_id, PauseCode.code == code_up).first()
    if dup:
        dup.is_active = True
        dup.name = body.name
        dup.billable = body.billable
        dup.max_duration_minutes = body.max_duration_minutes
        db.commit()
        return {"id": dup.id, "code": dup.code, "name": dup.name}
    pc = PauseCode(
        tenant_id=ctx.tenant_id,
        code=code_up,
        name=body.name,
        billable=body.billable,
        max_duration_minutes=body.max_duration_minutes,
        is_active=True,
    )
    db.add(pc)
    db.commit()
    db.refresh(pc)
    return {"id": pc.id, "code": pc.code, "name": pc.name}


@router.delete("/pause-codes/{code_id}")
def delete_pause_code(
    code_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    pc = db.query(PauseCode).filter(PauseCode.id == code_id, PauseCode.tenant_id == ctx.tenant_id).first()
    if not pc:
        raise HTTPException(status_code=404, detail="Pause code not found")
    pc.is_active = False
    db.commit()
    return {"status": "deleted"}


class AgentPauseRequest(BaseModel):
    code: str
    notes: Optional[str] = None


@router.post("/agents/pause")
async def start_agent_pause(
    body: AgentPauseRequest,
    ctx: CurrentContext = Depends(require_roles("agent")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent profile not found")

    now = datetime.now(timezone.utc)
    # Close any open pause log first
    open_logs = (
        db.query(AgentPauseLog)
        .filter(AgentPauseLog.agent_id == agent.id, AgentPauseLog.ended_at.is_(None))
        .all()
    )
    for ol in open_logs:
        ol.ended_at = now
        ol.duration_seconds = max(0, int((now - ol.started_at).total_seconds()))

    pc = (
        db.query(PauseCode)
        .filter(PauseCode.tenant_id == ctx.tenant_id, PauseCode.code == body.code.upper())
        .first()
    )
    log = AgentPauseLog(
        tenant_id=ctx.tenant_id,
        agent_id=agent.id,
        pause_code_id=pc.id if pc else None,
        code=body.code.upper(),
        started_at=now,
        notes=body.notes,
    )
    agent.status = "pause"
    db.add(log)
    db.commit()
    db.refresh(log)

    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "agent.status",
        {"agent_id": agent.id, "status": "pause", "pause_code": log.code},
        roles={"company_admin", "supervisor"},
    )
    return {"pause_log_id": log.id, "code": log.code, "status": "pause", "started_at": log.started_at.isoformat()}


@router.post("/agents/resume")
async def resume_agent_from_pause(
    ctx: CurrentContext = Depends(require_roles("agent")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent profile not found")

    now = datetime.now(timezone.utc)
    open_logs = (
        db.query(AgentPauseLog)
        .filter(AgentPauseLog.agent_id == agent.id, AgentPauseLog.ended_at.is_(None))
        .all()
    )
    total_closed = 0
    for ol in open_logs:
        ol.ended_at = now
        ol.duration_seconds = max(0, int((now - ol.started_at).total_seconds()))
        total_closed += ol.duration_seconds

    agent.status = "ready"
    db.commit()
    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "agent.status",
        {"agent_id": agent.id, "status": "ready"},
        roles={"company_admin", "supervisor"},
    )
    return {"status": "ready", "closed_pause_seconds": total_closed}


@router.get("/pause-logs/summary")
def pause_logs_summary(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    logs = (
        db.query(AgentPauseLog)
        .filter(AgentPauseLog.tenant_id == ctx.tenant_id, AgentPauseLog.started_at >= since)
        .order_by(AgentPauseLog.started_at.desc())
        .limit(200)
        .all()
    )
    now = datetime.now(timezone.utc)
    by_code: Dict[str, int] = {}
    items = []
    for l in logs:
        dur = l.duration_seconds if l.ended_at else max(0, int((now - l.started_at).total_seconds()))
        by_code[l.code] = by_code.get(l.code, 0) + dur
        items.append(
            {
                "id": l.id,
                "agent_id": l.agent_id,
                "agent_name": l.agent.user.full_name if (l.agent and l.agent.user) else "Agent",
                "code": l.code,
                "started_at": l.started_at.isoformat(),
                "ended_at": l.ended_at.isoformat() if l.ended_at else None,
                "duration_seconds": dur,
                "active": l.ended_at is None,
            }
        )
    return {"by_code_seconds": by_code, "recent_logs": items}


# =====================================================================
# 5. SCHEDULED CALLBACKS (AGENT-ONLY & ANYONE + POPUP ALERTS)
# =====================================================================
class CallbackCreate(BaseModel):
    customer_id: Optional[str] = None
    lead_id: Optional[str] = None
    campaign_id: Optional[str] = None
    callback_type: str = Field(default="agent_only", pattern="^(agent_only|anyone)$")
    phone: str = Field(..., min_length=4, max_length=40)
    customer_name: Optional[str] = None
    scheduled_at: datetime
    notes: Optional[str] = None


@router.get("/callbacks")
def list_scheduled_callbacks(
    due_only: bool = Query(default=False),
    status: Optional[str] = Query(default="pending"),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(ScheduledCallback).filter(ScheduledCallback.tenant_id == ctx.tenant_id)
    if status:
        q = q.filter(ScheduledCallback.status.in_([status, "snoozed"] if status == "pending" else [status]))
    if ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if agent:
            q = q.filter(
                (ScheduledCallback.callback_type == "anyone")
                | (ScheduledCallback.assigned_agent_id == agent.id)
            )
    now = datetime.now(timezone.utc)
    rows = q.order_by(ScheduledCallback.scheduled_at.asc()).limit(100).all()
    out = []
    for cb in rows:
        sched = cb.scheduled_at if cb.scheduled_at.tzinfo else cb.scheduled_at.replace(tzinfo=timezone.utc)
        snoozed = (
            cb.snoozed_until.replace(tzinfo=timezone.utc)
            if (cb.snoozed_until and not cb.snoozed_until.tzinfo)
            else cb.snoozed_until
        )
        effective_due = snoozed if (snoozed and snoozed > sched) else sched
        is_due = cb.status in ("pending", "snoozed") and effective_due <= now + timedelta(minutes=2)
        if due_only and not is_due:
            continue
        out.append(
            {
                "id": cb.id,
                "customer_id": cb.customer_id,
                "lead_id": cb.lead_id,
                "campaign_id": cb.campaign_id,
                "callback_type": cb.callback_type,
                "phone": cb.phone,
                "customer_name": cb.customer_name or (cb.customer.first_name if cb.customer else "Customer"),
                "scheduled_at": sched.isoformat(),
                "snoozed_until": snoozed.isoformat() if snoozed else None,
                "notes": cb.notes,
                "status": cb.status,
                "is_due": is_due,
            }
        )
    return out


@router.post("/callbacks")
def create_scheduled_callback(
    body: CallbackCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    agent_id = None
    if ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        agent_id = agent.id if agent else None

    cb = ScheduledCallback(
        tenant_id=ctx.tenant_id,
        customer_id=body.customer_id,
        lead_id=body.lead_id,
        campaign_id=body.campaign_id,
        assigned_agent_id=agent_id if body.callback_type == "agent_only" else None,
        callback_type=body.callback_type,
        phone=body.phone,
        customer_name=body.customer_name,
        scheduled_at=body.scheduled_at,
        notes=body.notes,
        status="pending",
    )
    db.add(cb)
    db.commit()
    db.refresh(cb)
    return {"id": cb.id, "phone": cb.phone, "scheduled_at": cb.scheduled_at.isoformat(), "callback_type": cb.callback_type}


class SnoozeRequest(BaseModel):
    minutes: int = Field(default=10, ge=1, le=1440)


@router.post("/callbacks/{callback_id}/snooze")
def snooze_callback(
    callback_id: str,
    body: SnoozeRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    cb = (
        db.query(ScheduledCallback)
        .filter(ScheduledCallback.id == callback_id, ScheduledCallback.tenant_id == ctx.tenant_id)
        .first()
    )
    if not cb:
        raise HTTPException(status_code=404, detail="Callback not found")
    cb.status = "snoozed"
    cb.snoozed_until = datetime.now(timezone.utc) + timedelta(minutes=body.minutes)
    db.commit()
    return {"id": cb.id, "status": "snoozed", "snoozed_until": cb.snoozed_until.isoformat()}


@router.post("/callbacks/{callback_id}/complete")
def complete_callback(
    callback_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    cb = (
        db.query(ScheduledCallback)
        .filter(ScheduledCallback.id == callback_id, ScheduledCallback.tenant_id == ctx.tenant_id)
        .first()
    )
    if not cb:
        raise HTTPException(status_code=404, detail="Callback not found")
    cb.status = "completed"
    db.commit()
    return {"id": cb.id, "status": "completed"}


# =====================================================================
# 6. WARM TRANSFER / COLD TRANSFER / 3-WAY CONFERENCE (FRONTER -> CLOSER)
# =====================================================================
class TransferCallRequest(BaseModel):
    target: str = Field(..., min_length=2, max_length=80)
    transfer_type: str = Field(default="warm", pattern="^(warm|cold|conference_3way)$")
    notes: Optional[str] = None


@router.post("/calls/{call_id}/transfer")
async def transfer_active_call(
    call_id: str,
    body: TransferCallRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    ari_res = await asterisk_service.transfer_call(
        channel_id=call.asterisk_channel or call.id,
        target=body.target,
        transfer_type=body.transfer_type,
    )
    db.add(
        CallEvent(
            tenant_id=ctx.tenant_id,
            call_id=call.id,
            event_type=f"call.transfer.{body.transfer_type}",
            payload={"target": body.target, "notes": body.notes, "ari_connected": ari_res.get("connected", False)},
        )
    )
    db.commit()
    log_audit(db, ctx, f"call.transfer.{body.transfer_type}", "call", call.id, {"target": body.target})
    return {"call_id": call.id, "transfer_type": body.transfer_type, "target": body.target, "asterisk": ari_res}


# =====================================================================
# 7. CALLER ID ROTATION & LOCAL PRESENCE
# =====================================================================
class CallerIdCreate(BaseModel):
    phone_number: str = Field(..., min_length=5, max_length=40)
    label: Optional[str] = None
    area_code: Optional[str] = None
    state_region: Optional[str] = None
    campaign_id: Optional[str] = None
    daily_cap: int = Field(default=100, ge=1, le=10000)


class CallerIdUpdate(BaseModel):
    label: Optional[str] = None
    daily_cap: Optional[int] = Field(default=None, ge=1, le=10000)
    is_spam_flagged: Optional[bool] = None
    is_active: Optional[bool] = None
    calls_today: Optional[int] = Field(default=None, ge=0)


@router.get("/caller-ids")
def list_caller_ids(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(CallerIdPool)
        .filter(CallerIdPool.tenant_id == ctx.tenant_id)
        .order_by(CallerIdPool.is_spam_flagged.asc(), CallerIdPool.calls_today.asc())
        .all()
    )
    return [
        {
            "id": c.id,
            "phone_number": c.phone_number,
            "label": c.label,
            "area_code": c.area_code,
            "state_region": c.state_region,
            "campaign_id": c.campaign_id,
            "daily_cap": c.daily_cap,
            "calls_today": c.calls_today,
            "is_spam_flagged": c.is_spam_flagged,
            "is_active": c.is_active,
            "last_used_at": c.last_used_at.isoformat() if c.last_used_at else None,
        }
        for c in rows
    ]


@router.post("/caller-ids")
def create_caller_id(
    body: CallerIdCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    dup = (
        db.query(CallerIdPool)
        .filter(CallerIdPool.tenant_id == ctx.tenant_id, CallerIdPool.phone_number == body.phone_number)
        .first()
    )
    if dup:
        raise HTTPException(status_code=409, detail="Caller ID number already in pool")
    cid = CallerIdPool(
        tenant_id=ctx.tenant_id,
        phone_number=body.phone_number,
        label=body.label,
        area_code=body.area_code or _extract_area_code(body.phone_number),
        state_region=body.state_region,
        campaign_id=body.campaign_id,
        daily_cap=body.daily_cap,
    )
    db.add(cid)
    db.commit()
    db.refresh(cid)
    return {"id": cid.id, "phone_number": cid.phone_number, "area_code": cid.area_code}


@router.patch("/caller-ids/{cid_id}")
def update_caller_id(
    cid_id: str,
    body: CallerIdUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    cid = db.query(CallerIdPool).filter(CallerIdPool.id == cid_id, CallerIdPool.tenant_id == ctx.tenant_id).first()
    if not cid:
        raise HTTPException(status_code=404, detail="Caller ID not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cid, k, v)
    db.commit()
    return {"id": cid.id, "is_spam_flagged": cid.is_spam_flagged, "is_active": cid.is_active}


@router.delete("/caller-ids/{cid_id}")
def delete_caller_id(
    cid_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    cid = db.query(CallerIdPool).filter(CallerIdPool.id == cid_id, CallerIdPool.tenant_id == ctx.tenant_id).first()
    if not cid:
        raise HTTPException(status_code=404, detail="Caller ID not found")
    db.delete(cid)
    db.commit()
    return {"status": "deleted"}


class SelectCallerIdRequest(BaseModel):
    destination: str
    campaign_id: Optional[str] = None


@router.post("/caller-ids/select")
def select_local_presence_caller_id(
    body: SelectCallerIdRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    """Selects best healthy Caller ID: exact area code match first (Local Presence), else least-used non-spam number."""
    dest_area = _extract_area_code(body.destination)
    base_q = db.query(CallerIdPool).filter(
        CallerIdPool.tenant_id == ctx.tenant_id,
        CallerIdPool.is_active.is_(True),
        CallerIdPool.is_spam_flagged.is_(False),
        CallerIdPool.calls_today < CallerIdPool.daily_cap,
    )
    if body.campaign_id:
        base_q = base_q.filter((CallerIdPool.campaign_id == body.campaign_id) | (CallerIdPool.campaign_id.is_(None)))

    local_match = base_q.filter(CallerIdPool.area_code == dest_area).order_by(CallerIdPool.calls_today.asc()).first()
    chosen = local_match or base_q.order_by(CallerIdPool.calls_today.asc(), CallerIdPool.last_used_at.asc().nullsfirst()).first()
    if not chosen:
        return {"selected": None, "matched_local_presence": False, "destination_area_code": dest_area}

    chosen.calls_today += 1
    chosen.last_used_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "selected": chosen.phone_number,
        "caller_id_pool_id": chosen.id,
        "area_code": chosen.area_code,
        "matched_local_presence": chosen.area_code == dest_area,
        "calls_today": chosen.calls_today,
    }


# =====================================================================
# 8. AI CALL SUMMARY, SENTIMENT & AUTO-QA SCORING
# =====================================================================
class QaAnalyzeRequest(BaseModel):
    call_id: str
    recording_id: Optional[str] = None
    transcript_or_notes: Optional[str] = None
    reviewer_notes: Optional[str] = None


@router.get("/qa")
def list_qa_analyses(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(CallQaAnalysis)
    if ctx.role != "super_admin":
        q = q.filter(CallQaAnalysis.tenant_id == ctx.tenant_id)
    rows = q.order_by(CallQaAnalysis.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "call_id": r.call_id,
            "recording_id": r.recording_id,
            "summary": r.summary,
            "sentiment": r.sentiment,
            "sentiment_score": r.sentiment_score,
            "qa_score": r.qa_score,
            "compliance_checks": r.compliance_checks,
            "action_items": r.action_items,
            "key_topics": r.key_topics,
            "transcript_excerpt": r.transcript_excerpt,
            "reviewer_notes": r.reviewer_notes,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


@router.post("/qa/analyze")
def run_ai_qa_analysis(
    body: QaAnalyzeRequest,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(Call).filter(Call.id == body.call_id)
    if ctx.role != "super_admin":
        q = q.filter(Call.tenant_id == ctx.tenant_id)
    call = q.first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    rec = None
    if body.recording_id:
        rec = db.query(CallRecording).filter(CallRecording.id == body.recording_id).first()

    disp_code = call.disposition.code if call.disposition else None
    text_source = body.transcript_or_notes or call.notes or ""
    result = analyze_call_qa(
        transcript_or_notes=text_source,
        duration_seconds=call.duration_seconds or (rec.duration_seconds if rec else 0),
        disposition_code=disp_code,
        consent_verified=rec.consent_verified if rec else True,
        dnc_respected=not (call.customer.dnc_flag if call.customer else False),
    )

    qa = CallQaAnalysis(
        tenant_id=call.tenant_id,
        call_id=call.id,
        recording_id=rec.id if rec else body.recording_id,
        summary=result["summary"],
        sentiment=result["sentiment"],
        sentiment_score=result["sentiment_score"],
        qa_score=result["qa_score"],
        compliance_checks=result["compliance_checks"],
        action_items=result["action_items"],
        key_topics=result["key_topics"],
        transcript_excerpt=result["transcript_excerpt"],
        analyzed_by=result["analyzed_by"],
        reviewer_notes=body.reviewer_notes,
    )
    db.add(qa)
    db.commit()
    db.refresh(qa)
    return {
        "id": qa.id,
        "call_id": qa.call_id,
        "recording_id": qa.recording_id,
        **result,
    }


# =====================================================================
# 9. 1-CLICK WHATSAPP & SMS FOLLOW-UP
# =====================================================================
class MessageTemplateCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms)$")
    category: str = Field(default="follow_up", max_length=40)
    body: str = Field(..., min_length=3)


@router.get("/message-templates")
def list_message_templates(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rows = _ensure_default_templates(db, ctx.tenant_id)
    return [
        {"id": t.id, "name": t.name, "channel": t.channel, "category": t.category, "body": t.body}
        for t in rows
        if t.is_active
    ]


@router.post("/message-templates")
def create_message_template(
    body: MessageTemplateCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    tpl = MessageTemplate(tenant_id=ctx.tenant_id, **body.model_dump(), is_active=True)
    db.add(tpl)
    db.commit()
    db.refresh(tpl)
    return {"id": tpl.id, "name": tpl.name, "channel": tpl.channel}


@router.delete("/message-templates/{tpl_id}")
def delete_message_template(
    tpl_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    tpl = db.query(MessageTemplate).filter(MessageTemplate.id == tpl_id, MessageTemplate.tenant_id == ctx.tenant_id).first()
    if not tpl:
        raise HTTPException(status_code=404, detail="Template not found")
    tpl.is_active = False
    db.commit()
    return {"status": "deleted"}


class SendMessageRequest(BaseModel):
    channel: str = Field(default="whatsapp", pattern="^(whatsapp|sms)$")
    recipient_phone: str = Field(..., min_length=5, max_length=40)
    template_id: Optional[str] = None
    custom_body: Optional[str] = None
    customer_id: Optional[str] = None
    lead_id: Optional[str] = None
    call_id: Optional[str] = None
    variables: Dict[str, Any] = Field(default_factory=dict)


@router.post("/messages/send")
def send_followup_message(
    body: SendMessageRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    raw_body = body.custom_body or ""
    if body.template_id and not raw_body:
        tpl = (
            db.query(MessageTemplate)
            .filter(MessageTemplate.id == body.template_id, MessageTemplate.tenant_id == ctx.tenant_id)
            .first()
        )
        if tpl:
            raw_body = tpl.body
    if not raw_body:
        raw_body = "Hi {{first_name}}, following up on our call today!"

    merged = dict(body.variables)
    if body.customer_id:
        cust = db.query(Customer).filter(Customer.id == body.customer_id, Customer.tenant_id == ctx.tenant_id).first()
        if cust:
            merged.setdefault("first_name", cust.first_name)
            merged.setdefault("company", cust.company_name or "our team")
    merged.setdefault("first_name", "there")
    merged.setdefault("company", "our team")

    rendered = render_dynamic_script(raw_body, merged)
    digits = re.sub(r"\D", "", body.recipient_phone)
    wa_me_url = f"https://wa.me/{digits}?text={quote(rendered)}" if body.channel == "whatsapp" else None
    sms_uri = f"sms:{body.recipient_phone}?body={quote(rendered)}" if body.channel == "sms" else None

    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    log = MessageLog(
        tenant_id=ctx.tenant_id,
        customer_id=body.customer_id,
        lead_id=body.lead_id,
        call_id=body.call_id,
        agent_id=agent.id if agent else None,
        template_id=body.template_id,
        channel=body.channel,
        recipient_phone=body.recipient_phone,
        rendered_body=rendered,
        status="opened_link" if body.channel == "whatsapp" else "queued",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return {
        "id": log.id,
        "channel": body.channel,
        "recipient_phone": body.recipient_phone,
        "rendered_body": rendered,
        "wa_me_url": wa_me_url,
        "sms_uri": sms_uri,
        "status": log.status,
    }


@router.get("/messages/logs")
def list_message_logs(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(MessageLog)
        .filter(MessageLog.tenant_id == ctx.tenant_id)
        .order_by(MessageLog.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": m.id,
            "channel": m.channel,
            "recipient_phone": m.recipient_phone,
            "rendered_body": m.rendered_body,
            "status": m.status,
            "created_at": m.created_at.isoformat() if m.created_at else None,
        }
        for m in rows
    ]


# =====================================================================
# 10. LIVE TV WALLBOARD & SALES LEADERBOARD
# =====================================================================
@router.get("/wallboard")
def live_tv_wallboard(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    is_owner = ctx.role == "super_admin"

    agent_q = db.query(Agent)
    call_q = db.query(Call).filter(Call.created_at >= today_start)
    active_q = db.query(Call).filter(Call.status.in_(["initiated", "queued", "ringing", "answered", "on_hold"]))
    camp_q = db.query(Campaign).filter(Campaign.status == "active")
    cfg_q = db.query(CampaignDialerConfig)
    cb_q = db.query(ScheduledCallback).filter(ScheduledCallback.status.in_(["pending", "snoozed"]))

    if not is_owner:
        agent_q = agent_q.filter(Agent.tenant_id == ctx.tenant_id)
        call_q = call_q.filter(Call.tenant_id == ctx.tenant_id)
        active_q = active_q.filter(Call.tenant_id == ctx.tenant_id)
        camp_q = camp_q.filter(Campaign.tenant_id == ctx.tenant_id)
        cfg_q = cfg_q.filter(CampaignDialerConfig.tenant_id == ctx.tenant_id)
        cb_q = cb_q.filter(ScheduledCallback.tenant_id == ctx.tenant_id)

    agents = agent_q.all()
    today_calls = call_q.all()
    active_calls = active_q.all()
    active_campaigns = camp_q.all()
    configs = cfg_q.all()

    daily_target = sum(c.daily_sales_target for c in configs) or 25
    sales_today = sum(
        1
        for c in today_calls
        if c.disposition and (c.disposition.category == "positive" or c.disposition.code.upper() in ("SALE", "SOLD", "CONVERTED"))
    )
    answered_today = sum(1 for c in today_calls if c.status in ("answered", "completed"))
    talk_seconds_today = sum(c.duration_seconds or 0 for c in today_calls)

    # Top Agents Leaderboard
    agent_stats: Dict[str, Dict[str, Any]] = {}
    for a in agents:
        agent_stats[a.id] = {
            "agent_id": a.id,
            "name": a.user.full_name if a.user else f"Agent {a.id[:6]}",
            "status": a.status,
            "calls": 0,
            "sales": 0,
            "talk_seconds": 0,
        }
    for c in today_calls:
        if c.agent_id and c.agent_id in agent_stats:
            agent_stats[c.agent_id]["calls"] += 1
            agent_stats[c.agent_id]["talk_seconds"] += c.duration_seconds or 0
            if c.disposition and (c.disposition.category == "positive" or c.disposition.code.upper() in ("SALE", "SOLD", "CONVERTED")):
                agent_stats[c.agent_id]["sales"] += 1

    leaderboard = sorted(
        agent_stats.values(),
        key=lambda x: (x["sales"], x["calls"], x["talk_seconds"]),
        reverse=True,
    )[:10]

    return {
        "updated_at": now.isoformat(),
        "kpis": {
            "total_calls_today": len(today_calls),
            "answered_today": answered_today,
            "answer_rate_pct": round((answered_today / len(today_calls)) * 100, 1) if today_calls else 0.0,
            "sales_today": sales_today,
            "daily_sales_target": daily_target,
            "target_progress_pct": min(100.0, round((sales_today / daily_target) * 100, 1)) if daily_target else 0.0,
            "avg_talk_seconds": round(talk_seconds_today / answered_today) if answered_today else 0,
            "active_calls": sum(1 for c in active_calls if c.status != "queued"),
            "waiting_queue": sum(1 for c in active_calls if c.status == "queued"),
            "agents_ready": sum(1 for a in agents if a.status == "ready"),
            "agents_on_call": sum(1 for a in agents if a.status == "on_call"),
            "agents_paused": sum(1 for a in agents if a.status in ("pause", "break")),
            "agents_offline": sum(1 for a in agents if a.status == "offline"),
            "active_campaigns": len(active_campaigns),
            "pending_callbacks": cb_q.count(),
        },
        "leaderboard": leaderboard,
    }


# =====================================================================
# 11. CLOUD S3 RECORDINGS SYNC & STATUS
# =====================================================================
@router.get("/s3/status")
def get_s3_storage_status(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(RecordingCloudObject)
    if ctx.role != "super_admin":
        q = q.filter(RecordingCloudObject.tenant_id == ctx.tenant_id)
    synced_count = q.count()
    synced_bytes = db.query(func.coalesce(func.sum(RecordingCloudObject.file_size_bytes), 0)).scalar() or 0
    return {
        **s3_recording_storage.get_status(),
        "synced_recordings": synced_count,
        "synced_mb": round(synced_bytes / (1024 * 1024), 2),
    }


@router.post("/recordings/{recording_id}/sync-s3")
async def sync_recording_to_s3(
    recording_id: str,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(CallRecording).filter(CallRecording.id == recording_id)
    if ctx.role != "super_admin":
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)
    rec = q.first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found")

    if not os.path.isfile(rec.file_path):
        raise HTTPException(status_code=404, detail="Local recording file not found on disk")

    with open(rec.file_path, "rb") as fh:
        raw_bytes = fh.read()

    key = f"tenants/{rec.tenant_id}/recordings/{rec.file_name}"
    ok, msg = await s3_recording_storage.upload_bytes(key, raw_bytes, content_type=rec.mime_type)
    if not ok:
        raise HTTPException(status_code=502, detail=msg)

    existing = db.query(RecordingCloudObject).filter(RecordingCloudObject.recording_id == rec.id).first()
    now = datetime.now(timezone.utc)
    if existing:
        existing.s3_key = key
        existing.file_size_bytes = len(raw_bytes)
        existing.uploaded_at = now
    else:
        db.add(
            RecordingCloudObject(
                tenant_id=rec.tenant_id,
                recording_id=rec.id,
                storage_provider="s3",
                s3_bucket=s3_recording_storage.get_status()["bucket"],
                s3_key=key,
                s3_endpoint=s3_recording_storage.get_status()["endpoint"],
                file_size_bytes=len(raw_bytes),
                uploaded_at=now,
            )
        )
    db.commit()
    return {"recording_id": rec.id, "s3_key": key, "status": "synced", "bytes": len(raw_bytes)}
