from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.phi_audit import log_phi, log_phi_batch
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, MedicalRecord, Patient, RefreshToken, User
from app.schemas import AppointmentOut, PatientCreate, PatientOut, PatientUpdate
from app.services.saas_billing_service import assert_plan_limit

router = APIRouter()


def _to_out(p: Patient) -> PatientOut:
    return PatientOut(
        id=p.id, user_id=p.user_id, dni=p.dni, birth_date=p.birth_date,
        blood_type=p.blood_type, allergies=p.allergies, notes=p.notes,
        full_name=p.user.full_name, email=p.user.email, phone=p.user.phone,
    )


def _guard_patient(p: Patient, user: User, db: Session) -> None:
    """Raise 403 if patient doesn't belong to user's clinic chain or to the patient themselves."""
    if (p.deleted_at is not None or not p.user
            or p.user.deleted_at is not None
            or p.user.tenant_id != p.tenant_id):
        raise HTTPException(404, "Patient not found")
    if user.role == Role.SUPERADMIN:
        block_superadmin_phi(user)
    if user.role == Role.PATIENT:
        if p.user_id != user.id or p.tenant_id != user.tenant_id:
            raise HTTPException(403, "Forbidden")
    else:
        # Staff must be in same clinic chain.
        assert_own_tenant(user, p.tenant_id, db)
        if user.role == Role.DOCTOR:
            doctor = db.query(Doctor).filter(
                Doctor.user_id == user.id, Doctor.tenant_id == user.tenant_id
            ).first()
            if not doctor:
                raise HTTPException(404, "Patient not found")
            has_record = db.query(MedicalRecord.id).filter(
                MedicalRecord.patient_id == p.id, MedicalRecord.doctor_id == doctor.id
            ).first()
            has_appointment = db.query(Appointment.id).filter(
                Appointment.patient_id == p.id,
                Appointment.doctor_id == doctor.id,
                Appointment.tenant_id == p.tenant_id,
                Appointment.deleted_at.is_(None),
            ).first()
            if not has_record and not has_appointment:
                raise HTTPException(404, "Patient not found")


@router.get("/", response_model=list[PatientOut],
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST))])
def list_patients(
    request: Request,
    db: Session = Depends(get_db),
    me: User = Depends(get_current_active_user),
    q: str | None = Query(None),
):
    block_superadmin_phi(me)
    query = (
        db.query(Patient)
        .options(joinedload(Patient.user))
        .filter(Patient.deleted_at.is_(None))
    )
    # Always apply the scope, including empty scope for unassigned staff.
    query = query.filter(
        Patient.tenant_id.in_(tenant_scope_ids(me, db)),
        Patient.user.has(User.deleted_at.is_(None) & (User.tenant_id == Patient.tenant_id)),
    )
    if me.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(
            Doctor.user_id == me.id, Doctor.tenant_id == me.tenant_id
        ).first()
        if not doctor:
            raise HTTPException(403, "Doctor profile required")
        record_patients = db.query(MedicalRecord.patient_id).filter(
            MedicalRecord.doctor_id == doctor.id
        )
        appointment_patients = db.query(Appointment.patient_id).filter(
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id == doctor.tenant_id,
            Appointment.deleted_at.is_(None),
        )
        query = query.filter(
            or_(Patient.id.in_(record_patients), Patient.id.in_(appointment_patients))
        )
    if q:
        query = query.join(User).filter(User.full_name.ilike(f"%{q}%"))
    patients = query.all()
    log_phi_batch(
        db, user_id=me.id, action="read", resource="patient",
        accesses=[
            {"patient_id": patient.id, "tenant_id": patient.tenant_id, "resource_id": patient.id}
            for patient in patients
        ],
        request=request,
    )
    return [_to_out(p) for p in patients]


@router.get("/me", response_model=PatientOut)
def get_me_patient(request: Request, db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.query(Patient).options(joinedload(Patient.user)).filter(
        Patient.user_id == me.id,
        Patient.tenant_id == me.tenant_id,
        Patient.deleted_at.is_(None),
    ).first()
    if not p:
        raise HTTPException(404, "Not a patient")
    log_phi(db, user_id=me.id, patient_id=p.id, action="read",
            resource="patient", resource_id=p.id, tenant_id=p.tenant_id, request=request)
    return _to_out(p)


@router.get("/{patient_id}", response_model=PatientOut,
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def get_patient(patient_id: int, request: Request, db: Session = Depends(get_db),
                me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Not found")
    _guard_patient(p, me, db)
    log_phi(db, user_id=me.id, patient_id=p.id, action="read",
            resource="patient", resource_id=p.id, tenant_id=p.tenant_id, request=request)
    return _to_out(p)


@router.post("/", response_model=PatientOut, status_code=201,
             dependencies=[Depends(require_permission("patients", "write",
                            Role.ADMIN, Role.RECEPTIONIST))])
def create_patient(payload: PatientCreate, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    if me.tenant_id is None:
        raise HTTPException(403, "Clinic membership required")
    assert_plan_limit(db, me.tenant_id, "patients")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(409, "Email in use")
    user = User(
        email=payload.email, full_name=payload.full_name, phone=payload.phone,
        hashed_password=hash_password(payload.password), role=Role.PATIENT,
        tenant_id=me.tenant_id,  # inherit tenant from staff who creates
    )
    db.add(user); db.flush()
    p = Patient(
        user_id=user.id, tenant_id=me.tenant_id,
        dni=payload.dni, birth_date=payload.birth_date,
        blood_type=payload.blood_type, allergies=payload.allergies, notes=payload.notes,
    )
    db.add(p)
    db.flush()
    log_phi(db, user_id=me.id, patient_id=p.id, action="create",
            resource="patient", resource_id=p.id, tenant_id=p.tenant_id, request=request)
    db.refresh(p)
    return _to_out(p)


@router.patch("/{patient_id}", response_model=PatientOut,
            dependencies=[Depends(require_permission("patients", "write",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def update_patient(patient_id: int, payload: PatientUpdate, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Not found")
    _guard_patient(p, me, db)
    data = payload.model_dump(exclude_unset=True)
    if me.role == Role.PATIENT and set(data) - {"full_name", "phone"}:
        raise HTTPException(403, "Patients may only update their contact details")
    for k in ("full_name", "phone"):
        if k in data:
            setattr(p.user, k, data.pop(k))
    for k, v in data.items():
        setattr(p, k, v)
    log_phi(db, user_id=me.id, patient_id=p.id, action="update",
            resource="patient", resource_id=p.id, tenant_id=p.tenant_id, request=request)
    db.refresh(p)
    return _to_out(p)


@router.get("/{patient_id}/history", response_model=list[AppointmentOut],
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def patient_history(patient_id: int, request: Request, db: Session = Depends(get_db),
                    me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Not found")
    _guard_patient(p, me, db)
    history_query = db.query(Appointment).filter(
        Appointment.patient_id == patient_id,
        Appointment.tenant_id.in_(tenant_scope_ids(me, db)),
        Appointment.deleted_at.is_(None),
    )
    if me.role == Role.DOCTOR:
        doctor = db.query(Doctor).filter(
            Doctor.user_id == me.id,
            Doctor.tenant_id == me.tenant_id,
        ).first()
        if not doctor:
            return []
        history_query = history_query.filter(
            Appointment.doctor_id == doctor.id,
            Appointment.tenant_id == doctor.tenant_id,
        )
    items = history_query.order_by(Appointment.starts_at.desc()).all()
    out = []
    log_phi(
        db, user_id=me.id, patient_id=p.id, action="read",
        resource="patient_history", resource_id=p.id, tenant_id=p.tenant_id, request=request,
    )
    log_phi_batch(
        db, user_id=me.id, action="read", resource="appointment",
        accesses=[
            {"patient_id": item.patient_id, "tenant_id": item.tenant_id, "resource_id": item.id}
            for item in items
        ],
        request=request,
    )
    for a in items:
        out.append(AppointmentOut(
            id=a.id, doctor_id=a.doctor_id, patient_id=a.patient_id,
            starts_at=a.starts_at, ends_at=a.ends_at, status=a.status,
            reason=a.reason, notes=a.notes,
            doctor_name=a.doctor.user.full_name if a.doctor and a.doctor.user else None,
            patient_name=p.user.full_name,
        ))
    return out


@router.delete("/{patient_id}", status_code=204,
               dependencies=[Depends(require_permission("patients", "delete", Role.ADMIN))])
def delete_patient(patient_id: int, request: Request, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Not found")
    assert_own_tenant(me, p.tenant_id, db)
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    p.deleted_at = now
    if p.user:
        p.user.deleted_at = now
        p.user.is_active = False
        p.user.token_version = (p.user.token_version or 0) + 1
        db.query(RefreshToken).filter(
            RefreshToken.user_id == p.user.id, RefreshToken.revoked.is_(False)
        ).update({"revoked": True}, synchronize_session=False)
    log_phi(db, user_id=me.id, patient_id=p.id, action="delete",
            resource="patient", resource_id=p.id, tenant_id=p.tenant_id, request=request)
