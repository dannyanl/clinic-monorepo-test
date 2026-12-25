import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user
from app.database.database import get_db
from app.models import ActivityLog, SupportTicket, User

router = APIRouter()


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=5, max_length=180)
    description: str = Field(min_length=10, max_length=5000)
    category: str = Field(default="general", pattern="^(general|billing|technical|security|account)$")


@router.post("/tickets", status_code=201)
def create_support_ticket(
    payload: SupportTicketCreate, request: Request,
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    ticket = SupportTicket(
        tenant_id=actor.tenant_id, created_by_id=actor.id,
        subject=payload.subject.strip(), description=payload.description.strip(),
        category=payload.category, priority="normal", status="open", messages=[],
    )
    db.add(ticket)
    db.flush()
    db.add(ActivityLog(
        user_id=actor.id, action="support_ticket.created", entity="support_ticket", entity_id=ticket.id,
        metadata_json=json.dumps({"category": ticket.category}),
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))
    db.commit()
    db.refresh(ticket)
    return {
        "id": ticket.id, "subject": ticket.subject, "category": ticket.category,
        "priority": ticket.priority, "status": ticket.status,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }


@router.get("/tickets/mine")
def list_my_support_tickets(
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    rows = db.query(SupportTicket).filter(
        SupportTicket.created_by_id == actor.id
    ).order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc()).limit(100).all()
    return [{
        "id": ticket.id, "subject": ticket.subject, "category": ticket.category,
        "priority": ticket.priority, "status": ticket.status,
        "messages": ticket.messages or [],
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    } for ticket in rows]
