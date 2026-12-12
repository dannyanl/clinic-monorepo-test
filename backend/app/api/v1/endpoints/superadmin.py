from datetime import datetime, timedelta, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func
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
    RefreshToken,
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
    total_users = (
        db.query(func.count(User.id)).filter(User.deleted_at.is_(None)).scalar() or 0
    )
    appts_today = (
        db.query(func.count(Appointment.id))
        .filter(Appointment.starts_at >= start_today, Appointment.starts_at < end_today)
        .scalar()
        or 0
    )
    revenue_month = (
        db.query(func.coalesce(func.sum(Payment.amount), 0))
        .filter(
            Payment.created_at >= month_start_dt,
            Payment.status == PaymentStatus.PAID.value,
        )
        .scalar()
        or 0
    )

    return SuperAdminStats(
        total_tenants=total_tenants,
        active_tenants=active_tenants,
        total_users=total_users,
        total_appointments_today=int(appts_today),
        total_revenue_month=float(revenue_month),
    )


@router.get("/tenants", response_model=list[SuperAdminTenantOut],
            dependencies=[Depends(require_superadmin)])
def list_tenants(db: Session = Depends(get_db)):
    tenants = db.query(Tenant).order_by(Tenant.created_at.desc()).all()
    result = []
    for t in tenants:
        doc_count = (
            db.query(func.count(Doctor.id))
            .filter(Doctor.tenant_id == t.id)
            .scalar()
            or 0
        )
        pat_count = (
            db.query(func.count(Patient.id))
            .filter(Patient.tenant_id == t.id)
            .scalar()
            or 0
        )
        result.append(
            _to_out(
                t,
                stats={
                    "total_doctors": doc_count,
                    "total_patients": pat_count,
                    "appointments_this_month": 0,
                },
            )
        )
    return result


@router.post("/tenants", response_model=SuperAdminTenantOut, status_code=201,
             dependencies=[Depends(require_superadmin)])
def create_tenant(payload: TenantCreateSA, db: Session = Depends(get_db)):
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
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.patch("/tenants/{tid}", response_model=SuperAdminTenantOut,
              dependencies=[Depends(require_superadmin)])
def update_tenant(tid: int, payload: TenantUpdateSA, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is pending deletion; restore it before editing")
    if payload.name is not None:
        t.name = payload.name
    if payload.plan is not None:
        t.plan = payload.plan
    if payload.is_active is not None:
        next_status = "active" if payload.is_active else "suspended"
        if t.status != next_status:
            _invalidate_tenant_sessions(db, t.id)
        t.status = next_status
    if payload.support_email is not None:
        t.branding_support_email = payload.support_email
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/suspend", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_superadmin)])
def suspend_tenant(tid: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Clinic is pending deletion; restore it first")
    if t.status == "suspended":
        raise HTTPException(400, "Tenant is already suspended")
    t.status = "suspended"
    _invalidate_tenant_sessions(db, t.id)
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/activate", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_superadmin)])
def activate_tenant(tid: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "deletion_pending":
        raise HTTPException(409, "Use the restore endpoint for a clinic pending deletion")
    t.status = "active"
    _invalidate_tenant_sessions(db, t.id)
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
