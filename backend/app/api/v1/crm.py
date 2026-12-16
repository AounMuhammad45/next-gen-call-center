import csv
import io
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, log_audit, require_roles
from app.db.session import get_db
from app.models.campaign import Campaign
from app.models.crm import Customer, CustomerNote, FollowUp, Lead
from app.models.telephony import Call
from app.models.workforce import Agent

router = APIRouter(prefix="/crm", tags=["CRM & Lead Management"])


class CustomerCreate(BaseModel):
    first_name: str = Field(min_length=1, max_length=100)
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: str = Field(min_length=5, max_length=40)
    alt_phone: Optional[str] = None
    company_name: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    timezone: str = "UTC"
    tags: List[str] = Field(default_factory=list)
    custom_fields: dict = Field(default_factory=dict)
    consent_status: str = "granted"
    consent_source: Optional[str] = "web_form"
    dnc_flag: bool = False
    dnc_reason: Optional[str] = None


class CustomerUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    alt_phone: Optional[str] = None
    company_name: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    timezone: Optional[str] = None
    tags: Optional[List[str]] = None
    custom_fields: Optional[dict] = None
    consent_status: Optional[str] = None
    dnc_flag: Optional[bool] = None
    dnc_reason: Optional[str] = None


class NoteCreate(BaseModel):
    content: str = Field(min_length=1)
    call_id: Optional[str] = None


class FollowUpCreate(BaseModel):
    customer_id: str
    lead_id: Optional[str] = None
    assigned_agent_id: Optional[str] = None
    scheduled_at: datetime
    notes: Optional[str] = None


class FollowUpUpdate(BaseModel):
    status: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    notes: Optional[str] = None


class LeadCreate(BaseModel):
    customer_id: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: str = Field(min_length=5, max_length=40)
    campaign_id: Optional[str] = None
    assigned_agent_id: Optional[str] = None
    priority: int = Field(default=5, ge=1, le=10)
    source: Optional[str] = "manual"


class LeadUpdate(BaseModel):
    campaign_id: Optional[str] = None
    assigned_agent_id: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    next_call_at: Optional[datetime] = None


def _normalize_phone(phone: str) -> str:
    return "".join(ch for ch in phone.strip() if ch.isdigit() or ch == "+")


@router.get("/customers")
def list_customers(
    search: Optional[str] = None,
    dnc: Optional[bool] = None,
    consent_status: Optional[str] = None,
    limit: int = Query(100, le=500),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(Customer).filter(Customer.tenant_id == ctx.tenant_id)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Customer.first_name.ilike(term))
            | (Customer.last_name.ilike(term))
            | (Customer.phone.ilike(term))
            | (Customer.email.ilike(term))
            | (Customer.company_name.ilike(term))
        )
    if dnc is not None:
        q = q.filter(Customer.dnc_flag.is_(dnc))
    if consent_status:
        q = q.filter(Customer.consent_status == consent_status)

    customers = q.order_by(Customer.created_at.desc()).limit(limit).all()
    return [
        {
            "id": c.id,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "email": c.email,
            "phone": c.phone,
            "alt_phone": c.alt_phone,
            "company_name": c.company_name,
            "city": c.city,
            "country": c.country,
            "timezone": c.timezone,
            "tags": c.tags,
            "custom_fields": c.custom_fields or {},
            "consent_status": c.consent_status,
            "consent_source": c.consent_source,
            "dnc_flag": c.dnc_flag,
            "dnc_reason": c.dnc_reason,
            "created_at": c.created_at.isoformat(),
        }
        for c in customers
    ]


@router.post("/customers", status_code=201)
def create_customer(
    payload: CustomerCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    phone = _normalize_phone(payload.phone)
    dup = db.query(Customer).filter(Customer.tenant_id == ctx.tenant_id, Customer.phone == phone).first()
    if dup:
        raise HTTPException(status_code=409, detail=f"Duplicate customer detected with phone {phone}")

    customer = Customer(
        tenant_id=ctx.tenant_id,
        first_name=payload.first_name,
        last_name=payload.last_name,
        email=payload.email,
        phone=phone,
        alt_phone=payload.alt_phone,
        company_name=payload.company_name,
        city=payload.city,
        country=payload.country,
        timezone=payload.timezone,
        tags=payload.tags,
        custom_fields=payload.custom_fields or {},
        consent_status=payload.consent_status,
        consent_source=payload.consent_source,
        consent_recorded_at=datetime.now(timezone.utc) if payload.consent_status == "granted" else None,
        dnc_flag=payload.dnc_flag,
        dnc_reason=payload.dnc_reason,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return {"id": customer.id, "phone": customer.phone, "first_name": customer.first_name}


@router.get("/customers/{customer_id}")
def get_customer_profile(
    customer_id: str,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == ctx.tenant_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")

    notes = (
        db.query(CustomerNote)
        .filter(CustomerNote.customer_id == c.id, CustomerNote.tenant_id == ctx.tenant_id)
        .order_by(CustomerNote.created_at.desc())
        .all()
    )
    follow_ups = (
        db.query(FollowUp)
        .filter(FollowUp.customer_id == c.id, FollowUp.tenant_id == ctx.tenant_id)
        .order_by(FollowUp.scheduled_at.asc())
        .all()
    )
    calls = (
        db.query(Call)
        .filter(Call.customer_id == c.id, Call.tenant_id == ctx.tenant_id)
        .order_by(Call.created_at.desc())
        .limit(50)
        .all()
    )
    return {
        "customer": {
            "id": c.id,
            "first_name": c.first_name,
            "last_name": c.last_name,
            "email": c.email,
            "phone": c.phone,
            "company_name": c.company_name,
            "city": c.city,
            "country": c.country,
            "consent_status": c.consent_status,
            "dnc_flag": c.dnc_flag,
            "dnc_reason": c.dnc_reason,
            "tags": c.tags,
        },
        "notes": [
            {"id": n.id, "content": n.content, "call_id": n.call_id, "created_at": n.created_at.isoformat()}
            for n in notes
        ],
        "follow_ups": [
            {
                "id": f.id,
                "scheduled_at": f.scheduled_at.isoformat(),
                "notes": f.notes,
                "status": f.status,
                "assigned_agent_id": f.assigned_agent_id,
            }
            for f in follow_ups
        ],
        "calls": [
            {
                "id": call.id,
                "direction": call.direction,
                "status": call.status,
                "duration_seconds": call.duration_seconds,
                "created_at": call.created_at.isoformat(),
            }
            for call in calls
        ],
    }


@router.patch("/customers/{customer_id}")
def update_customer(
    customer_id: str,
    payload: CustomerUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == ctx.tenant_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    data = payload.model_dump(exclude_unset=True)
    if "phone" in data and data["phone"]:
        data["phone"] = _normalize_phone(data["phone"])
    for k, v in data.items():
        setattr(c, k, v)
    if data.get("dnc_flag") is True:
        db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id, Lead.customer_id == c.id).update({"status": "dnc"})
        log_audit(db, "customer.dnc_marked", "customer", c.id, ctx.user, ctx.tenant_id)
    db.commit()
    return {"id": c.id, "dnc_flag": c.dnc_flag, "consent_status": c.consent_status}


@router.post("/customers/{customer_id}/notes", status_code=201)
def add_customer_note(
    customer_id: str,
    payload: NoteCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == customer_id, Customer.tenant_id == ctx.tenant_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")
    note = CustomerNote(
        tenant_id=ctx.tenant_id,
        customer_id=c.id,
        author_user_id=ctx.user_id,
        call_id=payload.call_id,
        content=payload.content,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"id": note.id, "content": note.content, "created_at": note.created_at.isoformat()}


@router.get("/follow-ups")
def list_follow_ups(
    status: Optional[str] = None,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(FollowUp).filter(FollowUp.tenant_id == ctx.tenant_id)
    if ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        if agent:
            q = q.filter(FollowUp.assigned_agent_id == agent.id)
    if status:
        q = q.filter(FollowUp.status == status)
    items = q.order_by(FollowUp.scheduled_at.asc()).limit(200).all()
    return [
        {
            "id": f.id,
            "customer_id": f.customer_id,
            "customer_name": f"{f.customer.first_name} {f.customer.last_name or ''}".strip() if f.customer else "",
            "customer_phone": f.customer.phone if f.customer else "",
            "assigned_agent_id": f.assigned_agent_id,
            "scheduled_at": f.scheduled_at.isoformat(),
            "notes": f.notes,
            "status": f.status,
        }
        for f in items
    ]


@router.post("/follow-ups", status_code=201)
def create_follow_up(
    payload: FollowUpCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    c = db.query(Customer).filter(Customer.id == payload.customer_id, Customer.tenant_id == ctx.tenant_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer not found")

    agent_id = payload.assigned_agent_id
    if not agent_id and ctx.role == "agent":
        agent = db.query(Agent).filter(Agent.user_id == ctx.user_id, Agent.tenant_id == ctx.tenant_id).first()
        agent_id = agent.id if agent else None

    fu = FollowUp(
        tenant_id=ctx.tenant_id,
        customer_id=c.id,
        lead_id=payload.lead_id,
        assigned_agent_id=agent_id,
        scheduled_at=payload.scheduled_at,
        notes=payload.notes,
        status="pending",
    )
    db.add(fu)
    db.commit()
    db.refresh(fu)
    return {"id": fu.id, "scheduled_at": fu.scheduled_at.isoformat(), "status": fu.status}


@router.patch("/follow-ups/{follow_up_id}")
def update_follow_up(
    follow_up_id: str,
    payload: FollowUpUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    fu = db.query(FollowUp).filter(FollowUp.id == follow_up_id, FollowUp.tenant_id == ctx.tenant_id).first()
    if not fu:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(fu, k, v)
    db.commit()
    return {"id": fu.id, "status": fu.status}


@router.get("/leads")
def list_leads(
    campaign_id: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(150, le=500),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    q = db.query(Lead).join(Customer, Lead.customer_id == Customer.id).filter(Lead.tenant_id == ctx.tenant_id)
    if campaign_id:
        q = q.filter(Lead.campaign_id == campaign_id)
    if status:
        q = q.filter(Lead.status == status)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Lead.phone.ilike(term))
            | (Customer.first_name.ilike(term))
            | (Customer.last_name.ilike(term))
            | (Customer.email.ilike(term))
        )
    leads = q.order_by(Lead.priority.desc(), Lead.created_at.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "customer_id": l.customer_id,
            "customer_name": f"{l.customer.first_name} {l.customer.last_name or ''}".strip() if l.customer else "",
            "customer_email": l.customer.email if l.customer else None,
            "dnc_flag": l.customer.dnc_flag if l.customer else False,
            "consent_status": l.customer.consent_status if l.customer else "pending",
            "phone": l.phone,
            "campaign_id": l.campaign_id,
            "campaign_name": l.campaign.name if l.campaign else None,
            "assigned_agent_id": l.assigned_agent_id,
            "status": l.status,
            "priority": l.priority,
            "attempts": l.attempts,
            "disposition_code": l.disposition_code,
            "source": l.source,
            "created_at": l.created_at.isoformat(),
        }
        for l in leads
    ]


@router.post("/leads", status_code=201)
def create_lead(
    payload: LeadCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    phone = _normalize_phone(payload.phone)
    if payload.campaign_id:
        camp = db.query(Campaign).filter(Campaign.id == payload.campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
        if not camp:
            raise HTTPException(status_code=404, detail="Campaign not found")

    customer = None
    if payload.customer_id:
        customer = db.query(Customer).filter(Customer.id == payload.customer_id, Customer.tenant_id == ctx.tenant_id).first()
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found")
    else:
        customer = db.query(Customer).filter(Customer.tenant_id == ctx.tenant_id, Customer.phone == phone).first()
        if not customer:
            customer = Customer(
                tenant_id=ctx.tenant_id,
                first_name=payload.first_name or "Lead",
                last_name=payload.last_name,
                email=payload.email,
                phone=phone,
                consent_status="granted",
                consent_recorded_at=datetime.now(timezone.utc),
            )
            db.add(customer)
            db.flush()

    # Duplicate lead detection within same campaign
    dup_q = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id, Lead.phone == phone)
    if payload.campaign_id:
        dup_q = dup_q.filter(Lead.campaign_id == payload.campaign_id)
    if dup_q.first():
        raise HTTPException(status_code=409, detail=f"Duplicate lead detected for phone {phone} in this campaign")

    lead = Lead(
        tenant_id=ctx.tenant_id,
        customer_id=customer.id,
        campaign_id=payload.campaign_id,
        assigned_agent_id=payload.assigned_agent_id,
        phone=phone,
        priority=payload.priority,
        source=payload.source,
        status="dnc" if customer.dnc_flag else "new",
    )
    db.add(lead)
    db.commit()
    db.refresh(lead)
    return {"id": lead.id, "customer_id": customer.id, "phone": lead.phone, "status": lead.status}


@router.patch("/leads/{lead_id}")
def update_lead(
    lead_id: str,
    payload: LeadUpdate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor", "agent")),
    db: Session = Depends(get_db),
):
    lead = db.query(Lead).filter(Lead.id == lead_id, Lead.tenant_id == ctx.tenant_id).first()
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(lead, k, v)
    db.commit()
    return {"id": lead.id, "status": lead.status, "campaign_id": lead.campaign_id}


@router.post("/leads/import-csv")
async def import_leads_csv(
    file: UploadFile = File(...),
    campaign_id: Optional[str] = Query(None),
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    if campaign_id:
        camp = db.query(Campaign).filter(Campaign.id == campaign_id, Campaign.tenant_id == ctx.tenant_id).first()
        if not camp:
            raise HTTPException(status_code=404, detail="Campaign not found")

    raw = await file.read()
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        raise HTTPException(status_code=400, detail="CSV file must be UTF-8 encoded")

    reader = csv.DictReader(io.StringIO(text))
    imported = 0
    duplicates = 0
    errors = []
    seen_phones = set()

    for idx, row in enumerate(reader, start=2):
        phone = _normalize_phone(row.get("phone") or row.get("Phone") or "")
        if len(phone) < 5:
            errors.append(f"Row {idx}: invalid phone")
            continue

        if phone in seen_phones:
            duplicates += 1
            continue

        customer = db.query(Customer).filter(Customer.tenant_id == ctx.tenant_id, Customer.phone == phone).first()
        if not customer:
            customer = Customer(
                tenant_id=ctx.tenant_id,
                first_name=(row.get("first_name") or row.get("First Name") or "Contact").strip(),
                last_name=(row.get("last_name") or row.get("Last Name") or "").strip() or None,
                email=(row.get("email") or row.get("Email") or "").strip() or None,
                phone=phone,
                company_name=(row.get("company_name") or row.get("Company") or "").strip() or None,
                consent_status=(row.get("consent_status") or "granted").strip().lower(),
                consent_source="csv_import",
                consent_recorded_at=datetime.now(timezone.utc),
                dnc_flag=(row.get("dnc") or "").strip().lower() in ("true", "1", "yes"),
            )
            db.add(customer)
            db.flush()

        dup_q = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id, Lead.phone == phone)
        if campaign_id:
            dup_q = dup_q.filter(Lead.campaign_id == campaign_id)
        if dup_q.first():
            duplicates += 1
            seen_phones.add(phone)
            continue

        lead = Lead(
            tenant_id=ctx.tenant_id,
            customer_id=customer.id,
            campaign_id=campaign_id,
            phone=phone,
            priority=int(row.get("priority") or 5),
            source="csv_import",
            status="dnc" if customer.dnc_flag else "new",
        )
        db.add(lead)
        seen_phones.add(phone)
        imported += 1

    log_audit(db, "leads.csv_imported", "lead", campaign_id, ctx.user, ctx.tenant_id, details={"imported": imported, "duplicates": duplicates})
    db.commit()
    return {"imported": imported, "duplicates_skipped": duplicates, "errors": errors[:20]}


@router.get("/leads/export-csv")
def export_leads_csv(
    campaign_id: Optional[str] = None,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(Lead).filter(Lead.tenant_id == ctx.tenant_id)
    if campaign_id:
        q = q.filter(Lead.campaign_id == campaign_id)
    leads = q.order_by(Lead.created_at.desc()).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["lead_id", "first_name", "last_name", "email", "phone", "status", "priority", "attempts", "dnc", "consent"])
    for l in leads:
        c = l.customer
        writer.writerow([
            l.id,
            c.first_name if c else "",
            c.last_name if c else "",
            c.email if c else "",
            l.phone,
            l.status,
            l.priority,
            l.attempts,
            c.dnc_flag if c else False,
            c.consent_status if c else "",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=nextgen_leads_export.csv"},
    )
