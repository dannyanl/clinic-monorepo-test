from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.tenant_guard import block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, AppointmentStatus, Doctor, Patient, User, ClinicInvoice, ClinicInvoicePayment, Location
from app.schemas import (
    CancellationReport,
    DashboardMetrics,
    DoctorDashboardMetrics,
    OccupancyReport,
    RevenueReport,
)

router = APIRouter()

@router.get("/clinic-operations",
            dependencies=[Depends(require_permission("reports", "read", Role.ADMIN))])
def clinic_operations(
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Operational aggregates for clinic owners; intentionally excludes patient-level details."""
    block_superadmin_phi(me)
    if not me.tenant_id:
        raise HTTPException(403, "Clinic administrator required")
    to_date = to_date or date.today()
    from_date = from_date or to_date.replace(day=1)
    if to_date < from_date or (to_date - from_date).days > 366:
        raise HTTPException(422, "Date range must be ordered and no longer than 366 days")

    start_dt = datetime.combine(from_date, datetime.min.time(), tzinfo=UTC)
    end_dt = datetime.combine(to_date + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    base = db.query(Appointment).filter(
        Appointment.tenant_id == me.tenant_id,
        Appointment.deleted_at.is_(None),
        Appointment.starts_at >= start_dt,
        Appointment.starts_at < end_dt,
    )
    counts = {
        row[0]: row[1] for row in base.with_entities(
            Appointment.status, func.count(Appointment.id)
        ).group_by(Appointment.status).all()
    }
    total_appointments = sum(counts.values())
    completed = counts.get(AppointmentStatus.COMPLETED.value, 0)
    cancelled = counts.get(AppointmentStatus.CANCELLED.value, 0)
    no_show = counts.get(AppointmentStatus.NO_SHOW.value, 0)

    staff_total = db.query(func.count(User.id)).filter(
        User.tenant_id == me.tenant_id,
        User.role.in_(["doctor", "receptionist", "nurse", "pharmacist"]),
        User.deleted_at.is_(None),
    ).scalar() or 0
    staff_active = db.query(func.count(User.id)).filter(
        User.tenant_id == me.tenant_id,
        User.role.in_(["doctor", "receptionist", "nurse", "pharmacist"]),
        User.deleted_at.is_(None), User.is_active.is_(True),
    ).scalar() or 0

    doctor_rows = db.query(
        Doctor.id, User.full_name, func.count(Appointment.id),
        func.sum(case((Appointment.status == AppointmentStatus.COMPLETED.value, 1), else_=0)),
        func.sum(case((Appointment.status == AppointmentStatus.NO_SHOW.value, 1), else_=0)),
    ).join(User, User.id == Doctor.user_id).outerjoin(
        Appointment,
        (Appointment.doctor_id == Doctor.id)
        & (Appointment.tenant_id == me.tenant_id)
        & (Appointment.deleted_at.is_(None))
        & (Appointment.starts_at >= start_dt)
        & (Appointment.starts_at < end_dt),
    ).filter(Doctor.tenant_id == me.tenant_id).group_by(
        Doctor.id, User.full_name
    ).order_by(func.count(Appointment.id).desc()).all()

    location_rows = db.query(
        Location.id, Location.name, func.count(Appointment.id)
    ).outerjoin(
        Appointment,
        (Appointment.location_id == Location.id)
        & (Appointment.tenant_id == me.tenant_id)
        & (Appointment.deleted_at.is_(None))
        & (Appointment.starts_at >= start_dt)
        & (Appointment.starts_at < end_dt),
    ).filter(Location.tenant_id == me.tenant_id).group_by(
        Location.id, Location.name
    ).order_by(func.count(Appointment.id).desc()).all()

    return {
        "period": {"from": from_date.isoformat(), "to": to_date.isoformat()},
        "appointments": {
            "total": total_appointments, "completed": completed,
            "cancelled": cancelled, "no_show": no_show,
            "pending": counts.get(AppointmentStatus.PENDING.value, 0),
            "confirmed": counts.get(AppointmentStatus.CONFIRMED.value, 0),
            "checked_in": counts.get(AppointmentStatus.CHECKED_IN.value, 0),
            "completion_rate": round(completed / total_appointments * 100, 2) if total_appointments else 0,
            "no_show_rate": round(no_show / total_appointments * 100, 2) if total_appointments else 0,
        },
        "staff": {"total": staff_total, "active": staff_active, "inactive": staff_total - staff_active},
        "doctors": [{
            "doctor_id": row[0], "doctor_name": row[1], "appointments": int(row[2] or 0),
            "completed": int(row[3] or 0), "no_show": int(row[4] or 0),
        } for row in doctor_rows],
        "locations": [{
            "location_id": row[0], "location_name": row[1], "appointments": int(row[2] or 0),
        } for row in location_rows],
    }




@router.get("/dashboard", response_model=DashboardMetrics,
            dependencies=[Depends(require_permission("reports", "read",
                            Role.ADMIN, Role.RECEPTIONIST))])
def dashboard(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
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


def _validate_report_range(date_from: date, date_to: date) -> None:
    """Keep report queries bounded and reject invalid date intervals."""
    if date_from > date_to:
        raise HTTPException(status_code=422, detail="date_from must be on or before date_to")
    if (date_to - date_from).days > 365:
        raise HTTPException(status_code=422, detail="Date range cannot exceed 366 days")


def _report_bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    start = datetime.combine(date_from, datetime.min.time(), tzinfo=UTC)
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    return start, end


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
    _validate_report_range(date_from, date_to)
    ids = tenant_scope_ids(me, db)
    doctors = (
        db.query(Doctor)
        .filter(Doctor.tenant_id.in_(ids))
        .options(joinedload(Doctor.user), joinedload(Doctor.schedules))
        .all()
    )

    # One grouped query replaces a query for every doctor and calendar day.
    start_dt, end_dt = _report_bounds(date_from, date_to)
    appointment_rows = (
        db.query(
            Appointment.doctor_id,
            func.date(Appointment.starts_at).label("appointment_day"),
            func.count(Appointment.id).label("booked"),
        )
        .filter(
            Appointment.tenant_id.in_(ids),
            Appointment.deleted_at.is_(None),
            Appointment.status != AppointmentStatus.CANCELLED.value,
            Appointment.starts_at >= start_dt,
            Appointment.starts_at < end_dt,
        )
        .group_by(Appointment.doctor_id, func.date(Appointment.starts_at))
        .all()
    )
    booked_by_day = {
        (row.doctor_id, str(row.appointment_day)): int(row.booked)
        for row in appointment_rows
    }

    out: list[OccupancyReport] = []
    current_dates = [
        date_from + timedelta(days=offset)
        for offset in range((date_to - date_from).days + 1)
    ]
    for doctor in doctors:
        total_slots = 0
        booked_slots = 0
        schedules_by_weekday = {schedule.weekday: schedule for schedule in doctor.schedules}
        for current in current_dates:
            schedule = schedules_by_weekday.get(current.weekday())
            if not schedule or schedule.slot_minutes <= 0 or schedule.end_time <= schedule.start_time:
                continue
            duration_minutes = int(
                (datetime.combine(current, schedule.end_time)
                 - datetime.combine(current, schedule.start_time)).total_seconds() / 60
            )
            slots = duration_minutes // schedule.slot_minutes
            total_slots += slots
            booked_slots += booked_by_day.get((doctor.id, current.isoformat()), 0)
        rate = booked_slots / total_slots if total_slots else 0.0
        out.append(OccupancyReport(
            doctor_id=doctor.id,
            doctor_name=doctor.user.full_name,
            total_slots=total_slots,
            booked_slots=booked_slots,
            occupancy_rate=round(rate, 4),
        ))
    return out


@router.get("/cancellations", response_model=CancellationReport,
            dependencies=[Depends(require_permission("reports", "read",
                            Role.ADMIN, Role.RECEPTIONIST))])
def cancellations(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    _validate_report_range(date_from, date_to)
    ids = tenant_scope_ids(me, db)
    start_dt, end_dt = _report_bounds(date_from, date_to)
    total, cancelled, no_show = (
        db.query(
            func.count(Appointment.id),
            func.coalesce(func.sum(
                case((Appointment.status == AppointmentStatus.CANCELLED.value, 1), else_=0)
            ), 0),
            func.coalesce(func.sum(
                case((Appointment.status == AppointmentStatus.NO_SHOW.value, 1), else_=0)
            ), 0),
        )
        .filter(
            Appointment.tenant_id.in_(ids),
            Appointment.deleted_at.is_(None),
            Appointment.starts_at >= start_dt,
            Appointment.starts_at < end_dt,
        )
        .one()
    )
    total = int(total or 0)
    cancelled = int(cancelled or 0)
    no_show = int(no_show or 0)
    return CancellationReport(
        period_start=date_from,
        period_end=date_to,
        total=total,
        cancelled=cancelled,
        no_show=no_show,
        cancellation_rate=round((cancelled + no_show) / total, 4) if total else 0.0,
    )


@router.get("/revenue", response_model=RevenueReport,
            dependencies=[Depends(require_permission("reports", "read", Role.ADMIN))])
def revenue(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    block_superadmin_phi(me)
    _validate_report_range(date_from, date_to)
    ids = tenant_scope_ids(me, db)
    start_dt, end_dt = _report_bounds(date_from, date_to)

    rows = (
        db.query(
            Doctor.user_id,
            User.full_name,
            func.coalesce(func.sum(Doctor.consultation_fee), 0).label("doctor_revenue"),
        )
        .join(Appointment, Appointment.doctor_id == Doctor.id)
        .join(User, User.id == Doctor.user_id)
        .filter(
            Doctor.tenant_id.in_(ids),
            Appointment.tenant_id.in_(ids),
            Appointment.deleted_at.is_(None),
            Appointment.status == AppointmentStatus.COMPLETED.value,
            Appointment.starts_at >= start_dt,
            Appointment.starts_at < end_dt,
        )
        .group_by(Doctor.user_id, User.full_name)
        .all()
    )
    by_doctor = {
        row.full_name: Decimal(str(row.doctor_revenue or 0))
        for row in rows
    }
    total_revenue = sum(by_doctor.values(), Decimal("0"))
    return RevenueReport(
        period_start=date_from,
        period_end=date_to,
        total_revenue=total_revenue,
        by_doctor=by_doctor,
    )


class ExecutiveSnapshot(BaseModel):
    appointments: int
    completed: int
    cancelled: int
    no_show: int
    unique_patients: int
    cancellation_rate: float
    invoices: int
    billed_by_currency: dict[str, str]
    collected_by_currency: dict[str, str]


class ExecutiveTrendPoint(BaseModel):
    date: date
    appointments: int


class ExecutiveInsight(BaseModel):
    code: str
    severity: str
    value: float


class ExecutiveAnalytics(BaseModel):
    period_start: date
    period_end: date
    current: ExecutiveSnapshot
    previous: ExecutiveSnapshot
    appointment_change_pct: float
    trend: list[ExecutiveTrendPoint]
    insights: list[ExecutiveInsight]


@router.get("/executive", response_model=ExecutiveAnalytics,
            dependencies=[Depends(require_permission("reports", "read", Role.ADMIN))])
def executive_analytics(
    date_from: date = Query(...),
    date_to: date = Query(...),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    """Tenant-scoped operational analytics; returns aggregates, never patient details."""
    block_superadmin_phi(me)
    _validate_report_range(date_from, date_to)
    ids = tenant_scope_ids(me, db)
    start_dt, end_dt = _report_bounds(date_from, date_to)
    days = (date_to - date_from).days + 1
    previous_to = date_from - timedelta(days=1)
    previous_from = previous_to - timedelta(days=days - 1)
    previous_start, previous_end = _report_bounds(previous_from, previous_to)

    def snapshot(start, end):
        rows = db.query(Appointment.status, func.count(Appointment.id)).filter(
            Appointment.tenant_id.in_(ids), Appointment.deleted_at.is_(None),
            Appointment.starts_at >= start, Appointment.starts_at < end,
        ).group_by(Appointment.status).all()
        counts = {str(status): int(count or 0) for status, count in rows}
        total = sum(counts.values())
        patients = db.query(func.count(func.distinct(Appointment.patient_id))).filter(
            Appointment.tenant_id.in_(ids), Appointment.deleted_at.is_(None),
            Appointment.starts_at >= start, Appointment.starts_at < end,
        ).scalar() or 0
        invoice_rows = db.query(
            ClinicInvoice.currency,
            func.coalesce(func.sum(ClinicInvoice.total), 0),
            func.count(ClinicInvoice.id),
        ).filter(
            ClinicInvoice.tenant_id.in_(ids),
            ClinicInvoice.issue_date >= start.date(),
            ClinicInvoice.issue_date < end.date(),
            ClinicInvoice.status.in_(("issued", "partially_paid", "paid", "overdue")),
        ).group_by(ClinicInvoice.currency).all()
        billed = {str(currency): str(total_amount or 0) for currency, total_amount, _ in invoice_rows}
        payment_rows = db.query(
            ClinicInvoicePayment.currency,
            func.coalesce(func.sum(ClinicInvoicePayment.amount), 0),
        ).join(ClinicInvoice, ClinicInvoice.id == ClinicInvoicePayment.invoice_id).filter(
            ClinicInvoice.tenant_id.in_(ids),
            ClinicInvoice.status != "void",
            ClinicInvoicePayment.received_at >= start,
            ClinicInvoicePayment.received_at < end,
        ).group_by(ClinicInvoicePayment.currency).all()
        collected = {str(currency): str(amount or 0) for currency, amount in payment_rows}
        cancelled = counts.get(AppointmentStatus.CANCELLED.value, 0)
        no_show = counts.get(AppointmentStatus.NO_SHOW.value, 0)
        completed = counts.get(AppointmentStatus.COMPLETED.value, 0)
        return {
            "appointments": total, "completed": completed, "cancelled": cancelled,
            "no_show": no_show, "unique_patients": int(patients),
            "cancellation_rate": round((cancelled + no_show) / total, 4) if total else 0.0,
            "invoices": sum(int(row[2] or 0) for row in invoice_rows),
            "billed_by_currency": billed, "collected_by_currency": collected,
        }

    current, previous = snapshot(start_dt, end_dt), snapshot(previous_start, previous_end)
    daily_rows = db.query(func.date(Appointment.starts_at), func.count(Appointment.id)).filter(
        Appointment.tenant_id.in_(ids), Appointment.deleted_at.is_(None),
        Appointment.starts_at >= start_dt, Appointment.starts_at < end_dt,
    ).group_by(func.date(Appointment.starts_at)).all()
    daily = {str(day): int(count or 0) for day, count in daily_rows}
    trend = [{"date": (date_from + timedelta(days=i)).isoformat(),
              "appointments": daily.get((date_from + timedelta(days=i)).isoformat(), 0)}
             for i in range(days)]

    def pct_change(now, before):
        return round((now - before) / before * 100, 1) if before else (100.0 if now else 0.0)

    appointment_change = pct_change(current["appointments"], previous["appointments"])
    insights = []
    if current["appointments"] >= 5 and current["cancellation_rate"] >= 0.20:
        insights.append({"code": "high_cancellation", "severity": "warning", "value": current["cancellation_rate"]})
    if current["appointments"] >= 5 and current["no_show"] / current["appointments"] >= 0.10:
        insights.append({"code": "high_no_show", "severity": "warning",
                         "value": round(current["no_show"] / current["appointments"], 4)})
    if previous["appointments"] >= 5 and appointment_change <= -20:
        insights.append({"code": "appointment_drop", "severity": "info", "value": appointment_change})
    if current["appointments"] >= 5 and current["completed"] / current["appointments"] >= 0.75:
        insights.append({"code": "strong_completion", "severity": "success",
                         "value": round(current["completed"] / current["appointments"], 4)})
    return ExecutiveAnalytics(
        period_start=date_from, period_end=date_to, current=current, previous=previous,
        appointment_change_pct=appointment_change, trend=trend, insights=insights,
    )
