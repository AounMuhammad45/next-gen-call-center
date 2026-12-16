from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, require_roles
from app.db.session import get_db
from app.models.tenant import Company
from app.services.reports import build_analytics_report, export_report_csv, export_report_pdf

router = APIRouter(prefix="/reports", tags=["Reporting & Analytics"])


@router.get("/analytics")
def get_analytics(
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    campaign_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
    granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    return build_analytics_report(
        db=db,
        tenant_id=ctx.tenant_id,
        date_from=date_from,
        date_to=date_to,
        campaign_id=campaign_id,
        agent_id=agent_id,
        direction=direction,
        granularity=granularity,
    )


@router.get("/export/csv")
def export_analytics_csv(
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    campaign_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
    granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    report = build_analytics_report(
        db=db,
        tenant_id=ctx.tenant_id,
        date_from=date_from,
        date_to=date_to,
        campaign_id=campaign_id,
        agent_id=agent_id,
        direction=direction,
        granularity=granularity,
    )
    csv_data = export_report_csv(report)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nextgen_dialer_report.csv"},
    )


@router.get("/export/pdf")
def export_analytics_pdf(
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    campaign_id: Optional[str] = Query(None),
    agent_id: Optional[str] = Query(None),
    direction: Optional[str] = Query(None),
    granularity: str = Query("daily", pattern="^(daily|weekly|monthly)$"),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    report = build_analytics_report(
        db=db,
        tenant_id=ctx.tenant_id,
        date_from=date_from,
        date_to=date_to,
        campaign_id=campaign_id,
        agent_id=agent_id,
        direction=direction,
        granularity=granularity,
    )
    comp = db.query(Company).filter(Company.tenant_id == ctx.tenant_id).first()
    pdf_bytes = export_report_pdf(report, company_name=comp.legal_name if comp else "NEXTGEN DIALER")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=nextgen_dialer_report.pdf"},
    )
