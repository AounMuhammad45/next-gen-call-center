from datetime import datetime, timedelta, timezone
import os
import shutil
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentContext, log_audit, require_roles
from app.db.session import get_db
from app.models.campaign import Campaign
from app.models.crm import Customer
from app.models.support import AuditLog
from app.models.telephony import Call, CallRecording
from app.models.tenant import Company
from app.models.workforce import Agent, Supervisor
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/recordings", tags=["Advanced Call Recording Management"])


class StartRecordingRequest(BaseModel):
    call_id: str
    recording_mode: str = Field(default="manual", pattern="^(automatic|manual)$")
    consent_verified: bool = True
    consent_notice_played: bool = True
    access_level: str = Field(default="supervisor", pattern="^(company_admin|supervisor|agent)$")


class RecordingSettingsUpdate(BaseModel):
    recording_retention_days: Optional[int] = Field(default=None, ge=7, le=3650)
    require_recording_consent: Optional[bool] = None
    auto_record_calls: Optional[bool] = None
    allow_manual_recording: Optional[bool] = None
    allow_agent_recording_download: Optional[bool] = None
    recording_consent_notice: Optional[str] = None


def _get_accessible_recording(
    db: Session,
    ctx: CurrentContext,
    recording_id: str,
    require_download: bool = False,
) -> CallRecording:
    q = db.query(CallRecording).filter(
        CallRecording.id == recording_id,
        CallRecording.status != "deleted",
    )
    if ctx.role != "super_admin":
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)

    rec = q.first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found")

    if ctx.role == "super_admin" or ctx.role == "company_admin":
        return rec

    if ctx.role == "supervisor":
        sup = db.query(Supervisor).filter(
            Supervisor.user_id == ctx.user_id, Supervisor.tenant_id == ctx.tenant_id
        ).first()
        if not sup or not sup.can_listen_recordings:
            raise HTTPException(status_code=403, detail="Supervisor is not permitted to access recordings")
        # If supervisor has assigned agents, restrict to their team's recordings
        team_agent_ids = [a.id for a in sup.agents]
        rec_agent_id = rec.agent_id or (rec.call.agent_id if rec.call else None)
        if team_agent_ids and rec_agent_id and rec_agent_id not in team_agent_ids:
            raise HTTPException(status_code=403, detail="Recording belongs to an agent outside your assigned team")
        return rec

    if ctx.role == "agent":
        agent = db.query(Agent).filter(
            Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id
        ).first()
        rec_agent_id = rec.agent_id or (rec.call.agent_id if rec.call else None)
        if not agent or rec.access_level != "agent" or rec_agent_id != agent.id:
            raise HTTPException(status_code=403, detail="Recording access permission denied")
        if require_download:
            comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
            if not comp or not comp.allow_agent_recording_download:
                raise HTTPException(status_code=403, detail="Agent recording downloads are disabled by company policy")
        return rec

    raise HTTPException(status_code=403, detail="Access denied")


def _serialize_recording(r: CallRecording, can_download: bool) -> dict:
    call = r.call
    customer = r.customer or (call.customer if call else None)
    agent = r.agent or (call.agent if call else None)
    campaign = r.campaign or (call.campaign if call else None)
    return {
        "id": r.id,
        "tenant_id": r.tenant_id,
        "call_id": r.call_id,
        "customer_id": customer.id if customer else r.customer_id,
        "customer_name": f"{customer.first_name} {customer.last_name or ''}".strip() if customer else None,
        "customer_phone": customer.phone if customer else (call.destination if call else None),
        "caller_id": call.caller_id if call else None,
        "destination": call.destination if call else None,
        "call_direction": call.direction if call else None,
        "call_status": call.status if call else None,
        "agent_id": agent.id if agent else r.agent_id,
        "agent_name": agent.user.full_name if (agent and agent.user) else None,
        "campaign_id": campaign.id if campaign else r.campaign_id,
        "campaign_name": campaign.name if campaign else None,
        "file_name": r.file_name,
        "mime_type": r.mime_type,
        "file_size_bytes": r.file_size_bytes,
        "duration_seconds": r.duration_seconds,
        "recording_mode": r.recording_mode,
        "status": r.status,
        "consent_verified": r.consent_verified,
        "consent_notice_played": r.consent_notice_played,
        "access_level": r.access_level,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "stopped_at": r.stopped_at.isoformat() if r.stopped_at else None,
        "retention_until": r.retention_until.isoformat() if r.retention_until else None,
        "created_at": r.created_at.isoformat(),
        "can_download": can_download,
    }


@router.get("")
def search_recordings(
    phone: Optional[str] = Query(None, description="Search by customer/destination/caller phone"),
    agent_id: Optional[str] = Query(None),
    campaign_id: Optional[str] = Query(None),
    call_id: Optional[str] = Query(None),
    call_status: Optional[str] = Query(None),
    recording_status: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    tenant_id: Optional[str] = Query(None, description="Super Admin only tenant filter"),
    limit: int = Query(100, le=500),
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = (
        db.query(CallRecording)
        .join(Call, CallRecording.call_id == Call.id)
        .outerjoin(Customer, CallRecording.customer_id == Customer.id)
        .filter(CallRecording.status != "deleted")
    )

    can_download = ctx.role in ("super_admin", "company_admin", "supervisor")

    if ctx.role == "super_admin":
        if tenant_id:
            q = q.filter(CallRecording.tenant_id == tenant_id)
    else:
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)
        if ctx.role == "supervisor":
            sup = db.query(Supervisor).filter(
                Supervisor.user_id == ctx.user_id, Supervisor.tenant_id == ctx.tenant_id
            ).first()
            if not sup or not sup.can_listen_recordings:
                raise HTTPException(status_code=403, detail="Supervisor recording access disabled")
            team_ids = [a.id for a in sup.agents]
            if team_ids:
                q = q.filter(or_(CallRecording.agent_id.in_(team_ids), Call.agent_id.in_(team_ids)))
        elif ctx.role == "agent":
            agent = db.query(Agent).filter(
                Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id
            ).first()
            if not agent:
                return []
            q = q.filter(
                CallRecording.access_level == "agent",
                or_(CallRecording.agent_id == agent.id, Call.agent_id == agent.id),
            )
            comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
            can_download = bool(comp and comp.allow_agent_recording_download)

    if phone:
        term = f"%{phone.strip()}%"
        q = q.filter(
            or_(
                Call.destination.ilike(term),
                Call.caller_id.ilike(term),
                Customer.phone.ilike(term),
            )
        )
    if agent_id:
        q = q.filter(or_(CallRecording.agent_id == agent_id, Call.agent_id == agent_id))
    if campaign_id:
        q = q.filter(or_(CallRecording.campaign_id == campaign_id, Call.campaign_id == campaign_id))
    if call_id:
        q = q.filter(CallRecording.call_id.ilike(f"%{call_id.strip()}%"))
    if call_status:
        q = q.filter(Call.status == call_status)
    if recording_status:
        q = q.filter(CallRecording.status == recording_status)
    if date_from:
        q = q.filter(CallRecording.created_at >= date_from)
    if date_to:
        q = q.filter(CallRecording.created_at <= date_to)

    recs = q.order_by(CallRecording.created_at.desc()).limit(limit).all()
    return [_serialize_recording(r, can_download) for r in recs]


@router.post("/start", status_code=201)
async def start_recording(
    payload: StartRecordingRequest,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    call = db.query(Call).filter(Call.id == payload.call_id, Call.tenant_id == ctx.tenant_id).first()
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    if payload.recording_mode == "manual" and comp and not comp.allow_manual_recording:
        raise HTTPException(status_code=403, detail="Manual call recording is disabled by company policy")
    if comp and comp.require_recording_consent and not payload.consent_verified:
        raise HTTPException(status_code=403, detail="Recording blocked: customer recording consent is required")

    now = datetime.now(timezone.utc)
    retention_days = comp.recording_retention_days if comp else settings.DEFAULT_RECORDING_RETENTION_DAYS
    os.makedirs(settings.RECORDINGS_DIR, exist_ok=True)
    file_name = f"{ctx.tenant_id[:8]}_{call.id[:8]}_{now.strftime('%Y%m%d%H%M%S')}.wav"
    file_path = os.path.join(settings.RECORDINGS_DIR, file_name)

    rec = CallRecording(
        tenant_id=ctx.tenant_id,
        call_id=call.id,
        customer_id=call.customer_id,
        agent_id=call.agent_id,
        campaign_id=call.campaign_id,
        file_name=file_name,
        file_path=file_path,
        mime_type="audio/wav",
        recording_mode=payload.recording_mode,
        status="recording",
        consent_verified=payload.consent_verified,
        consent_notice_played=payload.consent_notice_played,
        started_at=now,
        retention_until=now + timedelta(days=retention_days),
        access_level=payload.access_level,
    )
    db.add(rec)
    db.flush()

    log_audit(
        db,
        "recording.started",
        "call_recording",
        rec.id,
        ctx.user,
        ctx.tenant_id,
        ip_address=request.client.host if request.client else None,
        details={"call_id": call.id, "mode": payload.recording_mode},
    )
    db.commit()
    db.refresh(rec)

    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "recording.status",
        {"recording_id": rec.id, "call_id": call.id, "status": "recording", "mode": rec.recording_mode},
    )
    return _serialize_recording(rec, ctx.role != "agent")


@router.post("/{recording_id}/stop")
async def stop_recording(
    recording_id: str,
    request: Request,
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
    if rec.status != "recording":
        raise HTTPException(status_code=400, detail=f"Recording is not active (status={rec.status})")

    now = datetime.now(timezone.utc)
    rec.stopped_at = now
    rec.status = "completed"
    if rec.started_at:
        started = rec.started_at if rec.started_at.tzinfo else rec.started_at.replace(tzinfo=timezone.utc)
        rec.duration_seconds = max(1, int((now - started).total_seconds()))
    if os.path.isfile(rec.file_path):
        rec.file_size_bytes = os.path.getsize(rec.file_path)

    log_audit(
        db,
        "recording.stopped",
        "call_recording",
        rec.id,
        ctx.user,
        ctx.tenant_id,
        ip_address=request.client.host if request.client else None,
        details={"duration_seconds": rec.duration_seconds},
    )
    db.commit()

    await ws_manager.broadcast_to_tenant(
        ctx.tenant_id,
        "recording.status",
        {"recording_id": rec.id, "call_id": rec.call_id, "status": "completed", "duration_seconds": rec.duration_seconds},
    )
    return _serialize_recording(rec, ctx.role != "agent")


@router.get("/{recording_id}/stream")
def stream_recording_secure(
    recording_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rec = _get_accessible_recording(db, ctx, recording_id, require_download=False)
    log_audit(
        db,
        "recording.played",
        "call_recording",
        rec.id,
        ctx.user,
        rec.tenant_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    if not os.path.isfile(rec.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found on secure recording storage volume")

    return FileResponse(
        rec.file_path,
        media_type=rec.mime_type,
        headers={"Cache-Control": "no-store", "Accept-Ranges": "bytes"},
    )


@router.get("/{recording_id}/download")
def download_recording_secure(
    recording_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    rec = _get_accessible_recording(db, ctx, recording_id, require_download=True)
    log_audit(
        db,
        "recording.downloaded",
        "call_recording",
        rec.id,
        ctx.user,
        rec.tenant_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()

    if not os.path.isfile(rec.file_path):
        raise HTTPException(status_code=404, detail="Audio file not found on secure recording storage volume")

    return FileResponse(
        rec.file_path,
        media_type=rec.mime_type,
        filename=rec.file_name,
        headers={"Cache-Control": "no-store"},
    )


@router.delete("/{recording_id}")
def delete_recording(
    recording_id: str,
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(CallRecording).filter(CallRecording.id == recording_id, CallRecording.status != "deleted")
    if ctx.role != "super_admin":
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)
    rec = q.first()
    if not rec:
        raise HTTPException(status_code=404, detail="Recording not found")

    if rec.file_path and os.path.isfile(rec.file_path):
        try:
            os.remove(rec.file_path)
        except OSError:
            pass

    rec.status = "deleted"
    rec.deleted_at = datetime.now(timezone.utc)
    rec.file_size_bytes = 0
    log_audit(
        db,
        "recording.deleted",
        "call_recording",
        rec.id,
        ctx.user,
        rec.tenant_id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"message": "Recording deleted securely", "id": rec.id}


@router.post("/retention/cleanup")
def run_retention_cleanup(
    request: Request,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin")),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    q = db.query(CallRecording).filter(
        CallRecording.status != "deleted",
        CallRecording.retention_until.isnot(None),
        CallRecording.retention_until < now,
    )
    if ctx.role != "super_admin":
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)

    expired = q.all()
    purged_count = 0
    reclaimed_bytes = 0
    for rec in expired:
        reclaimed_bytes += rec.file_size_bytes or 0
        if rec.file_path and os.path.isfile(rec.file_path):
            try:
                os.remove(rec.file_path)
            except OSError:
                pass
        rec.status = "deleted"
        rec.deleted_at = now
        rec.file_size_bytes = 0
        purged_count += 1

    log_audit(
        db,
        "recording.retention_cleanup",
        "call_recording",
        None,
        ctx.user,
        ctx.tenant_id,
        ip_address=request.client.host if request.client else None,
        details={"purged_count": purged_count, "reclaimed_bytes": reclaimed_bytes},
    )
    db.commit()
    return {"purged_count": purged_count, "reclaimed_bytes": reclaimed_bytes}


@router.get("/storage/stats")
def recording_storage_stats(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(CallRecording).filter(CallRecording.status != "deleted")
    if ctx.role != "super_admin":
        q = q.filter(CallRecording.tenant_id == ctx.tenant_id)
    recs = q.all()

    now = datetime.now(timezone.utc)
    total_bytes = sum(r.file_size_bytes or 0 for r in recs)
    active_recording = sum(1 for r in recs if r.status == "recording")
    expired_pending = sum(
        1
        for r in recs
        if r.retention_until
        and (r.retention_until if r.retention_until.tzinfo else r.retention_until.replace(tzinfo=timezone.utc)) < now
    )

    os.makedirs(settings.RECORDINGS_DIR, exist_ok=True)
    disk = shutil.disk_usage(settings.RECORDINGS_DIR)

    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first() if ctx.tenant_id else None
    return {
        "total_recordings": len(recs),
        "active_recordings": active_recording,
        "expired_pending_cleanup": expired_pending,
        "total_storage_bytes": total_bytes,
        "total_storage_mb": round(total_bytes / (1024 * 1024), 2),
        "retention_days": comp.recording_retention_days if comp else settings.DEFAULT_RECORDING_RETENTION_DAYS,
        "volume_free_gb": round(disk.free / (1024 ** 3), 2),
        "volume_total_gb": round(disk.total / (1024 ** 3), 2),
    }


@router.get("/audit-logs")
def recording_audit_logs(
    limit: int = Query(100, le=500),
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(AuditLog).filter(AuditLog.resource_type == "call_recording")
    if ctx.role != "super_admin":
        q = q.filter(AuditLog.tenant_id == ctx.tenant_id)
    logs = q.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "tenant_id": l.tenant_id,
            "actor_email": l.actor_email,
            "actor_role": l.actor_role,
            "action": l.action,
            "recording_id": l.resource_id,
            "ip_address": l.ip_address,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/settings")
def get_recording_settings(
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    return {
        "recording_retention_days": comp.recording_retention_days,
        "require_recording_consent": comp.require_recording_consent,
        "auto_record_calls": comp.auto_record_calls,
        "allow_manual_recording": comp.allow_manual_recording,
        "allow_agent_recording_download": comp.allow_agent_recording_download,
        "recording_consent_notice": comp.recording_consent_notice,
    }


@router.patch("/settings")
def update_recording_settings(
    payload: RecordingSettingsUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin")),
    db: Session = Depends(get_db),
):
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Company not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(comp, k, v)
    log_audit(db, "recording.settings_updated", "call_recording", comp.id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"message": "Recording retention & privacy settings updated"}
