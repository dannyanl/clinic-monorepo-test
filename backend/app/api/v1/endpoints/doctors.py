from datetime import datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.tenant_guard import (
    assert_own_tenant,
    assert_location_tenant,
    block_superadmin_phi,
    tenant_scope_ids,
)
from app.database.database import get_db
from app.models import Absence, Appointment, AppointmentStatus, Doctor, Schedule, Specialty, User
from app.services.saas_billing_service import assert_plan_limit
from app.schemas import (
    AbsenceCreate,
    AbsenceOut,
    DoctorCreate,
    DoctorOut,
    DoctorDirectoryOut,
    DoctorUpdate,
    ScheduleCreate,
    ScheduleOut,
)

router = APIRouter()

def _validate_schedule_conflicts(
    db: Session, doctor_id: int, weekday: int, start_time, end_time,
    location_id: int | None, exclude_id: int | None = None,
) -> None:
    query = db.query(Schedule).filter(
        Schedule.doctor_id == doctor_id,
        Schedule.weekday == weekday,
        Schedule.start_time < end_time,
        Schedule.end_time > start_time,
        # A generic location schedule overlaps every location-specific schedule.
        ((Schedule.location_id.is_(None)) | (Schedule.location_id == location_id) | (location_id is None)),
    )
    if exclude_id is not None:
        query = query.filter(Schedule.id != exclude_id)
    if query.first():
        raise HTTPException(409, "Schedule overlaps another availability block")




def _assert_doctor_access(user: User, doctor: Doctor, db: Session) -> None:
    block_superadmin_phi(user)
    assert_own_tenant(user, doctor.tenant_id, db)
    if user.role == Role.DOCTOR and doctor.user_id != user.id:
        raise HTTPException(403, "Doctors may only manage their own profile")


def _to_out(d: Doctor) -> DoctorOut:
    return DoctorOut(
        id=d.id, user_id=d.user_id, license_number=d.license_number,
        bio=d.bio, consultation_fee=d.consultation_fee,
        accepts_telemedicine=d.accepts_telemedicine,
        full_name=d.user.full_name, email=d.user.email, phone=d.user.phone,
        specialty=d.specialty,
    )


def _to_directory_out(d: Doctor, *, include_private: bool = False) -> DoctorDirectoryOut:
    """Serialize the minimum directory fields; private fields are opt-in."""
    return DoctorDirectoryOut(
        id=d.id,
        user_id=d.user_id,
        full_name=d.user.full_name,
        bio=d.bio,
        consultation_fee=d.consultation_fee,
        accepts_telemedicine=d.accepts_telemedicine,
        specialty=d.specialty,
        email=d.user.email if include_private else None,
        phone=d.user.phone if include_private else None,
        license_number=d.license_number if include_private else None,
    )


@router.get("/", response_model=list[DoctorDirectoryOut])
def list_doctors(
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
    specialty_id: int | None = Query(None),
    q: str | None = Query(None, description="Búsqueda por nombre"),
):
    query = db.query(Doctor).options(joinedload(Doctor.user), joinedload(Doctor.specialty))
    # Tenant isolation — each clinic only sees their own doctors
    # Patients can see doctors of their own clinic for booking
    if me.role == Role.SUPERADMIN:
        # Superadmin sees aggregate list only (no PHI, just names/specialties for platform mgmt)
        pass
    else:
        # Empty scope must not expose a global doctor directory.
        query = query.filter(Doctor.tenant_id.in_(tenant_scope_ids(me, db)))
    if specialty_id:
        query = query.filter(Doctor.specialty_id == specialty_id)
    if q:
        query = query.join(User).filter(User.full_name.ilike(f"%{q}%"))
    # Only clinic administrators need staff contact details and license identifiers
    # to manage the directory. Patients, clinicians, receptionists and superadmins
    # receive the minimized directory representation.
    include_private = me.role == Role.ADMIN
    return [_to_directory_out(d, include_private=include_private) for d in query.all()]


@router.get("/{doctor_id}", response_model=DoctorDirectoryOut)
def get_doctor(doctor_id: int, db: Session = Depends(get_db),
               me: User = Depends(get_current_active_user)):
    d = db.get(Doctor, doctor_id,
               options=[joinedload(Doctor.user), joinedload(Doctor.specialty)])
    if not d:
        raise HTTPException(404, "Not found")
    block_superadmin_phi(me)
    assert_own_tenant(me, d.tenant_id, db)
    # Contact details and license identifiers are restricted to clinic admins
    # and the doctor viewing their own profile.
    include_private = me.role == Role.ADMIN or (
        me.role == Role.DOCTOR and d.user_id == me.id
    )
    return _to_directory_out(d, include_private=include_private)


@router.post("/", response_model=DoctorOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_permission("doctors", "write", Role.ADMIN))])
def create_doctor(payload: DoctorCreate, db: Session = Depends(get_db),
                  me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    if me.tenant_id is None:
        raise HTTPException(403, "Clinic membership required")
    assert_plan_limit(db, me.tenant_id, "staff")
    assert_plan_limit(db, me.tenant_id, "doctors")
    if not db.get(Specialty, payload.specialty_id):
        raise HTTPException(400, "Specialty not found")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(409, "Email already in use")
    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role=Role.DOCTOR,
        tenant_id=me.tenant_id,
    )
    db.add(user); db.flush()
    doc = Doctor(
        user_id=user.id, specialty_id=payload.specialty_id,
        license_number=payload.license_number, bio=payload.bio,
        consultation_fee=payload.consultation_fee,
        accepts_telemedicine=payload.accepts_telemedicine,
        tenant_id=me.tenant_id,
    )
    db.add(doc); db.commit(); db.refresh(doc)
    return _to_out(doc)


@router.patch("/{doctor_id}", response_model=DoctorOut,
              dependencies=[Depends(require_permission("doctors", "write",
                              Role.ADMIN, Role.DOCTOR))])
def update_doctor(doctor_id: int, payload: DoctorUpdate, db: Session = Depends(get_db),
                  me: User = Depends(get_current_active_user)):
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Not found")
    _assert_doctor_access(me, d, db)
    data = payload.model_dump(exclude_unset=True)
    for k in ("full_name", "phone"):
        if k in data:
            setattr(d.user, k, data.pop(k))
    if "is_active" in data and me.role == Role.ADMIN:
        d.user.is_active = data.pop("is_active")
    for k, v in data.items():
        setattr(d, k, v)
    db.commit(); db.refresh(d)
    return _to_out(d)


@router.delete("/{doctor_id}", status_code=status.HTTP_204_NO_CONTENT,
               dependencies=[Depends(require_permission("doctors", "delete", Role.ADMIN))])
def delete_doctor(doctor_id: int, db: Session = Depends(get_db),
                  me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Not found")
    assert_own_tenant(me, d.tenant_id, db)
    db.delete(d); db.commit()


# ---- Schedules ----

@router.get("/{doctor_id}/schedules", response_model=list[ScheduleOut])
def list_schedules(doctor_id: int, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Doctor not found")
    block_superadmin_phi(me)
    assert_own_tenant(me, d.tenant_id, db)
    return db.query(Schedule).filter(Schedule.doctor_id == doctor_id).all()


@router.post("/{doctor_id}/schedules", response_model=ScheduleOut, status_code=201,
             dependencies=[Depends(require_permission("doctors", "write",
                             Role.ADMIN, Role.DOCTOR))])
def add_schedule(doctor_id: int, payload: ScheduleCreate, db: Session = Depends(get_db),
                 me: User = Depends(get_current_active_user)):
    doc = db.get(Doctor, doctor_id)
    if not doc:
        raise HTTPException(404, "Doctor not found")
    _assert_doctor_access(me, doc, db)
    assert_location_tenant(db, payload.location_id, doc.tenant_id)
    _validate_schedule_conflicts(
        db, doctor_id, payload.weekday, payload.start_time, payload.end_time, payload.location_id
    )
    s = Schedule(doctor_id=doctor_id, **payload.model_dump())
    db.add(s); db.commit(); db.refresh(s)
    return s


@router.put("/{doctor_id}/schedules", response_model=list[ScheduleOut], status_code=200,
            dependencies=[Depends(require_permission("doctors", "write",
                            Role.ADMIN, Role.DOCTOR))])
def replace_schedules(doctor_id: int, payload: list[ScheduleCreate],
                      db: Session = Depends(get_db),
                      me: User = Depends(get_current_active_user)):
    """Replace all schedules for a doctor (full day-by-day overwrite)."""
    doc = db.get(Doctor, doctor_id)
    if not doc:
        raise HTTPException(404, "Doctor not found")
    _assert_doctor_access(me, doc, db)
    for index, item in enumerate(payload):
        assert_location_tenant(db, item.location_id, doc.tenant_id)
        for other in payload[index + 1:]:
            same_scope = item.location_id is None or other.location_id is None or item.location_id == other.location_id
            overlaps = item.weekday == other.weekday and item.start_time < other.end_time and item.end_time > other.start_time
            if same_scope and overlaps:
                raise HTTPException(409, "Submitted schedules contain overlapping availability blocks")
    db.query(Schedule).filter(Schedule.doctor_id == doctor_id).delete()
    new_schedules = []
    for s in payload:
        row = Schedule(doctor_id=doctor_id, **s.model_dump())
        db.add(row)
        new_schedules.append(row)
    db.commit()
    for s in new_schedules:
        db.refresh(s)
    return new_schedules


@router.delete("/{doctor_id}/schedules/{schedule_id}", status_code=204,
               dependencies=[Depends(require_permission("doctors", "delete",
                               Role.ADMIN, Role.DOCTOR))])
def delete_schedule(doctor_id: int, schedule_id: int, db: Session = Depends(get_db),
                    me: User = Depends(get_current_active_user)):
    doc = db.get(Doctor, doctor_id)
    if not doc:
        raise HTTPException(404, "Doctor not found")
    _assert_doctor_access(me, doc, db)
    s = db.query(Schedule).filter_by(id=schedule_id, doctor_id=doctor_id).first()
    if not s:
        raise HTTPException(404, "Not found")
    db.delete(s); db.commit()


# ---- Absences ----

@router.get("/{doctor_id}/absences", response_model=list[AbsenceOut])
def list_absences(doctor_id: int, db: Session = Depends(get_db),
                  me: User = Depends(get_current_active_user)):
    d = db.get(Doctor, doctor_id)
    if not d:
        raise HTTPException(404, "Doctor not found")
    block_superadmin_phi(me)
    assert_own_tenant(me, d.tenant_id, db)
    return db.query(Absence).filter(Absence.doctor_id == doctor_id).all()


@router.post("/{doctor_id}/absences", response_model=AbsenceOut, status_code=201,
             dependencies=[Depends(require_permission("doctors", "write",
                             Role.ADMIN, Role.DOCTOR))])
def add_absence(doctor_id: int, payload: AbsenceCreate, db: Session = Depends(get_db),
                me: User = Depends(get_current_active_user)):
    doc = db.get(Doctor, doctor_id)
    if not doc:
        raise HTTPException(404, "Doctor not found")
    _assert_doctor_access(me, doc, db)
    if payload.end_date < payload.start_date:
        raise HTTPException(400, "Absence end_date must be on or after start_date")
    range_start = datetime.combine(payload.start_date, time.min, tzinfo=timezone.utc)
    range_end = datetime.combine(payload.end_date + timedelta(days=1), time.min, tzinfo=timezone.utc)
    booked = db.query(Appointment.id).filter(
        Appointment.doctor_id == doctor_id,
        Appointment.starts_at < range_end,
        Appointment.ends_at > range_start,
        Appointment.status.in_([
            AppointmentStatus.PENDING.value,
            AppointmentStatus.CONFIRMED.value,
            AppointmentStatus.CHECKED_IN.value,
        ]),
        Appointment.deleted_at.is_(None),
    ).first()
    if booked:
        raise HTTPException(409, "Cannot register absence while active appointments exist in that date range")
    a = Absence(doctor_id=doctor_id, **payload.model_dump())
    db.add(a); db.commit(); db.refresh(a)
    return a
