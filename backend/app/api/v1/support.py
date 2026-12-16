from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.deps import CurrentContext, get_tenant_context, log_audit, require_roles
from app.db.session import get_db
from app.models.support import Notification, SupportTicket, TicketMessage

router = APIRouter(prefix="/support", tags=["Support Tickets & Notifications"])


class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5)
    priority: str = Field(default="medium", pattern="^(low|medium|high|urgent)$")
    category: str = "general"


class TicketUpdate(BaseModel):
    status: Optional[str] = Field(default=None, pattern="^(open|in_progress|resolved|closed)$")
    priority: Optional[str] = Field(default=None, pattern="^(low|medium|high|urgent)$")


class TicketMessageCreate(BaseModel):
    message: str = Field(min_length=1)


@router.get("/tickets")
def list_tickets(
    status: Optional[str] = None,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(SupportTicket)
    if ctx.role != "super_admin":
        q = q.filter(SupportTicket.tenant_id == ctx.tenant_id)
    if status:
        q = q.filter(SupportTicket.status == status)
    tickets = q.order_by(SupportTicket.created_at.desc()).all()
    return [
        {
            "id": t.id,
            "tenant_id": t.tenant_id,
            "subject": t.subject,
            "description": t.description,
            "priority": t.priority,
            "status": t.status,
            "category": t.category,
            "created_at": t.created_at.isoformat(),
            "messages": [
                {
                    "id": m.id,
                    "author_role": m.author_role,
                    "message": m.message,
                    "created_at": m.created_at.isoformat(),
                }
                for m in t.messages
            ],
        }
        for t in tickets
    ]


@router.post("/tickets", status_code=201)
def create_ticket(
    payload: TicketCreate,
    ctx: CurrentContext = Depends(require_roles("company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    ticket = SupportTicket(
        tenant_id=ctx.tenant_id,
        created_by_user_id=ctx.user_id,
        subject=payload.subject,
        description=payload.description,
        priority=payload.priority,
        category=payload.category,
        status="open",
    )
    db.add(ticket)
    log_audit(db, "support_ticket.created", "support_ticket", ticket.id, ctx.user, ctx.tenant_id)
    db.commit()
    db.refresh(ticket)
    return {"id": ticket.id, "subject": ticket.subject, "status": ticket.status}


@router.post("/tickets/{ticket_id}/messages", status_code=201)
def reply_ticket(
    ticket_id: str,
    payload: TicketMessageCreate,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin", "supervisor")),
    db: Session = Depends(get_db),
):
    q = db.query(SupportTicket).filter(SupportTicket.id == ticket_id)
    if ctx.role != "super_admin":
        q = q.filter(SupportTicket.tenant_id == ctx.tenant_id)
    ticket = q.first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found")

    msg = TicketMessage(
        ticket_id=ticket.id,
        author_user_id=ctx.user_id,
        author_role=ctx.role,
        message=payload.message,
    )
    db.add(msg)
    if ctx.role == "super_admin" and ticket.status == "open":
        ticket.status = "in_progress"
    db.commit()
    db.refresh(msg)
    return {"id": msg.id, "ticket_id": ticket.id, "author_role": msg.author_role, "message": msg.message}


@router.patch("/tickets/{ticket_id}")
def update_ticket(
    ticket_id: str,
    payload: TicketUpdate,
    ctx: CurrentContext = Depends(require_roles("super_admin", "company_admin")),
    db: Session = Depends(get_db),
):
    q = db.query(SupportTicket).filter(SupportTicket.id == ticket_id)
    if ctx.role != "super_admin":
        q = q.filter(SupportTicket.tenant_id == ctx.tenant_id)
    ticket = q.first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Support ticket not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ticket, k, v)
    db.commit()
    return {"id": ticket.id, "status": ticket.status, "priority": ticket.priority}


@router.get("/notifications")
def list_notifications(
    ctx: CurrentContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    q = db.query(Notification)
    if ctx.role == "super_admin":
        q = q.order_by(Notification.created_at.desc())
    else:
        q = q.filter(
            or_(Notification.tenant_id.is_(None), Notification.tenant_id == ctx.tenant_id)
        ).order_by(Notification.created_at.desc())
    notifs = q.limit(50).all()
    return [
        {
            "id": n.id,
            "tenant_id": n.tenant_id,
            "notification_type": n.notification_type,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in notifs
    ]


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    ctx: CurrentContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if not n:
        raise HTTPException(status_code=404, detail="Notification not found")
    if ctx.role != "super_admin" and n.tenant_id is not None and n.tenant_id != ctx.tenant_id:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"id": n.id, "is_read": True}
