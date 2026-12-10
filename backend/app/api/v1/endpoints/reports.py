from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, User
from app.schemas import (
    CancellationReport,
    DashboardMetrics,
    DoctorDashboardMetrics,
    OccupancyReport,
    RevenueReport,
)

router = APIRouter()


@router.get("/dashboard", response_model=DashboardMetrics,
            dependencies=[Depends(require_permission("reports", "read",
                            Role.ADMIN, Role.RECEPTIONIST))])
def dashboard(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    ids = tenant_scope_ids(me, db)
    today = datetime.now(UTC).date()
    start_today = datetime.combine(today, datetime.min.time(), tzinfo=UTC)
    end_today = start_today + timedelta(days=1)
    month_start = today.replace(day=1)
    month_start_dt = datetime.combine(month_start, datetime.min.time(), tzinfo=UTC)
    ids = tenant_scope_ids(me, db)  # own clinic (or network chain from admins)

    appts_today = db.query(func.count(Appointment.id)).filter(
        Appointment.tenant_id.in_(ids),
        Appointment.starts_at >= start_today,
        Appointment.starts_at < end_today,
    ).scalar() or 0

    pending = db.query(func.count(Appointment.id)).filter(
        Appointment.tenant_id.in_(ids),
        Appointment.status == AppointmentStatus.PENDING.value,
    ).scalar() or 0

    revenue = (
        db.query(func.coalesce(func.sum(Doctor.consultation_fee), 0))
        .join(Appointment, Appointment.doctor_id == Doctor.id)
        .filter(
            Appointment.tenant_id.in_(ids),
            Appointment.status == AppointmentStatus.COMPLETED.value,
            Appointment.starts_at >= month_start_dt,
        )
        .scalar()
    ) or Decimal("0")

    total_patients = db.query(func.count(Patient.id)).filter(
        Patient.tenant_id.in_(ids),
        Patient.deleted_at.is_(None),
    ).scalar() or 0

    total_doctors = db.query(func.count(Doctor.id)).filter(
        Doctor.tenant_id.in_(ids),
    ).scalar() or  0

    return DashboardMetrics(
        total_patients=total_patients,
        total_doctors=total_doctors,
        appointments_today=appts_today,
        appointments_pending=pending,
        revenue_month=revenue,
    )


@router.get("/doctor-dashboard", response_model=DoctorDashboardMetrics,
            dependencies=[Depends(require_permission("appointments", "read",
                            Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST))])
def doctor_dashboard(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Per-doctor metrics shown on the doctor's own dashboard."""
    block_superadmin_phi(me)
    ids = tenant_scope_ids(me, db)
    today = datetime.now(UTC).date()
    start_today = datetime.combine(today, datetime.min.time(), tzinfo=UTC)
    end_today = start_today + timedelta(days=1)
    week_start = today - timedelta(days=today.weekday())
    week_start_dt = datetime.combine(week_start, datetime.min.time(), tzinfo=UTC)
    month_start = today.replace(day=1)
    month_start_dt = datetime.combine(month_start, datetime.min.time(), tzinfo=UTC)

    doctor = db.query(Doctor).filter(Doctor.user_id == me.id).first()
    if not doctor:
        raise HTTPException(404, "Doctor profile not found")

    appts_today = db.query(func.count(Appointment.id)).filter(
        Appointment.doctor_id == doctor.id,
        Appointment.tenant_id.in_(ids),
        Appointment.starts_at >= start_today,
        Appointment.starts_at < end_today,
    ).scalar() or 0

    appts_week = db.query(func.count(Appointment.id)).filter(
        Appointment.doctor_id == doctor.id,
        Appointment.tenant_id.in_(ids),
        Appointment.starts_at >= week_start_dt,
        Appointment.starts_at < end_today,
    ).scalar() or 0

    pending = db.query(func.count(Appointment.id)).filter(
        Appointment.doctor_id == doctor.id,
        Appointment.tenant_id.in_(ids),
        Appointment.status == AppointmentStatus.PENDING.value,
    ).scalar() or 0

    total_patients = (
        db.query(func.count(func.distinct(Appointment.patient_id)))
        .filter(
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id.in_(ids),
        )
        .scalar()
    ) or 0

    revenue = (
        db.query(func.coalesce(func.sum(Doctor.consultation_fee), 0))
        .join(Appointment, Appointment.doctor_id == Doctor.id)
        .filter(
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id.in_(ids),
            Appointment.status == AppointmentStatus.COMPLETED.value,
            Appointment.starts_at >= month_start_dt,
        )
        .scalar()
    ) or Decimal("0")

    return DoctorDashboardMetrics(
        appointments_today=appts_today,
        appointments_this_week=appts_week,
        total_patients=total_patients,
        revenue_month=revenue,
        pending_to_confirm=pending,
    )


@router.get("/occupancy", response_model=list[OccupancyReport],
            dependencies=[Depends(require_permission("reports", "read",
                            Role.ADMIN, Role.RECEPTIONIST))])
def occupancy(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    ids = tenant_scope_ids(me, db)
    out: list[OccupancyReport] = []
    doctors = (
        db.query(Doctor)
        .filter(Doctor.tenant_id.in_(ids))
        .options(joinedload(Doctor.user), joinedload(Doctor.schedules))
        .all()
    )
    for d in doctors:
        total_slots = 0
        booked_slots = 0
        current = date_from
        while current <= date_to:
            weekday = current.weekday()
            sched = next((s for s in d.schedules if s.weekday == weekday), None)
            if sched:
                start_dt = datetime.combine(current, sched.start_time, tzinfo=UTC)
                end_dt = datetime.combine(current, sched.end_time, tzinfo=UTC)
                slot_min = sched.slot_minutes or 30
                n = int((end_dt - start_dt).seconds / 60 / slot_min)
                total_slots += n
                booked = db.query(func.count(Appointment.id)).filter(
                    Appointment.doctor_id == d.id,
                    Appointment.tenant_id.in_(ids),
                    Appointment.status != AppointmentStatus.CANCELLED.value,
                    Appointment.starts_at >= start_dt,
                    Appointment.starts_at < end_dt,
                ).scalar() or 0
                booked_slots += booked
            current += timedelta(days=1)
        rate = booked_slots / total_slots if total_slots else 0.0
        out.append(OccupancyReport(
            doctor_id=d.id,
            doctor_name=d.user.full_name,
            total_slots=total_slots,
            booked_slots=booked_slots,
            occupancy_rate=round(rate * 100, 1),
        ))
    return out


@router.get("/cancellations", response_model=list[CancellationReport],
            dependencies=[Depends(require_permission("reports", "read",
                            Role.ADMIN, Role.RECEPTIONIST))])
def cancellations(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    ids = tenant_scope_ids(me, db)
    from_dt = datetime.combine(date_from, datetime.min.time(), tzinfo=UTC)
    to_dt = datetime.combine(date_to, datetime.max.time(), tzinfo=UTC)
    doctors = (
        db.query(Doctor)
        .filter(Doctor.tenant_id.in_(tenant_scope_ids(me, db)))
        .options(joinedload(Doctor.user))
        .all()
    )
    out = []
    for d in doctors:
        total = db.query(func.count(Appointment.id)).filter(
            Appointment.doctor_id == d.id,
            Appointment.tenant_id.in_(ids),
            Appointment.starts_at.between(from_dt, to_dt),
        ).scalar() or 0
        cancelled = db.query(func.count(Appointment.id)).filter(
            Appointment.doctor_id == d.id,
            Appointment.tenant_id.in_(ids),
            Appointment.status == AppointmentStatus.CANCELLED.value,
            Appointment.starts_at.between(from_dt, to_dt),
        ).scalar() or 0
        out.append(CancellationReport(
            doctor_id=d.id,
            doctor_name=d.user.full_name,
            total_appointments=total,
            cancelled=cancelled,
            cancellation_rate=round(cancelled / total * 100, 1) if total else 0.0,
        ))
    return out


@router.get("/revenue", response_model=list[RevenueReport],
            dependencies=[Depends(require_permission("reports", "read", Role.ADMIN))])
def revenue(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    ids = tenant_scope_ids(me, db)
    from_dt = datetime.combine(date_from, datetime.min.time(), tzinfo=UTC)
    to_dt = datetime.combine(date_to, datetime.max.time(), tzinfo=UTC)
    doctors = (
        db.query(Doctor)
        .filter(Doctor.tenant_id.in_(tenant_scope_ids(me, db)))
        .options(joinedload(Doctor.user))
        .all()
    )
    out = []
    for d in doctors:
        completed = db.query(func.count(Appointment.id)).filter(
            Appointment.doctor_id == d.id,
            Appointment.tenant_id.in_(ids),
            Appointment.status == AppointmentStatus.COMPLETED.value,
            Appointment.starts_at.between(from_dt, to_dt),
        ).scalar() or 0
        total_revenue = float(d.consultation_fee or 0) * completed
        out.append(RevenueReport(
            doctor_id=d.id,
            doctor_name=d.user.full_name,
            completed_appointments=completed,
            revenue=Decimal(str(total_revenue)),
        ))
    return out
