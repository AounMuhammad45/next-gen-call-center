from datetime import datetime, timezone
import os
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentContext, log_audit, require_roles
from app.core.security import decrypt_secret
from app.db.session import get_db
from app.models.campaign import CallQueue, Campaign, CampaignAgent
from app.models.crm import Customer, FollowUp, Lead
from app.models.telephony import Call, CallDisposition, CallEvent, CallRecording
from app.models.workforce import Agent, SipProvider, Supervisor
from app.services.asterisk import TelephonyUnavailableError, asterisk_service
from app.services.dialer_engine import (
    check_lead_compliance,
    claim_next_lead_for_agent,
    is_within_calling_schedule,
    select_agent_for_inbound_queue,
)
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/dialer", tags=["Dialer Engine, Agent Desktop & Recordings"])


class AgentStatusUpdate(BaseModel):
    status: str = Field(pattern="^(ready|pause|break|wrap_up|offline)$")
    pause_reason: Optional[str] = None


class PreviewNextRequest(BaseModel):
    campaign_id: str
    ignore_schedule: bool = False


class OriginateCallRequest(BaseModel):
    destination: str = Field(min_length=3, max_length=40)
    campaign_id: Optional[str] = None
    lead_id: Optional[str] = None
    customer_id: Optional[str] = None
    dial_mode: str = Field(default="manual", pattern="^(manual|preview|progressive|predictive)$")


class CallControlRequest(BaseModel):
    action: str = Field(pattern="^(hold|resume|transfer|hangup)$")
    target: Optional[str] = None


class DispositionSubmitRequest(BaseModel):
    disposition_id: str
    notes: Optional[str] = None
    callback_at: Optional[datetime] = None


class InboundRouteRequest(BaseModel):
    queue_id: str
    caller_number: str
    did_number: Optional[str] = None


@router.get("/agent/state")
async def get_agent_state(
    ctx: CurrentContext = Depends(require_roles("agent", "supervisor", "company_admin")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    assigned_campaigns = []
    daily_stats = {"total_calls": 0, "answered_calls": 0, "total_talk_seconds": 0}
    softphone = None
    follow_ups = []

    if agent:
        ca_rows = (
            db.query(Campaign)
            .join(CampaignAgent, CampaignAgent.campaign_id == Campaign.id)
            .filter(Campaign.tenant_id == ctx.tenant_id, CampaignAgent.agent_id == agent.id)
            .all()
        )
        assigned_campaigns = [
            {
                "id": c.id,
                "name": c.name,
                "dialing_mode": c.dialing_mode,
                "status": c.status,
                "script": c.script,
            }
            for c in ca_rows
        ]
        calls_today = (
            db.query(Call)
            .filter(Call.tenant_id == ctx.tenant_id, Call.agent_id == agent.id, Call.created_at >= today_start)
            .all()
        )
        daily_stats = {
            "total_calls": len(calls_today),
            "answered_calls": sum(1 for c in calls_today if c.status in ("answered", "completed")),
            "total_talk_seconds": sum(c.duration_seconds or 0 for c in calls_today),
        }
        if agent.sip_extension:
            softphone = {
                "extension_number": agent.sip_extension.extension_number,
                "sip_username": agent.sip_extension.sip_username,
                "sip_password": decrypt_secret(agent.sip_extension.sip_secret_encrypted),
                "wss_url": settings.ASTERISK_WSS_URL,
                "sip_domain": settings.ASTERISK_SIP_DOMAIN,
                "webrtc_enabled": agent.sip_extension.webrtc_enabled,
            }
        fus = (
            db.query(FollowUp)
            .filter(FollowUp.tenant_id == ctx.tenant_id, FollowUp.assigned_agent_id == agent.id, FollowUp.status == "pending")
            .order_by(FollowUp.scheduled_at.asc())
            .limit(20)
            .all()
        )
        follow_ups = [
            {
                "id": f.id,
                "customer_id": f.customer_id,
                "customer_name": f"{f.customer.first_name} {f.customer.last_name or ''}".strip() if f.customer else "",
                "customer_phone": f.customer.phone if f.customer else "",
                "scheduled_at": f.scheduled_at.isoformat(),
                "notes": f.notes,
            }
            for f in fus
        ]

    telephony = await asterisk_service.check_health()
    return {
        "agent": {
            "id": agent.id,
            "agent_code": agent.agent_code,
            "status": agent.status,
            "pause_reason": agent.pause_reason,
            "skills": agent.skills,
        }
        if agent
        else None,
        "assigned_campaigns": assigned_campaigns,
        "daily_stats": daily_stats,
        "softphone": softphone,
        "telephony_status": telephony,
        "follow_ups": follow_ups,
    }


@router.post("/agent/status")
async def update_agent_status(
    payload: AgentStatusUpdate,
    ctx: CurrentContext = Depends(require_roles("agent")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent profile not found")

    agent.status = payload.status
    agent.pause_reason = payload.pause_reason if payload.status in ("pause", "break") else None
    agent.last_status_change_at = datetime.now(timezone.utc)

    # If agent becomes unavailable, release any locked queued leads so they are not stuck
    if payload.status != "ready":
        db.query(Lead).filter(
            Lead.tenant_id == ctx.tenant_id,
            Lead.locked_by_agent_id == agent.id,
            Lead.status == "queued",
        ).update({"status": "new", "locked_by_agent_id": None, "locked_at": None})

    db.commit()
    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "agent.status",
        {
            "agent_id": agent.id,
            "full_name": ctx.user.full_name,
            "status": agent.status,
            "pause_reason": agent.pause_reason,
        },
    )
    return {"agent_id": agent.id, "status": agent.status, "pause_reason": agent.pause_reason}


@router.post("/preview/next")
def get_next_preview_lead(
    payload: PreviewNextRequest,
    ctx: CurrentContext = Depends(require_roles("agent")),
    db: Session = Depends(get_db),
):
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent profile not found")

    camp = db.query(Campaign).filter(Campaign.id == payload.campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
    if not camp:
        raise HTTPException(status_code=404, detail="Campaign not found")

    lead, err = claim_next_lead_for_agent(
        db=db,
        tenant_id=ctx.tenant_id,
        campaign=camp,
        agent=agent,
        ignore_schedule=payload.ignore_schedule,
    )
    if err or not lead:
        raise HTTPException(status_code=409, detail=err or "No lead available")

    c = lead.customer
    return {
        "lead": {
            "id": lead.id,
            "phone": lead.phone,
            "status": lead.status,
            "attempts": lead.attempts,
            "priority": lead.priority,
        },
        "customer": {
            "id": c.id,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "email": c.email,
            "phone": c.phone,
            "alt_phone": c.alt_phone,
            "city": c.city,
            "country": c.country,
            "timezone": c.timezone,
            "company_name": c.company_name,
            "custom_fields": c.custom_fields or {},
            "consent_status": c.consent_status,
            "dnc_flag": c.dnc_flag,
        },
        "campaign": {"id": camp.id, "name": camp.name, "script": camp.script},
    }


@router.post("/calls/originate")
async def originate_outbound_call(
    payload: OriginateCallRequest,
    ctx: CurrentContext = Depends(require_roles("agent", "supervisor", "company_admin")),
    db: Session = Depends(get_db),
):
    """
    Originates a real outbound call through configured Asterisk PBX & authorized SIP trunk.
    Enforces DNC, customer consent, campaign rules, and never fakes calls if Asterisk is unreachable.
    """
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    if ctx.role == "agent" and agent and agent.status not in ("ready", "on_call"):
        raise HTTPException(status_code=409, detail=f"Agent must be 'ready' to originate calls (current={agent.status})")

    customer = None
    if payload.customer_id:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id, Customer.tenant_id == ctx.tenant_id).first()
    if not customer:
        customer = db.query(Customer).filter(Customer.tenant_id == ctx.tenant_id, Customer.phone == payload.destination).first()

    if customer and customer.dnc_flag:
        raise HTTPException(status_code=403, detail="Compliance block: Destination is on the Do Not Call (DNC) list")
    if customer and customer.consent_status != "granted":
        raise HTTPException(status_code=403, detail="Compliance block: Customer calling consent is not granted")

    campaign = None
    caller_id = None
    if payload.campaign_id:
        campaign = db.query(Campaign).filter(Campaign.id == payload.campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
        if not campaign:
            raise HTTPException(status_code=404, detail="Campaign not found")
        if campaign.status != "active":
            raise HTTPException(status_code=409, detail=f"Campaign is not active (status={campaign.status})")
        caller_id = campaign.caller_id
        if payload.lead_id and customer:
            lead = db.query(Lead).filter(Lead.id == payload.lead_id, Lead.tenant_id == ctx.tenant_id).first()
            if lead:
                ok, reason = check_lead_compliance(campaign, lead, customer, ignore_schedule=False)
                if not ok:
                    raise HTTPException(status_code=403, detail=reason)

    # Resolve authorized SIP provider & verified caller ID
    sip_provider = (
        db.query(SipProvider)
        .filter(SipProvider.tenant_id == ctx.tenant_id, SipProvider.is_active.is_(True))
        .first()
    )
    if not sip_provider:
        raise HTTPException(
            status_code=400,
            detail="No active authorized SIP provider configured for this company. Configure a SIP trunk first.",
        )

    verified_caller_id = caller_id or sip_provider.verified_caller_id
    endpoint = f"PJSIP/{agent.sip_extension.sip_username}" if (agent and agent.sip_extension) else f"PJSIP/{payload.destination}@{sip_provider.name}"

    call = Call(
        tenant_id=ctx.tenant_id,
        direction="outbound",
        dial_mode=payload.dial_mode,
        status="initiated",
        caller_id=verified_caller_id,
        destination=payload.destination,
        agent_id=agent.id if agent else None,
        campaign_id=campaign.id if campaign else None,
        customer_id=customer.id if customer else None,
        lead_id=payload.lead_id,
        started_at=datetime.now(timezone.utc),
    )
    db.add(call)
    db.flush()

    try:
        ari_channel = await asterisk_service.originate_call(
            endpoint=endpoint,
            destination=payload.destination,
            caller_id=verified_caller_id,
            tenant_id=ctx.tenant_id,
            call_id=call.id,
        )
        call.asterisk_uniqueid = ari_channel.get("id")
        call.asterisk_channel = ari_channel.get("name")
        call.status = "ringing"
        if agent:
            agent.status = "on_call"
        if payload.lead_id:
            lead = db.query(Lead).filter(Lead.id == payload.lead_id, Lead.tenant_id == ctx.tenant_id).first()
            if lead:
                lead.attempts += 1
                lead.last_attempt_at = datetime.now(timezone.utc)
                lead.status = "dialing"
        db.add(CallEvent(tenant_id=ctx.tenant_id, call_id=call.id, event_type="originated", payload=ari_channel))
        db.commit()
    except TelephonyUnavailableError as exc:
        call.status = "failed"
        db.add(CallEvent(tenant_id=ctx.tenant_id, call_id=call.id, event_type="telephony_unavailable", payload={"error": str(exc)}))
        db.commit()
        raise HTTPException(status_code=503, detail=str(exc))

    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "call.started",
        {"call_id": call.id, "destination": call.destination, "agent_id": call.agent_id, "status": call.status},
    )
    return {"call_id": call.id, "status": call.status, "asterisk_channel": call.asterisk_channel}


class DemoCallLogRequest(BaseModel):
    destination: str = Field(min_length=3, max_length=40)
    direction: str = Field(default="outbound", pattern="^(inbound|outbound)$")
    status: str = Field(default="completed", pattern="^(completed|answered|missed|busy|no_answer)$")
    duration_seconds: int = Field(default=0, ge=0)
    campaign_id: Optional[str] = None
    lead_id: Optional[str] = None
    customer_id: Optional[str] = None
    notes: Optional[str] = None


@router.post("/calls/demo-log", status_code=201)
async def log_demo_call(
    payload: DemoCallLogRequest,
    ctx: CurrentContext = Depends(require_roles("agent", "supervisor", "company_admin")),
    db: Session = Depends(get_db),
):
    """
    Explicitly labelled DEMO MODE call logger when Asterisk PBX is not connected.
    Saves call history & duration to PostgreSQL with dial_mode='demo' (never pretends to be a real SIP call).
    """
    agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
    now = datetime.now(timezone.utc)
    call = Call(
        tenant_id=ctx.tenant_id,
        direction=payload.direction,
        dial_mode="demo",
        status=payload.status,
        caller_id=(agent.agent_code if agent and agent.agent_code else "DEMO-AGENT"),
        destination=payload.destination,
        agent_id=agent.id if agent else None,
        campaign_id=payload.campaign_id,
        customer_id=payload.customer_id,
        lead_id=payload.lead_id,
        started_at=now,
        ended_at=now,
        duration_seconds=payload.duration_seconds,
        notes=payload.notes,
    )
    db.add(call)
    db.flush()
    db.add(
        CallEvent(
            tenant_id=ctx.tenant_id,
            call_id=call.id,
            event_type="demo.completed",
            payload={"mode": "demo", "duration_seconds": payload.duration_seconds},
        )
    )
    db.commit()
    return {"call_id": call.id, "dial_mode": "demo", "status": call.status, "duration_seconds": call.duration_seconds}


@router.post("/calls/{call_id}/control")
async def control_active_call(
    call_id: str,
    payload: CallControlRequest,
    ctx: CurrentContext = Depends(require_roles("agent", "supervisor", "company_admin")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    if not call.asterisk_uniqueid:
        raise HTTPException(status_code=409, detail="Call has no active Asterisk channel")

    try:
        res = await asterisk_service.control_channel(call.asterisk_uniqueid, payload.action, payload.target)
    except TelephonyUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if payload.action == "hold":
        call.status = "on_hold"
    elif payload.action == "resume":
        call.status = "answered"
    elif payload.action == "hangup":
        call.status = "completed"
        call.ended_at = datetime.now(timezone.utc)
    db.add(CallEvent(tenant_id=ctx.tenant_id, call_id=call.id, event_type=f"control.{payload.action}", payload={"target": payload.target}))
    db.commit()
    return res


@router.post("/calls/{call_id}/disposition")
async def submit_call_disposition(
    call_id: str,
    payload: DispositionSubmitRequest,
    ctx: CurrentContext = Depends(require_roles("agent", "supervisor", "company_admin")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    disp = (
        db.query(CallDisposition)
        .filter(CallDisposition.id == payload.disposition_id, CallDisposition.tenant_id == ctx.tenant_id)
        .first()
    )
    if not disp:
        raise HTTPException(status_code=404, detail="Disposition not found")

    call.disposition_id = disp.id
    if payload.notes:
        call.notes = payload.notes

    if call.lead_id:
        lead = db.query(Lead).filter(Lead.id == call.lead_id, Lead.tenant_id == ctx.tenant_id).first()
        if lead:
            lead.disposition_code = disp.code
            lead.locked_by_agent_id = None
            lead.locked_at = None
            if disp.marks_dnc:
                lead.status = "dnc"
            elif disp.category == "positive":
                lead.status = "converted"
            elif disp.requires_callback:
                lead.status = "callback"
                lead.next_call_at = payload.callback_at
            else:
                lead.status = "contacted"

    if disp.marks_dnc and call.customer_id:
        customer = db.query(Customer).filter(Customer.id == call.customer_id, Customer.tenant_id == ctx.tenant_id).first()
        if customer:
            customer.dnc_flag = True
            customer.dnc_reason = f"Disposition {disp.code}"

    if disp.requires_callback and payload.callback_at and call.customer_id:
        db.add(
            FollowUp(
                tenant_id=ctx.tenant_id,
                customer_id=call.customer_id,
                lead_id=call.lead_id,
                assigned_agent_id=call.agent_id,
                scheduled_at=payload.callback_at,
                notes=payload.notes or f"Callback ({disp.name})",
                status="pending",
            )
        )

    db.commit()
    return {"call_id": call.id, "disposition": disp.code, "marks_dnc": disp.marks_dnc}


@router.post("/inbound/route")
async def route_inbound_call(
    payload: InboundRouteRequest,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    """Routes an incoming call through queue rules, business hours, and agent selection strategy."""
    queue = db.query(CallQueue).filter(CallQueue.id == payload.queue_id, CallQueue.tenant_id == ctx.tenant_id).first()
    if not queue:
        raise HTTPException(status_code=404, detail="Call queue not found")

    in_hours = is_within_calling_schedule("UTC", queue.business_hours_start, queue.business_hours_end, [0, 1, 2, 3, 4, 5, 6])
    agent, reason = select_agent_for_inbound_queue(db, ctx.tenant_id, queue) if in_hours else (None, "after_hours")

    call = Call(
        tenant_id=ctx.tenant_id,
        direction="inbound",
        dial_mode="inbound",
        status="ringing" if agent else ("missed" if not in_hours else "queued"),
        caller_id=payload.caller_number,
        destination=payload.did_number or queue.extension or queue.name,
        queue_id=queue.id,
        agent_id=agent.id if agent else None,
        started_at=datetime.now(timezone.utc),
    )
    db.add(call)
    db.flush()
    db.add(
        CallEvent(
            tenant_id=ctx.tenant_id,
            call_id=call.id,
            event_type="inbound.routed",
            payload={"queue": queue.name, "strategy": reason, "in_business_hours": in_hours},
        )
    )
    db.commit()

    if agent:
        await ws_manager.send_to_user(
            agent.user_id,
            "call.incoming",
            {"call_id": call.id, "caller_number": payload.caller_number, "queue_name": queue.name},
        )
    return {
        "call_id": call.id,
        "status": call.status,
        "in_business_hours": in_hours,
        "routed_agent_id": agent.id if agent else None,
        "routing_reason": reason,
        "after_hours_action": None if in_hours else queue.after_hours_action,
    }


@router.get("/calls")
def list_calls(
    direction: Optional[str] = None,
    status: Optional[str] = None,
    campaign_id: Optional[str] = None,
    limit: int = Query(100, le=500),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(Call).filter(Call.tenant_id == ctx.tenant_id)
    if ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if agent:
            q = q.filter(Call.agent_id == agent.id)
    if direction:
        q = q.filter(Call.direction == direction)
    if status:
        q = q.filter(Call.status == status)
    if campaign_id:
        q = q.filter(Call.campaign_id == campaign_id)

    calls = q.order_by(Call.created_at.desc()).limit(limit).all()
    return [
        {
            "id": c.id,
            "direction": c.direction,
            "dial_mode": c.dial_mode,
            "status": c.status,
            "caller_id": c.caller_id,
            "destination": c.destination,
            "agent_id": c.agent_id,
            "campaign_id": c.campaign_id,
            "campaign_name": c.campaign.name if c.campaign else None,
            "customer_id": c.customer_id,
            "disposition": c.disposition.name if c.disposition else None,
            "duration_seconds": c.duration_seconds,
            "notes": c.notes,
            "created_at": c.created_at.isoformat(),
        }
        for c in calls
    ]


@router.get("/recordings")
def list_recordings(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(CallRecording).filter(CallRecording.tenant_id == ctx.tenant_id)
    if ctx.role == "supervisor":
        sup = db.query(Supervisor).filter(Supervisor.user_id == ctx.user_id, Supervisor.tenant_id == ctx.tenant_id).first()
        if sup and not sup.can_listen_recordings:
            raise HTTPException(status_code=403, detail="Supervisor is not permitted to access call recordings")
    elif ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if not agent:
            return []
        q = q.join(Call, CallRecording.call_id == Call.id).filter(
            Call.agent_id == agent.id, CallRecording.access_level == "agent"
        )

    recs = q.order_by(CallRecording.created_at.desc()).limit(100).all()
    return [
        {
            "id": r.id,
            "call_id": r.call_id,
            "file_name": r.file_name,
            "duration_seconds": r.duration_seconds,
            "consent_verified": r.consent_verified,
            "access_level": r.access_level,
            "retention_until": r.retention_until.isoformat() if r.retention_until else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in recs
    ]


@router.get("/recordings/{recording_id}/stream")
def stream_recording(
    recording_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(CallRecording)
        .filter(CallRecording.id == recording_id, CallRecording.tenant_id == ctx.tenant_id)
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found")

    if ctx.role == "supervisor":
        sup = db.query(Supervisor).filter(Supervisor.user_id == ctx.user_id, Supervisor.tenant_id == ctx.tenant_id).first()
        if sup and not sup.can_listen_recordings:
            raise HTTPException(status_code=403, detail="Recording playback permission denied")
    elif ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if not agent or rec.access_level != "agent" or (rec.call and rec.call.agent_id != agent.id):
            raise HTTPException(status_code=403, detail="Recording playback permission denied")

    log_audit(db, "recording.accessed", "call_recording", rec.id, ctx.user, ctx.tenant_id)
    db.commit()

    if not os.path.isfile(rec.file_path):
        raise HTTPException(status_code=404, detail="Recording audio file not found on storage volume")

    return FileResponse(rec.file_path, media_type=rec.mime_type, filename=rec.file_name)
