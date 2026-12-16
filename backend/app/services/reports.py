import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.campaign import Campaign
from app.models.crm import Lead
from app.models.telephony import Call
from app.models.workforce import Agent


def build_analytics_report(
    db: Session,
    tenant_id: str,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    campaign_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    direction: Optional[str] = None,
    granularity: str = "daily",
) -> Dict[str, Any]:
    q = db.query(Call).filter(Call.tenant_id == tenant_id)
    if date_from:
        q = q.filter(Call.created_at >= date_from)
    if date_to:
        q = q.filter(Call.created_at <= date_to)
    if campaign_id:
        q = q.filter(Call.campaign_id == campaign_id)
    if agent_id:
        q = q.filter(Call.agent_id == agent_id)
    if direction:
        q = q.filter(Call.direction == direction)

    calls = q.order_by(Call.created_at.asc()).all()

    total_calls = len(calls)
    answered = sum(1 for c in calls if c.status in ("answered", "completed", "on_hold"))
    missed = sum(1 for c in calls if c.status in ("missed", "no_answer"))
    busy = sum(1 for c in calls if c.status == "busy")
    failed = sum(1 for c in calls if c.status == "failed")
    inbound_count = sum(1 for c in calls if c.direction == "inbound")
    outbound_count = sum(1 for c in calls if c.direction == "outbound")
    durations = [c.duration_seconds for c in calls if c.duration_seconds and c.duration_seconds > 0]
    avg_duration = round(sum(durations) / len(durations), 1) if durations else 0.0

    # Time series buckets (daily / weekly / monthly)
    buckets: Dict[str, Dict[str, int]] = {}
    for c in calls:
        dt = c.created_at or datetime.now(timezone.utc)
        if granularity == "monthly":
            key = dt.strftime("%Y-%m")
        elif granularity == "weekly":
            iso = dt.isocalendar()
            key = f"{iso.year}-W{iso.week:02d}"
        else:
            key = dt.strftime("%Y-%m-%d")
        if key not in buckets:
            buckets[key] = {"period": key, "total": 0, "answered": 0, "missed": 0, "inbound": 0, "outbound": 0}
        buckets[key]["total"] += 1
        if c.status in ("answered", "completed", "on_hold"):
            buckets[key]["answered"] += 1
        if c.status in ("missed", "no_answer"):
            buckets[key]["missed"] += 1
        if c.direction == "inbound":
            buckets[key]["inbound"] += 1
        else:
            buckets[key]["outbound"] += 1

    # Agent performance
    agents = db.query(Agent, User).join(User, Agent.user_id == User.id).filter(Agent.tenant_id == tenant_id).all()
    agent_map = {a.id: u.full_name for a, u in agents}
    agent_stats: Dict[str, Dict[str, Any]] = {}
    for c in calls:
        if not c.agent_id:
            continue
        if c.agent_id not in agent_stats:
            agent_stats[c.agent_id] = {
                "agent_id": c.agent_id,
                "agent_name": agent_map.get(c.agent_id, "Unknown"),
                "total_calls": 0,
                "answered_calls": 0,
                "total_duration_seconds": 0,
            }
        agent_stats[c.agent_id]["total_calls"] += 1
        if c.status in ("answered", "completed", "on_hold"):
            agent_stats[c.agent_id]["answered_calls"] += 1
        agent_stats[c.agent_id]["total_duration_seconds"] += c.duration_seconds or 0

    for item in agent_stats.values():
        item["avg_duration_seconds"] = (
            round(item["total_duration_seconds"] / item["answered_calls"], 1)
            if item["answered_calls"] > 0
            else 0.0
        )

    # Campaign performance & lead conversion
    campaigns = db.query(Campaign).filter(Campaign.tenant_id == tenant_id).all()
    campaign_perf = []
    for camp in campaigns:
        if campaign_id and camp.id != campaign_id:
            continue
        c_calls = [c for c in calls if c.campaign_id == camp.id]
        total_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.campaign_id == camp.id).count()
        converted_leads = (
            db.query(Lead)
            .filter(Lead.tenant_id == tenant_id, Lead.campaign_id == camp.id, Lead.status == "converted")
            .count()
        )
        campaign_perf.append(
            {
                "campaign_id": camp.id,
                "campaign_name": camp.name,
                "dialing_mode": camp.dialing_mode,
                "status": camp.status,
                "total_calls": len(c_calls),
                "answered_calls": sum(1 for c in c_calls if c.status in ("answered", "completed")),
                "total_leads": total_leads,
                "converted_leads": converted_leads,
                "conversion_rate": round((converted_leads / total_leads) * 100, 2) if total_leads > 0 else 0.0,
            }
        )

    total_tenant_leads = db.query(Lead).filter(Lead.tenant_id == tenant_id).count()
    converted_tenant_leads = (
        db.query(Lead).filter(Lead.tenant_id == tenant_id, Lead.status == "converted").count()
    )

    return {
        "summary": {
            "total_calls": total_calls,
            "answered_calls": answered,
            "missed_calls": missed,
            "busy_calls": busy,
            "failed_calls": failed,
            "inbound_calls": inbound_count,
            "outbound_calls": outbound_count,
            "average_duration_seconds": avg_duration,
            "answer_rate_percent": round((answered / total_calls) * 100, 2) if total_calls > 0 else 0.0,
            "total_leads": total_tenant_leads,
            "converted_leads": converted_tenant_leads,
            "lead_conversion_rate_percent": (
                round((converted_tenant_leads / total_tenant_leads) * 100, 2) if total_tenant_leads > 0 else 0.0
            ),
        },
        "time_series": list(buckets.values()),
        "agent_performance": list(agent_stats.values()),
        "campaign_performance": campaign_perf,
    }


def export_report_csv(report: Dict[str, Any]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["NEXTGEN DIALER - Analytics Report"])
    writer.writerow([])
    writer.writerow(["Metric", "Value"])
    for k, v in report["summary"].items():
        writer.writerow([k, v])
    writer.writerow([])
    writer.writerow(["Period", "Total", "Answered", "Missed", "Inbound", "Outbound"])
    for row in report["time_series"]:
        writer.writerow([row["period"], row["total"], row["answered"], row["missed"], row["inbound"], row["outbound"]])
    writer.writerow([])
    writer.writerow(["Campaign", "Mode", "Status", "Total Calls", "Answered", "Total Leads", "Converted", "Conversion %"])
    for camp in report["campaign_performance"]:
        writer.writerow(
            [
                camp["campaign_name"],
                camp["dialing_mode"],
                camp["status"],
                camp["total_calls"],
                camp["answered_calls"],
                camp["total_leads"],
                camp["converted_leads"],
                camp["conversion_rate"],
            ]
        )
    return output.getvalue()


def export_report_pdf(report: Dict[str, Any], company_name: str = "NEXTGEN DIALER") -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph(f"{company_name} - Call Center Analytics Report", styles["Title"]))
    elements.append(Paragraph(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}", styles["Normal"]))
    elements.append(Spacer(1, 16))

    summary_rows = [["Metric", "Value"]] + [[k.replace("_", " ").title(), str(v)] for k, v in report["summary"].items()]
    t = Table(summary_rows, colWidths=[280, 160])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.white]),
            ]
        )
    )
    elements.append(t)
    elements.append(Spacer(1, 18))

    if report["campaign_performance"]:
        elements.append(Paragraph("Campaign Performance", styles["Heading2"]))
        c_rows = [["Campaign", "Mode", "Calls", "Answered", "Leads", "Conv %"]]
        for camp in report["campaign_performance"]:
            c_rows.append(
                [
                    camp["campaign_name"],
                    camp["dialing_mode"],
                    str(camp["total_calls"]),
                    str(camp["answered_calls"]),
                    str(camp["total_leads"]),
                    f"{camp['conversion_rate']}%",
                ]
            )
        ct = Table(c_rows, colWidths=[150, 75, 55, 65, 55, 60])
        ct.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563eb")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ]
            )
        )
        elements.append(ct)

    doc.build(elements)
    return buffer.getvalue()
