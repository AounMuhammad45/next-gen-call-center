from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.core.security import decrypt_secret, encrypt_secret
from app.db.session import get_db
from app.models.campaign import CallQueue, IvrConfiguration
from app.models.telephony import Call, CallDisposition, CallEvent
from app.models.workforce import SipExtension, SipProvider
from app.services.asterisk import asterisk_service
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/telephony", tags=["Asterisk Telephony, SIP, Queues & IVR"])


class SipProviderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    host: str = Field(min_length=3, max_length=255)
    port: int = Field(default=5060, ge=1, le=65535)
    transport: str = Field(default="udp", pattern="^(udp|tcp|tls)$")
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=4, max_length=255)
    verified_caller_id: str = Field(min_length=3, max_length=40)
    outbound_proxy: Optional[str] = None
    codecs: str = "ulaw,alaw,opus"


class SipExtensionCreate(BaseModel):
    extension_number: str = Field(min_length=2, max_length=20)
    sip_secret: str = Field(min_length=8, max_length=128)
    webrtc_enabled: bool = True
    transport: str = Field(default="wss", pattern="^(wss|udp|tcp|tls)$")
    caller_id_name: Optional[str] = None


class CallQueueCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    extension: Optional[str] = None
    routing_strategy: str = Field(default="round_robin", pattern="^(round_robin|least_recent|skill_based|ring_all)$")
    required_skill: Optional[str] = None
    max_wait_seconds: int = Field(default=300, ge=15, le=3600)
    business_hours_start: str = "09:00"
    business_hours_end: str = "18:00"
    after_hours_action: str = "voicemail"
    after_hours_target: Optional[str] = None


class IvrCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    did_number: Optional[str] = None
    welcome_message: str = Field(min_length=3)
    menu_options: List[Dict[str, Any]] = Field(default_factory=list)
    timeout_seconds: int = Field(default=10, ge=3, le=60)
    timeout_action: str = "repeat"
    business_hours_only: bool = True
    after_hours_message: Optional[str] = None


class DispositionCreate(BaseModel):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    category: str = Field(default="neutral", pattern="^(positive|negative|neutral|dnc|callback)$")
    marks_dnc: bool = False
    requires_callback: bool = False


class AsteriskEventPayload(BaseModel):
    call_id: str
    event_type: str
    status: Optional[str] = None
    asterisk_uniqueid: Optional[str] = None
    asterisk_channel: Optional[str] = None
    duration_seconds: Optional[int] = None
    payload: Dict[str, Any] = Field(default_factory=dict)


@router.get("/status")
async def telephony_status(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor", "agent")),
):
    return await asterisk_service.check_health()


@router.get("/sip-providers")
def list_sip_providers(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    providers = db.query(SipProvider).filter(SipProvider.tenant_id == ctx.tenant_id).all()
    return [
        {
            "id": p.id,
            "name": p.name,
            "host": p.host,
            "port": p.port,
            "transport": p.transport,
            "username": p.username,
            "verified_caller_id": p.verified_caller_id,
            "outbound_proxy": p.outbound_proxy,
            "codecs": p.codecs,
            "is_active": p.is_active,
            "registration_status": p.registration_status,
            "credentials_encrypted": bool(p.password_encrypted),
        }
        for p in providers
    ]


@router.post("/sip-providers", status_code=201)
def create_sip_provider(
    payload: SipProviderCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    provider = SipProvider(
        tenant_id=ctx.tenant_id,
        name=payload.name,
        host=payload.host,
        port=payload.port,
        transport=payload.transport,
        username=payload.username,
        password_encrypted=encrypt_secret(payload.password),
        verified_caller_id=payload.verified_caller_id,
        outbound_proxy=payload.outbound_proxy,
        codecs=payload.codecs,
        registration_status="configured",
    )
    db.add(provider)
    log_audit(db, "sip_provider.created", "sip_provider", provider.id, ctx.user, ctx.tenant_id, details={"host": payload.host})
    db.commit()
    db.refresh(provider)
    return {"id": provider.id, "name": provider.name, "verified_caller_id": provider.verified_caller_id}


@router.delete("/sip-providers/{provider_id}")
def delete_sip_provider(
    provider_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    prov = db.query(SipProvider).filter(SipProvider.id == provider_id, SipProvider.tenant_id == ctx.tenant_id).first()
    if not prov:
        raise HTTPException(status_code=404, detail="SIP provider not found")
    db.delete(prov)
    log_audit(db, "sip_provider.deleted", "sip_provider", provider_id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"message": "SIP provider removed"}


@router.get("/extensions")
def list_sip_extensions(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    exts = db.query(SipExtension).filter(SipExtension.tenant_id == ctx.tenant_id).all()
    return [
        {
            "id": e.id,
            "extension_number": e.extension_number,
            "sip_username": e.sip_username,
            "webrtc_enabled": e.webrtc_enabled,
            "transport": e.transport,
            "caller_id_name": e.caller_id_name,
            "status": e.status,
            "is_active": e.is_active,
        }
        for e in exts
    ]


@router.post("/extensions", status_code=201)
def create_sip_extension(
    payload: SipExtensionCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    exists = (
        db.query(SipExtension)
        .filter(SipExtension.tenant_id == ctx.tenant_id, SipExtension.extension_number == payload.extension_number)
        .first()
    )
    if exists:
        raise HTTPException(status_code=409, detail="Extension number already exists for this company")

    sip_username = f"{ctx.tenant.slug}_{payload.extension_number}"
    ext = SipExtension(
        tenant_id=ctx.tenant_id,
        extension_number=payload.extension_number,
        sip_username=sip_username,
        sip_secret_encrypted=encrypt_secret(payload.sip_secret),
        webrtc_enabled=payload.webrtc_enabled,
        transport=payload.transport,
        caller_id_name=payload.caller_id_name or f"Ext {payload.extension_number}",
    )
    db.add(ext)
    log_audit(db, "sip_extension.created", "sip_extension", ext.id, ctx.user, ctx.tenant_id, details={"extension": payload.extension_number})
    db.commit()
    db.refresh(ext)
    return {
        "id": ext.id,
        "extension_number": ext.extension_number,
        "sip_username": ext.sip_username,
        "pjsip_snippet": asterisk_service.render_pjsip_extension_config(
            tenant_slug=ctx.tenant.slug,
            sip_username=ext.sip_username,
            sip_secret="********",
            caller_id=ext.caller_id_name or ext.extension_number,
            webrtc=ext.webrtc_enabled,
        ),
    }


@router.get("/queues")
def list_queues(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    queues = db.query(CallQueue).filter(CallQueue.tenant_id == ctx.tenant_id).all()
    return [
        {
            "id": q.id,
            "name": q.name,
            "extension": q.extension,
            "routing_strategy": q.routing_strategy,
            "required_skill": q.required_skill,
            "max_wait_seconds": q.max_wait_seconds,
            "business_hours_start": q.business_hours_start,
            "business_hours_end": q.business_hours_end,
            "after_hours_action": q.after_hours_action,
            "is_active": q.is_active,
        }
        for q in queues
    ]


@router.post("/queues", status_code=201)
def create_queue(
    payload: CallQueueCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    q = CallQueue(tenant_id=ctx.tenant_id, **payload.model_dump())
    db.add(q)
    db.commit()
    db.refresh(q)
    return {"id": q.id, "name": q.name, "routing_strategy": q.routing_strategy}


@router.get("/ivrs")
def list_ivrs(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    ivrs = db.query(IvrConfiguration).filter(IvrConfiguration.tenant_id == ctx.tenant_id).all()
    return [
        {
            "id": i.id,
            "name": i.name,
            "did_number": i.did_number,
            "welcome_message": i.welcome_message,
            "menu_options": i.menu_options,
            "timeout_seconds": i.timeout_seconds,
            "timeout_action": i.timeout_action,
            "business_hours_only": i.business_hours_only,
            "after_hours_message": i.after_hours_message,
            "is_active": i.is_active,
        }
        for i in ivrs
    ]


@router.post("/ivrs", status_code=201)
def create_ivr(
    payload: IvrCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    ivr = IvrConfiguration(tenant_id=ctx.tenant_id, **payload.model_dump())
    db.add(ivr)
    db.commit()
    db.refresh(ivr)
    return {"id": ivr.id, "name": ivr.name}


@router.get("/dispositions")
def list_dispositions(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    disps = (
        db.query(CallDisposition)
        .filter(CallDisposition.tenant_id == ctx.tenant_id, CallDisposition.is_active.is_(True))
        .all()
    )
    return [
        {
            "id": d.id,
            "code": d.code,
            "name": d.name,
            "category": d.category,
            "marks_dnc": d.marks_dnc,
            "requires_callback": d.requires_callback,
        }
        for d in disps
    ]


@router.post("/dispositions", status_code=201)
def create_disposition(
    payload: DispositionCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    d = CallDisposition(tenant_id=ctx.tenant_id, **payload.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    return {"id": d.id, "code": d.code, "name": d.name}


@router.post("/asterisk-events")
async def ingest_asterisk_event(
    payload: AsteriskEventPayload,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    """Synchronize call state events from Asterisk ARI/AMI or WebRTC SIP.js client."""
    call = db.query(Call).filter(Call.id == payload.call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    if payload.status:
        call.status = payload.status
    if payload.asterisk_uniqueid:
        call.asterisk_uniqueid = payload.asterisk_uniqueid
    if payload.asterisk_channel:
        call.asterisk_channel = payload.asterisk_channel
    if payload.duration_seconds is not None:
        call.duration_seconds = payload.duration_seconds

    ev = CallEvent(
        tenant_id=ctx.tenant_id,
        call_id=call.id,
        event_type=payload.event_type,
        payload=payload.payload,
    )
    db.add(ev)
    db.commit()

    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "call.event",
        {"call_id": call.id, "event_type": payload.event_type, "status": call.status},
    )
    return {"recorded": True, "call_status": call.status}
