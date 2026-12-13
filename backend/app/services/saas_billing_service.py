from datetime import datetime, timezone
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Appointment, Doctor, Patient, SaaSPlan, SaaSSubscription, SaaSUsageCounter, Tenant, User


ACTIVE_ENTITLEMENT_STATUSES = {"active", "trialing", "past_due"}


def get_tenant_plan(db: Session, tenant: Tenant) -> SaaSPlan | None:
    subscription = (
        db.query(SaaSSubscription)
        .filter(
            SaaSSubscription.tenant_id == tenant.id,
            SaaSSubscription.status.in_(ACTIVE_ENTITLEMENT_STATUSES),
        )
        .order_by(SaaSSubscription.created_at.desc())
        .first()
    )
    if subscription:
        return subscription.plan
    legacy_code = (tenant.plan or "starter").strip().lower()
    legacy_code = {"pro": "professional", "free": "starter", "basic": "starter"}.get(legacy_code, legacy_code)
    return db.query(SaaSPlan).filter(SaaSPlan.code == legacy_code).first()


def _month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    current = now or datetime.now(timezone.utc)
    current = current.astimezone(timezone.utc)
    start = current.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def get_usage_snapshot(db: Session, tenant_id: int) -> dict:
    start, end = _month_bounds()
    doctors = db.query(func.count(Doctor.id)).filter(Doctor.tenant_id == tenant_id).scalar() or 0
    patients = db.query(func.count(Patient.id)).filter(
        Patient.tenant_id == tenant_id, Patient.deleted_at.is_(None)
    ).scalar() or 0
    staff = db.query(func.count(User.id)).filter(
        User.tenant_id == tenant_id, User.deleted_at.is_(None), User.role != "patient"
    ).scalar() or 0
    appointments = db.query(func.count(Appointment.id)).filter(
        Appointment.tenant_id == tenant_id,
        Appointment.created_at >= start,
        Appointment.created_at < end,
        Appointment.deleted_at.is_(None),
    ).scalar() or 0
    counter = db.query(SaaSUsageCounter).filter(
        SaaSUsageCounter.tenant_id == tenant_id,
        SaaSUsageCounter.metric == "appointments_month",
        SaaSUsageCounter.period_start == start,
    ).first()
    if counter:
        appointments = max(int(appointments), int(counter.quantity))
    return {
        "staff": int(staff),
        "doctors": int(doctors),
        "patients": int(patients),
        "appointments_month": int(appointments),
        "period_start": start,
        "period_end": end,
    }


def assert_plan_limit(db: Session, tenant_id: int, metric: str, additional: int = 1) -> None:
    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).with_for_update().first()
    if not tenant:
        return
    plan = get_tenant_plan(db, tenant)
    if not plan:
        return
    limits = {
        "staff": plan.max_staff,
        "doctors": plan.max_doctors,
        "patients": plan.max_patients,
        "appointments_month": plan.max_appointments_month,
    }
    limit = limits.get(metric)
    if limit is None:
        return
    usage = get_usage_snapshot(db, tenant_id).get(metric, 0)
    if usage + max(0, additional) > limit:
        from fastapi import HTTPException
        raise HTTPException(
            status_code=402,
            detail={
                "code": "plan_limit_reached",
                "metric": metric,
                "limit": limit,
                "used": usage,
                "plan": plan.code,
                "message": "The clinic has reached the limit included in its current plan.",
            },
        )



def record_usage(db: Session, tenant_id: int, metric: str, quantity: int = 1) -> None:
    if quantity <= 0:
        return
    start, end = _month_bounds()
    db.query(Tenant).filter(Tenant.id == tenant_id).with_for_update().first()
    counter = db.query(SaaSUsageCounter).filter(
        SaaSUsageCounter.tenant_id == tenant_id,
        SaaSUsageCounter.metric == metric,
        SaaSUsageCounter.period_start == start,
    ).with_for_update().first()
    if counter:
        counter.quantity += quantity
    else:
        db.add(SaaSUsageCounter(
            tenant_id=tenant_id, metric=metric, period_start=start,
            period_end=end, quantity=quantity,
        ))
    db.flush()



def assert_plan_feature(db: Session, tenant_id: int, feature: str) -> None:
    tenant = db.get(Tenant, tenant_id)
    if not tenant:
        return
    plan = get_tenant_plan(db, tenant)
    if plan and feature not in (plan.features or []):
        from fastapi import HTTPException
        raise HTTPException(
            status_code=402,
            detail={
                "code": "plan_feature_unavailable",
                "feature": feature,
                "plan": plan.code,
                "message": "This feature is not included in the clinic's current plan.",
            },
        )
