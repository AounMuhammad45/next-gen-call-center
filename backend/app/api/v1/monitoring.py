from datetime import datetime, timezone
import os
import shutil
import time
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.deps import CurrentContext, require_roles
from app.core.middleware import rate_limiter
from app.db.session import get_db
from app.models.campaign import Campaign
from app.models.support import AuditLog
from app.models.telephony import Call, CallEvent, CallRecording
from app.models.workforce import Agent
from app.services.asterisk import asterisk_service
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/monitoring", tags=["Real-Time System & Call Center Monitoring"])


@router.get("/live")
async def realtime_monitoring_snapshot(
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """
    Returns real-time system health checks and live operational telemetry.
    Strictly tenant-isolated for Company Admin & Supervisor; platform-wide for Super Admin.
    """
    now = datetime.now(timezone.utc)

    # 1. Live Database Latency Check
    t0 = time.perf_counter()
    db.execute(text("SELECT 1"))
    db_latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    # 2. Live Asterisk PBX Health Check
    asterisk_status = await asterisk_service.check_health()

    # 3. Live Storage Volume Check
    os.makedirs(settings.RECORDINGS_DIR, exist_ok=True)
    disk = shutil.disk_usage(settings.RECORDINGS_DIR)

    # 4. Tenant-scoped vs Platform-wide Live Operational Telemetry
    is_owner = ctx.role == "super_admin"
    tid = ctx.tenant_id

    agent_q = db.query(Agent)
    call_q = db.query(Call).filter(Call.status.in_(["initiated", "queued", "ringing", "answered", "on_hold"]))
    camp_q = db.query(Campaign).filter(Campaign.status == "active")
    rec_q = db.query(CallRecording).filter(CallRecording.status == "recording")
    event_q = db.query(CallEvent)
    audit_q = db.query(AuditLog)

    if not is_owner:
        agent_q = agent_q.filter(Agent.tenant_id == tid)
        call_q = call_q.filter(Call.tenant_id == tid)
        camp_q = camp_q.filter(Campaign.tenant_id == tid)
        rec_q = rec_q.filter(CallRecording.tenant_id == tid)
        event_q = event_q.filter(CallEvent.tenant_id == tid)
        audit_q = audit_q.filter(AuditLog.tenant_id == tid)

    agents = agent_q.all()
    active_calls = call_q.order_by(Call.created_at.desc()).limit(50).all()
    active_campaigns = camp_q.all()
    active_recordings = rec_q.count()
    recent_events = event_q.order_by(CallEvent.created_at.desc()).limit(12).all()
    recent_audits = audit_q.order_by(AuditLog.created_at.desc()).limit(10).all()

    return {
        "checked_at": now.isoformat(),
        "scope": "platform" if is_owner else "tenant",
        "checks": {
            "database": {"status": "healthy", "latency_ms": db_latency_ms},
            "redis": {"status": "connected" if rate_limiter.redis_connected else "fallback_in_memory"},
            "websockets": {"status": "healthy", **ws_manager.stats()},
            "asterisk": {
                "status": "connected" if asterisk_status.get("connected") else "disconnected",
                "ari_reachable": asterisk_status.get("ari_reachable", False),
                "ami_reachable": asterisk_status.get("ami_reachable", False),
                "active_channels": asterisk_status.get("active_channels", 0),
                "error": asterisk_status.get("error"),
            },
            "storage": {
                "status": "healthy" if disk.free > 1024 ** 3 else "low_space",
                "free_gb": round(disk.free / (1024 ** 3), 2),
                "total_gb": round(disk.total / (1024 ** 3), 2),
            },
        },
        "live_metrics": {
            "agents_total": len(agents),
            "agents_ready": sum(1 for a in agents if a.status == "ready"),
            "agents_on_call": sum(1 for a in agents if a.status == "on_call"),
            "agents_paused": sum(1 for a in agents if a.status in ("pause", "break")),
            "agents_offline": sum(1 for a in agents if a.status == "offline"),
            "active_calls": sum(1 for c in active_calls if c.status != "queued"),
            "waiting_calls": sum(1 for c in active_calls if c.status == "queued"),
            "active_campaigns": len(active_campaigns),
            "active_recordings": active_recordings,
        },
        "active_calls_list": [
            {
                "id": c.id,
                "direction": c.direction,
                "status": c.status,
                "caller_id": c.caller_id,
                "destination": c.destination,
                "dial_mode": c.dial_mode,
                "started_at": c.started_at.isoformat() if c.started_at else c.created_at.isoformat(),
            }
            for c in active_calls
        ],
        "live_events": [
            {
                "id": e.id,
                "call_id": e.call_id,
                "event_type": e.event_type,
                "created_at": e.created_at.isoformat(),
            }
            for e in recent_events
        ],
        "recent_audit_stream": [
            {
                "id": a.id,
                "action": a.action,
                "actor_email": a.actor_email or "system",
                "resource_type": a.resource_type,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_audits
        ],
    }
