from datetime import datetime, timedelta, timezone
from typing import Literal
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import get_current_active_user, require_superadmin
from app.core.permissions import Role
from app.core.security import hash_password
from app.database.database import get_db
from app.models import (
    ActivityLog,
    Appointment,
    Doctor,
    Patient,
    Payment,
    PaymentStatus,
    PlatformSetting,
    RefreshToken,
    SaaSPlan,
    SaaSSubscription,
    SupportTicket,
    Tenant,
    User,
)

router = APIRouter()


def _invalidate_tenant_sessions(db: Session, tenant_id: int) -> None:
    user_ids = db.query(User.id).filter(User.tenant_id == tenant_id)
    db.query(User).filter(User.tenant_id == tenant_id).update(
        {User.token_version: User.token_version + 1}, synchronize_session=False
    )
    db.query(RefreshToken).filter(
        RefreshToken.user_id.in_(user_ids), RefreshToken.revoked.is_(False)
    ).update({"revoked": True}, synchronize_session=False)


class SuperAdminTenantOut(BaseModel):
    id: int
    name: str
    slug: str
    subdomain: str
    plan: str
    status: str
    is_active: bool
    contact_email: str | None = None
    support_email: str | None = None
    logo_url: str | None = None
    primary_color: str | None = None
    created_at: str | None = None
    deletion_requested_at: str | None = None
    deletion_requested_by_id: int | None = None
    deletion_reason: str | None = None
    stats: dict | None = None

    model_config = ConfigDict(from_attributes=True)


class SuperAdminStats(BaseModel):
    total_tenants: int
    active_tenants: int
    total_users: int
    total_appointments_today: int
    total_revenue_month: float
    total_patients: int = 0
    total_doctors: int = 0
    total_appointments_month: int = 0
    revenue_month_by_currency: dict[str, float] = Field(default_factory=dict)


class TenantCreateSA(BaseModel):
    name: str
    subdomain: str
    plan: str = "pro"
    support_email: str | None = None
    admin_email: EmailStr
    admin_name: str
    admin_password: str = Field(..., min_length=12, max_length=128)


class TenantUpdateSA(BaseModel):
    name: str | None = None
    plan: str | None = None
    is_active: bool | None = None
    support_email: str | None = None


def _to_out(t: Tenant, stats: dict | None = None) -> SuperAdminTenantOut:
    return SuperAdminTenantOut(
        id=t.id,
        name=t.name,
        slug=t.slug,
        subdomain=t.slug,
        plan=t.plan,
        status=t.status,
        is_active=(t.status == "active"),
        contact_email=t.contact_email,
        support_email=t.branding_support_email,
        logo_url=t.branding_logo_url,
        primary_color=t.branding_primary_color,
        created_at=t.created_at.isoformat() if t.created_at else None,
        deletion_requested_at=t.deletion_requested_at.isoformat() if t.deletion_requested_at else None,
        deletion_requested_by_id=t.deletion_requested_by_id,
        deletion_reason=t.deletion_reason,
        stats=stats,
    )


@router.get("/stats", response_model=SuperAdminStats,
            dependencies=[Depends(require_superadmin)])
def get_stats(db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).date()
    start_today = datetime.combine(today, datetime.min.time()).replace(tzinfo=timezone.utc)
    end_today = start_today + timedelta(days=1)
    month_start = today.replace(day=1)
    month_start_dt = datetime.combine(month_start, datetime.min.time()).replace(tzinfo=timezone.utc)

    total_tenants = db.query(func.count(Tenant.id)).scalar() or 0
    active_tenants = (
        db.query(func.count(Tenant.id)).filter(Tenant.status == "active").scalar() or 0
    )
    total_users = db.query(func.count(User.id)).filter(User.deleted_at.is_(None)).scalar() or 0
    total_patients = db.query(func.count(Patient.id)).scalar() or 0
    total_doctors = db.query(func.count(Doctor.id)).scalar() or 0
    appts_today = (
        db.query(func.count(Appointment.id))
        .filter(Appointment.starts_at >= start_today, Appointment.starts_at < end_today)
        .scalar()
        or 0
    )
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    next_month_dt = datetime.combine(next_month, datetime.min.time()).replace(tzinfo=timezone.utc)
    appointments_month = db.query(func.count(Appointment.id)).filter(
        Appointment.starts_at >= month_start_dt, Appointment.starts_at < next_month_dt
    ).scalar() or 0
    month_start_naive = datetime.combine(month_start, datetime.min.time())
    next_month_naive = datetime.combine(next_month, datetime.min.time())
    revenue_rows = db.query(
        Payment.currency, func.coalesce(func.sum(Payment.amount), 0)
    ).join(Appointment, Appointment.id == Payment.appointment_id).filter(
        Payment.created_at >= month_start_naive,
        Payment.created_at < next_month_naive,
        Payment.status == PaymentStatus.PAID.value,
    ).group_by(Payment.currency).all()
    revenue_by_currency = {
        (currency or "USD").upper(): float(amount or 0)
        for currency, amount in revenue_rows
    }

    return SuperAdminStats(
        total_tenants=total_tenants,
        active_tenants=active_tenants,
        total_users=total_users,
        total_appointments_today=int(appts_today),
        total_revenue_month=0.0,
        revenue_month_by_currency=revenue_by_currency,
        total_patients=int(total_patients),
        total_doctors=int(total_doctors),
        total_appointments_month=int(appointments_month),
    )


@router.get("/tenants", response_model=list[SuperAdminTenantOut],
            dependencies=[Depends(require_superadmin)])
def list_tenants(db: Session = Depends(get_db)):
    tenants = db.query(Tenant).order_by(Tenant.created_at.desc()).limit(500).all()
    ids = [tenant.id for tenant in tenants]
    if not ids:
        return []
    month_start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    doctor_counts = dict(db.query(Doctor.tenant_id, func.count(Doctor.id))
        .filter(Doctor.tenant_id.in_(ids)).group_by(Doctor.tenant_id).all())
    patient_counts = dict(db.query(Patient.tenant_id, func.count(Patient.id))
        .filter(Patient.tenant_id.in_(ids)).group_by(Patient.tenant_id).all())
    appointment_counts = dict(db.query(Appointment.tenant_id, func.count(Appointment.id))
        .filter(Appointment.tenant_id.in_(ids), Appointment.starts_at >= month_start,
            Appointment.starts_at < (month_start.replace(day=28) + timedelta(days=4)).replace(day=1))
        .group_by(Appointment.tenant_id).all())
    return [_to_out(tenant, stats={
        "total_doctors": int(doctor_counts.get(tenant.id, 0)),
        "total_patients": int(patient_counts.get(tenant.id, 0)),
        "appointments_this_month": int(appointment_counts.get(tenant.id, 0)),
    }) for tenant in tenants]


@router.post("/tenants", response_model=SuperAdminTenantOut, status_code=201,
             dependencies=[Depends(require_superadmin)])
def create_tenant(
    payload: TenantCreateSA, request: Request, db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    if not db.query(SaaSPlan).filter(SaaSPlan.code == payload.plan, SaaSPlan.is_active.is_(True)).first():
        raise HTTPException(422, "Select an active SaaS plan")
    if db.query(Tenant).filter(Tenant.slug == payload.subdomain).first():
        raise HTTPException(409, "Subdomain already in use")
    if db.query(User).filter(User.email == payload.admin_email).first():
        raise HTTPException(409, "Admin email already registered")

    t = Tenant(
        slug=payload.subdomain,
        name=payload.name,
        plan=payload.plan,
        status="active",
        branding_support_email=payload.support_email,
    )
    db.add(t)
    db.flush()

    admin_user = User(
        email=payload.admin_email,
        full_name=payload.admin_name,
        hashed_password=hash_password(payload.admin_password),
        role=Role.ADMIN,
        tenant_id=t.id,
        is_active=True,
        email_verified=True,
    )
    db.add(admin_user)
    db.flush()
    _audit_event(db, actor.id, "tenant.created", "tenant", t.id, request, {
        "plan": t.plan, "admin_user_id": admin_user.id,
    })
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.patch("/tenants/{tid}", response_model=SuperAdminTenantOut,
              dependencies=[Depends(require_superadmin)])
def update_tenant(
    tid: int, payload: TenantUpdateSA, request: Request,
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is pending deletion; restore it before editing")
    if payload.name is not None:
        t.name = payload.name
    if payload.plan is not None:
        plan = db.query(SaaSPlan).filter(SaaSPlan.code == payload.plan, SaaSPlan.is_active.is_(True)).first()
        if not plan:
            raise HTTPException(422, "Unknown SaaS plan")
        subscription = db.query(SaaSSubscription).filter(
            SaaSSubscription.tenant_id == t.id,
            SaaSSubscription.status.in_(["incomplete", "trialing", "active", "past_due", "unpaid"]),
        ).order_by(SaaSSubscription.created_at.desc()).first()
        if subscription and subscription.provider_subscription_id:
            raise HTTPException(409, "This clinic has provider-managed billing; change its plan through the billing provider first")
        if subscription:
            subscription.plan_id = plan.id
        t.plan = plan.code
    if payload.is_active is not None:
        next_status = "active" if payload.is_active else "suspended"
        if t.status != next_status:
            _invalidate_tenant_sessions(db, t.id)
        t.status = next_status
    if payload.support_email is not None:
        t.branding_support_email = payload.support_email
    _audit_event(db, actor.id, "tenant.updated", "tenant", t.id, request, {
        "name": t.name, "plan": t.plan, "status": t.status,
    })
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/suspend", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_superadmin)])
def suspend_tenant(
    tid: int, request: Request, db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is pending deletion; restore it first")
    if t.status == "suspended":
        raise HTTPException(400, "Tenant is already suspended")
    t.status = "suspended"
    _invalidate_tenant_sessions(db, t.id)
    _audit_event(db, actor.id, "tenant.suspended", "tenant", t.id, request)
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/activate", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_superadmin)])
def activate_tenant(
    tid: int, request: Request, db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Use the restore endpoint for a clinic pending deletion")
    t.status = "active"
    _invalidate_tenant_sessions(db, t.id)
    _audit_event(db, actor.id, "tenant.activated", "tenant", t.id, request)
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.delete("/tenants/{tid}", status_code=204,
               dependencies=[Depends(require_superadmin)])
def delete_tenant(
    tid: int,
    request: Request,
    reason: str | None = Query(default=None, max_length=500),
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    """Request clinic deletion without physically deleting clinical or audit data."""
    t = db.query(Tenant).filter(Tenant.id == tid).with_for_update().first()
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is already pending deletion")
    t.status = "deletion_pending"
    _invalidate_tenant_sessions(db, t.id)
    t.deletion_requested_at = datetime.now(timezone.utc)
    t.deletion_requested_by_id = actor.id
    t.deletion_reason = reason.strip() if reason and reason.strip() else None
    db.add(ActivityLog(
        user_id=actor.id,
        action="tenant.deletion_requested",
        entity="tenant",
        entity_id=t.id,
        metadata_json=json.dumps({"reason": t.deletion_reason}),
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))
    db.commit()


@router.post("/tenants/{tid}/restore", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_superadmin)])
def restore_tenant(
    tid: int,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(get_current_active_user),
):
    """Restore a clinic previously marked as pending deletion."""
    t = db.query(Tenant).filter(Tenant.id == tid).with_for_update().first()
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status != "deletion_pending":
        raise HTTPException(409, "Clinic is not pending deletion")
    t.status = "active"
    _invalidate_tenant_sessions(db, t.id)
    t.deletion_requested_at = None
    t.deletion_requested_by_id = None
    t.deletion_reason = None
    db.add(ActivityLog(
        user_id=actor.id,
        action="tenant.restored",
        entity="tenant",
        entity_id=t.id,
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))
    db.commit()
    db.refresh(t)
    return _to_out(t)


class GlobalUserStatusUpdate(BaseModel):
    is_active: bool
    is_blocked: bool


def _audit_event(db: Session, actor_id: int, action: str, entity: str, entity_id: int,
                 request: Request, metadata: dict | None = None) -> None:
    db.add(ActivityLog(
        user_id=actor_id, action=action, entity=entity, entity_id=entity_id,
        metadata_json=json.dumps(metadata or {}),
        ip=request.client.host if request and request.client else None,
        user_agent=request.headers.get("user-agent") if request else None,
    ))


@router.get("/users", dependencies=[Depends(require_superadmin)])
def list_global_users(
    q: str | None = Query(default=None, max_length=160),
    role: str | None = Query(default=None, max_length=32),
    tenant_id: int | None = Query(default=None, ge=1),
    status: str | None = Query(default=None, pattern="^(active|blocked|inactive|deleted)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(User, Tenant.name).outerjoin(Tenant, Tenant.id == User.tenant_id)
    query = query.filter(User.role != "superadmin")
    if q:
        term = f"%{q.strip()}%"
        query = query.filter(or_(User.email.ilike(term), User.full_name.ilike(term)))
    if role:
        query = query.filter(User.role == role)
    if tenant_id:
        query = query.filter(User.tenant_id == tenant_id)
    if status == "active":
        query = query.filter(User.is_active.is_(True), User.is_blocked.is_(False), User.deleted_at.is_(None))
    elif status == "blocked":
        query = query.filter(User.is_blocked.is_(True))
    elif status == "inactive":
        query = query.filter(User.is_active.is_(False), User.is_blocked.is_(False), User.deleted_at.is_(None))
    elif status == "deleted":
        query = query.filter(User.deleted_at.is_not(None))
    total = query.count()
    rows = query.order_by(User.created_at.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [{
        "id": user.id, "email": user.email, "full_name": user.full_name,
        "role": user.role, "tenant_id": user.tenant_id, "tenant_name": tenant_name,
        "is_active": user.is_active, "is_blocked": user.is_blocked,
        "email_verified": user.email_verified, "two_factor_enabled": user.two_factor_enabled,
        "deleted_at": user.deleted_at.isoformat() if user.deleted_at else None,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    } for user, tenant_name in rows]}


@router.patch("/users/{user_id}/status", dependencies=[Depends(require_superadmin)])
def update_global_user_status(
    user_id: int, payload: GlobalUserStatusUpdate, request: Request,
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    user = db.query(User).filter(User.id == user_id).with_for_update().first()
    if not user:
        raise HTTPException(404, "User not found")
    if user.role == "superadmin":
        raise HTTPException(409, "Global administrator accounts cannot be changed here")
    if user.deleted_at:
        raise HTTPException(409, "Deleted users cannot be reactivated from this screen")
    if user.id == actor.id:
        raise HTTPException(409, "You cannot change your own account status")
    user.is_active = payload.is_active
    user.is_blocked = payload.is_blocked
    if payload.is_blocked or not payload.is_active:
        user.token_version += 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id, RefreshToken.revoked.is_(False)
        ).update({"revoked": True}, synchronize_session=False)
    _audit_event(db, actor.id, "user.global_status_updated", "user", user.id, request, {
        "is_active": user.is_active, "is_blocked": user.is_blocked,
    })
    db.commit()
    return {"id": user.id, "is_active": user.is_active, "is_blocked": user.is_blocked}


@router.get("/audit", dependencies=[Depends(require_superadmin)])
def list_global_audit(
    action: str | None = Query(default=None, max_length=120),
    entity: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(ActivityLog)
    if action:
        query = query.filter(ActivityLog.action.ilike(f"%{action.strip()}%"))
    if entity:
        query = query.filter(ActivityLog.entity == entity)
    total = query.count()
    rows = query.order_by(ActivityLog.created_at.desc(), ActivityLog.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [{
        "id": row.id, "actor_id": row.user_id, "action": row.action,
        "entity": row.entity, "entity_id": row.entity_id, "ip": row.ip,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    } for row in rows]}


@router.get("/operations/overview", dependencies=[Depends(require_superadmin)])
def operations_overview(db: Session = Depends(get_db)):
    now_utc = datetime.now(timezone.utc)
    now_naive = now_utc.replace(tzinfo=None)
    since = now_naive - timedelta(hours=24)
    return {
        "clinics_total": int(db.query(func.count(Tenant.id)).scalar() or 0),
        "clinics_active": int(db.query(func.count(Tenant.id)).filter(Tenant.status == "active").scalar() or 0),
        "clinics_suspended": int(db.query(func.count(Tenant.id)).filter(Tenant.status == "suspended").scalar() or 0),
        "clinics_pending_deletion": int(db.query(func.count(Tenant.id)).filter(Tenant.status == "deletion_pending").scalar() or 0),
        "users_locked": int(db.query(func.count(User.id)).filter(User.locked_until.is_not(None), User.locked_until > now_utc).scalar() or 0),
        "audit_events_24h": int(db.query(func.count(ActivityLog.id)).filter(ActivityLog.created_at >= since).scalar() or 0),
        "subscriptions_past_due": int(db.query(func.count(SaaSSubscription.id)).filter(SaaSSubscription.status == "past_due").scalar() or 0),
    }


class SupportTicketCreate(BaseModel):
    subject: str = Field(min_length=5, max_length=180)
    description: str = Field(min_length=10, max_length=5000)
    category: str = Field(default="general", pattern="^(general|billing|technical|security|account)$")


class SupportTicketUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(open|in_progress|waiting_user|resolved|closed)$")
    priority: str | None = Field(default=None, pattern="^(low|normal|high|urgent)$")
    assigned_to_id: int | None = None
    message: str | None = Field(default=None, min_length=2, max_length=3000)


class PlatformSettingsUpdate(BaseModel):
    maintenance_mode: bool | None = None
    public_registration_enabled: bool | None = None
    announcement_enabled: bool | None = None
    announcement_message: str | None = Field(default=None, max_length=500)
    default_language: Literal["en", "es", "pt", "fr"] | None = None


def _platform_settings(db: Session) -> dict:
    defaults = {
        "maintenance_mode": False,
        "public_registration_enabled": True,
        "announcement_enabled": False,
        "announcement_message": "",
        "default_language": "en",
    }
    rows = db.query(PlatformSetting).all()
    values = {row.key: row.value for row in rows}
    return {**defaults, **values}


@router.post("/support/tickets", status_code=201)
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
    _audit_event(db, actor.id, "support_ticket.created", "support_ticket", ticket.id, request)
    db.commit()
    db.refresh(ticket)
    return {
        "id": ticket.id, "subject": ticket.subject, "category": ticket.category,
        "priority": ticket.priority, "status": ticket.status,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
    }


@router.get("/support/tickets", dependencies=[Depends(require_superadmin)])
def list_support_tickets(
    status: str | None = Query(default=None, pattern="^(open|in_progress|waiting_user|resolved|closed)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(SupportTicket, Tenant.name, User.email).outerjoin(
        Tenant, Tenant.id == SupportTicket.tenant_id
    ).outerjoin(User, User.id == SupportTicket.created_by_id)
    if status:
        query = query.filter(SupportTicket.status == status)
    total = query.count()
    rows = query.order_by(SupportTicket.updated_at.desc(), SupportTicket.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "items": [{
        "id": ticket.id, "tenant_id": ticket.tenant_id, "tenant_name": tenant_name,
        "created_by_id": ticket.created_by_id, "created_by_email": email,
        "subject": ticket.subject, "description": ticket.description,
        "category": ticket.category, "priority": ticket.priority, "status": ticket.status,
        "assigned_to_id": ticket.assigned_to_id, "messages": ticket.messages or [],
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
    } for ticket, tenant_name, email in rows]}


@router.patch("/support/tickets/{ticket_id}", dependencies=[Depends(require_superadmin)])
def update_support_ticket(
    ticket_id: int, payload: SupportTicketUpdate, request: Request,
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).with_for_update().first()
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    changes = payload.model_dump(exclude_unset=True)
    message = changes.pop("message", None)
    assigned_to_id = changes.get("assigned_to_id")
    if assigned_to_id is not None:
        assignee = db.get(User, assigned_to_id)
        if not assignee or assignee.role != "superadmin" or not assignee.is_active or assignee.is_blocked:
            raise HTTPException(422, "Assignee must be an active global administrator")
    for key, value in changes.items():
        setattr(ticket, key, value)
    if message and message.strip():
        messages = list(ticket.messages or [])
        messages.append({
            "author_id": actor.id, "author_role": "superadmin",
            "message": message.strip(),
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
        ticket.messages = messages
    _audit_event(db, actor.id, "support_ticket.updated", "support_ticket", ticket.id, request, {
        "changed_fields": list(changes.keys()), "message_added": bool(message),
    })
    db.commit()
    db.refresh(ticket)
    return {"id": ticket.id, "status": ticket.status, "priority": ticket.priority,
            "assigned_to_id": ticket.assigned_to_id, "messages": ticket.messages or []}


@router.get("/settings", dependencies=[Depends(require_superadmin)])
def get_platform_settings(db: Session = Depends(get_db)):
    return _platform_settings(db)


@router.patch("/settings", dependencies=[Depends(require_superadmin)])
def update_platform_settings(
    payload: PlatformSettingsUpdate, request: Request,
    db: Session = Depends(get_db), actor: User = Depends(get_current_active_user),
):
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        return _platform_settings(db)
    for key, value in changes.items():
        setting = db.query(PlatformSetting).filter(PlatformSetting.key == key).first()
        if setting:
            setting.value = value
            setting.updated_by_id = actor.id
        else:
            db.add(PlatformSetting(key=key, value=value, updated_by_id=actor.id))
    _audit_event(db, actor.id, "platform_settings.updated", "platform_settings", 0, request, {
        "changed_keys": list(changes.keys()),
    })
    db.commit()
    return _platform_settings(db)
