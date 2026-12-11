from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.api.v1.dependencies.auth import get_current_active_user, require_permission
from app.core.permissions import Role
from app.core.security import hash_password
from app.core.tenant_guard import assert_own_tenant, block_superadmin_phi, tenant_scope_ids
from app.database.database import get_db
from app.models import Appointment, Doctor, Patient, User
from app.schemas import AppointmentOut, PatientCreate, PatientOut, PatientUpdate

router = APIRouter()


def _to_out(p: Patient) -> PatientOut:
    return PatientOut(
        id=p.id, user_id=p.user_id, dni=p.dni, birth_date=p.birth_date,
        blood_type=p.blood_type, allergies=p.allergies, notes=p.notes,
        full_name=p.user.full_name, email=p.user.email, phone=p.user.phone,
    )


def _guard_patient(p: Patient, user: User, db: Session) -> None:
    """Raise 403 if patient doesn't belong to user's clinic chain or to the patient themselves."""
    if user.role == Role.SUPERADMIN:
        block_superadmin_phi(user)
    if user.role == Role.PATIENT:
        if p.user_id != user.id or p.tenant_id != user.tenant_id:
            raise HTTPException(403, "Forbidden")
    else:
        # Staff must be in same clinic chain
        assert_own_tenant(user, p.tenant_id, db)


@router.get("/", response_model=list[PatientOut],
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST))])
def list_patients(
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
    query = query.filter(Patient.tenant_id.in_(tenant_scope_ids(me, db)))
    if q:
        query = query.join(User).filter(User.full_name.ilike(f"%{q}%"))
    return [_to_out(p) for p in query.all()]


@router.get("/me", response_model=PatientOut)
def get_me_patient(db: Session = Depends(get_db), me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.query(Patient).options(joinedload(Patient.user)).filter(
        Patient.user_id == me.id,
        Patient.tenant_id == me.tenant_id,
    ).first()
    if not p:
        raise HTTPException(404, "Not a patient")
    return _to_out(p)


@router.get("/{patient_id}", response_model=PatientOut,
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def get_patient(patient_id: int, db: Session = Depends(get_db),
                me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
    p = db.get(Patient, patient_id)
    if not p:
        raise HTTPException(404, "Not found")
    _guard_patient(p, me, db)
    return _to_out(p)


@router.post("/", response_model=PatientOut, status_code=201,
             dependencies=[Depends(require_permission("patients", "write",
                            Role.ADMIN, Role.RECEPTIONIST))])
def create_patient(payload: PatientCreate, db: Session = Depends(get_db),
                   me: User = Depends(get_current_active_user)):
    block_superadmin_phi(me)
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
    db.add(p); db.commit(); db.refresh(p)
    return _to_out(p)


@router.patch("/{patient_id}", response_model=PatientOut,
            dependencies=[Depends(require_permission("patients", "write",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def update_patient(patient_id: int, payload: PatientUpdate, db: Session = Depends(get_db),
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
    db.commit(); db.refresh(p)
    return _to_out(p)


@router.get("/{patient_id}/history", response_model=list[AppointmentOut],
            dependencies=[Depends(require_permission("patients", "read",
                            Role.ADMIN, Role.DOCTOR, Role.RECEPTIONIST, Role.PATIENT))])
def patient_history(patient_id: int, db: Session = Depends(get_db),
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
        doctor = db.query(Doctor).filter(Doctor.user_id == me.id).first()
        if not doctor:
            return []
        history_query = history_query.filter(Appointment.doctor_id == doctor.id)
    items = history_query.order_by(Appointment.starts_at.desc()).all()
    out = []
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
def delete_patient(patient_id: int, db: Session = Depends(get_db),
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
    db.commit()
