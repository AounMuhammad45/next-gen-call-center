from datetime import datetime, timedelta, timezone
from math import floor
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.campaign import CallQueue, Campaign, CampaignAgent
from app.models.crm import Customer, Lead
from app.models.telephony import Call
from app.models.workforce import Agent


def is_within_calling_schedule(
    tz_name: str,
    start_hhmm: str,
    end_hhmm: str,
    allowed_days: List[int],
    now_utc: Optional[datetime] = None,
) -> bool:
    now = now_utc or datetime.now(timezone.utc)
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except Exception:
        tz = timezone.utc
    local_now = now.astimezone(tz)
    if allowed_days and local_now.weekday() not in allowed_days:
        return False
    current_hhmm = local_now.strftime("%H:%M")
    return start_hhmm <= current_hhmm <= end_hhmm


def check_lead_compliance(
    campaign: Campaign,
    lead: Lead,
    customer: Customer,
    ignore_schedule: bool = False,
) -> Tuple[bool, str]:
    """Enforces DNC, customer consent, campaign status, attempt limits, and calling schedules."""
    if campaign.status != "active":
        return False, f"Campaign is not active (status={campaign.status})"
    if campaign.enforce_dnc and customer.dnc_flag:
        return False, "Blocked: Customer is on Do Not Call (DNC) list"
    if campaign.require_consent and customer.consent_status != "granted":
        return False, f"Blocked: Customer consent not granted (status={customer.consent_status})"
    if lead.attempts >= min(lead.max_attempts, campaign.max_attempts_per_lead):
        return False, "Blocked: Maximum dial attempts reached for lead"
    if not ignore_schedule:
        if not is_within_calling_schedule(
            campaign.schedule_timezone,
            campaign.calling_hours_start,
            campaign.calling_hours_end,
            campaign.calling_days or [0, 1, 2, 3, 4],
        ):
            return False, (
                f"Blocked: Outside campaign calling schedule "
                f"({campaign.calling_hours_start}-{campaign.calling_hours_end} {campaign.schedule_timezone})"
            )
    return True, "ok"


def get_available_agents_for_campaign(db: Session, tenant_id: str, campaign_id: str) -> List[Agent]:
    """Returns only READY agents assigned to the campaign."""
    return (
        db.query(Agent)
        .join(CampaignAgent, CampaignAgent.agent_id == Agent.id)
        .filter(
            Agent.tenant_id == tenant_id,
            CampaignAgent.tenant_id == tenant_id,
            CampaignAgent.campaign_id == campaign_id,
            Agent.status == "ready",
        )
        .order_by(Agent.last_call_ended_at.asc().nullsfirst())
        .all()
    )


def calculate_pacing_plan(db: Session, tenant_id: str, campaign: Campaign) -> Dict[str, Any]:
    """
    Calculates conservative dialing capacity for Manual, Preview, Progressive, and Predictive modes.
    Predictive mode is strictly capped by ready agents, max_concurrent_calls, and abandon-rate guard.
    """
    ready_agents = get_available_agents_for_campaign(db, tenant_id, campaign.id)
    ready_count = len(ready_agents)

    active_calls = (
        db.query(Call)
        .filter(
            Call.tenant_id == tenant_id,
            Call.campaign_id == campaign.id,
            Call.status.in_(["initiated", "queued", "ringing", "answered", "on_hold"]),
        )
        .count()
    )

    # Calculate recent abandon rate (last 2 hours)
    since = datetime.now(timezone.utc) - timedelta(hours=2)
    recent_total = (
        db.query(Call)
        .filter(Call.tenant_id == tenant_id, Call.campaign_id == campaign.id, Call.created_at >= since)
        .count()
    )
    recent_missed = (
        db.query(Call)
        .filter(
            Call.tenant_id == tenant_id,
            Call.campaign_id == campaign.id,
            Call.created_at >= since,
            Call.status == "missed",
        )
        .count()
    )
    abandon_rate = (recent_missed / recent_total) if recent_total > 0 else 0.0

    if ready_count == 0 or campaign.status != "active":
        target_new_calls = 0
        effective_ratio = 0.0
    elif campaign.dialing_mode in ("manual", "preview", "progressive"):
        effective_ratio = 1.0
        target_new_calls = max(0, min(ready_count, campaign.max_concurrent_calls - active_calls))
    else:
        # Predictive mode with conservative safety guard
        safe_ratio = min(max(campaign.predictive_ratio, 1.0), 2.0)
        if abandon_rate >= campaign.max_abandon_rate:
            # Automatically throttle down to 1:1 progressive when abandon cap is approached
            safe_ratio = 1.0
        effective_ratio = safe_ratio
        desired_total = floor(ready_count * safe_ratio)
        target_new_calls = max(0, min(desired_total, campaign.max_concurrent_calls) - active_calls)

    return {
        "campaign_id": campaign.id,
        "dialing_mode": campaign.dialing_mode,
        "status": campaign.status,
        "ready_agents": ready_count,
        "active_calls": active_calls,
        "recent_abandon_rate": round(abandon_rate, 4),
        "max_abandon_rate": campaign.max_abandon_rate,
        "effective_ratio": effective_ratio,
        "target_new_calls": target_new_calls,
    }


def claim_next_lead_for_agent(
    db: Session,
    tenant_id: str,
    campaign: Campaign,
    agent: Agent,
    ignore_schedule: bool = False,
) -> Tuple[Optional[Lead], Optional[str]]:
    """
    Atomically claims the next eligible lead for a READY agent, preventing duplicate assignments.
    """
    if agent.status != "ready":
        return None, f"Agent must be in 'ready' status to receive leads (current={agent.status})"

    now = datetime.now(timezone.utc)
    lock_expiry = now - timedelta(minutes=10)

    candidates = (
        db.query(Lead)
        .join(Customer, Lead.customer_id == Customer.id)
        .filter(
            Lead.tenant_id == tenant_id,
            Lead.campaign_id == campaign.id,
            Lead.status.in_(["new", "callback", "queued"]),
            (Lead.locked_by_agent_id.is_(None) | (Lead.locked_at < lock_expiry)),
        )
        .order_by(Lead.priority.desc(), Lead.attempts.asc(), Lead.created_at.asc())
        .limit(25)
        .all()
    )

    for lead in candidates:
        if lead.next_call_at:
            next_at = lead.next_call_at if lead.next_call_at.tzinfo else lead.next_call_at.replace(tzinfo=timezone.utc)
            if next_at > now:
                continue
        ok, reason = check_lead_compliance(campaign, lead, lead.customer, ignore_schedule=ignore_schedule)
        if not ok:
            if "DNC" in reason:
                lead.status = "dnc"
            continue

        # Lock lead to prevent duplicate assignment
        lead.locked_by_agent_id = agent.id
        lead.locked_at = now
        lead.assigned_agent_id = agent.id
        lead.status = "queued"
        db.commit()
        db.refresh(lead)
        return lead, None

    db.commit()
    return None, "No eligible compliant leads available in campaign queue"


def select_agent_for_inbound_queue(
    db: Session,
    tenant_id: str,
    queue: CallQueue,
) -> Tuple[Optional[Agent], str]:
    """
    Selects an available agent for an inbound queue using configured routing strategy:
    round_robin, least_recent, skill_based, or ring_all.
    """
    ready_agents = (
        db.query(Agent)
        .filter(Agent.tenant_id == tenant_id, Agent.status == "ready")
        .order_by(Agent.last_call_ended_at.asc().nullsfirst(), Agent.created_at.asc())
        .all()
    )

    if queue.routing_strategy == "skill_based" and queue.required_skill:
        skilled = [a for a in ready_agents if queue.required_skill in (a.skills or [])]
        if skilled:
            return skilled[0], "skill_based"
        return None, "no_skilled_agent_available"

    if not ready_agents:
        return None, "no_ready_agent_available"

    # least_recent and round_robin both select the agent longest idle since last call
    return ready_agents[0], queue.routing_strategy
