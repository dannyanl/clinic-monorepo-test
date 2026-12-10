from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.v1.dependencies.auth import require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.database.database import get_db
from app.models import (
    Appointment,
    Doctor,
    Patient,
    Payment,
    PaymentStatus,
    Tenant,
    User,
)

router = APIRouter()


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
    admin_password: str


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
        stats=stats,
    )


@router.get("/stats", response_model=SuperAdminStats,
            dependencies=[Depends(require_permission("admin", "read", Role.SUPERADMIN))])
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
            dependencies=[Depends(require_permission("admin", "read", Role.SUPERADMIN))])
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
             dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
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
              dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def update_tenant(tid: int, payload: TenantUpdateSA, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if payload.name is not None:
        t.name = payload.name
    if payload.plan is not None:
        t.plan = payload.plan
    if payload.is_active is not None:
        t.status = "active" if payload.is_active else "suspended"
    if payload.support_email is not None:
        t.branding_support_email = payload.support_email
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/suspend", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def suspend_tenant(tid: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    if t.status == "suspended":
        raise HTTPException(400, "Tenant is already suspended")
    t.status = "suspended"
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.post("/tenants/{tid}/activate", response_model=SuperAdminTenantOut,
             dependencies=[Depends(require_permission("admin", "write", Role.SUPERADMIN))])
def activate_tenant(tid: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    t.status = "active"
    db.commit()
    db.refresh(t)
    return _to_out(t)


@router.delete("/tenants/{tid}", status_code=204,
               dependencies=[Depends(require_permission("admin", "delete", Role.SUPERADMIN))])
def delete_tenant(tid: int, db: Session = Depends(get_db)):
    t = db.get(Tenant, tid)
    if not t:
        raise HTTPException(404, "Tenant not found")
    db.delete(t)
    db.commit()
