from datetime import datetime, time, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import and_, text
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.config.settings import settings
from app.core.audit import log_activity
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.permissions import Role
from app.core.tenant_guard import assert_own_tenant, assert_location_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import (
    Absence,
    Appointment,
    ClinicService,
    AppointmentSeries,
    AppointmentStatus,
    AppointmentType,
    Doctor,
    MedicalRecord,
    Patient,
    User,
)
from app.schemas import (
    AppointmentCreate,
    AppointmentOut,
    AppointmentSeriesCreate,
    AppointmentSlot,
    AppointmentUpdate,
)
from app.models.clinical import ClinicalEncounter
from app.services.saas_billing_service import assert_plan_feature, assert_plan_limit, record_usage
from app.services.notification_service import (
    send_appointment_cancellation,
    send_appointment_confirmation,
)

router = APIRouter()

# ---- Duration matrix per appointment type (minutes) ----
TYPE_DURATION: dict[str, int] = {
    AppointmentType.CONSULTATION: 30,
    AppointmentType.FOLLOW_UP: 20,
    AppointmentType.TELEMEDICINE: 30,
    AppointmentType.PROCEDURE: 60,
    AppointmentType.SURGERY: 120,
    AppointmentType.EMERGENCY: 45,
    AppointmentType.LAB: 15,
    AppointmentType.OTHER: 30,
}


def _serialize(a: Appointment) -> AppointmentOut:
    return AppointmentOut(
        id=a.id, doctor_id=a.doctor_id, patient_id=a.patient_id,
        location_id=a.location_id,
        starts_at=a.starts_at, ends_at=a.ends_at, status=a.status,
        reason=a.reason, notes=a.notes,
        appointment_type=getattr(a, "appointment_type", AppointmentType.CONSULTATION),
        duration_minutes=getattr(a, "duration_minutes", 30),
        is_telemedicine=a.is_telemedicine, telemedicine_url=a.telemedicine_url,
        clinic_service_id=a.clinic_service_id,
        clinic_service_name_snapshot=a.clinic_service_name_snapshot,
        clinic_service_duration_snapshot=a.clinic_service_duration_snapshot,
        clinic_service_price_snapshot=a.clinic_service_price_snapshot,
        clinic_service_currency_snapshot=a.clinic_service_currency_snapshot,
        doctor_name=a.doctor.user.full_name if a.doctor and a.doctor.user else None,
        patient_name=a.patient.user.full_name if a.patient and a.patient.user else None,
    )


def _patient_for_user(user: User, db: Session, override_id: int | None) -> Patient:
    if user.role == "patient":
        p = db.query(Patient).filter(
            Patient.user_id == user.id,
            Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not p:
            raise HTTPException(404, "Patient profile missing")
        return p
    if not override_id:
        raise HTTPException(400, "patient_id required")
    p = db.query(Patient).filter(
        Patient.id == override_id, Patient.deleted_at.is_(None)
    ).first()
    if not p:
        raise HTTPException(404, "Patient not found")
    # Staff may access only their clinic or an active clinic in their network.
    assert_own_tenant(user, p.tenant_id, db)
    return p


def _doctor_absent(db: Session, doctor_id: int, day) -> bool:
    return db.query(Absence.id).filter(
        Absence.doctor_id == doctor_id,
        Absence.start_date <= day,
        Absence.end_date >= day,
    ).first() is not None


def _schedule_covers(doctor: Doctor, starts_at: datetime, ends_at: datetime,
                     location_id: int | None = None) -> bool:
    starts = starts_at.astimezone(timezone.utc) if starts_at.tzinfo else starts_at.replace(tzinfo=timezone.utc)
    ends = ends_at.astimezone(timezone.utc) if ends_at.tzinfo else ends_at.replace(tzinfo=timezone.utc)
    if starts.date() != ends.date():
        return False
    start_time = starts.time().replace(tzinfo=None)
    end_time = ends.time().replace(tzinfo=None)
    return any(
        schedule.weekday == starts.weekday()
        and (schedule.location_id is None or schedule.location_id == location_id)
        and schedule.start_time <= start_time
        and schedule.end_time >= end_time
        for schedule in doctor.schedules
    )


def _validate_booking_window(db: Session, doctor: Doctor, starts_at: datetime,
                             ends_at: datetime, location_id: int | None = None) -> None:
    day = starts_at.astimezone(timezone.utc).date() if starts_at.tzinfo else starts_at.date()
    if _doctor_absent(db, doctor.id, day):
        raise HTTPException(409, "Doctor is unavailable on the requested date")
    if not _schedule_covers(doctor, starts_at, ends_at, location_id):
        raise HTTPException(409, "Requested time is outside the doctor's schedule")


def _resolve_duration(doctor: Doctor, weekday: int, appt_type: str) -> int:
    """
    Resolve appointment duration in minutes.
    Priority: type-specific schedule > doctor day schedule > TYPE_DURATION fallback.
    """
    # Try to find schedule with matching appointment_type
    typed = next(
        (s for s in doctor.schedules
         if s.weekday == weekday and getattr(s, "appointment_type", None) == appt_type),
        None,
    )
    if typed:
        return typed.slot_minutes
    # Fallback to generic day schedule
    generic = next((s for s in doctor.schedules if s.weekday == weekday), None)
    if generic:
        return generic.slot_minutes
    # Final fallback: use type default
    return TYPE_DURATION.get(appt_type, 30)


def _lock_doctor_for_booking(db: Session, doctor_id: int, *, load_details: bool = False) -> Doctor | None:
    """Acquire a transaction-scoped per-doctor lock shared by all booking writers.

    PostgreSQL advisory locks avoid conflicts between the booking lock and the
    foreign-key KEY SHARE locks taken when an appointment row is inserted.
    """
    if db.get_bind().dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('clinix:appointment-booking'), :doctor_id)"),
            {"doctor_id": int(doctor_id)},
        )
    query = db.query(Doctor).filter(Doctor.id == doctor_id)
    if load_details:
        query = query.options(joinedload(Doctor.user), joinedload(Doctor.schedules))
    return query.first()


def _has_overlap(db: Session, doctor_id: int, starts_at: datetime, ends_at: datetime,
                 exclude_id: int | None = None) -> bool:
    q = db.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.status != AppointmentStatus.CANCELLED.value,
        Appointment.deleted_at.is_(None),
        and_(Appointment.starts_at < ends_at, Appointment.ends_at > starts_at),
    )
    if exclude_id:
        q = q.filter(Appointment.id != exclude_id)
    return db.query(q.exists()).scalar()


def _make_telemedicine_url(tenant_slug: str | None = None) -> str:
    """Generate a Jitsi-compatible private room URL."""
    room_id = uuid4().hex[:16]
    slug_prefix = (tenant_slug or "clinix").replace("-", "").replace("_", "")[:12]
    room = f"{slug_prefix}-{room_id}"
    base = getattr(settings, "TELEMEDICINE_BASE_URL", "https://meet.jit.si")
    return f"{base}/{room}"


@router.get("/slots", response_model=list[AppointmentSlot],
           dependencies=[Depends(require_permission("appointments", "read",
                           Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def slots(
    doctor_id: int, day: str,
    appointment_type: str = Query(AppointmentType.CONSULTATION),
    clinic_service_id: int | None = Query(None, ge=1),
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
):
    doctor = db.get(Doctor, doctor_id, options=[joinedload(Doctor.schedules)])
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    block_superadmin_phi(me)
    assert_own_tenant(me, doctor.tenant_id, db)

    target_date = datetime.fromisoformat(day).date()
    weekday = target_date.weekday()

    if db.query(Absence).filter(
        Absence.doctor_id == doctor_id,
        Absence.start_date <= target_date, Absence.end_date >= target_date,
    ).first():
        return []

    schedule = next((s for s in doctor.schedules if s.weekday == weekday), None)
    if not schedule:
        return []

    # A selected catalog service determines slot duration. Validate tenant ownership
    # before exposing availability for that service.
    selected_service = None
    if clinic_service_id is not None:
        selected_service = db.query(ClinicService).filter(
            ClinicService.id == clinic_service_id,
            ClinicService.tenant_id == doctor.tenant_id,
            ClinicService.is_active.is_(True),
        ).first()
        if not selected_service:
            raise HTTPException(404, "Active clinic service not found")
    duration_min = selected_service.duration_minutes if selected_service else _resolve_duration(doctor, weekday, appointment_type)

    out: list[AppointmentSlot] = []
    cur = datetime.combine(target_date, schedule.start_time, tzinfo=timezone.utc)
    end_time = datetime.combine(target_date, schedule.end_time, tzinfo=timezone.utc)
    delta = timedelta(minutes=duration_min)

    # Break time between appointments
    break_min = getattr(schedule, "break_minutes", 0)
    break_delta = timedelta(minutes=break_min)

    booked = db.query(Appointment).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.starts_at >= cur,
        Appointment.starts_at < end_time,
        Appointment.status != AppointmentStatus.CANCELLED.value,
        Appointment.deleted_at.is_(None),
    ).all()
    # Build a set of (start, end) intervals that are booked
    booked_intervals = [
        (b.starts_at.replace(tzinfo=timezone.utc), b.ends_at.replace(tzinfo=timezone.utc))
        for b in booked
    ]

    while cur + delta <= end_time:
        slot_end = cur + delta
        # A slot is available if it doesn't overlap any booked interval
        available = not any(
            s < slot_end and e > cur for s, e in booked_intervals
        )
        out.append(AppointmentSlot(
            starts_at=cur, ends_at=slot_end,
            available=available,
        ))
        cur += delta + break_delta
    return out


@router.post("", response_model=AppointmentOut, status_code=201,
            dependencies=[Depends(require_permission("appointments", "write",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def create_appointment(payload: AppointmentCreate, request: Request,
                       background: BackgroundTasks,
                       user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    # Serialize all bookings for this doctor on PostgreSQL. The lock is held
    # through the overlap check and INSERT/COMMIT, closing the check-then-insert race.
    doctor = _lock_doctor_for_booking(db, payload.doctor_id, load_details=True)
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    assert_own_tenant(user, doctor.tenant_id, db)
    assert_plan_limit(db, doctor.tenant_id, "appointments_month")

    patient = _patient_for_user(user, db, payload.patient_id)
    if patient.tenant_id != doctor.tenant_id:
        raise HTTPException(403, "Patient and doctor must belong to the same clinic")
    assert_location_tenant(db, payload.location_id, doctor.tenant_id)
    starts = (
        payload.starts_at.astimezone(timezone.utc)
        if payload.starts_at.tzinfo
        else payload.starts_at.replace(tzinfo=timezone.utc)
    )
    if user.role == "patient" and starts <= datetime.now(timezone.utc):
        raise HTTPException(400, "Patients cannot book appointments in the past")

    appt_type = getattr(payload, "appointment_type", AppointmentType.CONSULTATION)
    is_tele = payload.is_telemedicine or appt_type == AppointmentType.TELEMEDICINE
    if is_tele:
        assert_plan_feature(db, doctor.tenant_id, "telemedicine")

    try:
        appt_type = AppointmentType(appt_type)
    except ValueError as exc:
        raise HTTPException(400, "Invalid appointment type") from exc
    is_tele = payload.is_telemedicine or appt_type == AppointmentType.TELEMEDICINE
    if is_tele and not doctor.accepts_telemedicine:
        raise HTTPException(409, "Doctor does not accept telemedicine appointments")
    selected_service = None
    if payload.clinic_service_id is not None:
        selected_service = db.query(ClinicService).filter(
            ClinicService.id == payload.clinic_service_id,
            ClinicService.tenant_id == doctor.tenant_id,
            ClinicService.is_active.is_(True),
        ).first()
        if not selected_service:
            raise HTTPException(404, "Active clinic service not found")
    duration_min = selected_service.duration_minutes if selected_service else _resolve_duration(doctor, starts.weekday(), appt_type)
    ends = starts + timedelta(minutes=duration_min)
    _validate_booking_window(db, doctor, starts, ends, payload.location_id)

    if _has_overlap(db, doctor.id, starts, ends):
        raise HTTPException(409, "Slot already taken")

    tele_url = None
    if is_tele:
        # Resolve tenant slug for the room name
        from app.models import Tenant
        tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
        tele_url = _make_telemedicine_url(tenant.slug if tenant else None)

    appt = Appointment(
        doctor_id=doctor.id, patient_id=patient.id,
        location_id=payload.location_id,
        clinic_service_id=selected_service.id if selected_service else None,
        clinic_service_name_snapshot=selected_service.name if selected_service else None,
        clinic_service_duration_snapshot=selected_service.duration_minutes if selected_service else None,
        clinic_service_price_snapshot=selected_service.price if selected_service else None,
        clinic_service_currency_snapshot=selected_service.currency if selected_service else None,
        starts_at=starts, ends_at=ends,
        status=AppointmentStatus.PENDING.value,
        appointment_type=appt_type,
        duration_minutes=duration_min,
        reason=payload.reason,
        is_telemedicine=is_tele,
        telemedicine_url=tele_url,
        tenant_id=doctor.tenant_id,
    )
    db.add(appt)
    db.flush()
    record_usage(db, doctor.tenant_id, "appointments_month", 1)
    log_phi(
        db, user_id=user.id, patient_id=patient.id,
        action="create", resource="appointment", resource_id=appt.id,
        tenant_id=appt.tenant_id, request=request,
    )
    db.refresh(appt)
    a = db.get(Appointment, appt.id, options=[
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    ])

    log_activity(db, user_id=user.id, action="appointment.create",
                 entity="appointment", entity_id=a.id, request=request)
    return _serialize(a)


@router.post("/series", response_model=list[AppointmentOut], status_code=201,
             dependencies=[Depends(require_permission("appointments", "write",
                             Role.DOCTOR, Role.ADMIN, Role.RECEPTIONIST))])
def create_series(payload: AppointmentSeriesCreate, request: Request,
                  user: User = Depends(get_current_active_user),
                  db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    doctor = _lock_doctor_for_booking(db, payload.doctor_id, load_details=True)
    if not doctor:
        raise HTTPException(404, "Doctor not found")
    assert_own_tenant(user, doctor.tenant_id, db)
    assert_plan_limit(db, doctor.tenant_id, "appointments_month", payload.occurrences)
    patient = _patient_for_user(user, db, payload.patient_id)
    if patient.tenant_id != doctor.tenant_id:
        raise HTTPException(403, "Patient and doctor must belong to the same clinic")

    starts = (
        payload.starts_at.astimezone(timezone.utc)
        if payload.starts_at.tzinfo
        else payload.starts_at.replace(tzinfo=timezone.utc)
    )
    try:
        appt_type = AppointmentType(payload.appointment_type)
    except ValueError as exc:
        raise HTTPException(400, "Invalid appointment type") from exc
    is_telemedicine = payload.is_telemedicine or appt_type == AppointmentType.TELEMEDICINE
    if is_telemedicine:
        assert_plan_feature(db, doctor.tenant_id, "telemedicine")
    if is_telemedicine and not doctor.accepts_telemedicine:
        raise HTTPException(409, "Doctor does not accept telemedicine appointments")

    interval_days = {"weekly": 7, "biweekly": 14, "monthly": 30}[payload.recurrence]
    occurrences: list[tuple[datetime, datetime, int]] = []
    for index in range(payload.occurrences):
        occurrence_start = starts + timedelta(days=interval_days * index)
        minutes = _resolve_duration(doctor, occurrence_start.weekday(), appt_type)
        occurrence_end = occurrence_start + timedelta(minutes=minutes)
        _validate_booking_window(db, doctor, occurrence_start, occurrence_end)
        if _has_overlap(db, doctor.id, occurrence_start, occurrence_end):
            raise HTTPException(
                409,
                f"Recurring appointment conflicts with an existing booking on {occurrence_start.date().isoformat()}",
            )
        occurrences.append((occurrence_start, occurrence_end, minutes))

    series = AppointmentSeries(
        doctor_id=doctor.id,
        patient_id=patient.id,
        weekday=starts.weekday(),
        start_time=starts.strftime("%H:%M"),
        occurrences=payload.occurrences,
        starting_on=starts.date(),
        reason=payload.reason,
    )
    db.add(series)
    db.flush()

    created: list[Appointment] = []
    for occurrence_start, occurrence_end, minutes in occurrences:
        tele_url = None
        if is_telemedicine:
            from app.models import Tenant
            tenant = db.get(Tenant, user.tenant_id) if user.tenant_id else None
            tele_url = _make_telemedicine_url(tenant.slug if tenant else None)
        appointment = Appointment(
            doctor_id=doctor.id,
            patient_id=patient.id,
            series_id=series.id,
            starts_at=occurrence_start,
            ends_at=occurrence_end,
            reason=payload.reason,
            status=AppointmentStatus.PENDING.value,
            appointment_type=appt_type.value,
            duration_minutes=minutes,
            is_telemedicine=is_telemedicine,
            telemedicine_url=tele_url,
            tenant_id=doctor.tenant_id,
        )
        db.add(appointment)
        created.append(appointment)

    db.flush()
    record_usage(db, doctor.tenant_id, "appointments_month", len(created))
    log_phi_batch(
        db,
        user_id=user.id,
        action="create",
        resource="appointment",
        request=request,
        accesses=[
            {"patient_id": patient.id, "tenant_id": doctor.tenant_id, "resource_id": item.id}
            for item in created
        ],
    )
    log_activity(
        db, user_id=user.id, action="appointment.series_create",
        entity="series", entity_id=series.id, request=request,
        metadata={"created": len(created), "recurrence": payload.recurrence},
    )
    rows = db.query(Appointment).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    ).filter(Appointment.series_id == series.id).order_by(Appointment.starts_at).all()
    return [_serialize(item) for item in rows]


@router.get("", response_model=list[AppointmentOut],
           dependencies=[Depends(require_permission("appointments", "read",
                           Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def list_appointments(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
    status: str | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    block_superadmin_phi(user)
    q = db.query(Appointment).filter(
        Appointment.deleted_at.is_(None),
        Appointment.tenant_id.in_(tenant_scope_ids(user, db)),
        Appointment.patient.has(Patient.deleted_at.is_(None)),
        Appointment.doctor.has(Doctor.tenant_id == Appointment.tenant_id),
    ).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    )
    if user.role == "patient":
        p = db.query(Patient).filter(
            Patient.user_id == user.id, Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not p:
            return []
        q = q.filter(Appointment.patient_id == p.id)
    elif user.role == "doctor":
        d = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        if not d:
            return []
        q = q.filter(Appointment.doctor_id == d.id)
    if status:
        q = q.filter(Appointment.status == status)
    if from_date:
        q = q.filter(Appointment.starts_at >= datetime.fromisoformat(from_date))
    if to_date:
        q = q.filter(Appointment.starts_at <= datetime.fromisoformat(to_date))

    rows = q.order_by(Appointment.starts_at.desc())\
        .offset((page - 1) * page_size).limit(page_size).all()
    log_phi_batch(
        db,
        user_id=user.id,
        action="read",
        resource="appointment",
        accesses=[
            {"patient_id": item.patient_id, "tenant_id": item.tenant_id, "resource_id": item.id}
            for item in rows
        ],
        request=request,
    )
    return [_serialize(a) for a in rows]


@router.get("/{appt_id}", response_model=AppointmentOut,
           dependencies=[Depends(require_permission("appointments", "read",
                           Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def get_appointment(
    appt_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_active_user),
):
    block_superadmin_phi(user)
    query = db.query(Appointment).filter(
        Appointment.id == appt_id,
        Appointment.deleted_at.is_(None),
        Appointment.tenant_id.in_(tenant_scope_ids(user, db)),
        Appointment.patient.has(Patient.deleted_at.is_(None)),
        Appointment.doctor.has(Doctor.tenant_id == Appointment.tenant_id),
    ).options(
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    )
    if user.role == "patient":
        patient = db.query(Patient).filter(
            Patient.user_id == user.id, Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not patient:
            raise HTTPException(404, "Appointment not found")
        query = query.filter(Appointment.patient_id == patient.id)
    elif user.role == "doctor":
        doctor = db.query(Doctor).filter(
            Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
        ).first()
        if not doctor:
            raise HTTPException(404, "Appointment not found")
        query = query.filter(Appointment.doctor_id == doctor.id)

    appointment = query.first()
    if not appointment:
        raise HTTPException(404, "Appointment not found")
    log_phi(
        db, user_id=user.id, patient_id=appointment.patient_id,
        action="read", resource="appointment", resource_id=appointment.id,
        tenant_id=appointment.tenant_id, request=request,
    )
    return _serialize(appointment)


@router.patch("/{appt_id}", response_model=AppointmentOut,
            dependencies=[Depends(require_permission("appointments", "write",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def update_appointment(appt_id: int, payload: AppointmentUpdate,
                       background: BackgroundTasks, request: Request,
                       user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    # Lock only the appointment row so concurrent status changes cannot
    # validate against a stale state. Relationships are loaded lazily below.
    a = db.query(Appointment).filter(
        Appointment.id == appt_id,
    ).with_for_update().populate_existing().first()
    if not a or a.deleted_at is not None:
        raise HTTPException(404, "Not found")
    assert_own_tenant(user, a.tenant_id, db)
    if (not a.patient or a.patient.deleted_at is not None
            or a.patient.tenant_id != a.tenant_id
            or not a.doctor or a.doctor.tenant_id != a.tenant_id):
        raise HTTPException(404, "Appointment not found")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise HTTPException(400, "No appointment changes supplied")

    if user.role == "patient":
        patient = db.query(Patient).filter(
            Patient.user_id == user.id, Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not patient or patient.id != a.patient_id:
            raise HTTPException(403, "Forbidden")
        if set(data) != {"status"} or data.get("status") != AppointmentStatus.CANCELLED.value:
            raise HTTPException(403, "Patients may only cancel their own appointments")

    if user.role == "doctor":
        if not a.doctor or a.doctor.user_id != user.id:
            raise HTTPException(403, "Doctors may only modify their own appointments")

    if "status" in data and data["status"] is None:
        raise HTTPException(400, "Appointment status cannot be null")
    if "status" in data and data["status"] is not None:
        try:
            new_status = AppointmentStatus(data["status"])
        except ValueError as exc:
            raise HTTPException(400, "Invalid appointment status") from exc

        current_status = AppointmentStatus(a.status)
        allowed_transitions = {
            AppointmentStatus.PENDING: {
                AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.CONFIRMED: {
                AppointmentStatus.CHECKED_IN, AppointmentStatus.NO_SHOW,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.CHECKED_IN: {
                AppointmentStatus.COMPLETED, AppointmentStatus.NO_SHOW,
                AppointmentStatus.CANCELLED,
            },
            AppointmentStatus.CANCELLED: set(),
            AppointmentStatus.COMPLETED: set(),
            AppointmentStatus.NO_SHOW: set(),
        }
        if new_status != current_status and new_status not in allowed_transitions[current_status]:
            raise HTTPException(409, "Invalid appointment status transition")
        if user.role == "receptionist" and new_status not in {
            AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED,
        }:
            raise HTTPException(403, "Receptionists cannot complete or close appointments")
        if new_status == AppointmentStatus.COMPLETED:
            if current_status != AppointmentStatus.CHECKED_IN:
                raise HTTPException(409, "Check in the appointment before completing the clinical encounter")
            record_exists = db.query(MedicalRecord.id).filter(
                MedicalRecord.appointment_id == a.id,
                MedicalRecord.patient_id == a.patient_id,
                MedicalRecord.doctor_id == a.doctor_id,
            ).first()
            encounter_closed = db.query(ClinicalEncounter.id).filter(
                ClinicalEncounter.appointment_id == a.id,
                ClinicalEncounter.patient_id == a.patient_id,
                ClinicalEncounter.doctor_id == a.doctor_id,
                ClinicalEncounter.tenant_id == a.tenant_id,
                ClinicalEncounter.status == "completed",
                ClinicalEncounter.closed_at.is_not(None),
            ).first()
            if not record_exists and not encounter_closed:
                raise HTTPException(409, "Complete the clinical record before completing the appointment")
        data["status"] = new_status.value

    if any(key in data and data[key] is None for key in ("starts_at", "appointment_type", "is_telemedicine")):
        raise HTTPException(400, "Appointment time, type and telemedicine flag cannot be null")
    if "starts_at" in data or "appointment_type" in data or "is_telemedicine" in data:
        locked_doctor = _lock_doctor_for_booking(db, a.doctor_id, load_details=True)
        if locked_doctor is None:
            raise HTTPException(409, "Appointment doctor is unavailable")
        starts = data.get("starts_at", a.starts_at)
        starts = (
            starts.astimezone(timezone.utc)
            if starts.tzinfo
            else starts.replace(tzinfo=timezone.utc)
        )
        appt_type = data.get("appointment_type", a.appointment_type)
        try:
            appt_type = AppointmentType(appt_type)
        except ValueError as exc:
            raise HTTPException(400, "Invalid appointment type") from exc
        minutes = _resolve_duration(locked_doctor, starts.weekday(), appt_type)
        ends = starts + timedelta(minutes=minutes)
        _validate_booking_window(db, locked_doctor, starts, ends, a.location_id)
        if _has_overlap(db, a.doctor_id, starts, ends, exclude_id=a.id):
            raise HTTPException(409, "Slot already taken")
        if appt_type == AppointmentType.TELEMEDICINE:
            is_telemedicine = True
        elif "is_telemedicine" in data:
            is_telemedicine = bool(data["is_telemedicine"])
        elif "appointment_type" in data:
            is_telemedicine = False
        else:
            is_telemedicine = a.is_telemedicine
        if is_telemedicine and not locked_doctor.accepts_telemedicine:
            raise HTTPException(409, "Doctor does not accept telemedicine appointments")
        a.starts_at, a.ends_at = starts, ends
        a.appointment_type = appt_type.value
        a.duration_minutes = minutes
        a.is_telemedicine = is_telemedicine
        if is_telemedicine and not a.telemedicine_url:
            from app.models import Tenant
            tenant = db.get(Tenant, a.tenant_id) if a.tenant_id else None
            a.telemedicine_url = _make_telemedicine_url(tenant.slug if tenant else None)
        elif not is_telemedicine:
            a.telemedicine_url = None

    previous_status = a.status
    for key in ("reason", "notes"):
        if key in data:
            setattr(a, key, data[key])
    if "status" in data and data["status"] is not None:
        a.status = data["status"]

    log_phi(
        db, user_id=user.id, patient_id=a.patient_id,
        action="update", resource="appointment", resource_id=a.id,
        tenant_id=a.tenant_id, request=request,
    )
    db.refresh(a)

    if (
        data.get("status") == AppointmentStatus.CONFIRMED.value
        and previous_status != AppointmentStatus.CONFIRMED.value
    ):
        background.add_task(
            send_appointment_confirmation,
            a.patient.user.email, a.patient.user.full_name,
            a.doctor.user.full_name, a.starts_at.strftime("%d/%m/%Y %H:%M"),
            a.telemedicine_url, a.patient.user_id,
        )
    if (
        data.get("status") == AppointmentStatus.CANCELLED.value
        and previous_status != AppointmentStatus.CANCELLED.value
    ):
        background.add_task(
            send_appointment_cancellation,
            a.patient.user.email, a.patient.user.full_name,
            a.starts_at.strftime("%d/%m/%Y %H:%M"), a.patient.user_id,
        )
    log_activity(db, user_id=user.id, action="appointment.update",
                 entity="appointment", entity_id=a.id, request=request,
                 metadata={"changed_fields": sorted(data.keys())})
    return _serialize(a)


@router.post("/{appt_id}/check-in", response_model=AppointmentOut,
             dependencies=[Depends(require_permission("appointments", "write",
                             Role.ADMIN, Role.RECEPTIONIST, Role.DOCTOR))])
def check_in(appt_id: int, request: Request,
             user: User = Depends(get_current_active_user),
             db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    # Lock only the appointment row so concurrent status changes cannot
    # validate against a stale state. Relationships are loaded lazily below.
    a = db.query(Appointment).filter(
        Appointment.id == appt_id,
    ).with_for_update().populate_existing().first()
    if not a or a.deleted_at is not None:
        raise HTTPException(404, "Not found")
    assert_own_tenant(user, a.tenant_id, db)
    if (not a.patient or a.patient.deleted_at is not None
            or a.patient.tenant_id != a.tenant_id
            or not a.doctor or a.doctor.tenant_id != a.tenant_id):
        raise HTTPException(404, "Appointment not found")
    if user.role == "doctor" and (not a.doctor or a.doctor.user_id != user.id):
        raise HTTPException(403, "Doctors may only check in their own appointments")
    if a.status == AppointmentStatus.CHECKED_IN.value:
        return _serialize(a)
    if a.status != AppointmentStatus.CONFIRMED.value:
        raise HTTPException(409, "Only confirmed appointments can be checked in")
    a.status = AppointmentStatus.CHECKED_IN.value
    log_phi(
        db, user_id=user.id, patient_id=a.patient_id,
        action="update", resource="appointment", resource_id=a.id,
        tenant_id=a.tenant_id, request=request,
    )
    db.refresh(a)
    log_activity(db, user_id=user.id, action="appointment.check_in",
                 entity="appointment", entity_id=a.id, request=request)
    return _serialize(a)


@router.delete("/{appt_id}", status_code=204,
            dependencies=[Depends(require_permission("appointments", "delete",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def delete_appointment(appt_id: int, request: Request, background: BackgroundTasks,
                       user: User = Depends(get_current_active_user),
                       db: Session = Depends(get_db)):
    block_superadmin_phi(user)
    a = db.get(Appointment, appt_id, options=[
        joinedload(Appointment.doctor).joinedload(Doctor.user),
        joinedload(Appointment.patient).joinedload(Patient.user),
    ])
    if not a or a.deleted_at is not None:
        raise HTTPException(404, "Not found")
    assert_own_tenant(user, a.tenant_id, db)
    if (not a.patient or a.patient.deleted_at is not None
            or a.patient.tenant_id != a.tenant_id
            or not a.doctor or a.doctor.tenant_id != a.tenant_id):
        raise HTTPException(404, "Appointment not found")

    if user.role == "patient":
        patient = db.query(Patient).filter(
            Patient.user_id == user.id, Patient.tenant_id == user.tenant_id,
            Patient.deleted_at.is_(None),
        ).first()
        if not patient or patient.id != a.patient_id:
            raise HTTPException(403, "Forbidden")
    if user.role == "doctor" and (not a.doctor or a.doctor.user_id != user.id):
        raise HTTPException(403, "Doctors may only cancel their own appointments")

    if a.status not in {
        AppointmentStatus.PENDING.value,
        AppointmentStatus.CONFIRMED.value,
    }:
        raise HTTPException(409, "Only pending or confirmed appointments can be cancelled")

    from datetime import datetime, timezone
    a.status = AppointmentStatus.CANCELLED.value
    # A patient cancellation remains visible in their appointment history.
    # Staff deletion is a soft hide, but never physically removes the record.
    if user.role != "patient":
        a.deleted_at = datetime.now(timezone.utc)
    log_phi(
        db, user_id=user.id, patient_id=a.patient_id,
        action="delete", resource="appointment", resource_id=a.id,
        tenant_id=a.tenant_id, request=request,
    )
    background.add_task(
        send_appointment_cancellation,
        a.patient.user.email, a.patient.user.full_name,
        a.starts_at.strftime("%d/%m/%Y %H:%M"), a.patient.user_id,
    )
    log_activity(db, user_id=user.id, action="appointment.delete",
                 entity="appointment", entity_id=appt_id, request=request)
